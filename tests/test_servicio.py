from datetime import UTC, date, datetime, time
from io import BytesIO
from zoneinfo import ZoneInfo

import pytest
from openpyxl import load_workbook

from app import servicio
from app.models import Solicitud
from app.plantilla import crear_plantilla
from app.servicio import DatosVisita, ErrorGenerador

from .conftest import AVISO_1, AVISO_2

ZONA = ZoneInfo("America/Santiago")


def test_previsualizar_usa_la_base_de_locales(sesion):
    [p] = servicio.previsualizar(sesion, AVISO_1)
    assert p["local"] == "TIENDA Centro L-0101"
    assert p["direccion"] == "Av. Siempre Viva 742 - Ciudad Ejemplo"
    assert p["avisos"] == []
    assert p["existente"] == ""


def test_previsualizar_local_nuevo_avisa(sesion):
    [p] = servicio.previsualizar(sesion, AVISO_2)
    assert p["local"] == "Local Nuevo L-999"
    assert any("no está en la base" in a for a in p["avisos"])


def test_local_sin_nombre_cuenta_como_no_encontrado(sesion):
    texto = AVISO_2.replace("N° Local: 999", "N° Local: 107")
    [p] = servicio.previsualizar(sesion, texto)
    assert any("sin nombre" in a for a in p["avisos"])
    assert p["local"] == "Local Nuevo L-107"


def test_direccion_vacia_en_la_base_usa_la_del_aviso(sesion):
    texto = AVISO_2.replace("N° Local: 999", "N° Local: 106")
    [p] = servicio.previsualizar(sesion, texto)
    assert p["local"] == "TIENDA Oriente L-106"
    assert p["direccion"] == "Calle Inventada 10"


def test_previsualizar_no_guarda(sesion):
    servicio.previsualizar(sesion, AVISO_1)
    assert sesion.query(Solicitud).count() == 0


def test_aviso_sin_ticket_es_error(sesion):
    with pytest.raises(ErrorGenerador):
        servicio.previsualizar(sesion, "Observaciones: algo")


def test_ticket_igual_al_local_avisa(sesion):
    texto = AVISO_1.replace("70000001", "101").replace("0101", "101")
    [p] = servicio.previsualizar(sesion, texto)
    assert any("no parece válido" in a for a in p["avisos"])


def test_crear_asigna_correlativos_del_dia(sesion):
    r = servicio.crear_ordenes(sesion, AVISO_1 + AVISO_2, "demo", ZONA)
    hoy = datetime.now(UTC).astimezone(ZONA).date()
    prefijo = f"{hoy:%d%m%Y}"
    assert [x["correlativo"] for x in r] == [f"{prefijo}-1", f"{prefijo}-2"]
    orden = sesion.get(Solicitud, r[1]["id"])
    assert orden.estado == servicio.ESTADO_LOCAL_NUEVO
    assert orden.creada_por == "demo"


def test_duplicado_no_se_crea_salvo_forzado(sesion):
    servicio.crear_ordenes(sesion, AVISO_1, "demo", ZONA)
    [r] = servicio.crear_ordenes(sesion, AVISO_1.replace("70000001", "070000001"), "demo", ZONA)
    assert r["duplicado"] is True
    [r] = servicio.crear_ordenes(sesion, AVISO_1, "demo", ZONA, forzar=["70000001"])
    assert r["duplicado"] is False
    assert sesion.query(Solicitud).count() == 2


def test_mismo_ticket_dos_veces_en_un_lote(sesion):
    r = servicio.crear_ordenes(sesion, AVISO_1 + AVISO_1, "demo", ZONA)
    assert [x["duplicado"] for x in r] == [False, True]


def test_ticket_invalido_no_se_guarda(sesion):
    [r] = servicio.crear_ordenes(sesion, AVISO_1.replace("70000001", "12"), "demo", ZONA)
    assert "error" in r
    assert sesion.query(Solicitud).count() == 0


def test_correlativo_ocupado_se_reintenta(sesion, monkeypatch):
    servicio.crear_ordenes(sesion, AVISO_1, "demo", ZONA)
    ocupado = sesion.query(Solicitud).one().correlativo
    llamadas = iter([ocupado])  # primer intento choca con el correlativo ya usado
    original = servicio.siguiente_correlativo
    monkeypatch.setattr(servicio, "siguiente_correlativo", lambda s, hoy: next(llamadas, None) or original(s, hoy))
    [r] = servicio.crear_ordenes(sesion, AVISO_2, "demo", ZONA)
    assert r["correlativo"] != ocupado


def test_completar_orden(sesion):
    servicio.crear_ordenes(sesion, AVISO_1, "demo", ZONA)
    r = servicio.completar_orden(
        sesion,
        "70000001",
        DatosVisita(
            hora_entrada=time(9, 0),
            hora_salida=time(11, 30),
            fecha_inicio=date(2026, 12, 5),
            tecnicos=2,
            resumen="Cambio de correa y ajuste",
            materiales=["Correa tracción x 1", "Perno x 4"],
        ),
    )
    assert r["cambios"] == ["Horario", "Trabajo", "Materiales (2)", "Mano de obra"]
    orden = servicio.buscar_orden(sesion, "70000001")
    assert servicio.calcular_horas(orden) == 2.5
    # Repetir un material no lo duplica
    r = servicio.completar_orden(sesion, "70000001", DatosVisita(materiales=["correa traccion x 2"]))
    assert r["cambios"] == []
    assert len(orden.materiales) == 2


def test_completar_avisa_horario_invertido(sesion):
    servicio.crear_ordenes(sesion, AVISO_1, "demo", ZONA)
    r = servicio.completar_orden(
        sesion,
        "70000001",
        DatosVisita(hora_entrada=time(22, 0), hora_salida=time(1, 0), fecha_inicio=date(2026, 12, 5), tecnicos=1),
    )
    assert any("revisa la fecha de término" in c for c in r["cambios"])
    r = servicio.completar_orden(sesion, "70000001", DatosVisita(fecha_termino=date(2026, 12, 6)))
    assert servicio.calcular_horas(servicio.buscar_orden(sesion, "70000001")) == 3.0


def test_completar_sin_espacio_para_materiales(sesion):
    servicio.crear_ordenes(sesion, AVISO_1, "demo", ZONA)
    r = servicio.completar_orden(sesion, "70000001", DatosVisita(materiales=[f"Material {i}" for i in range(9)]))
    assert "Sin espacio para 2 material(es)" in r["cambios"]


def test_completar_errores(sesion):
    with pytest.raises(ErrorGenerador, match="No ingresaste"):
        servicio.completar_orden(sesion, "70000001", DatosVisita())
    with pytest.raises(ErrorGenerador, match="No encontré"):
        servicio.completar_orden(sesion, "70000001", DatosVisita(tecnicos=1))


def test_excel_lleva_los_datos_en_sus_celdas(sesion, tmp_path):
    [r] = servicio.crear_ordenes(sesion, AVISO_1, "demo", ZONA)
    servicio.completar_orden(
        sesion,
        "70000001",
        DatosVisita(
            hora_entrada=time(9, 0),
            hora_salida=time(10, 0),
            fecha_inicio=date(2026, 12, 5),
            tecnicos=1,
            materiales=["Felpa x 2"],
        ),
    )
    orden = sesion.get(Solicitud, r["id"])
    contenido = servicio.generar_excel(sesion, orden, crear_plantilla(tmp_path / "p.xlsx"))
    ws = load_workbook(BytesIO(contenido)).active
    assert ws["G8"].value == r["correlativo"]
    assert ws["C9"].value == "TIENDA Centro L-0101"
    assert ws["F10"].value == "70000001"
    assert ws["F11"].value == "DIURNO"
    assert ws["C12"].value == "09:00 HRS"
    assert ws["C13"].value == "05-12-2026"
    assert ws["C14"].value == "Puertas Automáticas — Puerta corredera no abre"
    assert ws["C16"].value == "Acceso principal"
    assert (ws["B19"].value, ws["G19"].value) == ("Felpa", 2)
    assert (ws["B28"].value, ws["G28"].value) == ("Técnico 1", 1.0)
    assert servicio.nombre_archivo(orden, ZONA).startswith("70000001 Centro ")
