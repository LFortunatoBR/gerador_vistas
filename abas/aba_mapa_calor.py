"""
Aba de Mapas de Calor Luminotécnico (ABNT NBR ISO/CIE 8995-1)
e Conforto Térmico / Climatização Bioclimática (ABNT NBR 15220 / NBR 16401).

Projetada com cache leve em `st.session_state` por hash de entrada para não pesar
na navegação das demais abas do programa.
"""

import pandas as pd
import streamlit as st

from catalogos import catalogo_bioclimatico as cbio
from motores import motor_mapa_calor as mcalor
try:
    from motores import motor_integracao_ambientes as mint
except Exception:
    mint = None


def renderizar_aba_mapa_calor(dados: dict, cfg: dict, limpar_cache_fn=None) -> None:
    bio = mcalor.normalizar_cfg_bioclimatico(cfg)

    st.caption(
        "Simulação espacial vetorizada de **Iluminância (Lux — ABNT NBR ISO/CIE 8995-1)** e **Conforto Térmico / Climatização (°C & BTU/h — ABNT NBR 15220 / NBR 16401)** "
        "considerando **localização geográfica, ângulo do Norte real, trajetória solar, ventos predominantes, envoltória construtiva, luminárias e jatos de ar-condicionado**."
    )

    mui = cfg.setdefault("estado_ui", {}).setdefault("mapa_calor", {})
    # Toggle leve para evitar qualquer processamento extra quando o usuário estiver editando outras abas
    ct_top1, ct_top2 = st.columns([1.8, 1.0])
    op_modos = [
        "💡 Iluminação (Mapa de Calor Lux)",
        "🌡️ Climatização & Térmico (Mapa de Calor °C / BTU)",
        "📈 Curva Solar & Térmica Diária (06h–22h)",
    ]
    modo_salvo = mui.get("mc_modo_analise_radio", op_modos[0])
    modo_analise = ct_top1.radio(
        "Selecione o Mapa de Calor:",
        op_modos,
        index=op_modos.index(modo_salvo) if modo_salvo in op_modos else 0,
        horizontal=True,
        key="mc_modo_analise_radio",
    )
    mui["mc_modo_analise_radio"] = modo_analise

    res_map = {"⚡ Rápido (25 cm)": 0.25, "✨ Padrão (18 cm)": 0.18, "💎 Fino (12 cm)": 0.12}
    op_res = list(res_map.keys())
    res_salva = mui.get("mc_resolucao_sel", op_res[1])
    res_lbl = ct_top2.selectbox(
        "Malha do Mapa de Calor:",
        options=op_res,
        index=op_res.index(res_salva) if res_salva in op_res else 1,
        key="mc_resolucao_sel",
    )
    mui["mc_resolucao_sel"] = res_lbl
    bio["resolucao_m"] = res_map[res_lbl]

    # ==========================================================================
    # PAINEL DE CONFIGURAÇÃO BIOCLIMÁTICA, SOL, VENTOS & ENVOLTÓRIA (SALVO NO NEON/JSON)
    # ==========================================================================
    with st.expander("🌍 Localização, Norte Real, Sol, Ventos & Envoltória Construtiva (NBR 15220)", expanded=False):
        c_loc1, c_loc2, c_loc3, c_loc4 = st.columns([1.5, 0.85, 0.85, 0.85])
        cid_atual = bio.get("cidade", cbio.OPCOES_CIDADES_CLIMA[0])
        if cid_atual not in cbio.OPCOES_CIDADES_CLIMA:
            cid_atual = cbio.OPCOES_CIDADES_CLIMA[0]
        cid_nova = c_loc1.selectbox(
            "Cidade / Zona Bioclimática (NBR 15220):",
            options=cbio.OPCOES_CIDADES_CLIMA,
            index=cbio.OPCOES_CIDADES_CLIMA.index(cid_atual),
            key="mc_cidade_sel",
        )
        if cid_nova != bio.get("cidade"):
            bio["cidade"] = cid_nova
            spec_c = cbio.CIDADES_BRASIL_CLIMA[cid_nova]
            bio["lat"] = spec_c["lat"]
            bio["lon"] = spec_c["lon"]
            bio["fuso"] = spec_c["fuso"]
            bio["vento_dir"] = spec_c["vento_dir"]
            bio["vento_vel_ms"] = spec_c["vento_vel_ms"]
            bio["umidade_pct"] = spec_c["ur_verao"]
            bio["temp_ext_c"] = spec_c["t_verao_max"]

        bio["lat"] = c_loc2.number_input("Latitude (°)", -55.0, 15.0, float(bio["lat"]), 0.01, format="%.4f", key="mc_lat")
        bio["lon"] = c_loc3.number_input("Longitude (°)", -75.0, -30.0, float(bio["lon"]), 0.01, format="%.4f", key="mc_lon")
        bio["norte_graus"] = c_loc4.number_input(
            "Ângulo Norte Real (°)",
            0.0, 359.0, float(bio.get("norte_graus", 0.0)), 15.0, format="%.0f",
            help="0° = Norte no topo (+Y) da planta DXF; 90° = Norte à direita (+X); 180° = Sul no topo.",
            key="mc_norte_deg",
        )

        st.markdown("**☀️ Data, Horário, Céu e Ventos:**")
        cs1, cs2, cs3, cs4, cs5 = st.columns([1.3, 1.1, 1.2, 0.85, 0.85])
        op_datas = list(cbio.DATAS_PRESET_SOL.keys())
        dt_at = bio.get("data_preset", op_datas[0])
        bio["data_preset"] = cs1.selectbox("Estação / Data:", op_datas, index=op_datas.index(dt_at) if dt_at in op_datas else 0, key="mc_data_sel")
        bio["hora"] = cs2.slider("Hora Local (h):", 6.0, 22.0, float(bio.get("hora", 14.5)), 0.5, format="%.1f h", key="mc_hora_sld")
        op_ceu = list(cbio.CONDICOES_CEU.keys())
        ceu_at = bio.get("ceu", op_ceu[0])
        bio["ceu"] = cs3.selectbox("Condição do Céu:", op_ceu, index=op_ceu.index(ceu_at) if ceu_at in op_ceu else 0, key="mc_ceu_sel")
        v_at = bio.get("vento_dir", "NE")
        bio["vento_dir"] = cs4.selectbox("Vento Predom.:", cbio.OPCOES_DIRECOES_VENTO, index=cbio.OPCOES_DIRECOES_VENTO.index(v_at) if v_at in cbio.OPCOES_DIRECOES_VENTO else 1, key="mc_vento_dir")
        bio["vento_vel_ms"] = cs5.number_input("Vel. Vento (m/s)", 0.0, 15.0, float(bio.get("vento_vel_ms", 3.5)), 0.5, format="%.1f", key="mc_vento_vel")

        ct1, ct2, ct3, ct4 = st.columns([1.15, 0.9, 0.9, 1.15])
        bio["temp_auto_cidade"] = ct1.checkbox("Usar curva térmica típica da cidade", value=bool(bio.get("temp_auto_cidade", True)), key="mc_temp_auto")
        bio["temp_ext_c"] = ct2.number_input("Temp. Ext. Pico (°C)", 5.0, 46.0, float(bio.get("temp_ext_c", 34.0)), 0.5, format="%.1f", disabled=bool(bio["temp_auto_cidade"]), key="mc_temp_man")
        bio["temp_setpoint_ac"] = ct3.number_input("Setpoint AC (°C)", 18.0, 26.0, float(bio.get("temp_setpoint_ac", 23.0)), 0.5, format="%.1f", key="mc_setpoint")
        bio["janelas_abertas_passivo"] = ct4.checkbox("Janelas abertas no modo Passivo (Ventilação)", value=bool(bio.get("janelas_abertas_passivo", True)), key="mc_jan_abertas")

        st.markdown("**🧱 Envoltória Construtiva & Refletâncias Internas:**")
        ce1, ce2, ce3 = st.columns(3)
        op_par = list(cbio.ENVOLTORIA_PAREDES.keys())
        op_cor = list(cbio.CORES_ABSORTANCIA_EXTERNA.keys())
        op_cob = list(cbio.ENVOLTORIA_COBERTURAS.keys())
        op_vid = list(cbio.VIDROS_ESQUADRIAS.keys())
        op_smb = list(cbio.SOMBREAMENTO_ABERTURAS.keys())

        bio["parede_tipo"] = ce1.selectbox("Paredes Externas:", op_par, index=op_par.index(bio["parede_tipo"]) if bio.get("parede_tipo") in op_par else 0, key="mc_par_tipo")
        bio["cor_externa"] = ce2.selectbox("Cor Fachada (Absortância):", op_cor, index=op_cor.index(bio["cor_externa"]) if bio.get("cor_externa") in op_cor else 0, key="mc_cor_ext")
        bio["cobertura_tipo"] = ce3.selectbox("Cobertura / Telhado:", op_cob, index=op_cob.index(bio["cobertura_tipo"]) if bio.get("cobertura_tipo") in op_cob else 0, key="mc_cob_tipo")

        cv1, cv2, cv3, cv4 = st.columns([1.3, 1.1, 0.8, 0.8])
        bio["vidro_tipo"] = cv1.selectbox("Tipo de Vidro:", op_vid, index=op_vid.index(bio["vidro_tipo"]) if bio.get("vidro_tipo") in op_vid else 0, key="mc_vid_tipo")
        bio["sombreamento"] = cv2.selectbox("Sombreamento Aberturas:", op_smb, index=op_smb.index(bio["sombreamento"]) if bio.get("sombreamento") in op_smb else 1, key="mc_somb_sel")
        bio["plano_trabalho_m"] = cv3.number_input("Plano Trab. (m)", 0.0, 1.20, float(bio.get("plano_trabalho_m", 0.75)), 0.05, format="%.2f", key="mc_z_trab")
        bio["fator_manutencao"] = cv4.number_input("Fator Manut. (MF)", 0.50, 1.00, float(bio.get("fator_manutencao", 0.80)), 0.05, format="%.2f", key="mc_mf")

        cr1, cr2, cr3 = st.columns(3)
        bio["refl_teto"] = cr1.slider("Refletância Teto (ρ)", 0.20, 0.90, float(bio.get("refl_teto", 0.80)), 0.05, key="mc_rt")
        bio["refl_parede"] = cr2.slider("Refletância Paredes (ρ)", 0.15, 0.85, float(bio.get("refl_parede", 0.60)), 0.05, key="mc_rw")
        bio["refl_piso"] = cr3.slider("Refletância Piso (ρ)", 0.05, 0.65, float(bio.get("refl_piso", 0.25)), 0.05, key="mc_rp")

    # Painel direto para Unir / Integrar Ambientes Fisicamente (sem perder nomes individuais!)
    if mint is not None:
        n_int_cal = len(mint.garantir_integracoes_fisicas(dados))
        with st.expander(f"🔗 Ambientes Fisicamente Integrados — Conceito Aberto ({n_int_cal} manual(is) + Detecção Automática)", expanded=False):
            mint.renderizar_ui_integracao_ambientes(st, dados, cfg, prefixo_key="mc_int", limpar_cache_fn=limpar_cache_fn)

    # Malha 2D com cache por assinatura (0 ms em reruns sem mudança geométrica)
    cache = st.session_state.setdefault("_mc_cache", {})
    usar_auto_int = bool(bio.get("integrar_abertos_auto", True))
    chave_malha = mcalor.assinatura_mapa_calor(dados, {"res": bio["resolucao_m"], "auto_int": usar_auto_int}, "malha")
    if cache.get("k_malha") != chave_malha:
        cache["malha"] = mcalor.preparar_malha_ambientes(dados, resolucao_m=float(bio["resolucao_m"]), usar_deteccao_auto=usar_auto_int)
        cache["k_malha"] = chave_malha
    malha = cache["malha"]

    # ==========================================================================
    # MODO 1: MAPA DE CALOR LUMINOTÉCNICO (LUX — NBR ISO/CIE 8995-1)
    # ==========================================================================
    if "Iluminação" in modo_analise:
        op_mluz = ["Artificial + Natural", "Somente Artificial (Noturno)", "Somente Luz Natural (Diurno)"]
        ml_salvo = mui.get("mc_modo_luz_radio", op_mluz[0])
        modo_luz = st.radio(
            "Fontes consideradas no Mapa de Calor:",
            op_mluz,
            index=op_mluz.index(ml_salvo) if ml_salvo in op_mluz else 0,
            horizontal=True,
            key="mc_modo_luz_radio",
        )
        mui["mc_modo_luz_radio"] = modo_luz

        # Controle interativo de Interruptores & Trilhos Magnéticos (simular cenas ON/OFF no Mapa de Calor Lux!)
        if "Artificial" in modo_luz and (dados.get("iluminacao") or []):
            try:
                from motores import motor_planta_refletida_teto as _mrcp_mc
                _mrcp_mc.normalizar_campos_rcp_iluminacao(dados)
                _ints_mc = _mrcp_mc.obter_interruptores_planta(dados)
                _trilhos_mc = _mrcp_mc.listar_trilhos_magneticos(dados)
                _ints_ativos_mc = []
                for _sw in _ints_mc:
                    _l_sw = [x for x in dados.get("iluminacao", []) if x.get("ativo", True) and _sw["id"] in (x.get("interruptores_ids") or [])]
                    if _l_sw:
                        _ints_ativos_mc.append((_sw, _l_sw, any(x.get("ligada", True) for x in _l_sw)))
                if _ints_ativos_mc or _trilhos_mc:
                    _n_off = sum(1 for x in dados.get("iluminacao", []) if x.get("ativo", True) and not _mrcp_mc.eh_trilho_magnetico(x) and not x.get("ligada", True))
                    with st.expander(
                        f"🔘 Acionar Interruptores & Trilhos Magnéticos — Simular Cenas ON/OFF ({len(_ints_ativos_mc)} interruptor(es) • {len(_trilhos_mc)} trilho(s)"
                        + (f" • {_n_off} apagada(s)" if _n_off else " • Todas ligadas") + ")",
                        expanded=(_n_off > 0),
                    ):
                        ca_on, ca_off = st.columns(2)
                        if ca_on.button("☀️ Ligar Todas as Luminárias e Trilhos", use_container_width=True, key="mc_btn_all_on"):
                            _mrcp_mc.definir_estado_todos_interruptores(dados, True)
                            cache.clear()
                            st.rerun()
                        if ca_off.button("🌑 Desligar Todas as Luminárias e Trilhos", use_container_width=True, key="mc_btn_all_off"):
                            _mrcp_mc.definir_estado_todos_interruptores(dados, False)
                            cache.clear()
                            st.rerun()
                        if _ints_ativos_mc:
                            cols_sw = st.columns(min(4, len(_ints_ativos_mc)))
                            for _idx_s, (_sw, _l_sw, _st_on) in enumerate(_ints_ativos_mc):
                                _n_tr = sum(1 for x in _l_sw if _mrcp_mc.eh_trilho_magnetico(x))
                                _n_lm = len(_l_sw) - _n_tr
                                _lbl = f"{'💡' if _st_on else '🌑'} {_sw['id']} ({_sw.get('ambiente') or 'Geral'}: {_n_tr}T+{_n_lm}L)" if _n_tr else f"{'💡' if _st_on else '🌑'} {_sw['id']} ({_sw.get('ambiente') or 'Geral'}: {_n_lm}L)"
                                if cols_sw[_idx_s % len(cols_sw)].button(_lbl, use_container_width=True, key=f"mc_tog_sw_{_sw['id']}"):
                                    _mrcp_mc.acionar_interruptor_rcp(dados, interruptor_id=_sw["id"])
                                    cache.clear()
                                    st.rerun()
                        if _trilhos_mc:
                            cols_tr = st.columns(min(4, len(_trilhos_mc)))
                            for _idx_t, _tr in enumerate(_trilhos_mc):
                                _st_t = bool(_tr.get("ligada", True))
                                _lbl_t = f"{'💡' if _st_t else '🌑'} Trilho {_tr['id']} ({_tr['montagem']} • {_tr['qtd_luminarias']} lum.)"
                                if cols_tr[_idx_t % len(cols_tr)].button(_lbl_t, use_container_width=True, key=f"mc_tog_tr_{_tr['id']}"):
                                    _mrcp_mc.acionar_interruptor_rcp(dados, trilho_id=_tr["id"])
                                    cache.clear()
                                    st.rerun()
            except Exception:
                pass

        chave_lux = mcalor.assinatura_mapa_calor(dados, bio, f"lux_{modo_luz}")
        if cache.get("k_lux") != chave_lux:
            cache["res_lux"] = mcalor.calcular_mapa_iluminacao(dados, cfg, malha, bio, modo_luz=modo_luz)
            cache["k_lux"] = chave_lux
        res_lux = cache["res_lux"]

        n_ok = sum(1 for r in res_lux["tabela"] if "Adequado" in r["Status"])
        n_sub = sum(1 for r in res_lux["tabela"] if "Sub-iluminado" in r["Status"])
        k1, k2, k3, k4, k5 = st.columns(5)
        k1.metric("Iluminância Média", f"{res_lux['media_geral_lx']:.0f} lx")
        k2.metric("Mínimo P5 / Máx", f"{res_lux['min_geral_lx']:.0f} / {res_lux['max_geral_lx']:.0f} lx")
        k3.metric("Potência Iluminação", f"{res_lux['pot_total_w']:.0f} W")
        k4.metric("Ambientes Conformes", f"{n_ok} / {len(res_lux['tabela'])}")
        k5.metric("Sub-iluminados", n_sub)

        if len(res_lux["fontes_plot"]) == 0 and "Artificial" in modo_luz:
            st.warning("💡 Nenhuma luminária cadastrada ainda. Cadastre spots, plafons ou fitas LED na aba **💡 Gesso Complexo & Iluminação** (ou abajures na Humanização) para visualizar os focos artificiais.")

        fig_lux = mcalor.criar_figura_mapa_calor_lux(dados, malha, bio, res_lux, modo_luz)
        st.plotly_chart(fig_lux, use_container_width=True)

        st.subheader("📋 Diagnóstico Luminotécnico por Ambiente (ABNT NBR ISO/CIE 8995-1)")
        st.dataframe(pd.DataFrame(res_lux["tabela"]), use_container_width=True, hide_index=True)

    # ==========================================================================
    # MODO 2: MAPA DE CALOR TÉRMICO & CLIMATIZAÇÃO (°C / BTU)
    # ==========================================================================
    elif "Climatização" in modo_analise:
        op_mac = ["Com Ar-Condicionado", "Passivo (Sem AC — Análise Bioclimática)", "Comparativo Lado a Lado (Passivo × Com AC)"]
        ma_salvo = mui.get("mc_modo_ac_radio", op_mac[0])
        modo_ac = st.radio(
            "Cenário Térmico:",
            op_mac,
            index=op_mac.index(ma_salvo) if ma_salvo in op_mac else 0,
            horizontal=True,
            key="mc_modo_ac_radio",
        )
        mui["mc_modo_ac_radio"] = modo_ac

        if "Comparativo" in modo_ac:
            k_p = mcalor.assinatura_mapa_calor(dados, bio, "term_passivo")
            k_a = mcalor.assinatura_mapa_calor(dados, bio, "term_ac")
            if cache.get("k_tp") != k_p:
                cache["res_tp"] = mcalor.calcular_mapa_termico_climatizacao(dados, cfg, malha, bio, modo_ac="Passivo (Sem AC)")
                cache["k_tp"] = k_p
            if cache.get("k_ta") != k_a:
                cache["res_ta"] = mcalor.calcular_mapa_termico_climatizacao(dados, cfg, malha, bio, modo_ac="Com Ar-Condicionado")
                cache["k_ta"] = k_a
            res_tp, res_ta = cache["res_tp"], cache["res_ta"]

            m1, m2, m3, m4, m5 = st.columns(5)
            m1.metric("Temp. Externa", f"{res_tp['t_ext']:.1f} °C")
            m2.metric("Média Passiva (Sem AC)", f"{res_tp['temp_media_c']:.1f} °C")
            m3.metric("Média Climatizada (c/ AC)", f"{res_ta['temp_media_c']:.1f} °C", delta=f"{res_ta['temp_media_c'] - res_tp['temp_media_c']:+.1f} °C", delta_color="inverse")
            m4.metric("Carga Térmica Total", f"{res_ta['btu_req_total']:,} BTU/h".replace(",", "."))
            m5.metric("AC Instalado", f"{res_ta['btu_inst_total']:,} BTU/h".replace(",", "."))

            col_p, col_a = st.columns(2)
            col_p.plotly_chart(mcalor.criar_figura_mapa_calor_termico(dados, malha, bio, res_tp, "Passivo (Sem AC)"), use_container_width=True)
            col_a.plotly_chart(mcalor.criar_figura_mapa_calor_termico(dados, malha, bio, res_ta, "Com Ar-Condicionado"), use_container_width=True)
            res_tbl = res_ta
        else:
            k_t = mcalor.assinatura_mapa_calor(dados, bio, f"term_{modo_ac}")
            if cache.get("k_term") != k_t:
                cache["res_term"] = mcalor.calcular_mapa_termico_climatizacao(dados, cfg, malha, bio, modo_ac=modo_ac)
                cache["k_term"] = k_t
            res_t = cache["res_term"]

            m1, m2, m3, m4, m5 = st.columns(5)
            m1.metric("Temp. Externa", f"{res_t['t_ext']:.1f} °C")
            m2.metric("Temp. Média Interna", f"{res_t['temp_media_c']:.1f} °C")
            m3.metric("Pico de Calor Interno", f"{res_t['temp_max_c']:.1f} °C")
            m4.metric("Carga Requerida", f"{res_t['btu_req_total']:,} BTU/h".replace(",", "."))
            m5.metric("AC Instalado", f"{res_t['btu_inst_total']:,} BTU/h".replace(",", "."))

            if "Com Ar" in modo_ac and res_t["btu_inst_total"] == 0:
                st.info("❄️ Nenhuma evaporadora de ar-condicionado cadastrada ainda. Cadastre splits na aba **❄️ AC & Análises (Lux / BTU)** para visualizar os jatos de resfriamento no mapa.")

            st.plotly_chart(mcalor.criar_figura_mapa_calor_termico(dados, malha, bio, res_t, modo_ac), use_container_width=True)
            res_tbl = res_t

        sol_t = res_tbl["sol"]
        st.caption(
            f"🧭 **Posição Solar ({bio['data_preset']} às {bio['hora']:.1f}h):** "
            f"Azimute `{sol_t['azimute_deg']:.1f}°` • Altitude `{sol_t['altitude_deg']:.1f}°` • "
            f"Irradiância Direta `{sol_t['i_dn']:.0f} W/m²` • Global Horizontal `{sol_t['i_glob_h']:.0f} W/m²` • "
            f"Vento `{bio['vento_dir']}` ({bio['vento_vel_ms']:.1f} m/s)."
        )
        if res_tbl.get("resumo_zonas"):
            st.subheader("🔗 Balanço Consolidado por Zona Fisicamente Integrada (Ambientes Conectados sem Parede)")
            st.dataframe(pd.DataFrame(res_tbl["resumo_zonas"]), use_container_width=True, hide_index=True)
        st.subheader("📋 Balanço Térmico, Ventilação & Climatização por Ambiente")
        st.dataframe(pd.DataFrame(res_tbl["tabela"]), use_container_width=True, hide_index=True)

    # ==========================================================================
    # MODO 3: CURVA SOLAR & TÉRMICA DIÁRIA (06h–22h)
    # ==========================================================================
    else:
        k_d = mcalor.assinatura_mapa_calor(dados, bio, "perfil_diario")
        if cache.get("k_diario") != k_d:
            cache["perfil_diario"] = mcalor.calcular_perfil_diario_termico(dados, cfg, malha, bio)
            cache["k_diario"] = k_d
        perfil = cache["perfil_diario"]

        todos_a = list(perfil["por_amb"].keys())
        def_a = [x for x in (mui.get("mc_diario_ambs_ms") or []) if x in todos_a] or todos_a[: min(6, len(todos_a))]
        sel_a = st.multiselect(
            "Ambientes exibidos na curva horária:",
            options=todos_a,
            default=def_a,
            key="mc_diario_ambs_ms",
        )
        mui["mc_diario_ambs_ms"] = list(sel_a)
        fig_t, fig_r = mcalor.criar_figura_curva_diaria(perfil, ambientes_sel=sel_a)
        st.plotly_chart(fig_t, use_container_width=True)
        st.plotly_chart(fig_r, use_container_width=True)
