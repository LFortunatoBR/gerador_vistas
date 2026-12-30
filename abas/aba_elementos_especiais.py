"""
Aba de Escadas Paramétricas (Blondel / NBR 9077 / NR-18), Rampas Acessíveis (NBR 9050),
Recorte Automático na Laje Superior, Detalhamento Executivo (Topo/Corte/Elevação),
Piscinas & Platôs de Terreno.
"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from motores import motor_elementos_especiais as mesp

try:
    from motores import motor_caderno_rcp_pdf as mrcp_pdf
except Exception:
    mrcp_pdf = None


def _figura_planta_especiais(dados: dict, cfg: dict) -> go.Figure:
    fig = go.Figure()
    wx, wy = [], []
    for w in dados.get("paredes", []):
        wx.extend([w["x1"], w["x2"], None])
        wy.extend([w["y1"], w["y2"], None])
    if wx:
        fig.add_trace(go.Scatter(x=wx, y=wy, mode="lines", line=dict(color="#cbd5e1", width=1.8), name="Paredes"))

    # Platôs de terreno
    tx, ty = [], []
    for t_raw in dados.get("terreno_platos", []):
        if not t_raw.get("ativo", True):
            continue
        t = mesp.normalizar_plato_terreno(dict(t_raw))
        hw, hl = t["largura_m"] / 2.0, t["comprimento_m"] / 2.0
        pts = [mesp._tf_pt(t["cx"], t["cy"], t["rotacao_graus"], px, py) for px, py in ((-hw,-hl),(hw,-hl),(hw,hl),(-hw,hl),(-hw,-hl))]
        tx.extend([p[0] for p in pts] + [None])
        ty.extend([p[1] for p in pts] + [None])
    if tx:
        fig.add_trace(go.Scatter(x=tx, y=ty, mode="lines", fill="toself", fillcolor="rgba(101, 163, 13, 0.14)", line=dict(color="#84cc16", width=1.5, dash="dot"), name="Platôs Terreno"))

    # Piscinas
    px_l, py_l = [], []
    for p_raw in dados.get("piscinas", []):
        if not p_raw.get("ativo", True):
            continue
        p = mesp.normalizar_piscina(dict(p_raw))
        hL, hW = p["comprimento_m"] / 2.0, p["largura_m"] / 2.0
        pts = [mesp._tf_pt(p["cx"], p["cy"], p["rotacao_graus"], px, py) for px, py in ((-hL,-hW),(hL,-hW),(hL,hW),(-hL,hW),(-hL,-hW))]
        px_l.extend([pt[0] for pt in pts] + [None])
        py_l.extend([pt[1] for pt in pts] + [None])
    if px_l:
        fig.add_trace(go.Scatter(x=px_l, y=py_l, mode="lines", fill="toself", fillcolor="rgba(56, 189, 248, 0.35)", line=dict(color="#0284c7", width=2.2), name="Piscinas"))

    # Escadas (degraus + patamares + linha SOBE)
    ex, ey = [], []
    for e_raw in dados.get("escadas", []):
        if not e_raw.get("ativo", True):
            continue
        e = mesp.normalizar_escada(dict(e_raw))
        g = mesp._geometria_completa_escada_local(e)
        for d in g["degraus"]:
            if d["tipo"] == "box":
                x0, y0, x1, y1, _, _ = d["box"]
                pts = [mesp._tf_pt(e["cx"], e["cy"], e["rotacao_graus"], px, py) for px, py in ((x0,y0),(x1,y0),(x1,y1),(x0,y1),(x0,y0))]
            else:
                pts = [mesp._tf_pt(e["cx"], e["cy"], e["rotacao_graus"], pt[0], pt[1]) for pt in list(d["pts4"]) + [d["pts4"][0]]]
            ex.extend([pt[0] for pt in pts] + [None])
            ey.extend([pt[1] for pt in pts] + [None])
        for x0, y0, x1, y1, _, _ in g["patamares"]:
            pts = [mesp._tf_pt(e["cx"], e["cy"], e["rotacao_graus"], px, py) for px, py in ((x0,y0),(x1,y0),(x1,y1),(x0,y1),(x0,y0))]
            ex.extend([pt[0] for pt in pts] + [None])
            ey.extend([pt[1] for pt in pts] + [None])
    if ex:
        fig.add_trace(go.Scatter(x=ex, y=ey, mode="lines", line=dict(color="#f59e0b", width=1.8), name="Escadas"))

    # Rampas (Reta / L / U)
    rx, ry = [], []
    for r_raw in dados.get("rampas", []):
        if not r_raw.get("ativo", True):
            continue
        r = mesp.normalizar_rampa(dict(r_raw))
        gr = mesp._geometria_completa_rampa_local(r)
        for x0, y0, x1, y1, *_ in gr["lances"]:
            pts = [mesp._tf_pt(r["cx"], r["cy"], r["rotacao_graus"], px, py) for px, py in ((x0,y0),(x1,y0),(x1,y1),(x0,y1),(x0,y0))]
            rx.extend([pt[0] for pt in pts] + [None])
            ry.extend([pt[1] for pt in pts] + [None])
        for x0, y0, x1, y1, _, _ in gr["patamares"]:
            pts = [mesp._tf_pt(r["cx"], r["cy"], r["rotacao_graus"], px, py) for px, py in ((x0,y0),(x1,y0),(x1,y1),(x0,y1),(x0,y0))]
            rx.extend([pt[0] for pt in pts] + [None])
            ry.extend([pt[1] for pt in pts] + [None])
    if rx:
        fig.add_trace(go.Scatter(x=rx, y=ry, mode="lines", fill="toself", fillcolor="rgba(168, 85, 247, 0.25)", line=dict(color="#a855f7", width=2.0), name="Rampas (NBR 9050)"))

    # Recortes automáticos na Laje Superior
    recs = mesp.obter_poligonos_recorte_laje_superior(dados, cfg)
    rcx, rcy = [], []
    for rc in recs:
        coords = rc.get("coords") or []
        if len(coords) >= 4:
            rcx.extend([pt[0] for pt in coords] + [None])
            rcy.extend([pt[1] for pt in coords] + [None])
    if rcx:
        fig.add_trace(go.Scatter(x=rcx, y=rcy, mode="lines", line=dict(color="#f43f5e", width=2.2, dash="dash"), name="Recorte Laje Sup."))

    fig.update_layout(
        plot_bgcolor="#0b1220", paper_bgcolor="#0f172a", font=dict(color="#f8fafc"),
        xaxis=dict(scaleanchor="y", scaleratio=1, gridcolor="#1e293b", title="X (m)"),
        yaxis=dict(gridcolor="#1e293b", title="Y (m)"),
        margin=dict(l=12, r=12, t=24, b=12), height=440,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, x=0),
    )
    return fig


def renderizar_aba_elementos_especiais(dados: dict, cfg: dict, limpar_cache_fn=None) -> None:
    dados.setdefault("escadas", [])
    dados.setdefault("rampas", [])
    dados.setdefault("piscinas", [])
    dados.setdefault("terreno_platos", [])

    for i_e, ex in enumerate(dados["escadas"], start=1):
        mesp.normalizar_escada(ex, idx=i_e)
    for i_r, rx in enumerate(dados["rampas"], start=1):
        mesp.normalizar_rampa(rx, idx=i_r)

    st.subheader("🪜♿ Escadas Paramétricas, Rampas Acessíveis (NBR 9050), Recorte de Laje & Piscinas")
    st.caption(
        "Modele **Escadas (Reta, Patamar, L, Leque, U, Espiral/Caracol e Marinheiro NR-18)** e **Rampas (Reta, L e U)** "
        "com **recorte automático ajustável na laje superior**, sistemas de sustentação brasileiros (Concreto, Aço e Madeira), "
        "corrimãos por lado, **mensuração automática IFC4** e **Pranchas Executivas A3 (Topo + Corte + Elevação)**."
    )

    col_f, col_m = st.columns([1.22, 1.08])
    with col_m:
        st.plotly_chart(_figura_planta_especiais(dados, cfg), use_container_width=True)

    with col_f:
        sub_e, sub_r, sub_p, sub_t = st.tabs([
            f"🪜 Escadas ({len(dados['escadas'])})",
            f"♿ Rampas ({len(dados['rampas'])})",
            f"🏊 Piscinas ({len(dados['piscinas'])})",
            f"⛰️ Platôs ({len(dados['terreno_platos'])})",
        ])

        # ---------------- NOVA ESCADA ----------------
        with sub_e:
            desn_pad = round(float(cfg.get("nivel_laje_sup", 2.90)) + float(cfg.get("espessura_laje_sup", 0.12)) - float(cfg.get("nivel_piso_base", 0.0)), 3)
            c1, c2 = st.columns(2)
            t_esc = c1.selectbox("Formato da Escada", mesp.OPCOES_TIPO_ESCADA, key="esp_esc_tipo")
            mat_e = c2.selectbox("Material Principal", mesp.OPCOES_MATERIAL_ESCADA, key="esp_esc_mat")
            op_sust = mesp.SUSTENTACAO_POR_MATERIAL.get(mat_e, mesp.OPCOES_SUSTENTACAO_ESCADA)
            c3, c4 = st.columns(2)
            sust_e = c3.selectbox("Sistema de Sustentação (Mercado BR)", op_sust, key="esp_esc_sust")
            lado_ce = c4.selectbox("Corrimão / Guarda-Corpo", mesp.OPCOES_LADO_CORRIMAO, key="esp_esc_lcor")

            c5, c6, c7, c8 = st.columns(4)
            desn_e = c5.number_input("Desnível (m)", 0.30, 10.0, float(desn_pad), 0.02, key="esp_esc_desn")
            larg_e = c6.number_input("Largura (m)", 0.40, 4.0, 0.50 if "Marinheiro" in t_esc else 1.10, 0.05, key="esp_esc_larg")
            com_esp_e = c7.checkbox("Com Espelho (Fechada)", value=("Marinheiro" not in t_esc and "Metálica" not in mat_e), key="esp_esc_esp")
            rec_laje_e = c8.checkbox("Recortar Laje Sup.", value=True, key="esp_esc_recl")

            c9, c10, c11, c12 = st.columns(4)
            cx_e = c9.number_input("Origem X (m)", value=2.0, step=0.25, key="esp_esc_x")
            cy_e = c10.number_input("Origem Y (m)", value=2.0, step=0.25, key="esp_esc_y")
            zb_e = c11.number_input("Base Z (m)", value=float(cfg.get("nivel_piso_base", 0.0)), step=0.05, key="esp_esc_z")
            rot_e = c12.number_input("Rotação (°)", 0.0, 360.0, 0.0, 90.0, key="esp_esc_rot")

            prev_m = mesp.calcular_metricas_escada({"desnivel_m": desn_e, "largura_m": larg_e, "tipo": t_esc, "auto_blondel": True})
            st.info(
                f"**{t_esc}:** `{prev_m['num_degraus']} degraus` • `e={prev_m['espelho_m']*100:.2f}cm` • "
                f"`p={prev_m['piso_m']*100:.1f}cm` • `2e+p={prev_m['blondel_m']:.3f}m` • {prev_m['status']}"
            )
            if st.button("➕ Adicionar Escada ao Projeto", type="primary", use_container_width=True, key="btn_add_escada"):
                idx_n = len(dados["escadas"]) + 1
                nova_e = mesp.normalizar_escada({
                    "id": f"ESC{idx_n:02d}", "nome": f"Escada {idx_n:02d} ({t_esc.split('(')[0].strip()})",
                    "tipo": t_esc, "material": mat_e, "sistema_sustentacao": sust_e,
                    "lado_corrimao": lado_ce, "com_espelho": com_esp_e, "recortar_laje_sup": rec_laje_e,
                    "desnivel_m": desn_e, "largura_m": larg_e, "cx": cx_e, "cy": cy_e, "z_base": zb_e, "rotacao_graus": rot_e,
                }, idx=idx_n)
                dados["escadas"].append(nova_e)
                st.session_state["esp_esc_sel_id"] = nova_e["id"]
                if limpar_cache_fn:
                    limpar_cache_fn()
                st.toast(f"{nova_e['id']} criada com recorte automático na laje superior!", icon="🪜")
                st.rerun()

        # ---------------- NOVA RAMPA ----------------
        with sub_r:
            cr1, cr2, cr3 = st.columns(3)
            t_rmp = cr1.selectbox("Formato Rampa", mesp.OPCOES_TIPO_RAMPA, key="esp_rmp_tipo")
            mat_r = cr2.selectbox("Material Rampa", mesp.OPCOES_MATERIAL_RAMPA, key="esp_rmp_mat")
            sust_r = cr3.selectbox("Sustentação", mesp.OPCOES_SUSTENTACAO_RAMPA, key="esp_rmp_sust")
            cr4, cr5, cr6, cr7 = st.columns(4)
            desn_r = cr4.number_input("Desnível (m)", 0.05, 6.0, 0.50, 0.05, key="esp_rmp_desn")
            inc_r = cr5.number_input("Inclinação (%)", 1.0, 20.0, 8.33, 0.33, key="esp_rmp_inc")
            larg_r = cr6.number_input("Largura (m)", 0.80, 5.0, 1.20, 0.05, key="esp_rmp_larg")
            lado_cr = cr7.selectbox("Corrimão", mesp.OPCOES_LADO_CORRIMAO, key="esp_rmp_lcor")
            cr8, cr9, cr10, cr11 = st.columns(4)
            cx_r = cr8.number_input("X (m)", value=1.0, step=0.25, key="esp_rmp_x")
            cy_r = cr9.number_input("Y (m)", value=-2.0, step=0.25, key="esp_rmp_y")
            zb_r = cr10.number_input("Base Z (m)", value=-0.50, step=0.05, key="esp_rmp_z")
            rot_r = cr11.number_input("Rot (°)", 0.0, 360.0, 0.0, 90.0, key="esp_rmp_rot")

            mr_prev = mesp.calcular_metricas_rampa({"tipo": t_rmp, "desnivel_m": desn_r, "inclinacao_pct": inc_r, "largura_m": larg_r})
            st.info(f"**NBR 9050:** Comp. total `{mr_prev['comp_total_m']:.2f} m` (`{mr_prev['n_patamares']}` patamar(es)) • {mr_prev['status']}")
            if st.button("➕ Adicionar Rampa Acessível", type="primary", use_container_width=True, key="btn_add_rampa"):
                idx_r = len(dados["rampas"]) + 1
                nova_r = mesp.normalizar_rampa({
                    "id": f"RMP{idx_r:02d}", "nome": f"Rampa {idx_r:02d} ({t_rmp})", "tipo": t_rmp,
                    "material": mat_r, "sistema_sustentacao": sust_r, "lado_corrimao": lado_cr,
                    "desnivel_m": desn_r, "inclinacao_pct": inc_r, "largura_m": larg_r,
                    "cx": cx_r, "cy": cy_r, "z_base": zb_r, "rotacao_graus": rot_r,
                }, idx=idx_r)
                dados["rampas"].append(nova_r)
                st.session_state["esp_rmp_sel_id"] = nova_r["id"]
                if limpar_cache_fn:
                    limpar_cache_fn()
                st.toast(f"{nova_r['id']} adicionada!", icon="♿")
                st.rerun()

        # ---------------- PISCINAS ----------------
        with sub_p:
            cp1, cp2, cp3 = st.columns(3)
            comp_p = cp1.number_input("Comprimento (m)", 1.5, 25.0, 6.0, 0.5, key="esp_pisc_l")
            larg_p = cp2.number_input("Largura (m)", 1.2, 15.0, 3.0, 0.25, key="esp_pisc_w")
            prof_p = cp3.number_input("Profundidade (m)", 0.4, 2.5, 1.40, 0.10, key="esp_pisc_p")
            cp4, cp5, cp6, cp7 = st.columns(4)
            cx_p = cp4.number_input("Centro X (m)", value=5.0, step=0.5, key="esp_pisc_x")
            cy_p = cp5.number_input("Centro Y (m)", value=-3.0, step=0.5, key="esp_pisc_y")
            zb_p = cp6.number_input("Cota Borda Z (m)", value=-0.15, step=0.05, key="esp_pisc_z")
            rot_p = cp7.number_input("Rot (°)", 0.0, 360.0, 0.0, 90.0, key="esp_pisc_rot")
            tem_pr = st.checkbox("Incluir Prainha / Deck Molhado (1,50 m × prof. 0,30 m)", value=True, key="esp_pisc_pr")
            mp_prev = mesp.calcular_metricas_piscina({"comprimento_m": comp_p, "largura_m": larg_p, "profundidade_m": prof_p, "tem_prainha": tem_pr, "comp_prainha_m": 1.50, "prof_prainha_m": 0.30})
            st.info(f"**Volume:** `{mp_prev['volume_litros']:,} L` (`{mp_prev['volume_m3']} m³`) • Revest.: `{mp_prev['area_revestimento_m2']} m²` • Filtro: `{mp_prev['vazao_filtro_m3h']} m³/h`".replace(",", "."))
            if st.button("➕ Adicionar Piscina ao Projeto", type="primary", use_container_width=True, key="btn_add_piscina"):
                idx_p = len(dados["piscinas"]) + 1
                dados["piscinas"].append(mesp.normalizar_piscina({"id": f"PISC{idx_p:02d}", "nome": f"Piscina {idx_p:02d}", "comprimento_m": comp_p, "largura_m": larg_p, "profundidade_m": prof_p, "cx": cx_p, "cy": cy_p, "z_borda": zb_p, "rotacao_graus": rot_p, "tem_prainha": tem_pr}, idx=idx_p))
                if limpar_cache_fn:
                    limpar_cache_fn()
                st.toast("Piscina adicionada!", icon="🏊")
                st.rerun()

        # ---------------- PLATÔS TERRENO ----------------
        with sub_t:
            st.caption("Para análise completa de corte/aterro, malha topográfica, empolamento e orçamento de bota-fora/compra de terra, use também a nova aba **🚜 Terraplanagem** em **⚡ 3. Engenharia**.")
            ct1, ct2, ct3 = st.columns(3)
            nome_t = ct1.text_input("Nome do Platô", value="Platô Principal", key="esp_ter_nm")
            lt = ct2.number_input("Largura X (m)", 1.0, 100.0, 12.0, 1.0, key="esp_ter_w")
            ct = ct3.number_input("Compr. Y (m)", 1.0, 100.0, 25.0, 1.0, key="esp_ter_l")
            ct4, ct5, ct6, ct7 = st.columns(4)
            zn_t = ct4.number_input("Z Natural (m)", -10.0, 20.0, -0.45, 0.05, key="esp_ter_zn")
            zp_t = ct5.number_input("Z Projeto (m)", -10.0, 20.0, -0.10, 0.05, key="esp_ter_zp")
            cx_t = ct6.number_input("Centro X (m)", value=5.0, step=0.5, key="esp_ter_x")
            cy_t = ct7.number_input("Centro Y (m)", value=4.0, step=0.5, key="esp_ter_y")
            if st.button("➕ Adicionar Platô de Terreno", type="primary", use_container_width=True, key="btn_add_terreno"):
                idx_t = len(dados["terreno_platos"]) + 1
                dados["terreno_platos"].append(mesp.normalizar_plato_terreno({"id": f"TER{idx_t:02d}", "nome": nome_t, "largura_m": lt, "comprimento_m": ct, "z_natural": zn_t, "z_projeto": zp_t, "cx": cx_t, "cy": cy_t}, idx=idx_t))
                if limpar_cache_fn:
                    limpar_cache_fn()
                st.toast("Platô de terreno adicionado!", icon="⛰️")
                st.rerun()

    # ==========================================================================
    # EDITOR DETALHADO DE ESCADAS (TODAS AS OPÇÕES + RECORTE LAJE + 3 VISTAS + IFC4)
    # ==========================================================================
    if dados["escadas"]:
        st.divider()
        st.markdown("### 🪜 Editor Paramétrico Completo & Detalhamento Executivo de Escada")
        ids_e = [x["id"] for x in dados["escadas"]]
        id_pref = st.session_state.get("esp_esc_sel_id")
        idx_sel = ids_e.index(id_pref) if id_pref in ids_e else 0
        cs1, cs2 = st.columns([2.5, 0.7])
        eid_sel = cs1.selectbox("Escada em edição:", ids_e, index=idx_sel, format_func=lambda k: next(f"{x['id']} — {x['nome']} ({x['tipo']})" for x in dados["escadas"] if x["id"] == k), key="sel_esc_edit_cur")
        st.session_state["esp_esc_sel_id"] = eid_sel
        e_sel = next(x for x in dados["escadas"] if x["id"] == eid_sel)
        if cs2.button("🗑️ Excluir Escada", use_container_width=True, key=f"del_esc_{eid_sel}"):
            dados["escadas"] = [x for x in dados["escadas"] if x["id"] != eid_sel]
            if limpar_cache_fn:
                limpar_cache_fn()
            st.rerun()

        with st.container(border=True):
            r1, r2, r3, r4 = st.columns([1.1, 1.3, 1.2, 0.5])
            e_sel["nome"] = r1.text_input("Nome:", value=e_sel["nome"], key=f"ee_nm_{eid_sel}")
            e_sel["tipo"] = r2.selectbox("Formato:", mesp.OPCOES_TIPO_ESCADA, index=mesp.OPCOES_TIPO_ESCADA.index(e_sel["tipo"]), key=f"ee_tp_{eid_sel}")
            e_sel["material"] = r3.selectbox("Material:", mesp.OPCOES_MATERIAL_ESCADA, index=mesp.OPCOES_MATERIAL_ESCADA.index(e_sel["material"]), key=f"ee_mt_{eid_sel}")
            e_sel["ativo"] = r4.checkbox("Ativa", value=e_sel["ativo"], key=f"ee_at_{eid_sel}")

            op_s_cur = mesp.SUSTENTACAO_POR_MATERIAL.get(e_sel["material"], mesp.OPCOES_SUSTENTACAO_ESCADA)
            idx_s_cur = op_s_cur.index(e_sel["sistema_sustentacao"]) if e_sel["sistema_sustentacao"] in op_s_cur else 0
            r5, r6, r7, r8 = st.columns([1.45, 0.85, 0.85, 0.85])
            e_sel["sistema_sustentacao"] = r5.selectbox("Sistema de Sustentação (BR):", op_s_cur, index=idx_s_cur, key=f"ee_su_{eid_sel}")
            e_sel["sentido_curva"] = r6.selectbox("Giro / Curva:", mesp.OPCOES_SENTIDO_CURVA, index=mesp.OPCOES_SENTIDO_CURVA.index(e_sel["sentido_curva"]), key=f"ee_cv_{eid_sel}")
            e_sel["com_espelho"] = r7.checkbox("Com Espelho", value=e_sel["com_espelho"], key=f"ee_ce_{eid_sel}")
            e_sel["auto_blondel"] = r8.checkbox("Auto Blondel", value=e_sel["auto_blondel"], key=f"ee_ab_{eid_sel}")

            d1, d2, d3, d4, d5, d6 = st.columns(6)
            e_sel["desnivel_m"] = d1.number_input("Desnível (m)", 0.30, 12.0, float(e_sel["desnivel_m"]), 0.02, key=f"ee_dn_{eid_sel}")
            e_sel["largura_m"] = d2.number_input("Largura (m)", 0.40, 4.5, float(e_sel["largura_m"]), 0.05, key=f"ee_lg_{eid_sel}")
            e_sel["num_degraus"] = d3.number_input("Degraus (0=Auto)", 0, 80, int(e_sel["num_degraus"]), 1, key=f"ee_nd_{eid_sel}")
            e_sel["piso_m"] = d4.number_input("Piso p (m)", 0.18, 0.45, float(e_sel["piso_m"]), 0.01, disabled=e_sel["auto_blondel"], key=f"ee_ps_{eid_sel}")
            e_sel["espessura_degrau_m"] = d5.number_input("Esp. Degrau (m)", 0.02, 0.22, float(e_sel["espessura_degrau_m"]), 0.005, format="%.3f", key=f"ee_ed_{eid_sel}")
            e_sel["comp_patamar_m"] = d6.number_input("Patamar (m)", 0.60, 4.0, float(e_sel["comp_patamar_m"]), 0.05, key=f"ee_pt_{eid_sel}")

            if e_sel["tipo"] == "Espiral / Caracol":
                sp1, sp2, sp3 = st.columns(3)
                e_sel["raio_externo_m"] = sp1.number_input("Raio Externo (m)", 0.55, 3.0, float(e_sel["raio_externo_m"]), 0.05, key=f"ee_re_{eid_sel}")
                e_sel["raio_eixo_m"] = sp2.number_input("Raio Eixo Central (m)", 0.04, 0.45, float(e_sel["raio_eixo_m"]), 0.01, key=f"ee_ri_{eid_sel}")
                e_sel["angulo_total_graus"] = sp3.number_input("Ângulo Total Giro (°)", 120.0, 720.0, float(e_sel["angulo_total_graus"]), 15.0, key=f"ee_ag_{eid_sel}")
            elif e_sel["tipo"] == "Escada Marinheiro (NR-18 / NR-35)":
                mr1, mr2 = st.columns(2)
                e_sel["afastamento_parede_m"] = mr1.number_input("Afastamento Parede (m)", 0.12, 0.35, float(e_sel["afastamento_parede_m"]), 0.01, key=f"ee_af_{eid_sel}")
                e_sel["tem_gaiola_nr18"] = mr2.checkbox("Gaiola de Proteção NR-18/NR-35 (acima de 2,00 m)", value=e_sel["tem_gaiola_nr18"], key=f"ee_ga_{eid_sel}")

            # Posicionamento + Corrimãos
            p1, p2, p3, p4, p5, p6 = st.columns(6)
            e_sel["cx"] = p1.number_input("X (m)", value=float(e_sel["cx"]), step=0.10, key=f"ee_cx_{eid_sel}")
            e_sel["cy"] = p2.number_input("Y (m)", value=float(e_sel["cy"]), step=0.10, key=f"ee_cy_{eid_sel}")
            e_sel["z_base"] = p3.number_input("Base Z (m)", value=float(e_sel["z_base"]), step=0.05, key=f"ee_zb_{eid_sel}")
            e_sel["rotacao_graus"] = p4.number_input("Rot (°)", 0.0, 360.0, float(e_sel["rotacao_graus"]), 15.0, key=f"ee_rt_{eid_sel}")
            e_sel["lado_corrimao"] = p5.selectbox("Lado Corrimão:", mesp.OPCOES_LADO_CORRIMAO, index=mesp.OPCOES_LADO_CORRIMAO.index(e_sel["lado_corrimao"]), key=f"ee_lc_{eid_sel}")
            e_sel["tipo_guarda_corpo"] = p6.selectbox("Guarda-Corpo:", mesp.OPCOES_TIPO_GUARDA_CORPO, index=mesp.OPCOES_TIPO_GUARDA_CORPO.index(e_sel["tipo_guarda_corpo"]), key=f"ee_gc_{eid_sel}")

            g1, g2, g3 = st.columns(3)
            e_sel["altura_corrimao_m"] = g1.number_input("Alt. Corrimão (m)", 0.70, 1.15, float(e_sel["altura_corrimao_m"]), 0.02, key=f"ee_hc_{eid_sel}")
            e_sel["altura_guarda_corpo_m"] = g2.number_input("Alt. Guarda-Corpo (m)", 0.85, 1.30, float(e_sel["altura_guarda_corpo_m"]), 0.05, key=f"ee_hg_{eid_sel}")
            e_sel["corrimao_duplo_nbr9050"] = g3.checkbox("Corrimão Duplo NBR 9050 (0,70m + 0,92m)", value=e_sel["corrimao_duplo_nbr9050"], key=f"ee_cd_{eid_sel}")

            # Recorte Automático na Laje Superior!
            st.markdown("**✂️ Recorte Automático na Laje Superior (3D, Cortes 2D, DXF & IFC4 `IfcOpeningElement`):**")
            rl1, rl2, rl3 = st.columns([0.9, 1.3, 0.9])
            e_sel["recortar_laje_sup"] = rl1.checkbox("Perfurar Laje Superior Automaticamente", value=e_sel["recortar_laje_sup"], key=f"ee_rl_{eid_sel}")
            e_sel["modo_recorte_laje"] = rl2.selectbox("Modo do Recorte:", mesp.OPCOES_MODO_RECORTE_LAJE, index=mesp.OPCOES_MODO_RECORTE_LAJE.index(e_sel["modo_recorte_laje"]), disabled=not e_sel["recortar_laje_sup"], key=f"ee_mr_{eid_sel}")
            e_sel["altura_livre_min_m"] = rl3.number_input("Altura Livre Mín. (m)", 1.85, 2.80, float(e_sel["altura_livre_min_m"]), 0.05, disabled=not e_sel["recortar_laje_sup"], key=f"ee_hl_{eid_sel}")
            if e_sel["recortar_laje_sup"]:
                if e_sel["modo_recorte_laje"] == mesp.OPCOES_MODO_RECORTE_LAJE[0]:
                    f1, f2, f3, f4 = st.columns(4)
                    e_sel["folga_recorte_esq"] = f1.number_input("Folga Esq. (m)", 0.0, 1.5, float(e_sel["folga_recorte_esq"]), 0.02, key=f"ee_fe_{eid_sel}")
                    e_sel["folga_recorte_dir"] = f2.number_input("Folga Dir. (m)", 0.0, 1.5, float(e_sel["folga_recorte_dir"]), 0.02, key=f"ee_fd_{eid_sel}")
                    e_sel["folga_recorte_ini"] = f3.number_input("Folga Início (m)", 0.0, 1.5, float(e_sel["folga_recorte_ini"]), 0.02, key=f"ee_fi_{eid_sel}")
                    e_sel["folga_recorte_fim"] = f4.number_input("Folga Fim (m)", 0.0, 1.5, float(e_sel["folga_recorte_fim"]), 0.02, key=f"ee_ff_{eid_sel}")
                else:
                    m1, m2, m3, m4 = st.columns(4)
                    e_sel["recorte_manual_x"] = m1.number_input("Recorte X0 (m)", value=float(e_sel["recorte_manual_x"]), step=0.05, key=f"ee_mx_{eid_sel}")
                    e_sel["recorte_manual_y"] = m2.number_input("Recorte Y0 (m)", value=float(e_sel["recorte_manual_y"]), step=0.05, key=f"ee_my_{eid_sel}")
                    e_sel["recorte_manual_lx"] = m3.number_input("Largura Vão (m)", 0.50, 10.0, float(e_sel["recorte_manual_lx"]), 0.05, key=f"ee_mlx_{eid_sel}")
                    e_sel["recorte_manual_ly"] = m4.number_input("Compr. Vão (m)", 0.50, 12.0, float(e_sel["recorte_manual_ly"]), 0.05, key=f"ee_mly_{eid_sel}")

            mesp.normalizar_escada(e_sel)
            q_e = mesp.calcular_quantitativos_escada_ifc(e_sel, cfg)
            rec_e = mesp.calcular_recorte_laje_escada(e_sel, cfg)

            mk1, mk2, mk3, mk4, mk5 = st.columns(5)
            mk1.metric("Vol. Material (IFC4)", f"{q_e['volume_material_m3']:.2f} m³")
            mk2.metric("Aço / Ferragens", f"{q_e['peso_aco_kg']:.0f} kg")
            mk3.metric("Área Pisos+Espelhos", f"{q_e['area_revestimento_total_m2']:.2f} m²")
            mk4.metric("Corrimão Linear", f"{q_e['comp_corrimao_m']:.2f} m")
            mk5.metric("Vão Recortado Laje", f"{rec_e['area_m2']:.2f} m²" if rec_e else "Sem Recorte")

            bd1, bd2 = st.columns(2)
            bd1.download_button(
                f"⬇️ Baixar Detalhamento Topo + Corte + Elevação ({eid_sel}.dxf)",
                data=mesp.exportar_detalhe_escada_rampa_dxf(e_sel, cfg, eh_rampa=False),
                file_name=f"DETALHE_ESCADA_{eid_sel}.dxf",
                mime="application/dxf",
                use_container_width=True,
                key=f"dl_dxf_esc_{eid_sel}",
            )
            if mrcp_pdf is not None and hasattr(mrcp_pdf, "gerar_pdf_a3_escadas_rampas"):
                bd2.download_button(
                    f"📄 Baixar Prancha A3 Executiva ({eid_sel}.pdf)",
                    data=mrcp_pdf.gerar_pdf_a3_escadas_rampas(dados, cfg, filtro_id=eid_sel),
                    file_name=f"PRANCHA_A3_ESCADA_{eid_sel}.pdf",
                    mime="application/pdf",
                    type="primary",
                    use_container_width=True,
                    key=f"dl_pdf_esc_{eid_sel}",
                )

            st.plotly_chart(mesp.criar_figura_detalhe_escada_rampa_plotly(e_sel, cfg, eh_rampa=False), use_container_width=True)

    # ==========================================================================
    # EDITOR DETALHADO DE RAMPAS (NBR 9050 + RECORTE LAJE + 3 VISTAS + IFC4)
    # ==========================================================================
    if dados["rampas"]:
        st.divider()
        st.markdown("### ♿ Editor Paramétrico Completo & Detalhamento Executivo de Rampa (NBR 9050)")
        ids_r = [x["id"] for x in dados["rampas"]]
        rid_pref = st.session_state.get("esp_rmp_sel_id")
        idx_rs = ids_r.index(rid_pref) if rid_pref in ids_r else 0
        rs1, rs2 = st.columns([2.5, 0.7])
        rid_sel = rs1.selectbox("Rampa em edição:", ids_r, index=idx_rs, format_func=lambda k: next(f"{x['id']} — {x['nome']} ({x['tipo']})" for x in dados["rampas"] if x["id"] == k), key="sel_rmp_edit_cur")
        st.session_state["esp_rmp_sel_id"] = rid_sel
        r_sel = next(x for x in dados["rampas"] if x["id"] == rid_sel)
        if rs2.button("🗑️ Excluir Rampa", use_container_width=True, key=f"del_rmp_{rid_sel}"):
            dados["rampas"] = [x for x in dados["rampas"] if x["id"] != rid_sel]
            if limpar_cache_fn:
                limpar_cache_fn()
            st.rerun()

        with st.container(border=True):
            ra1, ra2, ra3, ra4, ra5 = st.columns([1.0, 1.0, 1.0, 1.2, 0.5])
            r_sel["nome"] = ra1.text_input("Nome:", value=r_sel["nome"], key=f"rr_nm_{rid_sel}")
            r_sel["tipo"] = ra2.selectbox("Formato:", mesp.OPCOES_TIPO_RAMPA, index=mesp.OPCOES_TIPO_RAMPA.index(r_sel["tipo"]), key=f"rr_tp_{rid_sel}")
            r_sel["material"] = ra3.selectbox("Material:", mesp.OPCOES_MATERIAL_RAMPA, index=mesp.OPCOES_MATERIAL_RAMPA.index(r_sel["material"]), key=f"rr_mt_{rid_sel}")
            r_sel["sistema_sustentacao"] = ra4.selectbox("Sustentação:", mesp.OPCOES_SUSTENTACAO_RAMPA, index=mesp.OPCOES_SUSTENTACAO_RAMPA.index(r_sel["sistema_sustentacao"]), key=f"rr_su_{rid_sel}")
            r_sel["ativo"] = ra5.checkbox("Ativa", value=r_sel["ativo"], key=f"rr_at_{rid_sel}")

            rb1, rb2, rb3, rb4, rb5, rb6 = st.columns(6)
            r_sel["desnivel_m"] = rb1.number_input("Desnível (m)", 0.05, 8.0, float(r_sel["desnivel_m"]), 0.05, key=f"rr_dn_{rid_sel}")
            r_sel["inclinacao_pct"] = rb2.number_input("Inclinação (%)", 1.0, 25.0, float(r_sel["inclinacao_pct"]), 0.33, key=f"rr_in_{rid_sel}")
            r_sel["largura_m"] = rb3.number_input("Largura (m)", 0.80, 6.0, float(r_sel["largura_m"]), 0.05, key=f"rr_lg_{rid_sel}")
            r_sel["comp_patamar_m"] = rb4.number_input("Patamar (m)", 1.20, 4.0, float(r_sel["comp_patamar_m"]), 0.10, key=f"rr_pt_{rid_sel}")
            r_sel["lado_corrimao"] = rb5.selectbox("Corrimão:", mesp.OPCOES_LADO_CORRIMAO, index=mesp.OPCOES_LADO_CORRIMAO.index(r_sel["lado_corrimao"]), key=f"rr_lc_{rid_sel}")
            r_sel["recortar_laje_sup"] = rb6.checkbox("Recortar Laje Sup.", value=r_sel["recortar_laje_sup"], key=f"rr_rl_{rid_sel}")

            rc1, rc2, rc3, rc4, rc5, rc6 = st.columns(6)
            r_sel["cx"] = rc1.number_input("X (m)", value=float(r_sel["cx"]), step=0.10, key=f"rr_cx_{rid_sel}")
            r_sel["cy"] = rc2.number_input("Y (m)", value=float(r_sel["cy"]), step=0.10, key=f"rr_cy_{rid_sel}")
            r_sel["z_base"] = rc3.number_input("Base Z (m)", value=float(r_sel["z_base"]), step=0.05, key=f"rr_zb_{rid_sel}")
            r_sel["rotacao_graus"] = rc4.number_input("Rot (°)", 0.0, 360.0, float(r_sel["rotacao_graus"]), 15.0, key=f"rr_rt_{rid_sel}")
            r_sel["corrimao_duplo_nbr9050"] = rc5.checkbox("Corrimão Duplo 0,70/0,92m", value=r_sel["corrimao_duplo_nbr9050"], key=f"rr_cd_{rid_sel}")
            r_sel["tem_guia_balizamento"] = rc6.checkbox("Guia Balizamento 5cm", value=r_sel["tem_guia_balizamento"], key=f"rr_gb_{rid_sel}")

            mesp.normalizar_rampa(r_sel)
            qr = mesp.calcular_quantitativos_rampa_ifc(r_sel, cfg)
            rk1, rk2, rk3, rk4 = st.columns(4)
            rk1.metric("Comp. Total", f"{qr['comp_total_m']:.2f} m")
            rk2.metric("Área Piso+Patamar", f"{qr['area_piso_total_m2']:.2f} m²")
            rk3.metric("Vol. Material (IFC4)", f"{qr['volume_material_m3']:.2f} m³")
            rk4.metric("Corrimão Linear", f"{qr['comp_corrimao_m']:.2f} m")

            br1, br2 = st.columns(2)
            br1.download_button(
                f"⬇️ Baixar Detalhamento Rampa ({rid_sel}.dxf)",
                data=mesp.exportar_detalhe_escada_rampa_dxf(r_sel, cfg, eh_rampa=True),
                file_name=f"DETALHE_RAMPA_{rid_sel}.dxf",
                mime="application/dxf",
                use_container_width=True,
                key=f"dl_dxf_rmp_{rid_sel}",
            )
            if mrcp_pdf is not None and hasattr(mrcp_pdf, "gerar_pdf_a3_escadas_rampas"):
                br2.download_button(
                    f"📄 Baixar Prancha A3 Executiva ({rid_sel}.pdf)",
                    data=mrcp_pdf.gerar_pdf_a3_escadas_rampas(dados, cfg, filtro_id=rid_sel),
                    file_name=f"PRANCHA_A3_RAMPA_{rid_sel}.pdf",
                    mime="application/pdf",
                    type="primary",
                    use_container_width=True,
                    key=f"dl_pdf_rmp_{rid_sel}",
                )

            st.plotly_chart(mesp.criar_figura_detalhe_escada_rampa_plotly(r_sel, cfg, eh_rampa=True), use_container_width=True)
