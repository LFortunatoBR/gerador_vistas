"""
Aba Modular: Caderno de Projetos Executivos em PDF A3 (ABNT NBR 16752 / NBR 6492 / NBR 16861).

Calibrado no padrão gráfico profissional dos cadernos executivos de arquitetura:
- Sub-aba 1: Carimbo Profissional (Estilo Limpo Branco ou Moderno), Logo, Fonte Arial & Penas ABNT
- Sub-aba 2: Seleção, Escala e Índice Automático das Pranchas do Caderno
- Sub-aba 3: Chamadas de Detalhamento (`DET. 01`, `DET. 02`...) com mapa 2D interativo
- Sub-aba 4: Gerar, Pré-visualizar e Baixar o Caderno Executivo em PDF A3 (Completo ou Prancha Individual)
"""

import base64
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from catalogos import catalogo_caderno_a3 as ca3
from motores import motor_caderno_pdf_a3 as mpdf
try:
    from motores import motor_diagramacao_2d as mdiag
except Exception:
    mdiag = None
try:
    from motores import motor_caderno_rcp_pdf as mrcp_pdf
except Exception:
    mrcp_pdf = None


def _filtrar_pranchas_vistas(pranchas: list[dict], dados: dict, cfg: dict) -> tuple[list[dict], list[str] | None]:
    if mrcp_pdf is not None and hasattr(mrcp_pdf, "filtrar_pranchas_caderno_por_ambientes"):
        return mrcp_pdf.filtrar_pranchas_caderno_por_ambientes(pranchas, dados, cfg)
    return list(pranchas), None


def renderizar_aba_caderno_executivo(
    dados: dict,
    cfg: dict,
    telhado_info: dict | None = None,
    cortes_salvos: list[dict] | None = None,
    limpar_cache_fn=None,
) -> None:
    st.subheader("📑 Caderno de Projetos Executivos em PDF (Folhas Dinâmicas A3–A0 + Tipografia ABNT + Diagramação 2D)")

    bloco = ca3.garantir_cfg_caderno_a3(cfg)
    car = bloco["carimbo"]
    sel = bloco["selecao"]
    tip = bloco["tipografia"]
    dados.setdefault("detalhes_executivo", [])

    _, _, desc_fonte = mpdf.registrar_fontes_arial(cfg)
    pranchas_prev_raw = mpdf.planejar_pranchas_caderno(dados, cfg, cortes_salvos=cortes_salvos)
    pranchas_prev, _ = _filtrar_pranchas_vistas(pranchas_prev_raw, dados, cfg)

    fmts_usados = sorted({str(p.get("formato", "A3")) for p in pranchas_prev}, key=lambda x: ca3.ORDEM_FORMATOS_ABNT.index(x) if x in ca3.ORDEM_FORMATOS_ABNT else 9)
    n_prom = sum(1 for p in pranchas_prev if p.get("alerta"))
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Pranchas Planejadas", f"{len(pranchas_prev)} folhas")
    k2.metric("Formatos ABNT Ativos", " + ".join(fmts_usados) if fmts_usados else "A3")
    k3.metric("Tipografia (Papel)", f"{float(tip.get('ambientes_mm', 2.2)):.1f} / {float(tip.get('cotas_mm', 2.0)):.1f} mm")
    k4.metric("Ajustes Automáticos", f"{n_prom} alerta(s)" if n_prom else "Tudo encaixado")

    sub_car, sub_pr, sub_diag, sub_det, sub_ger = st.tabs(
        [
            "🖋️ Folhas (A3–A0), Tipografia ABNT & Carimbo",
            f"📋 Seleção & Índice de Pranchas ({len(pranchas_prev)})",
            "📐 Diagramação 2D (Pré-Plotagem)",
            f"🔍 Chamadas de Detalhamento ({len(dados['detalhes_executivo'])})",
            "🚀 Gerar & Baixar Caderno PDF",
        ]
    )

    # ==========================================================================
    # SUB-ABA 1: CARIMBO PROFISSIONAL, LOGO, FONTE ARIAL & PENAS NORMATIVAS
    # ==========================================================================
    with sub_car:
        st.markdown("### 📏 1. Formato de Folha Dinâmico (ABNT NBR 16752: A3 ➔ A2 ➔ A1 ➔ A0)")
        cf1, cf2, cf3 = st.columns([0.9, 1.8, 0.95])
        idx_fb = ca3.ORDEM_FORMATOS_ABNT.index(sel["formato_folha_base"]) if sel.get("formato_folha_base") in ca3.ORDEM_FORMATOS_ABNT else 0
        sel["formato_folha_base"] = cf1.selectbox(
            "Folha Base Preferencial:",
            ca3.ORDEM_FORMATOS_ABNT,
            index=idx_fb,
            format_func=lambda k: ca3.FORMATOS_FOLHA_ABNT[k]["nome"],
            key="cad_fmt_base",
        )
        idx_ma = ca3.MODOS_AJUSTE_FOLHA.index(sel["modo_ajuste_folha"]) if sel.get("modo_ajuste_folha") in ca3.MODOS_AJUSTE_FOLHA else 0
        sel["modo_ajuste_folha"] = cf2.selectbox(
            "Quando o projeto não couber na folha:",
            ca3.MODOS_AJUSTE_FOLHA,
            index=idx_ma,
            key="cad_modo_ajuste_folha",
            help="Em 'Priorizar Escala', se você fixar 1:50 ou 1:75 e não couber em A3, o programa promove automaticamente apenas aquela prancha para A2, A1 ou A0.",
        )
        sel["permitir_rotacao_90"] = cf3.checkbox(
            "🔄 Rotacionar 90° se couber melhor",
            value=bool(sel.get("permitir_rotacao_90", True)),
            key="cad_rot90_auto",
            help="Em terrenos compridos, rotacionar a planta 90° (junto com o Norte) permite escalas maiores ou folhas menores.",
        )

        st.markdown("### 🔤 2. Tipografia Anotativa ABNT (NBR 16861 / ISO 3098 — Altura Real em mm no Papel)")
        st.caption(
            f"**Fonte ativa:** `{desc_fonte}` • Na norma ABNT, o tamanho das letras é definido em **milímetros no papel plotado** "
            "(constante em qualquer escala: `1,8 mm` mínimo, `2,0–2,5 mm` padrão para cotas/ambientes, `3,5+ mm` títulos)."
        )
        op_pres_tip = list(ca3.PRESETS_TIPOGRAFIA_ABNT.keys())
        ct1, ct2 = st.columns([1.6, 1.0])
        idx_pt = op_pres_tip.index(tip["preset"]) if tip.get("preset") in op_pres_tip else 0
        preset_novo = ct1.selectbox("Preset Normativo de Letras:", op_pres_tip, index=idx_pt, key="cad_tip_preset")
        if preset_novo != tip.get("preset"):
            tip["preset"] = preset_novo
            vals_p = ca3.PRESETS_TIPOGRAFIA_ABNT.get(preset_novo)
            if isinstance(vals_p, dict):
                tip.update(vals_p)
                st.rerun()
        tip["fator_global"] = ct2.slider("Multiplicador Global de Letras:", 0.65, 1.60, float(tip.get("fator_global", 1.0)), 0.05, format="%.2f×", key="cad_tip_fator")

        m1, m2, m3, m4, m5 = st.columns(5)
        tip["ambientes_mm"] = m1.number_input("Ambientes (mm)", 1.0, 5.0, float(tip.get("ambientes_mm", 2.2)), 0.1, format="%.1f", key="cad_tip_amb")
        tip["subtitulo_amb_mm"] = m2.number_input("Área/PD (mm)", 0.9, 4.0, float(tip.get("subtitulo_amb_mm", 1.8)), 0.1, format="%.1f", key="cad_tip_sub")
        tip["cotas_mm"] = m3.number_input("Cotas (mm)", 1.0, 4.5, float(tip.get("cotas_mm", 2.0)), 0.1, format="%.1f", key="cad_tip_cota")
        tip["simbolos_mm"] = m4.number_input("Portas/Símbolos (mm)", 1.0, 4.0, float(tip.get("simbolos_mm", 1.8)), 0.1, format="%.1f", key="cad_tip_simb")
        tip["titulos_mm"] = m5.number_input("Títulos (mm)", 1.8, 7.0, float(tip.get("titulos_mm", 3.5)), 0.2, format="%.1f", key="cad_tip_tit")
        tip_pts_now = ca3.resolver_tipografia_pt(cfg)
        st.caption(
            f"Equivalente efetivo no PDF: Ambientes `{tip_pts_now['ambientes_pt']:.1f} pt` • Área/PD `{tip_pts_now['subtitulo_amb_pt']:.1f} pt` • "
            f"Cotas `{tip_pts_now['cotas_pt']:.1f} pt` • Esquadrias/Símbolos `{tip_pts_now['simbolos_pt']:.1f} pt`."
        )

        st.divider()
        st.markdown("### 🖋️ 3. Carimbo Profissional, Logotipo & Penas ABNT")

        cs_e1, cs_e2 = st.columns(2)
        idx_ec = ca3.ESTILOS_CARIMBO.index(car["estilo_carimbo"]) if car.get("estilo_carimbo") in ca3.ESTILOS_CARIMBO else 0
        car["estilo_carimbo"] = cs_e1.selectbox("Estilo Visual do Carimbo", ca3.ESTILOS_CARIMBO, index=idx_ec, key="cad_car_est")
        idx_mp = ca3.MODOS_PLOTAGEM_PDF.index(car["modo_plotagem"]) if car.get("modo_plotagem") in ca3.MODOS_PLOTAGEM_PDF else 0
        car["modo_plotagem"] = cs_e2.selectbox("Perfil de Penas / Plotagem", ca3.MODOS_PLOTAGEM_PDF, index=idx_mp, key="cad_car_modo")

        c1, c2, c3, c4 = st.columns([1.3, 1.0, 0.75, 0.95])
        car["escritorio"] = c1.text_input("Nome do Escritório / Título", value=car["escritorio"], key="cad_car_esc")
        car["responsavel"] = c2.text_input("Arquiteto(a) Responsável", value=car["responsavel"], key="cad_car_resp")
        car["registro_cau"] = c3.text_input("CAU / CREA", value=car["registro_cau"], key="cad_car_cau")
        car["email"] = c4.text_input("E-mail (Opcional)", value=car.get("email", ""), key="cad_car_email")

        c5, c6, c7 = st.columns([1.2, 1.1, 1.1])
        car["cliente"] = c5.text_input("Clientes / Proprietário", value=car["cliente"], key="cad_car_cli")
        car["projeto"] = c6.text_input("Título do Projeto", value=car["projeto"], key="cad_car_proj")
        car["obra_endereco"] = c7.text_input("Endereço / Local da Obra", value=car["obra_endereco"], key="cad_car_end")

        c8, c9, c10, c11 = st.columns([1.0, 0.65, 0.85, 1.3])
        car["fase"] = c8.text_input("Etapa", value=car["fase"], key="cad_car_fase")
        car["revisao"] = c9.text_input("Rev.", value=car["revisao"], key="cad_car_rev")
        car["data"] = c10.text_input("Data", value=car["data"], key="cad_car_data")
        car["arquivo_ref"] = c11.text_input("Arquivo de Referência", value=car.get("arquivo_ref", "Projeto_Executivo.dwg"), key="cad_car_arq")

        car["marcas_dobramento"] = st.checkbox("Incluir marcas de dobramento ABNT NBR 16752 (A3 → A4)", value=bool(car.get("marcas_dobramento", True)), key="cad_car_dobr")
        car["notas_gerais"] = st.text_area("Notas Gerais Padrão (coluna lateral de todas as pranchas)", value=car["notas_gerais"], height=80, key="cad_car_notas")

        col_up1, col_up2 = st.columns(2)
        with col_up1:
            up_logo = st.file_uploader("Logotipo do Escritório no Carimbo (PNG / JPG — opcional)", type=["png", "jpg", "jpeg"], key="cad_up_logo")
            if up_logo is not None:
                car["logo_b64"] = base64.b64encode(up_logo.read()).decode("ascii")
                st.success("Logotipo salvo no carimbo!")
            if car.get("logo_b64") and st.button("🗑️ Remover Logotipo", key="cad_del_logo"):
                car["logo_b64"] = ""
                st.rerun()

        with col_up2:
            up_ttf = st.file_uploader("Upload de Fonte Arial (`arial.ttf` — opcional no Linux/Cloud)", type=["ttf"], key="cad_up_arial")
            if up_ttf is not None:
                bloco["fonte_arial_b64"] = base64.b64encode(up_ttf.read()).decode("ascii")
                st.success("Fonte Arial TrueType carregada!")
            up_ttf_b = st.file_uploader("Upload de Arial Negrito (`arialbd.ttf` — opcional)", type=["ttf"], key="cad_up_arial_b")
            if up_ttf_b is not None:
                bloco["fonte_arial_bold_b64"] = base64.b64encode(up_ttf_b.read()).decode("ascii")
                st.success("Fonte Arial Bold carregada!")

        with st.expander("✒️ Tabela de Penas Normativas ABNT NBR 6492 / NBR 16861 (mm) — Personalizável", expanded=False):
            df_pen = pd.DataFrame(
                [
                    {"chave": k, "descricao": spec["desc"], "espessura_mm": float(bloco["penas_mm"].get(k, spec["mm"]))}
                    for k, spec in ca3.PENAS_ABNT_PADRAO.items()
                ]
            )
            ed_pen = st.data_editor(
                df_pen,
                use_container_width=True,
                hide_index=True,
                key="ed_penas_abnt_a3",
                column_config={
                    "chave": st.column_config.TextColumn("Pena", disabled=True),
                    "descricao": st.column_config.TextColumn("Aplicação Normativa", disabled=True),
                    "espessura_mm": st.column_config.NumberColumn("Espessura (mm)", min_value=0.08, max_value=1.20, step=0.02, format="%.2f"),
                },
            )
            for _, r in ed_pen.iterrows():
                if pd.notna(r.get("espessura_mm")):
                    bloco["penas_mm"][r["chave"]] = round(float(r["espessura_mm"]), 2)

    # ==========================================================================
    # SUB-ABA 2: SELEÇÃO DE PRANCHAS, ESCALAS E ÍNDICE AUTOMÁTICO
    # ==========================================================================
    with sub_pr:
        cs1, cs2, cs3, cs4 = st.columns(4)
        idx_ep = ca3.ESCALAS_PLANTA.index(sel["escala_planta"]) if sel.get("escala_planta") in ca3.ESCALAS_PLANTA else 0
        sel["escala_planta"] = cs1.selectbox("Escala Padrão das Plantas", ca3.ESCALAS_PLANTA, index=idx_ep, key="cad_esc_pl")
        idx_ev = ca3.ESCALAS_VISTA.index(sel["escala_vistas"]) if sel.get("escala_vistas") in ca3.ESCALAS_VISTA else 0
        sel["escala_vistas"] = cs2.selectbox("Escala Padrão Cortes/Vistas", ca3.ESCALAS_VISTA, index=idx_ev, key="cad_esc_vis")
        sel["incluir_planta_na_prancha_vistas"] = cs3.checkbox("Planta Ampliada junto às Vistas (padrão executivo)", value=bool(sel.get("incluir_planta_na_prancha_vistas", True)), key="cad_pl_vis")
        sel["max_ambientes_vistas"] = cs4.number_input("Limite Ambientes Vistas (0=Todos)", 0, 50, int(sel.get("max_ambientes_vistas", 0)), 1, key="cad_max_amb_v")
        sel["incluir_paginacao_nas_vistas"] = st.checkbox("Projetar Paginação de Revestimentos dentro das Vistas Internas", value=bool(sel.get("incluir_paginacao_nas_vistas", True)), key="cad_pag_vis")

        st.markdown("**Selecione as disciplinas e pranchas que entrarão no Caderno A3:**")
        g1, g2, g3, g4 = st.columns(4)
        with g1:
            st.markdown("*Arquitetura Base*")
            sel["capa_indice"] = st.checkbox("Capa & Índice Geral", value=bool(sel.get("capa_indice", True)), key="cad_s_capa")
            sel["arq_planta"] = st.checkbox("ARQ-01: Planta Baixa + Chamadas", value=bool(sel.get("arq_planta", True)), key="cad_s_pl")
            sel["arq_cobertura"] = st.checkbox("ARQ-02: Cobertura / Caimentos", value=bool(sel.get("arq_cobertura", True)), key="cad_s_cob")
            sel["arq_cortes"] = st.checkbox("ARQ-03: Cortes Executivos", value=bool(sel.get("arq_cortes", True)), key="cad_s_cort")
            sel["arq_fachadas"] = st.checkbox("ARQ-04/05: 4 Fachadas", value=bool(sel.get("arq_fachadas", True)), key="cad_s_fach")
        with g2:
            st.markdown("*Vistas & Acabamentos*")
            sel["arq_vistas_internas"] = st.checkbox("VIS-XX: Detalhamento por Amb.", value=bool(sel.get("arq_vistas_internas", True)), key="cad_s_vis")
            sel["arq_esquadrias"] = st.checkbox("ESQ-01: Quadros Portas/Janelas", value=bool(sel.get("arq_esquadrias", True)), key="cad_s_esq")
            sel["pag_pisos"] = st.checkbox("PAG-01: Paginação de Pisos", value=bool(sel.get("pag_pisos", True)), key="cad_s_ppis")
            sel["pag_paredes"] = st.checkbox("PAG-02: Paginação Paredes & Pintura", value=bool(sel.get("pag_paredes", True)), key="cad_s_ppar")
        with g3:
            st.markdown("*Instalações Complementares*")
            sel["forro_luz"] = st.checkbox("ILU-01: Forro, Luz & HVAC", value=bool(sel.get("forro_luz", True)), key="cad_s_ilu")
            sel["ele_planta"] = st.checkbox("ELE-01: Planta Elétrica NBR 5410", value=bool(sel.get("ele_planta", True)), key="cad_s_el1")
            sel["ele_quadros"] = st.checkbox("ELE-02: Quadro Cargas Elétrica", value=bool(sel.get("ele_quadros", True)), key="cad_s_el2")
            sel["hid_planta"] = st.checkbox("HID-01: Planta Hidrossanitária", value=bool(sel.get("hid_planta", True)), key="cad_s_hd1")
            sel["hid_memorial"] = st.checkbox("HID-02: Dimensionamento Hidráulica", value=bool(sel.get("hid_memorial", True)), key="cad_s_hd2")
        with g4:
            st.markdown("*Interiores, Detalhes & BIM*")
            sel["marc_marm"] = st.checkbox("INT-01: Marcenaria & Marmoraria", value=bool(sel.get("marc_marm", True)), key="cad_s_int")
            sel["detalhes_ampliados"] = st.checkbox("DET-XX: Pranchas de Detalhamento", value=bool(sel.get("detalhes_ampliados", True)), key="cad_s_det")
            sel["orc_ifc4"] = st.checkbox("ORC-01: Quantitativos IFC4 & Orç.", value=bool(sel.get("orc_ifc4", True)), key="cad_s_orc")

        # Resumo sincronizado (fonte única de verdade = Matriz de Ambientes no painel superior)
        pranchas_att_raw = mpdf.planejar_pranchas_caderno(dados, cfg, cortes_salvos=cortes_salvos)
        pranchas_att, ambs_vis_sel = _filtrar_pranchas_vistas(pranchas_att_raw, dados, cfg)
        if sel.get("arq_vistas_internas", True) and ambs_vis_sel is not None:
            st.caption(
                f"📐 **Ambientes ativos para Vistas Internas (`VIS-XX`):** `{len(ambs_vis_sel)}` "
                f"({', '.join(ambs_vis_sel[:8]) + ('...' if len(ambs_vis_sel) > 8 else '') if ambs_vis_sel else 'Nenhum marcado'}) — "
                f"ajuste na coluna **📐 Vistas (VIS)** da Matriz no painel superior."
            )
        st.markdown(f"**📑 Prévia do Índice do Caderno Base ({len(pranchas_att)} pranchas):**")
        alertas_idx = [f"**{p['codigo']}**: {p['alerta']}" for p in pranchas_att if p.get("alerta")]
        if alertas_idx:
            st.info("📏 **Adaptações automáticas de Folha / Escala aplicadas:** " + "  |  ".join(alertas_idx[:6]))
        st.dataframe(
            pd.DataFrame([
                {
                    "Nº": f"{i:02d}/{len(pranchas_att):02d}",
                    "Código": p["codigo"],
                    "Folha ABNT": str(p.get("formato", sel.get("formato_folha_base", "A3"))),
                    "Escala": p["escala"],
                    "Rot.": "90°" if p.get("rot90") else "0°",
                    "Disciplina": p["disciplina"],
                    "Conteúdo": p["titulo"],
                    "Ajuste Automático": p.get("alerta") or "OK",
                }
                for i, p in enumerate(pranchas_att, start=1)
            ]),
            use_container_width=True,
            hide_index=True,
        )

    # ==========================================================================
    # SUB-ABA 3: DIAGRAMAÇÃO 2D INTERATIVA (PRÉ-PLOTAGEM WYSIWYG)
    # ==========================================================================
    with sub_diag:
        st.caption(
            "Posicione manualmente **rótulos de ambientes, Rosas de Vistas, portas/janelas, Símbolo de Norte, cortes, cotas** "
            "e também os **rótulos individuais de Elétrica (`ELE-01`), Luminárias/HVAC (`ILU-01`) e Hidráulica (`HID-01`)** "
            "diretamente sobre a folha real (**A3 / A2 / A1 / A0**). O PDF sairá fiel ao seu ajuste e fica salvo no projeto!"
        )
        tipos_planta = {"ARQ_PLANTA", "ARQ_COBERTURA", "PAG_PISOS", "FORRO_LUZ", "ELE_PLANTA", "HID_PLANTA"}
        pr_editaveis = [p for p in pranchas_att if p.get("tipo") in tipos_planta]
        if not pr_editaveis:
            st.info("Marque ao menos uma planta baixa (ex.: `ARQ-01`, `ARQ-02`, `ELE-01`, `HID-01`) na aba de Seleção para diagramar.")
        elif mdiag is None:
            st.warning("Módulo `motores/motor_diagramacao_2d.py` não encontrado.")
        else:
            b_g_d = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]
            cortes_diag = list(cortes_salvos or [])
            if not cortes_diag:
                cortes_diag = [
                    {"nome": "CORTE LONGITUDINAL A - B", "tipo": "corte", "x1": float(b_g_d[0]) - 0.6, "y1": 0.5 * (float(b_g_d[1]) + float(b_g_d[3])), "x2": float(b_g_d[2]) + 0.6, "y2": 0.5 * (float(b_g_d[1]) + float(b_g_d[3]))},
                    {"nome": "CORTE TRANSVERSAL C - D", "tipo": "corte", "x1": 0.5 * (float(b_g_d[0]) + float(b_g_d[2])), "y1": float(b_g_d[1]) - 0.6, "x2": 0.5 * (float(b_g_d[0]) + float(b_g_d[2])), "y2": float(b_g_d[3]) + 0.6},
                ]

            cd1, cd2 = st.columns([1.8, 1.0])
            op_ed_p = [f"{p['codigo']} — {p['titulo']} [{p.get('formato','A3')} • {p['escala']}]" for p in pr_editaveis]
            idx_ed_p = cd1.selectbox("Prancha para diagramar:", range(len(pr_editaveis)), format_func=lambda k: op_ed_p[k], key="cad_diag_sel_prancha")
            pr_alvo = pr_editaveis[idx_ed_p]
            n_salvos_p = len(mdiag.obter_layout_prancha(dados, pr_alvo["codigo"]))
            cd2.metric("Ajustes Salvos Nesta Prancha", f"{n_salvos_p} itens" if n_salvos_p else "Automático")

            st.markdown(
                "<style>div[data-testid='stTextInput']:has(input[aria-label='bridge_diag_2d_hidden']){display:none!important;}</style>",
                unsafe_allow_html=True,
            )
            st.text_input("bridge_diag_2d_hidden", key="bridge_diag_2d_input", label_visibility="collapsed")

            cena_2d = mdiag.extrair_cena_diagramacao_2d(dados, cfg, pr_alvo, cortes_diag, bridge_label="bridge_diag_2d_hidden")
            if cena_2d.get("alerta"):
                st.info(f"📏 {cena_2d['alerta']}")
            html_2d = mdiag.gerar_html_editor_diagramacao_2d(cena_2d)
            components.html(html_2d, height=640, scrolling=False)

    # ==========================================================================
    # SUB-ABA 3: CHAMADAS DE DETALHAMENTO (`DET. 01`, `DET. 02`...)
    # ==========================================================================
    with sub_det:
        st.caption(
            "Cadastre chamadas de detalhe (`DET. 01`, `DET. 02`...) sobre a Planta Baixa. "
            "Cada chamada desenha a **marcação tracejada + bolha normativa (`DET. 01 / DET-01`)** na planta `ARQ-01` "
            "e gera automaticamente a prancha ampliada em escala (`1:25`, `1:20`, `1:15` ou `1:10`) com recorte vetorial!"
        )

        bd1, bd2 = st.columns([1.2, 1.3])
        if bd1.button("✨ Sugerir Chamadas de Detalhe Automáticas (Áreas Molhadas 1:25)", type="primary", use_container_width=True, key="btn_sug_dets"):
            msg_d = mpdf.sugerir_detalhes_automaticos(dados, cfg)
            st.toast(msg_d, icon="🔍")
            st.rerun()

        with bd2.popover("➕ Adicionar Nova Chamada de Detalhe (Ambiente ou Manual)", use_container_width=True):
            nomes_a = [a["nome"] for a in dados.get("ambientes", [])]
            amb_ref_n = st.selectbox("Preencher recorte a partir do Ambiente:", ["(Coordenadas Manuais)"] + nomes_a, key="pop_det_amb")
            b_g = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]
            dx0, dy0, dx1, dy1 = float(b_g[0]), float(b_g[1]), float(b_g[0]) + 3.0, float(b_g[1]) + 3.0
            tit_def = "Ampliação de Detalhe"
            if amb_ref_n != "(Coordenadas Manuais)":
                ao = next((a for a in dados["ambientes"] if a["nome"] == amb_ref_n), None)
                if ao:
                    ab = ao["bounds"]
                    dx0, dy0, dx1, dy1 = ab[0] - 0.25, ab[1] - 0.25, ab[2] + 0.25, ab[3] + 0.25
                    tit_def = f"Detalhamento — {amb_ref_n}"
            tit_n = st.text_input("Título do Detalhe:", value=tit_def, key="pop_det_tit")
            esc_n = st.selectbox("Escala do Detalhe:", ca3.ESCALAS_DETALHE, index=0, key="pop_det_esc")
            form_n = st.selectbox("Formato da Chamada:", ["Retângulo Tracejado", "Círculo Tracejado"], key="pop_det_form")
            cx1, cx2 = st.columns(2)
            x0_n = cx1.number_input("X0 (m)", value=float(round(dx0, 2)), step=0.10, key="pop_det_x0")
            y0_n = cx2.number_input("Y0 (m)", value=float(round(dy0, 2)), step=0.10, key="pop_det_y0")
            x1_n = cx1.number_input("X1 (m)", value=float(round(dx1, 2)), step=0.10, key="pop_det_x1")
            y1_n = cx2.number_input("Y1 (m)", value=float(round(dy1, 2)), step=0.10, key="pop_det_y1")
            not_n = st.text_input("Nota Executiva deste Detalhe (opcional):", value="", key="pop_det_nota")
            if st.button("➕ Criar Chamada de Detalhe", type="primary", use_container_width=True, key="btn_criar_det"):
                idx_d = len(dados["detalhes_executivo"]) + 1
                dados["detalhes_executivo"].append(
                    ca3.criar_chamada_detalhe(
                        idx=idx_d, titulo=tit_n, origem="Planta Baixa",
                        ambiente_ref="" if amb_ref_n == "(Coordenadas Manuais)" else amb_ref_n,
                        x0=x0_n, y0=y0_n, x1=x1_n, y1=y1_n, escala=esc_n, formato_chamada=form_n, notas=not_n,
                    )
                )
                st.rerun()

        col_dt, col_dm = st.columns([1.2, 1.1])
        with col_dt:
            if dados["detalhes_executivo"]:
                df_d = pd.DataFrame(dados["detalhes_executivo"])
                ed_d = st.data_editor(
                    df_d[["ativo", "id", "titulo", "escala", "formato_chamada", "x0", "y0", "x1", "y1", "incluir_paginacao", "incluir_eletrica", "incluir_hidraulica", "notas"]],
                    use_container_width=True,
                    hide_index=True,
                    num_rows="dynamic",
                    key="ed_detalhes_executivo_a3",
                    column_config={
                        "ativo": st.column_config.CheckboxColumn("Ativo"),
                        "id": st.column_config.TextColumn("Cód."),
                        "titulo": st.column_config.TextColumn("Título do Detalhe"),
                        "escala": st.column_config.SelectboxColumn("Escala", options=ca3.ESCALAS_DETALHE),
                        "formato_chamada": st.column_config.SelectboxColumn("Chamada", options=["Retângulo Tracejado", "Círculo Tracejado"]),
                        "x0": st.column_config.NumberColumn("X0", step=0.10, format="%.2f"),
                        "y0": st.column_config.NumberColumn("Y0", step=0.10, format="%.2f"),
                        "x1": st.column_config.NumberColumn("X1", step=0.10, format="%.2f"),
                        "y1": st.column_config.NumberColumn("Y1", step=0.10, format="%.2f"),
                        "incluir_paginacao": st.column_config.CheckboxColumn("Pag."),
                        "incluir_eletrica": st.column_config.CheckboxColumn("Elét."),
                        "incluir_hidraulica": st.column_config.CheckboxColumn("Hidr."),
                        "notas": st.column_config.TextColumn("Nota Executiva"),
                    },
                )
                novos_d = []
                for idx_r, r in ed_d.iterrows():
                    novos_d.append(
                        ca3.criar_chamada_detalhe(
                            idx=idx_r + 1,
                            titulo=str(r.get("titulo") or f"Detalhe {idx_r+1:02d}"),
                            origem="Planta Baixa",
                            x0=float(r.get("x0") or 0.0),
                            y0=float(r.get("y0") or 0.0),
                            x1=float(r.get("x1") or 3.0),
                            y1=float(r.get("y1") or 3.0),
                            escala=str(r.get("escala") or "1:25"),
                            formato_chamada=str(r.get("formato_chamada") or "Retângulo Tracejado"),
                            incluir_paginacao=bool(r.get("incluir_paginacao", True)),
                            incluir_eletrica=bool(r.get("incluir_eletrica", True)),
                            incluir_hidraulica=bool(r.get("incluir_hidraulica", True)),
                            notas=str(r.get("notas") or ""),
                        )
                    )
                    novos_d[-1]["ativo"] = bool(r.get("ativo", True))
                    if str(r.get("id") or "").strip():
                        novos_d[-1]["id"] = str(r["id"]).strip()
                dados["detalhes_executivo"] = novos_d
            else:
                st.info("Nenhuma chamada de detalhe cadastrada ainda. Use **✨ Sugerir Chamadas de Detalhe Automáticas** ou adicione manualmente acima.")

        with col_dm:
            st.plotly_chart(mpdf.criar_figura_chamadas_detalhe_2d(dados), use_container_width=True)

    # ==========================================================================
    # SUB-ABA 4: GERAR, PRÉ-VISUALIZAR E BAIXAR O CADERNO EXECUTIVO PDF A3
    # ==========================================================================
    with sub_ger:
        pranchas_ger_raw = pranchas_att_raw
        pranchas_ger = pranchas_att
        op_cods = [f"{p['codigo']} — {p['titulo']}" for p in pranchas_ger]
        n_ex_est = 0
        if mrcp_pdf is not None and hasattr(mrcp_pdf, "tem_pranchas_extras_selecionadas"):
            _, n_ex_est = mrcp_pdf.tem_pranchas_extras_selecionadas(dados, cfg)

        cg1, cg2 = st.columns([1.3, 1.1])
        lbl_btn_full = (
            f"🚀 Gerar Caderno Executivo Completo ({len(pranchas_ger)} Base + ~{n_ex_est} Extras A3)"
            if n_ex_est > 0 else f"🚀 Gerar Caderno Executivo Completo ({len(pranchas_ger)} Pranchas A3 em PDF)"
        )
        if cg1.button(lbl_btn_full, type="primary", use_container_width=True, key="btn_gerar_pdf_a3_full"):
            with st.spinner("Renderizando pranchas vetoriais em escala A3 (ABNT NBR 16752)..."):
                cods_filt = [p["codigo"] for p in pranchas_ger] if (len(pranchas_ger) < len(pranchas_ger_raw) and len(pranchas_ger) > 0) else None
                pdf_bytes, pr_out, f_desc = mpdf.gerar_caderno_executivo_pdf_a3(
                    dados, cfg, telhado_info=telhado_info, cortes_salvos=cortes_salvos, codigos_filtro=cods_filt
                )
                n_anex = 0
                if mrcp_pdf is not None and hasattr(mrcp_pdf, "anexar_pranchas_selecionadas_ao_pdf"):
                    pdf_bytes, n_anex = mrcp_pdf.anexar_pranchas_selecionadas_ao_pdf(pdf_bytes, dados, cfg)
            tot_fls = len(pr_out) + n_anex
            st.session_state["caderno_pdf_a3_cache"] = {
                "bytes": pdf_bytes,
                "pranchas": pr_out,
                "n_anexadas": n_anex,
                "total_folhas": tot_fls,
                "fonte": f_desc,
                "nome_arq": f"CADERNO_EXECUTIVO_A3_{str(car.get('revisao', 'R00')).upper()}.pdf",
            }
            st.toast(f"Caderno A3 pronto com {tot_fls} pranchas vetoriais!", icon="📑")

        with cg2:
            if op_cods:
                sel_indiv = st.selectbox("Ou gerar somente 1 prancha de teste:", op_cods, key="sel_prancha_teste_a3")
                if st.button("📄 Gerar Somente Prancha Selecionada", use_container_width=True, key="btn_gerar_1_a3"):
                    cod_alvo = sel_indiv.split(" — ")[0].strip()
                    with st.spinner(f"Renderizando prancha {cod_alvo}..."):
                        pdf_1, pr_1, f_desc1 = mpdf.gerar_caderno_executivo_pdf_a3(
                            dados, cfg, telhado_info=telhado_info, cortes_salvos=cortes_salvos, codigos_filtro=[cod_alvo]
                        )
                    st.session_state["caderno_pdf_a3_cache"] = {
                        "bytes": pdf_1,
                        "pranchas": pr_1,
                        "n_anexadas": 0,
                        "total_folhas": len(pr_1),
                        "fonte": f_desc1,
                        "nome_arq": f"PRANCHA_{cod_alvo}_A3.pdf",
                    }

        cache_pdf = st.session_state.get("caderno_pdf_a3_cache")
        if cache_pdf and cache_pdf.get("bytes"):
            tot_c = int(cache_pdf.get("total_folhas") or len(cache_pdf.get("pranchas") or []))
            n_ax_c = int(cache_pdf.get("n_anexadas") or 0)
            det_ax = f" ({len(cache_pdf.get('pranchas') or [])} base + {n_ax_c} detalhamentos anexos)" if n_ax_c > 0 else ""
            st.success(
                f"✅ PDF A3 Vetorial pronto: **{tot_c} prancha(s)**{det_ax} • "
                f"**{len(cache_pdf['bytes']) / 1024:.1f} KB** • Fonte: `{cache_pdf['fonte']}`"
            )
            st.download_button(
                f"⬇️ Baixar {cache_pdf['nome_arq']} (PDF A3 Paisagem)",
                data=cache_pdf["bytes"],
                file_name=cache_pdf["nome_arq"],
                mime="application/pdf",
                type="primary",
                use_container_width=True,
                key="dl_caderno_pdf_a3_final",
            )

            pdf_doc = None
            try:
                import pypdfium2 as pdfium
                pdf_doc = pdfium.PdfDocument(cache_pdf["bytes"])
                n_pg = len(pdf_doc)
                if n_pg >= 1:
                    pg_idx = st.slider("Pré-visualizar folha gerada:", 1, n_pg, 1, key="sld_prev_pdf_a3") - 1
                    page = pdf_doc[pg_idx]
                    pil_img = page.render(scale=1.25).to_pil()
                    lbl_p = f"{cache_pdf['pranchas'][pg_idx]['codigo']} ({cache_pdf['pranchas'][pg_idx]['titulo']})" if pg_idx < len(cache_pdf['pranchas']) else "Prancha Anexa (Detalhamento 1:25 / Complementar)"
                    st.image(pil_img, caption=f"Prévia A3 — Folha {pg_idx + 1}/{n_pg}: {lbl_p}", use_container_width=True)
            except Exception:
                st.caption("Abra o PDF baixado para visualizar as pranchas vetoriais em zoom infinito na escala real do A3.")
            finally:
                if pdf_doc is not None:
                    try:
                        pdf_doc.close()
                    except Exception:
                        pass
