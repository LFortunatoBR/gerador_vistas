"""
Aba: 🚜 Terraplanagem — Cálculo de Volumes de Corte e Aterro, Compensação Interna,
Empolamento, Compactação, Logística de Caminhões e Balanço Final (Compra de Aterro × Bota-Fora).
"""

import pandas as pd
import streamlit as st

from catalogos import catalogo_estrutural as cest
from motores import motor_elementos_especiais as mesp
from motores import motor_terraplanagem as mter


def renderizar_aba_terraplanagem(dados: dict, cfg: dict, limpar_cache_fn=None) -> None:
    dados.setdefault("terreno_platos", [])
    dados.setdefault("piscinas", [])
    tp = mter.garantir_cfg_terraplanagem(cfg)

    st.subheader("🚜 Terraplanagem — Volumes de Corte, Aterro, Bota-Fora & Compra de Terra")
    st.caption(
        "Calcule volumes exatos de **corte (escavação)** e **aterro compactado** combinando platôs, malha topográfica de cotas naturais, "
        "piscinas e fundações — com **empolamento**, **fator de compactação**, **compensação interna** e **diferença final (R$ e caminhões)** "
        "para decisão entre **compra de aterro** ou **bota-fora**."
    )

    try:
        from motores import motor_caderno_rcp_pdf as _mrcp_pdf_ter
    except Exception:
        _mrcp_pdf_ter = None

    etapa_ter_at = mter.etapa_terraplanagem_existe(dados, cfg)
    ct_e1, ct_e2, ct_e3 = st.columns([1.5, 0.85, 0.85])
    tp["etapa_ativa"] = ct_e1.checkbox(
        "📌 Incluir etapa Terraplanagem no Projeto / Caderno Executivo A3",
        value=bool(etapa_ter_at),
        key="ter_chk_etapa_ativa_proj",
    )

    t_pl, t_ml, t_bal = st.tabs([
        f"📐 Platôs, Piscinas & Fundações ({len(dados['terreno_platos'])})",
        "🗺️ Malha Topográfica (Cotas Naturais × Projeto)",
        "💰 Balanço Final, Compra de Aterro × Bota-Fora",
    ])

    # ---------------- SUB-ABA 1: PLATÔS ----------------
    with t_pl:
        c1, c2, c3, c4 = st.columns(4)
        solos_k = list(cest.CATALOGO_SOLOS.keys())
        tp["solo_terraplanagem"] = c1.selectbox("Solo para Fatores de Empolamento:", solos_k, index=solos_k.index(tp["solo_terraplanagem"]) if tp["solo_terraplanagem"] in solos_k else 1, key="ter_solo_sel")
        if c2.button("🔄 Aplicar Fatores do Solo", use_container_width=True, key="btn_ter_apply_solo"):
            sp_s = cest.CATALOGO_SOLOS[tp["solo_terraplanagem"]]
            tp["empolamento_pct"] = float(sp_s["empolamento_pct"])
            tp["compactacao_pct"] = float(sp_s["compactacao_pct"])
            st.rerun()
        tp["incluir_piscinas"] = c3.checkbox("Incluir Escavação de Piscinas", value=bool(tp["incluir_piscinas"]), key="ter_inc_pisc")
        tp["incluir_fundacoes"] = c4.checkbox("Incluir Escavação Fundações/Baldrames", value=bool(tp["incluir_fundacoes"]), key="ter_inc_fund")

        with st.expander("➕ Adicionar Novo Platô / Zona de Corte ou Aterro", expanded=True):
            a1, a2, a3, a4, a5, a6 = st.columns([1.2, 0.85, 0.85, 0.85, 0.85, 0.9])
            nm_p = a1.text_input("Nome da Zona / Platô:", value=f"Platô {len(dados['terreno_platos'])+1:02d}", key="ter_add_nm")
            lx_p = a2.number_input("Largura X (m)", 1.0, 200.0, 12.0, 0.5, key="ter_add_lx")
            ly_p = a3.number_input("Compr. Y (m)", 1.0, 200.0, 25.0, 0.5, key="ter_add_ly")
            zn_p = a4.number_input("Z Natural (m)", -20.0, 50.0, -0.40, 0.05, key="ter_add_zn")
            zp_p = a5.number_input("Z Projeto (m)", -20.0, 50.0, 0.00, 0.05, key="ter_add_zp")
            if a6.button("➕ Adicionar", type="primary", use_container_width=True, key="btn_ter_add_pl"):
                idx_n = len(dados["terreno_platos"]) + 1
                dados["terreno_platos"].append(mesp.normalizar_plato_terreno({
                    "id": f"TER{idx_n:02d}", "nome": nm_p, "largura_m": lx_p, "comprimento_m": ly_p,
                    "z_natural": zn_p, "z_projeto": zp_p,
                }, idx=idx_n))
                if limpar_cache_fn:
                    limpar_cache_fn()
                st.rerun()

        if dados["terreno_platos"]:
            df_tp = pd.DataFrame([mesp.normalizar_plato_terreno(dict(t), idx=i) for i, t in enumerate(dados["terreno_platos"], start=1)])
            ed_tp = st.data_editor(
                df_tp[["ativo", "id", "nome", "largura_m", "comprimento_m", "z_natural", "z_projeto"]],
                use_container_width=True, hide_index=True, key="ed_ter_platos_tab",
                column_config={
                    "ativo": st.column_config.CheckboxColumn("Ativo"),
                    "id": st.column_config.TextColumn("ID", disabled=True),
                    "nome": st.column_config.TextColumn("Zona / Platô"),
                    "largura_m": st.column_config.NumberColumn("Larg. X (m)", min_value=0.5, step=0.5, format="%.2f"),
                    "comprimento_m": st.column_config.NumberColumn("Compr. Y (m)", min_value=0.5, step=0.5, format="%.2f"),
                    "z_natural": st.column_config.NumberColumn("Z Natural (m)", step=0.05, format="%.2f"),
                    "z_projeto": st.column_config.NumberColumn("Z Projeto (m)", step=0.05, format="%.2f"),
                },
            )
            for i, row in ed_tp.iterrows():
                for col in ("ativo", "nome", "largura_m", "comprimento_m", "z_natural", "z_projeto"):
                    dados["terreno_platos"][i][col] = row[col]
                mesp.normalizar_plato_terreno(dados["terreno_platos"][i], idx=i + 1)

    # ---------------- SUB-ABA 2: MALHA TOPOGRÁFICA ----------------
    with t_ml:
        m1, m2, m3, m4 = st.columns([1.2, 0.9, 0.9, 0.9])
        tp["usar_malha_topografica"] = m1.checkbox("Ativar Malha Topográfica no Balanço de Volumes", value=bool(tp["usar_malha_topografica"]), key="ter_usar_malha")
        tp["malha_larg_x_m"] = m2.number_input("Largura Terreno X (m)", 2.0, 200.0, float(tp["malha_larg_x_m"]), 1.0, key="ter_mx")
        tp["malha_comp_y_m"] = m3.number_input("Compr. Terreno Y (m)", 2.0, 200.0, float(tp["malha_comp_y_m"]), 1.0, key="ter_my")
        tp["malha_cota_projeto_m"] = m4.number_input("Cota Final Projeto Z (m)", -20.0, 50.0, float(tp["malha_cota_projeto_m"]), 0.05, key="ter_mzp")

        st.markdown("**Edite as Cotas Naturais do Levantamento Topográfico (m) — Linhas = Fundo→Frente (Y) • Colunas = Esquerda→Direita (X):**")
        mat_raw = tp.get("malha_cotas_naturais") or [[0.0]*4 for _ in range(4)]
        df_grid = pd.DataFrame(mat_raw, columns=[f"X{i+1}" for i in range(len(mat_raw[0]))])
        ed_grid = st.data_editor(df_grid, use_container_width=True, key="ed_malha_topo_ter")
        tp["malha_cotas_naturais"] = [[float(v) for v in row] for row in ed_grid.fillna(0.0).values.tolist()]

    # ---------------- SUB-ABA 3: BALANÇO FINAL & CUSTOS ----------------
    bal = mter.calcular_balanco_terraplanagem(dados, cfg)
    if tp.get("etapa_ativa", False):
        ct_e2.download_button(
            "⬇️ Planta & Perfil Terraplanagem (.DXF)",
            data=mter.exportar_terraplanagem_dxf(dados, cfg, balanco=bal),
            file_name="TERRAPLANAGEM_CORTE_ATERRO.dxf", mime="application/dxf",
            use_container_width=True, key="dl_dxf_ter_topo",
        )
        if _mrcp_pdf_ter is not None and hasattr(_mrcp_pdf_ter, "gerar_pdf_a3_terraplanagem"):
            ct_e3.download_button(
                "📄 Prancha A3 Terraplanagem (.PDF)",
                data=_mrcp_pdf_ter.gerar_pdf_a3_terraplanagem(dados, cfg),
                file_name="PRANCHA_A3_TERRAPLANAGEM.pdf", mime="application/pdf",
                type="primary", use_container_width=True, key="dl_pdf_ter_topo",
            )

    with t_ml:
        fig_hm, fig_pf = mter.criar_figuras_terraplanagem_plotly(bal, tp)
        g1, g2 = st.columns(2)
        g1.plotly_chart(fig_hm, use_container_width=True)
        g2.plotly_chart(fig_pf, use_container_width=True)

    with t_bal:
        p1, p2, p3, p4 = st.columns(4)
        tp["empolamento_pct"] = p1.number_input("Empolamento Corte (%)", 0.0, 60.0, float(tp["empolamento_pct"]), 1.0, key="ter_emp")
        tp["compactacao_pct"] = p2.number_input("Contração / Compactação (%)", 0.0, 40.0, float(tp["compactacao_pct"]), 1.0, key="ter_comp")
        tp["capacidade_caminhao_m3"] = p3.number_input("Caminhão Basculante (m³)", 4.0, 24.0, float(tp["capacidade_caminhao_m3"]), 2.0, key="ter_cam")
        tp["vol_escavacao_fundacao_extra_m3"] = p4.number_input("Escav. Fundações Manual (0=Auto)", 0.0, 500.0, float(tp["vol_escavacao_fundacao_extra_m3"]), 1.0, key="ter_fex")

        r1, r2, r3, r4 = st.columns(4)
        tp["custo_corte_m3"] = r1.number_input("Custo Escavação (R$/m³)", 0.0, 300.0, float(tp["custo_corte_m3"]), 2.0, key="ter_cc")
        tp["custo_espalhamento_comp_m3"] = r2.number_input("Custo Compactação (R$/m³)", 0.0, 300.0, float(tp["custo_espalhamento_comp_m3"]), 2.0, key="ter_cp")
        tp["custo_bota_fora_m3"] = r3.number_input("Custo Bota-Fora (R$/m³)", 0.0, 400.0, float(tp["custo_bota_fora_m3"]), 5.0, key="ter_cbf")
        tp["custo_compra_aterro_m3"] = r4.number_input("Compra de Aterro (R$/m³)", 0.0, 400.0, float(tp["custo_compra_aterro_m3"]), 5.0, key="ter_cca")

        bal = mter.calcular_balanco_terraplanagem(dados, cfg)

        if bal["bota_fora_empolado_m3"] > 0.2:
            st.warning(bal["veredicto"])
        elif bal["compra_aterro_solto_m3"] > 0.2:
            st.info(bal["veredicto"])
        else:
            st.success(bal["veredicto"])

        k1, k2, k3, k4, k5 = st.columns(5)
        k1.metric("Volume Total Corte", f"{bal['corte_banco_m3']:.1f} m³")
        k2.metric("Volume Total Aterro", f"{bal['aterro_compactado_m3']:.1f} m³")
        k3.metric("Compensação Interna", f"{bal['reaproveitamento_m3']:.1f} m³")
        if bal["bota_fora_empolado_m3"] >= bal["compra_aterro_solto_m3"]:
            k4.metric("Bota-Fora Empolado", f"{bal['bota_fora_empolado_m3']:.1f} m³ ({bal['caminhoes_bota_fora']} cam.)")
        else:
            k4.metric("Compra Aterro Solto", f"{bal['compra_aterro_solto_m3']:.1f} m³ ({bal['caminhoes_compra']} cam.)")
        k5.metric("Custo Total Estimado", f"R$ {bal['custo_total_rs']:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))

        if bal["linhas"]:
            st.markdown("**📋 Memória Detalhada de Corte e Aterro por Elemento:**")
            df_l = pd.DataFrame(bal["linhas"])
            st.dataframe(df_l, use_container_width=True, hide_index=True)

        df_fin = pd.DataFrame([
            {"Serviço": "Escavação / Corte no Banco", "Volume (m³)": bal["corte_banco_m3"], "Unitário (R$/m³)": tp["custo_corte_m3"], "Subtotal (R$)": bal["custo_corte_rs"]},
            {"Serviço": "Espalhamento & Compactação de Aterro", "Volume (m³)": bal["aterro_compactado_m3"], "Unitário (R$/m³)": tp["custo_espalhamento_comp_m3"], "Subtotal (R$)": bal["custo_compactacao_rs"]},
            {"Serviço": f"Bota-Fora Empolado ({bal['caminhoes_bota_fora']} viagens)", "Volume (m³)": bal["bota_fora_empolado_m3"], "Unitário (R$/m³)": tp["custo_bota_fora_m3"], "Subtotal (R$)": bal["custo_bota_fora_rs"]},
            {"Serviço": f"Compra de Aterro Posto em Obra ({bal['caminhoes_compra']} viagens)", "Volume (m³)": bal["compra_aterro_solto_m3"], "Unitário (R$/m³)": tp["custo_compra_aterro_m3"], "Subtotal (R$)": bal["custo_compra_aterro_rs"]},
        ])
        st.markdown("**💰 Resumo Financeiro Final (Corte vs. Aterro × Bota-Fora / Compra):**")
        st.dataframe(df_fin, use_container_width=True, hide_index=True)
        st.download_button(
            "⬇️ Exportar Balanço de Terraplanagem (.CSV)",
            data=df_fin.to_csv(index=False, sep=";").encode("utf-8-sig"),
            file_name="BALANCO_TERRAPLANAGEM_CORTE_ATERRO.csv", mime="text/csv",
        )
