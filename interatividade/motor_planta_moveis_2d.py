import json
import streamlit as st
import streamlit.components.v1 as components

try:
    import motor_moveis as mmov
except Exception:
    mmov = None


def _safe_json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")


def _montar_dados_planta_2d(dados: dict) -> dict:
    paredes = [
        [
            round(float(w["x1"]), 4),
            round(float(w["y1"]), 4),
            round(float(w["x2"]), 4),
            round(float(w["y2"]), 4),
        ]
        for w in dados.get("paredes", [])
    ]

    esquadrias = []
    for e in dados.get("esquadrias", []):
        if not e.get("ativa", True):
            continue
        p1 = e.get("p1_vao") or [e.get("cx", 0.0), e.get("cy", 0.0)]
        p2 = e.get("p2_vao") or [e.get("cx", 0.0), e.get("cy", 0.0)]
        esquadrias.append(
            {
                "id": str(e.get("id", "")),
                "tipo": str(e.get("tipo", "Porta")),
                "x1": round(float(p1[0]), 4),
                "y1": round(float(p1[1]), 4),
                "x2": round(float(p2[0]), 4),
                "y2": round(float(p2[1]), 4),
            }
        )

    pilares = [
        {
            "cx": round(float(p["cx"]), 4),
            "cy": round(float(p["cy"]), 4),
            "bx": round(float(p.get("bx", 0.20)), 4),
            "by": round(float(p.get("by", 0.20)), 4),
        }
        for p in dados.get("pilares", [])
    ]

    eletrica = [
        {
            "id": str(el.get("id", "")),
            "x": round(float(el["x"]), 4),
            "y": round(float(el["y"]), 4),
            "h": round(float(el.get("altura_m", 0.30)), 2),
        }
        for el in dados.get("eletrica", [])
        if el.get("ativa", True)
    ]

    ambientes = []
    for a in dados.get("ambientes", []):
        poly = [[round(float(pt[0]), 4), round(float(pt[1]), 4)] for pt in a.get("poligono", [])]
        ambientes.append(
            {
                "nome": str(a.get("nome", "")),
                "cx": round(float(a.get("cx", 0.0)), 4),
                "cy": round(float(a.get("cy", 0.0)), 4),
                "area": round(float(a.get("area", 0.0)), 2),
                "poly": poly,
            }
        )

    moveis = []
    for i, mv in enumerate(dados.get("moveis", []), start=1):
        m = mmov.normalizar_movel_dict(dict(mv), idx=i) if mmov else dict(mv)
        if not m.get("ativo", True):
            continue
        moveis.append(
            {
                "id": str(m["id"]),
                "nome": str(m.get("nome", m["id"])),
                "categoria": str(m.get("categoria", "")),
                "ambiente": str(m.get("ambiente", "")),
                "cx": round(float(m["cx"]), 4),
                "cy": round(float(m["cy"]), 4),
                "largura": round(float(m["largura"]), 4),
                "profundidade": round(float(m["profundidade"]), 4),
                "altura": round(float(m["altura"]), 4),
                "z_base": round(float(m.get("z_base", 0.0)), 4),
                "rotacao_graus": round(float(m.get("rotacao_graus", 0.0)), 1),
                "tipo_frente": str(m.get("tipo_frente", "Portas de Abrir")),
            }
        )

    b = dados.get("bounds_gerais")
    if b and len(b) == 4:
        bounds = [float(b[0]), float(b[1]), float(b[2]), float(b[3])]
    else:
        xs = [w[0] for w in paredes] + [w[2] for w in paredes] + [m["cx"] for m in moveis]
        ys = [w[1] for w in paredes] + [w[3] for w in paredes] + [m["cy"] for m in moveis]
        bounds = [min(xs), min(ys), max(xs), max(ys)] if (xs and ys) else [0.0, 0.0, 10.0, 8.0]

    return {
        "bounds": [round(v, 4) for v in bounds],
        "paredes": paredes,
        "esquadrias": esquadrias,
        "pilares": pilares,
        "eletrica": eletrica,
        "ambientes": ambientes,
        "moveis": moveis,
    }


def processar_comando_planta_moveis_2d(dados: dict, reassociar_fn=None) -> tuple[bool, str]:
    """
    Aplica o payload JSON enviado pelo editor interativo 2D (`BRIDGE_MOV_2D_INPUT`).
    Retorna `(houve_alteracao, mensagem_toast)`.
    """
    raw = st.session_state.get("bridge_mov_2d_input", "")
    if not raw or raw == st.session_state.get("ultimo_cmd_mov_2d_proc", ""):
        return False, ""

    st.session_state["ultimo_cmd_mov_2d_proc"] = raw
    try:
        cmd = json.loads(raw)
    except Exception:
        return False, ""

    if cmd.get("action") != "UPDATE_MOVEIS_2D":
        return False, ""

    updates = cmd.get("moveis") or []
    if not isinstance(updates, list) or not updates:
        return False, ""

    mapa_mov = {str(m.get("id", "")): m for m in dados.get("moveis", [])}
    alterados = 0
    for u in updates:
        mid = str(u.get("id", ""))
        alvo = mapa_mov.get(mid)
        if not alvo:
            continue
        if "cx" in u:
            alvo["cx"] = round(float(u["cx"]), 4)
        if "cy" in u:
            alvo["cy"] = round(float(u["cy"]), 4)
        if "rotacao_graus" in u:
            alvo["rotacao_graus"] = round(float(u["rotacao_graus"]) % 360.0, 1)
        if "largura" in u:
            alvo["largura"] = round(max(0.25, min(12.0, float(u["largura"]))), 4)
        if "profundidade" in u:
            alvo["profundidade"] = round(max(0.15, min(4.0, float(u["profundidade"]))), 4)
        if mmov:
            mmov.normalizar_movel_dict(alvo)
        alterados += 1

    if alterados == 0:
        return False, ""

    if callable(reassociar_fn):
        try:
            reassociar_fn(dados, preservar_validos=False)
        except Exception:
            pass

    st.session_state["versao_editor_mov"] = st.session_state.get("versao_editor_mov", 0) + 1
    msg = (
        f"Posição de {alterados} móvel(is) atualizada na planta 2D (3D e vistas sincronizados)!"
        if alterados > 1
        else f"Móvel {updates[0].get('id', '')} reposicionado na planta 2D!"
    )
    return True, msg


_TEMPLATE_HTML_PLANTA_2D = """
<div id="gv-m2d-root" style="font-family:sans-serif; color:#e2e8f0; background:#0f172a; border:1px solid #334155; border-radius:10px; overflow:hidden; user-select:none;">
    <div style="display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:8px; padding:8px 12px; background:#1e293b; border-bottom:1px solid #334155; font-size:12px;">
        <div style="display:flex; flex-wrap:wrap; align-items:center; gap:6px;">
            <span style="font-weight:bold; color:#34d399;">📐 Planta Interativa 2D</span>
            <button id="m2d-rot-l" title="Girar -90° (Shift+R)" style="background:#334155; color:#fff; border:1px solid #475569; border-radius:6px; padding:4px 8px; cursor:pointer; font-size:12px;">↺ -90°</button>
            <button id="m2d-rot-r" title="Girar +90° (Tecla R)" style="background:#334155; color:#fff; border:1px solid #475569; border-radius:6px; padding:4px 8px; cursor:pointer; font-size:12px;">↻ +90°</button>
            <button id="m2d-fit" title="Enquadrar planta inteira" style="background:#334155; color:#fff; border:1px solid #475569; border-radius:6px; padding:4px 8px; cursor:pointer; font-size:12px;">🎯 Enquadrar</button>
            <label style="display:inline-flex; align-items:center; gap:4px; margin-left:4px; cursor:pointer; color:#cbd5e1;">
                <input id="m2d-snap-wall" type="checkbox" checked /> Encostar paredes
            </label>
            <label style="display:inline-flex; align-items:center; gap:4px; cursor:pointer; color:#cbd5e1;">
                <input id="m2d-snap-grid" type="checkbox" checked /> Grade 5cm
            </label>
            <label style="display:inline-flex; align-items:center; gap:4px; cursor:pointer; color:#fde047;">
                <input id="m2d-auto-save" type="checkbox" /> Auto-salvar ao soltar
            </label>
        </div>
        <div style="display:flex; align-items:center; gap:8px;">
            <button id="m2d-save-btn" style="background:#059669; color:#fff; border:none; border-radius:6px; padding:5px 12px; font-weight:bold; cursor:pointer; font-size:12px;">💾 Salvar Posições</button>
        </div>
    </div>

    <div style="position:relative; width:100%; height:__CANVAS_H__px; background:#16202a;">
        <canvas id="gv-m2d-canvas" tabindex="0" style="display:block; width:100%; height:100%; cursor:grab; outline:none;"></canvas>
        <div id="m2d-hud" style="position:absolute; left:10px; bottom:10px; background:rgba(15,23,42,0.88); border:1px solid #334155; border-radius:6px; padding:5px 9px; font-size:11.5px; color:#cbd5e1; pointer-events:none;">
            Arraste o móvel • Duplo-clique no piso = Mover selecionado para o ponto • Scroll = Zoom • Setas = Ajuste fino • Tecla R = Girar 90°
        </div>
    </div>

    <div id="m2d-status" style="display:flex; justify-content:space-between; align-items:center; padding:5px 12px; background:#0b1220; border-top:1px solid #1e293b; font-size:11.5px; color:#94a3b8;">
        <span id="m2d-status-txt">🟢 Pronto — clique e arraste qualquer móvel verde ou dê duplo-clique no piso para reposicionar o móvel selecionado.</span>
        <span style="color:#64748b;">render #__RENDER_SEQ__</span>
    </div>
</div>

<script>
(function() {
    const DATA = __JSON_PLANTA__;
    const canvas = document.getElementById('gv-m2d-canvas');
    const ctx = canvas.getContext('2d');
    const statusTxt = document.getElementById('m2d-status-txt');
    const hudEl = document.getElementById('m2d-hud');
    const btnSave = document.getElementById('m2d-save-btn');
    const chkWall = document.getElementById('m2d-snap-wall');
    const chkGrid = document.getElementById('m2d-snap-grid');
    const chkAuto = document.getElementById('m2d-auto-save');

    const parentWin = window.parent;
    const parentDoc = parentWin.document;

    if (parentWin.__gvM2dPrefs) {
        chkWall.checked = parentWin.__gvM2dPrefs.wall !== false;
        chkGrid.checked = parentWin.__gvM2dPrefs.grid !== false;
        chkAuto.checked = Boolean(parentWin.__gvM2dPrefs.auto);
    }
    function salvarPrefs() {
        parentWin.__gvM2dPrefs = {
            wall: chkWall.checked,
            grid: chkGrid.checked,
            auto: chkAuto.checked
        };
    }
    chkWall.addEventListener('change', salvarPrefs);
    chkGrid.addEventListener('change', salvarPrefs);
    chkAuto.addEventListener('change', salvarPrefs);

    const moveis = (DATA.moveis || []).map(function(m) { return Object.assign({}, m); });
    const modificados = new Set();
    let selId = (parentWin.__gvM2dSelId && moveis.some(function(m) { return m.id === parentWin.__gvM2dSelId; }))
        ? parentWin.__gvM2dSelId
        : (moveis.length > 0 ? moveis[0].id : null);

    const b = DATA.bounds || [0, 0, 10, 8];
    const minX = b[0], minY = b[1], maxX = b[2], maxY = b[3];

    let view = { scale: 45, panX: 40, panY: 40 };
    let draggingMov = null;
    let dragOff = { x: 0, y: 0 };
    let panning = false;
    let panStart = { sx: 0, sy: 0, px: 0, py: 0 };
    let snapGuides = [];

    function setStatus(msg, cor) {
        if (statusTxt) {
            statusTxt.textContent = msg;
            statusTxt.style.color = cor || '#94a3b8';
        }
    }

    function atualizarBotaoSalvar() {
        const n = modificados.size;
        if (n > 0) {
            btnSave.textContent = '💾 Salvar Posições (' + n + ' pendente' + (n > 1 ? 's' : '') + ')';
            btnSave.style.background = '#d97706';
        } else {
            btnSave.textContent = '💾 Salvar Posições';
            btnSave.style.background = '#059669';
        }
    }

    function resizeCanvas() {
        const dpr = window.devicePixelRatio || 1;
        const rect = canvas.getBoundingClientRect();
        const cw = Math.max(300, Math.round(rect.width));
        const ch = Math.max(260, Math.round(rect.height));
        canvas.width = Math.round(cw * dpr);
        canvas.height = Math.round(ch * dpr);
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        return { cw: cw, ch: ch };
    }

    function fitView() {
        const rect = canvas.getBoundingClientRect();
        const cw = Math.max(300, rect.width);
        const ch = Math.max(260, rect.height);
        const pad = 36;
        const dx = Math.max(1.0, maxX - minX);
        const dy = Math.max(1.0, maxY - minY);
        const sc = Math.min((cw - 2 * pad) / dx, (ch - 2 * pad) / dy);
        view.scale = Math.max(8, Math.min(400, sc));
        view.panX = 0.5 * (cw - dx * view.scale);
        view.panY = 0.5 * (ch - dy * view.scale);
        parentWin.__gvM2dView = Object.assign({}, view);
    }

    function w2s(wx, wy) {
        return [view.panX + (wx - minX) * view.scale, view.panY + (maxY - wy) * view.scale];
    }

    function s2w(sx, sy) {
        return [minX + (sx - view.panX) / view.scale, maxY - (sy - view.panY) / view.scale];
    }

    function eixosMovel(m) {
        const rad = (Number(m.rotacao_graus || 0) * Math.PI) / 180.0;
        const c = Math.cos(rad), s = Math.sin(rad);
        return { ux: c, uy: s, dx: -s, dy: c };
    }

    function cantosMovel(m) {
        const e = eixosMovel(m);
        const hw = m.largura / 2.0, hd = m.profundidade / 2.0;
        const pts = [[-hw, -hd], [hw, -hd], [hw, hd], [-hw, hd]];
        return pts.map(function(p) {
            return [m.cx + p[0] * e.ux + p[1] * e.dx, m.cy + p[0] * e.uy + p[1] * e.dy];
        });
    }

    function pontoNoMovel(wx, wy, m) {
        const e = eixosMovel(m);
        const rx = wx - m.cx, ry = wy - m.cy;
        const lu = rx * e.ux + ry * e.uy;
        const ld = rx * e.dx + ry * e.dy;
        const tol = Math.max(0.06, 8.0 / view.scale);
        return Math.abs(lu) <= (m.largura / 2.0 + tol) && Math.abs(ld) <= (m.profundidade / 2.0 + tol);
    }

    function encontrarMovelEm(wx, wy) {
        for (let i = moveis.length - 1; i >= 0; i--) {
            if (pontoNoMovel(wx, wy, moveis[i])) return moveis[i];
        }
        return null;
    }

    function aplicarSnap(m, nx, ny) {
        snapGuides = [];
        let cx = nx, cy = ny;
        if (chkGrid.checked) {
            cx = Math.round(cx / 0.05) * 0.05;
            cy = Math.round(cy / 0.05) * 0.05;
        }

        if (chkWall.checked && DATA.paredes && DATA.paredes.length > 0) {
            const rad = (Number(m.rotacao_graus || 0) * Math.PI) / 180.0;
            const c = Math.abs(Math.cos(rad)), s = Math.abs(Math.sin(rad));
            const hx = 0.5 * (m.largura * c + m.profundidade * s);
            const hy = 0.5 * (m.largura * s + m.profundidade * c);
            const snapTol = 0.22;
            const folga = 0.005;

            let bestDx = snapTol, snapCx = null, guideX = null;
            let bestDy = snapTol, snapCy = null, guideY = null;

            for (const w of DATA.paredes) {
                const x1 = w[0], y1 = w[1], x2 = w[2], y2 = w[3];
                const dxs = Math.abs(x2 - x1), dys = Math.abs(y2 - y1);

                if (dys < 0.05 && dxs > 0.15) {
                    const yw = 0.5 * (y1 + y2);
                    const xa = Math.min(x1, x2), xb = Math.max(x1, x2);
                    if ((cx + hx) >= (xa - 0.15) && (cx - hx) <= (xb + 0.15)) {
                        const dTop = Math.abs(yw - (cy + hy));
                        if (dTop < bestDy) {
                            bestDy = dTop;
                            snapCy = yw - hy - folga;
                            guideY = [xa, yw, xb, yw];
                        }
                        const dBot = Math.abs((cy - hy) - yw);
                        if (dBot < bestDy) {
                            bestDy = dBot;
                            snapCy = yw + hy + folga;
                            guideY = [xa, yw, xb, yw];
                        }
                    }
                }
                if (dxs < 0.05 && dys > 0.15) {
                    const xw = 0.5 * (x1 + x2);
                    const ya = Math.min(y1, y2), yb = Math.max(y1, y2);
                    if ((cy + hy) >= (ya - 0.15) && (cy - hy) <= (yb + 0.15)) {
                        const dDir = Math.abs(xw - (cx + hx));
                        if (dDir < bestDx) {
                            bestDx = dDir;
                            snapCx = xw - hx - folga;
                            guideX = [xw, ya, xw, yb];
                        }
                        const dEsq = Math.abs((cx - hx) - xw);
                        if (dEsq < bestDx) {
                            bestDx = dEsq;
                            snapCx = xw + hx + folga;
                            guideX = [xw, ya, xw, yb];
                        }
                    }
                }
            }

            if (snapCx !== null) { cx = snapCx; if (guideX) snapGuides.push(guideX); }
            if (snapCy !== null) { cy = snapCy; if (guideY) snapGuides.push(guideY); }
        }
        return [Number(cx.toFixed(4)), Number(cy.toFixed(4))];
    }

    function enviarAtualizacao(listaIds) {
        const inputBridge = parentDoc.querySelector('input[aria-label="BRIDGE_MOV_2D_INPUT"]');
        if (!inputBridge) {
            setStatus('🔴 Campo ponte BRIDGE_MOV_2D_INPUT não encontrado.', '#f87171');
            return;
        }
        const ids = listaIds && listaIds.length ? listaIds : Array.from(modificados);
        if (ids.length === 0) {
            setStatus('ℹ️ Nenhuma alteração pendente para salvar.', '#94a3b8');
            return;
        }
        const payloadList = moveis
            .filter(function(m) { return ids.includes(m.id); })
            .map(function(m) {
                return {
                    id: m.id,
                    cx: Number(m.cx.toFixed(4)),
                    cy: Number(m.cy.toFixed(4)),
                    rotacao_graus: Number(m.rotacao_graus)
                };
            });

        parentWin.__gvM2dView = Object.assign({}, view);
        parentWin.__gvM2dSelId = selId;

        const payload = JSON.stringify({
            action: 'UPDATE_MOVEIS_2D',
            moveis: payloadList,
            ts: Date.now()
        });
        const setter = Object.getOwnPropertyDescriptor(parentWin.HTMLInputElement.prototype, 'value').set;
        inputBridge.focus();
        setter.call(inputBridge, payload);
        inputBridge.dispatchEvent(new parentWin.Event('input', { bubbles: true }));
        inputBridge.dispatchEvent(new parentWin.Event('change', { bubbles: true }));
        inputBridge.dispatchEvent(new parentWin.KeyboardEvent('keydown', { key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true }));
        inputBridge.blur();

        modificados.clear();
        atualizarBotaoSalvar();
        setStatus('✅ Enviando ' + payloadList.length + ' móvel(is) para atualizar o 3D e as vistas...', '#4ade80');
    }

    function desenhar() {
        const rect = canvas.getBoundingClientRect();
        const cw = rect.width, ch = rect.height;
        ctx.clearRect(0, 0, cw, ch);

        // 1. Grade de fundo
        const passo = view.scale >= 65 ? 0.5 : 1.0;
        const w0 = s2w(0, ch), w1 = s2w(cw, 0);
        const gx0 = Math.floor(w0[0] / passo) * passo;
        const gy0 = Math.floor(w0[1] / passo) * passo;
        ctx.strokeStyle = 'rgba(148, 163, 184, 0.10)';
        ctx.lineWidth = 1;
        ctx.beginPath();
        for (let gx = gx0; gx <= w1[0]; gx += passo) {
            const p = w2s(gx, 0);
            ctx.moveTo(p[0], 0);
            ctx.lineTo(p[0], ch);
        }
        for (let gy = gy0; gy <= w1[1]; gy += passo) {
            const p = w2s(0, gy);
            ctx.moveTo(0, p[1]);
            ctx.lineTo(cw, p[1]);
        }
        ctx.stroke();

        // 2. Ambientes
        for (const a of (DATA.ambientes || [])) {
            if (a.poly && a.poly.length >= 3) {
                ctx.fillStyle = 'rgba(56, 189, 248, 0.06)';
                ctx.beginPath();
                for (let i = 0; i < a.poly.length; i++) {
                    const p = w2s(a.poly[i][0], a.poly[i][1]);
                    if (i === 0) ctx.moveTo(p[0], p[1]); else ctx.lineTo(p[0], p[1]);
                }
                ctx.closePath();
                ctx.fill();
            }
            const pc = w2s(a.cx, a.cy);
            ctx.fillStyle = 'rgba(147, 197, 253, 0.65)';
            ctx.font = '11px sans-serif';
            ctx.textAlign = 'center';
            ctx.textBaseline = 'middle';
            ctx.fillText(a.nome, pc[0], pc[1]);
        }

        // 3. Paredes
        ctx.strokeStyle = '#f8fafc';
        ctx.lineWidth = 2.0;
        ctx.beginPath();
        for (const w of (DATA.paredes || [])) {
            const a = w2s(w[0], w[1]), c = w2s(w[2], w[3]);
            ctx.moveTo(a[0], a[1]);
            ctx.lineTo(c[0], c[1]);
        }
        ctx.stroke();

        // 4. Portas (laranja) e Janelas (azul)
        for (const e of (DATA.esquadrias || [])) {
            const a = w2s(e.x1, e.y1), c = w2s(e.x2, e.y2);
            ctx.strokeStyle = e.tipo === 'Porta' ? '#fb923c' : '#38bdf8';
            ctx.lineWidth = 3.2;
            ctx.beginPath();
            ctx.moveTo(a[0], a[1]);
            ctx.lineTo(c[0], c[1]);
            ctx.stroke();
        }

        // 5. Pilares
        ctx.fillStyle = 'rgba(251, 191, 36, 0.35)';
        ctx.strokeStyle = '#fbbf24';
        ctx.lineWidth = 1.2;
        for (const p of (DATA.pilares || [])) {
            const p0 = w2s(p.cx - p.bx / 2, p.cy + p.by / 2);
            const p1 = w2s(p.cx + p.bx / 2, p.cy - p.by / 2);
            ctx.fillRect(p0[0], p0[1], p1[0] - p0[0], p1[1] - p0[1]);
            ctx.strokeRect(p0[0], p0[1], p1[0] - p0[0], p1[1] - p0[1]);
        }

        // 6. Pontos elétricos
        ctx.fillStyle = '#f43f5e';
        for (const el of (DATA.eletrica || [])) {
            const pe = w2s(el.x, el.y);
            ctx.beginPath();
            ctx.arc(pe[0], pe[1], 3.3, 0, Math.PI * 2);
            ctx.fill();
        }

        // 7. Guias de snap na parede
        if (snapGuides.length > 0) {
            ctx.save();
            ctx.strokeStyle = '#22c55e';
            ctx.lineWidth = 2.0;
            ctx.setLineDash([6, 4]);
            ctx.beginPath();
            for (const g of snapGuides) {
                const a = w2s(g[0], g[1]), c = w2s(g[2], g[3]);
                ctx.moveTo(a[0], a[1]);
                ctx.lineTo(c[0], c[1]);
            }
            ctx.stroke();
            ctx.restore();
        }

        // 8. Móveis paramétricos
        for (const m of moveis) {
            const ehSel = m.id === selId;
            const ehMod = modificados.has(m.id);
            const cs = cantosMovel(m).map(function(pt) { return w2s(pt[0], pt[1]); });

            ctx.fillStyle = ehSel ? 'rgba(56, 189, 248, 0.36)' : (ehMod ? 'rgba(251, 191, 36, 0.30)' : 'rgba(16, 185, 129, 0.28)');
            ctx.strokeStyle = ehSel ? '#38bdf8' : (ehMod ? '#fbbf24' : '#10b981');
            ctx.lineWidth = ehSel ? 2.6 : 1.7;
            ctx.beginPath();
            ctx.moveTo(cs[0][0], cs[0][1]);
            for (let i = 1; i < cs.length; i++) ctx.lineTo(cs[i][0], cs[i][1]);
            ctx.closePath();
            ctx.fill();
            ctx.stroke();

            // Faixa frontal amarela (lado das portas)
            ctx.strokeStyle = '#fde047';
            ctx.lineWidth = ehSel ? 3.2 : 2.2;
            ctx.beginPath();
            ctx.moveTo(cs[0][0], cs[0][1]);
            ctx.lineTo(cs[1][0], cs[1][1]);
            ctx.stroke();

            // Seta de frente apontando para fora
            const e = eixosMovel(m);
            const hd = m.profundidade / 2.0;
            const pF0 = w2s(m.cx - hd * e.dx, m.cy - hd * e.dy);
            const pF1 = w2s(m.cx - (hd + Math.min(0.24, m.profundidade * 0.45)) * e.dx, m.cy - (hd + Math.min(0.24, m.profundidade * 0.45)) * e.dy);
            ctx.strokeStyle = '#fde047';
            ctx.lineWidth = 1.8;
            ctx.beginPath();
            ctx.moveTo(pF0[0], pF0[1]);
            ctx.lineTo(pF1[0], pF1[1]);
            ctx.stroke();

            const pm = w2s(m.cx, m.cy);
            ctx.fillStyle = ehSel ? '#ffffff' : '#d1fae5';
            ctx.font = (ehSel ? 'bold 11.5px' : '10.5px') + ' sans-serif';
            ctx.textAlign = 'center';
            ctx.textBaseline = 'middle';
            ctx.fillText(m.id, pm[0], pm[1]);
        }

        const mSel = moveis.find(function(x) { return x.id === selId; });
        if (mSel && hudEl) {
            hudEl.textContent =
                '🪑 ' + mSel.id + ' (' + mSel.nome + ')  •  X=' + mSel.cx.toFixed(2) + 'm  Y=' + mSel.cy.toFixed(2) +
                'm  •  ' + mSel.largura.toFixed(2) + '×' + mSel.profundidade.toFixed(2) + '×' + mSel.altura.toFixed(2) +
                'm  •  Rot ' + Number(mSel.rotacao_graus).toFixed(0) + '°  |  R = Girar • Setas = Ajuste fino • Duplo-clique = Mover p/ ponto';
        }
    }

    function getCanvasXY(evt) {
        const r = canvas.getBoundingClientRect();
        return [evt.clientX - r.left, evt.clientY - r.top];
    }

    canvas.addEventListener('contextmenu', function(e) { e.preventDefault(); });

    canvas.addEventListener('mousedown', function(e) {
        canvas.focus();
        const pt = getCanvasXY(e);
        if (e.button === 1 || e.button === 2 || e.shiftKey) {
            panning = true;
            panStart = { sx: pt[0], sy: pt[1], px: view.panX, py: view.panY };
            canvas.style.cursor = 'grabbing';
            return;
        }
        if (e.button !== 0) return;

        const wpt = s2w(pt[0], pt[1]);
        const hit = encontrarMovelEm(wpt[0], wpt[1]);
        if (hit) {
            selId = hit.id;
            parentWin.__gvM2dSelId = selId;
            draggingMov = hit;
            dragOff = { x: wpt[0] - hit.cx, y: wpt[1] - hit.cy };
            canvas.style.cursor = 'move';
            setStatus('✋ Arrastando ' + hit.id + ' (' + hit.nome + ')...', '#38bdf8');
            desenhar();
        } else {
            panning = true;
            panStart = { sx: pt[0], sy: pt[1], px: view.panX, py: view.panY };
            canvas.style.cursor = 'grabbing';
        }
    });

    canvas.addEventListener('dblclick', function(e) {
        const mSel = moveis.find(function(x) { return x.id === selId; });
        if (!mSel) return;
        const pt = getCanvasXY(e);
        const wpt = s2w(pt[0], pt[1]);
        const res = aplicarSnap(mSel, wpt[0], wpt[1]);
        mSel.cx = res[0];
        mSel.cy = res[1];
        modificados.add(mSel.id);
        atualizarBotaoSalvar();
        desenhar();
        if (chkAuto.checked) {
            enviarAtualizacao([mSel.id]);
        } else {
            setStatus('🟡 ' + mSel.id + ' movido p/ (' + mSel.cx.toFixed(2) + ', ' + mSel.cy.toFixed(2) + '). Clique em "💾 Salvar Posições" para aplicar.', '#fbbf24');
        }
    });

    window.addEventListener('mousemove', function(e) {
        const pt = getCanvasXY(e);
        if (draggingMov) {
            const wpt = s2w(pt[0], pt[1]);
            const res = aplicarSnap(draggingMov, wpt[0] - dragOff.x, wpt[1] - dragOff.y);
            draggingMov.cx = res[0];
            draggingMov.cy = res[1];
            modificados.add(draggingMov.id);
            atualizarBotaoSalvar();
            desenhar();
            return;
        }
        if (panning) {
            view.panX = panStart.px + (pt[0] - panStart.sx);
            view.panY = panStart.py + (pt[1] - panStart.sy);
            parentWin.__gvM2dView = Object.assign({}, view);
            desenhar();
            return;
        }
        const wpt = s2w(pt[0], pt[1]);
        canvas.style.cursor = encontrarMovelEm(wpt[0], wpt[1]) ? 'move' : 'grab';
    });

    window.addEventListener('mouseup', function() {
        if (draggingMov) {
            const movSolto = draggingMov;
            draggingMov = null;
            snapGuides = [];
            canvas.style.cursor = 'grab';
            desenhar();
            if (chkAuto.checked) {
                enviarAtualizacao([movSolto.id]);
            } else {
                setStatus('🟡 ' + movSolto.id + ' movido p/ (' + movSolto.cx.toFixed(2) + ', ' + movSolto.cy.toFixed(2) + '). Clique em "💾 Salvar Posições" para atualizar o 3D e as vistas.', '#fbbf24');
            }
        }
        if (panning) {
            panning = false;
            canvas.style.cursor = 'grab';
        }
    });

    canvas.addEventListener('wheel', function(e) {
        e.preventDefault();
        const pt = getCanvasXY(e);
        const before = s2w(pt[0], pt[1]);
        const fator = e.deltaY < 0 ? 1.15 : 1 / 1.15;
        view.scale = Math.max(8, Math.min(500, view.scale * fator));
        const after = w2s(before[0], before[1]);
        view.panX += pt[0] - after[0];
        view.panY += pt[1] - after[1];
        parentWin.__gvM2dView = Object.assign({}, view);
        desenhar();
    }, { passive: false });

    function girarSelecionado(delta) {
        const m = moveis.find(function(x) { return x.id === selId; });
        if (!m) return;
        m.rotacao_graus = (((Number(m.rotacao_graus || 0) + delta) % 360) + 360) % 360;
        modificados.add(m.id);
        atualizarBotaoSalvar();
        desenhar();
        if (chkAuto.checked) {
            enviarAtualizacao([m.id]);
        } else {
            setStatus('🟡 ' + m.id + ' girado p/ ' + m.rotacao_graus + '°. Clique em "💾 Salvar Posições" para aplicar.', '#fbbf24');
        }
    }

    document.getElementById('m2d-rot-l').addEventListener('click', function() { girarSelecionado(-90); });
    document.getElementById('m2d-rot-r').addEventListener('click', function() { girarSelecionado(90); });
    document.getElementById('m2d-fit').addEventListener('click', function() { fitView(); desenhar(); });
    btnSave.addEventListener('click', function() { enviarAtualizacao(); });

    canvas.addEventListener('keydown', function(e) {
        const m = moveis.find(function(x) { return x.id === selId; });
        if (!m) return;
        const passo = e.shiftKey ? 0.01 : 0.05;
        let mudou = false;
        if (e.key === 'r' || e.key === 'R') {
            girarSelecionado(e.shiftKey ? -90 : 90);
            e.preventDefault();
            return;
        }
        if (e.key === 'ArrowLeft') { m.cx = Number((m.cx - passo).toFixed(4)); mudou = true; }
        else if (e.key === 'ArrowRight') { m.cx = Number((m.cx + passo).toFixed(4)); mudou = true; }
        else if (e.key === 'ArrowUp') { m.cy = Number((m.cy + passo).toFixed(4)); mudou = true; }
        else if (e.key === 'ArrowDown') { m.cy = Number((m.cy - passo).toFixed(4)); mudou = true; }
        if (mudou) {
            e.preventDefault();
            modificados.add(m.id);
            atualizarBotaoSalvar();
            desenhar();
        }
    });

    resizeCanvas();
    if (parentWin.__gvM2dView && parentWin.__gvM2dView.scale) {
        view = Object.assign({}, parentWin.__gvM2dView);
    } else {
        fitView();
    }
    atualizarBotaoSalvar();
    desenhar();

    window.addEventListener('resize', function() {
        resizeCanvas();
        desenhar();
    });
})();
</script>
"""


def renderizar_editor_planta_moveis_2d(dados: dict, altura_canvas: int = 470) -> None:
    """
    Renderiza o editor interativo 2D para arrastar, rotacionar e encostar móveis nas paredes ao vivo,
    sincronizado com o Streamlit via `BRIDGE_MOV_2D_INPUT`.
    """
    st.markdown(
        """
        <style>
        div[data-testid="stTextInput"]:has(input[aria-label="BRIDGE_MOV_2D_INPUT"]) {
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
    st.text_input("BRIDGE_MOV_2D_INPUT", key="bridge_mov_2d_input", label_visibility="collapsed")

    pacote = _montar_dados_planta_2d(dados)
    st.session_state["_gv_m2d_seq"] = st.session_state.get("_gv_m2d_seq", 0) + 1
    seq = st.session_state["_gv_m2d_seq"]

    html_final = (
        _TEMPLATE_HTML_PLANTA_2D
        .replace("__CANVAS_H__", str(int(altura_canvas)))
        .replace("__RENDER_SEQ__", str(seq))
        .replace("__JSON_PLANTA__", _safe_json(pacote))
    )
    components.html(html_final, height=int(altura_canvas) + 86)
