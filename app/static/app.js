"use strict";

const $ = (id) => document.getElementById(id);

async function api(ruta, opciones = {}) {
  const resp = await fetch(ruta, {
    ...opciones,
    headers: { "X-Solicitud": "pagina", ...(opciones.headers || {}) },
  });
  if (resp.status === 401) { location.href = "/login"; return null; }
  const datos = await resp.json().catch(() => ({}));
  if (!resp.ok) throw new Error(datos.detail ? String(datos.detail) : "Error " + resp.status);
  return datos;
}

const postJson = (ruta, cuerpo) =>
  api(ruta, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(cuerpo) });

function el(etiqueta, props = {}, ...hijos) {
  const nodo = Object.assign(document.createElement(etiqueta), props);
  hijos.flat().forEach((h) => nodo.append(h));
  return nodo;
}

function mostrarError(contenedor, err) {
  contenedor.replaceChildren(el("p", { className: "error", textContent: err.message }));
}

async function conBoton(boton, tarea) {
  boton.disabled = true;
  try { await tarea(); } finally { boton.disabled = false; }
}

// ------------------------------------------------------- menú de inicio
const TITULOS = {
  inicio: "Sistema de casos", nueva: "Nueva orden", completar: "Hoja final",
  seguimiento: "Seguimiento", historial: "Historial de órdenes",
};

function mostrarVista() {
  const vista = TITULOS[location.hash.slice(1)] ? location.hash.slice(1) : "inicio";
  document.querySelectorAll(".vista").forEach((v) => (v.hidden = v.id !== vista));
  $("titulo").textContent = TITULOS[vista];
  $("btnInicio").hidden = vista === "inicio";
  window.scrollTo(0, 0);
  if (vista === "historial") cargarHistorial();
  if (vista === "seguimiento") cargarSeguimiento();
}
window.addEventListener("hashchange", mostrarVista);

// ------------------------------------------------------------ nueva orden
const foto = $("foto");
if (foto) {
  foto.addEventListener("change", async () => {
    const archivo = foto.files[0];
    if (!archivo) return;
    const datos = new FormData();
    datos.append("foto", archivo);
    $("vistaPrevia").replaceChildren(el("p", { textContent: "Leyendo la imagen…" }));
    try {
      const r = await api("/api/imagen", { method: "POST", body: datos });
      if (r) {
        $("texto").value = ($("texto").value.trim() ? $("texto").value.trim() + "\n\n" : "") + r.texto;
        $("vistaPrevia").replaceChildren();
      }
    } catch (err) {
      mostrarError($("vistaPrevia"), err);
    } finally {
      foto.value = "";
    }
  });
}

function tarjetaPrevia(o) {
  const dl = el("dl");
  [["Prioridad", o.prioridad], ["Local", o.local], ["Dirección", o.direccion],
   ["Sector", o.sector], ["Motivo", o.motivo]].forEach(([k, v]) =>
    dl.append(el("dt", { textContent: k }), el("dd", { textContent: v || "—" })));
  const forzar = el("input", { type: "checkbox", value: o.ticket, className: "forzar" });
  forzar.style.width = "auto";
  return el("div", { className: "tarjeta" },
    el("h3", { textContent: "Ticket " + o.ticket }),
    dl,
    o.avisos.map((a) => el("p", { className: "aviso", textContent: "⚠ " + a })),
    o.existente ? el("label", {}, forzar, " Crear otra orden aunque ya exista") : ""
  );
}

$("btnRevisar").addEventListener("click", (e) => conBoton(e.target, async () => {
  $("resultados").replaceChildren();
  try {
    const lista = await postJson("/api/previsualizar", { texto: $("texto").value });
    if (!lista) return;
    $("vistaPrevia").replaceChildren(...lista.map(tarjetaPrevia));
    $("btnCrear").hidden = lista.length === 0;
  } catch (err) {
    $("btnCrear").hidden = true;
    mostrarError($("vistaPrevia"), err);
  }
}));

$("btnCrear").addEventListener("click", (e) => conBoton(e.target, async () => {
  const forzar = [...document.querySelectorAll(".forzar:checked")].map((c) => c.value);
  try {
    const lista = await postJson("/api/ordenes", { texto: $("texto").value, forzar });
    if (!lista) return;
    $("resultados").replaceChildren(...lista.map((r) => {
      if (r.error) return el("p", { className: "error", textContent: `Ticket ${r.ticket}: ${r.error}` });
      const enlace = el("a", { href: `/api/ordenes/${r.id}/excel`, textContent: "Descargar Excel" });
      const texto = r.duplicado ? "ya tenía la orden" : "orden creada";
      return el("p", { className: r.duplicado ? "aviso" : "ok" },
        `Ticket ${r.ticket}: ${texto} ${r.correlativo}. `, enlace, r.aviso ? " " + r.aviso : "");
    }));
    $("btnCrear").hidden = true;
  } catch (err) {
    mostrarError($("resultados"), err);
  }
}));

// -------------------------------------------------------- completar orden
$("btnGuardar").addEventListener("click", (e) => conBoton(e.target, async () => {
  const ticket = $("ticketC").value.trim();
  const salida = $("resultadoCompletar");
  if (!ticket) return mostrarError(salida, new Error("Escribe el N° de ticket."));
  try {
    const r = await postJson(`/api/ordenes/${encodeURIComponent(ticket)}/completar`, {
      hora_entrada: $("horaEntrada").value,
      hora_salida: $("horaSalida").value,
      fecha_inicio: $("fechaInicio").value,
      fecha_termino: $("fechaTermino").value,
      tecnicos: parseInt($("tecnicos").value, 10) || 0,
      turno: $("turno").value,
      resumen: $("resumen").value,
      materiales: $("materiales").value.split("\n"),
    });
    if (!r) return;
    salida.replaceChildren(el("p", { className: "ok" },
      `Orden ${r.correlativo}: ${r.cambios.join(", ")}. `,
      el("a", { href: `/api/ordenes/${r.id}/excel`, textContent: "Descargar Excel" })));
    botonEtapa(salida, r.ticket, "Hoja final lista");
  } catch (err) {
    mostrarError(salida, err);
  }
}));

// ---------------------------------------------------------------- historial
async function cargarHistorial() {
  const cuerpo = $("filasHistorial");
  try {
    const filas = await api("/api/ordenes?limite=50");
    if (!filas) return;
    cuerpo.replaceChildren(...filas.map((o) => el("tr", {},
      el("td", { textContent: o.correlativo }), el("td", { textContent: o.ticket }),
      el("td", { textContent: o.local }), el("td", { textContent: o.estado }),
      el("td", {}, el("a", { href: `/api/ordenes/${o.id}/excel`, textContent: "Excel" })))));
  } catch (err) {
    cuerpo.replaceChildren(el("tr", {}, el("td", { colSpan: 5, className: "error", textContent: err.message })));
  }
}

// -------------------------------------------------------------- seguimiento
function dato(padre, etiqueta, valor) {
  if (!valor) return;
  padre.append(el("p", { className: "dato" }, el("b", { textContent: etiqueta + ": " }), valor));
}

function botonEtapa(padre, ticket, etapa) {
  const b = el("button", { className: "chico secundario-claro", textContent: "Anotar: " + etapa });
  b.addEventListener("click", () => conBoton(b, async () => {
    try {
      const r = await postJson("/api/seguimiento", { ticket, etapa, nota: "" });
      if (!r) return;
      b.hidden = true;
      padre.append(el("p", { className: "nota" }, `Anotado: ${r.caso.etapa}. Siguiente paso: ${r.caso.siguiente}`));
      if (r.aviso) padre.append(el("p", { className: "aviso", textContent: r.aviso }));
    } catch (err) {
      padre.append(el("p", { className: "error", textContent: err.message }));
    }
  }));
  padre.append(b);
}

function tarjetaCaso(c) {
  const t = el("h3", { textContent: `Ticket ${c.ticket} · ${c.prioridad || "sin prioridad"}` });
  if (c.emergencia && !c.cerrado) t.className = "urgente";
  const card = el("div", { className: "tarjeta" + (c.cerrado ? " cerrado" : "") }, t);
  dato(card, "Local", c.local);
  dato(card, "Aviso", c.fecha_aviso);
  dato(card, "Etapa", c.etapa + (c.fecha_etapa ? ` (${c.fecha_etapa})` : "") +
    (c.origen === "App de levantamiento" ? " · según la app" : ""));
  card.append(el("p", { className: "paso", textContent: (c.cerrado ? "" : "Siguiente paso: ") + c.siguiente }));
  if (c.historial.length) card.append(el("p", { className: "hist", textContent: c.historial.join("\n") }));
  const enlaces = el("p", { className: "dato" },
    el("a", { href: `/api/ordenes/${c.orden_id}/excel`, textContent: "Orden " + c.correlativo }));
  c.levantamientos.forEach((l) => enlaces.append(" · ",
    el("a", { href: `/levantamientos/${l.id}`, textContent: "Levantamiento " + l.id_caso })));
  card.append(enlaces);
  if (!c.cerrado) {
    const b = el("button", { className: "chico", textContent: "Registrar etapa" });
    b.addEventListener("click", () => {
      $("ticketS").value = c.ticket;
      if (c.sugerida) $("etapaS").value = c.sugerida;
      $("resS").replaceChildren();
      $("ticketS").scrollIntoView({ behavior: "smooth" });
    });
    card.append(b);
  }
  return card;
}

async function cargarSeguimiento() {
  const lista = $("listaS");
  $("totalS").textContent = "Cargando…";
  lista.replaceChildren();
  try {
    const r = await api("/api/seguimiento?filtro=" + encodeURIComponent($("filtroS").value.trim()));
    if (!r) return;
    $("totalS").textContent = `${r.abiertos} abierto(s) de ${r.total} mostrado(s)` +
      (r.total > r.casos.length ? ` (se ven los primeros ${r.casos.length})` : "");
    lista.replaceChildren(...(r.casos.length ? r.casos.map(tarjetaCaso)
      : [el("p", { className: "dato", textContent: "No hay casos para mostrar." })]));
  } catch (err) {
    $("totalS").textContent = "";
    mostrarError(lista, err);
  }
}

$("btnBuscarS").addEventListener("click", cargarSeguimiento);
$("filtroS").addEventListener("keydown", (e) => { if (e.key === "Enter") cargarSeguimiento(); });

$("btnEtapa").addEventListener("click", (e) => conBoton(e.target, async () => {
  const res = $("resS");
  const ticket = $("ticketS").value.trim();
  if (!ticket) return mostrarError(res, new Error("Escribe el N° de ticket."));
  try {
    const r = await postJson("/api/seguimiento", { ticket, etapa: $("etapaS").value, nota: $("notaS").value });
    if (!r) return;
    res.replaceChildren(tarjetaCaso(r.caso));
    if (r.aviso) res.append(el("p", { className: "aviso", textContent: r.aviso }));
    $("notaS").value = "";
    cargarSeguimiento();
  } catch (err) {
    mostrarError(res, err);
  }
}));

mostrarVista();
