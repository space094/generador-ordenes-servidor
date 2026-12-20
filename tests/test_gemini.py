import json

import httpx
import pytest

from app import gemini
from app.parser import parsear_avisos

RESPUESTA_OK = {
    "candidates": [
        {
            "content": {
                "parts": [
                    {
                        "text": json.dumps(
                            [
                                {
                                    "ticket": "70000005",
                                    "prioridad": "Normal",
                                    "motivo": "X - Puertas Automáticas",
                                    "numeroLocal": "103",
                                    "nombreLocal": "Plaza Sur",
                                    "direccion": "Pasaje 88",
                                    "observaciones": "Problema: Hoja descuadrada | Ubicación / Sector: Acceso",
                                }
                            ]
                        )
                    }
                ]
            }
        }
    ]
}


def cliente_falso(respuestas):
    llamadas = []
    cola = iter(respuestas)

    def manejar(request: httpx.Request):
        llamadas.append(request)
        codigo, cuerpo = next(cola)
        return httpx.Response(codigo, json=cuerpo)

    return httpx.Client(transport=httpx.MockTransport(manejar)), llamadas


def test_lee_la_imagen_y_arma_texto_del_portal():
    cliente, llamadas = cliente_falso([(200, RESPUESTA_OK)])
    texto = gemini.extraer_desde_imagen("clave", b"\x89PNG...", "image/png", cliente=cliente)
    [a] = parsear_avisos(texto)
    assert (a.ticket, a.numero_local, a.sector) == ("70000005", "103", "Acceso")
    assert llamadas[0].headers["x-goog-api-key"] == "clave"


def test_reintenta_y_cambia_de_modelo():
    saturado = (503, {"error": {"message": "overloaded"}})
    cliente, llamadas = cliente_falso([saturado] * 4 + [(200, RESPUESTA_OK)])
    esperas = []
    gemini.extraer_desde_imagen("clave", b"img", cliente=cliente, dormir=esperas.append)
    assert esperas == [2, 5, 10]
    assert gemini.MODELOS[1] in str(llamadas[-1].url)


def test_respeta_retry_delay():
    limite = (429, {"error": {"message": "rate", "details": [{"retryDelay": "7s"}]}})
    cliente, _ = cliente_falso([limite, (200, RESPUESTA_OK)])
    esperas = []
    gemini.extraer_desde_imagen("clave", b"img", cliente=cliente, dormir=esperas.append)
    assert esperas == [7.0]


def test_cupo_diario_agotado():
    diario = (
        429,
        {
            "error": {
                "message": "quota",
                "details": [{"violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]}],
            }
        },
    )
    cliente, llamadas = cliente_falso([diario, diario])
    with pytest.raises(gemini.ErrorGemini, match="cupo diario"):
        gemini.extraer_desde_imagen("clave", b"img", cliente=cliente, dormir=lambda s: None)
    assert len(llamadas) == 2


def test_error_no_reintentable():
    cliente, llamadas = cliente_falso([(400, {"error": {"message": "bad request"}})])
    with pytest.raises(gemini.ErrorGemini, match="400"):
        gemini.extraer_desde_imagen("clave", b"img", cliente=cliente)
    assert len(llamadas) == 1


@pytest.mark.parametrize(
    "clave,imagen,mime,mensaje",
    [
        ("", b"x", "image/png", "GEMINI_API_KEY"),
        ("k", b"", "image/png", "No llegó"),
        ("k", b"x", "application/pdf", "no es una imagen"),
        ("k", b"x" * (gemini.MAX_BYTES_IMAGEN + 1), "image/png", "8 MB"),
    ],
)
def test_validaciones(clave, imagen, mime, mensaje):
    with pytest.raises(gemini.ErrorGemini, match=mensaje):
        gemini.extraer_desde_imagen(clave, imagen, mime)


def test_respuesta_que_no_es_json():
    malo = {"candidates": [{"content": {"parts": [{"text": "no es json"}]}}]}
    cliente, _ = cliente_falso([(200, malo)])
    with pytest.raises(gemini.ErrorGemini, match="interpretar"):
        gemini.extraer_desde_imagen("clave", b"img", cliente=cliente)
