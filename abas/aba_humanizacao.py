"""
Aba de Humanização Paramétrica em Planta Baixa 2D Interativa (Clique p/ Posicionar, Arrastar, Girar & Redimensionar).

Todos os blocos colocados aqui aparecem automaticamente:
- Em 2D detalhado na Planta Baixa e no DXF Humanizado;
- Em Elevação nas Vistas Internas, Cortes e DXF de Vistas;
- Em 3D multiparte colorido na Maquete 3D (Raio-X BIM), no Passeio 3D (1ª Pessoa) e no IFC4 / DXF 3D.
"""

import json
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from catalogos import catalogo_humanizacao as chum
from motores import motor_humanizacao as mhum


def _safe_json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


_TEMPLATE_HTML_PLANTA_HUM_2D = r"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8" />
<style>
  * { box-sizing: border-box; user-select: none; -webkit-user-select: none; }
  html, body { margin: 0; padding: 0; width: 100%; height: 100%; overflow: hidden; background: #0f172a; color: #f8fafc; font-family: system-ui, -apple-system, Segoe UI, sans-serif; font-size: 12px; }
  #app { display: flex; width: 100%; height: 100%; }

  /* Painel lateral de controle CAD */
  #panel {
    width: 286px; min-width: 270px; height: 100%; overflow-y: auto;
    background: #0b1220; border-right: 1px solid #334155; padding: 10px;
    display: flex; flex-direction: column; gap: 9px;
  }
  .card {
    background: #131f33; border: 1px solid #293852; border-radius: 8px; padding: 8px 9px;
  }
  .card-title { font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.04em; color: #38bdf8; margin-bottom: 6px; }
  label { display: block; font-size: 11px; color: #cbd5e1; margin-bottom: 2px; }
  select, input[type="number"], input[type="text"] {
    width: 100%; background: #020617; color: #f8fafc; border: 1px solid #475569;
    border-radius: 5px; padding: 4px 6px; font-size: 11.5px; margin-bottom: 5px;
  }
  .grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
  .grid3 { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 5px; }
  .btn {
    border: 1px solid #475569; background: #1e293b; color: #f8fafc; border-radius: 6px;
    padding: 5px 8px; font-size: 11.5px; font-weight: 600; cursor: pointer;
    transition: background 0.12s, border-color 0.12s;
  }
  .btn:hover { background: #334155; border-color: #38bdf8; }
  .btn.active { background: #0284c7; border-color: #7dd3fc; color: #fff; }
  .btn.primary { background: #16a34a; border-color: #4ade80; color: #fff; }
  .btn.warn { background: #d97706; border-color: #fbbf24; color: #fff; }
  .btn.danger { background: #b91c1c; border-color: #f87171; color: #fff; }
  .row { display: flex; gap: 5px; align-items: center; }

  /* Área do Canvas CAD 2D */
  #stage-wrap { position: relative; flex: 1; height: 100%; overflow: hidden; background: #070d19; }
  #cad { display: block; width: 100%; height: 100%; cursor: crosshair; touch-action: none; }
  #hud-bar {
    position: absolute; top: 8px; left: 8px; right: 8px;
    display: flex; justify-content: space-between; align-items: center; gap: 6px;
    pointer-events: none; z-index: 10;
  }
  .pill {
    pointer-events: auto;
    background: rgba(15, 23, 42, 0.90); border: 1px solid rgba(56, 189, 248, 0.45);
    border-radius: 7px; padding: 4px 9px; font-size: 11.5px; display: flex; align-items: center; gap: 6px;
  }
  #status-bottom {
    position: absolute; bottom: 8px; left: 8px; right: 8px;
    background: rgba(15, 23, 42, 0.90); border: 1px solid #334155; border-radius: 7px;
    padding: 4px 10px; font-size: 11.5px; color: #93c5fd; display: flex; justify-content: space-between;
    pointer-events: none; z-index: 10;
  }
</style>
</head>
<body>
<div id="app">
  <div id="panel">
    <!-- Modos de Ferramenta -->
    <div class="card">
      <div class="card-title">🛠️ Ferramenta na Planta 2D</div>
      <div class="grid2" style="margin-bottom:6px;">
        <button id="btn-mode-place" class="btn active" onclick="setModo('place')">➕ Posicionar</button>
        <button id="btn-mode-select" class="btn" onclick="setModo('select')">✋ Mover / Editar</button>
      </div>
      <div class="grid2">
        <button id="btn-snap" class="btn active" onclick="toggleSnap()">🧲 Grade 5cm: ON</button>
        <button class="btn" onclick="resetZoom()">🔍 Enquadrar</button>
      </div>
    </div>

    <!-- Catálogo p/ Posicionamento por Clique -->
    <div class="card" id="card-place">
      <div class="card-title">🛋️ Bloco para Posicionar (Clique na Planta)</div>
      <label>Buscar Bloco (opcional):</label>
      <input id="in-busca-mod" type="text" placeholder="Ex: carro, eames, árvore, porta..." oninput="filtrarModelos()" />
      <label>Categoria:</label>
      <select id="sel-cat" onchange="filtrarModelos()"></select>
      <label>Modelo / Bloco Paramétrico:</label>
      <select id="sel-mod" onchange="carregarSpecModelo()"></select>
      <div class="grid3">
        <div><label>Larg (m)</label><input id="in-w" type="number" step="0.05" min="0.10" value="1.46" /></div>
        <div><label>Prof (m)</label><input id="in-d" type="number" step="0.05" min="0.03" value="1.98" /></div>
        <div><label>Alt (m)</label><input id="in-h" type="number" step="0.05" min="0.01" value="1.12" /></div>
      </div>
      <div class="grid3">
        <div><label>Base Z (m)</label><input id="in-z" type="number" step="0.05" min="-15.00" max="30.00" value="0.00" /></div>
        <div><label>Lugares</label><input id="in-lug" type="number" step="1" min="0" max="14" value="2" /></div>
        <div><label>Rot (°)</label><input id="in-rot" type="number" step="15" value="0" /></div>
      </div>
      <div id="box-alizar-place" style="display:none; background:#0f172a; border:1px solid #38bdf8; border-radius:6px; padding:6px 7px; margin:5px 0;">
        <div style="font-size:10.5px; font-weight:700; color:#38bdf8; margin-bottom:4px;">🖼️ Alizares / Guarnições (0 = Sem):</div>
        <div class="grid2">
          <div><label>Int. Larg (m)</label><input id="in-ai-l" type="number" step="0.005" min="0.00" max="0.30" value="0.070" /></div>
          <div><label>Int. Esp (m)</label><input id="in-ai-e" type="number" step="0.005" min="0.00" max="0.10" value="0.015" /></div>
          <div><label>Ext. Larg (m)</label><input id="in-ae-l" type="number" step="0.005" min="0.00" max="0.30" value="0.070" /></div>
          <div><label>Ext. Esp (m)</label><input id="in-ae-e" type="number" step="0.005" min="0.00" max="0.10" value="0.015" /></div>
        </div>
        <div class="grid2" style="margin-top:2px;">
          <button class="btn" style="padding:3px 5px; font-size:10.5px;" onclick="igualarAlizar('in')">⇄ Igualar Int/Ext</button>
          <button class="btn" style="padding:3px 5px; font-size:10.5px;" onclick="zerarAlizarExt('in')">∅ Sem Ext.</button>
        </div>
      </div>
      <label>Cor / Acabamento (3D & Passeio):</label>
      <select id="sel-cor"></select>
      <div class="row" style="margin-top:4px;">
        <button class="btn" style="flex:1;" onclick="girarGhost(-90)">↺ -90°</button>
        <button class="btn" style="flex:1;" onclick="girarGhost(90)">↻ +90° (R)</button>
      </div>
      <div class="row" style="margin-top:5px;">
        <button id="btn-ghost-mx" class="btn" style="flex:1;" onclick="espelharGhost('x')">⇄ Espelhar H (M)</button>
        <button id="btn-ghost-my" class="btn" style="flex:1;" onclick="espelharGhost('y')">⇅ Espelhar V</button>
      </div>
      <div style="font-size:10.5px; color:#94a3b8; margin-top:5px;">
        💡 Clique na planta para inserir. <b>R</b> gira +90° • <b>M</b> espelha horizontalmente.
      </div>
    </div>

    <!-- Inspetor do Bloco Selecionado -->
    <div class="card" id="card-edit" style="display:none; border-color:#f59e0b;">
      <div class="card-title" style="color:#fbbf24;">✏️ Editar Bloco Selecionado: <span id="ed-id-lbl"></span></div>
      <label>Nome / Rótulo:</label>
      <input id="ed-nome" type="text" />
      <div class="grid3">
        <div><label>Larg (m)</label><input id="ed-w" type="number" step="0.05" min="0.10" /></div>
        <div><label>Prof (m)</label><input id="ed-d" type="number" step="0.05" min="0.03" /></div>
        <div><label>Alt (m)</label><input id="ed-h" type="number" step="0.05" min="0.01" /></div>
      </div>
      <div class="grid3">
        <div><label>Base Z (m)</label><input id="ed-z" type="number" step="0.05" min="-15.00" max="30.00" /></div>
        <div><label>Lugares</label><input id="ed-lug" type="number" step="1" min="0" max="14" /></div>
        <div><label>Rot (°)</label><input id="ed-rot" type="number" step="15" /></div>
      </div>
      <div id="box-alizar-edit" style="display:none; background:#0f172a; border:1px solid #f59e0b; border-radius:6px; padding:6px 7px; margin:5px 0;">
        <div style="font-size:10.5px; font-weight:700; color:#fbbf24; margin-bottom:4px;">🖼️ Alizares / Guarnições (0 = Sem):</div>
        <div class="grid2">
          <div><label>Int. Larg (m)</label><input id="ed-ai-l" type="number" step="0.005" min="0.00" max="0.30" value="0.070" oninput="previewAlizarSel()" /></div>
          <div><label>Int. Esp (m)</label><input id="ed-ai-e" type="number" step="0.005" min="0.00" max="0.10" value="0.015" oninput="previewAlizarSel()" /></div>
          <div><label>Ext. Larg (m)</label><input id="ed-ae-l" type="number" step="0.005" min="0.00" max="0.30" value="0.070" oninput="previewAlizarSel()" /></div>
          <div><label>Ext. Esp (m)</label><input id="ed-ae-e" type="number" step="0.005" min="0.00" max="0.10" value="0.015" oninput="previewAlizarSel()" /></div>
        </div>
        <div class="grid2" style="margin-top:2px;">
          <button class="btn" style="padding:3px 5px; font-size:10.5px;" onclick="igualarAlizar('ed')">⇄ Igualar Int/Ext</button>
          <button class="btn" style="padding:3px 5px; font-size:10.5px;" onclick="zerarAlizarExt('ed')">∅ Sem Ext.</button>
        </div>
      </div>
      <label>Cor / Acabamento:</label>
      <select id="ed-cor"></select>
      <div class="grid3" style="margin-top:4px;">
        <button class="btn" onclick="rotSel(-90)">↺ -90°</button>
        <button class="btn" onclick="rotSel(90)">↻ +90°</button>
        <button class="btn" onclick="dupSel()">📋 Copiar</button>
      </div>
      <div class="grid2" style="margin-top:5px;">
        <button id="btn-ed-mx" class="btn" onclick="espelharSel('x')">⇄ Espelhar H (M)</button>
        <button id="btn-ed-my" class="btn" onclick="espelharSel('y')">⇅ Espelhar V</button>
      </div>
      <div class="grid2" style="margin-top:6px;">
        <button class="btn primary" onclick="salvarEdicaoSel()">💾 Aplicar</button>
        <button class="btn danger" onclick="delSel()">🗑️ Excluir</button>
      </div>
    </div>
  </div>

  <div id="stage-wrap">
    <div id="hud-bar">
      <div class="pill">
        <b style="color:#38bdf8;">📐 Planta Baixa 2D Interativa</b>
        <span id="hud-mode-txt" style="color:#4ade80;">Modo: Clique para posicionar</span>
      </div>
      <div class="pill">
        <span id="hud-xy" style="font-family:monospace; color:#fde047;">X: 0.00m | Y: 0.00m</span>
        <button id="btn-save-moves" class="btn warn" style="display:none;" onclick="gravarMovimentos()">💾 Salvar Posições</button>
      </div>
    </div>
    <canvas id="cad"></canvas>
    <div id="status-bottom">
      <span id="st-msg">Arraste com botão direito (ou scroll) p/ navegar • R gira +90° • M espelha • Del exclui</span>
      <span id="st-count">0 blocos</span>
    </div>
  </div>
</div>

<script>
const DATA = __PAYLOAD_JSON__;
const CAT = DATA.catalogo || {};
const CORES_MAP = DATA.cores_map || {};
const CORES_LIST = Object.keys(CORES_MAP);
const MODELS_LIST = Object.keys(CAT);

const canvas = document.getElementById('cad');
const ctx = canvas.getContext('2d');
const wrap = document.getElementById('stage-wrap');

let objetos = (DATA.objetos || []).map(function(o) { return Object.assign({}, o); });
let modo = DATA.modo_inicial || 'place';
let snapOn = true;
let selId = DATA.sel_inicial || null;
let dirtyMoves = false;
let ghostMirrorX = false;
let ghostMirrorY = false;

// Estado de câmera 2D (world -> screen)
const bnds = DATA.bounds || [0, 0, 10, 8];
let scale = 60.0;
let panX = 0.0;
let panY = 0.0;

// Cursor em coordenadas do mundo
let mouseW = { x: 0.5 * (bnds[0] + bnds[2]), y: 0.5 * (bnds[1] + bnds[3]), inside: false };
let draggingObj = false;
let dragOff = { x: 0, y: 0 };
let panning = false;
let panStart = { sx: 0, sy: 0, px: 0, py: 0 };

function sendBridge(obj) {
  try {
    const pDoc = window.parent.document;
    const inp = pDoc.querySelector('input[aria-label="BRIDGE_HUM_2D_INPUT"]');
    if (!inp) return;
    obj.ts = Date.now();
    const setter = Object.getOwnPropertyDescriptor(window.parent.HTMLInputElement.prototype, 'value').set;
    inp.focus();
    setter.call(inp, JSON.stringify(obj));
    inp.dispatchEvent(new window.parent.Event('input', { bubbles: true }));
    inp.dispatchEvent(new window.parent.Event('change', { bubbles: true }));
    inp.dispatchEvent(new window.parent.KeyboardEvent('keydown', { key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true }));
    inp.blur();
  } catch (e) { console.error(e); }
}

function snapV(v) { return snapOn ? Math.round(v / 0.05) * 0.05 : v; }

function w2s(wx, wy) {
  return [panX + wx * scale, panY - wy * scale];
}
function s2w(sx, sy) {
  return [(sx - panX) / scale, (panY - sy) / scale];
}

let lastCanvasW = 0, lastCanvasH = 0;
function resetZoom() {
  const W = Math.max(320, wrap.clientWidth || (window.innerWidth - 286) || 800);
  const H = Math.max(320, wrap.clientHeight || window.innerHeight || 600);
  canvas.width = W;
  canvas.height = H;
  lastCanvasW = W;
  lastCanvasH = H;
  const dx = Math.max(2.0, bnds[2] - bnds[0] + 1.6);
  const dy = Math.max(2.0, bnds[3] - bnds[1] + 1.6);
  scale = Math.min((W - 44) / dx, (H - 86) / dy);
  const cx = 0.5 * (bnds[0] + bnds[2]);
  const cy = 0.5 * (bnds[1] + bnds[3]);
  panX = W * 0.5 - cx * scale;
  panY = H * 0.5 + cy * scale;
  render();
}
window.resetZoom = resetZoom;

function escHtml(s) {
  return String(s || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function lerNumRange(id, pad, minV, maxV) {
  const el = document.getElementById(id);
  if (!el) return pad;
  const raw = String(el.value || '').replace(',', '.').trim();
  const v = parseFloat(raw);
  if (!Number.isFinite(v)) return pad;
  return Math.max(minV, Math.min(maxV, v));
}

window.filtrarModelos = function() {
  const catSel = document.getElementById('sel-cat').value;
  const qEl = document.getElementById('in-busca-mod');
  const q = qEl ? String(qEl.value || '').trim().toLowerCase() : '';
  const filtrados = MODELS_LIST.filter(function(m) {
    const okCat = (catSel === 'Todas') || (CAT[m].categoria === catSel);
    const okQ = !q || m.toLowerCase().indexOf(q) >= 0 || String(CAT[m].categoria || '').toLowerCase().indexOf(q) >= 0;
    return okCat && okQ;
  });
  const lista = filtrados.length > 0 ? filtrados : MODELS_LIST;
  document.getElementById('sel-mod').innerHTML = lista.map(function(m) { return '<option value="' + escHtml(m) + '">' + escHtml(m) + '</option>'; }).join('');
  carregarSpecModelo();
};

window.carregarSpecModelo = function() {
  const m = document.getElementById('sel-mod').value;
  const sp = CAT[m];
  if (!sp) return;
  document.getElementById('in-w').value = Number(sp.largura).toFixed(2);
  document.getElementById('in-d').value = Number(sp.profundidade).toFixed(2);
  document.getElementById('in-h').value = Number(sp.altura).toFixed(2);
  document.getElementById('in-z').value = Number(sp.z_base).toFixed(2);
  document.getElementById('in-lug').value = String(sp.qtd_lugares || 0);
  if (CORES_MAP[sp.cor_padrao]) document.getElementById('sel-cor').value = sp.cor_padrao;
  const ehEsq = String(sp.forma || '').indexOf('esq_') === 0;
  const boxAp = document.getElementById('box-alizar-place');
  if (boxAp) boxAp.style.display = ehEsq ? 'block' : 'none';
  if (ehEsq) {
    document.getElementById('in-ai-l').value = Number(sp.alizar_int_larg || 0).toFixed(3);
    document.getElementById('in-ai-e').value = Number(sp.alizar_int_esp || 0).toFixed(3);
    document.getElementById('in-ae-l').value = Number(sp.alizar_ext_larg || 0).toFixed(3);
    document.getElementById('in-ae-e').value = Number(sp.alizar_ext_esp || 0).toFixed(3);
  }
  render();
};

window.setModo = function(m) {
  modo = m;
  document.getElementById('btn-mode-place').className = 'btn' + (m === 'place' ? ' active' : '');
  document.getElementById('btn-mode-select').className = 'btn' + (m === 'select' ? ' active' : '');
  document.getElementById('hud-mode-txt').textContent = m === 'place' ? 'Modo: Clique para posicionar' : 'Modo: Clique p/ selecionar e arrastar';
  canvas.style.cursor = m === 'place' ? 'crosshair' : 'default';
  render();
};

window.toggleSnap = function() {
  snapOn = !snapOn;
  const b = document.getElementById('btn-snap');
  b.textContent = snapOn ? '🧲 Grade 5cm: ON' : '🧲 Grade 5cm: OFF';
  b.className = 'btn' + (snapOn ? ' active' : '');
};

window.girarGhost = function(delta) {
  const el = document.getElementById('in-rot');
  let v = parseFloat(el.value || '0') || 0;
  el.value = (((v + delta) % 360) + 360) % 360;
  render();
};

function syncBtnsMirrorGhost() {
  const bx = document.getElementById('btn-ghost-mx');
  const by = document.getElementById('btn-ghost-my');
  if (bx) bx.className = 'btn' + (ghostMirrorX ? ' active' : '');
  if (by) by.className = 'btn' + (ghostMirrorY ? ' active' : '');
}

window.espelharGhost = function(eixo) {
  if (eixo === 'x') ghostMirrorX = !ghostMirrorX;
  else ghostMirrorY = !ghostMirrorY;
  syncBtnsMirrorGhost();
  render();
};

function lerGhostObj() {
  const m = document.getElementById('sel-mod').value;
  return {
    id: 'NOVO',
    modelo: m,
    nome: m.split('(')[0].trim(),
    cx: snapV(mouseW.x),
    cy: snapV(mouseW.y),
    largura: Math.max(0.10, parseFloat(document.getElementById('in-w').value) || 1.0),
    profundidade: Math.max(0.03, parseFloat(document.getElementById('in-d').value) || 1.0),
    altura: Math.max(0.01, parseFloat(document.getElementById('in-h').value) || 0.8),
    z_base: lerNumRange('in-z', 0.0, -15.0, 30.0),
    qtd_lugares: Math.max(0, parseInt(document.getElementById('in-lug').value || '0', 10) || 0),
    rotacao_graus: parseFloat(document.getElementById('in-rot').value || '0') || 0,
    espelhar_x: Boolean(ghostMirrorX),
    espelhar_y: Boolean(ghostMirrorY),
    alizar_int_larg: lerNumRange('in-ai-l', 0.0, 0.0, 0.30),
    alizar_int_esp: lerNumRange('in-ai-e', 0.0, 0.0, 0.10),
    alizar_ext_larg: lerNumRange('in-ae-l', 0.0, 0.0, 0.30),
    alizar_ext_esp: lerNumRange('in-ae-e', 0.0, 0.0, 0.10),
    cor: document.getElementById('sel-cor').value
  };
}

window.igualarAlizar = function(pref) {
  const il = document.getElementById(pref + '-ai-l');
  const ie = document.getElementById(pref + '-ai-e');
  const el = document.getElementById(pref + '-ae-l');
  const ee = document.getElementById(pref + '-ae-e');
  if (il && el) el.value = il.value;
  if (ie && ee) ee.value = ie.value;
  if (pref === 'ed') window.previewAlizarSel(); else render();
};

window.zerarAlizarExt = function(pref) {
  const el = document.getElementById(pref + '-ae-l');
  const ee = document.getElementById(pref + '-ae-e');
  if (el) el.value = '0.000';
  if (ee) ee.value = '0.000';
  if (pref === 'ed') window.previewAlizarSel(); else render();
};

window.previewAlizarSel = function() {
  const o = objetos.find(function(x) { return x.id === selId; });
  if (!o) return;
  o.alizar_int_larg = lerNumRange('ed-ai-l', 0.0, 0.0, 0.30);
  o.alizar_int_esp = lerNumRange('ed-ai-e', 0.0, 0.0, 0.10);
  o.alizar_ext_larg = lerNumRange('ed-ae-l', 0.0, 0.0, 0.30);
  o.alizar_ext_esp = lerNumRange('ed-ae-e', 0.0, 0.0, 0.10);
  marcarDirty();
  render();
};

function syncBtnsMirrorSel(o) {
  const bx = document.getElementById('btn-ed-mx');
  const by = document.getElementById('btn-ed-my');
  if (bx) bx.className = 'btn' + (o && o.espelhar_x ? ' active' : '');
  if (by) by.className = 'btn' + (o && o.espelhar_y ? ' active' : '');
}

function abrirInspetor(id) {
  selId = id;
  const o = objetos.find(function(x) { return x.id === id; });
  const card = document.getElementById('card-edit');
  if (!o) { card.style.display = 'none'; render(); return; }
  card.style.display = 'block';
  document.getElementById('ed-id-lbl').textContent = o.id;
  document.getElementById('ed-nome').value = o.nome || o.id;
  document.getElementById('ed-w').value = Number(o.largura).toFixed(2);
  document.getElementById('ed-d').value = Number(o.profundidade).toFixed(2);
  document.getElementById('ed-h').value = Number(o.altura).toFixed(2);
  document.getElementById('ed-z').value = Number(o.z_base || 0).toFixed(2);
  document.getElementById('ed-lug').value = String(o.qtd_lugares || 0);
  document.getElementById('ed-rot').value = String(Math.round(o.rotacao_graus || 0));
  if (CORES_MAP[o.cor]) document.getElementById('ed-cor').value = o.cor;
  const spO = CAT[o.modelo] || {};
  const ehEsqO = String(spO.forma || '').indexOf('esq_') === 0;
  const boxAe = document.getElementById('box-alizar-edit');
  if (boxAe) boxAe.style.display = ehEsqO ? 'block' : 'none';
  if (ehEsqO) {
    document.getElementById('ed-ai-l').value = Number(o.alizar_int_larg !== undefined ? o.alizar_int_larg : (spO.alizar_int_larg || 0)).toFixed(3);
    document.getElementById('ed-ai-e').value = Number(o.alizar_int_esp !== undefined ? o.alizar_int_esp : (spO.alizar_int_esp || 0)).toFixed(3);
    document.getElementById('ed-ae-l').value = Number(o.alizar_ext_larg !== undefined ? o.alizar_ext_larg : (spO.alizar_ext_larg || 0)).toFixed(3);
    document.getElementById('ed-ae-e').value = Number(o.alizar_ext_esp !== undefined ? o.alizar_ext_esp : (spO.alizar_ext_esp || 0)).toFixed(3);
  }
  syncBtnsMirrorSel(o);
  render();
}

window.rotSel = function(delta) {
  const o = objetos.find(function(x) { return x.id === selId; });
  if (!o) return;
  o.rotacao_graus = (((Number(o.rotacao_graus || 0) + delta) % 360) + 360) % 360;
  document.getElementById('ed-rot').value = String(Math.round(o.rotacao_graus));
  marcarDirty();
  render();
};

window.espelharSel = function(eixo) {
  const o = objetos.find(function(x) { return x.id === selId; });
  if (!o) return;
  if (eixo === 'x') o.espelhar_x = !Boolean(o.espelhar_x);
  else o.espelhar_y = !Boolean(o.espelhar_y);
  syncBtnsMirrorSel(o);
  marcarDirty();
  render();
};

window.salvarEdicaoSel = function() {
  const o = objetos.find(function(x) { return x.id === selId; });
  if (!o) return;
  o.nome = document.getElementById('ed-nome').value || o.id;
  o.largura = Math.max(0.10, parseFloat(document.getElementById('ed-w').value) || o.largura);
  o.profundidade = Math.max(0.03, parseFloat(document.getElementById('ed-d').value) || o.profundidade);
  o.altura = Math.max(0.01, parseFloat(document.getElementById('ed-h').value) || o.altura);
  o.z_base = lerNumRange('ed-z', 0.0, -15.0, 30.0);
  o.qtd_lugares = Math.max(0, parseInt(document.getElementById('ed-lug').value || '0', 10) || 0);
  o.rotacao_graus = (((parseFloat(document.getElementById('ed-rot').value || '0') || 0) % 360) + 360) % 360;
  o.cor = document.getElementById('ed-cor').value;
  const spEd = CAT[o.modelo] || {};
  if (String(spEd.forma || '').indexOf('esq_') === 0) {
    o.alizar_int_larg = lerNumRange('ed-ai-l', 0.0, 0.0, 0.30);
    o.alizar_int_esp = lerNumRange('ed-ai-e', 0.0, 0.0, 0.10);
    o.alizar_ext_larg = lerNumRange('ed-ae-l', 0.0, 0.0, 0.30);
    o.alizar_ext_esp = lerNumRange('ed-ae-e', 0.0, 0.0, 0.10);
  }
  sendBridge({
    action: 'UPDATE_HUM', id: o.id, nome: o.nome, cx: o.cx, cy: o.cy,
    largura: o.largura, profundidade: o.profundidade, altura: o.altura,
    z_base: o.z_base, qtd_lugares: o.qtd_lugares, rotacao_graus: o.rotacao_graus,
    espelhar_x: Boolean(o.espelhar_x), espelhar_y: Boolean(o.espelhar_y),
    alizar_int_larg: o.alizar_int_larg, alizar_int_esp: o.alizar_int_esp,
    alizar_ext_larg: o.alizar_ext_larg, alizar_ext_esp: o.alizar_ext_esp,
    cor: o.cor
  });
};

window.dupSel = function() {
  if (!selId) return;
  sendBridge({ action: 'DUP_HUM', id: selId });
};

window.delSel = function() {
  if (!selId) return;
  sendBridge({ action: 'DEL_HUM', id: selId });
};

function marcarDirty() {
  dirtyMoves = true;
  document.getElementById('btn-save-moves').style.display = 'inline-block';
}

window.gravarMovimentos = function() {
  dirtyMoves = false;
  document.getElementById('btn-save-moves').style.display = 'none';
  sendBridge({ action: 'BATCH_SYNC_HUM', itens: objetos });
};

// Desenho vetorial CAD detalhado de cada bloco 2D (espelho fiel do motor Python!)
function desenharBlocoCAD(o, ehGhost, ehSel) {
  const sp = CAT[o.modelo] || { forma: 'box', cor_padrao: 'Linho Fendi' };
  const forma = sp.forma;
  const w = Number(o.largura || 1.0);
  const d = Number(o.profundidade || 1.0);
  const hw = w / 2.0, hd = d / 2.0;
  const p = w2s(o.cx, o.cy);
  const corHex = CORES_MAP[o.cor] || (String(o.cor || '').startsWith('#') ? o.cor : '#c7b8a3');

  ctx.save();
  ctx.translate(p[0], p[1]);
  // Rotação BIM anti-horária -> canvas Y invertido = -ang
  const sx = o.espelhar_x ? -1 : 1;
  const sy = o.espelhar_y ? -1 : 1;
  ctx.rotate(-(Number(o.rotacao_graus || 0) * Math.PI / 180.0));
  ctx.scale(scale * sx, -scale * sy);

  ctx.lineWidth = (ehSel ? 2.4 : 1.35) / scale;
  ctx.strokeStyle = ehGhost ? '#38bdf8' : (ehSel ? '#fbbf24' : '#e2e8f0');
  ctx.fillStyle = ehGhost ? 'rgba(56, 189, 248, 0.22)' : corHex;
  ctx.globalAlpha = ehGhost ? 0.78 : 0.85;

  function rect(x0, y0, x1, y1, fillOn) {
    if (fillOn) ctx.fillRect(x0, y0, x1 - x0, y1 - y0);
    ctx.strokeRect(x0, y0, x1 - x0, y1 - y0);
  }
  function line(x0, y0, x1, y1) {
    ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x1, y1); ctx.stroke();
  }
  function circ(lx, ly, r, fillOn) {
    ctx.beginPath(); ctx.arc(lx, ly, r, 0, Math.PI * 2);
    if (fillOn) ctx.fill();
    ctx.stroke();
  }
  function chair(cx0, cy0, angDeg, cw, cd) {
    ctx.save();
    ctx.translate(cx0, cy0);
    ctx.rotate(angDeg * Math.PI / 180.0);
    rect(-cw / 2, -cd / 2, cw / 2, cd / 2, true);
    line(-cw / 2, -cd / 2 + 0.07, cw / 2, -cd / 2 + 0.07);
    ctx.restore();
  }

  function arco(lx, ly, r, a0Deg, a1Deg) {
    ctx.beginPath();
    ctx.arc(lx, ly, r, a0Deg * Math.PI / 180.0, a1Deg * Math.PI / 180.0);
    ctx.stroke();
  }

  if (forma === 'cama' || forma === 'beliche' || forma === 'berco') {
    rect(-hw, -hd, hw, hd, true);
    line(-hw, hd - 0.10, hw, hd - 0.10);
    line(-hw, 0.12 * d, hw, 0.12 * d);
    line(-hw, 0.04 * d, hw, 0.04 * d);
    const nTr = w < 1.15 ? 1 : 2;
    const tw = (w - 0.16 - (nTr - 1) * 0.08) / nTr;
    ctx.fillStyle = '#ffffff';
    for (let k = 0; k < nTr; k++) {
      const tx0 = -hw + 0.08 + k * (tw + 0.08);
      rect(tx0, hd - 0.48, tx0 + tw, hd - 0.14, true);
    }
    if (forma === 'berco') rect(-hw + 0.05, -hd + 0.05, hw - 0.05, hd - 0.05, false);
  } else if (forma === 'sofa_reto') {
    const br = Math.min(0.16, w * 0.10), enc = Math.min(0.22, d * 0.25);
    rect(-hw, -hd, hw, hd, true);
    rect(-hw, -hd, -hw + br, hd, false);
    rect(hw - br, -hd, hw, hd, false);
    rect(-hw + br, hd - enc, hw - br, hd, false);
    const nAss = Math.max(2, Math.min(6, o.qtd_lugares || 3));
    const span = Math.max(0.2, w - 2 * br);
    for (let k = 1; k < nAss; k++) line(-hw + br + k * span / nAss, -hd, -hw + br + k * span / nAss, hd - enc);
  } else if (forma === 'sofa_l') {
    const br = 0.16, enc = 0.22;
    const profC = Math.min(0.95, d * 0.56), largCh = Math.min(1.05, w * 0.38);
    const yFc = hd - profC, xChl = hw - largCh;
    ctx.beginPath();
    ctx.moveTo(-hw, hd); ctx.lineTo(hw, hd); ctx.lineTo(hw, -hd);
    ctx.lineTo(xChl, -hd); ctx.lineTo(xChl, yFc); ctx.lineTo(-hw, yFc); ctx.closePath();
    ctx.fill(); ctx.stroke();
    line(-hw, hd - enc, hw, hd - enc);
    line(-hw + br, yFc, -hw + br, hd);
    line(hw - br, -hd, hw - br, hd);
  } else if (forma === 'poltrona' || forma === 'poltrona_mole' || forma === 'poltrona_barcelona' || forma === 'poltrona_paulistano' || forma === 'poltrona_costela') {
    const br = Math.min(0.14, w * 0.17), enc = Math.min(0.20, d * 0.25);
    rect(-hw, -hd, hw, hd, true);
    if (forma === 'poltrona_barcelona') {
      line(-hw, hd - 0.16, hw, hd - 0.16);
      line(-hw + w / 3, -hd, -hw + w / 3, hd - 0.16);
      line(-hw + 2 * w / 3, -hd, -hw + 2 * w / 3, hd - 0.16);
      line(-hw, -hd * 0.2, hw, -hd * 0.2);
    } else if (forma === 'poltrona_costela') {
      for (let k = 1; k < 6; k++) line(-hw + 0.04, -hd + k * d / 6, hw - 0.04, -hd + k * d / 6);
    } else {
      rect(-hw, -hd, -hw + br, hd, false);
      rect(hw - br, -hd, hw, hd, false);
      rect(-hw + br, hd - enc, hw - br, hd, false);
    }
  } else if (forma === 'poltrona_eames') {
    rect(-hw, -0.05 * hd, hw, hd, true);
    rect(-hw + 0.12, hd - 0.26, hw - 0.12, hd - 0.04, false);
    rect(-hw * 0.80, -hd, hw * 0.80, -0.32 * hd, true);
    line(-hw * 0.80, -0.66 * hd, hw * 0.80, -0.66 * hd);
  } else if (forma === 'poltrona_egg') {
    const r = 0.5 * Math.min(w, d);
    circ(0, 0, r, true);
    arco(0, 0.02 * d, r * 0.72, 15, 165);
    line(-r * 0.65, -r * 0.25, r * 0.65, -r * 0.25);
  } else if (forma === 'poltrona_balanco') {
    rect(-hw, -hd, -hw + 0.06, hd, true);
    rect(hw - 0.06, -hd, hw, hd, true);
    rect(-hw + 0.06, -hd * 0.72, hw - 0.06, hd * 0.72, true);
    rect(-hw + 0.08, hd * 0.42, hw - 0.08, hd * 0.72, false);
  } else if (forma === 'chaise_jardim' || forma === 'espreguicadeira') {
    rect(-hw, -hd, hw, hd, true);
    line(-hw, hd * 0.34, hw, hd * 0.34);
    rect(-hw + 0.08, hd - 0.26, hw - 0.08, hd - 0.06, false);
    if (forma === 'espreguicadeira') {
      line(-hw, -hd * 0.18, hw, -hd * 0.18);
      circ(-hw + 0.05, hd - 0.08, 0.05, false);
      circ(hw - 0.05, hd - 0.08, 0.05, false);
    }
  } else if (forma === 'ombrelone') {
    const r = 0.5 * Math.min(w, d);
    circ(0, 0, r, true);
    circ(0, 0, r * 0.12, false);
    for (let k = 0; k < 8; k++) { const a = 2 * Math.PI * k / 8; line(0, 0, r * Math.cos(a), r * Math.sin(a)); }
  } else if (forma === 'spa_externo' || forma === 'banheira') {
    rect(-hw, -hd, hw, hd, true);
    ctx.fillStyle = '#38bdf8';
    rect(-hw + 0.14, -hd + 0.14, hw - 0.14, hd - 0.14, true);
    if (forma === 'spa_externo') circ(0, 0, Math.min(hw, hd) * 0.35, false);
  } else if (forma === 'mesa_centro_red') {
    const r = 0.5 * Math.min(w, d);
    circ(0, 0, r, true);
    circ(0, 0, r * 0.84, false);
  } else if (forma === 'lareira_eco') {
    rect(-hw, -hd, hw, hd, true);
    ctx.fillStyle = '#f97316';
    rect(-hw * 0.70, -hd * 0.30, hw * 0.70, hd * 0.30, true);
    line(-hw * 0.55, 0, hw * 0.55, 0);
  } else if (forma === 'lareira_chamine' || forma === 'churrasqueira') {
    rect(-hw, -hd, hw, hd, true);
    ctx.fillStyle = '#f97316';
    rect(-hw + 0.12, -hd + 0.10, hw - 0.12, hd - 0.12, true);
    line(-hw + 0.14, -hd + 0.12, hw - 0.14, hd - 0.14);
    line(-hw + 0.14, hd - 0.14, hw - 0.14, -hd + 0.12);
  } else if (forma === 'fogo_chao') {
    const r = 0.5 * Math.min(w, d);
    circ(0, 0, r, true);
    ctx.fillStyle = '#f97316';
    circ(0, 0, r * 0.55, true);
  } else if (forma === 'mesa_ret') {
    rect(-hw, -hd, hw, hd, true);
    const nL = Number(o.qtd_lugares || 0);
    if (nL > 0) {
      const temPontas = (nL >= 6 && nL % 2 === 0) || (nL % 2 === 1);
      const nP = (temPontas && nL >= 6) ? 2 : (nL % 2 === 1 ? 1 : 0);
      if (nL === 4 && Math.abs(w - d) < 0.25) {
        chair(0, -hd - 0.24, 0, 0.44, 0.44); chair(0, hd + 0.24, 180, 0.44, 0.44);
        chair(-hw - 0.24, 0, 270, 0.44, 0.44); chair(hw + 0.24, 0, 90, 0.44, 0.44);
      } else {
        const nLados = Math.max(0, nL - nP);
        const nTop = Math.ceil(nLados / 2), nBot = nLados - nTop;
        for (let k = 0; k < nTop; k++) chair(-hw + (k + 0.5) * (w / Math.max(1, nTop)), hd + 0.24, 180, 0.44, 0.44);
        for (let k = 0; k < nBot; k++) chair(-hw + (k + 0.5) * (w / Math.max(1, nBot)), -hd - 0.24, 0, 0.44, 0.44);
        if (nP >= 1) chair(-hw - 0.24, 0, 270, 0.44, 0.44);
        if (nP >= 2) chair(hw + 0.24, 0, 90, 0.44, 0.44);
      }
    }
  } else if (forma === 'mesa_red') {
    const r = 0.25 * (w + d);
    circ(0, 0, r, true);
    const nL = Number(o.qtd_lugares || 0);
    for (let k = 0; k < nL; k++) {
      const a = 2 * Math.PI * k / nL;
      chair((r + 0.24) * Math.cos(a), (r + 0.24) * Math.sin(a), a * 180 / Math.PI + 90, 0.44, 0.44);
    }
  } else if (forma === 'cadeira') {
    chair(0, 0, 180, w, d);
  } else if (forma === 'cadeira_escritorio') {
    const r = 0.5 * Math.min(w, d);
    circ(0, 0, r * 0.90, false);
    rect(-hw * 0.72, -hd * 0.68, hw * 0.72, hd * 0.72, true);
    line(-hw * 0.72, hd * 0.52, hw * 0.72, hd * 0.52);
  } else if (forma === 'escrivaninha') {
    rect(-hw, -hd, hw, hd, true);
    chair(0, -hd - 0.24, 0, 0.44, 0.44);
  } else if (forma === 'geladeira' || forma === 'geladeira_side') {
    rect(-hw, -hd, hw, hd, true);
    line(-hw, -hd + 0.06, hw, -hd + 0.06);
    if (forma === 'geladeira_side') line(0, -hd, 0, -hd + 0.06);
    line(-hw + 0.05, -hd + 0.10, hw - 0.05, hd - 0.05);
  } else if (forma === 'fogao') {
    rect(-hw, -hd, hw, hd, true);
    line(-hw, -hd + 0.08, hw, -hd + 0.08);
    [[-hw*0.48,-hd*0.30,0.08],[hw*0.48,-hd*0.30,0.08],[-hw*0.48,hd*0.36,0.09],[hw*0.48,hd*0.36,0.09]].forEach(function(b){ circ(b[0], b[1], b[2], false); });
    if (w >= 0.68) circ(0, 0.04, 0.11, false);
  } else if (forma === 'lavadora') {
    rect(-hw, -hd, hw, hd, true);
    circ(0, 0, Math.min(hw, hd) * 0.68, false);
  } else if (forma === 'planta_red' || forma === 'arbusto_red' || forma === 'arvore_grande' || forma === 'palmeira_alta') {
    const r = 0.5 * Math.min(w, d);
    circ(0, 0, r, true);
    if (forma === 'arvore_grande') {
      circ(0, 0, r * 0.70, false);
      circ(0, 0, r * 0.14, false);
      for (let k = 0; k < 12; k++) { const a = 2 * Math.PI * k / 12; line(r * 0.16 * Math.cos(a), r * 0.16 * Math.sin(a), r * 0.96 * Math.cos(a), r * 0.96 * Math.sin(a)); }
    } else if (forma === 'palmeira_alta') {
      circ(0, 0, r * 0.12, false);
      for (let k = 0; k < 10; k++) { const a = 2 * Math.PI * k / 10; line(0, 0, r * Math.cos(a), r * Math.sin(a)); }
    } else {
      circ(0, 0, r * 0.62, false);
      for (let k = 0; k < 8; k++) { const a = 2 * Math.PI * k / 8; line(0, 0, r * Math.cos(a), r * Math.sin(a)); }
    }
  } else if (forma === 'jardineira' || forma === 'arbusto_linear') {
    rect(-hw, -hd, hw, hd, true);
    const nPl = Math.max(2, Math.round(w / 0.42));
    const rP = Math.min(hd * 0.88, (w / nPl) * 0.45);
    for (let k = 0; k < nPl; k++) circ(-hw + (k + 0.5) * (w / nPl), 0, rP, false);
  } else if (forma === 'carro' || forma === 'carro_suv') {
    rect(-hw * 0.92, -hd, hw * 0.92, hd, true);
    ctx.fillStyle = '#38bdf8';
    rect(-hw * 0.74, -hd * 0.36, hw * 0.74, hd * 0.42, true);
    line(-hw * 0.88, -hd * 0.55, -hw * 0.74, -hd * 0.36);
    line(hw * 0.88, -hd * 0.55, hw * 0.74, -hd * 0.36);
    line(-hw * 0.86, hd * 0.65, -hw * 0.74, hd * 0.42);
    line(hw * 0.86, hd * 0.65, hw * 0.74, hd * 0.42);
    rect(-hw, -hd * 0.32, -hw * 0.92, -hd * 0.22, false);
    rect(hw * 0.92, -hd * 0.32, hw, -hd * 0.22, false);
  } else if (forma === 'moto' || forma === 'bicicleta') {
    const wt = forma === 'moto' ? 0.09 : 0.04;
    rect(-wt, -hd, wt, -hd * 0.44, true);
    rect(-wt, hd * 0.44, wt, hd, true);
    rect(forma === 'moto' ? -hw * 0.35 : -0.05, -hd * 0.44, forma === 'moto' ? hw * 0.35 : 0.05, hd * 0.44, true);
    line(-hw, -hd * 0.48, hw, -hd * 0.48);
  } else if (forma === 'pessoa_pe' || forma === 'pessoa_sentada') {
    rect(-hw, -hd * 0.55, hw, hd * 0.55, true);
    ctx.fillStyle = '#e2b89b';
    circ(0, 0, Math.min(hw * 0.46, 0.12), true);
    if (forma === 'pessoa_sentada') rect(-hw * 0.85, -hd, hw * 0.85, -hd * 0.10, false);
  } else if (forma === 'casal_pe') {
    [-hw * 0.48, hw * 0.48].forEach(function(ox) {
      rect(ox - 0.22, -hd * 0.50, ox + 0.22, hd * 0.50, true);
      circ(ox, 0, 0.11, false);
    });
  } else if (forma === 'cachorro' || forma === 'gato') {
    rect(-hw * 0.72, -hd * 0.45, hw * 0.72, hd * 0.55, true);
    circ(0, -hd * 0.68, Math.min(hw * 0.62, hd * 0.24), true);
    line(0, hd * 0.55, 0, hd);
  } else if (forma.indexOf('esq_') === 0) {
    const aiW = Number(o.alizar_int_larg || 0), aiE = Number(o.alizar_int_esp || 0);
    const aeW = Number(o.alizar_ext_larg || 0), aeE = Number(o.alizar_ext_esp || 0);
    // Desenha Alizar Interno (face -Y = -hd) e Alizar Externo (face +Y = +hd) em destaque
    if (aiW > 0.002 && aiE > 0.001) {
      const ov = Math.min(0.015, aiW * 0.4);
      ctx.save(); ctx.fillStyle = '#fbbf24';
      rect(-hw - aiW, -hd - aiE, -hw + ov, -hd, true);
      rect(hw - ov, -hd - aiE, hw + aiW, -hd, true);
      ctx.restore();
    }
    if (aeW > 0.002 && aeE > 0.001) {
      const ov = Math.min(0.015, aeW * 0.4);
      ctx.save(); ctx.fillStyle = '#f97316';
      rect(-hw - aeW, hd, -hw + ov, hd + aeE, true);
      rect(hw - ov, hd, hw + aeW, hd + aeE, true);
      ctx.restore();
    }
    if (forma === 'esq_porta_abrir') {
      rect(-hw, -hd, -hw + 0.05, hd, true);
      rect(hw - 0.05, -hd, hw, hd, true);
      rect(-hw, -hd - w, -hw + 0.04, -hd, true);
      arco(-hw, -hd, w, 270, 360);
    } else if (forma === 'esq_porta_2f') {
      rect(-hw, -hd, -hw + 0.05, hd, true);
      rect(hw - 0.05, -hd, hw, hd, true);
      rect(-hw, -hd - hw, -hw + 0.04, -hd, true);
      rect(hw - 0.04, -hd - hw, hw, -hd, true);
      arco(-hw, -hd, hw, 270, 360);
      arco(hw, -hd, hw, 180, 270);
    } else if (forma === 'esq_porta_pivot') {
      rect(-hw, -hd, -hw + 0.05, hd, true);
      rect(hw - 0.05, -hd, hw, hd, true);
      const px = -hw + w * 0.18;
      rect(px - 0.025, -hd - w * 0.82, px + 0.025, hd + w * 0.18, true);
      arco(px, 0, w * 0.82, 270, 360);
    } else {
      rect(-hw, -hd, hw, hd, true);
      ctx.strokeStyle = '#38bdf8';
      if (forma === 'esq_correr') {
        const nf = Math.max(2, Math.min(6, o.qtd_lugares || 2));
        const fw = w / nf;
        for (let k = 0; k < nf; k++) {
          const yk = (k % 2 === 0) ? -hd * 0.28 : hd * 0.28;
          line(-hw + k * fw, yk, -hw + (k + 1) * fw + 0.03, yk);
        }
      } else if (forma === 'esq_basculante') {
        line(-hw, 0, hw, 0); line(-hw, -hd, hw, hd);
      } else {
        line(-hw, 0, hw, 0);
      }
    }
  } else if (forma === 'banqueta' || forma === 'pufe' || forma === 'utensilio_red' || forma === 'fruteira' || forma === 'luminaria_piso') {
    const r = 0.5 * Math.min(w, d);
    circ(0, 0, r, true);
    circ(0, 0, r * 0.45, false);
  } else {
    rect(-hw, -hd, hw, hd, true);
  }

  // Seta discreta indicando a frente (-Y local) no ghost ou selecionado
  if (ehGhost || ehSel) {
    ctx.strokeStyle = '#fde047';
    ctx.lineWidth = 2.0 / scale;
    line(0, -hd, 0, -hd - 0.20);
  }
  ctx.restore();

  // Rótulo do ID
  if (!ehGhost) {
    ctx.save();
    ctx.font = 'bold 10px system-ui, sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillStyle = ehSel ? '#fde047' : '#ffffff';
    ctx.fillText(o.id, p[0], p[1]);
    ctx.restore();
  }
}

function render() {
  const W = canvas.width, H = canvas.height;
  ctx.fillStyle = '#070d19';
  ctx.fillRect(0, 0, W, H);

  // Grade suave de 1m
  ctx.strokeStyle = 'rgba(148, 163, 184, 0.08)';
  ctx.lineWidth = 1;
  const x0 = Math.floor(s2w(0, H)[0]) - 1, x1 = Math.ceil(s2w(W, 0)[0]) + 1;
  const y0 = Math.floor(s2w(0, H)[1]) - 1, y1 = Math.ceil(s2w(W, 0)[1]) + 1;
  ctx.beginPath();
  for (let gx = x0; gx <= x1; gx++) { const sx = w2s(gx, 0)[0]; ctx.moveTo(sx, 0); ctx.lineTo(sx, H); }
  for (let gy = y0; gy <= y1; gy++) { const sy = w2s(0, gy)[1]; ctx.moveTo(0, sy); ctx.lineTo(W, sy); }
  ctx.stroke();

  // Marcenaria existente (fundo de referência tracejado)
  ctx.save();
  ctx.strokeStyle = 'rgba(16, 185, 129, 0.55)';
  ctx.fillStyle = 'rgba(16, 185, 129, 0.12)';
  ctx.setLineDash([4, 3]);
  ctx.lineWidth = 1.2;
  (DATA.moveis_ref || []).forEach(function(poly) {
    if (!poly || poly.length < 3) return;
    ctx.beginPath();
    poly.forEach(function(pt, idx) {
      const s = w2s(pt[0], pt[1]);
      if (idx === 0) ctx.moveTo(s[0], s[1]); else ctx.lineTo(s[0], s[1]);
    });
    ctx.closePath(); ctx.fill(); ctx.stroke();
  });
  ctx.restore();

  // Paredes da planta
  ctx.strokeStyle = '#cbd5e1';
  ctx.lineWidth = 2.2;
  ctx.beginPath();
  (DATA.paredes || []).forEach(function(w) {
    const a = w2s(w[0], w[1]), b = w2s(w[2], w[3]);
    ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]);
  });
  ctx.stroke();

  // Portas (laranja) e Janelas (azul)
  (DATA.esquadrias || []).forEach(function(e) {
    ctx.strokeStyle = e[4] === 'Porta' ? '#fb923c' : '#38bdf8';
    ctx.lineWidth = 3.0;
    const a = w2s(e[0], e[1]), b = w2s(e[2], e[3]);
    ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); ctx.stroke();
  });

  // Nomes dos ambientes
  ctx.font = '600 11px system-ui, sans-serif';
  ctx.textAlign = 'center';
  ctx.fillStyle = 'rgba(148, 163, 184, 0.72)';
  (DATA.ambientes || []).forEach(function(a) {
    const p = w2s(a.cx, a.cy);
    ctx.fillText(a.nome, p[0], p[1]);
  });

  // Blocos de humanização já colocados
  objetos.forEach(function(o) { desenharBlocoCAD(o, false, o.id === selId); });

  // Ghost ao vivo no modo Posicionar
  if (modo === 'place' && mouseW.inside) {
    desenharBlocoCAD(lerGhostObj(), true, false);
  }

  document.getElementById('st-count').textContent = objetos.length + ' bloco(s) na planta';
}

function hitTestObjeto(wx, wy) {
  for (let i = objetos.length - 1; i >= 0; i--) {
    const o = objetos[i];
    const rad = -(Number(o.rotacao_graus || 0) * Math.PI / 180.0);
    const dx = wx - o.cx, dy = wy - o.cy;
    const lx = dx * Math.cos(rad) - dy * Math.sin(rad);
    const ly = dx * Math.sin(rad) + dy * Math.cos(rad);
    const hw = Math.max(0.22, Number(o.largura) / 2.0);
    const hd = Math.max(0.22, Number(o.profundidade) / 2.0);
    if (Math.abs(lx) <= hw && Math.abs(ly) <= hd) return o;
  }
  return null;
}

canvas.addEventListener('contextmenu', function(e) { e.preventDefault(); });

canvas.addEventListener('pointerdown', function(e) {
  const rect = canvas.getBoundingClientRect();
  const sx = e.clientX - rect.left, sy = e.clientY - rect.top;
  const wpt = s2w(sx, sy);

  // Pan com botão direito ou meio
  if (e.button === 1 || e.button === 2) {
    panning = true;
    panStart = { sx: e.clientX, sy: e.clientY, px: panX, py: panY };
    return;
  }

  if (modo === 'place') {
    const g = lerGhostObj();
    g.cx = snapV(wpt[0]);
    g.cy = snapV(wpt[1]);
    sendBridge({
      action: 'ADD_HUM', modelo: g.modelo, cx: g.cx, cy: g.cy,
      largura: g.largura, profundidade: g.profundidade, altura: g.altura,
      z_base: g.z_base, qtd_lugares: g.qtd_lugares, rotacao_graus: g.rotacao_graus,
      espelhar_x: Boolean(g.espelhar_x), espelhar_y: Boolean(g.espelhar_y),
      alizar_int_larg: g.alizar_int_larg, alizar_int_esp: g.alizar_int_esp,
      alizar_ext_larg: g.alizar_ext_larg, alizar_ext_esp: g.alizar_ext_esp,
      cor: g.cor
    });
    return;
  }

  // Modo Selecionar / Mover
  const hit = hitTestObjeto(wpt[0], wpt[1]);
  if (hit) {
    abrirInspetor(hit.id);
    draggingObj = true;
    dragOff = { x: hit.cx - wpt[0], y: hit.cy - wpt[1] };
    canvas.style.cursor = 'grabbing';
  } else {
    abrirInspetor(null);
    panning = true;
    panStart = { sx: e.clientX, sy: e.clientY, px: panX, py: panY };
  }
});

canvas.addEventListener('pointermove', function(e) {
  const rect = canvas.getBoundingClientRect();
  const sx = e.clientX - rect.left, sy = e.clientY - rect.top;
  const wpt = s2w(sx, sy);
  mouseW = { x: wpt[0], y: wpt[1], inside: true };
  document.getElementById('hud-xy').textContent = 'X: ' + snapV(wpt[0]).toFixed(2) + 'm | Y: ' + snapV(wpt[1]).toFixed(2) + 'm';

  if (panning) {
    panX = panStart.px + (e.clientX - panStart.sx);
    panY = panStart.py + (e.clientY - panStart.sy);
    render();
    return;
  }
  if (draggingObj && selId) {
    const o = objetos.find(function(x) { return x.id === selId; });
    if (o) {
      o.cx = snapV(wpt[0] + dragOff.x);
      o.cy = snapV(wpt[1] + dragOff.y);
      marcarDirty();
      render();
    }
    return;
  }
  if (modo === 'place') render();
});

function stopPointer() {
  if (draggingObj && selId) {
    canvas.style.cursor = 'default';
  }
  draggingObj = false;
  panning = false;
}
canvas.addEventListener('pointerup', stopPointer);
canvas.addEventListener('pointerleave', function() { mouseW.inside = false; stopPointer(); render(); });

canvas.addEventListener('wheel', function(e) {
  e.preventDefault();
  const rect = canvas.getBoundingClientRect();
  const sx = e.clientX - rect.left, sy = e.clientY - rect.top;
  const before = s2w(sx, sy);
  const f = e.deltaY < 0 ? 1.15 : 0.87;
  scale = Math.max(12, Math.min(350, scale * f));
  panX = sx - before[0] * scale;
  panY = sy + before[1] * scale;
  render();
}, { passive: false });

window.addEventListener('keydown', function(e) {
  const tag = (e.target && e.target.tagName) ? e.target.tagName.toUpperCase() : '';
  if (tag === 'INPUT' || tag === 'SELECT' || tag === 'TEXTAREA') return;
  const k = e.key.toLowerCase();
  if (k === 'r') {
    if (modo === 'place') girarGhost(90);
    else if (selId) rotSel(90);
  } else if (k === 'm') {
    if (modo === 'place') espelharGhost('x');
    else if (selId) espelharSel('x');
  } else if (e.key === 'Delete' && selId) {
    delSel();
  }
});

function initUI() {
  const cats = ['Todas'];
  MODELS_LIST.forEach(function(m) {
    if (CAT[m] && !cats.includes(CAT[m].categoria)) cats.push(CAT[m].categoria);
  });
  document.getElementById('sel-cat').innerHTML = cats.map(function(c) {
    return '<option value="' + escHtml(c) + '">' + escHtml(c) + '</option>';
  }).join('');
  const corOpts = CORES_LIST.map(function(c) {
    return '<option value="' + escHtml(c) + '">' + escHtml(c) + '</option>';
  }).join('');
  document.getElementById('sel-cor').innerHTML = corOpts;
  document.getElementById('ed-cor').innerHTML = corOpts;

  window.filtrarModelos();
  if (DATA.modelo_padrao && CAT[DATA.modelo_padrao]) {
    document.getElementById('sel-mod').value = DATA.modelo_padrao;
  }
  window.carregarSpecModelo();
  window.setModo(modo);
  if (selId) abrirInspetor(selId);
}

initUI();
resetZoom();
window.addEventListener('resize', resetZoom);

// Quando a aba do Streamlit sai do estado oculto (width 0 -> real), re-enquadra a planta automaticamente!
if (typeof ResizeObserver !== 'undefined') {
  const ro = new ResizeObserver(function() {
    const wNow = wrap.clientWidth || 0;
    const hNow = wrap.clientHeight || 0;
    if (wNow > 100 && hNow > 100 && (Math.abs(wNow - lastCanvasW) > 4 || Math.abs(hNow - lastCanvasH) > 4)) {
      resetZoom();
    }
  });
  ro.observe(wrap);
}
setTimeout(resetZoom, 150);
setTimeout(resetZoom, 500);
</script>
</body>
</html>
"""


def renderizar_aba_humanizacao(dados: dict, cfg: dict, mmov_mod=None, limpar_cache_fn=None) -> None:
    dados.setdefault("humanizacao", [])
    for i, o in enumerate(dados["humanizacao"], start=1):
        mhum.normalizar_objeto_humanizacao(o, idx=i)

    # Campo-ponte oculto para o canvas 2D interativo
    st.markdown(
        """
        <style>
        div[data-testid="stTextInput"]:has(input[aria-label="BRIDGE_HUM_2D_INPUT"]) {
            opacity: 0.01 !important; height: 1px !important; width: 1px !important;
            overflow: hidden !important; position: fixed !important; bottom: 0; right: 0; pointer-events: none !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    st.text_input("BRIDGE_HUM_2D_INPUT", key="bridge_hum_2d_input", label_visibility="collapsed")

    ativos = [o for o in dados["humanizacao"] if o.get("ativo", True)]
    n_esqs_proj = sum(1 for e in dados.get("esquadrias", []) if e.get("ativa", True))
    c1, c2, c3, c4, c5 = st.columns([0.75, 0.75, 1.45, 1.25, 1.05])
    c1.metric("Blocos na Planta", len(ativos))
    c2.metric("Catálogo", f"{len(chum.CATALOGO_HUMANIZACAO)} blocos")
    if c3.button(
        f"🚪🪟 Importar Esquadrias do Projeto ({n_esqs_proj})",
        type="primary",
        use_container_width=True,
        disabled=(n_esqs_proj == 0),
        key="btn_importar_esqs_hum",
        help="Insere ou atualiza todas as portas e janelas do projeto diretamente em suas posições exatas na planta 2D, vistas e 3D.",
    ):
        _, _, msg_imp = mhum.importar_esquadrias_projeto_para_humanizacao(dados, cfg)
        st.session_state["versao_editor_hum"] = st.session_state.get("versao_editor_hum", 0) + 1
        if limpar_cache_fn:
            limpar_cache_fn()
        st.toast(msg_imp, icon="🚪")
        st.rerun()
    dxf_bytes = mhum.exportar_planta_humanizada_dxf(dados)
    c4.download_button(
        "⬇️ Exportar Planta Humanizada (.DXF)",
        data=dxf_bytes,
        file_name="planta_baixa_humanizada_2d.dxf",
        mime="application/dxf",
        use_container_width=True,
        key="dl_planta_humanizada_dxf",
    )
    if c5.button("🗑️ Limpar Blocos", use_container_width=True, disabled=not dados["humanizacao"], key="btn_limpar_toda_hum"):
        dados["humanizacao"] = []
        st.session_state["versao_editor_hum"] = st.session_state.get("versao_editor_hum", 0) + 1
        if limpar_cache_fn:
            limpar_cache_fn()
        st.toast("Todos os blocos de humanização foram removidos.", icon="🗑️")
        st.rerun()

    st.caption(
        "**Como usar:** escolha a categoria e o bloco paramétrico (camas, sofás, mesas c/ cadeiras, poltronas, geladeiras, utensílios de bancada ou plantas), "
        "ajuste as dimensões se quiser e **clique diretamente na planta 2D** para posicionar. "
        "Todos os blocos aparecem automaticamente nas **Vistas Internas / Cortes (DXF)**, na **Maquete 3D** e no **🚶 Passeio 3D (1ª Pessoa)**."
    )

    # Polígonos de referência da marcenaria existente (se houver)
    movs_ref = []
    if mmov_mod is not None:
        for i_m, m in enumerate(dados.get("moveis", []), start=1):
            if m.get("ativo", True):
                try:
                    poly_m, _ = mmov_mod.poligono_planta_movel(mmov_mod.normalizar_movel_dict(dict(m), idx=i_m))
                    movs_ref.append([[round(pt[0], 3), round(pt[1], 3)] for pt in poly_m])
                except Exception:
                    pass

    xs_b, ys_b = [], []
    for w in dados.get("paredes", []):
        xs_b.extend([float(w["x1"]), float(w["x2"])])
        ys_b.extend([float(w["y1"]), float(w["y2"])])
    if xs_b and ys_b:
        bnds_real = [round(min(xs_b), 3), round(min(ys_b), 3), round(max(xs_b), 3), round(max(ys_b), 3)]
    else:
        bnds_real = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]

    payload = {
        "bounds": bnds_real,
        "paredes": [[round(float(w["x1"]), 3), round(float(w["y1"]), 3), round(float(w["x2"]), 3), round(float(w["y2"]), 3)] for w in dados.get("paredes", [])],
        "esquadrias": [
            [round(float(e["p1_vao"][0]), 3), round(float(e["p1_vao"][1]), 3), round(float(e["p2_vao"][0]), 3), round(float(e["p2_vao"][1]), 3), e.get("tipo", "Porta")]
            for e in dados.get("esquadrias", [])
            if e.get("ativa", True) and e.get("p1_vao") and e.get("p2_vao")
        ],
        "ambientes": [{"nome": a["nome"], "cx": round(float(a["cx"]), 3), "cy": round(float(a["cy"]), 3)} for a in dados.get("ambientes", [])],
        "moveis_ref": movs_ref,
        "objetos": [o for o in dados["humanizacao"] if o.get("ativo", True)],
        "catalogo": chum.CATALOGO_HUMANIZACAO,
        "cores_map": chum.PALETA_CORES_HUMANIZACAO,
        "modo_inicial": "place",
    }
    html_out = _TEMPLATE_HTML_PLANTA_HUM_2D.replace("__PAYLOAD_JSON__", _safe_json(payload))
    components.html(html_out, height=670)

    # Tabela editável sincronizada abaixo do canvas
    if dados["humanizacao"]:
        with st.expander(f"📋 Tabela Completa de Blocos de Humanização ({len(dados['humanizacao'])})", expanded=False):
            df_h = pd.DataFrame([
                {
                    "ativo": bool(o["ativo"]),
                    "id": o["id"],
                    "modelo": o["modelo"],
                    "nome": o["nome"],
                    "ambiente": o["ambiente"],
                    "largura": float(o["largura"]),
                    "profundidade": float(o["profundidade"]),
                    "altura": float(o["altura"]),
                    "z_base": float(o["z_base"]),
                    "qtd_lugares": int(o["qtd_lugares"]),
                    "rotacao_graus": float(o["rotacao_graus"]),
                    "espelhar_x": bool(o.get("espelhar_x", False)),
                    "espelhar_y": bool(o.get("espelhar_y", False)),
                    "alizar_int_larg": float(o.get("alizar_int_larg", 0.0)),
                    "alizar_int_esp": float(o.get("alizar_int_esp", 0.0)),
                    "alizar_ext_larg": float(o.get("alizar_ext_larg", 0.0)),
                    "alizar_ext_esp": float(o.get("alizar_ext_esp", 0.0)),
                    "cor": o["cor"],
                    "cx": float(o["cx"]),
                    "cy": float(o["cy"]),
                }
                for o in dados["humanizacao"]
            ])
            ed_h = st.data_editor(
                df_h,
                use_container_width=True,
                hide_index=True,
                key=f"ed_hum_tbl_v{st.session_state.get('versao_editor_hum', 0)}",
                column_config={
                    "ativo": st.column_config.CheckboxColumn("Ativo"),
                    "id": st.column_config.TextColumn("ID", disabled=True),
                    "modelo": st.column_config.SelectboxColumn("Modelo", options=chum.OPCOES_MODELOS_HUM),
                    "nome": st.column_config.TextColumn("Nome"),
                    "ambiente": st.column_config.TextColumn("Ambiente"),
                    "largura": st.column_config.NumberColumn("Larg (m)", min_value=0.10, max_value=12.0, step=0.05, format="%.2f"),
                    "profundidade": st.column_config.NumberColumn("Prof (m)", min_value=0.03, max_value=12.0, step=0.05, format="%.2f"),
                    "altura": st.column_config.NumberColumn("Alt (m)", min_value=0.01, max_value=15.0, step=0.05, format="%.2f"),
                    "z_base": st.column_config.NumberColumn("Base Z (m)", min_value=-15.0, max_value=30.0, step=0.05, format="%.2f"),
                    "qtd_lugares": st.column_config.NumberColumn("Lugares", min_value=0, max_value=14, step=1),
                    "rotacao_graus": st.column_config.NumberColumn("Rot (°)", min_value=0.0, max_value=360.0, step=15.0, format="%.0f"),
                    "espelhar_x": st.column_config.CheckboxColumn("Esp. H"),
                    "espelhar_y": st.column_config.CheckboxColumn("Esp. V"),
                    "alizar_int_larg": st.column_config.NumberColumn("Aliz. Int. L (m)", min_value=0.0, max_value=0.30, step=0.005, format="%.3f"),
                    "alizar_int_esp": st.column_config.NumberColumn("Aliz. Int. E (m)", min_value=0.0, max_value=0.10, step=0.005, format="%.3f"),
                    "alizar_ext_larg": st.column_config.NumberColumn("Aliz. Ext. L (m)", min_value=0.0, max_value=0.30, step=0.005, format="%.3f"),
                    "alizar_ext_esp": st.column_config.NumberColumn("Aliz. Ext. E (m)", min_value=0.0, max_value=0.10, step=0.005, format="%.3f"),
                    "cor": st.column_config.SelectboxColumn("Cor 3D", options=chum.OPCOES_CORES_HUM),
                    "cx": st.column_config.NumberColumn("X (m)", step=0.05, format="%.3f"),
                    "cy": st.column_config.NumberColumn("Y (m)", step=0.05, format="%.3f"),
                },
            )
            for i, row in ed_h.iterrows():
                oi = dados["humanizacao"][i]
                for col in ("ativo", "modelo", "nome", "ambiente", "largura", "profundidade", "altura", "z_base", "qtd_lugares", "rotacao_graus", "espelhar_x", "espelhar_y", "alizar_int_larg", "alizar_int_esp", "alizar_ext_larg", "alizar_ext_esp", "cor", "cx", "cy"):
                    oi[col] = row[col]
                mhum.normalizar_objeto_humanizacao(oi, idx=i + 1)
                if oi.get("origem_esq_id"):
                    oeid = str(oi["origem_esq_id"]).upper()
                    for esq_p in dados.get("esquadrias", []):
                        if str(esq_p.get("id", "")).upper() == oeid:
                            for ck in ("alizar_int_larg", "alizar_int_esp", "alizar_ext_larg", "alizar_ext_esp"):
                                esq_p[ck] = oi[ck]
                            break
