"""Datos iniciales: plantilla, locales ficticios, catálogo genérico y usuario administrador."""

from __future__ import annotations

import csv
import logging
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .auth import crear_usuario
from .config import RAIZ, Config
from .models import ItemCatalogo, Local, Usuario
from .parser import normalizar_id
from .plantilla import crear_plantilla

log = logging.getLogger(__name__)
LOCALES_DEMO = RAIZ / "datos" / "locales_ficticios.csv"
CATALOGO_GENERICO = Path(__file__).resolve().parent / "recursos" / "catalogo_generico.csv"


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


def cargar_catalogo(sesion: Session, archivo: Path) -> int:
    """Carga o actualiza el catálogo de repuestos desde un CSV con columnas
    item, grupo, equipo, unidad. Los servicios van con grupo "Servicio" y los
    vidrios a medida con grupo "Vidrios"."""
    total = 0
    with archivo.open(encoding="utf-8-sig", newline="") as f:
        for fila in csv.DictReader(f):
            nombre = (fila.get("item") or "").strip()[:120]
            if not nombre:
                continue
            item = sesion.get(ItemCatalogo, nombre) or ItemCatalogo(item=nombre)
            item.grupo = (fila.get("grupo") or "").strip()[:60]
            item.equipo = (fila.get("equipo") or "").strip()[:60]
            item.unidad = (fila.get("unidad") or "CU").strip()[:10] or "CU"
            sesion.add(item)
            total += 1
    sesion.commit()
    return total


def preparar(sesion: Session, config: Config) -> None:
    if not config.plantilla_path.exists():
        crear_plantilla(config.plantilla_path)
        log.info("Plantilla genérica creada en %s", config.plantilla_path)
    if config.cargar_datos_demo and not sesion.scalar(select(func.count()).select_from(Local)):
        log.info("Locales ficticios cargados: %s", cargar_locales(sesion, LOCALES_DEMO))
    if not sesion.scalar(select(func.count()).select_from(ItemCatalogo)):
        log.info("Catálogo genérico cargado: %s ítems", cargar_catalogo(sesion, CATALOGO_GENERICO))
    config.fotos_path.mkdir(parents=True, exist_ok=True)
    hay_usuarios = sesion.scalar(select(func.count()).select_from(Usuario))
    if not hay_usuarios and config.admin_usuario and config.admin_clave:
        crear_usuario(sesion, config.admin_usuario, config.admin_clave)
        log.info("Usuario inicial %s creado", config.admin_usuario)
