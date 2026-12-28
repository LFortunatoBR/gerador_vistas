"""
Aba de Memorial Descritivo & Lista de Compras por Fornecedor (Exportação PDF A4 & Excel XLSX).
"""

import pandas as pd
import streamlit as st

from motores import motor_memorial_compras as mmem


def renderizar_aba_memorial_compras(dados: dict, cfg: dict) -> None:
    st.caption(
        "Consolida automaticamente todas as especificações do projeto (pisos, paredes, forros, esquadrias, marcenaria, "
        "marmoraria, iluminação, AC, elétrica, hidráulica, escadas, piscinas e humanização) em **Memorial Descritivo PDF (White-Label)** e **Lista de Compras Excel (.XLSX)**."
    )

    pacote = mmem.consolidar_memorial_e_compras(dados, cfg)
    obs_gerais = st.text_area(
        "📝 Notas Gerais / Premissas para constar na capa do Memorial Descritivo (opcional):",
        value=str(cfg.get("obs_memorial_gerais", "Todos os serviços deverão obedecer às normas ABNT vigentes, projetos executivos e manuais dos fabricantes. Quaisquer divergências em obra deverão ser comunicadas previamente à equipe de arquitetura.")),
        height=72,
        key="mem_obs_gerais_txt",
    )
    cfg["obs_memorial_gerais"] = obs_gerais

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Ambientes Especificados", len(pacote["memorial_ambientes"]))
    k2.metric("Itens na Lista de Compras", len(pacote["compras"]))
    k3.metric("Fornecedores / Disciplinas", len(pacote["resumo_fornecedores"]))
    k4.metric("Estimativa Compras", f"R$ {pacote['total_estimado_rs']:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))

    cd1, cd2 = st.columns(2)
    cd1.download_button(
        "⬇️ Baixar Memorial Descritivo & Caderno (.PDF White-Label)",
        data=mmem.gerar_memorial_descritivo_pdf(pacote, obs_gerais=obs_gerais),
        file_name="memorial_descritivo_especificacoes.pdf",
        mime="application/pdf",
        type="primary",
        use_container_width=True,
        key="dl_memorial_pdf",
    )
    cd2.download_button(
        "⬇️ Baixar Lista de Compras c/ Fórmulas (.XLSX)",
        data=mmem.gerar_lista_compras_xlsx(pacote),
        file_name="lista_compras_fornecedores.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
        key="dl_compras_xlsx",
    )

    t_res, t_comp, t_mem = st.tabs(["📊 Resumo por Fornecedor", "🛒 Lista de Compras Detalhada", "📋 Memorial por Ambiente"])
    with t_res:
        if pacote["resumo_fornecedores"]:
            st.dataframe(pd.DataFrame(pacote["resumo_fornecedores"]), use_container_width=True, hide_index=True)
    with t_comp:
        if pacote["compras"]:
            forns = ["Todos"] + sorted({c["Fornecedor / Disciplina"] for c in pacote["compras"]})
            f_sel = st.selectbox("Filtrar por Fornecedor / Disciplina:", forns, key="mem_filtro_forn")
            lista_f = pacote["compras"] if f_sel == "Todos" else [c for c in pacote["compras"] if c["Fornecedor / Disciplina"] == f_sel]
            st.dataframe(pd.DataFrame(lista_f), use_container_width=True, hide_index=True)
    with t_mem:
        if pacote["memorial_ambientes"]:
            st.dataframe(pd.DataFrame(pacote["memorial_ambientes"]), use_container_width=True, hide_index=True)
