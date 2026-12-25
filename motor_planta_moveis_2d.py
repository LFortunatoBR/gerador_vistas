"""
Planta 2D Interativa de Móveis (HTML5 Canvas) com Magnetismo de Precisão:
- Snap magnético em faces de paredes (fundos e laterais, folga exata 0.000m)
- Snap magnético em cantos de paredes (encontro simultâneo de X e Y)
- Snap magnético módulo-a-módulo (colar móveis em sequência + alinhamento de fundo/frente)
- Rotação 90°, ajuste fino, zoom/pan e salvamento automático no Streamlit
"""

import json
import math
import streamlit as st
import streamlit.components.v1 as components


def _safe_json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")


def processar_comando_planta_moveis_2d(dados: dict, reassociar_fn=None) -> tuple[bool, str]:
    """Processa o payload JSON enviado pela Planta 2D Interativa de Móveis."""
    raw = st.session_state.get("bridge_planta_mov_2d_input", "")
    if not raw or raw == st.session_state.get("ultimo_cmd_mov_2d_proc", ""):
        return False, ""

    st.session_state["ultimo_cmd_mov_2d_proc"] = raw
    try:
        cmd = json.loads(raw)
    except Exception:
        return False, ""

    if cmd.get("action") != "UPDATE_MOVEIS_2D":
        return False, ""

    lista_upd = cmd.get("moveis") or []
    mapa_mov = {m["id"]: m for m in dados.get("moveis", [])}
    alterados = 0
    for it in lista_upd:
        mid = str(it.get("id", ""))
        alvo = mapa_mov.get(mid)
        if not alvo:
            continue
        alvo["cx"] = round(float(it.get("cx", alvo["cx"])), 4)
        alvo["cy"] = round(float(it.get("cy", alvo["cy"])), 4)
        alvo["rotacao_graus"] = round(float(it.get("rotacao_graus", alvo["rotacao_graus"])) % 360.0, 1)
        alterados += 1

    if alterados > 0:
        if callable(reassociar_fn):
            try:
                reassociar_fn(dados)
            except Exception:
                pass
        else:
            from shapely.geometry import Point, Polygon
            ambs_sh = []
            for a in dados.get("ambientes", []):
                if len(a.get("poligono", [])) >= 4:
                    try:
                        ambs_sh.append((a["nome"], Polygon(a["poligono"]).buffer(0.05)))
                    except Exception:
                        pass
            for it in lista_upd:
                alvo = mapa_mov.get(str(it.get("id", "")))
                if not alvo:
                    continue
                pt = Point(float(alvo["cx"]), float(alvo["cy"]))
                for an, ap in ambs_sh:
                    if ap.contains(pt):
                        alvo["ambiente"] = an
                        break
        st.session_state["versao_editor_mov"] = st.session_state.get("versao_editor_mov", 0) + 1
        return True, f"Posição de {alterados} móvel(is) atualizada com precisão pela planta 2D!"
    return False, ""


_TEMPLATE_HTML_PLANTA_2D = r"""
<style>
  .gvp-wrap {
    font-family: system-ui, -apple-system, sans-serif;
    background: #0f172a;
    border: 1px solid #334155;
    border-radius: 10px;
    padding: 8px 10px 10px 10px;
    color: #f8fafc;
    user-select: none;
  }
  .gvp-bar {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 8px;
    font-size: 12px;
  }
  .gvp-group { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
  .gvp-btn {
    background: #1e293b; color: #e2e8f0; border: 1px solid #475569;
    border-radius: 6px; padding: 5px 10px; font-size: 12px; cursor: pointer;
  }
  .gvp-btn:hover { background: #334155; }
  .gvp-btn-pri {
    background: #059669; color: #fff; border: 1px solid #10b981;
    border-radius: 6px; padding: 5px 12px; font-size: 12px; font-weight: bold; cursor: pointer;
  }
  .gvp-btn-pri:hover { background: #047857; }
  .gvp-chk { display: flex; align-items: center; gap: 4px; color: #cbd5e1; cursor: pointer; font-size: 11.5px; }
  .gvp-canvas-box {
    position: relative; width: 100%; height: 470px;
    background: #1e293b; border: 1px solid #475569; border-radius: 8px; overflow: hidden;
  }
  #gvp-canvas { width: 100%; height: 100%; display: block; cursor: grab; }
  #gvp-canvas.dragging { cursor: grabbing; }
  .gvp-hud {
    margin-top: 6px; font-size: 11.5px; color: #94a3b8;
    display: flex; justify-content: space-between; flex-wrap: wrap; gap: 8px;
  }
</style>

<div class="gvp-wrap">
  <div class="gvp-bar">
    <div class="gvp-group">
      <button class="gvp-btn" id="gvp-rot-l" title="Girar móvel selecionado -90°">↺ -90°</button>
      <button class="gvp-btn" id="gvp-rot-r" title="Girar móvel selecionado +90°">↻ +90°</button>
      <button class="gvp-btn" id="gvp-fit" title="Enquadrar planta">⛶ Enquadrar</button>
      <label class="gvp-chk"><input type="checkbox" id="gvp-snap-wall" checked /> 🧲 Paredes / Cantos</label>
      <label class="gvp-chk"><input type="checkbox" id="gvp-snap-mov" checked /> 🧲 Colar em Móveis</label>
      <label class="gvp-chk"><input type="checkbox" id="gvp-snap-grid" /> Grade 5cm</label>
      <label class="gvp-chk"><input type="checkbox" id="gvp-autosave" checked /> Auto-salvar</label>
    </div>
    <div class="gvp-group">
      <button class="gvp-btn-pri" id="gvp-save">💾 Salvar Posições</button>
    </div>
  </div>

  <div class="gvp-canvas-box">
    <canvas id="gvp-canvas"></canvas>
  </div>

  <div class="gvp-hud">
    <span id="gvp-info">Arraste qualquer móvel verde — imã automático em paredes, cantos e outros móveis (sequência). Scroll = zoom | Botão direito = mover câmera.</span>
    <span id="gvp-coords" style="color:#fde047; font-weight:bold;"></span>
  </div>
</div>

<script>
(function() {
  const DATA = __JSON_PLANTA__;
  const canvas = document.getElementById('gvp-canvas');
  const ctx = canvas.getContext('2d');
  const infoEl = document.getElementById('gvp-info');
  const coordsEl = document.getElementById('gvp-coords');
  const chkWall = document.getElementById('gvp-snap-wall');
  const chkMov = document.getElementById('gvp-snap-mov');
  const chkGrid = document.getElementById('gvp-snap-grid');
  const chkAuto = document.getElementById('gvp-autosave');

  const walls = DATA.paredes || [];
  const esqs = DATA.esquadrias || [];
  const ambs = DATA.ambientes || [];
  const moveis = (DATA.moveis || []).map(function(m) { return Object.assign({}, m); });
  const bounds = DATA.bounds || [0, 0, 10, 8];

  let selectedId = moveis.length > 0 ? moveis[0].id : null;
  let dragMov = null;
  let dragOffsetW = { x: 0, y: 0 };
  let isPanning = false;
  let panStart = { x: 0, y: 0 };
  let cam = { ox: 0, oy: 0, scale: 50 };
  let snapGuides = [];
  let snapCorners = [];

  function resize() {
    const rect = canvas.parentElement.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.max(300, Math.floor(rect.width * dpr));
    canvas.height = Math.max(300, Math.floor(rect.height * dpr));
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    draw();
  }

  function fitView() {
    const rect = canvas.parentElement.getBoundingClientRect();
    const w = Math.max(300, rect.width);
    const h = Math.max(300, rect.height);
    const dx = Math.max(2.0, bounds[2] - bounds[0]);
    const dy = Math.max(2.0, bounds[3] - bounds[1]);
    cam.scale = Math.min((w - 60) / dx, (h - 60) / dy);
    const cxW = 0.5 * (bounds[0] + bounds[2]);
    const cyW = 0.5 * (bounds[1] + bounds[3]);
    cam.ox = w * 0.5 - cxW * cam.scale;
    cam.oy = h * 0.5 + cyW * cam.scale;
    draw();
  }

  function w2s(wx, wy) { return { x: cam.ox + wx * cam.scale, y: cam.oy - wy * cam.scale }; }
  function s2w(sx, sy) { return { x: (sx - cam.ox) / cam.scale, y: (cam.oy - sy) / cam.scale }; }

  function movHalfExtents(m) {
    const rad = (m.rotacao_graus || 0) * Math.PI / 180;
    const c = Math.abs(Math.cos(rad)), s = Math.abs(Math.sin(rad));
    return {
      hx: 0.5 * (m.largura * c + m.profundidade * s),
      hy: 0.5 * (m.largura * s + m.profundidade * c)
    };
  }

  function movCornersWorld(m) {
    const rad = (m.rotacao_graus || 0) * Math.PI / 180;
    const c = Math.cos(rad), s = Math.sin(rad);
    const ux = c, uy = s, dx = -s, dy = c;
    const hw = m.largura * 0.5, hd = m.profundidade * 0.5;
    const locs = [[-hw, -hd], [hw, -hd], [hw, hd], [-hw, hd]];
    return locs.map(function(p) {
      return { x: m.cx + p[0] * ux + p[1] * dx, y: m.cy + p[0] * uy + p[1] * dy };
    });
  }

  function pointInMov(wx, wy, m) {
    const rad = (m.rotacao_graus || 0) * Math.PI / 180;
    const c = Math.cos(rad), s = Math.sin(rad);
    const rx = wx - m.cx, ry = wy - m.cy;
    const u = rx * c + ry * s;
    const d = -rx * s + ry * c;
    return Math.abs(u) <= m.largura * 0.5 + 0.04 && Math.abs(d) <= m.profundidade * 0.5 + 0.04;
  }

  function aplicarSnapPrecisao(m, candX, candY) {
    snapGuides = [];
    snapCorners = [];
    let nx = candX, ny = candY;
    const he = movHalfExtents(m);
    const tolWall = 0.24;
    const tolMov = 0.22;

    let bestDx = null, bestDxAbs = 999, guideX = null;
    let bestDy = null, bestDyAbs = 999, guideY = null;

    // 1. MAGNETISMO EM PAREDES E CANTOS (folga exata = 0.000m)
    if (chkWall.checked) {
      for (const w of walls) {
        const isVert = Math.abs(w.x1 - w.x2) < 0.03;
        const isHoriz = Math.abs(w.y1 - w.y2) < 0.03;
        if (isVert) {
          const xw = 0.5 * (w.x1 + w.x2);
          const ymin = Math.min(w.y1, w.y2) - 0.18, ymax = Math.max(w.y1, w.y2) + 0.18;
          if (ny + he.hy >= ymin && ny - he.hy <= ymax) {
            const dLeft = xw - (nx - he.hx);
            const dRight = xw - (nx + he.hx);
            if (Math.abs(dLeft) < tolWall && Math.abs(dLeft) < bestDxAbs) {
              bestDxAbs = Math.abs(dLeft); bestDx = dLeft;
              guideX = { x1: xw, y1: w.y1, x2: xw, y2: w.y2, cor: '#22c55e', tipo: 'wall', val: xw };
            }
            if (Math.abs(dRight) < tolWall && Math.abs(dRight) < bestDxAbs) {
              bestDxAbs = Math.abs(dRight); bestDx = dRight;
              guideX = { x1: xw, y1: w.y1, x2: xw, y2: w.y2, cor: '#22c55e', tipo: 'wall', val: xw };
            }
          }
        } else if (isHoriz) {
          const yw = 0.5 * (w.y1 + w.y2);
          const xmin = Math.min(w.x1, w.x2) - 0.18, xmax = Math.max(w.x1, w.x2) + 0.18;
          if (nx + he.hx >= xmin && nx - he.hx <= xmax) {
            const dBot = yw - (ny - he.hy);
            const dTop = yw - (ny + he.hy);
            if (Math.abs(dBot) < tolWall && Math.abs(dBot) < bestDyAbs) {
              bestDyAbs = Math.abs(dBot); bestDy = dBot;
              guideY = { x1: w.x1, y1: yw, x2: w.x2, y2: yw, cor: '#22c55e', tipo: 'wall', val: yw };
            }
            if (Math.abs(dTop) < tolWall && Math.abs(dTop) < bestDyAbs) {
              bestDyAbs = Math.abs(dTop); bestDy = dTop;
              guideY = { x1: w.x1, y1: yw, x2: w.x2, y2: yw, cor: '#22c55e', tipo: 'wall', val: yw };
            }
          }
        }
      }
    }

    // 2. MAGNETISMO MÓDULO-A-MÓDULO (colar móveis em sequência + alinhar fundo/frente!)
    if (chkMov.checked) {
      for (const o of moveis) {
        if (o.id === m.id) continue;
        const ohe = movHalfExtents(o);
        const oxMin = o.cx - ohe.hx, oxMax = o.cx + ohe.hx;
        const oyMin = o.cy - ohe.hy, oyMax = o.cy + ohe.hy;

        // Candidatos em X: colar esquerda-na-direita, direita-na-esquerda, ou alinhar bordas
        if (ny + he.hy >= oyMin - 0.35 && ny - he.hy <= oyMax + 0.35) {
          const candsX = [
            { delta: oxMax - (nx - he.hx), xline: oxMax },
            { delta: oxMin - (nx + he.hx), xline: oxMin },
            { delta: oxMin - (nx - he.hx), xline: oxMin },
            { delta: oxMax - (nx + he.hx), xline: oxMax }
          ];
          for (const c of candsX) {
            if (Math.abs(c.delta) < tolMov && Math.abs(c.delta) < bestDxAbs) {
              bestDxAbs = Math.abs(c.delta); bestDx = c.delta;
              guideX = { x1: c.xline, y1: Math.min(oyMin, ny - he.hy) - 0.25, x2: c.xline, y2: Math.max(oyMax, ny + he.hy) + 0.25, cor: '#38bdf8', tipo: 'mov', val: c.xline };
            }
          }
        }

        // Candidatos em Y: colar topo-na-base, base-no-topo, ou alinhar fundo/frente
        if (nx + he.hx >= oxMin - 0.35 && nx - he.hx <= oxMax + 0.35) {
          const candsY = [
            { delta: oyMax - (ny - he.hy), yline: oyMax },
            { delta: oyMin - (ny + he.hy), yline: oyMin },
            { delta: oyMin - (ny - he.hy), yline: oyMin },
            { delta: oyMax - (ny + he.hy), yline: oyMax }
          ];
          for (const c of candsY) {
            if (Math.abs(c.delta) < tolMov && Math.abs(c.delta) < bestDyAbs) {
              bestDyAbs = Math.abs(c.delta); bestDy = c.delta;
              guideY = { x1: Math.min(oxMin, nx - he.hx) - 0.25, y1: c.yline, x2: Math.max(oxMax, nx + he.hx) + 0.25, y2: c.yline, cor: '#38bdf8', tipo: 'mov', val: c.yline };
            }
          }
        }
      }
    }

    if (bestDx !== null) { nx += bestDx; snapGuides.push(guideX); }
    else if (chkGrid.checked) { nx = Math.round(nx * 20) / 20; }

    if (bestDy !== null) { ny += bestDy; snapGuides.push(guideY); }
    else if (chkGrid.checked) { ny = Math.round(ny * 20) / 20; }

    // Alvo de canto quando travou simultaneamente em X e Y!
    if (guideX && guideY) {
      snapCorners.push({ x: guideX.val, y: guideY.val, cor: (guideX.tipo === 'wall' && guideY.tipo === 'wall') ? '#4ade80' : '#38bdf8' });
    }

    return { x: Number(nx.toFixed(4)), y: Number(ny.toFixed(4)) };
  }

  function enviarPosicoes() {
    try {
      const parentWin = window.parent;
      const parentDoc = parentWin.document;
      const inputBridge = parentDoc.querySelector('input[aria-label="BRIDGE_PLANTA_MOV_2D"]');
      if (!inputBridge) {
        infoEl.textContent = '⚠️ Campo ponte BRIDGE_PLANTA_MOV_2D não encontrado.';
        return;
      }
      const payload = JSON.stringify({
        action: 'UPDATE_MOVEIS_2D',
        ts: Date.now(),
        moveis: moveis.map(function(m) {
          return { id: m.id, cx: Number(m.cx.toFixed(4)), cy: Number(m.cy.toFixed(4)), rotacao_graus: m.rotacao_graus };
        })
      });
      const setter = Object.getOwnPropertyDescriptor(parentWin.HTMLInputElement.prototype, 'value').set;
      inputBridge.focus();
      setter.call(inputBridge, payload);
      inputBridge.dispatchEvent(new parentWin.Event('input', { bubbles: true }));
      inputBridge.dispatchEvent(new parentWin.Event('change', { bubbles: true }));
      inputBridge.dispatchEvent(new parentWin.KeyboardEvent('keydown', { key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true }));
      inputBridge.blur();
      infoEl.textContent = '✅ Posições sincronizadas com o 3D e com as vistas!';
    } catch (err) {
      infoEl.textContent = 'Erro ao salvar: ' + String(err);
    }
  }

  function draw() {
    const rect = canvas.parentElement.getBoundingClientRect();
    const w = rect.width, h = rect.height;
    ctx.clearRect(0, 0, w, h);

    // Grade sutil 1m
    ctx.strokeStyle = 'rgba(148, 163, 184, 0.08)';
    ctx.lineWidth = 1;
    const xStart = Math.floor(s2w(0, 0).x);
    const xEnd = Math.ceil(s2w(w, 0).x);
    const yStart = Math.floor(s2w(0, h).y);
    const yEnd = Math.ceil(s2w(0, 0).y);
    for (let gx = xStart; gx <= xEnd; gx++) {
      const p = w2s(gx, 0);
      ctx.beginPath(); ctx.moveTo(p.x, 0); ctx.lineTo(p.x, h); ctx.stroke();
    }
    for (let gy = yStart; gy <= yEnd; gy++) {
      const p = w2s(0, gy);
      ctx.beginPath(); ctx.moveTo(0, p.y); ctx.lineTo(w, p.y); ctx.stroke();
    }

    // Ambientes
    ctx.font = 'bold 11px sans-serif';
    ctx.textAlign = 'center';
    for (const a of ambs) {
      if (a.poligono && a.poligono.length >= 3) {
        ctx.beginPath();
        a.poligono.forEach(function(pt, i) {
          const s = w2s(pt[0], pt[1]);
          if (i === 0) ctx.moveTo(s.x, s.y); else ctx.lineTo(s.x, s.y);
        });
        ctx.closePath();
        ctx.fillStyle = 'rgba(56, 189, 248, 0.06)';
        ctx.fill();
      }
      const c = w2s(a.cx, a.cy);
      ctx.fillStyle = 'rgba(148, 163, 184, 0.78)';
      ctx.fillText(a.nome, c.x, c.y);
    }

    // Paredes
    ctx.strokeStyle = '#f8fafc';
    ctx.lineWidth = 2.0;
    for (const pw of walls) {
      const a = w2s(pw.x1, pw.y1), b = w2s(pw.x2, pw.y2);
      ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
    }

    // Portas e Janelas
    for (const e of esqs) {
      const a = w2s(e.p1[0], e.p1[1]), b = w2s(e.p2[0], e.p2[1]);
      ctx.strokeStyle = e.tipo === 'Porta' ? '#fb923c' : '#38bdf8';
      ctx.lineWidth = 3.2;
      ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
    }

    // Guias magnéticas ativas (verde = parede/canto, ciano = módulo-a-módulo)
    if (snapGuides.length > 0) {
      ctx.save();
      ctx.setLineDash([6, 4]);
      ctx.lineWidth = 2.0;
      for (const g of snapGuides) {
        ctx.strokeStyle = g.cor || '#22c55e';
        const a = w2s(g.x1, g.y1), b = w2s(g.x2, g.y2);
        ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
      }
      ctx.restore();
    }

    // Alvos de canto/colagem
    for (const sc of snapCorners) {
      const p = w2s(sc.x, sc.y);
      ctx.strokeStyle = sc.cor;
      ctx.lineWidth = 2.2;
      ctx.beginPath(); ctx.arc(p.x, p.y, 7, 0, Math.PI * 2); ctx.stroke();
    }

    // Móveis
    for (const m of moveis) {
      const sel = m.id === selectedId;
      const cs = movCornersWorld(m).map(function(p) { return w2s(p.x, p.y); });

      ctx.beginPath();
      ctx.moveTo(cs[0].x, cs[0].y);
      ctx.lineTo(cs[1].x, cs[1].y);
      ctx.lineTo(cs[2].x, cs[2].y);
      ctx.lineTo(cs[3].x, cs[3].y);
      ctx.closePath();
      ctx.fillStyle = sel ? 'rgba(16, 185, 129, 0.44)' : 'rgba(16, 185, 129, 0.24)';
      ctx.fill();
      ctx.strokeStyle = sel ? '#fde047' : '#34d399';
      ctx.lineWidth = sel ? 2.6 : 1.7;
      ctx.stroke();

      // Aresta frontal amarela
      ctx.strokeStyle = '#fde047';
      ctx.lineWidth = 3.0;
      ctx.beginPath(); ctx.moveTo(cs[0].x, cs[0].y); ctx.lineTo(cs[1].x, cs[1].y); ctx.stroke();

      // Etiqueta
      const c = w2s(m.cx, m.cy);
      ctx.fillStyle = sel ? '#fef08a' : '#ecfdf5';
      ctx.font = 'bold 10.5px sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText(m.id, c.x, c.y + 4);
    }

    const selM = moveis.find(function(x) { return x.id === selectedId; });
    if (selM) {
      coordsEl.textContent = selM.id + ' (' + selM.nome + ') • X=' + selM.cx.toFixed(3) + 'm | Y=' + selM.cy.toFixed(3) + 'm | Z=' + Number(selM.z_base || 0).toFixed(2) + 'm | Rot=' + selM.rotacao_graus + '°';
    } else {
      coordsEl.textContent = '';
    }
  }

  function getPos(ev) {
    const r = canvas.getBoundingClientRect();
    return { x: ev.clientX - r.left, y: ev.clientY - r.top };
  }

  canvas.addEventListener('contextmenu', function(e) { e.preventDefault(); });

  canvas.addEventListener('mousedown', function(ev) {
    const p = getPos(ev);
    const wpt = s2w(p.x, p.y);
    if (ev.button === 2 || ev.button === 1) {
      isPanning = true;
      panStart = { x: p.x - cam.ox, y: p.y - cam.oy };
      canvas.classList.add('dragging');
      return;
    }
    for (let i = moveis.length - 1; i >= 0; i--) {
      if (pointInMov(wpt.x, wpt.y, moveis[i])) {
        selectedId = moveis[i].id;
        dragMov = moveis[i];
        dragOffsetW = { x: dragMov.cx - wpt.x, y: dragMov.cy - wpt.y };
        canvas.classList.add('dragging');
        draw();
        return;
      }
    }
    isPanning = true;
    panStart = { x: p.x - cam.ox, y: p.y - cam.oy };
    canvas.classList.add('dragging');
  });

  window.addEventListener('mousemove', function(ev) {
    if (!dragMov && !isPanning) return;
    const p = getPos(ev);
    if (isPanning) {
      cam.ox = p.x - panStart.x;
      cam.oy = p.y - panStart.y;
      draw();
      return;
    }
    if (dragMov) {
      const wpt = s2w(p.x, p.y);
      const snapped = aplicarSnapPrecisao(dragMov, wpt.x + dragOffsetW.x, wpt.y + dragOffsetW.y);
      dragMov.cx = snapped.x;
      dragMov.cy = snapped.y;
      draw();
    }
  });

  window.addEventListener('mouseup', function() {
    if (dragMov) {
      dragMov = null;
      snapGuides = [];
      snapCorners = [];
      canvas.classList.remove('dragging');
      draw();
      if (chkAuto.checked) enviarPosicoes();
    }
    if (isPanning) {
      isPanning = false;
      canvas.classList.remove('dragging');
    }
  });

  canvas.addEventListener('wheel', function(ev) {
    ev.preventDefault();
    const p = getPos(ev);
    const wBefore = s2w(p.x, p.y);
    const fator = ev.deltaY < 0 ? 1.14 : 0.88;
    cam.scale = Math.max(12, Math.min(450, cam.scale * fator));
    cam.ox = p.x - wBefore.x * cam.scale;
    cam.oy = p.y + wBefore.y * cam.scale;
    draw();
  }, { passive: false });

  function rotacionarSel(delta) {
    const m = moveis.find(function(x) { return x.id === selectedId; });
    if (!m) return;
    m.rotacao_graus = ((m.rotacao_graus + delta) % 360 + 360) % 360;
    const snapped = aplicarSnapPrecisao(m, m.cx, m.cy);
    m.cx = snapped.x;
    m.cy = snapped.y;
    snapGuides = [];
    snapCorners = [];
    draw();
    if (chkAuto.checked) enviarPosicoes();
  }

  document.getElementById('gvp-rot-l').onclick = function() { rotacionarSel(-90); };
  document.getElementById('gvp-rot-r').onclick = function() { rotacionarSel(90); };
  document.getElementById('gvp-fit').onclick = fitView;
  document.getElementById('gvp-save').onclick = enviarPosicoes;

  window.addEventListener('resize', resize);
  setTimeout(function() { resize(); fitView(); }, 60);
})();
</script>
"""


def renderizar_planta_moveis_2d(dados: dict) -> None:
    st.markdown(
        """
        <style>
        div[data-testid="stTextInput"]:has(input[aria-label="BRIDGE_PLANTA_MOV_2D"]) {
            opacity: 0.01 !important;
            height: 1px !important;
            width: 1px !important;
            overflow: hidden !important;
            position: fixed !important;
            bottom: 0px !important;
            right: 0px !important;
            pointer-events: none !important;
            z-index: -10 !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    st.text_input("BRIDGE_PLANTA_MOV_2D", key="bridge_planta_mov_2d_input", label_visibility="collapsed")

    pacote = {
        "bounds": dados.get("bounds_gerais", [0.0, 0.0, 10.0, 8.0]),
        "paredes": [
            {"x1": float(w["x1"]), "y1": float(w["y1"]), "x2": float(w["x2"]), "y2": float(w["y2"])}
            for w in dados.get("paredes", [])
        ],
        "esquadrias": [
            {"tipo": e["tipo"], "p1": list(e["p1_vao"]), "p2": list(e["p2_vao"])}
            for e in dados.get("esquadrias", [])
            if e.get("ativa", True)
        ],
        "ambientes": [
            {"nome": a["nome"], "cx": float(a["cx"]), "cy": float(a["cy"]), "poligono": a.get("poligono", [])}
            for a in dados.get("ambientes", [])
        ],
        "moveis": [
            {
                "id": m["id"],
                "nome": m.get("nome", m["id"]),
                "cx": float(m["cx"]),
                "cy": float(m["cy"]),
                "z_base": float(m.get("z_base", 0.0)),
                "largura": float(m["largura"]),
                "profundidade": float(m["profundidade"]),
                "rotacao_graus": float(m.get("rotacao_graus", 0.0)),
            }
            for m in dados.get("moveis", [])
            if m.get("ativo", True)
        ],
    }

    html_final = _TEMPLATE_HTML_PLANTA_2D.replace("__JSON_PLANTA__", _safe_json(pacote))
    components.html(html_final, height=560)
