"""Tablas. Reemplazan a las hojas Base_Locales y Solicitudes."""

from __future__ import annotations

from datetime import UTC, date, datetime, time

from sqlalchemy import JSON, Boolean, Date, DateTime, Integer, String, Text, Time
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def ahora_utc() -> datetime:
    return datetime.now(UTC)


class Local(Base):
    """Base de locales: número, formato, nombre y dirección."""

    __tablename__ = "locales"

    numero: Mapped[str] = mapped_column(String(20), primary_key=True)
    formato: Mapped[str] = mapped_column(String(60), default="")
    nombre: Mapped[str] = mapped_column(String(120), default="")
    direccion: Mapped[str] = mapped_column(String(200), default="")

    @property
    def completo(self) -> bool:
        return bool(self.nombre.strip())


class Solicitud(Base):
    """Una orden de trabajo generada a partir de un aviso."""

    __tablename__ = "solicitudes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    creada: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc)
    creada_por: Mapped[str] = mapped_column(String(60), default="")

    # Datos del aviso
    ticket: Mapped[str] = mapped_column(String(30), index=True)
    prioridad: Mapped[str] = mapped_column(String(40), default="")
    motivo_prioridad: Mapped[str] = mapped_column(String(200), default="")
    numero_local: Mapped[str] = mapped_column(String(20), default="")
    nombre_local: Mapped[str] = mapped_column(String(120), default="")
    direccion: Mapped[str] = mapped_column(String(200), default="")
    observaciones: Mapped[str] = mapped_column(Text, default="")
    sector: Mapped[str] = mapped_column(String(200), default="")

    # Datos armados
    motivo: Mapped[str] = mapped_column(String(250), default="")
    local_encontrado: Mapped[bool] = mapped_column(Boolean, default=False)
    correlativo: Mapped[str] = mapped_column(String(20), unique=True)

    # Datos de la visita (se completan después)
    trabajo: Mapped[str] = mapped_column(Text, default="")
    materiales: Mapped[list] = mapped_column(JSON, default=list)
    hora_entrada: Mapped[time | None] = mapped_column(Time, nullable=True)
    hora_salida: Mapped[time | None] = mapped_column(Time, nullable=True)
    fecha_inicio: Mapped[date | None] = mapped_column(Date, nullable=True)
    fecha_termino: Mapped[date | None] = mapped_column(Date, nullable=True)
    tecnicos: Mapped[int] = mapped_column(Integer, default=0)
    turno: Mapped[str] = mapped_column(String(20), default="DIURNO")
    estado: Mapped[str] = mapped_column(String(80), default="")


class Usuario(Base):
    __tablename__ = "usuarios"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nombre: Mapped[str] = mapped_column(String(60), unique=True)
    clave_hash: Mapped[str] = mapped_column(String(100))
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
