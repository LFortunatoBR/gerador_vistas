"""
Aba de Modo Reforma — Planta de Demolir (Amarelo), Construir (Vermelho) e Manter (Cinza),
incluindo Paredes e Esquadrias (Portas e Janelas).
"""

import hashlib
import pandas as pd
import streamlit as st

from motores import motor_reforma_demolir as mref


def renderizar_aba_reforma_demolir(dados: dict, cfg: dict, mdxf_mod=None) -> None:
    st.caption(
        "Suba o **.DXF do Levantamento Existente** e mapeie suas layers de **Paredes**, **Portas** e **Janelas** para comparar "
        "com o projeto proposto — gerando a **Planta de Demolir / Construir (ABNT)** sem lacunas nos encontros, quadro de esquadrias, cálculo de entulho e exportação `.DXF`."
    )

    c1, c2, c3, c4 = st.columns([1.6, 0.9, 0.9, 0.9])
    up_ex = c1.file_uploader("Upload DXF do Levantamento Existente (.dxf)", type=["dxf"], key="up_dxf_existente_ref")
    unid_ex = c2.selectbox("Unidade DXF Existente", ["Metros (1.0)", "Centímetros (0.01)", "Milímetros (0.001)"], key="ref_unid_ex")
    esc_ex = 1.0 if "Metros" in unid_ex else (0.01 if "Centímetros" in unid_ex else 0.001)
    tol_m = c3.number_input(
        "Tolerância Lateral (m)", 0.02, 0.30, 0.08, 0.01, format="%.2f",
        help="Tolerância lateral entre faces paralelas (padrão 0,08 m evita cruzar as duas faces de uma parede de 15 cm e não cria frestas em encontros T).",
        key="ref_tol_m",
    )
    alt_par = c4.number_input("Pé-Direito Parede (m)", 2.0, 6.0, float(cfg.get("nivel_laje_sup", 2.90) - cfg.get("nivel_piso_base", 0.0)), 0.10, key="ref_alt_par")

    paredes_ex = st.session_state.get("ref_paredes_existentes", [])
    esqs_ex = st.session_state.get("ref_esquadrias_existentes", [])

    if up_ex is not None and mdxf_mod is not None:
        raw_ex = up_ex.getvalue()
        h_ex = hashlib.md5(raw_ex).hexdigest()[:12]
        if st.session_state.get("ref_insp_hash") != h_ex:
            try:
                st.session_state["ref_insp_ex"] = mdxf_mod.inspecionar_dxf(raw_ex)
                st.session_state["ref_insp_hash"] = h_ex
            except Exception as exc:
                st.error(f"Erro ao ler DXF existente: {exc}")
                st.session_state["ref_insp_ex"] = None

        insp_ex = st.session_state.get("ref_insp_ex")
        if insp_ex:
            lys_ex = insp_ex.get("layers", [])
            sug_ex = insp_ex.get("sugestoes", {})
            sug_par = sug_ex.get("paredes", []) or lys_ex[:1]
            sug_por = sug_ex.get("portas", [])
            sug_jan = sug_ex.get("janelas", [])
            # Se nenhuma porta/janela foi sugerida automaticamente, busca layers com ESQ/ESQUADRIA
            if not sug_por and not sug_jan:
                esqs_auto = [ly for ly in lys_ex if any(k in ly.upper() for k in ("ESQ", "PORTA", "JANEL"))]
                sug_por = esqs_auto
                sug_jan = esqs_auto

            cl1, cl2, cl3 = st.columns(3)
            lys_par_sel = cl1.multiselect("🧱 Layers de Paredes (Existente):", lys_ex, default=sug_par, key=f"ref_ms_par_{h_ex}")
            lys_por_sel = cl2.multiselect("🚪 Layers de Portas (Existente):", lys_ex, default=sug_por, key=f"ref_ms_por_{h_ex}")
            lys_jan_sel = cl3.multiselect("🪟 Layers de Janelas (Existente):", lys_ex, default=sug_jan, key=f"ref_ms_jan_{h_ex}")

            exigir_vao_ex = bool((cfg.get("entrada_dxf") or {}).get("exigir_vao_aberto_janelas", True))
            if st.button("🔄 Comparar Existente × Proposto Agora", type="primary", use_container_width=True, key="btn_comp_ref"):
                with st.spinner("Extraindo paredes e esquadrias do levantamento existente..."):
                    ext_ex = mref.extrair_levantamento_existente_dxf(
                        raw_ex,
                        layers_paredes=lys_par_sel,
                        layers_portas=lys_por_sel,
                        layers_janelas=lys_jan_sel,
                        escala=esc_ex,
                        exigir_vao_aberto_janelas=exigir_vao_ex,
                        mdxf_mod=mdxf_mod,
                    )
                    paredes_ex = ext_ex["paredes"]
                    esqs_ex = ext_ex["esquadrias"]
                    st.session_state["ref_paredes_existentes"] = paredes_ex
                    st.session_state["ref_esquadrias_existentes"] = esqs_ex
                    st.session_state["ref_usar_atual_como_nova"] = False
                st.toast(f"Extraídos {len(paredes_ex)} trechos de parede e {len(esqs_ex)} esquadria(s) do existente!", icon="🔨")

    if not paredes_ex and not st.session_state.get("ref_usar_atual_como_nova"):
        st.info(
            "💡 Nenhum DXF de levantamento existente comparado ainda. Suba o arquivo acima, confira as layers de **Paredes**, **Portas** e **Janelas** e clique em **Comparar Existente × Proposto Agora**, "
            "ou use um dos modos rápidos abaixo."
        )
        c_sim1, c_sim2 = st.columns(2)
        if c_sim1.button("📋 Considerar Projeto Atual como Obra Nova (100% Construir)", use_container_width=True, key="btn_ref_obra_nova"):
            st.session_state["ref_paredes_existentes"] = []
            st.session_state["ref_esquadrias_existentes"] = []
            st.session_state["ref_usar_atual_como_nova"] = True
            st.rerun()
        if c_sim2.button("🧱 Clonar Projeto Atual como Existente (Base p/ Teste)", use_container_width=True, key="btn_ref_clonar"):
            st.session_state["ref_paredes_existentes"] = [dict(w) for w in dados.get("paredes", [])]
            st.session_state["ref_esquadrias_existentes"] = [dict(e) for e in dados.get("esquadrias", []) if e.get("ativa", True)]
            st.session_state["ref_usar_atual_como_nova"] = False
            st.rerun()

    if paredes_ex or st.session_state.get("ref_usar_atual_como_nova"):
        res_ref = mref.comparar_paredes_reforma(
            paredes_ex,
            dados.get("paredes", []),
            tolerancia_m=float(tol_m),
            altura_parede_m=float(alt_par),
            esquadrias_existentes=esqs_ex,
            esquadrias_propostas=dados.get("esquadrias", []),
        )
        k1, k2, k3, k4, k5, k6 = st.columns(6)
        k1.metric("🟨 Demolir (Alv.)", f"{res_ref['area_demolir_m2']:.1f} m²", delta=f"{res_ref['comp_demolir_m']:.1f} m lin", delta_color="off")
        k2.metric("🟥 Construir (Alv.)", f"{res_ref['area_construir_m2']:.1f} m²", delta=f"{res_ref['comp_construir_m']:.1f} m lin", delta_color="off")
        k3.metric("⬜ Manter (Alv.)", f"{res_ref['area_manter_m2']:.1f} m²", delta=f"{res_ref['comp_manter_m']:.1f} m lin", delta_color="off")
        k4.metric("🚪 Esquadrias Dem/Nov", f"{len(res_ref['esqs_demolir'])} / {len(res_ref['esqs_construir'])}", delta=f"{len(res_ref['esqs_manter'])} mantidas", delta_color="off")
        k5.metric("🚛 Entulho (+35%)", f"{res_ref['vol_entulho_m3']:.1f} m³", delta=f"{res_ref['cacambas_4m3']} caçamba(s) 4m³", delta_color="off")
        k6.metric("🧱 Blocos Est.", f"{res_ref['blocos_ceramicos_un']:,} un".replace(",", "."))

        st.download_button(
            "⬇️ Exportar Planta de Demolir / Construir c/ Esquadrias (.DXF)",
            data=mref.exportar_planta_reforma_dxf(res_ref, dados),
            file_name="planta_reforma_demolir_construir.dxf",
            mime="application/dxf",
            type="primary",
            use_container_width=True,
            key="dl_reforma_dxf",
        )
        st.plotly_chart(mref.criar_figura_reforma_plotly(res_ref, dados), use_container_width=True)

        if res_ref["tabela_esquadrias"]:
            st.subheader("🚪🪟 Quadro de Esquadrias na Reforma (Demolir × Construir × Manter)")
            st.dataframe(pd.DataFrame(res_ref["tabela_esquadrias"]), use_container_width=True, hide_index=True)
