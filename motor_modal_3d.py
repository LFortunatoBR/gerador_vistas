import json
import streamlit as st
import streamlit.components.v1 as components

try:
    import motor_esquadrias as mesq
except Exception:
    mesq = None

try:
    import motor_moveis as mmov
except Exception:
    mmov = None

try:
    from catalogos import catalogo_eletrica as cele
except Exception:
    cele = None


OPCOES_FUNCAO_ELE_4X2_PADRAO = [
    "Tomada Simples",
    "Tomada Dupla",
    "Tomada Tripla",
    "Tomada + USB",
    "2 Tomadas + USB Central",
    "Interruptor Simples",
    "Interruptor Duplo",
    "Interruptor Triplo",
    "Interruptor + Tomada",
    "Interruptor Duplo + Tomada",
    "Campainha",
    "Caixa Cega",
    "Rede",
    "Telefone",
    "Antena TV",
]

OPCOES_FUNCAO_ELE_4X4_PADRAO = OPCOES_FUNCAO_ELE_4X2_PADRAO + [
    "4 Interruptores + Tomada",
    "4 Interruptores + 2 Tomadas",
    "5 Interruptores",
    "6 Interruptores",
    "Dados + Interfone",
    "Rede + Antena TV",
]


def _safe_json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")


def _montar_catalogos(dados: dict, opcoes_ele_4x2=None, opcoes_ele_4x4=None) -> tuple[dict, dict, dict]:
    cat_esq = {
        "tip_porta": list(getattr(mesq, "OPCOES_TIPOLOGIA_PORTA", ["Abrir (1 Folha)", "Correr (2 Folhas)"])),
        "tip_janela": list(getattr(mesq, "OPCOES_TIPOLOGIA_JANELA", ["Correr (2 Folhas)", "Basculante (1 Módulo)"])),
        "mat_porta": list(getattr(mesq, "OPCOES_MATERIAL_PORTA", ["Madeira Lisa", "Vidro Temperado"])),
        "mat_janela": list(getattr(mesq, "OPCOES_MATERIAL_JANELA", ["Alumínio + Vidro", "Vidro Temperado"])),
        "sentidos": list(getattr(mesq, "OPCOES_SENTIDO_ABERTURA", ["Direita", "Esquerda", "Simétrico / Central"])),
    }

    quadros_disp = [
        q["id"]
        for q in dados.get("quadros_eletricos", [])
        if q.get("ativo", True) and q.get("tipo") != "ENTRADA"
    ] or ["QDG"]

    equips_map = {}
    if cele is not None:
        for k_eq, v_eq in cele.CATALOGO_EQUIPAMENTOS_ELETRICOS.items():
            equips_map[k_eq] = {
                "potencia_w": float(v_eq["potencia_w"]),
                "tensao_pref": int(v_eq["tensao_pref"]),
            }
    else:
        equips_map = {
            "Tomada de Uso Geral (TUG 100 VA)": {"potencia_w": 100.0, "tensao_pref": 127},
            "Tomada Cozinha / Bancada (TUG 600 VA)": {"potencia_w": 600.0, "tensao_pref": 127},
            "Chuveiro Elétrico 6.800W": {"potencia_w": 6800.0, "tensao_pref": 220},
        }

    cat_ele = {
        "f_4x2": list(opcoes_ele_4x2 or OPCOES_FUNCAO_ELE_4X2_PADRAO),
        "f_4x4": list(opcoes_ele_4x4 or OPCOES_FUNCAO_ELE_4X4_PADRAO),
        "quadros": quadros_disp,
        "equipamentos": list(equips_map.keys()),
        "equip_specs": equips_map,
    }
    cat_mov = {
        "categorias": list(getattr(mmov, "OPCOES_CATEGORIA_MOVEL", ["Armário Baixo / Balcão", "Guarda-Roupa / Closet"])),
        "frentes": list(getattr(mmov, "OPCOES_TIPO_FRENTE", ["Portas de Abrir", "Portas de Correr", "Gavetas", "Aberto (Sem Portas)"])),
        "mat_caixa": list(getattr(mmov, "OPCOES_MATERIAL_CAIXA", ["MDF Tapuã", "MDF Branco TX"])),
        "mat_tampo": list(getattr(mmov, "OPCOES_MATERIAL_TAMPO", ["Sem Tampo", "Granito Preto São Gabriel"])),
    }
    sistemas_q = list(getattr(cele, "OPCOES_SISTEMA_FORNECIMENTO", [
        "Monofásico 127V (F+N+T)",
        "Monofásico 220V (F+N+T)",
        "Bifásico 127/220V (2F+N+T)",
        "Trifásico 127/220V (3F+N+T)",
        "Trifásico 220/380V (3F+N+T)",
    ]))
    disjs_ent = [int(x) for x in getattr(cele, "DISJUNTORES_ENTRADA_A", [32, 40, 50, 63, 70, 80, 100, 125, 150, 175, 200])]
    ce_atual = (st.session_state.get("cfg_global") or {}).get("eletrica_nbr5410") or {}
    todos_ids_q = [q["id"] for q in dados.get("quadros_eletricos", [])] or ["ENTRADA", "QDG"]
    cat_qdr = {
        "tipos": ["ENTRADA", "QDG", "QDS"],
        "pais": [""] + todos_ids_q,
        "sistemas": sistemas_q,
        "disjuntores_entrada": disjs_ent,
        "sistema_atual": str(ce_atual.get("sistema_fornecimento") or "Bifásico 127/220V (2F+N+T)"),
        "disjuntor_entrada_atual": int(ce_atual.get("disjuntor_entrada_a", 63)),
    }
    return cat_esq, cat_ele, cat_mov, cat_qdr


def _montar_metadados(dados: dict) -> tuple[dict, dict, dict, dict, list[str]]:
    meta_esq = {
        e["id"]: {
            "id": e["id"],
            "tipo": e.get("tipo", "Porta"),
            "ambiente": e.get("ambiente", ""),
            "tipologia": e.get("tipologia", ""),
            "material": e.get("material", ""),
            "sentido_abertura": e.get("sentido_abertura", "Direita"),
            "bandeira_fixa": bool(e.get("bandeira_fixa", False)),
            "altura_bandeira": round(float(e.get("altura_bandeira", 0.0)), 3),
            "obs_manual": str(e.get("obs_manual", "")),
            "largura": round(float(e.get("largura", 0.80)), 3),
            "altura": round(float(e.get("altura", 2.10)), 3),
            "peitoril": round(float(e.get("peitoril", 0.0)), 3),
            "soleira": round(float(e.get("soleira", 0.0)), 3),
            "ativa": bool(e.get("ativa", True)),
            "layer": e.get("layer", ""),
        }
        for e in dados.get("esquadrias", [])
    }

    meta_amb = {
        a["id"]: {
            "id": a["id"],
            "nome": a["nome"],
            "area": round(float(a.get("area", 0.0)), 2),
            "nivel_piso": round(float(a.get("nivel_piso", 0.0)), 3),
            "tem_gesso": bool(a.get("tem_gesso", True)),
            "altura_gesso": round(float(a.get("altura_gesso", 2.70)), 3),
        }
        for a in dados.get("ambientes", [])
    }

    meta_ele = {
        el["id"]: {
            "id": el["id"],
            "bloco_dxf": el.get("bloco_dxf", ""),
            "ambiente": el.get("ambiente", ""),
            "caixa": el.get("caixa", "4x2"),
            "funcao": el.get("funcao", "Tomada Simples"),
            "altura_m": round(float(el.get("altura_m", 0.30)), 3),
            "quadro_id": str(el.get("quadro_id") or "QDG"),
            "circuito": str(el.get("circuito") or "C01"),
            "equipamento": str(el.get("equipamento") or "Tomada de Uso Geral (TUG 100 VA)"),
            "potencia_w": round(float(el.get("potencia_w", 100.0)), 1),
            "tensao_v": int(el.get("tensao_v", 127)),
            "ativa": bool(el.get("ativa", True)),
        }
        for el in dados.get("eletrica", [])
    }

    meta_mov = {
        m["id"]: {
            "id": m["id"],
            "nome": m.get("nome", m["id"]),
            "categoria": m.get("categoria", "Armário Baixo / Balcão"),
            "ambiente": m.get("ambiente", ""),
            "tipo_frente": m.get("tipo_frente", "Portas de Abrir"),
            "portas_abertas": bool(m.get("portas_abertas", False)),
            "material_caixa": m.get("material_caixa", "MDF Tapuã"),
            "material_tampo": m.get("material_tampo", "Sem Tampo"),
            "largura": round(float(m.get("largura", 1.20)), 3),
            "profundidade": round(float(m.get("profundidade", 0.60)), 3),
            "altura": round(float(m.get("altura", 0.90)), 3),
            "z_base": round(float(m.get("z_base", 0.0)), 3),
            "cx": round(float(m.get("cx", 0.0)), 4),
            "cy": round(float(m.get("cy", 0.0)), 4),
            "rotacao_graus": round(float(m.get("rotacao_graus", 0.0)), 1),
            "qtd_modulos": int(m.get("qtd_modulos", 2)),
            "qtd_prateleiras": int(m.get("qtd_prateleiras", 1)),
            "qtd_gavetas": int(m.get("qtd_gavetas", 0)),
            "tem_cabideiro": bool(m.get("tem_cabideiro", False)),
            "tem_maleiro": bool(m.get("tem_maleiro", False)),
            "ativo": bool(m.get("ativo", True)),
        }
        for m in dados.get("moveis", [])
    }

    meta_qdr = {
        q["id"]: {
            "id": q["id"],
            "tipo": str(q.get("tipo") or "QDS").upper(),
            "nome": str(q.get("nome") or q["id"]),
            "pai_id": str(q.get("pai_id") or ""),
            "ambiente": str(q.get("ambiente") or ""),
            "cx": round(float(q.get("cx", 2.0)), 4),
            "cy": round(float(q.get("cy", 2.0)), 4),
            "z_inst": round(float(q.get("z_inst", 1.50)), 3),
            "distancia_pai_manual_m": round(float(q.get("distancia_pai_manual_m", 0.0)), 2),
            "tem_dps": bool(q.get("tem_dps", True)),
            "tem_idr": bool(q.get("tem_idr", True)),
            "reserva_pct": round(float(q.get("reserva_pct", 25.0)), 1),
            "obs": str(q.get("obs") or ""),
            "ativo": bool(q.get("ativo", True)),
        }
        for q in dados.get("quadros_eletricos", [])
    }

    lista_ambs = [a["nome"] for a in dados.get("ambientes", [])]
    return meta_esq, meta_amb, meta_ele, meta_mov, meta_qdr, lista_ambs


_TEMPLATE_HTML_MODAL_3D = """
<div id="gv-status-bar" style="font-family:sans-serif; font-size:12px; color:#94a3b8; background:#0f172a; border:1px solid #334155; border-radius:6px; padding:4px 10px; display:flex; align-items:center; justify-content:space-between;">
    <span id="gv-status-txt">⏳ Conectando edição 3D e trava de câmera...</span>
    <span style="font-size:11px; color:#64748b;">render #__RENDER_SEQ__</span>
</div>
<script>
(function() {
    const statusEl = document.getElementById('gv-status-txt');
    function setStatus(msg, cor) {
        if (statusEl) {
            statusEl.textContent = msg;
            if (cor) statusEl.style.color = cor;
        }
    }

    try {
        const parentWin = window.parent;
        const parentDoc = parentWin.document;

        // Prioridade de seleção quando marcadores ficam próximos em 3D: Quadros > Elétrica > Móveis > Esquadrias > Ambientes
        const PREFIXOS_EDITAVEIS = ['QDR:', 'ELE:', 'MOV:', 'ESQ:', 'AMB:'];

        parentWin.__gvMetaEsq = __JSON_ESQ__;
        parentWin.__gvCatEsq = __JSON_CAT_ESQ__;
        parentWin.__gvMetaAmb = __JSON_AMB__;
        parentWin.__gvMetaEle = __JSON_ELE__;
        parentWin.__gvCatEle = __JSON_CAT_ELE__;
        parentWin.__gvMetaMov = __JSON_MOV__;
        parentWin.__gvCatMov = __JSON_CAT_MOV__;
        parentWin.__gvMetaQdr = __JSON_QDR__;
        parentWin.__gvCatQdr = __JSON_CAT_QDR__;
        parentWin.__gvListaAmbs = __JSON_LISTA_AMBS__;
        parentWin.__gvSetStatus = setStatus;

        function escHtml(str) {
            return String(str || '')
                .replace(/&/g, '&amp;')
                .replace(/</g, '&lt;')
                .replace(/>/g, '&gt;')
                .replace(/"/g, '&quot;');
        }

        function montarOpts(lista, atual) {
            const itens = (lista || []).slice();
            if (atual && !itens.includes(atual)) itens.unshift(atual);
            return itens.map(function(it) {
                return '<option value="' + escHtml(it) + '"' + (it === atual ? ' selected' : '') + '>' + escHtml(it) + '</option>';
            }).join('');
        }

        function preencherSelect(selEl, lista, atual) {
            if (!selEl) return;
            selEl.innerHTML = montarOpts(lista, atual);
        }

        function obterPlot3D() {
            const plots = parentDoc.querySelectorAll('.js-plotly-plot');
            for (const p of plots) {
                const temScene = Boolean(
                    (p._fullLayout && p._fullLayout.scene) ||
                    p.querySelector('.gl-container canvas') ||
                    p.querySelector('canvas.gl-canvas')
                );
                if (temScene && typeof p.on === 'function') {
                    return p;
                }
            }
            return null;
        }

        function lerCamera3D(plot3d) {
            try {
                const sc = plot3d && plot3d._fullLayout && plot3d._fullLayout.scene && plot3d._fullLayout.scene._scene;
                if (sc && typeof sc.getCamera === 'function') {
                    const c = sc.getCamera();
                    if (c && c.eye) return JSON.parse(JSON.stringify(c));
                }
                const cam = (plot3d && plot3d._fullLayout && plot3d._fullLayout.scene && plot3d._fullLayout.scene.camera)
                    || (plot3d && plot3d.layout && plot3d.layout.scene && plot3d.layout.scene.camera);
                return (cam && cam.eye) ? JSON.parse(JSON.stringify(cam)) : null;
            } catch (_) {
                return null;
            }
        }

        function aplicarCamera3D(plot3d, cam) {
            if (!plot3d || !cam || !cam.eye) return;
            try {
                const copia = JSON.parse(JSON.stringify(cam));
                if (plot3d.layout && plot3d.layout.scene) {
                    plot3d.layout.scene.camera = copia;
                }
                if (plot3d._fullLayout && plot3d._fullLayout.scene) {
                    const sc = plot3d._fullLayout.scene._scene;
                    if (sc && typeof sc.setCamera === 'function') {
                        sc.setCamera(copia);
                    }
                    if (sc && sc.glplot && typeof sc.glplot.redraw === 'function') {
                        sc.glplot.redraw();
                    }
                }
            } catch (_) {}
        }

        function garantirModal() {
            let m = parentDoc.getElementById('gv-modal-edit-3d');
            if (!m) {
                m = parentDoc.createElement('div');
                m.id = 'gv-modal-edit-3d';
                m.style.cssText = 'display:none; position:fixed; top:50%; left:50%; transform:translate(-50%, -50%); width:465px; max-width:94vw; max-height:92vh; overflow-y:auto; background:#0f172a; color:#f8fafc; border:2px solid #38bdf8; border-radius:12px; padding:18px 20px; z-index:999999; box-shadow:0 22px 55px rgba(0,0,0,0.78); font-family:sans-serif; font-size:13px;';
                parentDoc.body.appendChild(m);
            }
            return m;
        }
        garantirModal();

        function enviarParaStreamlit(obj) {
            const inputBridge = parentDoc.querySelector('input[aria-label="BRIDGE_3D_EDIT_INPUT"]');
            if (!inputBridge) {
                setStatus('🔴 Campo ponte BRIDGE_3D_EDIT_INPUT não encontrado.', '#f87171');
                return;
            }
            const plotAtual = obterPlot3D();
            const camAtual = lerCamera3D(plotAtual);
            if (camAtual) parentWin.__gvLastCam3D = camAtual;

            obj.ts = Date.now();
            const payload = JSON.stringify(obj);
            const setter = Object.getOwnPropertyDescriptor(parentWin.HTMLInputElement.prototype, 'value').set;
            inputBridge.focus();
            setter.call(inputBridge, payload);
            inputBridge.dispatchEvent(new parentWin.Event('input', { bubbles: true }));
            inputBridge.dispatchEvent(new parentWin.Event('change', { bubbles: true }));
            inputBridge.dispatchEvent(new parentWin.KeyboardEvent('keydown', { key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true }));
            inputBridge.blur();
        }

        function lerNum(id, padrao) {
            const el = parentDoc.getElementById(id);
            if (!el) return padrao;
            const v = parseFloat(String(el.value || '').replace(',', '.'));
            return isNaN(v) ? padrao : v;
        }

        // ---- Helpers globais dos modais ----
        parentWin.__gvFecharModal = function() {
            const m = parentDoc.getElementById('gv-modal-edit-3d');
            if (m) m.style.display = 'none';
        };

        parentWin.__gvStepInput = function(idInput, delta, minVal) {
            const el = parentDoc.getElementById(idInput);
            if (!el) return;
            let v = parseFloat(String(el.value || '0').replace(',', '.'));
            if (isNaN(v)) v = 0;
            v = Math.max(minVal, v + delta);
            el.value = v.toFixed(2);
        };

        parentWin.__gvSyncAmbInput = function() {
            const sel = parentDoc.getElementById('gv-esq-amb-sel');
            const inp = parentDoc.getElementById('gv-esq-amb-rename');
            if (sel && inp) inp.value = sel.value;
        };

        parentWin.__gvSyncTipoLabel = function() {
            const selTipo = parentDoc.getElementById('gv-esq-tipo');
            const lbl = parentDoc.getElementById('gv-lbl-peitsol');
            const selTip = parentDoc.getElementById('gv-esq-tipologia');
            const selMat = parentDoc.getElementById('gv-esq-material');
            const cat = parentWin.__gvCatEsq || {};
            if (selTipo && lbl) {
                const ehP = selTipo.value === 'Porta';
                lbl.textContent = ehP ? 'Soleira da Porta (m):' : 'Peitoril da Janela (m):';
                preencherSelect(selTip, ehP ? cat.tip_porta : cat.tip_janela, selTip ? selTip.value : '');
                preencherSelect(selMat, ehP ? cat.mat_porta : cat.mat_janela, selMat ? selMat.value : '');
            }
        };

        parentWin.__gvToggleBandeiraEsq = function() {
            const chk = parentDoc.getElementById('gv-esq-bandeira');
            const wrap = parentDoc.getElementById('gv-esq-band-wrap');
            if (chk && wrap) {
                wrap.style.opacity = chk.checked ? '1' : '0.38';
                wrap.style.pointerEvents = chk.checked ? 'auto' : 'none';
            }
        };

        parentWin.__gvToggleGessoAmb = function() {
            const chk = parentDoc.getElementById('gv-amb-tem-gesso');
            const wrap = parentDoc.getElementById('gv-amb-gesso-wrap');
            if (chk && wrap) {
                wrap.style.opacity = chk.checked ? '1' : '0.38';
                wrap.style.pointerEvents = chk.checked ? 'auto' : 'none';
            }
        };

        parentWin.__gvSyncEleAmbInput = function() {
            const sel = parentDoc.getElementById('gv-ele-amb-sel');
            const inp = parentDoc.getElementById('gv-ele-amb-rename');
            if (sel && inp) inp.value = sel.value;
        };

        parentWin.__gvSetEleAlt = function(val) {
            const inp = parentDoc.getElementById('gv-ele-alt');
            if (inp) inp.value = Number(val).toFixed(2);
        };

        parentWin.__gvSyncEleCaixaOpcoes = function(elid) {
            const selCaixa = parentDoc.getElementById('gv-ele-caixa');
            const selFunc = parentDoc.getElementById('gv-ele-funcao');
            const tit = parentDoc.getElementById('gv-ele-modal-titulo');
            const catE = parentWin.__gvCatEle || {};
            if (!selCaixa || !selFunc) return;
            const caixaAtual = selCaixa.value;
            const lista = caixaAtual === '4x4' ? catE.f_4x4 : catE.f_4x2;
            preencherSelect(selFunc, lista, selFunc.value);
            if (tit && elid) {
                tit.textContent = '⚡ Editar ' + elid + ' (Caixa ' + caixaAtual + ')';
            }
        };

        parentWin.__gvSyncEleEquip = function() {
            const selEq = parentDoc.getElementById('gv-ele-equip');
            const inpPot = parentDoc.getElementById('gv-ele-pot');
            const selTens = parentDoc.getElementById('gv-ele-tensao');
            const catE = parentWin.__gvCatEle || {};
            const specs = catE.equip_specs || {};
            if (selEq && specs[selEq.value]) {
                const sp = specs[selEq.value];
                if (inpPot) inpPot.value = Number(sp.potencia_w).toFixed(0);
                if (selTens) selTens.value = String(sp.tensao_pref);
            }
        };

        parentWin.__gvSyncMovAmbInput = function() {
            const sel = parentDoc.getElementById('gv-mov-amb-sel');
            const inp = parentDoc.getElementById('gv-mov-amb-rename');
            if (sel && inp) inp.value = sel.value;
        };

        parentWin.__gvRotMov = function(delta) {
            const inp = parentDoc.getElementById('gv-mov-rot');
            if (!inp) return;
            let v = parseFloat(String(inp.value || '0').replace(',', '.'));
            if (isNaN(v)) v = 0;
            v = ((v + delta) % 360 + 360) % 360;
            inp.value = v.toFixed(0);
        };

        parentWin.__gvSyncQdrAmbInput = function() {
            const sel = parentDoc.getElementById('gv-qdr-amb-sel');
            const inp = parentDoc.getElementById('gv-qdr-amb-rename');
            if (sel && inp) inp.value = sel.value;
        };

        parentWin.__gvSetQdrAlt = function(val) {
            const inp = parentDoc.getElementById('gv-qdr-z');
            if (inp) inp.value = Number(val).toFixed(2);
        };

        parentWin.__gvSyncQdrTipo = function() {
            const selT = parentDoc.getElementById('gv-qdr-tipo');
            const blEnt = parentDoc.getElementById('gv-qdr-bloco-entrada');
            const blDist = parentDoc.getElementById('gv-qdr-bloco-dist');
            if (!selT) return;
            const ehEnt = selT.value === 'ENTRADA';
            if (blEnt) blEnt.style.display = ehEnt ? 'block' : 'none';
            if (blDist) blDist.style.display = ehEnt ? 'none' : 'block';
        };

        parentWin.__gvSalvarQdr = function(qid) {
            const tipoEl = parentDoc.getElementById('gv-qdr-tipo');
            const ehEnt = tipoEl && tipoEl.value === 'ENTRADA';
            enviarParaStreamlit({
                action: 'EDIT_QDR',
                id: qid,
                tipo: tipoEl ? tipoEl.value : 'QDS',
                nome: parentDoc.getElementById('gv-qdr-nome').value,
                pai_id: ehEnt ? '' : (parentDoc.getElementById('gv-qdr-pai') ? parentDoc.getElementById('gv-qdr-pai').value : 'QDG'),
                ambiente_sel: parentDoc.getElementById('gv-qdr-amb-sel').value,
                novo_nome_amb: parentDoc.getElementById('gv-qdr-amb-rename').value,
                cx: lerNum('gv-qdr-cx', 2.0),
                cy: lerNum('gv-qdr-cy', 2.0),
                z_inst: lerNum('gv-qdr-z', 1.50),
                distancia_pai_manual_m: ehEnt ? 0.0 : lerNum('gv-qdr-dist', 0.0),
                tem_dps: parentDoc.getElementById('gv-qdr-dps') ? parentDoc.getElementById('gv-qdr-dps').checked : true,
                tem_idr: parentDoc.getElementById('gv-qdr-idr') ? parentDoc.getElementById('gv-qdr-idr').checked : true,
                reserva_pct: lerNum('gv-qdr-res', 25.0),
                sistema_fornecimento: parentDoc.getElementById('gv-qdr-sys') ? parentDoc.getElementById('gv-qdr-sys').value : '',
                disjuntor_entrada_a: Math.round(lerNum('gv-qdr-disj-ent', 63)),
                obs: parentDoc.getElementById('gv-qdr-obs').value,
                ativo: parentDoc.getElementById('gv-qdr-ativo').checked
            });
            parentWin.__gvFecharModal();
        };

        // ---- Handlers de salvamento ----
        parentWin.__gvSalvarEsq = function(eid) {
            enviarParaStreamlit({
                action: 'EDIT_ESQ',
                id: eid,
                tipo: parentDoc.getElementById('gv-esq-tipo').value,
                tipologia: parentDoc.getElementById('gv-esq-tipologia').value,
                material: parentDoc.getElementById('gv-esq-material').value,
                sentido_abertura: parentDoc.getElementById('gv-esq-sentido').value,
                bandeira_fixa: parentDoc.getElementById('gv-esq-bandeira').checked,
                altura_bandeira: lerNum('gv-esq-alt-band', 0.35),
                obs_manual: parentDoc.getElementById('gv-esq-obs').value,
                ambiente_sel: parentDoc.getElementById('gv-esq-amb-sel').value,
                novo_nome_amb: parentDoc.getElementById('gv-esq-amb-rename').value,
                peit_sol: lerNum('gv-esq-peitsol', 0.0),
                altura: lerNum('gv-esq-alt', 1.20),
                largura: lerNum('gv-esq-larg', 0.80),
                ativa: parentDoc.getElementById('gv-esq-ativa').checked,
                aplicar_ambiente: parentDoc.getElementById('gv-esq-all-amb').checked
            });
            parentWin.__gvFecharModal();
        };

        parentWin.__gvSalvarAmb = function(aid) {
            enviarParaStreamlit({
                action: 'EDIT_AMB',
                id: aid,
                nome: parentDoc.getElementById('gv-amb-nome').value,
                nivel_piso: lerNum('gv-amb-piso', 0.0),
                tem_gesso: parentDoc.getElementById('gv-amb-tem-gesso').checked,
                altura_gesso: lerNum('gv-amb-gesso', 2.70)
            });
            parentWin.__gvFecharModal();
        };

        parentWin.__gvSalvarEle = function(elid) {
            enviarParaStreamlit({
                action: 'EDIT_ELE',
                id: elid,
                caixa: parentDoc.getElementById('gv-ele-caixa').value,
                funcao: parentDoc.getElementById('gv-ele-funcao').value,
                quadro_id: parentDoc.getElementById('gv-ele-quadro').value,
                circuito: parentDoc.getElementById('gv-ele-circuito').value,
                equipamento: parentDoc.getElementById('gv-ele-equip').value,
                potencia_w: lerNum('gv-ele-pot', 100.0),
                tensao_v: Math.round(lerNum('gv-ele-tensao', 127)),
                ambiente_sel: parentDoc.getElementById('gv-ele-amb-sel').value,
                novo_nome_amb: parentDoc.getElementById('gv-ele-amb-rename').value,
                altura_m: lerNum('gv-ele-alt', 0.30),
                ativa: parentDoc.getElementById('gv-ele-ativa').checked,
                aplicar_ambiente: parentDoc.getElementById('gv-ele-all-amb').checked
            });
            parentWin.__gvFecharModal();
        };

        parentWin.__gvSalvarMov = function(mid) {
            enviarParaStreamlit({
                action: 'EDIT_MOV',
                id: mid,
                nome: parentDoc.getElementById('gv-mov-nome').value,
                categoria: parentDoc.getElementById('gv-mov-cat').value,
                tipo_frente: parentDoc.getElementById('gv-mov-frente').value,
                portas_abertas: parentDoc.getElementById('gv-mov-abertas').checked,
                material_caixa: parentDoc.getElementById('gv-mov-matc').value,
                material_tampo: parentDoc.getElementById('gv-mov-matt').value,
                ambiente_sel: parentDoc.getElementById('gv-mov-amb-sel').value,
                novo_nome_amb: parentDoc.getElementById('gv-mov-amb-rename').value,
                largura: lerNum('gv-mov-larg', 1.20),
                profundidade: lerNum('gv-mov-prof', 0.60),
                altura: lerNum('gv-mov-alt', 0.90),
                z_base: lerNum('gv-mov-zbase', 0.0),
                cx: lerNum('gv-mov-cx', 2.0),
                cy: lerNum('gv-mov-cy', 2.0),
                rotacao_graus: lerNum('gv-mov-rot', 0.0),
                qtd_modulos: Math.max(1, Math.round(lerNum('gv-mov-mod', 2))),
                qtd_prateleiras: Math.max(0, Math.round(lerNum('gv-mov-prat', 1))),
                qtd_gavetas: Math.max(0, Math.round(lerNum('gv-mov-gav', 0))),
                tem_cabideiro: parentDoc.getElementById('gv-mov-cabid').checked,
                tem_maleiro: parentDoc.getElementById('gv-mov-maleiro').checked,
                ativo: parentDoc.getElementById('gv-mov-ativo').checked
            });
            parentWin.__gvFecharModal();
        };

        // ---- Modal 1: Portas e Janelas ----
        function abrirModalEsq(eid) {
            const info = parentWin.__gvMetaEsq && parentWin.__gvMetaEsq[eid];
            if (!info) return;
            const modal = garantirModal();
            const ehPorta = info.tipo === 'Porta';
            const valPeitSol = ehPorta ? info.soleira : info.peitoril;
            const cat = parentWin.__gvCatEsq || {};
            const optsAmb = '<option value="">(Sem ambiente)</option>' + montarOpts(parentWin.__gvListaAmbs || [], info.ambiente);
            const optsTip = montarOpts(ehPorta ? cat.tip_porta : cat.tip_janela, info.tipologia);
            const optsMat = montarOpts(ehPorta ? cat.mat_porta : cat.mat_janela, info.material);
            const optsSent = montarOpts(cat.sentidos || ['Direita', 'Esquerda', 'Simétrico / Central'], info.sentido_abertura || 'Direita');
            const bandOn = Boolean(info.bandeira_fixa);
            const altBandVal = Number(info.altura_bandeira || (bandOn ? 0.35 : 0.0)).toFixed(2);

            modal.innerHTML = `
                <div style="display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid #334155; padding-bottom:10px; margin-bottom:12px;">
                    <span style="font-size:16px; font-weight:bold; color:${ehPorta ? '#fb923c' : '#38bdf8'};">${ehPorta ? '🚪' : '🪟'} Editar ${escHtml(info.id)} (${escHtml(info.tipo)})</span>
                    <button onclick="window.__gvFecharModal()" style="background:transparent; border:none; color:#94a3b8; font-size:20px; cursor:pointer;">✖</button>
                </div>

                <div style="display:grid; grid-template-columns:1fr 1fr; gap:10px; margin-bottom:10px;">
                    <div>
                        <label style="display:block; font-size:12px; color:#cbd5e1; margin-bottom:4px;">Tipo de Vão:</label>
                        <select id="gv-esq-tipo" onchange="window.__gvSyncTipoLabel()" style="width:100%; background:#1e293b; color:#fff; border:1px solid #475569; border-radius:6px; padding:7px;">
                            <option value="Porta"${ehPorta ? ' selected' : ''}>Porta</option>
                            <option value="Janela"${!ehPorta ? ' selected' : ''}>Janela</option>
                        </select>
                    </div>
                    <div>
                        <label style="display:block; font-size:12px; color:#cbd5e1; margin-bottom:4px;">Largura (m):</label>
                        <input id="gv-esq-larg" type="number" step="0.05" value="${Number(info.largura).toFixed(2)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:6px; padding:7px; font-weight:bold; text-align:center;" />
                    </div>
                </div>

                <div style="background:#1e293b; padding:10px 12px; border-radius:8px; margin-bottom:10px;">
                    <label style="display:block; font-size:12px; color:#38bdf8; margin-bottom:4px;">Tipologia / Sistema de Abertura:</label>
                    <select id="gv-esq-tipologia" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px; margin-bottom:8px;">
                        ${optsTip}
                    </select>
                    <div style="display:grid; grid-template-columns:1.3fr 0.9fr; gap:8px; margin-bottom:8px;">
                        <div>
                            <label style="display:block; font-size:12px; color:#cbd5e1; margin-bottom:4px;">Material / Preenchimento:</label>
                            <select id="gv-esq-material" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px;">
                                ${optsMat}
                            </select>
                        </div>
                        <div>
                            <label style="display:block; font-size:12px; color:#cbd5e1; margin-bottom:4px;">Sentido:</label>
                            <select id="gv-esq-sentido" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px;">
                                ${optsSent}
                            </select>
                        </div>
                    </div>
                    <div style="display:flex; align-items:center; justify-content:space-between; gap:8px; margin-bottom:6px;">
                        <label style="font-size:12px; color:#e2e8f0; cursor:pointer;"><input id="gv-esq-bandeira" type="checkbox" ${bandOn ? 'checked' : ''} onchange="window.__gvToggleBandeiraEsq()" /> Bandeira fixa superior</label>
                        <div id="gv-esq-band-wrap" style="display:flex; align-items:center; gap:6px; opacity:${bandOn ? '1' : '0.38'}; pointer-events:${bandOn ? 'auto' : 'none'};">
                            <span style="font-size:11px; color:#cbd5e1;">Alt. (m):</span>
                            <input id="gv-esq-alt-band" type="number" step="0.05" min="0" max="1.20" value="${altBandVal}" style="width:68px; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:4px; text-align:center;" />
                        </div>
                    </div>
                    <input id="gv-esq-obs" type="text" value="${escHtml(info.obs_manual || '')}" placeholder="Obs. extra p/ tabela DXF (opcional)..." style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px 8px; font-size:12px;" />
                </div>

                <div style="background:#1e293b; padding:10px 12px; border-radius:8px; margin-bottom:10px;">
                    <label style="display:block; font-size:12px; color:#cbd5e1; margin-bottom:4px;">Ambiente Associado:</label>
                    <select id="gv-esq-amb-sel" onchange="window.__gvSyncAmbInput()" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px; margin-bottom:8px;">
                        ${optsAmb}
                    </select>
                    <label style="display:block; font-size:12px; color:#fde047; margin-bottom:4px;">Nome do Ambiente (edite para renomear no projeto):</label>
                    <input id="gv-esq-amb-rename" type="text" value="${escHtml(info.ambiente)}" placeholder="Ex: Quarto Casal, Banheiro Suíte..." style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:7px 10px;" />
                </div>

                <div style="margin-bottom:10px;">
                    <label id="gv-lbl-peitsol" style="display:block; font-size:12px; font-weight:bold; color:#e2e8f0; margin-bottom:5px;">${ehPorta ? 'Soleira da Porta (m):' : 'Peitoril da Janela (m):'}</label>
                    <div style="display:flex; gap:6px;">
                        <button onclick="window.__gvStepInput('gv-esq-peitsol', -0.05, 0)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:7px 12px; cursor:pointer; font-weight:bold;">-0.05</button>
                        <input id="gv-esq-peitsol" type="number" step="0.05" value="${Number(valPeitSol).toFixed(2)}" style="flex:1; background:#020617; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:7px; font-size:15px; font-weight:bold; text-align:center;" />
                        <button onclick="window.__gvStepInput('gv-esq-peitsol', 0.05, 0)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:7px 12px; cursor:pointer; font-weight:bold;">+0.05</button>
                    </div>
                </div>

                <div style="margin-bottom:12px;">
                    <label style="display:block; font-size:12px; font-weight:bold; color:#e2e8f0; margin-bottom:5px;">Altura do Vão (m):</label>
                    <div style="display:flex; gap:6px;">
                        <button onclick="window.__gvStepInput('gv-esq-alt', -0.05, 0.30)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:7px 12px; cursor:pointer; font-weight:bold;">-0.05</button>
                        <input id="gv-esq-alt" type="number" step="0.05" value="${Number(info.altura).toFixed(2)}" style="flex:1; background:#020617; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:7px; font-size:15px; font-weight:bold; text-align:center;" />
                        <button onclick="window.__gvStepInput('gv-esq-alt', 0.05, 0.30)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:7px 12px; cursor:pointer; font-weight:bold;">+0.05</button>
                    </div>
                </div>

                <div style="margin-bottom:14px; display:flex; flex-direction:column; gap:6px; font-size:12px; color:#cbd5e1;">
                    <label style="cursor:pointer;"><input id="gv-esq-all-amb" type="checkbox" /> Aplicar medidas, tipologia e material a todas as ${ehPorta ? 'Portas' : 'Janelas'} deste ambiente</label>
                    <label style="cursor:pointer;"><input id="gv-esq-ativa" type="checkbox" ${info.ativa ? 'checked' : ''} /> Esquadria ativa no 3D e nas vistas (desmarque para remover)</label>
                </div>

                <div style="display:flex; gap:8px;">
                    <button onclick="window.__gvSalvarEsq('${escHtml(info.id)}')" style="flex:2; background:#0284c7; color:#fff; border:none; border-radius:8px; padding:10px; font-size:14px; font-weight:bold; cursor:pointer;">💾 Salvar e Atualizar 3D</button>
                    <button onclick="window.__gvFecharModal()" style="flex:0.8; background:#475569; color:#fff; border:none; border-radius:8px; padding:10px; cursor:pointer;">Cancelar</button>
                </div>
            `;
            modal.style.display = 'block';
        }

        // ---- Modal 2: Ambientes ----
        function abrirModalAmb(aid) {
            const info = parentWin.__gvMetaAmb && parentWin.__gvMetaAmb[aid];
            if (!info) return;
            const modal = garantirModal();
            const temGesso = info.tem_gesso !== false;
            modal.innerHTML = `
                <div style="display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid #334155; padding-bottom:10px; margin-bottom:12px;">
                    <span style="font-size:16px; font-weight:bold; color:#38bdf8;">🏷️ Editar Ambiente (${Number(info.area).toFixed(2)} m²)</span>
                    <button onclick="window.__gvFecharModal()" style="background:transparent; border:none; color:#94a3b8; font-size:20px; cursor:pointer;">✖</button>
                </div>

                <div style="margin-bottom:12px;">
                    <label style="display:block; font-size:12px; color:#fde047; margin-bottom:4px;">Nome do Ambiente:</label>
                    <input id="gv-amb-nome" type="text" value="${escHtml(info.nome)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:8px 10px; font-size:14px;" />
                </div>

                <div style="margin-bottom:12px;">
                    <label style="display:block; font-size:12px; font-weight:bold; color:#e2e8f0; margin-bottom:5px;">Nível do Piso (m):</label>
                    <div style="display:flex; gap:6px;">
                        <button onclick="window.__gvStepInput('gv-amb-piso', -0.01, -2.0)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:7px 12px; cursor:pointer; font-weight:bold;">-0.01</button>
                        <input id="gv-amb-piso" type="number" step="0.01" value="${Number(info.nivel_piso).toFixed(2)}" style="flex:1; background:#020617; color:#fff; border:1px solid #475569; border-radius:6px; padding:7px; font-size:15px; font-weight:bold; text-align:center;" />
                        <button onclick="window.__gvStepInput('gv-amb-piso', 0.01, -2.0)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:7px 12px; cursor:pointer; font-weight:bold;">+0.01</button>
                    </div>
                </div>

                <div style="background:#1e293b; padding:10px 12px; border-radius:8px; margin-bottom:14px;">
                    <label style="display:flex; align-items:center; gap:8px; font-size:13px; font-weight:bold; color:#f8fafc; cursor:pointer; margin-bottom:8px;">
                        <input id="gv-amb-tem-gesso" type="checkbox" ${temGesso ? 'checked' : ''} onchange="window.__gvToggleGessoAmb()" style="width:16px; height:16px; cursor:pointer;" />
                        Possui forro de gesso (espessura 1,5 cm)
                    </label>
                    <div id="gv-amb-gesso-wrap" style="opacity:${temGesso ? '1' : '0.38'}; pointer-events:${temGesso ? 'auto' : 'none'}; transition:opacity 0.15s;">
                        <label style="display:block; font-size:12px; color:#cbd5e1; margin-bottom:5px;">Altura do Forro de Gesso (m):</label>
                        <div style="display:flex; gap:6px;">
                            <button onclick="window.__gvStepInput('gv-amb-gesso', -0.05, 1.80)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:7px 12px; cursor:pointer; font-weight:bold;">-0.05</button>
                            <input id="gv-amb-gesso" type="number" step="0.05" value="${Number(info.altura_gesso).toFixed(2)}" style="flex:1; background:#020617; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:7px; font-size:15px; font-weight:bold; text-align:center;" />
                            <button onclick="window.__gvStepInput('gv-amb-gesso', 0.05, 1.80)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:7px 12px; cursor:pointer; font-weight:bold;">+0.05</button>
                        </div>
                    </div>
                </div>

                <div style="display:flex; gap:8px;">
                    <button onclick="window.__gvSalvarAmb('${escHtml(info.id)}')" style="flex:2; background:#0284c7; color:#fff; border:none; border-radius:8px; padding:10px; font-size:14px; font-weight:bold; cursor:pointer;">💾 Salvar Ambiente</button>
                    <button onclick="window.__gvFecharModal()" style="flex:0.8; background:#475569; color:#fff; border:none; border-radius:8px; padding:10px; cursor:pointer;">Cancelar</button>
                </div>
            `;
            modal.style.display = 'block';
        }

        // ---- Modal 3: Caixas Elétricas (4x2 / 4x4 + Quadro + Circuito + Equipamento + Carga W) ----
        function abrirModalEle(elid) {
            const info = parentWin.__gvMetaEle && parentWin.__gvMetaEle[elid];
            if (!info) return;
            const modal = garantirModal();
            const catE = parentWin.__gvCatEle || {};
            const optsAmb = '<option value="">(Sem ambiente)</option>' + montarOpts(parentWin.__gvListaAmbs || [], info.ambiente);
            const listaF = info.caixa === '4x4' ? catE.f_4x4 : catE.f_4x2;
            const optsFunc = montarOpts(listaF, info.funcao);
            const optsQuadro = montarOpts(catE.quadros || ['QDG'], info.quadro_id || 'QDG');
            const optsEquip = montarOpts(catE.equipamentos || ['Tomada de Uso Geral (TUG 100 VA)'], info.equipamento || 'Tomada de Uso Geral (TUG 100 VA)');
            const tensAtual = String(info.tensao_v || 127);

            modal.innerHTML = `
                <div style="display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid #334155; padding-bottom:10px; margin-bottom:10px;">
                    <span id="gv-ele-modal-titulo" style="font-size:16px; font-weight:bold; color:#f87171;">⚡ Editar ${escHtml(info.id)} (Caixa ${escHtml(info.caixa)})</span>
                    <button onclick="window.__gvFecharModal()" style="background:transparent; border:none; color:#94a3b8; font-size:20px; cursor:pointer;">✖</button>
                </div>

                <div style="display:grid; grid-template-columns:0.75fr 1.65fr; gap:8px; margin-bottom:10px;">
                    <div>
                        <label style="display:block; font-size:11.5px; color:#cbd5e1; margin-bottom:3px;">Caixa:</label>
                        <select id="gv-ele-caixa" onchange="window.__gvSyncEleCaixaOpcoes('${escHtml(info.id)}')" style="width:100%; background:#1e293b; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px;">
                            <option value="4x2"${info.caixa === '4x2' ? ' selected' : ''}>4x2</option>
                            <option value="4x4"${info.caixa === '4x4' ? ' selected' : ''}>4x4</option>
                        </select>
                    </div>
                    <div>
                        <label style="display:block; font-size:11.5px; color:#cbd5e1; margin-bottom:3px;">Função / Módulos:</label>
                        <select id="gv-ele-funcao" style="width:100%; background:#1e293b; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px;">
                            ${optsFunc}
                        </select>
                    </div>
                </div>

                <div style="background:#1e293b; padding:9px 11px; border-radius:8px; margin-bottom:10px; border:1px solid #334155;">
                    <div style="font-size:11px; color:#fde047; font-weight:bold; margin-bottom:6px;">⚡ Circuito, Quadro de Luz e Carga Máxima (NBR 5410):</div>
                    <div style="display:grid; grid-template-columns:1fr 0.9fr; gap:8px; margin-bottom:8px;">
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Quadro de Luz:</label>
                            <select id="gv-ele-quadro" style="width:100%; background:#0f172a; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:6px;">
                                ${optsQuadro}
                            </select>
                        </div>
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Circuito (ex: C01, TUE01):</label>
                            <input id="gv-ele-circuito" type="text" value="${escHtml(info.circuito || 'C01')}" style="width:100%; box-sizing:border-box; background:#020617; color:#fde047; border:1px solid #38bdf8; border-radius:6px; padding:6px 8px; font-weight:bold; text-align:center;" />
                        </div>
                    </div>
                    <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Equipamento Conectado (auto-preenche potência):</label>
                    <select id="gv-ele-equip" onchange="window.__gvSyncEleEquip()" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px; margin-bottom:8px;">
                        ${optsEquip}
                    </select>
                    <div style="display:grid; grid-template-columns:1.2fr 0.8fr; gap:8px;">
                        <div>
                            <label style="display:block; font-size:11px; color:#4ade80; margin-bottom:3px;">Carga Máxima Ligada (W):</label>
                            <input id="gv-ele-pot" type="number" min="0" max="20000" step="10" value="${Number(info.potencia_w || 0).toFixed(0)}" style="width:100%; box-sizing:border-box; background:#020617; color:#4ade80; border:1px solid #22c55e; border-radius:6px; padding:6px; font-weight:bold; text-align:center;" />
                        </div>
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Tensão (V):</label>
                            <select id="gv-ele-tensao" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px;">
                                <option value="127"${tensAtual === '127' ? ' selected' : ''}>127 V</option>
                                <option value="220"${tensAtual === '220' ? ' selected' : ''}>220 V</option>
                                <option value="380"${tensAtual === '380' ? ' selected' : ''}>380 V</option>
                            </select>
                        </div>
                    </div>
                </div>

                <div style="background:#1e293b; padding:9px 11px; border-radius:8px; margin-bottom:10px;">
                    <label style="display:block; font-size:11.5px; color:#cbd5e1; margin-bottom:3px;">Ambiente Associado:</label>
                    <select id="gv-ele-amb-sel" onchange="window.__gvSyncEleAmbInput()" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:5px; margin-bottom:6px;">
                        ${optsAmb}
                    </select>
                    <input id="gv-ele-amb-rename" type="text" value="${escHtml(info.ambiente)}" placeholder="Renomear ambiente (opcional)..." style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:6px 8px; font-size:12px;" />
                </div>

                <div style="margin-bottom:10px;">
                    <label style="display:block; font-size:11.5px; font-weight:bold; color:#e2e8f0; margin-bottom:4px;">Altura do Piso (m):</label>
                    <div style="display:flex; gap:6px; margin-bottom:6px;">
                        <button onclick="window.__gvStepInput('gv-ele-alt', -0.05, 0.05)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:6px 12px; cursor:pointer; font-weight:bold;">-0.05</button>
                        <input id="gv-ele-alt" type="number" step="0.05" value="${Number(info.altura_m).toFixed(2)}" style="flex:1; background:#020617; color:#fff; border:1px solid #f87171; border-radius:6px; padding:6px; font-size:14px; font-weight:bold; text-align:center;" />
                        <button onclick="window.__gvStepInput('gv-ele-alt', 0.05, 0.05)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:6px 12px; cursor:pointer; font-weight:bold;">+0.05</button>
                    </div>
                    <div style="display:flex; gap:6px;">
                        <button onclick="window.__gvSetEleAlt(0.30)" style="flex:1; background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:4px; font-size:11px; cursor:pointer;">Baixa 0.30</button>
                        <button onclick="window.__gvSetEleAlt(1.10)" style="flex:1; background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:4px; font-size:11px; cursor:pointer;">Média 1.10</button>
                        <button onclick="window.__gvSetEleAlt(1.20)" style="flex:1; background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:4px; font-size:11px; cursor:pointer;">Bancada 1.20</button>
                        <button onclick="window.__gvSetEleAlt(2.00)" style="flex:1; background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:4px; font-size:11px; cursor:pointer;">Alta 2.00</button>
                    </div>
                </div>

                <div style="margin-bottom:12px; display:flex; flex-direction:column; gap:5px; font-size:12px; color:#cbd5e1;">
                    <label style="cursor:pointer;"><input id="gv-ele-all-amb" type="checkbox" /> Aplicar altura a todos os pontos desta mesma função neste ambiente</label>
                    <label style="cursor:pointer;"><input id="gv-ele-ativa" type="checkbox" ${info.ativa ? 'checked' : ''} /> Ponto elétrico ativo no 3D, vistas e circuitos (desmarque para remover)</label>
                </div>

                <div style="display:flex; gap:8px;">
                    <button onclick="window.__gvSalvarEle('${escHtml(info.id)}')" style="flex:2; background:#dc2626; color:#fff; border:none; border-radius:8px; padding:10px; font-size:14px; font-weight:bold; cursor:pointer;">💾 Salvar e Atualizar 3D / Circuitos</button>
                    <button onclick="window.__gvFecharModal()" style="flex:0.8; background:#475569; color:#fff; border:none; border-radius:8px; padding:10px; cursor:pointer;">Cancelar</button>
                </div>
            `;
            modal.style.display = 'block';
        }

        // ---- Modal 4: Móveis & Marcenaria ----
        function abrirModalMov(mid) {
            const info = parentWin.__gvMetaMov && parentWin.__gvMetaMov[mid];
            if (!info) return;
            const modal = garantirModal();
            const cat = parentWin.__gvCatMov || {};
            const optsAmb = '<option value="">(Sem ambiente)</option>' + montarOpts(parentWin.__gvListaAmbs || [], info.ambiente);

            modal.innerHTML = `
                <div style="display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid #334155; padding-bottom:10px; margin-bottom:12px;">
                    <span style="font-size:16px; font-weight:bold; color:#34d399;">🪑 Editar ${escHtml(info.id)} — ${escHtml(info.nome)}</span>
                    <button onclick="window.__gvFecharModal()" style="background:transparent; border:none; color:#94a3b8; font-size:20px; cursor:pointer;">✖</button>
                </div>

                <div style="display:grid; grid-template-columns:1fr 1fr; gap:8px; margin-bottom:10px;">
                    <div>
                        <label style="display:block; font-size:12px; color:#cbd5e1; margin-bottom:3px;">Nome do Móvel:</label>
                        <input id="gv-mov-nome" type="text" value="${escHtml(info.nome)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #34d399; border-radius:6px; padding:6px 8px;" />
                    </div>
                    <div>
                        <label style="display:block; font-size:12px; color:#cbd5e1; margin-bottom:3px;">Categoria:</label>
                        <select id="gv-mov-cat" style="width:100%; background:#1e293b; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px;">
                            ${montarOpts(cat.categorias, info.categoria)}
                        </select>
                    </div>
                </div>

                <div style="background:#1e293b; padding:9px 11px; border-radius:8px; margin-bottom:10px;">
                    <div style="display:grid; grid-template-columns:1fr 1fr; gap:8px; margin-bottom:8px;">
                        <div>
                            <label style="display:block; font-size:11px; color:#38bdf8; margin-bottom:3px;">Tipo de Frente:</label>
                            <select id="gv-mov-frente" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px;">
                                ${montarOpts(cat.frentes, info.tipo_frente)}
                            </select>
                        </div>
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Material Caixa:</label>
                            <select id="gv-mov-matc" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px;">
                                ${montarOpts(cat.mat_caixa, info.material_caixa)}
                            </select>
                        </div>
                    </div>
                    <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Tampo / Bancada:</label>
                    <select id="gv-mov-matt" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px;">
                        ${montarOpts(cat.mat_tampo, info.material_tampo)}
                    </select>
                </div>

                <div style="display:grid; grid-template-columns:1fr 1fr 1fr 1fr; gap:6px; margin-bottom:10px;">
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Larg (m):</label>
                        <input id="gv-mov-larg" type="number" step="0.05" value="${Number(info.largura).toFixed(2)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #34d399; border-radius:5px; padding:6px; text-align:center; font-weight:bold;" />
                    </div>
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Prof (m):</label>
                        <input id="gv-mov-prof" type="number" step="0.05" value="${Number(info.profundidade).toFixed(2)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:6px; text-align:center;" />
                    </div>
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Alt (m):</label>
                        <input id="gv-mov-alt" type="number" step="0.05" value="${Number(info.altura).toFixed(2)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #34d399; border-radius:5px; padding:6px; text-align:center; font-weight:bold;" />
                    </div>
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Base Z:</label>
                        <input id="gv-mov-zbase" type="number" step="0.05" value="${Number(info.z_base).toFixed(2)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:6px; text-align:center;" />
                    </div>
                </div>

                <div style="display:grid; grid-template-columns:1fr 1fr 1.2fr; gap:6px; margin-bottom:10px;">
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Posição X (m):</label>
                        <input id="gv-mov-cx" type="number" step="0.05" value="${Number(info.cx).toFixed(3)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:6px; text-align:center;" />
                    </div>
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Posição Y (m):</label>
                        <input id="gv-mov-cy" type="number" step="0.05" value="${Number(info.cy).toFixed(3)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:6px; text-align:center;" />
                    </div>
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Rotação (°):</label>
                        <div style="display:flex; gap:4px;">
                            <input id="gv-mov-rot" type="number" step="90" value="${Number(info.rotacao_graus).toFixed(0)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:6px; text-align:center;" />
                            <button onclick="window.__gvRotMov(90)" style="background:#334155; color:#fff; border:none; border-radius:5px; padding:0 8px; cursor:pointer; font-weight:bold;">+90°</button>
                        </div>
                    </div>
                </div>

                <div style="background:#1e293b; padding:8px 11px; border-radius:8px; margin-bottom:10px;">
                    <div style="font-size:11px; color:#fde047; margin-bottom:6px; font-weight:bold;">Modulação Interna (camada tracejada):</div>
                    <div style="display:grid; grid-template-columns:1fr 1fr 1fr; gap:6px; margin-bottom:6px;">
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1;">Módulos:</label>
                            <input id="gv-mov-mod" type="number" min="1" max="10" step="1" value="${Number(info.qtd_modulos)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px; text-align:center;" />
                        </div>
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1;">Prateleiras:</label>
                            <input id="gv-mov-prat" type="number" min="0" max="12" step="1" value="${Number(info.qtd_prateleiras)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px; text-align:center;" />
                        </div>
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1;">Gavetas:</label>
                            <input id="gv-mov-gav" type="number" min="0" max="12" step="1" value="${Number(info.qtd_gavetas)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px; text-align:center;" />
                        </div>
                    </div>
                    <div style="display:flex; gap:12px; font-size:12px; color:#cbd5e1;">
                        <label style="cursor:pointer;"><input id="gv-mov-cabid" type="checkbox" ${info.tem_cabideiro ? 'checked' : ''} /> Cabideiro</label>
                        <label style="cursor:pointer;"><input id="gv-mov-maleiro" type="checkbox" ${info.tem_maleiro ? 'checked' : ''} /> Maleiro</label>
                        <label style="cursor:pointer;"><input id="gv-mov-abertas" type="checkbox" ${info.portas_abertas ? 'checked' : ''} /> Portas Abertas</label>
                    </div>
                </div>

                <div style="background:#1e293b; padding:8px 11px; border-radius:8px; margin-bottom:10px;">
                    <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Ambiente Associado:</label>
                    <select id="gv-mov-amb-sel" onchange="window.__gvSyncMovAmbInput()" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:5px; margin-bottom:6px;">
                        ${optsAmb}
                    </select>
                    <input id="gv-mov-amb-rename" type="text" value="${escHtml(info.ambiente)}" placeholder="Renomear ambiente (opcional)..." style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:6px 8px; font-size:12px;" />
                </div>

                <div style="margin-bottom:12px; font-size:12px; color:#cbd5e1;">
                    <label style="cursor:pointer;"><input id="gv-mov-ativo" type="checkbox" ${info.ativo ? 'checked' : ''} /> Móvel ativo no 3D, vistas e marcenaria (desmarque para ocultar)</label>
                </div>

                <div style="display:flex; gap:8px;">
                    <button onclick="window.__gvSalvarMov('${escHtml(info.id)}')" style="flex:2; background:#059669; color:#fff; border:none; border-radius:8px; padding:10px; font-size:14px; font-weight:bold; cursor:pointer;">💾 Salvar e Atualizar 3D</button>
                    <button onclick="window.__gvFecharModal()" style="flex:0.8; background:#475569; color:#fff; border:none; border-radius:8px; padding:10px; cursor:pointer;">Cancelar</button>
                </div>
            `;
            modal.style.display = 'block';
        }

        // ---- Modal 5: Quadros de Luz (ENTRADA / QDG / QDS 01, QDS 02...) ----
        function abrirModalQdr(qid) {
            const info = parentWin.__gvMetaQdr && parentWin.__gvMetaQdr[qid];
            if (!info) return;
            const modal = garantirModal();
            const catQ = parentWin.__gvCatQdr || {};
            const ehEnt = info.tipo === 'ENTRADA';
            const optsAmb = '<option value="">(Sem ambiente)</option>' + montarOpts(parentWin.__gvListaAmbs || [], info.ambiente);
            const paisLista = (catQ.pais || ['', 'ENTRADA', 'QDG']).filter(function(p) { return p !== info.id; });
            const optsPai = montarOpts(paisLista, info.pai_id || '');
            const optsSys = montarOpts(catQ.sistemas || ['Bifásico 127/220V (2F+N+T)'], catQ.sistema_atual || 'Bifásico 127/220V (2F+N+T)');
            const optsDisjEnt = montarOpts((catQ.disjuntores_entrada || [40, 50, 63, 80, 100]).map(String), String(catQ.disjuntor_entrada_atual || 63));

            modal.innerHTML = `
                <div style="display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid #334155; padding-bottom:10px; margin-bottom:10px;">
                    <span style="font-size:16px; font-weight:bold; color:#60a5fa;">⚡ Editar ${escHtml(info.id)} (${escHtml(info.tipo)})</span>
                    <button onclick="window.__gvFecharModal()" style="background:transparent; border:none; color:#94a3b8; font-size:20px; cursor:pointer;">✖</button>
                </div>

                <div style="display:grid; grid-template-columns:0.75fr 1.65fr; gap:8px; margin-bottom:10px;">
                    <div>
                        <label style="display:block; font-size:11.5px; color:#cbd5e1; margin-bottom:3px;">Tipo:</label>
                        <select id="gv-qdr-tipo" onchange="window.__gvSyncQdrTipo()" style="width:100%; background:#1e293b; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px;">
                            <option value="ENTRADA"${info.tipo === 'ENTRADA' ? ' selected' : ''}>ENTRADA</option>
                            <option value="QDG"${info.tipo === 'QDG' ? ' selected' : ''}>QDG</option>
                            <option value="QDS"${info.tipo === 'QDS' ? ' selected' : ''}>QDS</option>
                        </select>
                    </div>
                    <div>
                        <label style="display:block; font-size:11.5px; color:#cbd5e1; margin-bottom:3px;">Nome / Identificação:</label>
                        <input id="gv-qdr-nome" type="text" value="${escHtml(info.nome)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:6px 8px;" />
                    </div>
                </div>

                <div id="gv-qdr-bloco-entrada" style="display:${ehEnt ? 'block' : 'none'}; background:#1e293b; padding:9px 11px; border-radius:8px; margin-bottom:10px; border:1px solid #3b82f6;">
                    <div style="font-size:11px; color:#fde047; font-weight:bold; margin-bottom:6px;">⚡ Padrão de Entrada da Concessionária:</div>
                    <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Sistema de Fornecimento:</label>
                    <select id="gv-qdr-sys" style="width:100%; background:#0f172a; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:6px; margin-bottom:8px;">
                        ${optsSys}
                    </select>
                    <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Disjuntor de Entrada (A):</label>
                    <select id="gv-qdr-disj-ent" style="width:100%; background:#0f172a; color:#4ade80; border:1px solid #22c55e; border-radius:6px; padding:6px; font-weight:bold;">
                        ${optsDisjEnt}
                    </select>
                </div>

                <div id="gv-qdr-bloco-dist" style="display:${ehEnt ? 'none' : 'block'}; background:#1e293b; padding:9px 11px; border-radius:8px; margin-bottom:10px; border:1px solid #334155;">
                    <div style="font-size:11px; color:#38bdf8; font-weight:bold; margin-bottom:6px;">🔌 Alimentação, Proteções (NBR 5410) e Reserva:</div>
                    <div style="display:grid; grid-template-columns:1fr 1fr 0.8fr; gap:8px; margin-bottom:8px;">
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Alimentado por:</label>
                            <select id="gv-qdr-pai" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px;">
                                ${optsPai}
                            </select>
                        </div>
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Dist. Manual (m):</label>
                            <input id="gv-qdr-dist" type="number" min="0" max="300" step="0.5" value="${Number(info.distancia_pai_manual_m || 0).toFixed(1)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px; text-align:center;" />
                        </div>
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Reserva (%):</label>
                            <input id="gv-qdr-res" type="number" min="0" max="100" step="5" value="${Number(info.reserva_pct || 25).toFixed(0)}" style="width:100%; box-sizing:border-box; background:#020617; color:#4ade80; border:1px solid #475569; border-radius:6px; padding:6px; text-align:center; font-weight:bold;" />
                        </div>
                    </div>
                    <div style="display:flex; gap:16px; font-size:12px; color:#e2e8f0;">
                        <label style="cursor:pointer;"><input id="gv-qdr-dps" type="checkbox" ${info.tem_dps ? 'checked' : ''} /> Proteção Surtos (DPS)</label>
                        <label style="cursor:pointer;"><input id="gv-qdr-idr" type="checkbox" ${info.tem_idr ? 'checked' : ''} /> Proteção Choques (IDR 30mA)</label>
                    </div>
                </div>

                <div style="background:#1e293b; padding:9px 11px; border-radius:8px; margin-bottom:10px;">
                    <label style="display:block; font-size:11.5px; color:#cbd5e1; margin-bottom:3px;">Ambiente Associado:</label>
                    <select id="gv-qdr-amb-sel" onchange="window.__gvSyncQdrAmbInput()" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:5px; margin-bottom:6px;">
                        ${optsAmb}
                    </select>
                    <input id="gv-qdr-amb-rename" type="text" value="${escHtml(info.ambiente)}" placeholder="Renomear ambiente (opcional)..." style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:6px 8px; font-size:12px;" />
                </div>

                <div style="display:grid; grid-template-columns:1fr 1fr; gap:8px; margin-bottom:8px;">
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Posição X (m):</label>
                        <input id="gv-qdr-cx" type="number" step="0.05" value="${Number(info.cx).toFixed(3)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:6px; text-align:center;" />
                    </div>
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Posição Y (m):</label>
                        <input id="gv-qdr-cy" type="number" step="0.05" value="${Number(info.cy).toFixed(3)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:6px; text-align:center;" />
                    </div>
                </div>

                <div style="margin-bottom:10px;">
                    <label style="display:block; font-size:11.5px; font-weight:bold; color:#e2e8f0; margin-bottom:4px;">Altura de Instalação Z (m):</label>
                    <div style="display:flex; gap:6px; margin-bottom:6px;">
                        <button onclick="window.__gvStepInput('gv-qdr-z', -0.05, 0.20)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:6px 12px; cursor:pointer; font-weight:bold;">-0.05</button>
                        <input id="gv-qdr-z" type="number" step="0.05" value="${Number(info.z_inst).toFixed(2)}" style="flex:1; background:#020617; color:#fff; border:1px solid #60a5fa; border-radius:6px; padding:6px; font-size:14px; font-weight:bold; text-align:center;" />
                        <button onclick="window.__gvStepInput('gv-qdr-z', 0.05, 0.20)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:6px 12px; cursor:pointer; font-weight:bold;">+0.05</button>
                    </div>
                    <div style="display:flex; gap:6px;">
                        <button onclick="window.__gvSetQdrAlt(1.20)" style="flex:1; background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:4px; font-size:11px; cursor:pointer;">1.20m</button>
                        <button onclick="window.__gvSetQdrAlt(1.40)" style="flex:1; background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:4px; font-size:11px; cursor:pointer;">1.40m</button>
                        <button onclick="window.__gvSetQdrAlt(1.50)" style="flex:1; background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:4px; font-size:11px; cursor:pointer;">Padrão 1.50m</button>
                        <button onclick="window.__gvSetQdrAlt(1.60)" style="flex:1; background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:4px; font-size:11px; cursor:pointer;">1.60m</button>
                    </div>
                </div>

                <input id="gv-qdr-obs" type="text" value="${escHtml(info.obs || '')}" placeholder="Observações técnicas do quadro (opcional)..." style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px 8px; font-size:12px; margin-bottom:10px;" />

                <div style="margin-bottom:12px; font-size:12px; color:#cbd5e1;">
                    <label style="cursor:pointer;"><input id="gv-qdr-ativo" type="checkbox" ${info.ativo ? 'checked' : ''} /> Quadro ativo no 3D e no cálculo NBR 5410</label>
                </div>

                <div style="display:flex; gap:8px;">
                    <button onclick="window.__gvSalvarQdr('${escHtml(info.id)}')" style="flex:2; background:#2563eb; color:#fff; border:none; border-radius:8px; padding:10px; font-size:14px; font-weight:bold; cursor:pointer;">💾 Salvar Quadro e Atualizar 3D</button>
                    <button onclick="window.__gvFecharModal()" style="flex:0.8; background:#475569; color:#fff; border:none; border-radius:8px; padding:10px; cursor:pointer;">Cancelar</button>
                </div>
            `;
            modal.style.display = 'block';
        }

        // ---- Roteamento centralizado de cliques ----
        parentWin.__gvAbrirPorCodigo = function(cod) {
            if (!cod) return;
            try {
                const s = String(cod);
                if (s.startsWith('QDR:')) abrirModalQdr(s.slice(4));
                else if (s.startsWith('ESQ:')) abrirModalEsq(s.slice(4));
                else if (s.startsWith('AMB:')) abrirModalAmb(s.slice(4));
                else if (s.startsWith('ELE:')) abrirModalEle(s.slice(4));
                else if (s.startsWith('MOV:')) abrirModalMov(s.slice(4));
            } catch (err) {
                console.error('[GV3D AbrirModal Error]', err);
                if (typeof parentWin.__gvSetStatus === 'function') {
                    parentWin.__gvSetStatus('🔴 Erro ao abrir edição: ' + (err && err.message ? err.message : String(err)), '#f87171');
                }
            }
        };

        function extrairCodDePontos(points) {
            if (!Array.isArray(points)) return null;
            let melhorCod = null;
            let melhorPrio = 999;
            for (const pt of points) {
                if (!pt) continue;
                let raw = pt.customdata;
                if ((raw === undefined || raw === null) && typeof pt.pointNumber === 'number') {
                    if (pt.data && Array.isArray(pt.data.customdata)) {
                        raw = pt.data.customdata[pt.pointNumber];
                    } else if (pt.fullData && Array.isArray(pt.fullData.customdata)) {
                        raw = pt.fullData.customdata[pt.pointNumber];
                    }
                }
                if (raw === undefined || raw === null) continue;
                const cd = Array.isArray(raw) ? String(raw[0]) : String(raw);
                for (let idxP = 0; idxP < PREFIXOS_EDITAVEIS.length; idxP++) {
                    if (cd.startsWith(PREFIXOS_EDITAVEIS[idxP])) {
                        if (idxP < melhorPrio) {
                            melhorPrio = idxP;
                            melhorCod = cd;
                        }
                        break;
                    }
                }
            }
            return melhorCod;
        }
        parentWin.__gvExtrairCod3D = extrairCodDePontos;

        if (!parentWin.__gvEscListener) {
            parentWin.__gvEscListener = true;
            parentWin.addEventListener('keydown', function(e) {
                if (e.key === 'Escape') {
                    const m = parentDoc.getElementById('gv-modal-edit-3d');
                    if (m) m.style.display = 'none';
                }
            });
        }

        // ---- Vínculo ao Plotly 3D + trava de câmera ----
        let tentativas = 0;
        function vincularEventos3D() {
            const plot3d = obterPlot3D();
            if (!plot3d) {
                tentativas += 1;
                if (tentativas < 60) {
                    setTimeout(vincularEventos3D, 250);
                } else {
                    setStatus('⚠️ Gráfico 3D ainda não detectado nesta aba.', '#fbbf24');
                }
                return;
            }

            if (parentWin.__gvLastCam3D) {
                const camSalva = parentWin.__gvLastCam3D;
                [0, 80, 220, 450].forEach(function(ms) {
                    setTimeout(function() { aplicarCamera3D(plot3d, camSalva); }, ms);
                });
            }

            setStatus('🟢 Edição 3D e trava de câmera ativas — clique em qualquer Quadro (QDG/QDS/Entrada), Porta, Janela, Caixa Elétrica, Móvel ou Ambiente.', '#4ade80');

            if (plot3d.__gvClickBoundV7) return;
            plot3d.__gvClickBoundV7 = true;

            let ultimoHoverCod = null;
            let clearTimer = null;
            let downPos = null;
            let ultimoCliqueTs = 0;
            let precisaRestaurarCam = false;

            function salvarCamAtual() {
                const c = lerCamera3D(plot3d);
                if (c) parentWin.__gvLastCam3D = c;
            }

            function agendarRestauracaoCam() {
                const alvoCam = parentWin.__gvLastCam3D;
                if (!alvoCam) return;
                [0, 40, 120, 260].forEach(function(ms) {
                    setTimeout(function() { aplicarCamera3D(plot3d, alvoCam); }, ms);
                });
            }

            plot3d.on('plotly_relayout', function(ev) {
                if (ev && (ev['scene.camera'] || ev['scene.camera.eye'])) salvarCamAtual();
            });
            plot3d.on('plotly_legendclick', function() { salvarCamAtual(); precisaRestaurarCam = true; });
            plot3d.on('plotly_legenddoubleclick', function() { salvarCamAtual(); precisaRestaurarCam = true; });
            plot3d.on('plotly_restyle', function() {
                if (precisaRestaurarCam || parentWin.__gvLastCam3D) {
                    precisaRestaurarCam = true;
                    agendarRestauracaoCam();
                }
            });
            plot3d.on('plotly_afterplot', function() {
                if (precisaRestaurarCam && parentWin.__gvLastCam3D) {
                    precisaRestaurarCam = false;
                    agendarRestauracaoCam();
                }
            });

            plot3d.on('plotly_hover', function(data) {
                if (data && data.points && data.points.length > 0) {
                    const extrair = parentWin.__gvExtrairCod3D || extrairCodDePontos;
                    const cod = extrair(data.points);
                    if (clearTimer) { clearTimeout(clearTimer); clearTimer = null; }
                    if (cod) {
                        ultimoHoverCod = cod;
                        if (typeof parentWin.__gvSetStatus === 'function') {
                            parentWin.__gvSetStatus('🟢 Em foco: ' + cod + ' — clique agora para abrir a edição.', '#38bdf8');
                        }
                    } else {
                        // Limpa o foco anterior imediatamente ao passar por cima de itens somente informativos!
                        ultimoHoverCod = null;
                        if (typeof parentWin.__gvSetStatus === 'function') {
                            parentWin.__gvSetStatus('🟢 Edição 3D ativa — passe o mouse sobre um Quadro, Porta, Janela, Caixa Elétrica, Móvel ou Ambiente.', '#4ade80');
                        }
                    }
                }
            });
            plot3d.on('plotly_unhover', function() {
                if (clearTimer) clearTimeout(clearTimer);
                clearTimer = setTimeout(function() { ultimoHoverCod = null; }, 160);
            });
            plot3d.on('plotly_click', function(data) {
                if (data && data.points && data.points.length > 0) {
                    const extrair = parentWin.__gvExtrairCod3D || extrairCodDePontos;
                    const cod = extrair(data.points);
                    if (cod && (Date.now() - ultimoCliqueTs > 220)) {
                        ultimoCliqueTs = Date.now();
                        salvarCamAtual();
                        if (typeof parentWin.__gvAbrirPorCodigo === 'function') {
                            parentWin.__gvAbrirPorCodigo(cod);
                        }
                    }
                }
            });

            plot3d.addEventListener('click', function(e) {
                const btn = e.target && e.target.closest ? e.target.closest('a.modebar-btn') : null;
                if (btn) {
                    const attr = btn.getAttribute('data-attr') || '';
                    if (attr === 'resetDefault' || attr === 'resetLastSave') {
                        parentWin.__gvLastCam3D = null;
                        precisaRestaurarCam = false;
                    }
                }
            }, true);

            const glContainer = plot3d.querySelector('.gl-container') || plot3d;
            if (glContainer) {
                glContainer.addEventListener('mousedown', function(e) {
                    if (e.button === 0) downPos = { x: e.clientX, y: e.clientY };
                }, true);
                glContainer.addEventListener('mouseup', function(e) {
                    setTimeout(salvarCamAtual, 30);
                    if (e.button === 0 && downPos) {
                        const d = Math.hypot(e.clientX - downPos.x, e.clientY - downPos.y);
                        downPos = null;
                        if (d < 8 && ultimoHoverCod && (Date.now() - ultimoCliqueTs > 220)) {
                            const alvo = ultimoHoverCod;
                            setTimeout(function() {
                                if (Date.now() - ultimoCliqueTs > 220) {
                                    ultimoCliqueTs = Date.now();
                                    salvarCamAtual();
                                    if (typeof parentWin.__gvAbrirPorCodigo === 'function') {
                                        parentWin.__gvAbrirPorCodigo(alvo);
                                    }
                                }
                            }, 40);
                        }
                    }
                }, true);
                glContainer.addEventListener('wheel', function() {
                    setTimeout(salvarCamAtual, 60);
                }, { passive: true });
            }
        }

        vincularEventos3D();
    } catch (err) {
        console.error('[GV3D Modal Error]', err);
        setStatus('🔴 Erro na ponte 3D: ' + (err && err.message ? err.message : String(err)), '#f87171');
    }
})();
</script>
"""


def renderizar_ponte_edicao_3d(
    dados: dict,
    opcoes_ele_4x2: list[str] | None = None,
    opcoes_ele_4x4: list[str] | None = None,
) -> None:
    """
    Renderiza o campo-ponte oculto (`BRIDGE_3D_EDIT_INPUT`) e a ponte JS completa
    para edição no gráfico 3D (Portas, Janelas, Ambientes, Elétrica c/ Circuitos e Móveis) + trava de câmera.
    """
    st.markdown(
        """
        <style>
        div[data-testid="stTextInput"]:has(input[aria-label="BRIDGE_3D_EDIT_INPUT"]) {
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
    st.text_input("BRIDGE_3D_EDIT_INPUT", key="bridge_3d_edit_input", label_visibility="collapsed")

    meta_esq, meta_amb, meta_ele, meta_mov, meta_qdr, lista_ambs = _montar_metadados(dados)
    cat_esq, cat_ele, cat_mov, cat_qdr = _montar_catalogos(dados, opcoes_ele_4x2, opcoes_ele_4x4)

    st.session_state["_gv3d_render_seq"] = st.session_state.get("_gv3d_render_seq", 0) + 1
    render_seq = st.session_state["_gv3d_render_seq"]

    html_final = (
        _TEMPLATE_HTML_MODAL_3D
        .replace("__RENDER_SEQ__", str(render_seq))
        .replace("__JSON_ESQ__", _safe_json(meta_esq))
        .replace("__JSON_CAT_ESQ__", _safe_json(cat_esq))
        .replace("__JSON_AMB__", _safe_json(meta_amb))
        .replace("__JSON_ELE__", _safe_json(meta_ele))
        .replace("__JSON_CAT_ELE__", _safe_json(cat_ele))
        .replace("__JSON_MOV__", _safe_json(meta_mov))
        .replace("__JSON_CAT_MOV__", _safe_json(cat_mov))
        .replace("__JSON_QDR__", _safe_json(meta_qdr))
        .replace("__JSON_CAT_QDR__", _safe_json(cat_qdr))
        .replace("__JSON_LISTA_AMBS__", _safe_json(lista_ambs))
    )
    components.html(html_final, height=34)
