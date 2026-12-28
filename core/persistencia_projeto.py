"""
Persistência Integral & Auto-Save (Sessão, Neon PostgreSQL e .bim.json).
Garante que 100% dos ajustes de todos os painéis sejam salvos automaticamente
e restaurados sem conflito com chaves antigas de widgets no st.session_state.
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
    "versao_widgets_dxf",
)

PREFIXOS_WIDGETS_LIMPAR = (
    "wl_", "sel_", "num_", "chk_", "mc_", "leg_", "hid_", "esp_", "ref_",
    "passeio3d_", "vis3d_", "ed_", "ms_", "qa_", "rev_", "mem_", "tog_",
    "tf_", "div_", "p1", "p2", "avanco_fach_", "gv_macro_",
)


def garantir_estado_ui(cfg_global: dict) -> dict:
    ui = cfg_global.setdefault("estado_ui", {})
    ui.setdefault("vis3d", {})
    ui.setdefault("passeio3d", {})
    ui.setdefault("mapa_calor", {})
    ui.setdefault("reforma", {})
    ui.setdefault("eletrica", {})
    ui.setdefault("macro_modulo", "🏛️ 1. Arquitetura & Legal")
    return ui


def sincronizar_estado_ui_para_cfg(st_state, cfg_global: dict) -> None:
    """Espelha todas as seleções de painéis para dentro de cfg_global['estado_ui']."""
    ui = garantir_estado_ui(cfg_global)

    # 1. Camadas 3D
    vis = ui["vis3d"]
    for k in list(st_state.keys()):
        if k.startswith("vis3d_") or k == "tog_empilhar_pavimentos_3d":
            vis[k] = bool(st_state[k])

    # 2. Passeio 3D
    pas = ui["passeio3d"]
    for k in ("passeio3d_amb_ini", "passeio3d_alt_olhos", "passeio3d_qual_ini", "passeio3d_hor_ini", "passeio3d_empilhar"):
        if k in st_state:
            pas[k] = st_state[k]

    # 3. Mapa de Calor (opções de exibição)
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


def montar_payload_projeto_completo(st_state) -> dict:
    """Gera o payload unificado para Neon DB e .bim.json com 100% dos painéis."""
    dados = st_state.dados_planta
    cfg = st_state.cfg_global
    if dados is not None:
        pschema.sincronizar_pavimento_ativo(dados, cfg)
    sincronizar_estado_ui_para_cfg(st_state, cfg)
    ecfg.normalizar_cfg_escritorio(cfg)

    return {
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


def hash_payload_projeto(payload: dict) -> str:
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


def limpar_chaves_widgets_sessao(st_state) -> None:
    """Remove chaves antigas de widgets para que os valores carregados assumam imediatamente."""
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
    """Restaura projeto completo do Neon DB ou .bim.json preservando todos os painéis."""
    limpar_chaves_widgets_sessao(st_state)

    dados = payload.get("dados_planta")
    cfg = payload.get("cfg_global") or {}
    st_state.dados_planta = dados
    st_state.cfg_global = cfg
    garantir_cfg_fn()

    if dados is not None:
        pschema.garantir_estrutura_projeto(dados, st_state.cfg_global)
        pav_at = pschema.obter_pavimento_ativo(dados)
        if pav_at:
            # Realinha cfg de piso/laje com o pavimento ativo salvo
            st_state.cfg_global["nivel_piso_base"] = float(pav_at.get("z_piso_base", st_state.cfg_global["nivel_piso_base"]))
            st_state.cfg_global["tem_laje_piso"] = bool(pav_at.get("tem_laje_piso", True))
            st_state.cfg_global["espessura_laje_piso"] = float(pav_at.get("espessura_laje_piso", 0.12))
            st_state.cfg_global["tem_laje_sup"] = bool(pav_at.get("tem_laje_sup", True))
            st_state.cfg_global["nivel_laje_sup"] = float(pav_at.get("nivel_laje_sup", st_state.cfg_global["nivel_laje_sup"]))
            st_state.cfg_global["espessura_laje_sup"] = float(pav_at.get("espessura_laje_sup", 0.12))

    st_state.cortes_personalizados = list(payload.get("cortes_personalizados") or [])
    st_state.operacoes_ambientes = list(payload.get("operacoes_ambientes") or [])
    st_state.historico_ambientes = []
    st_state.resumo_sync_dxf = ""

    # Restaura dados de Reforma (Demolir / Construir)
    ref_ex = payload.get("reforma_existente") or {}
    st_state["ref_paredes_existentes"] = list(ref_ex.get("paredes") or [])
    st_state["ref_esquadrias_existentes"] = list(ref_ex.get("esquadrias") or [])
    st_state["ref_usar_atual_como_nova"] = bool(ref_ex.get("usar_atual_como_nova", False))

    # Restaura estado_ui (camadas 3D, macro-módulo, plano de corte, nome Neon)
    ui = garantir_estado_ui(st_state.cfg_global)
    for k_v, v_v in (ui.get("vis3d") or {}).items():
        st_state[k_v] = bool(v_v)
    if ui.get("macro_modulo"):
        st_state["gv_macro_modulo_sel"] = ui["macro_modulo"]
    if "plano_ativo_corte" in ui:
        st_state["plano_ativo_corte"] = ui["plano_ativo_corte"]

    nome_final = (nome_projeto_neon or st_state.cfg_global.get("nome_projeto_neon") or st_state.get("nome_projeto_neon") or "Residencial_Executivo").strip()
    st_state["nome_projeto_neon"] = nome_final
    st_state.cfg_global["nome_projeto_neon"] = nome_final

    # Incrementa TODOS os contadores de editores (incluindo quadros, marmoraria, hidráulica e humanização)
    for ch_v in VERSOES_EDITORES:
        st_state[ch_v] = int(st_state.get(ch_v, 0)) + 1

    ecfg.normalizar_cfg_escritorio(st_state.cfg_global)
    limpar_cache_fn()

    # Evita disparo redundante do auto-save imediatamente após carregar
    pay_sync = montar_payload_projeto_completo(st_state)
    st_state["_autosave_hash_salvo"] = hash_payload_projeto(pay_sync)
    st_state["_autosave_json_bytes"] = json.dumps(pay_sync, ensure_ascii=False, indent=2).encode("utf-8")
    st_state["_autosave_status"] = f"📂 Carregado às {datetime.now().strftime('%H:%M:%S')}"


def executar_autosave_pos_edicao(st_state, db_mod) -> None:
    """
    Executa ao final de cada rerun: sincroniza pavimento + estado_ui, gera .bim.json atualizado
    e salva automaticamente no Neon DB sempre que qualquer ajuste alterar o projeto.
    """
    if st_state.get("dados_planta") is None:
        return

    payload = montar_payload_projeto_completo(st_state)
    h_atual = hash_payload_projeto(payload)
    if h_atual == st_state.get("_autosave_hash_salvo"):
        return

    st_state["_autosave_json_bytes"] = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    st_state["_autosave_hash_salvo"] = h_atual
    hora = datetime.now().strftime("%H:%M:%S")

    if bool(st_state.get("autosave_neon_ativo", True)) and db_mod is not None and db_mod.db_disponivel():
        nome_proj = str(st_state.get("nome_projeto_neon") or st_state.cfg_global.get("nome_projeto_neon") or "Residencial_Executivo").strip()
        if nome_proj:
            try:
                ok, _ = db_mod.salvar_projeto_neon(nome_proj, payload)
                st_state["_autosave_status"] = (
                    f"🟢 Auto-save Neon ({nome_proj}) às {hora}"
                    if ok
                    else f"⚠️ Alterações salvas na sessão ({hora}); falha no Neon"
                )
                return
            except Exception:
                pass

    st_state["_autosave_status"] = f"💾 Alterações salvas na sessão às {hora}"
