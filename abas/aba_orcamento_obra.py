"""
Aba Modular: Quantitativos BIM / IFC4 e Orçamento Estimado de Materiais de Obra.

Integra `orcamento_obras.py` + `biblioteca_materiais.json` diretamente ao modelo BIM 3D:
- Sub-aba 1: Quantitativos IFC4 (`IfcWall` com pareamento geométrico, `IfcSlab`, `IfcRoof`,
  `IfcColumn`, `IfcBeam`, `IfcCovering`) + calculadoras rápidas de traço + auditor de `.ifc` externo
- Sub-aba 2: Banco de Dados Editável de Materiais & Preços de Mercado (+ Import/Export JSON)
- Sub-aba 3: Orçamento Consolidado (Obra Bruta + Revestimentos + Rejunte + Argamassa + Pintura)
  com gráfico por disciplina e exportação em DXF 1:1 (Planta + Vistas + Tabelas) e CSV
"""

import json
import pandas as pd
import plotly.express as px
import streamlit as st

from catalogos.catalogo_materiais_obra import (
    OPCOES_TIJOLOS_BLOCOS,
    garantir_catalogos_obra_no_cfg,
)
from motores import motor_hidraulica as mhidro
from motores import motor_paginacao_revestimentos as mpag
from motores import motor_quantitativos_ifc as mqifc


def renderizar_aba_orcamento_obra(
    dados: dict,
    cfg: dict,
    limpar_cache_fn=None,
) -> None:
    st.subheader("💰 Quantitativos BIM / IFC4 & Orçamento Estimado de Materiais de Obra")

    bloco_mat = garantir_catalogos_obra_no_cfg(cfg)
    p_obra = bloco_mat["parametros_obra"]

    sub_qto, sub_db, sub_orc = st.tabs(
        [
            "🏗️ Quantitativos IFC4 (Alvenaria, Lajes, Telhado)",
            f"📚 Banco de Materiais & Preços ({len(bloco_mat['biblioteca_materiais'])} itens)",
            "🧾 Orçamento Consolidado & Exportação DXF / CSV",
        ]
    )

    # ==========================================================================
    # SUB-ABA 1: QUANTITATIVOS IFC4 E PARÂMETROS DE OBRA BRUTA
    # ==========================================================================
    with sub_qto:
        st.caption(
            "Quantifica automaticamente as entidades BIM compatíveis com **IFC4** (`IfcWall`, `IfcSlab`, `IfcRoof`, "
            "`IfcColumn`, `IfcBeam`, `IfcDoor`, `IfcWindow`, `IfcCovering`) direto da Maquete 3D, "
            "pareando faces opostas de paredes para não duplicar tijolos e descontando vãos e recortes de telhado."
        )

        c1, c2, c3, c4 = st.columns([1.6, 0.85, 0.85, 0.9])
        idx_tj = OPCOES_TIJOLOS_BLOCOS.index(p_obra["tijolo_padrao"]) if p_obra.get("tijolo_padrao") in OPCOES_TIJOLOS_BLOCOS else 0
        p_obra["tijolo_padrao"] = c1.selectbox("Tipo de Tijolo / Bloco (Dimensões)", OPCOES_TIJOLOS_BLOCOS, index=idx_tj, key="sel_tijolo_ifc")
        p_obra["espessura_parede_m"] = c2.number_input("Esp. Padrão (m)", 0.09, 0.40, float(p_obra.get("espessura_parede_m", 0.15)), 0.01, format="%.2f", key="num_esp_par_ifc")
        p_obra["espessura_chapisco_cm"] = c3.number_input("Chapisco (cm)", 0.0, 2.0, float(p_obra.get("espessura_chapisco_cm", 0.5)), 0.1, format="%.1f", key="num_chap_ifc")
        p_obra["espessura_emboco_cm"] = c4.number_input("Emboço/Reboco (cm)", 0.5, 5.0, float(p_obra.get("espessura_emboco_cm", 2.0)), 0.25, format="%.2f", key="num_emb_ifc")

        c5, c6, c7, c8 = st.columns([1.25, 1.15, 0.8, 0.8])
        p_obra["pareamento_automatico_paredes"] = c5.checkbox(
            "Pareamento geométrico automático das faces de IfcWall",
            value=bool(p_obra.get("pareamento_automatico_paredes", True)),
            key="chk_par_auto_ifc",
        )
        p_obra["usar_impermeabilizante_reboco"] = c6.checkbox(
            "Aditivo Impermeabilizante no Reboco (2 L/sc)",
            value=bool(p_obra.get("usar_impermeabilizante_reboco", False)),
            key="chk_imp_reboco_ifc",
        )
        p_obra["perda_alvenaria_pct"] = c7.number_input("Perda Alv. (%)", 0.0, 30.0, float(p_obra.get("perda_alvenaria_pct", 10.0)), 1.0, key="num_per_alv")
        p_obra["perda_argamassa_pct"] = c8.number_input("Perda Arg. (%)", 0.0, 30.0, float(p_obra.get("perda_argamassa_pct", 10.0)), 1.0, key="num_per_arg")

        ca_1, ca_2, ca_3 = st.columns([1.2, 0.9, 1.2])
        p_obra["incluir_aco_estimado"] = ca_1.checkbox(
            "Incluir estimativa de Aço CA-50/CA-60 na estrutura",
            value=bool(p_obra.get("incluir_aco_estimado", False)),
            key="chk_inc_aco_ifc",
        )
        p_obra["taxa_aco_kg_m3"] = ca_2.number_input(
            "Taxa Aço (kg/m³)", 40.0, 180.0, float(p_obra.get("taxa_aco_kg_m3", 85.0)), 5.0,
            disabled=not p_obra["incluir_aco_estimado"], key="num_taxa_aco_ifc",
        )
        if not p_obra["pareamento_automatico_paredes"]:
            p_obra["paredes_dupla_face_dxf"] = ca_3.checkbox(
                "Modo manual: DXF possui 2 linhas por parede (÷2)",
                value=bool(p_obra.get("paredes_dupla_face_dxf", True)),
                key="chk_dupla_face_ifc",
            )

        res_ifc = mqifc.calcular_quantitativos_ifc4_modelo(dados, cfg)
        rm = res_ifc["resumo"]

        km1, km2, km3, km4, km5 = st.columns(5)
        km1.metric("Alvenaria Líquida (IfcWall)", f"{rm['area_paredes_liquida_m2']:.1f} m²", f"-{rm['area_vaos_m2']:.1f} m² vãos")
        km2.metric("Tijolos / Blocos (+Perda)", f"{rm['qtd_tijolos']:,} un".replace(",", "."))
        km3.metric("Concreto (Lajes+Est.)", f"{rm['vol_concreto_m3']:.2f} m³", f"Lajes: {rm['area_lajes_total_m2']:.1f} m²")
        km4.metric("Telhado Real (IfcRoof)", f"{rm['area_telhado_real_m2']:.1f} m²")
        km5.metric("Custo Est. Obra Bruta", f"R$ {rm['custo_obra_bruta']:,.2f}")

        st.markdown("**📋 Quadro de Quantitativos BIM por Entidade IFC4:**")
        st.dataframe(
            pd.DataFrame(res_ifc["entidades_ifc4"]),
            use_container_width=True,
            hide_index=True,
            column_config={
                "entidade_ifc": "Entidade IFC4",
                "descricao": "Descrição",
                "qtd_elem": "Qtd. Elem.",
                "area_bruta_m2": st.column_config.NumberColumn("Área Bruta (m²)", format="%.2f"),
                "area_liquida_m2": st.column_config.NumberColumn("Área Líquida (m²)", format="%.2f"),
                "volume_m3": st.column_config.NumberColumn("Volume (m³)", format="%.2f"),
            },
        )

        with st.expander("🧮 Calculadoras Rápidas de Traços (Concreto 1:2:3 e Argamassa Impermeável)", expanded=False):
            cc1, cc2 = st.columns(2)
            with cc1:
                st.markdown("**Traço de Concreto (1:2:3) por Volume**")
                vol_c = st.number_input("Volume de Concreto (m³)", 0.1, 500.0, max(0.5, float(rm["vol_concreto_m3"])), 0.5, key="calc_vol_conc_rap")
                sc_c = vol_c * float(p_obra.get("sacos_cimento_m3_concreto", 7.0))
                ar_c = vol_c * float(p_obra.get("areia_m3_m3_concreto", 0.50))
                br_c = vol_c * float(p_obra.get("brita_m3_m3_concreto", 0.80))
                ag_c = sc_c * 50.0 * 0.50
                st.info(f"Cimento (50 kg): **{sc_c:.1f} sacos** | Areia: **{ar_c:.2f} m³** | Brita 1: **{br_c:.2f} m³** | Água: **{ag_c:.0f} L**")
            with cc2:
                st.markdown("**Argamassa Reboco Impermeável (2 cm)**")
                ar_reb = st.number_input("Área de Parede (m²)", 1.0, 5000.0, max(10.0, float(rm["area_faces_reboco_m2"])), 5.0, key="calc_area_reb_rap")
                vol_r = ar_reb * 0.02
                sc_r = vol_r * 6.0
                ad_r = sc_r * 2.0
                st.info(f"Volume: **{vol_r:.2f} m³** | Cimento (50 kg): **{sc_r:.1f} sacos** | Aditivo Impermeabilizante: **{ad_r:.1f} L**")

        with st.expander("📂 Auditar / Conferir Quantitativos de um Arquivo `.ifc` Externo (Blender Bonsai / Revit)", expanded=False):
            up_ifc = st.file_uploader("Carregar arquivo IFC4 (.ifc)", type=["ifc"], key="up_auditor_ifc4")
            if up_ifc is not None:
                info_ext = mqifc.ler_quantitativos_arquivo_ifc4(up_ifc.read())
                st.write("**Entidades IFC4 encontradas:**", info_ext["contagens"])
                if info_ext["quantidades_area"]:
                    st.write("**Quantidades de Área (`Qto_*`):**", info_ext["quantidades_area"][:25])
                if info_ext["quantidades_volume"]:
                    st.write("**Quantidades de Volume (`Qto_*`):**", info_ext["quantidades_volume"][:25])

    # ==========================================================================
    # SUB-ABA 2: BANCO DE DADOS PERMANENTE DE MATERIAIS & PREÇOS DE MERCADO
    # ==========================================================================
    with sub_db:
        st.caption(
            "Edite os preços unitários aproximados de mercado (R$), marcas, dimensões ou cadastre novos materiais. "
            "Todas as tabelas de orçamento recalculam instantaneamente!"
        )
        df_mat = pd.DataFrame(bloco_mat["biblioteca_materiais"])
        ed_mat = st.data_editor(
            df_mat,
            use_container_width=True,
            num_rows="dynamic",
            hide_index=True,
            key="ed_bib_materiais_obra",
            column_config={
                "codigo": st.column_config.TextColumn("Código"),
                "categoria": st.column_config.SelectboxColumn(
                    "Categoria",
                    options=["Aglomerante", "Agregado", "Estrutura", "Aditivo", "Alvenaria", "Argamassa Colante", "Rejunte", "Pintura", "Cobertura", "Forro", "Outros"],
                ),
                "material": st.column_config.TextColumn("Material"),
                "dimensao_emb": st.column_config.TextColumn("Dimensão / Emb."),
                "unidade": st.column_config.TextColumn("Un."),
                "rendimento": st.column_config.TextColumn("Rendimento / Cobrimento"),
                "uso": st.column_config.TextColumn("Uso Específico"),
                "marca": st.column_config.TextColumn("Marca"),
                "preco": st.column_config.NumberColumn("Preço Unit. (R$)", min_value=0.0, max_value=50000.0, step=1.0, format="%.2f"),
            },
        )
        nova_bib_mat = []
        for idx_r, r in ed_mat.iterrows():
            nm = str(r.get("material") or "").strip()
            if not nm:
                continue
            nova_bib_mat.append(
                {
                    "codigo": str(r.get("codigo") or f"MAT_{idx_r + 1:03d}"),
                    "categoria": str(r.get("categoria") or "Outros"),
                    "material": nm,
                    "dimensao_emb": str(r.get("dimensao_emb") or "1 un"),
                    "unidade": str(r.get("unidade") or "un"),
                    "rendimento": str(r.get("rendimento") or "-"),
                    "uso": str(r.get("uso") or ""),
                    "marca": str(r.get("marca") or ""),
                    "preco": round(max(0.0, float(r.get("preco") or 0.0)), 2),
                }
            )
        if nova_bib_mat:
            bloco_mat["biblioteca_materiais"] = nova_bib_mat

        cm1, cm2 = st.columns(2)
        cm1.download_button(
            "⬇️ Exportar biblioteca_materiais.json",
            data=json.dumps(bloco_mat["biblioteca_materiais"], ensure_ascii=False, indent=2).encode("utf-8"),
            file_name="biblioteca_materiais.json",
            mime="application/json",
            use_container_width=True,
        )
        up_mat_json = cm2.file_uploader("Importar biblioteca_materiais.json", type=["json"], key="up_bib_mat_json")
        if up_mat_json and st.button("📥 Carregar Biblioteca de Materiais", key="btn_imp_mat_json"):
            itens_in = json.loads(up_mat_json.read().decode("utf-8"))
            if isinstance(itens_in, list) and itens_in:
                convertidos = []
                for idx_i, it in enumerate(itens_in, start=1):
                    convertidos.append(
                        {
                            "codigo": str(it.get("codigo") or f"MAT_{idx_i:03d}"),
                            "categoria": str(it.get("categoria") or "Outros"),
                            "material": str(it.get("material") or f"Material {idx_i}"),
                            "dimensao_emb": str(it.get("dimensao_emb") or it.get("peso") or "1 un"),
                            "unidade": str(it.get("unidade") or "un"),
                            "rendimento": str(it.get("rendimento") or "-"),
                            "uso": str(it.get("uso") or ""),
                            "marca": str(it.get("marca") or ""),
                            "preco": round(float(it.get("preco", 0.0)), 2),
                        }
                    )
                bloco_mat["biblioteca_materiais"] = convertidos
                st.toast(f"{len(convertidos)} material(is) importado(s)!", icon="✅")
                st.rerun()

    # ==========================================================================
    # SUB-ABA 3: ORÇAMENTO CONSOLIDADO + GRÁFICO + EXPORTAÇÃO DXF E CSV
    # ==========================================================================
    with sub_orc:
        res_ifc_f = mqifc.calcular_quantitativos_ifc4_modelo(dados, cfg)
        res_pag_f = mpag.calcular_todos_revestimentos_e_pintura(dados, cfg)
        ch_hid = mhidro.obter_cfg_hidraulica(cfg)
        inc_hid = bool(ch_hid.get("incluir_no_orcamento_global", True)) and bool(dados.get("hidro_pontos") or dados.get("hidro_nos"))
        res_hid_f = mhidro.analisar_sistema_hidrossanitario(dados, cfg) if inc_hid else None

        itens_consolidados = (
            list(res_ifc_f["insumos_bruta"])
            + list(res_pag_f["insumos_acabamentos"])
            + list(res_pag_f["insumos_pintura"])
            + (list(res_hid_f["insumos_orcamento"]) if res_hid_f else [])
        )

        custo_bruta = res_ifc_f["resumo"]["custo_obra_bruta"]
        custo_acab = res_pag_f["custo_acabamentos"]
        custo_pint = res_pag_f["custo_pintura"]
        custo_hid = res_hid_f["resumo"]["custo_hidraulica"] if res_hid_f else 0.0
        custo_total = round(custo_bruta + custo_acab + custo_pint + custo_hid, 2)
        area_piso_tot = max(1.0, float(res_ifc_f["resumo"]["area_piso_ambientes_m2"]))

        om1, om2, om3, om4, om5, om6 = st.columns(6)
        om1.metric("Obra Bruta (IFC4)", f"R$ {custo_bruta:,.2f}")
        om2.metric("Revest. + Rejunte", f"R$ {custo_acab:,.2f}")
        om3.metric("Sistema Pintura", f"R$ {custo_pint:,.2f}")
        om4.metric("Hidráulica (AF/AQ/ESG/AP)", f"R$ {custo_hid:,.2f}")
        om5.metric("TOTAL MATERIAIS", f"R$ {custo_total:,.2f}")
        om6.metric("Custo / m²", f"R$ {custo_total / area_piso_tot:,.2f}/m²")

        if itens_consolidados:
            df_orc = pd.DataFrame(itens_consolidados)
            st.dataframe(
                df_orc,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "disciplina": "Disciplina",
                    "material": "Material",
                    "dimensao_emb": "Dimensão / Embalagem",
                    "unidade": "Un.",
                    "qtd_base": st.column_config.NumberColumn("Qtd. Calc.", format="%.2f"),
                    "qtd_comprar": st.column_config.NumberColumn("Qtd. Comprar", format="%.2f"),
                    "preco_unit": st.column_config.NumberColumn("Preço Unit. (R$)", format="R$ %.2f"),
                    "subtotal": st.column_config.NumberColumn("Subtotal (R$)", format="R$ %.2f"),
                    "obs": "Memória / Observação",
                },
            )

            df_grp = df_orc.groupby("disciplina", as_index=False)["subtotal"].sum().sort_values("subtotal", ascending=False)
            fig_bar = px.bar(
                df_grp,
                x="disciplina",
                y="subtotal",
                text_auto=".2f",
                title="Distribuição Estimada de Custo de Materiais por Disciplina (R$)",
                labels={"disciplina": "Disciplina", "subtotal": "Custo Estimado (R$)"},
            )
            fig_bar.update_layout(height=320, margin=dict(l=10, r=10, t=40, b=10))
            st.plotly_chart(fig_bar, use_container_width=True)

            ce1, ce2 = st.columns(2)
            ce1.download_button(
                "⬇️ Baixar DXF Completo (Planta Pisos + Vistas Paginadas + Tabelas Orçamento)",
                data=mpag.exportar_paginacao_e_orcamento_dxf(res_pag_f, res_ifc=res_ifc_f, dados_planta=dados),
                file_name="QUANTITATIVOS_PAGINACAO_E_ORCAMENTO_OBRA.dxf",
                mime="application/dxf",
                type="primary",
                use_container_width=True,
            )
            csv_bytes = df_orc.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig")
            ce2.download_button(
                "⬇️ Baixar Planilha de Orçamento (.CSV p/ Excel)",
                data=csv_bytes,
                file_name="ORCAMENTO_MATERIAIS_BIM.csv",
                mime="text/csv",
                use_container_width=True,
            )
        else:
            st.info("Configure ambientes e materiais para visualizar o orçamento consolidado.")
