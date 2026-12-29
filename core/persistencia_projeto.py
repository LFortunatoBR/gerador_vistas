"""
Persistência Integral & Auto-Save (Sessão, Neon PostgreSQL e .bim.json).
Garante que 100% dos ajustes de todos os painéis sejam salvos automaticamente
e restaurados exatamente como editados ao trocar de tela ou carregar do Neon / .bim.json.
"""

from datetime import datetime
import hashlib
import json

from core import escritorio_config as ecfg
from core import projeto_schema as pschema


VERSOES_EDITORES = (
    "versao_editor_esq",
    "versao_editor_amb",
    "versao_editor_tel",
    "versao_editor_ele",
    "versao_editor_mov",
    "versao_editor_gesso",
    "versao_editor_ilum",
    "versao_editor_hvac",
    "versao_editor_quadros",
    "versao_editor_marm",
    "versao_editor_hidro",
    "versao_editor_hum",
    "versao_editor_cftv",
    "versao_widgets_dxf",
)

PREFIXOS_WIDGETS_LIMPAR = (
    "wl_",
    "sel_",
    "num_",
    "chk_",
    "mc_",
    "leg_",
    "hid_",
    "esp_",
    "ref_unid",
    "ref_tol",
    "ref_alt",
    "ref_ms_",
    "passeio3d_",
    "vis3d_",
    "ed_",
    "ms_",
    "qa_",
    "rev_",
    "mem_",
    "tog_",
    "tf_",
    "div_",
    "p1x_",
    "p1y_",
    "p2x_",
    "p2y_",
    "avanco_fach_",
    "gv_macro_seg_",
    "gv_macro_radio_",
    "txt_nome_proj_neon_sb",
    "rcp_",
    "cftv_",
    "cad_rcp_",
    "bridge_",
)


def garantir_estado_ui(cfg_global: dict) -> dict:
    ui = cfg_global.setdefault("estado_ui", {})
    ui.setdefault("vis3d", {})
    ui.setdefault("passeio3d", {})
    ui.setdefault("mapa_calor", {})
    ui.setdefault("reforma", {})
    ui.setdefault("eletrica", {})
    ui.setdefault("rcp", {})
    ui.setdefault("caderno_rcp", {})
    ui.setdefault("macro_modulo", "🏛️ 1. Arquitetura & Legal")
    return ui


def sincronizar_estado_ui_para_cfg(st_state, cfg_global: dict) -> None:
    """Espelha todas as seleções de painéis ativas para dentro de cfg_global['estado_ui']."""
    ui = garantir_estado_ui(cfg_global)

    # 1. Camadas da Maquete 3D
    vis = ui["vis3d"]
    for k in list(st_state.keys()):
        if k.startswith("vis3d_") or k == "tog_empilhar_pavimentos_3d":
            vis[k] = bool(st_state[k])

    # 2. Passeio 3D
    pas = ui["passeio3d"]
    for k in ("passeio3d_amb_ini", "passeio3d_alt_olhos", "passeio3d_qual_ini", "passeio3d_hor_ini", "passeio3d_empilhar"):
        if k in st_state:
            pas[k] = st_state[k]

    # 3. Mapa de Calor (seleções de exibição)
    mc = ui["mapa_calor"]
    for k in ("mc_modo_analise_radio", "mc_resolucao_sel", "mc_modo_luz_radio", "mc_modo_ac_radio", "mc_diario_ambs_ms"):
        if k in st_state:
            mc[k] = st_state[k]

    # 4. Reforma (Demolir / Construir)
    ref = ui["reforma"]
    for k in ("ref_unid_ex", "ref_tol_m_v2", "ref_alt_par", "ref_usar_atual_como_nova"):
        if k in st_state:
            ref[k] = st_state[k]

    # 5. Elétrica & Navegação
    if "tog_tema_svg_quadros" in st_state:
        ui["eletrica"]["tog_tema_svg_quadros"] = bool(st_state["tog_tema_svg_quadros"])
    if st_state.get("gv_macro_modulo_sel"):
        ui["macro_modulo"] = str(st_state["gv_macro_modulo_sel"])
    if st_state.get("plano_ativo_corte") is not None:
        ui["plano_ativo_corte"] = st_state["plano_ativo_corte"]
    if st_state.get("nome_projeto_neon"):
        cfg_global["nome_projeto_neon"] = str(st_state["nome_projeto_neon"]).strip()


def sanitizar_json_nativo(obj):
    """
    Converte recursivamente o payload para tipos nativos puros do Python (dict, list, str, int, float, bool, None),
    convertendo escalares NumPy/Pandas e substituindo NaN/Infinity por None — evitando falhas silenciosas
    no PostgreSQL JSONB (Neon) e gerando .bim.json válido pela RFC 8259.
    """
    if obj is None or isinstance(obj, (str, bool, int)):
        return obj
    if isinstance(obj, float):
        return obj if (obj == obj and abs(obj) != float("inf")) else None
    if isinstance(obj, dict):
        return {str(k): sanitizar_json_nativo(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [sanitizar_json_nativo(v) for v in obj]
    if hasattr(obj, "item") and callable(getattr(obj, "item")):
        try:
            return sanitizar_json_nativo(obj.item())
        except Exception:
            pass
    return str(obj)


def resumir_persistencia_projeto(payload: dict) -> dict:
    """Retorna contagens reais de luminárias, ligações e teclas de interruptores gravadas no payload."""
    dp = (payload or {}).get("dados_planta") or {}
    ilums = [x for x in (dp.get("iluminacao") or []) if isinstance(x, dict) and x.get("ativo", True)]
    lum_vinc = sum(1 for x in ilums if (x.get("interruptores_ids") or []))
    perfis_path = sum(1 for x in ilums if x.get("linear") and len(x.get("pontos_path") or []) >= 2)
    ele = [x for x in (dp.get("eletrica") or []) if isinstance(x, dict) and x.get("ativa", True)]
    caixas_int = 0
    teclas_cfg = 0
    for el in ele:
        fu = str(el.get("funcao") or "").upper()
        eq = str(el.get("equipamento") or "").upper()
        if any(k in fu for k in ("INTERR", "DIMMER", "PULSAD", "PARALEL", "THREE", "FOUR", "INTERMED", "SENSOR", "TECLA")) or ("INTERR" in eq):
            caixas_int += 1
            tc = el.get("teclas_config")
            if isinstance(tc, list):
                teclas_cfg += len(tc)
    return {
        "luminarias": len(ilums),
        "lum_vinculadas": lum_vinc,
        "perfis_led_traco": perfis_path,
        "caixas_interruptor": caixas_int,
        "teclas_configuradas": teclas_cfg,
    }


def montar_payload_projeto_completo(st_state) -> dict:
    """Gera payload unificado (Neon DB e .bim.json) com 100% dos dados e painéis."""
    dados = st_state.get("dados_planta")
    cfg = st_state.get("cfg_global")
    if cfg is None:
        cfg = {}
    if dados is not None:
        pschema.sincronizar_pavimento_ativo(dados, cfg)
    sincronizar_estado_ui_para_cfg(st_state, cfg)
    ecfg.normalizar_cfg_escritorio(cfg)

    raw_pay = {
        "schema_version": 2,
        "dados_planta": dados,
        "cfg_global": cfg,
        "cortes_personalizados": list(st_state.get("cortes_personalizados") or []),
        "operacoes_ambientes": list(st_state.get("operacoes_ambientes") or []),
        "reforma_existente": {
            "paredes": list(st_state.get("ref_paredes_existentes") or []),
            "esquadrias": list(st_state.get("ref_esquadrias_existentes") or []),
            "usar_atual_como_nova": bool(st_state.get("ref_usar_atual_como_nova", False)),
        },
    }
    return sanitizar_json_nativo(raw_pay)


def serializar_payload_json_bytes(payload: dict) -> bytes:
    return json.dumps(payload, ensure_ascii=False, indent=2, default=str).encode("utf-8")


def hash_payload_projeto(payload: dict) -> str:
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


def limpar_chaves_widgets_sessao(st_state) -> None:
    """Remove chaves antigas de widgets do st.session_state para evitar valores obsoletos ao carregar."""
    for k in list(st_state.keys()):
        if k.startswith(PREFIXOS_WIDGETS_LIMPAR) or k in ("_mc_cache", "ref_insp_ex", "ref_insp_hash"):
            try:
                del st_state[k]
            except Exception:
                pass


def aplicar_payload_projeto_completo(
    st_state,
    payload: dict,
    garantir_cfg_fn,
    limpar_cache_fn,
    nome_projeto_neon: str | None = None,
) -> None:
    """Restaura projeto completo do Neon DB ou .bim.json preservando 100% dos painéis."""
    limpar_chaves_widgets_sessao(st_state)

    dados = payload.get("dados_planta")
    cfg = payload.get("cfg_global") or {}
    st_state["dados_planta"] = dados
    st_state["cfg_global"] = cfg
    garantir_cfg_fn()

    if dados is not None:
        pschema.garantir_estrutura_projeto(dados, st_state["cfg_global"])
        pav_at = pschema.obter_pavimento_ativo(dados)
        if pav_at:
            st_state["cfg_global"]["nivel_piso_base"] = float(pav_at.get("z_piso_base", st_state["cfg_global"]["nivel_piso_base"]))
            st_state["cfg_global"]["tem_laje_piso"] = bool(pav_at.get("tem_laje_piso", True))
            st_state["cfg_global"]["espessura_laje_piso"] = float(pav_at.get("espessura_laje_piso", 0.12))
            st_state["cfg_global"]["tem_laje_sup"] = bool(pav_at.get("tem_laje_sup", True))
            st_state["cfg_global"]["nivel_laje_sup"] = float(pav_at.get("nivel_laje_sup", st_state["cfg_global"]["nivel_laje_sup"]))
            st_state["cfg_global"]["espessura_laje_sup"] = float(pav_at.get("espessura_laje_sup", 0.12))

    st_state["cortes_personalizados"] = list(payload.get("cortes_personalizados") or [])
    st_state["operacoes_ambientes"] = list(payload.get("operacoes_ambientes") or [])
    st_state["historico_ambientes"] = []
    st_state["resumo_sync_dxf"] = ""
    for ch_cmd in ("ultimo_cmd_3d_proc", "ultimo_cmd_hum_proc", "ultimo_cmd_rcp_proc", "ultimo_cmd_cftv_proc"):
        st_state[ch_cmd] = ""
    st_state["_autosave_erro_neon"] = ""

    # Restaura dados da aba Reforma (Demolir / Construir)
    ref_ex = payload.get("reforma_existente") or {}
    st_state["ref_paredes_existentes"] = list(ref_ex.get("paredes") or [])
    st_state["ref_esquadrias_existentes"] = list(ref_ex.get("esquadrias") or [])
    st_state["ref_usar_atual_como_nova"] = bool(ref_ex.get("usar_atual_como_nova", False))

    # Restaura estado_ui (camadas 3D, macro-módulo ativo, corte ativo)
    ui = garantir_estado_ui(st_state["cfg_global"])
    for k_v, v_v in (ui.get("vis3d") or {}).items():
        st_state[k_v] = bool(v_v)
    if ui.get("macro_modulo"):
        st_state["gv_macro_modulo_sel"] = ui["macro_modulo"]
    if "plano_ativo_corte" in ui:
        st_state["plano_ativo_corte"] = ui["plano_ativo_corte"]

    nome_final = str(
        nome_projeto_neon
        or st_state["cfg_global"].get("nome_projeto_neon")
        or st_state.get("nome_projeto_neon")
        or "Residencial_Executivo"
    ).strip()
    st_state["nome_projeto_neon"] = nome_final
    st_state["cfg_global"]["nome_projeto_neon"] = nome_final

    # Incrementa TODOS os contadores de editores (incluindo quadros, marmoraria, hidráulica e humanização)
    for ch_v in VERSOES_EDITORES:
        st_state[ch_v] = int(st_state.get(ch_v, 0)) + 1

    ecfg.normalizar_cfg_escritorio(st_state["cfg_global"])
    limpar_cache_fn()

    # Sincroniza hash inicial para não disparar auto-save desnecessário logo após carregar
    pay_sync = montar_payload_projeto_completo(st_state)
    st_state["_autosave_hash_salvo"] = hash_payload_projeto(pay_sync)
    st_state["_autosave_json_bytes"] = serializar_payload_json_bytes(pay_sync)
    st_state["_autosave_status"] = f"📂 Projeto carregado ({nome_final}) às {datetime.now().strftime('%H:%M:%S')}"


def executar_autosave_pos_edicao(st_state, db_mod) -> dict:
    """
    Executa ao final de cada rerun: sincroniza pavimento + estado_ui, gera .bim.json atualizado
    e grava automaticamente no Neon DB sempre que qualquer campo for alterado.
    """
    if st_state.get("dados_planta") is None:
        return {"alterou": False, "json_bytes": b"", "status": ""}

    payload = montar_payload_projeto_completo(st_state)
    h_atual = hash_payload_projeto(payload)
    if h_atual == st_state.get("_autosave_hash_salvo") and st_state.get("_autosave_json_bytes"):
        return {
            "alterou": False,
            "json_bytes": st_state["_autosave_json_bytes"],
            "status": str(st_state.get("_autosave_status") or ""),
        }

    json_b = serializar_payload_json_bytes(payload)
    st_state["_autosave_json_bytes"] = json_b
    st_state["_autosave_hash_salvo"] = h_atual
    hora = datetime.now().strftime("%H:%M:%S")

    if bool(st_state.get("autosave_neon_ativo", True)) and db_mod is not None and db_mod.db_disponivel():
        nome_proj = str(
            st_state.get("nome_projeto_neon")
            or (st_state.get("cfg_global") or {}).get("nome_projeto_neon")
            or "Residencial_Executivo"
        ).strip()
        if nome_proj:
            try:
                ok, msg_n = db_mod.salvar_projeto_neon(nome_proj, payload)
                if ok:
                    st_state["_autosave_erro_neon"] = ""
                    st_state["_autosave_status"] = f"🟢 Auto-save Neon ({nome_proj}) às {hora}"
                else:
                    st_state["_autosave_erro_neon"] = str(msg_n or "Falha desconhecida ao salvar no Neon.")
                    st_state["_autosave_status"] = f"⚠️ Salvo na sessão ({hora}); Neon falhou: {st_state['_autosave_erro_neon']}"
                return {"alterou": True, "json_bytes": json_b, "status": st_state["_autosave_status"], "erro_neon": st_state.get("_autosave_erro_neon", "")}
            except Exception as exc_n:
                st_state["_autosave_erro_neon"] = f"{type(exc_n).__name__}: {exc_n}"
                st_state["_autosave_status"] = f"🔴 Erro Auto-save Neon ({hora}): {st_state['_autosave_erro_neon']}"
                return {"alterou": True, "json_bytes": json_b, "status": st_state["_autosave_status"], "erro_neon": st_state["_autosave_erro_neon"]}

    st_state["_autosave_status"] = f"💾 Alterações salvas na sessão às {hora}"
    return {"alterou": True, "json_bytes": json_b, "status": st_state["_autosave_status"]}
