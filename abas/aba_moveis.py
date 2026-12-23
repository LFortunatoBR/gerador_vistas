import copy
import re
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components


def renderizar_aba_moveis(
    dados: dict,
    cfg: dict,
    mmov_mod,
    mp2d_mod,
    limpar_cache_fn=None,
) -> None:
    """Renderiza a aba completa de Móveis & Marcenaria (criação, planta 2D drag-and-drop, tabela, SVG e DXF)."""
    st.subheader("🪑 Móveis & Marcenaria Paramétrica")
    st.caption(
        "Crie armários, bancadas, closets, racks e mobiliário com dimensões exatas (catálogo isolado em `catalogos/catalogo_moveis.py`). "
        "As frentes atuam como **barreiras físicas opacas** nos cortes e vistas, enquanto prateleiras, divisórias e gaveteiros internos "
        "ficam na camada **`moveis_internos`** (exibíveis em **linhas tracejadas** na aba de Cortes/Vistas mesmo com portas fechadas)."
    )

    dados.setdefault("moveis", [])
    nomes_amb_mov = [a["nome"] for a in dados.get("ambientes", [])]
    mapa_amb_mov = {a["nome"]: a for a in dados.get("ambientes", [])}

    with st.expander("➕ Adicionar Novo Móvel Paramétrico", expanded=len(dados["moveis"]) == 0):
        cm1, cm2, cm3 = st.columns([1.3, 1.1, 1.1])
        cat_novo = cm1.selectbox("Categoria do Móvel", mmov_mod.OPCOES_CATEGORIA_MOVEL, key="sel_cat_novo_mov")
        amb_novo = cm2.selectbox("Ambiente", ["(Livre)"] + nomes_amb_mov, key="sel_amb_novo_mov")
        encosto_novo = cm3.selectbox(
            "Posição Inicial no Ambiente",
            [
                "Centro do Ambiente",
                "Parede Norte (+Y) — frente p/ Sul",
                "Parede Sul (-Y) — frente p/ Norte",
                "Parede Leste (+X) — frente p/ Oeste",
                "Parede Oeste (-X) — frente p/ Leste",
            ],
            key="sel_encosto_novo_mov",
        )

        preset_sel = mmov_mod.PRESETS_CATEGORIA[cat_novo]
        if amb_novo in mapa_amb_mov:
            a_ref = mapa_amb_mov[amb_novo]
            bx0_m, by0_m, bx1_m, by1_m = a_ref["bounds"]
            cx_sug, cy_sug = float(a_ref["cx"]), float(a_ref["cy"])
            z_piso_sug = float(a_ref.get("nivel_piso", cfg["nivel_piso_base"]))
            prof_p = float(preset_sel["profundidade"])
            rot_sug = 0.0
            if "Parede Norte" in encosto_novo:
                cy_sug = by1_m - prof_p / 2.0 - 0.01
                rot_sug = 0.0
            elif "Parede Sul" in encosto_novo:
                cy_sug = by0_m + prof_p / 2.0 + 0.01
                rot_sug = 180.0
            elif "Parede Leste" in encosto_novo:
                cx_sug = bx1_m - prof_p / 2.0 - 0.01
                rot_sug = 270.0
            elif "Parede Oeste" in encosto_novo:
                cx_sug = bx0_m + prof_p / 2.0 + 0.01
                rot_sug = 90.0
        else:
            bx0_m, by0_m, bx1_m, by1_m = dados.get("bounds_gerais", [0.0, 0.0, 8.0, 6.0])
            cx_sug = round(0.5 * (bx0_m + bx1_m), 3)
            cy_sug = round(0.5 * (by0_m + by1_m), 3)
            z_piso_sug = float(cfg["nivel_piso_base"])
            rot_sug = 0.0

        cn1, cn2, cn3, cn4, cn5 = st.columns(5)
        larg_n_m = cn1.number_input("Largura (m)", 0.25, 12.0, float(preset_sel["largura"]), 0.05, key=f"nm_w_{cat_novo}")
        prof_n_m = cn2.number_input("Profundidade (m)", 0.04, 4.0, float(preset_sel["profundidade"]), 0.05, key=f"nm_p_{cat_novo}")
        alt_n_m = cn3.number_input("Altura (m)", 0.20, 4.5, float(preset_sel["altura"]), 0.05, key=f"nm_h_{cat_novo}")
        zb_n_m = cn4.number_input("Base Z (m)", -2.0, 20.0, round(z_piso_sug + float(preset_sel["z_base"]), 3), 0.05, key=f"nm_z_{cat_novo}_{amb_novo}")
        op_rots = [0.0, 90.0, 180.0, 270.0]
        rot_n_m = cn5.selectbox(
            "Frente voltada para",
            op_rots,
            index=op_rots.index(rot_sug) if rot_sug in op_rots else 0,
            format_func=lambda r: mmov_mod.OPCOES_ORIENTACAO_MOVEL[r],
            key=f"nm_rot_{encosto_novo}",
        )

        if st.button("➕ Inserir Móvel no Projeto", type="primary", use_container_width=True, key="btn_add_movel_param"):
            nums_exist = []
            for mv_ex in dados["moveis"]:
                m_id = re.match(r"^M(\d+)$", str(mv_ex.get("id", "")), flags=re.IGNORECASE)
                if m_id:
                    nums_exist.append(int(m_id.group(1)))
            prox_idx = max(nums_exist + [0]) + 1
            amb_grava = "" if amb_novo == "(Livre)" else amb_novo
            novo_mv = mmov_mod.criar_movel_padrao(
                categoria=cat_novo,
                idx=prox_idx,
                cx=cx_sug,
                cy=cy_sug,
                ambiente=amb_grava,
                rotacao_graus=rot_n_m,
                z_piso_ambiente=z_piso_sug,
            )
            novo_mv["largura"] = round(float(larg_n_m), 4)
            novo_mv["profundidade"] = round(float(prof_n_m), 4)
            novo_mv["altura"] = round(float(alt_n_m), 4)
            novo_mv["z_base"] = round(float(zb_n_m), 4)
            if amb_grava in mapa_amb_mov:
                bx0_m, by0_m, bx1_m, by1_m = mapa_amb_mov[amb_grava]["bounds"]
                if "Parede Norte" in encosto_novo:
                    novo_mv["cy"] = round(by1_m - novo_mv["profundidade"] / 2.0 - 0.01, 4)
                elif "Parede Sul" in encosto_novo:
                    novo_mv["cy"] = round(by0_m + novo_mv["profundidade"] / 2.0 + 0.01, 4)
                elif "Parede Leste" in encosto_novo:
                    novo_mv["cx"] = round(bx1_m - novo_mv["profundidade"] / 2.0 - 0.01, 4)
                elif "Parede Oeste" in encosto_novo:
                    novo_mv["cx"] = round(bx0_m + novo_mv["profundidade"] / 2.0 + 0.01, 4)
            mmov_mod.normalizar_movel_dict(novo_mv, idx=prox_idx)
            dados["moveis"].append(novo_mv)
            st.session_state.versao_editor_mov = st.session_state.get("versao_editor_mov", 0) + 1
            if callable(limpar_cache_fn):
                limpar_cache_fn()
            st.toast(f"Móvel {novo_mv['id']} ({novo_mv['nome']}) adicionado!", icon="🪑")
            st.rerun()

    st.markdown("#### 📐 Planta 2D Interativa (Arrastar, Girar e Encostar Móveis nas Paredes)")
    mp2d_mod.renderizar_editor_planta_moveis_2d(dados, altura_canvas=470)

    if dados["moveis"]:
        df_mov = pd.DataFrame(
            [
                {
                    "ativo": bool(m["ativo"]),
                    "id": m["id"],
                    "nome": m["nome"],
                    "categoria": m["categoria"],
                    "ambiente": m["ambiente"],
                    "tipo_frente": m["tipo_frente"],
                    "portas_abertas": bool(m["portas_abertas"]),
                    "largura": float(m["largura"]),
                    "profundidade": float(m["profundidade"]),
                    "altura": float(m["altura"]),
                    "z_base": float(m["z_base"]),
                    "cx": float(m["cx"]),
                    "cy": float(m["cy"]),
                    "rotacao_graus": float(m["rotacao_graus"]),
                    "material_caixa": m["material_caixa"],
                    "material_tampo": m["material_tampo"],
                    "qtd_modulos": int(m["qtd_modulos"]),
                    "qtd_prateleiras": int(m["qtd_prateleiras"]),
                    "qtd_gavetas": int(m["qtd_gavetas"]),
                    "tem_cabideiro": bool(m["tem_cabideiro"]),
                    "tem_maleiro": bool(m["tem_maleiro"]),
                    "obs_manual": m["obs_manual"],
                }
                for m in dados["moveis"]
            ]
        )

        ed_mov = st.data_editor(
            df_mov,
            use_container_width=True,
            hide_index=True,
            key=f"ed_moveis_v{st.session_state.get('versao_editor_mov', 0)}_{st.session_state.get('versao_editor_amb', 0)}_{st.session_state.get('versao_editor_tel', 0)}",
            column_config={
                "ativo": st.column_config.CheckboxColumn("Ativo"),
                "id": st.column_config.TextColumn("ID", disabled=True),
                "nome": st.column_config.TextColumn("Nome"),
                "categoria": st.column_config.SelectboxColumn("Categoria", options=mmov_mod.OPCOES_CATEGORIA_MOVEL),
                "ambiente": st.column_config.TextColumn("Ambiente"),
                "tipo_frente": st.column_config.SelectboxColumn("Frente / Portas", options=mmov_mod.OPCOES_TIPO_FRENTE),
                "portas_abertas": st.column_config.CheckboxColumn("Portas Abertas?"),
                "largura": st.column_config.NumberColumn("Larg. (m)", min_value=0.25, max_value=12.0, step=0.05, format="%.2f"),
                "profundidade": st.column_config.NumberColumn("Prof. (m)", min_value=0.04, max_value=4.0, step=0.05, format="%.2f"),
                "altura": st.column_config.NumberColumn("Alt. (m)", min_value=0.20, max_value=4.5, step=0.05, format="%.2f"),
                "z_base": st.column_config.NumberColumn("Base Z (m)", min_value=-2.0, max_value=20.0, step=0.05, format="%.2f"),
                "cx": st.column_config.NumberColumn("X (m)", step=0.05, format="%.3f"),
                "cy": st.column_config.NumberColumn("Y (m)", step=0.05, format="%.3f"),
                "rotacao_graus": st.column_config.NumberColumn("Rot. (°)", min_value=0.0, max_value=359.0, step=90.0, format="%.0f"),
                "material_caixa": st.column_config.SelectboxColumn("Material Caixa", options=mmov_mod.OPCOES_MATERIAL_CAIXA),
                "material_tampo": st.column_config.SelectboxColumn("Tampo / Bancada", options=mmov_mod.OPCOES_MATERIAL_TAMPO),
                "qtd_modulos": st.column_config.NumberColumn("Mód.", min_value=1, max_value=10, step=1),
                "qtd_prateleiras": st.column_config.NumberColumn("Prat.", min_value=0, max_value=12, step=1),
                "qtd_gavetas": st.column_config.NumberColumn("Gav.", min_value=0, max_value=12, step=1),
                "tem_cabideiro": st.column_config.CheckboxColumn("Cabid."),
                "tem_maleiro": st.column_config.CheckboxColumn("Maleiro"),
                "obs_manual": st.column_config.TextColumn("Obs."),
            },
        )

        for i, row in ed_mov.iterrows():
            mv_i = dados["moveis"][i]
            mv_i["ativo"] = bool(row["ativo"])
            mv_i["nome"] = str(row["nome"]).strip() or mv_i["id"]
            mv_i["categoria"] = str(row["categoria"])
            mv_i["ambiente"] = str(row["ambiente"] or "").strip()
            mv_i["tipo_frente"] = str(row["tipo_frente"])
            mv_i["portas_abertas"] = bool(row["portas_abertas"])
            mv_i["largura"] = float(row["largura"])
            mv_i["profundidade"] = float(row["profundidade"])
            mv_i["altura"] = float(row["altura"])
            mv_i["z_base"] = float(row["z_base"])
            mv_i["cx"] = float(row["cx"])
            mv_i["cy"] = float(row["cy"])
            mv_i["rotacao_graus"] = float(row["rotacao_graus"])
            mv_i["material_caixa"] = str(row["material_caixa"])
            mv_i["material_tampo"] = str(row["material_tampo"])
            mv_i["qtd_modulos"] = int(row["qtd_modulos"])
            mv_i["qtd_prateleiras"] = int(row["qtd_prateleiras"])
            mv_i["qtd_gavetas"] = int(row["qtd_gavetas"])
            mv_i["tem_cabideiro"] = bool(row["tem_cabideiro"])
            mv_i["tem_maleiro"] = bool(row["tem_maleiro"])
            mv_i["obs_manual"] = str(row["obs_manual"] or "").strip()
            mmov_mod.normalizar_movel_dict(mv_i, idx=i + 1)

        ca_m1, ca_m2, ca_m3 = st.columns([1.4, 0.8, 0.8])
        ops_mov_acao = [f"{m['id']} — {m['nome']}" for m in dados["moveis"]]
        idx_mv_ac = ca_m1.selectbox("Ação rápida em um móvel:", range(len(dados["moveis"])), format_func=lambda k: ops_mov_acao[k], key="sel_acao_mov")
        if ca_m2.button("📄 Duplicar Móvel", use_container_width=True, key="btn_dup_mov"):
            base_m = copy.deepcopy(dados["moveis"][idx_mv_ac])
            nums_ex = [int(re.match(r"^M(\d+)$", str(x["id"]), re.I).group(1)) for x in dados["moveis"] if re.match(r"^M(\d+)$", str(x["id"]), re.I)]
            prox_id = max(nums_ex + [0]) + 1
            base_m["id"] = f"M{prox_id:02d}"
            base_m["nome"] = f"{base_m['nome'][:28]} (Cópia)"
            base_m["cx"] = round(float(base_m["cx"]) + 0.40, 4)
            dados["moveis"].append(mmov_mod.normalizar_movel_dict(base_m, idx=prox_id))
            st.session_state.versao_editor_mov = st.session_state.get("versao_editor_mov", 0) + 1
            if callable(limpar_cache_fn):
                limpar_cache_fn()
            st.rerun()
        if ca_m3.button("🗑️ Remover Móvel", use_container_width=True, key="btn_del_mov"):
            dados["moveis"].pop(idx_mv_ac)
            st.session_state.versao_editor_mov = st.session_state.get("versao_editor_mov", 0) + 1
            if callable(limpar_cache_fn):
                limpar_cache_fn()
            st.rerun()

        st.divider()
        st.subheader("🖼️ Prévia Técnica de Marcenaria (Elevação Frontal + Modulação Interna)")
        cgm1, cgm2 = st.columns(2)
        mostrar_int_svg_mov = cgm1.checkbox("Mostrar modulação interna tracejada (portas fechadas)", value=True, key="chk_int_svg_mov")
        tema_esc_svg_mov = cgm2.toggle("Fundo Escuro nas Prévias", value=True, key="tog_tema_svg_mov")

        movs_vis_gal = [m for m in dados["moveis"] if m.get("ativo", True)]
        if movs_vis_gal:
            cards_mov_html = "".join(
                mmov_mod.gerar_svg_movel(
                    mv,
                    mostrar_interno_tracejado=mostrar_int_svg_mov,
                    largura_px=310,
                    altura_px=260,
                    tema_escuro=tema_esc_svg_mov,
                )
                for mv in movs_vis_gal
            )
            lin_mv = (len(movs_vis_gal) + 2) // 3
            alt_gal_mv = max(290, min(600, lin_mv * 275 + 20))
            components.html(
                "<div style='display:grid; grid-template-columns:repeat(auto-fill, minmax(300px, 1fr)); gap:10px; padding:4px;'>"
                + cards_mov_html
                + "</div>",
                height=alt_gal_mv,
                scrolling=True,
            )

        st.divider()
        st.subheader("📋 Quadro de Marcenaria & Prancha Executiva em DXF (1:1)")
        cols_mv, rows_mv, tot_mv = mmov_mod.montar_dados_quadro_moveis(dados["moveis"])
        st.dataframe(pd.DataFrame(rows_mv, columns=cols_mv), use_container_width=True, hide_index=True)

        cm_d1, cm_d2, cm_d3 = st.columns([1.6, 1.0, 1.0])
        inc_int_dxf_mov = cm_d1.checkbox("Incluir modulação interna tracejada no DXF", value=True, key="chk_int_dxf_mov")
        cols_dxf_mov = cm_d2.number_input("Colunas na Prancha", 1, 5, 2, 1, key="num_cols_dxf_mov")
        esc_dxf_mov = cm_d3.number_input("Escala DXF", 0.25, 5.0, 1.0, 0.25, key="num_esc_dxf_mov")
        if tot_mv > 0:
            dxf_mov_bytes = mmov_mod.exportar_detalhes_moveis_dxf(
                dados["moveis"],
                incluir_interno_tracejado=inc_int_dxf_mov,
                colunas=int(cols_dxf_mov),
                escala=esc_dxf_mov,
            )
            st.download_button(
                f"⬇️ Baixar Prancha de Marcenaria — {tot_mv} Móvel(is) (.DXF)",
                data=dxf_mov_bytes,
                file_name="DETALHAMENTO_MARCENARIA_MOVEIS.dxf",
                mime="application/dxf",
                type="primary",
                use_container_width=True,
            )
    else:
        st.info("Nenhum móvel cadastrado ainda. Use o painel **➕ Adicionar Novo Móvel Paramétrico** acima para começar.")
