"""
Aba de Escadas Paramétricas (Blondel / NBR 9077), Rampas Acessíveis (NBR 9050),
Piscinas & Platôs de Terreno (Corte / Aterro).
"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from motores import motor_elementos_especiais as mesp


def _figura_planta_especiais(dados: dict) -> go.Figure:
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

    # Escadas (degraus reais em planta!)
    ex, ey = [], []
    for e_raw in dados.get("escadas", []):
        if not e_raw.get("ativo", True):
            continue
        e = mesp.normalizar_escada(dict(e_raw))
        caixas, _ = mesp._degraus_locais_escada(e)
        for x0, y0, x1, y1, _, _ in caixas:
            pts = [mesp._tf_pt(e["cx"], e["cy"], e["rotacao_graus"], px, py) for px, py in ((x0,y0),(x1,y0),(x1,y1),(x0,y1),(x0,y0))]
            ex.extend([pt[0] for pt in pts] + [None])
            ey.extend([pt[1] for pt in pts] + [None])
    if ex:
        fig.add_trace(go.Scatter(x=ex, y=ey, mode="lines", line=dict(color="#f59e0b", width=1.8), name="Escadas"))

    # Rampas
    rx, ry = [], []
    for r_raw in dados.get("rampas", []):
        if not r_raw.get("ativo", True):
            continue
        r = mesp.normalizar_rampa(dict(r_raw))
        mr = mesp.calcular_metricas_rampa(r)
        pts = [mesp._tf_pt(r["cx"], r["cy"], r["rotacao_graus"], px, py) for px, py in ((0,0),(mr["largura_m"],0),(mr["largura_m"],mr["comp_total_m"]),(0,mr["comp_total_m"]),(0,0))]
        rx.extend([pt[0] for pt in pts] + [None])
        ry.extend([pt[1] for pt in pts] + [None])
    if rx:
        fig.add_trace(go.Scatter(x=rx, y=ry, mode="lines", fill="toself", fillcolor="rgba(168, 85, 247, 0.25)", line=dict(color="#a855f7", width=2.0), name="Rampas (NBR 9050)"))

    fig.update_layout(
        plot_bgcolor="#0b1220", paper_bgcolor="#0f172a", font=dict(color="#f8fafc"),
        xaxis=dict(scaleanchor="y", scaleratio=1, gridcolor="#1e293b", title="X (m)"),
        yaxis=dict(gridcolor="#1e293b", title="Y (m)"),
        margin=dict(l=12, r=12, t=24, b=12), height=420,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, x=0),
    )
    return fig


def renderizar_aba_elementos_especiais(dados: dict, cfg: dict, limpar_cache_fn=None) -> None:
    dados.setdefault("escadas", [])
    dados.setdefault("rampas", [])
    dados.setdefault("piscinas", [])
    dados.setdefault("terreno_platos", [])

    st.caption(
        "Modele **Escadas (Blondel / NBR 9077)**, **Rampas Acessíveis (NBR 9050)**, **Piscinas** e **Platôs de Terreno (Corte/Aterro)**. "
        "Todos os elementos são gerados em **3D (Raio-X BIM, Passeio 3D, DXF 3D e IFC4)** e projetados automaticamente nos cortes/vistas."
    )

    col_f, col_m = st.columns([1.2, 1.1])
    with col_m:
        st.plotly_chart(_figura_planta_especiais(dados), use_container_width=True)

    with col_f:
        sub_e, sub_r, sub_p, sub_t = st.tabs(["🪜 Escadas", "♿ Rampas", "🏊 Piscinas", "⛰️ Terreno & Corte/Aterro"])

        # ---------------- ESCADAS ----------------
        with sub_e:
            desn_pad = round(float(cfg.get("nivel_laje_sup", 2.90)) + float(cfg.get("espessura_laje_sup", 0.12)) - float(cfg.get("nivel_piso_base", 0.0)), 3)
            c1, c2 = st.columns(2)
            t_esc = c1.selectbox("Geometria", mesp.OPCOES_TIPO_ESCADA, key="esp_esc_tipo")
            s_curv = c2.selectbox("Curva (L/U)", mesp.OPCOES_SENTIDO_CURVA, key="esp_esc_curv")
            c3, c4, c5 = st.columns(3)
            desn_e = c3.number_input("Desnível (m)", 0.30, 8.0, float(desn_pad), 0.02, key="esp_esc_desn")
            larg_e = c4.number_input("Largura (m)", 0.60, 4.0, 1.10, 0.05, key="esp_esc_larg")
            rot_e = c5.number_input("Rotação (°)", 0.0, 360.0, 0.0, 90.0, key="esp_esc_rot")
            c6, c7, c8 = st.columns(3)
            cx_e = c6.number_input("Origem X (m)", value=2.0, step=0.25, key="esp_esc_x")
            cy_e = c7.number_input("Origem Y (m)", value=2.0, step=0.25, key="esp_esc_y")
            zb_e = c8.number_input("Base Z (m)", value=float(cfg.get("nivel_piso_base", 0.0)), step=0.05, key="esp_esc_z")

            prev_m = mesp.calcular_metricas_escada({"desnivel_m": desn_e, "largura_m": larg_e, "tipo": t_esc, "auto_blondel": True})
            st.info(
                f"**Blondel Automático:** `{prev_m['num_degraus']} degraus` • Espelho `e = {prev_m['espelho_m']*100:.2f} cm` • "
                f"Piso `p = {prev_m['piso_m']*100:.1f} cm` • `2e + p = {prev_m['blondel_m']:.3f} m` • {prev_m['status']}"
            )
            if st.button("➕ Adicionar Escada ao Projeto", type="primary", use_container_width=True, key="btn_add_escada"):
                idx_n = len(dados["escadas"]) + 1
                dados["escadas"].append(mesp.normalizar_escada({
                    "id": f"ESC{idx_n:02d}", "nome": f"Escada {idx_n:02d}", "tipo": t_esc,
                    "sentido_curva": s_curv, "desnivel_m": desn_e, "largura_m": larg_e,
                    "cx": cx_e, "cy": cy_e, "z_base": zb_e, "rotacao_graus": rot_e, "auto_blondel": True,
                }, idx=idx_n))
                if limpar_cache_fn:
                    limpar_cache_fn()
                st.toast("Escada adicionada ao 3D e às vistas!", icon="🪜")
                st.rerun()

        # ---------------- RAMPAS ----------------
        with sub_r:
            cr1, cr2, cr3 = st.columns(3)
            desn_r = cr1.number_input("Desnível (m)", 0.05, 5.0, 0.50, 0.05, key="esp_rmp_desn")
            inc_r = cr2.number_input("Inclinação (%)", 1.0, 20.0, 8.33, 0.33, key="esp_rmp_inc")
            larg_r = cr3.number_input("Largura (m)", 0.80, 5.0, 1.20, 0.05, key="esp_rmp_larg")
            cr4, cr5, cr6, cr7 = st.columns(4)
            cx_r = cr4.number_input("X (m)", value=1.0, step=0.25, key="esp_rmp_x")
            cy_r = cr5.number_input("Y (m)", value=-2.0, step=0.25, key="esp_rmp_y")
            zb_r = cr6.number_input("Base Z (m)", value=-0.50, step=0.05, key="esp_rmp_z")
            rot_r = cr7.number_input("Rot (°)", 0.0, 360.0, 0.0, 90.0, key="esp_rmp_rot")

            mr_prev = mesp.calcular_metricas_rampa({"desnivel_m": desn_r, "inclinacao_pct": inc_r, "largura_m": larg_r})
            st.info(
                f"**NBR 9050:** Comprimento total `{mr_prev['comp_total_m']:.2f} m` "
                f"(`{mr_prev['n_patamares']}` patamar(es) de 1,20 m) • {mr_prev['status']}"
            )
            if st.button("➕ Adicionar Rampa Acessível", type="primary", use_container_width=True, key="btn_add_rampa"):
                idx_r = len(dados["rampas"]) + 1
                dados["rampas"].append(mesp.normalizar_rampa({
                    "id": f"RMP{idx_r:02d}", "nome": f"Rampa {idx_r:02d}", "desnivel_m": desn_r,
                    "inclinacao_pct": inc_r, "largura_m": larg_r, "cx": cx_r, "cy": cy_r,
                    "z_base": zb_r, "rotacao_graus": rot_r, "tem_corrimao": True,
                }, idx=idx_r))
                if limpar_cache_fn:
                    limpar_cache_fn()
                st.toast("Rampa adicionada ao 3D!", icon="♿")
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

            mp_prev = mesp.calcular_metricas_piscina({
                "comprimento_m": comp_p, "largura_m": larg_p, "profundidade_m": prof_p,
                "tem_prainha": tem_pr, "comp_prainha_m": 1.50, "prof_prainha_m": 0.30,
            })
            st.info(
                f"**Volume:** `{mp_prev['volume_litros']:,} L` (`{mp_prev['volume_m3']} m³`) • "
                f"Revestimento interno: `{mp_prev['area_revestimento_m2']} m²` • Bomba/Filtro: `{mp_prev['vazao_filtro_m3h']} m³/h`".replace(",", ".")
            )
            if st.button("➕ Adicionar Piscina ao Projeto", type="primary", use_container_width=True, key="btn_add_piscina"):
                idx_p = len(dados["piscinas"]) + 1
                dados["piscinas"].append(mesp.normalizar_piscina({
                    "id": f"PISC{idx_p:02d}", "nome": f"Piscina {idx_p:02d}", "comprimento_m": comp_p,
                    "largura_m": larg_p, "profundidade_m": prof_p, "cx": cx_p, "cy": cy_p,
                    "z_borda": zb_p, "rotacao_graus": rot_p, "tem_prainha": tem_pr,
                }, idx=idx_p))
                if limpar_cache_fn:
                    limpar_cache_fn()
                st.toast("Piscina adicionada ao 3D e ao Passeio!", icon="🏊")
                st.rerun()

        # ---------------- TERRENO & PLATÔS ----------------
        with sub_t:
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
                dados["terreno_platos"].append(mesp.normalizar_plato_terreno({
                    "id": f"TER{idx_t:02d}", "nome": nome_t, "largura_m": lt, "comprimento_m": ct,
                    "z_natural": zn_t, "z_projeto": zp_t, "cx": cx_t, "cy": cy_t,
                }, idx=idx_t))
                if limpar_cache_fn:
                    limpar_cache_fn()
                st.toast("Platô de terreno adicionado!", icon="⛰️")
                st.rerun()

    st.divider()
    # Tabelas editáveis dos itens cadastrados + resumo de movimentação de terra
    if dados["escadas"]:
        st.markdown("**🪜 Escadas Cadastradas:**")
        df_e = pd.DataFrame([
            {**mesp.normalizar_escada(dict(x), idx=i), **{"Status": mesp.calcular_metricas_escada(x)["status"], "Degraus": mesp.calcular_metricas_escada(x)["num_degraus"]}}
            for i, x in enumerate(dados["escadas"], start=1)
        ])
        ed_e = st.data_editor(
            df_e[["ativo", "id", "nome", "tipo", "sentido_curva", "desnivel_m", "largura_m", "cx", "cy", "z_base", "rotacao_graus", "Degraus", "Status"]],
            use_container_width=True, hide_index=True, key="ed_escadas_tbl",
            column_config={"id": st.column_config.TextColumn("ID", disabled=True), "Degraus": st.column_config.NumberColumn("Degraus", disabled=True), "Status": st.column_config.TextColumn("Blondel", disabled=True)},
        )
        for i, row in ed_e.iterrows():
            for col in ("ativo", "nome", "tipo", "sentido_curva", "desnivel_m", "largura_m", "cx", "cy", "z_base", "rotacao_graus"):
                dados["escadas"][i][col] = row[col]
            mesp.normalizar_escada(dados["escadas"][i], idx=i + 1)

    if dados["rampas"]:
        st.markdown("**♿ Rampas Acessíveis Cadastradas:**")
        df_r = pd.DataFrame([
            {**mesp.normalizar_rampa(dict(x), idx=i), **{"Comp (m)": mesp.calcular_metricas_rampa(x)["comp_total_m"], "Status": mesp.calcular_metricas_rampa(x)["status"]}}
            for i, x in enumerate(dados["rampas"], start=1)
        ])
        ed_r = st.data_editor(
            df_r[["ativo", "id", "nome", "desnivel_m", "inclinacao_pct", "largura_m", "cx", "cy", "z_base", "rotacao_graus", "Comp (m)", "Status"]],
            use_container_width=True, hide_index=True, key="ed_rampas_tbl",
            column_config={"id": st.column_config.TextColumn("ID", disabled=True), "Comp (m)": st.column_config.NumberColumn("Comp (m)", disabled=True), "Status": st.column_config.TextColumn("NBR 9050", disabled=True)},
        )
        for i, row in ed_r.iterrows():
            for col in ("ativo", "nome", "desnivel_m", "inclinacao_pct", "largura_m", "cx", "cy", "z_base", "rotacao_graus"):
                dados["rampas"][i][col] = row[col]
            mesp.normalizar_rampa(dados["rampas"][i], idx=i + 1)

    if dados["piscinas"] or dados["terreno_platos"]:
        mt = mesp.calcular_movimento_terra(dados)
        st.markdown("**⛰️ Resumo de Movimentação de Terra (Corte / Aterro / Piscinas):**")
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Volume de Corte", f"{mt['corte_m3']:.1f} m³")
        k2.metric("Volume de Aterro", f"{mt['aterro_m3']:.1f} m³")
        k3.metric("Bota-Fora (+25% Empol.)", f"{mt['bota_fora_empolado_m3']:.1f} m³")
        k4.metric("Caminhões Basculantes (12m³)", f"{mt['caminhoes_12m3']} viagens")
        if mt["linhas"]:
            st.dataframe(pd.DataFrame(mt["linhas"]), use_container_width=True, hide_index=True)
