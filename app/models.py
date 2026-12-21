"""Tablas. Reemplazan a las hojas Base_Locales, Solicitudes y Seguimiento, y al
Registro de casos de la app de levantamiento (hojas Casos y Fotos)."""

from __future__ import annotations

from datetime import UTC, date, datetime, time

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Integer, String, Text, Time
from sqlalchemy.orm import Mapped, mapped_column, relationship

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


class EtapaCaso(Base):
    """Seguimiento: una fila por etapa registrada. La etapa actual de un ticket
    es su última fila (equivale a la hoja Seguimiento)."""

    __tablename__ = "seguimiento"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    fecha: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc)
    ticket: Mapped[str] = mapped_column(String(60), index=True)
    etapa: Mapped[str] = mapped_column(String(60))
    nota: Mapped[str] = mapped_column(Text, default="")
    registrado_por: Mapped[str] = mapped_column(String(60), default="")


class ItemCatalogo(Base):
    """Catálogo de repuestos y servicios que usa la app de levantamiento (sin precios)."""

    __tablename__ = "catalogo"

    item: Mapped[str] = mapped_column(String(120), primary_key=True)
    grupo: Mapped[str] = mapped_column(String(60), default="")
    equipo: Mapped[str] = mapped_column(String(60), default="")
    unidad: Mapped[str] = mapped_column(String(10), default="CU")


class Levantamiento(Base):
    """Un levantamiento técnico guardado desde la app (equivale a una fila de la hoja Casos)."""

    __tablename__ = "levantamientos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    id_caso: Mapped[str] = mapped_column(String(20), unique=True)  # AAAA-NNNN, correlativo por año
    creado: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc)
    inicio: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc)
    creado_por: Mapped[str] = mapped_column(String(60), default="")
    tecnico: Mapped[str] = mapped_column(String(120), default="")
    ticket: Mapped[str] = mapped_column(String(60), index=True)
    numero_local: Mapped[str] = mapped_column(String(20), default="", index=True)
    local: Mapped[str] = mapped_column(String(200), default="")
    cliente: Mapped[str] = mapped_column(String(120), default="")
    bloque: Mapped[str] = mapped_column(String(10), default="")
    bloque_calculado: Mapped[str] = mapped_column(String(10), default="")
    resultado: Mapped[str] = mapped_column(String(20), default="")
    estado: Mapped[str] = mapped_column(String(20), default="")
    estado_salida: Mapped[str] = mapped_column(String(40), default="")
    hora_llegada: Mapped[str] = mapped_column(String(5), default="")
    hora_salida: Mapped[str] = mapped_column(String(5), default="")
    minutos: Mapped[int] = mapped_column(Integer, default=0)
    doble_chequeo: Mapped[str] = mapped_column(String(120), default="")
    carpeta: Mapped[str] = mapped_column(String(200), default="")  # relativa a FOTOS_PATH
    respuestas: Mapped[dict] = mapped_column(JSON, default=dict)  # respuestas limpias de la app

    fotos: Mapped[list[FotoLevantamiento]] = relationship(
        back_populates="levantamiento", order_by="FotoLevantamiento.n", cascade="all, delete-orphan"
    )


class FotoLevantamiento(Base):
    """Una foto del levantamiento, guardada en disco bajo FOTOS_PATH."""

    __tablename__ = "fotos_levantamiento"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    levantamiento_id: Mapped[int] = mapped_column(ForeignKey("levantamientos.id", ondelete="CASCADE"), index=True)
    n: Mapped[int] = mapped_column(Integer)
    archivo: Mapped[str] = mapped_column(String(250))  # relativo a FOTOS_PATH
    tipo: Mapped[str] = mapped_column(String(30))
    descripcion: Mapped[str] = mapped_column(String(300), default="")

    levantamiento: Mapped[Levantamiento] = relationship(back_populates="fotos")
