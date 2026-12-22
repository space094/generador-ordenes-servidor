"""Lógica del generador: vista previa, creación y completado de órdenes.

Equivale a previsualizar(), procesarTexto() y completarOrden() de la versión
Apps Script (etapa 1: la orden se llena solo con los datos del aviso y de la
visita).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import plantilla, seguimiento
from .models import Local, Solicitud
from .parser import Aviso, clave, normalizar_id, parsear_avisos, parsear_material, parsear_observaciones

ESTADO_GENERADA = "Generada"
ESTADO_LOCAL_NUEVO = "Generada (local nuevo, revisar base de locales)"
INTENTOS_CORRELATIVO = 5


class ErrorGenerador(ValueError):
    """Error que se muestra tal cual al usuario."""


# ---------------------------------------------------------------------------
# Locales
# ---------------------------------------------------------------------------


@dataclass
class LocalResuelto:
    encontrado: bool
    incompleto: bool
    nombre: str
    nombre_completo: str
    direccion: str


def resolver_local(sesion: Session, aviso: Aviso) -> LocalResuelto:
    """Busca el local en la base. Un local sin nombre cuenta como no encontrado
    y se usan los datos del aviso; una dirección vacía en la base también."""
    numero = normalizar_id(aviso.numero_local)
    local = sesion.get(Local, numero) if numero else None
    if local and local.completo:
        return LocalResuelto(
            encontrado=True,
            incompleto=False,
            nombre=local.nombre,
            nombre_completo=f"{local.formato} {local.nombre} L-{aviso.numero_local}".strip(),
            direccion=local.direccion.strip() or aviso.direccion,
        )
    return LocalResuelto(
        encontrado=False,
        incompleto=local is not None,
        nombre=aviso.nombre_local,
        nombre_completo=f"{aviso.nombre_local} L-{aviso.numero_local}".strip(),
        direccion=aviso.direccion,
    )


# ---------------------------------------------------------------------------
# Registro
# ---------------------------------------------------------------------------


def buscar_orden(sesion: Session, ticket: str) -> Solicitud | None:
    """Última orden registrada para el ticket (compara sin ceros a la izquierda)."""
    buscado = normalizar_id(ticket)
    if not buscado:
        return None
    candidatas = sesion.scalars(
        select(Solicitud).where(Solicitud.ticket.in_({buscado, str(ticket).strip()})).order_by(Solicitud.id.desc())
    )
    return next(iter(candidatas), None)


def siguiente_correlativo(sesion: Session, hoy: date) -> str:
    """Correlativo ddMMaaaa-N, con N = número de orden del día."""
    prefijo = f"{hoy:%d%m%Y}"
    existentes = sesion.scalars(select(Solicitud.correlativo).where(Solicitud.correlativo.like(f"{prefijo}-%")))
    maximo = 0
    for c in existentes:
        m = re.fullmatch(rf"{prefijo}-(\d+)", c or "")
        if m:
            maximo = max(maximo, int(m.group(1)))
    return f"{prefijo}-{maximo + 1}"


# ---------------------------------------------------------------------------
# Validaciones
# ---------------------------------------------------------------------------


def validar_aviso(aviso: Aviso, local: LocalResuelto) -> list[str]:
    avisos: list[str] = []
    if not re.fullmatch(r"\d{8,}", aviso.ticket or ""):
        avisos.append(f"Falta el N° de orden proveedor o no parece válido: {aviso.ticket or 'vacío'}")
    elif normalizar_id(aviso.ticket) == normalizar_id(aviso.numero_local):
        avisos.append("El N° de orden es igual al N° de local: revisa la captura.")
    if not aviso.prioridad:
        avisos.append("Falta la prioridad.")
    if not aviso.motivo_prioridad:
        avisos.append("Falta el motivo de la prioridad.")
    if not aviso.numero_local:
        avisos.append("Falta el N° de local.")
    elif local.incompleto:
        avisos.append(f"El local {aviso.numero_local} está en la base sin nombre; se usarán los datos del texto.")
    elif not local.encontrado:
        avisos.append(f"El local {aviso.numero_local} no está en la base; se usarán los datos del texto.")
    if not local.direccion.strip():
        avisos.append(f"El local {aviso.numero_local} no tiene dirección en la base ni en el texto.")
    if not aviso.observaciones:
        avisos.append("Faltan las observaciones.")
    elif not parsear_observaciones(aviso.observaciones)["problema"]:
        avisos.append("No encontré el problema en las observaciones.")
    return avisos


def leer_avisos(texto: str) -> list[Aviso]:
    avisos = parsear_avisos(texto)
    if not avisos:
        raise ErrorGenerador('No encontré "N° de Orden Proveedor" en el texto.')
    return avisos


# ---------------------------------------------------------------------------
# Vista previa y creación
# ---------------------------------------------------------------------------


def previsualizar(sesion: Session, texto: str) -> list[dict]:
    """Muestra cómo quedará cada orden, sin guardar nada."""
    resultado = []
    for aviso in leer_avisos(texto):
        local = resolver_local(sesion, aviso)
        previa = buscar_orden(sesion, aviso.ticket)
        avisos = validar_aviso(aviso, local)
        if previa:
            avisos.append(f"Este ticket ya tiene la orden {previa.correlativo}.")
        resultado.append(
            {
                "ticket": aviso.ticket,
                "prioridad": aviso.prioridad,
                "motivo": aviso.motivo,
                "local": local.nombre_completo,
                "direccion": local.direccion,
                "sector": aviso.sector,
                "avisos": avisos,
                "existente": previa.correlativo if previa else "",
            }
        )
    return resultado


def crear_ordenes(
    sesion: Session, texto: str, usuario: str, zona: ZoneInfo, forzar: list[str] | None = None
) -> list[dict]:
    """Crea una orden por aviso. Un ticket que ya tiene orden se omite, salvo
    que venga en `forzar`. Cada aviso se guarda por separado: si uno falla,
    los demás siguen."""
    permitidos = {normalizar_id(t) for t in (forzar or [])}
    resultados = []
    for aviso in leer_avisos(texto):
        previa = buscar_orden(sesion, aviso.ticket)
        if previa and normalizar_id(aviso.ticket) not in permitidos:
            resultados.append(
                {
                    "ticket": aviso.ticket,
                    "correlativo": previa.correlativo,
                    "id": previa.id,
                    "duplicado": True,
                    "aviso": "Este ticket ya tenía una orden; no se creó otra.",
                }
            )
            continue
        if not re.fullmatch(r"\d{8,}", aviso.ticket or ""):
            resultados.append({"ticket": aviso.ticket, "error": "N° de orden proveedor no válido."})
            continue
        try:
            orden = _guardar_orden(sesion, aviso, usuario, zona)
        except ErrorGenerador as err:
            resultados.append({"ticket": aviso.ticket, "error": str(err)})
            continue
        seguimiento.anotar_aviso_recibido(sesion, orden.ticket, orden.prioridad, orden.correlativo, usuario)
        resultados.append(
            {
                "ticket": orden.ticket,
                "correlativo": orden.correlativo,
                "id": orden.id,
                "duplicado": False,
                "aviso": "" if orden.local_encontrado else "Local no está en la base; se usaron los datos del texto.",
            }
        )
    return resultados


def _guardar_orden(sesion: Session, aviso: Aviso, usuario: str, zona: ZoneInfo) -> Solicitud:
    local = resolver_local(sesion, aviso)
    hoy = datetime.now(UTC).astimezone(zona).date()
    # El correlativo es único en la base: si dos personas crean a la vez,
    # una choca con la restricción y vuelve a calcular el siguiente.
    for _ in range(INTENTOS_CORRELATIVO):
        orden = Solicitud(
            creada_por=usuario,
            ticket=normalizar_id(aviso.ticket),
            prioridad=aviso.prioridad,
            motivo_prioridad=aviso.motivo_prioridad,
            numero_local=aviso.numero_local,
            nombre_local=local.nombre,
            direccion=local.direccion,
            observaciones=aviso.observaciones,
            sector=aviso.sector,
            motivo=aviso.motivo,
            local_encontrado=local.encontrado,
            correlativo=siguiente_correlativo(sesion, hoy),
            materiales=[],
            estado=ESTADO_GENERADA if local.encontrado else ESTADO_LOCAL_NUEVO,
        )
        sesion.add(orden)
        try:
            sesion.commit()
            return orden
        except IntegrityError:
            sesion.rollback()
    raise ErrorGenerador("No pude asignar un correlativo. Intenta de nuevo.")


# ---------------------------------------------------------------------------
# Completar una orden ya creada
# ---------------------------------------------------------------------------


@dataclass
class DatosVisita:
    hora_entrada: time | None = None
    hora_salida: time | None = None
    fecha_inicio: date | None = None
    fecha_termino: date | None = None
    tecnicos: int = 0
    turno: str = ""
    resumen: str = ""
    materiales: list[str] = field(default_factory=list)

    def vacio(self) -> bool:
        return not any(
            [
                self.hora_entrada,
                self.hora_salida,
                self.fecha_inicio,
                self.fecha_termino,
                self.tecnicos,
                self.turno,
                self.resumen.strip(),
                self.materiales,
            ]
        )


def calcular_horas(orden: Solicitud) -> float | str:
    if not (orden.fecha_inicio and orden.hora_entrada and orden.hora_salida):
        return ""
    inicio = datetime.combine(orden.fecha_inicio, orden.hora_entrada)
    termino = datetime.combine(orden.fecha_termino or orden.fecha_inicio, orden.hora_salida)
    segundos = (termino - inicio).total_seconds()
    return round(segundos / 3600, 1) if segundos > 0 else ""


def aviso_horario(orden: Solicitud) -> str:
    if not (orden.hora_entrada and orden.hora_salida):
        return ""
    inicio = orden.fecha_inicio
    termino = orden.fecha_termino or inicio
    if inicio and termino and termino > inicio:
        return ""
    if orden.hora_salida > orden.hora_entrada:
        return ""
    return "La hora de salida no es posterior a la de entrada en la misma fecha: revisa la fecha de término."


def completar_orden(sesion: Session, ticket: str, datos: DatosVisita) -> dict:
    """Agrega horario, trabajo, materiales y técnicos a la última orden del ticket."""
    if datos.vacio():
        raise ErrorGenerador("No ingresaste datos para completar.")
    orden = buscar_orden(sesion, ticket)
    if not orden:
        raise ErrorGenerador(f"No encontré una orden generada para el ticket {ticket}.")

    cambios: list[str] = []
    horario = ["hora_entrada", "hora_salida", "fecha_inicio", "fecha_termino"]
    if any(getattr(datos, c) for c in horario):
        for c in horario:
            if getattr(datos, c):
                setattr(orden, c, getattr(datos, c))
        cambios.append("Horario")
    if datos.turno:
        orden.turno = datos.turno
        cambios.append("Turno")
    if datos.resumen.strip():
        orden.trabajo = datos.resumen.strip()
        cambios.append("Trabajo")

    if datos.materiales:
        actuales = [tuple(m) for m in (orden.materiales or [])]
        vistos = {clave(d) for d, _ in actuales}
        nuevos = []
        for texto in datos.materiales:
            desc, cant = parsear_material(texto)
            if desc and clave(desc) not in vistos:
                vistos.add(clave(desc))
                nuevos.append((desc, cant))
        libres = plantilla.MAX_MATERIALES - len(actuales)
        colocados = nuevos[: max(libres, 0)]
        if colocados:
            orden.materiales = [list(m) for m in actuales + colocados]
            cambios.append(f"Materiales ({len(colocados)})")
        if len(nuevos) > len(colocados):
            cambios.append(f"Sin espacio para {len(nuevos) - len(colocados)} material(es)")

    if datos.tecnicos:
        orden.tecnicos = min(datos.tecnicos, plantilla.MAX_TECNICOS)
        cambios.append("Mano de obra")
    if orden.tecnicos and calcular_horas(orden) == "" and (orden.hora_entrada or orden.hora_salida):
        cambios.append("No pude calcular las horas: revisa entrada, salida y fechas")
    if aviso := aviso_horario(orden):
        cambios.append(aviso)

    sesion.commit()
    return {"ticket": orden.ticket, "correlativo": orden.correlativo, "id": orden.id, "cambios": cambios}


# ---------------------------------------------------------------------------
# Archivo de la orden
# ---------------------------------------------------------------------------


def nombre_archivo(orden: Solicitud, zona: ZoneInfo) -> str:
    fecha = orden.creada.astimezone(zona) if orden.creada.tzinfo else orden.creada.replace(tzinfo=UTC).astimezone(zona)
    nombre = re.sub(r"[^\w\- ]", "", f"{orden.ticket} {orden.nombre_local} {fecha:%d%m%y}").strip()
    return re.sub(r"\s+", " ", nombre) + ".xlsx"


def generar_excel(sesion: Session, orden: Solicitud, ruta_plantilla: Path) -> bytes:
    local = resolver_local(
        sesion,
        Aviso(
            ticket=orden.ticket,
            numero_local=orden.numero_local,
            nombre_local=orden.nombre_local,
            direccion=orden.direccion,
        ),
    )
    return plantilla.llenar_orden(
        ruta_plantilla,
        {
            "correlativo": orden.correlativo,
            "local": local.nombre_completo,
            "prioridad": orden.prioridad,
            "direccion": local.direccion,
            "ticket": orden.ticket,
            "turno": orden.turno,
            "hora_entrada": orden.hora_entrada,
            "hora_salida": orden.hora_salida,
            "fecha_inicio": orden.fecha_inicio,
            "fecha_termino": orden.fecha_termino,
            "motivo": orden.motivo,
            "trabajo": orden.trabajo,
            "sector": orden.sector,
            "materiales": [tuple(m) for m in orden.materiales or []],
            "tecnicos": orden.tecnicos,
            "horas": calcular_horas(orden),
        },
    )
