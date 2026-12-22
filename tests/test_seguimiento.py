from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app import seguimiento, servicio
from app.models import EtapaCaso, Levantamiento
from app.seguimiento import (
    AVISO,
    CERRADO,
    DUPLA,
    EJECUTADA_EMERGENCIA,
    ETAPAS,
    FIRMADA,
    HOJA_FINAL,
    LEVANTAMIENTO,
    ErrorSeguimiento,
)

from .conftest import AVISO_1, AVISO_2

ZONA = ZoneInfo("America/Santiago")


def crear(sesion, texto=AVISO_1):
    return servicio.crear_ordenes(sesion, texto, "oficina", ZONA)


def test_la_orden_inicial_abre_el_seguimiento(sesion):
    crear(sesion)
    [e] = sesion.query(EtapaCaso).all()
    assert (e.ticket, e.etapa, e.registrado_por) == ("70000001", AVISO, "oficina")
    assert e.nota.startswith("Orden inicial ") and e.nota.endswith("· Emergencia")


def test_otra_orden_del_mismo_ticket_no_repite_el_aviso(sesion):
    crear(sesion)
    servicio.crear_ordenes(sesion, AVISO_1, "oficina", ZONA, forzar=["70000001"])
    assert sesion.query(EtapaCaso).count() == 1


@pytest.mark.parametrize(
    "etapa,prioridad,siguiente,sugerida",
    [
        (AVISO, "Emergencia", "Enviar la dupla de inmediato", DUPLA),
        (AVISO, "Normal", "Programar la visita de levantamiento", LEVANTAMIENTO),
        (LEVANTAMIENTO, "Emergencia", "Ejecutar el trabajo en la visita", EJECUTADA_EMERGENCIA),
        (LEVANTAMIENTO, "Normal", "Hacer la hoja final en la oficina", HOJA_FINAL),
        (HOJA_FINAL, "Normal", "Ejecutar y firmar con timbre del local", FIRMADA),
        (FIRMADA, "Normal", "Subir la hoja firmada al sistema del cliente y archivarla", CERRADO),
        (CERRADO, "Normal", "Caso cerrado", ""),
    ],
)
def test_siguiente_paso_y_etapa_sugerida(etapa, prioridad, siguiente, sugerida):
    assert seguimiento.siguiente_paso(etapa, prioridad) == siguiente
    assert seguimiento.etapa_sugerida(etapa, prioridad) == sugerida


def test_emergencia_ya_ejecutada_solo_falta_firmar():
    paso = seguimiento.siguiente_paso(HOJA_FINAL, "Emergencia", [AVISO, EJECUTADA_EMERGENCIA, HOJA_FINAL])
    assert paso == "Firmar la hoja final con timbre del local"


def test_son_siete_etapas_sin_presupuesto():
    assert len(ETAPAS) == 7
    assert not any("presupuesto" in e.lower() for e in ETAPAS)


def test_registrar_etapa(sesion):
    crear(sesion)
    r = seguimiento.registrar_etapa(sesion, " 7000 0001 ", DUPLA, "Sale la dupla 1", "oficina", ZONA)
    assert r["aviso"] == ""
    c = r["caso"]
    assert (c["etapa"], c["sugerida"], c["origen"]) == (DUPLA, LEVANTAMIENTO, "Seguimiento")
    assert c["siguiente"] == "Hacer el levantamiento"
    assert c["local"] == "TIENDA Centro L-0101"
    assert c["historial"][-1].endswith(f"· {DUPLA} · Sale la dupla 1")
    assert not any(k.startswith("_") for k in c)


def test_registrar_la_misma_etapa_sin_nota_no_se_repite(sesion):
    crear(sesion)
    r = seguimiento.registrar_etapa(sesion, "70000001", AVISO, "", "oficina", ZONA)
    assert "ya era la última" in r["aviso"]
    assert sesion.query(EtapaCaso).count() == 1


def test_ejecutar_emergencia_en_ticket_normal_avisa_pero_anota(sesion):
    crear(sesion, AVISO_2)
    r = seguimiento.registrar_etapa(sesion, "70000002", EJECUTADA_EMERGENCIA, "", "oficina", ZONA)
    assert "no es de emergencia" in r["aviso"]
    assert r["caso"]["etapa"] == EJECUTADA_EMERGENCIA


@pytest.mark.parametrize(
    "ticket,etapa,mensaje",
    [("", DUPLA, "Escribe el N° de ticket"), ("70000001", "Otra", "Elige una etapa"), ("123", DUPLA, "No encontré")],
)
def test_registrar_etapa_con_errores(sesion, ticket, etapa, mensaje):
    crear(sesion)
    with pytest.raises(ErrorSeguimiento, match=mensaje):
        seguimiento.registrar_etapa(sesion, ticket, etapa, "", "oficina", ZONA)


def test_levantamiento_de_la_app_se_muestra_como_hecho(sesion):
    crear(sesion)
    sesion.add(Levantamiento(id_caso="2026-0001", ticket="70000001", respuestas={}))
    sesion.commit()
    [c] = seguimiento.obtener_seguimiento(sesion, "", ZONA)["casos"]
    assert (c["etapa"], c["origen"], c["visitas_app"]) == (LEVANTAMIENTO, "App de levantamiento", 1)
    assert c["siguiente"] == "Ejecutar el trabajo en la visita"
    assert c["levantamientos"][0]["id_caso"] == "2026-0001"


def test_anotar_levantamiento_solo_si_iba_antes(sesion):
    crear(sesion)
    seguimiento.anotar_levantamiento(sesion, "70000001", "2026-0001", "tecnico")
    assert sesion.query(EtapaCaso).order_by(EtapaCaso.id.desc()).first().etapa == LEVANTAMIENTO
    seguimiento.registrar_etapa(sesion, "70000001", HOJA_FINAL, "", "oficina", ZONA)
    seguimiento.anotar_levantamiento(sesion, "70000001", "2026-0002", "tecnico")
    assert sesion.query(EtapaCaso).order_by(EtapaCaso.id.desc()).first().etapa == HOJA_FINAL


def test_lista_ordena_y_filtra(sesion):
    crear(sesion, AVISO_2)  # normal, más antiguo
    crear(sesion, AVISO_1)  # emergencia
    r = seguimiento.obtener_seguimiento(sesion, "", ZONA)
    assert [c["ticket"] for c in r["casos"]] == ["70000001", "70000002"]  # emergencias primero
    assert (r["total"], r["abiertos"]) == (2, 2)
    assert [c["ticket"] for c in seguimiento.obtener_seguimiento(sesion, "nuevo", ZONA)["casos"]] == ["70000002"]
    assert [c["ticket"] for c in seguimiento.obtener_seguimiento(sesion, "0002", ZONA)["casos"]] == ["70000002"]


def test_cerrados_antiguos_solo_aparecen_al_buscar(sesion):
    crear(sesion)
    seguimiento.registrar_etapa(sesion, "70000001", CERRADO, "", "oficina", ZONA)
    ahora = datetime.now(UTC)
    r = seguimiento.obtener_seguimiento(sesion, "", ZONA, ahora=ahora)
    assert r["casos"][0]["cerrado"] is True and r["abiertos"] == 0
    despues = ahora + timedelta(days=8)
    assert seguimiento.obtener_seguimiento(sesion, "", ZONA, ahora=despues)["casos"] == []
    assert len(seguimiento.obtener_seguimiento(sesion, "70000001", ZONA, ahora=despues)["casos"]) == 1
