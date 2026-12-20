# Generador de órdenes de trabajo · versión servidor

Aplicación web que convierte el aviso de un portal de proveedores (texto pegado o foto) en una **orden de trabajo de servicio** en Excel, con correlativo diario, registro histórico y control de duplicados.

Es la versión independiente de Google de un generador que nació en **Google Apps Script** (hojas de cálculo + Drive). Esta versión corre en un servidor propio con **Python, FastAPI y PostgreSQL**, empaquetada con **Docker Compose**.

> Proyecto de portafolio. Todos los datos del repositorio (locales, avisos, empresa de la plantilla) son ficticios.

## Qué hace

1. **Lee el aviso**: texto copiado del portal (uno o varios avisos juntos) o una foto/captura, que Gemini transcribe al mismo formato.
2. **Limpia los datos**: quita contacto, teléfono y correo; separa problema, causa y sector de las observaciones (con o sin etiquetas); arma un motivo corto que cabe en la celda.
3. **Busca el local** en la base de locales. Si no está, o está sin nombre, usa los datos del aviso y lo avisa.
4. **Revisa antes de crear**: vista previa con advertencias (N° de orden dudoso, campos faltantes, ticket que ya tiene orden).
5. **Crea la orden** con correlativo `ddMMaaaa-N` (N = orden del día), sin duplicar tickets salvo que se pida.
6. **Completa la orden** después de la visita: horario, técnicos, horas hombre (calculadas), trabajo y materiales.
7. **Descarga el Excel** llenado sobre la plantilla oficial (o la genérica incluida).

Corresponde a la **etapa 1** de la versión Apps Script: la orden se llena solo con los datos del aviso y de la visita.

## Capturas

Imágenes generadas desde la aplicación en ejecución, con los locales ficticios de `datos/locales_ficticios.csv`.

**Nueva orden.** Se pegan tres avisos; la vista previa advierte que un local no está en la base y luego se crean las órdenes con su correlativo.

<img src="docs/img/nueva-orden.png" alt="Pestaña Nueva orden con la vista previa de tres avisos y las órdenes creadas" width="700">

**Completar orden.** Después de la visita se agregan horario, técnicos, trabajo y materiales.

<img src="docs/img/completar-orden.png" alt="Pestaña Completar orden con los datos de la visita" width="700">

**Historial.** Últimas órdenes con su estado y enlace al Excel.

<img src="docs/img/historial.png" alt="Pestaña Historial con tres órdenes" width="700">

**Orden generada.** El Excel que se descarga, sobre la plantilla genérica incluida.

<img src="docs/img/orden-excel.png" alt="Orden de trabajo en Excel llenada con los datos del aviso y de la visita" width="700">

## Arquitectura

```mermaid
flowchart LR
    U[Navegador<br/>página web] -->|HTTPS| P[Caddy o<br/>Cloudflare Tunnel]
    P --> A[app<br/>FastAPI + Uvicorn]
    A -->|SQLAlchemy| D[(PostgreSQL)]
    A -->|openpyxl| X[Orden .xlsx]
    A -->|foto del aviso| G[API de Gemini]
    R[respaldo<br/>pg_dump diario] --> D
    R --> B[./respaldos]
```

| Pieza | Qué hace | Archivo |
|---|---|---|
| Lector del aviso | Texto del portal → datos; observaciones → problema, causa, sector; motivo | `app/parser.py` |
| Lógica | Vista previa, locales, duplicados, correlativo, completar orden | `app/servicio.py` |
| Plantilla | Plantilla genérica y llenado de celdas | `app/plantilla.py` |
| Fotos | Gemini con reintentos, cambio de modelo y aviso de cupo diario | `app/gemini.py` |
| Web | Página, API, inicio de sesión | `app/main.py`, `app/templates/`, `app/static/` |
| Datos | Tablas `locales`, `solicitudes`, `usuarios` | `app/models.py` |

### Relación con la versión Apps Script

| Apps Script | Versión servidor |
|---|---|
| Hoja `Base_Locales` | Tabla `locales` (carga desde CSV) |
| Hoja `Solicitudes` | Tabla `solicitudes` |
| `Code.gs` (`previsualizar`, `procesarTexto`, `completarOrden`) | `app/servicio.py` |
| `parsearTickets_`, `parsearObservaciones_`, `armarMotivo_` | `app/parser.py` |
| `extraerDesdeImagen` + `UrlFetchApp` | `app/gemini.py` con `httpx` |
| Copia de la plantilla en Drive | Excel generado al momento con `openpyxl` (no quedan archivos sueltos) |
| `LockService` | Restricción única en el correlativo + reintento |
| Acceso con cuenta Google | Usuario y contraseña (bcrypt) |
| `Index.html` + `google.script.run` | `index.html` + `fetch` a la API |

Diferencias a propósito:

- El Excel se arma cuando se descarga, a partir de la base. Así no hay archivos huérfanos si algo falla a medio camino.
- Un N° de orden que no tiene al menos 8 dígitos no se guarda (en Apps Script solo se advertía).
- Los saltos de línea de las observaciones leídas desde una foto se conservan como separadores, para no perder el sector.

## Levantarlo con Docker

Requisitos: Docker con el complemento Compose.

```bash
git clone <url-del-repositorio>
cd generador-ordenes-servidor
cp .env.example .env
# Edita .env: POSTGRES_PASSWORD, CLAVE_SESION y ADMIN_CLAVE como mínimo
docker compose up -d --build
```

La página queda en <http://localhost:8000>. Se entra con `ADMIN_USUARIO` y `ADMIN_CLAVE` del `.env`.

Para probar sin el portal, pega este aviso ficticio:

```text
N° de Orden Proveedor: 70000001
Prioridad de la orden: Emergencia
Motivo de la prioridad: Solicitudes - Equipamiento - Puertas Automáticas
N° Local: 101
Nombre de Local: Centro
Dirección: Av. Siempre Viva 742
Observaciones: Problema: Puerta corredera no abre | Causa aparente: n/a | Ubicación / Sector: Acceso principal
```

### Publicarlo en internet

- **Con dominio propio y puertos abiertos**: en `.env` define `DOMINIO` y `COOKIE_SEGURA=true`, y levanta `docker compose --profile publico up -d`. Caddy obtiene el certificado HTTPS solo.
- **Sin abrir puertos del router**: crea un túnel en Cloudflare que apunte a `http://app:8000`, guarda el token en `CLOUDFLARE_TUNNEL_TOKEN`, define `COOKIE_SEGURA=true` y levanta `docker compose --profile tunel up -d`.

Para administrar el servidor a distancia conviene SSH a través de Tailscale, sin exponer el puerto 22.

### Tareas de administración

```bash
docker compose exec app python -m app.cli crear-usuario otra_persona
docker compose exec app python -m app.cli cargar-locales /app/datos/mis_locales.csv
```

El CSV de locales lleva las columnas `numero,formato,nombre,direccion` (ver `datos/locales_ficticios.csv`).

Para usar una plantilla propia, copia el `.xlsx` al volumen `datos_app` como `/app/datos/plantilla_orden.xlsx`. Debe tener la hoja `Orden de trabajo de servicio` con el mismo mapa de celdas (`CELDA` en `app/plantilla.py`: correlativo en G8, local en C9, motivo en C14, materiales en filas 19 a 25, técnicos en 28 y 29, etc.).

### Respaldos

El servicio `respaldo` guarda una copia comprimida de la base cada 24 horas en `./respaldos` y borra las de más de `DIAS_RESPALDO` días. Para restaurar:

```bash
gunzip -c respaldos/generador-AAAAMMDD-HHMM.sql.gz | docker compose exec -T db psql -U generador generador
```

Conviene copiar esa carpeta a otro equipo o a la nube; un respaldo en el mismo disco no protege contra la falla del disco.

## Desarrollo sin Docker

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
export CLAVE_SESION=$(python3 -c "import secrets; print(secrets.token_urlsafe(48))")
export ADMIN_USUARIO=admin ADMIN_CLAVE=una-clave-larga
uvicorn app.main:create_app --factory --reload
```

Sin `DATABASE_URL` usa SQLite en `datos/generador.db`.

## Pruebas

```bash
pytest -q        # 65 pruebas: lector, lógica, plantilla, Gemini simulado y API
ruff check .
```

GitHub Actions corre ambas en cada push (`.github/workflows/pruebas.yml`). Las pruebas de Gemini usan un transporte simulado: no gastan cupo ni necesitan clave.

## Seguridad

- Contraseñas con bcrypt; cookie de sesión firmada, `SameSite=Strict` y `Secure` detrás de HTTPS.
- Bloqueo temporal tras 5 intentos fallidos de inicio de sesión.
- Las llamadas a la API exigen una cabecera propia de la página (protección básica contra CSRF).
- La app escucha solo en `127.0.0.1`; hacia afuera se publica con Caddy o el túnel.
- Las claves viven en `.env`, que no se sube al repositorio.

## Próximos pasos

- Migraciones con Alembic (hoy las tablas se crean al arrancar).
- Exportar la orden en PDF.
- Etapa 2: catálogo de repuestos, trabajo armado y hoja de cierre.
- Pantalla para administrar locales y usuarios.
