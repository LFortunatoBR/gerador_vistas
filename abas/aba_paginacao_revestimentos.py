"""
Aba Modular: Paginação de Revestimentos (Pisos + Múltiplas Zonas por Parede), Rejunte e Pintura.

Recursos:
- Sub-aba 1: Paginação por Ambiente (Piso + cada Parede P1..Pn) com suporte a 0, 1 ou MÚLTIPLAS
  zonas independentes na mesma parede (cada zona com seu revestimento, limites U/Z, ponto de partida,
  ângulo, amarração 0/25/33/50%, junta, tipo de rejunte e argamassa). Todo o restante fora das zonas
  e dos vãos (portas/janelas) entra automaticamente no cálculo de Pintura!
- Sub-aba 2: Sistema de Pintura & Tetos (auto-sugestão Selador vs Fundo Preparador, Massa Corrida,
  Tinta com rendimento/demãos/perda e combinação econômica de latas 18L + 3,6L + 0,9L)
- Sub-aba 3: Biblioteca Permanente de Revestimentos (compatível com import/export JSON)
"""

import json
import pandas as pd
import streamlit as st

from catalogos.catalogo_materiais_obra import (
    OPCOES_TIPO_REJUNTE,
    SUPERFICIES_PINTURA,
    garantir_catalogos_obra_no_cfg,
    sugerir_preparador_pintura,
)
from motores import motor_paginacao_revestimentos as mpag


def renderizar_aba_paginacao_revestimentos(
    dados: dict,
    cfg: dict,
    limpar_cache_fn=None,
) -> None:
    st.subheader("🧱 Paginação de Revestimentos (Pisos & Múltiplas Zonas por Parede), Rejunte e Pintura")

    bloco_mat = garantir_catalogos_obra_no_cfg(cfg)
    bib_rev = bloco_mat["biblioteca_revestimentos"]
    nomes_revs = [r["nome"] for r in bib_rev]

    if not dados.get("ambientes"):
        st.info("Carregue uma planta DXF com ambientes reconhecidos para configurar paginações e pintura.")
        return

    cfg_revs = mpag.garantir_config_revestimentos_projeto(dados, cfg)

    sub_pag, sub_pint, sub_bib = st.tabs(
        [
            "📐 Paginação por Ambiente (Piso & Zonas de Parede)",
            "🎨 Sistema de Pintura & Tetos",
            f"📦 Biblioteca de Revestimentos ({len(bib_rev)} itens)",
        ]
    )

    # ==========================================================================
    # SUB-ABA 1: CONFIGURAÇÃO MULTI-ZONA E MAPA DE CALOR POR AMBIENTE
    # ==========================================================================
    with sub_pag:
        nomes_ambs = [a["ambiente_nome"] for a in cfg_revs]
        col_a1, col_a2, col_a3 = st.columns([1.4, 1.0, 1.0])
        amb_sel_nome = col_a1.selectbox("Escolha o Ambiente:", nomes_ambs, key="sel_amb_paginacao")
        cfg_amb = next(c for c in cfg_revs if c["ambiente_nome"] == amb_sel_nome)
        amb_obj = next(a for a in dados["ambientes"] if a["id"] == cfg_amb["ambiente_id"])
        sup_amb = mpag.extrair_superficies_ambiente(dados, cfg, amb_obj)
        rev_par_def = nomes_revs[2] if len(nomes_revs) > 2 else nomes_revs[0]

        if col_a2.button("🧱 Todas Paredes = Revestimento Total", use_container_width=True, key=f"btn_all_rev_{amb_obj['id']}"):
            for pw in sup_amb["paredes"]:
                cfg_amb["paredes"][pw["id"]]["zonas"] = [
                    mpag.criar_zona_parede(
                        idx=1,
                        nome="Parede Completa",
                        revestimento=rev_par_def,
                        u_ini=0.0,
                        u_fim=pw["comprimento"],
                        z_ini=0.0,
                        z_fim=pw["altura_max"],
                    )
                ]
            if limpar_cache_fn:
                limpar_cache_fn()
            st.rerun()

        if col_a3.button("🎨 Todas Paredes = Somente Pintura", use_container_width=True, key=f"btn_all_pint_{amb_obj['id']}"):
            for pw in sup_amb["paredes"]:
                cfg_amb["paredes"][pw["id"]]["zonas"] = []
            if limpar_cache_fn:
                limpar_cache_fn()
            st.rerun()

        op_sups = ["Piso"] + [pw["nome"] for pw in sup_amb["paredes"]]
        sup_sel_lbl = st.radio("Superfície para configurar e visualizar:", op_sups, horizontal=True, key=f"rad_sup_{amb_obj['id']}")

        col_cfg, col_vis = st.columns([1.12, 1.38])

        with col_cfg:
            if sup_sel_lbl == "Piso":
                pc = cfg_amb["piso"]
                st.markdown(f"**📐 Piso — {amb_sel_nome}** (`{sup_amb['area_piso']:.2f} m²`)")
                pc["ativo"] = st.checkbox("Aplicar Revestimento Paginado neste Piso", value=bool(pc.get("ativo", True)), key=f"chk_piso_at_{amb_obj['id']}")
                if pc["ativo"]:
                    idx_r = nomes_revs.index(pc["revestimento"]) if pc.get("revestimento") in nomes_revs else 0
                    pc["revestimento"] = st.selectbox("Revestimento do Piso", nomes_revs, index=idx_r, key=f"sel_rev_piso_{amb_obj['id']}")
                    rev_sel = next(r for r in bib_rev if r["nome"] == pc["revestimento"])

                    c_o1, c_o2, c_o3 = st.columns([1.2, 0.75, 0.75])
                    idx_om = mpag.OPCOES_ORIGEM_PAGINACAO.index(pc["origem_modo"]) if pc.get("origem_modo") in mpag.OPCOES_ORIGEM_PAGINACAO else 0
                    pc["origem_modo"] = c_o1.selectbox("Ponto de Partida", mpag.OPCOES_ORIGEM_PAGINACAO, index=idx_om, key=f"sel_om_piso_{amb_obj['id']}")
                    pc["angulo"] = c_o2.number_input("Ângulo (°)", -180.0, 180.0, float(pc.get("angulo", 0.0)), 15.0, key=f"ang_piso_{amb_obj['id']}")
                    idx_am = mpag.OPCOES_AMARRACAO_PCT.index(int(pc.get("amarracao_pct", 0))) if int(pc.get("amarracao_pct", 0)) in mpag.OPCOES_AMARRACAO_PCT else 0
                    pc["amarracao_pct"] = c_o3.selectbox("Amarração (%)", mpag.OPCOES_AMARRACAO_PCT, index=idx_am, key=f"am_piso_{amb_obj['id']}")

                    if pc["origem_modo"].startswith("Manual"):
                        cm1, cm2 = st.columns(2)
                        pc["origem_x"] = cm1.number_input("Origem X (m)", value=float(pc.get("origem_x", 0.0)), step=0.10, format="%.2f", key=f"ox_piso_{amb_obj['id']}")
                        pc["origem_y"] = cm2.number_input("Origem Y (m)", value=float(pc.get("origem_y", 0.0)), step=0.10, format="%.2f", key=f"oy_piso_{amb_obj['id']}")
                    else:
                        co1, co2 = st.columns(2)
                        pc["offset_x"] = co1.number_input("Ajuste Fino X (m)", -2.0, 2.0, float(pc.get("offset_x", 0.0)), 0.05, format="%.2f", key=f"dx_piso_{amb_obj['id']}")
                        pc["offset_y"] = co2.number_input("Ajuste Fino Y (m)", -2.0, 2.0, float(pc.get("offset_y", 0.0)), 0.05, format="%.2f", key=f"dy_piso_{amb_obj['id']}")

                    cj1, cj2, cj3 = st.columns(3)
                    pc["junta_mm"] = cj1.number_input("Junta (mm)", 0.5, 10.0, float(pc.get("junta_mm", rev_sel.get("junta_mm", 2.0))), 0.5, key=f"j_piso_{amb_obj['id']}")
                    pc["espessura_mm"] = cj2.number_input("Espessura (mm)", 4.0, 25.0, float(pc.get("espessura_mm", rev_sel.get("espessura_mm", 10.0))), 0.5, key=f"e_piso_{amb_obj['id']}")
                    op_marg = [10, 15, 20]
                    idx_mg = op_marg.index(int(pc.get("margem_perda_pct", 10))) if int(pc.get("margem_perda_pct", 10)) in op_marg else 0
                    pc["margem_perda_pct"] = cj3.selectbox("Perda (%)", op_marg, index=idx_mg, key=f"mg_piso_{amb_obj['id']}")

                    ca1, ca2 = st.columns(2)
                    idx_rj = OPCOES_TIPO_REJUNTE.index(pc["tipo_rejunte"]) if pc.get("tipo_rejunte") in OPCOES_TIPO_REJUNTE else 0
                    pc["tipo_rejunte"] = ca1.selectbox("Tipo de Rejunte", OPCOES_TIPO_REJUNTE, index=idx_rj, key=f"rj_piso_{amb_obj['id']}")
                    idx_ag = mpag.OPCOES_ARGAMASSA_COLANTE.index(pc["argamassa"]) if pc.get("argamassa") in mpag.OPCOES_ARGAMASSA_COLANTE else 2
                    pc["argamassa"] = ca2.selectbox("Argamassa Colante", mpag.OPCOES_ARGAMASSA_COLANTE, index=idx_ag, key=f"ag_piso_{amb_obj['id']}")
            else:
                pw = next(p for p in sup_amb["paredes"] if p["nome"] == sup_sel_lbl)
                wid = pw["id"]
                wc = cfg_amb["paredes"][wid]
                zonas_w = wc.setdefault("zonas", [])
                L_w = float(pw["comprimento"])
                H_w = float(pw["altura_max"])

                st.markdown(
                    f"**🧱 {pw['nome']}** — Bruta: `{pw['area_bruta']:.2f} m²` | Vãos: `{pw['area_aberturas']:.2f} m²` | "
                    f"Líquida: `{pw['area_liquida']:.2f} m²`"
                )
                st.caption("Cadastre **0 zonas** para Pintura Total, ou **1 ou mais zonas** de revestimentos diferentes na mesma parede (o restante entra automaticamente em Pintura).")

                # Atalhos rápidos de criação de zonas
                bq1, bq2, bq3, bq4 = st.columns(4)
                if bq1.button("➕ Nova Zona", use_container_width=True, type="primary", key=f"add_z_{amb_obj['id']}_{wid}"):
                    n_idx = len(zonas_w) + 1
                    u_ini_n = round(min(L_w * 0.5, max(0.0, (n_idx - 1) * (L_w * 0.35))), 2) if zonas_w else 0.0
                    zonas_w.append(
                        mpag.criar_zona_parede(
                            idx=n_idx,
                            nome=f"Zona {n_idx}",
                            revestimento=rev_par_def,
                            u_ini=u_ini_n,
                            u_fim=L_w,
                            z_ini=0.0,
                            z_fim=H_w,
                        )
                    )
                    if limpar_cache_fn:
                        limpar_cache_fn()
                    st.rerun()

                if bq2.button("🧱 Completa", use_container_width=True, key=f"full_z_{amb_obj['id']}_{wid}"):
                    wc["zonas"] = [
                        mpag.criar_zona_parede(
                            idx=1, nome="Parede Completa", revestimento=rev_par_def,
                            u_ini=0.0, u_fim=L_w, z_ini=0.0, z_fim=H_w,
                        )
                    ]
                    if limpar_cache_fn:
                        limpar_cache_fn()
                    st.rerun()

                if bq3.button("🍳 Bancada", use_container_width=True, key=f"banc_z_{amb_obj['id']}_{wid}", help="Adiciona faixa de azulejo de 0,90m a 1,50m"):
                    n_idx = len(zonas_w) + 1
                    rev_metro = "Metrô White" if "Metrô White" in nomes_revs else rev_par_def
                    zonas_w.append(
                        mpag.criar_zona_parede(
                            idx=n_idx, nome="Faixa Bancada", revestimento=rev_metro,
                            u_ini=0.0, u_fim=L_w, z_ini=min(0.90, H_w * 0.35), z_fim=min(1.50, H_w),
                            amarracao_pct=50 if rev_metro == "Metrô White" else 0,
                        )
                    )
                    if limpar_cache_fn:
                        limpar_cache_fn()
                    st.rerun()

                if bq4.button("🎨 Só Pintura", use_container_width=True, key=f"clr_z_{amb_obj['id']}_{wid}"):
                    wc["zonas"] = []
                    if limpar_cache_fn:
                        limpar_cache_fn()
                    st.rerun()

                if not zonas_w:
                    st.info(f"Sem zonas de revestimento: toda a área líquida (`{pw['area_liquida']:.2f} m²`) entra no cálculo de **Pintura**.")
                else:
                    idx_rem = None
                    for zi_idx, zc in enumerate(zonas_w):
                        zid = f"{amb_obj['id']}_{wid}_{zi_idx}"
                        with st.expander(
                            f"🪨 {zc['id']} — {zc['nome']} ({zc['revestimento']} | U:{zc['u_ini']:.2f}..{zc['u_fim']:.2f}m | Z:{zc['z_ini']:.2f}..{zc['z_fim']:.2f}m)",
                            expanded=(zi_idx == len(zonas_w) - 1),
                        ):
                            zh1, zh2, zh3 = st.columns([0.55, 1.45, 0.55])
                            zc["ativo"] = zh1.checkbox("Ativa", value=bool(zc.get("ativo", True)), key=f"zat_{zid}")
                            zc["nome"] = zh2.text_input("Nome da Zona", value=zc["nome"], key=f"znm_{zid}", label_visibility="collapsed")
                            if zh3.button("🗑️", key=f"zdel_{zid}", help="Remover esta zona"):
                                idx_rem = zi_idx

                            idx_rw = nomes_revs.index(zc["revestimento"]) if zc.get("revestimento") in nomes_revs else 0
                            zc["revestimento"] = st.selectbox("Revestimento", nomes_revs, index=idx_rw, key=f"zrev_{zid}")
                            rev_sel = next(r for r in bib_rev if r["nome"] == zc["revestimento"])

                            # Limites U (largura na parede) e Z (altura na parede)
                            zl1, zl2, zl3, zl4 = st.columns(4)
                            u_ini_v = zl1.number_input("U início (m)", 0.0, max(0.05, round(L_w - 0.05, 3)), float(min(L_w - 0.05, zc["u_ini"])), 0.05, format="%.2f", key=f"zui_{zid}")
                            u_fim_v = zl2.number_input("U fim (m)", round(min(L_w, u_ini_v + 0.05), 3), round(L_w, 3), float(min(L_w, max(u_ini_v + 0.05, zc["u_fim"]))), 0.05, format="%.2f", key=f"zuf_{zid}")
                            z_ini_v = zl3.number_input("Z base (m)", 0.0, max(0.05, round(H_w - 0.05, 3)), float(min(H_w - 0.05, zc["z_ini"])), 0.05, format="%.2f", key=f"zzi_{zid}")
                            z_fim_v = zl4.number_input("Z topo (m)", round(min(H_w, z_ini_v + 0.05), 3), round(H_w, 3), float(min(H_w, max(z_ini_v + 0.05, zc["z_fim"]))), 0.05, format="%.2f", key=f"zzf_{zid}")
                            zc["u_ini"], zc["u_fim"], zc["z_ini"], zc["z_fim"] = u_ini_v, u_fim_v, z_ini_v, z_fim_v

                            zo1, zo2, zo3 = st.columns([1.25, 0.75, 0.75])
                            idx_om = mpag.OPCOES_ORIGEM_PAGINACAO.index(zc["origem_modo"]) if zc.get("origem_modo") in mpag.OPCOES_ORIGEM_PAGINACAO else 0
                            zc["origem_modo"] = zo1.selectbox("Ponto de Partida", mpag.OPCOES_ORIGEM_PAGINACAO, index=idx_om, key=f"zom_{zid}")
                            zc["angulo"] = zo2.number_input("Ângulo (°)", -180.0, 180.0, float(zc.get("angulo", 0.0)), 15.0, key=f"zang_{zid}")
                            idx_am = mpag.OPCOES_AMARRACAO_PCT.index(int(zc.get("amarracao_pct", 0))) if int(zc.get("amarracao_pct", 0)) in mpag.OPCOES_AMARRACAO_PCT else 0
                            zc["amarracao_pct"] = zo3.selectbox("Amarr. (%)", mpag.OPCOES_AMARRACAO_PCT, index=idx_am, key=f"zam_{zid}")

                            if zc["origem_modo"].startswith("Manual"):
                                zm1, zm2 = st.columns(2)
                                zc["origem_x"] = zm1.number_input("Origem U (m)", 0.0, L_w, float(min(L_w, zc.get("origem_x", u_ini_v))), 0.05, format="%.2f", key=f"zox_{zid}")
                                zc["origem_y"] = zm2.number_input("Origem Z (m)", 0.0, H_w, float(min(H_w, zc.get("origem_y", z_ini_v))), 0.05, format="%.2f", key=f"zoy_{zid}")
                            else:
                                zd1, zd2 = st.columns(2)
                                zc["offset_x"] = zd1.number_input("Desloc. U (m)", -2.0, 2.0, float(zc.get("offset_x", 0.0)), 0.05, format="%.2f", key=f"zdx_{zid}")
                                zc["offset_y"] = zd2.number_input("Desloc. Z (m)", -2.0, 2.0, float(zc.get("offset_y", 0.0)), 0.05, format="%.2f", key=f"zdy_{zid}")

                            zj1, zj2, zj3 = st.columns(3)
                            zc["junta_mm"] = zj1.number_input("Junta (mm)", 0.5, 10.0, float(zc.get("junta_mm", rev_sel.get("junta_mm", 2.0))), 0.5, key=f"zj_{zid}")
                            zc["espessura_mm"] = zj2.number_input("Esp. (mm)", 4.0, 25.0, float(zc.get("espessura_mm", rev_sel.get("espessura_mm", 9.0))), 0.5, key=f"ze_{zid}")
                            op_marg = [10, 15, 20]
                            idx_mg = op_marg.index(int(zc.get("margem_perda_pct", 10))) if int(zc.get("margem_perda_pct", 10)) in op_marg else 0
                            zc["margem_perda_pct"] = zj3.selectbox("Perda (%)", op_marg, index=idx_mg, key=f"zmg_{zid}")

                            za1, za2 = st.columns(2)
                            idx_rj = OPCOES_TIPO_REJUNTE.index(zc["tipo_rejunte"]) if zc.get("tipo_rejunte") in OPCOES_TIPO_REJUNTE else 0
                            zc["tipo_rejunte"] = za1.selectbox("Rejunte", OPCOES_TIPO_REJUNTE, index=idx_rj, key=f"zrj_{zid}")
                            idx_ag = mpag.OPCOES_ARGAMASSA_COLANTE.index(zc["argamassa"]) if zc.get("argamassa") in mpag.OPCOES_ARGAMASSA_COLANTE else 1
                            zc["argamassa"] = za2.selectbox("Argamassa", mpag.OPCOES_ARGAMASSA_COLANTE, index=idx_ag, key=f"zag_{zid}")

                    if idx_rem is not None:
                        zonas_w.pop(idx_rem)
                        for k_i, z_r in enumerate(zonas_w, start=1):
                            z_r["id"] = f"Z{k_i}"
                        if limpar_cache_fn:
                            limpar_cache_fn()
                        st.rerun()

        res_pag = mpag.calcular_todos_revestimentos_e_pintura(dados, cfg)
        det_sel = next(
            (s for s in res_pag["detalhes_superficies"] if s["ambiente"] == amb_sel_nome and s["superficie"] == sup_sel_lbl),
            None,
        )

        with col_vis:
            if det_sel is not None:
                st.plotly_chart(mpag.criar_figura_paginacao_plotly(det_sel), use_container_width=True)
                if det_sel["area_revest_m2"] > 0.01:
                    km1, km2, km3, km4 = st.columns(4)
                    km1.metric("Área Revestida", f"{det_sel['area_revest_m2']:.2f} m²")
                    km2.metric("Peças (Base)", f"{det_sel['pecas_base']} un", f"{det_sel['inteiras']} int. | {det_sel['recortes_maior_50']} >50%")
                    km3.metric("Caixas (+Perda)", f"{det_sel['caixas_sup']} cx", f"+{det_sel['margem_pct']}%")
                    km4.metric("Rejunte / Argam.", f"{det_sel['rejunte_kg']:.1f} kg", f"{det_sel['argamassa_kg']:.0f} kg arg.")
                    if len(det_sel.get("zonas_calc", [])) > 1:
                        st.markdown("**Detalhamento por Zona desta Parede (sem sobreposição):**")
                        df_z = pd.DataFrame(
                            [
                                {
                                    "Zona": f"{z['id']} - {z['nome']}",
                                    "Revestimento": z["revestimento"],
                                    "Área (m²)": z["area_m2"],
                                    "Int / >50 / ≤50": f"{z['inteiras']} / {z['maior_50']} / {z['menor_50']}",
                                    "Peças": z["pecas_base"],
                                    "Caixas": z["caixas"],
                                    "Rejunte (kg)": z["rejunte_kg"],
                                }
                                for z in det_sel["zonas_calc"]
                            ]
                        )
                        st.dataframe(df_z, use_container_width=True, hide_index=True)
                if det_sel["area_pintura_m2"] > 0.01:
                    st.success(f"🎨 **Área Líquida de Pintura restante nesta parede:** `{det_sel['area_pintura_m2']:.2f} m²` (vãos descontados: `{det_sel['area_vaos_m2']:.2f} m²`).")
            else:
                st.info("Piso marcado como 'Sem Revestimento'. Ative o revestimento à esquerda para gerar a paginação.")

        st.divider()
        st.markdown("**📊 Resumo Consolidado de Revestimentos, Rejunte e Argamassa (Projeto Todo):**")
        if res_pag["resumo_revestimentos"]:
            df_rr = pd.DataFrame(res_pag["resumo_revestimentos"])
            st.dataframe(
                df_rr,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "revestimento": "Revestimento",
                    "marca": "Marca",
                    "dimensoes": "Dimensões",
                    "area_util_m2": st.column_config.NumberColumn("Área Útil (m²)", format="%.2f"),
                    "inteiras": "🟩 Inteiras",
                    "recortes_maior_50": "🟥 >50%/L",
                    "recortes_menor_50": "🟨 ≤50%",
                    "pecas_base": "Peças Base",
                    "margem_pct": "Perda (%)",
                    "caixas_comprar": "Caixas Comprar",
                    "m2_comprado": st.column_config.NumberColumn("m² Comprado", format="%.2f"),
                    "preco_caixa": st.column_config.NumberColumn("R$/Caixa", format="R$ %.2f"),
                    "subtotal": st.column_config.NumberColumn("Subtotal", format="R$ %.2f"),
                },
            )
        else:
            st.caption("Nenhum piso ou parede com revestimento paginado ativo.")

        cd1, cd2 = st.columns(2)
        cd1.download_button(
            f"⬇️ Baixar DXF Paginação + Vistas ({amb_sel_nome})",
            data=mpag.exportar_paginacao_e_orcamento_dxf(res_pag, ambiente_filtro=amb_sel_nome, dados_planta=dados),
            file_name=f"PAGINACAO_{amb_sel_nome.replace(' ', '_').upper()}.dxf",
            mime="application/dxf",
            use_container_width=True,
        )
        cd2.download_button(
            "⬇️ Baixar DXF Paginação Completa (Planta de Pisos + Vistas + Tabelas)",
            data=mpag.exportar_paginacao_e_orcamento_dxf(res_pag, dados_planta=dados),
            file_name="PAGINACAO_TODOS_AMBIENTES_E_QUANTITATIVOS.dxf",
            mime="application/dxf",
            type="primary",
            use_container_width=True,
        )

    # ==========================================================================
    # SUB-ABA 2: SISTEMA DE PINTURA & TETOS
    # ==========================================================================
    with sub_pint:
        p_pint = bloco_mat["parametros_pintura"]
        st.caption(
            "Consolida automaticamente apenas as **áreas líquidas que realmente levam tinta** "
            "(descontando portas, janelas e todas as zonas revestidas com porcelanato/cerâmica)."
        )

        cp1, cp2, cp3 = st.columns(3)
        idx_sup = SUPERFICIES_PINTURA.index(p_pint["superficie"]) if p_pint.get("superficie") in SUPERFICIES_PINTURA else 0
        sup_nova = cp1.selectbox("Tipo de Superfície / Substrato", SUPERFICIES_PINTURA, index=idx_sup, key="sel_sup_pintura")
        if sup_nova != p_pint.get("superficie"):
            p_pint["superficie"] = sup_nova
            p_pint["produto_prep"] = sugerir_preparador_pintura(sup_nova)

        op_prep = ["Selador Acrílico", "Fundo Preparador", "Nenhum"]
        idx_pr = op_prep.index(p_pint["produto_prep"]) if p_pint.get("produto_prep") in op_prep else 0
        p_pint["produto_prep"] = cp2.selectbox("Produto de Preparação (Auto-sugerido)", op_prep, index=idx_pr, key="sel_prep_pintura")
        p_pint["incluir_tetos_pintura"] = cp3.checkbox("Incluir Tetos / Forros na Pintura", value=bool(p_pint.get("incluir_tetos_pintura", True)), key="chk_inc_tetos_pint")

        cp4, cp5, cp6, cp7 = st.columns(4)
        p_pint["prep_rend_m2_l"] = cp4.number_input("Rend. Preparador (m²/L)", 2.0, 30.0, float(p_pint.get("prep_rend_m2_l", 10.0)), 0.5, key="num_rend_prep")
        p_pint["prep_demaos"] = cp5.number_input("Demãos Preparador", 1, 3, int(p_pint.get("prep_demaos", 1)), 1, key="num_dem_prep")
        p_pint["usar_massa"] = cp6.checkbox("Aplicar Massa Corrida / Acrílica", value=bool(p_pint.get("usar_massa", True)), key="chk_usar_massa")
        p_pint["massa_kg_m2"] = cp7.number_input("Consumo Massa (kg/m²)", 0.2, 4.0, float(p_pint.get("massa_kg_m2", 1.0)), 0.1, disabled=not p_pint["usar_massa"], key="num_cons_massa")

        op_tintas = [m["material"] for m in bloco_mat["biblioteca_materiais"] if m.get("categoria") == "Pintura" and "Tinta" in m.get("material", "")] or ["Tinta Acrílica Premium"]
        idx_tn = op_tintas.index(p_pint["tinta_material"]) if p_pint.get("tinta_material") in op_tintas else 0
        ct1, ct2, ct3, ct4 = st.columns(4)
        p_pint["tinta_material"] = ct1.selectbox("Tinta de Acabamento", op_tintas, index=idx_tn, key="sel_tinta_acab")
        p_pint["tinta_rend_m2_l"] = ct2.number_input("Rendimento Tinta (m²/L/demão)", 4.0, 30.0, float(p_pint.get("tinta_rend_m2_l", 12.0)), 0.5, key="num_rend_tinta")
        p_pint["tinta_demaos"] = ct3.number_input("Nº de Demãos da Tinta", 1, 5, int(p_pint.get("tinta_demaos", 2)), 1, key="num_dem_tinta")
        p_pint["tinta_perda_pct"] = ct4.number_input("Fator de Perda Tinta (%)", 0.0, 30.0, float(p_pint.get("tinta_perda_pct", 10.0)), 1.0, key="num_perda_tinta")

        res_pag_p = mpag.calcular_todos_revestimentos_e_pintura(dados, cfg)
        rp = res_pag_p["resumo_pintura"]

        pm1, pm2, pm3, pm4, pm5 = st.columns(5)
        pm1.metric("Paredes Pintura", f"{rp['area_paredes_m2']:.2f} m²")
        pm2.metric("Tetos / Forros", f"{rp['area_tetos_m2']:.2f} m²")
        pm3.metric("Área Líquida Total", f"{rp['area_total_m2']:.2f} m²")
        pm4.metric("Tinta Necessária", f"{rp['litros_tinta']:.1f} L", rp["embalagens_tinta_str"])
        pm5.metric("Custo Est. Pintura", f"R$ {rp['custo_pintura']:,.2f}")

        if res_pag_p["insumos_pintura"]:
            st.markdown("**🧾 Insumos Calculados do Sistema de Pintura:**")
            st.dataframe(pd.DataFrame(res_pag_p["insumos_pintura"]), use_container_width=True, hide_index=True)

        if res_pag_p["detalhes_pintura"]:
            with st.expander("📋 Memória de Cálculo por Parede Pintada (com descontos de vãos e zonas revestidas)", expanded=False):
                st.dataframe(pd.DataFrame(res_pag_p["detalhes_pintura"]), use_container_width=True, hide_index=True)

    # ==========================================================================
    # SUB-ABA 3: BIBLIOTECA PERMANENTE DE REVESTIMENTOS (+ IMPORT/EXPORT JSON)
    # ==========================================================================
    with sub_bib:
        st.caption("Edite dimensões, peças/caixa, m²/caixa, amarração padrão, junta recomendada e preço de mercado. Salvo no Neon e `.bim.json`.")
        df_bib = pd.DataFrame(bib_rev)
        ed_bib = st.data_editor(
            df_bib,
            use_container_width=True,
            num_rows="dynamic",
            hide_index=True,
            key="ed_bib_revestimentos_obra",
            column_config={
                "nome": st.column_config.TextColumn("Nome do Revestimento"),
                "largura": st.column_config.NumberColumn("Largura (m)", min_value=0.05, max_value=3.0, step=0.05, format="%.2f"),
                "altura": st.column_config.NumberColumn("Altura (m)", min_value=0.05, max_value=3.0, step=0.05, format="%.2f"),
                "espessura_mm": st.column_config.NumberColumn("Esp. (mm)", min_value=4.0, max_value=25.0, step=0.5, format="%.1f"),
                "junta_mm": st.column_config.NumberColumn("Junta (mm)", min_value=0.5, max_value=10.0, step=0.5, format="%.1f"),
                "amarracao_pct": st.column_config.SelectboxColumn("Amarr. (%)", options=mpag.OPCOES_AMARRACAO_PCT),
                "unid_caixa": st.column_config.NumberColumn("Peças/Cx", min_value=1, max_value=200, step=1),
                "m2_caixa": st.column_config.NumberColumn("m²/Caixa", min_value=0.1, max_value=10.0, step=0.05, format="%.2f"),
                "m2_unitario": st.column_config.NumberColumn("m²/Peça", min_value=0.005, max_value=5.0, step=0.01, format="%.4f"),
                "marca": st.column_config.TextColumn("Marca"),
                "argamassa_rec": st.column_config.SelectboxColumn("Argamassa Rec.", options=mpag.OPCOES_ARGAMASSA_COLANTE),
                "preco": st.column_config.NumberColumn("Preço Caixa (R$)", min_value=0.0, max_value=5000.0, step=5.0, format="%.2f"),
            },
        )
        nova_bib_rev = []
        for _, r in ed_bib.iterrows():
            nm = str(r.get("nome") or "").strip()
            if not nm:
                continue
            lg = max(0.05, float(r.get("largura") or 0.60))
            al = max(0.05, float(r.get("altura") or 0.60))
            un_c = max(1, int(r.get("unid_caixa") or 4))
            m2_u = round(lg * al, 4)
            m2_c = float(r.get("m2_caixa") or round(m2_u * un_c, 2))
            nova_bib_rev.append(
                {
                    "nome": nm,
                    "largura": round(lg, 3),
                    "altura": round(al, 3),
                    "espessura_mm": float(r.get("espessura_mm") or 10.0),
                    "junta_mm": float(r.get("junta_mm") or 2.0),
                    "amarracao_pct": int(r.get("amarracao_pct") or 0),
                    "unid_caixa": un_c,
                    "m2_caixa": round(m2_c, 3),
                    "m2_unitario": m2_u,
                    "marca": str(r.get("marca") or "Genérica"),
                    "argamassa_rec": str(r.get("argamassa_rec") or "Argamassa AC II"),
                    "preco": round(max(0.0, float(r.get("preco") or 0.0)), 2),
                }
            )
        if nova_bib_rev:
            bloco_mat["biblioteca_revestimentos"] = nova_bib_rev

        cb1, cb2 = st.columns(2)
        cb1.download_button(
            "⬇️ Exportar biblioteca_revestimentos.json",
            data=json.dumps(bloco_mat["biblioteca_revestimentos"], ensure_ascii=False, indent=2).encode("utf-8"),
            file_name="biblioteca_revestimentos.json",
            mime="application/json",
            use_container_width=True,
        )
        up_rev_json = cb2.file_uploader("Importar biblioteca_revestimentos.json", type=["json"], key="up_bib_rev_json")
        if up_rev_json and st.button("📥 Carregar Biblioteca de Revestimentos", key="btn_imp_rev_json"):
            itens_in = json.loads(up_rev_json.read().decode("utf-8"))
            if isinstance(itens_in, list) and itens_in:
                bloco_mat["biblioteca_revestimentos"] = itens_in
                garantir_catalogos_obra_no_cfg(cfg)
                st.toast(f"{len(itens_in)} revestimento(s) importado(s)!", icon="✅")
                st.rerun()
