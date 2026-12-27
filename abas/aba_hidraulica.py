"""
Aba Modular: Hidrossanitário Profissional Completo (AF, AQ, ESG, AP & Confrontação Elétrica × Hidráulica).
"""

import pandas as pd
import streamlit as st

from catalogos import catalogo_hidraulica as chidro
from motores import motor_clash_mep as mclash
from motores import motor_hidraulica as mhidro


def renderizar_aba_hidraulica(
    dados: dict,
    cfg: dict,
    limpar_cache_fn=None,
) -> None:
    st.subheader("💧 Hidrossanitário Profissional & Confrontação MEP (NBR 5626 / 7198 / 8160 / 10844)")

    ch = mhidro.obter_cfg_hidraulica(cfg)
    nos, pts = mhidro.garantir_estrutura_hidraulica(dados, cfg)
    analise = mhidro.analisar_sistema_hidrossanitario(dados, cfg)
    rm = analise["resumo"]

    clash_res = mclash.detectar_colisoes_eletrica_hidraulica(
        dados, cfg, analise_hid=analise,
        tolerancia_hard_m=float(st.session_state.get("hid_clash_tol_hard", 0.12)),
        tolerancia_soft_m=float(st.session_state.get("hid_clash_tol_soft", 0.25)),
    )

    k1, k2, k3, k4, k5, k6 = st.columns(6)
    k1.metric("Reservatório Rec.", f"{rm['vol_reservatorio_rec_l']:,} L".replace(",", "."), f"Mín: {rm['vol_reservatorio_min_l']:.0f} L")
    k2.metric("Aquecimento (AQ)", "Ativo" if rm["usar_aquecimento"] else "Desativado", rm["sistema_aquecimento"][:18])
    k3.metric("Pontos AF / AQ", f"{rm['qtd_af']} / {rm['qtd_aq']}")
    k4.metric("Pontos ESG / AP", f"{rm['qtd_esg']} / {rm['qtd_ap']}")
    k5.metric("Tubos / Custo Est.", f"{rm['metros_tubos_total']:.1f} m", f"R$ {rm['custo_hidraulica']:,.0f}")
    k6.metric(
        "Confrontação MEP",
        f"{clash_res['total']} choque(s)" if clash_res["total"] else "0 choques",
        f"{clash_res['qtd_hard']} Hard / {clash_res['qtd_soft']} Soft" if clash_res["total"] else "Sem colisões",
        delta_color="inverse" if clash_res["qtd_hard"] > 0 else "normal",
    )

    sub_infra, sub_pts, sub_vis, sub_dim, sub_chk, sub_clash = st.tabs(
        [
            f"🏗️ 1. Reservatório, Aquec., DXF & Nós ({len(nos)})",
            f"🚿 2. Peças, Ramais & Conexões ({len(pts)})",
            "📐 3. Planta 2D & Esquema",
            "📊 4. Perda de Carga (Trechos) & Quantitativos",
            "✅ 5. Checklist (Pressão/Vel.), PDF & DXF",
            f"⚠️ 6. Confrontação Elét. × Hidro ({clash_res['total']})",
        ]
    )

    nomes_ambs = [""] + [a["nome"] for a in dados.get("ambientes", [])]
    z_piso = float(cfg.get("nivel_piso_base", 0.0))
    z_laje = float(cfg.get("nivel_laje_sup", 2.90))
    esp_ls = float(cfg.get("espessura_laje_sup", 0.12)) if cfg.get("tem_laje_sup", True) else 0.0
    z_topo = z_laje + esp_ls

    with sub_infra:
        st.markdown("#### ⚙️ Parâmetros Normativos, Aquecimento (NBR 7198) e Métodos de Cálculo")
        c1, c2, c3, c4, c5 = st.columns([0.75, 0.85, 0.75, 0.95, 1.45])
        ch["num_moradores"] = c1.number_input("Moradores", 1, 30, int(ch.get("num_moradores", 4)), 1, key="hid_moradores")
        ch["consumo_per_capita_l_dia"] = c2.number_input("Consumo (L/hab·d)", 80, 400, int(ch.get("consumo_per_capita_l_dia", 150)), 10, key="hid_percap")
        ch["dias_reserva"] = c3.number_input("Reserva (dias)", 1.0, 5.0, float(ch.get("dias_reserva", 2.0)), 0.5, key="hid_diasres")
        aq_antes = bool(ch.get("usar_aquecimento", True))
        ch["usar_aquecimento"] = c4.toggle("🔥 Ativar Água Quente (AQ)", value=aq_antes, key="hid_tog_usar_aq")
        if bool(ch["usar_aquecimento"]) != aq_antes:
            for _nh in dados.get("hidro_nos", []):
                if str(_nh.get("sistema", "")).upper() == "AQ":
                    _nh["ativo"] = bool(ch["usar_aquecimento"])
            st.session_state["versao_editor_hidro"] = st.session_state.get("versao_editor_hidro", 0) + 1
            if limpar_cache_fn:
                limpar_cache_fn()
            st.rerun()
        idx_aq = chidro.OPCOES_SISTEMA_AQUECIMENTO.index(ch["sistema_aquecimento"]) if ch.get("sistema_aquecimento") in chidro.OPCOES_SISTEMA_AQUECIMENTO else 0
        ch["sistema_aquecimento"] = c5.selectbox(
            "Tipo de Aquecimento (Boiler / Gás / Solar)",
            chidro.OPCOES_SISTEMA_AQUECIMENTO,
            index=idx_aq,
            disabled=not bool(ch["usar_aquecimento"]),
            key="hid_sys_aq",
        )

        cm1, cm2, cm3 = st.columns([1.45, 1.35, 1.0])
        idx_mv = chidro.OPCOES_METODO_VAZAO.index(ch["metodo_vazao"]) if ch.get("metodo_vazao") in chidro.OPCOES_METODO_VAZAO else 0
        ch["metodo_vazao"] = cm1.selectbox("Método de Estimativa de Vazão", chidro.OPCOES_METODO_VAZAO, index=idx_mv, key="hid_met_vazao")
        idx_eq = chidro.OPCOES_EQUACAO_PERDA.index(ch["equacao_perda_carga"]) if ch.get("equacao_perda_carga") in chidro.OPCOES_EQUACAO_PERDA else 0
        ch["equacao_perda_carga"] = cm2.selectbox("Equação de Perda de Carga", chidro.OPCOES_EQUACAO_PERDA, index=idx_eq, key="hid_eq_perda")
        idx_maq = chidro.OPCOES_MATERIAL_AQ.index(ch["material_aq"]) if ch.get("material_aq") in chidro.OPCOES_MATERIAL_AQ else 0
        ch["material_aq"] = cm3.selectbox("Tubulação AQ", chidro.OPCOES_MATERIAL_AQ, index=idx_maq, disabled=not bool(ch["usar_aquecimento"]), key="hid_mat_aq")

        ct1, ct2, ct3, ct4, ct5, ct6 = st.columns([0.8, 0.8, 0.8, 0.9, 0.9, 1.05])
        ch["temp_agua_fria_c"] = ct1.number_input("T. Fria (°C)", 10.0, 30.0, float(ch.get("temp_agua_fria_c", 20.0)), 1.0, disabled=not bool(ch["usar_aquecimento"]), key="hid_tfria")
        ch["temp_agua_quente_c"] = ct2.number_input("T. Quente (°C)", 45.0, 80.0, float(ch.get("temp_agua_quente_c", 60.0)), 2.0, disabled=not bool(ch["usar_aquecimento"]), key="hid_tquente")
        ch["temp_uso_misturador_c"] = ct3.number_input("T. Uso Mist. (°C)", 32.0, 50.0, float(ch.get("temp_uso_misturador_c", 40.0)), 1.0, disabled=not bool(ch["usar_aquecimento"]), key="hid_tuso")
        ch["intensidade_chuva_mm_h"] = ct4.number_input("Chuva AP (mm/h)", 60.0, 300.0, float(ch.get("intensidade_chuva_mm_h", 150.0)), 10.0, key="hid_chuva")
        ch["altura_barrilete_sobre_laje_m"] = ct5.number_input("Barrilete s/ Laje (m)", 0.20, 2.50, float(ch.get("altura_barrilete_sobre_laje_m", 0.55)), 0.05, key="hid_barril")
        ch["incluir_no_orcamento_global"] = ct6.checkbox("Somar no Orçamento", value=bool(ch.get("incluir_no_orcamento_global", True)), key="hid_inc_orc")

        with st.expander("🔍 Associar Reservatório, Caixas (Pluvial / Inspeção / Gordura), Subidas/Quedas e Ralos por Layer/Bloco do DXF", expanded=False):
            filtros = ch.setdefault("filtros_dxf", {})
            f1, f2, f3 = st.columns(3)
            filtros["reservatorio"] = f1.text_input("Palavras-chave Reservatório Superior", value=str(filtros.get("reservatorio", "RESERV, CAIXA DAGUA, CAIXA D AGUA, CAIXA DE AGUA, CX AGUA")), key="hid_flt_res")
            filtros["caixa_pluvial"] = f2.text_input("Palavras-chave Caixa Pluvial (AP)", value=str(filtros.get("caixa_pluvial", "PLUVIAL, CX AP, CXAP, AREIA")), key="hid_flt_ap")
            filtros["caixa_inspecao"] = f3.text_input("Palavras-chave Caixa Inspeção (ESG)", value=str(filtros.get("caixa_inspecao", "INSPECAO, CXI, CI")), key="hid_flt_ci")
            f4, f5, f6 = st.columns(3)
            filtros["caixa_gordura"] = f4.text_input("Palavras-chave Caixa Gordura (ESG)", value=str(filtros.get("caixa_gordura", "GORDURA, CXG, CG, CGS")), key="hid_flt_cg")
            filtros["ralo_sifonado"] = f5.text_input("Palavras-chave Ralo Sifonado", value=str(filtros.get("ralo_sifonado", "RALO SIF, CX SIF, SIFONAD, RS, CS")), key="hid_flt_rs")
            filtros["ralo_seco"] = f6.text_input("Palavras-chave Ralo Seco", value=str(filtros.get("ralo_seco", "RALO SECO, RALO LINEAR, RALO BOX, RALO")), key="hid_flt_rse")

            if st.session_state.get("dxf_bytes"):
                mapa_ly_h = (cfg.get("entrada_dxf") or {}).get("mapa_layers") or {}
                layers_h_sel = list(mapa_ly_h.get("hidraulica") or [])
                if st.button("🔄 Extrair & Ajustar Reservatório, Caixas, Ralos, Subidas/Quedas e Pontos do DXF", type="primary", use_container_width=True, key="btn_ext_hidro_full_dxf"):
                    unid_s = str((cfg.get("entrada_dxf") or {}).get("unidade", "Metros (1.0)"))
                    esc_s = 1.0 if "Metros" in unid_s else (0.01 if "Centímetros" in unid_s else 0.001)
                    nos_e, pts_e = mhidro.extrair_hidraulica_completa_dxf(
                        st.session_state.dxf_bytes, layers_h_sel, cfg_global=cfg, escala=esc_s, ambientes=dados.get("ambientes", [])
                    )
                    if nos_e or pts_e:
                        msg_e = mhidro.mesclar_hidraulica_extraida_no_projeto(dados, cfg, nos_e, pts_e)
                        st.session_state["versao_editor_hidro"] = st.session_state.get("versao_editor_hidro", 0) + 1
                        if limpar_cache_fn:
                            limpar_cache_fn()
                        st.toast(msg_e, icon="💧")
                        st.rerun()
                    else:
                        st.warning("Nenhum bloco ou polilinha hidráulica reconhecida com esses nomes. Veja o diagnóstico de blocos do DXF abaixo ou ajuste as palavras-chave acima.")
                if st.button("🔎 Diagnosticar Blocos & Entidades Hidráulicas no DXF Atual", use_container_width=True, key="btn_diag_hidro_dxf"):
                    unid_d = str((cfg.get("entrada_dxf") or {}).get("unidade", "Metros (1.0)"))
                    esc_d = 1.0 if "Metros" in unid_d else (0.01 if "Centímetros" in unid_d else 0.001)
                    st.session_state["_diag_hidro_dxf"] = mhidro.inspecionar_blocos_hidraulicos_dxf(st.session_state.dxf_bytes, layers_h_sel, cfg_global=cfg, escala=esc_d)
                if st.session_state.get("_diag_hidro_dxf"):
                    st.dataframe(pd.DataFrame(st.session_state["_diag_hidro_dxf"]), use_container_width=True, hide_index=True)
            else:
                st.caption("Suba o arquivo `.dxf` na barra lateral para extrair automaticamente Reservatório, Caixas, Ralos e Pontos.")

        ba1, ba2 = st.columns([1.3, 1.3])
        if ba1.button("✨ Sugerir Kit Hidrossanitário Automático (pelos Ambientes & Telhados)", type="primary", use_container_width=True, key="btn_sug_kit_hidro"):
            msg_s = mhidro.sugerir_kit_hidrossanitario_automatico(dados, cfg)
            st.session_state["versao_editor_hidro"] = st.session_state.get("versao_editor_hidro", 0) + 1
            if limpar_cache_fn:
                limpar_cache_fn()
            st.toast(msg_s, icon="💧")
            st.rerun()

        with ba2.popover("➕ Adicionar Nó / Subida / Queda / Conexão Tê / Caixa", use_container_width=True):
            t_novo = st.selectbox("Tipo de Nó:", chidro.OPCOES_TIPO_NO_HIDRO, key="pop_hid_no_tipo")
            amb_novo = st.selectbox("Ambiente:", nomes_ambs, key="pop_hid_no_amb")
            con_novo = st.selectbox("Tipo de Conexão:", chidro.OPCOES_CONEXAO_HIDRO, key="pop_hid_no_con")
            dn_novo = st.selectbox("Diâmetro Manual (mm) [0=Auto]:", chidro.OPCOES_DN_HIDRO_MM, key="pop_hid_no_dn")
            b = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]
            px_def, py_def = 0.5 * (float(b[0]) + float(b[2])), 0.5 * (float(b[1]) + float(b[3]))
            if amb_novo:
                a_o = next((a for a in dados.get("ambientes", []) if a["nome"] == amb_novo), None)
                if a_o:
                    px_def, py_def = float(a_o["cx"]), float(a_o["cy"])
            if st.button("Adicionar Nó Agora", type="primary", use_container_width=True, key="btn_add_no_hid"):
                n_idx = sum(1 for x in dados["hidro_nos"] if x["tipo"] == t_novo) + 1
                dados["hidro_nos"].append(
                    mhidro.criar_no_hidro(
                        t_novo, idx=n_idx, cx=px_def, cy=py_def, ambiente=amb_novo,
                        tipo_conexao=con_novo, dn_manual_mm=int(dn_novo), z_laje_sup=z_topo, z_piso_base=z_piso,
                    )
                )
                st.session_state["versao_editor_hidro"] = st.session_state.get("versao_editor_hidro", 0) + 1
                if limpar_cache_fn:
                    limpar_cache_fn()
                st.rerun()

        # Conector Rápido em Sequência (Montante -> Jusante) para Esgoto, Água Fria, Água Quente e Pluvial!
        els_unif = mhidro.listar_todos_elementos_hidro(dados, cfg)
        mapa_lbl_el = {x["id"]: x["label"] for x in els_unif}
        ids_todos = [""] + [x["id"] for x in els_unif]

        with st.expander("🔗 Conectar Ramal Inteiro em Sequência (Montante ➔ Jusante: Ralos ➔ Conexões/Tês/Curvas ➔ Caixas ➔ Rede)", expanded=False):
            st.caption(
                "Escolha a rede e selecione os pontos/conexões/caixas na **ordem exata do fluxo** "
                "(ex. Esgoto: `HD16 (Ralo Seco)` → `HD15 (Ralo Sifonado)` → `CESG01 (Tê/Curva)` → `CXI01` → `REDE01`). "
                "Dica: na aba **🧊 Maquete 3D**, você também pode clicar em **🔗 Ligar Hidráulica em Sequência** para ir clicando nos pontos diretamente no 3D!"
            )
            sq1, sq2, sq3 = st.columns([0.9, 0.8, 2.3])
            rede_seq = sq1.selectbox("Rede:", ["ESG", "AF", "AQ", "AP"], key="hid_seq_rede")
            dn_seq = sq2.selectbox("DN Manual (mm) [0=Auto]:", chidro.OPCOES_DN_HIDRO_MM, key="hid_seq_dn")
            seq_escolhida = sq3.multiselect(
                "Ordem Montante ➔ Jusante (clique na sequência do fluxo):",
                options=[x["id"] for x in els_unif],
                format_func=lambda cid: mapa_lbl_el.get(cid, cid),
                key="hid_seq_ms",
            )
            if len(seq_escolhida) >= 2:
                st.info("Fluxo previsto: **" + " ➔ ".join(seq_escolhida) + "**")
            bc_s1, bc_s2, bc_s3 = st.columns([1.4, 1.1, 1.0])
            if bc_s1.button("🔗 Ligar Sequência Completa Agora", type="primary", use_container_width=True, disabled=(len(seq_escolhida) < 2), key="btn_ligar_seq_hid"):
                pares_s = [(seq_escolhida[i], seq_escolhida[i + 1]) for i in range(len(seq_escolhida) - 1)]
                ok_s, msg_s = mhidro.aplicar_sequencia_ligacoes_hidro(dados, cfg, pares_s, rede=rede_seq, dn_mm=int(dn_seq))
                st.session_state["versao_editor_hidro"] = st.session_state.get("versao_editor_hidro", 0) + 1
                if limpar_cache_fn:
                    limpar_cache_fn()
                st.toast(msg_s, icon="🔗" if ok_s else "⚠️")
                st.rerun()
            if bc_s2.button("🧹 Limpar Só Padrões Antigos", use_container_width=True, key="btn_limpar_pad_hid"):
                _, msg_lp = mhidro.limpar_ligacoes_padrao_preservando_manuais(dados, cfg)
                st.session_state["versao_editor_hidro"] = st.session_state.get("versao_editor_hidro", 0) + 1
                if limpar_cache_fn:
                    limpar_cache_fn()
                st.toast(msg_lp, icon="🧹")
                st.rerun()
            if bc_s3.button("🗑️ Zerar Todas Ligações", use_container_width=True, key="btn_zerar_todas_lig_hid"):
                _, msg_zt = mhidro.limpar_todas_ligacoes_hidro(dados, cfg)
                st.session_state["versao_editor_hidro"] = st.session_state.get("versao_editor_hidro", 0) + 1
                if limpar_cache_fn:
                    limpar_cache_fn()
                st.toast(msg_zt, icon="🗑️")
                st.rerun()

            ligs_at = dados.get("hidro_ligacoes", [])
            if ligs_at:
                st.markdown(f"**Trechos Ligados em Sequência ({len(ligs_at)}):**")
                df_ligs = pd.DataFrame([
                    {"ativo": bool(x.get("ativo", True)), "id": x["id"], "rede": x["rede"], "origem": x["origem"], "destino": x["destino"], "dn_mm": int(x.get("dn_mm", 0) or 0)}
                    for x in ligs_at
                ])
                ed_ligs = st.data_editor(
                    df_ligs,
                    use_container_width=True,
                    hide_index=True,
                    num_rows="dynamic",
                    key=f"ed_hidro_ligs_v{st.session_state.get('versao_editor_hidro', 0)}",
                    column_config={
                        "ativo": st.column_config.CheckboxColumn("Ativo"),
                        "id": st.column_config.TextColumn("ID", disabled=True),
                        "rede": st.column_config.SelectboxColumn("Rede", options=["ESG", "AF", "AQ", "AP"]),
                        "origem": st.column_config.SelectboxColumn("Montante (De)", options=ids_todos),
                        "destino": st.column_config.SelectboxColumn("Jusante (Para)", options=ids_todos),
                        "dn_mm": st.column_config.SelectboxColumn("DN (mm)", options=chidro.OPCOES_DN_HIDRO_MM),
                    },
                )
                novas_ligs = []
                for idx_l, rl in ed_ligs.iterrows():
                    o_l = str(rl.get("origem") or "").strip().upper()
                    d_l = str(rl.get("destino") or "").strip().upper()
                    if o_l and d_l and o_l != d_l:
                        novas_ligs.append({
                            "id": str(rl.get("id") or f"LIG{idx_l + 1:02d}").strip().upper(),
                            "ativo": bool(rl.get("ativo", True)),
                            "rede": str(rl.get("rede") or "ESG").upper(),
                            "origem": o_l,
                            "destino": d_l,
                            "dn_mm": int(rl.get("dn_mm") or 0),
                        })
                dados["hidro_ligacoes"] = novas_ligs

        st.markdown("**Tabela de Nós, Subidas/Quedas, Caixas & Conexões Tê (1 Montante → até 2 Jusantes — aceita qualquer Nó ou Ponto HDP!):**")
        ids_nos = ids_todos
        df_nos = pd.DataFrame(
            [
                {
                    "ativo": bool(n["ativo"]),
                    "id": n["id"],
                    "tipo": n["tipo"],
                    "nome": n["nome"],
                    "sistema": n["sistema"],
                    "pai_id": n.get("pai_id", ""),
                    "jusante_id": n.get("jusante_id", ""),
                    "jusante_2_id": n.get("jusante_2_id", ""),
                    "tipo_conexao": n.get("tipo_conexao", "Joelho 90°"),
                    "dn_manual_mm": int(n.get("dn_manual_mm", 0)),
                    "ambiente": n.get("ambiente", ""),
                    "cx": float(n["cx"]),
                    "cy": float(n["cy"]),
                    "z_inst": float(n["z_inst"]),
                    "rotacao_graus": float(n.get("rotacao_graus", 0.0)),
                    "volume_l": int(n.get("volume_l", 0)),
                }
                for n in nos
            ]
        )
        ed_nos = st.data_editor(
            df_nos,
            use_container_width=True,
            hide_index=True,
            key=f"ed_hidro_nos_v{st.session_state.get('versao_editor_hidro', 0)}",
            column_config={
                "ativo": st.column_config.CheckboxColumn("Ativo"),
                "id": st.column_config.TextColumn("ID", disabled=True),
                "tipo": st.column_config.SelectboxColumn("Tipo", options=chidro.OPCOES_TIPO_NO_HIDRO),
                "nome": st.column_config.TextColumn("Descrição"),
                "sistema": st.column_config.TextColumn("Rede", disabled=True),
                "pai_id": st.column_config.SelectboxColumn("Montante", options=ids_nos),
                "jusante_id": st.column_config.SelectboxColumn("Jusante 1 (Direta)", options=ids_nos),
                "jusante_2_id": st.column_config.SelectboxColumn("Jusante 2 (Tê)", options=ids_nos),
                "tipo_conexao": st.column_config.SelectboxColumn("Tipo de Conexão", options=chidro.OPCOES_CONEXAO_HIDRO),
                "dn_manual_mm": st.column_config.SelectboxColumn("DN (mm) [0=Auto]", options=chidro.OPCOES_DN_HIDRO_MM),
                "ambiente": st.column_config.TextColumn("Ambiente"),
                "cx": st.column_config.NumberColumn("X (m)", step=0.05, format="%.3f"),
                "cy": st.column_config.NumberColumn("Y (m)", step=0.05, format="%.3f"),
                "z_inst": st.column_config.NumberColumn("Cota Z (m)", step=0.05, format="%.2f"),
                "rotacao_graus": st.column_config.NumberColumn("Rot. Z (°)", min_value=0.0, max_value=360.0, step=15.0, format="%.0f"),
                "volume_l": st.column_config.NumberColumn("Vol. (L)", min_value=0, max_value=50000, step=500),
            },
        )
        for i, row in ed_nos.iterrows():
            ni = dados["hidro_nos"][i]
            ant_p, ant_j1, ant_j2 = str(ni.get("pai_id", "")), str(ni.get("jusante_id", "")), str(ni.get("jusante_2_id", ""))
            for col in ("ativo", "tipo", "nome", "pai_id", "jusante_id", "jusante_2_id", "tipo_conexao", "dn_manual_mm", "ambiente", "cx", "cy", "z_inst", "rotacao_graus", "volume_l"):
                ni[col] = row[col]
            mhidro.normalizar_no_hidro(ni, idx=i + 1)
            if (ni["pai_id"], ni["jusante_id"], ni["jusante_2_id"]) != (ant_p, ant_j1, ant_j2):
                ni["ligacao_manual"] = True
                mhidro.sincronizar_edicao_links_elemento(
                    dados, ni["id"],
                    [(ni["sistema"], "origem", ant_p, ni["pai_id"]), (ni["sistema"], "destino", ant_j1, ni["jusante_id"]), (ni["sistema"], "destino", ant_j2, ni["jusante_2_id"])],
                )

    with sub_pts:
        with st.expander("➕ Inserir Novo Equipamento, Ramal de Descarga (Bacia / Pia-Tanque) ou Ralo", expanded=False):
            p1, p2, p3, p4 = st.columns([1.6, 1.0, 0.7, 0.7])
            pc_nova = p1.selectbox("Equipamento / Ramal de Descarga / Ralo:", chidro.OPCOES_PECAS_HIDRO, key="add_hid_peca")
            sp_n = chidro.CATALOGO_PECAS_HIDRO[pc_nova]
            amb_p_n = p2.selectbox("Ambiente:", nomes_ambs, key="add_hid_amb")
            b = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]
            cx_d, cy_d = 0.5 * (float(b[0]) + float(b[2])), 0.5 * (float(b[1]) + float(b[3]))
            if amb_p_n:
                ao = next((a for a in dados.get("ambientes", []) if a["nome"] == amb_p_n), None)
                if ao:
                    cx_d, cy_d = float(ao["cx"]), float(ao["cy"])
            x_n = p3.number_input("X (m)", value=float(round(cx_d, 2)), step=0.10, key="add_hid_x")
            y_n = p4.number_input("Y (m)", value=float(round(cy_d, 2)), step=0.10, key="add_hid_y")
            st.caption(
                f"Especificação ABNT: Vazão Mín. **{sp_n['vazao_min_ls']:.2f} L/s** | Peso AF: **{sp_n['peso_af']}** | "
                f"Pressão Mín.: **{sp_n['pressao_min_kpa']:.0f} kPa** | UHC: **{sp_n['uhc']}** | "
                f"DN Mín. AF/AQ/ESG: **{sp_n['dn_af_mm']}/{sp_n['dn_aq_mm']}/{sp_n['dn_esg_mm']} mm**"
            )
            if st.button("➕ Adicionar Ponto Hidrossanitário", type="primary", key="btn_add_ponto_hid"):
                prox_i = len(dados["hidro_pontos"]) + 1
                dados["hidro_pontos"].append(
                    mhidro.criar_ponto_hidro(
                        pc_nova, idx=prox_i, cx=x_n, cy=y_n, ambiente=amb_p_n,
                        usar_aq_override=None if ch.get("usar_aquecimento", True) else False,
                    )
                )
                st.session_state["versao_editor_hidro"] = st.session_state.get("versao_editor_hidro", 0) + 1
                if limpar_cache_fn:
                    limpar_cache_fn()
                st.rerun()

        with st.expander("🔄 Converter Ponto (HDP) em Conexão Tê / Curva / Caixa (HDN) — ou Converter Nó em Ponto", expanded=False):
            cv1, cv2 = st.columns(2)
            with cv1:
                st.markdown("**Ponto (`HDP`) ➔ Nó / Conexão / Tê / Caixa (`HDN`):**")
                if pts:
                    pt_conv_sel = st.selectbox("Ponto a converter:", [p["id"] for p in pts], format_func=lambda pid: f"{pid} — {next((x['peca'] for x in pts if x['id']==pid), '')}", key="hid_conv_pt_id")
                    tp_no_conv = st.selectbox("Novo Tipo de Nó:", chidro.OPCOES_TIPO_NO_HIDRO, index=chidro.OPCOES_TIPO_NO_HIDRO.index("CONEXAO_ESG") if "CONEXAO_ESG" in chidro.OPCOES_TIPO_NO_HIDRO else 0, key="hid_conv_no_tp")
                    con_conv = st.selectbox("Tipo de Conexão:", chidro.OPCOES_CONEXAO_HIDRO, index=chidro.OPCOES_CONEXAO_HIDRO.index("Tê 90° (Saída Lateral — 2 Jusantes)") if "Tê 90° (Saída Lateral — 2 Jusantes)" in chidro.OPCOES_CONEXAO_HIDRO else 0, key="hid_conv_no_con")
                    dn_conv = st.selectbox("DN Manual (mm) [0=Auto]:", chidro.OPCOES_DN_HIDRO_MM, key="hid_conv_no_dn")
                    if st.button("🔄 Converter Ponto em Nó / Conexão", type="primary", use_container_width=True, key="btn_conv_hdp_hdn"):
                        ok_c, msg_c, _ = mhidro.converter_ponto_para_no(dados, cfg, pt_conv_sel, novo_tipo_no=tp_no_conv, tipo_conexao=con_conv, dn_manual_mm=int(dn_conv))
                        st.session_state["versao_editor_hidro"] = st.session_state.get("versao_editor_hidro", 0) + 1
                        if limpar_cache_fn:
                            limpar_cache_fn()
                        st.toast(msg_c, icon="🔄" if ok_c else "⚠️")
                        st.rerun()
                else:
                    st.caption("Sem pontos cadastrados.")
            with cv2:
                st.markdown("**Nó (`HDN`) ➔ Peça / Ralo / Ramal (`HDP`):**")
                if nos:
                    no_conv_sel = st.selectbox("Nó a converter:", [n["id"] for n in nos], format_func=lambda nid: f"{nid} — {next((x['nome'] for x in nos if x['id']==nid), '')}", key="hid_conv_no_id")
                    pc_conv = st.selectbox("Nova Peça / Ralo / Ramal:", chidro.OPCOES_PECAS_HIDRO, key="hid_conv_pt_pc")
                    if st.button("🔄 Converter Nó em Ponto / Peça", use_container_width=True, key="btn_conv_hdn_hdp"):
                        ok_c2, msg_c2, _ = mhidro.converter_no_para_ponto(dados, cfg, no_conv_sel, nova_peca=pc_conv)
                        st.session_state["versao_editor_hidro"] = st.session_state.get("versao_editor_hidro", 0) + 1
                        if limpar_cache_fn:
                            limpar_cache_fn()
                        st.toast(msg_c2, icon="🔄" if ok_c2 else "⚠️")
                        st.rerun()

        if pts:
            todos_dest_opts = [""] + [n["id"] for n in nos] + [p["id"] for p in pts]
            cols_af_opts = todos_dest_opts
            cols_aq_opts = todos_dest_opts
            dest_esg_opts = todos_dest_opts
            dest_ap_opts = todos_dest_opts

            df_pts = pd.DataFrame(
                [
                    {
                        "ativo": bool(p["ativo"]),
                        "id": p["id"],
                        "ambiente": p.get("ambiente", ""),
                        "peca": p["peca"],
                        "q_min_ls": float(chidro.CATALOGO_PECAS_HIDRO[p["peca"]]["vazao_min_ls"]),
                        "p_min_kpa": float(chidro.CATALOGO_PECAS_HIDRO[p["peca"]]["pressao_min_kpa"]),
                        "usa_af": bool(p["usa_af"]),
                        "usa_aq": bool(p["usa_aq"]),
                        "usa_esg": bool(p["usa_esg"]),
                        "usa_ap": bool(p["usa_ap"]),
                        "coluna_af": p.get("coluna_af", ""),
                        "coluna_aq": p.get("coluna_aq", ""),
                        "destino_esg": p.get("destino_esg", ""),
                        "destino_ap": p.get("destino_ap", ""),
                        "tipo_conexao_af": p.get("tipo_conexao_af", "Joelho 90° c/ Bucha Latão"),
                        "dn_af_manual_mm": int(p.get("dn_af_manual_mm", 0)),
                        "tipo_conexao_esg": p.get("tipo_conexao_esg", "Joelho 45°"),
                        "dn_esg_manual_mm": int(p.get("dn_esg_manual_mm", 0)),
                        "cx": float(p["cx"]),
                        "cy": float(p["cy"]),
                        "altura_m": float(p["altura_m"]),
                        "rotacao_graus": float(p.get("rotacao_graus", 0.0)),
                    }
                    for p in pts
                ]
            )
            ed_pts = st.data_editor(
                df_pts,
                use_container_width=True,
                hide_index=True,
                key=f"ed_hidro_pts_v{st.session_state.get('versao_editor_hidro', 0)}",
                column_config={
                    "ativo": st.column_config.CheckboxColumn("Ativo"),
                    "id": st.column_config.TextColumn("ID", disabled=True),
                    "ambiente": st.column_config.TextColumn("Ambiente"),
                    "peca": st.column_config.SelectboxColumn("Equipamento / Ramal / Ralo", options=chidro.OPCOES_PECAS_HIDRO),
                    "q_min_ls": st.column_config.NumberColumn("Q_mín (L/s)", disabled=True, format="%.2f"),
                    "p_min_kpa": st.column_config.NumberColumn("P_mín (kPa)", disabled=True, format="%.0f"),
                    "usa_af": st.column_config.CheckboxColumn("AF"),
                    "usa_aq": st.column_config.CheckboxColumn("AQ"),
                    "usa_esg": st.column_config.CheckboxColumn("ESG"),
                    "usa_ap": st.column_config.CheckboxColumn("AP"),
                    "coluna_af": st.column_config.SelectboxColumn("Mont. AF", options=cols_af_opts),
                    "coluna_aq": st.column_config.SelectboxColumn("Mont. AQ", options=cols_aq_opts),
                    "destino_esg": st.column_config.SelectboxColumn("Jus. ESG", options=dest_esg_opts),
                    "destino_ap": st.column_config.SelectboxColumn("Jus. AP", options=dest_ap_opts),
                    "tipo_conexao_af": st.column_config.SelectboxColumn("Conexão AF/AQ", options=chidro.OPCOES_CONEXAO_HIDRO),
                    "dn_af_manual_mm": st.column_config.SelectboxColumn("DN AF(mm)", options=chidro.OPCOES_DN_HIDRO_MM),
                    "tipo_conexao_esg": st.column_config.SelectboxColumn("Conexão ESG", options=chidro.OPCOES_CONEXAO_HIDRO),
                    "dn_esg_manual_mm": st.column_config.SelectboxColumn("DN ESG(mm)", options=chidro.OPCOES_DN_HIDRO_MM),
                    "cx": st.column_config.NumberColumn("X (m)", step=0.05, format="%.3f"),
                    "cy": st.column_config.NumberColumn("Y (m)", step=0.05, format="%.3f"),
                    "altura_m": st.column_config.NumberColumn("H (m)", min_value=0.0, max_value=3.5, step=0.05, format="%.2f"),
                    "rotacao_graus": st.column_config.NumberColumn("Rot. Z (°)", min_value=0.0, max_value=360.0, step=15.0, format="%.0f"),
                },
            )
            for i, row in ed_pts.iterrows():
                pi = dados["hidro_pontos"][i]
                ant_lks = (str(pi.get("coluna_af", "")), str(pi.get("coluna_aq", "")), str(pi.get("destino_esg", "")), str(pi.get("destino_ap", "")))
                for col in (
                    "ativo", "ambiente", "peca", "usa_af", "usa_aq", "usa_esg", "usa_ap",
                    "coluna_af", "coluna_aq", "destino_esg", "destino_ap",
                    "tipo_conexao_af", "dn_af_manual_mm", "tipo_conexao_esg", "dn_esg_manual_mm",
                    "cx", "cy", "altura_m", "rotacao_graus",
                ):
                    pi[col] = row[col]
                mhidro.normalizar_ponto_hidro(pi, idx=i + 1)
                nov_lks = (pi["coluna_af"], pi["coluna_aq"], pi["destino_esg"], pi["destino_ap"])
                if nov_lks != ant_lks:
                    pi["ligacao_manual"] = True
                    mhidro.sincronizar_edicao_links_elemento(
                        dados, pi["id"],
                        [("AF", "origem", ant_lks[0], nov_lks[0]), ("AQ", "origem", ant_lks[1], nov_lks[1]), ("ESG", "destino", ant_lks[2], nov_lks[2]), ("AP", "destino", ant_lks[3], nov_lks[3])],
                    )
        else:
            st.info("Nenhum ponto hidrossanitário cadastrado ainda. Clique em **✨ Sugerir Kit Hidrossanitário Automático** na Sub-aba 1 ou adicione manualmente acima.")

    with sub_vis:
        t1, t2, t3, t4, t5 = st.columns(5)
        m_af = t1.toggle("🔵 Água Fria (AF)", value=True, key="tog_h2d_af")
        m_aq = t2.toggle("🔴 Água Quente (AQ)", value=bool(ch.get("usar_aquecimento", True)), key="tog_h2d_aq")
        m_esg = t3.toggle("🟤 Esgoto (ESG)", value=True, key="tog_h2d_esg")
        m_ap = t4.toggle("🟢 Pluvial (AP)", value=True, key="tog_h2d_ap")
        m_cl = t5.toggle("⚠️ Colisões MEP", value=True, key="tog_h2d_cl")

        analise_vis = mhidro.analisar_sistema_hidrossanitario(dados, cfg)
        st.plotly_chart(
            mhidro.criar_figura_planta_hidraulica_2d(
                dados, analise_vis, m_af, m_aq, m_esg, m_ap,
                colisoes=clash_res["colisoes"] if m_cl else None,
            ),
            use_container_width=True,
        )
        st.markdown("**Esquema Vertical Técnico (Reservatório → Barrilete → Colunas/Tês → Peças → Caixas):**")
        st.markdown(mhidro.gerar_svg_esquema_vertical_hidro(analise_vis, cfg), unsafe_allow_html=True)

    with sub_dim:
        analise_d = mhidro.analisar_sistema_hidrossanitario(dados, cfg)
        st.markdown(f"**📏 Tabela 0 — Perda de Carga Trecho a Trecho (`{analise_d['resumo']['metodo_vazao']}` | `{analise_d['resumo']['equacao_perda_carga']}`):**")
        if analise_d["tabela_trechos"]:
            st.dataframe(
                pd.DataFrame(analise_d["tabela_trechos"]),
                use_container_width=True,
                hide_index=True,
                column_config={
                    "trecho": "Trecho", "rede": "Rede", "ligacao": "Montante → Jusante",
                    "tipo_ramal": "Tipo / Conexão", "soma_pesos": "ΣP",
                    "q_empirico_ls": "Q Emp.(L/s)", "q_hunter_ls": "Q Hunt.(L/s)",
                    "q_projeto_ls": "Q Proj.(L/s)", "q_min_norma_ls": "Q Mín.(L/s)",
                    "dn_mm": "DN(mm)", "di_mm": "Di(mm)", "velocidade_ms": "V(m/s)",
                    "l_real_m": "L_real(m)", "l_eq_m": "L_eq(m)", "l_total_m": "L_tot(m)",
                    "j_mca_m": "J(mca/m)", "perda_dh_mca": "ΔH(mca)",
                    "p_estatica_mca": "P_est(mca)", "p_dinamica_kpa": "P_din(kPa)",
                    "p_min_kpa": "P_mín(kPa)", "status": "Status",
                },
            )
        else:
            st.caption("Sem trechos AF/AQ ativos para perda de carga.")

        st.divider()
        c_t1, c_t2 = st.columns(2)
        with c_t1:
            st.markdown("**🔵 Resumo por Coluna de Água Fria (AF — NBR 5626):**")
            if analise_d["tabela_af"]:
                st.dataframe(pd.DataFrame(analise_d["tabela_af"]), use_container_width=True, hide_index=True)
            else:
                st.caption("Sem pontos de Água Fria ativos.")
        with c_t2:
            st.markdown("**🔴 Resumo Água Quente (AQ — NBR 7198 / Misturadores):**")
            if analise_d["tabela_aq"]:
                st.dataframe(pd.DataFrame(analise_d["tabela_aq"]), use_container_width=True, hide_index=True)
            else:
                st.caption("Sistema de Água Quente desativado ou sem pontos AQ.")

        c_t3, c_t4 = st.columns(2)
        with c_t3:
            st.markdown("**🟤 Resumo Esgoto Sanitário (ESG — NBR 8160):**")
            if analise_d["tabela_esg"]:
                st.dataframe(pd.DataFrame(analise_d["tabela_esg"]), use_container_width=True, hide_index=True)
            else:
                st.caption("Sem ramais de Esgoto ativos.")
        with c_t4:
            st.markdown("**🟢 Resumo Águas Pluviais (AP — NBR 10844):**")
            if analise_d["tabela_ap"]:
                st.dataframe(pd.DataFrame(analise_d["tabela_ap"]), use_container_width=True, hide_index=True)
            else:
                st.caption("Sem condutores pluviais ativos.")

        st.divider()
        st.markdown("**🧾 Quantitativo ABNT Completo (Peças, Conexões, Metragem de Tubos por DN e Equipamentos):**")
        if analise_d["bom_detalhado"]:
            st.dataframe(
                pd.DataFrame(analise_d["bom_detalhado"]),
                use_container_width=True,
                hide_index=True,
                column_config={
                    "rede": "Rede", "categoria": "Categoria", "item": "Descrição da Peça / Tubulação",
                    "dn_emb": "DN / Emb.", "unidade": "Un.",
                    "qtd_calculada": st.column_config.NumberColumn("Calc.", format="%.2f"),
                    "qtd_comprar": st.column_config.NumberColumn("Comprar", format="%.2f"),
                    "preco_unit": st.column_config.NumberColumn("Preço Unit.", format="R$ %.2f"),
                    "subtotal": st.column_config.NumberColumn("Subtotal", format="R$ %.2f"),
                    "obs": "Observação",
                },
            )

    with sub_chk:
        analise_c = mhidro.analisar_sistema_hidrossanitario(dados, cfg)
        st.markdown("**🎯 Checklist de Verificação — Pressão Dinâmica, Vazão Mínima e Velocidade por Ponto (NBR 5626):**")
        if analise_c["checklist_pressao_velocidade"]:
            st.dataframe(
                pd.DataFrame(analise_c["checklist_pressao_velocidade"]),
                use_container_width=True,
                hide_index=True,
                column_config={
                    "ponto": "Ponto / Aparelho", "ambiente": "Ambiente", "rede": "Rede",
                    "dn_mm": "DN(mm)", "vazao_min_ls": "Q_mín(L/s)", "velocidade_ms": "V(m/s)",
                    "vel_ok": "Check Velocidade", "p_dinamica_kpa": "P_din(kPa)",
                    "p_min_kpa": "P_mín(kPa)", "pressao_ok": "Check Pressão",
                },
            )
        else:
            st.caption("Cadastre pontos AF/AQ para gerar o checklist ponto a ponto.")

        st.markdown("**✅ Auditoria Normativa Global (ABNT NBR 5626 / NBR 7198 / NBR 8160 / NBR 10844):**")
        st.dataframe(
            pd.DataFrame(analise_c["checagem_normas"]),
            use_container_width=True,
            hide_index=True,
            column_config={
                "verificacao": "Critério Verificado", "norma": "Referência Normativa",
                "status": "Situação", "detalhe": "Diagnóstico",
            },
        )

        st.divider()
        ce1, ce2, ce3 = st.columns(3)
        try:
            pdf_mem = mhidro.gerar_memorial_hidraulico_pdf_bytes(dados, cfg, analise_c)
            ce1.download_button(
                "📄 Baixar Memorial Hidrossanitário (PDF)",
                data=pdf_mem,
                file_name="MEMORIAL_HIDROSSANITARIO_ABNT.pdf",
                mime="application/pdf",
                type="primary",
                use_container_width=True,
                key="dl_hid_mem_pdf",
            )
            pdf_bom = mhidro.gerar_lista_materiais_hidro_pdf_bytes(analise_c)
            ce2.download_button(
                "🧾 Baixar Lista de Materiais & Peças (PDF)",
                data=pdf_bom,
                file_name="QUANTITATIVO_HIDROSSANITARIO_ABNT.pdf",
                mime="application/pdf",
                use_container_width=True,
                key="dl_hid_bom_pdf",
            )
        except Exception as exc_pdf:
            ce1.info(f"PDF indisponível neste ambiente ({exc_pdf}).")

        ce3.download_button(
            "📐 Baixar Planta Hidrossanitária 1:1 (.DXF)",
            data=mhidro.exportar_hidraulica_dxf(dados, analise_c),
            file_name="PROJETO_HIDROSSANITARIO_AF_AQ_ESG_AP.dxf",
            mime="application/dxf",
            use_container_width=True,
            key="dl_hid_dxf_11",
        )

    with sub_clash:
        st.markdown("#### ⚠️ Confrontação Espacial 3D — Elétrica × Hidráulica (Clash Detection & Avoidance)")
        st.caption(
            "Verifica automaticamente em 3D se eletrodutos alimentadores, circuitos ou caixas elétricas 4x2/4x4 "
            "cruzam ou violam a folga mínima de segurança em relação às tubulações AF, AQ, ESG e AP."
        )

        cc1, cc2, cc3 = st.columns([1.0, 1.0, 1.3])
        tol_h_cm = cc1.number_input("Tolerância Hard Clash (cm)", 3, 40, int(round(st.session_state.get("hid_clash_tol_hard", 0.12) * 100)), 1, key="num_cl_hard_cm")
        tol_s_cm = cc2.number_input("Tolerância Soft Clash (cm)", 5, 60, int(round(st.session_state.get("hid_clash_tol_soft", 0.25) * 100)), 5, key="num_cl_soft_cm")
        st.session_state["hid_clash_tol_hard"] = tol_h_cm / 100.0
        st.session_state["hid_clash_tol_soft"] = max(tol_h_cm, tol_s_cm) / 100.0

        clash_at = mclash.detectar_colisoes_eletrica_hidraulica(
            dados, cfg, analise_hid=analise,
            tolerancia_hard_m=st.session_state["hid_clash_tol_hard"],
            tolerancia_soft_m=st.session_state["hid_clash_tol_soft"],
        )

        if cc3.button("🛡️ Ajustar Cotas Z Automaticamente para Evitar Choques", type="primary", use_container_width=True, disabled=(clash_at["total"] == 0), key="btn_evitar_clash_mep"):
            _, msg_ev = mclash.aplicar_desvio_automatico_clash_mep(dados, cfg)
            st.session_state["versao_editor_hidro"] = st.session_state.get("versao_editor_hidro", 0) + 1
            if limpar_cache_fn:
                limpar_cache_fn()
            st.toast(msg_ev, icon="🛡️")
            st.rerun()

        if clash_at["total"] == 0:
            st.success(clash_at["status_geral"])
        else:
            (st.error if clash_at["qtd_hard"] > 0 else st.warning)(clash_at["status_geral"])
            st.dataframe(
                pd.DataFrame(clash_at["colisoes"])[["id", "severidade", "tipo_choque", "elemento_eletrico", "elemento_hidraulico", "distancia_cm", "x", "y", "z", "sugestao"]],
                use_container_width=True,
                hide_index=True,
                column_config={
                    "id": "ID", "severidade": "Severidade", "tipo_choque": "Tipo",
                    "elemento_eletrico": "Elemento Elétrico", "elemento_hidraulico": "Elemento Hidráulico",
                    "distancia_cm": st.column_config.NumberColumn("Dist. (cm)", format="%.1f"),
                    "x": st.column_config.NumberColumn("X (m)", format="%.2f"),
                    "y": st.column_config.NumberColumn("Y (m)", format="%.2f"),
                    "z": st.column_config.NumberColumn("Z (m)", format="%.2f"),
                    "sugestao": "Ação Recomendada",
                },
            )
