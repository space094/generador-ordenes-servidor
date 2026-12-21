from datetime import UTC, datetime, timedelta
from io import BytesIO
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from openpyxl import load_workbook

from app import levantamiento as lv
from app import servicio
from app.levantamiento import ErrorLevantamiento
from app.models import EtapaCaso, FotoLevantamiento, Levantamiento
from app.plantilla import crear_plantilla
from app.seguimiento import LEVANTAMIENTO

from .conftest import AVISO_1, PNG, fotos_validas, respuestas_completas

ZONA = ZoneInfo("America/Santiago")


def guardar(sesion, tmp_path: Path, r=None, fotos=None, **kw):
    return lv.guardar(
        sesion,
        r if r is not None else respuestas_completas(),
        fotos if fotos is not None else fotos_validas(),
        None,
        "tecnico1",
        ZONA,
        tmp_path / "fotos",
        **kw,
    )


# ------------------------------------------------------------- cuestionario


@pytest.mark.parametrize(
    "cambios,bloque",
    [
        ({"P10": "No"}, "ALI"),
        ({"P10": "Sí", "P11": "No"}, "ALI"),
        ({"P10": "Sí", "P11": "Sí", "P12": "No"}, "CTL"),
        ({"P10": "Sí", "P11": "Sí", "P12": "Sí", "P13": "Queda activa"}, "ENT"),
        ({"P10": "Sí", "P11": "Sí", "P12": "Sí", "P13": "Sí", "P14": "No"}, "SAL"),
        ({"P10": "Sí", "P11": "Sí", "P12": "Sí", "P13": "Sí", "P14": "Sí", "P15": "No"}, "MEC"),
        ({"P10": "Sí", "P11": "Sí", "P12": "Sí", "P13": "Sí", "P14": "Sí", "P15": "Sí", "P08": "Intermitente"}, "CAB"),
        ({"P10": "Sí", "P11": "Sí", "P12": "Sí", "P13": "Sí", "P14": "Sí", "P15": "Sí"}, "MOT"),
        ({"P01": "POM", "P15": "No"}, "MEC"),
        ({"P01": "POH", "P15": "Sí"}, "COM"),
    ],
)
def test_bloque_propuesto(cambios, bloque):
    assert lv.bloque_propuesto({"P01": "PAC", **cambios}) == bloque


def test_d_completa():
    base = {"P01": "PAC", "P06": "No", "P07": "Sí"}
    assert lv.d_completa({**base, "P10": "No"}) is True
    assert lv.d_completa({**base, "P10": "Sí"}) is False
    assert lv.d_completa({**base, "P01": "POM", "P15": "Sí"}) is True
    assert lv.d_completa({**base, "P06": "Sí", "P10": "No"}) is False


def test_limpiar_ocultas_borra_lo_que_no_se_mostro():
    r = lv.limpiar_ocultas(respuestas_completas(P06="Sí", P09="Sí", P09_codigo="E1", color_otro="x"))
    assert r["P07"] == "" and r["P08"] == "" and r["P10"] == "" and r["P09_codigo"] == ""
    r = lv.limpiar_ocultas(respuestas_completas(P10="No", P11="Sí", P12="Sí"))
    assert r["P11"] == "" and r["P12"] == "" and r["P10_V"] == "0"
    r = lv.limpiar_ocultas(respuestas_completas(P01="POM", P10="Sí"))
    assert r["P10"] == "" and r["P15"] == "Sí" and r["color"] == ""


def test_normalizar_ticket():
    assert lv.normalizar_ticket(" 7000-0001 ") == "70000001"
    assert lv.normalizar_ticket("AB/12") == "AB 12"
    assert lv.normalizar_ticket("..") == ""
    assert lv.nombre_carpeta("AB 12/..") == "AB_12"


def test_doble_chequeo(sesion):
    [r] = servicio.crear_ordenes(sesion, AVISO_1, "oficina", ZONA)
    orden = sesion.get(servicio.Solicitud, r["id"])
    assert lv.doble_chequeo(orden, "101") == "Local coincide con la orden"
    assert lv.doble_chequeo(orden, "102") == "Local distinto: orden N° 101, levantamiento N° 102"
    assert lv.doble_chequeo(None, "101") == "Ticket sin orden registrada"


def test_texto_repuesto_de_vidrio():
    p = {"item": "Cristal laminado (a medida)", "ancho": "900", "alto": "2100", "espesor": "6", "corte": "Sí"}
    assert lv.texto_repuesto(p) == "Provisión e instalación cristal laminado medida 900 x 2100 mm, espesor 6 mm, a corte"


def test_tipo_imagen():
    assert lv.tipo_imagen(b"\xff\xd8\xff\xe0abc") == "image/jpeg"
    assert lv.tipo_imagen(PNG) == "image/png"
    assert lv.tipo_imagen(b"RIFF1234WEBPVP8 ") == "image/webp"
    assert lv.tipo_imagen(b"<svg></svg>") == ""


# --------------------------------------------------------------- consultas


def test_contexto_trae_locales_catalogo_y_servicios(sesion):
    c = lv.contexto(sesion, "tecnico1", "7000")
    assert c["usuario"] == "tecnico1" and c["min_fotos"] == 6 and c["ticket_prefijo"] == "7000"
    assert {"n": "101", "formato": "TIENDA", "cliente": "TIENDA", "nombre": "Centro"}.items() <= c["locales"][0].items()
    assert "TIENDA" in c["clientes"]
    assert "Calibración de sensores" in c["servicios"]
    assert any(i["item"] == "Sensor radar" for i in c["catalogo"])


def test_consultar_ticket_precarga_la_orden(sesion):
    servicio.crear_ordenes(sesion, AVISO_1, "oficina", ZONA)
    c = lv.consultar_ticket(sesion, "7000-0001", ZONA)
    assert c["ticket"] == "70000001" and c["visitas"] == 0
    assert c["orden"]["n_local"] == "101" and c["orden"]["prioridad"] == "Emergencia"
    assert c["local"]["nombre"] == "Centro"
    assert lv.consultar_ticket(sesion, "99999999", ZONA)["orden"] is None


def test_familia_desde_motivo():
    assert lv.familia_desde_motivo("Solicitudes - Equipamiento - Portillones Automáticos") == "POA"
    assert lv.familia_desde_motivo("Solicitudes - Equipamiento - Puertas Automáticas") == ""


# ------------------------------------------------------------------ guardar


def test_guardar_levantamiento_completo(sesion, tmp_path):
    servicio.crear_ordenes(sesion, AVISO_1, "oficina", ZONA)
    r = guardar(sesion, tmp_path, ticket_prefijo="7000")
    assert r["ok"] is True and r["ticket"] == "70000001" and r["fotos"] == 6
    assert r["id_caso"] == f"{datetime.now(UTC).astimezone(ZONA).year}-0001"
    assert r["doble_chequeo"] == "Local coincide con la orden"
    assert r["aviso_ticket"] == ""

    lev = sesion.get(Levantamiento, r["id"])
    assert (lev.bloque, lev.bloque_calculado, lev.estado, lev.minutos) == ("ALI", "ALI", "Cerrado", 40)
    assert lev.respuestas["repuestos"] == [{"item": "Sensor radar", "cantidad": 1, "detalle": ""}]
    assert lev.respuestas["servicios"] == ["Calibración de sensores"]
    archivos = sorted((tmp_path / "fotos" / lev.carpeta).iterdir())
    assert [a.name for a in archivos][0] == f"70000001_{lev.id_caso}_01.jpg"
    assert len(archivos) == 6 and archivos[0].read_bytes().startswith(b"\xff\xd8\xff")
    assert [f.descripcion for f in lev.fotos][:2] == ["Foto 1", "Foto 2"]
    # Queda anotado en Seguimiento
    assert sesion.query(EtapaCaso).order_by(EtapaCaso.id.desc()).first().etapa == LEVANTAMIENTO


def test_id_de_caso_correlativo(sesion, tmp_path):
    a = guardar(sesion, tmp_path)["id_caso"]
    b = guardar(sesion, tmp_path)["id_caso"]
    assert int(b.split("-")[1]) == int(a.split("-")[1]) + 1


def test_sin_orden_se_guarda_igual_y_avisa_formato(sesion, tmp_path):
    r = guardar(sesion, tmp_path, r=respuestas_completas(R01="12345"), ticket_prefijo="7000")
    assert r["doble_chequeo"] == "Ticket sin orden registrada"
    assert "formato habitual" in r["aviso_ticket"]
    assert sesion.query(EtapaCaso).count() == 0


def test_faltan_datos(sesion, tmp_path):
    with pytest.raises(ErrorLevantamiento, match="Faltan datos: tecnico, kit"):
        guardar(sesion, tmp_path, r=respuestas_completas(tecnico="", kit=""))


def test_menos_de_seis_fotos_o_sin_descripcion(sesion, tmp_path):
    with pytest.raises(ErrorLevantamiento, match="mínimo 6 fotos"):
        guardar(sesion, tmp_path, fotos=fotos_validas(5))
    fotos = fotos_validas(7)
    fotos[6].descripcion = " "
    with pytest.raises(ErrorLevantamiento, match="hay fotos sin descripción"):
        guardar(sesion, tmp_path, fotos=fotos)


def test_vidrio_sin_medidas(sesion, tmp_path):
    r = respuestas_completas(repuestos=[{"item": "Cristal laminado (a medida)", "cantidad": 1}])
    with pytest.raises(ErrorLevantamiento, match="repuesto 1 \\(medidas\\)"):
        guardar(sesion, tmp_path, r=r)


def test_foto_que_no_es_imagen(sesion, tmp_path):
    fotos = fotos_validas()
    fotos[2] = lv.FotoRecibida(b"<html>hola</html>", "Foto 3")
    with pytest.raises(ErrorLevantamiento, match="La foto 3 no es una imagen"):
        guardar(sesion, tmp_path, fotos=fotos)
    assert sesion.query(Levantamiento).count() == 0


def test_foto_muy_pesada(sesion, tmp_path):
    fotos = fotos_validas()
    fotos[0] = lv.FotoRecibida(b"\xff\xd8\xff" + b"0" * lv.MAX_BYTES_FOTO, "Grande")
    with pytest.raises(ErrorLevantamiento, match="pesa más de 8 MB"):
        guardar(sesion, tmp_path, fotos=fotos)


def test_campos_desconocidos_y_repuestos_fuera_del_catalogo_no_se_guardan(sesion, tmp_path):
    r = respuestas_completas(
        extra="no", repuestos=[{"item": "Inventado", "cantidad": 2}, {"item": "Felpa", "cantidad": "3"}]
    )
    lev = sesion.get(Levantamiento, guardar(sesion, tmp_path, r=r)["id"])
    assert "extra" not in lev.respuestas
    assert lev.respuestas["repuestos"] == [{"item": "Felpa", "cantidad": 3, "detalle": ""}]


def test_respuestas_mal_formadas(sesion, tmp_path):
    with pytest.raises(ErrorLevantamiento, match="formato esperado"):
        guardar(sesion, tmp_path, r=["no", "es", "un", "objeto"])


def test_si_falla_el_disco_no_queda_nada(sesion, tmp_path, monkeypatch):
    def falla(*_a, **_k):
        raise OSError("disco lleno")

    monkeypatch.setattr(Path, "write_bytes", falla)
    with pytest.raises(OSError):
        guardar(sesion, tmp_path)
    assert sesion.query(Levantamiento).count() == 0
    assert sesion.query(FotoLevantamiento).count() == 0
    assert not any((tmp_path / "fotos").rglob("*.jpg"))


def test_casos_recientes_por_ticket_o_local(sesion, tmp_path):
    guardar(sesion, tmp_path)
    guardar(sesion, tmp_path, r=respuestas_completas(R01="70000009"))
    por_local = lv.casos_recientes(sesion, "", "101", ZONA)
    assert [c["ticket"] for c in por_local] == ["70000009", "70000001"]
    por_ticket = lv.casos_recientes(sesion, "70000001", "", ZONA)
    assert len(por_ticket) == 1 and por_ticket[0]["mismo_ticket"] is True
    despues = datetime.now(UTC) + timedelta(days=91)
    assert lv.casos_recientes(sesion, "70000001", "101", ZONA, ahora=despues) == []


def test_hoja_del_caso(sesion, tmp_path):
    servicio.crear_ordenes(sesion, AVISO_1, "oficina", ZONA)
    lev = sesion.get(Levantamiento, guardar(sesion, tmp_path)["id"])
    plantilla = crear_plantilla(tmp_path / "plantilla.xlsx")
    wb = load_workbook(BytesIO(lv.hoja_caso(sesion, lev, plantilla, ZONA)))
    ot, hoja = wb.worksheets[0], wb["Levantamiento"]
    assert ot["C9"].value == "TIENDA Centro L-101"
    assert ot["F10"].value == "70000001"
    assert ot["C12"].value == "09:00 HRS" and ot["F12"].value == "09:40 HRS"
    assert ot["C15"].value.startswith("A00 Puerta automática corredera · Acceso 1")
    assert "Falla encontrada: No abre" in ot["C15"].value
    assert ot["B19"].value == "Provisión e instalación sensor radar" and ot["G19"].value == 1
    assert ot["G28"].value == 0.5
    campos = {hoja.cell(i, 1).value: hoja.cell(i, 2).value for i in range(1, 60)}
    assert campos["Bloque localizado"] == "ALI"
    assert campos["Doble chequeo"] == "Local coincide con la orden"
    assert lv.nombre_hoja_caso(lev) == f"Levantamiento 70000001 {lev.id_caso}.xlsx"


def test_ruta_foto_no_sale_de_la_carpeta(tmp_path):
    foto = FotoLevantamiento(n=1, archivo="../../etc/passwd", tipo="image/jpeg")
    with pytest.raises(ErrorLevantamiento):
        lv.ruta_foto(tmp_path, foto)
