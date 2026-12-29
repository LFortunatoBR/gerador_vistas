"""
Aba de Planta Baixa Refletida de Teto (RCP — Reflected Ceiling Plan) Interativa:
- Paredes, esquadrias e mobiliário em linhas finas cinza fraco (referência discreta);
- Destaque total para forros/sancas de gesso, luminárias (inclusive Ventilador de Teto e Refletores),
  todos os interruptores e ligações de comando (Simples, Em Série, Three-Way e Four-Way);
- Clique em qualquer luminária para editar todos os parâmetros e fazer ligações com interruptores;
- Modo rápido para ligar interruptores <-> luminárias clicando direto na planta + modo inserir no clique;
- Leitura automática das layers de luminárias do DXF e exportação da RCP em .DXF.
"""

import json
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from motores import motor_planta_refletida_teto as mrcp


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
  #rcp-link-hud { display: none; flex-wrap: wrap; align-items: center; gap: 6px; padding: 6px 10px; background: #172554; border-bottom: 1px solid #3b82f6; font-size: 11.5px; color: #e0f2fe; }
  #rcp-add-hud { display: none; flex-wrap: wrap; align-items: center; gap: 6px; padding: 6px 10px; background: #064e3b; border-bottom: 1px solid #10b981; font-size: 11.5px; color: #d1fae5; }
  #rcp-svg-box { position: relative; width: 100%; height: 590px; overflow: hidden; cursor: grab; user-select: none; }
  #rcp-svg-box:active { cursor: grabbing; }
  #rcp-status { padding: 4px 10px; background: #0f172a; border-top: 1px solid #334155; font-size: 11px; color: #94a3b8; display: flex; justify-content: space-between; }
</style>
<div id="rcp-wrap">
  <div id="rcp-bar">
    <button id="rcp-m-edit" class="rcp-btn ativo" onclick="rcpSetModo('edit')">✏️ Editar (Clique)</button>
    <button id="rcp-m-link" class="rcp-btn" onclick="rcpSetModo('link')">🔗 Ligar Interruptores ↔ Luminárias</button>
    <button id="rcp-m-add" class="rcp-btn" onclick="rcpSetModo('add')">➕ Inserir Luminária no Clique</button>
    <span style="flex:1;"></span>
    <button class="rcp-btn" onclick="rcpZoom(1.22)">🔍+</button>
    <button class="rcp-btn" onclick="rcpZoom(0.82)">🔍-</button>
    <button class="rcp-btn" onclick="rcpResetView()">⌖ Enquadrar</button>
  </div>

  <div id="rcp-link-hud">
    <b>🔗 Modo Ligação:</b>
    <select id="rcp-link-tipo" style="background:#0f172a;color:#fde047;border:1px solid #38bdf8;border-radius:5px;padding:3px 6px;font-size:11.5px;font-weight:bold;">
      __OPTS_TIPO_LIG__
    </select>
    <input id="rcp-link-tecla" type="text" placeholder="Tecla (auto)" style="width:76px;background:#020617;color:#fff;border:1px solid #475569;border-radius:5px;padding:3px 6px;text-align:center;" />
    <span id="rcp-link-res">Clique nos interruptores e luminárias na planta...</span>
    <button class="rcp-btn" style="background:#16a34a;border-color:#22c55e;" onclick="rcpSalvarLigacaoRapida()">💾 Gravar Ligação</button>
    <button class="rcp-btn" onclick="rcpLimparSelecaoLink()">🧹 Limpar</button>
  </div>

  <div id="rcp-add-hud">
    <b>➕ Clique no ponto do teto para inserir:</b>
    <select id="rcp-add-modelo" style="background:#0f172a;color:#fff;border:1px solid #34d399;border-radius:5px;padding:3px 6px;font-size:11.5px;max-width:340px;">
      __OPTS_MODELOS__
    </select>
  </div>

  <div id="rcp-svg-box">
    <svg id="rcp-svg" width="100%" height="100%"></svg>
  </div>
  <div id="rcp-status">
    <span id="rcp-st-txt">🌟 Planta Refletida de Teto pronta — clique em qualquer luminária para editar parâmetros ou ligações.</span>
    <span>Scroll = Zoom • Arraste = Mover • Cinza = Base | Ciano = Gesso | Amarelo = Luz | Vermelho = Interruptores</span>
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
  const pad = Math.max(1.0, Math.max(b[2] - b[0], b[3] - b[1]) * 0.10);
  const baseVB = { x: b[0] - pad, y: -(b[3] + pad), w: Math.max(2, (b[2] - b[0]) + 2 * pad), h: Math.max(2, (b[3] - b[1]) + 2 * pad) };
  let vb = Object.assign({}, baseVB);

  let modo = 'edit';
  let linkInts = [];
  let linkLums = [];
  let arrastando = false;
  let downPt = null;
  let downVB = null;

  function esc(s) { return String(s || '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }
  function sx(x) { return Number(x); }
  function sy(y) { return -Number(y); }
  function pxUnit() { return Math.max(vb.w, vb.h) / 900.0; }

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

  window.rcpSetModo = function(m) {
    modo = m;
    document.getElementById('rcp-m-edit').className = 'rcp-btn' + (m === 'edit' ? ' ativo' : '');
    document.getElementById('rcp-m-link').className = 'rcp-btn' + (m === 'link' ? ' link-on' : '');
    document.getElementById('rcp-m-add').className = 'rcp-btn' + (m === 'add' ? ' add-on' : '');
    document.getElementById('rcp-link-hud').style.display = m === 'link' ? 'flex' : 'none';
    document.getElementById('rcp-add-hud').style.display = m === 'add' ? 'flex' : 'none';
    box.style.cursor = m === 'add' ? 'crosshair' : 'grab';
    if (m !== 'link') { linkInts = []; linkLums = []; }
    atualizarLinkRes();
    desenhar();
  };

  function atualizarLinkRes() {
    const el = document.getElementById('rcp-link-res');
    if (el) {
      el.innerHTML = `<b>Interruptores (${linkInts.length}):</b> ${esc(linkInts.join(', ') || '—')} &nbsp;|&nbsp; <b>Luminárias (${linkLums.length}):</b> ${esc(linkLums.join(' → ') || '—')}`;
    }
  }

  window.rcpLimparSelecaoLink = function() { linkInts = []; linkLums = []; atualizarLinkRes(); desenhar(); };
  window.rcpSalvarLigacaoRapida = function() {
    if (!linkLums.length) { stTxt.textContent = '⚠️ Selecione ao menos 1 luminária antes de gravar a ligação.'; return; }
    enviarBridge({
      action: 'LINK_RCP_GROUP',
      tipo_ligacao: document.getElementById('rcp-link-tipo').value,
      tecla_comando: document.getElementById('rcp-link-tecla').value,
      interruptores_ids: linkInts.slice(),
      luminarias_ids: linkLums.slice(),
    });
    linkInts = []; linkLums = []; atualizarLinkRes();
  };

  window.rcpZoom = function(f) {
    const cx = vb.x + vb.w * 0.5, cy = vb.y + vb.h * 0.5;
    vb.w /= f; vb.h /= f;
    vb.x = cx - vb.w * 0.5; vb.y = cy - vb.h * 0.5;
    aplicarVB();
  };
  window.rcpResetView = function() { vb = Object.assign({}, baseVB); aplicarVB(); };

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
      p.push(`<line x1="${sx(e.x1)}" y1="${sy(e.y1)}" x2="${sx(e.x2)}" y2="${sy(e.y2)}" stroke="${corBasePar}" stroke-width="${(2.2 * u).toFixed(4)}" stroke-dasharray="${(3*u).toFixed(4)} ${(2*u).toFixed(4)}" />`);
    }
    if (DATA.mostrar_mob) {
      for (const m of (DATA.mobiliario || [])) {
        p.push(`<polygon points="${m.pts.map(pt => sx(pt[0]).toFixed(3)+','+sy(pt[1]).toFixed(3)).join(' ')}" fill="none" stroke="${corBaseMob}" stroke-width="${(1.0 * u).toFixed(4)}" />`);
      }
    }

    // 2. Destaque Teto / Forro de Gesso / Sancas / LEDs Indiretos
    if (DATA.mostrar_gesso) {
      for (const a of (DATA.ambientes || [])) {
        if (a.tem_gesso && a.pts && a.pts.length >= 3) {
          p.push(`<polygon points="${a.pts.map(pt => sx(pt[0]).toFixed(3)+','+sy(pt[1]).toFixed(3)).join(' ')}" fill="${corGessoFill}" stroke="${corGesso}" stroke-opacity="0.38" stroke-width="${(1.1 * u).toFixed(4)}" stroke-dasharray="${(5*u).toFixed(4)} ${(3*u).toFixed(4)}" />`);
        }
        const fTxt = a.tem_gesso ? `F=${Number(a.altura_gesso).toFixed(2)}m` : 'Sem Forro';
        p.push(`<text x="${sx(a.cx)}" y="${sy(a.cy)}" fill="${corTxtAmb}" font-size="${(10.5 * u).toFixed(4)}" text-anchor="middle" font-weight="600">${esc(a.nome)}</text>`);
        p.push(`<text x="${sx(a.cx)}" y="${sy(a.cy) + 12 * u}" fill="${corGesso}" font-size="${(8.5 * u).toFixed(4)}" text-anchor="middle">${esc(fTxt)}</text>`);
      }
      for (const gs of (DATA.gesso_complexo || [])) {
        const x0 = sx(gs.cx - gs.lx * 0.5), y0 = sy(gs.cy + gs.ly * 0.5);
        p.push(`<rect x="${x0}" y="${y0}" width="${gs.lx}" height="${gs.ly}" fill="rgba(56,189,248,0.10)" stroke="${corGesso}" stroke-width="${(2.0 * u).toFixed(4)}" />`);
        if (gs.tem_led) {
          p.push(`<rect x="${x0 + 3*u}" y="${y0 + 3*u}" width="${Math.max(0.05, gs.lx - 6*u)}" height="${Math.max(0.05, gs.ly - 6*u)}" fill="none" stroke="#facc15" stroke-width="${(1.6 * u).toFixed(4)}" stroke-dasharray="${(4*u).toFixed(4)} ${(2*u).toFixed(4)}" />`);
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
        const corC = corTecla(il.tecla_comando);
        const tl = String(il.tipo_ligacao || '');
        const tag = tl.includes('Three-Way') ? '3W' : (tl.includes('Four-Way') ? '4W' : (tl.includes('Série') ? 'SÉRIE' : ''));
        if (il.serie_anterior_id && ilMap[il.serie_anterior_id]) {
          const ant = ilMap[il.serie_anterior_id];
          p.push(`<path d="${curvaQuad(ant.cx, ant.cy, il.cx, il.cy)}" fill="none" stroke="${corC}" stroke-width="${(1.9 * u).toFixed(4)}" stroke-dasharray="${(5*u).toFixed(4)} ${(3*u).toFixed(4)}" opacity="0.88" />`);
        } else {
          for (const iid of (il.interruptores_ids || [])) {
            const it = intMap[iid];
            if (!it) continue;
            p.push(`<path d="${curvaQuad(it.x, it.y, il.cx, il.cy)}" fill="none" stroke="${corC}" stroke-width="${(1.8 * u).toFixed(4)}" stroke-dasharray="${(6*u).toFixed(4)} ${(3*u).toFixed(4)}" opacity="0.82" />`);
            if (tag) {
              const mx = 0.5 * (it.x + il.cx), my = 0.5 * (it.y + il.cy);
              p.push(`<text x="${sx(mx)}" y="${sy(my)}" fill="${corC}" font-size="${(8.2 * u).toFixed(4)}" font-weight="bold" text-anchor="middle">${esc(tag)}</text>`);
            }
          }
        }
      }
    }

    // 4. Todos os Interruptores da Planta (Destaque Vermelho)
    for (const it of (DATA.interruptores || [])) {
      const sel = linkInts.includes(it.id);
      const r = (sel ? 9.5 : 6.8) * u;
      p.push(`<g data-int="${esc(it.id)}" style="cursor:pointer;">`);
      p.push(`<circle cx="${sx(it.x)}" cy="${sy(it.y)}" r="${r}" fill="${sel ? '#fde047' : '#7f1d1d'}" stroke="${sel ? '#ffffff' : corInt}" stroke-width="${(2.2 * u).toFixed(4)}" />`);
      p.push(`<line x1="${sx(it.x) - r*0.5}" y1="${sy(it.y) - r*0.5}" x2="${sx(it.x) + r*1.2}" y2="${sy(it.y) - r*1.2}" stroke="${corInt}" stroke-width="${(1.8 * u).toFixed(4)}" />`);
      p.push(`<text x="${sx(it.x) + 10*u}" y="${sy(it.y) - 4*u}" fill="${corInt}" font-size="${(8.8 * u).toFixed(4)}" font-weight="bold">${esc(it.id)} (${it.n_teclas}T)</text>`);
      p.push(`</g>`);
    }

    // 5. Todos os Pontos de Iluminação (Destaque Amarelo/Dourado com simbologia por tipo)
    for (const il of (DATA.iluminacao || [])) {
      const sel = linkLums.includes(il.id);
      const x = sx(il.cx), y = sy(il.cy);
      const rot = -Number(il.rotacao_graus || 0);
      const sub = il.subtipo || 'spot';
      const corB = sel ? '#22c55e' : corLum;
      p.push(`<g data-ilu="${esc(il.id)}" transform="translate(${x.toFixed(3)},${y.toFixed(3)})" style="cursor:pointer;">`);

      if (sub === 'ventilador_teto') {
        const rB = 13 * u;
        for (const aDeg of [0, 120, 240]) {
          p.push(`<rect x="${(-3*u).toFixed(3)}" y="${(-26*u).toFixed(3)}" width="${(6*u).toFixed(3)}" height="${(22*u).toFixed(3)}" rx="${(2*u).toFixed(3)}" fill="rgba(56,189,248,0.35)" stroke="#38bdf8" stroke-width="${(1.5*u).toFixed(4)}" transform="rotate(${rot + aDeg})" />`);
        }
        p.push(`<circle cx="0" cy="0" r="${rB*0.65}" fill="rgba(250,204,21,0.35)" stroke="${corB}" stroke-width="${(2.2*u).toFixed(4)}" />`);
      } else if (sub === 'refletor_quintal') {
        p.push(`<g transform="rotate(${rot})">`);
        p.push(`<polygon points="0,0 ${(26*u).toFixed(3)},${(-12*u).toFixed(3)} ${(26*u).toFixed(3)},${(12*u).toFixed(3)}" fill="rgba(250,204,21,0.22)" stroke="${corB}" stroke-width="${(1.2*u).toFixed(4)}" stroke-dasharray="${(3*u).toFixed(4)} ${(2*u).toFixed(4)}" />`);
        p.push(`<rect x="${(-7*u).toFixed(3)}" y="${(-5*u).toFixed(3)}" width="${(14*u).toFixed(3)}" height="${(10*u).toFixed(3)}" fill="#f59e0b" stroke="${corB}" stroke-width="${(2.0*u).toFixed(4)}" />`);
        p.push(`</g>`);
      } else if (sub === 'linear') {
        const hl = Math.max(0.25, Number(il.comprimento_m || 1.5) * 0.5);
        p.push(`<line x1="${(-hl).toFixed(3)}" y1="0" x2="${hl.toFixed(3)}" y2="0" stroke="${corB}" stroke-width="${(4.5*u).toFixed(4)}" stroke-linecap="round" transform="rotate(${rot})" />`);
      } else if (sub === 'plafon') {
        const s = 10 * u;
        p.push(`<rect x="${(-s).toFixed(3)}" y="${(-s).toFixed(3)}" width="${(2*s).toFixed(3)}" height="${(2*s).toFixed(3)}" fill="rgba(250,204,21,0.25)" stroke="${corB}" stroke-width="${(2.2*u).toFixed(4)}" />`);
        p.push(`<circle cx="0" cy="0" r="${(3.5*u).toFixed(3)}" fill="${corB}" />`);
      } else {
        const rS = (sel ? 10 : 7.5) * u;
        p.push(`<circle cx="0" cy="0" r="${rS}" fill="rgba(250,204,21,0.28)" stroke="${corB}" stroke-width="${(2.2*u).toFixed(4)}" />`);
        p.push(`<line x1="${(-rS).toFixed(3)}" y1="0" x2="${rS.toFixed(3)}" y2="0" stroke="${corB}" stroke-width="${(1.3*u).toFixed(4)}" />`);
        p.push(`<line x1="0" y1="${(-rS).toFixed(3)}" x2="0" y2="${rS.toFixed(3)}" stroke="${corB}" stroke-width="${(1.3*u).toFixed(4)}" />`);
      }

      const teclaTxt = il.tecla_comando ? ` [${il.tecla_comando}]` : '';
      p.push(`<text x="${(11*u).toFixed(3)}" y="${(4*u).toFixed(3)}" fill="${corTxtDest}" font-size="${(9.0*u).toFixed(4)}" font-weight="bold">${esc(il.id + teclaTxt)}</text>`);
      p.push(`</g>`);
    }

    svg.innerHTML = p.join('');
    aplicarVB();
  }

  function garantirModalRcp() {
    let m = pDoc.getElementById('gv-modal-rcp-2d');
    if (!m) {
      m = pDoc.createElement('div');
      m.id = 'gv-modal-rcp-2d';
      m.style.cssText = 'display:none;position:fixed;top:50%;left:50%;transform:translate(-50%,-50%);width:490px;max-width:95vw;max-height:92vh;overflow-y:auto;background:#0f172a;color:#f8fafc;border:2px solid #facc15;border-radius:12px;padding:16px 18px;z-index:999999;box-shadow:0 24px 60px rgba(0,0,0,0.82);font-family:sans-serif;font-size:12.5px;';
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
    const sp = DATA.catalogo_specs && sel ? DATA.catalogo_specs[sel.value] : null;
    if (!sp) return;
    const iP = pDoc.getElementById('rcp-m-pot');
    const iF = pDoc.getElementById('rcp-m-flx');
    const sC = pDoc.getElementById('rcp-m-cor');
    const sT = pDoc.getElementById('rcp-m-ten');
    if (iP) iP.value = Number(sp.potencia_w).toFixed(1);
    if (iF) iF.value = Number(sp.fluxo_lm).toFixed(0);
    if (sC && sp.temp_cor) sC.value = sp.temp_cor;
    if (sT && sp.tensao) sT.value = sp.tensao;
  };

  pWin.__rcpSalvarIluModal = function(iid) {
    const chks = Array.from(pDoc.querySelectorAll('input[name="rcp-int-chk"]:checked')).map(c => c.value);
    const selMod = pDoc.getElementById('rcp-m-mod');
    const sp = DATA.catalogo_specs && selMod ? DATA.catalogo_specs[selMod.value] : null;
    enviarBridge({
      action: 'EDIT_ILU_RCP',
      id: iid,
      modelo: selMod ? selMod.value : 'Spot Embutido DICROICA 7W',
      linear: Boolean(sp && sp.linear),
      quadro_id: pDoc.getElementById('rcp-m-qdr').value,
      circuito: pDoc.getElementById('rcp-m-circ').value,
      potencia_w: parseFloat(pDoc.getElementById('rcp-m-pot').value) || 7.0,
      fluxo_lm: parseFloat(pDoc.getElementById('rcp-m-flx').value) || 560.0,
      temp_cor: pDoc.getElementById('rcp-m-cor').value,
      tensao: pDoc.getElementById('rcp-m-ten').value,
      qtd_no_ponto: parseInt(pDoc.getElementById('rcp-m-qtd').value || '1', 10) || 1,
      comprimento_m: parseFloat(pDoc.getElementById('rcp-m-comp').value) || 1.5,
      cx: parseFloat(pDoc.getElementById('rcp-m-cx').value) || 2.0,
      cy: parseFloat(pDoc.getElementById('rcp-m-cy').value) || 2.0,
      altura_z: parseFloat(pDoc.getElementById('rcp-m-z').value) || 2.7,
      rotacao_graus: parseFloat(pDoc.getElementById('rcp-m-rot').value) || 0.0,
      ambiente: pDoc.getElementById('rcp-m-amb').value,
      tecla_comando: pDoc.getElementById('rcp-m-tecla').value,
      tipo_ligacao: pDoc.getElementById('rcp-m-tlig').value,
      interruptores_ids: chks,
      serie_anterior_id: pDoc.getElementById('rcp-m-serie').value,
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

  function abrirModalLuminaria(il) {
    const m = garantirModalRcp();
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
        <label style="display:block;font-size:11px;color:#cbd5e1;margin-bottom:2px;">Modelo (inclui Ventilador de Teto e Refletores Quintal):</label>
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
        <div style="display:flex;flex-wrap:wrap;gap:5px;max-height:85px;overflow-y:auto;">${intsChks}</div>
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
    m.style.display = 'block';
  }

  svg.addEventListener('wheel', function(e) {
    e.preventDefault();
    const f = e.deltaY < 0 ? 1.15 : 0.87;
    const pt = clientParaMundo(e.clientX, e.clientY);
    const rx = (pt.x - vb.x) / vb.w;
    const ry = (-pt.y - vb.y) / vb.h;
    vb.w /= f; vb.h /= f;
    vb.x = pt.x - rx * vb.w;
    vb.y = -pt.y - ry * vb.h;
    aplicarVB();
  }, { passive: false });

  svg.addEventListener('mousedown', function(e) {
    if (e.button !== 0) return;
    arrastando = true;
    downPt = { x: e.clientX, y: e.clientY };
    downVB = Object.assign({}, vb);
  });

  window.addEventListener('mousemove', function(e) {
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

    const alvoIlu = e.target && e.target.closest ? e.target.closest('[data-ilu]') : null;
    const alvoInt = e.target && e.target.closest ? e.target.closest('[data-int]') : null;

    if (modo === 'edit') {
      if (alvoIlu) {
        const id = alvoIlu.getAttribute('data-ilu');
        const obj = (DATA.iluminacao || []).find(x => x.id === id);
        if (obj) abrirModalLuminaria(obj);
      } else if (alvoInt) {
        const id = alvoInt.getAttribute('data-int');
        stTxt.textContent = `🔴 Interruptor ${id} selecionado — use o modo "🔗 Ligar Interruptores ↔ Luminárias" para conectá-lo rapidamente!`;
      }
    } else if (modo === 'link') {
      if (alvoInt) {
        const id = alvoInt.getAttribute('data-int');
        if (linkInts.includes(id)) linkInts = linkInts.filter(x => x !== id);
        else linkInts.push(id);
        atualizarLinkRes(); desenhar();
      } else if (alvoIlu) {
        const id = alvoIlu.getAttribute('data-ilu');
        if (linkLums.includes(id)) linkLums = linkLums.filter(x => x !== id);
        else linkLums.push(id);
        atualizarLinkRes(); desenhar();
      }
    } else if (modo === 'add') {
      const rect = svg.getBoundingClientRect();
      if (e.clientX >= rect.left && e.clientX <= rect.right && e.clientY >= rect.top && e.clientY <= rect.bottom) {
        const pt = clientParaMundo(e.clientX, e.clientY);
        enviarBridge({
          action: 'ADD_ILU_RCP',
          modelo: document.getElementById('rcp-add-modelo').value,
          cx: Number(pt.x.toFixed(3)),
          cy: Number(pt.y.toFixed(3)),
        });
      }
    }
  });

  desenhar();
})();
</script>
"""


def renderizar_aba_planta_refletida_teto(dados: dict, cfg: dict, mdxf_mod=None, limpar_cache_fn=None) -> None:
    mrcp.normalizar_campos_rcp_iluminacao(dados)
    cat_specs = mrcp.injetar_modelos_em_catalogo_infra()
    modelos_disp = list(cat_specs.keys())

    st.subheader("🌟 Planta Baixa Refletida de Teto (RCP) — Iluminação, Gesso & Interruptores")
    st.caption(
        "Paredes e mobiliário em **linhas fracas cinzas** destacando o **forro de gesso, sancas, pontos de iluminação** "
        "(inclusive **Ventilador de Teto c/ Luminária** e **Refletores de Quintal**) e **todos os interruptores**. "
        "Clique em qualquer luminária para editar todos os parâmetros e ligar em **Simples, Em Série, Three-Way ou Four-Way**."
    )

    # Barra de ações rápidas (Extração DXF + Visualização + Exportação DXF)
    c1, c2, c3, c4, c5 = st.columns([1.3, 0.9, 0.9, 0.9, 1.1])
    ui_rcp = cfg.setdefault("estado_ui", {}).setdefault("rcp", {})

    # Botão de extração automática da layer de iluminação do DXF
    mapa_ly = (cfg.get("entrada_dxf") or {}).get("mapa_layers") or {}
    layers_ilum_sel = list(mapa_ly.get("iluminacao") or [])
    if st.session_state.get("dxf_bytes") and layers_ilum_sel:
        if c1.button(f"🔄 Ler Luminárias do DXF ({len(layers_ilum_sel)} layer)", type="primary", use_container_width=True, key="btn_rcp_ext_dxf"):
            unid_s = str((cfg.get("entrada_dxf") or {}).get("unidade", "Metros (1.0)"))
            esc_s = 1.0 if "Metros" in unid_s else (0.01 if "Centímetros" in unid_s else 0.001)
            extraidas = mrcp.extrair_iluminacao_dxf(
                st.session_state.dxf_bytes, layers_ilum_sel, escala=esc_s,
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
        data=mrcp.exportar_planta_refletida_teto_dxf(dados),
        file_name="PLANTA_REFLETIDA_TETO_RCP.dxf",
        mime="application/dxf",
        use_container_width=True,
        key="dl_rcp_dxf",
    )

    # Campo ponte oculto para edição interativa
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

    # Monta payload leve para o Canvas SVG interativo
    import math as _m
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
        "gesso_complexo": [
            {"cx": float(g.get("cx", 0)), "cy": float(g.get("cy", 0)), "lx": float(g.get("largura", 2.0)), "ly": float(g.get("comprimento", g.get("profundidade", 2.0))), "tem_led": bool(g.get("tem_led_indireto", False))}
            for g in dados.get("gesso_complexo", []) if g.get("ativo", True)
        ],
        "interruptores": mrcp.obter_interruptores_planta(dados),
        "iluminacao": [il for il in dados.get("iluminacao", []) if il.get("ativo", True)],
        "modelos": modelos_disp,
        "catalogo_specs": {k: {"potencia_w": float(v.get("potencia_w", 10)), "fluxo_lm": float(v.get("fluxo_lm", 800)), "temp_cor": str(v.get("temp_cor", "3000K (Branco Quente)")), "tensao": str(v.get("tensao", "Bivolt")), "linear": bool(v.get("linear", False))} for k, v in cat_specs.items()},
        "tipos_ligacao": mrcp.OPCOES_TIPO_LIGACAO_ILUM,
        "temp_cores": mrcp.OPCOES_TEMP_COR_RCP,
        "quadros": quadros_disp,
        "lista_ambs": [a["nome"] for a in dados.get("ambientes", [])],
        "cores_teclas": mrcp.CORES_TECLAS_RCP,
    }

    opts_tlig = "".join(f'<option value="{t}">{t}</option>' for t in mrcp.OPCOES_TIPO_LIGACAO_ILUM)
    opts_mods = "".join(f'<option value="{m}">{m}</option>' for m in modelos_disp)
    html_rcp = (
        _TEMPLATE_HTML_RCP
        .replace("__BG_OUT__", "#0b1220" if tema_esc else "#f8fafc")
        .replace("__TXT_OUT__", "#f8fafc" if tema_esc else "#0f172a")
        .replace("__OPTS_TIPO_LIG__", opts_tlig)
        .replace("__OPTS_MODELOS__", opts_mods)
        .replace("__JSON_RCP__", _safe_json(payload_rcp))
    )
    components.html(html_rcp, height=695)

    # Quadro Resumo de Ligações (Simples, Em Série, Three-Way, Four-Way)
    st.markdown("#### 🔗 Quadro de Comandos & Ligações de Iluminação (Simples, Série, Three-Way e Four-Way)")
    tab_lig = mrcp.resumir_ligacoes_rcp(dados)
    if tab_lig:
        st.dataframe(pd.DataFrame(tab_lig), use_container_width=True, hide_index=True)
    else:
        st.info("Nenhuma luminária cadastrada ainda. Use **➕ Inserir Luminária no Clique** na planta acima ou leia diretamente das layers de iluminação do DXF.")
