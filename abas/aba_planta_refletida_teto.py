"""
Aba de Planta Baixa Refletida de Teto (RCP — Reflected Ceiling Plan) Interativa:
- Paredes, esquadrias e mobiliário em linhas finas cinza fraco (referência discreta);
- Destaque total para forros/sancas de gesso, luminárias (inclusive Ventilador de Teto e Refletores),
  todos os interruptores e ligações de comando (Simples, Em Série, Three-Way e Four-Way);
- Clique em QUALQUER LUMINÁRIA ou em QUALQUER INTERRUPTOR na planta 2D para editar parâmetros e
  vincular 1 ou mais interruptores ao mesmo circuito/grupo de luminárias;
- Tabela interativa (st.data_editor) + barra rápida multi-seleção permitindo vincular 1, 2, 3, 4 ou mais
  interruptores diferentes ao mesmo circuito de luminárias (Simples, Série, Three-Way e Four-Way);
- Leitura automática das layers de luminárias do DXF e exportação da RCP em .DXF.
"""

import json
import math as _m
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from motores import motor_planta_refletida_teto as mrcp
from motores import motor_caderno_rcp_pdf as mrcp_pdf


def _safe_json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")


_TEMPLATE_HTML_RCP = r"""
<style>
  #rcp-wrap { font-family: sans-serif; border-radius: 10px; overflow: hidden; border: 1px solid #334155; background: __BG_OUT__; color: __TXT_OUT__; }
  #rcp-bar { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; padding: 7px 10px; background: #0f172a; border-bottom: 1px solid #334155; font-size: 12px; color: #e2e8f0; }
  .rcp-btn { background: #1e293b; color: #f8fafc; border: 1px solid #475569; border-radius: 6px; padding: 4px 9px; font-size: 11.5px; cursor: pointer; font-weight: 600; }
  .rcp-btn:hover { border-color: #38bdf8; }
  .rcp-btn.ativo { background: #0284c7; border-color: #38bdf8; color: #fff; }
  .rcp-btn.link-on { background: #ca8a04; border-color: #fde047; color: #0f172a; }
  .rcp-btn.add-on { background: #059669; border-color: #34d399; color: #fff; }
  #rcp-link-hud { display: none; flex-wrap: wrap; align-items: center; gap: 6px; padding: 7px 10px; background: #172554; border-bottom: 1px solid #3b82f6; font-size: 11.5px; color: #e0f2fe; }
  #rcp-add-hud { display: none; flex-wrap: wrap; align-items: center; gap: 6px; padding: 6px 10px; background: #064e3b; border-bottom: 1px solid #10b981; font-size: 11.5px; color: #d1fae5; }
  .rcp-btn.draw-on { background: #7c3aed; border-color: #c4b5fd; color: #fff; }
  #rcp-draw-hud { display: none; flex-wrap: wrap; align-items: center; gap: 6px; padding: 7px 10px; background: #2e1065; border-bottom: 1px solid #a78bfa; font-size: 11.5px; color: #f3e8ff; }
  .rcp-btn.batch-on { background: #0e7490; border-color: #22d3ee; color: #fff; }
  #rcp-batch-hud { display: none; flex-wrap: wrap; align-items: center; gap: 6px; padding: 7px 10px; background: #083344; border-bottom: 1px solid #06b6d4; font-size: 11.5px; color: #cffafe; }
  .rcp-btn.toggle-on { background: #b45309; border-color: #fde047; color: #fff; }
  #rcp-toggle-hud { display: none; flex-wrap: wrap; align-items: center; gap: 6px; padding: 7px 10px; background: #451a03; border-bottom: 1px solid #f59e0b; font-size: 11.5px; color: #fef3c7; }
  #rcp-svg-box { position: relative; width: 100%; height: 590px; overflow: hidden; cursor: grab; user-select: none; }
  #rcp-svg-box:active { cursor: grabbing; }
  #rcp-status { padding: 5px 10px; background: #0f172a; border-top: 1px solid #334155; font-size: 11px; color: #94a3b8; display: flex; justify-content: space-between; gap: 8px; }
</style>
<div id="rcp-wrap">
  <div id="rcp-bar">
    <button id="rcp-m-edit" class="rcp-btn ativo" onclick="rcpSetModo('edit')">✏️ Editar / Ligar no Clique</button>
    <button id="rcp-m-link" class="rcp-btn" onclick="rcpSetModo('link')">🔗 Ligar Vários Interruptores ↔ Luminárias / Circuito</button>
    <button id="rcp-m-add" class="rcp-btn" onclick="rcpSetModo('add')">➕ Inserir Luminária</button>
    <button id="rcp-m-draw" class="rcp-btn" onclick="rcpSetModo('draw_led')">📐 Desenhar Perfil LED (L/U/Ret.)</button>
    <button id="rcp-m-batch" class="rcp-btn" onclick="rcpSetModo('batch_edit')">🛠️ Editar Luminárias em Lote</button>
    <button id="rcp-m-toggle" class="rcp-btn" onclick="rcpSetModo('toggle_sw')">🔘 Acionar Interruptores (ON/OFF)</button>
    <span style="flex:1;"></span>
    <button class="rcp-btn" onclick="rcpZoom(1.25)">🔍+</button>
    <button class="rcp-btn" onclick="rcpZoom(0.80)">🔍-</button>
    <button class="rcp-btn" onclick="rcpResetView()">⌖ Enquadrar</button>
  </div>

  <div id="rcp-link-hud">
    <b>🔗 Modo Ligação:</b>
    <select id="rcp-link-tipo" style="background:#0f172a;color:#fde047;border:1px solid #38bdf8;border-radius:5px;padding:3px 6px;font-size:11.5px;font-weight:bold;max-width:255px;">
      __OPTS_TIPO_LIG__
    </select>
    <select id="rcp-link-quadro" title="Quadro de Luz de origem para todo o conjunto selecionado" style="background:#0f172a;color:#38bdf8;border:1px solid #38bdf8;border-radius:5px;padding:3px 6px;font-size:11.5px;font-weight:bold;">
      __OPTS_QUADROS_LINK__
    </select>
    <input id="rcp-link-circ-cod" type="text" placeholder="Circ. (manter)" title="Opcional: código do circuito para todo o conjunto (ex: IL02, C12)" style="width:86px;background:#020617;color:#fde047;border:1px solid #38bdf8;border-radius:5px;padding:3px 6px;text-align:center;font-weight:bold;font-size:11.5px;" />
    <select id="rcp-link-modelo" onchange="rcpOnModeloLinkChange()" title="Modelo de luminária aplicado a TODAS as luminárias selecionadas" style="background:#0f172a;color:#4ade80;border:1px solid #22c55e;border-radius:5px;padding:3px 6px;font-size:11.5px;font-weight:bold;max-width:230px;">
      __OPTS_MODELOS_LINK__
    </select>
    <input id="rcp-link-pot" type="number" min="0.5" max="5000" step="0.5" placeholder="Pot. W (manter)" title="Opcional: potência em Watts (ou W/m p/ LED linear) aplicada a todas as luminárias selecionadas" style="width:102px;background:#020617;color:#4ade80;border:1px solid #22c55e;border-radius:5px;padding:3px 6px;text-align:center;font-weight:bold;font-size:11.5px;" />
    <select id="rcp-link-cor" title="Opcional: temperatura de cor (K) aplicada a todas as luminárias selecionadas" style="background:#0f172a;color:#fde68a;border:1px solid #f59e0b;border-radius:5px;padding:3px 6px;font-size:11.5px;font-weight:bold;max-width:175px;">
      __OPTS_COR_LINK__
    </select>
    <input id="rcp-link-z" type="number" min="0.20" max="30.00" step="0.05" placeholder="Alt. Z (manter)" title="Opcional: altura de instalação Z (m) aplicada a todas as luminárias selecionadas" style="width:104px;background:#020617;color:#c084fc;border:1px solid #a855f7;border-radius:5px;padding:3px 6px;text-align:center;font-weight:bold;font-size:11.5px;" />
    <select id="rcp-link-circ" onchange="rcpSelecionarCircuitoHud()" style="background:#0f172a;color:#93c5fd;border:1px solid #475569;border-radius:5px;padding:3px 6px;font-size:11.5px;">
      __OPTS_CIRCS__
    </select>
    <input id="rcp-link-tecla" type="text" placeholder="Tecla (auto)" style="width:74px;background:#020617;color:#fff;border:1px solid #475569;border-radius:5px;padding:3px 6px;text-align:center;" />
    <span id="rcp-link-res" style="color:#fde68a;">Clique em 1 ou mais interruptores (vermelho) e nas luminárias (amarelo) ou escolha um circuito...</span>
    <button class="rcp-btn" style="background:#16a34a;border-color:#22c55e;color:#fff;" onclick="rcpSalvarLigacaoRapida()">💾 Gravar Ligação</button>
    <button class="rcp-btn" onclick="rcpLimparSelecaoLink()">🧹 Limpar</button>
  </div>

  <div id="rcp-add-hud">
    <b>➕ Clique no ponto do teto para inserir:</b>
    <select id="rcp-add-modelo" style="background:#0f172a;color:#fff;border:1px solid #34d399;border-radius:5px;padding:3px 6px;font-size:11.5px;max-width:330px;">
      __OPTS_MODELOS__
    </select>
    <select id="rcp-add-trilho" title="Vincular automaticamente ao circuito e interruptores de um Trilho Magnético" style="background:#0f172a;color:#38bdf8;border:1px solid #38bdf8;border-radius:5px;padding:3px 6px;font-size:11.5px;max-width:310px;">
      __OPTS_TRILHOS_ADD__
    </select>
  </div>

  <div id="rcp-toggle-hud">
    <b>🔘 Testar Interruptores & Trilhos (ON/OFF):</b>
    <span>Clique em qualquer <b>interruptor (vermelho)</b> ou <b>trilho magnético</b> na planta para ligar ou desligar suas luminárias.</span>
    <span id="rcp-toggle-res" style="color:#fde047;font-weight:bold;"></span>
    <button class="rcp-btn" style="background:#ca8a04;border-color:#fde047;color:#0f172a;" onclick="rcpSetTodasLuzes(true)">☀️ Ligar Todas</button>
    <button class="rcp-btn" style="background:#334155;border-color:#94a3b8;color:#f8fafc;" onclick="rcpSetTodasLuzes(false)">🌑 Desligar Todas</button>
  </div>

  <div id="rcp-draw-hud">
    <b>📐 Traçar Perfil LED:</b>
    <select id="rcp-draw-modelo" style="background:#0f172a;color:#fde047;border:1px solid #a78bfa;border-radius:5px;padding:3px 6px;font-size:11.5px;max-width:250px;">
      __OPTS_MODELOS_LED__
    </select>
    <label style="cursor:pointer;"><input id="rcp-draw-ortho" type="checkbox" checked /> Ortho 90°</label>
    <label style="cursor:pointer;"><input id="rcp-draw-snap" type="checkbox" /> Snap 5cm</label>
    <label style="cursor:pointer;"><input id="rcp-draw-closed" type="checkbox" onchange="rcpDrawRedraw()" /> Fechar</label>
    <span style="border-left:1px solid #6d28d9;padding-left:6px;">X:</span>
    <input id="rcp-draw-x" type="number" step="0.01" placeholder="X (m)" style="width:72px;background:#020617;color:#38bdf8;border:1px solid #7c3aed;border-radius:5px;padding:2px 5px;text-align:center;font-weight:bold;" />
    <span>Y:</span>
    <input id="rcp-draw-y" type="number" step="0.01" placeholder="Y (m)" style="width:72px;background:#020617;color:#38bdf8;border:1px solid #7c3aed;border-radius:5px;padding:2px 5px;text-align:center;font-weight:bold;" />
    <button class="rcp-btn" style="background:#4c1d95;border-color:#a78bfa;" onclick="rcpDrawAddManualPt()">➕ Ponta (X,Y)</button>
    <span id="rcp-draw-res" style="color:#fde68a;font-size:11px;">Clique na planta ou digite X,Y da Ponta Inicial...</span>
    <button class="rcp-btn" onclick="rcpDrawDesfazer()">↩️ Desfazer</button>
    <button class="rcp-btn" style="background:#16a34a;border-color:#22c55e;color:#fff;" onclick="rcpConcluirPerfilLed()">💾 Concluir Perfil</button>
    <button class="rcp-btn" onclick="rcpDrawLimpar()">🧹 Limpar</button>
  </div>

  <div id="rcp-batch-hud">
    <b>🛠️ Editar em Lote:</b>
    <select id="rcp-batch-circ" onchange="rcpBatchSelCircuito()" style="background:#0f172a;color:#38bdf8;border:1px solid #06b6d4;border-radius:5px;padding:3px 6px;font-size:11.5px;">
      __OPTS_CIRCS__
    </select>
    <select id="rcp-batch-amb" onchange="rcpBatchSelAmbiente()" style="background:#0f172a;color:#67e8f9;border:1px solid #06b6d4;border-radius:5px;padding:3px 6px;font-size:11.5px;">
      __OPTS_AMBS_BATCH__
    </select>
    <button class="rcp-btn" style="background:#155e75;border-color:#22d3ee;" onclick="rcpBatchSelTodas()">☑️ Todas</button>
    <span id="rcp-batch-res" style="color:#fde68a;">Clique nas luminárias na planta para selecionar em lote...</span>
    <button id="rcp-batch-open-btn" class="rcp-btn" style="background:#0284c7;border-color:#38bdf8;color:#fff;" onclick="rcpAbrirModalLote()">⚙️ Editar Selecionadas (0)</button>
    <button class="rcp-btn" onclick="rcpBatchLimpar()">🧹 Limpar</button>
  </div>

  <div id="rcp-svg-box">
    <svg id="rcp-svg" width="100%" height="100%" preserveAspectRatio="xMidYMid meet"></svg>
  </div>
  <div id="rcp-status">
    <span id="rcp-st-txt">🌟 Clique em qualquer LUMINÁRIA (amarelo) ou INTERRUPTOR (vermelho) para editar e vincular circuitos (Simples, Série, 3-Way, 4-Way).</span>
    <span>Scroll = Zoom • Arraste = Mover • Cheia = Tetos/Forros | Cinza Metálico = Trilho Magnético (s/ emissão) | Amarelo = Luz | Vermelho = Interruptores</span>
  </div>
</div>

<script>
(function() {
  const DATA = __JSON_RCP__;
  const pWin = window.parent;
  const pDoc = pWin.document;
  const svg = document.getElementById('rcp-svg');
  const box = document.getElementById('rcp-svg-box');
  const stTxt = document.getElementById('rcp-st-txt');

  const temaEscuro = Boolean(DATA.tema_escuro);
  const corBasePar = temaEscuro ? 'rgba(148,163,184,0.34)' : 'rgba(100,116,139,0.42)';
  const corBaseMob = temaEscuro ? 'rgba(100,116,139,0.24)' : 'rgba(148,163,184,0.35)';
  const corGesso = temaEscuro ? '#22d3ee' : '#0284c7';
  const corGessoFill = temaEscuro ? 'rgba(34,211,238,0.06)' : 'rgba(2,132,199,0.06)';
  const corLum = temaEscuro ? '#facc15' : '#d97706';
  const corInt = '#ef4444';
  const corTxtAmb = temaEscuro ? 'rgba(203,213,225,0.65)' : '#475569';
  const corTxtDest = temaEscuro ? '#f8fafc' : '#0f172a';

  const b = DATA.bounds || [0, 0, 10, 8];
  const spanM = Math.max(2, Math.max(b[2] - b[0], b[3] - b[1]));
  const pad = Math.max(1.0, spanM * 0.10);
  const baseVB = { x: b[0] - pad, y: -(b[3] + pad), w: Math.max(2, (b[2] - b[0]) + 2 * pad), h: Math.max(2, (b[3] - b[1]) + 2 * pad) };
  let vb = Object.assign({}, baseVB);

  let modo = 'edit';
  let linkInts = [];
  let linkLums = [];
  let drawPts = [];
  let drawCursor = null;
  let batchLums = [];
  let arrastando = false;
  let downPt = null;
  let downVB = null;

  function esc(s) { return String(s || '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }
  function sx(x) { return Number(x); }
  function sy(y) { return -Number(y); }
  // Mantém ícones e textos proporcionais ao nível de zoom atual (sem ficar gigante ao dar zoom!)
  function pxUnit() {
    const rect = svg.getBoundingClientRect();
    const wPx = Math.max(320, rect.width || 900);
    const hPx = Math.max(300, rect.height || 590);
    const mPerPx = Math.max(vb.w / wPx, vb.h / hPx);
    return Math.min(Math.max(mPerPx, 0.0028), 0.045);
  }

  function aplicarVB() {
    svg.setAttribute('viewBox', `${vb.x.toFixed(4)} ${vb.y.toFixed(4)} ${vb.w.toFixed(4)} ${vb.h.toFixed(4)}`);
  }

  function clientParaMundo(cx, cy) {
    const rect = svg.getBoundingClientRect();
    const scaleX = vb.w / Math.max(1, rect.width);
    const scaleY = vb.h / Math.max(1, rect.height);
    const sc = Math.max(scaleX, scaleY);
    const offX = (rect.width - vb.w / sc) * 0.5;
    const offY = (rect.height - vb.h / sc) * 0.5;
    const wx = vb.x + (cx - rect.left - offX) * sc;
    const wy = -(vb.y + (cy - rect.top - offY) * sc);
    return { x: wx, y: wy };
  }

  function enviarBridge(obj) {
    const inp = pDoc.querySelector('input[aria-label="BRIDGE_RCP_2D_INPUT"]');
    if (!inp) { stTxt.textContent = '🔴 Ponte BRIDGE_RCP_2D_INPUT não encontrada.'; return; }
    obj.ts = Date.now();
    const setter = Object.getOwnPropertyDescriptor(pWin.HTMLInputElement.prototype, 'value').set;
    inp.focus();
    setter.call(inp, JSON.stringify(obj));
    inp.dispatchEvent(new pWin.Event('input', { bubbles: true }));
    inp.dispatchEvent(new pWin.Event('change', { bubbles: true }));
    inp.dispatchEvent(new pWin.KeyboardEvent('keydown', { key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true }));
    inp.blur();
  }

  function _calcularCompDraw(pts, fech) {
    if (!pts || pts.length < 2) return 0;
    let tot = 0;
    const nSeg = (fech && pts.length >= 3) ? pts.length : (pts.length - 1);
    for (let i = 0; i < nSeg; i++) {
      const a = pts[i], b = pts[(i + 1) % pts.length];
      tot += Math.hypot(b[0] - a[0], b[1] - a[1]);
    }
    return tot;
  }

  function _aplicarOrthoESnap(wx, wy) {
    let x = wx, y = wy;
    const chkSnap = document.getElementById('rcp-draw-snap');
    if (chkSnap && chkSnap.checked) {
      x = Math.round(x / 0.05) * 0.05;
      y = Math.round(y / 0.05) * 0.05;
    }
    const chkOrtho = document.getElementById('rcp-draw-ortho');
    if (chkOrtho && chkOrtho.checked && drawPts.length > 0) {
      const last = drawPts[drawPts.length - 1];
      if (Math.abs(x - last[0]) >= Math.abs(y - last[1])) y = last[1];
      else x = last[0];
    }
    return [Number(x.toFixed(4)), Number(y.toFixed(4))];
  }

  function atualizarDrawRes() {
    const el = document.getElementById('rcp-draw-res');
    const fech = Boolean(document.getElementById('rcp-draw-closed') && document.getElementById('rcp-draw-closed').checked);
    const comp = _calcularCompDraw(drawPts, fech);
    const curTxt = drawCursor ? ` | Cursor: X=${drawCursor[0].toFixed(3)} Y=${drawCursor[1].toFixed(3)}` : '';
    if (el) {
      if (drawPts.length === 0) {
        el.textContent = 'Clique na planta ou digite X,Y da Ponta Inicial...' + curTxt;
      } else {
        const last = drawPts[drawPts.length - 1];
        el.innerHTML = `<b>${drawPts.length} ponta(s)</b> • Total: <b>${comp.toFixed(2)}m</b> • Última: (${last[0].toFixed(3)}, ${last[1].toFixed(3)})${curTxt}`;
      }
    }
  }

  function _prefillInputsDraw(pt) {
    const ix = document.getElementById('rcp-draw-x');
    const iy = document.getElementById('rcp-draw-y');
    if (ix) ix.value = Number(pt[0]).toFixed(3);
    if (iy) iy.value = Number(pt[1]).toFixed(3);
  }

  window.rcpDrawRedraw = function() { atualizarDrawRes(); desenhar(); };
  window.rcpDrawAddManualPt = function() {
    const ix = document.getElementById('rcp-draw-x');
    const iy = document.getElementById('rcp-draw-y');
    const x = parseFloat(ix ? ix.value : '');
    const y = parseFloat(iy ? iy.value : '');
    if (!Number.isFinite(x) || !Number.isFinite(y)) {
      stTxt.textContent = '⚠️ Digite valores numéricos válidos de X (m) e Y (m).';
      return;
    }
    const pt = [Number(x.toFixed(4)), Number(y.toFixed(4))];
    if (drawPts.length === 0 || Math.hypot(pt[0] - drawPts[drawPts.length - 1][0], pt[1] - drawPts[drawPts.length - 1][1]) > 0.005) {
      drawPts.push(pt);
    }
    _prefillInputsDraw(pt);
    atualizarDrawRes();
    desenhar();
  };
  window.rcpDrawDesfazer = function() {
    drawPts.pop();
    if (drawPts.length > 0) _prefillInputsDraw(drawPts[drawPts.length - 1]);
    atualizarDrawRes();
    desenhar();
  };
  window.rcpDrawLimpar = function() {
    drawPts = [];
    drawCursor = null;
    atualizarDrawRes();
    desenhar();
  };
  window.rcpConcluirPerfilLed = function() {
    if (drawPts.length < 2) {
      stTxt.textContent = '⚠️ Marque ou digite pelo menos 2 pontas (Inicial e Final) antes de concluir o perfil LED.';
      return;
    }
    const fech = Boolean(document.getElementById('rcp-draw-closed') && document.getElementById('rcp-draw-closed').checked);
    const modSel = document.getElementById('rcp-draw-modelo');
    enviarBridge({
      action: 'ADD_LED_PATH_RCP',
      modelo: modSel ? modSel.value : 'Perfil LED Embutido 24V 18W/m',
      pontos_path: drawPts.slice(),
      fechado: fech,
    });
    drawPts = [];
    drawCursor = null;
    atualizarDrawRes();
  };

  function atualizarBatchRes() {
    const el = document.getElementById('rcp-batch-res');
    const btn = document.getElementById('rcp-batch-open-btn');
    if (el) {
      if (!batchLums.length) {
        el.textContent = 'Clique nas luminárias na planta (ou escolha Circuito/Ambiente) para editar em lote...';
      } else {
        const preview = batchLums.slice(0, 8).join(', ') + (batchLums.length > 8 ? ` (+${batchLums.length - 8})` : '');
        el.innerHTML = `<b>Selecionadas (${batchLums.length}):</b> ${esc(preview)}`;
      }
    }
    if (btn) btn.textContent = `⚙️ Editar Selecionadas (${batchLums.length})`;
  }

  window.rcpBatchSelCircuito = function() {
    const sel = document.getElementById('rcp-batch-circ');
    if (!sel || !sel.value) return;
    const ch = sel.value.toUpperCase();
    (DATA.iluminacao || []).forEach(il => {
      const k = `${il.quadro_id || 'QDG'}/${il.circuito || 'IL01'}`.toUpperCase();
      if (k === ch && !batchLums.includes(il.id)) batchLums.push(il.id);
    });
    sel.value = '';
    atualizarBatchRes();
    desenhar();
  };

  window.rcpBatchSelAmbiente = function() {
    const sel = document.getElementById('rcp-batch-amb');
    if (!sel || !sel.value) return;
    const amb = sel.value;
    (DATA.iluminacao || []).forEach(il => {
      if ((il.ambiente || '') === amb && !batchLums.includes(il.id)) batchLums.push(il.id);
    });
    sel.value = '';
    atualizarBatchRes();
    desenhar();
  };

  window.rcpBatchSelTodas = function() {
    batchLums = (DATA.iluminacao || []).map(il => il.id);
    atualizarBatchRes();
    desenhar();
  };

  window.rcpBatchLimpar = function() {
    batchLums = [];
    atualizarBatchRes();
    desenhar();
  };

  window.rcpAbrirModalLote = function() {
    if (!batchLums.length) {
      stTxt.textContent = '⚠️ Selecione ao menos 1 luminária na planta (ou por Circuito/Ambiente) para abrir a edição em lote.';
      return;
    }
    abrirModalLuminariasLote(batchLums.slice());
  };

  window.rcpSetModo = function(m) {
    modo = m;
    document.getElementById('rcp-m-edit').className = 'rcp-btn' + (m === 'edit' ? ' ativo' : '');
    document.getElementById('rcp-m-link').className = 'rcp-btn' + (m === 'link' ? ' link-on' : '');
    document.getElementById('rcp-m-add').className = 'rcp-btn' + (m === 'add' ? ' add-on' : '');
    const bDr = document.getElementById('rcp-m-draw');
    if (bDr) bDr.className = 'rcp-btn' + (m === 'draw_led' ? ' draw-on' : '');
    const bBt = document.getElementById('rcp-m-batch');
    if (bBt) bBt.className = 'rcp-btn' + (m === 'batch_edit' ? ' batch-on' : '');
    const bTg = document.getElementById('rcp-m-toggle');
    if (bTg) bTg.className = 'rcp-btn' + (m === 'toggle_sw' ? ' toggle-on' : '');
    document.getElementById('rcp-link-hud').style.display = m === 'link' ? 'flex' : 'none';
    document.getElementById('rcp-add-hud').style.display = m === 'add' ? 'flex' : 'none';
    const dHud = document.getElementById('rcp-draw-hud');
    if (dHud) dHud.style.display = m === 'draw_led' ? 'flex' : 'none';
    const btHud = document.getElementById('rcp-batch-hud');
    if (btHud) btHud.style.display = m === 'batch_edit' ? 'flex' : 'none';
    const tgHud = document.getElementById('rcp-toggle-hud');
    if (tgHud) tgHud.style.display = m === 'toggle_sw' ? 'flex' : 'none';
    if (m === 'toggle_sw') {
      const lumsReais = (DATA.iluminacao || []).filter(x => x.subtipo !== 'trilho_magnetico');
      const nOn = lumsReais.filter(x => x.ligada !== false).length;
      const elTg = document.getElementById('rcp-toggle-res');
      if (elTg) elTg.textContent = `(${nOn}/${lumsReais.length} luminárias ligadas)`;
    }
    box.style.cursor = (m === 'add' || m === 'draw_led') ? 'crosshair' : 'grab';
    if (m !== 'link') { linkInts = []; linkLums = []; }
    if (m !== 'draw_led') { drawPts = []; drawCursor = null; }
    if (m !== 'batch_edit') { batchLums = []; }
    atualizarLinkRes();
    atualizarDrawRes();
    atualizarBatchRes();
    desenhar();
  };

  window.rcpSelecionarCircuitoHud = function() {
    const sel = document.getElementById('rcp-link-circ');
    if (!sel || !sel.value) return;
    const ch = sel.value.toUpperCase();
    (DATA.iluminacao || []).forEach(il => {
      const k = `${il.quadro_id || 'QDG'}/${il.circuito || 'IL01'}`.toUpperCase();
      if (k === ch && !linkLums.includes(il.id)) linkLums.push(il.id);
    });
    atualizarLinkRes();
    desenhar();
  };

  function autoSugerirTipoLinkHud() {
    const selT = document.getElementById('rcp-link-tipo');
    if (!selT) return;
    const multL = linkLums.length > 1;
    if (linkInts.length >= 3) selT.value = multL ? 'Four-Way em Série / Grupo (3+ Interruptores • Múltiplas Luminárias)' : 'Four-Way Simples (3+ Interruptores)';
    else if (linkInts.length === 2) selT.value = multL ? 'Three-Way em Série / Grupo (2 Interruptores • Múltiplas Luminárias)' : 'Three-Way Simples (2 Interruptores)';
    else if (multL && selT.value === 'Simples (1 Interruptor)') selT.value = 'Simples em Série / Grupo (Múltiplas Luminárias)';
  }

  function atualizarLinkRes() {
    const el = document.getElementById('rcp-link-res');
    if (el) {
      el.innerHTML = `<b>Interruptores (${linkInts.length}):</b> ${esc(linkInts.join(' + ') || '—')} &nbsp;|&nbsp; <b>Luminárias (${linkLums.length}):</b> ${esc(linkLums.join(' → ') || '—')}`;
    }
  }

  window.rcpOnModeloLinkChange = function() {
    const selM = document.getElementById('rcp-link-modelo');
    const inpP = document.getElementById('rcp-link-pot');
    if (!selM || !inpP) return;
    const mod = selM.value;
    const sp = mod && DATA.catalogo_specs ? DATA.catalogo_specs[mod] : null;
    if (sp && sp.potencia_w) {
      inpP.placeholder = `${Number(sp.potencia_w).toFixed(1)}W (padrão)`;
    } else {
      inpP.placeholder = 'Pot. W (manter)';
    }
  };

  window.rcpLimparSelecaoLink = function() {
    linkInts = []; linkLums = [];
    ['rcp-link-circ', 'rcp-link-quadro', 'rcp-link-circ-cod', 'rcp-link-modelo', 'rcp-link-pot', 'rcp-link-cor', 'rcp-link-z', 'rcp-link-tecla'].forEach(id => {
      const el = document.getElementById(id);
      if (el) el.value = '';
    });
    const inpP = document.getElementById('rcp-link-pot');
    if (inpP) inpP.placeholder = 'Pot. W (manter)';
    atualizarLinkRes();
    desenhar();
  };

  window.rcpSalvarLigacaoRapida = function() {
    const selC = document.getElementById('rcp-link-circ');
    const circVal = selC && selC.value ? [selC.value] : [];
    if (!linkLums.length && !circVal.length) {
      stTxt.textContent = '⚠️ Selecione ao menos 1 luminária ou um circuito inteiro antes de gravar a ligação.';
      return;
    }
    const selQ = document.getElementById('rcp-link-quadro');
    const inpCC = document.getElementById('rcp-link-circ-cod');
    const selM = document.getElementById('rcp-link-modelo');
    const inpP = document.getElementById('rcp-link-pot');
    const selCor = document.getElementById('rcp-link-cor');
    const inpZ = document.getElementById('rcp-link-z');
    const potRaw = inpP && inpP.value !== '' ? parseFloat(inpP.value) : null;
    const potEnviar = (potRaw !== null && Number.isFinite(potRaw) && potRaw > 0) ? potRaw : null;
    const zRaw = inpZ && inpZ.value !== '' ? parseFloat(inpZ.value) : null;
    const zEnviar = (zRaw !== null && Number.isFinite(zRaw) && zRaw > 0) ? zRaw : null;
    enviarBridge({
      action: 'LINK_RCP_GROUP',
      tipo_ligacao: document.getElementById('rcp-link-tipo').value,
      tecla_comando: document.getElementById('rcp-link-tecla').value,
      quadro_id: selQ ? selQ.value : '',
      circuito: inpCC ? inpCC.value.trim().toUpperCase() : '',
      modelo_luminaria: selM ? selM.value : '',
      potencia_w: potEnviar,
      temp_cor: selCor ? selCor.value : '',
      altura_z: zEnviar,
      interruptores_ids: linkInts.slice(),
      luminarias_ids: linkLums.slice(),
      circuitos: circVal,
    });
    linkInts = []; linkLums = []; atualizarLinkRes();
  };

  window.rcpZoom = function(f) {
    const cx = vb.x + vb.w * 0.5, cy = vb.y + vb.h * 0.5;
    vb.w /= f; vb.h /= f;
    vb.x = cx - vb.w * 0.5; vb.y = cy - vb.h * 0.5;
    desenhar();
  };
  window.rcpResetView = function() { vb = Object.assign({}, baseVB); desenhar(); };
  window.rcpSetTodasLuzes = function(stOn) { enviarBridge({ action: 'SET_ALL_LIGHTS_RCP', ligada: Boolean(stOn) }); };

  function corTecla(tecla) {
    if (!tecla) return '#f472b6';
    const c = String(tecla).toLowerCase().charCodeAt(0);
    return DATA.cores_teclas[Math.abs(c - 97) % DATA.cores_teclas.length];
  }

  function curvaQuad(x1, y1, x2, y2) {
    const mx = 0.5 * (x1 + x2), my = 0.5 * (y1 + y2);
    const dx = x2 - x1, dy = y2 - y1;
    const L = Math.hypot(dx, dy) || 1;
    const off = Math.min(0.45, L * 0.16);
    const qx = mx - (dy / L) * off, qy = my + (dx / L) * off;
    return `M ${sx(x1).toFixed(3)} ${sy(y1).toFixed(3)} Q ${sx(qx).toFixed(3)} ${sy(qy).toFixed(3)} ${sx(x2).toFixed(3)} ${sy(y2).toFixed(3)}`;
  }

  function desenhar() {
    const u = pxUnit();
    const p = [];

    // 1. Base cinza discreta: Paredes, Esquadrias, Móveis & Humanização
    for (const w of (DATA.paredes || [])) {
      p.push(`<line x1="${sx(w.x1)}" y1="${sy(w.y1)}" x2="${sx(w.x2)}" y2="${sy(w.y2)}" stroke="${corBasePar}" stroke-width="${(1.3 * u).toFixed(4)}" />`);
    }
    for (const e of (DATA.esquadrias || [])) {
      p.push(`<line x1="${sx(e.x1)}" y1="${sy(e.y1)}" x2="${sx(e.x2)}" y2="${sy(e.y2)}" stroke="${corBasePar}" stroke-width="${(2.0 * u).toFixed(4)}" stroke-dasharray="${(3*u).toFixed(4)} ${(2*u).toFixed(4)}" />`);
    }
    if (DATA.mostrar_mob) {
      for (const m of (DATA.mobiliario || [])) {
        p.push(`<polygon points="${m.pts.map(pt => sx(pt[0]).toFixed(3)+','+sy(pt[1]).toFixed(3)).join(' ')}" fill="none" stroke="${corBaseMob}" stroke-width="${(0.9 * u).toFixed(4)}" />`);
      }
    }

    // 2. Representação Unificada RCP: TODOS os Tetos, Lajes, Forros e Variações de Altura em LINHA CHEIA;
    //    Gessos ocultos / berços / vigas ACIMA do forro exclusivamente em LINHA TRACEJADA FINA
    if (DATA.mostrar_gesso) {
      const corBaixo = DATA.tema_escuro ? '#38bdf8' : '#1e3a8a';
      const corMedio = DATA.tema_escuro ? '#0ea5e9' : '#0369a1';
      const corAlto  = DATA.tema_escuro ? '#7dd3fc' : '#475569';
      const corProj  = DATA.tema_escuro ? '#f87171' : '#dc2626';

      const estTier = {
        alto:  { stroke: corAlto,  lw: 1.25, op: 0.84, fillForro: DATA.tema_escuro ? 'rgba(125,211,252,0.035)' : 'rgba(71,85,105,0.04)',  fillLaje: DATA.tema_escuro ? 'rgba(125,211,252,0.02)' : 'rgba(71,85,105,0.02)' },
        medio: { stroke: corMedio, lw: 1.95, op: 0.94, fillForro: DATA.tema_escuro ? 'rgba(14,165,233,0.060)'  : 'rgba(3,105,161,0.055)', fillLaje: DATA.tema_escuro ? 'rgba(14,165,233,0.03)' : 'rgba(3,105,161,0.025)' },
        baixo: { stroke: corBaixo, lw: 2.75, op: 0.99, fillForro: DATA.tema_escuro ? 'rgba(56,189,248,0.095)'  : 'rgba(30,58,138,0.075)', fillLaje: DATA.tema_escuro ? 'rgba(56,189,248,0.04)' : 'rgba(30,58,138,0.03)' },
      };

      const cam = DATA.camadas_tetos_rcp || null;
      if (cam) {
        // 2A. Contorno de Laje Superior (linha cheia fina)
        for (const ringL of (cam.lajes_contorno || [])) {
          if (!Array.isArray(ringL) || ringL.length < 3) continue;
          const ptsL = ringL.map(pt => `${sx(pt[0]).toFixed(3)},${sy(pt[1]).toFixed(3)}`).join(' ');
          p.push(`<polygon points="${ptsL}" fill="none" stroke="${corAlto}" stroke-width="${(1.15 * u).toFixed(4)}" stroke-linejoin="round" opacity="0.78" style="pointer-events:none;" />`);
        }

        // 2B. Todos os tetos / forros / lajes (unidos fisicamente quando mesma altura/tipo — SEMPRE LINHA CHEIA!)
        for (const tp of (cam.tetos_poligonos || [])) {
          const ptsT = Array.isArray(tp.poligono) ? tp.poligono : [];
          const furosT = Array.isArray(tp.furos) ? tp.furos : [];
          const stT = estTier[tp.tier] || estTier.medio;
          if (ptsT.length >= 3) {
            const fillT = tp.tipo_teto === 'forro' ? stT.fillForro : stT.fillLaje;
            if (furosT.length > 0) {
              const anelToD = ring => 'M ' + ring.map(pt => `${sx(pt[0]).toFixed(3)} ${sy(pt[1]).toFixed(3)}`).join(' L ') + ' Z';
              const dFull = [anelToD(ptsT)].concat(furosT.filter(r => Array.isArray(r) && r.length >= 3).map(anelToD)).join(' ');
              p.push(`<path d="${dFull}" fill="${fillT}" fill-rule="evenodd" stroke="${stT.stroke}" stroke-opacity="${stT.op}" stroke-width="${(stT.lw * u).toFixed(4)}" stroke-linejoin="round" style="pointer-events:none;" />`);
            } else {
              const ptsStr = ptsT.map(pt => `${sx(pt[0]).toFixed(3)},${sy(pt[1]).toFixed(3)}`).join(' ');
              p.push(`<polygon points="${ptsStr}" fill="${fillT}" stroke="${stT.stroke}" stroke-opacity="${stT.op}" stroke-width="${(stT.lw * u).toFixed(4)}" stroke-linejoin="round" style="pointer-events:none;" />`);
            }
          }
        }

        // 2C. Preenchimento suave de painéis rebaixados de gesso_complexo
        for (const ringB of (cam.poligonos_baixo || [])) {
          if (!Array.isArray(ringB) || ringB.length < 3) continue;
          const ptsB = ringB.map(pt => `${sx(pt[0]).toFixed(3)},${sy(pt[1]).toFixed(3)}`).join(' ');
          p.push(`<polygon points="${ptsB}" fill="rgba(56,189,248,0.08)" stroke="none" style="pointer-events:none;" />`);
        }

        // 2D. Arestas de peças de gesso e vigas em ordem estrita de profundidade (Alto -> Médio -> Ocultas Tracejadas -> Baixo Forte)
        for (const seg of (cam.linhas_alto || [])) {
          p.push(`<line x1="${sx(seg[0][0]).toFixed(3)}" y1="${sy(seg[0][1]).toFixed(3)}" x2="${sx(seg[1][0]).toFixed(3)}" y2="${sy(seg[1][1]).toFixed(3)}" stroke="${corAlto}" stroke-width="${(1.15 * u).toFixed(4)}" opacity="0.82" style="pointer-events:none;" />`);
        }
        for (const seg of (cam.linhas_medio || [])) {
          p.push(`<line x1="${sx(seg[0][0]).toFixed(3)}" y1="${sy(seg[0][1]).toFixed(3)}" x2="${sx(seg[1][0]).toFixed(3)}" y2="${sy(seg[1][1]).toFixed(3)}" stroke="${corMedio}" stroke-width="${(1.95 * u).toFixed(4)}" stroke-linecap="round" style="pointer-events:none;" />`);
        }
        for (const seg of (cam.linhas_ocultas || [])) {
          p.push(`<line x1="${sx(seg[0][0]).toFixed(3)}" y1="${sy(seg[0][1]).toFixed(3)}" x2="${sx(seg[1][0]).toFixed(3)}" y2="${sy(seg[1][1]).toFixed(3)}" stroke="${corProj}" stroke-width="${(0.95 * u).toFixed(4)}" stroke-dasharray="${(3.8*u).toFixed(4)} ${(2.2*u).toFixed(4)}" opacity="0.92" style="pointer-events:none;" />`);
        }
        for (const seg of (cam.linhas_baixo || [])) {
          p.push(`<line x1="${sx(seg[0][0]).toFixed(3)}" y1="${sy(seg[0][1]).toFixed(3)}" x2="${sx(seg[1][0]).toFixed(3)}" y2="${sy(seg[1][1]).toFixed(3)}" stroke="${corBaixo}" stroke-width="${(2.90 * u).toFixed(4)}" stroke-linecap="round" style="pointer-events:none;" />`);
        }

        // 2E. Rótulos individuais de cada ambiente + cota real de teto/forro/laje (preservados mesmo em tetos unidos!)
        const rotsAmb = Array.isArray(cam.rotulos_ambientes) && cam.rotulos_ambientes.length > 0 ? cam.rotulos_ambientes : (cam.tetos_poligonos || []);
        for (const ra of rotsAmb) {
          const stT = estTier[ra.tier] || estTier.medio;
          p.push(`<text x="${sx(ra.cx)}" y="${sy(ra.cy)}" fill="${corTxtAmb}" font-size="${(10.0 * u).toFixed(4)}" text-anchor="middle" font-weight="600" style="pointer-events:none;">${esc(ra.nome)}</text>`);
          p.push(`<text x="${sx(ra.cx)}" y="${sy(ra.cy) + 12 * u}" fill="${stT.stroke}" font-size="${(8.2 * u).toFixed(4)}" text-anchor="middle" font-weight="600" style="pointer-events:none;">${esc(ra.rotulo_z)}</text>`);
        }
      } else {
        // Fallback seguro caso a cena seja legada (também em linha cheia contínua!)
        for (const a of (DATA.ambientes || [])) {
          if (a.pts && a.pts.length >= 3) {
            p.push(`<polygon points="${a.pts.map(pt => sx(pt[0]).toFixed(3)+','+sy(pt[1]).toFixed(3)).join(' ')}" fill="${corGessoFill}" stroke="${corMedio}" stroke-width="${(1.85 * u).toFixed(4)}" stroke-linejoin="round" style="pointer-events:none;" />`);
          }
          const fTxt = a.tem_gesso ? `Forro +${Number(a.altura_gesso).toFixed(2)}m` : 'Laje / Teto';
          p.push(`<text x="${sx(a.cx)}" y="${sy(a.cy)}" fill="${corTxtAmb}" font-size="${(10.0 * u).toFixed(4)}" text-anchor="middle" font-weight="600" style="pointer-events:none;">${esc(a.nome)}</text>`);
          p.push(`<text x="${sx(a.cx)}" y="${sy(a.cy) + 12 * u}" fill="${corMedio}" font-size="${(8.2 * u).toFixed(4)}" text-anchor="middle" style="pointer-events:none;">${esc(fTxt)}</text>`);
        }
      }
    }

    // 3. Traçados de Comando (Interruptores <-> Luminárias: Simples / Em Série / Three-Way / Four-Way)
    const intMap = {};
    (DATA.interruptores || []).forEach(it => { intMap[it.id] = it; });
    const ilMap = {};
    (DATA.iluminacao || []).forEach(il => { ilMap[il.id] = il; });

    if (DATA.mostrar_comandos) {
      for (const il of (DATA.iluminacao || [])) {
        const trPai = (il.subtipo !== 'trilho_magnetico' && il.trilho_id) ? ilMap[il.trilho_id] : null;
        if (trPai && Array.isArray(trPai.interruptores_ids) && trPai.interruptores_ids.length > 0) continue;
        const corC = corTecla(il.tecla_comando);
        const tl = String(il.tipo_ligacao || '');
        const tag = tl.includes('Three-Way') ? '3W' : (tl.includes('Four-Way') ? '4W' : (tl.includes('Série') ? 'SÉRIE' : ''));
        if (il.serie_anterior_id && ilMap[il.serie_anterior_id]) {
          const ant = ilMap[il.serie_anterior_id];
          p.push(`<path d="${curvaQuad(ant.cx, ant.cy, il.cx, il.cy)}" fill="none" stroke="${corC}" stroke-width="${(1.8 * u).toFixed(4)}" stroke-dasharray="${(5*u).toFixed(4)} ${(3*u).toFixed(4)}" opacity="0.88" style="pointer-events:none;" />`);
        } else {
          for (const iid of (il.interruptores_ids || [])) {
            const it = intMap[iid];
            if (!it) continue;
            p.push(`<path d="${curvaQuad(it.x, it.y, il.cx, il.cy)}" fill="none" stroke="${corC}" stroke-width="${(1.8 * u).toFixed(4)}" stroke-dasharray="${(6*u).toFixed(4)} ${(3*u).toFixed(4)}" opacity="0.85" style="pointer-events:none;" />`);
            if (tag) {
              const mx = 0.5 * (it.x + il.cx), my = 0.5 * (it.y + il.cy);
              p.push(`<text x="${sx(mx)}" y="${sy(my)}" fill="${corC}" font-size="${(8.5 * u).toFixed(4)}" font-weight="bold" text-anchor="middle" style="pointer-events:none;">${esc(tag)}</text>`);
            }
          }
        }
      }
    }

    // 4. Trilhos Magnéticos (primeiro, por baixo das luminárias) + Pontos de Iluminação (antes dos interruptores!)
    const ilumsOrdenadas = (DATA.iluminacao || []).slice().sort((a, b) => {
      const ta = (a.subtipo === 'trilho_magnetico') ? 0 : 1;
      const tb = (b.subtipo === 'trilho_magnetico') ? 0 : 1;
      return ta - tb;
    });
    for (const il of ilumsOrdenadas) {
      const selLink = linkLums.includes(il.id);
      const selBatch = batchLums.includes(il.id);
      const sel = selLink || selBatch;
      const x = sx(il.cx), y = sy(il.cy);
      const rot = -Number(il.rotacao_graus || 0);
      const sub = il.subtipo || 'spot';
      const estaLigada = (il.ligada !== false);
      const corB = selBatch ? '#22d3ee' : (selLink ? '#22c55e' : (estaLigada ? corLum : '#64748b'));
      p.push(`<g data-ilu="${esc(il.id)}" transform="translate(${x.toFixed(3)},${y.toFixed(3)})" style="cursor:pointer;">`);

      if (sub === 'ventilador_teto') {
        const rB = 12 * u;
        for (const aDeg of [0, 120, 240]) {
          p.push(`<rect x="${(-2.8*u).toFixed(3)}" y="${(-24*u).toFixed(3)}" width="${(5.6*u).toFixed(3)}" height="${(20*u).toFixed(3)}" rx="${(2*u).toFixed(3)}" fill="rgba(56,189,248,0.35)" stroke="#38bdf8" stroke-width="${(1.4*u).toFixed(4)}" transform="rotate(${rot + aDeg})" />`);
        }
        p.push(`<circle cx="0" cy="0" r="${rB*0.65}" fill="rgba(250,204,21,0.35)" stroke="${corB}" stroke-width="${(2.0*u).toFixed(4)}" />`);
      } else if (sub === 'exaustor_banheiro') {
        const sE = (sel ? 10.5 : 8.5) * u;
        const corEx = sel ? corB : '#22d3ee';
        p.push(`<rect x="${(-sE).toFixed(3)}" y="${(-sE).toFixed(3)}" width="${(2*sE).toFixed(3)}" height="${(2*sE).toFixed(3)}" rx="${(1.6*u).toFixed(3)}" fill="rgba(34,211,238,0.22)" stroke="${corEx}" stroke-width="${(2.0*u).toFixed(4)}" />`);
        p.push(`<circle cx="0" cy="0" r="${(sE*0.68).toFixed(3)}" fill="rgba(14,116,144,0.35)" stroke="${corEx}" stroke-width="${(1.3*u).toFixed(4)}" />`);
        for (const aDeg of [35, 125, 215, 305]) {
          p.push(`<line x1="0" y1="0" x2="${(sE*0.64).toFixed(3)}" y2="0" stroke="${corEx}" stroke-width="${(1.4*u).toFixed(4)}" transform="rotate(${rot + aDeg})" />`);
        }
        p.push(`<text x="0" y="${(-sE - 3*u).toFixed(3)}" fill="${corEx}" font-size="${(6.8*u).toFixed(4)}" font-weight="bold" text-anchor="middle">EX</text>`);
      } else if (sub === 'refletor_quintal') {
        p.push(`<g transform="rotate(${rot})">`);
        p.push(`<polygon points="0,0 ${(24*u).toFixed(3)},${(-11*u).toFixed(3)} ${(24*u).toFixed(3)},${(11*u).toFixed(3)}" fill="rgba(250,204,21,0.22)" stroke="${corB}" stroke-width="${(1.1*u).toFixed(4)}" stroke-dasharray="${(3*u).toFixed(4)} ${(2*u).toFixed(4)}" />`);
        p.push(`<rect x="${(-6*u).toFixed(3)}" y="${(-4.5*u).toFixed(3)}" width="${(12*u).toFixed(3)}" height="${(9*u).toFixed(3)}" fill="#f59e0b" stroke="${corB}" stroke-width="${(1.8*u).toFixed(4)}" />`);
        p.push(`</g>`);
      } else if (sub === 'trilho_magnetico') {
        const ptsP = Array.isArray(il.pontos_path) ? il.pontos_path : [];
        const ehSobr = String(il.montagem_trilho || il.modelo || '').toUpperCase().includes('SOBREPOR');
        const corCanal = sel ? corB : (temaEscuro ? (ehSobr ? '#1e293b' : '#334155') : '#334155');
        const corBorda = sel ? corB : (temaEscuro ? (ehSobr ? '#e2e8f0' : '#94a3b8') : '#0f172a');
        const corCond  = estaLigada ? (temaEscuro ? '#38bdf8' : '#0284c7') : '#475569';
        if (ptsP.length >= 2) {
          const ptsLoc = ptsP.map(pt => `${(sx(pt[0]) - x).toFixed(3)},${(sy(pt[1]) - y).toFixed(3)}`).join(' ');
          const tagSvg = il.fechado && ptsP.length >= 3 ? 'polygon' : 'polyline';
          // Canaleta metálica eletrificada (SEM emissão de luz amarela!)
          p.push(`<${tagSvg} points="${ptsLoc}" fill="none" stroke="${corBorda}" stroke-width="${((ehSobr ? 7.6 : 6.4)*u).toFixed(4)}" stroke-linecap="butt" stroke-linejoin="miter" />`);
          p.push(`<${tagSvg} points="${ptsLoc}" fill="none" stroke="${corCanal}" stroke-width="${((ehSobr ? 4.8 : 4.0)*u).toFixed(4)}" stroke-linecap="butt" stroke-linejoin="miter" />`);
          p.push(`<${tagSvg} points="${ptsLoc}" fill="none" stroke="${corCond}" stroke-width="${(1.1*u).toFixed(4)}" stroke-dasharray="${(4.0*u).toFixed(4)} ${(3.0*u).toFixed(4)}" stroke-linecap="butt" />`);
          ptsP.forEach((pt, idxPt) => {
            const lx = sx(pt[0]) - x, ly = sy(pt[1]) - y;
            p.push(`<rect x="${(lx - 2.3*u).toFixed(3)}" y="${(ly - 2.3*u).toFixed(3)}" width="${(4.6*u).toFixed(3)}" height="${(4.6*u).toFixed(3)}" fill="${corBorda}" stroke="#0f172a" stroke-width="${(0.8*u).toFixed(4)}" />`);
          });
        } else {
          const hl = Math.max(0.25, Number(il.comprimento_m || 1.5) * 0.5);
          p.push(`<line x1="${(-hl).toFixed(3)}" y1="0" x2="${hl.toFixed(3)}" y2="0" stroke="${corBorda}" stroke-width="${(6.6*u).toFixed(4)}" transform="rotate(${rot})" />`);
          p.push(`<line x1="${(-hl).toFixed(3)}" y1="0" x2="${hl.toFixed(3)}" y2="0" stroke="${corCanal}" stroke-width="${(4.0*u).toFixed(4)}" transform="rotate(${rot})" />`);
        }
      } else if (sub === 'linear') {
        const ptsP = Array.isArray(il.pontos_path) ? il.pontos_path : [];
        if (ptsP.length >= 2) {
          const ptsLoc = ptsP.map(pt => `${(sx(pt[0]) - x).toFixed(3)},${(sy(pt[1]) - y).toFixed(3)}`).join(' ');
          const tagSvg = il.fechado && ptsP.length >= 3 ? 'polygon' : 'polyline';
          p.push(`<${tagSvg} points="${ptsLoc}" fill="none" stroke="rgba(250,204,21,0.28)" stroke-width="${(8.5*u).toFixed(4)}" stroke-linecap="round" stroke-linejoin="round" />`);
          p.push(`<${tagSvg} points="${ptsLoc}" fill="none" stroke="${corB}" stroke-width="${(3.8*u).toFixed(4)}" stroke-linecap="round" stroke-linejoin="round" />`);
          // Marcadores discretos das pontas (Inicial = verde, Final = ciano) para facilitar ajuste exato de X/Y
          ptsP.forEach((pt, idxPt) => {
            const lx = sx(pt[0]) - x, ly = sy(pt[1]) - y;
            const cDot = idxPt === 0 ? '#4ade80' : (idxPt === ptsP.length - 1 ? '#38bdf8' : '#fde047');
            p.push(`<circle cx="${lx.toFixed(3)}" cy="${ly.toFixed(3)}" r="${(3.0*u).toFixed(4)}" fill="${cDot}" stroke="#0f172a" stroke-width="${(0.9*u).toFixed(4)}" />`);
          });
        } else {
          const hl = Math.max(0.25, Number(il.comprimento_m || 1.5) * 0.5);
          p.push(`<line x1="${(-hl).toFixed(3)}" y1="0" x2="${hl.toFixed(3)}" y2="0" stroke="${corB}" stroke-width="${(4.0*u).toFixed(4)}" stroke-linecap="round" transform="rotate(${rot})" />`);
        }
      } else if (sub === 'plafon') {
        const s = 9 * u;
        p.push(`<rect x="${(-s).toFixed(3)}" y="${(-s).toFixed(3)}" width="${(2*s).toFixed(3)}" height="${(2*s).toFixed(3)}" fill="${estaLigada ? 'rgba(250,204,21,0.25)' : 'rgba(100,116,139,0.16)'}" stroke="${corB}" stroke-width="${(2.0*u).toFixed(4)}" />`);
        p.push(`<circle cx="0" cy="0" r="${(3.2*u).toFixed(3)}" fill="${corB}" />`);
      } else {
        const rS = (sel ? 9.5 : 7.0) * u;
        p.push(`<circle cx="0" cy="0" r="${rS}" fill="${estaLigada ? 'rgba(250,204,21,0.28)' : 'rgba(100,116,139,0.16)'}" stroke="${corB}" stroke-width="${(2.0*u).toFixed(4)}" />`);
        p.push(`<line x1="${(-rS).toFixed(3)}" y1="0" x2="${rS.toFixed(3)}" y2="0" stroke="${corB}" stroke-width="${(1.2*u).toFixed(4)}" />`);
        p.push(`<line x1="0" y1="${(-rS).toFixed(3)}" x2="0" y2="${rS.toFixed(3)}" stroke="${corB}" stroke-width="${(1.2*u).toFixed(4)}" />`);
      }

      const teclaTxt = il.tecla_comando ? ` [${il.tecla_comando}]` : '';
      const offTag = estaLigada ? '' : ' (OFF)';
      const ehTrLbl = (sub === 'trilho_magnetico');
      const trTag = ehTrLbl
        ? ` [TRILHO ${String(il.montagem_trilho || il.modelo || '').toUpperCase().includes('SOBREPOR') ? 'SOBR.' : 'EMB.'}${il.tecla_comando ? ' ' + il.tecla_comando : ''}${offTag}]`
        : (teclaTxt + offTag);
      const corLbl = !estaLigada ? '#64748b' : (ehTrLbl ? (temaEscuro ? '#cbd5e1' : '#334155') : corTxtDest);
      p.push(`<text x="${(10*u).toFixed(3)}" y="${(3.5*u).toFixed(3)}" fill="${corLbl}" font-size="${((ehTrLbl ? 8.0 : 8.8)*u).toFixed(4)}" font-weight="bold">${esc(il.id + trTag)}</text>`);
      p.push(`</g>`);
    }

    // 5. Todos os Interruptores da Planta (NO TOPO p/ clique 100% preciso e área de toque confortável!)
    for (const it of (DATA.interruptores || [])) {
      const sel = linkInts.includes(it.id);
      const r = (sel ? 10.0 : 7.4) * u;
      p.push(`<g data-int="${esc(it.id)}" style="cursor:pointer;">`);
      // Halo invisível maior p/ facilitar clique
      p.push(`<circle cx="${sx(it.x)}" cy="${sy(it.y)}" r="${(13*u).toFixed(4)}" fill="rgba(239,68,68,0.01)" />`);
      const lumsDoInt = (DATA.iluminacao || []).filter(x => (x.interruptores_ids || []).includes(it.id));
      const intDesligado = lumsDoInt.length > 0 && lumsDoInt.every(x => x.ligada === false);
      const corFillInt = sel ? '#fde047' : (intDesligado ? '#334155' : '#991b1b');
      const corStrokeInt = sel ? '#ffffff' : (intDesligado ? '#94a3b8' : corInt);
      p.push(`<circle cx="${sx(it.x)}" cy="${sy(it.y)}" r="${r}" fill="${corFillInt}" stroke="${corStrokeInt}" stroke-width="${(2.2 * u).toFixed(4)}" />`);
      p.push(`<line x1="${sx(it.x) - r*0.45}" y1="${sy(it.y) - r*0.45}" x2="${sx(it.x) + r*1.25}" y2="${sy(it.y) - r*1.25}" stroke="${sel ? '#fde047' : corInt}" stroke-width="${(2.0 * u).toFixed(4)}" />`);
      p.push(`<text x="${sx(it.x) + 10.5*u}" y="${sy(it.y) - 4*u}" fill="${sel ? '#fde047' : '#f87171'}" font-size="${(9.0 * u).toFixed(4)}" font-weight="bold">${esc(it.id)} (${it.n_teclas}T)</text>`);
      p.push(`</g>`);
    }

    // 6. Preview ao vivo do modo "Desenhar Perfil LED" (traçado + segmento elástico + coordenadas das pontas)
    if (modo === 'draw_led') {
      const fechD = Boolean(document.getElementById('rcp-draw-closed') && document.getElementById('rcp-draw-closed').checked);
      if (drawPts.length >= 2) {
        const ptsS = drawPts.map(pt => `${sx(pt[0]).toFixed(3)},${sy(pt[1]).toFixed(3)}`).join(' ');
        const tagD = (fechD && drawPts.length >= 3) ? 'polygon' : 'polyline';
        p.push(`<${tagD} points="${ptsS}" fill="none" stroke="#c084fc" stroke-width="${(4.4 * u).toFixed(4)}" stroke-linecap="round" stroke-linejoin="round" style="pointer-events:none;" />`);
      }
      if (drawPts.length >= 1 && drawCursor) {
        const last = drawPts[drawPts.length - 1];
        const lSeg = Math.hypot(drawCursor[0] - last[0], drawCursor[1] - last[1]);
        p.push(`<line x1="${sx(last[0]).toFixed(3)}" y1="${sy(last[1]).toFixed(3)}" x2="${sx(drawCursor[0]).toFixed(3)}" y2="${sy(drawCursor[1]).toFixed(3)}" stroke="#fde047" stroke-width="${(2.6 * u).toFixed(4)}" stroke-dasharray="${(5*u).toFixed(4)} ${(3*u).toFixed(4)}" style="pointer-events:none;" />`);
        if (lSeg > 0.04) {
          const mx = 0.5 * (last[0] + drawCursor[0]), my = 0.5 * (last[1] + drawCursor[1]);
          p.push(`<text x="${sx(mx).toFixed(3)}" y="${(sy(my) - 6*u).toFixed(3)}" fill="#fde047" font-size="${(9.5 * u).toFixed(4)}" font-weight="bold" text-anchor="middle" style="pointer-events:none;">${lSeg.toFixed(3)} m</text>`);
        }
      }
      drawPts.forEach((pt, idxD) => {
        const cPt = idxD === 0 ? '#4ade80' : '#38bdf8';
        p.push(`<circle cx="${sx(pt[0]).toFixed(3)}" cy="${sy(pt[1]).toFixed(3)}" r="${(5.2 * u).toFixed(4)}" fill="${cPt}" stroke="#ffffff" stroke-width="${(1.5 * u).toFixed(4)}" style="pointer-events:none;" />`);
        p.push(`<text x="${(sx(pt[0]) + 8*u).toFixed(3)}" y="${(sy(pt[1]) - 5*u).toFixed(3)}" fill="#f8fafc" font-size="${(8.5 * u).toFixed(4)}" font-weight="bold" style="pointer-events:none;">P${idxD + 1} (${pt[0].toFixed(2)}, ${pt[1].toFixed(2)})</text>`);
      });
    }

    svg.innerHTML = p.join('');
    aplicarVB();
  }

  function garantirModalRcp() {
    let m = pDoc.getElementById('gv-modal-rcp-2d');
    if (!m) {
      m = pDoc.createElement('div');
      m.id = 'gv-modal-rcp-2d';
      m.style.cssText = 'display:none;position:fixed;top:50%;left:50%;transform:translate(-50%,-50%);width:510px;max-width:95vw;max-height:92vh;overflow-y:auto;background:#0f172a;color:#f8fafc;border:2px solid #facc15;border-radius:12px;padding:16px 18px;z-index:999999;box-shadow:0 24px 60px rgba(0,0,0,0.82);font-family:sans-serif;font-size:12.5px;';
      pDoc.body.appendChild(m);
    }
    return m;
  }

  pWin.__rcpFecharModal = function() {
    const m = pDoc.getElementById('gv-modal-rcp-2d');
    if (m) m.style.display = 'none';
  };

  pWin.__rcpSyncModeloModal = function() {
    const sel = pDoc.getElementById('rcp-m-mod');
    const modVal = sel ? sel.value : '';
    const sp = DATA.catalogo_specs && modVal ? DATA.catalogo_specs[modVal] : null;
    if (sp) {
      const iP = pDoc.getElementById('rcp-m-pot');
      const iF = pDoc.getElementById('rcp-m-flx');
      const sC = pDoc.getElementById('rcp-m-cor');
      const sT = pDoc.getElementById('rcp-m-ten');
      if (iP) iP.value = Number(sp.potencia_w).toFixed(1);
      if (iF) iF.value = Number(sp.fluxo_lm).toFixed(0);
      if (sC && sp.temp_cor) sC.value = sp.temp_cor;
      if (sT && sp.tensao) sT.value = sp.tensao;
    }
    const modU = String(modVal || '').toUpperCase();
    const ehPropTrilho = modU.includes('TRILHO') && modU.includes('SEM EMISS');
    const ehLumTrilho = !ehPropTrilho && (modU.includes('P/ TRILHO') || modU.includes('TRILHO'));
    const trBox = pDoc.getElementById('rcp-m-trilho-box');
    if (trBox) {
      trBox.style.display = ehPropTrilho ? 'none' : 'block';
      trBox.style.borderColor = ehLumTrilho ? '#38bdf8' : '#64748b';
      trBox.style.background = ehLumTrilho ? '#0c2340' : '#0f172a';
    }
    const trTip = pDoc.getElementById('rcp-m-trilho-tip');
    if (trTip) {
      trTip.textContent = ehLumTrilho
        ? '🧲 Luminária para Trilho 48V — ligue a um Trilho Magnético abaixo para herdar automaticamente circuito e interruptores:'
        : '🧲 Ligar ao Trilho Magnético Eletrificado (herda circuito e interruptores do trilho):';
    }
  };

  pWin.__rcpSyncTrilhoModal = function() {
    const selTr = pDoc.getElementById('rcp-m-trilho');
    const infoEl = pDoc.getElementById('rcp-m-trilho-info');
    if (!selTr) return;
    const trId = selTr.value;
    if (!trId) {
      if (infoEl) infoEl.textContent = 'Luminária livre no teto — usa o próprio circuito e interruptores.';
      return;
    }
    const tr = (DATA.trilhos_magneticos || []).find(t => t.id === trId);
    if (!tr) return;
    const qEl = pDoc.getElementById('rcp-m-qdr');
    const cEl = pDoc.getElementById('rcp-m-circ');
    const tkEl = pDoc.getElementById('rcp-m-tecla');
    const tlEl = pDoc.getElementById('rcp-m-tlig');
    if (qEl && tr.quadro_id) qEl.value = tr.quadro_id;
    if (cEl && tr.circuito) cEl.value = tr.circuito;
    if (tkEl) tkEl.value = tr.tecla_comando || '';
    if (tlEl && tr.tipo_ligacao) tlEl.value = tr.tipo_ligacao;
    const intsTr = Array.isArray(tr.interruptores_ids) ? tr.interruptores_ids : [];
    Array.from(pDoc.querySelectorAll('input[name="rcp-int-chk"]')).forEach(chk => {
      chk.checked = intsTr.includes(chk.value);
    });
    if (infoEl) {
      const intS = intsTr.length ? intsTr.join(', ') : 'nenhum interruptor ainda';
      infoEl.innerHTML = `⚡ Atrelada automaticamente ao circuito <b>${esc(tr.quadro_id)}/${esc(tr.circuito)}</b> • Interruptores: <b>${esc(intS)}</b> (${tr.ligada !== false ? '💡 Ligado' : '🌑 Desligado'})`;
    }
  };

  pWin.__rcpAcionarTrilhoModal = function(trId) {
    enviarBridge({ action: 'TOGGLE_SWITCH_RCP', trilho_id: trId });
    pWin.__rcpFecharModal();
  };

  pWin.__rcpConverterParaTrilho = function(iid, montagem) {
    enviarBridge({ action: 'CONVERT_TO_RAIL_RCP', id: iid, montagem: montagem });
    pWin.__rcpFecharModal();
  };

  pWin.__rcpInserirLumsNoTrilho = function(trId) {
    const selM = pDoc.getElementById('rcp-tr-mod');
    const inpQ = pDoc.getElementById('rcp-tr-qtd');
    const inpMg = pDoc.getElementById('rcp-tr-marg');
    enviarBridge({
      action: 'ADD_LUMS_ON_RAIL_RCP',
      trilho_id: trId,
      modelo: selM ? selM.value : 'Spot Magnético p/ Trilho 48V 7W',
      qtd: parseInt(inpQ ? inpQ.value : '3', 10) || 3,
      margem_m: parseFloat(inpMg ? inpMg.value : '0.25') || 0.25,
    });
    pWin.__rcpFecharModal();
  };

  pWin.__rcpSalvarIluModal = function(iid) {
    const chks = Array.from(pDoc.querySelectorAll('input[name="rcp-int-chk"]:checked')).map(c => c.value);
    const selMod = pDoc.getElementById('rcp-m-mod');
    const sp = DATA.catalogo_specs && selMod ? DATA.catalogo_specs[selMod.value] : null;
    const chkAllCirc = pDoc.getElementById('rcp-m-all-circ');
    enviarBridge({
      action: 'EDIT_ILU_RCP',
      id: iid,
      modelo: selMod ? selMod.value : 'Spot Embutido DICROICA 7W',
      linear: Boolean(sp && sp.linear),
      quadro_id: pDoc.getElementById('rcp-m-qdr').value,
      circuito: pDoc.getElementById('rcp-m-circ').value,
      potencia_w: parseFloat(pDoc.getElementById('rcp-m-pot').value) || 7.0,
      fluxo_lm: (function(){ const v = parseFloat(pDoc.getElementById('rcp-m-flx').value); return Number.isFinite(v) && v >= 0 ? v : 560.0; })(),
      temp_cor: pDoc.getElementById('rcp-m-cor').value,
      tensao: pDoc.getElementById('rcp-m-ten').value,
      qtd_no_ponto: parseInt(pDoc.getElementById('rcp-m-qtd').value || '1', 10) || 1,
      comprimento_m: parseFloat(pDoc.getElementById('rcp-m-comp').value) || 1.5,
      formato_perfil: (pDoc.getElementById('rcp-m-fmt') && pDoc.getElementById('rcp-m-fmt').value) || 'Reto',
      lado_a_m: parseFloat((pDoc.getElementById('rcp-m-la') && pDoc.getElementById('rcp-m-la').value) || pDoc.getElementById('rcp-m-comp').value) || 1.5,
      lado_b_m: parseFloat((pDoc.getElementById('rcp-m-lb') && pDoc.getElementById('rcp-m-lb').value) || '1.0') || 1.0,
      espelhar_perfil: Boolean(pDoc.getElementById('rcp-m-esp') && pDoc.getElementById('rcp-m-esp').checked),
      fechado: Boolean(pDoc.getElementById('rcp-m-fech') && pDoc.getElementById('rcp-m-fech').checked),
      pontos_path: (typeof pWin.__rcpLerVerticesModal === 'function') ? pWin.__rcpLerVerticesModal() : null,
      cx: parseFloat(pDoc.getElementById('rcp-m-cx').value) || 2.0,
      cy: parseFloat(pDoc.getElementById('rcp-m-cy').value) || 2.0,
      altura_z: parseFloat(pDoc.getElementById('rcp-m-z').value) || 2.7,
      rotacao_graus: parseFloat(pDoc.getElementById('rcp-m-rot').value) || 0.0,
      ambiente: pDoc.getElementById('rcp-m-amb').value,
      tecla_comando: pDoc.getElementById('rcp-m-tecla').value,
      tipo_ligacao: pDoc.getElementById('rcp-m-tlig').value,
      interruptores_ids: chks,
      serie_anterior_id: pDoc.getElementById('rcp-m-serie').value,
      aplicar_mesmo_circuito: Boolean(chkAllCirc && chkAllCirc.checked),
      trilho_id: (pDoc.getElementById('rcp-m-trilho') && pDoc.getElementById('rcp-m-trilho').value) || '',
      trilho_dist_m: (pDoc.getElementById('rcp-m-trdist') && pDoc.getElementById('rcp-m-trdist').value !== '') ? parseFloat(pDoc.getElementById('rcp-m-trdist').value) : null,
      obs: pDoc.getElementById('rcp-m-obs').value,
      ativo: pDoc.getElementById('rcp-m-ativo').checked,
    });
    pWin.__rcpFecharModal();
  };

  pWin.__rcpExcluirIluModal = function(iid) {
    enviarBridge({ action: 'DEL_ILU_RCP', id: iid });
    pWin.__rcpFecharModal();
  };

  function optsHtml(lista, atual) {
    const arr = (lista || []).slice();
    if (atual && !arr.includes(atual)) arr.unshift(atual);
    return arr.map(v => `<option value="${esc(v)}"${v === atual ? ' selected' : ''}>${esc(v)}</option>`).join('');
  }

  // ---- NOVO: Modal Individual por Interruptor (Tecla 1, 2, ..., N) dentro da Caixa 4x2 / 4x4 ----
  pWin.__rcpSwBoxState = null;

  pWin.__rcpSyncSlotAtualFromDOM = function() {
    const stB = pWin.__rcpSwBoxState;
    if (!stB || !stB.slots || !stB.slots.length) return;
    const sl = stB.slots[stB.activeIdx];
    if (!sl) return;
    const qEl = pDoc.getElementById('rcp-sw-qdr');
    const cEl = pDoc.getElementById('rcp-sw-circ');
    const tEl = pDoc.getElementById('rcp-sw-tecla');
    const tlEl = pDoc.getElementById('rcp-sw-tlig');
    if (qEl) sl.quadro_id = qEl.value;
    if (cEl) sl.circuito = (cEl.value || 'IL01').trim().toUpperCase();
    if (tEl) sl.tecla = (tEl.value || '').trim();
    if (tlEl) sl.tipo_ligacao = tlEl.value;
    sl.parceiros_ids = Array.from(pDoc.querySelectorAll('input[name="rcp-sw-parc-chk"]:checked')).map(c => c.value);
    sl.luminarias_ids = Array.from(pDoc.querySelectorAll('input[name="rcp-sw-ilu-chk"]:checked')).map(c => c.value);
  };

  pWin.__rcpSwSelectTab = function(idx) {
    pWin.__rcpSyncSlotAtualFromDOM();
    const stB = pWin.__rcpSwBoxState;
    if (!stB) return;
    stB.activeIdx = Math.max(0, Math.min(stB.slots.length - 1, idx));
    pWin.__rcpRenderSwitchBoxModal();
  };

  pWin.__rcpSwAddSlot = function() {
    pWin.__rcpSyncSlotAtualFromDOM();
    const stB = pWin.__rcpSwBoxState;
    if (!stB || stB.slots.length >= 12) return;
    const qDef = (DATA.quadros && DATA.quadros[0]) || 'QDG';
    stB.slots.push({
      slot: stB.slots.length + 1,
      quadro_id: qDef,
      circuito: 'IL01',
      tecla: '',
      tipo_ligacao: 'Simples (1 Interruptor)',
      parceiros_ids: [],
      luminarias_ids: [],
    });
    stB.activeIdx = stB.slots.length - 1;
    pWin.__rcpRenderSwitchBoxModal();
  };

  pWin.__rcpSwRemSlot = function() {
    pWin.__rcpSyncSlotAtualFromDOM();
    const stB = pWin.__rcpSwBoxState;
    if (!stB || stB.slots.length <= 1) return;
    stB.slots.splice(stB.activeIdx, 1);
    stB.slots.forEach((s, i) => { s.slot = i + 1; });
    stB.activeIdx = Math.max(0, Math.min(stB.activeIdx, stB.slots.length - 1));
    pWin.__rcpRenderSwitchBoxModal();
  };

  pWin.__rcpSwAutoTipo = function() {
    pWin.__rcpSyncSlotAtualFromDOM();
    const stB = pWin.__rcpSwBoxState;
    if (!stB) return;
    const sl = stB.slots[stB.activeIdx];
    const nInts = 1 + (sl.parceiros_ids ? sl.parceiros_ids.length : 0);
    const multL = (sl.luminarias_ids ? sl.luminarias_ids.length : 0) > 1;
    const selT = pDoc.getElementById('rcp-sw-tlig');
    if (!selT) return;
    const ehSerAtual = String(selT.value || '').includes('Série') || multL;
    if (nInts >= 3) {
      selT.value = ehSerAtual ? 'Four-Way em Série / Grupo (3+ Interruptores • Múltiplas Luminárias)' : 'Four-Way Simples (3+ Interruptores)';
    } else if (nInts === 2) {
      selT.value = ehSerAtual ? 'Three-Way em Série / Grupo (2 Interruptores • Múltiplas Luminárias)' : 'Three-Way Simples (2 Interruptores)';
    } else if (nInts === 1 && (String(selT.value || '').includes('Three-Way') || String(selT.value || '').includes('Four-Way'))) {
      selT.value = ehSerAtual ? 'Simples em Série / Grupo (Múltiplas Luminárias)' : 'Simples (1 Interruptor)';
    }
    sl.tipo_ligacao = selT.value;
  };

  pWin.__rcpSwToggleCircuito = function(circChave, checked) {
    pWin.__rcpSyncSlotAtualFromDOM();
    const stB = pWin.__rcpSwBoxState;
    if (!stB) return;
    const sl = stB.slots[stB.activeIdx];
    const circObj = (DATA.circuitos || []).find(c => c.circuito_chave === circChave);
    if (!circObj) return;
    if (checked) {
      circObj.luminarias.forEach(lid => {
        if (!sl.luminarias_ids.includes(lid)) sl.luminarias_ids.push(lid);
      });
      sl.quadro_id = circObj.quadro_id;
      sl.circuito = circObj.circuito;
    } else {
      const remSet = new Set(circObj.luminarias);
      sl.luminarias_ids = sl.luminarias_ids.filter(lid => !remSet.has(lid));
    }
    pWin.__rcpRenderSwitchBoxModal();
    pWin.__rcpSwAutoTipo();
  };

  pWin.__rcpSalvarSwitchBoxModal = function() {
    pWin.__rcpSyncSlotAtualFromDOM();
    const stB = pWin.__rcpSwBoxState;
    if (!stB) return;
    enviarBridge({
      action: 'SAVE_SWITCH_BOX_RCP',
      interruptor_id: stB.box.id,
      n_teclas_manual: stB.slots.length,
      teclas_config: stB.slots,
    });
    pWin.__rcpFecharModal();
  };

  pWin.__rcpRenderSwitchBoxModal = function() {
    const stB = pWin.__rcpSwBoxState;
    if (!stB) return;
    const it = stB.box;
    const sl = stB.slots[stB.activeIdx] || stB.slots[0];
    const m = garantirModalRcp();
    m.style.width = '580px';
    m.style.borderColor = '#ef4444';

    const tabsHtml = stB.slots.map((s, idx) => {
      const ativo = idx === stB.activeIdx;
      const nL = (s.luminarias_ids || []).length;
      const tkTxt = s.tecla ? `[${s.tecla}]` : '';
      const badge = `${s.quadro_id}/${s.circuito} • ${nL} lum.`;
      return `<button type="button" onclick="window.__rcpSwSelectTab(${idx})" style="background:${ativo ? '#dc2626' : '#1e293b'};color:${ativo ? '#fff' : '#cbd5e1'};border:1px solid ${ativo ? '#fca5a5' : '#475569'};border-radius:7px;padding:5px 9px;font-size:11px;font-weight:bold;cursor:pointer;display:flex;flex-direction:column;align-items:flex-start;line-height:1.25;">
        <span>🔘 Interruptor ${idx + 1} ${esc(tkTxt)}</span>
        <span style="font-size:9.5px;font-weight:normal;color:${ativo ? '#fef08a' : '#94a3b8'};">${esc(badge)}</span>
      </button>`;
    }).join('');

    const lumsSet = new Set(sl.luminarias_ids || []);
    const parcsSet = new Set(sl.parceiros_ids || []);

    const parcsHtml = (DATA.interruptores || []).filter(sw => sw.id !== it.id).map(sw => {
      const ck = parcsSet.has(sw.id) ? ' checked' : '';
      return `<label style="display:inline-flex;align-items:center;gap:4px;background:#020617;border:1px solid ${ck ? '#facc15' : '#475569'};border-radius:5px;padding:3px 7px;font-size:11px;cursor:pointer;">
        <input type="checkbox" name="rcp-sw-parc-chk" value="${esc(sw.id)}" onchange="window.__rcpSwAutoTipo()"${ck} />
        <b>${esc(sw.id)}</b> (${esc(sw.ambiente || sw.funcao)})
      </label>`;
    }).join('') || '<span style="color:#94a3b8;font-size:11px;">Nenhuma outra caixa de interruptor cadastrada.</span>';

    const circsHtml = (DATA.circuitos || []).map(c => {
      const todos = c.luminarias.length > 0 && c.luminarias.every(lid => lumsSet.has(lid));
      return `<label style="display:flex;align-items:center;gap:6px;background:#020617;border:1px solid ${todos ? '#38bdf8' : '#334155'};border-radius:6px;padding:4px 8px;font-size:11px;cursor:pointer;">
        <input type="checkbox" onchange="window.__rcpSwToggleCircuito('${esc(c.circuito_chave)}', this.checked)"${todos ? ' checked' : ''} />
        <span><b style="color:#38bdf8;">${esc(c.circuito_chave)}</b> — ${esc(c.luminarias.join(', '))} <span style="color:#94a3b8;">(${c.pot_w}W)</span></span>
      </label>`;
    }).join('') || '<span style="color:#94a3b8;font-size:11px;">Nenhum circuito de iluminação cadastrado ainda.</span>';

    const lumsHtml = (DATA.iluminacao || []).map(il => {
      const ck = lumsSet.has(il.id) ? ' checked' : '';
      return `<label style="display:inline-flex;align-items:center;gap:4px;background:#020617;border:1px solid ${ck ? '#facc15' : '#475569'};border-radius:5px;padding:3px 6px;font-size:10.5px;cursor:pointer;">
        <input type="checkbox" name="rcp-sw-ilu-chk" value="${esc(il.id)}" onchange="window.__rcpSwAutoTipo()"${ck} />
        <b>${esc(il.id)}</b> <span style="color:#94a3b8;">(${esc(il.quadro_id)}/${esc(il.circuito)})</span>
      </label>`;
    }).join('');

    m.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #334155;padding-bottom:8px;margin-bottom:8px;">
        <div>
          <div style="font-size:15px;font-weight:bold;color:#f87171;">🔴 Caixa ${esc(it.id)} (${esc(it.caixa || '4x2')} • ${esc(it.ambiente || it.funcao)})</div>
          <div style="font-size:10.5px;color:#94a3b8;">Configure cada interruptor individualmente (Quadro de Luz, Circuito, Simples / 3-Way / 4-Way Simples ou Série)</div>
        </div>
        <button onclick="window.__rcpFecharModal()" style="background:transparent;border:none;color:#94a3b8;font-size:19px;cursor:pointer;">✖</button>
      </div>

      <div style="display:flex;flex-wrap:wrap;gap:5px;align-items:center;margin-bottom:10px;padding-bottom:8px;border-bottom:1px solid #1e293b;">
        ${tabsHtml}
        <button type="button" onclick="window.__rcpSwAddSlot()" title="Adicionar mais 1 interruptor nesta caixa" style="background:#065f46;color:#d1fae5;border:1px solid #10b981;border-radius:7px;padding:6px 9px;font-size:11px;font-weight:bold;cursor:pointer;">➕ Tecla</button>
        ${stB.slots.length > 1 ? '<button type="button" onclick="window.__rcpSwRemSlot()" title="Remover interruptor selecionado" style="background:#7f1d1d;color:#fecaca;border:1px solid #ef4444;border-radius:7px;padding:6px 8px;font-size:11px;cursor:pointer;">➖</button>' : ''}
      </div>

      <div style="background:#172554;padding:9px 11px;border-radius:8px;margin-bottom:8px;border:1px solid #38bdf8;">
        <div style="font-size:11.5px;color:#fde047;font-weight:bold;margin-bottom:6px;">⚡ Origem e Ligação do Interruptor ${stB.activeIdx + 1} (Individual):</div>
        <div style="display:grid;grid-template-columns:1.1fr 0.8fr 0.6fr;gap:7px;margin-bottom:7px;">
          <div>
            <label style="display:block;font-size:10.5px;color:#cbd5e1;margin-bottom:2px;">Quadro de Luz de Origem:</label>
            <select id="rcp-sw-qdr" onchange="window.__rcpSyncSlotAtualFromDOM()" style="width:100%;background:#0f172a;color:#38bdf8;border:1px solid #38bdf8;border-radius:6px;padding:5px;font-weight:bold;">
              ${optsHtml(DATA.quadros, sl.quadro_id)}
            </select>
          </div>
          <div>
            <label style="display:block;font-size:10.5px;color:#cbd5e1;margin-bottom:2px;">Circuito:</label>
            <input id="rcp-sw-circ" type="text" value="${esc(sl.circuito || 'IL01')}" oninput="window.__rcpSyncSlotAtualFromDOM()" style="width:100%;box-sizing:border-box;background:#020617;color:#fde047;border:1px solid #475569;border-radius:6px;padding:5px;text-align:center;font-weight:bold;" />
          </div>
          <div>
            <label style="display:block;font-size:10.5px;color:#cbd5e1;margin-bottom:2px;">Tecla (a,b..):</label>
            <input id="rcp-sw-tecla" type="text" value="${esc(sl.tecla || '')}" placeholder="auto" oninput="window.__rcpSyncSlotAtualFromDOM()" style="width:100%;box-sizing:border-box;background:#020617;color:#fff;border:1px solid #475569;border-radius:6px;padding:5px;text-align:center;font-weight:bold;" />
          </div>
        </div>
        <div>
          <label style="display:block;font-size:10.5px;color:#cbd5e1;margin-bottom:2px;">Tipo de Ligação deste Interruptor (Simples / Three-Way Simples ou Série / Four-Way Simples ou Série):</label>
          <select id="rcp-sw-tlig" onchange="window.__rcpSyncSlotAtualFromDOM()" style="width:100%;background:#0f172a;color:#fde047;border:1px solid #facc15;border-radius:6px;padding:6px;font-weight:bold;">
            ${optsHtml(DATA.tipos_ligacao, sl.tipo_ligacao)}
          </select>
        </div>
      </div>

      <div style="background:#1e293b;padding:8px 10px;border-radius:8px;margin-bottom:8px;border:1px solid #334155;">
        <div style="font-size:11px;color:#fde047;font-weight:bold;margin-bottom:5px;">🔗 Interruptores Parceiros (para Three-Way marque +1 caixa; para Four-Way marque +2 ou mais caixas):</div>
        <div style="display:flex;flex-wrap:wrap;gap:5px;max-height:80px;overflow-y:auto;">${parcsHtml}</div>
      </div>

      <div style="background:#1e293b;padding:8px 10px;border-radius:8px;margin-bottom:8px;border:1px solid #0284c7;">
        <div style="font-size:11px;color:#38bdf8;font-weight:bold;margin-bottom:5px;">💡 Ligar a Circuito(s) Inteiro(s) (seleciona todas as luminárias do circuito):</div>
        <div style="display:flex;flex-direction:column;gap:4px;max-height:95px;overflow-y:auto;">${circsHtml}</div>
      </div>

      <div style="background:#1e293b;padding:8px 10px;border-radius:8px;margin-bottom:10px;border:1px solid #334155;">
        <div style="font-size:11px;color:#facc15;font-weight:bold;margin-bottom:5px;">✨ Luminárias comandadas pelo Interruptor ${stB.activeIdx + 1}:</div>
        <div style="display:flex;flex-wrap:wrap;gap:4px;max-height:95px;overflow-y:auto;">${lumsHtml}</div>
      </div>

      <div style="display:flex;gap:8px;">
        <button onclick="window.__rcpSalvarSwitchBoxModal()" style="flex:2;background:#dc2626;color:#fff;border:none;border-radius:8px;padding:10px;font-size:13px;font-weight:bold;cursor:pointer;">💾 Salvar Todos os ${stB.slots.length} Interruptor(es) da Caixa ${esc(it.id)}</button>
        <button onclick="window.__rcpFecharModal()" style="flex:0.6;background:#475569;color:#fff;border:none;border-radius:8px;padding:10px;cursor:pointer;">Cancelar</button>
      </div>
    `;
    m.style.display = 'block';
  };

  function abrirModalInterruptor(it) {
    const slotsIni = (Array.isArray(it.teclas_config) && it.teclas_config.length > 0)
      ? it.teclas_config.map((s, idx) => ({
          slot: idx + 1,
          quadro_id: s.quadro_id || it.quadro_id || ((DATA.quadros && DATA.quadros[0]) || 'QDG'),
          circuito: s.circuito || it.circuito || 'IL01',
          tecla: s.tecla || '',
          tipo_ligacao: s.tipo_ligacao || 'Simples (1 Interruptor)',
          parceiros_ids: Array.isArray(s.parceiros_ids) ? s.parceiros_ids.slice() : [],
          luminarias_ids: Array.isArray(s.luminarias_ids) ? s.luminarias_ids.slice() : [],
        }))
      : [{
          slot: 1,
          quadro_id: it.quadro_id || ((DATA.quadros && DATA.quadros[0]) || 'QDG'),
          circuito: it.circuito || 'IL01',
          tecla: '',
          tipo_ligacao: 'Simples (1 Interruptor)',
          parceiros_ids: [],
          luminarias_ids: [],
        }];
    pWin.__rcpSwBoxState = { box: it, slots: slotsIni, activeIdx: 0 };
    pWin.__rcpRenderSwitchBoxModal();
  }

  pWin.__rcpModalPts = [];

  pWin.__rcpLerVerticesModal = function() {
    const rows = Array.from(pDoc.querySelectorAll('.rcp-v-row'));
    if (!rows.length) return null;
    const pts = [];
    rows.forEach(row => {
      const ix = row.querySelector('.rcp-vx');
      const iy = row.querySelector('.rcp-vy');
      const x = parseFloat(ix ? ix.value : '');
      const y = parseFloat(iy ? iy.value : '');
      if (Number.isFinite(x) && Number.isFinite(y)) {
        pts.push([Number(x.toFixed(4)), Number(y.toFixed(4))]);
      }
    });
    return pts.length >= 2 ? pts : null;
  };

  pWin.__rcpRecalcVertsUI = function() {
    const pts = pWin.__rcpLerVerticesModal() || [];
    pWin.__rcpModalPts = pts;
    const fech = Boolean(pDoc.getElementById('rcp-m-fech') && pDoc.getElementById('rcp-m-fech').checked);
    let tot = 0;
    const rows = Array.from(pDoc.querySelectorAll('.rcp-v-row'));
    rows.forEach((row, idx) => {
      const spLen = row.querySelector('.rcp-vlen');
      if (idx > 0 && idx < pts.length) {
        const L = Math.hypot(pts[idx][0] - pts[idx - 1][0], pts[idx][1] - pts[idx - 1][1]);
        tot += L;
        if (spLen) spLen.textContent = L.toFixed(3) + 'm';
      } else if (spLen) {
        spLen.textContent = 'Início';
      }
    });
    if (fech && pts.length >= 3) {
      tot += Math.hypot(pts[0][0] - pts[pts.length - 1][0], pts[0][1] - pts[pts.length - 1][1]);
    }
    const lblTot = pDoc.getElementById('rcp-v-tot');
    if (lblTot) lblTot.textContent = `Total: ${tot.toFixed(3)} m (${pts.length} pontas)`;
    const inpComp = pDoc.getElementById('rcp-m-comp');
    if (inpComp && tot >= 0.05) inpComp.value = tot.toFixed(2);
  };

  pWin.__rcpRenderVertsModal = function() {
    const host = pDoc.getElementById('rcp-verts-list');
    if (!host) return;
    const pts = pWin.__rcpModalPts || [];
    const n = pts.length;
    host.innerHTML = pts.map((pt, i) => {
      const rotulo = i === 0 ? '🟢 P1 (Inicial)' : (i === n - 1 ? `🔵 P${i + 1} (Final)` : `🟡 P${i + 1} (Canto)`);
      const alignBtns = i > 0
        ? `<button type="button" title="Igualar eixo X ao ponto anterior" onclick="window.__rcpAlignVert(${i}, 'x')" style="background:#1e293b;color:#38bdf8;border:1px solid #475569;border-radius:4px;padding:2px 4px;font-size:9.5px;cursor:pointer;">=X</button>
           <button type="button" title="Igualar eixo Y ao ponto anterior" onclick="window.__rcpAlignVert(${i}, 'y')" style="background:#1e293b;color:#38bdf8;border:1px solid #475569;border-radius:4px;padding:2px 4px;font-size:9.5px;cursor:pointer;">=Y</button>`
        : '<span style="font-size:9.5px;color:#64748b;">Base</span>';
      const rmBtn = n > 2
        ? `<button type="button" title="Remover ponta" onclick="window.__rcpRemVert(${i})" style="background:#7f1d1d;color:#fff;border:none;border-radius:4px;padding:2px 5px;font-size:10px;cursor:pointer;">✖</button>`
        : '';
      return `<div class="rcp-v-row" style="display:grid;grid-template-columns:92px 1fr 1fr 56px 52px 22px;gap:4px;align-items:center;margin-bottom:4px;">
        <span style="font-size:10.5px;color:#e2e8f0;font-weight:600;">${rotulo}</span>
        <input class="rcp-vx" type="number" step="0.001" value="${Number(pt[0]).toFixed(4)}" oninput="window.__rcpRecalcVertsUI()" style="width:100%;box-sizing:border-box;background:#020617;color:#38bdf8;border:1px solid #475569;border-radius:4px;padding:3px 4px;text-align:center;font-size:11px;font-family:monospace;" />
        <input class="rcp-vy" type="number" step="0.001" value="${Number(pt[1]).toFixed(4)}" oninput="window.__rcpRecalcVertsUI()" style="width:100%;box-sizing:border-box;background:#020617;color:#4ade80;border:1px solid #475569;border-radius:4px;padding:3px 4px;text-align:center;font-size:11px;font-family:monospace;" />
        <span class="rcp-vlen" style="font-size:10px;color:#fde047;text-align:right;font-family:monospace;">--</span>
        <div style="display:flex;gap:2px;justify-content:center;">${alignBtns}</div>
        <div style="text-align:center;">${rmBtn}</div>
      </div>`;
    }).join('');
    pWin.__rcpRecalcVertsUI();
  };

  pWin.__rcpAddVert = function() {
    const pts = pWin.__rcpLerVerticesModal() || pWin.__rcpModalPts || [];
    const last = pts.length ? pts[pts.length - 1] : [2.0, 2.0];
    pts.push([Number((last[0] + 1.0).toFixed(4)), Number(last[1].toFixed(4))]);
    pWin.__rcpModalPts = pts;
    pWin.__rcpRenderVertsModal();
  };

  pWin.__rcpRemVert = function(idx) {
    const pts = pWin.__rcpLerVerticesModal() || pWin.__rcpModalPts || [];
    if (pts.length <= 2) return;
    pts.splice(idx, 1);
    pWin.__rcpModalPts = pts;
    pWin.__rcpRenderVertsModal();
  };

  pWin.__rcpAlignVert = function(idx, eixo) {
    const pts = pWin.__rcpLerVerticesModal() || pWin.__rcpModalPts || [];
    if (idx <= 0 || idx >= pts.length) return;
    if (eixo === 'x') pts[idx][0] = pts[idx - 1][0];
    else pts[idx][1] = pts[idx - 1][1];
    pWin.__rcpModalPts = pts;
    pWin.__rcpRenderVertsModal();
  };

  pWin.__rcpGerarVertsPresetModal = function() {
    const fmt = (pDoc.getElementById('rcp-m-fmt') && pDoc.getElementById('rcp-m-fmt').value) || 'Reto';
    const la = Math.max(0.2, parseFloat((pDoc.getElementById('rcp-m-la') && pDoc.getElementById('rcp-m-la').value) || '1.5') || 1.5);
    const lb = Math.max(0.2, parseFloat((pDoc.getElementById('rcp-m-lb') && pDoc.getElementById('rcp-m-lb').value) || '1.0') || 1.0);
    const cx = parseFloat((pDoc.getElementById('rcp-m-cx') && pDoc.getElementById('rcp-m-cx').value) || '2.0') || 2.0;
    const cy = parseFloat((pDoc.getElementById('rcp-m-cy') && pDoc.getElementById('rcp-m-cy').value) || '2.0') || 2.0;
    const rot = (parseFloat((pDoc.getElementById('rcp-m-rot') && pDoc.getElementById('rcp-m-rot').value) || '0') || 0) * Math.PI / 180;
    const sy = (pDoc.getElementById('rcp-m-esp') && pDoc.getElementById('rcp-m-esp').checked) ? -1 : 1;
    let loc = [[-la * 0.5, 0], [la * 0.5, 0]];
    let fech = false;
    if (fmt === 'Em L') { loc = [[-la * 0.5, -lb * 0.5 * sy], [la * 0.5, -lb * 0.5 * sy], [la * 0.5, lb * 0.5 * sy]]; }
    else if (fmt === 'Em U') { loc = [[-la * 0.5, lb * 0.5 * sy], [-la * 0.5, -lb * 0.5 * sy], [la * 0.5, -lb * 0.5 * sy], [la * 0.5, lb * 0.5 * sy]]; }
    else if (fmt === 'Retangular') { loc = [[-la * 0.5, -lb * 0.5], [la * 0.5, -lb * 0.5], [la * 0.5, lb * 0.5], [-la * 0.5, lb * 0.5]]; fech = true; }
    const cr = Math.cos(rot), sr = Math.sin(rot);
    pWin.__rcpModalPts = loc.map(p => [Number((cx + p[0] * cr - p[1] * sr).toFixed(4)), Number((cy + p[0] * sr + p[1] * cr).toFixed(4))]);
    const chkF = pDoc.getElementById('rcp-m-fech');
    if (chkF) chkF.checked = fech;
    pWin.__rcpRenderVertsModal();
  };

  function abrirModalLuminaria(il) {
    const m = garantirModalRcp();
    m.style.borderColor = '#facc15';
    const intsChks = (DATA.interruptores || []).map(it => {
      const ck = (il.interruptores_ids || []).includes(it.id) ? ' checked' : '';
      return `<label style="display:inline-flex;align-items:center;gap:4px;background:#020617;border:1px solid #475569;border-radius:5px;padding:3px 7px;font-size:11px;cursor:pointer;"><input type="checkbox" name="rcp-int-chk" value="${esc(it.id)}"${ck} /> ${esc(it.id)} (${esc(it.ambiente || it.funcao)})</label>`;
    }).join('') || '<span style="color:#94a3b8;font-size:11px;">Nenhum interruptor cadastrado na planta ainda.</span>';

    const outrasLums = [''].concat((DATA.iluminacao || []).filter(x => x.id !== il.id).map(x => x.id));

    m.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #334155;padding-bottom:8px;margin-bottom:10px;">
        <span style="font-size:15.5px;font-weight:bold;color:#facc15;">💡 Editar ${esc(il.id)} — Planta Refletida de Teto</span>
        <button onclick="window.__rcpFecharModal()" style="background:transparent;border:none;color:#94a3b8;font-size:19px;cursor:pointer;">✖</button>
      </div>
      <div style="margin-bottom:8px;">
        <label style="display:block;font-size:11px;color:#cbd5e1;margin-bottom:2px;">Modelo (inclui Ventilador de Teto, Exaustor de Banheiro e Refletores Quintal):</label>
        <select id="rcp-m-mod" onchange="window.__rcpSyncModeloModal()" style="width:100%;background:#1e293b;color:#fff;border:1px solid #facc15;border-radius:6px;padding:6px;">
          ${optsHtml(DATA.modelos, il.modelo)}
        </select>
      </div>
      <div style="background:#1e293b;padding:8px 10px;border-radius:8px;margin-bottom:8px;border:1px solid #334155;">
        <div style="font-size:11px;color:#38bdf8;font-weight:bold;margin-bottom:6px;">🔗 Acionamento & Ligação com Interruptores (Simples / Série / Three-Way / Four-Way):</div>
        <div style="display:grid;grid-template-columns:1.5fr 0.6fr 0.9fr;gap:6px;margin-bottom:7px;">
          <div>
            <label style="display:block;font-size:10.5px;color:#cbd5e1;">Tipo de Ligação:</label>
            <select id="rcp-m-tlig" style="width:100%;background:#0f172a;color:#fde047;border:1px solid #38bdf8;border-radius:5px;padding:5px;font-weight:bold;">
              ${optsHtml(DATA.tipos_ligacao, il.tipo_ligacao)}
            </select>
          </div>
          <div>
            <label style="display:block;font-size:10.5px;color:#cbd5e1;">Tecla (a,b..):</label>
            <input id="rcp-m-tecla" type="text" value="${esc(il.tecla_comando || '')}" placeholder="a" style="width:100%;box-sizing:border-box;background:#020617;color:#fff;border:1px solid #475569;border-radius:5px;padding:5px;text-align:center;font-weight:bold;" />
          </div>
          <div>
            <label style="display:block;font-size:10.5px;color:#cbd5e1;">Série após:</label>
            <select id="rcp-m-serie" style="width:100%;background:#0f172a;color:#fff;border:1px solid #475569;border-radius:5px;padding:5px;">
              ${optsHtml(outrasLums, il.serie_anterior_id || '')}
            </select>
          </div>
        </div>
        <label style="display:block;font-size:10.5px;color:#cbd5e1;margin-bottom:4px;">Interruptores conectados (marque 1 p/ Simples, 2 p/ Three-Way, 3+ p/ Four-Way):</label>
        <div style="display:flex;flex-wrap:wrap;gap:5px;max-height:90px;overflow-y:auto;margin-bottom:6px;">${intsChks}</div>
        <label style="font-size:11px;color:#93c5fd;cursor:pointer;"><input id="rcp-m-all-circ" type="checkbox" /> Aplicar estes interruptores e ligação a TODO o circuito <b>${esc(il.quadro_id)}/${esc(il.circuito)}</b></label>
      </div>

      <div style="display:grid;grid-template-columns:1fr 0.8fr 0.8fr 0.8fr;gap:6px;margin-bottom:8px;">
        <div><label style="display:block;font-size:10.5px;color:#cbd5e1;">Quadro:</label><select id="rcp-m-qdr" style="width:100%;background:#0f172a;color:#fff;border:1px solid #475569;border-radius:5px;padding:5px;">${optsHtml(DATA.quadros, il.quadro_id)}</select></div>
        <div><label style="display:block;font-size:10.5px;color:#cbd5e1;">Circuito:</label><input id="rcp-m-circ" type="text" value="${esc(il.circuito)}" style="width:100%;box-sizing:border-box;background:#020617;color:#fde047;border:1px solid #475569;border-radius:5px;padding:5px;text-align:center;font-weight:bold;" /></div>
        <div><label style="display:block;font-size:10.5px;color:#4ade80;">Pot. (W):</label><input id="rcp-m-pot" type="number" step="0.5" value="${Number(il.potencia_w).toFixed(1)}" style="width:100%;box-sizing:border-box;background:#020617;color:#4ade80;border:1px solid #22c55e;border-radius:5px;padding:5px;text-align:center;font-weight:bold;" /></div>
        <div><label style="display:block;font-size:10.5px;color:#cbd5e1;">Fluxo (lm):</label><input id="rcp-m-flx" type="number" step="50" value="${Number(il.fluxo_lm).toFixed(0)}" style="width:100%;box-sizing:border-box;background:#020617;color:#fff;border:1px solid #475569;border-radius:5px;padding:5px;text-align:center;" /></div>
      </div>

      <div style="display:grid;grid-template-columns:1.2fr 0.7fr 0.6fr 0.7fr;gap:6px;margin-bottom:8px;">
        <div><label style="display:block;font-size:10.5px;color:#cbd5e1;">Temp. Cor:</label><select id="rcp-m-cor" style="width:100%;background:#0f172a;color:#fff;border:1px solid #475569;border-radius:5px;padding:5px;">${optsHtml(DATA.temp_cores, il.temp_cor)}</select></div>
        <div><label style="display:block;font-size:10.5px;color:#cbd5e1;">Tensão:</label><select id="rcp-m-ten" style="width:100%;background:#0f172a;color:#fff;border:1px solid #475569;border-radius:5px;padding:5px;">${optsHtml(['Bivolt','127V','220V','12V','24V'], il.tensao)}</select></div>
        <div><label style="display:block;font-size:10.5px;color:#cbd5e1;">Qtd:</label><input id="rcp-m-qtd" type="number" min="1" max="20" value="${Number(il.qtd_no_ponto || 1)}" style="width:100%;box-sizing:border-box;background:#020617;color:#fff;border:1px solid #475569;border-radius:5px;padding:5px;text-align:center;" /></div>
        <div><label style="display:block;font-size:10.5px;color:#cbd5e1;">Comp(m):</label><input id="rcp-m-comp" type="number" step="0.1" value="${Number(il.comprimento_m || 1.5).toFixed(2)}" style="width:100%;box-sizing:border-box;background:#020617;color:#fff;border:1px solid #475569;border-radius:5px;padding:5px;text-align:center;" /></div>
      </div>

      ${(il.subtipo === 'linear' && !String(il.modelo || '').toUpperCase().includes('TRILHO')) ? `
      <div style="background:#1e293b;padding:7px 9px;border-radius:8px;margin-bottom:8px;border:1px solid #94a3b8;">
        <div style="font-size:11px;color:#e2e8f0;font-weight:bold;margin-bottom:5px;">🧲 Transformar esta linha em Trilho Magnético Eletrificado (sem emissão própria de luz):</div>
        <div style="display:flex;gap:6px;">
          <button type="button" onclick="window.__rcpConverterParaTrilho('${esc(il.id)}', 'Embutir')" style="flex:1;background:#334155;color:#f8fafc;border:1px solid #94a3b8;border-radius:6px;padding:5px 7px;font-size:11px;font-weight:bold;cursor:pointer;">🧲 Trilho Magnético EMBUTIR</button>
          <button type="button" onclick="window.__rcpConverterParaTrilho('${esc(il.id)}', 'Sobrepor')" style="flex:1;background:#1e293b;color:#f8fafc;border:1px solid #cbd5e1;border-radius:6px;padding:5px 7px;font-size:11px;font-weight:bold;cursor:pointer;">🧲 Trilho Magnético SOBREPOR</button>
        </div>
      </div>` : ''}

      ${(il.subtipo === 'trilho_magnetico') ? `
      <div style="background:#1e293b;padding:8px 10px;border-radius:8px;margin-bottom:8px;border:1px solid #94a3b8;">
        <div style="font-size:11.5px;color:#e2e8f0;font-weight:bold;margin-bottom:4px;">🧲 Trilho Magnético Eletrificado (${esc(il.montagem_trilho || 'Embutir')} • 0W / 0 lm — Sem Emissão de Luz)</div>
        <div style="font-size:10.5px;color:#94a3b8;margin-bottom:6px;">Somente as luminárias encaixadas neste trilho emitem luz. Posicione luminárias seguindo o traçado exato (${Number(il.comprimento_m || 1.5).toFixed(2)} m):</div>
        <div style="display:grid;grid-template-columns:1.6fr 0.45fr 0.55fr;gap:5px;margin-bottom:6px;">
          <div><label style="display:block;font-size:9.5px;color:#cbd5e1;">Luminária p/ encaixar no trilho:</label><select id="rcp-tr-mod" style="width:100%;background:#0f172a;color:#fde047;border:1px solid #64748b;border-radius:4px;padding:4px;font-size:10.5px;">${optsHtml((DATA.modelos || []).filter(nm => !String(nm).toUpperCase().includes('SEM EMISS')), 'Spot Magnético p/ Trilho 48V 7W')}</select></div>
          <div><label style="display:block;font-size:9.5px;color:#cbd5e1;">Qtd:</label><input id="rcp-tr-qtd" type="number" min="1" max="20" value="3" style="width:100%;box-sizing:border-box;background:#020617;color:#fff;border:1px solid #64748b;border-radius:4px;padding:4px;text-align:center;font-size:10.5px;" /></div>
          <div><label style="display:block;font-size:9.5px;color:#cbd5e1;">Marg.(m):</label><input id="rcp-tr-marg" type="number" min="0" max="2" step="0.05" value="0.25" style="width:100%;box-sizing:border-box;background:#020617;color:#fff;border:1px solid #64748b;border-radius:4px;padding:4px;text-align:center;font-size:10.5px;" /></div>
        </div>
        <div style="display:flex;gap:6px;">
          <button type="button" onclick="window.__rcpInserirLumsNoTrilho('${esc(il.id)}')" style="flex:1.6;background:#0284c7;color:#fff;border:none;border-radius:6px;padding:6px;font-size:11px;font-weight:bold;cursor:pointer;">🧲 Inserir e Distribuir Luminárias no Trilho</button>
          <button type="button" onclick="window.__rcpAcionarTrilhoModal('${esc(il.id)}')" style="flex:1;background:${il.ligada !== false ? '#334155' : '#ca8a04'};color:${il.ligada !== false ? '#f8fafc' : '#0f172a'};border:1px solid #94a3b8;border-radius:6px;padding:6px;font-size:11px;font-weight:bold;cursor:pointer;">${il.ligada !== false ? '🌑 Desligar Trilho' : '💡 Ligar Trilho'}</button>
        </div>
      </div>` : ''}

      <div id="rcp-m-trilho-box" style="background:${String(il.modelo || '').toUpperCase().includes('TRILHO') ? '#0c2340' : '#0f172a'};padding:8px 10px;border-radius:7px;margin-bottom:8px;border:1px solid ${String(il.modelo || '').toUpperCase().includes('TRILHO') ? '#38bdf8' : '#64748b'};display:${il.subtipo === 'trilho_magnetico' ? 'none' : 'block'};">
        <div id="rcp-m-trilho-tip" style="font-size:10.5px;color:#38bdf8;font-weight:bold;margin-bottom:5px;">🧲 Ligar ao Trilho Magnético Eletrificado (herda automaticamente circuito e interruptores):</div>
        ${(DATA.trilhos_magneticos || []).length > 0 ? `
        <div style="display:grid;grid-template-columns:1.65fr 0.75fr;gap:6px;margin-bottom:4px;">
          <div>
            <select id="rcp-m-trilho" onchange="window.__rcpSyncTrilhoModal()" style="width:100%;background:#1e293b;color:#fde047;border:1px solid #38bdf8;border-radius:4px;padding:5px;font-size:10.5px;font-weight:bold;">
              <option value="">(Livre no teto — fora de trilho)</option>
              ${(DATA.trilhos_magneticos || []).map(tr => `<option value="${esc(tr.id)}"${tr.id === (il.trilho_id || '') ? ' selected' : ''}>${esc(tr.id)} — ${esc(tr.montagem)} • ${esc(tr.quadro_id)}/${esc(tr.circuito)}${tr.interruptores_ids && tr.interruptores_ids.length ? ' • Int:' + esc(tr.interruptores_ids.join(',')) : ''} (${Number(tr.comprimento_m).toFixed(2)}m)</option>`).join('')}
            </select>
          </div>
          <div>
            <input id="rcp-m-trdist" type="number" step="0.05" min="0" value="${il.trilho_dist_m !== null && il.trilho_dist_m !== undefined ? Number(il.trilho_dist_m).toFixed(2) : ''}" placeholder="Pos. s(m) auto" title="Distância ao longo do trilho em metros (vazio = projeta no ponto mais próximo)" style="width:100%;box-sizing:border-box;background:#020617;color:#38bdf8;border:1px solid #64748b;border-radius:4px;padding:5px;text-align:center;font-size:10.5px;" />
          </div>
        </div>
        <div id="rcp-m-trilho-info" style="font-size:10px;color:#94a3b8;">${il.trilho_id ? `⚡ Atrelada automaticamente ao trilho <b>${esc(il.trilho_id)}</b> (${esc(il.quadro_id)}/${esc(il.circuito)} • ${il.ligada !== false ? '💡 Ligada' : '🌑 Desligada'})` : 'Escolha um trilho acima para conectar e herdar circuito + interruptores.'}</div>` : `
        <div style="font-size:10.5px;color:#94a3b8;">Nenhum Trilho Magnético cadastrado ainda. Clique em um Perfil LED na planta e transforme-o em <b>Trilho Magnético EMBUTIR ou SOBREPOR</b> para conectar esta luminária a ele.</div>`}
      </div>

      <div style="background:#172554;padding:8px 10px;border-radius:8px;margin-bottom:8px;border:1px solid #38bdf8;display:${(il.subtipo === 'linear' || il.subtipo === 'trilho_magnetico' || il.linear) ? 'block' : 'none'};">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:5px;">
          <span style="font-size:11px;color:#fde047;font-weight:bold;">📐 Eixos Exatos (X, Y) de Cada Ponta do Perfil LED:</span>
          <span id="rcp-v-tot" style="font-size:10.5px;color:#38bdf8;font-weight:bold;">--</span>
        </div>
        <div style="display:grid;grid-template-columns:92px 1fr 1fr 56px 52px 22px;gap:4px;font-size:9.5px;color:#94a3b8;margin-bottom:3px;text-align:center;">
          <span style="text-align:left;">Ponta</span><span>Eixo X (m)</span><span>Eixo Y (m)</span><span>Trecho</span><span>Alinhar</span><span></span>
        </div>
        <div id="rcp-verts-list" style="max-height:135px;overflow-y:auto;margin-bottom:6px;"></div>
        <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;margin-bottom:7px;flex-wrap:wrap;">
          <button type="button" onclick="window.__rcpAddVert()" style="background:#0284c7;color:#fff;border:none;border-radius:5px;padding:4px 8px;font-size:10.5px;font-weight:bold;cursor:pointer;">➕ Adicionar Ponta / Canto</button>
          <label style="font-size:10.5px;color:#e2e8f0;cursor:pointer;"><input id="rcp-m-fech" type="checkbox" onchange="window.__rcpRecalcVertsUI()" ${il.fechado ? 'checked' : ''} /> Fechar Polígono (Retangular)</label>
        </div>
        <div style="border-top:1px solid #1e3a8a;padding-top:6px;">
          <div style="font-size:10px;color:#93c5fd;margin-bottom:4px;">Gerador rápido de formato (preenche as coordenadas acima para ajuste fino):</div>
          <div style="display:grid;grid-template-columns:1.1fr 0.65fr 0.65fr 0.65fr 0.85fr;gap:5px;align-items:end;">
            <div><label style="display:block;font-size:9.5px;color:#cbd5e1;">Formato:</label><select id="rcp-m-fmt" style="width:100%;background:#0f172a;color:#fde047;border:1px solid #38bdf8;border-radius:4px;padding:3px;font-size:10.5px;">${optsHtml(DATA.formatos_perfil || ['Reto','Em L','Em U','Retangular','Traçado DXF / Livre'], il.formato_perfil || 'Reto')}</select></div>
            <div><label style="display:block;font-size:9.5px;color:#cbd5e1;">Lado A:</label><input id="rcp-m-la" type="number" step="0.1" value="${Number(il.lado_a_m || il.comprimento_m || 1.5).toFixed(2)}" style="width:100%;box-sizing:border-box;background:#020617;color:#fff;border:1px solid #475569;border-radius:4px;padding:3px;text-align:center;font-size:10.5px;" /></div>
            <div><label style="display:block;font-size:9.5px;color:#cbd5e1;">Lado B:</label><input id="rcp-m-lb" type="number" step="0.1" value="${Number(il.lado_b_m || 1.0).toFixed(2)}" style="width:100%;box-sizing:border-box;background:#020617;color:#fff;border:1px solid #475569;border-radius:4px;padding:3px;text-align:center;font-size:10.5px;" /></div>
            <div style="padding-bottom:2px;"><label style="font-size:10px;color:#cbd5e1;cursor:pointer;"><input id="rcp-m-esp" type="checkbox" ${il.espelhar_perfil ? 'checked' : ''} /> Esp.</label></div>
            <button type="button" onclick="window.__rcpGerarVertsPresetModal()" style="background:#334155;color:#fde047;border:1px solid #38bdf8;border-radius:4px;padding:4px 5px;font-size:10px;font-weight:bold;cursor:pointer;">⚡ Gerar</button>
          </div>
        </div>
      </div>

            <div style="display:grid;grid-template-columns:1fr 1fr 0.8fr 0.8fr;gap:6px;margin-bottom:8px;">
        <div><label style="display:block;font-size:10.5px;color:#cbd5e1;">X (m):</label><input id="rcp-m-cx" type="number" step="0.05" value="${Number(il.cx).toFixed(3)}" style="width:100%;box-sizing:border-box;background:#020617;color:#fff;border:1px solid #475569;border-radius:5px;padding:5px;text-align:center;" /></div>
        <div><label style="display:block;font-size:10.5px;color:#cbd5e1;">Y (m):</label><input id="rcp-m-cy" type="number" step="0.05" value="${Number(il.cy).toFixed(3)}" style="width:100%;box-sizing:border-box;background:#020617;color:#fff;border:1px solid #475569;border-radius:5px;padding:5px;text-align:center;" /></div>
        <div><label style="display:block;font-size:10.5px;color:#cbd5e1;">Alt. Z:</label><input id="rcp-m-z" type="number" step="0.05" value="${Number(il.altura_z).toFixed(2)}" style="width:100%;box-sizing:border-box;background:#020617;color:#fff;border:1px solid #475569;border-radius:5px;padding:5px;text-align:center;" /></div>
        <div><label style="display:block;font-size:10.5px;color:#cbd5e1;">Rot (°):</label><input id="rcp-m-rot" type="number" step="15" value="${Number(il.rotacao_graus || 0).toFixed(0)}" style="width:100%;box-sizing:border-box;background:#020617;color:#fff;border:1px solid #475569;border-radius:5px;padding:5px;text-align:center;" /></div>
      </div>

      <div style="display:grid;grid-template-columns:1fr 1.4fr;gap:6px;margin-bottom:8px;">
        <div><label style="display:block;font-size:10.5px;color:#cbd5e1;">Ambiente:</label><select id="rcp-m-amb" style="width:100%;background:#0f172a;color:#fff;border:1px solid #475569;border-radius:5px;padding:5px;">${optsHtml([''].concat(DATA.lista_ambs || []), il.ambiente || '')}</select></div>
        <div><label style="display:block;font-size:10.5px;color:#fde047;">📝 Observação / Ponto de Apoio:</label><input id="rcp-m-obs" type="text" value="${esc(il.obs || '')}" placeholder="Ex: Apoio bancada de estudos / Quintal fundo..." style="width:100%;box-sizing:border-box;background:#020617;color:#fff;border:1px solid #ca8a04;border-radius:5px;padding:5px 7px;" /></div>
      </div>

      <div style="margin-bottom:10px;font-size:12px;">
        <label style="cursor:pointer;"><input id="rcp-m-ativo" type="checkbox" ${il.ativo !== false ? 'checked' : ''} /> Ponto ativo na RCP, 3D, Lux e circuitos NBR 5410</label>
      </div>
      <div style="display:flex;gap:7px;">
        <button onclick="window.__rcpSalvarIluModal('${esc(il.id)}')" style="flex:2;background:#ca8a04;color:#fff;border:none;border-radius:7px;padding:9px;font-weight:bold;cursor:pointer;">💾 Salvar Luminária & Ligação</button>
        <button onclick="window.__rcpExcluirIluModal('${esc(il.id)}')" style="flex:0.7;background:#991b1b;color:#fff;border:none;border-radius:7px;padding:9px;cursor:pointer;">🗑️</button>
        <button onclick="window.__rcpFecharModal()" style="flex:0.7;background:#475569;color:#fff;border:none;border-radius:7px;padding:9px;cursor:pointer;">Fechar</button>
      </div>
    `;
    if (il.subtipo === 'linear' || il.subtipo === 'trilho_magnetico' || il.linear) {
      let ptsIni = Array.isArray(il.pontos_path) && il.pontos_path.length >= 2
        ? il.pontos_path.map(pt => [Number(pt[0]), Number(pt[1])])
        : null;
      if (!ptsIni) {
        const hl = Math.max(0.15, Number(il.comprimento_m || 1.5) * 0.5);
        const rad = Number(il.rotacao_graus || 0) * Math.PI / 180;
        ptsIni = [
          [Number(il.cx) - hl * Math.cos(rad), Number(il.cy) - hl * Math.sin(rad)],
          [Number(il.cx) + hl * Math.cos(rad), Number(il.cy) + hl * Math.sin(rad)]
        ];
      }
      pWin.__rcpModalPts = ptsIni;
      pWin.__rcpRenderVertsModal();
    } else {
      pWin.__rcpModalPts = [];
    }
    m.style.display = 'block';
  }

  pWin.__rcpBatchObsDirty = false;

  pWin.__rcpSyncModeloBatchModal = function() {
    const sel = pDoc.getElementById('rcp-b-mod');
    if (!sel) return;
    const mod = sel.value;
    const sp = DATA.catalogo_specs ? DATA.catalogo_specs[mod] : null;
    if (sp) {
      const iP = pDoc.getElementById('rcp-b-pot');
      const iF = pDoc.getElementById('rcp-b-flx');
      const sC = pDoc.getElementById('rcp-b-cor');
      const sT = pDoc.getElementById('rcp-b-ten');
      if (iP) iP.value = Number(sp.potencia_w).toFixed(1);
      if (iF) iF.value = Number(sp.fluxo_lm).toFixed(0);
      if (sC && sp.temp_cor) sC.value = sp.temp_cor;
      if (sT && sp.tensao) sT.value = sp.tensao;
    }
    const gBox = pDoc.getElementById('rcp-b-lin-box');
    const ehLin = Boolean(sp && sp.linear) || /PERFIL|FITA|TRILHO/i.test(mod || '');
    if (gBox) gBox.style.display = ehLin ? 'block' : 'none';
  };

  pWin.__rcpAutoTipoBatchModal = function() {
    const chks = Array.from(pDoc.querySelectorAll('input[name="rcp-b-int-chk"]:checked'));
    const selT = pDoc.getElementById('rcp-b-tlig');
    if (!selT) return;
    const multL = (pWin.__rcpBatchIdsAtual || []).length > 1;
    if (chks.length >= 3) {
      selT.value = multL ? 'Four-Way em Série / Grupo (3+ Interruptores • Múltiplas Luminárias)' : 'Four-Way Simples (3+ Interruptores)';
    } else if (chks.length === 2) {
      selT.value = multL ? 'Three-Way em Série / Grupo (2 Interruptores • Múltiplas Luminárias)' : 'Three-Way Simples (2 Interruptores)';
    } else if (chks.length === 1 && (selT.value.includes('Three-Way') || selT.value.includes('Four-Way'))) {
      selT.value = multL ? 'Simples em Série / Grupo (Múltiplas Luminárias)' : 'Simples (1 Interruptor)';
    }
  };

  pWin.__rcpSalvarLoteModal = function() {
    const ids = (pWin.__rcpBatchIdsAtual || []).slice();
    if (!ids.length) return;
    const chks = Array.from(pDoc.querySelectorAll('input[name="rcp-b-int-chk"]:checked')).map(c => c.value);
    const selMod = pDoc.getElementById('rcp-b-mod');
    const modVal = selMod ? selMod.value : 'Spot Embutido DICROICA 7W';
    const sp = DATA.catalogo_specs && modVal ? DATA.catalogo_specs[modVal] : null;
    const ehLin = Boolean(sp && sp.linear) || /PERFIL|FITA|TRILHO/i.test(modVal || '');
    const inpAx = pDoc.getElementById('rcp-b-ax');
    const inpAy = pDoc.getElementById('rcp-b-ay');
    const chkLig = pDoc.getElementById('rcp-b-apply-lig');
    const chkSer = pDoc.getElementById('rcp-b-serie-auto');
    const chkGeom = pDoc.getElementById('rcp-b-apply-geom');
    const chkObs = pDoc.getElementById('rcp-b-apply-obs');
    enviarBridge({
      action: 'BATCH_EDIT_ILU_RCP',
      ids: ids,
      modelo: modVal,
      linear: ehLin,
      quadro_id: pDoc.getElementById('rcp-b-qdr').value,
      circuito: pDoc.getElementById('rcp-b-circ').value,
      potencia_w: parseFloat(pDoc.getElementById('rcp-b-pot').value) || 7.0,
      fluxo_lm: (function(){ const v = parseFloat(pDoc.getElementById('rcp-b-flx').value); return Number.isFinite(v) && v >= 0 ? v : 560.0; })(),
      temp_cor: pDoc.getElementById('rcp-b-cor').value,
      tensao: pDoc.getElementById('rcp-b-ten').value,
      qtd_no_ponto: parseInt(pDoc.getElementById('rcp-b-qtd').value || '1', 10) || 1,
      comprimento_m: parseFloat(pDoc.getElementById('rcp-b-comp').value) || 1.5,
      aplicar_geom_linear: Boolean(chkGeom && chkGeom.checked),
      formato_perfil: (pDoc.getElementById('rcp-b-fmt') && pDoc.getElementById('rcp-b-fmt').value) || 'Reto',
      lado_a_m: parseFloat((pDoc.getElementById('rcp-b-la') && pDoc.getElementById('rcp-b-la').value) || pDoc.getElementById('rcp-b-comp').value) || 1.5,
      lado_b_m: parseFloat((pDoc.getElementById('rcp-b-lb') && pDoc.getElementById('rcp-b-lb').value) || '1.0') || 1.0,
      espelhar_perfil: Boolean(pDoc.getElementById('rcp-b-esp') && pDoc.getElementById('rcp-b-esp').checked),
      alinhar_x: (inpAx && inpAx.value !== '') ? parseFloat(inpAx.value) : null,
      alinhar_y: (inpAy && inpAy.value !== '') ? parseFloat(inpAy.value) : null,
      altura_z: parseFloat(pDoc.getElementById('rcp-b-z').value) || 2.7,
      rotacao_graus: parseFloat(pDoc.getElementById('rcp-b-rot').value) || 0.0,
      ambiente: pDoc.getElementById('rcp-b-amb').value,
      aplicar_ligacao: Boolean(!chkLig || chkLig.checked),
      tecla_comando: pDoc.getElementById('rcp-b-tecla').value,
      tipo_ligacao: pDoc.getElementById('rcp-b-tlig').value,
      interruptores_ids: chks,
      encadear_serie: Boolean(chkSer && chkSer.checked),
      aplicar_obs: Boolean((chkObs && chkObs.checked) || pWin.__rcpBatchObsDirty),
      trilho_id: (pDoc.getElementById('rcp-b-trilho') && pDoc.getElementById('rcp-b-trilho').value) || '__MANTER__',
      obs: pDoc.getElementById('rcp-b-obs').value,
      ativo: pDoc.getElementById('rcp-b-ativo').checked,
    });
    batchLums = [];
    atualizarBatchRes();
    pWin.__rcpFecharModal();
  };

  pWin.__rcpExcluirLoteModal = function() {
    const ids = (pWin.__rcpBatchIdsAtual || []).slice();
    if (!ids.length) return;
    if (!pWin.confirm(`Excluir permanentemente ${ids.length} luminária(s) selecionada(s) (${ids.join(', ')})?`)) return;
    enviarBridge({ action: 'BATCH_DEL_ILU_RCP', ids: ids });
    batchLums = [];
    atualizarBatchRes();
    pWin.__rcpFecharModal();
  };

  function abrirModalLuminariasLote(ids) {
    const lumsSel = ids.map(id => (DATA.iluminacao || []).find(x => x.id === id)).filter(Boolean);
    if (!lumsSel.length) return;
    pWin.__rcpBatchIdsAtual = lumsSel.map(x => x.id);
    pWin.__rcpBatchObsDirty = false;
    const ref = lumsSel[0];
    const m = garantirModalRcp();
    m.style.width = '560px';
    m.style.borderColor = '#22d3ee';

    const ambsUnicos = Array.from(new Set(lumsSel.map(x => x.ambiente || '')));
    const ambIni = ambsUnicos.length === 1 ? ambsUnicos[0] : '__MANTER__';
    const obsUnicos = Array.from(new Set(lumsSel.map(x => x.obs || '')));
    const obsIni = obsUnicos.length === 1 ? obsUnicos[0] : '';

    const intsChks = (DATA.interruptores || []).map(it => {
      const ck = (ref.interruptores_ids || []).includes(it.id) ? ' checked' : '';
      return `<label style="display:inline-flex;align-items:center;gap:4px;background:#020617;border:1px solid #475569;border-radius:5px;padding:3px 7px;font-size:11px;cursor:pointer;"><input type="checkbox" name="rcp-b-int-chk" value="${esc(it.id)}" onchange="window.__rcpAutoTipoBatchModal()"${ck} /> ${esc(it.id)} (${esc(it.ambiente || it.funcao)})</label>`;
    }).join('') || '<span style="color:#94a3b8;font-size:11px;">Nenhum interruptor cadastrado na planta ainda.</span>';

    const ambOptsHtml = `<option value="__MANTER__"${ambIni === '__MANTER__' ? ' selected' : ''}>(Manter ambiente individual)</option>` + optsHtml([''].concat(DATA.lista_ambs || []), ambIni === '__MANTER__' ? '__NONE__' : ambIni);
    const ehLinRef = (ref.subtipo === 'linear' || ref.linear);
    const listaResumo = lumsSel.map(x => x.id).join(', ');
    const ehSerRef = String(ref.tipo_ligacao || '').includes('Série') || String(ref.tipo_ligacao || '').includes('Grupo') || lumsSel.length > 1;

    m.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #334155;padding-bottom:8px;margin-bottom:8px;">
        <div>
          <div style="font-size:15.5px;font-weight:bold;color:#22d3ee;">🛠️ Editar ${lumsSel.length} Luminária(s) em Lote</div>
          <div style="font-size:10.5px;color:#94a3b8;max-width:480px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;" title="${esc(listaResumo)}">Alvos: ${esc(listaResumo)}</div>
        </div>
        <button onclick="window.__rcpFecharModal()" style="background:transparent;border:none;color:#94a3b8;font-size:19px;cursor:pointer;">✖</button>
      </div>

      <div style="margin-bottom:8px;">
        <label style="display:block;font-size:11px;color:#cbd5e1;margin-bottom:2px;">Modelo (aplicado a todas as ${lumsSel.length} luminárias selecionadas):</label>
        <select id="rcp-b-mod" onchange="window.__rcpSyncModeloBatchModal()" style="width:100%;background:#1e293b;color:#fff;border:1px solid #22d3ee;border-radius:6px;padding:6px;">
          ${optsHtml(DATA.modelos, ref.modelo)}
        </select>
      </div>

      <div style="background:#1e293b;padding:8px 10px;border-radius:8px;margin-bottom:8px;border:1px solid #334155;">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
          <span style="font-size:11px;color:#38bdf8;font-weight:bold;">🔗 Acionamento & Ligação com Interruptores (Lote):</span>
          <label style="font-size:10.5px;color:#fde047;cursor:pointer;"><input id="rcp-b-apply-lig" type="checkbox" checked /> Aplicar ligação ao lote</label>
        </div>
        <div style="display:grid;grid-template-columns:1.6fr 0.6fr;gap:6px;margin-bottom:7px;">
          <div>
            <label style="display:block;font-size:10.5px;color:#cbd5e1;">Tipo de Ligação:</label>
            <select id="rcp-b-tlig" style="width:100%;background:#0f172a;color:#fde047;border:1px solid #38bdf8;border-radius:5px;padding:5px;font-weight:bold;">
              ${optsHtml(DATA.tipos_ligacao, ref.tipo_ligacao)}
            </select>
          </div>
          <div>
            <label style="display:block;font-size:10.5px;color:#cbd5e1;">Tecla (a,b..):</label>
            <input id="rcp-b-tecla" type="text" value="${esc(ref.tecla_comando || '')}" placeholder="auto" style="width:100%;box-sizing:border-box;background:#020617;color:#fff;border:1px solid #475569;border-radius:5px;padding:5px;text-align:center;font-weight:bold;" />
          </div>
        </div>
        <label style="display:block;font-size:10.5px;color:#cbd5e1;margin-bottom:4px;">Interruptores conectados (marque 1 p/ Simples, 2 p/ Three-Way, 3+ p/ Four-Way):</label>
        <div style="display:flex;flex-wrap:wrap;gap:5px;max-height:85px;overflow-y:auto;margin-bottom:5px;">${intsChks}</div>
        <label style="font-size:10.5px;color:#93c5fd;cursor:pointer;"><input id="rcp-b-serie-auto" type="checkbox" ${ehSerRef ? 'checked' : ''} /> Encadear retorno em série automaticamente na ordem selecionada</label>
      </div>

      <div style="display:grid;grid-template-columns:1fr 0.8fr 0.8fr 0.8fr;gap:6px;margin-bottom:8px;">
        <div><label style="display:block;font-size:10.5px;color:#cbd5e1;">Quadro:</label><select id="rcp-b-qdr" style="width:100%;background:#0f172a;color:#fff;border:1px solid #475569;border-radius:5px;padding:5px;">${optsHtml(DATA.quadros, ref.quadro_id)}</select></div>
        <div><label style="display:block;font-size:10.5px;color:#cbd5e1;">Circuito:</label><input id="rcp-b-circ" type="text" value="${esc(ref.circuito)}" style="width:100%;box-sizing:border-box;background:#020617;color:#fde047;border:1px solid #475569;border-radius:5px;padding:5px;text-align:center;font-weight:bold;" /></div>
        <div><label style="display:block;font-size:10.5px;color:#4ade80;">Pot. (W):</label><input id="rcp-b-pot" type="number" step="0.5" value="${Number(ref.potencia_w).toFixed(1)}" style="width:100%;box-sizing:border-box;background:#020617;color:#4ade80;border:1px solid #22c55e;border-radius:5px;padding:5px;text-align:center;font-weight:bold;" /></div>
        <div><label style="display:block;font-size:10.5px;color:#cbd5e1;">Fluxo (lm):</label><input id="rcp-b-flx" type="number" step="50" value="${Number(ref.fluxo_lm).toFixed(0)}" style="width:100%;box-sizing:border-box;background:#020617;color:#fff;border:1px solid #475569;border-radius:5px;padding:5px;text-align:center;" /></div>
      </div>

      <div style="display:grid;grid-template-columns:1.2fr 0.7fr 0.6fr 0.7fr;gap:6px;margin-bottom:8px;">
        <div><label style="display:block;font-size:10.5px;color:#cbd5e1;">Temp. Cor:</label><select id="rcp-b-cor" style="width:100%;background:#0f172a;color:#fff;border:1px solid #475569;border-radius:5px;padding:5px;">${optsHtml(DATA.temp_cores, ref.temp_cor)}</select></div>
        <div><label style="display:block;font-size:10.5px;color:#cbd5e1;">Tensão:</label><select id="rcp-b-ten" style="width:100%;background:#0f172a;color:#fff;border:1px solid #475569;border-radius:5px;padding:5px;">${optsHtml(['Bivolt','127V','220V','12V','24V'], ref.tensao)}</select></div>
        <div><label style="display:block;font-size:10.5px;color:#cbd5e1;">Qtd:</label><input id="rcp-b-qtd" type="number" min="1" max="20" value="${Number(ref.qtd_no_ponto || 1)}" style="width:100%;box-sizing:border-box;background:#020617;color:#fff;border:1px solid #475569;border-radius:5px;padding:5px;text-align:center;" /></div>
        <div><label style="display:block;font-size:10.5px;color:#cbd5e1;">Comp(m):</label><input id="rcp-b-comp" type="number" step="0.1" value="${Number(ref.comprimento_m || 1.5).toFixed(2)}" style="width:100%;box-sizing:border-box;background:#020617;color:#fff;border:1px solid #475569;border-radius:5px;padding:5px;text-align:center;" /></div>
      </div>

      <div id="rcp-b-lin-box" style="background:#172554;padding:7px 9px;border-radius:7px;margin-bottom:8px;border:1px solid #38bdf8;display:${ehLinRef ? 'block' : 'none'};">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:5px;">
          <span style="font-size:11px;color:#fde047;font-weight:bold;">📐 Geometria Linear (Perfis / Fitas LED):</span>
          <label style="font-size:10.5px;color:#93c5fd;cursor:pointer;"><input id="rcp-b-apply-geom" type="checkbox" /> Sobrescrever formato/comprimento de todas</label>
        </div>
        <div style="display:grid;grid-template-columns:1.2fr 0.75fr 0.75fr 0.75fr;gap:6px;align-items:end;">
          <div><label style="display:block;font-size:9.5px;color:#cbd5e1;">Formato:</label><select id="rcp-b-fmt" style="width:100%;background:#0f172a;color:#fde047;border:1px solid #38bdf8;border-radius:4px;padding:3px;font-size:10.5px;">${optsHtml(['Reto','Em L','Em U','Retangular'], ref.formato_perfil || 'Reto')}</select></div>
          <div><label style="display:block;font-size:9.5px;color:#cbd5e1;">Lado A (m):</label><input id="rcp-b-la" type="number" step="0.1" value="${Number(ref.lado_a_m || ref.comprimento_m || 1.5).toFixed(2)}" style="width:100%;box-sizing:border-box;background:#020617;color:#fff;border:1px solid #475569;border-radius:4px;padding:3px;text-align:center;font-size:10.5px;" /></div>
          <div><label style="display:block;font-size:9.5px;color:#cbd5e1;">Lado B (m):</label><input id="rcp-b-lb" type="number" step="0.1" value="${Number(ref.lado_b_m || 1.0).toFixed(2)}" style="width:100%;box-sizing:border-box;background:#020617;color:#fff;border:1px solid #475569;border-radius:4px;padding:3px;text-align:center;font-size:10.5px;" /></div>
          <div style="padding-bottom:2px;"><label style="font-size:10px;color:#cbd5e1;cursor:pointer;"><input id="rcp-b-esp" type="checkbox" ${ref.espelhar_perfil ? 'checked' : ''} /> Espelhar</label></div>
        </div>
      </div>

      <div style="display:grid;grid-template-columns:1fr 1fr 0.8fr 0.8fr;gap:6px;margin-bottom:8px;">
        <div><label style="display:block;font-size:10px;color:#94a3b8;">Alinhar X (vazio=manter):</label><input id="rcp-b-ax" type="number" step="0.01" value="" placeholder="manter X" style="width:100%;box-sizing:border-box;background:#020617;color:#38bdf8;border:1px solid #475569;border-radius:5px;padding:5px;text-align:center;" /></div>
        <div><label style="display:block;font-size:10px;color:#94a3b8;">Alinhar Y (vazio=manter):</label><input id="rcp-b-ay" type="number" step="0.01" value="" placeholder="manter Y" style="width:100%;box-sizing:border-box;background:#020617;color:#4ade80;border:1px solid #475569;border-radius:5px;padding:5px;text-align:center;" /></div>
        <div><label style="display:block;font-size:10.5px;color:#c084fc;">Alt. Z (m):</label><input id="rcp-b-z" type="number" step="0.05" value="${Number(ref.altura_z).toFixed(2)}" style="width:100%;box-sizing:border-box;background:#020617;color:#fff;border:1px solid #a855f7;border-radius:5px;padding:5px;text-align:center;font-weight:bold;" /></div>
        <div><label style="display:block;font-size:10.5px;color:#cbd5e1;">Rot (°):</label><input id="rcp-b-rot" type="number" step="15" value="${Number(ref.rotacao_graus || 0).toFixed(0)}" style="width:100%;box-sizing:border-box;background:#020617;color:#fff;border:1px solid #475569;border-radius:5px;padding:5px;text-align:center;" /></div>
      </div>

      <div style="display:grid;grid-template-columns:1fr 1.4fr;gap:6px;margin-bottom:8px;">
        <div><label style="display:block;font-size:10.5px;color:#cbd5e1;">Ambiente:</label><select id="rcp-b-amb" style="width:100%;background:#0f172a;color:#fff;border:1px solid #475569;border-radius:5px;padding:5px;">${ambOptsHtml}</select></div>
        <div>
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <label style="font-size:10.5px;color:#fde047;">📝 Observação / Ponto de Apoio:</label>
            <label style="font-size:9.5px;color:#94a3b8;cursor:pointer;"><input id="rcp-b-apply-obs" type="checkbox" ${obsUnicos.length === 1 ? 'checked' : ''} /> Aplicar</label>
          </div>
          <input id="rcp-b-obs" type="text" value="${esc(obsIni)}" oninput="window.__rcpBatchObsDirty=true;const c=document.getElementById('rcp-b-apply-obs');if(c)c.checked=true;" placeholder="Digite para aplicar a todas..." style="width:100%;box-sizing:border-box;background:#020617;color:#fff;border:1px solid #ca8a04;border-radius:5px;padding:5px 7px;" />
        </div>
      </div>

      ${(DATA.trilhos_magneticos || []).length > 0 ? `
      <div style="background:#0c2340;padding:7px 9px;border-radius:7px;margin-bottom:8px;border:1px solid #38bdf8;">
        <label style="display:block;font-size:10.5px;color:#38bdf8;font-weight:bold;margin-bottom:4px;">🧲 Ligar todas as luminárias do lote a um Trilho Magnético (herda circuito e interruptores):</label>
        <select id="rcp-b-trilho" style="width:100%;background:#1e293b;color:#fde047;border:1px solid #38bdf8;border-radius:4px;padding:5px;font-size:10.5px;">
          <option value="__MANTER__">(Manter vínculo atual de cada luminária)</option>
          <option value="__NENHUM__">Desconectar de trilho (livre no teto)</option>
          ${(DATA.trilhos_magneticos || []).map(tr => `<option value="${esc(tr.id)}">${esc(tr.id)} — ${esc(tr.montagem)} • ${esc(tr.quadro_id)}/${esc(tr.circuito)} (${Number(tr.comprimento_m).toFixed(2)}m)</option>`).join('')}
        </select>
      </div>` : ''}
      <div style="margin-bottom:10px;font-size:12px;">
        <label style="cursor:pointer;"><input id="rcp-b-ativo" type="checkbox" ${ref.ativo !== false ? 'checked' : ''} /> Pontos ativos na RCP, 3D, Lux e circuitos NBR 5410</label>
      </div>
      <div style="display:flex;gap:7px;">
        <button onclick="window.__rcpSalvarLoteModal()" style="flex:2.2;background:#0284c7;color:#fff;border:none;border-radius:7px;padding:9px;font-weight:bold;cursor:pointer;">💾 Aplicar em Todas (${lumsSel.length} Luminárias)</button>
        <button onclick="window.__rcpExcluirLoteModal()" title="Excluir todas as luminárias selecionadas" style="flex:0.65;background:#991b1b;color:#fff;border:none;border-radius:7px;padding:9px;cursor:pointer;">🗑️</button>
        <button onclick="window.__rcpFecharModal()" style="flex:0.7;background:#475569;color:#fff;border:none;border-radius:7px;padding:9px;cursor:pointer;">Fechar</button>
      </div>
    `;
    m.style.display = 'block';
  }

  let zoomTimer = null;
  svg.addEventListener('wheel', function(e) {
    e.preventDefault();
    const f = e.deltaY < 0 ? 1.16 : 0.86;
    const pt = clientParaMundo(e.clientX, e.clientY);
    const rx = (pt.x - vb.x) / vb.w;
    const ry = (-pt.y - vb.y) / vb.h;
    vb.w /= f; vb.h /= f;
    vb.x = pt.x - rx * vb.w;
    vb.y = -pt.y - ry * vb.h;
    aplicarVB();
    clearTimeout(zoomTimer);
    zoomTimer = setTimeout(desenhar, 70);
  }, { passive: false });

  svg.addEventListener('mousedown', function(e) {
    if (e.button !== 0) return;
    arrastando = true;
    downPt = { x: e.clientX, y: e.clientY };
    downVB = Object.assign({}, vb);
  });

  window.addEventListener('mousemove', function(e) {
    if (modo === 'draw_led' && !arrastando) {
      const rect = svg.getBoundingClientRect();
      if (e.clientX >= rect.left && e.clientX <= rect.right && e.clientY >= rect.top && e.clientY <= rect.bottom) {
        const rawP = clientParaMundo(e.clientX, e.clientY);
        drawCursor = _aplicarOrthoESnap(rawP.x, rawP.y);
        atualizarDrawRes();
        desenhar();
      }
      return;
    }
    if (!arrastando || !downPt || !downVB) return;
    const dx = e.clientX - downPt.x, dy = e.clientY - downPt.y;
    if (Math.hypot(dx, dy) < 4) return;
    const rect = svg.getBoundingClientRect();
    const sc = Math.max(downVB.w / Math.max(1, rect.width), downVB.h / Math.max(1, rect.height));
    vb.x = downVB.x - dx * sc;
    vb.y = downVB.y - dy * sc;
    aplicarVB();
  });

  window.addEventListener('mouseup', function(e) {
    if (!arrastando) return;
    const d = downPt ? Math.hypot(e.clientX - downPt.x, e.clientY - downPt.y) : 99;
    arrastando = false;
    if (d >= 6) return;

    const alvoInt = e.target && e.target.closest ? e.target.closest('[data-int]') : null;
    const alvoIlu = e.target && e.target.closest ? e.target.closest('[data-ilu]') : null;

    if (modo === 'edit') {
      if (alvoInt) {
        const id = alvoInt.getAttribute('data-int');
        const obj = (DATA.interruptores || []).find(x => x.id === id);
        if (obj) abrirModalInterruptor(obj);
      } else if (alvoIlu) {
        const id = alvoIlu.getAttribute('data-ilu');
        const obj = (DATA.iluminacao || []).find(x => x.id === id);
        if (obj) abrirModalLuminaria(obj);
      }
    } else if (modo === 'link') {
      if (alvoInt) {
        const id = alvoInt.getAttribute('data-int');
        if (linkInts.includes(id)) linkInts = linkInts.filter(x => x !== id);
        else linkInts.push(id);
        autoSugerirTipoLinkHud();
        atualizarLinkRes();
        desenhar();
      } else if (alvoIlu) {
        const id = alvoIlu.getAttribute('data-ilu');
        if (linkLums.includes(id)) linkLums = linkLums.filter(x => x !== id);
        else linkLums.push(id);
        autoSugerirTipoLinkHud();
        atualizarLinkRes();
        desenhar();
      }
    } else if (modo === 'add') {
      const rect = svg.getBoundingClientRect();
      if (e.clientX >= rect.left && e.clientX <= rect.right && e.clientY >= rect.top && e.clientY <= rect.bottom) {
        const pt = clientParaMundo(e.clientX, e.clientY);
        const selTrAdd = document.getElementById('rcp-add-trilho');
        enviarBridge({
          action: 'ADD_ILU_RCP',
          modelo: document.getElementById('rcp-add-modelo').value,
          trilho_id: selTrAdd ? selTrAdd.value : '__AUTO__',
          cx: Number(pt.x.toFixed(3)),
          cy: Number(pt.y.toFixed(3)),
        });
      }
    } else if (modo === 'batch_edit') {
      if (alvoIlu) {
        const id = alvoIlu.getAttribute('data-ilu');
        if (batchLums.includes(id)) batchLums = batchLums.filter(x => x !== id);
        else batchLums.push(id);
        atualizarBatchRes();
        desenhar();
      }
    } else if (modo === 'toggle_sw') {
      if (alvoInt) {
        const id = alvoInt.getAttribute('data-int');
        enviarBridge({ action: 'TOGGLE_SWITCH_RCP', interruptor_id: id });
      } else if (alvoIlu) {
        const id = alvoIlu.getAttribute('data-ilu');
        const obj = (DATA.iluminacao || []).find(x => x.id === id);
        if (obj && obj.subtipo === 'trilho_magnetico') {
          enviarBridge({ action: 'TOGGLE_SWITCH_RCP', trilho_id: id });
        } else if (obj && obj.trilho_id) {
          enviarBridge({ action: 'TOGGLE_SWITCH_RCP', trilho_id: obj.trilho_id });
        } else if (obj && obj.interruptores_ids && obj.interruptores_ids.length) {
          enviarBridge({ action: 'TOGGLE_SWITCH_RCP', interruptor_id: obj.interruptores_ids[0], tecla: obj.tecla_comando || '' });
        } else if (obj && obj.tecla_comando) {
          enviarBridge({ action: 'TOGGLE_SWITCH_RCP', tecla: obj.tecla_comando });
        }
      }
    } else if (modo === 'draw_led') {
      const rect = svg.getBoundingClientRect();
      if (e.clientX >= rect.left && e.clientX <= rect.right && e.clientY >= rect.top && e.clientY <= rect.bottom) {
        const rawP = clientParaMundo(e.clientX, e.clientY);
        const pt = _aplicarOrthoESnap(rawP.x, rawP.y);
        if (drawPts.length === 0 || Math.hypot(pt[0] - drawPts[drawPts.length - 1][0], pt[1] - drawPts[drawPts.length - 1][1]) > 0.02) {
          drawPts.push(pt);
          _prefillInputsDraw(pt);
          atualizarDrawRes();
          desenhar();
        }
      }
    }
  });

  svg.addEventListener('dblclick', function(e) {
    if (modo === 'draw_led' && drawPts.length >= 2) {
      e.preventDefault();
      window.rcpConcluirPerfilLed();
    } else if (modo === 'batch_edit' && batchLums.length >= 1) {
      e.preventDefault();
      window.rcpAbrirModalLote();
    }
  });

  if (typeof ResizeObserver !== 'undefined') {
    new ResizeObserver(function(){ desenhar(); }).observe(box);
  }
  desenhar();
})();
</script>
"""


def _serializar_camadas_tetos_rcp_para_svg(dados: dict, cfg: dict | None = None) -> dict:
    """
    Serializa a geometria RCP unificada (`mrcp.gerar_camadas_tetos_rcp_unificado`) para o visor SVG 2D:
      - Todos os tetos, lajes, forros de gesso e variações de altura -> linhas cheias por nível;
      - Gessos escondidos, berços e vigas acima de um forro mais baixo -> linhas tracejadas finas.
    """
    if hasattr(mrcp, "gerar_camadas_tetos_rcp_unificado"):
        cam = mrcp.gerar_camadas_tetos_rcp_unificado(dados, cfg_global=cfg)
    else:
        cam = {"z_min": 2.4, "z_max": 2.9, "tetos_poligonos": [], "lajes_contorno": [], "linhas_baixo": [], "linhas_medio": [], "linhas_alto": [], "linhas_ocultas": []}

    pols_baixo = []
    for gs in _serializar_gessos_para_rcp(dados):
        for ring in (gs.get("poligonos_baixo") or []):
            if isinstance(ring, list) and len(ring) >= 3:
                pols_baixo.append([[round(float(pt[0]), 4), round(float(pt[1]), 4)] for pt in ring])

    def _conv_segs(segs):
        return [
            [[round(float(s[0][0]), 4), round(float(s[0][1]), 4)], [round(float(s[1][0]), 4), round(float(s[1][1]), 4)]]
            for s in (segs or [])
        ]

    return {
        "z_min": round(float(cam.get("z_min", 2.4)), 3),
        "z_max": round(float(cam.get("z_max", 2.9)), 3),
        "tetos_poligonos": cam.get("tetos_poligonos") or [],
        "rotulos_ambientes": cam.get("rotulos_ambientes") or cam.get("tetos_poligonos") or [],
        "lajes_contorno": cam.get("lajes_contorno") or [],
        "poligonos_baixo": pols_baixo,
        "linhas_baixo": _conv_segs(cam.get("linhas_baixo")),
        "linhas_medio": _conv_segs(cam.get("linhas_medio")),
        "linhas_alto": _conv_segs(cam.get("linhas_alto")),
        "linhas_ocultas": _conv_segs(cam.get("linhas_ocultas")),
    }


def _serializar_gessos_para_rcp(dados: dict) -> list[dict]:
    try:
        from motores import motor_gesso_iluminacao as _mgl_r
    except Exception:
        _mgl_r = None
    out = []
    for g in dados.get("gesso_complexo", []) or []:
        if not isinstance(g, dict) or not g.get("ativo", True):
            continue
        item = {
            "cx": float(g.get("cx", 0)),
            "cy": float(g.get("cy", 0)),
            "lx": float(g.get("largura", 2.0)),
            "ly": float(g.get("comprimento", g.get("profundidade", 2.0))),
            "tem_led": bool(g.get("tem_led_indireto", False)),
            "poligonos": [],
            "led_segs": [],
        }
        item["ambiente"] = str(g.get("ambiente") or "").strip()
        if _mgl_r is not None and hasattr(_mgl_r, "obter_linhas_tecnicas_planta_gesso"):
            try:
                lt = _mgl_r.obter_linhas_tecnicas_planta_gesso(g, dados)
                item["linhas_gesso_baixo"] = [[list(s[0]), list(s[1])] for s in (lt.get("linhas_gesso_baixo") or [])]
                item["linhas_gesso_medio"] = [[list(s[0]), list(s[1])] for s in (lt.get("linhas_gesso_medio") or [])]
                item["linhas_gesso_alto"] = [[list(s[0]), list(s[1])] for s in (lt.get("linhas_gesso_alto") or [])]
                item["linhas_projecao"] = [[list(s[0]), list(s[1])] for s in (lt.get("linhas_projecao") or [])]
                item["linhas_corte"] = item["linhas_gesso_baixo"]
                item["poligonos_baixo"] = [[list(pt) for pt in ring] for ring in (lt.get("poligonos_baixo") or [])]
                item["poligonos"] = item["poligonos_baixo"]
                item["led_segs"] = []
            except Exception:
                pass
        out.append(item)
    return out


def renderizar_aba_planta_refletida_teto(dados: dict, cfg: dict, mdxf_mod=None, limpar_cache_fn=None) -> None:
    mrcp.normalizar_campos_rcp_iluminacao(dados)
    cat_specs = mrcp.injetar_modelos_em_catalogo_infra()
    modelos_disp = list(cat_specs.keys())
    interruptores_disp = mrcp.obter_interruptores_planta(dados)
    circuitos_disp = mrcp.listar_circuitos_iluminacao(dados)

    st.subheader("🌟 Planta Baixa Refletida de Teto (RCP) — Iluminação, Gesso & Interruptores")
    st.caption(
        "Paredes e mobiliário em **linhas cinzas discretas** destacando **todos os tetos, lajes, forros de gesso e variações de altura em linhas cheias** "
        "(mais baixo = traço mais forte; mais alto = traço mais fino), **gessos/vigas ocultos acima do forro em tracejado fino**, **luminárias** e **interruptores**. "
        "Clique em **qualquer luminária ou interruptor** no gráfico 2D — ou edite na tabela abaixo — para vincular 1, 2 (Three-Way) ou 3+ (Four-Way) interruptores."
    )

    c1, c2, c3, c4, c5, c6 = st.columns([1.25, 0.85, 0.85, 0.85, 1.0, 1.05])
    ui_rcp = cfg.setdefault("estado_ui", {}).setdefault("rcp", {})

    mapa_ly = (cfg.get("entrada_dxf") or {}).get("mapa_layers") or {}
    layers_ilum_sel = list(mapa_ly.get("iluminacao") or [])
    if st.session_state.get("dxf_bytes") and layers_ilum_sel:
        if c1.button(f"🔄 Ler Luminárias do DXF ({len(layers_ilum_sel)} layer)", type="primary", use_container_width=True, key="btn_rcp_ext_dxf"):
            unid_s = str((cfg.get("entrada_dxf") or {}).get("unidade", "Metros (1.0)"))
            esc_s = 1.0 if "Metros" in unid_s else (0.01 if "Centímetros" in unid_s else 0.001)
            dxf_src_rcp = st.session_state.get("dxf_bytes_raw") or st.session_state.dxf_bytes
            extraidas = mrcp.extrair_iluminacao_dxf(
                dxf_src_rcp, layers_ilum_sel, escala=esc_s,
                ambientes=dados.get("ambientes", []), cfg_global=cfg, mdxf_mod=mdxf_mod,
            )
            mant, nov = mrcp.mesclar_iluminacao_extraida_no_projeto(dados, extraidas)
            st.session_state["versao_editor_ilum"] = st.session_state.get("versao_editor_ilum", 0) + 1
            if callable(limpar_cache_fn):
                limpar_cache_fn()
            st.toast(f"💡 DXF lido: {nov} luminária(s) nova(s) extraída(s) e {mant} mantida(s)!", icon="💡")
            st.rerun()
    else:
        c1.caption("💡 Mapeie a layer **Luminárias / Iluminação** na barra lateral para extrair automaticamente do DXF.")

    tema_esc = c2.toggle("Fundo CAD Escuro", value=bool(ui_rcp.get("tema_escuro", True)), key="rcp_tema_esc")
    mostrar_mob = c3.toggle("Móveis Cinza", value=bool(ui_rcp.get("mostrar_mob", True)), key="rcp_show_mob")
    mostrar_cmd = c4.toggle("Ligações Comandos", value=bool(ui_rcp.get("mostrar_cmd", True)), key="rcp_show_cmd")
    ui_rcp["tema_escuro"] = bool(tema_esc)
    ui_rcp["mostrar_mob"] = bool(mostrar_mob)
    ui_rcp["mostrar_cmd"] = bool(mostrar_cmd)

    c5.download_button(
        "⬇️ Exportar RCP (.DXF)",
        data=mrcp.exportar_planta_refletida_teto_dxf(dados, cfg_global=cfg),
        file_name="PLANTA_REFLETIDA_TETO_RCP.dxf",
        mime="application/dxf",
        use_container_width=True,
        key="dl_rcp_dxf",
    )
    c6.download_button(
        "⬇️ Prancha A3 (.PDF)",
        data=mrcp_pdf.gerar_pdf_a3_rcp_e_comandos(dados, cfg, opcoes_rcp_pdf={"mostrar_mobiliario_cinza": bool(mostrar_mob), "mostrar_comandos": bool(mostrar_cmd)}),
        file_name="PRANCHA_A3_RCP_E_COMANDOS.pdf",
        mime="application/pdf",
        use_container_width=True,
        key="dl_rcp_pdf_a3",
    )

    # Campo ponte oculto para edição interativa 2D
    st.markdown(
        """
        <style>
        div[data-testid="stTextInput"]:has(input[aria-label="BRIDGE_RCP_2D_INPUT"]) {
            opacity:0.01!important; height:1px!important; width:1px!important;
            overflow:hidden!important; position:fixed!important; bottom:0!important; right:0!important; pointer-events:none!important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    st.text_input("BRIDGE_RCP_2D_INPUT", key="bridge_rcp_2d_input", label_visibility="collapsed")

    mob_polys = []
    for m in list(dados.get("moveis", [])) + list(dados.get("humanizacao", [])):
        if not m.get("ativo", True):
            continue
        cx_m, cy_m = float(m.get("cx", 0)), float(m.get("cy", 0))
        lw = float(m.get("largura", 0.6)) * 0.5
        lp = float(m.get("profundidade", 0.6)) * 0.5
        rad = _m.radians(float(m.get("rotacao_graus", 0.0)))
        cr, sr = _m.cos(rad), _m.sin(rad)
        mob_polys.append({"pts": [[round(cx_m + ux * cr - uy * sr, 3), round(cy_m + ux * sr + uy * cr, 3)] for ux, uy in ((-lw, -lp), (lw, -lp), (lw, lp), (-lw, lp))]})

    quadros_disp = [q["id"] for q in dados.get("quadros_eletricos", []) if q.get("ativo", True) and q.get("tipo") != "ENTRADA"] or ["QDG"]
    payload_rcp = {
        "bounds": dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0],
        "tema_escuro": bool(tema_esc),
        "mostrar_mob": bool(mostrar_mob),
        "mostrar_gesso": True,
        "mostrar_comandos": bool(mostrar_cmd),
        "paredes": [{"x1": round(float(w["x1"]), 3), "y1": round(float(w["y1"]), 3), "x2": round(float(w["x2"]), 3), "y2": round(float(w["y2"]), 3)} for w in dados.get("paredes", [])],
        "esquadrias": [
            {"x1": round(float(e["p1_vao"][0]), 3), "y1": round(float(e["p1_vao"][1]), 3), "x2": round(float(e["p2_vao"][0]), 3), "y2": round(float(e["p2_vao"][1]), 3)}
            for e in dados.get("esquadrias", []) if e.get("ativa", True) and e.get("p1_vao") and e.get("p2_vao")
        ],
        "mobiliario": mob_polys,
        "ambientes": [
            {"nome": a["nome"], "cx": round(float(a["cx"]), 3), "cy": round(float(a["cy"]), 3), "tem_gesso": bool(a.get("tem_gesso", True)), "altura_gesso": float(a.get("altura_gesso", 2.70)), "pts": [[round(float(p[0]), 3), round(float(p[1]), 3)] for p in (a.get("poligono") or [])]}
            for a in dados.get("ambientes", [])
        ],
        "camadas_tetos_rcp": _serializar_camadas_tetos_rcp_para_svg(dados, cfg),
        "gesso_complexo": _serializar_gessos_para_rcp(dados),
        "interruptores": interruptores_disp,
        "iluminacao": [il for il in dados.get("iluminacao", []) if il.get("ativo", True)],
        "circuitos": circuitos_disp,
        "trilhos_magneticos": mrcp.listar_trilhos_magneticos(dados),
        "modelos": modelos_disp,
        "catalogo_specs": {k: {"potencia_w": float(v.get("potencia_w", 10)), "fluxo_lm": float(v.get("fluxo_lm", 800)), "temp_cor": str(v.get("temp_cor", "3000K (Branco Quente)")), "tensao": str(v.get("tensao", "Bivolt")), "linear": bool(v.get("linear", False))} for k, v in cat_specs.items()},
        "tipos_ligacao": mrcp.OPCOES_TIPO_LIGACAO_ILUM,
        "formatos_perfil": mrcp.OPCOES_FORMATO_PERFIL_LED,
        "temp_cores": mrcp.OPCOES_TEMP_COR_RCP,
        "quadros": quadros_disp,
        "lista_ambs": [a["nome"] for a in dados.get("ambientes", [])],
        "cores_teclas": mrcp.CORES_TECLAS_RCP,
    }

    opts_tlig = "".join(f'<option value="{t}">{t}</option>' for t in mrcp.OPCOES_TIPO_LIGACAO_ILUM)
    opts_mods = "".join(f'<option value="{m}">{m}</option>' for m in modelos_disp)
    _tr_add_list = mrcp.listar_trilhos_magneticos(dados)
    opts_trilhos_add = (
        '<option value="__AUTO__">🧲 Trilho: Auto-encaixe ao clicar perto</option>'
        + "".join(
            f'<option value="{t["id"]}">🧲 Ligar ao Trilho {t["id"]} ({t["montagem"]} • {t["quadro_id"]}/{t["circuito"]}'
            + (f' • Int:{",".join(t["interruptores_ids"])}' if t.get("interruptores_ids") else '')
            + ')</option>'
            for t in _tr_add_list
        )
        + '<option value="__NENHUM__">Livre no teto (sem trilho)</option>'
    )
    opts_quadros_link = '<option value="">⚡ Quadro (manter atual)</option>' + "".join(
        f'<option value="{q}">⚡ Quadro: {q}</option>' for q in quadros_disp
    )
    opts_mods_link = '<option value="">💡 Luminária (manter modelo atual)</option>' + "".join(
        f'<option value="{m}">💡 {m}</option>' for m in modelos_disp
    )
    opts_cor_link = '<option value="">🌡️ Cor K (manter)</option>' + "".join(
        f'<option value="{c}">🌡️ {c}</option>' for c in mrcp.OPCOES_TEMP_COR_RCP
    )
    mods_led = [m for m in modelos_disp if bool(cat_specs[m].get("linear", False)) or any(k in m.upper() for k in ("PERFIL", "FITA", "TRILHO MAGN"))] or modelos_disp
    opts_mods_led = "".join(f'<option value="{m}">{m}</option>' for m in mods_led)
    opts_circs = '<option value="">+ Selecionar Circuito inteiro...</option>' + "".join(
        f'<option value="{c["circuito_chave"]}">{c["circuito_chave"]} ({len(c["luminarias"])} lum.)</option>'
        for c in circuitos_disp
    )
    ambs_com_lum = sorted({str(il.get("ambiente") or "") for il in dados.get("iluminacao", []) if il.get("ativo", True) and il.get("ambiente")})
    opts_ambs_batch = '<option value="">+ Selecionar Ambiente inteiro...</option>' + "".join(
        f'<option value="{a}">🏠 {a}</option>' for a in ambs_com_lum
    )
    html_rcp = (
        _TEMPLATE_HTML_RCP
        .replace("__BG_OUT__", "#0b1220" if tema_esc else "#f8fafc")
        .replace("__TXT_OUT__", "#f8fafc" if tema_esc else "#0f172a")
        .replace("__OPTS_TIPO_LIG__", opts_tlig)
        .replace("__OPTS_CIRCS__", opts_circs)
        .replace("__OPTS_MODELOS__", opts_mods)
        .replace("__OPTS_TRILHOS_ADD__", opts_trilhos_add)
        .replace("__OPTS_MODELOS_LED__", opts_mods_led)
        .replace("__OPTS_QUADROS_LINK__", opts_quadros_link)
        .replace("__OPTS_MODELOS_LINK__", opts_mods_link)
        .replace("__OPTS_COR_LINK__", opts_cor_link)
        .replace("__OPTS_AMBS_BATCH__", opts_ambs_batch)
        .replace("__JSON_RCP__", _safe_json(payload_rcp))
    )
    components.html(html_rcp, height=730)

    try:
        from motores import motor_integracao_ambientes as _mint_rcp_ui
        n_int_rcp = len(_mint_rcp_ui.garantir_integracoes_fisicas(dados))
        with st.expander(f"🔗 Unir / Integrar Ambientes Fisicamente — Mesmo Teto Contínuo ({n_int_rcp} manual(is))", expanded=False):
            _mint_rcp_ui.renderizar_ui_integracao_ambientes(st, dados, cfg, prefixo_key="rcp_int", limpar_cache_fn=limpar_cache_fn)
    except Exception:
        pass

    # ==========================================================================
    # TRILHOS MAGNÉTICOS ELETRIFICADOS (EMBUTIR / SOBREPOR — SEM EMISSÃO DE LUZ)
    # ==========================================================================
    trilhos_mag_at = mrcp.listar_trilhos_magneticos(dados)
    perfis_conv_disp = [
        il for il in dados.get("iluminacao", [])
        if il.get("ativo", True) and il.get("subtipo") == "linear" and not mrcp.eh_trilho_magnetico(il)
    ]
    with st.expander(
        f"🧲 Trilhos Magnéticos Eletrificados (Sobrepor / Embutir — Sem Emissão) & Luminárias no Trilho ({len(trilhos_mag_at)} trilho(s))",
        expanded=False,
    ):
        st.caption(
            "Transforme linhas interpretadas como **Perfil LED** em **Trilho Magnético Eletrificado (Embutir ou Sobrepor)**. "
            "O trilho **não emite luz (0 W / 0 lm)** na simulação de Lux nem na carga elétrica — apenas as luminárias posicionadas seguindo o trilho emitem luz. "
            "Você também pode clicar em **➕ Inserir Luminária** no mapa acima perto de qualquer trilho para encaixe magnético automático."
        )
        if perfis_conv_disp:
            st.markdown("**1. Transformar Perfil LED existente em Trilho Magnético (Embutir / Sobrepor):**")
            ct1, ct2, ct3 = st.columns([1.8, 0.9, 1.0])
            ops_conv = [f"{p['id']} — {p.get('ambiente') or 'Geral'} ({p.get('formato_perfil') or 'Reto'} • {float(p.get('comprimento_m', 1.5)):.2f}m)" for p in perfis_conv_disp]
            idx_conv = ct1.selectbox("Perfil LED a transformar:", range(len(perfis_conv_disp)), format_func=lambda k: ops_conv[k], key="rcp_sel_conv_trilho")
            mont_conv = ct2.selectbox("Instalação:", ["Embutir", "Sobrepor"], key="rcp_sel_mont_trilho")
            if ct3.button("🧲 Transformar em Trilho", type="primary", use_container_width=True, key="btn_conv_trilho_mag"):
                ok_c, msg_c = mrcp.converter_para_trilho_magnetico(dados, perfis_conv_disp[idx_conv]["id"], montagem=mont_conv)
                if ok_c:
                    st.session_state["versao_editor_ilum"] = st.session_state.get("versao_editor_ilum", 0) + 1
                    if callable(limpar_cache_fn):
                        limpar_cache_fn()
                    st.toast(msg_c, icon="🧲")
                    st.rerun()

        if trilhos_mag_at:
            st.markdown("**2. Posicionar ou Encaixar Luminárias Seguindo o Trilho Magnético:**")
            ops_tr = [f"{t['id']} — {t['montagem']} ({t['comprimento_m']:.2f}m • {t['ambiente'] or 'Geral'} • {len(t['luminarias_ids'])} lum.)" for t in trilhos_mag_at]
            idx_tr_s = st.selectbox("Trilho Magnético alvo:", range(len(trilhos_mag_at)), format_func=lambda k: ops_tr[k], key="rcp_sel_trilho_alvo")
            tr_sel = trilhos_mag_at[idx_tr_s]
            mods_lum_tr = [m for m in modelos_disp if not mrcp.eh_modelo_trilho_magnetico(m)]
            idx_def_spot = mods_lum_tr.index("Spot Magnético p/ Trilho 48V 7W") if "Spot Magnético p/ Trilho 48V 7W" in mods_lum_tr else 0

            ca1, ca2, ca3, ca4 = st.columns([1.8, 0.7, 0.8, 1.1])
            mod_ins_tr = ca1.selectbox("Luminária a inserir no trilho:", mods_lum_tr, index=idx_def_spot, key="rcp_sel_mod_no_trilho")
            qtd_ins_tr = ca2.number_input("Qtd.:", min_value=1, max_value=24, value=3, step=1, key="rcp_num_qtd_no_trilho")
            marg_ins_tr = ca3.number_input("Margem (m):", min_value=0.0, max_value=2.0, value=0.25, step=0.05, format="%.2f", key="rcp_num_marg_no_trilho")
            if ca4.button("🧲 Distribuir no Trilho", type="primary", use_container_width=True, key="btn_dist_lums_trilho"):
                ok_d, msg_d = mrcp.inserir_luminarias_no_trilho(dados, tr_sel["id"], modelo=mod_ins_tr, qtd=int(qtd_ins_tr), margem_m=float(marg_ins_tr))
                if ok_d:
                    st.session_state["versao_editor_ilum"] = st.session_state.get("versao_editor_ilum", 0) + 1
                    if callable(limpar_cache_fn):
                        limpar_cache_fn()
                    st.toast(msg_d, icon="🧲")
                    st.rerun()

            lums_encaixaveis = [x for x in dados.get("iluminacao", []) if x.get("ativo", True) and not mrcp.eh_trilho_magnetico(x) and not x.get("linear")]
            if lums_encaixaveis:
                ce1, ce2, ce3 = st.columns([1.6, 1.1, 1.0])
                ops_le = [f"{x['id']} — {x.get('modelo', '')[:26]} ({x.get('ambiente') or 'Geral'})" for x in lums_encaixaveis]
                idx_le = ce1.selectbox("Mover / Deslizar luminária existente no trilho:", range(len(lums_encaixaveis)), format_func=lambda k: ops_le[k], key="rcp_sel_lum_slide")
                lum_e = lums_encaixaveis[idx_le]
                dist_pad = float(lum_e.get("trilho_dist_m") or (tr_sel["comprimento_m"] * 0.5))
                dist_sl = ce2.slider("Posição ao longo do trilho s (m):", 0.0, max(0.2, float(tr_sel["comprimento_m"])), min(max(0.0, dist_pad), max(0.2, float(tr_sel["comprimento_m"]))), 0.05, key=f"rcp_sld_tr_{tr_sel['id']}_{lum_e['id']}")
                if ce3.button("📍 Ligar ao Trilho em s (m)", use_container_width=True, key="btn_slide_lum_trilho"):
                    ok_s, msg_s = mrcp.encaixar_luminaria_em_trilho(dados, lum_e["id"], tr_sel["id"], dist_m=float(dist_sl))
                    if ok_s:
                        st.session_state["versao_editor_ilum"] = st.session_state.get("versao_editor_ilum", 0) + 1
                        if callable(limpar_cache_fn):
                            limpar_cache_fn()
                        st.toast(msg_s, icon="🧲")
                        st.rerun()

            st.markdown("**3. Circuito, Interruptores & Acionamento (Ligar / Desligar Trilhos):**")
            df_tr_info = pd.DataFrame([
                {
                    "Trilho": t["id"],
                    "Montagem": t["montagem"],
                    "Ambiente": t["ambiente"] or "Geral",
                    "Quadro / Circ.": f"{t['quadro_id']}/{t['circuito']}",
                    "Tecla": t.get("tecla_comando") or "—",
                    "Interruptores": ", ".join(t.get("interruptores_ids") or []) or "—",
                    "Luminárias": ", ".join(t.get("luminarias_ids") or []) or "Nenhuma",
                    "Pot. Total (W)": f"{t.get('potencia_total_w', 0.0):.1f} W",
                    "Estado": "💡 Ligado" if t.get("ligada", True) else "🌑 Desligado",
                }
                for t in trilhos_mag_at
            ])
            st.dataframe(df_tr_info, use_container_width=True, hide_index=True)

            cols_tr_btn = st.columns(min(4, max(1, len(trilhos_mag_at))))
            for idx_tb, t_it in enumerate(trilhos_mag_at):
                est_t = bool(t_it.get("ligada", True))
                lbl_tb = f"{'🌑 Desligar' if est_t else '💡 Ligar'} {t_it['id']} ({t_it['qtd_luminarias']} lum.)"
                if cols_tr_btn[idx_tb % len(cols_tr_btn)].button(lbl_tb, use_container_width=True, key=f"btn_tog_tr_{t_it['id']}"):
                    ok_tg, msg_tg, _ = mrcp.acionar_interruptor_rcp(dados, trilho_id=t_it["id"])
                    if ok_tg:
                        st.session_state["versao_editor_ilum"] = st.session_state.get("versao_editor_ilum", 0) + 1
                        if callable(limpar_cache_fn):
                            limpar_cache_fn()
                        st.toast(msg_tg, icon="🔘")
                        st.rerun()

        # Controle rápido por Interruptor (aciona trilhos + luminárias vinculados)
        ints_com_cmd = []
        for sw_i in interruptores_disp:
            lums_sw = [x for x in dados.get("iluminacao", []) if x.get("ativo", True) and sw_i["id"] in (x.get("interruptores_ids") or [])]
            if lums_sw:
                n_on_sw = sum(1 for x in lums_sw if x.get("ligada", True))
                ints_com_cmd.append((sw_i, lums_sw, n_on_sw > 0))
        if ints_com_cmd:
            st.markdown("**4. Acionar Interruptores da Planta (Liga / Desliga Trilhos & Luminárias Conectados):**")
            c_sw_all = st.columns(min(4, len(ints_com_cmd) + 2))
            for idx_sb, (sw_i, lums_sw, est_sw) in enumerate(ints_com_cmd):
                n_tr_sw = sum(1 for x in lums_sw if mrcp.eh_trilho_magnetico(x))
                n_lm_sw = len(lums_sw) - n_tr_sw
                lbl_sb = f"{'💡' if est_sw else '🌑'} {sw_i['id']} ({n_tr_sw}T+{n_lm_sw}L)" if n_tr_sw else f"{'💡' if est_sw else '🌑'} {sw_i['id']} ({n_lm_sw}L)"
                if c_sw_all[idx_sb % len(c_sw_all)].button(lbl_sb, use_container_width=True, key=f"btn_rcp_sw_tog_{sw_i['id']}"):
                    ok_ts, msg_ts, _ = mrcp.acionar_interruptor_rcp(dados, interruptor_id=sw_i["id"])
                    if ok_ts:
                        st.session_state["versao_editor_ilum"] = st.session_state.get("versao_editor_ilum", 0) + 1
                        if callable(limpar_cache_fn):
                            limpar_cache_fn()
                        st.toast(msg_ts, icon="🔘")
                        st.rerun()

    # ==========================================================================
    # AJUSTE EXATO DE EIXOS (X, Y) DAS PONTAS DOS PERFIS & FITAS LED (INICIAL -> FINAL)
    # ==========================================================================
    perfis_led_ativos = [
        il for il in dados.get("iluminacao", [])
        if il.get("ativo", True) and (il.get("subtipo") == "linear" or il.get("linear"))
    ]
    b_proj = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]
    with st.expander(
        f"📐 Ajuste Exato de Eixos (X, Y) — Pontas dos Perfis & Fitas LED ({len(perfis_led_ativos)} perfil(is) ativo(s))",
        expanded=False,
    ):
        st.caption(
            f"Referência geral do projeto: **X ∈ `[{float(b_proj[0]):.4f}, {float(b_proj[2]):.4f}] m`** | "
            f"**Y ∈ `[{float(b_proj[1]):.4f}, {float(b_proj[3]):.4f}] m`**. "
            "Edite as coordenadas exatas `(X, Y)` de cada ponta (Inicial, Cantos e Final) ou adicione novas linhas para formar L, U ou Retângulos."
        )
        if perfis_led_ativos:
            op_perfis_lbl = [
                f"{p['id']} — {p.get('ambiente') or 'Geral'} ({p.get('formato_perfil') or 'Reto'} • {float(p.get('comprimento_m', 1.5)):.2f}m)"
                for p in perfis_led_ativos
            ]
            idx_pf_sel = st.selectbox(
                "Selecione o Perfil / Fita LED para ajustar os eixos (X, Y) das pontas:",
                options=range(len(perfis_led_ativos)),
                format_func=lambda idx: op_perfis_lbl[idx],
                key="rcp_sel_perfil_xy_ed",
            )
            pf_sel = perfis_led_ativos[idx_pf_sel]
            amb_pf = next((a for a in dados.get("ambientes", []) if a.get("nome") == pf_sel.get("ambiente")), None)
            if amb_pf and amb_pf.get("bounds"):
                ab = amb_pf["bounds"]
                st.info(
                    f"📏 Limites das paredes de **{amb_pf['nome']}**: "
                    f"**X ∈ `[{float(ab[0]):.4f}, {float(ab[2]):.4f}] m`** (Larg `{float(ab[2]) - float(ab[0]):.3f}m`) • "
                    f"**Y ∈ `[{float(ab[1]):.4f}, {float(ab[3]):.4f}] m`** (Comp `{float(ab[3]) - float(ab[1]):.3f}m`)"
                )

            verts_pf = mrcp.obter_vertices_perfil_led(pf_sel)
            n_vp = len(verts_pf)
            df_vp = pd.DataFrame([
                {
                    "Ponta": "P1 (Inicial)" if iv == 0 else (f"P{iv + 1} (Final)" if iv == n_vp - 1 else f"P{iv + 1} (Canto)"),
                    "X (m)": float(pt[0]),
                    "Y (m)": float(pt[1]),
                }
                for iv, pt in enumerate(verts_pf)
            ])
            ver_il_xy = st.session_state.get("versao_editor_ilum", 0)
            ed_vp = st.data_editor(
                df_vp,
                num_rows="dynamic",
                use_container_width=True,
                hide_index=True,
                key=f"ed_rcp_led_xy_{pf_sel['id']}_v{ver_il_xy}",
                column_config={
                    "Ponta": st.column_config.TextColumn("Ponta / Vértice", disabled=True),
                    "X (m)": st.column_config.NumberColumn("Eixo X (m)", step=0.001, format="%.4f", required=True),
                    "Y (m)": st.column_config.NumberColumn("Eixo Y (m)", step=0.001, format="%.4f", required=True),
                },
            )
            c_xy1, c_xy2 = st.columns([1.0, 1.4])
            fech_pf_ed = c_xy1.checkbox(
                "Fechar Polígono (ex.: sanca retangular fechada)",
                value=bool(pf_sel.get("fechado", False)),
                key=f"chk_rcp_led_fech_{pf_sel['id']}_v{ver_il_xy}",
            )
            if c_xy2.button("💾 Aplicar Coordenadas Exatas (X, Y) neste Perfil LED", type="primary", use_container_width=True, key=f"btn_rcp_apply_xy_{pf_sel['id']}"):
                novos_pts_xy = []
                for _, r_vp in ed_vp.iterrows():
                    vx, vy = r_vp.get("X (m)"), r_vp.get("Y (m)")
                    if pd.notna(vx) and pd.notna(vy):
                        novos_pts_xy.append([float(vx), float(vy)])
                ok_xy, msg_xy = mrcp.atualizar_vertices_perfil_led(dados, pf_sel["id"], novos_pts_xy, fechado=fech_pf_ed)
                if ok_xy:
                    st.session_state["versao_editor_ilum"] = st.session_state.get("versao_editor_ilum", 0) + 1
                    if callable(limpar_cache_fn):
                        limpar_cache_fn()
                    st.toast(msg_xy, icon="📐")
                    st.rerun()
                else:
                    st.warning(msg_xy)
        else:
            st.caption("Nenhum perfil/fita LED cadastrado ainda. Use **📐 Desenhar Perfil LED (L/U/Ret.)** na planta acima para criar o primeiro.")

    # ==========================================================================
    # PAINEL RÁPIDO MULTI-INTERRUPTOR + TABELA INTERATIVA EDITÁVEL
    # ==========================================================================
    st.divider()
    # ==========================================================================
    # EDITOR INDIVIDUAL DE INTERRUPTORES POR CAIXA (4x2 / 4x4 — MÚLTIPLOS QUADROS & TIPOS)
    # ==========================================================================
    with st.expander(
        f"🎛️ Editar Interruptores Individuais por Caixa 4x2 / 4x4 — Quadro de Luz & Ligação por Tecla ({len(interruptores_disp)} caixa(s))",
        expanded=False,
    ):
        if interruptores_disp:
            op_cx_lbl = [
                f"{sw['id']} ({sw['caixa']} • {sw['n_teclas']}T) — {sw['ambiente'] or sw['funcao']}"
                for sw in interruptores_disp
            ]
            idx_cx = st.selectbox(
                "Selecione a caixa elétrica com interruptor(es):",
                options=range(len(interruptores_disp)),
                format_func=lambda idx: op_cx_lbl[idx],
                key="rcp_sel_caixa_multi_int",
            )
            sw_sel = interruptores_disp[idx_cx]
            el_ref = next((x for x in dados.get("eletrica", []) if x["id"] == sw_sel["id"]), None)
            slots_atual = mrcp.obter_teclas_config_caixa(dados, el_ref) if el_ref else list(sw_sel.get("teclas_config") or [])
            ver_sw_ed = st.session_state.get("versao_editor_ele", 0) + st.session_state.get("versao_editor_ilum", 0)

            c_nt1, c_nt2 = st.columns([1.0, 2.0])
            qtd_teclas_cx = c_nt1.number_input(
                "Qtd. de Interruptores nesta Caixa:",
                min_value=1,
                max_value=12,
                value=len(slots_atual),
                step=1,
                key=f"rcp_num_teclas_{sw_sel['id']}_v{ver_sw_ed}",
            )
            c_nt2.caption(
                f"Cada aba abaixo configura **1 interruptor individual** dentro da caixa **{sw_sel['id']}**, "
                "permitindo escolher **Quadro de Luz**, **Circuito**, **Tecla**, **Tipo de Ligação** "
                "(Simples, Simples em Série, Three-Way Simples/Série, Four-Way Simples/Série), **Parceiros** e **Luminárias**."
            )

            while len(slots_atual) < int(qtd_teclas_cx):
                slots_atual.append({
                    "slot": len(slots_atual) + 1,
                    "quadro_id": quadros_disp[0],
                    "circuito": "IL01",
                    "tecla": "",
                    "tipo_ligacao": mrcp.OPCOES_TIPO_LIGACAO_ILUM[0],
                    "parceiros_ids": [],
                    "luminarias_ids": [],
                })
            slots_atual = slots_atual[: int(qtd_teclas_cx)]

            outros_ints_opts = {
                f"{o['id']} ({o['ambiente'] or o['funcao']})": o["id"]
                for o in interruptores_disp
                if o["id"] != sw_sel["id"]
            }
            id_para_outro_lbl = {v: k for k, v in outros_ints_opts.items()}
            lums_opts_cx = {
                f"{il['id']} ({il.get('quadro_id', 'QDG')}/{il.get('circuito', 'IL01')} • {il.get('ambiente') or 'Geral'})": il["id"]
                for il in dados.get("iluminacao", [])
                if il.get("ativo", True)
            }
            id_para_lum_lbl = {v: k for k, v in lums_opts_cx.items()}

            tabs_sw = st.tabs([
                f"🔘 Interruptor {sl['slot']}" + (f" [{sl['tecla']}]" if sl.get("tecla") else "") + f" ({sl['quadro_id']}/{sl['circuito']})"
                for sl in slots_atual
            ])
            slots_editados_ui = []
            for idx_sl, tab_sl in enumerate(tabs_sw):
                sl = slots_atual[idx_sl]
                kp = f"rcp_cx_{sw_sel['id']}_s{idx_sl + 1}_v{ver_sw_ed}"
                with tab_sl:
                    r1, r2, r3, r4 = st.columns([1.0, 0.8, 0.6, 1.8])
                    q_opts_sl = list(dict.fromkeys(quadros_disp + ([sl["quadro_id"]] if sl.get("quadro_id") else [])))
                    q_sl = r1.selectbox(
                        "Quadro de Luz (Origem):",
                        options=q_opts_sl,
                        index=q_opts_sl.index(sl["quadro_id"]) if sl.get("quadro_id") in q_opts_sl else 0,
                        key=f"{kp}_qdr",
                    )
                    c_sl = r2.text_input("Circuito:", value=str(sl.get("circuito") or "IL01"), key=f"{kp}_circ")
                    t_sl = r3.text_input("Tecla:", value=str(sl.get("tecla") or ""), placeholder="auto", key=f"{kp}_tecla")
                    tl_norm_sl = mrcp.normalizar_tipo_ligacao_rcp(sl.get("tipo_ligacao", ""))
                    tl_sl = r4.selectbox(
                        "Tipo de Ligação (Individual):",
                        options=mrcp.OPCOES_TIPO_LIGACAO_ILUM,
                        index=mrcp.OPCOES_TIPO_LIGACAO_ILUM.index(tl_norm_sl) if tl_norm_sl in mrcp.OPCOES_TIPO_LIGACAO_ILUM else 0,
                        key=f"{kp}_tlig",
                    )
                    r5, r6 = st.columns([1.0, 1.5])
                    parcs_def = [id_para_outro_lbl[x] for x in (sl.get("parceiros_ids") or []) if x in id_para_outro_lbl]
                    parcs_sel = r5.multiselect(
                        "Parceiros (Three-Way: +1 | Four-Way: +2 ou mais):",
                        options=list(outros_ints_opts.keys()),
                        default=parcs_def,
                        key=f"{kp}_parcs",
                    )
                    lums_def = [id_para_lum_lbl[x] for x in (sl.get("luminarias_ids") or []) if x in id_para_lum_lbl]
                    lums_sel = r6.multiselect(
                        "Luminárias comandadas por este Interruptor:",
                        options=list(lums_opts_cx.keys()),
                        default=lums_def,
                        key=f"{kp}_lums",
                    )
                    slots_editados_ui.append({
                        "slot": idx_sl + 1,
                        "quadro_id": q_sl,
                        "circuito": c_sl.strip().upper() or "IL01",
                        "tecla": t_sl.strip(),
                        "tipo_ligacao": tl_sl,
                        "parceiros_ids": [outros_ints_opts[x] for x in parcs_sel if x in outros_ints_opts],
                        "luminarias_ids": [lums_opts_cx[x] for x in lums_sel if x in lums_opts_cx],
                    })

            if st.button(f"💾 Salvar Todos os {len(slots_editados_ui)} Interruptor(es) da Caixa {sw_sel['id']}", type="primary", use_container_width=True, key=f"btn_save_cx_multi_{sw_sel['id']}"):
                ok_cx, msg_cx = mrcp.salvar_teclas_caixa_interruptor(
                    dados, sw_sel["id"], slots_editados_ui, n_teclas_manual=int(qtd_teclas_cx)
                )
                if ok_cx:
                    st.session_state["versao_editor_ilum"] = st.session_state.get("versao_editor_ilum", 0) + 1
                    st.session_state["versao_editor_ele"] = st.session_state.get("versao_editor_ele", 0) + 1
                    if callable(limpar_cache_fn):
                        limpar_cache_fn()
                    st.toast(msg_cx, icon="🔴")
                    st.rerun()
                else:
                    st.warning(msg_cx)
        else:
            st.caption("Nenhuma caixa elétrica com interruptor detectada na planta.")

    st.markdown("#### 🔗 Quadro Interativo de Comandos & Ligações (Simples, Série, Three-Way e Four-Way)")

    ilums_ativas = [il for il in dados.get("iluminacao", []) if il.get("ativo", True)]
    if not ilums_ativas:
        st.info("Nenhuma luminária cadastrada ainda. Use **➕ Inserir Luminária** na planta acima ou leia diretamente das layers de iluminação do DXF.")
        return

    # Mapeamento legível de interruptores: "EL105 (Lavanderia — 2T)" <-> "EL105"
    lbl_para_int = {}
    int_para_lbl = {}
    for it in interruptores_disp:
        lbl = f"{it['id']} ({it['ambiente'] or it['funcao']})"
        lbl_para_int[lbl] = it["id"]
        int_para_lbl[it["id"]] = lbl
    op_int_labels = ["—"] + list(lbl_para_int.keys())

    # 1) Barra rápida para vincular 1, 2, 3, 4+ interruptores a um Circuito inteiro ou a várias luminárias
    with st.expander("⚡ Vincular 1 ou Mais Interruptores a um Circuito / Grupo de Luminárias (Multi-Seleção)", expanded=True):
        c_lk1, c_lk2, c_lk3, c_lk4 = st.columns([1.4, 1.4, 1.2, 0.7])
        op_alvos_circ = [f"CIRCUITO {c['circuito_chave']} ({', '.join(c['luminarias'])})" for c in circuitos_disp]
        mapa_circ_lums = {f"CIRCUITO {c['circuito_chave']} ({', '.join(c['luminarias'])})": c["luminarias"] for c in circuitos_disp}
        op_alvos_ind = [f"{il['id']} ({il.get('quadro_id', 'QDG')}/{il.get('circuito', 'IL01')} • {il.get('ambiente') or 'Geral'})" for il in ilums_ativas]
        mapa_ind_lums = {f"{il['id']} ({il.get('quadro_id', 'QDG')}/{il.get('circuito', 'IL01')} • {il.get('ambiente') or 'Geral'})": [il["id"]] for il in ilums_ativas}

        alvos_sel = c_lk1.multiselect(
            "Circuitos ou Luminárias a comandar:",
            options=op_alvos_circ + op_alvos_ind,
            key="rcp_ms_alvos_lig",
        )
        ints_sel_lbl = c_lk2.multiselect(
            "Interruptores (escolha 1=Simples, 2=Three-Way, 3+=Four-Way):",
            options=list(lbl_para_int.keys()),
            key="rcp_ms_ints_lig",
        )
        mult_alvos_ms = len(alvos_sel) > 1 or any("CIRCUITO " in str(x) for x in alvos_sel)
        if len(ints_sel_lbl) >= 3:
            idx_t_auto = 5 if mult_alvos_ms else 4
        elif len(ints_sel_lbl) == 2:
            idx_t_auto = 3 if mult_alvos_ms else 2
        else:
            idx_t_auto = 1 if mult_alvos_ms else 0
        tipo_lig_ms = c_lk3.selectbox(
            "Tipo de Ligação:",
            options=mrcp.OPCOES_TIPO_LIGACAO_ILUM,
            index=idx_t_auto,
            key="rcp_sel_tipo_ms",
        )
        tecla_ms = c_lk4.text_input("Tecla (ex: a)", value="", placeholder="auto", key="rcp_txt_tecla_ms")

        c_lk5, c_lk6, c_lk7, c_lk8, c_lk9, c_lk10 = st.columns([0.90, 0.65, 1.40, 0.78, 1.05, 0.82])
        quadro_ms_sel = c_lk5.selectbox(
            "Quadro de Luz:",
            options=["(Manter quadro atual)"] + quadros_disp,
            key="rcp_sel_quadro_ms",
        )
        circ_ms_cod = c_lk6.text_input(
            "Circuito:",
            value="",
            placeholder="manter",
            key="rcp_txt_circ_ms",
        )
        mod_ms_sel = c_lk7.selectbox(
            "Modelo de Luminária (lote):",
            options=["(Manter modelo atual)"] + modelos_disp,
            key="rcp_sel_modelo_ms",
        )
        pot_ms_val = c_lk8.number_input(
            "Pot. W (0=manter):",
            min_value=0.0,
            max_value=5000.0,
            value=0.0,
            step=0.5,
            format="%.1f",
            key="rcp_num_pot_ms",
        )
        cor_ms_sel = c_lk9.selectbox(
            "Temp. Cor (K):",
            options=["(Manter cor atual)"] + mrcp.OPCOES_TEMP_COR_RCP,
            key="rcp_sel_cor_ms",
        )
        z_ms_val = c_lk10.number_input(
            "Alt. Z m (0=manter):",
            min_value=0.0,
            max_value=30.0,
            value=0.0,
            step=0.05,
            format="%.2f",
            key="rcp_num_z_ms",
        )

        if st.button("💾 Aplicar Ligação ao Circuito / Luminárias", type="primary", use_container_width=True, key="btn_rcp_apply_ms"):
            lums_dest = []
            for a_s in alvos_sel:
                lums_dest.extend(mapa_circ_lums.get(a_s) or mapa_ind_lums.get(a_s) or [])
            ints_ids_dest = [lbl_para_int[x] for x in ints_sel_lbl if x in lbl_para_int]
            ok_lk, msg_lk = mrcp.aplicar_ligacao_grupo_luminarias(
                dados,
                lums_dest,
                ints_ids_dest,
                tipo_lig_ms,
                tecla_comando=tecla_ms,
                quadro_id=None if quadro_ms_sel.startswith("(") else quadro_ms_sel,
                circuito=circ_ms_cod.strip().upper() or None,
                modelo_luminaria=None if mod_ms_sel.startswith("(") else mod_ms_sel,
                potencia_w=float(pot_ms_val) if float(pot_ms_val) > 0.0 else None,
                temp_cor=None if cor_ms_sel.startswith("(") else cor_ms_sel,
                altura_z=float(z_ms_val) if float(z_ms_val) > 0.0 else None,
            )
            if ok_lk:
                st.session_state["versao_editor_ilum"] = st.session_state.get("versao_editor_ilum", 0) + 1
                st.session_state["versao_editor_ele"] = st.session_state.get("versao_editor_ele", 0) + 1
                if callable(limpar_cache_fn):
                    limpar_cache_fn()
                st.toast(msg_lk, icon="🔗")
                st.rerun()
            else:
                st.warning(msg_lk)

    # 2) Tabela Interativa (st.data_editor) — permite clicar direto nas colunas de Interruptor 1, 2 (3-Way), 3 (4-Way) e 4 (4-Way+)!
    modo_tab = st.radio(
        "Visualizar / Editar tabela agrupada por:",
        ["Por Tecla / Grupo", "Por Circuito (Quadro/Circuito)", "Por Luminária Individual"],
        horizontal=True,
        key="rcp_modo_tabela",
    )

    linhas_ed = []
    grupos_lums_map: list[list[str]] = []

    if modo_tab == "Por Circuito (Quadro/Circuito)":
        for c in circuitos_disp:
            lums_c = [il for il in ilums_ativas if il["id"] in c["luminarias"]]
            ref = lums_c[0]
            ints_c = c["interruptores"]
            linhas_ed.append({
                "grupo_chave": c["circuito_chave"],
                "tecla": ", ".join(c["teclas"]) if c["teclas"] else "",
                "tipo_ligacao": ref.get("tipo_ligacao", mrcp.OPCOES_TIPO_LIGACAO_ILUM[0]),
                "int_1": int_para_lbl.get(ints_c[0], "—") if len(ints_c) > 0 else "—",
                "int_2": int_para_lbl.get(ints_c[1], "—") if len(ints_c) > 1 else "—",
                "int_3": int_para_lbl.get(ints_c[2], "—") if len(ints_c) > 2 else "—",
                "int_4": int_para_lbl.get(ints_c[3], "—") if len(ints_c) > 3 else "—",
                "luminarias": ", ".join(c["luminarias"]),
                "pot_w": c["pot_w"],
            })
            grupos_lums_map.append(list(c["luminarias"]))
    elif modo_tab == "Por Luminária Individual":
        for il in ilums_ativas:
            ints_l = il.get("interruptores_ids") or []
            p_il = round(float(il.get("potencia_w", 7.0)) * (float(il.get("comprimento_m", 1.5)) if il.get("linear") else float(il.get("qtd_no_ponto", 1))), 1)
            linhas_ed.append({
                "grupo_chave": f"{il.get('quadro_id', 'QDG')}/{il.get('circuito', 'IL01')}",
                "tecla": str(il.get("tecla_comando") or ""),
                "tipo_ligacao": il.get("tipo_ligacao", mrcp.OPCOES_TIPO_LIGACAO_ILUM[0]),
                "int_1": int_para_lbl.get(ints_l[0], "—") if len(ints_l) > 0 else "—",
                "int_2": int_para_lbl.get(ints_l[1], "—") if len(ints_l) > 1 else "—",
                "int_3": int_para_lbl.get(ints_l[2], "—") if len(ints_l) > 2 else "—",
                "int_4": int_para_lbl.get(ints_l[3], "—") if len(ints_l) > 3 else "—",
                "luminarias": il["id"],
                "pot_w": p_il,
            })
            grupos_lums_map.append([il["id"]])
    else:
        tab_lig = mrcp.resumir_ligacoes_rcp(dados)
        for row_t in tab_lig:
            lums_ids = [x.strip() for x in str(row_t["Luminárias"]).split(",") if x.strip()]
            ints_ids = [x.strip() for x in str(row_t["Interruptores"]).split(",") if x.strip() and x.strip() != "—"]
            tc_raw = str(row_t["Tecla / Grupo"])
            tc_clean = "" if (tc_raw.startswith("(") and tc_raw.endswith(")")) else tc_raw
            linhas_ed.append({
                "grupo_chave": row_t["Quadro / Circ."],
                "tecla": tc_clean,
                "tipo_ligacao": row_t["Tipo de Ligação"],
                "int_1": int_para_lbl.get(ints_ids[0], "—") if len(ints_ids) > 0 else "—",
                "int_2": int_para_lbl.get(ints_ids[1], "—") if len(ints_ids) > 1 else "—",
                "int_3": int_para_lbl.get(ints_ids[2], "—") if len(ints_ids) > 2 else "—",
                "int_4": int_para_lbl.get(ints_ids[3], "—") if len(ints_ids) > 3 else "—",
                "luminarias": row_t["Luminárias"],
                "pot_w": float(row_t["Pot. Grupo (W)"]),
            })
            grupos_lums_map.append(lums_ids)

    df_ed_rcp = pd.DataFrame(linhas_ed)
    ver_ilum = st.session_state.get("versao_editor_ilum", 0)
    ed_rcp = st.data_editor(
        df_ed_rcp,
        use_container_width=True,
        hide_index=True,
        key=f"ed_rcp_ligacoes_{modo_tab}_v{ver_ilum}",
        column_config={
            "grupo_chave": st.column_config.TextColumn("Quadro / Circ.", disabled=True),
            "tecla": st.column_config.TextColumn("Tecla", help="Ex.: a, b, c... (agrupa luminárias no mesmo acionamento)"),
            "tipo_ligacao": st.column_config.SelectboxColumn("Tipo de Ligação", options=mrcp.OPCOES_TIPO_LIGACAO_ILUM),
            "int_1": st.column_config.SelectboxColumn("Int. 1 (Principal)", options=op_int_labels),
            "int_2": st.column_config.SelectboxColumn("Int. 2 (Three-Way)", options=op_int_labels),
            "int_3": st.column_config.SelectboxColumn("Int. 3 (Four-Way)", options=op_int_labels),
            "int_4": st.column_config.SelectboxColumn("Int. 4 (Four-Way+)", options=op_int_labels),
            "luminarias": st.column_config.TextColumn("Luminárias", disabled=True),
            "pot_w": st.column_config.NumberColumn("Pot. (W)", disabled=True, format="%.1f"),
        },
    )

    houve_mud_tab = False
    for idx_r, row_nv in ed_rcp.iterrows():
        row_ant = linhas_ed[idx_r]
        if any(str(row_nv[k]) != str(row_ant[k]) for k in ("tecla", "tipo_ligacao", "int_1", "int_2", "int_3", "int_4")):
            novos_ints = []
            for ck in ("int_1", "int_2", "int_3", "int_4"):
                v_lbl = str(row_nv[ck] or "—")
                if v_lbl in lbl_para_int and lbl_para_int[v_lbl] not in novos_ints:
                    novos_ints.append(lbl_para_int[v_lbl])
            tipo_nv = str(row_nv["tipo_ligacao"])
            # Auto-ajusta tipo quando o usuário adiciona 2º ou 3º interruptor na tabela!
            if tipo_nv == str(row_ant["tipo_ligacao"]):
                mult_l_r = len(grupos_lums_map[idx_r]) > 1 or ("Série" in tipo_nv)
                if len(novos_ints) >= 3 and "Four-Way" not in tipo_nv:
                    tipo_nv = mrcp.OPCOES_TIPO_LIGACAO_ILUM[5] if mult_l_r else mrcp.OPCOES_TIPO_LIGACAO_ILUM[4]
                elif len(novos_ints) == 2 and "Three-Way" not in tipo_nv:
                    tipo_nv = mrcp.OPCOES_TIPO_LIGACAO_ILUM[3] if mult_l_r else mrcp.OPCOES_TIPO_LIGACAO_ILUM[2]
            mrcp.aplicar_ligacao_grupo_luminarias(
                dados,
                grupos_lums_map[idx_r],
                novos_ints,
                tipo_nv,
                tecla_comando=str(row_nv["tecla"] or "").strip(),
            )
            houve_mud_tab = True

    if houve_mud_tab:
        st.session_state["versao_editor_ilum"] = st.session_state.get("versao_editor_ilum", 0) + 1
        st.session_state["versao_editor_ele"] = st.session_state.get("versao_editor_ele", 0) + 1
        if callable(limpar_cache_fn):
            limpar_cache_fn()
        st.toast("🔗 Ligação atualizada na tabela e refletida no gráfico 2D!", icon="🔗")
        st.rerun()

    # 3) Resumo técnico de conferência NBR 5410 (somente leitura) logo abaixo
    with st.expander("📋 Conferência Técnica NBR 5410 (Fiação & Validação 3-Way / 4-Way)", expanded=False):
        tab_conf = mrcp.resumir_ligacoes_rcp(dados)
        if tab_conf:
            st.dataframe(pd.DataFrame(tab_conf), use_container_width=True, hide_index=True)
