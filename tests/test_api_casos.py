"""API y páginas del menú de inicio, Seguimiento y la app de levantamiento."""

import json
from io import BytesIO

from openpyxl import load_workbook

from .conftest import AVISO_1, JPG, PNG, respuestas_completas


def subir(c, r=None, fotos=None, descripciones=None):
    fotos = fotos if fotos is not None else [JPG] * 5 + [PNG]
    descripciones = descripciones if descripciones is not None else [f"Foto {i + 1}" for i in range(len(fotos))]
    return c.post(
        "/api/levantamientos",
        data={"datos": json.dumps(r or respuestas_completas()), "descripciones": descripciones},
        files=[("fotos", (f"f{i}.jpg", d, "image/jpeg")) for i, d in enumerate(fotos)],
    )


def test_menu_de_inicio(cliente_con_sesion):
    html = cliente_con_sesion.get("/").text
    for texto in ["Nueva orden", 'href="/levantamiento"', "Hoja final", "Seguimiento", "Historial de órdenes"]:
        assert texto in html
    assert "<option>Subido y archivado</option>" in html


def test_paginas_piden_sesion(cliente):
    for ruta in ["/levantamiento", "/levantamientos/1"]:
        r = cliente.get(ruta, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/login"
    for ruta in ["/api/seguimiento", "/api/levantamiento/contexto", "/api/levantamientos", "/api/fotos/1"]:
        assert cliente.get(ruta).status_code == 401


def test_pagina_de_levantamiento(cliente_con_sesion):
    html = cliente_con_sesion.get("/levantamiento").text
    assert "Levantamiento técnico" in html and "/static/levantamiento.js" in html
    js = cliente_con_sesion.get("/static/levantamiento.js")
    assert js.status_code == 200 and "/api/levantamientos" in js.text


def test_seguimiento_por_api(cliente_con_sesion):
    c = cliente_con_sesion
    c.post("/api/ordenes", json={"texto": AVISO_1})
    r = c.get("/api/seguimiento").json()
    assert r["abiertos"] == 1 and r["casos"][0]["etapa"] == "Aviso recibido"
    r = c.post("/api/seguimiento", json={"ticket": "70000001", "etapa": "Dupla enviada", "nota": "Dupla 1"}).json()
    assert r["caso"]["etapa"] == "Dupla enviada" and r["caso"]["sugerida"] == "Levantamiento hecho"
    assert c.get("/api/seguimiento?filtro=centro").json()["total"] == 1
    assert c.get("/api/seguimiento?filtro=otro").json()["total"] == 0


def test_seguimiento_errores(cliente_con_sesion):
    r = cliente_con_sesion.post("/api/seguimiento", json={"ticket": "1", "etapa": "Aviso recibido"})
    assert r.status_code == 400 and "No encontré el ticket" in r.json()["detail"]
    del cliente_con_sesion.headers["X-Solicitud"]
    r = cliente_con_sesion.post("/api/seguimiento", json={"ticket": "1", "etapa": "Aviso recibido"})
    assert r.status_code == 403


def test_levantamiento_de_punta_a_punta(cliente_con_sesion):
    c = cliente_con_sesion
    c.post("/api/ordenes", json={"texto": AVISO_1})

    ctx = c.get("/api/levantamiento/contexto").json()
    assert ctx["usuario"] == "admin" and ctx["ticket_prefijo"] == "7000" and ctx["locales"]
    t = c.get("/api/levantamiento/ticket?ticket=7000-0001").json()
    assert t["orden"]["correlativo"] and t["local"]["n"] == "101"

    r = subir(c)
    assert r.status_code == 200, r.text
    lev = r.json()
    assert lev["fotos"] == 6 and lev["doble_chequeo"] == "Local coincide con la orden"

    assert c.get("/api/levantamiento/recientes?local=101").json()[0]["id_caso"] == lev["id_caso"]
    [fila] = c.get("/api/levantamientos?ticket=70000001").json()
    assert fila["id_caso"] == lev["id_caso"] and fila["fotos"] == 6

    caso = c.get("/api/seguimiento").json()["casos"][0]
    assert caso["etapa"] == "Levantamiento hecho" and caso["levantamientos"][0]["id"] == lev["id"]

    pagina = c.get(f"/levantamientos/{lev['id']}").text
    assert lev["id_caso"] in pagina and "Bloque localizado" in pagina and "/api/fotos/" in pagina

    foto = c.get("/api/fotos/1")
    assert foto.status_code == 200 and foto.headers["content-type"] == "image/jpeg" and foto.content == JPG
    assert c.get("/api/fotos/6").headers["content-type"] == "image/png"

    excel = c.get(f"/api/levantamientos/{lev['id']}/excel")
    assert excel.status_code == 200 and f"Levantamiento 70000001 {lev['id_caso']}" in excel.headers["content-disposition"]
    assert "Levantamiento" in load_workbook(BytesIO(excel.content)).sheetnames


def test_levantamiento_errores(cliente_con_sesion):
    c = cliente_con_sesion
    r = subir(c, fotos=[JPG] * 3)
    assert r.status_code == 400 and "mínimo 6 fotos" in r.json()["detail"]
    r = subir(c, descripciones=["solo una"])
    assert r.status_code == 400 and "su descripción" in r.json()["detail"]
    r = c.post("/api/levantamientos", data={"datos": "no es json"})
    assert r.status_code == 400 and "formato esperado" in r.json()["detail"]
    assert c.get("/api/levantamientos/99/excel").status_code == 404
    assert c.get("/api/fotos/99").status_code == 404
    assert c.get("/levantamientos/99").status_code == 404


def test_levantamiento_sin_cabecera_de_la_pagina(cliente_con_sesion):
    del cliente_con_sesion.headers["X-Solicitud"]
    assert subir(cliente_con_sesion).status_code == 403
