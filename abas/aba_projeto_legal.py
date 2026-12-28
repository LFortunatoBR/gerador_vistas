"""
Aba de Quadro de Áreas (NBR 12721) & Validador Legal (Prefeitura / Código de Obras).
"""

import pandas as pd
import streamlit as st

from motores import motor_projeto_legal as mleg


def renderizar_aba_projeto_legal(dados: dict, cfg: dict, limpar_cache_fn=None) -> None:
    leg = mleg.normalizar_cfg_legal(cfg)
    st.caption(
        "Calcule automaticamente **Taxa de Ocupação (TO)**, **Coeficiente de Aproveitamento (CA)**, **Taxa de Permeabilidade (TP)**, "
        "afastamentos e valide a **Iluminação e Ventilação Naturais** exigidas pelo Código de Obras, com exportação em **DXF** e **PDF**."
    )

    with st.expander("📐 Parâmetros do Terreno, Zoneamento e Código de Obras", expanded=True):
        c1, c2, c3, c4 = st.columns([1.4, 1.0, 1.0, 1.0])
        leg["zoneamento"] = c1.text_input("Zoneamento / Município", value=str(leg["zoneamento"]), key="leg_zon")
        leg["area_terreno_m2"] = c2.number_input("Área do Terreno (m²)", 20.0, 100000.0, float(leg["area_terreno_m2"]), 5.0, key="leg_ater")
        leg["testada_m"] = c3.number_input("Testada (m)", 3.0, 500.0, float(leg["testada_m"]), 0.5, key="leg_test")
        leg["area_permeavel_m2"] = c4.number_input("Área Permeável Proj. (m²)", 0.0, 100000.0, float(leg["area_permeavel_m2"]), 2.0, key="leg_aperm")

        c5, c6, c7, c8 = st.columns(4)
        leg["to_max_pct"] = c5.number_input("TO Máxima (%)", 10.0, 100.0, float(leg["to_max_pct"]), 5.0, key="leg_to_max")
        leg["ca_max"] = c6.number_input("CA Máximo", 0.2, 10.0, float(leg["ca_max"]), 0.1, key="leg_ca_max")
        leg["tp_min_pct"] = c7.number_input("Permeabilidade Mín (%)", 0.0, 80.0, float(leg["tp_min_pct"]), 5.0, key="leg_tp_min")
        leg["fator_alvenaria_bruta"] = c8.number_input("Fator Alvenaria Bruta", 1.00, 1.35, float(leg["fator_alvenaria_bruta"]), 0.01, key="leg_fbruta")

        ca1, ca2, ca3, ca4, ca5, ca6 = st.columns(6)
        leg["afast_frontal_min_m"] = ca1.number_input("Frontal Mín (m)", 0.0, 20.0, float(leg["afast_frontal_min_m"]), 0.5, key="leg_aff_m")
        leg["afast_frontal_proj_m"] = ca2.number_input("Frontal Proj (m)", 0.0, 30.0, float(leg["afast_frontal_proj_m"]), 0.25, key="leg_aff_p")
        leg["afast_lat_min_m"] = ca3.number_input("Lateral Mín (m)", 0.0, 10.0, float(leg["afast_lat_min_m"]), 0.25, key="leg_afl_m")
        leg["afast_lat_proj_m"] = ca4.number_input("Lateral Proj (m)", 0.0, 20.0, float(leg["afast_lat_proj_m"]), 0.25, key="leg_afl_p")
        leg["afast_fundos_min_m"] = ca5.number_input("Fundos Mín (m)", 0.0, 20.0, float(leg["afast_fundos_min_m"]), 0.5, key="leg_afd_m")
        leg["afast_fundos_proj_m"] = ca6.number_input("Fundos Proj (m)", 0.0, 30.0, float(leg["afast_fundos_proj_m"]), 0.25, key="leg_afd_p")

        ci1, ci2, ci3 = st.columns(3)
        leg["fator_ilum_prolongada"] = ci1.number_input("Ilum. Permanência Prolongada (1/N)", 3.0, 12.0, float(leg["fator_ilum_prolongada"]), 1.0, key="leg_fip")
        leg["fator_ilum_transitoria"] = ci2.number_input("Ilum. Permanência Transitória (1/N)", 4.0, 16.0, float(leg["fator_ilum_transitoria"]), 1.0, key="leg_fit")
        leg["fator_vent_rel_ilum"] = ci3.number_input("Ventilação Mínima (% da Ilum.)", 0.25, 1.00, float(leg["fator_vent_rel_ilum"]), 0.05, key="leg_fv")

    res = mleg.analisar_projeto_legal(dados, cfg)

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Área Construída Total", f"{res['area_construida_total_m2']:.2f} m²")
    k2.metric("Taxa de Ocupação (TO)", f"{res['to_proj_pct']:.1f}%", delta=f"Máx {leg['to_max_pct']:.0f}%", delta_color="off")
    k3.metric("Coef. Aproveit. (CA)", f"{res['ca_proj']:.3f}", delta=f"Máx {leg['ca_max']:.2f}", delta_color="off")
    k4.metric("Permeabilidade (TP)", f"{res['tp_proj_pct']:.1f}%", delta=f"Mín {leg['tp_min_pct']:.0f}%", delta_color="off")
    k5.metric("Situação Urbanística", "🟢 Aprovado" if res["todos_indices_ok"] else "🔴 Revisar")

    cd1, cd2 = st.columns(2)
    cd1.download_button(
        "⬇️ Baixar Relatório de Projeto Legal (.PDF)",
        data=mleg.exportar_relatorio_legal_pdf(res, cfg),
        file_name="relatorio_projeto_legal_prefeitura.pdf",
        mime="application/pdf",
        type="primary",
        use_container_width=True,
        key="dl_legal_pdf",
    )
    cd2.download_button(
        "⬇️ Baixar Quadro de Áreas Prefeitura (.DXF)",
        data=mleg.exportar_quadro_legal_dxf(res, cfg),
        file_name="quadro_areas_projeto_legal.dxf",
        mime="application/dxf",
        use_container_width=True,
        key="dl_legal_dxf",
    )

    c_t1, c_t2 = st.columns([1.2, 1.0])
    with c_t1:
        st.subheader("1. Índices Urbanísticos & Afastamentos")
        st.dataframe(pd.DataFrame(res["indices"]), use_container_width=True, hide_index=True)
    with c_t2:
        st.subheader("2. Quadro de Áreas por Pavimento")
        st.dataframe(pd.DataFrame(res["quadro_pavs"]), use_container_width=True, hide_index=True)

    st.subheader("3. Validação de Iluminação e Ventilação Naturais (Código de Obras)")
    st.dataframe(pd.DataFrame(res["validacao_ambientes"]), use_container_width=True, hide_index=True)
