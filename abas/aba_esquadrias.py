import pandas as pd
import streamlit as st
import streamlit.components.v1 as components


def renderizar_aba_esquadrias(dados: dict, cfg: dict, mesq_mod, mvc_mod, limpar_cache_fn=None) -> None:
    st.subheader("🚪🪟 Ajuste Individual de Portas, Janelas, Peitoris e Vergas")
    st.caption("Você pode editar diretamente clicando nas linhas laranjas (Portas) e azuis (Janelas) no gráfico 3D ou usar a tabela completa abaixo.")

    pe = cfg["padrao_esquadrias"]
    with st.expander("📐 Padrões Globais (Aplicar em Lote se desejar)", expanded=False):
        cp1, cp2, cp3, cp4, cp5, cp6 = st.columns(6)
        pe["soleira_porta"] = cp1.number_input("Soleira Porta (m)", 0.0, 0.50, float(pe["soleira_porta"]), 0.01)
        pe["altura_porta"] = cp2.number_input("Altura Porta (m)", 1.50, 3.50, float(pe["altura_porta"]), 0.05)
        pe["peitoril_janela"] = cp3.number_input("Peitoril Janela (m)", 0.0, 2.50, float(pe["peitoril_janela"]), 0.05)
        pe["altura_janela"] = cp4.number_input("Altura Janela (m)", 0.30, 3.00, float(pe["altura_janela"]), 0.05)
        pe["altura_verga"] = cp5.number_input("Alt. Verga/Contrav. (m)", 0.0, 0.40, float(pe["altura_verga"]), 0.02)
        pe["extensao_verga"] = cp6.number_input("Avanço Verga (m)", 0.0, 0.60, float(pe["extensao_verga"]), 0.05)

        if st.button("Aplicar Padrões Globais a Todas as Portas e Janelas", use_container_width=True):
            for esq in dados["esquadrias"]:
                esq["alt_verga"] = float(pe["altura_verga"])
                esq["ext_verga"] = float(pe["extensao_verga"])
                if esq["tipo"] == "Porta":
                    esq["peitoril"] = 0.0
                    esq["soleira"] = float(pe["soleira_porta"])
                    esq["altura"] = float(pe["altura_porta"])
                else:
                    esq["soleira"] = 0.0
                    esq["peitoril"] = float(pe["peitoril_janela"])
                    esq["altura"] = float(pe["altura_janela"])
            st.session_state.versao_editor_esq = st.session_state.get("versao_editor_esq", 0) + 1
            if callable(limpar_cache_fn):
                limpar_cache_fn()
            st.success("Padrões globais aplicados!")
            st.rerun()

    if dados["esquadrias"]:
        for e_n in dados["esquadrias"]:
            mesq_mod.normalizar_esquadria_campos(e_n)

        df_esq = pd.DataFrame(
            [
                {
                    "ativa": bool(e.get("ativa", True)),
                    "id": e["id"],
                    "tipo": e["tipo"],
                    "ambiente": e.get("ambiente", ""),
                    "tipologia": e["tipologia"],
                    "material": e["material"],
                    "sentido_abertura": e["sentido_abertura"],
                    "bandeira_fixa": bool(e.get("bandeira_fixa", False)),
                    "altura_bandeira": float(e.get("altura_bandeira", 0.0)),
                    "largura": float(e["largura"]),
                    "peitoril": float(e.get("peitoril", 0.0)),
                    "altura": float(e.get("altura", 2.10)),
                    "soleira": float(e.get("soleira", 0.0)),
                    "alt_verga": float(e.get("alt_verga", 0.10)),
                    "ext_verga": float(e.get("ext_verga", 0.30)),
                    "obs_manual": str(e.get("obs_manual", "")),
                    "layer": e.get("layer", ""),
                    "cx": float(e["cx"]),
                    "cy": float(e["cy"]),
                }
                for e in dados["esquadrias"]
            ]
        )

        ed_esq = st.data_editor(
            df_esq,
            use_container_width=True,
            hide_index=True,
            key=f"editor_esquadrias_v{st.session_state.get('versao_editor_esq', 0)}",
            column_config={
                "ativa": st.column_config.CheckboxColumn("Ativa"),
                "id": st.column_config.TextColumn("ID", disabled=True),
                "tipo": st.column_config.SelectboxColumn("Tipo", options=["Porta", "Janela"]),
                "ambiente": st.column_config.TextColumn("Ambiente"),
                "tipologia": st.column_config.SelectboxColumn("Tipologia / Abertura", options=mesq_mod.OPCOES_TIPOLOGIA_TODAS),
                "material": st.column_config.SelectboxColumn("Material / Preench.", options=mesq_mod.OPCOES_MATERIAL_TODAS),
                "sentido_abertura": st.column_config.SelectboxColumn("Sentido", options=mesq_mod.OPCOES_SENTIDO_ABERTURA),
                "bandeira_fixa": st.column_config.CheckboxColumn("Bandeira Fixa"),
                "altura_bandeira": st.column_config.NumberColumn("Alt. Band. (m)", min_value=0.0, max_value=1.20, step=0.05, format="%.2f"),
                "largura": st.column_config.NumberColumn("Largura (m)", min_value=0.35, max_value=5.0, step=0.05, format="%.2f"),
                "peitoril": st.column_config.NumberColumn("Peitoril Janela (m)", min_value=0.0, max_value=3.0, step=0.05, format="%.2f"),
                "altura": st.column_config.NumberColumn("Altura do Vão (m)", min_value=0.30, max_value=4.0, step=0.05, format="%.2f"),
                "soleira": st.column_config.NumberColumn("Soleira Porta (m)", min_value=0.0, max_value=0.50, step=0.005, format="%.3f"),
                "alt_verga": st.column_config.NumberColumn("Alt. Verga (m)", min_value=0.0, max_value=0.40, step=0.02, format="%.2f"),
                "ext_verga": st.column_config.NumberColumn("Avanço Verga (m)", min_value=0.0, max_value=0.60, step=0.05, format="%.2f"),
                "obs_manual": st.column_config.TextColumn("Obs. Extra"),
                "layer": st.column_config.TextColumn("Layer CAD", disabled=True),
                "cx": st.column_config.NumberColumn("X (m)", disabled=True, format="%.2f"),
                "cy": st.column_config.NumberColumn("Y (m)", disabled=True, format="%.2f"),
            },
        )

        for i, row in ed_esq.iterrows():
            esq_i = dados["esquadrias"][i]
            for col in ("ativa", "tipo", "ambiente", "tipologia", "material", "sentido_abertura", "bandeira_fixa", "altura_bandeira", "largura", "peitoril", "altura", "soleira", "alt_verga", "ext_verga", "obs_manual"):
                esq_i[col] = row[col]
            mesq_mod.normalizar_esquadria_campos(esq_i)
    else:
        st.warning("Nenhuma porta ou janela foi detectada nas layers selecionadas.")

    st.divider()
    st.subheader("🖼️ Galeria de Detalhes das Esquadrias (Prévia SVG -> Vetor 1:1 no DXF)")
    cg1, cg2, cg3 = st.columns([1.1, 1.0, 1.0])
    filtro_galeria = cg1.radio("Exibir na galeria:", ["Todas", "Portas", "Janelas"], horizontal=True, key="rad_filtro_gal_esq")
    agrupar_galeria = cg2.checkbox("Agrupar tipologias/medidas iguais", value=True, key="chk_agrupar_gal_esq")
    tema_escuro_svg = cg3.toggle("Fundo Escuro nas Prévias", value=True, key="tog_tema_svg_esq")

    esqs_gal = [
        e for e in dados.get("esquadrias", [])
        if e.get("ativa", True)
        and (
            filtro_galeria == "Todas"
            or (filtro_galeria == "Portas" and e.get("tipo") == "Porta")
            or (filtro_galeria == "Janelas" and e.get("tipo") == "Janela")
        )
    ]

    if esqs_gal:
        itens_svg = []
        if agrupar_galeria:
            grupos_svg = {}
            for e in esqs_gal:
                en = mesq_mod.normalizar_esquadria_campos(dict(e))
                ch = (en["tipo"], round(float(en.get("largura", 0.0)), 2), round(float(en.get("altura", 0.0)), 2), 0.0 if en["tipo"] == "Porta" else round(float(en.get("peitoril", 0.0)), 2), en["tipologia"], en["material"], en["bandeira_fixa"], round(float(en["altura_bandeira"]), 2))
                grupos_svg.setdefault(ch, []).append(en)
            for lst in sorted(grupos_svg.values(), key=lambda g: mesq_mod._chave_ordenacao_id(g[0].get("id", ""))):
                itens_svg.append((", ".join(str(x.get("id", "")) for x in lst), len(lst), lst[0]))
        else:
            for en in sorted([mesq_mod.normalizar_esquadria_campos(dict(e)) for e in esqs_gal], key=lambda x: mesq_mod._chave_ordenacao_id(x.get("id", ""))):
                itens_svg.append((str(en.get("id", "")), 1, en))

        cards_html = "".join(mesq_mod.gerar_svg_esquadria(ei, cod_label=cl, qtd=qi, largura_px=290, altura_px=255, tema_escuro=tema_escuro_svg) for cl, qi, ei in itens_svg)
        alt_gal = max(290, min(620, ((len(itens_svg) + 3) // 4) * 272 + 24))
        components.html("<div style='display:grid; grid-template-columns:repeat(auto-fill, minmax(285px, 1fr)); gap:10px; padding:4px;'>" + cards_html + "</div>", height=alt_gal, scrolling=True)

    st.divider()
    st.subheader("📋 Quadros de Esquadrias em DXF (Padrão Projeto Executivo)")
    cq1, cq2, cq3, cq4 = st.columns([1.3, 1.3, 1.1, 1.0])
    agrupar_quadro = cq1.checkbox("Agrupar medidas iguais (com Qtd.)", value=False, key="chk_agrupar_quadro_esq")
    incluir_obs_quadro = cq2.checkbox("Incluir coluna 'Material / Obs.'", value=True, key="chk_obs_quadro_esq")
    incluir_fundo_quadro = cq3.checkbox("Fundo cinza no cabeçalho", value=True, key="chk_fundo_quadro_esq")
    escala_quadro = cq4.number_input("Escala da Tabela", 0.25, 5.0, 1.0, 0.25, key="num_escala_quadro_esq")

    cd1, cd2, cd3 = st.columns([1.8, 1.0, 1.0])
    incluir_detalhes_dxf = cd1.checkbox("Incluir Elevações Cotadas das Esquadrias ao lado da Tabela (DXF 1:1)", value=True, key="chk_detalhes_dxf_esq")
    colunas_det_dxf = cd2.number_input("Colunas na Prancha de Detalhes", 1, 6, 3, 1, key="num_cols_det_esq")
    escala_det_dxf = cd3.number_input("Escala dos Detalhes", 0.25, 5.0, 1.0, 0.25, key="num_esc_det_esq")

    cols_p, rows_p, tot_p = mvc_mod.montar_dados_quadro_esquadrias(dados["esquadrias"], "Porta", agrupar_iguais=agrupar_quadro, incluir_obs=incluir_obs_quadro)
    cols_j, rows_j, tot_j = mvc_mod.montar_dados_quadro_esquadrias(dados["esquadrias"], "Janela", agrupar_iguais=agrupar_quadro, incluir_obs=incluir_obs_quadro)

    cp_prev, cj_prev = st.columns(2)
    with cp_prev:
        st.markdown(f"**🚪 Prévia — Quadro de Portas ({tot_p} un.)**")
        st.dataframe(pd.DataFrame(rows_p, columns=cols_p), use_container_width=True, hide_index=True)
    with cj_prev:
        st.markdown(f"**🪟 Prévia — Quadro de Janelas ({tot_j} un.)**")
        st.dataframe(pd.DataFrame(rows_j, columns=cols_j), use_container_width=True, hide_index=True)

    b_dl1, b_dl2, b_dl3 = st.columns(3)
    kw_det = dict(agrupar_iguais=agrupar_quadro, incluir_obs=incluir_obs_quadro, escala_tabela=escala_quadro, incluir_fundo=incluir_fundo_quadro, incluir_detalhes=incluir_detalhes_dxf, colunas_detalhes=int(colunas_det_dxf), escala_detalhes=escala_det_dxf)
    if tot_p > 0:
        b_dl1.download_button("⬇️ Baixar Tabela de Portas (.DXF)", data=mvc_mod.exportar_quadro_esquadrias_dxf(dados["esquadrias"], tipo_quadro="Porta", **kw_det), file_name="QUADRO_DE_PORTAS.dxf", mime="application/dxf", type="primary", use_container_width=True)
    else:
        b_dl1.button("⬇️ Baixar Tabela de Portas (.DXF)", disabled=True, use_container_width=True)
    if tot_j > 0:
        b_dl2.download_button("⬇️ Baixar Tabela de Janelas (.DXF)", data=mvc_mod.exportar_quadro_esquadrias_dxf(dados["esquadrias"], tipo_quadro="Janela", **kw_det), file_name="QUADRO_DE_JANELAS.dxf", mime="application/dxf", type="primary", use_container_width=True)
    else:
        b_dl2.button("⬇️ Baixar Tabela de Janelas (.DXF)", disabled=True, use_container_width=True)
    if (tot_p + tot_j) > 0:
        b_dl3.download_button("⬇️ Baixar Portas + Janelas (1 DXF)", data=mvc_mod.exportar_quadro_esquadrias_dxf(dados["esquadrias"], tipo_quadro="ambos", **kw_det), file_name="QUADRO_DE_ESQUADRIAS_COMPLETO.dxf", mime="application/dxf", use_container_width=True)
    else:
        b_dl3.button("⬇️ Baixar Portas + Janelas (1 DXF)", disabled=True, use_container_width=True)
