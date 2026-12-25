import copy
import re
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components


def _prox_num_movel(moveis: list[dict]) -> int:
    nums = []
    for m in moveis or []:
        r = re.match(r"^M(\d+)$", str(m.get("id", "")), flags=re.I)
        if r:
            nums.append(int(r.group(1)))
    return max(nums + [0]) + 1


def renderizar_aba_moveis(dados: dict, cfg: dict, mmov_mod, mp2d_mod, limpar_cache_fn=None) -> None:
    st.subheader("🪑 Móveis, Marcenaria Modular & Detalhamento Executivo (Marceneiro)")
    st.caption(
        "Configure **módulo a módulo** (larguras simétricas ou assimétricas, nichos abertos, portas, prateleiras, gaveteiros, cores, materiais e espessura da chapa), "
        "posicione com **magnetismo em paredes, cantos e outros móveis**, e gere o **Quadro Executivo + Prancha DXF 1:1 (Vistas Frontais e Laterais cotadas)**."
    )

    dados.setdefault("moveis", [])
    for i_m, m_it in enumerate(dados["moveis"], start=1):
        mmov_mod.normalizar_movel_dict(m_it, idx=i_m)

    nomes_amb = [a["nome"] for a in dados.get("ambientes", [])]
    mapa_amb = {a["nome"]: a for a in dados.get("ambientes", [])}

    sub_criar, sub_mod, sub_pos, sub_quadro = st.tabs(
        [
            "➕ 1. Criar Móveis & Presets (Cozinha / Banheiro)",
            "🧩 2. Módulos Individuais, Materiais, Cores & Chapa",
            "🧲 3. Planta 2D Magnética & Precisão X/Y/Z",
            "📋 4. Quadro Executivo & Prancha DXF Marceneiro",
        ]
    )

    # ==========================================================================
    # SUB-ABA 1: CRIAR MÓVEIS & PRESETS RÁPIDOS (INCLUINDO PAR AÉREO COZINHA)
    # ==========================================================================
    with sub_criar:
        col_c1, col_c2 = st.columns([1.25, 1.0])

        with col_c1:
            st.markdown("#### ➕ Criar Novo Móvel Paramétrico")
            cm1, cm2 = st.columns(2)
            cat_novo = cm1.selectbox("Categoria / Preset", mmov_mod.OPCOES_CATEGORIA_MOVEL, key="sel_cat_novo_mov")
            amb_novo = cm2.selectbox("Ambiente", ["(Livre)"] + nomes_amb, key="sel_amb_novo_mov")
            encosto_novo = st.selectbox(
                "Posição Inicial no Ambiente",
                [
                    "Parede Norte (+Y) — frente p/ Sul",
                    "Parede Sul (-Y) — frente p/ Norte",
                    "Parede Leste (+X) — frente p/ Oeste",
                    "Parede Oeste (-X) — frente p/ Leste",
                    "Centro do Ambiente",
                ],
                key="sel_encosto_novo_mov",
            )

            p_ref = mmov_mod.PRESETS_CATEGORIA[cat_novo]
            cn1, cn2, cn3, cn4, cn5 = st.columns([1.5, 0.85, 0.85, 0.85, 0.85])
            nome_novo = cn1.text_input("Nome do Móvel", value=cat_novo.split("/")[0].split("(")[0].strip(), key="txt_nome_novo_mov")
            larg_n = cn2.number_input("Larg. (m)", 0.25, 10.0, float(p_ref["largura"]), 0.05, key=f"num_larg_{cat_novo}")
            prof_n = cn3.number_input("Prof. (m)", 0.05, 3.0, float(p_ref["profundidade"]), 0.02, key=f"num_prof_{cat_novo}")
            alt_n = cn4.number_input("Alt. (m)", 0.20, 3.5, float(p_ref["altura"]), 0.05, key=f"num_alt_{cat_novo}")
            z_base_n = cn5.number_input("Base Z (m)", 0.00, 3.5, float(p_ref["z_base"]), 0.05, key=f"num_zb_{cat_novo}")

            if st.button("➕ Adicionar Móvel ao Projeto", type="primary", use_container_width=True, key="btn_add_mov_pad"):
                prox_n = _prox_num_movel(dados["moveis"])
                amb_sel_str = "" if amb_novo == "(Livre)" else amb_novo
                z_piso_a = float(mapa_amb[amb_sel_str]["nivel_piso"]) if amb_sel_str in mapa_amb else float(cfg.get("nivel_piso_base", 0.0))

                if amb_sel_str in mapa_amb:
                    cx_ini = float(mapa_amb[amb_sel_str]["cx"])
                    cy_ini = float(mapa_amb[amb_sel_str]["cy"])
                else:
                    bx0, by0, bx1, by1 = dados.get("bounds_gerais", [0.0, 0.0, 8.0, 6.0])
                    cx_ini, cy_ini = 0.5 * (bx0 + bx1), 0.5 * (by0 + by1)

                novo_m = mmov_mod.criar_movel_padrao(
                    categoria=cat_novo,
                    idx=prox_n,
                    cx=cx_ini,
                    cy=cy_ini,
                    ambiente=amb_sel_str,
                    rotacao_graus=0.0,
                    z_piso_ambiente=0.0,
                )
                novo_m["nome"] = nome_novo.strip() or novo_m["nome"]
                novo_m["largura"] = round(float(larg_n), 4)
                novo_m["profundidade"] = round(float(prof_n), 4)
                novo_m["altura"] = round(float(alt_n), 4)
                novo_m["z_base"] = round(z_piso_a + float(z_base_n), 4)
                mmov_mod.normalizar_movel_dict(novo_m, idx=prox_n)

                if amb_sel_str in mapa_amb and encosto_novo != "Centro do Ambiente":
                    mmov_mod.alinhar_movel_parede_ambiente(novo_m, mapa_amb[amb_sel_str], encosto_novo)

                dados["moveis"].append(novo_m)
                st.session_state["versao_editor_mov"] = st.session_state.get("versao_editor_mov", 0) + 1
                st.session_state["sel_mov_editar_id"] = novo_m["id"]
                if callable(limpar_cache_fn):
                    limpar_cache_fn()
                st.toast(f"{novo_m['id']} ({novo_m['nome']}) adicionado!", icon="🪑")
                st.rerun()

        with col_c2:
            st.markdown("#### 🍳 Preset Rápido — Par Aéreo Duplo de Cozinha (38cm + 50cm)")
            st.caption("Cria os 2 módulos empilhados acima da bancada, já colados na parede pelo fundo, todos editáveis depois.")
            coz_amb = st.selectbox("Ambiente da Cozinha", ["(Livre)"] + nomes_amb, key="sel_amb_coz_duplo")
            coz_par = st.selectbox(
                "Parede de Encosto",
                ["Parede Norte (+Y)", "Parede Sul (-Y)", "Parede Leste (+X)", "Parede Oeste (-X)"],
                key="sel_par_coz_duplo",
            )
            kd1, kd2, kd3 = st.columns(3)
            larg_coz = kd1.number_input("Largura (m)", 0.60, 6.00, 1.80, 0.05, key="coz_larg_d")
            alt_banc = kd2.number_input("Alt. Bancada (m)", 0.70, 1.15, 0.90, 0.02, key="coz_hbanc_d")
            vao_banc = kd3.number_input("Vão Acima (m)", 0.40, 0.90, 0.60, 0.02, key="coz_vao_d")

            kp1, kp2, kp3, kp4 = st.columns(4)
            p_inf = kp1.number_input("Prof. Inf (m)", 0.25, 0.60, 0.38, 0.02, key="coz_pinf_d")
            h_inf = kp2.number_input("Alt. Inf (m)", 0.30, 1.20, 0.60, 0.05, key="coz_hinf_d")
            p_sup = kp3.number_input("Prof. Sup (m)", 0.30, 0.75, 0.50, 0.02, key="coz_psup_d")
            h_sup = kp4.number_input("Alt. Sup (m)", 0.30, 1.00, 0.55, 0.05, key="coz_hsup_d")

            if st.button("🍳 Criar Par Aéreo Duplo (38cm + 50cm)", use_container_width=True, key="btn_criar_par_coz"):
                n1 = _prox_num_movel(dados["moveis"])
                amb_s = "" if coz_amb == "(Livre)" else coz_amb
                z_p0 = float(mapa_amb[amb_s]["nivel_piso"]) if amb_s in mapa_amb else float(cfg.get("nivel_piso_base", 0.0))
                bx0, by0, bx1, by1 = dados.get("bounds_gerais", [0.0, 0.0, 8.0, 6.0])
                cx0 = float(mapa_amb[amb_s]["cx"]) if amb_s in mapa_amb else 0.5 * (bx0 + bx1)
                cy0 = float(mapa_amb[amb_s]["cy"]) if amb_s in mapa_amb else 0.5 * (by0 + by1)

                m_inf = mmov_mod.criar_movel_padrao("Armário Aéreo Cozinha Inferior (38 cm)", idx=n1, cx=cx0, cy=cy0, ambiente=amb_s)
                m_inf["nome"] = f"Aéreo Cozinha Inf. {n1:02d}"
                m_inf["largura"] = round(float(larg_coz), 4)
                m_inf["profundidade"] = round(float(p_inf), 4)
                m_inf["altura"] = round(float(h_inf), 4)
                m_inf["z_base"] = round(z_p0 + float(alt_banc) + float(vao_banc), 4)
                mmov_mod.normalizar_movel_dict(m_inf, idx=n1)
                if amb_s in mapa_amb:
                    mmov_mod.alinhar_movel_parede_ambiente(m_inf, mapa_amb[amb_s], coz_par)

                m_sup = mmov_mod.criar_movel_padrao("Armário Aéreo Cozinha Superior (50 cm)", idx=n1 + 1, cx=cx0, cy=cy0, ambiente=amb_s)
                m_sup["nome"] = f"Aéreo Cozinha Sup. {n1 + 1:02d}"
                m_sup["largura"] = round(float(larg_coz), 4)
                m_sup["profundidade"] = round(float(p_sup), 4)
                m_sup["altura"] = round(float(h_sup), 4)
                mmov_mod.colar_movel_em_movel(m_sup, m_inf, "Acima (Empilhar em Z)")

                dados["moveis"].extend([m_inf, m_sup])
                st.session_state["versao_editor_mov"] = st.session_state.get("versao_editor_mov", 0) + 1
                st.session_state["sel_mov_editar_id"] = m_inf["id"]
                if callable(limpar_cache_fn):
                    limpar_cache_fn()
                st.toast(f"Par criado: {m_inf['id']} (Z={m_inf['z_base']:.2f}m, P={p_inf:.2f}m) + {m_sup['id']} (Z={m_sup['z_base']:.2f}m, P={p_sup:.2f}m)!", icon="🍳")
                st.rerun()

        if dados["moveis"]:
            st.divider()
            st.markdown("#### 📦 Móveis Cadastrados no Projeto (Resumo & Ações Rápidas)")
            df_res = pd.DataFrame(
                [
                    {
                        "ativo": bool(m["ativo"]),
                        "id": m["id"],
                        "nome": m["nome"],
                        "ambiente": m["ambiente"],
                        "largura": m["largura"],
                        "profundidade": m["profundidade"],
                        "altura": m["altura"],
                        "z_base": m["z_base"],
                        "esp_chapa_mm": int(round(m["esp_chapa"] * 1000)),
                        "qtd_modulos": len(mmov_mod.obter_modulos_efetivos(m)),
                    }
                    for m in dados["moveis"]
                ]
            )
            ed_res = st.data_editor(
                df_res,
                use_container_width=True,
                hide_index=True,
                key=f"ed_resumo_mov_v{st.session_state.get('versao_editor_mov', 0)}",
                column_config={
                    "ativo": st.column_config.CheckboxColumn("Ativo"),
                    "id": st.column_config.TextColumn("ID", disabled=True),
                    "nome": st.column_config.TextColumn("Nome"),
                    "ambiente": st.column_config.SelectboxColumn("Ambiente", options=[""] + nomes_amb),
                    "largura": st.column_config.NumberColumn("Larg. (m)", min_value=0.25, max_value=12.0, step=0.05, format="%.2f"),
                    "profundidade": st.column_config.NumberColumn("Prof. (m)", min_value=0.04, max_value=4.0, step=0.02, format="%.2f"),
                    "altura": st.column_config.NumberColumn("Alt. (m)", min_value=0.20, max_value=4.5, step=0.05, format="%.2f"),
                    "z_base": st.column_config.NumberColumn("Base Z (m)", min_value=-2.0, max_value=5.0, step=0.05, format="%.2f"),
                    "esp_chapa_mm": st.column_config.SelectboxColumn("Chapa (mm)", options=mmov_mod.OPCOES_ESPESSURA_CHAPA_MM),
                    "qtd_modulos": st.column_config.NumberColumn("Mód.", disabled=True),
                },
            )
            for i, row in ed_res.iterrows():
                mi = dados["moveis"][i]
                mi["ativo"] = bool(row["ativo"])
                mi["nome"] = str(row["nome"]).strip() or mi["id"]
                mi["ambiente"] = str(row["ambiente"] or "")
                mi["largura"] = round(float(row["largura"]), 4)
                mi["profundidade"] = round(float(row["profundidade"]), 4)
                mi["altura"] = round(float(row["altura"]), 4)
                mi["z_base"] = round(float(row["z_base"]), 4)
                mi["esp_chapa"] = round(float(row["esp_chapa_mm"]) / 1000.0, 4)
                mmov_mod.normalizar_movel_dict(mi, idx=i + 1)

            ca1, ca2, ca3 = st.columns([1.4, 1.0, 1.0])
            id_acao = ca1.selectbox(
                "Ação em móvel:",
                [m["id"] for m in dados["moveis"]],
                format_func=lambda mid: next((f"{x['id']} — {x['nome']}" for x in dados["moveis"] if x["id"] == mid), mid),
                key="sel_acao_rapida_mov",
            )
            if ca2.button("📋 Duplicar (Colado à Direita)", use_container_width=True, key="btn_dup_colado_mov"):
                orig = next(x for x in dados["moveis"] if x["id"] == id_acao)
                copia = copy.deepcopy(orig)
                prox_n = _prox_num_movel(dados["moveis"])
                copia["id"] = f"M{prox_n:02d}"
                copia["nome"] = f"{orig['nome'][:28]} (Cópia)"
                mmov_mod.colar_movel_em_movel(copia, orig, "À Direita (Sequência)")
                dados["moveis"].append(copia)
                st.session_state["versao_editor_mov"] = st.session_state.get("versao_editor_mov", 0) + 1
                if callable(limpar_cache_fn):
                    limpar_cache_fn()
                st.toast(f"{copia['id']} criado exatamente colado à direita de {orig['id']}!", icon="📋")
                st.rerun()

            if ca3.button("🗑️ Remover Móvel", use_container_width=True, key="btn_rem_mov_sel"):
                dados["moveis"] = [x for x in dados["moveis"] if x["id"] != id_acao]
                st.session_state["versao_editor_mov"] = st.session_state.get("versao_editor_mov", 0) + 1
                if callable(limpar_cache_fn):
                    limpar_cache_fn()
                st.rerun()

    # ==========================================================================
    # SUB-ABA 2: EDITOR DETALHADO MÓDULO-A-MÓDULO + MATERIAIS, CORES & CHAPA
    # ==========================================================================
    with sub_mod:
        if not dados["moveis"]:
            st.info("Crie primeiro ao menos um móvel na aba **➕ 1. Criar Móveis & Presets**.")
        else:
            ids_m = [m["id"] for m in dados["moveis"]]
            idx_def = ids_m.index(st.session_state.get("sel_mov_editar_id")) if st.session_state.get("sel_mov_editar_id") in ids_m else 0
            mov_sel_id = st.selectbox(
                "Selecione o móvel para configurar módulos, portas, prateleiras, gavetas, materiais e cores:",
                ids_m,
                index=idx_def,
                format_func=lambda mid: next((f"{x['id']} — {x['nome']} ({x['ambiente'] or 'Geral'} | {x['largura']:.2f}×{x['profundidade']:.2f}×{x['altura']:.2f}m)" for x in dados["moveis"] if x["id"] == mid), mid),
                key="sel_mov_editor_detalhado",
            )
            st.session_state["sel_mov_editar_id"] = mov_sel_id
            m_ed = next(x for x in dados["moveis"] if x["id"] == mov_sel_id)
            vm = st.session_state.get("versao_editor_mov", 0)

            col_cfg_m, col_prev_m = st.columns([1.35, 1.0])
            with col_cfg_m:
                st.markdown("##### 🎨 Materiais, Cores, Ferragens e Espessura da Madeira")
                mc1, mc2, mc3 = st.columns(3)
                op_mc = list(dict.fromkeys(mmov_mod.OPCOES_MATERIAL_CAIXA + [m_ed["material_caixa"], m_ed["material_frente"]]))
                op_cor = list(dict.fromkeys(mmov_mod.OPCOES_COR_ACABAMENTO + [m_ed["cor_caixa"], m_ed["cor_frente"]]))
                op_mt = list(dict.fromkeys(mmov_mod.OPCOES_MATERIAL_TAMPO + [m_ed["material_tampo"]]))
                op_px = list(dict.fromkeys(mmov_mod.OPCOES_PUXADOR + [m_ed["puxador"]]))

                m_ed["material_caixa"] = mc1.selectbox("Material Caixa", op_mc, index=op_mc.index(m_ed["material_caixa"]), key=f"mc_{mov_sel_id}_{vm}")
                m_ed["cor_caixa"] = mc2.selectbox("Cor / Acab. Caixa", op_cor, index=op_cor.index(m_ed["cor_caixa"]), key=f"cc_{mov_sel_id}_{vm}")
                chapa_atual_mm = int(round(m_ed["esp_chapa"] * 1000))
                m_ed["esp_chapa"] = round(
                    mc3.number_input("Espessura Madeira (mm)", 12, 60, chapa_atual_mm, 1, key=f"esp_{mov_sel_id}_{vm}") / 1000.0,
                    4,
                )

                mf1, mf2, mf3 = st.columns(3)
                m_ed["material_frente"] = mf1.selectbox("Material Portas/Frentes", op_mc, index=op_mc.index(m_ed["material_frente"]), key=f"mf_{mov_sel_id}_{vm}")
                m_ed["cor_frente"] = mf2.selectbox("Cor Portas/Frentes", op_cor, index=op_cor.index(m_ed["cor_frente"]), key=f"cf_{mov_sel_id}_{vm}")
                m_ed["puxador"] = mf3.selectbox("Puxador / Abertura", op_px, index=op_px.index(m_ed["puxador"]), key=f"px_{mov_sel_id}_{vm}")

                mt1, mt2, mt3, mt4 = st.columns([1.2, 1.0, 0.75, 0.75])
                m_ed["material_tampo"] = mt1.selectbox("Tampo / Bancada", op_mt, index=op_mt.index(m_ed["material_tampo"]), key=f"mt_{mov_sel_id}_{vm}")
                m_ed["cor_tampo"] = mt2.text_input("Cor / Acab. Tampo", value=m_ed["cor_tampo"], key=f"ct_{mov_sel_id}_{vm}")
                m_ed["esp_tampo"] = round(
                    mt3.number_input("Esp. Tampo (mm)", 0, 120, int(round(m_ed["esp_tampo"] * 1000)), 5, key=f"et_{mov_sel_id}_{vm}") / 1000.0,
                    4,
                )
                m_ed["alt_rodape"] = round(
                    mt4.number_input("Rodapé (cm)", 0, 35, int(round(m_ed["alt_rodape"] * 100)), 1, key=f"rd_{mov_sel_id}_{vm}") / 100.0,
                    4,
                )
                m_ed["obs_manual"] = st.text_input(
                    "Observações p/ Marceneiro (corrediças telescópicas, amortecedor, recorte de cuba/sifão, fita de borda...):",
                    value=m_ed.get("obs_manual", ""),
                    key=f"obs_{mov_sel_id}_{vm}",
                )

            with col_prev_m:
                st.markdown("##### 📐 Prévia ao Vivo (Vista Frontal + Corte Lateral)")
                ver_int_ed = st.checkbox("Mostrar interno tracejado na frontal", value=True, key="chk_int_live_mov")
                svg_live = mmov_mod.gerar_svg_movel(m_ed, mostrar_interno_tracejado=ver_int_ed, largura_px=470, altura_px=300, tema_escuro=True, incluir_lateral=True)
                components.html(f"<div style='text-align:center;'>{svg_live}</div>", height=312)

            st.divider()
            st.markdown("##### 🧩 Módulos Individuais (Simétricos ou Assimétricos — Da Esquerda para a Direita)")
            st.caption(
                "Ajuste livremente a **largura de cada módulo**, escolha se é **Gaveteiro**, **Nicho Aberto** ou **Portas**, "
                "defina quantas portas, prateleiras e gavetas cada módulo tem, e opcionalmente informe larguras assimétricas das portas dentro do módulo (ex.: `0.45, 0.35`)."
            )

            mods_at = copy.deepcopy(mmov_mod.obter_modulos_efetivos(m_ed))
            if not m_ed.get("modulos_custom"):
                m_ed["modulos_custom"] = mods_at

            bm1, bm2, bm3, bm4, bm5 = st.columns(5)
            if bm1.button("➕ Adicionar Módulo", use_container_width=True, key=f"add_md_{mov_sel_id}"):
                m_ed["modulos_custom"].append(mmov_mod._normalizar_modulo_item({"largura_m": 0.50, "tipo": "Portas de Abrir", "qtd_portas": 1, "qtd_prateleiras": 1}))
                m_ed["largura"] = round(sum(x["largura_m"] for x in m_ed["modulos_custom"]), 4)
                m_ed["qtd_modulos"] = len(m_ed["modulos_custom"])
                st.session_state["versao_editor_mov"] = vm + 1
                st.rerun()

            if bm2.button("🗑️ Remover Último", use_container_width=True, disabled=len(m_ed["modulos_custom"]) <= 1, key=f"rem_md_{mov_sel_id}"):
                m_ed["modulos_custom"].pop()
                m_ed["largura"] = round(sum(x["largura_m"] for x in m_ed["modulos_custom"]), 4)
                m_ed["qtd_modulos"] = len(m_ed["modulos_custom"])
                st.session_state["versao_editor_mov"] = vm + 1
                st.rerun()

            if bm3.button("⚖️ Simétrico (Igualar)", use_container_width=True, key=f"eq_md_{mov_sel_id}"):
                n_m = len(m_ed["modulos_custom"])
                w_eq = round(m_ed["largura"] / float(n_m), 4)
                for x in m_ed["modulos_custom"]:
                    x["largura_m"] = w_eq
                st.session_state["versao_editor_mov"] = vm + 1
                st.rerun()

            if bm4.button("↔️ Inverter (Esq ↔ Dir)", use_container_width=True, key=f"inv_md_{mov_sel_id}"):
                m_ed["modulos_custom"].reverse()
                st.session_state["versao_editor_mov"] = vm + 1
                st.rerun()

            if bm5.button("🛁 Preset Banheiro", use_container_width=True, help="Gaveteiro à esquerda (35%) + 2 Portas + 1 Prateleira à direita (65%)", key=f"banh_md_{mov_sel_id}"):
                w_gav = round(max(0.32, m_ed["largura"] * 0.35), 3)
                w_por = round(max(0.45, m_ed["largura"] - w_gav), 3)
                m_ed["modulos_custom"] = [
                    mmov_mod._normalizar_modulo_item({"largura_m": w_gav, "tipo": "Gaveteiro", "qtd_portas": 0, "qtd_gavetas": 3, "obs_modulo": "Gaveteiro lateral"}),
                    mmov_mod._normalizar_modulo_item({"largura_m": w_por, "tipo": "Portas de Abrir", "qtd_portas": 2, "qtd_prateleiras": 1, "obs_modulo": "2 portas + 1 prateleira"}),
                ]
                m_ed["largura"] = round(w_gav + w_por, 4)
                m_ed["qtd_modulos"] = 2
                st.session_state["versao_editor_mov"] = vm + 1
                st.rerun()

            df_mods = pd.DataFrame(
                [
                    {
                        "modulo": f"Módulo {i + 1}",
                        "largura_m": float(md["largura_m"]),
                        "tipo": md["tipo"],
                        "nicho_aberto": bool(md["nicho_aberto"]),
                        "qtd_portas": int(md["qtd_portas"]),
                        "larguras_portas_str": md.get("larguras_portas_str", ""),
                        "qtd_prateleiras": int(md["qtd_prateleiras"]),
                        "qtd_gavetas": int(md["qtd_gavetas"]),
                        "tem_cabideiro": bool(md["tem_cabideiro"]),
                        "tem_maleiro": bool(md["tem_maleiro"]),
                        "obs_modulo": md.get("obs_modulo", ""),
                    }
                    for i, md in enumerate(m_ed["modulos_custom"])
                ]
            )
            ed_mods = st.data_editor(
                df_mods,
                use_container_width=True,
                hide_index=True,
                key=f"ed_modulos_{mov_sel_id}_v{vm}",
                column_config={
                    "modulo": st.column_config.TextColumn("Posição", disabled=True),
                    "largura_m": st.column_config.NumberColumn("Largura (m)", min_value=0.15, max_value=5.0, step=0.01, format="%.3f"),
                    "tipo": st.column_config.SelectboxColumn("Tipo do Módulo", options=mmov_mod.OPCOES_TIPO_MODULO),
                    "nicho_aberto": st.column_config.CheckboxColumn("Nicho Aberto?"),
                    "qtd_portas": st.column_config.NumberColumn("Portas", min_value=0, max_value=6, step=1),
                    "larguras_portas_str": st.column_config.TextColumn("Larg. Portas (ex: 0.45, 0.35)"),
                    "qtd_prateleiras": st.column_config.NumberColumn("Prat.", min_value=0, max_value=12, step=1),
                    "qtd_gavetas": st.column_config.NumberColumn("Gav.", min_value=0, max_value=12, step=1),
                    "tem_cabideiro": st.column_config.CheckboxColumn("Cabid."),
                    "tem_maleiro": st.column_config.CheckboxColumn("Maleiro"),
                    "obs_modulo": st.column_config.TextColumn("Obs. do Módulo"),
                },
            )
            nova_lista_m = []
            for _, rmd in ed_mods.iterrows():
                nova_lista_m.append(
                    mmov_mod._normalizar_modulo_item(
                        {
                            "largura_m": float(rmd["largura_m"]),
                            "tipo": str(rmd["tipo"]),
                            "nicho_aberto": bool(rmd["nicho_aberto"]),
                            "qtd_portas": int(rmd["qtd_portas"]),
                            "larguras_portas_str": str(rmd["larguras_portas_str"] or ""),
                            "qtd_prateleiras": int(rmd["qtd_prateleiras"]),
                            "qtd_gavetas": int(rmd["qtd_gavetas"]),
                            "tem_cabideiro": bool(rmd["tem_cabideiro"]),
                            "tem_maleiro": bool(rmd["tem_maleiro"]),
                            "obs_modulo": str(rmd["obs_modulo"] or ""),
                        }
                    )
                )
            m_ed["modulos_custom"] = nova_lista_m
            soma_m = round(sum(x["largura_m"] for x in nova_lista_m), 4)
            if abs(soma_m - m_ed["largura"]) > 0.002:
                m_ed["largura"] = soma_m
            m_ed["qtd_modulos"] = len(nova_lista_m)
            mmov_mod.normalizar_movel_dict(m_ed)
            st.caption(f"📏 Soma exata dos módulos: **`{soma_m:.3f} m`** (largura total sincronizada automaticamente).")

    # ==========================================================================
    # SUB-ABA 3: PLANTA 2D MAGNÉTICA + POSICIONAMENTO DE PRECISÃO X / Y / Z
    # ==========================================================================
    with sub_pos:
        if not dados["moveis"]:
            st.info("Crie ao menos um móvel para posicioná-lo na planta 2D magnética.")
        else:
            col_p2d, col_prec = st.columns([1.45, 1.0])
            with col_p2d:
                st.markdown("#### 🧲 Planta 2D Interativa (Magnetismo em Paredes, Cantos & Móveis)")
                mp2d_mod.renderizar_planta_moveis_2d(dados)

            with col_prec:
                st.markdown("#### 🎯 Ajuste Exato (X, Y, Z) e Colagem de Precisão")
                ids_m_p = [m["id"] for m in dados["moveis"]]
                mov_p_id = st.selectbox(
                    "Móvel para alinhamento de precisão:",
                    ids_m_p,
                    format_func=lambda mid: next((f"{x['id']} — {x['nome']}" for x in dados["moveis"] if x["id"] == mid), mid),
                    key="sel_mov_precisao",
                )
                mp = next(x for x in dados["moveis"] if x["id"] == mov_p_id)
                vp = st.session_state.get("versao_editor_mov", 0)

                cx_n = st.number_input("Posição Exata X (m)", value=float(mp["cx"]), step=0.01, format="%.4f", key=f"px_{mov_p_id}_{vp}")
                cy_n = st.number_input("Posição Exata Y (m)", value=float(mp["cy"]), step=0.01, format="%.4f", key=f"py_{mov_p_id}_{vp}")
                cz_n = st.number_input("Altura Base Z (m)", value=float(mp["z_base"]), step=0.01, format="%.4f", key=f"pz_{mov_p_id}_{vp}")
                rot_n = st.number_input("Rotação (°)", value=float(mp["rotacao_graus"]), step=90.0, format="%.1f", key=f"pr_{mov_p_id}_{vp}")
                if st.button("💾 Aplicar Coordenadas X / Y / Z", type="primary", use_container_width=True, key=f"btn_xyz_{mov_p_id}"):
                    mp["cx"] = round(float(cx_n), 4)
                    mp["cy"] = round(float(cy_n), 4)
                    mp["z_base"] = round(float(cz_n), 4)
                    mp["rotacao_graus"] = round(float(rot_n) % 360.0, 1)
                    st.session_state["versao_editor_mov"] = vp + 1
                    if callable(limpar_cache_fn):
                        limpar_cache_fn()
                    st.toast(f"{mp['id']} movido para X={mp['cx']:.3f}, Y={mp['cy']:.3f}, Z={mp['z_base']:.3f}!", icon="🎯")
                    st.rerun()

                st.divider()
                st.markdown("**🧱 Encostar Exatamente em Parede ou Canto:**")
                if nomes_amb:
                    idx_a_p = nomes_amb.index(mp["ambiente"]) if mp["ambiente"] in nomes_amb else 0
                    amb_enc = st.selectbox("Ambiente alvo:", nomes_amb, index=idx_a_p, key="sel_amb_encoste")
                    folga_enc = st.number_input("Folga da parede (mm)", 0, 100, 0, 5, key="num_folga_enc") / 1000.0
                    ew1, ew2 = st.columns(2)
                    par_alvo = ew1.selectbox("Parede:", ["Parede Norte", "Parede Sul", "Parede Leste", "Parede Oeste"], key="sel_par_enc")
                    if ew2.button("🧲 Colar na Parede", use_container_width=True, key="btn_colar_par"):
                        mmov_mod.alinhar_movel_parede_ambiente(mp, mapa_amb[amb_enc], par_alvo, folga_m=folga_enc, manter_eixo_paralelo=True)
                        st.session_state["versao_editor_mov"] = vp + 1
                        if callable(limpar_cache_fn):
                            limpar_cache_fn()
                        st.rerun()

                    ec1, ec2 = st.columns(2)
                    canto_alvo = ec1.selectbox("Canto:", ["Noroeste (NO)", "Nordeste (NE)", "Sudoeste (SO)", "Sudeste (SE)"], key="sel_canto_enc")
                    if ec2.button("🧲 Encostar no Canto", use_container_width=True, key="btn_colar_canto"):
                        mmov_mod.alinhar_movel_canto_ambiente(mp, mapa_amb[amb_enc], canto_alvo, folga_m=folga_enc)
                        st.session_state["versao_editor_mov"] = vp + 1
                        if callable(limpar_cache_fn):
                            limpar_cache_fn()
                        st.rerun()

                outros_m = [x for x in dados["moveis"] if x["id"] != mov_p_id]
                if outros_m:
                    st.divider()
                    st.markdown("**🧲 Colar em Outro Móvel (Sequência / Empilhar):**")
                    ref_id = st.selectbox(
                        "Móvel de referência:",
                        [x["id"] for x in outros_m],
                        format_func=lambda mid: next((f"{x['id']} — {x['nome']}" for x in outros_m if x["id"] == mid), mid),
                        key="sel_mov_ref_colar",
                    )
                    rel_colar = st.selectbox(
                        "Posição relativa:",
                        [
                            "À Direita (Sequência)",
                            "À Esquerda (Sequência)",
                            "Acima (Empilhar em Z)",
                            "Abaixo (Embaixo em Z)",
                            "Fundo-com-Fundo (Oposto)",
                        ],
                        key="sel_rel_colar_mov",
                    )
                    if st.button("🔗 Colar Móveis Exatamente", use_container_width=True, key="btn_colar_mov_mov"):
                        ref_obj = next(x for x in outros_m if x["id"] == ref_id)
                        mmov_mod.colar_movel_em_movel(mp, ref_obj, rel_colar, folga_m=0.0)
                        st.session_state["versao_editor_mov"] = vp + 1
                        if callable(limpar_cache_fn):
                            limpar_cache_fn()
                        st.toast(f"{mp['id']} colado em {ref_obj['id']} ({rel_colar})!", icon="🔗")
                        st.rerun()

    # ==========================================================================
    # SUB-ABA 4: QUADRO EXECUTIVO DE MARCENARIA + GALERIA + DXF PARA MARCENEIRO
    # ==========================================================================
    with sub_quadro:
        movs_ativos = [m for m in dados["moveis"] if m.get("ativo", True)]
        if not movs_ativos:
            st.info("Nenhum móvel ativo para gerar quadro e detalhamento.")
            return

        st.markdown("#### 📋 Quadro Executivo de Marcenaria (Padrão Projeto Executivo)")
        cq1, cq2, cq3, cq4 = st.columns(4)
        agrupar_m = cq1.checkbox("Agrupar móveis idênticos (QTD.)", value=False, key="chk_agrup_quadro_mov")
        inc_obs_m = cq2.checkbox("Incluir materiais, cores e modulação", value=True, key="chk_obs_quadro_mov")
        inc_int_dxf = cq3.checkbox("Modulação interna tracejada", value=True, key="chk_int_dxf_mov")
        inc_quadro_dxf = cq4.checkbox("Incluir Tabela no DXF", value=True, key="chk_tab_dxf_mov")

        cols_q, rows_q, tot_q = mmov_mod.montar_dados_quadro_moveis(movs_ativos, agrupar_iguais=agrupar_m, incluir_obs=inc_obs_m)
        df_qm = pd.DataFrame(rows_q, columns=cols_q)
        st.dataframe(df_qm, use_container_width=True, hide_index=True)

        cd1, cd2, cd3, cd4 = st.columns([0.9, 0.9, 1.4, 1.0])
        col_dxf_m = cd1.number_input("Colunas na prancha DXF", 1, 5, 2, 1, key="num_cols_dxf_mov")
        esc_dxf_m = cd2.number_input("Escala DXF (1.0 = 1:1)", 0.5, 5.0, 1.0, 0.25, key="num_esc_dxf_mov")
        bytes_dxf_marc = mmov_mod.exportar_detalhes_moveis_dxf(
            movs_ativos,
            incluir_interno_tracejado=inc_int_dxf,
            colunas=int(col_dxf_m),
            escala=float(esc_dxf_m),
            incluir_quadro=inc_quadro_dxf,
            agrupar_iguais=agrupar_m,
            incluir_obs=inc_obs_m,
            incluir_fundo_quadro=True,
        )
        cd3.download_button(
            f"⬇️ Baixar Prancha Marceneiro (.DXF 1:1 — {tot_q} móveis)",
            data=bytes_dxf_marc,
            file_name="DETALHAMENTO_MARCENARIA_EXECUTIVO.dxf",
            mime="application/dxf",
            type="primary",
            use_container_width=True,
        )
        cd4.download_button(
            "⬇️ Baixar Quadro (.CSV)",
            data=df_qm.to_csv(index=False, sep=";").encode("utf-8-sig"),
            file_name="QUADRO_DE_MARCENARIA.csv",
            mime="text/csv",
            use_container_width=True,
        )

        st.divider()
        st.markdown("#### 🖼️ Prévias Técnicas de Todos os Móveis (Vista Frontal + Corte Lateral)")
        cg1, cg2 = st.columns(2)
        ver_int_gal = cg1.toggle("Mostrar divisórias/prateleiras internas tracejadas", value=True, key="tog_int_gal_mov")
        tema_esc_gal = cg2.toggle("Fundo Escuro nas Prévias", value=True, key="tog_tema_gal_mov")

        cols_prev = st.columns(2)
        for i_g, m_g in enumerate(movs_ativos):
            svg_g = mmov_mod.gerar_svg_movel(
                m_g,
                mostrar_interno_tracejado=ver_int_gal,
                largura_px=470,
                altura_px=295,
                tema_escuro=tema_esc_gal,
                incluir_lateral=True,
            )
            with cols_prev[i_g % 2]:
                components.html(f"<div style='text-align:center;'>{svg_g}</div>", height=305)
