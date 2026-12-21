"""Configuración leída de variables de entorno (ver .env.example)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo

RAIZ = Path(__file__).resolve().parent.parent


def _bool(nombre: str, defecto: bool) -> bool:
    valor = os.getenv(nombre)
    if valor is None:
        return defecto
    return valor.strip().lower() in {"1", "true", "si", "sí", "yes"}


@dataclass(frozen=True)
class Config:
    database_url: str
    clave_sesion: str
    zona_horaria: ZoneInfo
    gemini_api_key: str
    plantilla_path: Path
    cargar_datos_demo: bool
    admin_usuario: str
    admin_clave: str
    cookie_segura: bool
    fotos_path: Path = RAIZ / "datos" / "fotos"
    ticket_prefijo: str = ""

    @classmethod
    def desde_entorno(cls) -> Config:
        return cls(
            database_url=os.getenv("DATABASE_URL", f"sqlite:///{RAIZ / 'datos' / 'generador.db'}"),
            clave_sesion=os.getenv("CLAVE_SESION", ""),
            zona_horaria=ZoneInfo(os.getenv("ZONA_HORARIA", "America/Santiago")),
            gemini_api_key=os.getenv("GEMINI_API_KEY", ""),
            plantilla_path=Path(os.getenv("PLANTILLA_PATH", str(RAIZ / "datos" / "plantilla_orden.xlsx"))),
            cargar_datos_demo=_bool("CARGAR_DATOS_DEMO", True),
            admin_usuario=os.getenv("ADMIN_USUARIO", ""),
            admin_clave=os.getenv("ADMIN_CLAVE", ""),
            cookie_segura=_bool("COOKIE_SEGURA", False),
            fotos_path=Path(os.getenv("FOTOS_PATH", str(RAIZ / "datos" / "fotos"))),
            ticket_prefijo=os.getenv("TICKET_PREFIJO", "").strip(),
        )
