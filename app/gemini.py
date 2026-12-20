"""Lectura de foto o captura del aviso con la API de Gemini.

Devuelve el texto en el mismo formato del portal, para que pase por el mismo
lector que el texto pegado. Reintenta ante 429, 500 y 503 y, si el modelo
principal sigue saturado, prueba el siguiente. El cupo diario gratis se
detecta y se informa con un mensaje claro.
"""

from __future__ import annotations

import base64
import json
import re
import time
from collections.abc import Callable

import httpx

from .parser import a_texto_crudo

URL_BASE = "https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"
MODELOS = ["gemini-flash-latest", "gemini-flash-lite-latest"]
ESPERAS_S = [2, 5, 10]
MAX_ESPERA_S = 20
MAX_BYTES_IMAGEN = 8 * 1024 * 1024

PROMPT = """Lee la imagen de una orden de trabajo de un portal de proveedores y devuelve SOLO un arreglo JSON, con un objeto por orden visible. Cada objeto tiene estas claves de texto:
"ticket": número de "N° de Orden Proveedor" (solo dígitos),
"prioridad": valor de "Prioridad de la orden",
"motivo": valor de "Motivo de la prioridad",
"numeroLocal": valor de "N° Local" tal como aparece, solo el número,
"nombreLocal": valor de "Nombre de Local",
"direccion": valor de "Dirección",
"observaciones": texto completo de "Observaciones", incluyendo Problema, Ubicación / Sector y Tipo de activo.
Copia el texto exactamente como se ve. No inventes ni corrijas datos. Si un campo no se ve, usa "". Ignora contacto, teléfono y caso."""


class ErrorGemini(RuntimeError):
    pass


def _info_error(texto: str) -> tuple[str, bool, float]:
    """Mensaje, si el límite es diario y cuántos segundos esperar."""
    mensaje, diario, espera = texto[:200], False, 0.0
    try:
        err = json.loads(texto).get("error", {})
        mensaje = str(err.get("message", mensaje)).split("\n")[0][:200]
        for det in err.get("details", []):
            for v in det.get("violations", []):
                if re.search("PerDay", str(v.get("quotaId", "")), re.I):
                    diario = True
            m = re.fullmatch(r"([\d.]+)s", str(det.get("retryDelay", "")))
            if m:
                espera = float(m.group(1))
    except (ValueError, AttributeError):
        pass
    return mensaje, diario, espera


def llamar(
    clave: str,
    cuerpo: dict,
    cliente: httpx.Client | None = None,
    dormir: Callable[[float], None] = time.sleep,
) -> dict:
    cliente = cliente or httpx.Client(timeout=60)
    ultimo = ""
    sin_cupo_diario = 0
    for modelo in MODELOS:
        for intento in range(len(ESPERAS_S) + 1):
            resp = cliente.post(URL_BASE.format(modelo=modelo), json=cuerpo, headers={"x-goog-api-key": clave})
            if resp.status_code == 200:
                return resp.json()
            mensaje, diario, espera = _info_error(resp.text)
            ultimo = f"Gemini respondió {resp.status_code} ({modelo}): {mensaje}"
            if resp.status_code not in (429, 500, 503):
                raise ErrorGemini(ultimo)
            if resp.status_code == 429 and diario:
                sin_cupo_diario += 1
                break
            if intento < len(ESPERAS_S):
                dormir(espera if 0 < espera <= MAX_ESPERA_S else ESPERAS_S[intento])
    if sin_cupo_diario == len(MODELOS):
        raise ErrorGemini(
            "Se terminó el cupo diario gratis de Gemini. Mientras tanto, pega el texto del aviso en el cuadro."
        )
    raise ErrorGemini(ultimo + " Intenta de nuevo en unos minutos.")


def extraer_desde_imagen(
    clave: str,
    imagen: bytes,
    mime: str = "image/jpeg",
    cliente: httpx.Client | None = None,
    dormir: Callable[[float], None] = time.sleep,
) -> str:
    if not clave:
        raise ErrorGemini("Falta GEMINI_API_KEY en el archivo .env.")
    if not imagen:
        raise ErrorGemini("No llegó la imagen.")
    if len(imagen) > MAX_BYTES_IMAGEN:
        raise ErrorGemini("La imagen pesa más de 8 MB.")
    if not mime.startswith("image/"):
        raise ErrorGemini("El archivo no es una imagen.")
    cuerpo = {
        "contents": [
            {
                "parts": [
                    {"text": PROMPT},
                    {"inline_data": {"mime_type": mime, "data": base64.b64encode(imagen).decode()}},
                ]
            }
        ],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0},
    }
    data = llamar(clave, cuerpo, cliente, dormir)
    partes = ((data.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
    salida = "".join(p.get("text", "") for p in partes)
    try:
        lista = json.loads(salida)
    except ValueError as err:
        raise ErrorGemini("No pude interpretar la respuesta de Gemini.") from err
    if not isinstance(lista, list):
        lista = [lista]
    if not lista:
        raise ErrorGemini("No encontré órdenes en la imagen.")
    return "\n\n".join(a_texto_crudo(x) for x in lista if isinstance(x, dict))
