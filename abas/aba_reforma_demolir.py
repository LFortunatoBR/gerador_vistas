"""
Aba de Modo Reforma — Planta de Demolir (Amarelo), Construir (Vermelho) e Manter (Cinza).
"""

import pandas as pd
import streamlit as st

from motores import motor_reforma_demolir as mref


def renderizar_aba_reforma_demolir(dados: dict, cfg: dict, mdxf_mod=None) -> None:
    st.caption(
        "Suba o **.DXF do Levantamento Existente** para comparar automaticamente com o projeto atual e gerar a "
        "**Planta de Demolir / Construir (ABNT)**, cálculo de **entulho/caçambas** e exportação `.DXF`."
    )

    c1, c2, c3, c4 = st.columns([1.6, 0.9, 0.9, 0.9])
    up_ex = c1.file_uploader("Upload DXF do Levantamento Existente (.dxf)", type=["dxf"], key="up_dxf_existente_ref")
    unid_ex = c2.selectbox("Unidade DXF Existente", ["Metros (1.0)", "Centímetros (0.01)", "Milímetros (0.001)"], key="ref_unid_ex")
    esc_ex = 1.0 if "Metros" in unid_ex else (0.01 if "Centímetros" in unid_ex else 0.001)
    tol_m = c3.number_input("Tolerância Match (m)", 0.04, 0.40, 0.14, 0.02, key="ref_tol_m")
    alt_par = c4.number_input("Pé-Direito Parede (m)", 2.0, 6.0, float(cfg.get("nivel_laje_sup", 2.90) - cfg.get("nivel_piso_base", 0.0)), 0.10, key="ref_alt_par")

    paredes_ex = st.session_state.get("ref_paredes_existentes", [])

    if up_ex is not None and mdxf_mod is not None:
        raw_ex = up_ex.getvalue()
        try:
            insp_ex = mdxf_mod.inspecionar_dxf(raw_ex)
            lys_ex = insp_ex.get("layers", [])
            sug_p = insp_ex.get("sugestoes", {}).get("paredes", []) or lys_ex[:1]
            lys_sel = st.multiselect("Layers de Paredes no DXF Existente:", lys_ex, default=sug_p, key="ref_ms_ly_ex")
            if st.button("🔄 Comparar Existente × Proposto Agora", type="primary", use_container_width=True, key="btn_comp_ref"):
                paredes_ex = mref._extrair_linhas_segs_dxf(raw_ex, lys_sel, escala=esc_ex)
                st.session_state["ref_paredes_existentes"] = paredes_ex
                st.toast(f"{len(paredes_ex)} segmentos extraídos do levantamento existente!", icon="🔨")
        except Exception as exc:
            st.error(f"Erro ao ler DXF existente: {exc}")

    # Modo demonstração/manual se ainda não subiu DXF existente
    if not paredes_ex:
        st.info(
            "💡 Nenhum DXF de levantamento existente carregado ainda. Suba o arquivo acima para comparação automática, "
            "ou use a **Simulação / Classificação Rápida** abaixo (considera o projeto atual como 100% Construir ou clone p/ editar)."
        )
        c_sim1, c_sim2 = st.columns(2)
        if c_sim1.button("📋 Considerar Projeto Atual como Obra Nova (100% Construir)", use_container_width=True, key="btn_ref_obra_nova"):
            st.session_state["ref_paredes_existentes"] = []
            st.session_state["ref_usar_atual_como_nova"] = True
        if c_sim2.button("🧱 Clonar Paredes Atuais como Existentes (Base p/ Teste)", use_container_width=True, key="btn_ref_clonar"):
            st.session_state["ref_paredes_existentes"] = [dict(w) for w in dados.get("paredes", [])]
            st.rerun()

    if paredes_ex or st.session_state.get("ref_usar_atual_como_nova"):
        res_ref = mref.comparar_paredes_reforma(
            paredes_ex, dados.get("paredes", []),
            tolerancia_m=float(tol_m), altura_parede_m=float(alt_par),
        )
        k1, k2, k3, k4, k5 = st.columns(5)
        k1.metric("🟨 Demolir (Alvenaria)", f"{res_ref['area_demolir_m2']:.1f} m²", delta=f"{res_ref['comp_demolir_m']:.1f} m lin", delta_color="off")
        k2.metric("🟥 Construir (Alvenaria)", f"{res_ref['area_construir_m2']:.1f} m²", delta=f"{res_ref['comp_construir_m']:.1f} m lin", delta_color="off")
        k3.metric("⬜ Manter", f"{res_ref['area_manter_m2']:.1f} m²", delta=f"{res_ref['comp_manter_m']:.1f} m lin", delta_color="off")
        k4.metric("🚛 Entulho (+35% Empol.)", f"{res_ref['vol_entulho_m3']:.1f} m³", delta=f"{res_ref['cacambas_4m3']} caçamba(s) 4m³", delta_color="off")
        k5.metric("🧱 Blocos Cerâmicos Est.", f"{res_ref['blocos_ceramicos_un']:,} un".replace(",", "."))

        st.download_button(
            "⬇️ Exportar Planta de Demolir / Construir (.DXF)",
            data=mref.exportar_planta_reforma_dxf(res_ref, dados),
            file_name="planta_reforma_demolir_construir.dxf",
            mime="application/dxf",
            type="primary",
            use_container_width=True,
            key="dl_reforma_dxf",
        )
        st.plotly_chart(mref.criar_figura_reforma_plotly(res_ref, dados), use_container_width=True)
