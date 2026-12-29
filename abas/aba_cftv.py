"""
Aba de Sistema de Monitoramento de Câmeras de Segurança (CFTV):
- Inserção interativa de blocos de câmeras direcionadas (Bullet, Dome, PTZ 360°, Wi-Fi)
  com cones de campo de visão (FOV) e alcance em metros;
- Conexão Cabeada (interligada automaticamente à Caixa 4x2 específica do CFTV e à Tomada dedicada)
  ou Wi-Fi (Sem Fio);
- Lista de materiais CFTV, cálculo de metragem de cabos + potência elétrica e exportação .DXF.
"""

import json
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from motores import motor_cftv as mcftv


def _safe_json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")


_TEMPLATE_HTML_CFTV = r"""
<style>
  #cftv-wrap { font-family: sans-serif; border-radius: 10px; overflow: hidden; border: 1px solid #334155; background: #0b1220; color: #f8fafc; }
  #cftv-bar { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; padding: 7px 10px; background: #0f172a; border-bottom: 1px solid #334155; font-size: 12px; }
  .cf-btn { background: #1e293b; color: #f8fafc; border: 1px solid #475569; border-radius: 6px; padding: 4px 9px; font-size: 11.5px; cursor: pointer; font-weight: 600; }
  .cf-btn.ativo { background: #0284c7; border-color: #38bdf8; color: #fff; }
  .cf-btn.add-on { background: #059669; border-color: #34d399; color: #fff; }
  .cf-btn.cx-on { background: #9333ea; border-color: #c084fc; color: #fff; }
  #cftv-add-hud { display: none; flex-wrap: wrap; align-items: center; gap: 6px; padding: 6px 10px; background: #064e3b; border-bottom: 1px solid #10b981; font-size: 11.5px; color: #d1fae5; }
  #cftv-svg-box { position: relative; width: 100%; height: 550px; overflow: hidden; cursor: grab; user-select: none; }
  #cftv-status { padding: 4px 10px; background: #0f172a; border-top: 1px solid #334155; font-size: 11px; color: #94a3b8; display: flex; justify-content: space-between; }
</style>
<div id="cftv-wrap">
  <div id="cftv-bar">
    <button id="cf-m-edit" class="cf-btn ativo" onclick="cfSetModo('edit')">✏️ Editar Câmera (Clique)</button>
    <button id="cf-m-add" class="cf-btn" onclick="cfSetModo('add')">➕ Inserir Câmera no Clique</button>
    <button id="cf-m-central" class="cf-btn" onclick="cfSetModo('central')">📦 Posicionar Caixa 4x2 CFTV</button>
    <span style="flex:1;"></span>
    <button class="cf-btn" onclick="cfZoom(1.22)">🔍+</button>
    <button class="cf-btn" onclick="cfZoom(0.82)">🔍-</button>
    <button class="cf-btn" onclick="cfResetView()">⌖ Enquadrar</button>
  </div>
  <div id="cftv-add-hud">
    <b>➕ Clique no mapa p/ inserir:</b>
    <select id="cf-add-mod" style="background:#0f172a;color:#fff;border:1px solid #34d399;border-radius:5px;padding:3px 6px;font-size:11.5px;">__OPTS_MODS__</select>
    <select id="cf-add-con" style="background:#0f172a;color:#4ade80;border:1px solid #34d399;border-radius:5px;padding:3px 6px;font-size:11.5px;font-weight:bold;">__OPTS_CONS__</select>
    <span>Dir (°):</span>
    <input id="cf-add-dir" type="number" value="0" step="45" style="width:60px;background:#020617;color:#fde047;border:1px solid #475569;border-radius:5px;padding:3px;text-align:center;font-weight:bold;" />
  </div>
  <div id="cftv-svg-box"><svg id="cftv-svg" width="100%" height="100%"></svg></div>
  <div id="cftv-status">
    <span id="cf-st-txt">📹 Clique em qualquer câmera para girar direção, ajustar FOV ou trocar Cabeada × Wi-Fi.</span>
    <span>🟢 Verde = Cabeada (ligada à Caixa 4x2 + Tomada) • 🟣 Roxo = Wi-Fi</span>
  </div>
</div>
<script>
(function() {
  const DATA = __JSON_CFTV__;
  const pWin = window.parent;
  const pDoc = pWin.document;
  const svg = document.getElementById('cftv-svg');
  const box = document.getElementById('cftv-svg-box');
  const stTxt = document.getElementById('cf-st-txt');

  const b = DATA.bounds || [0, 0, 10, 8];
  const pad = Math.max(1.8, Math.max(b[2] - b[0], b[3] - b[1]) * 0.16);
  const baseVB = { x: b[0] - pad, y: -(b[3] + pad), w: Math.max(3, (b[2] - b[0]) + 2 * pad), h: Math.max(3, (b[3] - b[1]) + 2 * pad) };
  let vb = Object.assign({}, baseVB);
  let modo = 'edit';
  let drag = false, downPt = null, downVB = null;

  function esc(s) { return String(s || '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }
  function sx(x) { return Number(x); }
  function sy(y) { return -Number(y); }
  function uPx() { return Math.max(vb.w, vb.h) / 900.0; }
  function aplicarVB() { svg.setAttribute('viewBox', `${vb.x.toFixed(4)} ${vb.y.toFixed(4)} ${vb.w.toFixed(4)} ${vb.h.toFixed(4)}`); }

  function clientParaMundo(cx, cy) {
    const rect = svg.getBoundingClientRect();
    const sc = Math.max(vb.w / Math.max(1, rect.width), vb.h / Math.max(1, rect.height));
    const offX = (rect.width - vb.w / sc) * 0.5, offY = (rect.height - vb.h / sc) * 0.5;
    return { x: vb.x + (cx - rect.left - offX) * sc, y: -(vb.y + (cy - rect.top - offY) * sc) };
  }

  function enviarBridge(obj) {
    const inp = pDoc.querySelector('input[aria-label="BRIDGE_CFTV_2D_INPUT"]');
    if (!inp) { stTxt.textContent = '🔴 Ponte BRIDGE_CFTV_2D_INPUT não encontrada.'; return; }
    obj.ts = Date.now();
    const setter = Object.getOwnPropertyDescriptor(pWin.HTMLInputElement.prototype, 'value').set;
    inp.focus();
    setter.call(inp, JSON.stringify(obj));
    inp.dispatchEvent(new pWin.Event('input', { bubbles: true }));
    inp.dispatchEvent(new pWin.Event('change', { bubbles: true }));
    inp.dispatchEvent(new pWin.KeyboardEvent('keydown', { key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true }));
    inp.blur();
  }

  window.cfSetModo = function(m) {
    modo = m;
    document.getElementById('cf-m-edit').className = 'cf-btn' + (m === 'edit' ? ' ativo' : '');
    document.getElementById('cf-m-add').className = 'cf-btn' + (m === 'add' ? ' add-on' : '');
    document.getElementById('cf-m-central').className = 'cf-btn' + (m === 'central' ? ' cx-on' : '');
    document.getElementById('cftv-add-hud').style.display = m === 'add' ? 'flex' : 'none';
    box.style.cursor = m === 'edit' ? 'grab' : 'crosshair';
    if (m === 'central') stTxt.textContent = '📦 Clique no local desejado da planta para posicionar a Caixa 4x2 dedicada do CFTV.';
  };
  window.cfZoom = function(f) {
    const cx = vb.x + vb.w*0.5, cy = vb.y + vb.h*0.5;
    vb.w /= f; vb.h /= f; vb.x = cx - vb.w*0.5; vb.y = cy - vb.h*0.5; aplicarVB();
  };
  window.cfResetView = function() { vb = Object.assign({}, baseVB); aplicarVB(); };

  function conePath(x, y, dirDeg, fovDeg, alc) {
    const alcVis = Math.min(9.0, Math.max(1.8, Number(alc || 15) * 0.42));
    if (fovDeg >= 355) return '';
    const a1 = (dirDeg - fovDeg * 0.5) * Math.PI / 180;
    const a2 = (dirDeg + fovDeg * 0.5) * Math.PI / 180;
    const pts = [`M ${sx(x).toFixed(3)} ${sy(y).toFixed(3)}`];
    for (let k = 0; k <= 14; k++) {
      const ak = a1 + (a2 - a1) * (k / 14);
      pts.push(`L ${sx(x + alcVis * Math.cos(ak)).toFixed(3)} ${sy(y + alcVis * Math.sin(ak)).toFixed(3)}`);
    }
    pts.push('Z');
    return pts.join(' ');
  }

  function desenhar() {
    const u = uPx();
    const p = [];

    // 1. Base cinza arquitetônica
    for (const w of (DATA.paredes || [])) {
      p.push(`<line x1="${sx(w.x1)}" y1="${sy(w.y1)}" x2="${sx(w.x2)}" y2="${sy(w.y2)}" stroke="rgba(148,163,184,0.42)" stroke-width="${(1.4*u).toFixed(4)}" />`);
    }
    for (const a of (DATA.ambientes || [])) {
      p.push(`<text x="${sx(a.cx)}" y="${sy(a.cy)}" fill="rgba(203,213,225,0.55)" font-size="${(9.5*u).toFixed(4)}" text-anchor="middle">${esc(a.nome)}</text>`);
    }

    // 2. Cabos das câmeras cabeadas -> Caixa 4x2 CFTV -> Tomada específica
    for (const rt of (DATA.rotas_cabos || [])) {
      const pts = rt.pts_2d.map(pt => `${sx(pt[0]).toFixed(3)},${sy(pt[1]).toFixed(3)}`).join(' ');
      p.push(`<polyline points="${pts}" fill="none" stroke="#10b981" stroke-width="${(2.2*u).toFixed(4)}" stroke-dasharray="${(6*u).toFixed(4)} ${(3*u).toFixed(4)}" opacity="0.9" />`);
    }
    if (DATA.rota_tomada) {
      const ptsT = DATA.rota_tomada.pts_2d.map(pt => `${sx(pt[0]).toFixed(3)},${sy(pt[1]).toFixed(3)}`).join(' ');
      p.push(`<polyline points="${ptsT}" fill="none" stroke="#f59e0b" stroke-width="${(2.6*u).toFixed(4)}" />`);
    }

    // 3. Caixa 4x2 Dedicada CFTV & Tomada Específica
    const cxP = DATA.caixa_pos || [2, 2, 1.8];
    p.push(`<rect x="${sx(cxP[0]) - 9*u}" y="${sy(cxP[1]) - 7*u}" width="${18*u}" height="${14*u}" rx="${2*u}" fill="#7e22ce" stroke="#e9d5ff" stroke-width="${(2.0*u).toFixed(4)}" />`);
    p.push(`<text x="${sx(cxP[0])}" y="${sy(cxP[1]) - 11*u}" fill="#e9d5ff" font-size="${(8.8*u).toFixed(4)}" font-weight="bold" text-anchor="middle">📦 Caixa 4x2 CFTV</text>`);

    if (DATA.tomada_el) {
      const tm = DATA.tomada_el;
      p.push(`<circle cx="${sx(tm.x)}" cy="${sy(tm.y)}" r="${7*u}" fill="#dc2626" stroke="#fde047" stroke-width="${(2.0*u).toFixed(4)}" />`);
      p.push(`<text x="${sx(tm.x)}" y="${sy(tm.y) + 15*u}" fill="#fde047" font-size="${(8.5*u).toFixed(4)}" font-weight="bold" text-anchor="middle">🔌 ${esc(tm.id)} (${Number(DATA.pot_tomada || 0).toFixed(0)}W)</text>`);
    }

    // 4. Câmeras com cone de visão FOV + direção
    for (const cm of (DATA.cameras || [])) {
      const ehCab = String(cm.conexao || '').toUpperCase().includes('CABEAD');
      const corP = ehCab ? '#10b981' : '#a855f7';
      const corFill = ehCab ? 'rgba(16,185,129,0.16)' : 'rgba(168,85,247,0.16)';
      const dPath = conePath(cm.cx, cm.cy, cm.direcao_graus, cm.fov_graus, cm.alcance_m);
      if (dPath) {
        p.push(`<path d="${dPath}" fill="${corFill}" stroke="${corP}" stroke-opacity="0.55" stroke-width="${(1.1*u).toFixed(4)}" />`);
      } else {
        p.push(`<circle cx="${sx(cm.cx)}" cy="${sy(cm.cy)}" r="${Math.min(5, cm.alcance_m*0.3)}" fill="${corFill}" stroke="${corP}" stroke-dasharray="${(4*u).toFixed(4)} ${(3*u).toFixed(4)}" />`);
      }

      const rot = -Number(cm.direcao_graus || 0);
      p.push(`<g data-cam="${esc(cm.id)}" transform="translate(${sx(cm.cx).toFixed(3)},${sy(cm.cy).toFixed(3)})" style="cursor:pointer;">`);
      p.push(`<g transform="rotate(${rot})">`);
      p.push(`<rect x="${(-8*u).toFixed(3)}" y="${(-5*u).toFixed(3)}" width="${(16*u).toFixed(3)}" height="${(10*u).toFixed(3)}" rx="${(2*u).toFixed(3)}" fill="${corP}" stroke="#ffffff" stroke-width="${(1.8*u).toFixed(4)}" />`);
      p.push(`<polygon points="${(8*u).toFixed(3)},${(-4*u).toFixed(3)} ${(14*u).toFixed(3)},${(-6*u).toFixed(3)} ${(14*u).toFixed(3)},${(6*u).toFixed(3)} ${(8*u).toFixed(3)},${(4*u).toFixed(3)}" fill="#fde047" />`);
      p.push(`</g>`);
      p.push(`<text x="${(12*u).toFixed(3)}" y="${(-8*u).toFixed(3)}" fill="#f8fafc" font-size="${(9.0*u).toFixed(4)}" font-weight="bold">${esc(cm.id)} (${ehCab ? 'CAB' : 'Wi-Fi'})</text>`);
      p.push(`</g>`);
    }

    svg.innerHTML = p.join('');
    aplicarVB();
  }

  function garantirModalCf() {
    let m = pDoc.getElementById('gv-modal-cftv-2d');
    if (!m) {
      m = pDoc.createElement('div');
      m.id = 'gv-modal-cftv-2d';
      m.style.cssText = 'display:none;position:fixed;top:50%;left:50%;transform:translate(-50%,-50%);width:460px;max-width:94vw;max-height:90vh;overflow-y:auto;background:#0f172a;color:#f8fafc;border:2px solid #10b981;border-radius:12px;padding:16px 18px;z-index:999999;box-shadow:0 24px 60px rgba(0,0,0,0.82);font-family:sans-serif;font-size:12.5px;';
      pDoc.body.appendChild(m);
    }
    return m;
  }

  pWin.__cfFechar = function() { const m = pDoc.getElementById('gv-modal-cftv-2d'); if (m) m.style.display = 'none'; };
  pWin.__cfSetDir = function(v) { const el = pDoc.getElementById('cf-m-dir'); if (el) el.value = String(((v % 360) + 360) % 360); };
  pWin.__cfRotDir = function(d) {
    const el = pDoc.getElementById('cf-m-dir');
    if (!el) return;
    const cur = parseFloat(el.value || '0') || 0;
    el.value = String((((cur + d) % 360) + 360) % 360);
  };
  pWin.__cfSalvarCam = function(cid) {
    enviarBridge({
      action: 'EDIT_CAM_CFTV',
      id: cid,
      modelo: pDoc.getElementById('cf-m-mod').value,
      conexao: pDoc.getElementById('cf-m-con').value,
      direcao_graus: parseFloat(pDoc.getElementById('cf-m-dir').value) || 0,
      fov_graus: parseFloat(pDoc.getElementById('cf-m-fov').value) || 95,
      alcance_m: parseFloat(pDoc.getElementById('cf-m-alc').value) || 20,
      altura_z: parseFloat(pDoc.getElementById('cf-m-z').value) || 2.65,
      cx: parseFloat(pDoc.getElementById('cf-m-cx').value) || 2.0,
      cy: parseFloat(pDoc.getElementById('cf-m-cy').value) || 2.0,
      ambiente: pDoc.getElementById('cf-m-amb').value,
      obs: pDoc.getElementById('cf-m-obs').value,
      ativo: pDoc.getElementById('cf-m-ativo').checked,
    });
    pWin.__cfFechar();
  };
  pWin.__cfExcluirCam = function(cid) { enviarBridge({ action: 'DEL_CAM_CFTV', id: cid }); pWin.__cfFechar(); };

  function optsHtml(lista, atual) {
    const arr = (lista || []).slice();
    if (atual && !arr.includes(atual)) arr.unshift(atual);
    return arr.map(v => `<option value="${esc(v)}"${v === atual ? ' selected' : ''}>${esc(v)}</option>`).join('');
  }

  function abrirModalCam(cm) {
    const m = garantirModalCf();
    m.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #334155;padding-bottom:8px;margin-bottom:10px;">
        <span style="font-size:15.5px;font-weight:bold;color:#10b981;">📹 Editar ${esc(cm.id)} — Câmera CFTV</span>
        <button onclick="window.__cfFechar()" style="background:transparent;border:none;color:#94a3b8;font-size:19px;cursor:pointer;">✖</button>
      </div>
      <div style="margin-bottom:8px;">
        <label style="display:block;font-size:11px;color:#cbd5e1;">Modelo de Câmera:</label>
        <select id="cf-m-mod" style="width:100%;background:#1e293b;color:#fff;border:1px solid #10b981;border-radius:6px;padding:6px;">${optsHtml(DATA.modelos, cm.modelo)}</select>
      </div>
      <div style="margin-bottom:8px;">
        <label style="display:block;font-size:11px;color:#fde047;">Tipo de Conexão (Cabeada interliga à Caixa 4x2 CFTV + Tomada):</label>
        <select id="cf-m-con" style="width:100%;background:#1e293b;color:#4ade80;border:1px solid #38bdf8;border-radius:6px;padding:6px;font-weight:bold;">${optsHtml(DATA.conexoes, cm.conexao)}</select>
      </div>
      <div style="background:#1e293b;padding:8px 10px;border-radius:8px;margin-bottom:8px;">
        <label style="display:block;font-size:11px;color:#38bdf8;font-weight:bold;margin-bottom:4px;">🧭 Direção da Câmera (0°=Leste, 90°=Norte, 180°=Oeste, 270°=Sul):</label>
        <div style="display:flex;gap:5px;margin-bottom:5px;">
          <button onclick="window.__cfRotDir(-15)" style="background:#334155;color:#fff;border:none;border-radius:5px;padding:5px 10px;cursor:pointer;font-weight:bold;">-15°</button>
          <input id="cf-m-dir" type="number" step="5" value="${Number(cm.direcao_graus || 0).toFixed(0)}" style="flex:1;background:#020617;color:#fde047;border:1px solid #38bdf8;border-radius:5px;padding:5px;text-align:center;font-weight:bold;" />
          <button onclick="window.__cfRotDir(15)" style="background:#334155;color:#fff;border:none;border-radius:5px;padding:5px 10px;cursor:pointer;font-weight:bold;">+15°</button>
          <button onclick="window.__cfRotDir(90)" style="background:#0284c7;color:#fff;border:none;border-radius:5px;padding:5px 10px;cursor:pointer;font-weight:bold;">+90°</button>
        </div>
        <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:4px;">
          <button onclick="window.__cfSetDir(90)" style="background:#0f172a;color:#cbd5e1;border:1px solid #475569;border-radius:4px;padding:3px;font-size:10.5px;cursor:pointer;">Norte 90°</button>
          <button onclick="window.__cfSetDir(270)" style="background:#0f172a;color:#cbd5e1;border:1px solid #475569;border-radius:4px;padding:3px;font-size:10.5px;cursor:pointer;">Sul 270°</button>
          <button onclick="window.__cfSetDir(0)" style="background:#0f172a;color:#cbd5e1;border:1px solid #475569;border-radius:4px;padding:3px;font-size:10.5px;cursor:pointer;">Leste 0°</button>
          <button onclick="window.__cfSetDir(180)" style="background:#0f172a;color:#cbd5e1;border:1px solid #475569;border-radius:4px;padding:3px;font-size:10.5px;cursor:pointer;">Oeste 180°</button>
        </div>
      </div>
      <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:6px;margin-bottom:8px;">
        <div><label style="display:block;font-size:10.5px;color:#cbd5e1;">FOV (°):</label><input id="cf-m-fov" type="number" step="5" value="${Number(cm.fov_graus || 95).toFixed(0)}" style="width:100%;box-sizing:border-box;background:#020617;color:#fff;border:1px solid #475569;border-radius:5px;padding:5px;text-align:center;" /></div>
        <div><label style="display:block;font-size:10.5px;color:#cbd5e1;">Alcance (m):</label><input id="cf-m-alc" type="number" step="1" value="${Number(cm.alcance_m || 20).toFixed(0)}" style="width:100%;box-sizing:border-box;background:#020617;color:#fff;border:1px solid #475569;border-radius:5px;padding:5px;text-align:center;" /></div>
        <div><label style="display:block;font-size:10.5px;color:#cbd5e1;">Alt. Z (m):</label><input id="cf-m-z" type="number" step="0.1" value="${Number(cm.altura_z || 2.65).toFixed(2)}" style="width:100%;box-sizing:border-box;background:#020617;color:#fff;border:1px solid #475569;border-radius:5px;padding:5px;text-align:center;" /></div>
      </div>
      <div style="display:grid;grid-template-columns:1fr 1fr 1.2fr;gap:6px;margin-bottom:8px;">
        <div><label style="display:block;font-size:10.5px;color:#cbd5e1;">X (m):</label><input id="cf-m-cx" type="number" step="0.05" value="${Number(cm.cx).toFixed(3)}" style="width:100%;box-sizing:border-box;background:#020617;color:#fff;border:1px solid #475569;border-radius:5px;padding:5px;text-align:center;" /></div>
        <div><label style="display:block;font-size:10.5px;color:#cbd5e1;">Y (m):</label><input id="cf-m-cy" type="number" step="0.05" value="${Number(cm.cy).toFixed(3)}" style="width:100%;box-sizing:border-box;background:#020617;color:#fff;border:1px solid #475569;border-radius:5px;padding:5px;text-align:center;" /></div>
        <div><label style="display:block;font-size:10.5px;color:#cbd5e1;">Local:</label><input id="cf-m-amb" type="text" value="${esc(cm.ambiente || '')}" style="width:100%;box-sizing:border-box;background:#020617;color:#fff;border:1px solid #475569;border-radius:5px;padding:5px;" /></div>
      </div>
      <input id="cf-m-obs" type="text" value="${esc(cm.obs || '')}" placeholder="📝 Área vigiada (ex: Portão garagem, Corredor lateral...)" style="width:100%;box-sizing:border-box;background:#020617;color:#fff;border:1px solid #10b981;border-radius:6px;padding:6px 8px;margin-bottom:8px;" />
      <div style="margin-bottom:10px;"><label style="cursor:pointer;"><input id="cf-m-ativo" type="checkbox" ${cm.ativo !== false ? 'checked' : ''} /> Câmera ativa no CFTV, cabos e 3D</label></div>
      <div style="display:flex;gap:7px;">
        <button onclick="window.__cfSalvarCam('${esc(cm.id)}')" style="flex:2;background:#059669;color:#fff;border:none;border-radius:7px;padding:9px;font-weight:bold;cursor:pointer;">💾 Salvar Câmera</button>
        <button onclick="window.__cfExcluirCam('${esc(cm.id)}')" style="flex:0.7;background:#991b1b;color:#fff;border:none;border-radius:7px;padding:9px;cursor:pointer;">🗑️</button>
        <button onclick="window.__cfFechar()" style="flex:0.7;background:#475569;color:#fff;border:none;border-radius:7px;padding:9px;cursor:pointer;">Fechar</button>
      </div>
    `;
    m.style.display = 'block';
  }

  svg.addEventListener('wheel', function(e) {
    e.preventDefault();
    const f = e.deltaY < 0 ? 1.15 : 0.87;
    const pt = clientParaMundo(e.clientX, e.clientY);
    const rx = (pt.x - vb.x) / vb.w, ry = (-pt.y - vb.y) / vb.h;
    vb.w /= f; vb.h /= f; vb.x = pt.x - rx * vb.w; vb.y = -pt.y - ry * vb.h; aplicarVB();
  }, { passive: false });

  svg.addEventListener('mousedown', function(e) {
    if (e.button !== 0) return;
    drag = true; downPt = { x: e.clientX, y: e.clientY }; downVB = Object.assign({}, vb);
  });
  window.addEventListener('mousemove', function(e) {
    if (!drag || !downPt || !downVB) return;
    const dx = e.clientX - downPt.x, dy = e.clientY - downPt.y;
    if (Math.hypot(dx, dy) < 4) return;
    const rect = svg.getBoundingClientRect();
    const sc = Math.max(downVB.w / Math.max(1, rect.width), downVB.h / Math.max(1, rect.height));
    vb.x = downVB.x - dx * sc; vb.y = downVB.y - dy * sc; aplicarVB();
  });
  window.addEventListener('mouseup', function(e) {
    if (!drag) return;
    const d = downPt ? Math.hypot(e.clientX - downPt.x, e.clientY - downPt.y) : 99;
    drag = false;
    if (d >= 6) return;
    const alvoCam = e.target && e.target.closest ? e.target.closest('[data-cam]') : null;
    if (modo === 'edit' && alvoCam) {
      const id = alvoCam.getAttribute('data-cam');
      const cm = (DATA.cameras || []).find(x => x.id === id);
      if (cm) abrirModalCam(cm);
    } else if (modo === 'add') {
      const rect = svg.getBoundingClientRect();
      if (e.clientX >= rect.left && e.clientX <= rect.right && e.clientY >= rect.top && e.clientY <= rect.bottom) {
        const pt = clientParaMundo(e.clientX, e.clientY);
        enviarBridge({
          action: 'ADD_CAM_CFTV',
          modelo: document.getElementById('cf-add-mod').value,
          conexao: document.getElementById('cf-add-con').value,
          direcao_graus: parseFloat(document.getElementById('cf-add-dir').value) || 0,
          cx: Number(pt.x.toFixed(3)),
          cy: Number(pt.y.toFixed(3)),
        });
      }
    } else if (modo === 'central') {
      const rect = svg.getBoundingClientRect();
      if (e.clientX >= rect.left && e.clientX <= rect.right && e.clientY >= rect.top && e.clientY <= rect.bottom) {
        const pt = clientParaMundo(e.clientX, e.clientY);
        enviarBridge({ action: 'SET_CENTRAL_CFTV', cx: Number(pt.x.toFixed(3)), cy: Number(pt.y.toFixed(3)) });
      }
    }
  });

  desenhar();
})();
</script>
"""


def renderizar_aba_cftv(dados: dict, cfg: dict, limpar_cache_fn=None) -> None:
    c_cfg, cams = mcftv.garantir_estrutura_cftv(dados, cfg)

    st.subheader("📹 Sistema de Monitoramento de Câmeras de Segurança (CFTV)")
    st.caption(
        "Posicione câmeras **Cabeadas (PoE/Coaxial)** ou **Wi-Fi**, aponte a direção exata e o campo de visão (FOV). "
        "As câmeras cabeadas ficam automaticamente **interligadas até a Caixa 4x2 específica do CFTV** e conectadas à **Tomada dedicada do sistema**."
    )

    with st.expander("⚙️ Central DVR/NVR, Caixa 4x2 Dedicada e Tomada Específica do Sistema", expanded=True):
        cc1, cc2, cc3 = st.columns([1.4, 1.2, 1.0])
        idx_cen = mcftv.OPCOES_CENTRAL_CFTV.index(c_cfg["central_modelo"]) if c_cfg["central_modelo"] in mcftv.OPCOES_CENTRAL_CFTV else 0
        c_cfg["central_modelo"] = cc1.selectbox("Central Gravador (DVR / NVR):", mcftv.OPCOES_CENTRAL_CFTV, index=idx_cen, key="cftv_sel_central")

        idx_cab = mcftv.OPCOES_CABO_CFTV.index(c_cfg["tipo_cabo"]) if c_cfg["tipo_cabo"] in mcftv.OPCOES_CABO_CFTV else 0
        c_cfg["tipo_cabo"] = cc2.selectbox("Tipo de Cabo (Câmeras Cabeadas):", mcftv.OPCOES_CABO_CFTV, index=idx_cab, key="cftv_sel_cabo")

        c_cfg["mostrar_cones_3d"] = cc3.checkbox("Mostrar cones de visão no 3D", value=bool(c_cfg.get("mostrar_cones_3d", True)), key="cftv_chk_cones3d")
        c_cfg["incluir_nobreak"] = cc3.checkbox("Incluir Nobreak na BOM", value=bool(c_cfg.get("incluir_nobreak", True)), key="cftv_chk_nobreak")

        # Seleção ou criação automática da Caixa 4x2 CFTV + Tomada específica
        els_ativos = [e for e in dados.get("eletrica", []) if e.get("ativa", True)]
        op_els = ["(Criar / Auto-vincular)"] + [f"{e['id']} — {e.get('ambiente') or 'Geral'} ({e.get('funcao')})" for e in els_ativos]
        id_map_el = {f"{e['id']} — {e.get('ambiente') or 'Geral'} ({e.get('funcao')})": e["id"] for e in els_ativos}
        rev_map_el = {v: k for k, v in id_map_el.items()}

        ct1, ct2, ct3 = st.columns([1.2, 1.2, 1.2])
        lbl_cx_cur = rev_map_el.get(str(c_cfg.get("caixa_4x2_el_id") or ""), op_els[0])
        lbl_cx_sel = ct1.selectbox("📦 Caixa 4x2 Específica CFTV:", op_els, index=op_els.index(lbl_cx_cur) if lbl_cx_cur in op_els else 0, key="cftv_sel_cx4x2")
        if lbl_cx_sel in id_map_el:
            c_cfg["caixa_4x2_el_id"] = id_map_el[lbl_cx_sel]

        lbl_tm_cur = rev_map_el.get(str(c_cfg.get("tomada_el_id") or ""), op_els[0])
        lbl_tm_sel = ct2.selectbox("🔌 Tomada Específica do Sistema:", op_els, index=op_els.index(lbl_tm_cur) if lbl_tm_cur in op_els else 0, key="cftv_sel_tomada")
        if lbl_tm_sel in id_map_el:
            c_cfg["tomada_el_id"] = id_map_el[lbl_tm_sel]

        if ct3.button("🔌 Criar / Sincronizar Caixa 4x2 + Tomada CFTV", type="primary", use_container_width=True, key="btn_cftv_criar_pts"):
            msg_c = mcftv.criar_ou_vincular_pontos_eletricos_cftv(dados, cfg)
            st.session_state["versao_editor_ele"] = st.session_state.get("versao_editor_ele", 0) + 1
            if callable(limpar_cache_fn):
                limpar_cache_fn()
            st.toast(msg_c, icon="📹")
            st.rerun()

    an = mcftv.analisar_sistema_cftv(dados, cfg)

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("📹 Câmeras Ativas", f"{an['total_cameras']} un", delta=f"{an['qtd_cabeadas']} cab. / {an['qtd_wifi']} Wi-Fi", delta_color="off")
    k2.metric("🧵 Cabo Total (Est.)", f"{an['comp_cabo_total_m']:.1f} m")
    k3.metric("⚡ Carga Tomada CFTV", f"{an['pot_tomada_cftv_w']:.0f} W")
    k4.metric("📦 Caixa 4x2 CFTV", c_cfg.get("caixa_4x2_el_id") or "Não criada")
    k5.metric("🔌 Tomada Dedicada", c_cfg.get("tomada_el_id") or "Não vinculada")

    # Ponte oculta CFTV
    st.markdown(
        """
        <style>
        div[data-testid="stTextInput"]:has(input[aria-label="BRIDGE_CFTV_2D_INPUT"]) {
            opacity:0.01!important; height:1px!important; width:1px!important;
            overflow:hidden!important; position:fixed!important; bottom:0!important; right:0!important; pointer-events:none!important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    st.text_input("BRIDGE_CFTV_2D_INPUT", key="bridge_cftv_2d_input", label_visibility="collapsed")

    payload_cf = {
        "bounds": dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0],
        "paredes": [{"x1": round(float(w["x1"]), 3), "y1": round(float(w["y1"]), 3), "x2": round(float(w["x2"]), 3), "y2": round(float(w["y2"]), 3)} for w in dados.get("paredes", [])],
        "ambientes": [{"nome": a["nome"], "cx": round(float(a["cx"]), 3), "cy": round(float(a["cy"]), 3)} for a in dados.get("ambientes", [])],
        "cameras": [cm for cm in cams if cm.get("ativo", True)],
        "rotas_cabos": an["rotas_cabos"],
        "rota_tomada": an["rota_tomada"],
        "caixa_pos": list(an["caixa_pos"]),
        "tomada_el": {"id": an["tomada_el"]["id"], "x": float(an["tomada_el"]["x"]), "y": float(an["tomada_el"]["y"])} if an["tomada_el"] else None,
        "pot_tomada": an["pot_tomada_cftv_w"],
        "modelos": mcftv.OPCOES_MODELOS_CFTV,
        "conexoes": mcftv.OPCOES_CONEXAO_CFTV,
    }
    opts_m = "".join(f'<option value="{m}">{m}</option>' for m in mcftv.OPCOES_MODELOS_CFTV)
    opts_c = "".join(f'<option value="{c}">{c}</option>' for c in mcftv.OPCOES_CONEXAO_CFTV)
    html_cf = (
        _TEMPLATE_HTML_CFTV
        .replace("__OPTS_MODS__", opts_m)
        .replace("__OPTS_CONS__", opts_c)
        .replace("__JSON_CFTV__", _safe_json(payload_cf))
    )
    components.html(html_cf, height=655)

    st.download_button(
        "⬇️ Exportar Planta de Monitoramento CFTV (.DXF)",
        data=mcftv.exportar_planta_cftv_dxf(dados, cfg),
        file_name="PLANTA_CFTV_CAMERAS_SEGURANCA.dxf",
        mime="application/dxf",
        type="primary",
        use_container_width=True,
        key="dl_cftv_dxf",
    )

    c_t1, c_t2 = st.columns([1.45, 1.0])
    with c_t1:
        st.markdown("#### 📋 Câmeras Instaladas & Roteamento de Cabos")
        if an["tabela_rotas"]:
            st.dataframe(pd.DataFrame(an["tabela_rotas"]), use_container_width=True, hide_index=True)
        else:
            st.info("Clique em **➕ Inserir Câmera no Clique** no mapa acima para posicionar as câmeras de segurança.")
    with c_t2:
        st.markdown("#### 🧾 Lista de Materiais (BOM CFTV)")
        st.dataframe(pd.DataFrame(an["bom"]), use_container_width=True, hide_index=True)
