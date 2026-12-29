import re
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from catalogos import catalogo_eletrica as cele
from motores import motor_eletrica_nbr5410 as mel
from motores import motor_eletrica_cargas_circuitos as mcirc

try:
    from motores import motor_planta_refletida_teto as mrcp
except Exception:
    mrcp = None


def _prox_num_qds(quadros: list[dict]) -> int:
    nums = []
    for q in quadros or []:
        m = re.match(r"^QDS[_-]?(\d+)$", str(q.get("id", "")), flags=re.I)
        if m:
            nums.append(int(m.group(1)))
    return max(nums + [0]) + 1


def renderizar_aba_eletrica_nbr5410(
    dados: dict,
    cfg: dict,
    limpar_cache_fn=None,
) -> None:
    """Aba completa de Circuitos, Dimensionamento Elétrico, Quadros de Luz e Checagem ABNT NBR 5410."""
    ce = mel._obter_cfg_eletrica(cfg)
    if mrcp is not None:
        mrcp.normalizar_campos_rcp_iluminacao(dados)
    mcirc.normalizar_pontos_eletricos_seguro(dados, cfg, mel, cele_mod=cele)

    st.subheader("⚡ Análise, Circuitos e Dimensionamento Elétrico (ABNT NBR 5410)")
    st.caption(
        "Gerencie a **Entrada da Concessionária**, o **Quadro Geral (QDG)** e os **Quadros Secundários (QDS 01, QDS 02...)**, "
        "conecte tomadas, interruptores, iluminação e ar-condicionado aos circuitos, estime distâncias seguras, "
        "visualize os **esquemas dos quadros (com DPS, IDR, Neutro/Terra separados e 25% de reserva)** e valide todas as normas."
    )

    dados_ele_prev = mcirc.filtrar_dados_eletricos_com_quadro(dados)
    analise_prev = mcirc.enriquecer_analise_eletrica_circuitos(
        dados_ele_prev, cfg, mel.analisar_sistema_eletrico_nbr5410(dados_ele_prev, cfg), cele_mod=cele
    )
    chks = analise_prev["checagem_normas"]
    n_ok = sum(1 for c in chks if "APROVADO" in c["status"])
    n_al = sum(1 for c in chks if "ALERTA" in c["status"])
    n_rep = sum(1 for c in chks if "REPROVADO" in c["status"])

    km1, km2, km3, km4, km5 = st.columns(5)
    km1.metric("Potência Instalada", f"{analise_prev['potencia_instalada_w'] / 1000.0:.2f} kW")
    km2.metric("Demanda Estimada", f"{analise_prev['potencia_demandada_w'] / 1000.0:.2f} kW")
    km3.metric("Corrente Dem. / Entrada", f"{analise_prev['corrente_demandada_a']:.1f} A / {analise_prev['disjuntor_entrada_a']} A")
    km4.metric("Quadros / Circuitos", f"{len(analise_prev['quadros_detalhados'])} / {len(analise_prev['tabela_circuitos'])}")
    km5.metric("Checagem NBR 5410", f"{n_ok}/{len(chks)} OK", delta=f"-{n_rep} repr. / {n_al} al." if (n_rep or n_al) else "100% Conforme", delta_color="inverse" if n_rep else "normal")

    sub_quadros, sub_pontos, sub_tabelas, sub_esq_norm = st.tabs(
        [
            "🏗️ 1. Entrada, Quadros de Luz & Parâmetros",
            "🔌 2. Pontos, Equipamentos & Circuitos",
            "📋 3. Tabelas (Circuitos + Quadros & 25% Reserva)",
            "📐 4. Esquemáticos dos Quadros & Checagem NBR 5410",
        ]
    )

    # ==========================================================================
    # SUB-ABA 1: PADRÃO DE ENTRADA, QUADROS DE LUZ E TOPOLOGIA
    # ==========================================================================
    with sub_quadros:
        st.markdown("#### ⚙️ Configuração da Concessionária e Critérios de Cálculo")
        cs1, cs2, cs3, cs4 = st.columns([1.6, 0.9, 0.9, 0.9])
        idx_sys = cele.OPCOES_SISTEMA_FORNECIMENTO.index(ce["sistema_fornecimento"]) if ce["sistema_fornecimento"] in cele.OPCOES_SISTEMA_FORNECIMENTO else 2
        ce["sistema_fornecimento"] = cs1.selectbox(
            "Sistema de Fornecimento",
            cele.OPCOES_SISTEMA_FORNECIMENTO,
            index=idx_sys,
            key="sel_sys_forn_nbr5410",
        )
        idx_de = cele.DISJUNTORES_ENTRADA_A.index(int(ce["disjuntor_entrada_a"])) if int(ce["disjuntor_entrada_a"]) in cele.DISJUNTORES_ENTRADA_A else 3
        ce["disjuntor_entrada_a"] = cs2.selectbox(
            "Disjuntor Entrada (A)",
            cele.DISJUNTORES_ENTRADA_A,
            index=idx_de,
            key="sel_disj_ent_nbr5410",
        )
        ce["fator_seguranca_dist"] = cs3.number_input(
            "Fator Distância Seg.",
            1.00, 2.00, float(ce["fator_seguranca_dist"]), 0.05,
            help="Ex.: 1.20 adiciona 20% de folga sobre o trajeto ortogonal + subidas/descidas.",
            key="num_fseg_dist_nbr",
        )
        ce["fator_demanda_geral"] = cs4.number_input(
            "Fator de Demanda",
            0.35, 1.00, float(ce["fator_demanda_geral"]), 0.05,
            key="num_fdem_nbr",
        )

        cp1, cp2, cp3, cp4, cp5 = st.columns(5)
        ce["fator_agrupamento"] = cp1.number_input("Fator Agrup. (Fc)", 0.45, 1.00, float(ce["fator_agrupamento"]), 0.05, key="num_fc_nbr")
        ce["altura_eletroduto_teto_m"] = cp2.number_input("Alt. Eletroduto Teto (m)", 2.10, 5.00, float(ce["altura_eletroduto_teto_m"]), 0.05, key="num_hteto_ele_nbr")
        ce["profundidade_eletroduto_chao_m"] = cp3.number_input(
            "Profund. Chão / Piso (m)", 0.05, 1.50, float(ce.get("profundidade_eletroduto_chao_m", 0.40)), 0.05,
            help="Profundidade abaixo do piso base usada nas etapas configuradas como 'Embaixo do Chão (Piso / Subterrâneo)'.",
            key="num_hchao_ele_nbr",
        )
        ce["reserva_pct"] = cp4.number_input("Espaço Livre Mín. (%)", 10.0, 60.0, float(ce["reserva_pct"]), 5.0, key="num_res_pct_nbr")
        ce["incluir_dps"] = cp5.checkbox("Exigir DPS nos Quadros", value=bool(ce["incluir_dps"]), key="chk_dps_glob_nbr")
        ce["incluir_idr"] = cp5.checkbox("Exigir IDR 30mA nos Quadros", value=bool(ce["incluir_idr"]), key="chk_idr_glob_nbr")

        cc1, cc2 = st.columns([2.2, 1.0])
        crit_atual = mcirc.obter_criterio_carga_tomada(cfg)
        lbl_atual = mcirc.CRITERIOS_CARGA_TOMADA[crit_atual]
        lbl_sel = cc1.selectbox(
            "🔌 Critério de Carga Máxima das Tomadas TUG (NBR 14136 × Tensão/Corrente):",
            mcirc.OPCOES_CRITERIO_CARGA_LABELS,
            index=mcirc.OPCOES_CRITERIO_CARGA_LABELS.index(lbl_atual),
            help="Define qual potência (W) é preenchida automaticamente nas tomadas TUG ao trocar Tensão (110V/127V/220V) ou Corrente (10A/20A).",
            key="sel_crit_carga_tug_nbr",
        )
        ce["criterio_carga_tomada"] = mcirc.LABEL_PARA_CRITERIO[lbl_sel]
        if cc2.button("⚡ Aplicar Critério às TUGs", use_container_width=True, key="btn_aplicar_crit_tugs"):
            n_upd = mcirc.aplicar_criterio_em_todas_tugs(dados, cfg, cele_mod=cele)
            st.session_state["versao_editor_ele"] = st.session_state.get("versao_editor_ele", 0) + 1
            if callable(limpar_cache_fn):
                limpar_cache_fn()
            st.toast(f"{n_upd} tomada(s) TUG atualizadas pela capacidade da tomada ({ce['criterio_carga_tomada']})!", icon="⚡")
            st.rerun()

        st.divider()
        st.markdown("#### 🔌 Quadros de Luz (Entrada Concessionária → QDG → QDS 01, QDS 02, QDS 03...)")

        ba1, ba2, ba3 = st.columns([1.2, 1.3, 1.3])
        if ba1.button("➕ Adicionar Quadro Secundário (QDS)", type="primary", use_container_width=True, key="btn_add_qds_novo"):
            n_qds = _prox_num_qds(dados["quadros_eletricos"])
            b = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]
            novo_q = mel.criar_quadro_padrao(
                "QDS",
                idx=n_qds,
                cx=round(float(b[2]) - 1.0, 3),
                cy=round(0.5 * (float(b[1]) + float(b[3])), 3),
                z_inst=1.50,
                pai_id="QDG",
            )
            dados["quadros_eletricos"].append(novo_q)
            st.session_state["versao_editor_quadros"] = st.session_state.get("versao_editor_quadros", 0) + 1
            if callable(limpar_cache_fn):
                limpar_cache_fn()
            st.toast(f"{novo_q['id']} ({novo_q['nome']}) criado e ligado ao QDG!", icon="⚡")
            st.rerun()

        if ba2.button("⚡ Sugerir Circuitos Automaticamente (NBR 5410)", use_container_width=True, key="btn_auto_circ_nbr"):
            _passivos_snap = {el["id"]: dict(el) for el in dados.get("eletrica", []) if mcirc.eh_ponto_sem_carga(el)}
            msg_s = mel.sugerir_circuitos_automaticos_nbr5410(dados, cfg)
            for _el_p in dados.get("eletrica", []):
                if _el_p["id"] in _passivos_snap:
                    _el_p["sem_quadro_luz"] = _passivos_snap[_el_p["id"]].get("sem_quadro_luz", True)
                    _el_p["quadro_id"] = _passivos_snap[_el_p["id"]].get("quadro_id", mcirc.QUADRO_SEM_LIGACAO)
                    _el_p["circuito"] = _passivos_snap[_el_p["id"]].get("circuito", "")
            mcirc.normalizar_pontos_eletricos_seguro(dados, cfg, mel, cele_mod=cele)
            st.session_state["versao_editor_ele"] = st.session_state.get("versao_editor_ele", 0) + 1
            st.session_state["versao_editor_ilum"] = st.session_state.get("versao_editor_ilum", 0) + 1
            st.session_state["versao_editor_hvac"] = st.session_state.get("versao_editor_hvac", 0) + 1
            if callable(limpar_cache_fn):
                limpar_cache_fn()
            st.toast(msg_s, icon="⚡")
            st.rerun()

        mapa_ly_q = (cfg.get("entrada_dxf") or {}).get("mapa_layers") or {}
        layers_q_sel = list(mapa_ly_q.get("quadros_eletricos") or [])
        if st.session_state.get("dxf_bytes") and layers_q_sel:
            if ba3.button("🔄 Re-extrair Quadros da Layer DXF", use_container_width=True, key="btn_reext_quadros_dxf"):
                unid_s = str((cfg.get("entrada_dxf") or {}).get("unidade", "Metros (1.0)"))
                esc_s = 1.0 if "Metros" in unid_s else (0.01 if "Centímetros" in unid_s else 0.001)
                extraidos = mel.extrair_quadros_dxf(st.session_state.dxf_bytes, layers_q_sel, escala=esc_s, ambientes=dados.get("ambientes", []))
                if extraidos:
                    dados["quadros_eletricos"] = extraidos
                    mel.garantir_quadros_padrao(dados)
                    st.session_state["versao_editor_quadros"] = st.session_state.get("versao_editor_quadros", 0) + 1
                    st.toast(f"{len(extraidos)} quadro(s) detectado(s) na layer DXF!", icon="✅")
                    st.rerun()
                else:
                    st.warning("Nenhum símbolo/texto de quadro encontrado nas layers selecionadas.")
        else:
            ba3.caption("Dica: mapeie a layer **Quadros Elétricos (QDG/QDS/Entrada)** na barra lateral para detectar posições automaticamente no DXF.")

        qs_atual = dados["quadros_eletricos"]
        ver_q = int(st.session_state.get("versao_editor_quadros", 0))

        # Painel rápido de escolha de passagem por etapa usando callback on_change
        # (garante sincronia bidirecional com a tabela sem nunca sobrescrever edições com estado antigo)
        etapas_q = [q for q in qs_atual if q.get("ativo", True) and q.get("tipo") != "ENTRADA"]
        if etapas_q:
            st.markdown("**🔀 Encaminhamento dos Eletrodutos Alimentadores por Etapa (Teto / Acima do Gesso × Embaixo do Chão):**")
            n_cols_et = min(3, len(etapas_q))
            cols_et = st.columns(n_cols_et)

            def _ao_alterar_rota_etapa(qid_alvo: str, chave_widget: str):
                novo_val = st.session_state.get(chave_widget)
                for q_item in dados["quadros_eletricos"]:
                    if q_item["id"] == qid_alvo:
                        q_item["rota_alimentacao"] = mel._normalizar_rota_alimentador(novo_val)
                        break
                st.session_state["versao_editor_quadros"] = int(st.session_state.get("versao_editor_quadros", 0)) + 1
                if callable(limpar_cache_fn):
                    limpar_cache_fn()

            for idx_et, q_et in enumerate(etapas_q):
                pai_lbl = q_et.get("pai_id") or ("ENTRADA" if q_et["tipo"] == "QDG" else "QDG")
                rota_cur = mel._normalizar_rota_alimentador(q_et.get("rota_alimentacao"))
                idx_r = mel.OPCOES_ROTA_ALIMENTADOR.index(rota_cur)
                ch_w = f"sel_rota_etapa_{q_et['id']}_v{ver_q}"
                cols_et[idx_et % n_cols_et].selectbox(
                    f"Etapa {pai_lbl} → {q_et['id']}",
                    mel.OPCOES_ROTA_ALIMENTADOR,
                    index=idx_r,
                    key=ch_w,
                    on_change=_ao_alterar_rota_etapa,
                    args=(q_et["id"], ch_w),
                )

        ids_pais = ["—"] + [q["id"] for q in qs_atual]
        op_rotas_tab = ["—"] + list(mel.OPCOES_ROTA_ALIMENTADOR)
        df_q = pd.DataFrame(
            [
                {
                    "ativo": bool(q["ativo"]),
                    "id": q["id"],
                    "tipo": q["tipo"],
                    "nome": q["nome"],
                    "pai_id": "—" if q["tipo"] == "ENTRADA" else (q.get("pai_id") or "ENTRADA"),
                    "rota_alimentacao": "—" if q["tipo"] == "ENTRADA" else mel._normalizar_rota_alimentador(q.get("rota_alimentacao")),
                    "ambiente": q.get("ambiente", ""),
                    "cx": float(q["cx"]),
                    "cy": float(q["cy"]),
                    "z_inst": float(q["z_inst"]),
                    "rotacao_graus": float(q.get("rotacao_graus", 0.0)),
                    "distancia_pai_manual_m": float(q.get("distancia_pai_manual_m", 0.0)),
                    "tem_dps": bool(q.get("tem_dps", True)),
                    "tem_idr": bool(q.get("tem_idr", True)),
                    "reserva_pct": float(q.get("reserva_pct", 25.0)),
                }
                for q in qs_atual
            ]
        )
        ed_q = st.data_editor(
            df_q,
            use_container_width=True,
            hide_index=True,
            key=f"ed_quadros_ele_v{ver_q}",
            column_config={
                "ativo": st.column_config.CheckboxColumn("Ativo"),
                "id": st.column_config.TextColumn("ID", disabled=True),
                "tipo": st.column_config.SelectboxColumn("Tipo", options=["ENTRADA", "QDG", "QDS"]),
                "nome": st.column_config.TextColumn("Nome do Quadro"),
                "pai_id": st.column_config.SelectboxColumn("Alimentado por", options=ids_pais),
                "rota_alimentacao": st.column_config.SelectboxColumn("Passagem Alimentador", options=op_rotas_tab),
                "ambiente": st.column_config.TextColumn("Ambiente"),
                "cx": st.column_config.NumberColumn("X (m)", step=0.05, format="%.3f"),
                "cy": st.column_config.NumberColumn("Y (m)", step=0.05, format="%.3f"),
                "z_inst": st.column_config.NumberColumn("Alt. Z (m)", min_value=0.2, max_value=3.5, step=0.05, format="%.2f"),
                "rotacao_graus": st.column_config.NumberColumn("Rot. Z (°)", min_value=0.0, max_value=360.0, step=15.0, format="%.0f"),
                "distancia_pai_manual_m": st.column_config.NumberColumn("Dist. Manual Pai (m) [0=Auto]", min_value=0.0, max_value=300.0, step=0.5, format="%.1f"),
                "tem_dps": st.column_config.CheckboxColumn("DPS"),
                "tem_idr": st.column_config.CheckboxColumn("IDR 30mA"),
                "reserva_pct": st.column_config.NumberColumn("Reserva (%)", min_value=0.0, max_value=100.0, step=5.0, format="%.0f"),
            },
        )
        mudou_estrutura_q = False
        for i, row in ed_q.iterrows():
            qi = dados["quadros_eletricos"][i]
            rota_ant = "" if qi["tipo"] == "ENTRADA" else mel._normalizar_rota_alimentador(qi.get("rota_alimentacao"))
            pai_ant = qi.get("pai_id", "")
            tipo_ant = qi.get("tipo", "")
            ativo_ant = bool(qi.get("ativo", True))

            for col in ("ativo", "tipo", "nome", "ambiente", "cx", "cy", "z_inst", "rotacao_graus", "distancia_pai_manual_m", "tem_dps", "tem_idr", "reserva_pct"):
                qi[col] = row[col]
            pai_raw = "" if (pd.isna(row["pai_id"]) or str(row["pai_id"]) in ("—", "None")) else str(row["pai_id"])
            rota_raw = "" if (pd.isna(row["rota_alimentacao"]) or str(row["rota_alimentacao"]) in ("—", "None")) else str(row["rota_alimentacao"])
            qi["pai_id"] = pai_raw
            qi["rota_alimentacao"] = rota_raw
            mel.normalizar_quadro_dict(qi, idx=i + 1)

            if (
                qi.get("rota_alimentacao", "") != rota_ant
                or qi.get("pai_id", "") != pai_ant
                or qi.get("tipo", "") != tipo_ant
                or bool(qi.get("ativo", True)) != ativo_ant
            ):
                mudou_estrutura_q = True

        if mudou_estrutura_q:
            st.session_state["versao_editor_quadros"] = ver_q + 1
            if callable(limpar_cache_fn):
                limpar_cache_fn()
            st.rerun()

        qds_removiveis = [q for q in dados["quadros_eletricos"] if q["tipo"] == "QDS"]
        if qds_removiveis:
            cr1, cr2 = st.columns([1.6, 0.8])
            qds_del_id = cr1.selectbox("Remover Quadro Secundário:", [q["id"] for q in qds_removiveis], key="sel_rem_qds_ele")
            if cr2.button("🗑️ Remover QDS", use_container_width=True, key="btn_rem_qds_ele"):
                dados["quadros_eletricos"] = [q for q in dados["quadros_eletricos"] if q["id"] != qds_del_id]
                mcirc.normalizar_pontos_eletricos_seguro(dados, cfg, mel, cele_mod=cele)
                st.session_state["versao_editor_quadros"] = st.session_state.get("versao_editor_quadros", 0) + 1
                st.rerun()

    # ==========================================================================
    # SUB-ABA 2: LIGAÇÃO DE PONTOS, EQUIPAMENTOS E CIRCUITOS
    # ==========================================================================
    with sub_pontos:
        st.caption(
            "Vincule cada tomada, interruptor, luminária e ar-condicionado a um **Quadro de Luz** e a um **Circuito**. "
            "Você também pode fazer isso diretamente clicando na caixa elétrica no **gráfico 3D**! "
            "Ao trocar o **Equipamento**, a potência (W) e a tensão padrão são sugeridas automaticamente."
        )

        ids_q_disp = [q["id"] for q in dados["quadros_eletricos"] if q.get("ativo", True) and q["tipo"] != "ENTRADA"]
        sys_info = cele.INFO_SISTEMA_FORNECIMENTO[ce["sistema_fornecimento"]]
        tensoes_disp = sorted(set(list(sys_info["tensoes_disp"]) + [110]))

        caixas_int_disp = mrcp.obter_interruptores_planta(dados) if mrcp is not None else []
        n_teclas_tot_el = sum(len(x.get("teclas_config") or []) for x in caixas_int_disp)
        tp_tom, tp_int, tp_luz, tp_ac, tp_cat = st.tabs(
            [
                f"🔌 Tomadas & Caixas 4x2/4x4 ({len(dados.get('eletrica', []))})",
                f"🔘 Interruptores por Tecla ({len(caixas_int_disp)} cx • {n_teclas_tot_el} teclas)",
                f"💡 Pontos de Iluminação ({len(dados.get('iluminacao', []))})",
                f"❄️ Ares-Condicionados ({sum(1 for x in dados.get('hvac', []) if x.get('tipo') != 'condensadora')})",
                f"📚 Catálogo de Equipamentos ({len(cele.OPCOES_EQUIPAMENTOS_ELETRICOS)} itens)",
            ]
        )

        with tp_tom:
            if dados.get("eletrica"):
                op_ilum_proj = ["", "Iluminação Geral do Ambiente"]
                for il_p in dados.get("iluminacao", []):
                    if il_p.get("ativo", True):
                        op_ilum_proj.append(f"{il_p['id']} ({il_p.get('circuito') or 'IL'}) — {il_p.get('ambiente') or 'Geral'}: {il_p.get('modelo', '')[:26]}")
                for gs_p in dados.get("gesso_complexo", []):
                    if gs_p.get("ativo", True) and gs_p.get("tem_led_indireto", False):
                        op_ilum_proj.append(f"LED {gs_p['id']} — {gs_p.get('ambiente') or 'Geral'}: {gs_p.get('tipo_gesso', '')[:26]}")
                op_ilum_proj = list(dict.fromkeys(op_ilum_proj + [str(el.get("comando_iluminacao") or "") for el in dados["eletrica"]]))

                op_func_ele = mcirc.expandir_opcoes_funcao_ele(list(cele.OPCOES_FUNCAO_ELE_4X4))
                ids_q_com_sem = [mcirc.QUADRO_SEM_LIGACAO] + [q for q in ids_q_disp if q != mcirc.QUADRO_SEM_LIGACAO]
                op_equip_ele = [mcirc.EQUIP_SEM_CARGA] + [x for x in cele.OPCOES_EQUIPAMENTOS_ELETRICOS if x != mcirc.EQUIP_SEM_CARGA]
                op_tens_str = [mcirc.TENSAO_SEM_LABEL] + [f"{v} V" for v in tensoes_disp]

                def _fmt_tensao_tab(el_obj: dict) -> str:
                    if mcirc.eh_ponto_sem_carga(el_obj) or int(el_obj.get("tensao_v") or 0) <= 0:
                        return mcirc.TENSAO_SEM_LABEL
                    lbl_t = f"{int(el_obj.get('tensao_v') or 127)} V"
                    return lbl_t if lbl_t in op_tens_str else f"{tensoes_disp[0]} V"

                df_pe = pd.DataFrame(
                    [
                        {
                            "ativa": bool(el.get("ativa", True)),
                            "id": el["id"],
                            "ambiente": el.get("ambiente", ""),
                            "caixa": el.get("caixa", "4x2"),
                            "funcao": el.get("funcao", "Tomada Simples"),
                            "qtd_tomadas_20a": 0 if mcirc.eh_ponto_sem_carga(el) else int(el.get("qtd_tomadas_20a", 0) or 0),
                            "qtd_tomadas_220v": 0 if mcirc.eh_ponto_sem_carga(el) else int(el.get("qtd_tomadas_220v", 0) or 0),
                            "resumo_tomadas": "Sem carga / Passagem" if mcirc.eh_ponto_sem_carga(el) else cele.resumir_tomadas_caixa(el.get("funcao", ""), el.get("qtd_tomadas_20a", 0), el.get("qtd_tomadas_220v", 0)),
                            "quadro_id": mcirc.QUADRO_SEM_LIGACAO if mcirc.eh_ponto_sem_quadro(el) else el.get("quadro_id", ids_q_disp[0]),
                            "circuito": "" if mcirc.eh_ponto_sem_quadro(el) else el.get("circuito", "C01"),
                            "equipamento": mcirc.EQUIP_SEM_CARGA if mcirc.eh_ponto_sem_carga(el) else el.get("equipamento", cele.OPCOES_EQUIPAMENTOS_ELETRICOS[0]),
                            "potencia_w": None if mcirc.eh_ponto_sem_carga(el) else float(el.get("potencia_w", 100.0)),
                            "tensao_str": _fmt_tensao_tab(el),
                            "teclas_quadros": "—" if mcirc.eh_ponto_sem_carga(el) else mcirc.resumir_teclas_caixa_texto(dados, el, ids_q_ativos=ids_q_disp),
                            "comando_iluminacao": "" if mcirc.eh_ponto_sem_carga(el) else str(el.get("comando_iluminacao") or ""),
                            "comanda_exaustor": False if mcirc.eh_ponto_sem_carga(el) else bool(el.get("comanda_exaustor", False)),
                            "obs": str(el.get("obs") or ""),
                        }
                        for el in dados["eletrica"]
                    ]
                )
                ed_pe = st.data_editor(
                    df_pe,
                    use_container_width=True,
                    hide_index=True,
                    key=f"ed_ele_cargas_v{st.session_state.get('versao_editor_ele', 0)}_{st.session_state.get('versao_editor_quadros', 0)}",
                    column_config={
                        "ativa": st.column_config.CheckboxColumn("Ativa"),
                        "id": st.column_config.TextColumn("ID", disabled=True),
                        "ambiente": st.column_config.TextColumn("Ambiente", disabled=True),
                        "caixa": st.column_config.SelectboxColumn("Caixa", options=["4x2", "4x4"]),
                        "funcao": st.column_config.SelectboxColumn("Função / Módulos", options=op_func_ele),
                        "qtd_tomadas_20a": st.column_config.NumberColumn("Tom. 20A", min_value=0, max_value=3, step=1, help="Sobrepostas às tomadas existentes (restante = 10A)"),
                        "qtd_tomadas_220v": st.column_config.NumberColumn("Tom. 220V", min_value=0, max_value=3, step=1, help="Sobrepostas às tomadas existentes (restante = 127V)"),
                        "resumo_tomadas": st.column_config.TextColumn("Resumo Tomadas", disabled=True),
                        "quadro_id": st.column_config.SelectboxColumn("Quadro", options=ids_q_com_sem),
                        "circuito": st.column_config.TextColumn("Circuito"),
                        "equipamento": st.column_config.SelectboxColumn("Equipamento Conectado", options=op_equip_ele),
                        "potencia_w": st.column_config.NumberColumn("Carga Máx. (W)", min_value=0.0, max_value=20000.0, step=10.0, format="%.0f"),
                        "tensao_str": st.column_config.SelectboxColumn("Tensão (V)", options=op_tens_str),
                        "teclas_quadros": st.column_config.TextColumn("Teclas Indiv. (Quadros/Circs.)", disabled=True, help="Configure quadro e tipo individual de cada tecla na aba '🔘 Interruptores por Tecla' ou na RCP."),
                        "comando_iluminacao": st.column_config.SelectboxColumn("Comanda Iluminação", options=op_ilum_proj),
                        "comanda_exaustor": st.column_config.CheckboxColumn("Exaustor?"),
                        "obs": st.column_config.TextColumn("Observação / Ponto de Apoio", help="Ex.: apoio bancada de estudos, TV sala, cabeceira..."),
                    },
                )
                houve_troca_eq = False
                for i, row in ed_pe.iterrows():
                    el_i = dados["eletrica"][i]
                    eq_ant = el_i.get("equipamento", "")
                    pw_ant = float(el_i.get("potencia_w", 0.0) or 0.0)
                    fn_ant = str(el_i.get("funcao", ""))
                    qdr_ant = str(el_i.get("quadro_id", ""))
                    q20_ant = int(el_i.get("qtd_tomadas_20a", 0) or 0)
                    q220_ant = int(el_i.get("qtd_tomadas_220v", 0) or 0)
                    v_ant = int(el_i.get("tensao_v", 0) or 0)

                    fn_nv = str(row["funcao"])
                    qdr_nv = str(row["quadro_id"] or mcirc.QUADRO_SEM_LIGACAO)
                    eh_pass_ant = mcirc.eh_funcao_sem_carga_eletrica(fn_ant)
                    eh_pass_nv = mcirc.eh_funcao_sem_carga_eletrica(fn_nv)

                    el_i["ativa"] = bool(row["ativa"])
                    el_i["caixa"] = "4x4" if row["caixa"] == "4x4" else "4x2"
                    el_i["funcao"] = fn_nv
                    el_i["obs"] = str(row.get("obs") or "").strip()

                    # Transição para função passiva (Rede, Telefone, Antena TV, Caixa de Passagem, etc.)
                    if eh_pass_nv and not eh_pass_ant:
                        qdr_nv = mcirc.QUADRO_SEM_LIGACAO
                        houve_troca_eq = True

                    sem_q_nv = (qdr_nv == mcirc.QUADRO_SEM_LIGACAO)
                    if eh_pass_nv or sem_q_nv:
                        if (qdr_nv != qdr_ant) or (fn_nv != fn_ant) or (pw_ant > 0) or (v_ant > 0):
                            houve_troca_eq = True
                        el_i["sem_quadro_luz"] = sem_q_nv
                        el_i["quadro_id"] = mcirc.QUADRO_SEM_LIGACAO if sem_q_nv else qdr_nv
                        el_i["circuito"] = "" if sem_q_nv else str(row["circuito"] or "").strip().upper()
                        el_i["equipamento"] = mcirc.EQUIP_SEM_CARGA
                        el_i["potencia_w"] = 0.0
                        el_i["tensao_v"] = 0
                        el_i["qtd_tomadas_20a"] = 0
                        el_i["qtd_tomadas_220v"] = 0
                        el_i["comando_iluminacao"] = ""
                        el_i["comanda_exaustor"] = False
                        continue

                    # Ponto energizado (ou voltou de passivo para energizado!)
                    el_i["sem_quadro_luz"] = False
                    el_i["quadro_id"] = qdr_nv if qdr_nv in ids_q_disp else ids_q_disp[0]
                    el_i["circuito"] = str(row["circuito"] or "C01").strip().upper() or "C01"

                    m_v = re.search(r"(\d+)", str(row["tensao_str"] or ""))
                    v_nv_row = int(m_v.group(1)) if m_v else 127
                    eq_nv = str(row["equipamento"] or cele.OPCOES_EQUIPAMENTOS_ELETRICOS[0])
                    if eq_nv == mcirc.EQUIP_SEM_CARGA:
                        eq_nv = cele.OPCOES_EQUIPAMENTOS_ELETRICOS[0]
                    pw_nv = 0.0 if pd.isna(row["potencia_w"]) else float(row["potencia_w"])
                    n_tom_nv, _ = mcirc.contar_tomadas_funcao(fn_nv, cele_mod=cele)
                    q20_nv = max(0, min(n_tom_nv, int(0 if pd.isna(row["qtd_tomadas_20a"]) else row["qtd_tomadas_20a"])))
                    q220_nv = max(0, min(n_tom_nv, int(0 if pd.isna(row["qtd_tomadas_220v"]) else row["qtd_tomadas_220v"])))

                    el_i["qtd_tomadas_20a"] = q20_nv
                    el_i["qtd_tomadas_220v"] = q220_nv
                    el_i["equipamento"] = eq_nv
                    el_i["comando_iluminacao"] = str(row["comando_iluminacao"] or "").strip()
                    el_i["comanda_exaustor"] = bool(row["comanda_exaustor"])

                    crit_at = mcirc.obter_criterio_carga_tomada(cfg)
                    if (fn_nv != fn_ant) or (q20_nv != q20_ant) or (q220_nv != q220_ant) or (v_nv_row != v_ant) or (qdr_nv != qdr_ant):
                        houve_troca_eq = True

                    if eh_pass_ant and not eh_pass_nv:
                        el_i["tensao_v"] = v_nv_row or 127
                        el_i["potencia_w"] = mcirc.potencia_padrao_ponto_por_tomada(el_i, criterio=crit_at, cele_mod=cele) if n_tom_nv > 0 else 100.0
                        houve_troca_eq = True
                    elif eq_nv != eq_ant and abs(pw_nv - pw_ant) < 0.5 and eq_nv in cele.CATALOGO_EQUIPAMENTOS_ELETRICOS:
                        spec_nv = cele.CATALOGO_EQUIPAMENTOS_ELETRICOS[eq_nv]
                        v_pref = int(spec_nv["tensao_pref"])
                        el_i["tensao_v"] = v_pref if v_pref in tensoes_disp else tensoes_disp[0]
                        el_i["fp"] = float(spec_nv["fp"])
                        if mcirc.eh_equipamento_tug(eq_nv) and n_tom_nv > 0:
                            el_i["potencia_w"] = mcirc.potencia_padrao_ponto_por_tomada(el_i, criterio=crit_at, cele_mod=cele)
                        else:
                            el_i["potencia_w"] = float(spec_nv["potencia_w"])
                        if "Exaustor" in eq_nv:
                            el_i["comanda_exaustor"] = True
                        houve_troca_eq = True
                    else:
                        if n_tom_nv > 0 and q220_nv != q220_ant:
                            el_i["tensao_v"] = 220 if (q220_nv == n_tom_nv and 220 in tensoes_disp) else 127
                        else:
                            el_i["tensao_v"] = v_nv_row
                            if n_tom_nv > 0 and v_nv_row != v_ant:
                                el_i["qtd_tomadas_220v"] = n_tom_nv if v_nv_row == 220 else 0

                        trocou_v_ou_20a = (el_i["tensao_v"] != v_ant) or (q20_nv != q20_ant) or (q220_nv != q220_ant)
                        if trocou_v_ou_20a and abs(pw_nv - pw_ant) < 0.5 and n_tom_nv > 0:
                            el_i["potencia_w"] = mcirc.potencia_padrao_ponto_por_tomada(el_i, criterio=crit_at, cele_mod=cele)
                        else:
                            el_i["potencia_w"] = round(pw_nv, 1)
                    if mcirc.eh_caixa_somente_interruptor(el_i, cele_mod=cele) and isinstance(el_i.get("teclas_config"), list) and el_i["teclas_config"]:
                        el_i["potencia_w"] = 0.0

                if houve_troca_eq:
                    st.session_state["versao_editor_ele"] = st.session_state.get("versao_editor_ele", 0) + 1
                    st.rerun()
            else:
                st.info("Nenhum ponto elétrico (4x2/4x4) encontrado na planta atual.")

        with tp_int:
            st.caption(
                "Configure o **Quadro de Luz de origem**, o **Circuito**, a **Tecla** e o **Tipo de Ligação** "
                "(**Simples**, **Simples em Série**, **Three-Way Simples / Série**, **Four-Way Simples / Série**) "
                "de **cada interruptor individualmente** dentro das caixas 4x2 e 4x4. "
                "Qualquer alteração aqui atualiza automaticamente as luminárias vinculadas, a Planta Refletida de Teto (RCP), "
                "as tabelas de circuitos/quadros NBR 5410 e o dimensionamento dos conduítes (incluindo retornos 3-Way e 4-Way)."
            )
            if mrcp is not None and caixas_int_disp:
                ilums_map_el = {il["id"]: il for il in dados.get("iluminacao", []) if il.get("ativo", True)}
                linhas_tc = []
                meta_tc = []
                for sw in caixas_int_disp:
                    el_sw = next((x for x in dados.get("eletrica", []) if x["id"] == sw["id"]), None)
                    slots_sw = mrcp.obter_teclas_config_caixa(dados, el_sw) if el_sw else list(sw.get("teclas_config") or [])
                    for sl in slots_sw:
                        pot_g = 0.0
                        for lid in (sl.get("luminarias_ids") or []):
                            il_o = ilums_map_el.get(lid)
                            if il_o:
                                pot_g += float(il_o.get("potencia_w", 10.0) or 10.0) * (
                                    float(il_o.get("comprimento_m", 1.5) or 1.5) if il_o.get("linear") else float(il_o.get("qtd_no_ponto", 1) or 1)
                                )
                        linhas_tc.append({
                            "caixa_id": sw["id"],
                            "slot": int(sl["slot"]),
                            "ambiente": sw.get("ambiente", ""),
                            "caixa": sw.get("caixa", "4x2"),
                            "quadro_id": sl["quadro_id"] if sl["quadro_id"] in ids_q_disp else ids_q_disp[0],
                            "circuito": sl.get("circuito", "IL01"),
                            "tecla": sl.get("tecla", ""),
                            "tipo_ligacao": mrcp.normalizar_tipo_ligacao_rcp(sl.get("tipo_ligacao", "")),
                            "parceiros": ", ".join(sl.get("parceiros_ids") or []) or "—",
                            "luminarias": ", ".join(sl.get("luminarias_ids") or []) or "—",
                            "pot_w": round(pot_g, 1),
                        })
                        meta_tc.append((sw["id"], int(sl["slot"]), list(sl.get("parceiros_ids") or []), list(sl.get("luminarias_ids") or [])))

                ver_tc_el = int(st.session_state.get("versao_editor_ele", 0)) + int(st.session_state.get("versao_editor_ilum", 0)) + int(st.session_state.get("versao_editor_quadros", 0))
                df_tc_all = pd.DataFrame(linhas_tc)
                ed_tc_all = st.data_editor(
                    df_tc_all,
                    use_container_width=True,
                    hide_index=True,
                    key=f"ed_ele_teclas_all_v{ver_tc_el}",
                    column_config={
                        "caixa_id": st.column_config.TextColumn("Caixa", disabled=True),
                        "slot": st.column_config.NumberColumn("Int. #", disabled=True, format="%d"),
                        "ambiente": st.column_config.TextColumn("Ambiente", disabled=True),
                        "caixa": st.column_config.TextColumn("Tipo", disabled=True),
                        "quadro_id": st.column_config.SelectboxColumn("Quadro de Luz (Origem)", options=ids_q_disp),
                        "circuito": st.column_config.TextColumn("Circuito"),
                        "tecla": st.column_config.TextColumn("Tecla"),
                        "tipo_ligacao": st.column_config.SelectboxColumn("Tipo de Ligação (Individual)", options=mrcp.OPCOES_TIPO_LIGACAO_ILUM),
                        "parceiros": st.column_config.TextColumn("Parceiros (3W/4W)", disabled=True),
                        "luminarias": st.column_config.TextColumn("Luminárias", disabled=True),
                        "pot_w": st.column_config.NumberColumn("Pot. (W)", disabled=True, format="%.1f"),
                    },
                )
                if st.button("💾 Aplicar Alterações de Quadro / Circuito / Tipo de Todas as Teclas", type="primary", use_container_width=True, key="btn_apply_all_teclas_ele"):
                    por_cx_upd: dict[str, list[dict]] = {}
                    for r_idx, row in ed_tc_all.iterrows():
                        cx_id_r, sl_num_r, parcs_r, lums_r = meta_tc[r_idx]
                        por_cx_upd.setdefault(cx_id_r, []).append({
                            "slot": sl_num_r,
                            "quadro_id": str(row["quadro_id"] or ids_q_disp[0]).strip(),
                            "circuito": str(row["circuito"] or "IL01").strip().upper() or "IL01",
                            "tecla": str(row["tecla"] or "").strip(),
                            "tipo_ligacao": str(row["tipo_ligacao"] or mrcp.OPCOES_TIPO_LIGACAO_ILUM[0]),
                            "parceiros_ids": parcs_r,
                            "luminarias_ids": lums_r,
                        })
                    for cx_id_u, slots_u in por_cx_upd.items():
                        mrcp.salvar_teclas_caixa_interruptor(dados, cx_id_u, slots_u)
                    mcirc.sincronizar_teclas_interruptores_com_eletrica(dados, cfg, cele_mod=cele)
                    st.session_state["versao_editor_ele"] = st.session_state.get("versao_editor_ele", 0) + 1
                    st.session_state["versao_editor_ilum"] = st.session_state.get("versao_editor_ilum", 0) + 1
                    if callable(limpar_cache_fn):
                        limpar_cache_fn()
                    st.toast(f"⚡ {len(por_cx_upd)} caixa(s) de interruptores sincronizadas com os quadros e circuitos NBR 5410!", icon="⚡")
                    st.rerun()

                with st.expander("🎛️ Editor Completo de 1 Caixa (Adicionar/Remover Teclas, Escolher Parceiros 3W/4W e Luminárias)", expanded=False):
                    op_cx_el = [f"{sw['id']} ({sw['caixa']} • {sw['n_teclas']}T) — {sw['ambiente'] or sw['funcao']}" for sw in caixas_int_disp]
                    idx_cx_el = st.selectbox("Selecione a caixa elétrica:", range(len(caixas_int_disp)), format_func=lambda i: op_cx_el[i], key="ele_sel_cx_indiv")
                    sw_e = caixas_int_disp[idx_cx_el]
                    el_e_ref = next((x for x in dados.get("eletrica", []) if x["id"] == sw_e["id"]), None)
                    slots_e = mrcp.obter_teclas_config_caixa(dados, el_e_ref) if el_e_ref else list(sw_e.get("teclas_config") or [])
                    qtd_t_e = st.number_input("Qtd. de Interruptores nesta Caixa:", 1, 12, len(slots_e), 1, key=f"ele_nt_{sw_e['id']}_v{ver_tc_el}")
                    while len(slots_e) < int(qtd_t_e):
                        slots_e.append({
                            "slot": len(slots_e) + 1, "quadro_id": ids_q_disp[0], "circuito": "IL01",
                            "tecla": "", "tipo_ligacao": mrcp.OPCOES_TIPO_LIGACAO_ILUM[0], "parceiros_ids": [], "luminarias_ids": [],
                        })
                    slots_e = slots_e[: int(qtd_t_e)]

                    outros_el_opts = {f"{o['id']} ({o['ambiente'] or o['funcao']})": o["id"] for o in caixas_int_disp if o["id"] != sw_e["id"]}
                    id_to_outro_el = {v: k for k, v in outros_el_opts.items()}
                    lums_el_opts = {f"{il['id']} ({il.get('quadro_id', 'QDG')}/{il.get('circuito', 'IL01')} • {il.get('ambiente') or 'Geral'})": il["id"] for il in dados.get("iluminacao", []) if il.get("ativo", True)}
                    id_to_lum_el = {v: k for k, v in lums_el_opts.items()}

                    tabs_e_sw = st.tabs([f"🔘 Int. {s['slot']}" + (f" [{s['tecla']}]" if s.get("tecla") else "") + f" ({s['quadro_id']}/{s['circuito']})" for s in slots_e])
                    slots_e_out = []
                    for i_se, t_se in enumerate(tabs_e_sw):
                        sl = slots_e[i_se]
                        ke = f"ele_cx_{sw_e['id']}_s{i_se + 1}_v{ver_tc_el}"
                        with t_se:
                            c1, c2, c3, c4 = st.columns([1.0, 0.8, 0.6, 1.8])
                            q_opts_e = list(dict.fromkeys(ids_q_disp + ([sl["quadro_id"]] if sl.get("quadro_id") else [])))
                            q_v = c1.selectbox("Quadro de Luz:", q_opts_e, index=q_opts_e.index(sl["quadro_id"]) if sl.get("quadro_id") in q_opts_e else 0, key=f"{ke}_q")
                            c_v = c2.text_input("Circuito:", value=str(sl.get("circuito") or "IL01"), key=f"{ke}_c")
                            t_v = c3.text_input("Tecla:", value=str(sl.get("tecla") or ""), placeholder="auto", key=f"{ke}_t")
                            tl_n = mrcp.normalizar_tipo_ligacao_rcp(sl.get("tipo_ligacao", ""))
                            tl_v = c4.selectbox("Tipo de Ligação:", mrcp.OPCOES_TIPO_LIGACAO_ILUM, index=mrcp.OPCOES_TIPO_LIGACAO_ILUM.index(tl_n) if tl_n in mrcp.OPCOES_TIPO_LIGACAO_ILUM else 0, key=f"{ke}_tl")
                            c5, c6 = st.columns([1.0, 1.5])
                            p_def = [id_to_outro_el[x] for x in (sl.get("parceiros_ids") or []) if x in id_to_outro_el]
                            p_sel = c5.multiselect("Parceiros (3-Way / 4-Way):", list(outros_el_opts.keys()), default=p_def, key=f"{ke}_p")
                            l_def = [id_to_lum_el[x] for x in (sl.get("luminarias_ids") or []) if x in id_to_lum_el]
                            l_sel = c6.multiselect("Luminárias comandadas:", list(lums_el_opts.keys()), default=l_def, key=f"{ke}_l")
                            slots_e_out.append({
                                "slot": i_se + 1, "quadro_id": q_v, "circuito": c_v.strip().upper() or "IL01",
                                "tecla": t_v.strip(), "tipo_ligacao": tl_v,
                                "parceiros_ids": [outros_el_opts[x] for x in p_sel if x in outros_el_opts],
                                "luminarias_ids": [lums_el_opts[x] for x in l_sel if x in lums_el_opts],
                            })
                    if st.button(f"💾 Salvar Caixa {sw_e['id']} ({len(slots_e_out)} tecla(s))", type="primary", use_container_width=True, key=f"btn_ele_save_cx_{sw_e['id']}"):
                        ok_e, msg_e = mrcp.salvar_teclas_caixa_interruptor(dados, sw_e["id"], slots_e_out, n_teclas_manual=int(qtd_t_e))
                        if ok_e:
                            mcirc.sincronizar_teclas_interruptores_com_eletrica(dados, cfg, cele_mod=cele)
                            st.session_state["versao_editor_ele"] = st.session_state.get("versao_editor_ele", 0) + 1
                            st.session_state["versao_editor_ilum"] = st.session_state.get("versao_editor_ilum", 0) + 1
                            if callable(limpar_cache_fn):
                                limpar_cache_fn()
                            st.toast(msg_e, icon="⚡")
                            st.rerun()
            else:
                st.info("Nenhuma caixa elétrica com interruptor detectada na planta.")

        with tp_luz:
            if dados.get("iluminacao"):
                df_il_c = pd.DataFrame(
                    [
                        {
                            "ativo": bool(il.get("ativo", True)),
                            "id": il["id"],
                            "ambiente": il.get("ambiente", ""),
                            "modelo": il.get("modelo", ""),
                            "quadro_id": il.get("quadro_id", ids_q_disp[0]),
                            "circuito": il.get("circuito", "IL01"),
                            "potencia_w": round(float(il.get("potencia_w", 10.0)) * (float(il.get("comprimento_m", 1.0)) if il.get("linear") else float(il.get("qtd_no_ponto", 1))), 1),
                            "interruptores": ", ".join(il.get("interruptores_ids") or []) or "—",
                            "ligacao": f"{('[' + il['tecla_comando'] + '] ') if il.get('tecla_comando') else ''}{il.get('tipo_ligacao', 'Simples')}",
                            "obs": str(il.get("obs") or ""),
                        }
                        for il in dados["iluminacao"]
                    ]
                )
                ed_il_c = st.data_editor(
                    df_il_c,
                    use_container_width=True,
                    hide_index=True,
                    key=f"ed_ilum_quadro_v{st.session_state.get('versao_editor_ilum', 0)}_{st.session_state.get('versao_editor_quadros', 0)}",
                    column_config={
                        "ativo": st.column_config.CheckboxColumn("Ativo"),
                        "id": st.column_config.TextColumn("ID", disabled=True),
                        "ambiente": st.column_config.TextColumn("Ambiente", disabled=True),
                        "modelo": st.column_config.TextColumn("Luminária / Perfil LED", disabled=True),
                        "quadro_id": st.column_config.SelectboxColumn("Quadro", options=ids_q_disp),
                        "circuito": st.column_config.TextColumn("Circuito"),
                        "potencia_w": st.column_config.NumberColumn("Pot. Total (W)", disabled=True, format="%.1f"),
                        "interruptores": st.column_config.TextColumn("Interruptores", disabled=True),
                        "ligacao": st.column_config.TextColumn("Tecla / Ligação", disabled=True),
                        "obs": st.column_config.TextColumn("Observação / Ponto de Apoio", help="Ex.: apoio bancada de estudos, leitura cabeceira..."),
                    },
                )
                mudou_il_q = False
                for i, row in ed_il_c.iterrows():
                    il_cur = dados["iluminacao"][i]
                    q_ant_i, c_ant_i = str(il_cur.get("quadro_id") or ""), str(il_cur.get("circuito") or "")
                    q_nv_i = str(row["quadro_id"])
                    c_nv_i = str(row["circuito"] or "IL01").strip().upper()
                    il_cur["ativo"] = bool(row["ativo"])
                    il_cur["quadro_id"] = q_nv_i
                    il_cur["circuito"] = c_nv_i
                    il_cur["obs"] = str(row.get("obs") or "").strip()
                    if (q_nv_i != q_ant_i) or (c_nv_i != c_ant_i):
                        mcirc.sincronizar_edicao_luminaria_para_teclas(dados, il_cur["id"], q_nv_i, c_nv_i)
                        mudou_il_q = True
                if mudou_il_q:
                    if mrcp is not None:
                        mrcp.sincronizar_comandos_nos_interruptores(dados)
                    mcirc.sincronizar_teclas_interruptores_com_eletrica(dados, cfg, cele_mod=cele)
                    st.session_state["versao_editor_ele"] = st.session_state.get("versao_editor_ele", 0) + 1
                    st.session_state["versao_editor_ilum"] = st.session_state.get("versao_editor_ilum", 0) + 1
                    st.rerun()
            else:
                st.info("Nenhum ponto de iluminação cadastrado na aba **💡 Gesso Complexo & Iluminação** ainda.")

        with tp_ac:
            evaps_idx = [i for i, x in enumerate(dados.get("hvac", [])) if x.get("tipo") != "condensadora"]
            if evaps_idx:
                df_ac_c = pd.DataFrame(
                    [
                        {
                            "ativo": bool(dados["hvac"][idx].get("ativo", True)),
                            "id": dados["hvac"][idx]["id"],
                            "ambiente": dados["hvac"][idx].get("ambiente", ""),
                            "modelo": dados["hvac"][idx].get("modelo", ""),
                            "quadro_id": dados["hvac"][idx].get("quadro_id", ids_q_disp[0]),
                            "circuito": dados["hvac"][idx].get("circuito", f"AC_{dados['hvac'][idx]['id']}"),
                            "potencia_w": float(dados["hvac"][idx].get("potencia_w", 1200)),
                            "tensao_v": int(dados["hvac"][idx].get("tensao_v", tensoes_disp[-1])),
                        }
                        for idx in evaps_idx
                    ]
                )
                ed_ac_c = st.data_editor(
                    df_ac_c,
                    use_container_width=True,
                    hide_index=True,
                    key=f"ed_hvac_quadro_v{st.session_state.get('versao_editor_hvac', 0)}_{st.session_state.get('versao_editor_quadros', 0)}",
                    column_config={
                        "ativo": st.column_config.CheckboxColumn("Ativo"),
                        "id": st.column_config.TextColumn("ID", disabled=True),
                        "ambiente": st.column_config.TextColumn("Ambiente", disabled=True),
                        "modelo": st.column_config.TextColumn("Aparelho", disabled=True),
                        "quadro_id": st.column_config.SelectboxColumn("Quadro", options=ids_q_disp),
                        "circuito": st.column_config.TextColumn("Circuito"),
                        "potencia_w": st.column_config.NumberColumn("Pot. (W)", min_value=100.0, max_value=15000.0, step=50.0, format="%.0f"),
                        "tensao_v": st.column_config.SelectboxColumn("Tensão (V)", options=tensoes_disp),
                    },
                )
                for row_i, orig_idx in enumerate(evaps_idx):
                    row = ed_ac_c.iloc[row_i]
                    dados["hvac"][orig_idx]["ativo"] = bool(row["ativo"])
                    dados["hvac"][orig_idx]["quadro_id"] = str(row["quadro_id"])
                    dados["hvac"][orig_idx]["circuito"] = str(row["circuito"] or f"AC{orig_idx + 1:02d}").strip().upper()
                    dados["hvac"][orig_idx]["potencia_w"] = int(row["potencia_w"])
                    dados["hvac"][orig_idx]["tensao_v"] = int(row["tensao_v"])
            else:
                st.info("Nenhum ar-condicionado cadastrado na aba **❄️ AC & Análises** ainda.")

        with tp_cat:
            st.caption("Base de referência editável em `catalogos/catalogo_eletrica.py`:")
            df_cat_ref = pd.DataFrame(
                [
                    {
                        "Categoria": v["categoria"],
                        "Equipamento": k,
                        "Potência (W)": v["potencia_w"],
                        "FP": v["fp"],
                        "Tensão Ref. (V)": v["tensao_pref"],
                        "Tipo": v["tipo_circuito"],
                        "Circuito Exclusivo?": "Sim" if v["dedicado"] else "Não",
                    }
                    for k, v in cele.CATALOGO_EQUIPAMENTOS_ELETRICOS.items()
                ]
            )
            st.dataframe(df_cat_ref, use_container_width=True, hide_index=True)

    # Recalcula e enriquece apenas com os pontos energizados ligados a quadros de luz
    dados_ele_final = mcirc.filtrar_dados_eletricos_com_quadro(dados)
    analise = mcirc.enriquecer_analise_eletrica_circuitos(
        dados_ele_final, cfg, mel.analisar_sistema_eletrico_nbr5410(dados_ele_final, cfg), cele_mod=cele
    )

    # ==========================================================================
    # SUB-ABA 3: TABELA 1 (CIRCUITOS) E TABELA 2 (QUADROS + 25% RESERVA)
    # ==========================================================================
    with sub_tabelas:
        st.markdown("#### 📋 Tabela 1 — Ordenamento dos Circuitos, Cabeamento e Conduítes (NBR 5410)")
        if analise["tabela_circuitos"]:
            df_t1 = pd.DataFrame(analise["tabela_circuitos"])
            cols_t1 = [
                "quadro_id", "circuito", "tipo", "ambientes", "composicao_pontos", "tipo_tomada_cabo",
                "pontos", "interruptores_teclas", "fiacao_comandos", "equipamentos", "obs_pontos",
                "potencia_w", "pot_simultanea_w", "cap_circuito_w", "uso_simultaneo_pct",
                "tensao_v", "fase", "distancia_m", "corrente_ib_a",
                "disjuntor", "cabo_mm2", "dv_pct", "conduite_mm", "ocupacao_conduite_pct",
                "status", "alerta_circuito",
            ]
            cols_t1_ok = [c for c in cols_t1 if c in df_t1.columns]
            st.dataframe(
                df_t1[cols_t1_ok],
                use_container_width=True,
                hide_index=True,
                column_config={
                    "quadro_id": "Quadro",
                    "circuito": "Circuito",
                    "tipo": "Tipo",
                    "ambientes": "Ambientes",
                    "composicao_pontos": "Tomadas / Luzes no Circ.",
                    "tipo_tomada_cabo": "Tomada × Cabo Mín.",
                    "pontos": "IDs Atendidos",
                    "interruptores_teclas": "Interruptores / Teclas no Circ.",
                    "fiacao_comandos": "Fiação / Retornos (NBR 5410)",
                    "equipamentos": "Equipamentos / Cargas",
                    "obs_pontos": "Obs. / Pontos de Apoio",
                    "potencia_w": st.column_config.NumberColumn("Pot. Proj. (W)", format="%.0f"),
                    "pot_simultanea_w": st.column_config.NumberColumn("Máx. Simult. (W)", format="%.0f", help="Soma das cargas caso TODAS as tomadas e luzes deste circuito operem ao mesmo tempo."),
                    "cap_circuito_w": st.column_config.NumberColumn("Cap. Cabo/Disj. (W)", format="%.0f"),
                    "uso_simultaneo_pct": st.column_config.NumberColumn("Uso Simult. (%)", format="%.0f%%"),
                    "tensao_v": st.column_config.NumberColumn("V", format="%d"),
                    "fase": "Fase",
                    "distancia_m": st.column_config.NumberColumn("Dist. Seg. (m)", format="%.1f"),
                    "corrente_ib_a": st.column_config.NumberColumn("Ib (A)", format="%.1f"),
                    "disjuntor": "Disjuntor DIN",
                    "cabo_mm2": "Cabo (mm²)",
                    "dv_pct": st.column_config.NumberColumn("ΔV (%)", format="%.2f"),
                    "conduite_mm": "Conduíte",
                    "ocupacao_conduite_pct": st.column_config.NumberColumn("Ocup. (%)", format="%.1f"),
                    "status": "Norma",
                    "alerta_circuito": "Conferência Circuito (Cabo / Disjuntor / Superaquecimento)",
                },
            )
            with st.expander("📊 Tabela de Correlação: Tomada (NBR 14136) × Potência × Cabo (mm²) × Disjuntor (NBR 5410)", expanded=False):
                st.dataframe(
                    pd.DataFrame(mcirc.gerar_tabela_referencia_tomadas_cabos(ce.get("fator_agrupamento", 0.80))),
                    use_container_width=True,
                    hide_index=True,
                )
            st.download_button(
                "⬇️ Exportar Tabela 1 — Circuitos (.CSV)",
                data=df_t1[cols_t1_ok].to_csv(index=False, sep=";").encode("utf-8-sig"),
                file_name="TABELA_1_ORDENAMENTO_CIRCUITOS_NBR5410.csv",
                mime="text/csv",
            )
        else:
            st.info("Nenhum circuito calculado ainda.")

        st.divider()
        st.markdown("#### 🗄️ Tabela 2 — Quadros de Luz, Proteções (DPS/IDR), Barramentos N/PE e Reserva 25%")
        if analise["tabela_quadros"]:
            df_t2 = pd.DataFrame(analise["tabela_quadros"])
            st.dataframe(
                df_t2,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "quadro": "Quadro",
                    "nome": "Descrição",
                    "alimentado_por": "Origem",
                    "potencia_inst_w": st.column_config.NumberColumn("P. Inst. (W)", format="%.0f"),
                    "potencia_dem_w": st.column_config.NumberColumn("P. Dem. (W)", format="%.0f"),
                    "disjuntor_geral": "Disj. Geral",
                    "dps": "Proteção Surtos (DPS)",
                    "idr": "Proteção Choques (IDR)",
                    "barramentos": "Barramentos",
                    "disjuntores_individuais": "Disjuntores Individuais",
                    "modulos_usados": "Mód. Usados",
                    "modulos_min_25pct": "Mín. (+25%)",
                    "quadro_recomendado": "Quadro de Luz Recomendado",
                },
            )
            st.download_button(
                "⬇️ Exportar Tabela 2 — Quadros de Luz (.CSV)",
                data=df_t2.to_csv(index=False, sep=";").encode("utf-8-sig"),
                file_name="TABELA_2_QUADROS_DE_LUZ_NBR5410.csv",
                mime="text/csv",
            )

    # ==========================================================================
    # SUB-ABA 4: ESQUEMÁTICOS DOS QUADROS (SVG + DXF 1:1) & CHECAGEM NBR 5410
    # ==========================================================================
    with sub_esq_norm:
        st.markdown("#### 📐 Desenho Esquemático dos Quadros de Luz (Com DPS, IDR, Neutro/Terra Separados e Reserva ≥ 25%)")
        c_sv1, c_sv2 = st.columns([1.2, 1.2])
        ui_el = cfg.setdefault("estado_ui", {}).setdefault("eletrica", {})
        tema_esc_q = c_sv1.toggle("Fundo Escuro nos Esquemáticos", value=bool(ui_el.get("tog_tema_svg_quadros", True)), key="tog_tema_svg_quadros")
        ui_el["tog_tema_svg_quadros"] = bool(tema_esc_q)
        dxf_q_bytes = mel.exportar_eletrica_nbr5410_dxf(analise)
        c_sv2.download_button(
            "⬇️ Baixar Esquemáticos dos Quadros (.DXF 1:1)",
            data=dxf_q_bytes,
            file_name="ESQUEMATICOS_QUADROS_DE_LUZ_NBR5410.dxf",
            mime="application/dxf",
            type="primary",
            use_container_width=True,
        )

        for qd in analise["quadros_detalhados"]:
            svg_q = mel.gerar_svg_quadro_eletrico(qd, tema_escuro=tema_esc_q)
            m_h = re.search(r'height="(\d+)"', svg_q)
            alt_svg = int(m_h.group(1)) + 24 if m_h else 380
            components.html(f"<div style='overflow-x:auto; padding:4px;'>{svg_q}</div>", height=min(620, alt_svg), scrolling=True)

        st.divider()
        st.markdown("#### ✅ Checagem de Conformidade com as Normas Técnicas (ABNT NBR 5410)")
        df_chk = pd.DataFrame(analise["checagem_normas"])
        st.dataframe(
            df_chk,
            use_container_width=True,
            hide_index=True,
            column_config={
                "verificacao": "Item Verificado",
                "norma": "Referência Normativa",
                "status": "Resultado",
                "detalhe": "Diagnóstico Técnico",
            },
        )
