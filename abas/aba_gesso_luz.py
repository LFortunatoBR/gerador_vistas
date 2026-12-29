"""
Aba: 💡 Gesso Complexo & Iluminação
- 100% blindada contra NaN / None (evita travamentos do app).
- Edição flexível de sancas/rasgos/cortineiros/tabicas/ilhas:
  * 1, 2 (em L como no CAD), 3 (em U) ou 4 paredes com offsets iguais ou diferentes por parede;
  * Por Coordenadas Exatas (X, Y) sem precisar colar na parede;
  * Polígono Real do Ambiente (4, 5, 6+ paredes) com offset/largura individual por aresta;
  * Traçado Livre por Vértices (X, Y);
- Visualização ao vivo lado a lado: Planta do Forro do Ambiente + Detalhamento em Corte do Gesso
  (Ampliação 1:5 ou Corte Completo parede a parede) com todas as larguras e alturas editáveis!
"""

import re
import pandas as pd
import streamlit as st

from motores import motor_gesso_iluminacao as mgl

try:
    from motores import motor_planta_refletida_teto as mrcp
except Exception:
    mrcp = None

try:
    from motores import motor_caderno_rcp_pdf as mrcp_pdf
except Exception:
    mrcp_pdf = None


def _proximo_id_gesso(dados: dict) -> str:
    nums = []
    for g in dados.get("gesso_complexo", []) or []:
        m = re.match(r"^GS(\d+)$", str(g.get("id", "")), flags=re.I)
        if m:
            nums.append(int(m.group(1)))
    return f"GS{max(nums + [0]) + 1:02d}"


def _proximo_id_ilum(dados: dict) -> str:
    nums = []
    for il in dados.get("iluminacao", []) or []:
        m = re.match(r"^IL(\d+)$", str(il.get("id", "")), flags=re.I)
        if m:
            nums.append(int(m.group(1)))
    return f"IL{max(nums + [0]) + 1:02d}"


def _criar_gesso_preset(dados: dict, cfg: dict, ambiente_nome: str, preset: str) -> dict:
    gid = _proximo_id_gesso(dados)
    amb = mgl._obter_ambiente_por_nome(dados, ambiente_nome)
    z_piso = mgl._safe_float(amb.get("nivel_piso") if amb else cfg.get("nivel_piso_base"), 0.0)
    z_laje = mgl._safe_float(cfg.get("nivel_laje_sup"), 2.90)
    z_forro = z_piso + mgl._safe_float(amb.get("altura_gesso") if amb else 2.65, 2.65)
    if z_forro >= z_laje - 0.05:
        z_forro = max(z_piso + 2.00, z_laje - 0.15)
    ax0, ay0, ax1, ay1, pts_amb = mgl._bounds_do_ambiente(dados, ambiente_nome)

    base = {
        "id": gid,
        "ativo": True,
        "nome": f"{preset} ({ambiente_nome or 'Geral'})",
        "ambiente": ambiente_nome,
        "altura_laje": round(z_laje, 3),
        "altura_forro_principal": round(z_forro, 3),
        "espessura_placa": 0.015,
        "altura_z": round(max(z_piso + 1.80, z_forro - 0.12), 3),
        "altura_abertura_luz": 0.08,
        "altura_testeira": 0.05,
        "largura_sanca": 0.25,
        "largura_rasgo_luz": 0.12,
        "largura_aba_led": 0.07,
        "tem_led_indireto": True,
        "potencia_led_w_m": 12.0,
        "temp_cor_led": "3000K (Branco Quente)",
        "quadro_id": "QDG",
        "circuito": "IL01",
    }

    if preset == "Sanca em L (2 Laterais — estilo CAD)":
        base.update({
            "tipo_gesso": mgl.OPCOES_TIPO_GESSO[0],
            "modo_geometria": mgl.OPCOES_MODO_GEOMETRIA_GESSO[0],
            "lado_norte": True, "lado_leste": True, "lado_sul": False, "lado_oeste": False,
            "offset_norte": 0.15, "offset_leste": 0.15, "offset_sul": 0.0, "offset_oeste": 0.0,
            "largura_sanca": 0.20, "largura_rasgo_luz": 0.10, "altura_z": round(z_forro, 3),
        })
    elif preset == "Sanca em U (3 Paredes)":
        base.update({
            "tipo_gesso": mgl.OPCOES_TIPO_GESSO[0],
            "modo_geometria": mgl.OPCOES_MODO_GEOMETRIA_GESSO[0],
            "lado_norte": True, "lado_leste": True, "lado_oeste": True, "lado_sul": False,
            "offset_norte": 0.15, "offset_leste": 0.15, "offset_oeste": 0.15, "offset_sul": 0.0,
        })
    elif preset == "Sanca Perimetral (4 Paredes)":
        base.update({
            "tipo_gesso": mgl.OPCOES_TIPO_GESSO[1],
            "modo_geometria": mgl.OPCOES_MODO_GEOMETRIA_GESSO[0],
            "lado_norte": True, "lado_sul": True, "lado_leste": True, "lado_oeste": True,
            "offset_norte": 0.0, "offset_sul": 0.0, "offset_leste": 0.0, "offset_oeste": 0.0,
            "largura_sanca": 0.35,
        })
    elif preset == "Polígono Real (4+ Paredes)":
        arestas = mgl._extrair_arestas_poligono_ambiente(pts_amb)
        base.update({
            "tipo_gesso": mgl.OPCOES_TIPO_GESSO[0],
            "modo_geometria": mgl.OPCOES_MODO_GEOMETRIA_GESSO[2],
            "offset_poligono_m": 0.15,
            "arestas_config": [
                {"nome": a["nome"], "ativo": True, "offset_m": 0.15, "largura_m": 0.20}
                for a in arestas
            ],
        })
    elif preset == "Cortineiro Iluminado":
        base.update({
            "tipo_gesso": mgl.OPCOES_TIPO_GESSO[4],
            "modo_geometria": mgl.OPCOES_MODO_GEOMETRIA_GESSO[0],
            "lado_norte": True, "lado_sul": False, "lado_leste": False, "lado_oeste": False,
            "offset_norte": 0.0, "largura_sanca": 0.18, "largura_rasgo_luz": 0.18,
            "altura_z": round(z_forro, 3),
        })
    elif preset == "Ilha Flutuante (Eixos X/Y)":
        dx, dy = max(0.6, ax1 - ax0), max(0.6, ay1 - ay0)
        base.update({
            "tipo_gesso": mgl.OPCOES_TIPO_GESSO[5],
            "modo_geometria": mgl.OPCOES_MODO_GEOMETRIA_GESSO[1],
            "x_inicio": round(ax0 + dx * 0.20, 4),
            "x_fim": round(ax1 - dx * 0.20, 4),
            "y_inicio": round(ay0 + dy * 0.20, 4),
            "y_fim": round(ay1 - dy * 0.20, 4),
            "altura_z": round(max(z_piso + 1.80, z_forro - 0.15), 3),
        })
    else:
        base.update({
            "tipo_gesso": mgl.OPCOES_TIPO_GESSO[6],
            "modo_geometria": mgl.OPCOES_MODO_GEOMETRIA_GESSO[3],
            "largura_sanca": 0.10, "largura_rasgo_luz": 0.10, "altura_z": round(z_forro, 3),
            "pontos_poligono": [
                [round(ax0 + 0.25, 4), round(ay1 - 0.25, 4)],
                [round(ax1 - 0.25, 4), round(ay1 - 0.25, 4)],
                [round(ax1 - 0.25, 4), round(ay0 + 0.25, 4)],
            ],
            "fechado_poligono": False,
        })

    return mgl.normalizar_gesso_complexo(base, dados=dados, cfg_global=cfg)


def renderizar_aba_gesso_luz(dados: dict, cfg: dict, limpar_cache_fn=None) -> None:
    """Aba completa de Gesso Complexo (Sancas, Rasgos, Detalhamento em Corte) e Iluminação."""
    dados.setdefault("gesso_complexo", [])
    dados.setdefault("iluminacao", [])

    for i_g, gs_i in enumerate(dados["gesso_complexo"], start=1):
        if isinstance(gs_i, dict):
            mgl.normalizar_gesso_complexo(gs_i, dados=dados, cfg_global=cfg, idx=i_g)
    for i_l, il_i in enumerate(dados["iluminacao"], start=1):
        if isinstance(il_i, dict):
            mgl.normalizar_ponto_iluminacao(il_i, idx=i_l)

    st.subheader("💡 Gesso Complexo, Sancas, Detalhamento em Corte & Iluminação")
    st.caption(
        "Modele sancas abertas/invertidas, rasgos laterais em **L**, **U**, **4 ou mais paredes** (com offsets iguais ou individuais por parede) "
        "ou iniciando em **eixos X e Y exatos**, e visualize ao vivo o **Corte / Detalhamento Construtivo do Gesso** por ambiente."
    )

    ambs_lista = [a["nome"] for a in dados.get("ambientes", []) if a.get("nome")]
    quadros_disp = [
        q["id"] for q in (dados.get("quadros_eletricos") or [])
        if q.get("ativo", True) and str(q.get("tipo") or "").upper() != "ENTRADA"
    ] or ["QDG"]

    t_gesso, t_ilum, t_quant = st.tabs([
        f"📐 Sancas, Rasgos & Corte Detalhado ({len(dados['gesso_complexo'])})",
        f"💡 Pontos de Iluminação ({len(dados['iluminacao'])})",
        "📊 Quantitativo de Gesso & Fitas LED",
    ])

    with t_gesso:
        c_amb1, c_amb2, c_amb3 = st.columns([1.2, 1.4, 0.9])
        op_amb_sel = ambs_lista if ambs_lista else ["Geral"]
        amb_sel = c_amb1.selectbox(
            "🏠 Ambiente para editar / detalhar o gesso:",
            options=op_amb_sel,
            key="gesso_sel_ambiente_ativo",
        )
        preset_sel = c_amb2.selectbox(
            "Modelo rápido para adicionar neste ambiente:",
            options=[
                "Sanca em L (2 Laterais — estilo CAD)",
                "Sanca em U (3 Paredes)",
                "Sanca Perimetral (4 Paredes)",
                "Polígono Real (4+ Paredes)",
                "Cortineiro Iluminado",
                "Ilha Flutuante (Eixos X/Y)",
                "Rasgo / Canaleta Livre (X, Y)",
            ],
            key="gesso_sel_preset_novo",
        )
        if c_amb3.button("➕ Adicionar Peça de Gesso", type="primary", use_container_width=True, key="btn_add_gesso_novo"):
            nova_p = _criar_gesso_preset(dados, cfg, amb_sel, preset_sel)
            dados["gesso_complexo"].append(nova_p)
            st.session_state["gesso_peca_sel_id"] = nova_p["id"]
            st.session_state["versao_editor_gesso"] = int(st.session_state.get("versao_editor_gesso", 0)) + 1
            if callable(limpar_cache_fn):
                limpar_cache_fn()
            st.toast(f"📐 {nova_p['id']} ({preset_sel}) criado em {amb_sel}!", icon="📐")
            st.rerun()

        ax0, ay0, ax1, ay1, pts_amb = mgl._bounds_do_ambiente(dados, amb_sel)
        amb_obj = mgl._obter_ambiente_por_nome(dados, amb_sel)
        z_piso_a = mgl._safe_float(amb_obj.get("nivel_piso") if amb_obj else cfg.get("nivel_piso_base"), 0.0)
        alt_g_a = mgl._safe_float(amb_obj.get("altura_gesso") if amb_obj else 2.65, 2.65)
        n_paredes_amb = max(4, len(mgl._extrair_arestas_poligono_ambiente(pts_amb)))
        st.info(
            f"📏 **{amb_sel}** ({n_paredes_amb} paredes) — "
            f"**X ∈ `[{ax0:.4f}, {ax1:.4f}] m`** (Larg `{ax1 - ax0:.3f}m`) • "
            f"**Y ∈ `[{ay0:.4f}, {ay1:.4f}] m`** (Comp `{ay1 - ay0:.3f}m`) • "
            f"Piso `{z_piso_a:+.2f}m` • Forro Padrão `+{z_piso_a + alt_g_a:.2f}m` • Laje `+{mgl._safe_float(cfg.get('nivel_laje_sup'), 2.90):.2f}m`"
        )

        pecas_do_amb = [g for g in dados["gesso_complexo"] if str(g.get("ambiente") or "") == amb_sel]
        pecas_exibir = pecas_do_amb if pecas_do_amb else list(dados["gesso_complexo"])

        gs_sel = None
        if pecas_exibir:
            op_gs_ids = [g["id"] for g in pecas_exibir]
            op_gs_lbl = {g["id"]: f"{g['id']} — {g.get('nome', g['id'])} ({g.get('tipo_gesso', '')[:26]})" for g in pecas_exibir}
            id_pref = st.session_state.get("gesso_peca_sel_id")
            idx_gs = op_gs_ids.index(id_pref) if id_pref in op_gs_ids else 0
            c_ps1, c_ps2 = st.columns([2.4, 0.7])
            gs_id_sel = c_ps1.selectbox(
                "Peça de Gesso em edição (reflete ao vivo na Planta, no Corte e no 3D):",
                options=op_gs_ids,
                index=idx_gs,
                format_func=lambda gid: op_gs_lbl[gid],
                key="gesso_sel_peca_ativa",
            )
            st.session_state["gesso_peca_sel_id"] = gs_id_sel
            gs_sel = next((g for g in dados["gesso_complexo"] if g["id"] == gs_id_sel), None)
            if c_ps2.button("🗑️ Excluir Peça", use_container_width=True, key=f"btn_del_gs_{gs_id_sel}"):
                dados["gesso_complexo"] = [g for g in dados["gesso_complexo"] if g["id"] != gs_id_sel]
                st.session_state["versao_editor_gesso"] = int(st.session_state.get("versao_editor_gesso", 0)) + 1
                if callable(limpar_cache_fn):
                    limpar_cache_fn()
                st.toast(f"Peça {gs_id_sel} removida!", icon="🗑️")
                st.rerun()

        cc_v1, cc_v2, cc_v3, cc_v4 = st.columns([1.15, 1.35, 1.35, 0.75])
        eixo_corte = cc_v1.radio(
            "Direção do Corte A-A':",
            ["Horizontal (Eixo X)", "Vertical (Eixo Y)"],
            horizontal=True,
            key="gesso_radio_eixo_corte",
        )
        eh_h_c = "Horizontal" in eixo_corte
        lim_lo, lim_hi = (ay0, ay1) if eh_h_c else (ax0, ax1)
        if lim_hi <= lim_lo + 0.05:
            lim_hi = lim_lo + 1.0
        pos_corte = cc_v2.slider(
            f"Posição do Corte ({'Y' if eh_h_c else 'X'} em m):",
            min_value=float(round(lim_lo, 2)),
            max_value=float(round(lim_hi, 2)),
            value=float(round(0.5 * (lim_lo + lim_hi), 2)),
            step=0.05,
            key=f"gesso_sld_corte_{amb_sel}_{'H' if eh_h_c else 'V'}",
        )
        modo_zoom = cc_v3.radio(
            "Escala do Detalhamento:",
            ["Ampliação 1:5 (Detalhe da Sanca)", "Corte Completo do Ambiente"],
            horizontal=True,
            key="gesso_radio_zoom_corte",
        )
        fundo_esc_g = cc_v4.toggle("CAD Escuro", value=True, key="gesso_tog_cad_escuro")

        if gs_sel is not None:
            vg = int(st.session_state.get("versao_editor_gesso", 0))
            gid = gs_sel["id"]
            st.markdown(f"#### ⚙️ Parâmetros Editáveis — `{gid}` ({gs_sel.get('ambiente') or amb_sel})")

            with st.container(border=True):
                r1a, r1b, r1c, r1d = st.columns([1.1, 1.45, 1.55, 0.55])
                gs_sel["nome"] = r1a.text_input("Nome da Peça:", value=str(gs_sel["nome"]), key=f"gs_nm_{gid}_{vg}")
                gs_sel["tipo_gesso"] = r1b.selectbox(
                    "Tipo de Gesso / Sanca:",
                    options=mgl.OPCOES_TIPO_GESSO,
                    index=mgl.OPCOES_TIPO_GESSO.index(gs_sel["tipo_gesso"]) if gs_sel["tipo_gesso"] in mgl.OPCOES_TIPO_GESSO else 0,
                    key=f"gs_tp_{gid}_{vg}",
                )
                gs_sel["modo_geometria"] = r1c.selectbox(
                    "Modo de Posicionamento em Planta:",
                    options=mgl.OPCOES_MODO_GEOMETRIA_GESSO,
                    index=mgl.OPCOES_MODO_GEOMETRIA_GESSO.index(gs_sel["modo_geometria"]) if gs_sel["modo_geometria"] in mgl.OPCOES_MODO_GEOMETRIA_GESSO else 0,
                    key=f"gs_mg_{gid}_{vg}",
                )
                gs_sel["ativo"] = r1d.checkbox("Ativo", value=bool(gs_sel["ativo"]), key=f"gs_at_{gid}_{vg}")

                modo_cur = gs_sel["modo_geometria"]
                if modo_cur == mgl.OPCOES_MODO_GEOMETRIA_GESSO[0]:
                    st.markdown("**1️⃣ Paredes Ativas & Offsets Individuais (0,00 m = colada na parede | > 0 = afastada da parede):**")
                    cln, cls, cll, clo, cl_eq = st.columns([0.85, 0.85, 0.85, 0.85, 0.95])
                    gs_sel["lado_norte"] = cln.checkbox("Norte (+Y)", value=bool(gs_sel["lado_norte"]), key=f"gs_ln_{gid}_{vg}")
                    gs_sel["lado_sul"] = cls.checkbox("Sul (-Y)", value=bool(gs_sel["lado_sul"]), key=f"gs_ls_{gid}_{vg}")
                    gs_sel["lado_leste"] = cll.checkbox("Leste (+X)", value=bool(gs_sel["lado_leste"]), key=f"gs_ll_{gid}_{vg}")
                    gs_sel["lado_oeste"] = clo.checkbox("Oeste (-X)", value=bool(gs_sel["lado_oeste"]), key=f"gs_lo_{gid}_{vg}")
                    if cl_eq.button("⚖️ Igualar Offsets", use_container_width=True, key=f"gs_eq_off_{gid}_{vg}", help="Copia o Offset Norte para os 4 lados"):
                        v_eq = float(gs_sel["offset_norte"])
                        gs_sel["offset_sul"] = v_eq
                        gs_sel["offset_leste"] = v_eq
                        gs_sel["offset_oeste"] = v_eq
                        st.session_state["versao_editor_gesso"] = vg + 1
                        st.rerun()

                    co1, co2, co3, co4 = st.columns(4)
                    gs_sel["offset_norte"] = co1.number_input("Offset Parede Norte (m)", 0.0, 8.0, float(gs_sel["offset_norte"]), 0.01, format="%.3f", key=f"gs_on_{gid}_{vg}")
                    gs_sel["offset_sul"] = co2.number_input("Offset Parede Sul (m)", 0.0, 8.0, float(gs_sel["offset_sul"]), 0.01, format="%.3f", key=f"gs_os_{gid}_{vg}")
                    gs_sel["offset_leste"] = co3.number_input("Offset Parede Leste (m)", 0.0, 8.0, float(gs_sel["offset_leste"]), 0.01, format="%.3f", key=f"gs_ol_{gid}_{vg}")
                    gs_sel["offset_oeste"] = co4.number_input("Offset Parede Oeste (m)", 0.0, 8.0, float(gs_sel["offset_oeste"]), 0.01, format="%.3f", key=f"gs_oo_{gid}_{vg}")

                    gs_sel["usar_larguras_individuais"] = st.checkbox(
                        "Definir larguras de sanca diferentes em cada parede (Norte / Sul / Leste / Oeste)",
                        value=bool(gs_sel.get("usar_larguras_individuais", False)),
                        key=f"gs_uli_{gid}_{vg}",
                    )
                    if gs_sel["usar_larguras_individuais"]:
                        cw1, cw2, cw3, cw4 = st.columns(4)
                        gs_sel["largura_norte"] = cw1.number_input("Larg. Norte (m)", 0.02, 3.0, float(gs_sel["largura_norte"]), 0.01, format="%.3f", key=f"gs_wn_{gid}_{vg}")
                        gs_sel["largura_sul"] = cw2.number_input("Larg. Sul (m)", 0.02, 3.0, float(gs_sel["largura_sul"]), 0.01, format="%.3f", key=f"gs_ws_{gid}_{vg}")
                        gs_sel["largura_leste"] = cw3.number_input("Larg. Leste (m)", 0.02, 3.0, float(gs_sel["largura_leste"]), 0.01, format="%.3f", key=f"gs_wl_{gid}_{vg}")
                        gs_sel["largura_oeste"] = cw4.number_input("Larg. Oeste (m)", 0.02, 3.0, float(gs_sel["largura_oeste"]), 0.01, format="%.3f", key=f"gs_wo_{gid}_{vg}")

                elif modo_cur == mgl.OPCOES_MODO_GEOMETRIA_GESSO[1]:
                    st.markdown("**1️⃣ Coordenadas Exatas nos Eixos X e Y do Projeto (inicia em qualquer posição sem precisar colar na parede):**")
                    cx1, cx2, cx3, cx4 = st.columns(4)
                    gs_sel["x_inicio"] = cx1.number_input("Eixo X Início (m)", value=float(gs_sel["x_inicio"]), step=0.05, format="%.4f", key=f"gs_xi_{gid}_{vg}")
                    gs_sel["x_fim"] = cx2.number_input("Eixo X Fim (m)", value=float(gs_sel["x_fim"]), step=0.05, format="%.4f", key=f"gs_xf_{gid}_{vg}")
                    gs_sel["y_inicio"] = cx3.number_input("Eixo Y Início (m)", value=float(gs_sel["y_inicio"]), step=0.05, format="%.4f", key=f"gs_yi_{gid}_{vg}")
                    gs_sel["y_fim"] = cx4.number_input("Eixo Y Fim (m)", value=float(gs_sel["y_fim"]), step=0.05, format="%.4f", key=f"gs_yf_{gid}_{vg}")
                    if "Ilha" not in gs_sel["tipo_gesso"]:
                        cl1, cl2, cl3, cl4 = st.columns(4)
                        gs_sel["lado_norte"] = cl1.checkbox("Lado Norte (+Y)", value=bool(gs_sel["lado_norte"]), key=f"gs_xln_{gid}_{vg}")
                        gs_sel["lado_sul"] = cl2.checkbox("Lado Sul (-Y)", value=bool(gs_sel["lado_sul"]), key=f"gs_xls_{gid}_{vg}")
                        gs_sel["lado_leste"] = cl3.checkbox("Lado Leste (+X)", value=bool(gs_sel["lado_leste"]), key=f"gs_xll_{gid}_{vg}")
                        gs_sel["lado_oeste"] = cl4.checkbox("Lado Oeste (-X)", value=bool(gs_sel["lado_oeste"]), key=f"gs_xlo_{gid}_{vg}")

                elif modo_cur == mgl.OPCOES_MODO_GEOMETRIA_GESSO[2]:
                    st.markdown("**1️⃣ Polígono Real do Ambiente (4, 5, 6+ Paredes) — Ative e ajuste Offset/Largura por Parede:**")
                    arestas_amb = mgl._extrair_arestas_poligono_ambiente(pts_amb)
                    gs_sel["offset_poligono_m"] = st.number_input(
                        "Offset padrão das paredes (m):", 0.0, 4.0, float(gs_sel["offset_poligono_m"]), 0.01, format="%.3f", key=f"gs_opm_{gid}_{vg}"
                    )
                    cfg_ex = gs_sel.get("arestas_config") or []
                    linhas_ar = []
                    for idx_a, ar in enumerate(arestas_amb):
                        cf = cfg_ex[idx_a] if (idx_a < len(cfg_ex) and isinstance(cfg_ex[idx_a], dict)) else {}
                        linhas_ar.append({
                            "Parede": ar["nome"],
                            "Comp. (m)": ar["comprimento"],
                            "Ativa": mgl._safe_bool(cf.get("ativo", True), True),
                            "Offset (m)": mgl._safe_float(cf.get("offset_m"), float(gs_sel["offset_poligono_m"]), 0.0, 5.0),
                            "Largura (m)": mgl._safe_float(cf.get("largura_m"), float(gs_sel["largura_sanca"]), 0.02, 3.0),
                        })
                    if linhas_ar:
                        ed_ar = st.data_editor(
                            pd.DataFrame(linhas_ar),
                            use_container_width=True,
                            hide_index=True,
                            key=f"gs_ed_arestas_{gid}_{vg}",
                            column_config={
                                "Parede": st.column_config.TextColumn("Parede", disabled=True),
                                "Comp. (m)": st.column_config.NumberColumn("Comp. (m)", disabled=True, format="%.2f"),
                                "Ativa": st.column_config.CheckboxColumn("Tem Sanca?"),
                                "Offset (m)": st.column_config.NumberColumn("Offset Parede (m)", min_value=0.0, max_value=5.0, step=0.01, format="%.3f"),
                                "Largura (m)": st.column_config.NumberColumn("Largura Sanca (m)", min_value=0.02, max_value=3.0, step=0.01, format="%.3f"),
                            },
                        )
                        gs_sel["arestas_config"] = [
                            {
                                "nome": str(row["Parede"]),
                                "ativo": mgl._safe_bool(row["Ativa"], True),
                                "offset_m": mgl._safe_float(row["Offset (m)"], 0.0, 0.0, 5.0),
                                "largura_m": mgl._safe_float(row["Largura (m)"], float(gs_sel["largura_sanca"]), 0.02, 3.0),
                            }
                            for _, row in ed_ar.iterrows()
                        ]

                else:
                    st.markdown("**1️⃣ Traçado Livre por Vértices Exatos `(X, Y)` (L, U, Diagonal, Polígono 4+ lados):**")
                    pts_liv = gs_sel.get("pontos_poligono") or [
                        [round(ax0 + 0.15, 4), round(ay1 - 0.15, 4)],
                        [round(ax1 - 0.15, 4), round(ay1 - 0.15, 4)],
                        [round(ax1 - 0.15, 4), round(ay0 + 0.15, 4)],
                    ]
                    df_pv = pd.DataFrame([
                        {"Ponta": f"P{i+1}", "X (m)": float(p[0]), "Y (m)": float(p[1])}
                        for i, p in enumerate(pts_liv)
                    ])
                    ed_pv = st.data_editor(
                        df_pv,
                        num_rows="dynamic",
                        use_container_width=True,
                        hide_index=True,
                        key=f"gs_ed_verts_{gid}_{vg}",
                        column_config={
                            "Ponta": st.column_config.TextColumn("Vértice", disabled=True),
                            "X (m)": st.column_config.NumberColumn("Eixo X (m)", step=0.01, format="%.4f"),
                            "Y (m)": st.column_config.NumberColumn("Eixo Y (m)", step=0.01, format="%.4f"),
                        },
                    )
                    novos_v = []
                    for _, rv in ed_pv.iterrows():
                        if pd.notna(rv.get("X (m)")) and pd.notna(rv.get("Y (m)")):
                            novos_v.append([round(mgl._safe_float(rv["X (m)"], ax0), 4), round(mgl._safe_float(rv["Y (m)"], ay0), 4)])
                    if len(novos_v) >= 2:
                        gs_sel["pontos_poligono"] = novos_v
                    gs_sel["fechado_poligono"] = st.checkbox("Fechar polígono (liga última ponta à P1)", value=bool(gs_sel["fechado_poligono"]), key=f"gs_fpol_{gid}_{vg}")

                st.markdown("**2️⃣ Alturas & Larguras Construtivas (Ajuste no Corte / Detalhamento do Gesso):**")
                h1, h2, h3, h4, h5 = st.columns(5)
                gs_sel["altura_laje"] = h1.number_input("Fundo Laje Z (m)", 1.80, 30.0, float(gs_sel["altura_laje"]), 0.05, format="%.3f", key=f"gs_hlj_{gid}_{vg}")
                gs_sel["altura_forro_principal"] = h2.number_input("Forro Principal Z (m)", 1.50, float(gs_sel["altura_laje"]) - 0.02, min(float(gs_sel["altura_forro_principal"]), float(gs_sel["altura_laje"]) - 0.02), 0.01, format="%.3f", key=f"gs_hfp_{gid}_{vg}")
                gs_sel["altura_z"] = h3.number_input("Fundo Sanca / Rebaixo Z (m)", 1.20, float(gs_sel["altura_laje"]) - 0.02, min(float(gs_sel["altura_z"]), float(gs_sel["altura_laje"]) - 0.02), 0.01, format="%.3f", key=f"gs_hz_{gid}_{vg}")
                esp_cm = h4.number_input("Espessura Chapa (cm)", 0.8, 8.0, round(float(gs_sel["espessura_placa"]) * 100.0, 2), 0.1, format="%.1f", key=f"gs_esp_{gid}_{vg}")
                gs_sel["espessura_placa"] = round(esp_cm / 100.0, 4)
                ab_cm = h5.number_input("Abertura Luz Vertical (cm)", 1.0, 60.0, round(float(gs_sel["altura_abertura_luz"]) * 100.0, 1), 0.5, format="%.1f", key=f"gs_hab_{gid}_{vg}")
                gs_sel["altura_abertura_luz"] = round(ab_cm / 100.0, 3)

                w1, w2, w3, w4, w5 = st.columns(5)
                tst_cm = w1.number_input("Altura Testeira / Aba (cm)", 1.0, 50.0, round(float(gs_sel["altura_testeira"]) * 100.0, 1), 0.5, format="%.1f", key=f"gs_hts_{gid}_{vg}")
                gs_sel["altura_testeira"] = round(tst_cm / 100.0, 3)
                ls_cm = w2.number_input("Largura Sanca / Rebaixo (cm)", 1.5, 300.0, round(float(gs_sel["largura_sanca"]) * 100.0, 1), 1.0, format="%.1f", key=f"gs_lgs_{gid}_{vg}")
                gs_sel["largura_sanca"] = round(ls_cm / 100.0, 4)
                lr_cm = w3.number_input("Largura Rasgo / Recuo (cm)", 1.5, 150.0, round(float(gs_sel["largura_rasgo_luz"]) * 100.0, 1), 0.5, format="%.1f", key=f"gs_lgr_{gid}_{vg}")
                gs_sel["largura_rasgo_luz"] = round(lr_cm / 100.0, 4)
                ab_led_cm = w4.number_input("Aba / Berço LED (cm)", 1.5, 50.0, round(float(gs_sel["largura_aba_led"]) * 100.0, 1), 0.5, format="%.1f", key=f"gs_lled_{gid}_{vg}")
                gs_sel["largura_aba_led"] = round(ab_led_cm / 100.0, 4)
                w5.metric("Rebaixo ΔZ", f"{max(0.0, gs_sel['altura_forro_principal'] - gs_sel['altura_z'])*100:.1f} cm")

                l1, l2, l3, l4, l5 = st.columns([0.85, 0.85, 1.25, 0.85, 0.85])
                gs_sel["tem_led_indireto"] = l1.checkbox("💡 Fita LED Interna", value=bool(gs_sel["tem_led_indireto"]), key=f"gs_tled_{gid}_{vg}")
                gs_sel["potencia_led_w_m"] = l2.number_input("Pot. LED (W/m)", 1.0, 60.0, float(gs_sel["potencia_led_w_m"]), 1.0, format="%.1f", key=f"gs_pled_{gid}_{vg}")
                gs_sel["temp_cor_led"] = l3.selectbox(
                    "Temp. Cor LED:",
                    options=mgl.OPCOES_TEMP_COR_GESSO,
                    index=mgl.OPCOES_TEMP_COR_GESSO.index(gs_sel["temp_cor_led"]) if gs_sel["temp_cor_led"] in mgl.OPCOES_TEMP_COR_GESSO else 1,
                    key=f"gs_cled_{gid}_{vg}",
                )
                q_opts = list(dict.fromkeys(quadros_disp + [gs_sel["quadro_id"]]))
                gs_sel["quadro_id"] = l4.selectbox("Quadro:", q_opts, index=q_opts.index(gs_sel["quadro_id"]), key=f"gs_qdr_{gid}_{vg}")
                gs_sel["circuito"] = l5.text_input("Circuito:", value=str(gs_sel["circuito"]), key=f"gs_cir_{gid}_{vg}").strip().upper() or "IL01"

                mgl.normalizar_gesso_complexo(gs_sel, dados=dados, cfg_global=cfg)

                b_sync1, b_sync2, b_sync3 = st.columns([1.15, 0.95, 1.05])
                if amb_obj and b_sync1.button(f"🔄 Aplicar Forro +{gs_sel['altura_forro_principal']:.2f}m em '{amb_sel}'", use_container_width=True, key=f"gs_sync_amb_{gid}"):
                    amb_obj["tem_gesso"] = True
                    amb_obj["altura_gesso"] = round(max(1.50, gs_sel["altura_forro_principal"] - z_piso_a), 3)
                    amb_obj["espessura_gesso"] = float(gs_sel["espessura_placa"])
                    st.session_state["versao_editor_amb"] = int(st.session_state.get("versao_editor_amb", 0)) + 1
                    if callable(limpar_cache_fn):
                        limpar_cache_fn()
                    st.toast(f"Altura do forro de '{amb_sel}' sincronizada para +{gs_sel['altura_forro_principal']:.2f}m!", icon="✅")
                    st.rerun()
                dxf_det = mgl.exportar_detalhamento_gesso_dxf(dados, cfg, amb_sel, gs_sel)
                b_sync2.download_button(
                    f"⬇️ Detalhe CAD ({gid}.dxf)",
                    data=dxf_det,
                    file_name=f"DETALHE_GESSO_{gid}_{amb_sel.replace(' ', '_')}.dxf",
                    mime="application/dxf",
                    use_container_width=True,
                    key=f"dl_dxf_gs_{gid}",
                )
                if mrcp_pdf is not None and hasattr(mrcp_pdf, "gerar_pdf_a3_detalhamento_gesso"):
                    pdf_gs_amb = mrcp_pdf.gerar_pdf_a3_detalhamento_gesso(dados, cfg, ambiente_filtro=amb_sel)
                    b_sync3.download_button(
                        f"📄 Prancha A3 — {amb_sel} (.PDF)",
                        data=pdf_gs_amb,
                        file_name=f"PRANCHA_A3_GESSO_{amb_sel.replace(' ', '_')}.pdf",
                        mime="application/pdf",
                        type="primary",
                        use_container_width=True,
                        key=f"dl_pdf_a3_gs_{gid}",
                    )

        col_pl, col_ct = st.columns([1.05, 1.15])
        with col_pl:
            fig_pl = mgl.criar_figura_planta_gesso_ambiente(
                dados, cfg, amb_sel,
                gs_destaque_id=gs_sel["id"] if gs_sel else "",
                eixo_corte=eixo_corte,
                pos_corte=pos_corte,
                fundo_escuro=fundo_esc_g,
            )
            st.plotly_chart(fig_pl, use_container_width=True)
        with col_ct:
            fig_ct = mgl.criar_figura_corte_detalhamento_gesso(
                dados, cfg, amb_sel,
                gs_alvo=gs_sel,
                eixo_corte=eixo_corte,
                pos_corte=pos_corte,
                modo_zoom=modo_zoom,
                fundo_escuro=fundo_esc_g,
            )
            st.plotly_chart(fig_ct, use_container_width=True)

        if dados["gesso_complexo"]:
            with st.expander(f"📋 Todas as Peças de Gesso Complexo do Projeto ({len(dados['gesso_complexo'])})", expanded=False):
                df_all_gs = pd.DataFrame([
                    {
                        "Ativo": bool(g.get("ativo", True)),
                        "ID": g["id"],
                        "Ambiente": g.get("ambiente", ""),
                        "Tipo": g.get("tipo_gesso", ""),
                        "Modo": g.get("modo_geometria", "").split("(")[0].strip(),
                        "Forro Z (m)": float(g.get("altura_forro_principal", 2.65)),
                        "Sanca Z (m)": float(g.get("altura_z", 2.55)),
                        "Larg. (cm)": round(float(g.get("largura_sanca", 0.25)) * 100.0, 1),
                        "LED": "Sim" if g.get("tem_led_indireto") else "Não",
                        "LED (m)": float(g.get("comprimento_m", 0.0)),
                    }
                    for g in dados["gesso_complexo"]
                ])
                st.dataframe(df_all_gs, use_container_width=True, hide_index=True)

    with t_ilum:
        st.caption(
            "Edite rapidamente os pontos de iluminação (Spots, Plafons, Pendentes, Perfis LED). "
            "Para ligações de interruptores, edição em lote na planta e desenho de perfis LED em L/U, use a aba **🌟 Planta Refletida de Teto (RCP)**."
        )
        cat_l = mrcp.injetar_modelos_em_catalogo_infra() if mrcp is not None else {
            "Spot Embutido DICROICA 7W": {"potencia_w": 7.0, "fluxo_lm": 560.0, "temp_cor": "3000K (Branco Quente)", "tensao": "Bivolt", "linear": False},
            "Plafon LED Sobrepor 24W": {"potencia_w": 24.0, "fluxo_lm": 2100.0, "temp_cor": "4000K (Branco Neutro)", "tensao": "Bivolt", "linear": False},
            "Perfil LED Embutido 24V 18W/m": {"potencia_w": 18.0, "fluxo_lm": 1600.0, "temp_cor": "3000K (Branco Quente)", "tensao": "24V", "linear": True},
        }
        modelos_disp = list(cat_l.keys())

        ci1, ci2, ci3 = st.columns([1.1, 1.5, 0.9])
        amb_il_add = ci1.selectbox("Ambiente:", options=ambs_lista if ambs_lista else ["Geral"], key="gesso_il_amb_add")
        mod_il_add = ci2.selectbox("Modelo da Luminária:", options=modelos_disp, key="gesso_il_mod_add")
        if ci3.button("➕ Inserir Luminária no Centro", use_container_width=True, key="btn_gesso_add_il"):
            a_o = mgl._obter_ambiente_por_nome(dados, amb_il_add)
            sp_i = cat_l.get(mod_il_add, {})
            novo_il = mgl.normalizar_ponto_iluminacao({
                "id": _proximo_id_ilum(dados),
                "ativo": True,
                "modelo": mod_il_add,
                "ambiente": amb_il_add,
                "quadro_id": quadros_disp[0],
                "circuito": "IL01",
                "cx": mgl._safe_float(a_o.get("cx") if a_o else 2.0, 2.0),
                "cy": mgl._safe_float(a_o.get("cy") if a_o else 2.0, 2.0),
                "altura_z": mgl._safe_float(a_o.get("nivel_piso", 0.0) + a_o.get("altura_gesso", 2.70) if a_o else 2.70, 2.70),
                "potencia_w": mgl._safe_float(sp_i.get("potencia_w"), 10.0),
                "fluxo_lm": mgl._safe_float(sp_i.get("fluxo_lm"), 800.0),
                "temp_cor": str(sp_i.get("temp_cor", "3000K (Branco Quente)")),
                "tensao": str(sp_i.get("tensao", "Bivolt")),
                "linear": mgl._safe_bool(sp_i.get("linear", False), False),
            })
            dados["iluminacao"].append(novo_il)
            st.session_state["versao_editor_ilum"] = int(st.session_state.get("versao_editor_ilum", 0)) + 1
            if callable(limpar_cache_fn):
                limpar_cache_fn()
            st.toast(f"💡 {novo_il['id']} adicionada em {amb_il_add}!", icon="💡")
            st.rerun()

        if dados["iluminacao"]:
            ver_il = int(st.session_state.get("versao_editor_ilum", 0))
            op_mods_tab = list(dict.fromkeys(modelos_disp + [str(il.get("modelo") or "") for il in dados["iluminacao"] if il.get("modelo")]))
            df_il = pd.DataFrame([
                {
                    "ativo": bool(il.get("ativo", True)),
                    "id": il["id"],
                    "ambiente": str(il.get("ambiente") or ""),
                    "modelo": str(il.get("modelo") or modelos_disp[0]),
                    "quadro_id": str(il.get("quadro_id") or quadros_disp[0]),
                    "circuito": str(il.get("circuito") or "IL01"),
                    "potencia_w": float(il.get("potencia_w", 7.0)),
                    "altura_z": float(il.get("altura_z", 2.70)),
                    "temp_cor": str(il.get("temp_cor") or "3000K (Branco Quente)"),
                }
                for il in dados["iluminacao"]
            ])
            ed_il = st.data_editor(
                df_il,
                use_container_width=True,
                hide_index=True,
                key=f"ed_gesso_ilum_safe_v{ver_il}",
                column_config={
                    "ativo": st.column_config.CheckboxColumn("Ativo"),
                    "id": st.column_config.TextColumn("ID", disabled=True),
                    "ambiente": st.column_config.TextColumn("Ambiente"),
                    "modelo": st.column_config.SelectboxColumn("Modelo", options=op_mods_tab),
                    "quadro_id": st.column_config.SelectboxColumn("Quadro", options=list(dict.fromkeys(quadros_disp + [str(x.get("quadro_id") or "") for x in dados["iluminacao"] if x.get("quadro_id")]))),
                    "circuito": st.column_config.TextColumn("Circuito"),
                    "potencia_w": st.column_config.NumberColumn("Pot. (W)", min_value=0.0, max_value=5000.0, step=0.5, format="%.1f"),
                    "altura_z": st.column_config.NumberColumn("Alt. Z (m)", min_value=0.2, max_value=30.0, step=0.05, format="%.2f"),
                    "temp_cor": st.column_config.SelectboxColumn("Temp. Cor", options=mgl.OPCOES_TEMP_COR_GESSO),
                },
            )
            for idx_r, row in ed_il.iterrows():
                il_t = dados["iluminacao"][idx_r]
                il_t["ativo"] = mgl._safe_bool(row["ativo"], True)
                il_t["ambiente"] = str(row["ambiente"] or "").strip() if pd.notna(row["ambiente"]) else ""
                il_t["modelo"] = str(row["modelo"] or il_t["modelo"]).strip() if pd.notna(row["modelo"]) else il_t["modelo"]
                il_t["quadro_id"] = str(row["quadro_id"] or "QDG").strip() if pd.notna(row["quadro_id"]) else "QDG"
                il_t["circuito"] = (str(row["circuito"] or "IL01").strip().upper() or "IL01") if pd.notna(row["circuito"]) else "IL01"
                il_t["potencia_w"] = mgl._safe_float(row["potencia_w"], float(il_t.get("potencia_w", 7.0)), 0.0, 5000.0)
                il_t["altura_z"] = mgl._safe_float(row["altura_z"], float(il_t.get("altura_z", 2.70)), 0.2, 30.0)
                il_t["temp_cor"] = str(row["temp_cor"] or il_t.get("temp_cor", "3000K (Branco Quente)")).strip() if pd.notna(row["temp_cor"]) else "3000K (Branco Quente)"
                mgl.normalizar_ponto_iluminacao(il_t, idx=idx_r + 1)
        else:
            st.info("Nenhum ponto de iluminação cadastrado ainda.")

    with t_quant:
        linhas_q = mgl.calcular_quantitativo_gesso_led(dados, cfg)
        if linhas_q:
            df_q = pd.DataFrame(linhas_q)
            tot_area = df_q["Área Gesso (m²)"].sum()
            tot_led_m = df_q["Fita LED (m)"].sum()
            tot_pot_w = df_q["Pot. LED (W)"].sum()
            q1, q2, q3, q4 = st.columns(4)
            q1.metric("Peças Ativas", len(df_q))
            q2.metric("Área Sancas / Rebaixos", f"{tot_area:.2f} m²")
            q3.metric("Total Fita LED Indireta", f"{tot_led_m:.2f} m")
            q4.metric("Potência Total LED", f"{tot_pot_w:.0f} W")
            st.dataframe(df_q, use_container_width=True, hide_index=True)
            st.download_button(
                "⬇️ Exportar Quantitativo de Gesso & LED (.CSV)",
                data=df_q.to_csv(index=False, sep=";").encode("utf-8-sig"),
                file_name="QUANTITATIVO_GESSO_COMPLEXO_LED.csv",
                mime="text/csv",
            )
        else:
            st.info("Adicione ao menos uma peça de gesso complexo na primeira aba para gerar o quantitativo automático.")
