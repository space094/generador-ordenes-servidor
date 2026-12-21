"""Seguimiento del caso: en qué paso va cada ticket.

Equivale a obtenerSeguimiento() y registrarEtapa() de la versión Apps Script.
La tabla `seguimiento` es una bitácora: una fila por etapa registrada y la
etapa actual es la última fila del ticket. Si la app de levantamiento ya
guardó una visita y nadie lo anotó, el caso se muestra con el levantamiento
hecho.

Flujo que sigue (siete etapas):
emergencia: aviso → dupla → levantamiento → ejecutada → hoja final → firmada → cerrado
normal:     aviso → levantamiento → hoja final → firmada → cerrado
(en el caso normal la oficina sube el presupuesto antes de la hoja final;
eso no es una etapa, va como nota si se quiere dejar registro).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import EtapaCaso, Levantamiento, Local, Solicitud
from .parser import clave, normalizar_id

AVISO = "Aviso recibido"
DUPLA = "Dupla enviada"
LEVANTAMIENTO = "Levantamiento hecho"
EJECUTADA_EMERGENCIA = "Emergencia ejecutada"
HOJA_FINAL = "Hoja final lista"
FIRMADA = "Ejecutado y firmado"
CERRADO = "Subido y archivado"
ETAPAS = [AVISO, DUPLA, LEVANTAMIENTO, EJECUTADA_EMERGENCIA, HOJA_FINAL, FIRMADA, CERRADO]

DIAS_CERRADOS_VISIBLES = 7
MAX_CASOS = 150
MAX_HISTORIAL = 6


class ErrorSeguimiento(ValueError):
    """Error que se muestra tal cual al usuario."""


def es_emergencia(prioridad: str) -> bool:
    return "EMERG" in clave(prioridad)


def siguiente_paso(etapa: str, prioridad: str, previas: list[str] | None = None) -> str:
    """Paso que sigue según la etapa actual y la prioridad (emergencia: se ejecuta en la visita)."""
    emergencia = es_emergencia(prioridad)
    ya_ejecutada = EJECUTADA_EMERGENCIA in (previas or [])
    return {
        AVISO: "Enviar la dupla de inmediato" if emergencia else "Programar la visita de levantamiento",
        DUPLA: "Hacer el levantamiento",
        LEVANTAMIENTO: "Ejecutar el trabajo en la visita" if emergencia else "Hacer la hoja final en la oficina",
        EJECUTADA_EMERGENCIA: "Hacer la hoja final en la oficina",
        HOJA_FINAL: "Firmar la hoja final con timbre del local"
        if ya_ejecutada
        else "Ejecutar y firmar con timbre del local",
        FIRMADA: "Subir la hoja firmada al sistema del cliente y archivarla",
        CERRADO: "Caso cerrado",
    }.get(etapa, "")


def etapa_sugerida(etapa: str, prioridad: str) -> str:
    """Etapa que se propone registrar a continuación."""
    emergencia = es_emergencia(prioridad)
    return {
        AVISO: DUPLA if emergencia else LEVANTAMIENTO,
        DUPLA: LEVANTAMIENTO,
        LEVANTAMIENTO: EJECUTADA_EMERGENCIA if emergencia else HOJA_FINAL,
        EJECUTADA_EMERGENCIA: HOJA_FINAL,
        HOJA_FINAL: FIRMADA,
        FIRMADA: CERRADO,
    }.get(etapa, "")


# ---------------------------------------------------------------------------
# Lectura de datos
# ---------------------------------------------------------------------------


def _utc(fecha: datetime) -> datetime:
    """SQLite devuelve fechas sin zona: se toman como UTC."""
    return fecha if fecha.tzinfo else fecha.replace(tzinfo=UTC)


def _texto_fecha(fecha: datetime | None, zona: ZoneInfo) -> str:
    return f"{_utc(fecha).astimezone(zona):%d-%m-%Y %H:%M}" if fecha else ""


def _ordenes_por_ticket(sesion: Session) -> dict[str, Solicitud]:
    """Última orden de cada ticket."""
    mapa: dict[str, Solicitud] = {}
    for orden in sesion.scalars(select(Solicitud).order_by(Solicitud.id)):
        t = normalizar_id(orden.ticket)
        if t:
            mapa[t] = orden
    return mapa


def _etapas_por_ticket(sesion: Session, ticket: str | None = None) -> dict[str, list[EtapaCaso]]:
    consulta = select(EtapaCaso).order_by(EtapaCaso.id)
    if ticket:
        consulta = consulta.where(EtapaCaso.ticket == ticket)
    mapa: dict[str, list[EtapaCaso]] = {}
    for e in sesion.scalars(consulta):
        if e.etapa in ETAPAS:
            mapa.setdefault(e.ticket, []).append(e)
    return mapa


def _levantamientos_por_ticket(sesion: Session, ticket: str | None = None) -> dict[str, list[Levantamiento]]:
    consulta = select(Levantamiento).order_by(Levantamiento.id)
    if ticket:
        consulta = consulta.where(Levantamiento.ticket == ticket)
    mapa: dict[str, list[Levantamiento]] = {}
    for lev in sesion.scalars(consulta):
        mapa.setdefault(lev.ticket, []).append(lev)
    return mapa


def _nombre_local(sesion: Session, orden: Solicitud) -> str:
    local = sesion.get(Local, normalizar_id(orden.numero_local)) if orden.numero_local else None
    if local and local.completo:
        return f"{local.formato} {local.nombre} L-{orden.numero_local}".strip()
    return f"{orden.nombre_local} L-{orden.numero_local}".strip()


@dataclass
class _Actual:
    etapa: str
    fecha: datetime | None
    origen: str


def armar_caso(
    sesion: Session,
    orden: Solicitud,
    etapas: list[EtapaCaso],
    levantamientos: list[Levantamiento],
    zona: ZoneInfo,
) -> dict:
    """Resumen de un ticket a partir de su orden, sus etapas y los levantamientos de la app."""
    ticket = normalizar_id(orden.ticket)
    if etapas:
        actual = _Actual(etapas[-1].etapa, etapas[-1].fecha, "Seguimiento")
    else:
        actual = _Actual(AVISO, orden.creada, "Orden inicial")
    # La app ya guardó un levantamiento y nadie lo anotó: se muestra como hecho.
    if levantamientos and ETAPAS.index(actual.etapa) <= ETAPAS.index(DUPLA):
        actual = _Actual(LEVANTAMIENTO, levantamientos[-1].creado, "App de levantamiento")
    previas = [e.etapa for e in etapas]
    return {
        "ticket": ticket,
        "prioridad": orden.prioridad,
        "emergencia": es_emergencia(orden.prioridad),
        "local": _nombre_local(sesion, orden),
        "fecha_aviso": _texto_fecha(orden.creada, zona),
        "etapa": actual.etapa,
        "fecha_etapa": _texto_fecha(actual.fecha, zona),
        "origen": actual.origen,
        "siguiente": siguiente_paso(actual.etapa, orden.prioridad, previas),
        "sugerida": etapa_sugerida(actual.etapa, orden.prioridad),
        "cerrado": actual.etapa == CERRADO,
        "correlativo": orden.correlativo,
        "orden_id": orden.id,
        "levantamientos": [
            {"id": lev.id, "id_caso": lev.id_caso, "fecha": _texto_fecha(lev.creado, zona)}
            for lev in levantamientos[-3:]
        ],
        "visitas_app": len(levantamientos),
        "historial": [
            f"{_texto_fecha(e.fecha, zona)} · {e.etapa}" + (f" · {e.nota}" if e.nota else "")
            for e in etapas[-MAX_HISTORIAL:]
        ],
        "_aviso": _utc(orden.creada),
        "_etapa": _utc(actual.fecha) if actual.fecha else None,
    }


def _limpiar(caso: dict) -> dict:
    return {k: v for k, v in caso.items() if not k.startswith("_")}


# ---------------------------------------------------------------------------
# Consultas y registro
# ---------------------------------------------------------------------------


def obtener_seguimiento(sesion: Session, filtro: str, zona: ZoneInfo, ahora: datetime | None = None) -> dict:
    """Sin filtro: casos abiertos y los cerrados de los últimos días. Con filtro:
    busca por ticket o local. Orden: abiertos primero, emergencias primero y
    luego el aviso más antiguo."""
    k = clave(filtro)
    ahora = ahora or datetime.now(UTC)
    limite = ahora - timedelta(days=DIAS_CERRADOS_VISIBLES)
    etapas = _etapas_por_ticket(sesion)
    levs = _levantamientos_por_ticket(sesion)
    casos = [
        armar_caso(sesion, orden, etapas.get(t, []), levs.get(t, []), zona)
        for t, orden in _ordenes_por_ticket(sesion).items()
    ]
    if k:
        casos = [c for c in casos if k in clave(c["ticket"]) or k in clave(c["local"])]
    else:
        casos = [c for c in casos if not c["cerrado"] or (c["_etapa"] and c["_etapa"] >= limite)]
    casos.sort(key=lambda c: (c["cerrado"], not c["emergencia"], c["_aviso"]))
    return {
        "casos": [_limpiar(c) for c in casos[:MAX_CASOS]],
        "total": len(casos),
        "abiertos": sum(1 for c in casos if not c["cerrado"]),
    }


def _ultima_orden(sesion: Session, ticket: str) -> Solicitud | None:
    return sesion.scalar(select(Solicitud).where(Solicitud.ticket == ticket).order_by(Solicitud.id.desc()).limit(1))


def registrar_etapa(sesion: Session, ticket: str, etapa: str, nota: str, usuario: str, zona: ZoneInfo) -> dict:
    """Anota en qué paso va un ticket. El ticket debe tener su orden inicial."""
    t = normalizar_id(ticket)
    nota = (nota or "").strip()
    if not t:
        raise ErrorSeguimiento("Escribe el N° de ticket.")
    if etapa not in ETAPAS:
        raise ErrorSeguimiento("Elige una etapa de la lista.")
    orden = _ultima_orden(sesion, t)
    if not orden:
        raise ErrorSeguimiento(f"No encontré el ticket {t}. Crea primero la orden inicial en Nueva orden.")
    previas = _etapas_por_ticket(sesion, t).get(t, [])
    aviso = ""
    if previas and previas[-1].etapa == etapa and not nota:
        aviso = "Esa etapa ya era la última registrada; no se anotó de nuevo."
    else:
        sesion.add(EtapaCaso(ticket=t, etapa=etapa, nota=nota, registrado_por=usuario))
        sesion.commit()
        if etapa == EJECUTADA_EMERGENCIA and not es_emergencia(orden.prioridad):
            aviso = (
                "El ticket no es de emergencia: en el flujo normal se espera el presupuesto antes de ejecutar. "
                "Quedó anotado igual."
            )
    caso = armar_caso(
        sesion,
        orden,
        _etapas_por_ticket(sesion, t).get(t, []),
        _levantamientos_por_ticket(sesion, t).get(t, []),
        zona,
    )
    return {"caso": _limpiar(caso), "aviso": aviso}


def anotar_aviso_recibido(sesion: Session, ticket: str, prioridad: str, correlativo: str, usuario: str) -> None:
    """La orden inicial abre el seguimiento. Si el ticket ya tenía etapas (otra
    orden del mismo aviso), no se repite."""
    t = normalizar_id(ticket)
    if not t or sesion.scalar(select(EtapaCaso.id).where(EtapaCaso.ticket == t).limit(1)):
        return
    nota = f"Orden inicial {correlativo}" + (f" · {prioridad}" if prioridad else "")
    sesion.add(EtapaCaso(ticket=t, etapa=AVISO, nota=nota, registrado_por=usuario))
    sesion.commit()


def anotar_levantamiento(sesion: Session, ticket: str, id_caso: str, usuario: str) -> None:
    """La app guardó un levantamiento: si el caso iba antes de esa etapa, se anota."""
    t = normalizar_id(ticket)
    previas = _etapas_por_ticket(sesion, t).get(t, [])
    if previas and ETAPAS.index(previas[-1].etapa) > ETAPAS.index(DUPLA):
        return
    sesion.add(EtapaCaso(ticket=t, etapa=LEVANTAMIENTO, nota=f"Caso {id_caso} de la app", registrado_por=usuario))
    sesion.commit()
