"""
Aba de Auditoria de Compatibilização (QA BIM) & Controle de Revisões (R00, R01, R02...).
"""

import pandas as pd
import streamlit as st

from core import escritorio_config as ecfg
from motores import motor_auditoria_revisoes as mqa


def renderizar_aba_auditoria_revisoes(dados: dict, cfg: dict) -> None:
    st.caption(
        "Auditoria automática de qualidade antes da emissão de pranchas (**portas × móveis**, **pilares × vãos**, "
        "**elétrica × água**, **NBR 5410**, **Blondel/NBR 9050**, **Código de Obras**) + **Histórico e Diff de Revisões (`R00`, `R01`...)**."
    )

    tab_qa, tab_rev = st.tabs(["🛡️ Auditoria QA BIM (Pré-Entrega)", "🏷️ Controle de Revisões (R00 / R01 / Diff)"])

    with tab_qa:
        res_qa = mqa.executar_auditoria_qa_bim(dados, cfg)
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Score de Qualidade BIM", f"{res_qa['score']} / 100")
        k2.metric("🔴 Críticos (Bloquear Emissão)", res_qa["n_criticos"])
        k3.metric("🟠 Alertas de Compatibilização", res_qa["n_alertas"])
        k4.metric("🔵 Informativos", res_qa["n_infos"])

        st.plotly_chart(mqa.criar_mapa_alertas_qa_plotly(dados, res_qa), use_container_width=True)

        if res_qa["alertas"]:
            discs = ["Todas"] + sorted({a["Disciplina"] for a in res_qa["alertas"]})
            c_f1, c_f2 = st.columns(2)
            d_sel = c_f1.selectbox("Filtrar Disciplina:", discs, key="qa_filt_disc")
            s_sel = c_f2.multiselect("Filtrar Severidade:", ["🔴 Crítico", "🟠 Alerta", "🔵 Informativo"], default=["🔴 Crítico", "🟠 Alerta", "🔵 Informativo"], key="qa_filt_sev")
            filtrados = [
                {k: v for k, v in a.items() if k not in ("x", "y")}
                for a in res_qa["alertas"]
                if (d_sel == "Todas" or a["Disciplina"] == d_sel) and a["Severidade"] in s_sel
            ]
            st.dataframe(pd.DataFrame(filtrados), use_container_width=True, hide_index=True)
            csv_b = pd.DataFrame(filtrados).to_csv(index=False).encode("utf-8-sig")
            st.download_button("⬇️ Exportar Relatório QA BIM (.CSV)", data=csv_b, file_name="auditoria_qa_bim.csv", mime="text/csv", key="dl_qa_csv")
        else:
            st.success("🎉 Nenhum conflito ou pendência detectada! Projeto pronto para emissão executiva.")

    with tab_rev:
        dados.setdefault("revisoes", [])
        esc = ecfg.normalizar_cfg_escritorio(cfg)
        prox_cod = f"R{len(dados['revisoes']):02d}"

        st.markdown(f"**Emitir Nova Revisão Oficial (`{prox_cod}`) — atualiza automaticamente o carimbo White-Label:**")
        cr1, cr2 = st.columns([2.2, 1.0])
        just_rev = cr1.text_input("Justificativa / Escopo da Revisão", value="Emissão inicial para aprovação" if len(dados["revisoes"]) == 0 else "Ajustes de compatibilização e detalhamento", key="rev_just_in")
        if cr2.button(f"🏷️ Gravar Revisão {prox_cod}", type="primary", use_container_width=True, key="btn_gravar_rev"):
            nova_r = mqa.registrar_nova_revisao(dados, cfg, justificativa=just_rev, autor=esc["responsavel"], fase=esc["fase_projeto"])
            st.toast(f"Revisão {nova_r['codigo']} gravada e aplicada ao carimbo!", icon="🏷️")
            st.rerun()

        if dados["revisoes"]:
            st.subheader("Histórico de Revisões Gravadas")
            df_r = pd.DataFrame([
                {
                    "Código": r["codigo"], "Data": r["data"], "Fase": r["fase"], "Autor": r["autor"],
                    "Score QA": f"{r['score_qa']}/100", "Críticos": r["criticos_qa"],
                    "Área (m²)": r["metricas"].get("area_util_m2", 0), "Justificativa": r["justificativa"],
                }
                for r in dados["revisoes"]
            ])
            st.dataframe(df_r, use_container_width=True, hide_index=True)

            if len(dados["revisoes"]) >= 2:
                st.subheader("🔍 Comparativo (Diff) Entre Duas Revisões")
                cods = [r["codigo"] for r in dados["revisoes"]]
                cd1, cd2 = st.columns(2)
                ca = cd1.selectbox("Revisão Anterior:", cods, index=0, key="rev_diff_a")
                cb = cd2.selectbox("Revisão Comparada:", cods, index=len(cods) - 1, key="rev_diff_b")
                ra = next(r for r in dados["revisoes"] if r["codigo"] == ca)
                rb = next(r for r in dados["revisoes"] if r["codigo"] == cb)
                st.dataframe(pd.DataFrame(mqa.comparar_revisoes(ra, rb)), use_container_width=True, hide_index=True)
        else:
            st.info("Nenhuma revisão gravada ainda. Clique em **🏷️ Gravar Revisão R00** acima para iniciar o controle formal de versões.")
