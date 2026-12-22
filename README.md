# Sistema de casos · versión servidor

Aplicación web para llevar los casos de mantención de puertas automáticas y portillones, desde que llega el aviso hasta que se archiva la hoja firmada:

- **Nueva orden**: convierte el aviso de un portal de proveedores (texto pegado o foto) en una **orden de trabajo de servicio** en Excel, con correlativo diario, registro histórico y control de duplicados.
- **Levantamiento**: la dupla de técnicos registra la visita en terreno desde el celular, con un cuestionario guiado y fotos.
- **Hoja final**: la oficina completa la orden con los datos de la visita.
- **Seguimiento**: en qué paso va cada ticket y cuál es el siguiente.

Es la versión independiente de Google de un sistema que nació en **Google Apps Script** (hojas de cálculo + Drive). Esta versión corre en un servidor propio con **Python, FastAPI y PostgreSQL**, empaquetada con **Docker Compose**.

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

### Menú de inicio

La página abre con un menú de cuatro botones, en el orden del flujo: **Nueva orden**, **Levantamiento**, **Hoja final** y **Seguimiento**. El historial de órdenes queda como enlace aparte.

### Levantamiento (app para el celular)

Página pensada para el teléfono (`/levantamiento`), con la misma lógica que la app de levantamiento de la versión Apps Script:

1. **Registro**: ticket, tipo, cliente, local (buscador sobre la base de locales), identificación y ubicación del equipo, marca, modelo y garantía. Al escribir el ticket se precargan los datos de la orden inicial y se avisa si el local no coincide (doble chequeo papel / digital).
2. **Recepción, seguridad, reconocer y localizar**: familia del equipo, síntoma, riesgo inmediato y una cadena de preguntas Sí/No; el primer No propone el bloque de la falla (ALI, CTL, ENT, SAL, MOT, MEC, COM, CAB) con su prueba y acción rápida.
3. **Cierre**: falla encontrada, repuestos del catálogo (los vidrios piden medidas), servicios, resultado (**Resuelto** o **Monitorear**), estado al salir, horas y observaciones.
4. **Fotos**: mínimo 6, cada una con su descripción. El teléfono las reduce antes de enviarlas.

El borrador queda guardado en el teléfono mientras se completa. Al guardar, el caso recibe un ID `AAAA-NNNN`, las fotos quedan en el disco del servidor (`FOTOS_PATH/<ticket>/<fecha>_<ID>/`) y se puede descargar la **hoja del caso** en Excel: la orden de trabajo llenada con el levantamiento y una pestaña con todo el detalle.

### Seguimiento

Bitácora de etapas por ticket. La orden inicial abre el caso y un levantamiento guardado lo avanza solo; el resto se anota a mano o con el botón que aparece al completar la hoja final.

| Emergencia | Normal |
|---|---|
| Aviso recibido → Dupla enviada → Levantamiento hecho → Emergencia ejecutada → Hoja final lista → Ejecutado y firmado → Subido y archivado | Aviso recibido → Levantamiento hecho → Hoja final lista → Ejecutado y firmado → Subido y archivado |

La lista muestra primero los casos abiertos y las emergencias, con el siguiente paso de cada uno. Los cerrados se ven 7 días; después aparecen solo al buscar por ticket o local.

## Capturas

Imágenes generadas desde la aplicación en ejecución, con los locales ficticios de `datos/locales_ficticios.csv`. Son de la primera versión, cuando la página tenía pestañas en vez del menú de inicio; los formularios son los mismos (la pestaña Completar orden hoy se llama Hoja final).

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
| Seguimiento | Etapas por ticket, siguiente paso, lista de casos | `app/seguimiento.py` |
| Levantamiento | Cuestionario, validación, fotos en disco, hoja del caso | `app/levantamiento.py`, `app/static/levantamiento.js` |
| Plantilla | Plantilla genérica y llenado de celdas | `app/plantilla.py` |
| Fotos | Gemini con reintentos, cambio de modelo y aviso de cupo diario | `app/gemini.py` |
| Web | Página, API, inicio de sesión | `app/main.py`, `app/templates/`, `app/static/` |
| Datos | Tablas `locales`, `solicitudes`, `usuarios`, `seguimiento`, `catalogo`, `levantamientos`, `fotos_levantamiento` | `app/models.py` |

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
| Hoja `Seguimiento` | Tabla `seguimiento` |
| App de levantamiento (proyecto aparte, `URL_LEVANTAMIENTO`) | Página `/levantamiento` en la misma aplicación |
| Hojas `Casos` y `Fotos` del Registro de casos | Tablas `levantamientos` y `fotos_levantamiento` |
| Carpeta del ticket y fotos en Drive | Carpeta del ticket en `FOTOS_PATH` |
| Hoja del caso (copia de la plantilla en Drive) | Excel generado al momento (`/api/levantamientos/{id}/excel`) |
| Documento "Historial" del ticket | Página `/levantamientos/{id}` y enlaces en Seguimiento |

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
docker compose exec app python -m app.cli cargar-catalogo /app/datos/mi_catalogo.csv
```

El CSV de locales lleva las columnas `numero,formato,nombre,direccion` (ver `datos/locales_ficticios.csv`). El formato de cada local es también el cliente que propone la app de levantamiento.

El catálogo de repuestos lleva `item,grupo,equipo,unidad`. Si la tabla está vacía al arrancar se carga uno genérico (`app/recursos/catalogo_generico.csv`). Los ítems con grupo `Servicio` aparecen como casillas en la app y los de grupo `Vidrios` piden medidas. La columna `equipo` (`Puerta automática`, `Portillón automático`, `Portillón manual`, `Portillón hidráulico`) ordena las sugerencias según la familia del equipo.

`TICKET_PREFIJO` (opcional) es el inicio habitual de los tickets del portal; la app avisa, sin bloquear, cuando un ticket no empieza así.

Para usar una plantilla propia, copia el `.xlsx` al volumen `datos_app` como `/app/datos/plantilla_orden.xlsx`. Debe tener la hoja `Orden de trabajo de servicio` con el mismo mapa de celdas (`CELDA` en `app/plantilla.py`: correlativo en G8, local en C9, motivo en C14, materiales en filas 19 a 25, técnicos en 28 y 29, etc.).

### Respaldos

El servicio `respaldo` guarda una copia comprimida de la base cada 24 horas en `./respaldos` y borra las de más de `DIAS_RESPALDO` días. En la misma pasada copia las fotos nuevas de los levantamientos en `./respaldos/fotos` (las fotos no cambian una vez guardadas). Para restaurar la base:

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
pytest -q        # 130 pruebas: lector, lógica, plantilla, Gemini simulado, seguimiento, levantamiento y API
ruff check .
```

Además, `tests/ui/e2e.js` recorre la interfaz completa en jsdom contra la aplicación corriendo: menú, levantamiento con fotos, seguimiento y hoja final.

GitHub Actions corre todo en cada push (`.github/workflows/pruebas.yml`). Las pruebas de Gemini usan un transporte simulado: no gastan cupo ni necesitan clave.

## Seguridad

- Contraseñas con bcrypt; cookie de sesión firmada, `SameSite=Strict` y `Secure` detrás de HTTPS.
- Bloqueo temporal tras 5 intentos fallidos de inicio de sesión.
- Las llamadas a la API exigen una cabecera propia de la página (protección básica contra CSRF).
- Las fotos se aceptan solo si sus primeros bytes son de JPG, PNG o WEBP, con tope de 8 MB cada una y 30 por caso; se sirven solo con sesión iniciada.
- La app de levantamiento guarda solo los campos que conoce y descarta repuestos que no están en el catálogo.
- La app escucha solo en `127.0.0.1`; hacia afuera se publica con Caddy o el túnel.
- Las claves viven en `.env`, que no se sube al repositorio.

## Próximos pasos

- Migraciones con Alembic (hoy las tablas se crean al arrancar).
- Exportar la orden en PDF.
- Etapa 2: trabajo armado y hoja de cierre en la orden.
- Llevar la hoja del caso del levantamiento a la hoja final sin volver a escribir los datos.
- Pantalla para administrar locales y usuarios.
