"""
Aba: 🏗️ Fundação & Estrutura (Concreto Armado NBR 6118 • Aço NBR 8800 • Madeira NBR 7190 • Fundações NBR 6122 • Vento NBR 6123).
Permite selecionar o solo, geografia/ventos, uso da obra e escolher entre Concreto Armado, Aço, Madeira
ou Sistema Híbrido (mesclando os 3 materiais por Lajes, Vigas e Pilares), verificando ruptura, cisalhamento,
flecha ("barriga de viga"), flambagem de pilares, panos de laje e gerando Checklist de Conformidade!
"""

import pandas as pd
import streamlit as st

from catalogos import catalogo_estrutural as cest
from motores import motor_estrutura_fundacao as mest


def renderizar_aba_fundacao_estrutura(dados: dict, cfg: dict, limpar_cache_fn=None) -> None:
    est = mest.garantir_cfg_estrutural(cfg)

    st.subheader("🏗️ Fundação & Estrutura — Pré-Dimensionamento, Verificações Normativas & Checklist")
    st.caption(
        "Avaliação preliminar automatizada com base nos **pilares, vigas, paredes, ambientes, telhados e pavimentos** do projeto "
        "(ABNT **NBR 6118**, **NBR 6120**, **NBR 6122**, **NBR 6123**, **NBR 8800** e **NBR 7190**). "
        "⚠️ *Pré-dimensionamento de apoio ao projeto arquitetônico/BIM — a execução exige laudo SPT e ART/RRT de engenheiro calculista.*"
    )

    # Barra superior de seleção rápida do Sistema Estrutural (Único ou Híbrido!)
    try:
        from motores import motor_caderno_rcp_pdf as _mrcp_pdf_est
    except Exception:
        _mrcp_pdf_est = None

    etapa_est_at = mest.etapa_estrutura_existe(dados, cfg)
    c_et1, c_et2, c_et3 = st.columns([1.5, 0.85, 0.85])
    est["etapa_ativa"] = c_et1.checkbox(
        "📌 Incluir etapa Fundação & Estrutura no Projeto / Caderno Executivo A3",
        value=bool(etapa_est_at),
        key="est_chk_etapa_ativa_proj",
    )

    with st.container(border=True):
        m1, m2, m3, m4 = st.columns([1.3, 1.0, 1.0, 1.0])
        op_modos = ["Concreto Armado", "Aço (Metálica)", "Madeira", "Misto / Híbrido"]
        idx_m = op_modos.index(est["modo_sistema"]) if est.get("modo_sistema") in op_modos else 0
        est["modo_sistema"] = m1.selectbox("🏛️ Sistema Estrutural do Projeto:", op_modos, index=idx_m, key="est_modo_sis")
        op_mat_3 = ["Concreto Armado", "Aço", "Madeira"]
        if est["modo_sistema"] == "Misto / Híbrido":
            est["mat_lajes"] = m2.selectbox("Material das Lajes:", op_mat_3, index=op_mat_3.index(est["mat_lajes"]) if est.get("mat_lajes") in op_mat_3 else 0, key="est_mlaj")
            est["mat_vigas"] = m3.selectbox("Material das Vigas:", op_mat_3, index=op_mat_3.index(est["mat_vigas"]) if est.get("mat_vigas") in op_mat_3 else 1, key="est_mvig")
            est["mat_pilares"] = m4.selectbox("Material dos Pilares:", op_mat_3, index=op_mat_3.index(est["mat_pilares"]) if est.get("mat_pilares") in op_mat_3 else 0, key="est_mpil")
        else:
            ml, mv, mp = mest._materiais_efetivos(est)
            m2.metric("Lajes", ml)
            m3.metric("Vigas", mv)
            m4.metric("Pilares", mp)

    t_solo, t_conc, t_aco, t_mad, t_chk = st.tabs([
        "🌍 Solo, Ventos & Fundações (NBR 6122/6123)",
        "🧱 Concreto Armado (NBR 6118)",
        "🔩 Aço / Metálica (NBR 8800)",
        "🪵 Madeira (NBR 7190)",
        "✅ Checklist Normativo & Resumo Geral",
    ])

    # ---------------- SUB-ABA 1: SOLO, GEOGRAFIA, VENTOS & FUNDAÇÕES ----------------
    with t_solo:
        cs1, cs2, cs3 = st.columns([1.45, 0.75, 0.80])
        solos_k = list(cest.CATALOGO_SOLOS.keys())
        est["solo"] = cs1.selectbox("Tipo de Solo predominante (NBR 6122):", solos_k, index=solos_k.index(est["solo"]) if est["solo"] in solos_k else 1, key="est_solo_sel")
        est["spt_manual"] = cs2.number_input("N_SPT (0 = Típico do solo)", 0, 60, int(est.get("spt_manual", 0)), 1, key="est_spt_m")
        est["lencol_freatico_m"] = cs3.number_input("Lençol Freático NA (m)", 0.2, 25.0, float(est.get("lencol_freatico_m", 3.5)), 0.5, key="est_na_m")

        cg1, cg2, cg3, cg4 = st.columns([1.3, 1.2, 0.7, 1.0])
        ufs_k = list(cest.CATALOGO_VENTO_UF.keys())
        est["localizacao_uf"] = cg1.selectbox("Localização / Vento V0 (NBR 6123):", ufs_k, index=ufs_k.index(est["localizacao_uf"]) if est["localizacao_uf"] in ufs_k else 0, key="est_uf_sel")
        rugs_k = list(cest.CATEGORIAS_RUGOSIDADE_NBR6123.keys())
        est["rugosidade_vento"] = cg2.selectbox("Rugosidade do Terreno (S2):", rugs_k, index=rugs_k.index(est["rugosidade_vento"]) if est["rugosidade_vento"] in rugs_k else 2, key="est_rug_sel")
        est["fator_topografico_s1"] = cg3.number_input("Topografia S1", 0.90, 1.30, float(est.get("fator_topografico_s1", 1.0)), 0.05, key="est_s1")
        caas_k = list(cest.CLASSES_AGRESSIVIDADE_NBR6118.keys())
        est["caa"] = cg4.selectbox("Agressividade Ambiental (CAA):", caas_k, index=caas_k.index(est["caa"]) if est["caa"] in caas_k else 2, key="est_caa_sel")

        cu1, cu2, cu3, cu4 = st.columns([1.2, 1.2, 0.75, 1.15])
        usos_k = list(cest.USOS_OBRA_NBR6120.keys())
        est["uso_obra"] = cu1.selectbox("Uso da Edificação (NBR 6120):", usos_k, index=usos_k.index(est["uso_obra"]) if est["uso_obra"] in usos_k else 0, key="est_uso_sel")
        alvs_k = list(cest.CATALOGO_ALVENARIAS.keys())
        est["alvenaria_tipo"] = cu2.selectbox("Tijolo / Alvenaria de Vedação:", alvs_k, index=alvs_k.index(est["alvenaria_tipo"]) if est["alvenaria_tipo"] in alvs_k else 1, key="est_alv_sel")
        est["num_pavimentos_calc"] = cu3.number_input("Nº Pavimentos (0=Auto)", 0, 20, int(est.get("num_pavimentos_calc", 0)), 1, key="est_npav")
        op_fund = ["Automático (Recomendado pelo Solo)", "Sapata Isolada", "Radier Armado", "Estaca Escavada (Broca)", "Estaca Hélice Contínua", "Estaca Raiz", "Estaca Pré-Moldada"]
        est["tipo_fundacao_escolha"] = cu4.selectbox("Tipo de Fundação:", op_fund, index=op_fund.index(est["tipo_fundacao_escolha"]) if est.get("tipo_fundacao_escolha") in op_fund else 0, key="est_fund_sel")

        solo_info = cest.CATALOGO_SOLOS[est["solo"]]
        st.info(f"**Diagnóstico Geotécnico:** {solo_info['fundacao_rec']} • *{solo_info['obs']}*")

    # ---------------- SUB-ABA 2: CONCRETO ARMADO (NBR 6118) ----------------
    with t_conc:
        cc1, cc2, cc3, cc4 = st.columns(4)
        concs_k = list(cest.CATALOGO_CONCRETOS.keys())
        est["concreto_classe"] = cc1.selectbox("Classe de Concreto (fck):", concs_k, index=concs_k.index(est["concreto_classe"]) if est["concreto_classe"] in concs_k else 2, key="est_conc_cls")
        lajs_k = list(cest.CATALOGO_LAJES_VIGOTAS.keys())
        est["laje_sistema"] = cc2.selectbox("Sistema de Laje / Vigotas:", lajs_k, index=lajs_k.index(est["laje_sistema"]) if est["laje_sistema"] in lajs_k else 1, key="est_laj_sis")
        ferr_k = list(cest.CATALOGO_FERRAGENS.keys())
        est["barra_long_viga"] = cc3.selectbox("Ferragem Longit. Vigas:", ferr_k, index=ferr_k.index(est["barra_long_viga"]) if est["barra_long_viga"] in ferr_k else 5, key="est_fv_sel")
        est["barra_pilar"] = cc4.selectbox("Ferragem Longit. Pilares:", ferr_k, index=ferr_k.index(est["barra_pilar"]) if est["barra_pilar"] in ferr_k else 4, key="est_fp_sel")

        with st.expander("📚 Base de Dados: Concretos, Ferragens CA-50/CA-60, Tijolos e Vigotas", expanded=False):
            b1, b2 = st.columns(2)
            b1.markdown("**Concretos (NBR 6118 / NBR 8953):**")
            b1.dataframe(pd.DataFrame([{"Classe": k, **v} for k, v in cest.CATALOGO_CONCRETOS.items()]), use_container_width=True, hide_index=True)
            b2.markdown("**Ferragens (NBR 7480):**")
            b2.dataframe(pd.DataFrame([{"Bitola": k, **v} for k, v in cest.CATALOGO_FERRAGENS.items()]), use_container_width=True, hide_index=True)
            b3, b4 = st.columns(2)
            b3.markdown("**Alvenarias / Tijolos (NBR 6120):**")
            b3.dataframe(pd.DataFrame([{"Alvenaria": k, **v} for k, v in cest.CATALOGO_ALVENARIAS.items()]), use_container_width=True, hide_index=True)
            b4.markdown("**Lajes e Vigotas (NBR 14859):**")
            b4.dataframe(pd.DataFrame([{"Sistema": k, **v} for k, v in cest.CATALOGO_LAJES_VIGOTAS.items()]), use_container_width=True, hide_index=True)

    # ---------------- SUB-ABA 3: AÇO / ESTRUTURA METÁLICA (NBR 8800) ----------------
    with t_aco:
        ca1, ca2, ca3 = st.columns(3)
        acos_k = list(cest.CATALOGO_ACOS_GRAUS.keys())
        est["aco_grau"] = ca1.selectbox("Tipo / Grau do Aço Estrutural:", acos_k, index=acos_k.index(est["aco_grau"]) if est["aco_grau"] in acos_k else 1, key="est_aco_gr")
        perfs_k = list(cest.CATALOGO_PERFIS_ACO.keys())
        est["perfil_viga_aco"] = ca2.selectbox("Perfil Metálico das Vigas:", perfs_k, index=perfs_k.index(est["perfil_viga_aco"]) if est["perfil_viga_aco"] in perfs_k else 4, key="est_pv_aco")
        est["perfil_pilar_aco"] = ca3.selectbox("Perfil Metálico dos Pilares:", perfs_k, index=perfs_k.index(est["perfil_pilar_aco"]) if est["perfil_pilar_aco"] in perfs_k else 2, key="est_pp_aco")
        st.caption("Selecione **'Aço (Metálica)'** ou **'Misto / Híbrido'** no topo para aplicar estes perfis às verificações do projeto inteiro.")
        with st.expander("📚 Catálogo de Aços Estruturais & Perfis Gerdau W / Tubulares (NBR 8800)", expanded=True):
            st.dataframe(pd.DataFrame([{"Grau de Aço": k, **v} for k, v in cest.CATALOGO_ACOS_GRAUS.items()]), use_container_width=True, hide_index=True)
            st.dataframe(pd.DataFrame([{"Perfil": k, **v} for k, v in cest.CATALOGO_PERFIS_ACO.items()]), use_container_width=True, hide_index=True)

    # ---------------- SUB-ABA 4: MADEIRA ESTRUTURAL (NBR 7190) ----------------
    with t_mad:
        cm1, cm2, cm3, cm4 = st.columns([1.3, 1.0, 1.0, 1.2])
        mads_k = list(cest.CATALOGO_MADEIRAS.keys())
        est["madeira_especie"] = cm1.selectbox("Espécie / Classe (NBR 7190):", mads_k, index=mads_k.index(est["madeira_especie"]) if est["madeira_especie"] in mads_k else 2, key="est_mad_esp")
        secs_m = [x[0] for x in cest.SECOES_COMERCIAIS_MADEIRA]
        est["secao_viga_mad"] = cm2.selectbox("Seção Vigas de Madeira:", secs_m, index=secs_m.index(est["secao_viga_mad"]) if est["secao_viga_mad"] in secs_m else 4, key="est_sv_mad")
        est["secao_pilar_mad"] = cm3.selectbox("Seção Pilares de Madeira:", secs_m, index=secs_m.index(est["secao_pilar_mad"]) if est["secao_pilar_mad"] in secs_m else 6, key="est_sp_mad")
        op_um = [
            "Classe 1 — Interna Seca (kmod1=0.70, kmod2=1.00)",
            "Classe 2 — Externa Coberta / Litoral (kmod1=0.70, kmod2=0.90)",
            "Classe 3 — Exposta à Chuva (kmod1=0.70, kmod2=0.80)",
        ]
        est["classe_umidade_mad"] = cm4.selectbox("Classe de Umidade (kmod):", op_um, index=op_um.index(est["classe_umidade_mad"]) if est.get("classe_umidade_mad") in op_um else 1, key="est_um_mad")
        with st.expander("📚 Catálogo de Madeiras Brasileiras & MLC (NBR 7190:2022)", expanded=True):
            st.dataframe(pd.DataFrame([{"Madeira / Classe": k, **v} for k, v in cest.CATALOGO_MADEIRAS.items()]), use_container_width=True, hide_index=True)

    # ==========================================================================
    # EXECUÇÃO DA ANÁLISE COMPLETA & RESULTADOS INTEGRADOS
    # ==========================================================================
    res = mest.executar_analise_estrutural_completa(dados, cfg)

    with t_solo:
        k1, k2, k3, k4, k5 = st.columns(5)
        k1.metric("Fundação Eleita", res["fundacao_eleita"])
        k2.metric("Tensão Adm. Solo", f"{res['sigma_adm_kpa']:.0f} kPa (SPT {res['spt_ef']})")
        k3.metric("Carga Total Obra", f"{res['carga_total_obra_kn']:.0f} kN ({res['n_pav']} pav.)")
        k4.metric("Vento Vk / Pressão", f"{res['vento']['vk_ms']} m/s • {res['vento']['q_kn_m2']} kN/m²")
        k5.metric("Concreto Fundações", f"{res['vol_conc_fundacoes_m3']:.1f} m³" + (f" ({res['comp_estacas_tot_m']:.0f}m est.)" if res["comp_estacas_tot_m"] > 0 else ""))

        col_map, col_ftab = st.columns([1.15, 1.15])
        with col_map:
            st.plotly_chart(mest.criar_mapa_areas_influencia_plotly(dados, res), use_container_width=True)
        with col_ftab:
            st.markdown("**🔩 Dimensionamento Preliminar das Fundações por Pilar (NBR 6122):**")
            st.dataframe(pd.DataFrame(res["fundacoes"]), use_container_width=True, hide_index=True, height=390)

    # Resultados detalhados de Panos de Laje, Vigas e Pilares exibidos em Concreto/Aço/Madeira e no Checklist!
    for tab_alvo in (t_conc, t_aco, t_mad):
        with tab_alvo:
            st.markdown(f"**📊 Verificações Estruturais Ativas (`Lajes: {res['materiais']['lajes']} • Vigas: {res['materiais']['vigas']} • Pilares: {res['materiais']['pilares']}`):**")
            st.markdown("*1) Panos de Laje (Áreas de Influência & Flecha L/250):*")
            st.dataframe(pd.DataFrame(res["panos_laje"]).drop(columns=["ok"], errors="ignore"), use_container_width=True, hide_index=True)
            st.markdown("*2) Vigas (Ruptura/Flexão, Cisalhamento e Barriga/Flecha):*")
            st.dataframe(pd.DataFrame(res["vigas"]).drop(columns=["ok", "ok_flex", "ok_cis", "ok_flecha"], errors="ignore"), use_container_width=True, hide_index=True)
            st.markdown("*3) Pilares (Áreas de Influência, Ruptura e Flambagem/Esbeltez):*")
            st.dataframe(pd.DataFrame(res["pilares"]).drop(columns=["ok", "ok_dim", "ok_esb", "ok_rupt"], errors="ignore"), use_container_width=True, hide_index=True)

    # ---------------- SUB-ABA 5: CHECKLIST NORMATIVO & EXPORTAÇÃO ----------------
    with t_chk:
        n_rep = sum(1 for c in res["checklist"] if "🔴" in c["Status"])
        n_att = sum(1 for c in res["checklist"] if "🟡" in c["Status"])
        if n_rep == 0:
            st.success(f"✅ **Estrutura Aprovada no Pré-Dimensionamento!** ({len(res['checklist']) - n_att} conformes • {n_att} ponto(s) de atenção)")
        else:
            st.error(f"🚨 **{n_rep} pendência(s) estrutural(is) crítica(s) identificada(s)** — revise os itens em vermelho na tabela abaixo.")

        df_chk = pd.DataFrame(res["checklist"])
        st.dataframe(df_chk, use_container_width=True, hide_index=True)

        if est.get("etapa_ativa", False):
            c_et2.download_button(
                "⬇️ Planta Fôrma & Fundações (.DXF)",
                data=mest.exportar_planta_estrutura_fundacao_dxf(dados, cfg, analise=res),
                file_name="ESTRUTURA_FORMA_E_FUNDACOES.dxf", mime="application/dxf",
                use_container_width=True, key="dl_dxf_est_topo",
            )
            if _mrcp_pdf_est is not None and hasattr(_mrcp_pdf_est, "gerar_pdf_a3_estrutura_fundacao"):
                c_et3.download_button(
                    "📄 Pranchas A3 Estrutura (.PDF)",
                    data=_mrcp_pdf_est.gerar_pdf_a3_estrutura_fundacao(dados, cfg),
                    file_name="PRANCHAS_A3_ESTRUTURA_FUNDACAO.pdf", mime="application/pdf",
                    type="primary", use_container_width=True, key="dl_pdf_est_topo",
                )
        c_dl1, c_dl2, c_dl3 = st.columns(3)
        c_dl1.download_button(
            "⬇️ Baixar Checklist Engenharia (.CSV)",
            data=df_chk.to_csv(index=False, sep=";").encode("utf-8-sig"),
            file_name="CHECKLIST_ESTRUTURAL_ABNT.csv", mime="text/csv", use_container_width=True,
        )
        c_dl2.download_button(
            "⬇️ Baixar Memória Vigas & Pilares (.CSV)",
            data=pd.DataFrame(res["vigas"]).to_csv(index=False, sep=";").encode("utf-8-sig"),
            file_name="VERIFICACAO_VIGAS_ESTRUTURA.csv", mime="text/csv", use_container_width=True,
        )
        c_dl3.download_button(
            "⬇️ Baixar Planilha Fundações (.CSV)",
            data=pd.DataFrame(res["fundacoes"]).to_csv(index=False, sep=";").encode("utf-8-sig"),
            file_name="DIMENSIONAMENTO_FUNDACOES.csv", mime="text/csv", use_container_width=True,
        )
