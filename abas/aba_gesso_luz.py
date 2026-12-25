import re
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from catalogos import catalogo_infra as cinfra
from motores import motor_gesso_iluminacao as mgl
from motores import motor_planta_infra_2d as mpi2d


def _prox_num(lista: list[dict], pref: str) -> int:
    nums = []
    for it in lista or []:
        m = re.match(rf"^{pref}(\d+)$", str(it.get("id", "")), flags=re.I)
        if m:
            nums.append(int(m.group(1)))
    return max(nums + [0]) + 1


def renderizar_aba_gesso_luz(dados: dict, cfg: dict, limpar_cache_fn=None) -> None:
    """Aba completa de Forro de Gesso Complexo (sancas, cortineiros, rasgos, nuvens) e Iluminação (LED, spots, plafons)."""
    dados.setdefault("gesso_complexo", [])
    dados.setdefault("iluminacao", [])
    for i, g in enumerate(dados["gesso_complexo"], start=1):
        mgl.normalizar_gesso_complexo(g, idx=i)
    for i, il in enumerate(dados["iluminacao"], start=1):
        mgl.normalizar_ponto_iluminacao(il, idx=i)

    nomes_amb = [a["nome"] for a in dados.get("ambientes", [])]
    mapa_amb = {a["nome"]: a for a in dados.get("ambientes", [])}
    z_laje = float(cfg.get("nivel_laje_sup", 2.90))
    z_piso_base = float(cfg.get("nivel_piso_base", 0.0))

    st.subheader("💡 Gesso Complexo, Iluminação Indireta (LED) e Pontos de Luz")
    st.caption(
        "Configure **sancas abertas/fechadas, tabicas, cortineiros iluminados, rasgos de luz, spots, plafons e fitas de LED**. "
        "Arraste os pontos direto na planta 2D abaixo e exporte a **Planta de Forro & Luminotécnico em DXF 1:1**."
    )

    # --------------------------------------------------------------------------
    # 1. GESSO COMPLEXO
    # --------------------------------------------------------------------------
    with st.expander("🏛️ 1. Forros de Gesso Complexos (Sancas, Cortineiros, Rasgos e Ilhas)", expanded=True):
        if nomes_amb:
            cg1, cg2, cg3, cg4 = st.columns([1.2, 1.4, 0.9, 1.0])
            amb_g_sel = cg1.selectbox("Ambiente", nomes_amb, key="sel_amb_novo_gesso")
            tipo_g_sel = cg2.selectbox("Tipo de Detalhe em Gesso", cinfra.OPCOES_TIPO_GESSO, key="sel_tipo_novo_gesso")
            a_ref = mapa_amb[amb_g_sel]
            z_p_ref = float(a_ref.get("nivel_piso", z_piso_base))
            alt_forro_sug = round(float(a_ref.get("altura_gesso", max(2.2, z_laje - z_p_ref - 0.22))), 2)
            alt_g_novo = cg3.number_input("Altura Forro (m)", 1.90, 5.50, alt_forro_sug, 0.05, key="num_alt_novo_gesso")
            lado_cort = cg4.selectbox(
                "Lado (Cortineiro)",
                ["Norte (+Y)", "Sul (-Y)", "Leste (+X)", "Oeste (-X)"],
                key="sel_lado_cort_gesso",
            )
            if st.button("➕ Adicionar Detalhe de Gesso no Ambiente", type="primary", use_container_width=True, key="btn_add_gesso_comp"):
                pidx = _prox_num(dados["gesso_complexo"], "GS")
                novo_g = mgl.criar_gesso_complexo(amb_g_sel, tipo_g_sel, idx=pidx, z_laje_sup=z_laje, z_piso_amb=z_p_ref)
                novo_g["altura_forro_m"] = round(float(alt_g_novo), 3)
                novo_g["lado_cortineiro"] = lado_cort
                dados["gesso_complexo"].append(novo_g)
                st.session_state["versao_editor_gesso"] = st.session_state.get("versao_editor_gesso", 0) + 1
                if callable(limpar_cache_fn):
                    limpar_cache_fn()
                st.toast(f"{novo_g['id']} ({tipo_g_sel}) criado em {amb_g_sel}!", icon="🏛️")
                st.rerun()
        else:
            st.info("Carregue uma planta com ambientes reconhecidos para adicionar detalhes de gesso.")

        if dados["gesso_complexo"]:
            df_g = pd.DataFrame(
                [
                    {
                        "ativo": g["ativo"],
                        "id": g["id"],
                        "ambiente": g["ambiente"],
                        "tipo_gesso": g["tipo_gesso"],
                        "altura_forro_m": g["altura_forro_m"],
                        "largura_faixa": g["largura_faixa"],
                        "altura_testeira": g["altura_testeira"],
                        "tem_led_indireto": g["tem_led_indireto"],
                        "potencia_led_wm": g["potencia_led_wm"],
                        "fluxo_led_lmm": g["fluxo_led_lmm"],
                        "tensao_led": g["tensao_led"],
                        "lado_cortineiro": g["lado_cortineiro"],
                        "led_m": mgl.calcular_perimetro_led_gesso(g, mapa_amb.get(g["ambiente"]))[0],
                        "acabamento": g.get("acabamento", "Chapa ST 12,5/15mm + Perfil F530 + Pintura PVA Branco Neve"),
                        "obs": g.get("obs", ""),
                    }
                    for g in dados["gesso_complexo"]
                ]
            )
            ed_g = st.data_editor(
                df_g,
                use_container_width=True,
                hide_index=True,
                key=f"ed_gesso_comp_v{st.session_state.get('versao_editor_gesso', 0)}",
                column_config={
                    "ativo": st.column_config.CheckboxColumn("Ativo"),
                    "id": st.column_config.TextColumn("ID", disabled=True),
                    "ambiente": st.column_config.TextColumn("Ambiente"),
                    "tipo_gesso": st.column_config.SelectboxColumn("Tipo de Gesso", options=cinfra.OPCOES_TIPO_GESSO),
                    "altura_forro_m": st.column_config.NumberColumn("Alt. Forro (m)", min_value=1.80, max_value=6.0, step=0.05, format="%.2f"),
                    "largura_faixa": st.column_config.NumberColumn("Larg. Sanca (m)", min_value=0.0, max_value=2.0, step=0.05, format="%.2f"),
                    "altura_testeira": st.column_config.NumberColumn("Testeira (m)", min_value=0.04, max_value=0.60, step=0.02, format="%.2f"),
                    "tem_led_indireto": st.column_config.CheckboxColumn("LED Indireto?"),
                    "potencia_led_wm": st.column_config.NumberColumn("LED (W/m)", min_value=0.0, max_value=60.0, step=1.0, format="%.1f"),
                    "fluxo_led_lmm": st.column_config.NumberColumn("LED (lm/m)", min_value=0.0, max_value=5000.0, step=50.0, format="%.0f"),
                    "tensao_led": st.column_config.SelectboxColumn("Tensão", options=["12V", "24V"]),
                    "lado_cortineiro": st.column_config.SelectboxColumn("Lado Cort.", options=["Norte (+Y)", "Sul (-Y)", "Leste (+X)", "Oeste (-X)"]),
                    "led_m": st.column_config.NumberColumn("Perím. LED (m)", disabled=True, format="%.2f"),
                    "acabamento": st.column_config.TextColumn("Acabamento / Cor"),
                    "obs": st.column_config.TextColumn("Obs. p/ Gesseiro"),
                },
            )
            for i, row in ed_g.iterrows():
                gi = dados["gesso_complexo"][i]
                for col in ("ativo", "ambiente", "tipo_gesso", "altura_forro_m", "largura_faixa", "altura_testeira", "tem_led_indireto", "potencia_led_wm", "fluxo_led_lmm", "tensao_led", "lado_cortineiro", "acabamento", "obs"):
                    gi[col] = row[col]
                mgl.normalizar_gesso_complexo(gi, idx=i + 1)

            c_del_g1, c_del_g2 = st.columns([1.6, 0.8])
            op_gs = [f"{g['id']} — {g['ambiente']} ({g['tipo_gesso']})" for g in dados["gesso_complexo"]]
            idx_g_del = c_del_g1.selectbox("Remover detalhe de gesso:", range(len(op_gs)), format_func=lambda k: op_gs[k], key="sel_del_gesso_c")
            if c_del_g2.button("🗑️ Remover Gesso", use_container_width=True, key="btn_del_gesso_c"):
                dados["gesso_complexo"].pop(idx_g_del)
                st.session_state["versao_editor_gesso"] = st.session_state.get("versao_editor_gesso", 0) + 1
                st.rerun()

    # --------------------------------------------------------------------------
    # 2. PONTOS DE ILUMINAÇÃO (SPOTS, PLAFONS, PENDENTES, ARANDELAS, FITAS LED)
    # --------------------------------------------------------------------------
    with st.expander("✨ 2. Inserir Pontos de Iluminação ou Grade Automática de Spots", expanded=True):
        t_indiv, t_grade = st.tabs(["➕ Ponto Individual / Fita LED Linear", "🔲 Gerar Grade Automática de Spots no Ambiente"])

        with t_indiv:
            ci1, ci2, ci3, ci4 = st.columns([1.5, 1.1, 0.7, 0.8])
            mod_il_sel = ci1.selectbox("Modelo / Luminária", cinfra.OPCOES_LUMINARIAS, key="sel_mod_nova_ilum")
            amb_il_sel = ci2.selectbox("Ambiente", ["(Livre)"] + nomes_amb, key="sel_amb_nova_ilum")
            circ_sel = ci3.text_input("Circuito", value="C1", key="inp_circ_nova_ilum")
            spec_il = cinfra.CATALOGO_LUMINARIAS[mod_il_sel]

            if amb_il_sel in mapa_amb:
                ar = mapa_amb[amb_il_sel]
                cx_il, cy_il = float(ar["cx"]), float(ar["cy"])
                h_teto_il = float(ar.get("altura_gesso", z_laje)) if ar.get("tem_gesso", True) else max(2.2, z_laje - float(ar.get("nivel_piso", z_piso_base)))
            else:
                bx0, by0, bx1, by1 = dados.get("bounds_gerais", [0, 0, 8, 6])
                cx_il, cy_il = round(0.5 * (bx0 + bx1), 3), round(0.5 * (by0 + by1), 3)
                h_teto_il = 2.70

            comp_il = ci4.number_input("Compr. LED (m)", 0.20, 20.0, 2.00, 0.10, disabled=not spec_il["linear"], key="num_comp_nova_ilum")
            if st.button("➕ Inserir Ponto na Planta", type="primary", use_container_width=True, key="btn_add_ponto_ilum"):
                pidx = _prox_num(dados["iluminacao"], "IL")
                amb_g = "" if amb_il_sel == "(Livre)" else amb_il_sel
                novo_il = mgl.criar_ponto_iluminacao(
                    modelo=mod_il_sel,
                    idx=pidx,
                    cx=cx_il,
                    cy=cy_il,
                    ambiente=amb_g,
                    altura_z=h_teto_il,
                    comprimento_m=comp_il,
                    circuito=circ_sel,
                )
                dados["iluminacao"].append(novo_il)
                st.session_state["versao_editor_ilum"] = st.session_state.get("versao_editor_ilum", 0) + 1
                if callable(limpar_cache_fn):
                    limpar_cache_fn()
                st.toast(f"{novo_il['id']} ({mod_il_sel}) adicionado! Arraste na planta abaixo.", icon="💡")
                st.rerun()

        with t_grade:
            if nomes_amb:
                cg_a, cg_m, cg_x, cg_y, cg_c = st.columns([1.2, 1.5, 0.6, 0.6, 0.7])
                amb_gr = cg_a.selectbox("Ambiente p/ Grade", nomes_amb, key="sel_amb_grade_il")
                mods_pontuais = [k for k, v in cinfra.CATALOGO_LUMINARIAS.items() if not v["linear"]]
                mod_gr = cg_m.selectbox("Luminária", mods_pontuais, key="sel_mod_grade_il")
                nx_gr = cg_x.number_input("Col. X", 1, 8, 2, 1, key="num_nx_grade_il")
                ny_gr = cg_y.number_input("Lin. Y", 1, 8, 2, 1, key="num_ny_grade_il")
                circ_gr = cg_c.text_input("Circuito", value="C1", key="inp_circ_grade_il")
                if st.button("🔲 Gerar Grade de Luminárias", use_container_width=True, key="btn_gerar_grade_il"):
                    ar = mapa_amb[amb_gr]
                    h_teto = float(ar.get("altura_gesso", z_laje)) if ar.get("tem_gesso", True) else max(2.2, z_laje - float(ar.get("nivel_piso", z_piso_base)))
                    pidx = _prox_num(dados["iluminacao"], "IL")
                    criados = mgl.gerar_grade_spots_ambiente(ar, mod_gr, int(nx_gr), int(ny_gr), pidx, h_teto, circ_gr)
                    dados["iluminacao"].extend(criados)
                    st.session_state["versao_editor_ilum"] = st.session_state.get("versao_editor_ilum", 0) + 1
                    if callable(limpar_cache_fn):
                        limpar_cache_fn()
                    st.toast(f"{len(criados)} luminária(s) gerada(s) em {amb_gr}!", icon="✨")
                    st.rerun()
            else:
                st.caption("Nenhum ambiente detectado.")

    # --------------------------------------------------------------------------
    # 3. PLANTA 2D INTERATIVA (ARRASTAR SPOTS, PLAFONS E FITAS LED)
    # --------------------------------------------------------------------------
    st.markdown("#### 📐 Planta 2D Interativa de Forro & Iluminação (Arrastar e Posicionar ao Vivo)")
    mpi2d.renderizar_editor_planta_infra_2d(dados, modo="iluminacao", altura_canvas=440)

    if dados["iluminacao"]:
        df_il = pd.DataFrame(
            [
                {
                    "ativo": il["ativo"],
                    "id": il["id"],
                    "ambiente": il["ambiente"],
                    "circuito": il["circuito"],
                    "modelo": il["modelo"],
                    "potencia_w": il["potencia_w"],
                    "fluxo_lm": il["fluxo_lm"],
                    "comprimento_m": il["comprimento_m"],
                    "qtd_no_ponto": il["qtd_no_ponto"],
                    "altura_z": il["altura_z"],
                    "cx": il["cx"],
                    "cy": il["cy"],
                    "rotacao_graus": il["rotacao_graus"],
                    "temp_cor": il["temp_cor"],
                }
                for il in dados["iluminacao"]
            ]
        )
        ed_il = st.data_editor(
            df_il,
            use_container_width=True,
            hide_index=True,
            key=f"ed_iluminacao_v{st.session_state.get('versao_editor_ilum', 0)}",
            column_config={
                "ativo": st.column_config.CheckboxColumn("Ativo"),
                "id": st.column_config.TextColumn("ID", disabled=True),
                "ambiente": st.column_config.TextColumn("Ambiente"),
                "circuito": st.column_config.TextColumn("Circ."),
                "modelo": st.column_config.SelectboxColumn("Luminária", options=cinfra.OPCOES_LUMINARIAS),
                "potencia_w": st.column_config.NumberColumn("W (ou W/m)", min_value=0.5, max_value=500.0, step=1.0, format="%.1f"),
                "fluxo_lm": st.column_config.NumberColumn("lm (ou lm/m)", min_value=10.0, max_value=30000.0, step=50.0, format="%.0f"),
                "comprimento_m": st.column_config.NumberColumn("Compr. (m)", min_value=0.0, max_value=30.0, step=0.10, format="%.2f"),
                "qtd_no_ponto": st.column_config.NumberColumn("Qtd.", min_value=1, max_value=20, step=1),
                "altura_z": st.column_config.NumberColumn("H (m)", min_value=0.2, max_value=6.0, step=0.05, format="%.2f"),
                "cx": st.column_config.NumberColumn("X (m)", step=0.05, format="%.3f"),
                "cy": st.column_config.NumberColumn("Y (m)", step=0.05, format="%.3f"),
                "rotacao_graus": st.column_config.NumberColumn("Rot. (°)", min_value=0.0, max_value=359.0, step=90.0, format="%.0f"),
                "temp_cor": st.column_config.SelectboxColumn("Cor", options=cinfra.OPCOES_TEMPERATURA_COR),
            },
        )
        for i, row in ed_il.iterrows():
            ili = dados["iluminacao"][i]
            for col in ("ativo", "ambiente", "circuito", "modelo", "potencia_w", "fluxo_lm", "comprimento_m", "qtd_no_ponto", "altura_z", "cx", "cy", "rotacao_graus", "temp_cor"):
                ili[col] = row[col]
            mgl.normalizar_ponto_iluminacao(ili, idx=i + 1)

        cd_i1, cd_i2 = st.columns([1.6, 0.8])
        ops_il = [f"{x['id']} — {x['modelo']} ({x['ambiente'] or 'Geral'})" for x in dados["iluminacao"]]
        idx_il_d = cd_i1.selectbox("Remover ponto de iluminação:", range(len(ops_il)), format_func=lambda k: ops_il[k], key="sel_del_ilum_pt")
        if cd_i2.button("🗑️ Remover Ponto", use_container_width=True, key="btn_del_ilum_pt"):
            dados["iluminacao"].pop(idx_il_d)
            st.session_state["versao_editor_ilum"] = st.session_state.get("versao_editor_ilum", 0) + 1
            st.rerun()

    st.divider()
    dxf_forro = mgl.exportar_planta_forro_luminotecnico_dxf(dados, cfg)
    st.download_button(
        "⬇️ Baixar Planta de Forro & Luminotécnico (.DXF 1:1)",
        data=dxf_forro,
        file_name="PLANTA_FORRO_LUMINOTECNICO.dxf",
        mime="application/dxf",
        type="primary",
        use_container_width=True,
    )


    st.divider()
    st.subheader("📐 4. Detalhamento Executivo de Gesso para Gesseiro (Quadro + Cortes Construtivos DXF 1:1)")
    st.caption(
        "Gere a **Tabela Executiva de Forros & Sancas** acompanhada dos **Cortes Construtivos Cotados em 1:1** "
        "(laje, tirantes F530, placas de gesso, rebaixos, testeiras, posição da fita LED e cortineiros) para repassar diretamente ao gesseiro."
    )

    cg1, cg2, cg3, cg4 = st.columns([1.2, 1.0, 0.85, 0.85])
    inc_simples_g = cg1.checkbox("Incluir forros lisos (1,5 cm) dos demais ambientes", value=True, key="chk_gesso_inc_simples")
    inc_quadro_g = cg2.checkbox("Incluir Tabela na prancha DXF", value=True, key="chk_gesso_inc_quadro")
    cols_dxf_g = cg3.number_input("Colunas DXF", 1, 4, 2, 1, key="num_cols_dxf_gesso")
    esc_dxf_g = cg4.number_input("Escala DXF", 0.5, 5.0, 1.0, 0.25, key="num_esc_dxf_gesso")

    cols_gt, rows_gt, itens_gt = mgl.montar_dados_quadro_gesso(dados, cfg, incluir_forros_simples=inc_simples_g)
    if itens_gt:
        df_qg = pd.DataFrame(rows_gt, columns=cols_gt)
        st.dataframe(df_qg, use_container_width=True, hide_index=True)

        bd1, bd2 = st.columns([1.5, 1.0])
        bytes_dxf_ges = mgl.exportar_detalhes_gesso_dxf(
            dados,
            cfg,
            incluir_forros_simples=inc_simples_g,
            incluir_quadro=inc_quadro_g,
            colunas=int(cols_dxf_g),
            escala=float(esc_dxf_g),
        )
        bd1.download_button(
            f"⬇️ Baixar Prancha Executiva p/ Gesseiro (.DXF 1:1 — {len(itens_gt)} itens)",
            data=bytes_dxf_ges,
            file_name="DETALHAMENTO_GESSO_GESSEIRO.dxf",
            mime="application/dxf",
            type="primary",
            use_container_width=True,
        )
        bd2.download_button(
            "⬇️ Baixar Quadro de Gesso (.CSV)",
            data=df_qg.to_csv(index=False, sep=";").encode("utf-8-sig"),
            file_name="QUADRO_EXECUTIVO_GESSO.csv",
            mime="text/csv",
            use_container_width=True,
        )

        tema_esc_g = st.toggle("Fundo Escuro nos Cortes Construtivos", value=True, key="tog_tema_svg_gesso")
        cols_svg_g = st.columns(2)
        for idx_sg, it_sg in enumerate(itens_gt):
            svg_det = mgl.gerar_svg_detalhe_gesso(it_sg, largura_px=470, altura_px=290, tema_escuro=tema_esc_g)
            with cols_svg_g[idx_sg % 2]:
                components.html(f"<div style='text-align:center;'>{svg_det}</div>", height=300)
    else:
        st.info("Adicione um gesso complexo acima ou ative o forro de gesso nos ambientes para gerar o detalhamento do gesseiro.")
