"""Datos iniciales: plantilla, locales ficticios y usuario administrador."""

from __future__ import annotations

import csv
import logging
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .auth import crear_usuario
from .config import RAIZ, Config
from .models import Local, Usuario
from .parser import normalizar_id
from .plantilla import crear_plantilla

log = logging.getLogger(__name__)
LOCALES_DEMO = RAIZ / "datos" / "locales_ficticios.csv"


def cargar_locales(sesion: Session, archivo: Path) -> int:
    """Carga o actualiza locales desde un CSV con columnas
    numero, formato, nombre, direccion."""
    total = 0
    with archivo.open(encoding="utf-8-sig", newline="") as f:
        for fila in csv.DictReader(f):
            numero = normalizar_id(fila.get("numero"))
            if not numero:
                continue
            local = sesion.get(Local, numero) or Local(numero=numero)
            local.formato = (fila.get("formato") or "").strip()
            local.nombre = (fila.get("nombre") or "").strip()
            local.direccion = (fila.get("direccion") or "").strip()
            sesion.add(local)
            total += 1
    sesion.commit()
    return total


def preparar(sesion: Session, config: Config) -> None:
    if not config.plantilla_path.exists():
        crear_plantilla(config.plantilla_path)
        log.info("Plantilla genérica creada en %s", config.plantilla_path)
    if config.cargar_datos_demo and not sesion.scalar(select(func.count()).select_from(Local)):
        log.info("Locales ficticios cargados: %s", cargar_locales(sesion, LOCALES_DEMO))
    hay_usuarios = sesion.scalar(select(func.count()).select_from(Usuario))
    if not hay_usuarios and config.admin_usuario and config.admin_clave:
        crear_usuario(sesion, config.admin_usuario, config.admin_clave)
        log.info("Usuario inicial %s creado", config.admin_usuario)
