"""Lectura del texto del aviso.

Convierte el texto copiado del portal de proveedores (o el que arma Gemini a
partir de una foto) en datos ordenados. Es la traducción directa de las
funciones parsearTickets_, parsearObservaciones_ y armarMotivo_ de la versión
Apps Script, sin dependencias de Google.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, time

MAX_MOTIVO = 220  # caracteres que caben en la celda del motivo

# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------


def normalizar_id(valor: object) -> str:
    """'0042 ' -> '42' y '7000 0001' -> '70000001'. Sirve para comparar tickets y
    números de local. Si el valor solo tiene dígitos, espacios, puntos y guiones,
    se quitan los separadores (misma regla que la app de levantamiento)."""
    texto = "" if valor is None else str(valor).strip()
    if re.fullmatch(r"[\d\s.\-]+", texto):
        texto = re.sub(r"[\s.\-]", "", texto)
    return re.sub(r"^0+(?=\d)", "", texto)


def clave(texto: object) -> str:
    """Clave para comparar textos: mayúsculas, sin tildes ni espacios dobles."""
    s = unicodedata.normalize("NFD", str(texto or "").upper())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", s).strip()


def a_numero(texto: object) -> float | str:
    if isinstance(texto, (int, float)):
        return texto
    try:
        return float(str(texto or "").replace(",", "."))
    except ValueError:
        return ""


def parsear_hora(texto: object) -> time | None:
    m = re.search(r"(\d{1,2})[:.](\d{2})", str(texto or ""))
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        return None
    return time(int(m.group(1)), int(m.group(2)))


def parsear_fecha(texto: object) -> date | None:
    m = re.search(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{2,4})", str(texto or ""))
    if not m:
        return None
    dia, mes, anio = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if anio < 100:
        anio += 2000
    try:
        return date(anio, mes, dia)
    except ValueError:
        return None


def parsear_material(texto: str) -> tuple[str, float | str]:
    """'Perno anclaje x 8' -> ('Perno anclaje', 8.0). 'Tubo 20x20' queda entero."""
    m = re.match(r"^(.*\S)\s+[x×]\s*(\d+(?:[.,]\d+)?)\s*$", str(texto), re.IGNORECASE)
    if m:
        return m.group(1).strip(), a_numero(m.group(2))
    return str(texto).strip(), ""


# ---------------------------------------------------------------------------
# Observaciones
# ---------------------------------------------------------------------------

PARTES_OBS = [
    ("problema", re.compile(r"^Problema\s*:", re.I)),
    ("causa", re.compile(r"^(?:Causa(?:\s*aparente)?|Motivo)\s*:", re.I)),
    ("ubicacion", re.compile(r"^(?:Ubicaci[oó]n\s*/\s*Sector|Ubicaci[oó]n|Sector)\s*:", re.I)),
    ("tipo_activo", re.compile(r"^(?:Tipo\s*de\s*activo|Activo)\s*:", re.I)),
    # también "Dato n/a" de capturas cortadas
    ("datos_activo", re.compile(r"^(?:Datos?\s*del\s*activo|Datos?)\s*(?::|(?=\s+n/?a$))", re.I)),
    ("_ignorar", re.compile(r"^(?:Tag\s*ID|Marca|Modelo|Serie)\s*:", re.I)),
]
ORDEN_PARTES = ["problema", "causa", "ubicacion", "tipo_activo", "datos_activo"]
CONTACTO_EN_TEXTO = re.compile(
    r"\s*\|?\s*\b(?:Solicitante|Contacto|Tel[eé]fono|Cargo|E-?mail|Correo)\s*:[\s\S]*$", re.I
)
VALOR_VACIO = re.compile(
    r"^(?:n/?a|na|x|0|-+|no aplica[n]?|sin informaci[oó]n|sin causa aparente|"
    r"no informa|no determinado)\.?$",
    re.I,
)


def quitar_contacto(texto: str) -> str:
    """Quita solicitante, teléfono, cargo y correo del final del texto."""
    return CONTACTO_EN_TEXTO.sub("", str(texto or "")).strip()


def parsear_observaciones(texto: str) -> dict[str, str]:
    """Lee Observaciones con etiquetas o separadas por '|' en el orden
    problema, causa, ubicación, tipo de activo y datos del activo."""
    partes: dict[str, str] = {}
    limpio = re.sub(r"\r?\n", " | ", quitar_contacto(texto))
    piezas = [re.sub(r"\s+", " ", p).strip() for p in limpio.split("|")]
    for pieza in filter(None, piezas):
        nombre, valor = "", pieza
        for candidato, patron in PARTES_OBS:
            m = patron.match(pieza)
            if m:
                nombre, valor = candidato, pieza[m.end() :].strip()
                break
        if nombre == "_ignorar":
            continue
        if not nombre:
            libres = [c for c in ORDEN_PARTES if c not in partes]
            if not libres:
                continue
            nombre = libres[0]
        if partes.get(nombre):
            partes[nombre] += " " + valor
        else:
            partes[nombre] = valor
    if partes.get("problema"):
        partes["problema"] = re.sub(r"^\(?\d{1,2}:\d{2}\)?\s*[-–]?\s*", "", partes["problema"])
    for c in ORDEN_PARTES:
        partes[c] = str(partes.get(c, "")).strip()
        if VALOR_VACIO.match(partes[c]):
            partes[c] = ""
    return partes


# ---------------------------------------------------------------------------
# Motivo
# ---------------------------------------------------------------------------


def tipo_corto(motivo_prioridad: str) -> str:
    """'Solicitudes - Equipamiento - Puertas Automáticas' -> 'Puertas Automáticas'."""
    trozos = [s.strip() for s in re.split(r"\s+-\s+", str(motivo_prioridad or "")) if s.strip()]
    return trozos[-1] if trozos else ""


def recortar(texto: str, maximo: int) -> str:
    if len(texto) <= maximo:
        return texto
    corte = texto[: maximo - 1]
    espacio = corte.rfind(" ")
    if espacio > maximo * 0.6:
        corte = corte[:espacio]
    return re.sub(r"[\s,;|—-]+$", "", corte) + "…"


def armar_motivo(motivo_prioridad: str, observaciones: str) -> str:
    """Motivo = tipo — problema | Causa: causa. El sector va en su propia celda."""
    p = parsear_observaciones(observaciones)
    base = " — ".join(filter(None, [tipo_corto(motivo_prioridad), p["problema"]]))
    texto = " | ".join(filter(None, [base, f"Causa: {p['causa']}" if p["causa"] else ""]))
    return recortar(texto, MAX_MOTIVO)


# ---------------------------------------------------------------------------
# Texto en crudo -> avisos
# ---------------------------------------------------------------------------

ETIQUETAS = [
    ("ticket", r"N[°ºo]\s*de\s*Orden\s*Proveedor"),
    ("prioridad", r"Prioridad\s*de\s*la\s*orden"),
    ("motivo_prioridad", r"Motivo\s*de\s*la\s*prioridad"),
    ("_proveedor", r"Nombre\s*Proveedor"),
    ("_contacto", r"Contacto"),
    ("_telefono", r"Tel[eé]fono"),
    ("_solicitante", r"Solicitante"),
    ("_correo", r"E-?mail|Correo"),
    ("_marca", r"Marca"),
    ("_modelo", r"Modelo"),
    ("_serie", r"Serie"),
    ("numero_local", r"N[°ºo]\s*Local"),
    ("nombre_local", r"Nombre\s*de\s*Local"),
    ("direccion", r"Direcci[oó]n"),
    ("observaciones", r"Observaciones"),
    ("_caso", r"Caso\s*\(Ticket\)"),
]
_PATRON_ETIQUETAS = re.compile(
    "|".join(f"(?P<{n.lstrip('_') + ('_x' if n.startswith('_') else '')}>(?:{p})\\s*:)" for n, p in ETIQUETAS),
    re.I,
)


@dataclass
class Aviso:
    """Un aviso (ticket) leído del texto del portal."""

    ticket: str
    prioridad: str = ""
    motivo_prioridad: str = ""
    numero_local: str = ""
    nombre_local: str = ""
    direccion: str = ""
    observaciones: str = ""
    sector: str = ""
    materiales: list[tuple[str, float | str]] = field(default_factory=list)

    @property
    def motivo(self) -> str:
        return armar_motivo(self.motivo_prioridad, self.observaciones)


def _limpiar_valor(s: str) -> str:
    return re.sub(r"^[\s|]+|[\s|]+$", "", re.sub(r"\s+", " ", s)).strip()


def _nombre_grupo(m: re.Match) -> str:
    nombre = m.lastgroup or ""
    return "_" + nombre[:-2] if nombre.endswith("_x") else nombre


def parsear_avisos(texto: str) -> list[Aviso]:
    """Lee uno o varios avisos del texto pegado. Cada aviso empieza en
    'N° de Orden Proveedor:'. Las etiquetas con guion bajo se descartan
    (contacto, teléfono, correo, marca, etc.)."""
    t = str(texto or "").replace("\u00a0", " ")
    hallazgos = list(_PATRON_ETIQUETAS.finditer(t))
    avisos: list[Aviso] = []
    actual: Aviso | None = None
    for i, m in enumerate(hallazgos):
        fin_valor = hallazgos[i + 1].start() if i + 1 < len(hallazgos) else len(t)
        valor = _limpiar_valor(t[m.end() : fin_valor])
        nombre = _nombre_grupo(m)
        if nombre == "ticket":
            actual = Aviso(ticket=valor)
            avisos.append(actual)
        elif actual is not None and not nombre.startswith("_"):
            setattr(actual, nombre, valor)
    for a in avisos:
        a.numero_local = a.numero_local.strip()
        a.observaciones = quitar_contacto(a.observaciones)
        a.sector = parsear_observaciones(a.observaciones)["ubicacion"]
    return avisos


def a_texto_crudo(datos: dict) -> str:
    """Arma el texto en formato del portal a partir de un dict (lo que devuelve Gemini)."""
    campos = [
        ("N° de Orden Proveedor", datos.get("ticket")),
        ("Prioridad de la orden", datos.get("prioridad")),
        ("Motivo de la prioridad", datos.get("motivo")),
        ("N° Local", datos.get("numeroLocal")),
        ("Nombre de Local", datos.get("nombreLocal")),
        ("Dirección", datos.get("direccion")),
        ("Observaciones", datos.get("observaciones")),
    ]
    lineas = []
    for etiqueta, valor in campos:
        texto = str(valor if valor is not None else "")
        # Los saltos de línea separan partes de las observaciones: se conservan como "|"
        texto = re.sub(r"\s*\r?\n\s*", " | ", texto.strip())
        lineas.append(f"{etiqueta}: {re.sub(r'[ \t]+', ' ', texto).strip()}")
    return "\n".join(lineas)
