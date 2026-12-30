"""
Aba: 🏗️ Fundação & Estrutura (Solver Matricial DSM + γz • SPT Aoki-Velloso/Décourt-Quaresma •
Branson/Estribos NBR 6118 • FLT/H1-1 NBR 8800 • k_crit/σc90 NBR 7190 • Sucção Telhado NBR 6123).
"""

import copy
import pandas as pd
import streamlit as st

from catalogos import catalogo_estrutural as cest
from motores import motor_estrutura_fundacao as mest

try:
    from motores import motor_caderno_rcp_pdf as _mrcp_pdf_est
except Exception:
    _mrcp_pdf_est = None


def renderizar_aba_fundacao_estrutura(dados: dict, cfg: dict, limpar_cache_fn=None) -> None:
    est = mest.garantir_cfg_estrutural(cfg)

    st.subheader("🏗️ Fundação & Estrutura — Solver Matricial (DSM), Geotecnia SPT & Verificações Normativas")
    st.caption(
        "Motor avançado com **Pórtico Matricial 2D (DSM / γz)**, **Sondagem SPT por camadas (Aoki-Velloso & Décourt-Quaresma)**, "
        "**Flexocompressão Oblíqua ($N_d, M_{xd}, M_{yd}$)**, **Branson + Estribos Modelo I (NBR 6118)**, **FLT + FLA/FLM (NBR 8800)**, "
        "**$k_{crit}$ + $\\sigma_{c90}$ (NBR 7190:2022)** e **Sucção/Arrancamento de Vento em Telhados (NBR 6123)**. "
        "⚠️ *Pré-dimensionamento BIM avançado — a execução em obra exige laudo SPT de campo e ART/RRT de engenheiro calculista.*"
    )

    etapa_est_at = mest.etapa_estrutura_existe(dados, cfg)
    c_et1, c_et2, c_et3 = st.columns([1.5, 0.85, 0.85])
    est["etapa_ativa"] = c_et1.checkbox(
        "📌 Incluir etapa Fundação & Estrutura no Projeto / Caderno Executivo A3",
        value=bool(etapa_est_at),
        key="est_chk_etapa_ativa_proj",
    )

    # Seletor do Sistema Estrutural (Único ou Híbrido)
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
        "🌍 Solo, Boletim SPT, Ventos & Fundações",
        "🧱 Concreto Armado (NBR 6118)",
        "🔩 Aço / Metálica (NBR 8800)",
        "🪵 Madeira (NBR 7190:2022)",
        "✅ Estabilidade γz, Checklist & Memória",
    ])

    # ---------------- SUB-ABA 1: SOLO, BOLETIM SPT, VENTOS & FUNDAÇÕES ----------------
    with t_solo:
        cs1, cs2, cs3, cs4 = st.columns([1.40, 0.65, 0.70, 0.65])
        solos_k = list(cest.CATALOGO_SOLOS.keys())
        est["solo"] = cs1.selectbox("Solo Predominante (Referência):", solos_k, index=solos_k.index(est["solo"]) if est["solo"] in solos_k else 1, key="est_solo_sel")
        est["spt_manual"] = cs2.number_input("N_SPT Sup. (0=Boletim)", 0, 60, int(est.get("spt_manual", 0)), 1, key="est_spt_m")
        est["lencol_freatico_m"] = cs3.number_input("Lençol NA (m)", 0.2, 25.0, float(est.get("lencol_freatico_m", 2.5)), 0.5, key="est_na_m")
        op_dest = [25, 30, 40, 50, 60]
        cur_de = int(est.get("diam_estaca_cm", 30))
        est["diam_estaca_cm"] = cs4.selectbox("Ø Estaca (cm):", op_dest, index=op_dest.index(cur_de) if cur_de in op_dest else 1, key="est_diam_est")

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
        op_fund = ["Automático (Recomendado pelo Solo)", "Sapata Isolada", "Radier Armado", "Estaca Escavada (Broca)", "Estaca Hélice Contínua", "Estaca Pré-Moldada de Concreto", "Estaca Raiz", "Tubulão a Céu Aberto"]
        est["tipo_fundacao_escolha"] = cu4.selectbox("Tipo de Fundação:", op_fund, index=op_fund.index(est["tipo_fundacao_escolha"]) if est.get("tipo_fundacao_escolha") in op_fund else 0, key="est_fund_sel")

        # Boletim de Sondagem SPT metro a metro (Aoki-Velloso & Décourt-Quaresma)
        with st.expander("📋 Boletim de Sondagem SPT (Metro a Metro — Aoki-Velloso & Décourt-Quaresma)", expanded=False):
            sp1, sp2, sp3 = st.columns([0.9, 1.5, 0.8])
            est["usar_boletim_spt"] = sp1.checkbox("Usar Boletim SPT por Camadas", value=bool(est.get("usar_boletim_spt", True)), key="est_usar_spt")
            pres_k = list(cest.PERFIS_SPT_PRESETS.keys())
            pres_sel = sp2.selectbox("Carregar Perfil SPT Típico:", pres_k, index=pres_k.index(est["perfil_spt_preset"]) if est.get("perfil_spt_preset") in pres_k else 0, key="est_spt_pres_sel")
            if sp3.button("🔄 Carregar Perfil", use_container_width=True, key="btn_load_spt_pres"):
                est["perfil_spt_preset"] = pres_sel
                est["boletim_spt"] = copy.deepcopy(cest.PERFIS_SPT_PRESETS[pres_sel])
                st.rerun()

            df_spt = pd.DataFrame(est.get("boletim_spt") or cest.PERFIS_SPT_PRESETS[pres_k[0]])
            ed_spt = st.data_editor(
                df_spt[["prof_m", "solo", "nspt"]], num_rows="dynamic", use_container_width=True, hide_index=True, key="ed_boletim_spt_tab",
                column_config={
                    "prof_m": st.column_config.NumberColumn("Prof. (m)", min_value=1, max_value=40, step=1),
                    "solo": st.column_config.SelectboxColumn("Camada de Solo", options=list(cest.SOLOS_SPT_CAMADA.keys())),
                    "nspt": st.column_config.NumberColumn("N_SPT (golpes)", min_value=1, max_value=60, step=1),
                },
            )
            novas_cam = [
                {"prof_m": int(r["prof_m"]), "solo": str(r["solo"]), "nspt": int(r["nspt"])}
                for _, r in ed_spt.dropna().iterrows()
            ]
            if len(novas_cam) >= 2:
                est["boletim_spt"] = novas_cam

    # ---------------- SUB-ABA 2: CONCRETO ARMADO (NBR 6118) ----------------
    with t_conc:
        cc1, cc2, cc3, cc4, cc5 = st.columns(5)
        concs_k = list(cest.CATALOGO_CONCRETOS.keys())
        est["concreto_classe"] = cc1.selectbox("Classe Concreto (fck):", concs_k, index=concs_k.index(est["concreto_classe"]) if est["concreto_classe"] in concs_k else 2, key="est_conc_cls")
        lajs_k = list(cest.CATALOGO_LAJES_VIGOTAS.keys())
        est["laje_sistema"] = cc2.selectbox("Sistema Laje / Vigotas:", lajs_k, index=lajs_k.index(est["laje_sistema"]) if est["laje_sistema"] in lajs_k else 1, key="est_laj_sis")
        ferr_k = list(cest.CATALOGO_FERRAGENS.keys())
        est["barra_long_viga"] = cc3.selectbox("Ferragem Long. Vigas:", ferr_k, index=ferr_k.index(est["barra_long_viga"]) if est["barra_long_viga"] in ferr_k else 5, key="est_fv_sel")
        est["barra_estribo"] = cc4.selectbox("Estribos (Asw/s):", ferr_k[:3], index=ferr_k[:3].index(est["barra_estribo"]) if est.get("barra_estribo") in ferr_k[:3] else 1, key="est_fe_sel")
        est["barra_pilar"] = cc5.selectbox("Ferragem Pilares:", ferr_k, index=ferr_k.index(est["barra_pilar"]) if est["barra_pilar"] in ferr_k else 4, key="est_fp_sel")

        with st.expander("📚 Base de Dados: Concretos, Ferragens CA-50/CA-60, Tijolos e Vigotas", expanded=False):
            b1, b2 = st.columns(2)
            b1.dataframe(pd.DataFrame([{"Classe": k, **v} for k, v in cest.CATALOGO_CONCRETOS.items()]), use_container_width=True, hide_index=True)
            b2.dataframe(pd.DataFrame([{"Bitola": k, **v} for k, v in cest.CATALOGO_FERRAGENS.items()]), use_container_width=True, hide_index=True)

    # ---------------- SUB-ABA 3: AÇO / ESTRUTURA METÁLICA (NBR 8800) ----------------
    with t_aco:
        ca1, ca2, ca3, ca4 = st.columns([1.2, 1.0, 1.0, 0.8])
        acos_k = list(cest.CATALOGO_ACOS_GRAUS.keys())
        est["aco_grau"] = ca1.selectbox("Grau do Aço Estrutural:", acos_k, index=acos_k.index(est["aco_grau"]) if est["aco_grau"] in acos_k else 1, key="est_aco_gr")
        perfs_k = list(cest.CATALOGO_PERFIS_ACO.keys())
        est["perfil_viga_aco"] = ca2.selectbox("Perfil Vigas:", perfs_k, index=perfs_k.index(est["perfil_viga_aco"]) if est["perfil_viga_aco"] in perfs_k else 4, key="est_pv_aco")
        est["perfil_pilar_aco"] = ca3.selectbox("Perfil Pilares:", perfs_k, index=perfs_k.index(est["perfil_pilar_aco"]) if est["perfil_pilar_aco"] in perfs_k else 2, key="est_pp_aco")
        est["lb_destravado_aco_m"] = ca4.number_input("Lb Destravado FLT (m)", 0.0, 12.0, float(est.get("lb_destravado_aco_m", 1.50)), 0.25, help="Distância entre travamentos laterais da mesa comprimida (0 = travamento contínuo pela laje)", key="est_lb_aco")
        with st.expander("📚 Catálogo Gerdau W / Tubulares (Propriedades Completas FLT/FLA/FLM — NBR 8800)", expanded=False):
            st.dataframe(pd.DataFrame([{"Perfil": k, **v} for k, v in cest.CATALOGO_PERFIS_ACO.items()]), use_container_width=True, hide_index=True)

    # ---------------- SUB-ABA 4: MADEIRA ESTRUTURAL (NBR 7190:2022) ----------------
    with t_mad:
        cm1, cm2, cm3, cm4, cm5 = st.columns([1.2, 0.9, 0.9, 1.1, 0.75])
        mads_k = list(cest.CATALOGO_MADEIRAS.keys())
        est["madeira_especie"] = cm1.selectbox("Espécie / Classe:", mads_k, index=mads_k.index(est["madeira_especie"]) if est["madeira_especie"] in mads_k else 2, key="est_mad_esp")
        secs_m = [x[0] for x in cest.SECOES_COMERCIAIS_MADEIRA]
        est["secao_viga_mad"] = cm2.selectbox("Seção Vigas:", secs_m, index=secs_m.index(est["secao_viga_mad"]) if est["secao_viga_mad"] in secs_m else 4, key="est_sv_mad")
        est["secao_pilar_mad"] = cm3.selectbox("Seção Pilares:", secs_m, index=secs_m.index(est["secao_pilar_mad"]) if est["secao_pilar_mad"] in secs_m else 6, key="est_sp_mad")
        op_um = [
            "Classe 1 — Interna Seca (kmod1=0.70, kmod2=1.00)",
            "Classe 2 — Externa Coberta / Litoral (kmod1=0.70, kmod2=0.90)",
            "Classe 3 — Exposta à Chuva (kmod1=0.70, kmod2=0.80)",
        ]
        est["classe_umidade_mad"] = cm4.selectbox("Umidade (kmod):", op_um, index=op_um.index(est["classe_umidade_mad"]) if est.get("classe_umidade_mad") in op_um else 1, key="est_um_mad")
        est["largura_apoio_mad_cm"] = cm5.number_input("Apoio σc90 (cm)", 6.0, 40.0, float(est.get("largura_apoio_mad_cm", 15.0)), 1.0, key="est_ap_mad")
        with st.expander("📚 Catálogo Madeiras Brasileiras & MLC (fc0k, fmk, fv0k, fc90k, Ec0,05)", expanded=False):
            st.dataframe(pd.DataFrame([{"Madeira": k, **v} for k, v in cest.CATALOGO_MADEIRAS.items()]), use_container_width=True, hide_index=True)

    # ==========================================================================
    # EXECUÇÃO DA ANÁLISE COMPLETA (DSM + SPT + FLEXOCOMP + BRANSON/FLT/σc90 + TELHADO)
    # ==========================================================================
    res = mest.executar_analise_estrutural_completa(dados, cfg)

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

    with t_solo:
        pt_r = res["portico"]
        vn_r = res["vento"]
        k1, k2, k3, k4, k5 = st.columns(5)
        k1.metric("Fundação Eleita", res["fundacao_eleita"])
        k2.metric("Solo / SPT Sup.", f"{res['sigma_adm_kpa']:.0f} kPa (SPT {res['spt_ef']})")
        k3.metric("Estabilidade Global γz", f"{pt_r['gamma_z_max']:.3f}", delta="Nós Fixos" if pt_r["gamma_z_max"] <= 1.10 else "2ª Ordem")
        k4.metric("Sucção Telhado (NBR 6123)", f"{vn_r['telhado_succao_kn_m2']} kN/m²", delta=f"Arranc. {vn_r['telhado_forca_arranc_kn']} kN" if vn_r["telhado_precisa_ancoragem"] else "Peso OK")
        k5.metric("Concreto Fundações", f"{res['vol_conc_fundacoes_m3']:.1f} m³" + (f" ({res['comp_estacas_tot_m']:.0f}m est.)" if res["comp_estacas_tot_m"] > 0 else ""))

        col_map, col_spt_g = st.columns([1.05, 1.15])
        with col_map:
            st.plotly_chart(mest.criar_mapa_areas_influencia_plotly(dados, res), use_container_width=True)
        with col_spt_g:
            st.plotly_chart(mest.criar_grafico_spt_estacas_plotly(res), use_container_width=True)

        st.markdown("**🔩 Dimensionamento das Fundações por Pilar (Aoki-Velloso / Décourt-Quaresma ou Sapata c/ Excentricidade + Punção):**")
        st.dataframe(pd.DataFrame(res["fundacoes"]).drop(columns=["_geo"], errors="ignore"), use_container_width=True, hide_index=True)

    for tab_alvo in (t_conc, t_aco, t_mad):
        with tab_alvo:
            st.markdown(f"**📊 Verificações Estruturais Ativas (`Lajes: {res['materiais']['lajes']} • Vigas: {res['materiais']['vigas']} • Pilares: {res['materiais']['pilares']}` • γz={res['portico']['gamma_z_max']:.3f}):**")
            st.markdown("*1) Panos de Laje (Áreas de Influência & Flecha L/250):*")
            st.dataframe(pd.DataFrame(res["panos_laje"]).drop(columns=["ok"], errors="ignore"), use_container_width=True, hide_index=True)
            st.markdown("*2) Vigas (Solver Matricial DSM + Branson/Estribos ou FLT/FLM ou k_crit/σc90):*")
            st.dataframe(pd.DataFrame(res["vigas"]).drop(columns=["ok", "ok_flex", "ok_cis", "ok_flecha", "ok_extra"], errors="ignore"), use_container_width=True, hide_index=True)
            st.markdown("*3) Pilares (Flexocompressão Oblíqua Nd, Mxd, Myd + 2ª Ordem Local):*")
            st.dataframe(pd.DataFrame(res["pilares"]).drop(columns=["ok", "ok_dim", "ok_esb", "ok_rupt"], errors="ignore"), use_container_width=True, hide_index=True)

    # ---------------- SUB-ABA 5: ESTABILIDADE γz, TELHADO & CHECKLIST ----------------
    with t_chk:
        pt_r = res["portico"]
        vn_r = res["vento"]
        e1, e2, e3, e4 = st.columns(4)
        e1.metric("γz Direção X / Y", f"{pt_r['gamma_z_x']:.3f} / {pt_r['gamma_z_y']:.3f}")
        e2.metric("Desloc. Topo X / Y", f"{pt_r['drift_x_mm']} / {pt_r['drift_y_mm']} mm (lim. {pt_r['drift_limite_mm']})")
        e3.metric("Vento Vk / F_horiz", f"{vn_r['vk_ms']} m/s • {vn_r['f_vento_max_kn']} kN")
        e4.metric("Telhado: FS Arrancamento", f"{vn_r['telhado_fs_arranc']:.2f} ({vn_r['telhado_tipo'][:16]})")

        st.info(f"**Estabilidade Global (NBR 6118):** {pt_r['classificacao']}")
        if vn_r["telhado_precisa_ancoragem"]:
            st.warning(
                f"🌬️ **Alerta de Sucção em Cobertura (NBR 6123):** Vento $V_k = {vn_r['vk_ms']}\\text{{ m/s}}$ gera sucção de "
                f"**{vn_r['telhado_succao_kn_m2']} kN/m²** contra peso próprio de **{vn_r['telhado_peso_kn_m2']} kN/m²** "
                f"({vn_r['telhado_tipo']}, $\\theta={vn_r['telhado_ang_graus']}^\\circ$). "
                f"Força de arrancamento líquida ELU: **{vn_r['telhado_forca_arranc_kn']} kN** — prever chumbamento/ancoragem das terças e tesouras!"
            )

        n_rep = sum(1 for c in res["checklist"] if "🔴" in c["Status"])
        n_att = sum(1 for c in res["checklist"] if "🟡" in c["Status"])
        if n_rep == 0:
            st.success(f"✅ **Estrutura Aprovada no Pré-Dimensionamento Avançado!** ({len(res['checklist']) - n_att} conformes • {n_att} ponto(s) de atenção)")
        else:
            st.error(f"🚨 **{n_rep} pendência(s) estrutural(is) crítica(s) identificada(s)** — revise os itens em vermelho na tabela abaixo.")

        df_chk = pd.DataFrame(res["checklist"])
        st.dataframe(df_chk, use_container_width=True, hide_index=True)

        c_dl1, c_dl2, c_dl3 = st.columns(3)
        c_dl1.download_button("⬇️ Baixar Checklist Engenharia (.CSV)", data=df_chk.to_csv(index=False, sep=";").encode("utf-8-sig"), file_name="CHECKLIST_ESTRUTURAL_ABNT.csv", mime="text/csv", use_container_width=True)
        c_dl2.download_button("⬇️ Baixar Memória Vigas & Pilares (.CSV)", data=pd.DataFrame(res["vigas"]).to_csv(index=False, sep=";").encode("utf-8-sig"), file_name="VERIFICACAO_VIGAS_ESTRUTURA.csv", mime="text/csv", use_container_width=True)
        c_dl3.download_button("⬇️ Baixar Curva SPT & Fundações (.CSV)", data=pd.DataFrame(res["curva_spt"]).to_csv(index=False, sep=";").encode("utf-8-sig"), file_name="CURVA_SPT_AOKI_DECOURT.csv", mime="text/csv", use_container_width=True)
