"""
Persistência Robusta da Identidade do Escritório (White-Label):
- Formulário com botão explícito "💾 Salvar Identidade do Escritório" (evita perda ao navegar ou recarregar);
- Salva automaticamente no projeto atual (`cfg['escritorio']` + sincronia com `cfg['caderno_a3']['carimbo']` + Auto-Save Neon/JSON);
- Salva também como Perfil Padrão Global no Neon (`__PERFIL_ESCRITORIO_WHITE_LABEL__`), carregado automaticamente
  ao abrir o sistema em qualquer sessão futura — além de permitir Exportar/Importar `.json` local.
"""

import base64
import json

CHAVE_PERFIL_NEON = "__PERFIL_ESCRITORIO_WHITE_LABEL__"

FASES_PROJETO_WL = [
    "Estudo Preliminar",
    "Anteprojeto",
    "Projeto Legal",
    "Projeto Executivo",
    "As Built",
]

_DEFAULTS_PADRAO_SISTEMA = {
    "Studio Arquitetura & Engenharia BIM",
    "Escritório de Arquitetura",
    "",
}


def _normalizar_hex(cor: str, fallback: str) -> str:
    s = str(cor or "").strip()
    if len(s) == 7 and s.startswith("#"):
        return s
    return fallback


def sincronizar_escritorio_para_carimbo(cfg_global: dict, ecfg_mod=None) -> dict:
    """Mantém `cfg_global['caderno_a3']['carimbo']` sincronizado com `cfg_global['escritorio']`."""
    esc = ecfg_mod.normalizar_cfg_escritorio(cfg_global) if (ecfg_mod is not None and hasattr(ecfg_mod, "normalizar_cfg_escritorio")) else cfg_global.setdefault("escritorio", {})
    car = cfg_global.setdefault("caderno_a3", {}).setdefault("carimbo", {})

    if esc.get("nome_escritorio"):
        car["escritorio"] = str(esc["nome_escritorio"])
    if esc.get("responsavel"):
        car["responsavel"] = str(esc["responsavel"])
    if esc.get("registro_cau"):
        car["registro_cau"] = str(esc["registro_cau"])
    if "email" in esc:
        car["email"] = str(esc.get("email") or "")
    if esc.get("cliente"):
        car["cliente"] = str(esc["cliente"])
    if esc.get("obra"):
        car["projeto"] = str(esc["obra"])
    if esc.get("endereco_obra"):
        car["obra_endereco"] = str(esc["endereco_obra"])
    if esc.get("fase_projeto"):
        car["fase"] = str(esc["fase_projeto"]).upper()
    if esc.get("revisao_atual"):
        car["revisao"] = str(esc["revisao_atual"])

    logo_val = esc.get("logo_b64") or esc.get("logo_base64") or ""
    if logo_val:
        car["logo_b64"] = str(logo_val)
    return esc


def aplicar_dict_white_label(cfg_global: dict, dados_wl: dict, ecfg_mod=None) -> dict:
    """Aplica um dicionário de identidade visual sobre `cfg_global['escritorio']` preservando aliases de chave."""
    esc = ecfg_mod.normalizar_cfg_escritorio(cfg_global) if (ecfg_mod is not None and hasattr(ecfg_mod, "normalizar_cfg_escritorio")) else cfg_global.setdefault("escritorio", {})
    if not isinstance(dados_wl, dict):
        return esc

    campos_texto = (
        "nome_escritorio", "responsavel", "registro_cau", "cliente",
        "obra", "endereco_obra", "telefone", "email", "fase_projeto", "revisao_atual",
    )
    for k in campos_texto:
        if k in dados_wl and dados_wl[k] is not None:
            esc[k] = str(dados_wl[k]).strip()

    # Compatibilidade para variações de chave de Site/Instagram
    site_val = dados_wl.get("site")
    if site_val is None:
        site_val = dados_wl.get("site_instagram")
    if site_val is None:
        site_val = dados_wl.get("instagram")
    if site_val is not None:
        s_str = str(site_val).strip()
        esc["site"] = s_str
        if "site_instagram" in esc:
            esc["site_instagram"] = s_str
        if "instagram" in esc:
            esc["instagram"] = s_str

    if dados_wl.get("cor_primaria"):
        esc["cor_primaria"] = _normalizar_hex(dados_wl["cor_primaria"], "#1e3a5f")
    if dados_wl.get("cor_destaque"):
        esc["cor_destaque"] = _normalizar_hex(dados_wl["cor_destaque"], "#0284c7")

    if "logo_b64" in dados_wl or "logo_base64" in dados_wl:
        lv = str(dados_wl.get("logo_b64") if "logo_b64" in dados_wl else dados_wl.get("logo_base64") or "")
        esc["logo_b64"] = lv
        if "logo_base64" in esc or lv:
            esc["logo_base64"] = lv

    sincronizar_escritorio_para_carimbo(cfg_global, ecfg_mod=ecfg_mod)
    return esc


def carregar_perfil_global_neon_uma_vez(session_state, cfg_global: dict, db_mod, ecfg_mod=None) -> bool:
    """
    Carrega automaticamente o perfil White-Label salvo no Neon na inicialização da sessão
    (caso `cfg_global['escritorio']` ainda esteja com os valores padrão de fábrica).
    """
    if session_state.get("_wl_neon_checked"):
        return False
    session_state["_wl_neon_checked"] = True
    if db_mod is None or not hasattr(db_mod, "db_disponivel") or not db_mod.db_disponivel():
        return False

    esc = ecfg_mod.normalizar_cfg_escritorio(cfg_global) if (ecfg_mod is not None and hasattr(ecfg_mod, "normalizar_cfg_escritorio")) else cfg_global.setdefault("escritorio", {})
    nome_atual = str(esc.get("nome_escritorio") or "").strip()
    if nome_atual not in _DEFAULTS_PADRAO_SISTEMA:
        return False

    try:
        pac = db_mod.carregar_projeto_neon(CHAVE_PERFIL_NEON)
        if isinstance(pac, dict):
            dados_wl = pac.get("escritorio") if isinstance(pac.get("escritorio"), dict) else pac
            if isinstance(dados_wl, dict) and dados_wl.get("nome_escritorio"):
                aplicar_dict_white_label(cfg_global, dados_wl, ecfg_mod=ecfg_mod)
                session_state["wl_widget_ver"] = int(session_state.get("wl_widget_ver", 0)) + 1
                return True
    except Exception:
        pass
    return False


def renderizar_sidebar_white_label_persistente(
    st_mod,
    cfg_global: dict,
    db_mod=None,
    ecfg_mod=None,
    pproj_mod=None,
) -> dict:
    """
    Substitui o painel White-Label sem botão de gravação por um formulário persistente com:
      - `st.form` (zero perda de texto ao mudar de campo);
      - Botão explícito "💾 Salvar Identidade do Escritório" com salvamento no projeto atual + Neon global;
      - Upload/remoção de logotipo + Exportar/Importar `.json` do perfil do escritório.
    """
    esc = ecfg_mod.normalizar_cfg_escritorio(cfg_global) if (ecfg_mod is not None and hasattr(ecfg_mod, "normalizar_cfg_escritorio")) else cfg_global.setdefault("escritorio", {})
    ver = int(st_mod.session_state.get("wl_widget_ver", 0))
    neon_ok = bool(db_mod is not None and hasattr(db_mod, "db_disponivel") and db_mod.db_disponivel())

    with st_mod.expander("🏢 Identidade do Escritório (White-Label)", expanded=False):
        with st_mod.form(key=f"form_white_label_v{ver}", clear_on_submit=False):
            nome_esc = st_mod.text_input("Nome do Escritório", value=str(esc.get("nome_escritorio") or ""), key=f"wl_nome_v{ver}")
            resp = st_mod.text_input("Responsável Técnico", value=str(esc.get("responsavel") or ""), key=f"wl_resp_v{ver}")
            cau = st_mod.text_input("Registro CAU / CREA", value=str(esc.get("registro_cau") or ""), key=f"wl_cau_v{ver}")
            cliente = st_mod.text_input("Nome do Cliente", value=str(esc.get("cliente") or ""), key=f"wl_cli_v{ver}")
            obra = st_mod.text_input("Título da Obra / Projeto", value=str(esc.get("obra") or ""), key=f"wl_obra_v{ver}")
            end_obra = st_mod.text_input("Endereço da Obra", value=str(esc.get("endereco_obra") or ""), key=f"wl_end_v{ver}")

            c_ct1, c_ct2 = st_mod.columns(2)
            tel = c_ct1.text_input("Telefone", value=str(esc.get("telefone") or ""), key=f"wl_tel_v{ver}")
            email = c_ct2.text_input("E-mail", value=str(esc.get("email") or ""), key=f"wl_mail_v{ver}")

            site_ini = str(esc.get("site") or esc.get("site_instagram") or esc.get("instagram") or "")
            site = st_mod.text_input("Site / Instagram", value=site_ini, key=f"wl_site_v{ver}")

            c_fr1, c_fr2 = st_mod.columns([1.3, 0.8])
            fase_at = str(esc.get("fase_projeto") or "Projeto Executivo")
            fases_opts = list(FASES_PROJETO_WL)
            if fase_at and fase_at not in fases_opts:
                fases_opts.insert(0, fase_at)
            fase = c_fr1.selectbox("Fase Atual", options=fases_opts, index=fases_opts.index(fase_at), key=f"wl_fase_v{ver}")
            rev = c_fr2.text_input("Revisão", value=str(esc.get("revisao_atual") or "R00"), key=f"wl_rev_v{ver}")

            c_cor1, c_cor2 = st_mod.columns(2)
            cor_pri = c_cor1.color_picker("Cor Primária (PDF/XLSX)", value=_normalizar_hex(esc.get("cor_primaria"), "#1e3a5f"), key=f"wl_cp_v{ver}")
            cor_dest = c_cor2.color_picker("Cor Destaque", value=_normalizar_hex(esc.get("cor_destaque"), "#0284c7"), key=f"wl_cd_v{ver}")

            up_logo = st_mod.file_uploader("Logotipo do Escritório (PNG / JPG)", type=["png", "jpg", "jpeg"], key=f"wl_logo_v{ver}")
            rem_logo = st_mod.checkbox("Remover logotipo atual", value=False, key=f"wl_remlogo_v{ver}") if (esc.get("logo_b64") or esc.get("logo_base64")) else False

            salvar_padrao_neon = st_mod.checkbox(
                "Salvar também como padrão global no Neon (próximas sessões)",
                value=True,
                disabled=not neon_ok,
                key=f"wl_save_global_v{ver}",
            )

            clicou_salvar = st_mod.form_submit_button("💾 Salvar Identidade do Escritório", type="primary", use_container_width=True)

        if clicou_salvar:
            novo_dict = {
                "nome_escritorio": nome_esc,
                "responsavel": resp,
                "registro_cau": cau,
                "cliente": cliente,
                "obra": obra,
                "endereco_obra": end_obra,
                "telefone": tel,
                "email": email,
                "site": site,
                "fase_projeto": fase,
                "revisao_atual": rev,
                "cor_primaria": cor_pri,
                "cor_destaque": cor_dest,
            }
            if rem_logo:
                novo_dict["logo_b64"] = ""
            elif up_logo is not None:
                novo_dict["logo_b64"] = base64.b64encode(up_logo.getvalue()).decode("ascii")

            aplicar_dict_white_label(cfg_global, novo_dict, ecfg_mod=ecfg_mod)

            msgs_ok = ["Sessão atual e carimbo PDF atualizados"]
            if neon_ok and salvar_padrao_neon:
                try:
                    ok_g, msg_g = db_mod.salvar_projeto_neon(
                        CHAVE_PERFIL_NEON,
                        {"tipo": "perfil_escritorio_white_label", "escritorio": dict(esc)},
                    )
                    if ok_g:
                        msgs_ok.append("salvo como padrão global no Neon")
                    else:
                        st_mod.warning(f"Neon (perfil global): {msg_g}")
                except Exception as exc_g:
                    st_mod.warning(f"Erro ao salvar perfil global no Neon: {exc_g}")

            # Se há um projeto aberto, grava imediatamente no projeto (Neon + .bim.json em memória)
            if pproj_mod is not None and st_mod.session_state.get("dados_planta") is not None:
                try:
                    res_as = pproj_mod.executar_autosave_pos_edicao(st_mod.session_state, db_mod)
                    if res_as and not res_as.get("erro_neon"):
                        msgs_ok.append("gravado no projeto ativo")
                except Exception:
                    pass

            st_mod.session_state["wl_widget_ver"] = ver + 1
            st_mod.session_state["_wl_ultima_msg"] = "✅ Identidade salva: " + " • ".join(msgs_ok) + "."
            st_mod.toast(st_mod.session_state["_wl_ultima_msg"], icon="🏢")
            st_mod.rerun()

        if st_mod.session_state.get("_wl_ultima_msg"):
            st_mod.success(st_mod.session_state["_wl_ultima_msg"])

        # Ações auxiliares: carregar perfil global do Neon + backup/restore JSON local
        ca1, ca2 = st_mod.columns(2)
        if neon_ok:
            if ca1.button("♻️ Carregar Padrão Neon", use_container_width=True, key="btn_wl_load_neon"):
                try:
                    pac = db_mod.carregar_projeto_neon(CHAVE_PERFIL_NEON)
                    dados_wl = pac.get("escritorio") if isinstance(pac, dict) and isinstance(pac.get("escritorio"), dict) else pac
                    if isinstance(dados_wl, dict) and dados_wl.get("nome_escritorio"):
                        aplicar_dict_white_label(cfg_global, dados_wl, ecfg_mod=ecfg_mod)
                        st_mod.session_state["wl_widget_ver"] = ver + 1
                        st_mod.session_state["_wl_ultima_msg"] = "✅ Padrão do escritório carregado do Neon e aplicado!"
                        st_mod.rerun()
                    else:
                        st_mod.info("Nenhum padrão salvo no Neon ainda. Clique em '💾 Salvar Identidade do Escritório' acima.")
                except Exception as exc_l:
                    st_mod.error(f"Erro ao carregar perfil do Neon: {exc_l}")
        else:
            ca1.caption("Neon offline")

        perfil_json_bytes = json.dumps({"escritorio": dict(esc)}, ensure_ascii=False, indent=2).encode("utf-8")
        ca2.download_button(
            "⬇️ Perfil (.json)",
            data=perfil_json_bytes,
            file_name="identidade_escritorio.json",
            mime="application/json",
            use_container_width=True,
            key="dl_wl_perfil_json",
        )

        up_wl_json = st_mod.file_uploader("Importar Identidade (.json)", type=["json"], key=f"up_wl_json_v{ver}")
        if up_wl_json is not None:
            if st_mod.button("📂 Aplicar Perfil .json", use_container_width=True, key="btn_wl_apply_json"):
                try:
                    raw_j = json.loads(up_wl_json.getvalue().decode("utf-8"))
                    dados_wl = raw_j.get("escritorio") if isinstance(raw_j, dict) and isinstance(raw_j.get("escritorio"), dict) else raw_j
                    aplicar_dict_white_label(cfg_global, dados_wl, ecfg_mod=ecfg_mod)
                    st_mod.session_state["wl_widget_ver"] = ver + 1
                    st_mod.session_state["_wl_ultima_msg"] = "✅ Perfil importado do JSON e aplicado!"
                    st_mod.rerun()
                except Exception as exc_j:
                    st_mod.error(f"JSON inválido: {exc_j}")

    return esc
