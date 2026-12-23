"""
Editor Interativo 2D (HTML5 Canvas) para posicionamento ao vivo de:
- Pontos de Iluminação (Spots, Plafons, Pendentes, Arandelas e Fitas/Perfis LED lineares)
- Equipamentos de Climatização / HVAC (Evaporadoras e Condensadoras)

Comunica-se com o Streamlit via campo-ponte exclusivo (`BRIDGE_INFRA_2D_INPUT`).
"""

import json
import math
import streamlit as st
import streamlit.components.v1 as components

from motores.motor_gesso_iluminacao import (
    calcular_perimetro_led_gesso,
    normalizar_gesso_complexo,
    normalizar_ponto_iluminacao,
)
from motores.motor_infra_hvac import (
    calcular_rotas_frigorigenas,
    normalizar_equipamento_hvac,
)


def _safe_json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")


def _montar_dados_infra_2d(dados: dict, modo: str = "iluminacao") -> dict:
    paredes = [
        [round(float(w["x1"]), 4), round(float(w["y1"]), 4), round(float(w["x2"]), 4), round(float(w["y2"]), 4)]
        for w in dados.get("paredes", [])
    ]
    esquadrias = [
        {
            "tipo": str(e.get("tipo", "Porta")),
            "x1": round(float((e.get("p1_vao") or [0, 0])[0]), 4),
            "y1": round(float((e.get("p1_vao") or [0, 0])[1]), 4),
            "x2": round(float((e.get("p2_vao") or [0, 0])[0]), 4),
            "y2": round(float((e.get("p2_vao") or [0, 0])[1]), 4),
        }
        for e in dados.get("esquadrias", [])
        if e.get("ativa", True)
    ]
    ambientes = []
    amb_map = {}
    for a in dados.get("ambientes", []):
        amb_map[a["nome"]] = a
        ambientes.append(
            {
                "nome": str(a.get("nome", "")),
                "cx": round(float(a.get("cx", 0.0)), 4),
                "cy": round(float(a.get("cy", 0.0)), 4),
                "poly": [[round(float(pt[0]), 4), round(float(pt[1]), 4)] for pt in a.get("poligono", [])],
            }
        )

    sancas_led = []
    for i, g_in in enumerate(dados.get("gesso_complexo", []), start=1):
        g = normalizar_gesso_complexo(dict(g_in), idx=i)
        if not g["ativo"]:
            continue
        amb = amb_map.get(g["ambiente"])
        _, segs_l = calcular_perimetro_led_gesso(g, amb)
        for p1, p2 in segs_l:
            sancas_led.append([round(p1[0], 4), round(p1[1], 4), round(p2[0], 4), round(p2[1], 4)])

    itens_ilum = []
    for i, il_in in enumerate(dados.get("iluminacao", []), start=1):
        il = normalizar_ponto_iluminacao(dict(il_in), idx=i)
        if not il["ativo"]:
            continue
        itens_ilum.append(
            {
                "id": il["id"],
                "kind": "ILUM",
                "label": f"{il['id']} ({il['circuito']})",
                "modelo": il["modelo"],
                "cx": il["cx"],
                "cy": il["cy"],
                "rotacao_graus": il["rotacao_graus"],
                "linear": il["linear"],
                "comprimento_m": il["comprimento_m"],
            }
        )

    itens_hvac = []
    for i, eq_in in enumerate(dados.get("hvac", []), start=1):
        eq = normalizar_equipamento_hvac(dict(eq_in), idx=i)
        if not eq["ativo"]:
            continue
        itens_hvac.append(
            {
                "id": eq["id"],
                "kind": "HVAC",
                "label": f"{eq['id']} {eq['btu']//1000}k" if eq["btu"] > 0 else f"{eq['id']} COND",
                "modelo": eq["modelo"],
                "tipo": eq["tipo"],
                "cx": eq["cx"],
                "cy": eq["cy"],
                "largura": eq["largura"],
                "profundidade": eq["profundidade"],
                "rotacao_graus": eq["rotacao_graus"],
            }
        )

    rotas_hvac = [
        [round(r["p1"][0], 4), round(r["p1"][1], 4), round(r["p2"][0], 4), round(r["p2"][1], 4), r["comprimento_cobre_m"]]
        for r in calcular_rotas_frigorigenas(dados.get("hvac", []))
    ]

    b = dados.get("bounds_gerais")
    if b and len(b) == 4:
        bounds = [float(b[0]), float(b[1]), float(b[2]), float(b[3])]
    else:
        xs = [w[0] for w in paredes] + [w[2] for w in paredes]
        ys = [w[1] for w in paredes] + [w[3] for w in paredes]
        bounds = [min(xs), min(ys), max(xs), max(ys)] if (xs and ys) else [0.0, 0.0, 10.0, 8.0]

    return {
        "modo": modo,
        "bounds": [round(v, 4) for v in bounds],
        "paredes": paredes,
        "esquadrias": esquadrias,
        "ambientes": ambientes,
        "sancas_led": sancas_led,
        "iluminacao": itens_ilum,
        "hvac": itens_hvac,
        "rotas_hvac": rotas_hvac,
    }


def _reassociar_ponto_ambiente(dados: dict, x: float, y: float) -> str:
    from shapely.geometry import Point, Polygon

    pt = Point(x, y)
    for a in dados.get("ambientes", []):
        if len(a.get("poligono", [])) >= 4:
            if Polygon(a["poligono"]).buffer(0.20).contains(pt):
                return a["nome"]
    return ""


def processar_comando_planta_infra_2d(dados: dict) -> tuple[bool, str]:
    """Processa payloads JSON enviados pelas plantas 2D de Iluminação e HVAC."""
    cmd = None
    for key_in, key_last in (
        ("bridge_ilum_2d_input", "ultimo_cmd_ilum_2d_proc"),
        ("bridge_hvac_2d_input", "ultimo_cmd_hvac_2d_proc"),
    ):
        raw = st.session_state.get(key_in, "")
        if raw and raw != st.session_state.get(key_last, ""):
            st.session_state[key_last] = raw
            try:
                parsed = json.loads(raw)
                if parsed.get("action") == "UPDATE_INFRA_2D":
                    cmd = parsed
                    break
            except Exception:
                continue

    if cmd is None:
        return False, ""

    updates = cmd.get("itens") or []
    if not updates:
        return False, ""

    mapa_il = {str(x.get("id", "")): x for x in dados.get("iluminacao", [])}
    mapa_hv = {str(x.get("id", "")): x for x in dados.get("hvac", [])}
    alt_il = 0
    alt_hv = 0

    for u in updates:
        kind = str(u.get("kind", ""))
        uid = str(u.get("id", ""))
        if kind == "ILUM" and uid in mapa_il:
            alvo = mapa_il[uid]
            alvo["cx"] = round(float(u["cx"]), 4)
            alvo["cy"] = round(float(u["cy"]), 4)
            if "rotacao_graus" in u:
                alvo["rotacao_graus"] = round(float(u["rotacao_graus"]) % 360.0, 1)
            amb_n = _reassociar_ponto_ambiente(dados, alvo["cx"], alvo["cy"])
            if amb_n:
                alvo["ambiente"] = amb_n
            normalizar_ponto_iluminacao(alvo)
            alt_il += 1
        elif kind == "HVAC" and uid in mapa_hv:
            alvo = mapa_hv[uid]
            alvo["cx"] = round(float(u["cx"]), 4)
            alvo["cy"] = round(float(u["cy"]), 4)
            if "rotacao_graus" in u:
                alvo["rotacao_graus"] = round(float(u["rotacao_graus"]) % 360.0, 1)
            if alvo.get("tipo") != "condensadora":
                amb_n = _reassociar_ponto_ambiente(dados, alvo["cx"], alvo["cy"])
                if amb_n:
                    alvo["ambiente"] = amb_n
            normalizar_equipamento_hvac(alvo)
            alt_hv += 1

    if (alt_il + alt_hv) == 0:
        return False, ""

    if alt_il > 0:
        st.session_state["versao_editor_ilum"] = st.session_state.get("versao_editor_ilum", 0) + 1
    if alt_hv > 0:
        st.session_state["versao_editor_hvac"] = st.session_state.get("versao_editor_hvac", 0) + 1

    partes = []
    if alt_il:
        partes.append(f"{alt_il} ponto(s) de iluminação")
    if alt_hv:
        partes.append(f"{alt_hv} equipamento(s) de AC")
    return True, "Atualizado na planta 2D: " + " e ".join(partes) + "!"


_TEMPLATE_HTML_INFRA_2D = """
<div style="font-family:sans-serif; color:#e2e8f0; background:#0f172a; border:1px solid #334155; border-radius:10px; overflow:hidden; user-select:none;">
    <div style="display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:8px; padding:7px 12px; background:#1e293b; border-bottom:1px solid #334155; font-size:12px;">
        <div style="display:flex; flex-wrap:wrap; align-items:center; gap:6px;">
            <span style="font-weight:bold; color:__COR_TIT__;">__TITULO_BARRA__</span>
            <button id="i2d-rot-l" style="background:#334155; color:#fff; border:1px solid #475569; border-radius:6px; padding:4px 8px; cursor:pointer;">↺ -90°</button>
            <button id="i2d-rot-r" style="background:#334155; color:#fff; border:1px solid #475569; border-radius:6px; padding:4px 8px; cursor:pointer;">↻ +90°</button>
            <button id="i2d-fit" style="background:#334155; color:#fff; border:1px solid #475569; border-radius:6px; padding:4px 8px; cursor:pointer;">🎯 Enquadrar</button>
            <label style="display:inline-flex; align-items:center; gap:4px; cursor:pointer; color:#cbd5e1;">
                <input id="i2d-snap-grid" type="checkbox" checked /> Grade 5cm
            </label>
            <label style="display:inline-flex; align-items:center; gap:4px; cursor:pointer; color:#fde047;">
                <input id="i2d-auto-save" type="checkbox" /> Auto-salvar
            </label>
        </div>
        <button id="i2d-save-btn" style="background:#0284c7; color:#fff; border:none; border-radius:6px; padding:5px 12px; font-weight:bold; cursor:pointer; font-size:12px;">💾 Salvar Posições</button>
    </div>

    <div style="position:relative; width:100%; height:__CANVAS_H__px; background:#131c26;">
        <canvas id="gv-i2d-canvas" tabindex="0" style="display:block; width:100%; height:100%; cursor:grab; outline:none;"></canvas>
        <div id="i2d-hud" style="position:absolute; left:10px; bottom:10px; background:rgba(15,23,42,0.88); border:1px solid #334155; border-radius:6px; padding:5px 9px; font-size:11.5px; color:#cbd5e1; pointer-events:none;">
            Arraste o item • Duplo-clique = Mover selecionado p/ ponto • Tecla R = Girar 90° • Setas = Ajuste fino
        </div>
    </div>

    <div style="display:flex; justify-content:space-between; align-items:center; padding:5px 12px; background:#0b1220; border-top:1px solid #1e293b; font-size:11.5px; color:#94a3b8;">
        <span id="i2d-status-txt">🟢 Pronto — clique e arraste os itens diretamente sobre a planta.</span>
        <span style="color:#64748b;">render #__RENDER_SEQ__</span>
    </div>
</div>
<script>
(function() {
    const DATA = __JSON_INFRA__;
    const canvas = document.getElementById('gv-i2d-canvas');
    const ctx = canvas.getContext('2d');
    const statusTxt = document.getElementById('i2d-status-txt');
    const hudEl = document.getElementById('i2d-hud');
    const btnSave = document.getElementById('i2d-save-btn');
    const chkGrid = document.getElementById('i2d-snap-grid');
    const chkAuto = document.getElementById('i2d-auto-save');

    const parentWin = window.parent;
    const parentDoc = parentWin.document;
    const modo = DATA.modo || 'iluminacao';

    const editaveis = (modo === 'hvac' ? DATA.hvac : DATA.iluminacao).map(function(x) { return Object.assign({}, x); });
    const modificados = new Set();
    let selId = editaveis.length > 0 ? editaveis[0].id : null;

    const b = DATA.bounds || [0, 0, 10, 8];
    const minX = b[0], minY = b[1], maxX = b[2], maxY = b[3];

    let view = { scale: 45, panX: 40, panY: 40 };
    let dragging = null;
    let dragOff = { x: 0, y: 0 };
    let panning = false;
    let panStart = { sx: 0, sy: 0, px: 0, py: 0 };

    function setStatus(msg, cor) {
        if (statusTxt) {
            statusTxt.textContent = msg;
            statusTxt.style.color = cor || '#94a3b8';
        }
    }

    function atualizarBotao() {
        const n = modificados.size;
        btnSave.textContent = n > 0 ? ('💾 Salvar Posições (' + n + ')') : '💾 Salvar Posições';
        btnSave.style.background = n > 0 ? '#d97706' : '#0284c7';
    }

    function resizeCanvas() {
        const dpr = window.devicePixelRatio || 1;
        const r = canvas.getBoundingClientRect();
        canvas.width = Math.round(Math.max(300, r.width) * dpr);
        canvas.height = Math.round(Math.max(240, r.height) * dpr);
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }

    function fitView() {
        const r = canvas.getBoundingClientRect();
        const cw = Math.max(300, r.width), ch = Math.max(240, r.height);
        const pad = 34;
        const dx = Math.max(1.0, maxX - minX), dy = Math.max(1.0, maxY - minY);
        view.scale = Math.max(8, Math.min(400, Math.min((cw - 2 * pad) / dx, (ch - 2 * pad) / dy)));
        view.panX = 0.5 * (cw - dx * view.scale);
        view.panY = 0.5 * (ch - dy * view.scale);
        parentWin['__gvI2dView_' + modo] = Object.assign({}, view);
    }

    function w2s(wx, wy) { return [view.panX + (wx - minX) * view.scale, view.panY + (maxY - wy) * view.scale]; }
    function s2w(sx, sy) { return [minX + (sx - view.panX) / view.scale, maxY - (sy - view.panY) / view.scale]; }

    function snapCoord(x, y) {
        if (!chkGrid.checked) return [Number(x.toFixed(4)), Number(y.toFixed(4))];
        return [Number((Math.round(x / 0.05) * 0.05).toFixed(4)), Number((Math.round(y / 0.05) * 0.05).toFixed(4))];
    }

    function hitTest(wx, wy) {
        const tol = Math.max(0.18, 12.0 / view.scale);
        for (let i = editaveis.length - 1; i >= 0; i--) {
            const it = editaveis[i];
            if (Math.hypot(wx - it.cx, wy - it.cy) <= tol) return it;
            if (it.kind === 'HVAC') {
                const rad = (Number(it.rotacao_graus || 0) * Math.PI) / 180.0;
                const c = Math.cos(rad), s = Math.sin(rad);
                const rx = wx - it.cx, ry = wy - it.cy;
                const lu = rx * c + ry * s, ld = -rx * s + ry * c;
                if (Math.abs(lu) <= it.largura / 2 + 0.08 && Math.abs(ld) <= it.profundidade / 2 + 0.08) return it;
            }
        }
        return null;
    }

    function enviar(idsForcados) {
        const inputBridge = parentDoc.querySelector('input[aria-label="__BRIDGE_LABEL__"]');
        if (!inputBridge) {
            setStatus('🔴 Campo ponte BRIDGE_INFRA_2D_INPUT não encontrado.', '#f87171');
            return;
        }
        const ids = idsForcados && idsForcados.length ? idsForcados : Array.from(modificados);
        if (!ids.length) {
            setStatus('ℹ️ Nenhuma alteração pendente.', '#94a3b8');
            return;
        }
        const lista = editaveis
            .filter(function(it) { return ids.includes(it.id); })
            .map(function(it) {
                return { id: it.id, kind: it.kind, cx: Number(it.cx.toFixed(4)), cy: Number(it.cy.toFixed(4)), rotacao_graus: Number(it.rotacao_graus || 0) };
            });

        parentWin['__gvI2dView_' + modo] = Object.assign({}, view);
        const payload = JSON.stringify({ action: 'UPDATE_INFRA_2D', itens: lista, ts: Date.now() });
        const setter = Object.getOwnPropertyDescriptor(parentWin.HTMLInputElement.prototype, 'value').set;
        inputBridge.focus();
        setter.call(inputBridge, payload);
        inputBridge.dispatchEvent(new parentWin.Event('input', { bubbles: true }));
        inputBridge.dispatchEvent(new parentWin.Event('change', { bubbles: true }));
        inputBridge.dispatchEvent(new parentWin.KeyboardEvent('keydown', { key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true }));
        inputBridge.blur();

        modificados.clear();
        atualizarBotao();
        setStatus('✅ Salvando ' + lista.length + ' item(ns)...', '#4ade80');
    }

    function desenhar() {
        const r = canvas.getBoundingClientRect();
        const cw = r.width, ch = r.height;
        ctx.clearRect(0, 0, cw, ch);

        // Ambientes
        for (const a of (DATA.ambientes || [])) {
            if (a.poly && a.poly.length >= 3) {
                ctx.fillStyle = 'rgba(56, 189, 248, 0.05)';
                ctx.beginPath();
                for (let i = 0; i < a.poly.length; i++) {
                    const p = w2s(a.poly[i][0], a.poly[i][1]);
                    if (i === 0) ctx.moveTo(p[0], p[1]); else ctx.lineTo(p[0], p[1]);
                }
                ctx.closePath();
                ctx.fill();
            }
            const pc = w2s(a.cx, a.cy);
            ctx.fillStyle = 'rgba(148, 163, 184, 0.55)';
            ctx.font = '10.5px sans-serif';
            ctx.textAlign = 'center';
            ctx.textBaseline = 'middle';
            ctx.fillText(a.nome, pc[0], pc[1]);
        }

        // Paredes
        ctx.strokeStyle = '#e2e8f0';
        ctx.lineWidth = 1.9;
        ctx.beginPath();
        for (const w of (DATA.paredes || [])) {
            const a = w2s(w[0], w[1]), c = w2s(w[2], w[3]);
            ctx.moveTo(a[0], a[1]); ctx.lineTo(c[0], c[1]);
        }
        ctx.stroke();

        // Esquadrias
        for (const e of (DATA.esquadrias || [])) {
            const a = w2s(e.x1, e.y1), c = w2s(e.x2, e.y2);
            ctx.strokeStyle = e.tipo === 'Porta' ? '#fb923c' : '#38bdf8';
            ctx.lineWidth = 2.6;
            ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(c[0], c[1]); ctx.stroke();
        }

        // Sancas / Fitas LED de gesso (tracejado dourado)
        if (DATA.sancas_led && DATA.sancas_led.length) {
            ctx.save();
            ctx.strokeStyle = '#fbbf24';
            ctx.lineWidth = 2.0;
            ctx.setLineDash([6, 4]);
            ctx.beginPath();
            for (const s of DATA.sancas_led) {
                const a = w2s(s[0], s[1]), c = w2s(s[2], s[3]);
                ctx.moveTo(a[0], a[1]); ctx.lineTo(c[0], c[1]);
            }
            ctx.stroke();
            ctx.restore();
        }

        // Rotas frigorígenas HVAC (tracejado verde)
        if (modo === 'hvac' && DATA.rotas_hvac && DATA.rotas_hvac.length) {
            ctx.save();
            ctx.strokeStyle = '#34d399';
            ctx.lineWidth = 1.6;
            ctx.setLineDash([5, 4]);
            ctx.beginPath();
            for (const rt of DATA.rotas_hvac) {
                const a = w2s(rt[0], rt[1]), m = w2s(rt[2], rt[1]), c = w2s(rt[2], rt[3]);
                ctx.moveTo(a[0], a[1]); ctx.lineTo(m[0], m[1]); ctx.lineTo(c[0], c[1]);
            }
            ctx.stroke();
            ctx.restore();
        }

        // Itens editáveis
        for (const it of editaveis) {
            const ehSel = it.id === selId;
            const ehMod = modificados.has(it.id);
            const p = w2s(it.cx, it.cy);

            if (it.kind === 'ILUM') {
                if (it.linear) {
                    const rad = (Number(it.rotacao_graus || 0) * Math.PI) / 180.0;
                    const dx = 0.5 * it.comprimento_m * Math.cos(rad);
                    const dy = 0.5 * it.comprimento_m * Math.sin(rad);
                    const p1 = w2s(it.cx - dx, it.cy - dy), p2 = w2s(it.cx + dx, it.cy + dy);
                    ctx.strokeStyle = ehSel ? '#38bdf8' : (ehMod ? '#f97316' : '#facc15');
                    ctx.lineWidth = ehSel ? 5.0 : 3.5;
                    ctx.beginPath(); ctx.moveTo(p1[0], p1[1]); ctx.lineTo(p2[0], p2[1]); ctx.stroke();
                } else {
                    ctx.fillStyle = ehSel ? 'rgba(56, 189, 248, 0.45)' : (ehMod ? 'rgba(249, 115, 22, 0.45)' : 'rgba(250, 204, 21, 0.35)');
                    ctx.strokeStyle = ehSel ? '#38bdf8' : '#facc15';
                    ctx.lineWidth = ehSel ? 2.4 : 1.6;
                    ctx.beginPath(); ctx.arc(p[0], p[1], ehSel ? 9 : 7, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
                }
                ctx.fillStyle = ehSel ? '#ffffff' : '#fef08a';
                ctx.font = '10px sans-serif';
                ctx.textAlign = 'center';
                ctx.fillText(it.label, p[0], p[1] - 12);
            } else {
                const rad = (Number(it.rotacao_graus || 0) * Math.PI) / 180.0;
                const c = Math.cos(rad), s = Math.sin(rad);
                const hw = it.largura / 2, hd = it.profundidade / 2;
                const pts = [[-hw, -hd], [hw, -hd], [hw, hd], [-hw, hd]].map(function(q) {
                    return w2s(it.cx + q[0] * c - q[1] * s, it.cy + q[0] * s + q[1] * c);
                });
                const ehCond = it.tipo === 'condensadora';
                ctx.fillStyle = ehSel ? 'rgba(56, 189, 248, 0.42)' : (ehCond ? 'rgba(244, 63, 94, 0.35)' : 'rgba(6, 182, 212, 0.35)');
                ctx.strokeStyle = ehSel ? '#38bdf8' : (ehCond ? '#f43f5e' : '#22d3ee');
                ctx.lineWidth = ehSel ? 2.5 : 1.8;
                ctx.beginPath();
                ctx.moveTo(pts[0][0], pts[0][1]);
                for (let k = 1; k < 4; k++) ctx.lineTo(pts[k][0], pts[k][1]);
                ctx.closePath(); ctx.fill(); ctx.stroke();
                // Faixa frontal de insuflamento (amarela)
                ctx.strokeStyle = '#fde047';
                ctx.lineWidth = 2.6;
                ctx.beginPath(); ctx.moveTo(pts[0][0], pts[0][1]); ctx.lineTo(pts[1][0], pts[1][1]); ctx.stroke();

                ctx.fillStyle = '#ffffff';
                ctx.font = 'bold 10px sans-serif';
                ctx.textAlign = 'center';
                ctx.fillText(it.label, p[0], p[1] - 12);
            }
        }

        const itSel = editaveis.find(function(x) { return x.id === selId; });
        if (itSel && hudEl) {
            hudEl.textContent = itSel.label + ' (' + itSel.modelo + ') • X=' + itSel.cx.toFixed(2) + 'm Y=' + itSel.cy.toFixed(2) + 'm • Rot ' + Number(itSel.rotacao_graus || 0).toFixed(0) + '°';
        }
    }

    function getXY(evt) { const r = canvas.getBoundingClientRect(); return [evt.clientX - r.left, evt.clientY - r.top]; }
    canvas.addEventListener('contextmenu', function(e) { e.preventDefault(); });

    canvas.addEventListener('mousedown', function(e) {
        canvas.focus();
        const pt = getXY(e);
        if (e.button === 1 || e.button === 2 || e.shiftKey) {
            panning = true; panStart = { sx: pt[0], sy: pt[1], px: view.panX, py: view.panY }; canvas.style.cursor = 'grabbing'; return;
        }
        if (e.button !== 0) return;
        const wpt = s2w(pt[0], pt[1]);
        const hit = hitTest(wpt[0], wpt[1]);
        if (hit) {
            selId = hit.id; dragging = hit; dragOff = { x: wpt[0] - hit.cx, y: wpt[1] - hit.cy }; canvas.style.cursor = 'move'; desenhar();
        } else {
            panning = true; panStart = { sx: pt[0], sy: pt[1], px: view.panX, py: view.panY }; canvas.style.cursor = 'grabbing';
        }
    });

    canvas.addEventListener('dblclick', function(e) {
        const itSel = editaveis.find(function(x) { return x.id === selId; });
        if (!itSel) return;
        const wpt = s2w.apply(null, getXY(e));
        const sp = snapCoord(wpt[0], wpt[1]);
        itSel.cx = sp[0]; itSel.cy = sp[1];
        modificados.add(itSel.id); atualizarBotao(); desenhar();
        if (chkAuto.checked) enviar([itSel.id]);
    });

    window.addEventListener('mousemove', function(e) {
        const pt = getXY(e);
        if (dragging) {
            const wpt = s2w(pt[0], pt[1]);
            const sp = snapCoord(wpt[0] - dragOff.x, wpt[1] - dragOff.y);
            dragging.cx = sp[0]; dragging.cy = sp[1];
            modificados.add(dragging.id); atualizarBotao(); desenhar(); return;
        }
        if (panning) {
            view.panX = panStart.px + (pt[0] - panStart.sx);
            view.panY = panStart.py + (pt[1] - panStart.sy);
            parentWin['__gvI2dView_' + modo] = Object.assign({}, view);
            desenhar(); return;
        }
        const wpt = s2w(pt[0], pt[1]);
        canvas.style.cursor = hitTest(wpt[0], wpt[1]) ? 'move' : 'grab';
    });

    window.addEventListener('mouseup', function() {
        if (dragging) {
            const alvo = dragging; dragging = null; canvas.style.cursor = 'grab';
            if (chkAuto.checked) enviar([alvo.id]);
            else setStatus('🟡 ' + alvo.id + ' movido p/ (' + alvo.cx.toFixed(2) + ', ' + alvo.cy.toFixed(2) + '). Clique em Salvar Posições.', '#fbbf24');
        }
        if (panning) { panning = false; canvas.style.cursor = 'grab'; }
    });

    canvas.addEventListener('wheel', function(e) {
        e.preventDefault();
        const pt = getXY(e);
        const before = s2w(pt[0], pt[1]);
        view.scale = Math.max(8, Math.min(500, view.scale * (e.deltaY < 0 ? 1.15 : 1 / 1.15)));
        const after = w2s(before[0], before[1]);
        view.panX += pt[0] - after[0]; view.panY += pt[1] - after[1];
        parentWin['__gvI2dView_' + modo] = Object.assign({}, view);
        desenhar();
    }, { passive: false });

    function girarSel(delta) {
        const it = editaveis.find(function(x) { return x.id === selId; });
        if (!it) return;
        it.rotacao_graus = (((Number(it.rotacao_graus || 0) + delta) % 360) + 360) % 360;
        modificados.add(it.id); atualizarBotao(); desenhar();
        if (chkAuto.checked) enviar([it.id]);
    }

    document.getElementById('i2d-rot-l').addEventListener('click', function() { girarSel(-90); });
    document.getElementById('i2d-rot-r').addEventListener('click', function() { girarSel(90); });
    document.getElementById('i2d-fit').addEventListener('click', function() { fitView(); desenhar(); });
    btnSave.addEventListener('click', function() { enviar(); });

    canvas.addEventListener('keydown', function(e) {
        const it = editaveis.find(function(x) { return x.id === selId; });
        if (!it) return;
        const passo = e.shiftKey ? 0.01 : 0.05;
        if (e.key === 'r' || e.key === 'R') { girarSel(e.shiftKey ? -90 : 90); e.preventDefault(); return; }
        let m = false;
        if (e.key === 'ArrowLeft') { it.cx = Number((it.cx - passo).toFixed(4)); m = true; }
        else if (e.key === 'ArrowRight') { it.cx = Number((it.cx + passo).toFixed(4)); m = true; }
        else if (e.key === 'ArrowUp') { it.cy = Number((it.cy + passo).toFixed(4)); m = true; }
        else if (e.key === 'ArrowDown') { it.cy = Number((it.cy - passo).toFixed(4)); m = true; }
        if (m) { e.preventDefault(); modificados.add(it.id); atualizarBotao(); desenhar(); }
    });

    resizeCanvas();
    if (parentWin['__gvI2dView_' + modo] && parentWin['__gvI2dView_' + modo].scale) {
        view = Object.assign({}, parentWin['__gvI2dView_' + modo]);
    } else {
        fitView();
    }
    atualizarBotao();
    desenhar();
})();
</script>
"""


def renderizar_editor_planta_infra_2d(dados: dict, modo: str = "iluminacao", altura_canvas: int = 440) -> None:
    """Renderiza o editor 2D interativo para Iluminação (`modo='iluminacao'`) ou Climatização (`modo='hvac'`)."""
    eh_hvac = modo == "hvac"
    bridge_lbl = "BRIDGE_HVAC_2D_INPUT" if eh_hvac else "BRIDGE_ILUM_2D_INPUT"
    bridge_key = "bridge_hvac_2d_input" if eh_hvac else "bridge_ilum_2d_input"

    st.markdown(
        f"""
        <style>
        div[data-testid="stTextInput"]:has(input[aria-label="{bridge_lbl}"]) {{
            opacity: 0.01 !important;
            height: 1px !important;
            width: 1px !important;
            overflow: hidden !important;
            position: fixed !important;
            bottom: 0px !important;
            right: 0px !important;
            pointer-events: none !important;
            z-index: -10 !important;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )
    st.text_input(bridge_lbl, key=bridge_key, label_visibility="collapsed")

    pacote = _montar_dados_infra_2d(dados, modo=modo)
    seq_key = f"_gv_i2d_seq_{modo}"
    st.session_state[seq_key] = st.session_state.get(seq_key, 0) + 1
    seq = st.session_state[seq_key]

    tit = "❄️ Planta 2D — Ar-Condicionado (Evap. & Cond.)" if eh_hvac else "💡 Planta 2D — Iluminação & Sancas LED"
    cor_t = "#22d3ee" if eh_hvac else "#facc15"

    html_out = (
        _TEMPLATE_HTML_INFRA_2D
        .replace("__BRIDGE_LABEL__", bridge_lbl)
        .replace("__TITULO_BARRA__", tit)
        .replace("__COR_TIT__", cor_t)
        .replace("__CANVAS_H__", str(int(altura_canvas)))
        .replace("__RENDER_SEQ__", str(seq))
        .replace("__JSON_INFRA__", _safe_json(pacote))
    )
    components.html(html_out, height=int(altura_canvas) + 86)
