"""Conexión a la base de datos (PostgreSQL en Docker, SQLite en pruebas)."""

from __future__ import annotations

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker


class Base(DeclarativeBase):
    pass


def crear_motor(url: str) -> Engine:
    if url.startswith("sqlite"):
        motor = create_engine(url, connect_args={"check_same_thread": False})

        @event.listens_for(motor, "connect")
        def _activar_claves_foraneas(conexion, _):
            conexion.execute("PRAGMA foreign_keys=ON")

        return motor
    return create_engine(url, pool_pre_ping=True)


def crear_fabrica_sesiones(motor: Engine) -> sessionmaker:
    return sessionmaker(bind=motor, expire_on_commit=False)
