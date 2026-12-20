from io import BytesIO

import pytest
from openpyxl import load_workbook

from app.config import Config
from app.main import create_app

from .conftest import AVISO_1


def test_salud(cliente):
    assert cliente.get("/salud").json() == {"estado": "ok"}


def test_inicio_sin_sesion_redirige(cliente):
    r = cliente.get("/", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login"


def test_api_sin_sesion_es_401(cliente):
    r = cliente.post("/api/previsualizar", json={"texto": AVISO_1}, headers={"X-Solicitud": "pagina"})
    assert r.status_code == 401


def test_login_incorrecto(cliente):
    r = cliente.post("/login", data={"usuario": "admin", "clave": "mala"})
    assert r.status_code == 401
    assert "incorrectos" in r.text


def test_login_bloquea_tras_varios_intentos(cliente):
    for _ in range(5):
        cliente.post("/login", data={"usuario": "admin", "clave": "mala"})
    r = cliente.post("/login", data={"usuario": "admin", "clave": "clave-de-prueba-123"})
    assert r.status_code == 429


def test_sin_cabecera_de_la_pagina_es_403(cliente_con_sesion):
    del cliente_con_sesion.headers["X-Solicitud"]
    r = cliente_con_sesion.post("/api/previsualizar", json={"texto": AVISO_1})
    assert r.status_code == 403


def test_flujo_completo(cliente_con_sesion):
    c = cliente_con_sesion
    assert "Nueva orden" in c.get("/").text

    [p] = c.post("/api/previsualizar", json={"texto": AVISO_1}).json()
    assert p["local"] == "TIENDA Centro L-0101"

    [r] = c.post("/api/ordenes", json={"texto": AVISO_1}).json()
    assert r["duplicado"] is False

    [d] = c.post("/api/ordenes", json={"texto": AVISO_1}).json()
    assert d["duplicado"] is True

    r2 = c.post(
        "/api/ordenes/70000001/completar",
        json={
            "hora_entrada": "09:00",
            "hora_salida": "10:30",
            "fecha_inicio": "2026-12-05",
            "tecnicos": 1,
            "materiales": ["Felpa x 2", ""],
        },
    ).json()
    assert r2["cambios"] == ["Horario", "Materiales (1)", "Mano de obra"]

    lista = c.get("/api/ordenes").json()
    assert [o["ticket"] for o in lista] == ["70000001"]

    excel = c.get(f"/api/ordenes/{r['id']}/excel")
    assert excel.status_code == 200
    assert "70000001 Centro" in excel.headers["content-disposition"]
    ws = load_workbook(BytesIO(excel.content)).active
    assert ws["G28"].value == 1.5


def test_errores_legibles(cliente_con_sesion):
    r = cliente_con_sesion.post("/api/previsualizar", json={"texto": "nada"})
    assert r.status_code == 400 and "N° de Orden Proveedor" in r.json()["detail"]
    r = cliente_con_sesion.post("/api/ordenes/123/completar", json={"hora_entrada": "99:99"})
    assert r.status_code == 400 and "HH:MM" in r.json()["detail"]
    assert cliente_con_sesion.get("/api/ordenes/999/excel").status_code == 404


def test_imagen_sin_clave_de_gemini(cliente_con_sesion):
    r = cliente_con_sesion.post("/api/imagen", files={"foto": ("a.png", b"\x89PNG", "image/png")})
    assert r.status_code == 502 and "GEMINI_API_KEY" in r.json()["detail"]


def test_clave_de_sesion_corta_no_arranca(config):
    corta = Config(**{**config.__dict__, "clave_sesion": "corta"})
    with pytest.raises(RuntimeError, match="CLAVE_SESION"):
        create_app(corta)


def test_logout(cliente_con_sesion):
    cliente_con_sesion.post("/logout")
    assert cliente_con_sesion.get("/", follow_redirects=False).status_code == 303
