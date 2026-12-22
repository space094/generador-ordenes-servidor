from datetime import date, time

import pytest

from app.parser import (
    MAX_MOTIVO,
    a_texto_crudo,
    armar_motivo,
    normalizar_id,
    parsear_avisos,
    parsear_fecha,
    parsear_hora,
    parsear_material,
    parsear_observaciones,
    quitar_contacto,
    recortar,
    tipo_corto,
)

from .conftest import AVISO_1, AVISO_2


def test_lee_un_aviso_y_descarta_contacto():
    [a] = parsear_avisos(AVISO_1)
    assert a.ticket == "70000001"
    assert a.prioridad == "Emergencia"
    assert a.numero_local == "0101"
    assert a.nombre_local == "Centro"
    assert a.sector == "Acceso principal"
    assert "Solicitante" not in a.observaciones
    assert "Persona Ficticia" not in a.observaciones


def test_lee_varios_avisos_pegados_juntos():
    avisos = parsear_avisos(AVISO_1 + "\n" + AVISO_2)
    assert [a.ticket for a in avisos] == ["70000001", "70000002"]


def test_texto_sin_avisos():
    assert parsear_avisos("hola") == []


def test_observaciones_con_etiquetas():
    p = parsear_observaciones("Problema: (08:15) - No cierra | Causa aparente: Sensor sucio | Sector: Salida")
    assert p["problema"] == "No cierra"
    assert p["causa"] == "Sensor sucio"
    assert p["ubicacion"] == "Salida"


def test_observaciones_sin_etiquetas_usan_el_orden():
    p = parsear_observaciones("No abre | Golpe | Acceso | Equipo | n/a")
    assert p == {
        "problema": "No abre",
        "causa": "Golpe",
        "ubicacion": "Acceso",
        "tipo_activo": "Equipo",
        "datos_activo": "",
    }


def test_observaciones_ignora_tag_id_y_dato_cortado():
    p = parsear_observaciones("Problema: Ruido | Tag ID: 123 | Dato n/a")
    assert p["problema"] == "Ruido"
    assert p["datos_activo"] == ""


@pytest.mark.parametrize("vacio", ["n/a", "NA", "-", "sin información", "No aplica", "0"])
def test_valores_vacios(vacio):
    assert parsear_observaciones(f"Problema: x | Causa: {vacio}")["causa"] == ""


def test_quitar_contacto():
    assert quitar_contacto("Puerta trabada | Contacto: Alguien 9999") == "Puerta trabada"


def test_motivo_sin_sector_ni_contacto():
    [a] = parsear_avisos(AVISO_1)
    assert a.motivo == "Puertas Automáticas — Puerta corredera no abre"


def test_motivo_con_causa():
    m = armar_motivo("A - B - Portillones", "Problema: No gira | Causa: Golpe de carro")
    assert m == "Portillones — No gira | Causa: Golpe de carro"


def test_motivo_largo_se_recorta_en_una_palabra():
    m = armar_motivo("Tipo", "Problema: " + "palabra " * 80)
    assert len(m) <= MAX_MOTIVO
    assert m.endswith("…")
    assert not m[:-1].endswith(" ")


def test_recortar_no_toca_textos_cortos():
    assert recortar("corto", 10) == "corto"


def test_tipo_corto():
    assert tipo_corto("Solicitudes - Equipamiento - Puertas Automáticas") == "Puertas Automáticas"
    assert tipo_corto("") == ""


@pytest.mark.parametrize(
    "entrada,esperado",
    [
        ("0042", "42"),
        (" 7 ", "7"),
        ("000", "0"),
        (None, ""),
        ("7000 0001", "70000001"),
        ("7.000-0001", "70000001"),
        ("AB-12", "AB-12"),
    ],
)
def test_normalizar_id(entrada, esperado):
    assert normalizar_id(entrada) == esperado


def test_horas_y_fechas():
    assert parsear_hora("08:30 HRS") == time(8, 30)
    assert parsear_hora("25:00") is None
    assert parsear_fecha("05-12-2026") == date(2026, 12, 5)
    assert parsear_fecha("31/02/26") is None


@pytest.mark.parametrize(
    "entrada,esperado",
    [
        ("Perno anclaje x 8", ("Perno anclaje", 8.0)),
        ("Cable 2,5 × 1,5", ("Cable 2,5", 1.5)),
        ("Tubo 20x20", ("Tubo 20x20", "")),
    ],
)
def test_parsear_material(entrada, esperado):
    assert parsear_material(entrada) == esperado


def test_texto_crudo_vuelve_a_leerse():
    texto = a_texto_crudo(
        {
            "ticket": "70000009",
            "prioridad": "Normal",
            "motivo": "X - Puertas",
            "numeroLocal": "102",
            "nombreLocal": "Norte",
            "direccion": "Calle 1",
            "observaciones": "Problema: No abre\nSector: Acceso",
        }
    )
    [a] = parsear_avisos(texto)
    assert (a.ticket, a.numero_local, a.sector) == ("70000009", "102", "Acceso")
