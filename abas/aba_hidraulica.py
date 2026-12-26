"""
Aba Modular: Hidrossanitário Completo (AF, AQ, ESG e AP — NBR 5626 / 8160 / 10844).

Mesmo padrão arquitetônico e visual da aba Elétrica & NBR 5410:
- Sub-aba 1: Reservatório, Nós (Colunas, Aquecedor, Caixas) & Parâmetros Normativos
- Sub-aba 2: Pontos Hidrossanitários (Peças Sanitárias & Ligações AF/AQ/ESG/AP)
- Sub-aba 3: Planta Hidrossanitária 2D (Plotly) & Esquema Vertical Técnico (SVG)
- Sub-aba 4: Dimensionamento (AF / AQ / ESG / AP) & Lista de Tubos/Materiais
- Sub-aba 5: Checagem Normativa (NBR 5626 / 8160 / 10844) & Exportação DXF 1:1
"""

import pandas as pd
import streamlit as st

from catalogos import catalogo_hidraulica as chidro
from motores import motor_hidraulica as mhidro


def renderizar_aba_hidraulica(
    dados: dict,
    cfg: dict,
    limpar_cache_fn=None,
) -> None:
    st.subheader("💧 Hidrossanitário Completo (AF, AQ, ESG e AP — NBR 5626 / 8160 / 10844)")

    ch = mhidro.obter_cfg_hidraulica(cfg)
    nos, pts = mhidro.garantir_estrutura_hidraulica(dados, cfg)
    analise = mhidro.analisar_sistema_hidrossanitario(dados, cfg)
    rm = analise["resumo"]

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Reservatório Rec.", f"{rm['vol_reservatorio_rec_l']:,} L".replace(",", "."), f"Mín: {rm['vol_reservatorio_min_l']:.0f} L")
    k2.metric("Pontos AF / AQ", f"{rm['qtd_af']} / {rm['qtd_aq']}")
    k3.metric("Pontos ESG / AP", f"{rm['qtd_esg']} / {rm['qtd_ap']}")
    k4.metric("Tubos Estimados", f"{rm['metros_tubos_total']:.1f} m", f"AP: {rm['vazao_ap_total_lmin']:.0f} L/min")
    k5.metric("Custo Est. Hidráulica", f"R$ {rm['custo_hidraulica']:,.2f}")

    sub_infra, sub_pts, sub_vis, sub_dim, sub_chk = st.tabs(
        [
            f"🏗️ Reservatório, Colunas & Caixas ({len(nos)})",
            f"🚿 Peças & Pontos ({len(pts)})",
            "📐 Planta 2D & Esquema Vertical",
            "📊 Dimensionamento (AF/AQ/ESG/AP) & Tubos",
            "✅ Checagem NBR & Exportar DXF",
        ]
    )

    nomes_ambs = [""] + [a["nome"] for a in dados.get("ambientes", [])]
    z_piso = float(cfg.get("nivel_piso_base", 0.0))
    z_laje = float(cfg.get("nivel_laje_sup", 2.90))
    esp_ls = float(cfg.get("espessura_laje_sup", 0.12)) if cfg.get("tem_laje_sup", True) else 0.0
    z_topo = z_laje + esp_ls

    # ==========================================================================
    # SUB-ABA 1: PARÂMETROS GLOBAIS + RESERVATÓRIO, COLUNAS E CAIXAS
    # ==========================================================================
    with sub_infra:
        c1, c2, c3, c4 = st.columns([0.85, 0.95, 0.85, 1.35])
        ch["num_moradores"] = c1.number_input("Moradores", 1, 30, int(ch.get("num_moradores", 4)), 1, key="hid_moradores")
        ch["consumo_per_capita_l_dia"] = c2.number_input("Consumo (L/hab·dia)", 80, 400, int(ch.get("consumo_per_capita_l_dia", 150)), 10, key="hid_percap")
        ch["dias_reserva"] = c3.number_input("Reserva (dias)", 1.0, 5.0, float(ch.get("dias_reserva", 2.0)), 0.5, key="hid_diasres")
        idx_aq = chidro.OPCOES_SISTEMA_AQUECIMENTO.index(ch["sistema_aquecimento"]) if ch.get("sistema_aquecimento") in chidro.OPCOES_SISTEMA_AQUECIMENTO else 0
        ch["sistema_aquecimento"] = c4.selectbox("Sistema de Água Quente (AQ)", chidro.OPCOES_SISTEMA_AQUECIMENTO, index=idx_aq, key="hid_sys_aq")

        c5, c6, c7, c8 = st.columns([1.15, 0.95, 0.95, 1.15])
        idx_maq = chidro.OPCOES_MATERIAL_AQ.index(ch["material_aq"]) if ch.get("material_aq") in chidro.OPCOES_MATERIAL_AQ else 0
        ch["material_aq"] = c5.selectbox("Tubulação AQ", chidro.OPCOES_MATERIAL_AQ, index=idx_maq, key="hid_mat_aq")
        ch["intensidade_chuva_mm_h"] = c6.number_input("Chuva NBR 10844 (mm/h)", 60.0, 300.0, float(ch.get("intensidade_chuva_mm_h", 150.0)), 10.0, key="hid_chuva")
        ch["altura_barrilete_sobre_laje_m"] = c7.number_input("Barrilete s/ Laje (m)", 0.20, 2.50, float(ch.get("altura_barrilete_sobre_laje_m", 0.55)), 0.05, key="hid_barril")
        ch["incluir_no_orcamento_global"] = c8.checkbox("Somar no Orçamento Consolidado", value=bool(ch.get("incluir_no_orcamento_global", True)), key="hid_inc_orc")

        ba1, ba2 = st.columns([1.3, 1.3])
        if ba1.button("✨ Sugerir Kit Hidrossanitário Automático (pelos Ambientes & Telhados)", type="primary", use_container_width=True, key="btn_sug_kit_hidro"):
            msg_s = mhidro.sugerir_kit_hidrossanitario_automatico(dados, cfg)
            st.session_state["versao_editor_hidro"] = st.session_state.get("versao_editor_hidro", 0) + 1
            if limpar_cache_fn:
                limpar_cache_fn()
            st.toast(msg_s, icon="💧")
            st.rerun()

        with ba2.popover("➕ Adicionar Novo Nó / Coluna / Caixa", use_container_width=True):
            t_novo = st.selectbox("Tipo de Nó:", chidro.OPCOES_TIPO_NO_HIDRO, key="pop_hid_no_tipo")
            amb_novo = st.selectbox("Ambiente:", nomes_ambs, key="pop_hid_no_amb")
            b = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]
            px_def, py_def = 0.5 * (float(b[0]) + float(b[2])), 0.5 * (float(b[1]) + float(b[3]))
            if amb_novo:
                a_o = next((a for a in dados.get("ambientes", []) if a["nome"] == amb_novo), None)
                if a_o:
                    px_def, py_def = float(a_o["cx"]), float(a_o["cy"])
            if st.button("Adicionar Nó Agora", type="primary", use_container_width=True, key="btn_add_no_hid"):
                n_idx = sum(1 for x in dados["hidro_nos"] if x["tipo"] == t_novo) + 1
                dados["hidro_nos"].append(
                    mhidro.criar_no_hidro(t_novo, idx=n_idx, cx=px_def, cy=py_def, ambiente=amb_novo, z_laje_sup=z_topo, z_piso_base=z_piso)
                )
                st.session_state["versao_editor_hidro"] = st.session_state.get("versao_editor_hidro", 0) + 1
                if limpar_cache_fn:
                    limpar_cache_fn()
                st.rerun()

        st.markdown("**Tabela de Nós de Infraestrutura (também editáveis por clique direto no 3D — marcador `HDN:`):**")
        ids_nos = [""] + [n["id"] for n in nos]
        df_nos = pd.DataFrame(
            [
                {
                    "ativo": bool(n["ativo"]),
                    "id": n["id"],
                    "tipo": n["tipo"],
                    "nome": n["nome"],
                    "sistema": n["sistema"],
                    "pai_id": n.get("pai_id", ""),
                    "ambiente": n.get("ambiente", ""),
                    "cx": float(n["cx"]),
                    "cy": float(n["cy"]),
                    "z_inst": float(n["z_inst"]),
                    "rotacao_graus": float(n.get("rotacao_graus", 0.0)),
                    "volume_l": int(n.get("volume_l", 0)),
                }
                for n in nos
            ]
        )
        ed_nos = st.data_editor(
            df_nos,
            use_container_width=True,
            hide_index=True,
            key=f"ed_hidro_nos_v{st.session_state.get('versao_editor_hidro', 0)}",
            column_config={
                "ativo": st.column_config.CheckboxColumn("Ativo"),
                "id": st.column_config.TextColumn("ID", disabled=True),
                "tipo": st.column_config.SelectboxColumn("Tipo", options=chidro.OPCOES_TIPO_NO_HIDRO),
                "nome": st.column_config.TextColumn("Descrição"),
                "sistema": st.column_config.TextColumn("Rede", disabled=True),
                "pai_id": st.column_config.SelectboxColumn("Ligado a", options=ids_nos),
                "ambiente": st.column_config.TextColumn("Ambiente"),
                "cx": st.column_config.NumberColumn("X (m)", step=0.05, format="%.3f"),
                "cy": st.column_config.NumberColumn("Y (m)", step=0.05, format="%.3f"),
                "z_inst": st.column_config.NumberColumn("Cota Z (m)", step=0.05, format="%.2f"),
                "rotacao_graus": st.column_config.NumberColumn("Rot. Z (°)", min_value=0.0, max_value=360.0, step=15.0, format="%.0f"),
                "volume_l": st.column_config.NumberColumn("Vol. (L)", min_value=0, max_value=50000, step=500),
            },
        )
        for i, row in ed_nos.iterrows():
            ni = dados["hidro_nos"][i]
            for col in ("ativo", "tipo", "nome", "pai_id", "ambiente", "cx", "cy", "z_inst", "rotacao_graus", "volume_l"):
                ni[col] = row[col]
            mhidro.normalizar_no_hidro(ni, idx=i + 1)

    # ==========================================================================
    # SUB-ABA 2: PONTOS HIDROSSANITÁRIOS (PEÇAS SANITÁRIAS & LIGAÇÕES)
    # ==========================================================================
    with sub_pts:
        with st.expander("➕ Inserir Novo Ponto / Peça Sanitária Manualmente", expanded=False):
            p1, p2, p3, p4 = st.columns([1.4, 1.1, 0.7, 0.7])
            pc_nova = p1.selectbox("Peça Sanitária / Ponto:", chidro.OPCOES_PECAS_HIDRO, key="add_hid_peca")
            amb_p_n = p2.selectbox("Ambiente:", nomes_ambs, key="add_hid_amb")
            b = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]
            cx_d, cy_d = 0.5 * (float(b[0]) + float(b[2])), 0.5 * (float(b[1]) + float(b[3]))
            if amb_p_n:
                ao = next((a for a in dados.get("ambientes", []) if a["nome"] == amb_p_n), None)
                if ao:
                    cx_d, cy_d = float(ao["cx"]), float(ao["cy"])
            x_n = p3.number_input("X (m)", value=float(round(cx_d, 2)), step=0.10, key="add_hid_x")
            y_n = p4.number_input("Y (m)", value=float(round(cy_d, 2)), step=0.10, key="add_hid_y")
            if st.button("➕ Adicionar Ponto Hidrossanitário", type="primary", key="btn_add_ponto_hid"):
                prox_i = len(dados["hidro_pontos"]) + 1
                dados["hidro_pontos"].append(mhidro.criar_ponto_hidro(pc_nova, idx=prox_i, cx=x_n, cy=y_n, ambiente=amb_p_n))
                st.session_state["versao_editor_hidro"] = st.session_state.get("versao_editor_hidro", 0) + 1
                if limpar_cache_fn:
                    limpar_cache_fn()
                st.rerun()

        if pts:
            cols_af_opts = [""] + [n["id"] for n in nos if n["tipo"] in ("COLUNA_AF", "RESERVATORIO")]
            cols_aq_opts = [""] + [n["id"] for n in nos if n["tipo"] in ("AQUECEDOR", "COLUNA_AQ")]
            dest_esg_opts = [""] + [n["id"] for n in nos if n["tipo"] in ("CAIXA_GORDURA", "CAIXA_INSPECAO", "REDE_PUBLICA")]
            dest_ap_opts = [""] + [n["id"] for n in nos if n["tipo"] in ("CAIXA_PLUVIAL", "REDE_PUBLICA")]

            df_pts = pd.DataFrame(
                [
                    {
                        "ativo": bool(p["ativo"]),
                        "id": p["id"],
                        "ambiente": p.get("ambiente", ""),
                        "peca": p["peca"],
                        "usa_af": bool(p["usa_af"]),
                        "usa_aq": bool(p["usa_aq"]),
                        "usa_esg": bool(p["usa_esg"]),
                        "usa_ap": bool(p["usa_ap"]),
                        "coluna_af": p.get("coluna_af", ""),
                        "coluna_aq": p.get("coluna_aq", ""),
                        "destino_esg": p.get("destino_esg", ""),
                        "destino_ap": p.get("destino_ap", ""),
                        "cx": float(p["cx"]),
                        "cy": float(p["cy"]),
                        "altura_m": float(p["altura_m"]),
                        "rotacao_graus": float(p.get("rotacao_graus", 0.0)),
                    }
                    for p in pts
                ]
            )
            ed_pts = st.data_editor(
                df_pts,
                use_container_width=True,
                hide_index=True,
                key=f"ed_hidro_pts_v{st.session_state.get('versao_editor_hidro', 0)}",
                column_config={
                    "ativo": st.column_config.CheckboxColumn("Ativo"),
                    "id": st.column_config.TextColumn("ID", disabled=True),
                    "ambiente": st.column_config.TextColumn("Ambiente"),
                    "peca": st.column_config.SelectboxColumn("Peça / Ponto", options=chidro.OPCOES_PECAS_HIDRO),
                    "usa_af": st.column_config.CheckboxColumn("AF"),
                    "usa_aq": st.column_config.CheckboxColumn("AQ"),
                    "usa_esg": st.column_config.CheckboxColumn("ESG"),
                    "usa_ap": st.column_config.CheckboxColumn("AP"),
                    "coluna_af": st.column_config.SelectboxColumn("Col. AF", options=cols_af_opts),
                    "coluna_aq": st.column_config.SelectboxColumn("Col. AQ", options=cols_aq_opts),
                    "destino_esg": st.column_config.SelectboxColumn("Cx. ESG", options=dest_esg_opts),
                    "destino_ap": st.column_config.SelectboxColumn("Cx. AP", options=dest_ap_opts),
                    "cx": st.column_config.NumberColumn("X (m)", step=0.05, format="%.3f"),
                    "cy": st.column_config.NumberColumn("Y (m)", step=0.05, format="%.3f"),
                    "altura_m": st.column_config.NumberColumn("H (m)", min_value=0.0, max_value=3.5, step=0.05, format="%.2f"),
                    "rotacao_graus": st.column_config.NumberColumn("Rot. Z (°)", min_value=0.0, max_value=360.0, step=15.0, format="%.0f"),
                },
            )
            for i, row in ed_pts.iterrows():
                pi = dados["hidro_pontos"][i]
                for col in ("ativo", "ambiente", "peca", "usa_af", "usa_aq", "usa_esg", "usa_ap", "coluna_af", "coluna_aq", "destino_esg", "destino_ap", "cx", "cy", "altura_m", "rotacao_graus"):
                    pi[col] = row[col]
                mhidro.normalizar_ponto_hidro(pi, idx=i + 1)
        else:
            st.info("Nenhum ponto hidrossanitário cadastrado ainda. Clique em **✨ Sugerir Kit Hidrossanitário Automático** na primeira sub-aba ou adicione manualmente acima.")

    # ==========================================================================
    # SUB-ABA 3: PLANTA HIDROSSANITÁRIA 2D + ESQUEMA VERTICAL SVG
    # ==========================================================================
    with sub_vis:
        t1, t2, t3, t4 = st.columns(4)
        m_af = t1.toggle("🔵 Água Fria (AF)", value=True, key="tog_h2d_af")
        m_aq = t2.toggle("🔴 Água Quente (AQ)", value=True, key="tog_h2d_aq")
        m_esg = t3.toggle("🟤 Esgoto (ESG)", value=True, key="tog_h2d_esg")
        m_ap = t4.toggle("🟢 Pluvial (AP)", value=True, key="tog_h2d_ap")

        analise_vis = mhidro.analisar_sistema_hidrossanitario(dados, cfg)
        st.plotly_chart(
            mhidro.criar_figura_planta_hidraulica_2d(dados, analise_vis, m_af, m_aq, m_esg, m_ap),
            use_container_width=True,
        )
        st.markdown("**Esquema Vertical Técnico (Reservatório → Barrilete → Colunas → Caixas):**")
        st.markdown(mhidro.gerar_svg_esquema_vertical_hidro(analise_vis, cfg), unsafe_allow_html=True)

    # ==========================================================================
    # SUB-ABA 4: DIMENSIONAMENTO DETALHADO (AF / AQ / ESG / AP) & LISTA DE TUBOS
    # ==========================================================================
    with sub_dim:
        analise_d = mhidro.analisar_sistema_hidrossanitario(dados, cfg)
        st.markdown("**🔵 Tabela 1 — Água Fria (AF — NBR 5626):**")
        if analise_d["tabela_af"]:
            st.dataframe(pd.DataFrame(analise_d["tabela_af"]), use_container_width=True, hide_index=True)
        else:
            st.caption("Sem pontos de Água Fria ativos.")

        st.markdown("**🔴 Tabela 2 — Água Quente (AQ — NBR 5626):**")
        if analise_d["tabela_aq"]:
            st.dataframe(pd.DataFrame(analise_d["tabela_aq"]), use_container_width=True, hide_index=True)
        else:
            st.caption("Sem ramais de Água Quente ativos.")

        st.markdown("**🟤 Tabela 3 — Esgoto Sanitário (ESG — NBR 8160):**")
        if analise_d["tabela_esg"]:
            st.dataframe(pd.DataFrame(analise_d["tabela_esg"]), use_container_width=True, hide_index=True)
        else:
            st.caption("Sem ramais de Esgoto ativos.")

        st.markdown("**🟢 Tabela 4 — Águas Pluviais (AP — NBR 10844):**")
        if analise_d["tabela_ap"]:
            st.dataframe(pd.DataFrame(analise_d["tabela_ap"]), use_container_width=True, hide_index=True)
        else:
            st.caption("Sem condutores pluviais ativos.")

        st.divider()
        st.markdown("**🧾 Lista Consolidada de Tubos, Conexões, Registros, Reservatório e Caixas (Integrada ao Orçamento):**")
        if analise_d["insumos_orcamento"]:
            st.dataframe(
                pd.DataFrame(analise_d["insumos_orcamento"]),
                use_container_width=True,
                hide_index=True,
                column_config={
                    "disciplina": "Rede",
                    "material": "Material",
                    "dimensao_emb": "Embalagem / DN",
                    "unidade": "Un.",
                    "qtd_base": st.column_config.NumberColumn("Calc.", format="%.2f"),
                    "qtd_comprar": st.column_config.NumberColumn("Comprar", format="%.2f"),
                    "preco_unit": st.column_config.NumberColumn("Preço Unit.", format="R$ %.2f"),
                    "subtotal": st.column_config.NumberColumn("Subtotal", format="R$ %.2f"),
                    "obs": "Observação",
                },
            )

    # ==========================================================================
    # SUB-ABA 5: CHECAGEM NORMATIVA & EXPORTAÇÃO DXF 1:1
    # ==========================================================================
    with sub_chk:
        analise_c = mhidro.analisar_sistema_hidrossanitario(dados, cfg)
        st.markdown("**✅ Auditoria Normativa Automatizada (ABNT NBR 5626 / NBR 8160 / NBR 10844):**")
        st.dataframe(
            pd.DataFrame(analise_c["checagem_normas"]),
            use_container_width=True,
            hide_index=True,
            column_config={
                "verificacao": "Critério Verificado",
                "norma": "Referência Normativa",
                "status": "Situação",
                "detalhe": "Diagnóstico",
            },
        )
        st.download_button(
            "⬇️ Baixar Planta Hidrossanitária + Lista de Materiais em DXF 1:1 (.DXF)",
            data=mhidro.exportar_hidraulica_dxf(dados, analise_c),
            file_name="PROJETO_HIDROSSANITARIO_AF_AQ_ESG_AP.dxf",
            mime="application/dxf",
            type="primary",
            use_container_width=True,
        )
