"""Plantilla de la orden de trabajo (Excel) y su llenado con openpyxl.

La plantilla incluida es genérica: se arma con `crear_plantilla()` y usa las
mismas celdas que la plantilla de la versión Apps Script, así que cualquier
plantilla propia con ese mapa de celdas funciona sin tocar el código
(variable PLANTILLA_PATH).
"""

from __future__ import annotations

from datetime import date, time
from io import BytesIO
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

NOMBRE_HOJA = "Orden de trabajo de servicio"

CELDA = {
    "correlativo": "G8",
    "local": "C9",
    "prioridad": "F9",
    "direccion": "C10",
    "ticket": "F10",
    "turno": "F11",
    "hora_entrada": "C12",
    "hora_salida": "F12",
    "fecha_inicio": "C13",
    "fecha_termino": "F13",
    "motivo": "C14",
    "trabajo": "C15",
    "sector": "C16",
}
FILA_MATERIAL, MAX_MATERIALES = 19, 7  # filas 19 a 25
FILA_TECNICO, MAX_TECNICOS = 28, 2  # filas 28 y 29

_FINO = Side(style="thin", color="808080")
_BORDE = Border(left=_FINO, right=_FINO, top=_FINO, bottom=_FINO)
_TITULO = PatternFill("solid", fgColor="1F4E78")
_ETIQUETA = PatternFill("solid", fgColor="DDEBF7")


def crear_plantilla(destino: Path) -> Path:
    """Crea la plantilla genérica de ejemplo (empresa ficticia)."""
    wb = Workbook()
    ws = wb.active
    ws.title = NOMBRE_HOJA
    for col, ancho in zip("ABCDEFG", [3, 20, 22, 16, 14, 22, 18], strict=True):
        ws.column_dimensions[col].width = ancho

    ws.merge_cells("B2:G3")
    ws["B2"] = "SERVICIOS TÉCNICOS DEMO SpA"
    ws["B2"].font = Font(size=16, bold=True, color="FFFFFF")
    ws["B2"].fill = _TITULO
    ws["B2"].alignment = Alignment(horizontal="center", vertical="center")
    ws.merge_cells("B4:G4")
    ws["B4"] = "Mantención de puertas automáticas y portillones · empresa ficticia de ejemplo"
    ws["B4"].alignment = Alignment(horizontal="center")
    ws.merge_cells("B6:G6")
    ws["B6"] = "ORDEN DE TRABAJO DE SERVICIO"
    ws["B6"].font = Font(size=13, bold=True)
    ws["B6"].alignment = Alignment(horizontal="center")

    ws["F8"] = "N° CORRELATIVO"
    pares = [
        (9, "LOCAL", "PRIORIDAD"),
        (10, "DIRECCIÓN", "N° TICKET"),
        (11, "", "TURNO"),
        (12, "HORA ENTRADA", "HORA SALIDA"),
        (13, "FECHA INICIO", "FECHA TÉRMINO"),
    ]
    for fila, izq, der in pares:
        if izq:
            ws[f"B{fila}"] = izq
        ws[f"E{fila}"] = der
        ws.merge_cells(f"C{fila}:D{fila}")
        ws.merge_cells(f"F{fila}:G{fila}")
    for fila, texto, alto in [(14, "MOTIVO", 48), (15, "TRABAJO REALIZADO", 90), (16, "SECTOR", 20)]:
        ws[f"B{fila}"] = texto
        ws.merge_cells(f"C{fila}:G{fila}")
        ws.row_dimensions[fila].height = alto
        ws[f"C{fila}"].alignment = Alignment(wrap_text=True, vertical="top")

    ws["B18"], ws["G18"] = "MATERIALES", "CANTIDAD"
    for i in range(MAX_MATERIALES):
        ws.merge_cells(f"B{FILA_MATERIAL + i}:F{FILA_MATERIAL + i}")
    ws["B27"], ws["E27"], ws["F27"], ws["G27"] = "MANO DE OBRA", "UNIDAD", "CANT.", "HORAS"
    for f in range(FILA_TECNICO, FILA_TECNICO + MAX_TECNICOS):
        ws.merge_cells(f"B{f}:D{f}")

    ws.merge_cells("B32:D32")
    ws.merge_cells("E32:G32")
    ws["B32"], ws["E32"] = "FIRMA TÉCNICO", "FIRMA Y TIMBRE CLIENTE"
    for c in ("B32", "E32"):
        ws[c].alignment = Alignment(horizontal="center")
        ws[c].border = Border(top=_FINO)

    for fila in list(range(8, 17)) + list(range(18, 26)) + list(range(27, 30)):
        for col in "BCDEFG":
            if fila == 8 and col in "BCDE":
                continue
            ws[f"{col}{fila}"].border = _BORDE
    for ref in ["F8", "B18", "G18", "B27", "E27", "F27", "G27"] + [
        f"{c}{f}" for f in range(9, 17) for c in "BE" if ws[f"{c}{f}"].value
    ]:
        ws[ref].fill = _ETIQUETA
        ws[ref].font = Font(bold=True, size=9)
        ws[ref].alignment = Alignment(vertical="center", wrap_text=True)
    ws.print_area = "A1:G33"
    ws.page_setup.orientation = "portrait"
    ws.page_setup.paperSize = ws.PAPERSIZE_LETTER
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.print_options.horizontalCentered = True
    ws.page_margins.left = ws.page_margins.right = 0.4

    destino.parent.mkdir(parents=True, exist_ok=True)
    wb.save(destino)
    return destino


def _hora(t: time | None) -> str:
    return f"{t:%H:%M} HRS" if t else ""


def _fecha(d: date | None) -> str:
    return f"{d:%d-%m-%Y}" if d else ""


def llenar_orden(plantilla: Path, datos: dict) -> bytes:
    """Llena una copia de la plantilla y devuelve el .xlsx en bytes.

    `datos` trae las claves de CELDA más `materiales` [(desc, cant)],
    `tecnicos` (int) y `horas` (float o '')."""
    wb = load_workbook(plantilla)
    ws = wb[NOMBRE_HOJA] if NOMBRE_HOJA in wb.sheetnames else wb.worksheets[0]

    textos = dict(datos)
    textos["hora_entrada"] = _hora(datos.get("hora_entrada"))
    textos["hora_salida"] = _hora(datos.get("hora_salida"))
    textos["fecha_inicio"] = _fecha(datos.get("fecha_inicio"))
    textos["fecha_termino"] = _fecha(datos.get("fecha_termino"))
    for campo, ref in CELDA.items():
        valor = textos.get(campo)
        if valor in (None, ""):
            continue
        celda = ws[ref]
        celda.value = str(valor)
        celda.number_format = "@"  # texto: evita que "05-12-2026" se lea como fecha
        if campo in ("motivo", "trabajo"):
            celda.alignment = Alignment(wrap_text=True, vertical="top")

    for i, (desc, cant) in enumerate(datos.get("materiales", [])[:MAX_MATERIALES]):
        ws[f"B{FILA_MATERIAL + i}"] = desc
        ws[f"G{FILA_MATERIAL + i}"] = cant if cant != "" else None

    for t in range(min(int(datos.get("tecnicos") or 0), MAX_TECNICOS)):
        f = FILA_TECNICO + t
        ws[f"B{f}"], ws[f"E{f}"], ws[f"F{f}"] = f"Técnico {t + 1}", "H/H", 1
        if datos.get("horas") not in (None, ""):
            ws[f"G{f}"] = datos["horas"]

    salida = BytesIO()
    wb.save(salida)
    return salida.getvalue()
