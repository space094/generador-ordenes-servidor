// Prueba de punta a punta de la interfaz: las páginas reales, servidas por la
// aplicación, se cargan en jsdom y se recorren como lo haría una persona.
//
//   npm install --prefix tests/ui jsdom@26.1.0
//   (la aplicación corriendo con una base vacía, ver .github/workflows/pruebas.yml)
//   node tests/ui/e2e.js tests/ui/aviso.txt
const { JSDOM, VirtualConsole } = require('jsdom');
const BASE = process.env.BASE || 'http://127.0.0.1:8765';
const USUARIO = process.env.ADMIN_USUARIO || 'admin';
const CLAVE = process.env.ADMIN_CLAVE || 'clave-de-prueba-123';
let ok = 0, mal = 0;
const t = (c, m) => { if (c) ok++; else { mal++; console.log('FALLA:', m); } };
const espera = (ms) => new Promise(r => setTimeout(r, ms || 60));
let cookie = '';

async function nodeFetch(ruta, opciones) {
  opciones = opciones || {};
  const headers = Object.assign({}, opciones.headers || {}, { cookie });
  return fetch(BASE + ruta, Object.assign({}, opciones, { headers, redirect: 'manual' }));
}

async function pagina(ruta, script) {
  let html = await (await nodeFetch(ruta)).text();
  const js = await (await nodeFetch(script)).text();
  html = html.replace(`<script src="${script}"></script>`, '');
  const errores = [];
  const vc = new VirtualConsole();
  vc.on('jsdomError', (e) => errores.push(e.message));
  vc.on('error', (e) => errores.push(String(e)));
  const dom = new JSDOM(html, { url: BASE + ruta, runScripts: 'dangerously', virtualConsole: vc, pretendToBeVisual: true,
    beforeParse(w) {
      w.Element.prototype.scrollIntoView = function () {};
      w.scrollTo = function () {};
      w.confirm = () => true;
      w.fetch = async (url, op) => {
        op = Object.assign({}, op || {});
        if (op.body && op.body.constructor && op.body.constructor.name === 'FormData') {
          const fd = new FormData();
          for (const [k, v] of op.body.entries()) {
            if (typeof v === 'string') fd.append(k, v);
            else {
              const buf = await new Promise((res, rej) => { const fr = new w.FileReader(); fr.onload = () => res(fr.result); fr.onerror = rej; fr.readAsArrayBuffer(v); });
              fd.append(k, new Blob([Buffer.from(buf)], { type: v.type }), v.name);
            }
          }
          op.body = fd;
        }
        const r = await nodeFetch(url, op);
        const cuerpo = await r.text();
        return { status: r.status, ok: r.ok, json: async () => JSON.parse(cuerpo) };
      };
    } });
  const s = dom.window.document.createElement('script');
  s.textContent = js;
  dom.window.document.body.appendChild(s);
  return { dom, w: dom.window, d: dom.window.document, errores };
}

(async () => {
  const login = await fetch(BASE + '/login', { method: 'POST', redirect: 'manual',
    body: new URLSearchParams({ usuario: USUARIO, clave: CLAVE }) });
  cookie = login.headers.get('set-cookie').split(';')[0];
  t(login.status === 303, 'login');
  const aviso = require('fs').readFileSync(process.argv[2], 'utf8');
  const crear = await nodeFetch('/api/ordenes', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Solicitud': 'pagina' }, body: JSON.stringify({ texto: aviso }) });
  t(crear.status === 200, 'crear orden');

  // ---------------- app de levantamiento
  const L = await pagina('/levantamiento', '/static/levantamiento.js');
  await espera(500);
  t(L.w.LOCALES.length > 0, 'locales cargados');
  t(L.w.SERVICIOS.length === 4 && L.w.CLIENTES.indexOf('TIENDA') >= 0, 'servicios y clientes del servidor');
  t(L.w.estado.r.tecnico === USUARIO, 'técnico = usuario');
  const ticket = L.d.getElementById('in_R01');
  ticket.value = '7000-0001';
  ticket.dispatchEvent(new L.w.Event('input'));
  await espera(1600);
  t(L.w.consulta && L.w.consulta.orden && L.w.consulta.orden.nLocal === '101', 'orden precargada');
  t(L.w.estado.r.R03_num === '101' && L.w.estado.r.R02 === 'TIENDA' && L.w.estado.r.tipo_ticket === 'Emergencia', 'campos de la orden');
  t(L.d.getElementById('ordenInfo').textContent.indexOf('Orden del generador') >= 0, 'caja de la orden');
  const clic = (q, texto) => {
    const b = [...L.d.querySelectorAll('#q_' + q + ' .op')].find(x => x.textContent === texto);
    if (!b) { t(false, 'opción ' + q + ' ' + texto); return; }
    b.click();
  };
  const escribir = (id, v) => { const e = L.d.getElementById(id); e.value = v; e.dispatchEvent(new L.w.Event('input')); };
  escribir('in_identificacion', 'Acceso 1');
  clic('R05', 'Acceso clientes'); clic('marca', 'Label'); clic('R04', 'Eterna'); clic('kit', 'No');
  clic('P01', 'PAC corredera'); clic('P02', 'No abre'); clic('P06', 'No'); clic('P07', 'Sí');
  clic('P08', 'Sí'); clic('P09', 'No'); clic('P10', 'No');
  t(L.w.estado.r.P16 === 'ALI', 'bloque propuesto ALI');
  t(L.d.getElementById('q_P16').textContent.indexOf('ALI · fusible') >= 0, 'decisión rápida');
  clic('falla', 'No abre'); clic('servicios', 'Calibración de sensores');
  clic('P18', 'Resuelto'); clic('estado_salida', 'Operativa'); clic('horario', 'Diurno');
  escribir('buscaRepuesto', 'radar');
  const rep = [...L.d.querySelectorAll('#q_repuestos .op')].find(x => x.textContent === '+ Sensor radar');
  t(!!rep, 'catálogo filtra'); rep && rep.click();
  const jpg = 'data:image/jpeg;base64,' + Buffer.from([0xff, 0xd8, 0xff, 0xe0, 1, 2, 3, 4]).toString('base64');
  L.w.estado.fotos.forEach((f) => { f.datos = jpg; });
  L.w.dibujar();
  t(L.w.faltantes(L.w.estado.r, L.w.estado.fotos).length === 0, 'sin faltantes: ' + L.w.faltantes(L.w.estado.r, L.w.estado.fotos));
  L.d.getElementById('btnGuardar').click();
  await espera(800);
  const listo = L.d.getElementById('app').textContent;
  t(listo.indexOf('Caso guardado') >= 0 && listo.indexOf('Local coincide con la orden') >= 0, 'caso guardado: ' + listo.slice(0, 200));
  const enlace = L.d.querySelector('a[href^="/levantamientos/"]');
  t(!!enlace, 'enlace al levantamiento');
  t(L.errores.length === 0, 'errores levantamiento: ' + L.errores.join(' | '));

  // ---------------- menú de inicio y seguimiento
  const M = await pagina('/', '/static/app.js');
  await espera(200);
  t(!M.d.getElementById('inicio').hidden && M.d.getElementById('seguimiento').hidden, 'abre en el menú');
  t(M.d.querySelectorAll('.menu a').length === 4, 'cuatro botones');
  M.w.location.hash = '#nueva';
  await espera(100);
  t(!M.d.getElementById('nueva').hidden && M.d.getElementById('titulo').textContent === 'Nueva orden', 'Nueva orden');
  t(!M.d.getElementById('btnInicio').hidden, 'volver al inicio visible');
  M.w.location.hash = '#seguimiento';
  await espera(400);
  const lista = M.d.getElementById('listaS').textContent;
  t(lista.indexOf('Levantamiento hecho') >= 0 && lista.indexOf('Levantamiento 20') >= 0, 'seguimiento muestra el levantamiento: ' + lista.slice(0, 300));
  t(M.d.getElementById('totalS').textContent.indexOf('1 abierto') === 0, 'total');
  [...M.d.querySelectorAll('#listaS button')].find(b => b.textContent === 'Registrar etapa').click();
  t(M.d.getElementById('ticketS').value === '70000001' && M.d.getElementById('etapaS').value === 'Emergencia ejecutada', 'sugerida');
  M.d.getElementById('btnEtapa').click();
  await espera(400);
  t(M.d.getElementById('resS').textContent.indexOf('Hacer la hoja final en la oficina') >= 0, 'etapa registrada');

  M.w.location.hash = '#completar';
  await espera(100);
  M.d.getElementById('ticketC').value = '70000001';
  M.d.getElementById('horaEntrada').value = '09:00';
  M.d.getElementById('horaSalida').value = '10:00';
  M.d.getElementById('fechaInicio').value = '2026-12-21';
  M.d.getElementById('tecnicos').value = '2';
  M.d.getElementById('btnGuardar').click();
  await espera(400);
  const anotar = [...M.d.querySelectorAll('#resultadoCompletar button')].find(b => b.textContent === 'Anotar: Hoja final lista');
  t(!!anotar, 'botón anotar hoja final');
  anotar && anotar.click();
  await espera(400);
  t(M.d.getElementById('resultadoCompletar').textContent.indexOf('Anotado: Hoja final lista. Siguiente paso: Firmar la hoja final') >= 0, 'hoja final anotada');
  M.w.location.hash = '#historial';
  await espera(300);
  t(M.d.getElementById('filasHistorial').children.length === 1, 'historial');
  M.w.location.hash = '';
  await espera(100);
  t(!M.d.getElementById('inicio').hidden, 'vuelve al inicio');
  t(M.errores.length === 0, 'errores menú: ' + M.errores.join(' | '));

  // página del levantamiento
  const ver = await (await nodeFetch(enlace ? enlace.getAttribute('href') : '/levantamientos/1')).text();
  t(ver.indexOf('Bloque localizado') >= 0 && (ver.match(/<img /g) || []).length === 6, 'página del levantamiento');

  console.log(`${ok} bien, ${mal} mal`);
  process.exit(mal ? 1 : 0);
})().catch((e) => { console.log('ERROR', e); process.exit(1); });
