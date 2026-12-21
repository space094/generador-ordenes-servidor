"""Tareas de administración.

python -m app.cli crear-usuario NOMBRE
python -m app.cli cargar-locales archivo.csv
python -m app.cli cargar-catalogo archivo.csv
python -m app.cli crear-plantilla [destino.xlsx]
"""

from __future__ import annotations

import argparse
import getpass
from pathlib import Path

from .auth import crear_usuario
from .config import Config
from .db import Base, crear_fabrica_sesiones, crear_motor
from .plantilla import crear_plantilla
from .semillas import cargar_catalogo, cargar_locales


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="orden", required=True)
    p_usuario = sub.add_parser("crear-usuario")
    p_usuario.add_argument("nombre")
    p_locales = sub.add_parser("cargar-locales")
    p_locales.add_argument("archivo", type=Path)
    p_catalogo = sub.add_parser("cargar-catalogo")
    p_catalogo.add_argument("archivo", type=Path)
    p_plantilla = sub.add_parser("crear-plantilla")
    p_plantilla.add_argument("destino", type=Path, nargs="?")
    args = parser.parse_args(argv)

    config = Config.desde_entorno()
    if args.orden == "crear-plantilla":
        print("Plantilla creada en", crear_plantilla(args.destino or config.plantilla_path))
        return

    motor = crear_motor(config.database_url)
    Base.metadata.create_all(motor)
    with crear_fabrica_sesiones(motor)() as s:
        if args.orden == "crear-usuario":
            clave = getpass.getpass("Contraseña: ")
            if clave != getpass.getpass("Repite la contraseña: "):
                raise SystemExit("Las contraseñas no coinciden.")
            crear_usuario(s, args.nombre, clave)
            print("Usuario creado:", args.nombre)
        elif args.orden == "cargar-locales":
            print("Locales cargados:", cargar_locales(s, args.archivo))
        elif args.orden == "cargar-catalogo":
            print("Ítems del catálogo cargados:", cargar_catalogo(s, args.archivo))


if __name__ == "__main__":
    main()
