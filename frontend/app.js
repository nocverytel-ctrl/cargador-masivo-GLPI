/**
 * app.js — XTAM Loader · NOC Bogotá
 * All API calls go to /api/* (FastAPI backend).
 * No credentials stored in this file.
 */

// ── State ─────────────────────────────────────────────────────────────────
const state = {
  sessionId: null,
  userId: null,
  userName: '',
  entityId: null,
  entityName: '',
  locMap: {},
  xtamInventory: {},   // location_id (int) -> serial (str)  — loaded once per session
  green: [], yellow: [], red: [],
  allSites: [],
  currentDate: '',
  modalIdx: 0,
  modalDirty: false,
};

// ── Comment templates ─────────────────────────────────────────────────────
const COMMENT_TEXTS = {
  reinicio:        'Se establece conexión remota vía SSH al equipo XTAM del sitio. Se ejecuta comando para reinicio del servicio FFMPEG. Servicio reiniciado satisfactoriamente, transmisión de video restaurada y validada en plataforma SecurOS.',
  direccionamiento:'Se establece conexión remota vía SSH al equipo XTAM. Se ejecuta script sh XtamLite/Streaming/camara*.sh, el cual arroja error "No Route to Host". Se realiza escaneo de red con NMAP, identificando cambio de dirección IP en el DVR del privado. Se procede a actualizar los flujos RTSP vía interfaz Web del XTAM. Se valida transmisión visual del sitio en plataforma SecurOS con resultado satisfactorio.',
  sms:             'Se realiza envío de mensaje de texto SMS con comando de reinicio dirigido al Router del sitio. Reinicio ejecutado de manera satisfactoria. Conectividad restaurada y validada.',
  router:          'Se detecta pérdida total de comunicación con el Router del sitio. El equipo no responde a solicitudes PING ni permite acceso vía SSH a la dirección IP asignada. Se escala para atención en sitio.',
  xtam:            'Router del sitio responde satisfactoriamente a solicitudes PING, confirmando conectividad activa. Sin embargo, el equipo XTAM no responde a PING ni permite acceso vía SSH. Se escala para revisión física del equipo en sitio.',
  dvr:             'Se establece conexión remota vía SSH al equipo XTAM. Se ejecuta script sh XtamLite/Streaming/camara*.sh, arrojando error "No Route to Host". Se realiza escaneo de red con NMAP sin encontrar el DVR en el segmento de red asignado. Se escala al administrador del privado para revisión del equipo DVR.',
  mantenimiento:   'Sitio en mantenimiento programado de CCTV por parte del privado. Se registra novedad y se mantiene en seguimiento hasta normalización del servicio.',
  retiro:          'Se realiza retiro de equipos de integración instalados en el privado por parte del equipo técnico. Sitio dado de baja en plataforma.',
};

function getCommentKey(diagText) {
  const d = (diagText || '').toUpperCase();
  if (d.includes('REINICIO')) return 'reinicio';
  if (d.includes('DIRECC'))   return 'direccionamiento';
  if (d.includes('SMS'))      return 'sms';
  if (d.includes('ROUTER'))   return 'router';
  if (d.includes('XTAM'))     return 'xtam';
  if (d.includes('DVR') || d.includes('ACCESO')) return 'dvr';
  if (d.includes('MANTENIMIENTO') || d.includes('CCTV')) return 'mantenimiento';
  if (d.includes('RETIRO'))   return 'retiro';
  return '';
}

// ── Helpers ───────────────────────────────────────────────────────────────
const $ = id => document.getElementById(id);
const show = (id, cls='show') => $(id).classList.add(cls);
const hide = (id, cls='show') => $(id).classList.remove(cls);

function setStep(n) {
  [1,2,3].forEach(i => {
    const el = $('step'+i);
    el.className = 'step' + (i < n ? ' done' : i === n ? ' active' : '');
  });
}

function addLog(type, msg) {
  const box = $('logBox');
  const ts = new Date().toLocaleTimeString('es-CO', {hour:'2-digit',minute:'2-digit',second:'2-digit'});
  const d = document.createElement('div');
  d.className = 'log-line ' + type;
  d.innerHTML = `<span class="ts">${ts}</span><span class="msg">${msg}</span>`;
  box.appendChild(d);
  box.scrollTop = box.scrollHeight;
}

async function api(path, opts = {}) {
  const res = await fetch('/api' + path, {
    headers: { 'Content-Type': 'application/json' },
    ...opts,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
  return data;
}

// ── Step 1: Connect ───────────────────────────────────────────────────────
$('btnConnect').addEventListener('click', async () => {
  const btn = $('btnConnect');
  const errEl = $('errConn');
  errEl.classList.remove('show');

  const username = $('glpiUser').value.trim();
  const password = $('glpiPass').value;
  const glpiUrl  = $('glpiUrl').value.trim();
  const appToken = $('glpiToken').value.trim();

  if (!username || !password) {
    errEl.textContent = 'Completa usuario y contraseña.';
    errEl.classList.add('show'); return;
  }

  btn.disabled = true; btn.textContent = '⏳ Conectando...';

  try {
    // Optionally update config if user changed URL/token
    if (glpiUrl || appToken) {
      const body = {};
      if (glpiUrl)  body.glpi_url  = glpiUrl;
      if (appToken) body.app_token = appToken;
      await api('/config', { method: 'POST', body: JSON.stringify(body) });
    }

    const info = await api('/connect', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    });

    state.sessionId = info.session_id;
    state.userId    = info.user_id;
    state.userName  = info.user_name;

    btn.textContent = '✅ Conectado como ' + info.user_name;
    $('cardUpload').style.display = 'block';
    setStep(2);
    $('cardUpload').scrollIntoView({ behavior: 'smooth' });
  } catch (e) {
    errEl.textContent = 'Error: ' + e.message;
    errEl.classList.add('show');
    btn.disabled = false;
    btn.textContent = '🔌 Conectar a GLPI';
  }
});

// Load config on startup
(async () => {
  try {
    const cfg = await api('/config');
    if (cfg.glpi_url) $('glpiUrl').value = cfg.glpi_url;
    // Populate entities
    const grid = $('entityGrid');
    grid.innerHTML = '';
    (cfg.entities || []).forEach(e => {
      const div = document.createElement('div');
      div.className = 'entity-card';
      div.innerHTML = `<div class="eicon">${e.icon}</div><div class="ename">${e.name}</div><div class="ecity">${e.city}</div>`;
      div.onclick = () => selectEntity(e.id, 'ENTIDAD ' + e.name, div);
      grid.appendChild(div);
    });
  } catch (_) {}
})();

// ── Step 2a: Entity ───────────────────────────────────────────────────────
function selectEntity(id, name, el) {
  state.entityId   = id;
  state.entityName = name;
  document.querySelectorAll('.entity-card').forEach(c => c.classList.remove('selected'));
  el.classList.add('selected');
  $('entityBadgeText').textContent = 'Entidad: ' + name + ' ⏳';
  show('entityBadge');
  loadEntityLocations(id, name);
}

async function loadEntityLocations(entityId, entityName) {
  try {
    const data = await api(`/locations/${entityId}?session_id=${state.sessionId}`);
    state.locMap = data.locations || {};
    $('entityBadgeText').textContent = `Entidad: ${entityName} ✓ ${data.count} ubicaciones — cargando inventario XTAM...`;
  } catch (e) {
    $('entityBadgeText').textContent = 'Entidad: ' + entityName + ' ⚠️';
    console.warn('Locations failed:', e.message);
    showToast('⚠️ Error cargando ubicaciones: ' + e.message, 'warn');
    return;
  }
  // Load XTAM inventory in background (one call for all serials)
  try {
    const inv = await api(`/xtam-inventory?session_id=${state.sessionId}`);
    state.xtamInventory = inv.inventory || {};
    const count = inv.count || 0;
    $('entityBadgeText').textContent = `Entidad: ${entityName} ✓ ${Object.keys(state.locMap).length} ubicaciones · 🔌 ${count} equipos XTAM`;
    console.log('[XTAM inventory] loaded:', count, 'serials', state.xtamInventory);
  } catch (e) {
    console.warn('[XTAM inventory] load failed:', e.message);
    showToast('⚠️ No se pudo cargar inventario XTAM: ' + e.message, 'warn');
    $('entityBadgeText').textContent = `Entidad: ${entityName} ✓ ${Object.keys(state.locMap).length} ubicaciones`;
  }
}

function findLocation(siteName) {
  const clean = siteName.split('//')[0].trim().toUpperCase();
  if (state.locMap[clean]) return state.locMap[clean];
  for (const [key, val] of Object.entries(state.locMap)) {
    if (clean.includes(key) || key.includes(clean)) return val;
  }
  return null;
}

// ── Step 2b: Excel upload ─────────────────────────────────────────────────
const dropzone = $('dropzone');
dropzone.addEventListener('dragover', e => { e.preventDefault(); dropzone.classList.add('dragover'); });
dropzone.addEventListener('dragleave', () => dropzone.classList.remove('dragover'));
dropzone.addEventListener('drop', e => {
  e.preventDefault(); dropzone.classList.remove('dragover');
  const f = e.dataTransfer.files[0];
  if (f && f.name.endsWith('.xlsx')) processFile(f);
  else alert('Debe ser .xlsx');
});
dropzone.addEventListener('click', () => $('fileInput').click());
$('fileInput').addEventListener('change', e => { if (e.target.files[0]) processFile(e.target.files[0]); e.target.value = ''; });

async function processFile(file) {
  const errEl = $('errFile');
  errEl.classList.remove('show');
  if (!state.entityId) { errEl.textContent = '⚠️ Primero selecciona una entidad.'; errEl.classList.add('show'); return; }

  $('filenameDisplay').textContent = '📄 ' + file.name;
  $('processingMsg').classList.add('show');
  $('processingText').textContent = 'Leyendo Excel...';

  state.green = []; state.yellow = []; state.red = [];

  const formData = new FormData();
  formData.append('file', file);

  try {
    const result = await fetch('/api/parse-excel', { method: 'POST', body: formData })
      .then(async r => { if (!r.ok) throw new Error((await r.json()).detail); return r.json(); });

    state.currentDate = result.date;
    state.green  = result.green  || [];
    state.yellow = result.yellow || [];
    state.red    = result.red    || [];

    // Resolve locations locally from cached map
    [...state.green, ...state.yellow, ...state.red].forEach(s => {
      const loc = findLocation(s.site);
      s.locationId   = loc ? loc.id   : null;
      s.locationName = loc ? loc.name : null;
      s.selected = true;
      s.isDuplicate = false;
      s.xtamSerial = null;
    });

    state.allSites = [...state.green, ...state.yellow, ...state.red];

    // Update debug
    const dbg = $('debugBox');
    dbg.innerHTML =
      `Hoja: <strong>${result.sheet_used}</strong> | ` +
      `🟢 <strong>${result.stats.green}</strong> verdes · ` +
      `🟡 <strong>${result.stats.yellow}</strong> amarillos · ` +
      `🔴 <strong>${result.stats.red}</strong> rojos · ` +
      `Sin color: <strong>${result.stats.no_color}</strong>`;
    dbg.classList.add('show');

    $('cntG').textContent  = state.green.length;
    $('cntY').textContent  = state.yellow.length;
    $('cntR').textContent  = state.red.length;
    updateSelCount();
    $('stats').classList.add('show');

    buildTable(state.green,  'tblGreenBody',  'bgG', 'selectorGreen');
    buildTable(state.yellow, 'tblYellowBody', 'bgY', 'selectorYellow');
    buildTable(state.red,    'tblRedBody',    'bgR', 'selectorRed');

    if (state.allSites.length > 0) {
      updateSendSummary();
      $('cardSend').style.display = 'block';
      setStep(3);
      $('selectorGreen').scrollIntoView({ behavior: 'smooth' });

      // Background: check duplicates + fetch XTAM serials
      $('processingText').textContent = 'Verificando duplicados...';
      runBackgroundChecks();
    } else {
      errEl.textContent = 'No se detectaron sitios. Revisa el archivo.';
      errEl.classList.add('show');
    }
  } catch (e) {
    errEl.textContent = 'Error procesando Excel: ' + e.message;
    errEl.classList.add('show');
  } finally {
    $('processingMsg').classList.remove('show');
  }
}

async function runBackgroundChecks() {
  $('processingMsg').classList.add('show');
  try {
    // 1. Duplicate check
    $('processingText').textContent = 'Verificando duplicados...';
    const dupItems = state.allSites.map(s => ({
      site: s.site, color: s.color, location_id: s.locationId
    }));
    const dupRes = await api('/check-duplicates', {
      method: 'POST',
      body: JSON.stringify({ session_id: state.sessionId, entity_id: state.entityId, items: dupItems }),
    });
    state.allSites.forEach(s => {
      const dup = dupRes[s.site];
      if (dup && dup.is_duplicate) {
        s.isDuplicate  = true;
        s.dupTicketId  = dup.ticket_id;
        s.dupTicketName= dup.ticket_name;
        s.selected     = false; // auto-deselect
      }
      updateDupCell(s);
    });
    updateSelCount(); updateSendSummary();

    // 2. XTAM serial match — instant local lookup from pre-loaded inventory
    $('processingText').textContent = 'Asignando seriales XTAM...';
    let xtamFound = 0;
    state.allSites.forEach(s => {
      if (s.locationId && state.xtamInventory) {
        const entry = state.xtamInventory[s.locationId]
                   || state.xtamInventory[String(s.locationId)]
                   || null;
        if (entry && typeof entry === 'object') {
          s.xtamSerial  = entry.serial  || null;
          s.xtamItemId  = entry.item_id || null;
        } else if (entry) {
          s.xtamSerial  = String(entry);
          s.xtamItemId  = null;
        } else {
          s.xtamSerial  = null;
          s.xtamItemId  = null;
        }
        if (s.xtamSerial) xtamFound++;
      }
      updateSerialCell(s);
    });
    console.log(`[XTAM] matched ${xtamFound}/${state.allSites.length} serials from inventory`);
    if (xtamFound === 0 && state.allSites.some(s => s.locationId)) {
      showToast('⚠️ No se encontraron seriales XTAM en el inventario. Puedes asignarlos manualmente con el botón ✏️', 'warn');
    }

  } catch (e) {
    showToast('Error en verificaciones: ' + e.message, 'error');
    console.warn('Background checks error:', e.message);
  } finally {
    $('processingMsg').classList.remove('show');
  }
}

function updateDupCell(s) {
  const cell = $('dup_' + s.uid);
  if (!cell) return;
  if (s.isDuplicate) {
    cell.innerHTML = `<span style="color:var(--yellow);cursor:pointer;font-size:10px" title="Ticket #${s.dupTicketId}" onclick="overrideDup('${s.uid}')">⚠️ Dup #${s.dupTicketId}</span>`;
    // uncheck row
    const chk = cell.closest('tr')?.querySelector('input[type=checkbox]');
    if (chk) { chk.checked = false; chk.disabled = true; }
  } else {
    cell.innerHTML = `<span style="color:var(--green);font-size:10px">✓ OK</span>`;
  }
}

function updateSerialCell(s) {
  const cell = $('serial_' + s.uid);
  if (!cell) return;
  if (s.xtamSerial) {
    cell.innerHTML = `<span class="serial-found" title="${s.xtamSerial}">
      ${s.xtamSerial}
      <button onclick="promptSerial('${s.uid}')" title="Cambiar serial"
        style="background:none;border:none;cursor:pointer;color:var(--muted);font-size:10px;margin-left:3px">✏️</button>
    </span>`;
  } else {
    cell.innerHTML = `<button class="serial-pick-btn" onclick="promptSerial('${s.uid}')" title="Asignar serial XTAM">
      <span style="color:var(--muted)">— </span><span style="color:var(--accent);font-size:10px">+ serial</span>
    </button>`;
  }
}

function promptSerial(uid) {
  const s = state.allSites.find(x => x.uid === uid);
  if (!s) return;
  const current = s.xtamSerial || '';
  const val = prompt(`Serial XTAM para:\n${s.site}\n\nEjemplo: XTAM0518`, current);
  if (val === null) return; // cancelled
  s.xtamSerial = val.trim() || null;
  updateSerialCell(s);
  // Also update modal if open
  if (document.getElementById('modalOverlay').classList.contains('open') &&
      state.allSites[state.modalIdx]?.uid === uid) {
    $('pv_xtam').textContent = s.xtamSerial ? '🔌 ' + s.xtamSerial : '— no encontrado';
    $('pv_xtam').className   = s.xtamSerial ? 'xtam-badge' : '';
  }
}

function overrideDup(uid) {
  const s = state.allSites.find(x => x.uid === uid);
  if (!s) return;
  if (confirm(`Ya existe ticket #${s.dupTicketId}.\n¿Crear de todas formas?`)) {
    s.isDuplicate = false; s.selected = true;
    const cell = $('dup_' + uid);
    if (cell) { cell.innerHTML = `<span style="color:var(--blue);font-size:10px">↺ Forzado</span>`; }
    const chk = cell?.closest('tr')?.querySelector('input[type=checkbox]');
    if (chk) { chk.checked = true; chk.disabled = false; }
    updateSelCount(); updateSendSummary();
  }
}

// ── Table builder ─────────────────────────────────────────────────────────
function buildTable(sites, tbodyId, badgeId, selectorId) {
  if (!sites.length) return;
  $(badgeId).textContent = sites.length + ' tickets';
  const tbody = $(tbodyId); tbody.innerHTML = '';
  sites.forEach((s, i) => {
    const pDisplay = s.prediag_name
      ? `<span style="color:var(--green)">${s.prediag_name}</span>`
      : `<span style="color:var(--red)">⚠️ Sin mapeo</span>`;
    const dDisplay = s.diag_name
      ? `<span style="color:var(--green)">${s.diag_name}</span>`
      : (s.diag && s.diag !== '#N/A'
        ? `<span style="color:var(--red)">⚠️ Sin mapeo</span>`
        : `<span style="color:var(--muted)">—</span>`);
    const locHtml = s.locationId
      ? `<span class="loc-found" title="${s.locationName}">✓ ${(s.locationName||'').split('>').pop().trim()}</span>`
      : `<span class="loc-not-found">⚠️ No encontrada</span>`;
    const tr = document.createElement('tr');
    tr.innerHTML = `
      <td class="check-cell"><input type="checkbox" ${s.selected?'checked':''} onchange="toggleSite('${tbodyId}',${i},this.checked)"></td>
      <td class="preview-cell"><button class="preview-btn" onclick="openModal('${s.uid}')" title="Vista previa">👁</button></td>
      <td>${i+1}</td>
      <td style="max-width:140px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${s.site}">${s.site}</td>
      <td style="max-width:130px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${pDisplay}</td>
      <td style="max-width:130px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${dDisplay}</td>
      <td class="loc-cell">${locHtml}</td>
      <td class="serial-cell" id="serial_${s.uid}"><span class="serial-loading">⏳</span></td>
      <td id="dup_${s.uid}"><span class="loc-searching">⏳</span></td>`;
    tbody.appendChild(tr);
  });
  $(selectorId).classList.add('show');
}

function toggleSite(tbodyId, idx, val) {
  const arr = tbodyId === 'tblGreenBody' ? state.green
             : tbodyId === 'tblYellowBody' ? state.yellow : state.red;
  arr[idx].selected = val;
  updateSelCount(); updateSendSummary();
}
function selectAll(color, val) {
  const arr = color==='green'?state.green:color==='yellow'?state.yellow:state.red;
  const tbodyId = `tbl${color.charAt(0).toUpperCase()+color.slice(1)}Body`;
  const chkId   = `chkAll${color.charAt(0).toUpperCase()+color.slice(1)}`;
  arr.forEach(s => s.selected = val);
  document.querySelectorAll(`#${tbodyId} input[type=checkbox]`).forEach(c => c.checked = val);
  $(chkId).checked = val;
  updateSelCount(); updateSendSummary();
}
function updateSelCount() {
  $('cntSel').textContent = state.allSites.filter(s => s.selected).length;
}
function updateSendSummary() {
  const sg = state.green.filter(s=>s.selected).length;
  const sy = state.yellow.filter(s=>s.selected).length;
  const sr = state.red.filter(s=>s.selected).length;
  $('sendSummary').innerHTML =
    `<strong>Entidad:</strong> <span class="hl">${state.entityName}</span><br>` +
    `<strong>Fecha:</strong> ${state.currentDate}<br>` +
    `<strong>Tickets a crear:</strong> ${sg} verdes + ${sy} amarillos + ${sr} rojos = <strong>${sg+sy+sr} en total</strong>`;
}

// ── Modal ─────────────────────────────────────────────────────────────────
let locSearchTimer = null;

function openModal(uid) {
  const idx = state.allSites.findIndex(s => s.uid === uid);
  if (idx < 0) return;
  state.modalIdx = idx;
  renderModal();
  $('modalOverlay').classList.add('open');
  document.body.style.overflow = 'hidden';
}
function closeModal() {
  $('modalOverlay').classList.remove('open');
  document.body.style.overflow = '';
}
function closeModalOutside(e) { if (e.target === $('modalOverlay')) closeModal(); }

function navigateModal(dir) {
  saveModalFields();
  state.modalIdx = Math.max(0, Math.min(state.allSites.length-1, state.modalIdx+dir));
  renderModal();
}
function saveAndNext() {
  saveModalChanges(false);
  if (state.modalIdx < state.allSites.length-1) { state.modalIdx++; renderModal(); }
  else closeModal();
}

function saveModalFields() {
  const s = state.allSites[state.modalIdx];
  if (!s) return;
  s.site        = $('edit_name').value.trim() || s.site;
  s.prediag_id  = parseInt($('edit_prediag').value) || null;
  s.diag_id     = parseInt($('edit_diag').value)    || null;
  s.locationId  = parseInt($('edit_loc_id').value)  || null;
  s.locationName= $('edit_loc_search').value || null;
  if (state.modalDirty) {
    const raw = $('edit_content').value;
    s.customContent = '<p>' + raw.replace(/\n\n/g,'</p><p>').replace(/\n/g,'<br>') + '</p>';
  }
}

function saveModalChanges(showConfirm = true) {
  saveModalFields();
  state.modalDirty = false;
  refreshTableRow(state.allSites[state.modalIdx]);
  updateSelCount(); updateSendSummary();
  if (showConfirm) {
    $('saveConfirm').style.display = 'block';
    setTimeout(() => $('saveConfirm').style.display = 'none', 2000);
  }
}

function refreshTableRow(s) {
  const arr    = s.color==='green'?state.green:s.color==='red'?state.red:state.yellow;
  const tbody  = s.color==='green'?$('tblGreenBody'):s.color==='red'?$('tblRedBody'):$('tblYellowBody');
  const idx    = arr.indexOf(s);
  if (!tbody || idx < 0) return;
  const row    = tbody.rows[idx];
  if (!row) return;
  const pname  = s.prediag_name || '';
  const dname  = s.diag_name    || '';
  row.cells[3].title       = s.site; row.cells[3].textContent = s.site;
  row.cells[4].innerHTML   = pname ? `<span style="color:var(--green)">${pname}</span>` : `<span style="color:var(--red)">⚠️ Sin mapeo</span>`;
  row.cells[5].innerHTML   = dname ? `<span style="color:var(--green)">${dname}</span>` : `<span style="color:var(--muted)">—</span>`;
}

function buildTicketTitle(s) {
  // Format: NOMBRE SITIO // PREDIAGNOSTICO
  const prediag = s.prediag_name || s.prediag || '';
  return `${s.site} // ${prediag}`;
}

function buildTicketContent(s) {
  if (s.customContent) return s.customContent;
  const pname = s.prediag_name || s.prediag || '';
  const dname = s.diag_name    || s.diag    || '';
  if (s.color === 'green') {
    const key = getCommentKey(s.diag_orig || s.diag || '');
    const comment = COMMENT_TEXTS[key] || '';
    return `<p><b>Sitio:</b> ${s.site}<br><b>Prediagnostico:</b> ${pname}<br><b>Solución aplicada:</b> ${dname}</p>` +
           (comment ? `<p><b>Gestión realizada:</b><br>${comment}</p>` : '');
  }
  if (s.color === 'red') {
    return `<p><b>Sitio:</b> ${s.site}<br><b>Prediagnostico:</b> ${pname}<br><b>Diagnóstico:</b> ${dname}<br><b>Acción requerida:</b> Validar con Privado. En espera de respuesta.</p>`;
  }
  return `<p><b>Sitio:</b> ${s.site}<br><b>Prediagnostico:</b> ${pname}<br><b>Diagnóstico:</b> ${dname}<br><b>Acción requerida:</b> Visita técnica.</p>`;
}

function renderModal() {
  state.modalDirty = false;
  const s = state.allSites[state.modalIdx];
  const isGreen = s.color === 'green';
  const isRed   = s.color === 'red';

  $('modalTitle').textContent = (isGreen?'🟢 Verde':isRed?'🔴 Rojo':'🟡 Amarillo') + ' — ' + s.site;
  $('modalTitle').className = 'modal-title ' + (isGreen?'green':isRed?'red':'yellow');
  $('modalNavCount').textContent = (state.modalIdx+1) + '/' + state.allSites.length;
  $('btnPrev').disabled = state.modalIdx === 0;
  $('btnNext').disabled = state.modalIdx === state.allSites.length-1;

  $('modalAvatar').textContent = (state.userName||'NOC').substring(0,2).toUpperCase();
  $('modalAvatar').className = 'avatar ' + (isGreen?'green':isRed?'red':'yellow');
  $('modalUser').textContent  = state.userName || 'usuario';
  $('modalDate').textContent  = new Date().toLocaleDateString('es-CO',{year:'numeric',month:'short',day:'numeric'});

  // Title preview (new format)
  const title = buildTicketTitle(s);
  $('modalSubject').textContent = title;

  // Content
  const contentHtml = buildTicketContent(s);
  $('modalContentPreview').innerHTML = contentHtml;

  // Status pill
  const pillClass = isGreen?'resolved':isRed?'waiting':'new';
  $('modalStatus').className = 'status-pill ' + pillClass;
  $('modalStatusDot').className = 'status-dot ' + pillClass;
  $('modalStatusText').textContent = isGreen?'Resuelto':isRed?'En Espera':'Nuevo';

  // Info panel
  $('pv_entity').textContent   = state.entityName;
  $('pv_priority').textContent = isGreen?'Media (3)':'Alta (4)';
  $('pv_actors').textContent   = state.userName || '—';
  $('pv_location').textContent = s.locationName || 'Sin ubicación';
  $('pv_prediag').textContent  = s.prediag_name || '—';
  $('pv_diag').textContent     = s.diag_name    || '—';
  $('pv_title').textContent    = title;

  // XTAM serial badge
  const xtamBadge = $('pv_xtam');
  xtamBadge.textContent = s.xtamSerial ? `🔌 ${s.xtamSerial}` : '— no encontrado';
  xtamBadge.className   = s.xtamSerial ? 'xtam-badge' : '';

  // Edit fields
  $('edit_name').value       = s.site;
  $('edit_prediag').value    = s.prediag_id || s.prediag_id === 0 ? s.prediag_id : (s.prediagId || '');
  $('edit_diag').value       = s.diag_id    || s.diag_id    === 0 ? s.diag_id    : (s.diagId    || '');
  $('edit_loc_search').value = s.locationName || '';
  $('edit_loc_id').value     = s.locationId   || '';
  $('loc_status').textContent = s.locationId ? `✓ ID: ${s.locationId}` : '';
  $('loc_status').className  = 'loc-status ' + (s.locationId?'found':'');

  // Content textarea (HTML → plain text)
  const plainContent = contentHtml
    .replace(/<hr[^>]*>/gi, '\n---\n')
    .replace(/<br\s*\/?>/gi, '\n')
    .replace(/<\/p>/gi, '\n')
    .replace(/<p[^>]*>/gi, '')
    .replace(/<b>/gi,'').replace(/<\/b>/gi,'')
    .replace(/&nbsp;/gi,' ').replace(/<[^>]+>/g,'')
    .replace(/\n{3,}/g,'\n\n').trim();
  $('edit_content').value = plainContent;

  $('saveConfirm').style.display = 'none';
  $('loc_results').style.display = 'none';

  // Comment selector: only for green
  $('commentSelectorGroup').style.display = isGreen ? 'flex' : 'none';
  if (isGreen) {
    const autoKey = getCommentKey(s.diag_orig || s.diag || '');
    $('edit_comment').value = autoKey || '';
  }

  $('modalFooterInfo').textContent = `Ticket ${state.modalIdx+1} de ${state.allSites.length} — ${isGreen?'Solución Remota':isRed?'En Espera':'Visita Técnica'}`;

  // Wire up dirty tracking
  ['edit_name','edit_prediag','edit_diag','edit_content'].forEach(id => {
    const el = $(id);
    el.oninput  = () => { state.modalDirty = true; updateModalPreview(); };
    el.onchange = () => { state.modalDirty = true; updateModalPreview(); };
  });
}

function updateModalPreview() {
  const name   = $('edit_name').value;
  const pid    = parseInt($('edit_prediag').value) || null;
  const pname  = pid ? ($(`#edit_prediag option[value="${pid}"]`)?.textContent || '—') : '—';
  const title  = `${name} // ${pname}`;
  $('modalSubject').textContent = title;
  $('pv_title').textContent     = title;
  $('modalContentPreview').innerHTML = $('edit_content').value.replace(/\n/g,'<br>');
  $('pv_location').textContent = $('edit_loc_search').value || 'Sin ubicación';
}

// Location search in modal
async function searchLocation(val) {
  clearTimeout(locSearchTimer);
  const resultsEl = $('loc_results');
  const statusEl  = $('loc_status');
  if (!val || val.length < 3) { resultsEl.style.display = 'none'; return; }
  locSearchTimer = setTimeout(async () => {
    statusEl.textContent = 'Buscando...'; statusEl.className = 'loc-status';
    resultsEl.style.display = 'none';
    // Search local map first
    const norm = v => v.toUpperCase().replace(/\s+/g,' ').trim();
    const q = norm(val);
    const matches = Object.entries(state.locMap)
      .filter(([key]) => key.includes(q) || q.includes(key))
      .map(([, val]) => val)
      .slice(0, 10);
    if (matches.length > 0) {
      resultsEl.innerHTML = '';
      matches.forEach(loc => {
        const div = document.createElement('div');
        div.style.cssText = 'padding:8px 12px;cursor:pointer;font-size:11px;border-bottom:1px solid var(--border)';
        div.textContent = loc.name;
        div.onmouseenter = () => div.style.background = 'var(--surface2)';
        div.onmouseleave = () => div.style.background = '';
        div.onclick = () => {
          $('edit_loc_search').value = loc.name;
          $('edit_loc_id').value     = loc.id;
          statusEl.textContent = `✓ Ubicación seleccionada (ID: ${loc.id})`;
          statusEl.className = 'loc-status found';
          resultsEl.style.display = 'none';
          updateModalPreview();
        };
        resultsEl.appendChild(div);
      });
      resultsEl.style.display = 'block';
      statusEl.textContent = '';
    } else {
      statusEl.textContent = 'No encontrado en la entidad seleccionada.';
      statusEl.className = 'loc-status notfound';
    }
  }, 300);
}

function applyCommentTemplate(key) {
  const s = state.allSites[state.modalIdx];
  if (!s || s.color !== 'green' || !key || key === 'custom') return;
  const pname = s.prediag_name || s.prediag || '';
  const dname = s.diag_name    || s.diag    || '';
  const txt   = COMMENT_TEXTS[key] || '';
  $('edit_content').value = `Sitio: ${s.site}\nPrediagnostico: ${pname}\nSolución aplicada: ${dname}\n\nGestión realizada:\n${txt}`;
  state.modalDirty = true;
  updateModalPreview();
}

// Keyboard nav
document.addEventListener('keydown', e => {
  if (!$('modalOverlay').classList.contains('open')) return;
  if (e.key === 'Escape') closeModal();
  if (e.key === 'ArrowRight' && !e.target.matches('input,textarea,select')) navigateModal(1);
  if (e.key === 'ArrowLeft'  && !e.target.matches('input,textarea,select')) navigateModal(-1);
});

// ── Step 3: Send ──────────────────────────────────────────────────────────
$('btnSend').addEventListener('click', async () => {
  const btn = $('btnSend');
  $('errSend').classList.remove('show');

  const toSend = state.allSites.filter(s => s.selected);
  if (!toSend.length) {
    $('errSend').textContent = 'No hay tickets seleccionados.';
    $('errSend').classList.add('show'); return;
  }

  btn.disabled = true; btn.textContent = '⏳ Creando tickets...';
  $('progWrap').classList.add('show');
  $('resultBox').classList.remove('show','success','partial');
  $('logBox').innerHTML = '';

  const tickets = toSend.map(s => {
    const isGreen = s.color === 'green';
    const isRed   = s.color === 'red';
    const status   = isGreen ? 5 : isRed ? 4 : 1;
    const priority = isGreen ? 3 : 4;
    return {
      // ── Title: SITIO // PREDIAGNOSTICO ──────────────────────────────────
      name:    buildTicketTitle(s),
      content: buildTicketContent(s),
      status, priority, urgency: priority, impact: priority,
      type: 1, entities_id: state.entityId,
      itilcategories_id: 1, requesttypes_id: 1,
      ...(s.locationId   ? { locations_id: s.locationId } : {}),
      ...(state.userId   ? { _users_id_requester: state.userId } : {}),
      // Plugin fields (handled server-side with confirmed column names)
      _prediag_id:   s.prediag_id  || s.prediagId  || null,
      _diag_id:      s.diag_id     || s.diagId      || null,
      _xtam_serial:  s.xtamSerial  || null,
      _xtam_item_id: s.xtamItemId  || null,
      // Debug log
      ...(console.log(`[ticket] ${s.site} → prediag=${s.prediag_id||s.prediagId} diag=${s.diag_id||s.diagId} xtam_item_id=${s.xtamItemId} serial=${s.xtamSerial}`), {}),
    };
  });

  let created = 0, failed = 0;
  const total = tickets.length;
  $('progCount').textContent = '0/' + total;

  // Send all tickets in one request — avoids session expiry between calls
  try {
    const res = await api('/create-tickets', {
      method: 'POST',
      body: JSON.stringify({
        session_id: state.sessionId,
        entity_id: state.entityId,
        entity_name: state.entityName,
        tickets: tickets,
      }),
    });

    // Animate progress as we process results
    const allResults = [
      ...(res.created || []).map(c => ({ ok: true,  ...c })),
      ...(res.failed  || []).map(f => ({ ok: false, ...f })),
    ];

    for (let i = 0; i < allResults.length; i++) {
      const r = allResults[i];
      $('progBar').style.width = Math.round((i+1)/total*100) + '%';
      $('progCount').textContent = (i+1) + '/' + total;
      if (r.ok) {
        created++;
        addLog('ok', `✓ [${i+1}/${total}] ${r.site} → #${r.id} (${r.plugin_saved})`);
      } else {
        failed++;
        addLog('err', `✗ [${i+1}/${total}] ${r.site} — ${r.error}`);
      }
      await new Promise(r => setTimeout(r, 30)); // small delay just for visual animation
    }
  } catch (e) {
    // Catastrophic failure — all failed
    failed = total;
    addLog('err', `✗ Error enviando tickets: ${e.message}`);
    showToast('Error al crear tickets: ' + e.message, 'error');
  }

  $('progBar').style.width = '100%';
  $('progCount').textContent = total + '/' + total;

  // Disconnect cleanly after all tickets are sent
  api('/disconnect', { method: 'POST', body: JSON.stringify({ session_id: state.sessionId }) })
    .catch(() => {});

  const rb = $('resultBox');
  rb.classList.add('show', failed===0 ? 'success' : 'partial');
  $('resultTitle').textContent  = failed===0
    ? `✅ ¡${created} tickets creados!`
    : `⚠️ ${created} creados, ${failed} con error`;
  $('resultDetail').textContent = failed===0
    ? `Todos creados en ${state.entityName} — ${state.currentDate}.`
    : 'Revisa el log para ver cuáles fallaron.';

  btn.disabled = false; btn.textContent = '🔄 Volver a enviar';
});

// ── Reset ─────────────────────────────────────────────────────────────────
// ── Toast notifications ──────────────────────────────────────────────────
function showToast(msg, type = 'info') {
  const colors = { info: 'var(--accent)', warn: 'var(--yellow)', error: 'var(--red)', ok: 'var(--green)' };
  const toast = document.createElement('div');
  toast.style.cssText = `
    position:fixed; bottom:24px; right:24px; z-index:9999;
    background:var(--surface); border:1px solid ${colors[type]};
    color:${colors[type]}; padding:12px 20px; border-radius:8px;
    font-size:12px; font-family:'JetBrains Mono',monospace;
    max-width:420px; line-height:1.5;
    box-shadow:0 8px 32px rgba(0,0,0,0.4);
    animation: slideIn 0.2s ease;
  `;
  toast.textContent = msg;
  document.body.appendChild(toast);
  setTimeout(() => {
    toast.style.opacity = '0';
    toast.style.transition = 'opacity 0.3s';
    setTimeout(() => toast.remove(), 300);
  }, 5000);
}

// ── Diagnostic panel ─────────────────────────────────────────────────────
function showDiagPanel() {
  const existing = document.getElementById('diagPanel');
  if (existing) { existing.remove(); return; }

  const panel = document.createElement('div');
  panel.id = 'diagPanel';
  panel.style.cssText = `
    position:fixed; bottom:24px; left:24px; z-index:9998;
    background:var(--surface); border:1px solid var(--border2);
    border-radius:12px; padding:20px; width:520px; max-height:80vh;
    overflow-y:auto; font-family:'JetBrains Mono',monospace; font-size:11px;
    box-shadow:0 16px 48px rgba(0,0,0,0.6);
  `;
  panel.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px">
      <span style="font-family:'Syne',sans-serif;font-size:13px;font-weight:700;color:var(--accent)">🔬 Diagnóstico de campos</span>
      <button onclick="document.getElementById('diagPanel').remove()"
        style="background:none;border:1px solid var(--border);color:var(--muted);padding:2px 8px;border-radius:4px;cursor:pointer">✕</button>
    </div>
    <div style="margin-bottom:12px;padding:10px;background:var(--surface2);border-radius:6px;border:1px solid var(--border)">
      <div style="color:var(--muted);font-size:10px;letter-spacing:1px;text-transform:uppercase;margin-bottom:4px">Session Token</div>
      <div style="color:var(--accent);word-break:break-all;font-size:10px">${state.sessionId || '— no conectado —'}</div>
      <button onclick="navigator.clipboard.writeText('${state.sessionId||''}');showToast('Token copiado','ok')"
        style="margin-top:6px;background:none;border:1px solid var(--border2);color:var(--muted);padding:2px 8px;border-radius:4px;cursor:pointer;font-size:10px">📋 Copiar token</button>
    </div>
    <div style="display:flex;gap:8px;margin-bottom:12px">
      <input id="diagTicketId" type="text" placeholder="ID del ticket (ej: 13604)"
        style="flex:1;background:var(--surface2);border:1px solid var(--border);border-radius:6px;padding:8px;color:var(--text);font-family:'JetBrains Mono',monospace;font-size:11px">
      <button onclick="runDiag()"
        style="background:var(--accent);color:var(--bg);border:none;padding:8px 14px;border-radius:6px;cursor:pointer;font-family:'Syne',sans-serif;font-weight:700;font-size:11px">Analizar</button>
    </div>
    <div id="diagResult" style="color:var(--muted);font-size:10px;line-height:1.8"></div>
  `;
  document.body.appendChild(panel);
}

async function runDiag() {
  const ticketId = document.getElementById('diagTicketId')?.value?.trim();
  const out = document.getElementById('diagResult');
  if (!ticketId || !state.sessionId) {
    out.innerHTML = '<span style="color:var(--red)">Necesitas estar conectado y poner un ID de ticket.</span>';
    return;
  }
  out.innerHTML = '<span style="color:var(--muted)">Consultando GLPI... (puede tardar unos segundos)</span>';
  try {
    const res = await api(`/diagnose-ticket/${ticketId}?session_id=${state.sessionId}`);
    let html = '';

    // Ticket keys
    const keys = res.ticket_keys || [];
    html += `<div style="color:var(--accent);margin-bottom:4px">📋 Claves del ticket (${keys.length}):</div>`;
    html += `<div style="color:var(--muted);margin-bottom:10px;font-size:10px;word-break:break-all">${keys.join(' · ')}</div>`;

    // Serial fields on ticket
    const sf = res.ticket_serial_fields || {};
    if (Object.keys(sf).length > 0) {
      html += `<div style="color:var(--green);margin-bottom:4px">🔌 Campos serial/xtam/plugin en ticket:</div>`;
      for (const [k,v] of Object.entries(sf))
        html += `<div style="font-size:10px"><span style="color:var(--accent)">${k}</span> = <span style="color:var(--text)">${JSON.stringify(v)}</span></div>`;
      html += '<br>';
    }

    // Plugin search options found
    const pso = res.plugin_search_options || {};
    if (Object.keys(pso).length > 0) {
      html += `<div style="color:var(--green);margin-bottom:4px">✅ Search options con serial/xtam/plugin/prediag:</div>`;
      for (const [fid, fdata] of Object.entries(pso))
        html += `<div style="font-size:10px"><span style="color:var(--yellow)">field ${fid}</span> → <span style="color:var(--text)">${fdata.name} | ${fdata.table}.${fdata.field}</span></div>`;
      html += '<br>';
    }

    // Options 150-350 (where plugin fields live)
    const r150 = res.options_150_to_350 || {};
    if (Object.keys(r150).length > 0) {
      html += `<div style="color:var(--blue);margin-bottom:4px">🧩 Search options 150-350 (plugin fields):</div>`;
      for (const [fid, fdata] of Object.entries(r150))
        html += `<div style="font-size:10px"><span style="color:var(--blue)">field ${fid}</span> → <span style="color:var(--text)">${fdata.name} | ${fdata.table}.${fdata.field}</span></div>`;
      html += '<br>';
    }

    // Forced search result
    const forced = res.search_forced_fields || {};
    if (Object.keys(forced).length > 0) {
      html += `<div style="color:var(--accent);margin-bottom:4px">🔍 Campos del ticket en búsqueda forzada:</div>`;
      for (const [k,v] of Object.entries(forced))
        if (v !== null && v !== undefined && v !== '')
          html += `<div style="font-size:10px"><span style="color:var(--muted)">field ${k}</span> = <span style="color:var(--text)">${JSON.stringify(v)}</span></div>`;
    }

    // Plugin attempts
    const pa = res.plugin_attempts || {};
    html += `<div style="color:var(--muted);margin-top:8px;margin-bottom:4px;font-size:10px">🔧 Plugin endpoint attempts:</div>`;
    for (const [endpoint, result] of Object.entries(pa))
      html += `<div style="font-size:9px;color:var(--muted);word-break:break-all;margin-bottom:2px">${endpoint.split('?')[0]} → ${JSON.stringify(result).substring(0,120)}</div>`;

    // Errors
    for (const k of ['ticket_error','search_options_error','search_forced_error'])
      if (res[k]) html += `<div style="color:var(--red);font-size:10px">${k}: ${res[k]}</div>`;

    out.innerHTML = html || '<span style="color:var(--yellow)">Sin resultados — revisa la consola del servidor.</span>';
  } catch(e) {
    out.innerHTML = `<span style="color:var(--red)">Error: ${e.message}</span>`;
  }
}

function resetAll() {
  if (state.sessionId) {
    api('/disconnect', { method: 'POST', body: JSON.stringify({ session_id: state.sessionId }) }).catch(()=>{});
  }
  Object.assign(state, {
    sessionId: null, userId: null, userName: '',
    entityId: null, entityName: '', locMap: {}, xtamInventory: {},
    green: [], yellow: [], red: [], allSites: [], currentDate: '',
    modalIdx: 0, modalDirty: false,
  });
  $('glpiPass').value = '';
  $('btnConnect').disabled = false; $('btnConnect').textContent = '🔌 Conectar a GLPI';
  $('cardUpload').style.display = 'none'; $('cardSend').style.display = 'none';
  $('filenameDisplay').textContent = ''; $('fileInput').value = '';
  $('entityBadge').classList.remove('show');
  document.querySelectorAll('.entity-card').forEach(c => c.classList.remove('selected'));
  ['stats','selectorGreen','selectorYellow','selectorRed'].forEach(id => $(id).classList.remove('show'));
  ['errConn','errFile','errSend','debugBox'].forEach(id => $(id).classList.remove('show'));
  $('progWrap').classList.remove('show');
  $('resultBox').classList.remove('show','success','partial');
  $('processingMsg').classList.remove('show');
  $('btnSend').textContent = '🚀 Crear tickets en GLPI';
  setStep(1);
  window.scrollTo({ top: 0, behavior: 'smooth' });
}
