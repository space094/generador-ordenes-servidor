"use strict";
/* Levantamiento técnico: misma lógica que la app en Apps Script, con la API del servidor. */
/* ===== LÓGICA (sin DOM) ===== */
var FAMILIAS = [
  { v: 'PAC', t: 'PAC corredera' }, { v: 'PAA', t: 'PAA abatir' }, { v: 'POA', t: 'POA portillón automático' },
  { v: 'POM', t: 'POM manual' }, { v: 'POH', t: 'POH hidráulico' }
];
var BLOQUES = ['ALI', 'CTL', 'ENT', 'SAL', 'MOT', 'MEC', 'COM', 'CAB'];
var SI_NO = ['Sí', 'No'];
var MIN_FOTOS = 6;  // se actualiza con el contexto del servidor
var TICKET_PREFIJO = '';
var FOTOS_SUGERIDAS = ['Vista general', 'Placa de modelo', 'Alimentación o tablero',
  'Tarjeta de control', 'Punto de la falla', 'Medición en el instrumento'];

// Listas de los campos del levantamiento.
var TIPOS_TICKET = ['Emergencia', 'Normal', 'Activo', 'Mantención', 'Garantía', 'Instalación'];
var UBICACIONES = ['Acceso clientes', 'Salida', 'Estacionamiento', 'Subterráneo', 'Lineal de cajas', 'Otro'];
var MARCAS = ['Label', 'Manusa', 'Stanley', 'Ditec', 'BFT', 'DMC', 'Inducrom', 'Otra', 'No identificada'];
var MODELOS = ['Eterna', 'Evolus', 'Visio', 'Activa+', 'Bravo', 'MC521', 'L-20', 'Super 7', 'Otro', 'No identificado'];
var COLORES = ['Mate', 'Gris', 'Blanco', 'Negro', 'Otro'];
var FALLAS = ['Vidrio roto', 'Descarrilada/golpeada', 'No abre', 'No cierra', 'Ruido', 'Sensor', 'Motor/tarjeta', 'Estructura/soldadura', 'Otro'];
var SERVICIOS = [];  // ítems del catálogo con grupo "Servicio", vienen del servidor
var CLIENTES = ['Otro'];  // formatos de la base de locales, vienen del servidor
var EQUIPO_POR_FAMILIA = { PAC: 'Puerta automática', PAA: 'Puerta automática', POA: 'Portillón automático',
  POM: 'Portillón manual', POH: 'Portillón hidráulico' };

// Partes y preguntas, en el orden del levantamiento.
var PARTES = [
  { id: 'T', titulo: 'Técnico', min: '', preguntas: [
    { id: 'tecnico', txt: 'Técnico', tipo: 'texto', ob: true, ph: 'Nombre o correo' }
  ]},
  { id: 'R', titulo: 'R · Registro', min: '1 min', preguntas: [
    { id: 'R01', txt: 'ID del ticket', tipo: 'texto', ob: true, ph: 'Ej.: 70000001' },
    { id: 'tipo_ticket', txt: 'Tipo de ticket', tipo: 'una', ob: true, ops: TIPOS_TICKET },
    { id: 'R02', txt: 'Cliente', tipo: 'una', ob: true, otro: 'R02_otro', ops: CLIENTES },
    { id: 'R03', txt: 'Local', tipo: 'local', ob: true },
    { id: 'identificacion', txt: 'Identificación en el local', tipo: 'texto', ob: true, ph: 'Beta N° / Caja N° / nombre del acceso' },
    { id: 'R05', txt: 'Ubicación física dentro del local', tipo: 'una', ob: true, ops: UBICACIONES,
      detalle: 'R05_det', detallePh: 'Detalle de la ubicación' },
    { id: 'marca', txt: 'Marca', tipo: 'una', ob: true, ops: MARCAS },
    { id: 'R04', txt: 'Modelo', tipo: 'una', ob: true, ops: MODELOS, otro: 'R04_otro' },
    { id: 'color', txt: 'Color de perfil', tipo: 'una', ops: COLORES, otro: 'color_otro' },
    { id: 'kit', txt: 'Kit de la empresa instalado', tipo: 'una', ob: true, ops: ['Sí', 'No', 'No sabe'] },
    { id: 'garantia', txt: '¿Es garantía?', tipo: 'una', ops: ['Sí', 'No'], otro: 'garantia_ticket', otroSi: 'Sí',
      otroPh: 'N° de ticket o cotización anterior' },
    { id: 'R06', txt: 'Fotos con descripción', tipo: 'fotos', ob: true }
  ]},
  { id: 'A', titulo: 'A · Recepción', min: '2 min', preguntas: [
    { id: 'P01', txt: 'Familia', tipo: 'una', ob: true, ops: FAMILIAS },
    { id: 'P02', txt: 'Síntoma', tipo: 'una', ob: true, otro: 'P02_otro',
      ops: ['No enciende', 'No abre', 'No cierra', 'Se detiene', 'Se reinicia', 'Ruido', 'Pierde posición',
            'Se mueve solo', 'Dispara protección', 'Otro'] },
    { id: 'P03', txt: 'Desde cuándo', tipo: 'una', ops: ['Hoy', 'Esta semana', 'Más', 'No sabe'] },
    { id: 'P04', txt: 'Frecuencia', tipo: 'una', ops: ['Siempre', 'A veces', 'Una vez'] },
    { id: 'P05', txt: 'Evento previo (varias)', tipo: 'varias', exclusivas: ['Ninguno', 'No sabe'],
      ops: ['Ninguno', 'Lluvia', 'Corte de luz', 'Golpe', 'Intervención', 'No sabe'] }
  ]},
  { id: 'B', titulo: 'B · Seguridad', min: '1 min', preguntas: [
    { id: 'P06', txt: '¿Riesgo inmediato?', tipo: 'una', ob: true, ops: SI_NO, no: 'Sí' },
    { id: 'P07', txt: '¿Zona señalizada y riesgo evaluado?', tipo: 'una', ops: SI_NO, no: 'No' }
  ]},
  { id: 'C', titulo: 'C · Reconocer', min: '3 min', preguntas: [
    { id: 'P08', txt: '¿Falla reproducida?', tipo: 'una', ops: ['Sí', 'No', 'Intermitente'] },
    { id: 'P09', txt: '¿Código de error?', tipo: 'una', ops: ['No', 'Sí'], otro: 'P09_codigo', otroSi: 'Sí', otroPh: 'Código' }
  ]},
  { id: 'D', titulo: 'D · Localizar', min: '6 min', preguntas: [
    { id: 'P10', txt: '¿Llega tensión de red?', tipo: 'una', ops: SI_NO, no: 'No', valor: 'P10_V', ayuda: 'Con tensión controlada (estado 3).' },
    { id: 'P11', txt: '¿Fuente estable con el motor en marcha?', tipo: 'una', ops: SI_NO, no: 'No', valor: 'P11_V', ayuda: 'Con tensión controlada (estado 3).' },
    { id: 'P12', txt: '¿La tarjeta enciende?', tipo: 'una', ops: SI_NO, no: 'No', ayuda: 'Con tensión controlada (estado 3).' },
    { id: 'P13', txt: '¿La entrada cambia con la orden y se libera?', tipo: 'una', ops: ['Sí', 'No activa', 'Queda activa'],
      no: ['No activa', 'Queda activa'], ayuda: 'Con tensión controlada (estado 3). Si la orden viene del control de acceso, el bloque es COM.' },
    { id: 'P14', txt: '¿Se activa la salida al motor?', tipo: 'una', ops: SI_NO, no: 'No', ayuda: 'Con tensión controlada (estado 3).' },
    { id: 'P15', txt: '¿Mecánica libre a mano?', tipo: 'una', ops: SI_NO, no: 'No', ayuda: 'Sin tensión (estado 2).' },
    { id: 'P16', txt: 'Bloque propuesto (editable)', tipo: 'bloque' }
  ]},
  { id: 'E', titulo: 'E · Cierre', min: '2 min', preguntas: [
    { id: 'falla', txt: 'Falla encontrada', tipo: 'una', ob: true, ops: FALLAS, otro: 'falla_otro' },
    { id: 'P17', txt: 'Causa probable', tipo: 'texto', ph: 'Texto corto' },
    { id: 'repuestos', txt: 'Repuestos', tipo: 'repuestos' },
    { id: 'servicios', txt: 'Servicios', tipo: 'varias', ops: SERVICIOS },
    { id: 'accion', txt: 'Acción realizada', tipo: 'texto', ph: 'Opcional' },
    { id: 'verificacion', txt: 'Verificación', tipo: 'texto', ph: 'Opcional. Ej.: diez ciclos OK' },
    { id: 'P18', txt: 'Resultado', tipo: 'una', ob: true, ops: ['Resuelto', 'Monitorear'] },
    { id: 'estado_salida', txt: 'Estado al salir', tipo: 'una', ob: true, ops: ['Operativa', 'Entrega provisoria', 'Detenida'],
      no: ['Detenida'] },
    { id: 'horario', txt: 'Horario de ejecución posible', tipo: 'una', ob: true, ops: ['Diurno', 'Apertura', 'Cierre', 'Nocturno'] },
    { id: 'hora_llegada', txt: 'Hora de llegada', tipo: 'hora' },
    { id: 'hora_salida', txt: 'Hora de salida', tipo: 'hora', ayuda: 'Si queda vacía, se usa la hora en que guardas.' },
    { id: 'P19', txt: 'Fotos', tipo: 'auto' },
    { id: 'observaciones', txt: 'Observaciones del caso', tipo: 'parrafo', max: 2000,
      ph: 'Opcional. Ej.: la foto 3 muestra la guía de piso suelta; el equipo quedó funcionando en modo manual.',
      ayuda: 'Explica lo que no se entiende bien con las fotos: qué muestran, qué se probó y qué quedó pendiente.' }
  ]}
];

function esMotorizado(r) { return ['PAC', 'PAA', 'POA'].indexOf(r.P01) >= 0; }
function esManual(r) { return ['POM', 'POH'].indexOf(r.P01) >= 0; }

/** Partes C y D: solo si no hay riesgo inmediato y P07 = Sí. */
function cdVisibles(r) { return r.P06 !== 'Sí' && r.P07 === 'Sí'; }

/** Visibilidad de cada pregunta, según el documento. */
function esVisible(id, r) {
  switch (id) {
    case 'P07': return r.P06 !== 'Sí';
    case 'P08': case 'P09': return cdVisibles(r);
    case 'P10': return cdVisibles(r) && esMotorizado(r);
    case 'P11': return esVisible('P10', r) && r.P10 === 'Sí';
    case 'P12': return esVisible('P11', r) && r.P11 === 'Sí';
    case 'P13': return esVisible('P12', r) && r.P12 === 'Sí';
    case 'P14': return esVisible('P13', r) && r.P13 === 'Sí';
    case 'P15':
      if (!cdVisibles(r)) return false;
      if (esManual(r)) return true;
      return esVisible('P14', r) && r.P14 === 'Sí';
    case 'P16': return cdVisibles(r) && !!r.P01;
    case 'color': return r.P01 === 'PAC' || r.P01 === 'PAA';
    default: return true;
  }
}

function parteVisible(idParte, r) {
  if (idParte === 'C' || idParte === 'D') return cdVisibles(r);
  return true;
}

/** Valor inicial de P16: misma fórmula IFS del documento. */
function bloquePropuesto(r) {
  if (esManual(r)) return r.P15 === 'No' ? 'MEC' : 'COM';
  if (r.P10 === 'No') return 'ALI';
  if (r.P11 === 'No') return 'ALI';
  if (r.P12 === 'No') return 'CTL';
  if (r.P13 === 'No activa' || r.P13 === 'Queda activa') return 'ENT';
  if (r.P14 === 'No') return 'SAL';
  if (r.P15 === 'No') return 'MEC';
  if (r.P08 === 'Intermitente') return 'CAB';
  return 'MOT';
}

/** La parte D está completa cuando la última pregunta visible de la cadena tiene respuesta. */
function dCompleta(r) {
  if (!cdVisibles(r) || !r.P01) return false;
  var cadena = ['P10', 'P11', 'P12', 'P13', 'P14', 'P15'];
  var ultima = null;
  for (var i = 0; i < cadena.length; i++) if (esVisible(cadena[i], r)) ultima = cadena[i];
  return !!(ultima && r[ultima]);
}

/** Pruebas de la "Decisión rápida por bloque" (anexo técnico: Protocolo de diagnóstico 2.0) que aplican al caso. */
var DECISION = {
  'ALI · fusible': ['Sin tensión: continuidad del fusible del equipo.',
    'Abierto: cambiarlo por uno del mismo valor y tipo, una sola vez. Si vuelve a abrir, no reponerlo: hay un corto en la fuente o el motor (dejarlo anotado en Observaciones).'],
  'ALI · red': ['Con tensión: tensión de red en los bornes de entrada del equipo.',
    'Sin red y con fusible sano: la falla es de la instalación del local. Avisar al cliente y registrar.'],
  'ALI · fuente': ['Con tensión: salida DC sin carga y al arrancar el motor.',
    'Sin salida con red presente, o cae fuera de la tolerancia del manual al arrancar: cambiar la fuente.'],
  'ALI · batería': ['Sin red: tensión de la batería en reposo y al mover el equipo.',
    'Cae bajo el mínimo del fabricante: cambiar la batería.'],
  'CTL · tarjeta': ['Con su alimentación medida y correcta, la tarjeta no enciende. Sin tensión, desconectar entradas y motor, y reenergizar.',
    'Sigue sin encender: cambiar la tarjeta. Si enciende, reconectar uno a uno: el que la apaga es el culpable.'],
  'ENT · no activa': ['Con tensión: LED o salida del propio sensor al activarlo.',
    'El sensor no cambia: cambiar el sensor. El sensor cambia y la tarjeta no lo ve: revisar el cable (CAB); con el cable sano, cambiar la tarjeta.'],
  'ENT · queda activa (pegada)': ['Sin tensión, soltar el sensor de su borne en la tarjeta; reenergizar y observar la entrada.',
    'La entrada se libera: limpiar y realinear el sensor; si sigue, cambiarlo. Sigue activa sin sensor: cable en corto o tarjeta.'],
  'SAL · salida al motor': ['Con tensión: tensión en bornes del motor al dar la orden.',
    'La tarjeta da la orden y no sale tensión: cambiar el módulo que tiene esa salida (tarjeta o relé externo).'],
  'MOT · motor y encoder': ['Hay tensión en bornes del motor y la mecánica está libre (P15).',
    'No gira: cambiar el motor. Gira, pero pierde posición o marca error de encoder: revisar su conector; si está bien, cambiar el encoder.'],
  'MEC · mecánica': ['Sin tensión y con el motor suelto: mover a mano todo el recorrido.',
    'Duro, trabado o con juego: ajustar o cambiar la pieza (correa, rodamiento, amortiguador).'],
  'CAB · cableado': ['Sin tensión: revisar y apretar conectores y uniones del tramo sospechoso.',
    'Conector suelto, sulfatado o cable dañado: rehacer la unión o cambiar el tramo.']
};

function decisionesPara(bloque, r) {
  var claves = [];
  if (bloque === 'ALI') {
    if (r.P10 === 'No') claves = ['ALI · fusible', 'ALI · red'];
    else if (r.P11 === 'No') claves = ['ALI · fuente', 'ALI · batería'];
    else claves = ['ALI · fusible', 'ALI · red', 'ALI · fuente', 'ALI · batería'];
  } else if (bloque === 'CTL') claves = ['CTL · tarjeta'];
  else if (bloque === 'ENT') {
    if (r.P13 === 'Queda activa') claves = ['ENT · queda activa (pegada)'];
    else if (r.P13 === 'No activa') claves = ['ENT · no activa'];
    else claves = ['ENT · no activa', 'ENT · queda activa (pegada)'];
  } else if (bloque === 'SAL') claves = ['SAL · salida al motor'];
  else if (bloque === 'MOT') claves = ['MOT · motor y encoder'];
  else if (bloque === 'MEC') claves = ['MEC · mecánica'];
  else if (bloque === 'CAB') claves = ['CAB · cableado'];
  return claves.map(function (k) { return { titulo: k, prueba: DECISION[k][0], accion: DECISION[k][1] }; });
}

/** Limpia respuestas de preguntas que quedaron ocultas. */
function limpiarOcultas(r) {
  var x = JSON.parse(JSON.stringify(r));
  ['P07', 'P08', 'P09', 'P10', 'P11', 'P12', 'P13', 'P14', 'P15', 'P16'].forEach(function (id) {
    if (!esVisible(id, x)) {
      x[id] = '';
      if (id === 'P09') x.P09_codigo = '';
      if (id === 'P10') x.P10_V = '';
      if (id === 'P11') x.P11_V = '';
    }
  });
  if (x.P09 !== 'Sí') x.P09_codigo = '';
  if (x.R02 !== 'Otro') x.R02_otro = '';
  if (x.P02 !== 'Otro') x.P02_otro = '';
  delete x.R03_editando;
  if (x.P01 !== 'PAC' && x.P01 !== 'PAA') { x.color = ''; x.color_otro = ''; }
  if (x.color !== 'Otro') x.color_otro = '';
  if (x.garantia !== 'Sí') x.garantia_ticket = '';
  if (x.falla !== 'Otro') x.falla_otro = '';
  if (x.R04 !== 'Otro') x.R04_otro = '';
  x.repuestos = (x.repuestos || []).filter(function (p) { return p.item && Number(p.cantidad) > 0; }).map(function (p) {
    var y = { item: p.item, cantidad: Number(p.cantidad), detalle: p.detalle || '' };
    if (p.vidrio) { y.ancho = p.ancho || ''; y.alto = p.alto || ''; y.espesor = p.espesor || ''; y.corte = p.corte || ''; }
    return y;
  });
  return x;
}

/** Mismo criterio que el servidor para el nombre de la carpeta del ticket. */
function normalizarTicket(t) {
  var x = String(t == null ? '' : t).trim();
  if (/^[\d\s.\-]+$/.test(x)) x = x.replace(/[\s.\-]/g, '');
  x = x.replace(/[\\\/:*?"<>|#%]/g, ' ').replace(/\s+/g, ' ').trim();
  return x.slice(0, 60);
}

/** Aviso, no bloqueo: los tickets del portal suelen empezar con el mismo prefijo (TICKET_PREFIJO). */
function ticketConFormatoHabitual(t) {
  if (!TICKET_PREFIJO) return true;
  return t.indexOf(TICKET_PREFIJO) === 0 && /^\d+$/.test(t.slice(TICKET_PREFIJO.length)) && t.length >= TICKET_PREFIJO.length + 4;
}

function avisoTicket(t) {
  var n = normalizarTicket(t);
  if (!String(t || '').trim()) return '';
  if (!n) return 'El ID del ticket no es válido.';
  var partes = [];
  if (n !== String(t).trim()) partes.push('Se guardará como ' + n + '.');
  if (!ticketConFormatoHabitual(n)) partes.push('No tiene el formato habitual (' + TICKET_PREFIJO + '…). Revísalo; igual se puede guardar.');
  return partes.join(' ');
}

/* --- Base de locales y orden del generador --- */
function familiaDesdeMotivo(motivo) {
  var m = String(motivo || '').toLowerCase();
  if (m.indexOf('portillones manuales') >= 0 || m.indexOf('portillón manual') >= 0 || m.indexOf('portillon manual') >= 0) return 'POM';
  if (m.indexOf('portillones automáticos') >= 0 || m.indexOf('portillones automaticos') >= 0) return 'POA';
  if (m.indexOf('hidráulico') >= 0 || m.indexOf('hidraulico') >= 0) return 'POH';
  return '';
}

function numeroLocal(v) {
  var t = String(v == null ? '' : v).trim().replace(/^0+(?=\d)/, '');
  return /^\d+$/.test(t) ? t : '';
}

function sinTildes(t) { return String(t || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, ''); }

function etiquetaLocal(l) { return 'N° ' + l.n + ' · ' + l.nombre + (l.comuna ? ' (' + l.comuna + ')' : ''); }

/** Busca por número (empieza por) o por inicio de palabras en nombre, comuna, dirección o formato. */
function filtrarLocales(locales, q, max) {
  var texto = sinTildes(q).trim();
  if (!texto) return [];
  var res;
  if (/^\d+$/.test(texto)) {
    var n = numeroLocal(texto);
    res = locales.filter(function (l) { return l.n.indexOf(n) === 0; })
      .sort(function (a, b) { return (a.n === n ? -1 : 0) - (b.n === n ? -1 : 0) || a.n.length - b.n.length || Number(a.n) - Number(b.n); });
  } else {
    var palabras = texto.split(/\s+/);
    res = locales.filter(function (l) {
      var donde = sinTildes(l.nombre + ' ' + l.comuna + ' ' + l.direccion + ' ' + l.formato).split(/[^a-z0-9ñ]+/);
      return palabras.every(function (p) { return donde.some(function (w) { return w.indexOf(p) === 0; }); });
    });
  }
  return res.slice(0, max || 8);
}

function elegirLocal(r, l) {
  r.R03 = etiquetaLocal(l); r.R03_num = l.n; r.R03_dir = l.direccion || ''; r.R03_libre = false;
  if (!r.R02 && l.cliente) r.R02 = l.cliente;
}

/**
 * Precarga lo que trae la orden del generador. Solo llena campos vacíos o que la
 * orden anterior había llenado y nadie tocó (lista r.desdeOrden).
 */
function aplicarOrden(r, c) {
  var x = JSON.parse(JSON.stringify(r));
  var previos = x.desdeOrden || [];
  var libre = function (id) { return !String(x[id] || '').trim() || previos.indexOf(id) >= 0; };
  var llenos = [];
  if (!c || !c.orden) {
    previos.forEach(function (id) { x[id] = id === 'P05' ? [] : ''; if (id === 'R03') { x.R03_num = ''; x.R03_dir = ''; } if (id === 'R05') x.R05_det = ''; });
    x.desdeOrden = [];
    return x;
  }
  var o = c.orden;
  if (libre('R03')) {
    if (c.local) { x.R03 = etiquetaLocal(c.local); x.R03_num = c.local.n; x.R03_dir = c.local.direccion || ''; x.R03_libre = false; llenos.push('R03'); }
    else if (o.nLocal || o.nombreLocal) { x.R03 = (o.nLocal ? 'N° ' + o.nLocal + ' · ' : '') + o.nombreLocal; x.R03_num = o.nLocal || ''; x.R03_dir = o.direccion || ''; x.R03_libre = true; llenos.push('R03'); }
  }
  if (libre('R02') && c.local && c.local.cliente) { x.R02 = c.local.cliente; llenos.push('R02'); }
  if ((!String(x.R05_det || '').trim() || previos.indexOf('R05') >= 0) && o.sector) { x.R05_det = o.sector; llenos.push('R05'); }
  if (libre('tipo_ticket') && TIPOS_TICKET.indexOf(o.prioridad) >= 0) { x.tipo_ticket = o.prioridad; llenos.push('tipo_ticket'); }
  if (libre('P01') && c.familiaSugerida) { x.P01 = c.familiaSugerida; llenos.push('P01'); }
  previos.forEach(function (id) {
    if (llenos.indexOf(id) >= 0) return;
    if (id === 'R05') { x.R05_det = ''; return; }
    if (libre(id)) x[id] = '';
  });
  x.desdeOrden = llenos;
  return x;
}

/** Doble chequeo papel / digital, mismo texto que guarda el servidor. */
function dobleChequeo(orden, nLocalLevantamiento) {
  if (!orden) return 'Ticket sin orden registrada';
  var a = numeroLocal(orden.nLocal), b = numeroLocal(nLocalLevantamiento);
  if (!a || !b) return 'Sin N° de local para comparar';
  if (a === b) return 'Local coincide con la orden';
  return 'Local distinto: orden N° ' + a + ', levantamiento N° ' + b;
}

/* --- Repuestos del catálogo --- */
function esVidrio(catalogo, item) {
  for (var i = 0; i < catalogo.length; i++) if (catalogo[i].item === item) return catalogo[i].grupo === 'Vidrios';
  return false;
}

/** Ítems para elegir (sin los servicios, que van como casillas); sin búsqueda, los del equipo primero. */
function filtrarCatalogo(catalogo, q, familia, max) {
  var lista = catalogo.filter(function (c) { return SERVICIOS.indexOf(c.item) < 0; });
  var texto = sinTildes(q).trim();
  if (!texto) {
    var equipo = EQUIPO_POR_FAMILIA[familia];
    if (!equipo) return [];
    return lista.filter(function (c) { return c.equipo === equipo; }).slice(0, max || 8);
  }
  var palabras = texto.split(/\s+/);
  return lista.filter(function (c) {
    var donde = sinTildes(c.item + ' ' + c.grupo).split(/[^a-z0-9ñ+]+/);
    return palabras.every(function (p) { return donde.some(function (w) { return w.indexOf(p) === 0; }); });
  }).slice(0, max || 8);
}

function repuestosValidos(catalogo, lista) {
  return (lista || []).filter(function (p) {
    return p && catalogo.some(function (c) { return c.item === p.item; }) && Number(p.cantidad) > 0;
  });
}

/** Mismo texto que textoRepuesto_ del servidor. */
function textoRepuesto(catalogo, p) {
  var t = 'Provisión e instalación ' + String(p.item || '').replace(/ \(a medida\)$/, '').toLowerCase();
  if (esVidrio(catalogo, p.item)) {
    var medidas = [];
    if (p.ancho && p.alto) medidas.push('medida ' + p.ancho + ' x ' + p.alto + ' mm');
    if (p.espesor) medidas.push('espesor ' + p.espesor + ' mm');
    if (p.corte === 'Sí') medidas.push('a corte');
    if (medidas.length) t += ' ' + medidas.join(', ');
  }
  if (p.detalle) t += ' (' + String(p.detalle).trim() + ')';
  return t;
}

function fotosValidas(fotos) {
  return fotos.filter(function (f) { return f.datos && String(f.descripcion || '').trim(); }).length;
}

/** Lista de faltantes para guardar (obligatorias del documento). */
function faltantes(r, fotos) {
  var f = [];
  ['tecnico', 'R01', 'R02', 'R03', 'R04', 'R05', 'P01', 'P02', 'P06', 'P18'].forEach(function (id) {
    if (!String(r[id] || '').trim()) f.push(id);
  });
  if (String(r.R01 || '').trim() && !normalizarTicket(r.R01)) f.push('R01');
  ['tipo_ticket', 'identificacion', 'marca', 'kit', 'falla', 'estado_salida', 'horario'].forEach(function (id) {
    if (!String(r[id] || '').trim()) f.push(id);
  });
  if (r.R04 === 'Otro' && !String(r.R04_otro || '').trim()) f.push('R04');
  if (r.falla === 'Otro' && !String(r.falla_otro || '').trim()) f.push('falla');
  if (r.tipo_ticket === 'Garantía' && !r.garantia) f.push('garantia');
  if ((r.repuestos || []).some(function (p) { return p.vidrio && (!Number(p.ancho) || !Number(p.alto) || !p.espesor); })) f.push('repuestos');
  if (r.R02 === 'Otro' && !String(r.R02_otro || '').trim()) f.push('R02');
  if (r.P02 === 'Otro' && !String(r.P02_otro || '').trim()) f.push('P02');
  var conFoto = fotos.filter(function (x) { return x.datos; });
  if (fotosValidas(fotos) < MIN_FOTOS || conFoto.some(function (x) { return !String(x.descripcion || '').trim(); })) f.push('R06');
  return f.filter(function (v, i, a) { return a.indexOf(v) === i; });
}
/* ===== FIN LÓGICA ===== */

/* ===== SERVIDOR ===== */
/** Llama a la API del servidor. Sin sesión, vuelve al inicio de sesión. */
function pedir(ruta, opciones) {
  opciones = opciones || {};
  opciones.headers = Object.assign({ 'X-Solicitud': 'pagina' }, opciones.headers || {});
  return fetch(ruta, opciones).then(function (resp) {
    if (resp.status === 401) { location.href = '/login'; throw new Error('Inicia sesión para continuar.'); }
    return resp.json().catch(function () { return {}; }).then(function (datos) {
      if (!resp.ok) throw new Error(datos.detail ? String(datos.detail) : 'Error ' + resp.status);
      return datos;
    });
  });
}

/** Convierte la foto reducida (data URL) en un archivo para enviarlo. */
function aBlob(dataUrl) {
  var partes = dataUrl.split(',');
  var tipo = (partes[0].match(/^data:([^;]+)/) || [])[1] || 'image/jpeg';
  var bin = atob(partes[1]);
  var bytes = new Uint8Array(bin.length);
  for (var i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return new Blob([bytes], { type: tipo });
}
/* ===== FIN SERVIDOR ===== */

/* ===== INTERFAZ ===== */
var CLAVE_BORRADOR = 'levantamiento_borrador_v2';
var CLAVE_TECNICO = 'levantamiento_tecnico';
var estado = nuevoEstado();
var p16Manual = false;
var guardando = false;
var LOCALES = [];
var errorLocales = '';
var consulta = null;           // respuesta de consultarTicket para el ticket actual
var consultando = '';          // ticket en consulta
var temporizadorTicket = null;
var busquedaLocal = '';
var CATALOGO = [];
var busquedaRepuesto = '';
var recientes = [];

function nuevoEstado() {
  var ahora = new Date();
  var r = { P05: [], servicios: [], repuestos: [],
    hora_llegada: ('0' + ahora.getHours()).slice(-2) + ':' + ('0' + ahora.getMinutes()).slice(-2) };
  var tec = {};
  try { tec = JSON.parse(localStorage.getItem(CLAVE_TECNICO) || '{}'); } catch (e) { tec = {}; }
  r.tecnico = tec.tecnico || '';
  var fotos = FOTOS_SUGERIDAS.map(function (d) { return { descripcion: d, datos: '' }; });
  return { r: r, fotos: fotos, inicio: Date.now(), p16Manual: false };
}

function guardarBorrador() {
  try {
    var copia = { r: estado.r, inicio: estado.inicio, p16Manual: p16Manual,
      descripciones: estado.fotos.map(function (f) { return f.descripcion; }) };
    localStorage.setItem(CLAVE_BORRADOR, JSON.stringify(copia));
    localStorage.setItem(CLAVE_TECNICO, JSON.stringify({ tecnico: estado.r.tecnico }));
  } catch (e) { /* sin espacio: se sigue sin borrador */ }
}

function cargarBorrador() {
  try {
    var b = JSON.parse(localStorage.getItem(CLAVE_BORRADOR) || 'null');
    if (!b || !b.r) return false;
    estado.r = b.r; estado.inicio = b.inicio || Date.now(); p16Manual = !!b.p16Manual;
    if (!estado.r.P05) estado.r.P05 = [];
    if (!estado.r.servicios) estado.r.servicios = [];
    if (!estado.r.repuestos) estado.r.repuestos = [];
    estado.fotos = (b.descripciones || FOTOS_SUGERIDAS).map(function (d) { return { descripcion: d, datos: '' }; });
    while (estado.fotos.length < MIN_FOTOS) estado.fotos.push({ descripcion: '', datos: '' });
    return true;
  } catch (e) { return false; }
}

function el(tag, attrs, hijos) {
  var n = document.createElement(tag);
  if (attrs) Object.keys(attrs).forEach(function (k) {
    if (k === 'class') n.className = attrs[k];
    else if (k === 'text') n.textContent = attrs[k];
    else if (k.indexOf('on') === 0) n.addEventListener(k.slice(2), attrs[k]);
    else n.setAttribute(k, attrs[k]);
  });
  (hijos || []).forEach(function (h) { if (h) n.appendChild(typeof h === 'string' ? document.createTextNode(h) : h); });
  return n;
}

function valorOp(o) { return typeof o === 'string' ? o : o.v; }
function textoOp(o) { return typeof o === 'string' ? o : o.t; }

function esNo(q, v) {
  if (!q.no) return false;
  return Array.isArray(q.no) ? q.no.indexOf(v) >= 0 : q.no === v;
}

function quitarDeOrden(id) {
  var r = estado.r;
  if (r.desdeOrden) r.desdeOrden = r.desdeOrden.filter(function (x) { return x !== id; });
}

function marcarCambio(id, valor) {
  var r = estado.r;
  r[id] = valor;
  quitarDeOrden(id);
  if (id === 'tipo_ticket' && valor === 'Garantía' && !r.garantia) r.garantia = 'Sí';
  if (id === 'P16') p16Manual = true;
  if (['P01', 'P08', 'P10', 'P11', 'P12', 'P13', 'P14', 'P15'].indexOf(id) >= 0 && !p16Manual) r.P16 = '';
  guardarBorrador();
  dibujar();
}

function dibujarPregunta(q, faltan) {
  var r = estado.r;
  var caja = el('div', { class: 'preg' + (faltan.indexOf(q.id) >= 0 ? ' falta' : ''), id: 'q_' + q.id });
  var etiqueta = el('label', { class: 'tit' }, [
    /^[RP]\d\d$/.test(q.id) ? el('span', { class: 'id', text: q.id }) : null,
    q.txt, q.ob ? el('span', { class: 'ob', text: ' *' }) : null,
    (r.desdeOrden || []).indexOf(q.id) >= 0 ? el('span', { class: 'deorden', text: 'de la orden' }) : null
  ]);
  caja.appendChild(etiqueta);

  if (q.tipo === 'texto') {
    var inp = el('input', { type: 'text', placeholder: q.ph || '', autocomplete: 'off', id: 'in_' + q.id });
    inp.value = r[q.id] || '';
    var ayudaTicket = null;
    if (q.id === 'R01') {
      ayudaTicket = el('div', { class: 'ayuda', text: avisoTicket(inp.value) || 'La carpeta de fotos del caso lleva este número.' });
    }
    inp.addEventListener('input', function () {
      r[q.id] = inp.value; quitarDeOrden(q.id); guardarBorrador(); actualizarProgreso();
      if (ayudaTicket) {
        ayudaTicket.textContent = avisoTicket(inp.value) || 'La carpeta de fotos del caso lleva este número.';
        programarConsulta(inp.value);
      }
    });
    caja.appendChild(inp);
    if (ayudaTicket) { caja.appendChild(ayudaTicket); caja.appendChild(dibujarOrden()); }
  }

  if (q.tipo === 'parrafo') {
    var area = el('textarea', { placeholder: q.ph || '', id: 'in_' + q.id, maxlength: String(q.max || 2000) });
    area.value = r[q.id] || '';
    var cuenta = el('div', { class: 'ayuda', text: area.value.length + ' / ' + (q.max || 2000) });
    area.addEventListener('input', function () {
      r[q.id] = area.value; cuenta.textContent = area.value.length + ' / ' + (q.max || 2000);
      guardarBorrador(); actualizarProgreso();
    });
    caja.appendChild(area);
    caja.appendChild(cuenta);
  }

  if (q.tipo === 'una' || q.tipo === 'varias') {
    var cont = el('div', { class: 'opciones' });
    q.ops.forEach(function (o) {
      var v = valorOp(o);
      var sel = q.tipo === 'una' ? r[q.id] === v : (r[q.id] || []).indexOf(v) >= 0;
      var b = el('button', { type: 'button', class: 'op' + (sel ? ' sel' : '') + (esNo(q, v) ? ' no' : ''), text: textoOp(o) });
      b.addEventListener('click', function () {
        if (q.tipo === 'una') {
          marcarCambio(q.id, r[q.id] === v && !q.ob ? '' : v);
        } else {
          var lista = (r[q.id] || []).slice();
          var i = lista.indexOf(v);
          if (i >= 0) lista.splice(i, 1);
          else if (q.exclusivas && q.exclusivas.indexOf(v) >= 0) lista = [v];
          else { lista = lista.filter(function (x) { return !q.exclusivas || q.exclusivas.indexOf(x) < 0; }); lista.push(v); }
          marcarCambio(q.id, lista);
        }
      });
      cont.appendChild(b);
    });
    caja.appendChild(cont);
    if (q.otro && r[q.id] === (q.otroSi || 'Otro')) {
      var otro = el('input', { type: 'text', class: 'extra', placeholder: q.otroPh || '¿Cuál?' });
      otro.value = r[q.otro] || '';
      otro.addEventListener('input', function () { r[q.otro] = otro.value; guardarBorrador(); actualizarProgreso(); });
      caja.appendChild(otro);
    }
    if (q.detalle) {
      var det = el('input', { type: 'text', class: 'extra', id: 'in_' + q.detalle, placeholder: q.detallePh || 'Detalle' });
      det.value = r[q.detalle] || '';
      det.addEventListener('input', function () { r[q.detalle] = det.value; quitarDeOrden(q.id); guardarBorrador(); });
      caja.appendChild(det);
    }
    if (q.valor && r[q.id]) {
      var num = el('input', { type: 'number', class: 'extra', inputmode: 'decimal', step: 'any', placeholder: 'Valor medido (V)' });
      num.value = r[q.valor] || '';
      num.addEventListener('input', function () { r[q.valor] = num.value; guardarBorrador(); });
      caja.appendChild(num);
    }
  }

  if (q.tipo === 'bloque') {
    var completa = dCompleta(r);
    var calc = bloquePropuesto(r);
    if (completa && !p16Manual && !r.P16) r.P16 = calc;
    if (!completa && !p16Manual) {
      caja.appendChild(el('div', { class: 'ayuda', text: 'Se propone al responder la parte D.' }));
    } else {
      caja.appendChild(el('div', { class: 'propuesta' }, [
        el('span', { text: 'Calculado:' }), el('span', { class: 'chip', text: completa ? calc : '—' })
      ]));
      var cont2 = el('div', { class: 'opciones' });
      BLOQUES.forEach(function (bq) {
        var b2 = el('button', { type: 'button', class: 'op' + (r.P16 === bq ? ' sel' : ''), text: bq });
        b2.addEventListener('click', function () { marcarCambio('P16', bq); });
        cont2.appendChild(b2);
      });
      caja.appendChild(cont2);
      if (p16Manual && completa) {
        var volver = el('button', { type: 'button', class: 'op', text: 'Volver al calculado', style: 'margin-top:8px' });
        volver.addEventListener('click', function () { p16Manual = false; r.P16 = calc; guardarBorrador(); dibujar(); });
        caja.appendChild(volver);
      }
      decisionesPara(r.P16, r).forEach(function (d) {
        caja.appendChild(el('div', { class: 'decision' }, [
          el('b', { text: d.titulo }), el('p', { text: 'Prueba: ' + d.prueba }), el('p', { text: 'Si acusa: ' + d.accion })
        ]));
      });
      if (r.P16 === 'COM') caja.appendChild(el('div', { class: 'ayuda',
        text: esManual(r) ? 'En POM y POH, con la mecánica libre, se propone COM (enlace con el control de acceso).' :
          'COM: buses, contacto seco o enlace con el control de acceso.' }));
    }
  }

  if (q.tipo === 'local') caja.appendChild(dibujarLocal());
  if (q.tipo === 'hora') {
    var hora = el('input', { type: 'time', id: 'in_' + q.id });
    hora.value = r[q.id] || '';
    hora.addEventListener('input', function () { r[q.id] = hora.value; guardarBorrador(); });
    caja.appendChild(hora);
  }
  if (q.tipo === 'repuestos') caja.appendChild(dibujarRepuestos());
  if (q.id === 'garantia') caja.appendChild(dibujarRecientes());

  if (q.tipo === 'auto' && q.id === 'P19') {
    var n = fotosValidas(estado.fotos);
    caja.appendChild(el('span', { class: 'chip', text: n >= MIN_FOTOS ? 'Completas (' + n + ')' : 'Incompletas (' + n + ' de ' + MIN_FOTOS + ')' }));
  }

  if (q.tipo === 'fotos') caja.appendChild(dibujarFotos());
  if (q.ayuda) caja.appendChild(el('div', { class: 'ayuda', text: q.ayuda }));
  return caja;
}

function dibujarLocal() {
  var r = estado.r;
  var cont = el('div');
  if (r.R03 && !r.R03_editando) {
    var cambiar = el('button', { type: 'button', class: 'op', text: 'Cambiar' });
    cambiar.addEventListener('click', function () { r.R03_editando = true; busquedaLocal = ''; dibujar(); enfocar('buscaLocal'); });
    cont.appendChild(el('div', { class: 'propuesta' }, [el('span', { class: 'chip', text: r.R03 }), cambiar]));
    if (r.R03_dir) cont.appendChild(el('div', { class: 'ayuda', text: r.R03_dir }));
    if (consulta && consulta.orden) {
      var dc = dobleChequeo(consulta.orden, r.R03_num);
      if (dc.indexOf('distinto') >= 0) cont.appendChild(el('div', { class: 'alerta roja', style: 'margin:8px 0 0', text: dc + '. Revisa cuál es el correcto.' }));
    }
    return cont;
  }
  if (r.R03_libre || !LOCALES.length) {
    var libre = el('input', { type: 'text', id: 'in_R03', placeholder: 'Nombre o N° del local' });
    libre.value = r.R03 || '';
    libre.addEventListener('input', function () { r.R03 = libre.value; r.R03_num = numeroLocal(libre.value.replace(/^N°\s*/, '').split(' ')[0]); r.R03_dir = ''; quitarDeOrden('R03'); guardarBorrador(); actualizarProgreso(); });
    libre.addEventListener('blur', function () { if (r.R03) { r.R03_editando = false; dibujar(); } });
    cont.appendChild(libre);
    if (!LOCALES.length) cont.appendChild(el('div', { class: 'ayuda', text: errorLocales || 'Cargando la base de locales…' }));
    if (LOCALES.length) {
      var volver = el('button', { type: 'button', class: 'op', style: 'margin-top:8px', text: 'Buscar en la base' });
      volver.addEventListener('click', function () { r.R03_libre = false; r.R03 = ''; dibujar(); enfocar('buscaLocal'); });
      cont.appendChild(volver);
    }
    return cont;
  }
  var busca = el('input', { type: 'search', id: 'buscaLocal', placeholder: 'Buscar por N° o nombre del local', autocomplete: 'off' });
  busca.value = busquedaLocal;
  var lista = el('div', { class: 'opciones', style: 'margin-top:8px' });
  function pintar() {
    lista.innerHTML = '';
    filtrarLocales(LOCALES, busquedaLocal, 8).forEach(function (l) {
      var b = el('button', { type: 'button', class: 'op', text: etiquetaLocal(l) });
      b.addEventListener('click', function () {
        elegirLocal(r, l); r.R03_editando = false; quitarDeOrden('R03'); busquedaLocal = '';
        guardarBorrador(); dibujar(); pedirRecientes();
      });
      lista.appendChild(b);
    });
    if (busquedaLocal.trim() && !lista.children.length) lista.appendChild(el('div', { class: 'ayuda', text: 'Sin resultados en la base.' }));
  }
  busca.addEventListener('input', function () { busquedaLocal = busca.value; pintar(); });
  pintar();
  var noEsta = el('button', { type: 'button', class: 'op', style: 'margin-top:8px', text: 'El local no está en la base' });
  noEsta.addEventListener('click', function () { r.R03_libre = true; r.R03 = ''; r.R03_num = ''; r.R03_dir = ''; dibujar(); enfocar('in_R03'); });
  cont.appendChild(busca); cont.appendChild(lista); cont.appendChild(noEsta);
  return cont;
}

function dibujarOrden() {
  var cont = el('div', { id: 'ordenInfo' });
  var t = normalizarTicket(estado.r.R01);
  if (!t) return cont;
  if (consultando === t) { cont.appendChild(el('div', { class: 'ayuda', text: 'Buscando el ticket en las órdenes…' })); return cont; }
  if (!consulta || consulta.ticket !== t) return cont;
  if (consulta.error) cont.appendChild(el('div', { class: 'alerta ambar', style: 'margin:8px 0 0', text: consulta.error + ' Completa a mano.' }));
  else if (!consulta.orden) cont.appendChild(el('div', { class: 'alerta ambar', style: 'margin:8px 0 0', text: 'No hay una orden con este ticket en el generador. Completa los datos a mano.' }));
  else {
    var o = consulta.orden;
    cont.appendChild(el('div', { class: 'decision' }, [
      el('b', { text: 'Orden del generador' }),
      el('p', { text: [o.fecha, o.prioridad, o.correlativo ? 'Correlativo ' + o.correlativo : ''].filter(Boolean).join(' · ') }),
      el('p', { text: 'Local: ' + [o.nLocal ? 'N° ' + o.nLocal : '', o.nombreLocal].filter(Boolean).join(' · ') + (o.direccion ? ' · ' + o.direccion : '') }),
      o.sector ? el('p', { text: 'Sector: ' + o.sector }) : null,
      o.observaciones ? el('p', { text: 'Observaciones: ' + o.observaciones }) : null,
      el('p', { class: 'ayuda', text: 'Lo marcado "de la orden" se puede corregir.' })
    ]));
  }
  if (consulta.visitas) cont.appendChild(el('div', { class: 'ayuda', text: 'Este ticket ya tiene ' + consulta.visitas + (consulta.visitas === 1 ? ' levantamiento guardado.' : ' levantamientos guardados.') }));
  return cont;
}

function programarConsulta(valor) {
  clearTimeout(temporizadorTicket);
  var t = normalizarTicket(valor);
  if (t.length < 6) return;
  temporizadorTicket = setTimeout(function () { consultarTicketAhora(t); }, 900);
}

/** Respuesta del servidor con los nombres que usa la página. */
function desdeServidor(res) {
  var o = res.orden;
  return {
    ticket: res.ticket, local: res.local, visitas: res.visitas, familiaSugerida: res.familia_sugerida,
    orden: o ? { fecha: o.fecha, prioridad: o.prioridad, motivo: o.motivo, nLocal: o.n_local,
      nombreLocal: o.nombre_local, direccion: o.direccion, observaciones: o.observaciones,
      sector: o.sector, correlativo: o.correlativo } : null
  };
}

function consultarTicketAhora(t) {
  if (consulta && consulta.ticket === t) return;
  consultando = t;
  var cajaOrden = document.getElementById('ordenInfo');
  if (cajaOrden) cajaOrden.replaceWith(dibujarOrden());
  pedir('/api/levantamiento/ticket?ticket=' + encodeURIComponent(t))
    .then(function (res) {
      if (normalizarTicket(estado.r.R01) !== t) return;
      consultando = ''; consulta = desdeServidor(res);
      estado.r = aplicarOrden(estado.r, consulta);
      guardarBorrador(); dibujar(); pedirRecientes();
    })
    .catch(function () {
      consultando = ''; consulta = { ticket: t, orden: null, error: 'No se pudo consultar el ticket.' }; dibujar();
    });
}

function dibujarRepuestos() {
  var r = estado.r;
  var cont = el('div');
  (r.repuestos || []).forEach(function (p, i) {
    var fila = el('div', { class: 'repuesto' });
    var menos = el('button', { type: 'button', class: 'op paso', text: '−' });
    var mas = el('button', { type: 'button', class: 'op paso', text: '+' });
    var cant = el('span', { class: 'cant', text: String(p.cantidad) });
    menos.addEventListener('click', function () { if (p.cantidad > 1) { p.cantidad -= 1; guardarBorrador(); dibujar(); } });
    mas.addEventListener('click', function () { p.cantidad += 1; guardarBorrador(); dibujar(); });
    var quitar = el('button', { type: 'button', class: 'quitar', text: 'Quitar' });
    quitar.addEventListener('click', function () { r.repuestos.splice(i, 1); guardarBorrador(); dibujar(); });
    fila.appendChild(el('div', { class: 'num' }, [el('b', { text: p.item }), quitar]));
    fila.appendChild(el('div', { class: 'propuesta' }, [el('span', { text: 'Cantidad' }), menos, cant, mas]));
    if (p.vidrio) {
      var falta = !Number(p.ancho) || !Number(p.alto) || !p.espesor;
      var ancho = el('input', { type: 'number', inputmode: 'numeric', id: 'in_rep' + i + 'a', placeholder: 'Ancho mm' });
      var alto = el('input', { type: 'number', inputmode: 'numeric', id: 'in_rep' + i + 'h', placeholder: 'Alto mm' });
      ancho.value = p.ancho || ''; alto.value = p.alto || '';
      ancho.addEventListener('input', function () { p.ancho = ancho.value; guardarBorrador(); actualizarProgreso(); });
      alto.addEventListener('input', function () { p.alto = alto.value; guardarBorrador(); actualizarProgreso(); });
      fila.appendChild(el('div', { class: 'fila2' }, [ancho, alto]));
      var esp = el('div', { class: 'opciones extra' }, [el('span', { class: 'ayuda', text: 'Espesor' })]);
      ['6', '8'].forEach(function (e) {
        var b = el('button', { type: 'button', class: 'op' + (p.espesor === e ? ' sel' : ''), text: e + ' mm' });
        b.addEventListener('click', function () { p.espesor = e; guardarBorrador(); dibujar(); });
        esp.appendChild(b);
      });
      var corte = el('div', { class: 'opciones extra' }, [el('span', { class: 'ayuda', text: 'A corte' })]);
      ['Sí', 'No'].forEach(function (e) {
        var b = el('button', { type: 'button', class: 'op' + (p.corte === e ? ' sel' : ''), text: e });
        b.addEventListener('click', function () { p.corte = e; guardarBorrador(); dibujar(); });
        corte.appendChild(b);
      });
      fila.appendChild(esp); fila.appendChild(corte);
      if (falta) fila.appendChild(el('div', { class: 'ayuda', style: 'color:var(--rojo)', text: 'Falta ancho, alto o espesor.' }));
    }
    var det = el('input', { type: 'text', class: 'extra', id: 'in_rep' + i + 'd', placeholder: 'Detalle (opcional)' });
    det.value = p.detalle || '';
    det.addEventListener('input', function () { p.detalle = det.value; guardarBorrador(); });
    fila.appendChild(det);
    cont.appendChild(fila);
  });
  if (!CATALOGO.length) { cont.appendChild(el('div', { class: 'ayuda', text: 'Cargando el catálogo…' })); return cont; }
  var busca = el('input', { type: 'search', id: 'buscaRepuesto', placeholder: 'Agregar repuesto: buscar en el catálogo', autocomplete: 'off' });
  busca.value = busquedaRepuesto;
  var lista = el('div', { class: 'opciones', style: 'margin-top:8px' });
  function pintar() {
    lista.innerHTML = '';
    filtrarCatalogo(CATALOGO, busquedaRepuesto, r.P01, 8).forEach(function (c) {
      var b = el('button', { type: 'button', class: 'op', text: '+ ' + c.item });
      b.addEventListener('click', function () {
        r.repuestos.push({ item: c.item, cantidad: 1, vidrio: c.grupo === 'Vidrios' });
        busquedaRepuesto = ''; guardarBorrador(); dibujar();
      });
      lista.appendChild(b);
    });
    if (busquedaRepuesto.trim() && !lista.children.length) lista.appendChild(el('div', { class: 'ayuda', text: 'Sin resultados en el catálogo.' }));
  }
  busca.addEventListener('input', function () { busquedaRepuesto = busca.value; pintar(); });
  pintar();
  cont.appendChild(busca); cont.appendChild(lista);
  return cont;
}

function dibujarRecientes() {
  var cont = el('div', { id: 'recientesInfo' });
  if (!recientes.length) return cont;
  var caja = el('div', { class: 'alerta ambar', style: 'margin:8px 0 0' }, [
    el('b', { text: 'Casos de los últimos 90 días en este ticket o local. Revisa si corresponde a garantía.' })
  ]);
  recientes.forEach(function (c) {
    var linea = el('div', { style: 'margin-top:6px' }, [
      c.idCaso + ' · ' + c.fecha + ' · ' + (c.mismoTicket ? 'mismo ticket' : 'ticket ' + c.ticket) + (c.bloque ? ' · ' + c.bloque : '') + (c.estado ? ' · ' + c.estado : '')
    ]);
    if (!c.mismoTicket && c.ticket) {
      var usar = el('button', { type: 'button', class: 'op', style: 'margin-left:6px;min-height:32px;padding:4px 10px', text: 'Usar como anterior' });
      usar.addEventListener('click', function () { estado.r.garantia = 'Sí'; estado.r.garantia_ticket = c.ticket; guardarBorrador(); dibujar(); });
      linea.appendChild(usar);
    }
    caja.appendChild(linea);
  });
  cont.appendChild(caja);
  return cont;
}

function pedirRecientes() {
  var t = normalizarTicket(estado.r.R01), n = estado.r.R03_num || '';
  if (!t && !n) { recientes = []; return; }
  pedir('/api/levantamiento/recientes?ticket=' + encodeURIComponent(t) + '&local=' + encodeURIComponent(n))
    .then(function (lista) {
      if (normalizarTicket(estado.r.R01) !== t || (estado.r.R03_num || '') !== n) return;
      recientes = (lista || []).map(function (c) {
        return { idCaso: c.id_caso, fecha: c.fecha, ticket: c.ticket, mismoTicket: c.mismo_ticket,
          bloque: c.bloque, estado: c.estado };
      });
      dibujar();
    })
    .catch(function () { /* sin casos recientes */ });
}

function enfocar(id) { var e = document.getElementById(id); if (e) e.focus(); }

var indiceFotoPendiente = -1;

function dibujarFotos() {
  var cont = el('div');
  estado.fotos.forEach(function (f, i) {
    var mini = el('div', { class: 'mini', text: f.datos ? '' : '📷' });
    if (f.datos) mini.style.backgroundImage = 'url(' + f.datos + ')';
    mini.addEventListener('click', function () { pedirFoto(i); });
    var desc = el('input', { type: 'text', placeholder: 'Qué muestra la foto' });
    desc.value = f.descripcion || '';
    desc.addEventListener('input', function () { f.descripcion = desc.value; guardarBorrador(); actualizarProgreso(); });
    var quitar = (i >= MIN_FOTOS || f.datos) ? el('button', { type: 'button', class: 'quitar', text: i >= MIN_FOTOS ? 'Quitar' : 'Borrar foto' }) : null;
    if (quitar) quitar.addEventListener('click', function () {
      if (i >= MIN_FOTOS) estado.fotos.splice(i, 1); else f.datos = '';
      guardarBorrador(); dibujar();
    });
    cont.appendChild(el('div', { class: 'foto' }, [mini, el('div', { class: 'cuerpo' }, [
      el('div', { class: 'num' }, [el('span', { text: 'Foto ' + (i + 1) }), quitar]), desc
    ])]));
  });
  var mas = el('button', { type: 'button', class: 'btn sec', text: '+ Agregar foto' });
  mas.addEventListener('click', function () {
    estado.fotos.push({ descripcion: '', datos: '' });
    guardarBorrador();
    pedirFoto(estado.fotos.length - 1);
  });
  cont.appendChild(mas);
  cont.appendChild(el('div', { class: 'ayuda', text: 'Toca el cuadro para tomar o elegir la foto. Mínimo ' + MIN_FOTOS + ', cada una con su descripción.' }));
  return cont;
}

function pedirFoto(i) {
  indiceFotoPendiente = i;
  var sel = document.getElementById('selectorFoto');
  sel.value = '';
  sel.click();
}

document.getElementById('selectorFoto').addEventListener('change', function (ev) {
  var archivo = ev.target.files && ev.target.files[0];
  var i = indiceFotoPendiente;
  if (!archivo || i < 0) { dibujar(); return; }
  reducirImagen(archivo, 1280, 0.72, function (dataUrl) {
    if (!estado.fotos[i]) estado.fotos[i] = { descripcion: '', datos: '' };
    estado.fotos[i].datos = dataUrl;
    dibujar();
  });
});

/** Reduce la imagen en el teléfono para que el envío sea liviano. */
function reducirImagen(archivo, maxLado, calidad, listo) {
  var lector = new FileReader();
  lector.onload = function () {
    var img = new Image();
    img.onload = function () {
      var esc = Math.min(1, maxLado / Math.max(img.width, img.height));
      var c = document.createElement('canvas');
      c.width = Math.round(img.width * esc); c.height = Math.round(img.height * esc);
      c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
      listo(c.toDataURL('image/jpeg', calidad));
    };
    img.onerror = function () { mostrarAviso('No se pudo leer la imagen.', 'roja'); };
    img.src = lector.result;
  };
  lector.readAsDataURL(archivo);
}

var faltanMarcadas = [];

function dibujar() {
  var app = document.getElementById('app');
  var scroll = window.scrollY;
  var activo = document.activeElement && document.activeElement.id;
  var selInicio = activo && document.activeElement.selectionStart;
  app.innerHTML = '';
  var r = estado.r;
  PARTES.forEach(function (parte) {
    if (!parteVisible(parte.id, r)) return;
    var sec = el('section', { class: 'parte' }, [
      el('h2', {}, [parte.titulo + ' ', parte.min ? el('small', { text: '(' + parte.min + ')' }) : null])
    ]);
    if (parte.id === 'D') {
      sec.appendChild(el('div', { class: 'nota', text: esManual(r) ?
        'Portillón sin motor ni tarjeta: solo P15.' :
        'Cada pregunta aparece solo si la anterior fue Sí. El primer No propone el bloque.' }));
    }
    if (parte.id === 'B' && r.P06 === 'Sí') {
      sec.appendChild(el('div', { class: 'alerta roja', text: 'Riesgo inmediato: no intervenir y dejar el equipo fuera de servicio y señalizado.' }));
    }
    if (parte.id === 'B' && r.P06 === 'No' && r.P07 === 'No') {
      sec.appendChild(el('div', { class: 'alerta ambar', text: 'No continuar hasta señalizar la zona y evaluar el riesgo.' }));
    }
    parte.preguntas.forEach(function (q) {
      if (!esVisible(q.id, r)) return;
      sec.appendChild(dibujarPregunta(q, faltanMarcadas));
    });
    app.appendChild(sec);
  });
  actualizarProgreso();
  window.scrollTo(0, scroll);
  if (activo) {
    var e = document.getElementById(activo);
    if (e) { e.focus(); try { if (selInicio != null) e.setSelectionRange(selInicio, selInicio); } catch (x) { /* sin selección */ } }
  }
}

function actualizarProgreso() {
  var total = 18, f = faltantes(estado.r, estado.fotos);
  var hechos = total - Math.min(total, f.length);
  document.getElementById('progreso').style.width = Math.round(100 * hechos / total) + '%';
  var min = Math.round((Date.now() - estado.inicio) / 60000);
  document.getElementById('subtitulo').textContent = 'Protocolo de casos · ' + min + ' min de 15 · faltan ' + f.length + ' obligatorias';
}
setInterval(actualizarProgreso, 30000);

function mostrarAviso(texto, tipo) {
  var a = document.getElementById('aviso');
  a.className = 'alerta ' + (tipo || 'ambar');
  a.textContent = texto;
  clearTimeout(mostrarAviso._t);
  mostrarAviso._t = setTimeout(function () { a.className = 'alerta oculto'; }, 5000);
}

document.getElementById('btnGuardar').addEventListener('click', function () {
  if (guardando) return;
  var r = estado.r;
  var f = faltantes(r, estado.fotos);
  faltanMarcadas = f;
  if (f.length) {
    dibujar();
    var primero = document.getElementById('q_' + f[0]);
    if (primero) primero.scrollIntoView({ behavior: 'smooth', block: 'center' });
    var NOMBRES = { tecnico: 'Técnico', tipo_ticket: 'Tipo de ticket', identificacion: 'Identificación en el local',
      marca: 'Marca', kit: 'Kit de la empresa', falla: 'Falla encontrada', estado_salida: 'Estado al salir',
      horario: 'Horario de ejecución', garantia: '¿Es garantía?', repuestos: 'Medidas de vidrio' };
    var nombres = f.map(function (id) { return NOMBRES[id] || id; });
    mostrarAviso('Faltan ' + f.length + ' datos obligatorios: ' + nombres.join(', ') + '.', 'roja');
    return;
  }
  if (cdVisibles(r) && dCompleta(r) && !r.P16) r.P16 = bloquePropuesto(r);
  var limpio = limpiarOcultas(r);
  var fotos = estado.fotos.filter(function (x) { return x.datos; })
    .map(function (x) { return { descripcion: x.descripcion.trim(), datos: x.datos }; });
  guardando = true;
  var btn = document.getElementById('btnGuardar');
  btn.disabled = true; btn.textContent = 'Guardando…';
  var envio = new FormData();
  envio.append('datos', JSON.stringify(limpio));
  envio.append('inicio', String(estado.inicio));
  fotos.forEach(function (f, i) {
    envio.append('fotos', aBlob(f.datos), 'foto' + (i + 1) + '.jpg');
    envio.append('descripciones', f.descripcion);
  });
  pedir('/api/levantamientos', { method: 'POST', body: envio })
    .then(function (res) {
      guardando = false; btn.disabled = false; btn.textContent = 'Guardar caso';
      localStorage.removeItem(CLAVE_BORRADOR);
      mostrarListo(res);
    })
    .catch(function (err) {
      guardando = false; btn.disabled = false; btn.textContent = 'Guardar caso';
      mostrarAviso('No se guardó: ' + (err && err.message ? err.message : err) + ' Tus respuestas siguen aquí.', 'roja');
    });
});

function mostrarListo(res) {
  var app = document.getElementById('app');
  app.innerHTML = '';
  app.appendChild(el('section', { class: 'parte' }, [el('div', { class: 'listo' }, [
    el('div', { text: 'Caso guardado' }),
    el('div', { class: 'grande', text: res.id_caso }),
    el('div', { text: 'Ticket ' + res.ticket + ' · ' + res.fotos + ' fotos' }),
    el('div', { class: 'ayuda', text: res.doble_chequeo || '' }),
    res.aviso_ticket ? el('div', { class: 'alerta ambar', text: res.aviso_ticket }) : null,
    el('a', { href: '/levantamientos/' + res.id, class: 'btn pri enlace', text: 'Ver el levantamiento y sus fotos' }),
    el('a', { href: '/api/levantamientos/' + res.id + '/excel', class: 'btn sec enlace', text: 'Descargar la hoja del caso (Excel)' }),
    el('a', { href: '/#seguimiento', class: 'btn sec enlace', text: 'Ir a Seguimiento' })
  ])]));
  document.getElementById('btnGuardar').classList.add('oculto');
}

document.getElementById('btnNuevo').addEventListener('click', function () {
  var hayDatos = estado.r.R01 || estado.r.P01 || estado.fotos.some(function (f) { return f.datos; });
  if (hayDatos && !document.getElementById('btnGuardar').classList.contains('oculto') &&
      !confirm('¿Empezar un caso nuevo? Se borran las respuestas de este caso.')) return;
  localStorage.removeItem(CLAVE_BORRADOR);
  estado = nuevoEstado(); p16Manual = false; faltanMarcadas = [];
  consulta = null; consultando = ''; busquedaLocal = ''; busquedaRepuesto = ''; recientes = [];
  document.getElementById('btnGuardar').classList.remove('oculto');
  window.scrollTo(0, 0);
  dibujar();
});

(function iniciar() {
  if (cargarBorrador()) mostrarAviso('Recuperé el borrador del caso en curso. Las fotos hay que volver a tomarlas.', 'ambar');
  dibujar();
  pedir('/api/levantamiento/contexto').then(function (ctx) {
    ctx = ctx || {};
    LOCALES = ctx.locales || [];
    CATALOGO = ctx.catalogo || [];
    MIN_FOTOS = ctx.min_fotos || MIN_FOTOS;
    TICKET_PREFIJO = ctx.ticket_prefijo || '';
    SERVICIOS.splice.apply(SERVICIOS, [0, SERVICIOS.length].concat(ctx.servicios || []));
    CLIENTES.splice.apply(CLIENTES, [0, CLIENTES.length].concat(ctx.clientes || [], ['Otro']));
    errorLocales = LOCALES.length ? '' : 'La base de locales está vacía.';
    if (ctx.usuario && !estado.r.tecnico) estado.r.tecnico = ctx.usuario;
    guardarBorrador(); dibujar();
    if (normalizarTicket(estado.r.R01).length >= 6) consultarTicketAhora(normalizarTicket(estado.r.R01));
  }).catch(function () { errorLocales = 'No se pudo leer la base de locales.'; dibujar(); });
})();
