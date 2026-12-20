"""Usuarios e inicio de sesión (contraseñas con bcrypt, sesión en cookie firmada)."""

from __future__ import annotations

import bcrypt
from fastapi import HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Usuario

LARGO_MINIMO = 10


def hash_clave(clave: str) -> str:
    if len(clave) < LARGO_MINIMO:
        raise ValueError(f"La contraseña debe tener al menos {LARGO_MINIMO} caracteres.")
    return bcrypt.hashpw(clave.encode(), bcrypt.gensalt()).decode()


def verificar_clave(clave: str, clave_hash: str) -> bool:
    try:
        return bcrypt.checkpw(clave.encode(), clave_hash.encode())
    except ValueError:
        return False


def crear_usuario(sesion: Session, nombre: str, clave: str) -> Usuario:
    nombre = nombre.strip()
    if not nombre:
        raise ValueError("Falta el nombre de usuario.")
    if sesion.scalar(select(Usuario).where(Usuario.nombre == nombre)):
        raise ValueError(f"El usuario {nombre} ya existe.")
    usuario = Usuario(nombre=nombre, clave_hash=hash_clave(clave))
    sesion.add(usuario)
    sesion.commit()
    return usuario


def autenticar(sesion: Session, nombre: str, clave: str) -> Usuario | None:
    usuario = sesion.scalar(select(Usuario).where(Usuario.nombre == nombre.strip()))
    if usuario and usuario.activo and verificar_clave(clave, usuario.clave_hash):
        return usuario
    return None


def usuario_actual(request: Request) -> str:
    """Dependencia de FastAPI: exige sesión iniciada."""
    nombre = request.session.get("usuario")
    if not nombre:
        raise HTTPException(status_code=401, detail="Inicia sesión para continuar.")
    return nombre
