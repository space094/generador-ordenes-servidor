from __future__ import annotations

from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.config import Config
from app.db import Base, crear_fabrica_sesiones, crear_motor
from app.main import create_app
from app.semillas import CATALOGO_GENERICO, LOCALES_DEMO, cargar_catalogo, cargar_locales

AVISO_1 = """N° de Orden Proveedor: 70000001
Prioridad de la orden: Emergencia
Motivo de la prioridad: Solicitudes - Equipamiento - Puertas Automáticas
Nombre Proveedor: Proveedor Demo
Contacto: Persona Ficticia
Teléfono: 900000000
N° Local: 0101
Nombre de Local: Centro
Dirección: Av. Siempre Viva 742
Observaciones: Problema: (10:30) - Puerta corredera no abre | Causa aparente: n/a | Ubicación / Sector: Acceso principal | Tipo de activo: Equipo | Solicitante: Otra Persona Ficticia
Caso (Ticket): 999
"""

AVISO_2 = """N° de Orden Proveedor: 70000002
Prioridad de la orden: Normal
Motivo de la prioridad: Solicitudes - Equipamiento - Portillones Automáticos
N° Local: 999
Nombre de Local: Local Nuevo
Dirección: Calle Inventada 10
Observaciones: Portillón queda abierto | Golpe de carro | Salida | Equipo | n/a
"""


@pytest.fixture
def config(tmp_path: Path) -> Config:
    return Config(
        database_url=f"sqlite:///{tmp_path / 'prueba.db'}",
        clave_sesion="x" * 40,
        zona_horaria=ZoneInfo("America/Santiago"),
        gemini_api_key="",
        plantilla_path=tmp_path / "plantilla.xlsx",
        cargar_datos_demo=True,
        admin_usuario="admin",
        admin_clave="clave-de-prueba-123",
        cookie_segura=False,
        fotos_path=tmp_path / "fotos",
        ticket_prefijo="7000",
    )


@pytest.fixture
def sesion(tmp_path: Path):
    motor = crear_motor(f"sqlite:///{tmp_path / 'servicio.db'}")
    Base.metadata.create_all(motor)
    with crear_fabrica_sesiones(motor)() as s:
        cargar_locales(s, LOCALES_DEMO)
        cargar_catalogo(s, CATALOGO_GENERICO)
        yield s
    motor.dispose()


@pytest.fixture
def cliente(config: Config):
    with TestClient(create_app(config)) as c:
        yield c


@pytest.fixture
def cliente_con_sesion(cliente: TestClient):
    r = cliente.post("/login", data={"usuario": "admin", "clave": "clave-de-prueba-123"}, follow_redirects=False)
    assert r.status_code == 303
    cliente.headers["X-Solicitud"] = "pagina"
    return cliente


JPG = b"\xff\xd8\xff\xe0" + b"0" * 60
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 60


def respuestas_completas(**cambios) -> dict:
    """Levantamiento válido de una puerta corredera sin tensión de red (bloque ALI)."""
    r = {
        "tecnico": "Técnico Demo",
        "R01": "70000001",
        "tipo_ticket": "Emergencia",
        "R02": "TIENDA",
        "R03": "N° 101 · Centro",
        "R03_num": "101",
        "R03_dir": "Av. Siempre Viva 742 - Ciudad Ejemplo",
        "identificacion": "Acceso 1",
        "R05": "Acceso clientes",
        "R05_det": "Acceso principal",
        "marca": "Marca Demo",
        "R04": "Modelo X",
        "color": "Gris",
        "kit": "No",
        "garantia": "No",
        "P01": "PAC",
        "P02": "No abre",
        "P03": "Hoy",
        "P04": "Siempre",
        "P05": ["Corte de luz"],
        "P06": "No",
        "P07": "Sí",
        "P08": "Sí",
        "P09": "No",
        "P10": "No",
        "P10_V": "0",
        "P11": "Sí",
        "P15": "Sí",
        "falla": "No abre",
        "P17": "Fusible abierto",
        "repuestos": [{"item": "Sensor radar", "cantidad": 1}],
        "servicios": ["Calibración de sensores"],
        "P18": "Resuelto",
        "estado_salida": "Operativa",
        "horario": "Diurno",
        "hora_llegada": "09:00",
        "hora_salida": "09:40",
        "observaciones": "La foto 3 muestra el fusible.",
    }
    r.update(cambios)
    return r


def fotos_validas(n: int = 6, datos: bytes = JPG) -> list:
    from app.levantamiento import FotoRecibida

    return [FotoRecibida(datos, f"Foto {i + 1}") for i in range(n)]
