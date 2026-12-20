from __future__ import annotations

from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.config import Config
from app.db import Base, crear_fabrica_sesiones, crear_motor
from app.main import create_app
from app.semillas import LOCALES_DEMO, cargar_locales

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
    )


@pytest.fixture
def sesion(tmp_path: Path):
    motor = crear_motor(f"sqlite:///{tmp_path / 'servicio.db'}")
    Base.metadata.create_all(motor)
    with crear_fabrica_sesiones(motor)() as s:
        cargar_locales(s, LOCALES_DEMO)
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
