"""Aplicación web: página, API y arranque."""

from __future__ import annotations

import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import date
from datetime import time as hora
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware

from . import gemini, semillas, servicio
from .auth import autenticar, usuario_actual
from .config import Config
from .db import Base, crear_fabrica_sesiones, crear_motor
from .models import Solicitud
from .parser import parsear_fecha, parsear_hora

CARPETA = Path(__file__).resolve().parent
INTENTOS_LOGIN, VENTANA_LOGIN_S = 5, 300


class TextoAviso(BaseModel):
    texto: str = Field(min_length=1, max_length=50_000)


class PedidoCrear(TextoAviso):
    forzar: list[str] = Field(default_factory=list, max_length=50)


class PedidoCompletar(BaseModel):
    hora_entrada: str = ""
    hora_salida: str = ""
    fecha_inicio: str = ""
    fecha_termino: str = ""
    tecnicos: int = Field(default=0, ge=0, le=10)
    turno: str = Field(default="", pattern=r"^(|DIURNO|NOCTURNO)$")
    resumen: str = Field(default="", max_length=2000)
    materiales: list[str] = Field(default_factory=list, max_length=20)


def _hora_o_error(texto: str, campo: str) -> hora | None:
    if not texto.strip():
        return None
    valor = parsear_hora(texto)
    if valor is None:
        raise servicio.ErrorGenerador(f"{campo} no tiene formato HH:MM: {texto}")
    return valor


def _fecha_o_error(texto: str, campo: str) -> date | None:
    if not texto.strip():
        return None
    try:
        return date.fromisoformat(texto)  # <input type="date"> envía AAAA-MM-DD
    except ValueError:
        pass
    valor = parsear_fecha(texto)
    if valor is None:
        raise servicio.ErrorGenerador(f"{campo} no tiene formato dd-mm-aaaa: {texto}")
    return valor


def create_app(config: Config | None = None) -> FastAPI:
    config = config or Config.desde_entorno()
    if len(config.clave_sesion) < 32:
        raise RuntimeError("CLAVE_SESION debe tener al menos 32 caracteres (ver .env.example).")

    motor = crear_motor(config.database_url)
    Sesiones = crear_fabrica_sesiones(motor)
    intentos_login: dict[str, deque] = defaultdict(deque)

    @asynccontextmanager
    async def ciclo_de_vida(_: FastAPI):
        Base.metadata.create_all(motor)
        with Sesiones() as s:
            semillas.preparar(s, config)
        yield
        motor.dispose()

    app = FastAPI(title="Generador de órdenes de trabajo", lifespan=ciclo_de_vida, docs_url=None, redoc_url=None)
    app.add_middleware(
        SessionMiddleware,
        secret_key=config.clave_sesion,
        session_cookie="sesion",
        max_age=12 * 3600,
        same_site="strict",
        https_only=config.cookie_segura,
    )
    app.mount("/static", StaticFiles(directory=CARPETA / "static"), name="static")
    plantillas = Jinja2Templates(directory=CARPETA / "templates")

    def sesion_db():
        with Sesiones() as s:
            yield s

    async def solo_desde_la_pagina(request: Request) -> None:
        """Protección simple contra envíos desde otros sitios (CSRF)."""
        if request.headers.get("x-solicitud") != "pagina":
            raise HTTPException(status_code=403, detail="Solicitud no permitida.")

    api = [Depends(usuario_actual), Depends(solo_desde_la_pagina)]

    @app.exception_handler(servicio.ErrorGenerador)
    async def _error_generador(_: Request, err: servicio.ErrorGenerador):
        return JSONResponse({"detail": str(err)}, status_code=400)

    # ------------------------------------------------------------- páginas

    @app.get("/salud")
    def salud():
        return {"estado": "ok"}

    @app.get("/login", response_class=HTMLResponse)
    def ver_login(request: Request):
        return plantillas.TemplateResponse(request, "login.html", {"error": ""})

    @app.post("/login", response_class=HTMLResponse)
    def entrar(
        request: Request,
        usuario: str = Form(...),
        clave: str = Form(...),
        s: Session = Depends(sesion_db),
    ):
        ip = request.client.host if request.client else "?"
        ahora = time.monotonic()
        cola = intentos_login[ip]
        while cola and ahora - cola[0] > VENTANA_LOGIN_S:
            cola.popleft()
        if len(cola) >= INTENTOS_LOGIN:
            return plantillas.TemplateResponse(
                request, "login.html", {"error": "Demasiados intentos. Espera unos minutos."}, status_code=429
            )
        encontrado = autenticar(s, usuario, clave)
        if not encontrado:
            cola.append(ahora)
            return plantillas.TemplateResponse(
                request, "login.html", {"error": "Usuario o contraseña incorrectos."}, status_code=401
            )
        cola.clear()
        request.session.clear()
        request.session["usuario"] = encontrado.nombre
        return RedirectResponse("/", status_code=303)

    @app.post("/logout")
    def salir(request: Request):
        request.session.clear()
        return RedirectResponse("/login", status_code=303)

    @app.get("/", response_class=HTMLResponse)
    def inicio(request: Request):
        usuario = request.session.get("usuario")
        if not usuario:
            return RedirectResponse("/login", status_code=303)
        return plantillas.TemplateResponse(
            request, "index.html", {"usuario": usuario, "con_gemini": bool(config.gemini_api_key)}
        )

    # ----------------------------------------------------------------- API

    @app.post("/api/previsualizar", dependencies=api)
    def api_previsualizar(pedido: TextoAviso, s: Session = Depends(sesion_db)):
        return servicio.previsualizar(s, pedido.texto)

    @app.post("/api/ordenes", dependencies=api)
    def api_crear(pedido: PedidoCrear, usuario: str = Depends(usuario_actual), s: Session = Depends(sesion_db)):
        return servicio.crear_ordenes(s, pedido.texto, usuario, config.zona_horaria, pedido.forzar)

    @app.get("/api/ordenes", dependencies=[Depends(usuario_actual)])
    def api_listar(limite: int = 30, s: Session = Depends(sesion_db)):
        filas = s.scalars(select(Solicitud).order_by(Solicitud.id.desc()).limit(min(max(limite, 1), 200)))
        return [
            {
                "id": o.id,
                "creada": o.creada.isoformat(),
                "ticket": o.ticket,
                "correlativo": o.correlativo,
                "local": o.nombre_local,
                "prioridad": o.prioridad,
                "estado": o.estado,
                "creada_por": o.creada_por,
            }
            for o in filas
        ]

    @app.post("/api/ordenes/{ticket}/completar", dependencies=api)
    def api_completar(ticket: str, pedido: PedidoCompletar, s: Session = Depends(sesion_db)):
        datos = servicio.DatosVisita(
            hora_entrada=_hora_o_error(pedido.hora_entrada, "Hora de entrada"),
            hora_salida=_hora_o_error(pedido.hora_salida, "Hora de salida"),
            fecha_inicio=_fecha_o_error(pedido.fecha_inicio, "Fecha de inicio"),
            fecha_termino=_fecha_o_error(pedido.fecha_termino, "Fecha de término"),
            tecnicos=pedido.tecnicos,
            turno=pedido.turno,
            resumen=pedido.resumen,
            materiales=[m.strip() for m in pedido.materiales if m.strip()],
        )
        return servicio.completar_orden(s, ticket, datos)

    @app.get("/api/ordenes/{orden_id}/excel", dependencies=[Depends(usuario_actual)])
    def api_excel(orden_id: int, s: Session = Depends(sesion_db)):
        orden = s.get(Solicitud, orden_id)
        if not orden:
            raise HTTPException(status_code=404, detail="No existe esa orden.")
        contenido = servicio.generar_excel(s, orden, config.plantilla_path)
        nombre = servicio.nombre_archivo(orden, config.zona_horaria)
        return Response(
            content=contenido,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{nombre}"'},
        )

    @app.post("/api/imagen", dependencies=api)
    async def api_imagen(foto: UploadFile = File(...)):
        datos = await foto.read(gemini.MAX_BYTES_IMAGEN + 1)
        try:
            texto = gemini.extraer_desde_imagen(config.gemini_api_key, datos, foto.content_type or "")
        except gemini.ErrorGemini as err:
            raise HTTPException(status_code=502, detail=str(err)) from err
        return {"texto": texto}

    return app
