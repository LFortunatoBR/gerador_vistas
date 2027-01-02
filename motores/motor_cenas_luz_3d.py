"""
Motor de Cenas de Iluminação 3D (Passeio 3D & Render Blender / Enscape):
- Filtra de forma não-destrutiva `dados` e `modelo_3d` para que tanto o **Passeio 3D (Three.js)**
  quanto o **Render Blender (Cycles / EEVEE / Enscape)** respeitem rigorosamente:
    1. O estado LIGADO / DESLIGADO (`ligada`) de cada interruptor e tecla de comando;
    2. O estado LIGADO / DESLIGADO de cada Trilho Magnético Eletrificado (propagado para todas as
       luminárias conectadas ao trilho);
    3. Emissão ZERO para o corpo do Trilho Magnético (renderizado como alumínio escuro não-emissivo)
       e emissão ZERO para luminárias apagadas (mantidas fisicamente no teto como luminárias apagadas);
    4. Sincronia com fitas LED indiretas em `gesso_complexo` quando vinculadas a um interruptor desligado.
- Injeta automaticamente materiais PBR não-emissivos (`trilhos_magneticos` e `iluminacao_desligada`)
  nos mapas de materiais do Render Blender e do Passeio 3D sem sobrescrever esses arquivos;
- Disponibiliza um painel compacto de interruptores e trilhos magnéticos no topo das duas abas
  para ligar/desligar circuitos e testar cenas diurnas/noturnas em tempo real.
"""

from typing import Any

from motores import motor_planta_refletida_teto as mrcp


MATERIAL_TRILHO_MAGNETICO_PBR = {
    "cor": "#1e293b",
    "rough": 0.36,
    "metal": 0.78,
    "alpha": 1.0,
    "emissive": 0.0,
    "tipo": "metal",
}

MATERIAL_LUMINARIA_OFF_PBR = {
    "cor": "#475569",
    "rough": 0.58,
    "metal": 0.22,
    "alpha": 1.0,
    "emissive": 0.0,
    "tipo": "fosco",
}


def injetar_materiais_trilho_e_off(*modulos) -> int:
    """
    Registra os materiais não-emissivos `trilhos_magneticos` e `iluminacao_desligada` em qualquer
    dicionário de materiais/cores existente nos módulos de Render Blender ou Passeio 3D.
    100% seguro e idempotente (nunca falha se o módulo tiver estrutura diferente).
    """
    injetados = 0
    for mod in modulos:
        if mod is None:
            continue
        try:
            for attr_name in list(vars(mod).keys()):
                obj = getattr(mod, attr_name, None)
                if not isinstance(obj, dict) or "iluminacao" not in obj:
                    continue
                ref_il = obj.get("iluminacao")
                if isinstance(ref_il, dict):
                    if "trilhos_magneticos" not in obj:
                        obj["trilhos_magneticos"] = dict(MATERIAL_TRILHO_MAGNETICO_PBR)
                        injetados += 1
                    if "iluminacao_desligada" not in obj:
                        obj["iluminacao_desligada"] = dict(MATERIAL_LUMINARIA_OFF_PBR)
                        injetados += 1
                elif isinstance(ref_il, str) and ref_il.startswith("#"):
                    if "trilhos_magneticos" not in obj:
                        obj["trilhos_magneticos"] = "#1e293b"
                        injetados += 1
                    if "iluminacao_desligada" not in obj:
                        obj["iluminacao_desligada"] = "#475569"
                        injetados += 1
                elif isinstance(ref_il, tuple) and len(ref_il) >= 2 and isinstance(ref_il[0], str):
                    if "trilhos_magneticos" not in obj:
                        obj["trilhos_magneticos"] = ("#1e293b",) + ref_il[1:]
                        injetados += 1
                    if "iluminacao_desligada" not in obj:
                        obj["iluminacao_desligada"] = ("#475569",) + ref_il[1:]
                        injetados += 1
        except Exception:
            pass
    return injetados


def _filtrar_bloco_pavimento_para_cena(dados_pav: dict) -> tuple[dict, dict]:
    """
    Retorna `(dados_filtrados, stats)` para um pavimento sem mutar o dicionário original:
      - `iluminacao`: apenas luminárias ativas, emissoras (exclui trilhos magnéticos 0W) e LIGADAS;
      - `gesso_complexo`: desativa `tem_led_indireto` em sancas sincronizadas cujo comando está OFF.
    """
    if not isinstance(dados_pav, dict):
        return dados_pav, {"acesas": 0, "apagadas": 0, "trilhos": 0, "pot_acesa_w": 0.0}

    mrcp.normalizar_campos_rcp_iluminacao(dados_pav)
    trilhos_st = mrcp.obter_mapa_estado_trilhos(dados_pav)

    ilums_acesas = []
    n_acesas = 0
    n_apagadas = 0
    n_trilhos = 0
    pot_acesa_w = 0.0
    gesso_ids_off: set[str] = set()

    for il in dados_pav.get("iluminacao") or []:
        if not isinstance(il, dict) or not il.get("ativo", True):
            continue
        if mrcp.eh_trilho_magnetico(il) or il.get("emite_luz") is False:
            n_trilhos += 1
            continue
        lig = mrcp.esta_luminaria_ligada(il, trilhos_st)
        if not lig:
            n_apagadas += 1
            og = str(il.get("origem_gesso_id") or "").strip()
            if og:
                gesso_ids_off.add(og)
            continue

        # Exaustores puros (0 lm) não devem virar lâmpadas brilhantes no Render/Passeio 3D
        if str(il.get("subtipo") or "") == "exaustor_banheiro" and float(il.get("fluxo_lm", 0.0) or 0.0) <= 1.0:
            continue

        n_acesas += 1
        fator = float(il.get("comprimento_m", 1.5) or 1.5) if il.get("linear") else float(il.get("qtd_no_ponto", 1) or 1)
        pot_acesa_w += float(il.get("potencia_w", 0.0) or 0.0) * fator
        ilums_acesas.append(il)

    gesso_out = []
    for gs in dados_pav.get("gesso_complexo") or []:
        if isinstance(gs, dict) and str(gs.get("id") or "").strip() in gesso_ids_off and gs.get("tem_led_indireto"):
            gesso_out.append({**gs, "tem_led_indireto": False})
        else:
            gesso_out.append(gs)

    dados_f = {
        **dados_pav,
        "iluminacao": ilums_acesas,
        "gesso_complexo": gesso_out,
    }
    return dados_f, {
        "acesas": n_acesas,
        "apagadas": n_apagadas,
        "trilhos": n_trilhos,
        "pot_acesa_w": round(pot_acesa_w, 1),
    }


def filtrar_dados_e_modelo_para_cena_3d(
    dados: dict,
    cfg: dict,
    modelo_3d: dict,
) -> tuple[dict, dict, dict]:
    """
    Prepara `(dados_cena, modelo_3d_cena, resumo)` para Passeio 3D e Render Blender:
      - Preserva intacto `dados` em `st.session_state.dados_planta`;
      - Remove trilhos magnéticos e luminárias desligadas das fontes de luz (`dados_cena['iluminacao']`);
      - Propaga o filtro também para múltiplos pavimentos (`dados['pavimentos']`);
      - Garante em `modelo_3d_cena['malhas']` que apenas luminárias acesas fiquem na camada emissiva
        `iluminacao`, enquanto trilhos ficam em `trilhos_magneticos` e luminárias apagadas em
        `iluminacao_desligada`.
    """
    dados_cena, stats = _filtrar_bloco_pavimento_para_cena(dados)

    pavs = dados.get("pavimentos")
    if isinstance(pavs, list) and len(pavs) > 1:
        pavs_f = []
        for pv in pavs:
            if isinstance(pv, dict) and isinstance(pv.get("dados"), dict):
                dp_f, _ = _filtrar_bloco_pavimento_para_cena(pv["dados"])
                pavs_f.append({**pv, "dados": dp_f})
            else:
                pavs_f.append(pv)
        dados_cena["pavimentos"] = pavs_f

    trilhos_st = mrcp.obter_mapa_estado_trilhos(dados)
    ids_acesos = {
        str(x.get("id") or "")
        for x in (dados.get("iluminacao") or [])
        if isinstance(x, dict) and mrcp.esta_luminaria_ligada(x, trilhos_st)
    }
    pts_il_acesos = [
        p for p in (modelo_3d.get("pontos_iluminacao") or [])
        if str(p.get("id") or "") in ids_acesos
    ]
    modelo_3d_cena = {
        **modelo_3d,
        "pontos_iluminacao": pts_il_acesos,
    }
    return dados_cena, modelo_3d_cena, stats


def renderizar_painel_interruptores_3d(
    st_mod,
    dados: dict,
    cfg: dict,
    contexto: str = "passeio",
    limpar_cache_fn=None,
) -> None:
    """
    Renderiza o painel interativo de Interruptores & Trilhos Magnéticos no topo das abas
    Passeio 3D e Render Blender, sincronizado em tempo real com a RCP e o Mapa de Calor Lux.
    """
    if not (dados.get("iluminacao") or []):
        return

    mrcp.normalizar_campos_rcp_iluminacao(dados)
    trilhos_st = mrcp.obter_mapa_estado_trilhos(dados)
    ints_disp = mrcp.obter_interruptores_planta(dados)
    trilhos_list = mrcp.listar_trilhos_magneticos(dados)

    ilums_reais = [
        x for x in (dados.get("iluminacao") or [])
        if isinstance(x, dict) and x.get("ativo", True) and not mrcp.eh_trilho_magnetico(x)
    ]
    n_acesas = sum(1 for x in ilums_reais if mrcp.esta_luminaria_ligada(x, trilhos_st))
    n_apagadas = len(ilums_reais) - n_acesas

    ints_com_cmd = []
    for sw in ints_disp:
        lums_sw = [
            x for x in (dados.get("iluminacao") or [])
            if isinstance(x, dict) and x.get("ativo", True) and sw["id"] in (x.get("interruptores_ids") or [])
        ]
        if lums_sw:
            st_on = any(bool(x.get("ligada", True)) for x in lums_sw)
            ints_com_cmd.append((sw, lums_sw, st_on))

    lums_sem_int = [
        x for x in ilums_reais
        if not (x.get("interruptores_ids") or []) and not str(x.get("trilho_id") or "").strip()
    ]

    if not ints_com_cmd and not trilhos_list and not lums_sem_int:
        return

    titulo_exp = (
        f"🔘 Interruptores & Trilhos Magnéticos na Cena 3D — "
        f"{n_acesas}/{len(ilums_reais)} acesa(s)"
        + (f" • {n_apagadas} apagada(s)" if n_apagadas else " • Todas acesas")
        + (f" • {len(trilhos_list)} trilho(s)" if trilhos_list else "")
    )
    with st_mod.expander(titulo_exp, expanded=(n_apagadas > 0)):
        st_mod.caption(
            "Ligue ou desligue interruptores e trilhos magnéticos aqui — o **Passeio 3D**, o **Render Blender (Cycles / Enscape)**, "
            "a **Maquete 3D**, a **RCP** e o **Mapa de Calor Lux** atualizam juntos (trilhos magnéticos não emitem luz própria)."
        )

        c_all1, c_all2 = st_mod.columns(2)
        if c_all1.button("☀️ Ligar Todas as Luzes e Trilhos", use_container_width=True, key=f"c3d_{contexto}_all_on"):
            mrcp.definir_estado_todos_interruptores(dados, True)
            st_mod.session_state["versao_editor_ilum"] = st_mod.session_state.get("versao_editor_ilum", 0) + 1
            if callable(limpar_cache_fn):
                limpar_cache_fn()
            st_mod.rerun()
        if c_all2.button("🌑 Desligar Todas as Luzes e Trilhos", use_container_width=True, key=f"c3d_{contexto}_all_off"):
            mrcp.definir_estado_todos_interruptores(dados, False)
            st_mod.session_state["versao_editor_ilum"] = st_mod.session_state.get("versao_editor_ilum", 0) + 1
            if callable(limpar_cache_fn):
                limpar_cache_fn()
            st_mod.rerun()

        if ints_com_cmd:
            st_mod.markdown("**Interruptores da Planta:**")
            cols_sw = st_mod.columns(min(4, len(ints_com_cmd)))
            for idx_s, (sw, lums_sw, st_on) in enumerate(ints_com_cmd):
                n_tr = sum(1 for x in lums_sw if mrcp.eh_trilho_magnetico(x))
                n_lm = len(lums_sw) - n_tr
                amb_s = (sw.get("ambiente") or "Geral")[:14]
                det_s = f"{n_tr}T+{n_lm}L" if n_tr else f"{n_lm}L"
                lbl_s = f"{'💡' if st_on else '🌑'} {sw['id']} ({amb_s}: {det_s})"
                if cols_sw[idx_s % len(cols_sw)].button(lbl_s, use_container_width=True, key=f"c3d_{contexto}_sw_{sw['id']}"):
                    ok_t, msg_t, _ = mrcp.acionar_interruptor_rcp(dados, interruptor_id=sw["id"])
                    if ok_t:
                        st_mod.session_state["versao_editor_ilum"] = st_mod.session_state.get("versao_editor_ilum", 0) + 1
                        if callable(limpar_cache_fn):
                            limpar_cache_fn()
                        st_mod.toast(msg_t, icon="🔘")
                        st_mod.rerun()

        if trilhos_list:
            st_mod.markdown("**Trilhos Magnéticos Eletrificados (liga/desliga todas as luminárias do trilho):**")
            cols_tr = st_mod.columns(min(4, len(trilhos_list)))
            for idx_t, tr in enumerate(trilhos_list):
                st_t = bool(tr.get("ligada", True))
                lbl_t = f"{'💡' if st_t else '🌑'} {tr['id']} ({tr['montagem']} • {tr['quadro_id']}/{tr['circuito']} • {tr['qtd_luminarias']}L)"
                if cols_tr[idx_t % len(cols_tr)].button(lbl_t, use_container_width=True, key=f"c3d_{contexto}_tr_{tr['id']}"):
                    ok_tt, msg_tt, _ = mrcp.acionar_interruptor_rcp(dados, trilho_id=tr["id"])
                    if ok_tt:
                        st_mod.session_state["versao_editor_ilum"] = st_mod.session_state.get("versao_editor_ilum", 0) + 1
                        if callable(limpar_cache_fn):
                            limpar_cache_fn()
                        st_mod.toast(msg_tt, icon="🧲")
                        st_mod.rerun()

        if lums_sem_int:
            ambs_livres: dict[str, list[dict]] = {}
            for xl in lums_sem_int:
                ambs_livres.setdefault(str(xl.get("ambiente") or "Sem Ambiente"), []).append(xl)
            st_mod.markdown("**Luminárias sem Interruptor Vinculado (por Ambiente):**")
            cols_av = st_mod.columns(min(4, len(ambs_livres)))
            for idx_a, (amb_k, lst_a) in enumerate(sorted(ambs_livres.items())):
                st_a = any(bool(x.get("ligada", True)) for x in lst_a)
                lbl_a = f"{'💡' if st_a else '🌑'} {amb_k[:16]} ({len(lst_a)}L)"
                if cols_av[idx_a % len(cols_av)].button(lbl_a, use_container_width=True, key=f"c3d_{contexto}_av_{idx_a}"):
                    novo_a = not st_a
                    for xl in lst_a:
                        xl["ligada"] = novo_a
                    st_mod.session_state["versao_editor_ilum"] = st_mod.session_state.get("versao_editor_ilum", 0) + 1
                    if callable(limpar_cache_fn):
                        limpar_cache_fn()
                    st_mod.rerun()


def renderizar_aba_passeio_3d_com_interruptores(
    st_mod,
    ui_passeio_mod,
    dados: dict,
    cfg: dict,
    modelo_3d: dict,
    m3d_mod,
    ui_3d_mod,
    limpar_cache_fn=None,
) -> Any:
    """Wrapper transparente do Passeio 3D com painel ON/OFF e filtragem de luzes/trilhos."""
    injetar_materiais_trilho_e_off(ui_passeio_mod)
    renderizar_painel_interruptores_3d(st_mod, dados, cfg, contexto="passeio", limpar_cache_fn=limpar_cache_fn)
    dados_cena, modelo_3d_cena, _ = filtrar_dados_e_modelo_para_cena_3d(dados, cfg, modelo_3d)
    return ui_passeio_mod.renderizar_aba_passeio_3d(dados_cena, cfg, modelo_3d_cena, m3d_mod, ui_3d_mod)


def renderizar_aba_render_blender_com_interruptores(
    st_mod,
    ui_render_mod,
    dados: dict,
    cfg: dict,
    modelo_3d: dict,
    m3d_mod,
    ui_3d_mod,
    limpar_cache_fn=None,
) -> Any:
    """Wrapper transparente do Render Blender (Enscape) com painel ON/OFF, materiais não-emissivos e filtragem de luzes."""
    try:
        from motores import motor_render_blender as _mrb_mod
    except Exception:
        _mrb_mod = None
    injetar_materiais_trilho_e_off(ui_render_mod, _mrb_mod)
    renderizar_painel_interruptores_3d(st_mod, dados, cfg, contexto="render", limpar_cache_fn=limpar_cache_fn)
    dados_cena, modelo_3d_cena, _ = filtrar_dados_e_modelo_para_cena_3d(dados, cfg, modelo_3d)
    return ui_render_mod.renderizar_aba_render_blender(dados_cena, cfg, modelo_3d_cena, m3d_mod, ui_3d_mod)
