import copy
import re
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from catalogos import catalogo_marmoraria as cmarm
from motores import motor_marmoraria as mmarm


def _prox_num_marm(pecas: list[dict]) -> int:
    nums = []
    for p in pecas or []:
        m = re.match(r"^MR(\d+)$", str(p.get("id", "")), flags=re.I)
        if m:
            nums.append(int(m.group(1)))
    return max(nums + [0]) + 1


def renderizar_aba_marmoraria(dados: dict, cfg: dict, limpar_cache_fn=None) -> None:
    """Aba completa de Marmoraria (Bancadas c/ ou s/ Ilharga, Soleiras, Peitoris, Tentos, Sóculos, Nichos & DXF 1:1)."""
    st.subheader("🪨 Marmoraria & Pedras Ornamentais (Projeto Executivo para Marmorista)")
    st.caption(
        "Cadastre ou importe automaticamente **bancadas (com ou sem ilharga, saia, frontão, cuba e cooktop)**, "
        "**soleiras de portas**, **peitoris com pingadeira**, **tentos de box**, **sóculos** e **nichos**. "
        "Todas as peças aparecem no **3D**, nos **cortes/vistas 2D** e geram o **Quadro Executivo + Prancha DXF 1:1** com quantitativo de chapas em m²."
    )

    dados.setdefault("marmoraria", [])
    for idx_m, pm in enumerate(dados["marmoraria"], start=1):
        mmarm.normalizar_peca_marmoraria(pm, idx=idx_m)

    nomes_amb = [a["nome"] for a in dados.get("ambientes", [])]
    mapa_amb = {a["nome"]: a for a in dados.get("ambientes", [])}

    sub_criar, sub_edit, sub_quadro, sub_prancha = st.tabs(
        [
            "➕ 1. Criar Peças & Importar (Portas / Janelas / Móveis)",
            "✏️ 2. Editor Detalhado (Ilhargas, Recortes & Posição)",
            "📋 3. Quadro Executivo & Chapas (m² por Pedra)",
            "📐 4. Prancha DXF 1:1 para Marmorista",
        ]
    )

    # ==========================================================================
    # SUB-ABA 1: CRIAR PEÇAS + AUTO-IMPORTAÇÃO DO PROJETO BIM
    # ==========================================================================
    with sub_criar:
        col_add, col_imp = st.columns([1.25, 1.0])

        with col_add:
            st.markdown("#### ➕ Criar Nova Peça de Marmoraria")
            c1, c2 = st.columns(2)
            tipo_n = c1.selectbox("Tipo de Peça", cmarm.OPCOES_TIPO_PECA_MARMORARIA, key="sel_tipo_nova_marm")
            amb_n = c2.selectbox("Ambiente", ["(Livre)"] + nomes_amb, key="sel_amb_nova_marm")
            pr = cmarm.PRESETS_MARMORARIA[tipo_n]

            c3, c4, c5 = st.columns([1.4, 1.1, 1.1])
            nome_n = c3.text_input("Nome da Peça", value=tipo_n.split("(")[0].split("/")[0].strip(), key="txt_nome_nova_marm")
            pedra_n = c4.selectbox(
                "Pedra / Material",
                cmarm.OPCOES_PEDRA_MARMORARIA,
                index=cmarm.OPCOES_PEDRA_MARMORARIA.index(pr["pedra"]) if pr["pedra"] in cmarm.OPCOES_PEDRA_MARMORARIA else 0,
                key=f"sel_pedra_n_{tipo_n}",
            )
            enc_n = c5.selectbox(
                "Encosto Inicial",
                ["Parede Norte (+Y)", "Parede Sul (-Y)", "Parede Leste (+X)", "Parede Oeste (-X)", "Centro do Ambiente"],
                key="sel_enc_nova_marm",
            )

            d1, d2, d3, d4 = st.columns(4)
            comp_n = d1.number_input("Comp. (m)", 0.15, 10.0, float(pr["comprimento"]), 0.05, key=f"m_comp_{tipo_n}")
            prof_n = d2.number_input("Prof. (m)", 0.03, 2.5, float(pr["profundidade"]), 0.02, key=f"m_prof_{tipo_n}")
            esp_n = d3.number_input("Esp. (mm)", 15, 80, int(round(pr["espessura"] * 1000)), 5, key=f"m_esp_{tipo_n}") / 1000.0
            ztop_n = d4.number_input("Topo Z (m)", 0.00, 3.0, float(pr["z_topo"]), 0.02, key=f"m_ztop_{tipo_n}")

            ilh_n = pr["ilharga"]
            if pr["classe"] == "bancada":
                ilh_n = st.selectbox(
                    "Ilharga Lateral (Cascata em 45°)",
                    cmarm.OPCOES_ILHARGA,
                    index=cmarm.OPCOES_ILHARGA.index(pr["ilharga"]),
                    key=f"m_ilh_{tipo_n}",
                )

            if st.button("➕ Adicionar Peça de Marmoraria", type="primary", use_container_width=True, key="btn_add_peca_marm"):
                prox = _prox_num_marm(dados["marmoraria"])
                amb_str = "" if amb_n == "(Livre)" else amb_n
                z_piso = float(mapa_amb[amb_str]["nivel_piso"]) if amb_str in mapa_amb else float(cfg.get("nivel_piso_base", 0.0))
                bx0, by0, bx1, by1 = dados.get("bounds_gerais", [0.0, 0.0, 8.0, 6.0])
                cx0 = float(mapa_amb[amb_str]["cx"]) if amb_str in mapa_amb else 0.5 * (bx0 + bx1)
                cy0 = float(mapa_amb[amb_str]["cy"]) if amb_str in mapa_amb else 0.5 * (by0 + by1)

                nova = mmarm.criar_peca_marmoraria(
                    tipo_peca=tipo_n,
                    idx=prox,
                    cx=cx0,
                    cy=cy0,
                    ambiente=amb_str,
                    z_piso_ambiente=z_piso,
                )
                nova["nome"] = nome_n.strip() or nova["nome"]
                nova["pedra"] = pedra_n
                nova["comprimento"] = round(float(comp_n), 4)
                nova["profundidade"] = round(float(prof_n), 4)
                nova["espessura"] = round(float(esp_n), 4)
                nova["z_topo"] = round(z_piso + float(ztop_n), 4)
                nova["ilharga"] = ilh_n
                if ilh_n != "Sem Ilharga":
                    nova["alt_ilharga"] = round(max(0.50, float(ztop_n)), 4)
                mmarm.normalizar_peca_marmoraria(nova, idx=prox)

                if amb_str in mapa_amb and enc_n != "Centro do Ambiente":
                    mmarm.alinhar_peca_parede_ambiente(nova, mapa_amb[amb_str], enc_n)

                dados["marmoraria"].append(nova)
                st.session_state["versao_editor_marm"] = st.session_state.get("versao_editor_marm", 0) + 1
                st.session_state["sel_marm_edit_id"] = nova["id"]
                if callable(limpar_cache_fn):
                    limpar_cache_fn()
                st.toast(f"{nova['id']} ({nova['nome']}) adicionada!", icon="🪨")
                st.rerun()

        with col_imp:
            st.markdown("#### ⚡ Importação Automática do Projeto BIM")
            st.caption(
                "Gere automaticamente todas as **soleiras das portas**, **peitoris/pingadeiras das janelas** e "
                "**bancadas de pedra dos móveis**, já posicionados em X/Y/Z sem duplicar itens existentes."
            )
            ped_sol = st.selectbox("Pedra padrão p/ Soleiras", cmarm.OPCOES_PEDRA_MARMORARIA, index=0, key="sel_ped_imp_sol")
            ped_pei = st.selectbox("Pedra padrão p/ Peitoris", cmarm.OPCOES_PEDRA_MARMORARIA, index=3, key="sel_ped_imp_pei")
            ci1, ci2 = st.columns(2)
            or_pei = ci1.number_input("Orelha Peitoril (cm/lado)", 0, 10, 3, 1, key="num_or_imp_pei") / 100.0
            pr_pei = ci2.number_input("Projeção Peitoril (cm)", 0, 12, 4, 1, key="num_proj_imp_pei") / 100.0

            bi1, bi2 = st.columns(2)
            if bi1.button("🚪🪟 Importar Soleiras & Peitoris", type="primary", use_container_width=True, key="btn_imp_esq_marm"):
                n_s, n_p = mmarm.importar_soleiras_e_peitoris_das_esquadrias(
                    dados, cfg,
                    pedra_soleira=ped_sol,
                    pedra_peitoril=ped_pei,
                    incluir_soleiras=True,
                    incluir_peitoris=True,
                    orelha_peitoril_m=or_pei,
                    projecao_peitoril_m=pr_pei,
                )
                st.session_state["versao_editor_marm"] = st.session_state.get("versao_editor_marm", 0) + 1
                if callable(limpar_cache_fn):
                    limpar_cache_fn()
                st.toast(f"Importadas {n_s} soleira(s) e {n_p} peitoril(is)!", icon="✅")
                st.rerun()

            if bi2.button("🪑 Importar Bancadas dos Móveis", use_container_width=True, key="btn_imp_mov_marm"):
                n_b = mmarm.importar_bancadas_dos_moveis(dados, cfg)
                st.session_state["versao_editor_marm"] = st.session_state.get("versao_editor_marm", 0) + 1
                if callable(limpar_cache_fn):
                    limpar_cache_fn()
                st.toast(f"Importadas {n_b} bancada(s) a partir dos móveis com tampo em pedra!", icon="🪑")
                st.rerun()

        if dados["marmoraria"]:
            st.divider()
            st.markdown("#### 🪨 Peças de Marmoraria Cadastradas (Edição Rápida)")
            df_rm = pd.DataFrame(
                [
                    {
                        "ativo": bool(p["ativo"]),
                        "id": p["id"],
                        "nome": p["nome"],
                        "ambiente": p["ambiente"],
                        "tipo_peca": p["tipo_peca"],
                        "pedra": p["pedra"],
                        "comprimento": p["comprimento"],
                        "profundidade": p["profundidade"],
                        "z_topo": p["z_topo"],
                        "ilharga": p["ilharga"],
                        "area_m2": mmarm.calcular_area_chapa_m2(p),
                    }
                    for p in dados["marmoraria"]
                ]
            )
            ed_rm = st.data_editor(
                df_rm,
                use_container_width=True,
                hide_index=True,
                key=f"ed_res_marm_v{st.session_state.get('versao_editor_marm', 0)}",
                column_config={
                    "ativo": st.column_config.CheckboxColumn("Ativa"),
                    "id": st.column_config.TextColumn("ID", disabled=True),
                    "nome": st.column_config.TextColumn("Peça"),
                    "ambiente": st.column_config.SelectboxColumn("Ambiente", options=[""] + nomes_amb),
                    "tipo_peca": st.column_config.TextColumn("Tipo", disabled=True),
                    "pedra": st.column_config.SelectboxColumn("Pedra", options=cmarm.OPCOES_PEDRA_MARMORARIA),
                    "comprimento": st.column_config.NumberColumn("Comp. (m)", min_value=0.15, max_value=12.0, step=0.05, format="%.2f"),
                    "profundidade": st.column_config.NumberColumn("Prof. (m)", min_value=0.03, max_value=3.0, step=0.02, format="%.2f"),
                    "z_topo": st.column_config.NumberColumn("Topo Z (m)", min_value=-2.0, max_value=4.0, step=0.02, format="%.2f"),
                    "ilharga": st.column_config.SelectboxColumn("Ilharga", options=cmarm.OPCOES_ILHARGA),
                    "area_m2": st.column_config.NumberColumn("Chapa (m²)", disabled=True, format="%.2f"),
                },
            )
            for i, row in ed_rm.iterrows():
                pi = dados["marmoraria"][i]
                pi["ativo"] = bool(row["ativo"])
                pi["nome"] = str(row["nome"]).strip() or pi["id"]
                pi["ambiente"] = str(row["ambiente"] or "")
                pi["pedra"] = str(row["pedra"])
                pi["comprimento"] = round(float(row["comprimento"]), 4)
                pi["profundidade"] = round(float(row["profundidade"]), 4)
                pi["z_topo"] = round(float(row["z_topo"]), 4)
                pi["ilharga"] = str(row["ilharga"])
                mmarm.normalizar_peca_marmoraria(pi, idx=i + 1)

            ca1, ca2, ca3 = st.columns([1.4, 1.0, 1.0])
            id_ac = ca1.selectbox(
                "Ação em peça:",
                [p["id"] for p in dados["marmoraria"]],
                format_func=lambda pid: next((f"{x['id']} — {x['nome']}" for x in dados["marmoraria"] if x["id"] == pid), pid),
                key="sel_acao_marm",
            )
            if ca2.button("📋 Duplicar Peça", use_container_width=True, key="btn_dup_marm"):
                orig = next(x for x in dados["marmoraria"] if x["id"] == id_ac)
                copia = copy.deepcopy(orig)
                prox = _prox_num_marm(dados["marmoraria"])
                copia["id"] = f"MR{prox:02d}"
                copia["nome"] = f"{orig['nome'][:30]} (Cópia)"
                copia["origem_ref"] = ""
                copia["cx"] = round(float(orig["cx"]) + 0.30, 4)
                dados["marmoraria"].append(copia)
                st.session_state["versao_editor_marm"] = st.session_state.get("versao_editor_marm", 0) + 1
                st.rerun()

            if ca3.button("🗑️ Remover Peça", use_container_width=True, key="btn_rem_marm"):
                dados["marmoraria"] = [x for x in dados["marmoraria"] if x["id"] != id_ac]
                st.session_state["versao_editor_marm"] = st.session_state.get("versao_editor_marm", 0) + 1
                if callable(limpar_cache_fn):
                    limpar_cache_fn()
                st.rerun()

    # ==========================================================================
    # SUB-ABA 2: EDITOR DETALHADO (ILHARGAS, SAIA, FRONTÃO, RECORTES & POSIÇÃO)
    # ==========================================================================
    with sub_edit:
        if not dados["marmoraria"]:
            st.info("Crie ou importe ao menos uma peça de marmoraria na sub-aba 1.")
        else:
            ids_p = [p["id"] for p in dados["marmoraria"]]
            idx_d = ids_p.index(st.session_state.get("sel_marm_edit_id")) if st.session_state.get("sel_marm_edit_id") in ids_p else 0
            pid_sel = st.selectbox(
                "Selecione a peça para detalhar (Pedra, Ilharga, Saia, Frontão, Cuba, Cooktop e Coordenadas):",
                ids_p,
                index=idx_d,
                format_func=lambda pid: next((f"{x['id']} — {x['nome']} ({x['ambiente'] or 'Geral'} | {x['pedra']})" for x in dados["marmoraria"] if x["id"] == pid), pid),
                key="sel_marm_editor_det",
            )
            st.session_state["sel_marm_edit_id"] = pid_sel
            pe = next(x for x in dados["marmoraria"] if x["id"] == pid_sel)
            vm = st.session_state.get("versao_editor_marm", 0)

            col_f, col_svg = st.columns([1.25, 1.15])
            with col_f:
                st.markdown("##### 🪨 Pedra, Acabamento, Saia, Frontão & Ilhargas")
                e1, e2, e3 = st.columns(3)
                op_ped = list(dict.fromkeys(cmarm.OPCOES_PEDRA_MARMORARIA + [pe["pedra"]]))
                op_sup = list(dict.fromkeys(cmarm.OPCOES_ACABAMENTO_SUPERFICIE + [pe["acabamento_sup"]]))
                op_bor = list(dict.fromkeys(cmarm.OPCOES_ACABAMENTO_BORDA + [pe["borda"]]))
                pe["pedra"] = e1.selectbox("Pedra", op_ped, index=op_ped.index(pe["pedra"]), key=f"mped_{pid_sel}_{vm}")
                pe["acabamento_sup"] = e2.selectbox("Superfície", op_sup, index=op_sup.index(pe["acabamento_sup"]), key=f"msup_{pid_sel}_{vm}")
                pe["borda"] = e3.selectbox("Acab. Borda", op_bor, index=op_bor.index(pe["borda"]), key=f"mbor_{pid_sel}_{vm}")

                g1, g2, g3, g4 = st.columns(4)
                pe["comprimento"] = g1.number_input("Comp. (m)", 0.15, 12.0, float(pe["comprimento"]), 0.02, format="%.3f", key=f"mL_{pid_sel}_{vm}")
                pe["profundidade"] = g2.number_input("Prof. (m)", 0.03, 3.0, float(pe["profundidade"]), 0.01, format="%.3f", key=f"mP_{pid_sel}_{vm}")
                pe["espessura"] = g3.number_input("Esp. (mm)", 15, 100, int(round(pe["espessura"] * 1000)), 5, key=f"mE_{pid_sel}_{vm}") / 1000.0
                pe["z_topo"] = g4.number_input("Topo Z (m)", -1.0, 3.5, float(pe["z_topo"]), 0.01, format="%.3f", key=f"mZ_{pid_sel}_{vm}")

                if pe["classe"] == "bancada":
                    s1, s2, s3, s4 = st.columns(4)
                    pe["alt_saia"] = s1.number_input("Saia (m)", 0.00, 0.50, float(pe["alt_saia"]), 0.01, format="%.2f", key=f"mSa_{pid_sel}_{vm}")
                    pe["alt_frontao"] = s2.number_input("Frontão (m)", 0.00, 0.60, float(pe["alt_frontao"]), 0.02, format="%.2f", key=f"mFr_{pid_sel}_{vm}")
                    pe["frontao_esq"] = s3.checkbox("Frontão Esq.", value=bool(pe["frontao_esq"]), key=f"mFe_{pid_sel}_{vm}")
                    pe["frontao_dir"] = s4.checkbox("Frontão Dir.", value=bool(pe["frontao_dir"]), key=f"mFd_{pid_sel}_{vm}")

                    i1, i2 = st.columns([1.4, 0.9])
                    pe["ilharga"] = i1.selectbox("Ilharga (Descida 45° até o Piso)", cmarm.OPCOES_ILHARGA, index=cmarm.OPCOES_ILHARGA.index(pe["ilharga"]), key=f"mIlh_{pid_sel}_{vm}")
                    pe["alt_ilharga"] = i2.number_input("Alt. Ilharga (m)", 0.00, 1.50, float(pe["alt_ilharga"] or pe["z_topo"]), 0.02, format="%.2f", disabled=pe["ilharga"] == "Sem Ilharga", key=f"mAh_{pid_sel}_{vm}")

                    st.markdown("##### 🚰 Recortes de Cuba e Cooktop (Cotados a partir da Esquerda)")
                    rc1, rc2, rc3, rc4 = st.columns([1.5, 0.75, 0.75, 0.75])
                    tc_ant = pe["tipo_cuba"]
                    pe["tipo_cuba"] = rc1.selectbox("Cuba", cmarm.OPCOES_TIPO_CUBA, index=cmarm.OPCOES_TIPO_CUBA.index(pe["tipo_cuba"]), key=f"mCu_{pid_sel}_{vm}")
                    if pe["tipo_cuba"] != tc_ant:
                        pe["larg_cuba"], pe["prof_cuba"] = cmarm.DIMS_CUBA_PADRAO.get(pe["tipo_cuba"], (0.0, 0.0))
                    pe["pos_cuba_x"] = rc2.number_input("Eixo X (m)", 0.05, float(pe["comprimento"]), min(float(pe["comprimento"]) - 0.05, float(pe["pos_cuba_x"])), 0.02, disabled=pe["tipo_cuba"] == "Sem Cuba", key=f"mCx_{pid_sel}_{vm}")
                    pe["larg_cuba"] = rc3.number_input("Larg. (m)", 0.00, 1.50, float(pe["larg_cuba"]), 0.02, disabled=pe["tipo_cuba"] == "Sem Cuba", key=f"mCw_{pid_sel}_{vm}")
                    pe["prof_cuba"] = rc4.number_input("Prof. (m)", 0.00, 0.80, float(pe["prof_cuba"]), 0.02, disabled=pe["tipo_cuba"] == "Sem Cuba", key=f"mCp_{pid_sel}_{vm}")

                    rk1, rk2, rk3, rk4 = st.columns([1.5, 0.75, 0.75, 0.75])
                    tk_ant = pe["tipo_cooktop"]
                    pe["tipo_cooktop"] = rk1.selectbox("Cooktop", cmarm.OPCOES_TIPO_COOKTOP, index=cmarm.OPCOES_TIPO_COOKTOP.index(pe["tipo_cooktop"]), key=f"mCk_{pid_sel}_{vm}")
                    if pe["tipo_cooktop"] != tk_ant:
                        pe["larg_cooktop"], pe["prof_cooktop"] = cmarm.DIMS_COOKTOP_PADRAO.get(pe["tipo_cooktop"], (0.0, 0.0))
                    pe["pos_cooktop_x"] = rk2.number_input("Eixo X (m)", 0.05, float(pe["comprimento"]), min(float(pe["comprimento"]) - 0.05, float(pe["pos_cooktop_x"])), 0.02, disabled=pe["tipo_cooktop"] == "Sem Cooktop", key=f"mKx_{pid_sel}_{vm}")
                    pe["larg_cooktop"] = rk3.number_input("Larg. (m)", 0.00, 1.20, float(pe["larg_cooktop"]), 0.02, disabled=pe["tipo_cooktop"] == "Sem Cooktop", key=f"mKw_{pid_sel}_{vm}")
                    pe["prof_cooktop"] = rk4.number_input("Prof. (m)", 0.00, 0.70, float(pe["prof_cooktop"]), 0.02, disabled=pe["tipo_cooktop"] == "Sem Cooktop", key=f"mKp_{pid_sel}_{vm}")

                elif pe["classe"] in ("soculo", "nicho"):
                    pe["alt_saia"] = st.number_input(
                        "Altura do Sóculo (m)" if pe["classe"] == "soculo" else "Altura do Nicho (m)",
                        0.05, 1.00, float(pe["alt_saia"] or 0.10), 0.01, format="%.2f", key=f"mHS_{pid_sel}_{vm}",
                    )
                elif pe["classe"] == "peitoril":
                    pp1, pp2 = st.columns(2)
                    pe["pingadeira"] = pp1.checkbox("Friso Pingadeira Inferior", value=bool(pe["pingadeira"]), key=f"mPg_{pid_sel}_{vm}")
                    pe["orelha_m"] = pp2.number_input("Orelha Embutir (cm/lado)", 0, 10, int(round(pe["orelha_m"] * 100)), 1, key=f"mOr_{pid_sel}_{vm}") / 100.0

                pe["obs_manual"] = st.text_input(
                    "Observações p/ Marmorista (furo de torneira/misturador, válvula oculta, reforço metálico, impermeabilização...):",
                    value=pe.get("obs_manual", ""),
                    key=f"mObs_{pid_sel}_{vm}",
                )

                st.markdown("##### 🎯 Posição Exata no 3D / Planta (X, Y, Rotação) e Encosto em Parede")
                p1, p2, p3 = st.columns(3)
                pe["cx"] = p1.number_input("Centro X (m)", value=float(pe["cx"]), step=0.02, format="%.4f", key=f"mX_{pid_sel}_{vm}")
                pe["cy"] = p2.number_input("Centro Y (m)", value=float(pe["cy"]), step=0.02, format="%.4f", key=f"mY_{pid_sel}_{vm}")
                pe["rotacao_graus"] = p3.number_input("Rotação (°)", value=float(pe["rotacao_graus"]), step=90.0, format="%.1f", key=f"mR_{pid_sel}_{vm}")
                mmarm.normalizar_peca_marmoraria(pe)

                if nomes_amb:
                    al1, al2, al3 = st.columns([1.1, 1.0, 0.9])
                    idx_am = nomes_amb.index(pe["ambiente"]) if pe["ambiente"] in nomes_amb else 0
                    amb_al = al1.selectbox("Ambiente:", nomes_amb, index=idx_am, key=f"mAmbAl_{pid_sel}")
                    par_al = al2.selectbox("Parede/Canto:", ["Parede Norte", "Parede Sul", "Parede Leste", "Parede Oeste", "Canto Noroeste", "Canto Nordeste", "Canto Sudoeste", "Canto Sudeste"], key=f"mParAl_{pid_sel}")
                    if al3.button("🧲 Encostar", use_container_width=True, key=f"btn_al_marm_{pid_sel}"):
                        if "Canto" in par_al:
                            mmarm.alinhar_peca_canto_ambiente(pe, mapa_amb[amb_al], par_al)
                        else:
                            mmarm.alinhar_peca_parede_ambiente(pe, mapa_amb[amb_al], par_al)
                        st.session_state["versao_editor_marm"] = vm + 1
                        if callable(limpar_cache_fn):
                            limpar_cache_fn()
                        st.rerun()

            with col_svg:
                st.markdown("##### 📐 Prévia Técnica ao Vivo (Planta + Frontal + Corte Lateral)")
                svg_live = mmarm.gerar_svg_peca_marmoraria(pe, largura_px=560, altura_px=340, tema_escuro=True)
                components.html(f"<div style='text-align:center;'>{svg_live}</div>", height=352)
                st.info(f"📏 **Área estimada de chapa (líquida):** `{mmarm.calcular_area_chapa_m2(pe):.2f} m²`")

    # ==========================================================================
    # SUB-ABA 3: QUADRO EXECUTIVO + RESUMO DE CHAPAS POR PEDRA
    # ==========================================================================
    with sub_quadro:
        ativos = [p for p in dados["marmoraria"] if p.get("ativo", True)]
        if not ativos:
            st.info("Nenhuma peça ativa de marmoraria.")
        else:
            q1, q2, q3 = st.columns([1.0, 1.1, 0.9])
            agrup_m = q1.checkbox("Agrupar peças idênticas (QTD.)", value=False, key="chk_agrup_marm")
            obs_m = q2.checkbox("Incluir ilharga, recortes e acabamento", value=True, key="chk_obs_marm")
            perda_m = q3.number_input("Perda / Recorte de Chapa (%)", 0.0, 40.0, 15.0, 1.0, key="num_perda_marm")

            cols_q, rows_q, resumo_p, tot_q = mmarm.montar_dados_quadro_marmoraria(
                ativos, agrupar_iguais=agrup_m, incluir_obs=obs_m, perda_pct=perda_m
            )
            st.markdown("#### 📋 Quadro Executivo de Marmoraria")
            df_qm = pd.DataFrame(rows_q, columns=cols_q)
            st.dataframe(df_qm, use_container_width=True, hide_index=True)

            st.markdown("#### 📊 Resumo Quantitativo de Chapas por Pedra (Orçamento)")
            df_rp = pd.DataFrame(resumo_p)
            st.dataframe(df_rp, use_container_width=True, hide_index=True)

            dc1, dc2 = st.columns(2)
            dc1.download_button(
                "⬇️ Baixar Quadro de Marmoraria (.CSV)",
                data=df_qm.to_csv(index=False, sep=";").encode("utf-8-sig"),
                file_name="QUADRO_EXECUTIVO_MARMORARIA.csv",
                mime="text/csv",
                use_container_width=True,
            )
            dc2.download_button(
                "⬇️ Baixar Quantitativo de Chapas por Pedra (.CSV)",
                data=df_rp.to_csv(index=False, sep=";").encode("utf-8-sig"),
                file_name="QUANTITATIVO_CHAPAS_MARMORARIA.csv",
                mime="text/csv",
                use_container_width=True,
            )

    # ==========================================================================
    # SUB-ABA 4: PRANCHA EXECUTIVA DXF 1:1 PARA MARMORISTA + GALERIA SVG
    # ==========================================================================
    with sub_prancha:
        ativos = [p for p in dados["marmoraria"] if p.get("ativo", True)]
        if not ativos:
            st.info("Nenhuma peça ativa de marmoraria para exportar.")
            return

        cp1, cp2, cp3, cp4 = st.columns([0.9, 0.9, 1.0, 1.4])
        cols_dxf = cp1.number_input("Colunas na prancha DXF", 1, 5, 2, 1, key="num_cols_dxf_marm")
        esc_dxf = cp2.number_input("Escala DXF (1.0 = 1:1)", 0.5, 5.0, 1.0, 0.25, key="num_esc_dxf_marm")
        inc_q_dxf = cp3.checkbox("Incluir Quadro no DXF", value=True, key="chk_q_dxf_marm")
        bytes_dxf = mmarm.exportar_detalhes_marmoraria_dxf(
            ativos,
            colunas=int(cols_dxf),
            escala=float(esc_dxf),
            incluir_quadro=inc_q_dxf,
            agrupar_iguais=bool(st.session_state.get("chk_agrup_marm", False)),
            incluir_obs=True,
            perda_pct=float(st.session_state.get("num_perda_marm", 15.0)),
        )
        cp4.download_button(
            f"⬇️ Baixar Prancha Marmorista (.DXF 1:1 — {len(ativos)} peças)",
            data=bytes_dxf,
            file_name="DETALHAMENTO_MARMORARIA_EXECUTIVO.dxf",
            mime="application/dxf",
            type="primary",
            use_container_width=True,
        )

        st.divider()
        tema_esc = st.toggle("Fundo Escuro nas Prévias", value=True, key="tog_tema_svg_marm")
        cols_g = st.columns(2)
        for i_g, p_g in enumerate(ativos):
            svg_g = mmarm.gerar_svg_peca_marmoraria(p_g, largura_px=540, altura_px=325, tema_escuro=tema_esc)
            with cols_g[i_g % 2]:
                components.html(f"<div style='text-align:center;'>{svg_g}</div>", height=336)
