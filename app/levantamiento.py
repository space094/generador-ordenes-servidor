"""App de levantamiento técnico: lógica del servidor.

Equivale a consultarTicket(), casosRecientes() y guardarCaso() de la app en
Apps Script. Cada levantamiento queda como una fila de la tabla
`levantamientos` y cada foto como un archivo en disco (FOTOS_PATH) más una
fila de `fotos_levantamiento`. En disco, cada ticket tiene su carpeta y cada
visita una subcarpeta:

    FOTOS_PATH/<ticket>/<AAAA-MM-DD_HHMM>_<ID de caso>/<ticket>_<ID de caso>_01.jpg

La lógica del cuestionario (preguntas visibles, bloque propuesto, respuestas
ocultas) es la misma que corre en la página (app/static/levantamiento.js).
"""

from __future__ import annotations

import re
import shutil
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from datetime import time as hora
from io import BytesIO
from pathlib import Path
from zoneinfo import ZoneInfo

from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import plantilla, seguimiento
from .models import FotoLevantamiento, ItemCatalogo, Levantamiento, Local, Solicitud
from .parser import normalizar_id

MIN_FOTOS = 6
MAX_FOTOS = 30
MAX_BYTES_FOTO = 8 * 1024 * 1024
MAX_TEXTO = 2000
DIAS_CASOS_RECIENTES = 90
INTENTOS_ID_CASO = 5

FAMILIAS = ["PAC", "PAA", "POA", "POM", "POH"]
NOMBRE_FAMILIA = {
    "PAC": "Puerta automática corredera",
    "PAA": "Puerta automática de abatir",
    "POA": "Portillón automático",
    "POM": "Portillón manual",
    "POH": "Portillón hidráulico",
}
BLOQUES = ["ALI", "CTL", "ENT", "SAL", "MOT", "MEC", "COM", "CAB"]
GRUPO_SERVICIO = "Servicio"
GRUPO_VIDRIO = "Vidrios"

OBLIGATORIAS = [
    "tecnico", "R01", "R02", "R03", "R04", "R05", "P01", "P02", "P06", "P18",
    "tipo_ticket", "identificacion", "marca", "kit", "falla", "horario", "estado_salida",
]  # fmt: skip

# Campos que guarda la app. Lo demás que llegue se descarta.
CAMPOS_TEXTO = [
    "tecnico", "R01", "tipo_ticket", "R02", "R02_otro", "R03", "R03_num", "R03_dir", "identificacion",
    "R05", "R05_det", "marca", "R04", "R04_otro", "color", "color_otro", "kit", "garantia", "garantia_ticket",
    "P01", "P02", "P02_otro", "P03", "P04", "P06", "P07", "P08", "P09", "P09_codigo", "P10", "P10_V",
    "P11", "P11_V", "P12", "P13", "P14", "P15", "P16", "P17", "P18", "falla", "falla_otro", "accion",
    "verificacion", "estado_salida", "horario", "hora_llegada", "hora_salida", "observaciones",
]  # fmt: skip
CAMPOS_REPUESTO = ["item", "detalle", "ancho", "alto", "espesor", "corte"]

TIPOS_IMAGEN = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}


class ErrorLevantamiento(ValueError):
    """Error que se muestra tal cual al usuario."""


# ---------------------------------------------------------------------------
# Textos y números
# ---------------------------------------------------------------------------


def normalizar_ticket(valor: object) -> str:
    """Mismo criterio que la página: sin separadores si es numérico, sin
    caracteres que no sirven en un nombre de carpeta, sin ceros a la izquierda."""
    x = "" if valor is None else str(valor).strip()
    if re.fullmatch(r"[\d\s.\-]+", x):
        x = re.sub(r"[\s.\-]", "", x)
    x = re.sub(r'[\\/:*?"<>|#%]', " ", x)
    x = re.sub(r"\s+", " ", x).strip()[:60]
    return normalizar_id(x)


def numero_local(valor: object) -> str:
    t = re.sub(r"^0+(?=\d)", "", "" if valor is None else str(valor).strip())
    return t if t.isdigit() else ""


def unir(valores: list) -> str:
    return " · ".join(str(v) for v in valores if v not in ("", None))


def hora_valida(texto: object) -> str:
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", str(texto or "").strip())
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        return ""
    return f"{int(m.group(1)):02d}:{m.group(2)}"


def minutos_entre(a: str, b: str) -> int:
    """Minutos entre dos horas HH:MM del mismo turno (si la salida es menor, pasó la medianoche)."""
    ma = int(a[:2]) * 60 + int(a[3:])
    mb = int(b[:2]) * 60 + int(b[3:])
    return mb - ma if mb >= ma else mb + 1440 - ma


def numero_o_vacio(valor: object) -> float | str:
    if valor in ("", None):
        return ""
    try:
        return float(str(valor).replace(",", "."))
    except ValueError:
        return ""


def texto_observaciones(r: dict) -> str:
    t = str(r.get("observaciones") or "").replace("\r\n", "\n").replace("\r", "\n")
    t = re.sub(r"[ \t]+\n", "\n", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()[:MAX_TEXTO]


def texto_ubicacion(r: dict) -> str:
    return unir(["" if r.get("R05") == "Otro" else r.get("R05", ""), r.get("R05_det", "")])


def texto_modelo(r: dict) -> str:
    return (r.get("R04_otro") or "").strip() if r.get("R04") == "Otro" else r.get("R04", "")


def texto_falla(r: dict) -> str:
    return f"Otro: {(r.get('falla_otro') or '').strip()}" if r.get("falla") == "Otro" else r.get("falla", "")


def texto_cliente(r: dict) -> str:
    return f"Otro: {r.get('R02_otro', '')}" if r.get("R02") == "Otro" else r.get("R02", "")


def texto_sintoma(r: dict) -> str:
    return f"Otro: {r.get('P02_otro', '')}" if r.get("P02") == "Otro" else r.get("P02", "")


# ---------------------------------------------------------------------------
# Cuestionario: misma lógica que la página
# ---------------------------------------------------------------------------


def es_motorizado(r: dict) -> bool:
    return r.get("P01") in ("PAC", "PAA", "POA")


def bloque_propuesto(r: dict) -> str:
    """Valor inicial de P16: el primer No de la cadena propone el bloque."""
    if r.get("P01") in ("POM", "POH"):
        return "MEC" if r.get("P15") == "No" else "COM"
    if r.get("P10") == "No" or r.get("P11") == "No":
        return "ALI"
    if r.get("P12") == "No":
        return "CTL"
    if r.get("P13") in ("No activa", "Queda activa"):
        return "ENT"
    if r.get("P14") == "No":
        return "SAL"
    if r.get("P15") == "No":
        return "MEC"
    if r.get("P08") == "Intermitente":
        return "CAB"
    return "MOT"


def d_completa(r: dict) -> bool:
    """La parte D está completa cuando la última pregunta visible de la cadena tiene respuesta."""
    if r.get("P06") == "Sí" or r.get("P07") != "Sí" or not r.get("P01"):
        return False
    if not es_motorizado(r):
        return bool(r.get("P15"))
    for k in ["P10", "P11", "P12", "P13", "P14", "P15"]:
        if not r.get(k):
            return False
        if r[k] != "Sí":
            return True
    return True


def limpiar_ocultas(r: dict) -> dict:
    """Borra respuestas de preguntas que no se mostraron, para no guardar datos ocultos."""
    x = dict(r)

    def borrar(claves: list[str]) -> None:
        for k in claves:
            x[k] = ""

    if x.get("P06") == "Sí":
        borrar(["P07"])
    if not (x.get("P06") != "Sí" and x.get("P07") == "Sí"):
        borrar(["P08", "P09", "P09_codigo", "P10", "P10_V", "P11", "P11_V", "P12", "P13", "P14", "P15", "P16"])
    else:
        if x.get("P09") != "Sí":
            x["P09_codigo"] = ""
        if not es_motorizado(x):
            borrar(["P10", "P10_V", "P11", "P11_V", "P12", "P13", "P14"])
        else:
            cadena = ["P10", "P11", "P12", "P13", "P14", "P15"]
            for i in range(1, len(cadena)):
                if x.get(cadena[i - 1]) != "Sí":
                    borrar(cadena[i:])
                    break
        if not x.get("P10"):
            x["P10_V"] = ""
        if not x.get("P11"):
            x["P11_V"] = ""
    if x.get("R02") != "Otro":
        x["R02_otro"] = ""
    if x.get("P02") != "Otro":
        x["P02_otro"] = ""
    if x.get("R04") != "Otro":
        x["R04_otro"] = ""
    if x.get("falla") != "Otro":
        x["falla_otro"] = ""
    if x.get("P01") not in ("PAC", "PAA"):
        borrar(["color", "color_otro"])
    if x.get("color") != "Otro":
        x["color_otro"] = ""
    if x.get("garantia") != "Sí":
        x["garantia_ticket"] = ""
    return x


def texto_mediciones(r: dict) -> str:
    pares = [
        ("P10", "Tensión de red"),
        ("P11", "Fuente con motor en marcha"),
        ("P12", "Tarjeta enciende"),
        ("P13", "Entrada cambia y se libera"),
        ("P14", "Salida al motor"),
        ("P15", "Mecánica libre a mano"),
    ]
    partes = []
    for k, nombre in pares:
        if not r.get(k):
            continue
        t = f"{k} {nombre}: {r[k]}"
        if k in ("P10", "P11") and r.get(f"{k}_V") not in ("", None):
            t += f" ({r[f'{k}_V']} V)"
        partes.append(t)
    if r.get("P09") == "Sí" and r.get("P09_codigo"):
        partes.append(f"Código de error: {r['P09_codigo']}")
    return "; ".join(partes)


def estado_desde_resultado(p18: str) -> str:
    return {"Resuelto": "Cerrado", "Monitorear": "Intermitente"}.get(p18, "")


def familia_desde_motivo(motivo: str) -> str:
    """Familia sugerida según el motivo de la orden; solo cuando no hay duda."""
    m = (motivo or "").lower()
    if any(k in m for k in ("portillones manuales", "portillón manual", "portillon manual")):
        return "POM"
    if any(k in m for k in ("portillones automáticos", "portillones automaticos")):
        return "POA"
    if "hidráulico" in m or "hidraulico" in m:
        return "POH"
    return ""


def doble_chequeo(orden: Solicitud | None, numero_levantamiento: str) -> str:
    """Compara el local del levantamiento con el de la orden (papel y digital)."""
    if not orden:
        return "Ticket sin orden registrada"
    a, b = numero_local(orden.numero_local), numero_local(numero_levantamiento)
    if not a or not b:
        return "Sin N° de local para comparar"
    if a == b:
        return "Local coincide con la orden"
    return f"Local distinto: orden N° {a}, levantamiento N° {b}"


# ---------------------------------------------------------------------------
# Catálogo
# ---------------------------------------------------------------------------


def catalogo(sesion: Session) -> dict[str, ItemCatalogo]:
    return {c.item: c for c in sesion.scalars(select(ItemCatalogo).order_by(ItemCatalogo.item))}


def repuestos_validos(lista: list[dict], items: dict[str, ItemCatalogo]) -> list[dict]:
    salida = []
    for p in lista or []:
        c = items.get(p.get("item", ""))
        try:
            cantidad = int(float(p.get("cantidad") or 0))
        except (TypeError, ValueError):
            cantidad = 0
        if not c or c.grupo == GRUPO_SERVICIO or cantidad <= 0:
            continue
        y = {"item": c.item, "cantidad": min(cantidad, 999), "detalle": str(p.get("detalle") or "").strip()[:200]}
        if c.grupo == GRUPO_VIDRIO:
            for k in ("ancho", "alto", "espesor", "corte"):
                y[k] = str(p.get(k) or "").strip()[:20]
        salida.append(y)
    return salida


def texto_repuesto(p: dict) -> str:
    """'Provisión e instalación <ítem> medida A x B mm, espesor E mm, a corte'."""
    t = "Provisión e instalación " + re.sub(r" \(a medida\)$", "", p["item"]).lower()
    medidas = []
    if p.get("ancho") and p.get("alto"):
        medidas.append(f"medida {p['ancho']} x {p['alto']} mm")
    if p.get("espesor"):
        medidas.append(f"espesor {p['espesor']} mm")
    if p.get("corte") == "Sí":
        medidas.append("a corte")
    if medidas:
        t += " " + ", ".join(medidas)
    if p.get("detalle"):
        t += f" ({p['detalle']})"
    return t


# ---------------------------------------------------------------------------
# Validación
# ---------------------------------------------------------------------------


@dataclass
class FotoRecibida:
    datos: bytes
    descripcion: str


def tipo_imagen(datos: bytes) -> str:
    """Tipo según los primeros bytes (no se confía en el nombre ni en el tipo que manda el navegador)."""
    if datos[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if datos[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if datos[:4] == b"RIFF" and datos[8:12] == b"WEBP":
        return "image/webp"
    return ""


def sanear(respuestas: object) -> dict:
    """Deja solo los campos conocidos, como texto y con largo máximo."""
    if not isinstance(respuestas, dict):
        raise ErrorLevantamiento("Las respuestas no tienen el formato esperado.")
    r: dict = {}
    for k in CAMPOS_TEXTO:
        v = respuestas.get(k, "")
        r[k] = ("" if v is None or isinstance(v, (dict, list)) else str(v)).strip()[:MAX_TEXTO]
    for k in ("P05", "servicios"):
        v = respuestas.get(k) or []
        r[k] = [str(x).strip()[:120] for x in v if isinstance(x, (str, int, float))][:20] if isinstance(v, list) else []
    rep = respuestas.get("repuestos") or []
    r["repuestos"] = [
        {**{c: str(p.get(c) or "").strip()[:200] for c in CAMPOS_REPUESTO}, "cantidad": p.get("cantidad")}
        for p in (rep if isinstance(rep, list) else [])[:40]
        if isinstance(p, dict)
    ]
    return r


def validar(r: dict, fotos: list[FotoRecibida], items: dict[str, ItemCatalogo]) -> list[str]:
    faltan = [k for k in OBLIGATORIAS if not str(r.get(k) or "").strip()]
    if r.get("R02") == "Otro" and not r.get("R02_otro"):
        faltan.append("R02 (cuál)")
    if r.get("P02") == "Otro" and not r.get("P02_otro"):
        faltan.append("P02 (cuál)")
    if r.get("P01") and r["P01"] not in FAMILIAS:
        faltan.append("P01 (familia no válida)")
    if r.get("R04") == "Otro" and not r.get("R04_otro"):
        faltan.append("R04 (cuál)")
    if r.get("falla") == "Otro" and not r.get("falla_otro"):
        faltan.append("falla (cuál)")
    if r.get("tipo_ticket") == "Garantía" and not r.get("garantia"):
        faltan.append("garantia")
    if r.get("P16") and r["P16"] not in BLOQUES:
        faltan.append("P16 (bloque no válido)")
    for i, p in enumerate(repuestos_validos(r.get("repuestos", []), items), start=1):
        if items[p["item"]].grupo == GRUPO_VIDRIO and not (
            numero_o_vacio(p.get("ancho")) and numero_o_vacio(p.get("alto")) and p.get("espesor")
        ):
            faltan.append(f"repuesto {i} (medidas)")
    con_descripcion = [f for f in fotos if f.descripcion.strip()]
    if len(con_descripcion) < MIN_FOTOS:
        faltan.append(f"R06 (mínimo {MIN_FOTOS} fotos con descripción)")
    if len(con_descripcion) < len(fotos):
        faltan.append("R06 (hay fotos sin descripción)")
    return faltan


# ---------------------------------------------------------------------------
# Consultas de la página
# ---------------------------------------------------------------------------


def _ultima_orden(sesion: Session, ticket: str) -> Solicitud | None:
    if not ticket:
        return None
    return sesion.scalar(select(Solicitud).where(Solicitud.ticket == ticket).order_by(Solicitud.id.desc()).limit(1))


def _dict_local(local: Local) -> dict:
    return {
        "n": local.numero,
        "formato": local.formato,
        "cliente": local.formato,
        "nombre": local.nombre,
        "comuna": "",
        "direccion": local.direccion,
    }


def locales(sesion: Session) -> list[dict]:
    return [_dict_local(x) for x in sesion.scalars(select(Local).order_by(Local.numero)) if numero_local(x.numero)]


def contexto(sesion: Session, usuario: str, ticket_prefijo: str) -> dict:
    """Datos iniciales de la página: locales, catálogo y listas."""
    items = catalogo(sesion)
    lista_locales = locales(sesion)
    clientes = sorted({x["cliente"] for x in lista_locales if x["cliente"]})
    return {
        "usuario": usuario,
        "min_fotos": MIN_FOTOS,
        "max_fotos": MAX_FOTOS,
        "locales": lista_locales,
        "clientes": clientes,
        "catalogo": [
            {"item": c.item, "grupo": c.grupo, "equipo": c.equipo, "unidad": c.unidad} for c in items.values()
        ],
        "servicios": [c.item for c in items.values() if c.grupo == GRUPO_SERVICIO],
        "ticket_prefijo": ticket_prefijo,
    }


def consultar_ticket(sesion: Session, ticket: str, zona: ZoneInfo) -> dict:
    """Lo que la página precarga al escribir el ticket: la orden y el local."""
    t = normalizar_ticket(ticket)
    if not t:
        return {"ticket": "", "orden": None, "local": None, "familia_sugerida": "", "visitas": 0}
    orden = _ultima_orden(sesion, t)
    local = None
    if orden and orden.numero_local:
        encontrado = sesion.get(Local, normalizar_id(orden.numero_local))
        local = _dict_local(encontrado) if encontrado and encontrado.completo else None
    visitas = len(sesion.scalars(select(Levantamiento.id).where(Levantamiento.ticket == t)).all())
    return {
        "ticket": t,
        "orden": _dict_orden(orden, zona) if orden else None,
        "local": local,
        "familia_sugerida": familia_desde_motivo(orden.motivo_prioridad) if orden else "",
        "visitas": visitas,
    }


def _dict_orden(orden: Solicitud, zona: ZoneInfo) -> dict:
    creada = orden.creada if orden.creada.tzinfo else orden.creada.replace(tzinfo=UTC)
    return {
        "fecha": f"{creada.astimezone(zona):%d-%m-%Y %H:%M}",
        "prioridad": orden.prioridad,
        "motivo": orden.motivo_prioridad,
        "n_local": numero_local(orden.numero_local),
        "nombre_local": orden.nombre_local,
        "direccion": orden.direccion,
        "observaciones": orden.observaciones,
        "sector": orden.sector,
        "correlativo": orden.correlativo,
    }


def casos_recientes(
    sesion: Session, ticket: str, n_local: str, zona: ZoneInfo, ahora: datetime | None = None
) -> list[dict]:
    """Levantamientos de los últimos días con el mismo ticket o el mismo N° de local (para ver garantías)."""
    t, n = normalizar_ticket(ticket), numero_local(n_local)
    if not t and not n:
        return []
    limite = (ahora or datetime.now(UTC)) - timedelta(days=DIAS_CASOS_RECIENTES)
    condiciones = []
    if t:
        condiciones.append(Levantamiento.ticket == t)
    if n:
        condiciones.append(Levantamiento.numero_local == n)
    filas = sesion.scalars(
        select(Levantamiento)
        .where(Levantamiento.creado >= limite)
        .where(condiciones[0] if len(condiciones) == 1 else condiciones[0] | condiciones[1])
        .order_by(Levantamiento.id.desc())
        .limit(5)
    )
    salida = []
    for lev in filas:
        creado = lev.creado if lev.creado.tzinfo else lev.creado.replace(tzinfo=UTC)
        salida.append(
            {
                "id_caso": lev.id_caso,
                "fecha": f"{creado.astimezone(zona):%d-%m-%Y}",
                "ticket": lev.ticket,
                "mismo_ticket": bool(t and lev.ticket == t),
                "bloque": lev.bloque,
                "estado": lev.estado_salida or lev.estado,
            }
        )
    return salida


# ---------------------------------------------------------------------------
# Guardar
# ---------------------------------------------------------------------------


def siguiente_id_caso(sesion: Session, anio: int) -> str:
    """ID de caso AAAA-NNNN, correlativo por año."""
    maximo = 0
    for valor in sesion.scalars(select(Levantamiento.id_caso).where(Levantamiento.id_caso.like(f"{anio}-%"))):
        m = re.fullmatch(rf"{anio}-(\d+)", valor or "")
        if m:
            maximo = max(maximo, int(m.group(1)))
    return f"{anio}-{maximo + 1:04d}"


def nombre_carpeta(ticket: str) -> str:
    """Nombre seguro para la carpeta del ticket."""
    return re.sub(r"[^\w\-]", "_", ticket).strip("._") or "sin_ticket"


def guardar(
    sesion: Session,
    respuestas: object,
    fotos: list[FotoRecibida],
    inicio_ms: int | None,
    usuario: str,
    zona: ZoneInfo,
    fotos_path: Path,
    ticket_prefijo: str = "",
    ahora: datetime | None = None,
) -> dict:
    """Guarda un levantamiento completo con sus fotos."""
    items = catalogo(sesion)
    r0 = sanear(respuestas)
    if len(fotos) > MAX_FOTOS:
        raise ErrorLevantamiento(f"Son demasiadas fotos: el máximo es {MAX_FOTOS}.")
    tipos = []
    for i, f in enumerate(fotos, start=1):
        if len(f.datos) > MAX_BYTES_FOTO:
            raise ErrorLevantamiento(f"La foto {i} pesa más de {MAX_BYTES_FOTO // (1024 * 1024)} MB.")
        tipo = tipo_imagen(f.datos)
        if not tipo:
            raise ErrorLevantamiento(f"La foto {i} no es una imagen JPG, PNG o WEBP.")
        tipos.append(tipo)
    faltan = validar(r0, fotos, items)
    if faltan:
        raise ErrorLevantamiento("Faltan datos: " + ", ".join(faltan))

    r = limpiar_ocultas(r0)
    r["R01"] = normalizar_ticket(r["R01"])
    if not r["R01"]:
        raise ErrorLevantamiento("El ID del ticket no es válido.")
    r["R03_num"] = numero_local(r.get("R03_num"))
    r["repuestos"] = repuestos_validos(r0["repuestos"], items)
    servicios_validos = {c.item for c in items.values() if c.grupo == GRUPO_SERVICIO}
    r["servicios"] = [s for s in r["servicios"] if s in servicios_validos]
    r["observaciones"] = texto_observaciones(r)

    ahora = ahora or datetime.now(UTC)
    inicio = ahora
    if inicio_ms:
        try:
            candidato = datetime.fromtimestamp(int(inicio_ms) / 1000, UTC)
            if ahora - timedelta(days=2) <= candidato <= ahora:
                inicio = candidato
        except (ValueError, OverflowError, OSError):
            pass
    llegada = hora_valida(r.get("hora_llegada")) or f"{inicio.astimezone(zona):%H:%M}"
    salida = hora_valida(r.get("hora_salida")) or f"{ahora.astimezone(zona):%H:%M}"
    r["hora_llegada"], r["hora_salida"] = llegada, salida

    propuesto = bloque_propuesto(r) if d_completa(r) else ""
    orden = _ultima_orden(sesion, r["R01"])

    lev = Levantamiento(
        creado=ahora,
        inicio=inicio,
        creado_por=usuario,
        tecnico=r["tecnico"],
        ticket=r["R01"],
        numero_local=r["R03_num"],
        local=r["R03"],
        cliente=texto_cliente(r),
        bloque=r.get("P16") or propuesto,
        bloque_calculado=propuesto,
        resultado=r["P18"],
        estado=estado_desde_resultado(r["P18"]),
        estado_salida=r["estado_salida"],
        hora_llegada=llegada,
        hora_salida=salida,
        minutos=minutos_entre(llegada, salida),
        doble_chequeo=doble_chequeo(orden, r["R03_num"]),
        respuestas=r,
    )
    # El ID de caso es único: si dos técnicos guardan a la vez, uno vuelve a calcularlo.
    anio = ahora.astimezone(zona).year
    for _ in range(INTENTOS_ID_CASO):
        lev.id_caso = siguiente_id_caso(sesion, anio)
        sesion.add(lev)
        try:
            sesion.flush()
            break
        except IntegrityError:
            sesion.rollback()
    else:
        raise ErrorLevantamiento("No pude asignar el ID de caso. Intenta de nuevo.")

    carpeta_rel = Path(nombre_carpeta(r["R01"])) / f"{ahora.astimezone(zona):%Y-%m-%d_%H%M}_{lev.id_caso}"
    carpeta = fotos_path / carpeta_rel
    try:
        carpeta.mkdir(parents=True, exist_ok=False)
        for n, (f, tipo) in enumerate(zip(fotos, tipos, strict=True), start=1):
            nombre = f"{nombre_carpeta(r['R01'])}_{lev.id_caso}_{n:02d}.{TIPOS_IMAGEN[tipo]}"
            (carpeta / nombre).write_bytes(f.datos)
            lev.fotos.append(
                FotoLevantamiento(
                    n=n, archivo=str(carpeta_rel / nombre), tipo=tipo, descripcion=f.descripcion.strip()[:300]
                )
            )
        lev.carpeta = str(carpeta_rel)
        sesion.commit()
    except Exception:
        sesion.rollback()
        shutil.rmtree(carpeta, ignore_errors=True)
        raise

    # Si el ticket tiene orden y el caso iba antes del levantamiento, queda anotado en Seguimiento.
    if orden:
        seguimiento.anotar_levantamiento(sesion, r["R01"], lev.id_caso, usuario)

    return {
        "ok": True,
        "id": lev.id,
        "id_caso": lev.id_caso,
        "ticket": lev.ticket,
        "doble_chequeo": lev.doble_chequeo,
        "fotos": len(lev.fotos),
        "aviso_ticket": aviso_formato_ticket(lev.ticket, ticket_prefijo),
    }


def aviso_formato_ticket(ticket: str, prefijo: str) -> str:
    """Aviso, no bloqueo: los tickets del portal suelen empezar con el mismo prefijo."""
    if not prefijo or re.fullmatch(rf"{re.escape(prefijo)}\d{{4,}}", ticket):
        return ""
    return f"No tiene el formato habitual ({prefijo}…). Revísalo; igual se guardó."


# ---------------------------------------------------------------------------
# Detalle y hoja del caso
# ---------------------------------------------------------------------------


def _hora(texto: str) -> hora | None:
    t = hora_valida(texto)
    return hora(int(t[:2]), int(t[3:])) if t else None


def lineas_trabajo(r: dict, bloque: str, estado: str) -> str:
    """Trabajo descripción: líneas A00, A01… como en las órdenes de trabajo."""
    lineas = [
        unir(
            [
                NOMBRE_FAMILIA.get(r.get("P01", ""), r.get("P01", "")),
                r.get("identificacion", ""),
                unir([r.get("marca", ""), texto_modelo(r)]),
                texto_ubicacion(r),
            ]
        )
    ]
    if r.get("falla"):
        lineas.append(f"Falla encontrada: {texto_falla(r)}")
    lineas.append("Levantamiento técnico" + (f": bloque {bloque}" if bloque else ""))
    if r.get("P17"):
        lineas.append(f"Causa probable: {r['P17']}")
    lineas.extend(r.get("servicios", []))
    if r.get("accion"):
        lineas.append(r["accion"])
    if r.get("verificacion"):
        lineas.append(f"Verificación: {r['verificacion']}")
    if obs := texto_observaciones(r):
        lineas.append("Observaciones: " + re.sub(r"\s*\n\s*", " / ", obs))
    if estado:
        lineas.append(f"Resultado: {estado}")
    if r.get("estado_salida"):
        lineas.append(f"Estado al salir: {r['estado_salida']}")
    return "\n".join(f"A{i:02d} {linea}" for i, linea in enumerate(lineas))


def motivo_solicitud(orden: Solicitud | None, r: dict) -> str:
    """El motivo de la orden o, si no hay orden, uno armado con el levantamiento."""
    if orden and orden.motivo:
        return orden.motivo
    partes = [f"Problema: {texto_sintoma(r)}" + (f" ({r['P04'].lower()})" if r.get("P04") else "")]
    if r.get("P05"):
        partes.append("Evento previo: " + ", ".join(r["P05"]))
    if ubic := texto_ubicacion(r):
        partes.append(f"Ubicación / Sector: {ubic}")
    return " | ".join(partes)


def detalle(lev: Levantamiento, zona: ZoneInfo) -> list[tuple[str, str]]:
    """Pares [campo, valor] del levantamiento, para la página y la hoja del caso."""
    r = lev.respuestas or {}
    inicio = lev.inicio if lev.inicio.tzinfo else lev.inicio.replace(tzinfo=UTC)
    pares = [
        ("ID de caso", lev.id_caso),
        ("Fecha y hora", f"{inicio.astimezone(zona):%d-%m-%Y %H:%M}"),
        ("Técnico", lev.tecnico),
        ("Ticket", lev.ticket),
        ("Tipo de ticket", r.get("tipo_ticket", "")),
        ("Cliente", lev.cliente),
        ("Local", lev.local),
        ("Identificación en el local", r.get("identificacion", "")),
        ("Ubicación", texto_ubicacion(r)),
        ("Equipo", unir([NOMBRE_FAMILIA.get(r.get("P01", ""), ""), r.get("marca", ""), texto_modelo(r)])),
        ("Color de perfil", unir([r.get("color", ""), r.get("color_otro", "")])),
        ("Kit de la empresa", r.get("kit", "")),
        ("¿Es garantía?", unir([r.get("garantia", ""), r.get("garantia_ticket", "")])),
        ("Síntoma", texto_sintoma(r)),
        ("Desde cuándo", r.get("P03", "")),
        ("Frecuencia", r.get("P04", "")),
        ("Evento previo", ", ".join(r.get("P05", []))),
        ("Riesgo inmediato", r.get("P06", "")),
        ("Zona señalizada", r.get("P07", "")),
        ("Falla reproducida", r.get("P08", "")),
        ("Mediciones", texto_mediciones(r)),
        ("Bloque localizado", lev.bloque),
        ("Bloque calculado", lev.bloque_calculado),
        ("Falla encontrada", texto_falla(r)),
        ("Causa probable", r.get("P17", "")),
        ("Repuestos", "; ".join(f"{texto_repuesto(p)} x{p['cantidad']}" for p in r.get("repuestos", []))),
        ("Servicios", "; ".join(r.get("servicios", []))),
        ("Acción realizada", r.get("accion", "")),
        ("Verificación", r.get("verificacion", "")),
        ("Resultado", unir([lev.resultado, lev.estado])),
        ("Estado al salir", lev.estado_salida),
        ("Horario de ejecución posible", r.get("horario", "")),
        ("Hora de llegada", lev.hora_llegada),
        ("Hora de salida", lev.hora_salida),
        ("Tiempo total", f"{lev.minutos} min"),
        ("Doble chequeo", lev.doble_chequeo),
        ("Observaciones del caso", r.get("observaciones", "")),
        ("Fotos", str(len(lev.fotos))),
    ]
    return [(k, v) for k, v in pares if v not in ("", None)]


def hoja_caso(sesion: Session, lev: Levantamiento, ruta_plantilla: Path, zona: ZoneInfo) -> bytes:
    """Hoja del caso: la orden de trabajo con los datos del levantamiento y una
    segunda pestaña con el detalle y las fotos."""
    r = lev.respuestas or {}
    orden = _ultima_orden(sesion, lev.ticket)
    local = sesion.get(Local, lev.numero_local) if lev.numero_local else None
    if local and local.completo:
        nombre_local = f"{local.formato} {local.nombre} L-{local.numero}".strip()
        direccion = local.direccion
    else:
        nombre_local = lev.local
        direccion = r.get("R03_dir") or (orden.direccion if orden else "")
    materiales = [(texto_repuesto(p), p["cantidad"]) for p in r.get("repuestos", [])]
    if len(materiales) > plantilla.MAX_MATERIALES:
        resto = len(materiales) - plantilla.MAX_MATERIALES + 1
        materiales = materiales[: plantilla.MAX_MATERIALES - 1]
        materiales.append((f"Y {resto} ítems más: ver pestaña Levantamiento", ""))
    inicio = (lev.inicio if lev.inicio.tzinfo else lev.inicio.replace(tzinfo=UTC)).astimezone(zona)
    fecha: date = inicio.date()
    prioridad = orden.prioridad if orden and orden.prioridad else ""
    if not prioridad and r.get("tipo_ticket") in ("Emergencia", "Normal", "Activo"):
        prioridad = r["tipo_ticket"]
    contenido = plantilla.llenar_orden(
        ruta_plantilla,
        {
            "correlativo": orden.correlativo if orden else "",
            "local": nombre_local,
            "prioridad": prioridad,
            "direccion": direccion,
            "ticket": lev.ticket,
            "hora_entrada": _hora(lev.hora_llegada),
            "hora_salida": _hora(lev.hora_salida),
            "fecha_inicio": fecha,
            "fecha_termino": fecha,
            "motivo": motivo_solicitud(orden, r),
            "trabajo": lineas_trabajo(r, lev.bloque, lev.estado),
            "sector": unir([texto_ubicacion(r), f"Estado al salir: {lev.estado_salida}" if lev.estado_salida else ""]),
            "materiales": materiales,
            "tecnicos": 1,
            "horas": max(0.5, round(lev.minutos / 30) / 2),
        },
    )
    wb = load_workbook(BytesIO(contenido))
    hoja = wb.create_sheet("Levantamiento")
    hoja.column_dimensions["A"].width = 30
    hoja.column_dimensions["B"].width = 80
    fila = 1
    for campo, valor in detalle(lev, zona):
        hoja.cell(fila, 1, campo).font = Font(bold=True)
        celda = hoja.cell(fila, 2, valor)
        celda.number_format = "@"
        celda.alignment = Alignment(wrap_text=True, vertical="top")
        fila += 1
    fila += 1
    for col, titulo in enumerate(["N°", "Descripción", "Archivo"], start=1):
        hoja.cell(fila, col, titulo).font = Font(bold=True)
    for foto in lev.fotos:
        fila += 1
        hoja.cell(fila, 1, foto.n)
        hoja.cell(fila, 2, foto.descripcion)
        hoja.cell(fila, 3, Path(foto.archivo).name)
    salida = BytesIO()
    wb.save(salida)
    return salida.getvalue()


def nombre_hoja_caso(lev: Levantamiento) -> str:
    return re.sub(r"[^\w\- ]", "", f"Levantamiento {lev.ticket} {lev.id_caso}").strip() + ".xlsx"


def ruta_foto(fotos_path: Path, foto: FotoLevantamiento) -> Path:
    """Ruta en disco de la foto, sin salir de FOTOS_PATH."""
    base = fotos_path.resolve()
    ruta = (base / foto.archivo).resolve()
    if not ruta.is_relative_to(base):
        raise ErrorLevantamiento("Ruta de foto no válida.")
    return ruta
