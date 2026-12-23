import re
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from catalogos import catalogo_infra as cinfra
from motores import motor_analise_ambiente as mana
from motores import motor_infra_hvac as mhvac
from motores import motor_planta_infra_2d as mpi2d


def _prox_num_ac(lista: list[dict]) -> int:
    nums = []
    for it in lista or []:
        m = re.match(r"^AC(\d+)$", str(it.get("id", "")), flags=re.I)
        if m:
            nums.append(int(m.group(1)))
    return max(nums + [0]) + 1


def _modelo_split_por_btu(btu: int) -> str:
    mapa = {
        9000: "Split Hi-Wall 9.000 BTU/h Inverter",
        12000: "Split Hi-Wall 12.000 BTU/h Inverter",
        18000: "Split Hi-Wall 18.000 BTU/h Inverter",
        24000: "Split Hi-Wall 24.000 BTU/h Inverter",
        30000: "Split Hi-Wall 30.000 BTU/h Inverter",
    }
    return mapa.get(btu, "Cassete 4 Vias Embutido 36.000 BTU/h" if btu >= 36000 else "Split Hi-Wall 18.000 BTU/h Inverter")


def renderizar_aba_hvac_analises(dados: dict, cfg: dict, limpar_cache_fn=None) -> None:
    """Aba completa de Climatização (Ar-Condicionado / HVAC) + Análises de Iluminação (NBR 8995-1) e Resfriamento (BTU/h)."""
    dados.setdefault("hvac", [])
    for i, eq in enumerate(dados["hvac"], start=1):
        mhvac.normalizar_equipamento_hvac(eq, idx=i)

    nomes_amb = [a["nome"] for a in dados.get("ambientes", [])]
    mapa_amb = {a["nome"]: a for a in dados.get("ambientes", [])}
    z_piso_base = float(cfg.get("nivel_piso_base", 0.0))

    st.subheader("❄️ Climatização (Ar-Condicionado) & Análises Ambientais (Lux / BTU)")

    sub_hvac, sub_luz_an, sub_term_an = st.tabs(
        [
            "❄️ Equipamentos & Planta de Climatização (AC)",
            "📊 Análise Luminotécnica (NBR ISO/CIE 8995-1 & Drivers LED)",
            "🌡️ Análise de Resfriamento / Carga Térmica (BTU/h)",
        ]
    )

    # --------------------------------------------------------------------------
    # SUB-ABA 1: POSICIONAMENTO E GESTÃO DE AR-CONDICIONADO
    # --------------------------------------------------------------------------
    with sub_hvac:
        with st.expander("➕ Adicionar Evaporadora ou Condensadora", expanded=len(dados["hvac"]) == 0):
            ch1, ch2, ch3 = st.columns([1.6, 1.1, 1.2])
            mod_ac = ch1.selectbox("Equipamento", cinfra.OPCOES_HVAC, index=1, key="sel_mod_novo_ac")
            amb_ac = ch2.selectbox("Ambiente", ["(Externo / Livre)"] + nomes_amb, key="sel_amb_novo_ac")
            enc_ac = ch3.selectbox(
                "Parede de Instalação",
                [
                    "Parede Norte (+Y) — sopra p/ Sul",
                    "Parede Sul (-Y) — sopra p/ Norte",
                    "Parede Leste (+X) — sopra p/ Oeste",
                    "Parede Oeste (-X) — sopra p/ Leste",
                    "Centro do Ambiente (Cassete / Livre)",
                ],
                key="sel_enc_novo_ac",
            )
            spec_ac = cinfra.CATALOGO_HVAC[mod_ac]

            if amb_ac in mapa_amb:
                ar = mapa_amb[amb_ac]
                bx0, by0, bx1, by1 = ar["bounds"]
                cx_ac, cy_ac = float(ar["cx"]), float(ar["cy"])
                z_p_ac = float(ar.get("nivel_piso", z_piso_base))
                prof_ac = float(spec_ac["profundidade"])
                rot_ac = 0.0
                if "Parede Norte" in enc_ac:
                    cy_ac, rot_ac = by1 - prof_ac / 2.0 - 0.01, 0.0
                elif "Parede Sul" in enc_ac:
                    cy_ac, rot_ac = by0 + prof_ac / 2.0 + 0.01, 180.0
                elif "Parede Leste" in enc_ac:
                    cx_ac, rot_ac = bx1 - prof_ac / 2.0 - 0.01, 270.0
                elif "Parede Oeste" in enc_ac:
                    cx_ac, rot_ac = bx0 + prof_ac / 2.0 + 0.01, 90.0
            else:
                bx0, by0, bx1, by1 = dados.get("bounds_gerais", [0, 0, 8, 6])
                cx_ac, cy_ac = bx1 + 0.45, 0.5 * (by0 + by1)
                z_p_ac = z_piso_base
                rot_ac = 90.0

            if st.button("➕ Inserir Equipamento de AC", type="primary", use_container_width=True, key="btn_add_novo_ac"):
                pidx = _prox_num_ac(dados["hvac"])
                amb_g = "" if amb_ac == "(Externo / Livre)" else amb_ac
                novo_ac = mhvac.criar_equipamento_hvac(
                    modelo=mod_ac, idx=pidx, cx=cx_ac, cy=cy_ac, ambiente=amb_g, rotacao_graus=rot_ac, z_piso_ambiente=z_p_ac
                )
                dados["hvac"].append(novo_ac)
                st.session_state["versao_editor_hvac"] = st.session_state.get("versao_editor_hvac", 0) + 1
                if callable(limpar_cache_fn):
                    limpar_cache_fn()
                st.toast(f"{novo_ac['id']} ({mod_ac}) inserido!", icon="❄️")
                st.rerun()

        st.markdown("#### 📐 Planta 2D Interativa de Climatização (Arraste Evaporadoras e Condensadoras)")
        mpi2d.renderizar_editor_planta_infra_2d(dados, modo="hvac", altura_canvas=440)

        if dados["hvac"]:
            df_hv = pd.DataFrame(
                [
                    {
                        "ativo": eq["ativo"],
                        "id": eq["id"],
                        "ambiente": eq["ambiente"],
                        "modelo": eq["modelo"],
                        "btu": eq["btu"],
                        "potencia_w": eq["potencia_w"],
                        "disjuntor_a": eq["disjuntor_a"],
                        "z_inst": eq["z_inst"],
                        "cx": eq["cx"],
                        "cy": eq["cy"],
                        "rotacao_graus": eq["rotacao_graus"],
                    }
                    for eq in dados["hvac"]
                ]
            )
            ed_hv = st.data_editor(
                df_hv,
                use_container_width=True,
                hide_index=True,
                key=f"ed_hvac_v{st.session_state.get('versao_editor_hvac', 0)}",
                column_config={
                    "ativo": st.column_config.CheckboxColumn("Ativo"),
                    "id": st.column_config.TextColumn("ID", disabled=True),
                    "ambiente": st.column_config.TextColumn("Ambiente"),
                    "modelo": st.column_config.SelectboxColumn("Modelo", options=cinfra.OPCOES_HVAC),
                    "btu": st.column_config.NumberColumn("BTU/h", min_value=0, max_value=120000, step=1000),
                    "potencia_w": st.column_config.NumberColumn("Pot. (W)", min_value=0, max_value=15000, step=50),
                    "disjuntor_a": st.column_config.NumberColumn("Disj. (A)", min_value=10, max_value=63, step=2),
                    "z_inst": st.column_config.NumberColumn("Cota Z (m)", min_value=-2.0, max_value=20.0, step=0.05, format="%.2f"),
                    "cx": st.column_config.NumberColumn("X (m)", step=0.05, format="%.3f"),
                    "cy": st.column_config.NumberColumn("Y (m)", step=0.05, format="%.3f"),
                    "rotacao_graus": st.column_config.NumberColumn("Rot. (°)", min_value=0.0, max_value=359.0, step=90.0, format="%.0f"),
                },
            )
            for i, row in ed_hv.iterrows():
                eqi = dados["hvac"][i]
                for col in ("ativo", "ambiente", "modelo", "btu", "potencia_w", "disjuntor_a", "z_inst", "cx", "cy", "rotacao_graus"):
                    eqi[col] = row[col]
                mhvac.normalizar_equipamento_hvac(eqi, idx=i + 1)

            rotas = mhvac.calcular_rotas_frigorigenas(dados["hvac"])
            if rotas:
                st.markdown("**🔗 Rotas Frigorígenas Estimadas (Evaporadora → Condensadora mais próxima):**")
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "Evaporadora": r["evap_id"],
                                "Condensadora": r["cond_id"],
                                "Cobre Estimado (m)": r["comprimento_cobre_m"],
                                "Status": "⚠️ Acima de 15m (verificar carga de gás)" if r["alerta_limite"] else "✅ Dentro do padrão",
                            }
                            for r in rotas
                        ]
                    ),
                    use_container_width=True,
                    hide_index=True,
                )

            c_dh1, c_dh2 = st.columns([1.6, 0.8])
            ops_hv = [f"{e['id']} — {e['modelo']} ({e['ambiente'] or 'Externo'})" for e in dados["hvac"]]
            idx_hv_d = c_dh1.selectbox("Remover equipamento:", range(len(ops_hv)), format_func=lambda k: ops_hv[k], key="sel_del_hvac")
            if c_dh2.button("🗑️ Remover Equipamento", use_container_width=True, key="btn_del_hvac"):
                dados["hvac"].pop(idx_hv_d)
                st.session_state["versao_editor_hvac"] = st.session_state.get("versao_editor_hvac", 0) + 1
                st.rerun()

        dxf_hvac = mhvac.exportar_planta_hvac_dxf(dados)
        st.download_button(
            "⬇️ Baixar Planta de Climatização / HVAC (.DXF 1:1)",
            data=dxf_hvac,
            file_name="PLANTA_CLIMATIZACAO_HVAC.dxf",
            mime="application/dxf",
            type="primary",
            use_container_width=True,
        )

    # --------------------------------------------------------------------------
    # SUB-ABA 2: ANÁLISE LUMINOTÉCNICA (NBR ISO/CIE 8995-1)
    # --------------------------------------------------------------------------
    with sub_luz_an:
        fm = st.slider("Fator de Manutenção / Depreciação (Fm)", 0.65, 0.90, 0.80, 0.05, key="sld_fm_luz")
        res_luz = mana.analisar_iluminacao_projeto(dados, cfg, fator_manutencao=fm)

        ml1, ml2, ml3 = st.columns(3)
        ml1.metric("Potência Total Iluminação", f"{res_luz['potencia_total_w']:.1f} W")
        ml2.metric("Fluxo Luminoso Total", f"{res_luz['fluxo_total_lm']:,.0f} lm".replace(",", "."))
        ml3.metric("Fontes / Drivers LED Necessários", len(res_luz["drivers_led"]))

        if res_luz["ambientes"]:
            df_an_l = pd.DataFrame(res_luz["ambientes"])
            st.dataframe(
                df_an_l[["ambiente", "area_m2", "pontos_luz", "fita_led_m", "potencia_w", "densidade_wm2", "lux_alvo", "lux_estimado", "status", "lm_sugerido_add"]],
                use_container_width=True,
                hide_index=True,
                column_config={
                    "ambiente": "Ambiente",
                    "area_m2": st.column_config.NumberColumn("Área (m²)", format="%.2f"),
                    "pontos_luz": "Pontos",
                    "fita_led_m": st.column_config.NumberColumn("LED (m)", format="%.2f"),
                    "potencia_w": st.column_config.NumberColumn("Pot. (W)", format="%.1f"),
                    "densidade_wm2": st.column_config.NumberColumn("W/m²", format="%.2f"),
                    "lux_alvo": st.column_config.NumberColumn("Meta (lux)", format="%.0f"),
                    "lux_estimado": st.column_config.NumberColumn("Estimado (lux)", format="%.0f"),
                    "status": "Diagnóstico",
                    "lm_sugerido_add": st.column_config.NumberColumn("Falta (lm)", format="%.0f"),
                },
            )

            fig_l = go.Figure()
            fig_l.add_trace(go.Bar(name="Meta NBR (lux)", x=df_an_l["ambiente"], y=df_an_l["lux_alvo"], marker_color="#475569"))
            fig_l.add_trace(go.Bar(name="Estimado no Projeto (lux)", x=df_an_l["ambiente"], y=df_an_l["lux_estimado"], marker_color="#facc15"))
            fig_l.update_layout(barmode="group", height=320, margin=dict(l=10, r=10, t=25, b=10), yaxis_title="Iluminância (lux)")
            st.plotly_chart(fig_l, use_container_width=True)

        if res_luz["drivers_led"]:
            st.markdown("**⚡ Dimensionamento Automático de Fontes / Drivers de Fita LED (com 20% de folga):**")
            st.dataframe(pd.DataFrame(res_luz["drivers_led"]), use_container_width=True, hide_index=True)

    # --------------------------------------------------------------------------
    # SUB-ABA 3: ANÁLISE DE RESFRIAMENTO / CARGA TÉRMICA (BTU/h)
    # --------------------------------------------------------------------------
    with sub_term_an:
        ct1, ct2 = st.columns([1.4, 1.0])
        insol = ct1.selectbox("Incidência Solar Predominante", cinfra.OPCOES_INSOLACAO_AMBIENTE, index=2, key="sel_insol_hvac")
        ult_pav = ct2.checkbox("Último pavimento sob laje/telhado (+12% carga)", value=True, key="chk_ult_pav_hvac")

        res_hv = mana.analisar_resfriamento_projeto(dados, cfg, insolacao_padrao=insol, ultimo_pavimento=ult_pav)

        mh1, mh2, mh3 = st.columns(3)
        mh1.metric("Carga Recomendada (Climatizáveis)", f"{res_hv['btu_recomendado_total']:,} BTU/h".replace(",", "."))
        mh2.metric("Capacidade Instalada no Modelo", f"{res_hv['btu_instalado_total']:,} BTU/h".replace(",", "."))
        mh3.metric("Potência Elétrica HVAC", f"{res_hv['potencia_hvac_total_w']:,} W".replace(",", "."))

        if res_hv["ambientes"]:
            df_an_h = pd.DataFrame(res_hv["ambientes"])
            st.dataframe(
                df_an_h[["ambiente", "area_m2", "pe_direito_m", "area_janelas_m2", "pessoas", "carga_termica_btu", "btu_recomendado", "btu_instalado", "status"]],
                use_container_width=True,
                hide_index=True,
                column_config={
                    "ambiente": "Ambiente",
                    "area_m2": st.column_config.NumberColumn("Área (m²)", format="%.2f"),
                    "pe_direito_m": st.column_config.NumberColumn("PD (m)", format="%.2f"),
                    "area_janelas_m2": st.column_config.NumberColumn("Vidro (m²)", format="%.2f"),
                    "pessoas": "Pess.",
                    "carga_termica_btu": st.column_config.NumberColumn("Carga Calc. (BTU/h)", format="%d"),
                    "btu_recomendado": st.column_config.NumberColumn("Comercial Rec.", format="%d"),
                    "btu_instalado": st.column_config.NumberColumn("Instalado", format="%d"),
                    "status": "Diagnóstico",
                },
            )

            if st.button("⚡ Inserir AC Recomendado Automaticamente nos Ambientes Climatizáveis sem AC", use_container_width=True, key="btn_auto_insert_ac"):
                inseridos = 0
                for r in res_hv["ambientes"]:
                    if r["climatizavel"] and r["btu_instalado"] == 0 and r["ambiente"] in mapa_amb:
                        ar = mapa_amb[r["ambiente"]]
                        bx0, by0, bx1, by1 = ar["bounds"]
                        mod_rec = _modelo_split_por_btu(r["btu_recomendado"])
                        prof_r = float(cinfra.CATALOGO_HVAC[mod_rec]["profundidade"])
                        pidx = _prox_num_ac(dados["hvac"])
                        dados["hvac"].append(
                            mhvac.criar_equipamento_hvac(
                                modelo=mod_rec,
                                idx=pidx,
                                cx=float(ar["cx"]),
                                cy=by1 - prof_r / 2.0 - 0.01,
                                ambiente=r["ambiente"],
                                rotacao_graus=0.0,
                                z_piso_ambiente=float(ar.get("nivel_piso", z_piso_base)),
                            )
                        )
                        inseridos += 1
                if inseridos > 0:
                    st.session_state["versao_editor_hvac"] = st.session_state.get("versao_editor_hvac", 0) + 1
                    st.toast(f"{inseridos} evaporadora(s) adicionada(s) conforme a carga térmica!", icon="❄️")
                    st.rerun()
                else:
                    st.info("Todos os ambientes climatizáveis já possuem aparelho cadastrado.")

            df_clim = df_an_h[df_an_h["climatizavel"]]
            if not df_clim.empty:
                fig_h = go.Figure()
                fig_h.add_trace(go.Bar(name="Carga Calculada (BTU/h)", x=df_clim["ambiente"], y=df_clim["carga_termica_btu"], marker_color="#f97316"))
                fig_h.add_trace(go.Bar(name="BTU Instalado", x=df_clim["ambiente"], y=df_clim["btu_instalado"], marker_color="#22d3ee"))
                fig_h.update_layout(barmode="group", height=320, margin=dict(l=10, r=10, t=25, b=10), yaxis_title="Capacidade (BTU/h)")
                st.plotly_chart(fig_h, use_container_width=True)
