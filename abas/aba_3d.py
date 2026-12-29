import inspect
import streamlit as st

from core import projeto_schema as pschema


_CHAVES_VIS_3D = {
    "vis3d_telhado": True,
    "vis3d_paredes": True,
    "vis3d_gesso": False,
    "vis3d_laje_sup": False,
    "vis3d_laje_piso": True,
    "vis3d_estrutura": True,
    "vis3d_moveis": True,
    "vis3d_infra": True,
    "vis3d_hidro": True,
    "vis3d_hidro_af": True,
    "vis3d_hidro_aq": True,
    "vis3d_hidro_esg": True,
    "vis3d_hidro_ap": True,
    "vis3d_hidro_pecas": True,
    "vis3d_clash_mep": False,
    "vis3d_cftv": True,
}


def _garantir_estado_vis_3d(cfg: dict | None = None) -> dict:
    vis_cfg = (cfg.setdefault("estado_ui", {}).setdefault("vis3d", {})) if isinstance(cfg, dict) else {}
    for k, val_pad in _CHAVES_VIS_3D.items():
        if k not in st.session_state:
            st.session_state[k] = bool(vis_cfg.get(k, val_pad))
        vis_cfg[k] = bool(st.session_state[k])
    return vis_cfg


def _aplicar_preset_edicao(cfg: dict | None = None) -> None:
    vis_cfg = (cfg.setdefault("estado_ui", {}).setdefault("vis3d", {})) if isinstance(cfg, dict) else {}
    preset = {
        "vis3d_telhado": False,
        "vis3d_paredes": False,
        "vis3d_gesso": False,
        "vis3d_laje_sup": False,
        "vis3d_laje_piso": False,
        "vis3d_estrutura": True,
        "vis3d_moveis": True,
        "vis3d_infra": True,
        "vis3d_hidro": True,
        "vis3d_hidro_af": True,
        "vis3d_hidro_aq": True,
        "vis3d_hidro_esg": True,
        "vis3d_hidro_ap": True,
        "vis3d_hidro_pecas": True,
    }
    for k, v in preset.items():
        st.session_state[k] = v
        vis_cfg[k] = v


def _aplicar_preset_completo(cfg: dict | None = None) -> None:
    vis_cfg = (cfg.setdefault("estado_ui", {}).setdefault("vis3d", {})) if isinstance(cfg, dict) else {}
    for k in _CHAVES_VIS_3D:
        st.session_state[k] = True
        vis_cfg[k] = True


def _filtrar_ativos_pavimento(pav: dict) -> dict:
    return {
        **pav,
        "esquadrias": [e for e in pav.get("esquadrias", []) if e.get("ativa", True)],
        "eletrica": [el for el in pav.get("eletrica", []) if el.get("ativa", True)],
        "moveis": [m for m in pav.get("moveis", []) if m.get("ativo", True)],
        "humanizacao": [h for h in pav.get("humanizacao", []) if h.get("ativo", True)],
        "escadas": [x for x in pav.get("escadas", []) if x.get("ativo", True)],
        "rampas": [x for x in pav.get("rampas", []) if x.get("ativo", True)],
        "piscinas": [x for x in pav.get("piscinas", []) if x.get("ativo", True)],
        "terreno_platos": [x for x in pav.get("terreno_platos", []) if x.get("ativo", True)],
        "gesso_complexo": [g for g in pav.get("gesso_complexo", []) if g.get("ativo", True)],
        "iluminacao": [il for il in pav.get("iluminacao", []) if il.get("ativo", True)],
        "hvac": [eq for eq in pav.get("hvac", []) if eq.get("ativo", True)],
        "marmoraria": [mr for mr in pav.get("marmoraria", []) if mr.get("ativo", True)],
        "hidro_nos": pav.get("hidro_nos", []),
        "hidro_pontos": [hp for hp in pav.get("hidro_pontos", []) if hp.get("ativo", True)],
        "hidro_ligacoes": [lg for lg in pav.get("hidro_ligacoes", []) if lg.get("ativo", True)],
        "cftv_cameras": [cm for cm in pav.get("cftv_cameras", []) if cm.get("ativo", True)],
        "telhados": [
            t for t in pav.get("telhados", [])
            if t.get("ativo", True) and t.get("num_aguas") != "Sem Telhado"
        ],
    }


def construir_modelo_3d_empilhado(dados: dict, cfg: dict, m3d_mod, modelo_ativo: dict) -> dict:
    pschema.sincronizar_pavimento_ativo(dados, cfg)
    pavs = [p for p in dados.get("pavimentos", []) if p.get("ativo", True)]
    if len(pavs) <= 1:
        return modelo_ativo

    pav_ativo_id = dados.get("pavimento_ativo_id")
    malhas_tot: dict[str, list] = {}
    contornos_tot = []
    quadros_portas_tot = []
    quadros_janelas_tot = []
    rotulos_tot = []
    eletrica_tot = []
    moveis_tot = []
    hum3d_tot = []
    ilum_tot = []
    hvac_tot = []
    quadros_tot = []
    marm_tot = []
    nos_hid_tot = []
    pts_hid_tot = []
    eletrodutos_tot = {"alimentadores": [], "circuitos": []}
    tubulacoes_tot = {"af": [], "aq": [], "esg": [], "ap": []}
    colisoes_tot = []
    tel_lista, tel_faces, tel_oitoes = [], [], []
    z_base_tels, z_cum_tels, h_cum_tels = [], [], []

    for pav in sorted(pavs, key=lambda p: int(p.get("ordem", 1))):
        eh_ativo = pav.get("id") == pav_ativo_id
        if eh_ativo:
            mod_p = modelo_ativo
        else:
            cfg_p = {
                **cfg,
                "nivel_piso_base": float(pav.get("z_piso_base", 0.0)),
                "espessura_laje_piso": float(pav.get("espessura_laje_piso", 0.12)),
                "nivel_laje_sup": float(pav.get("nivel_laje_sup", 2.90)),
                "espessura_laje_sup": float(pav.get("espessura_laje_sup", 0.12)),
            }
            mod_p = m3d_mod.construir_modelo_3d(_filtrar_ativos_pavimento(pav), cfg_p)

        for k_m, lst_m in mod_p.get("malhas", {}).items():
            malhas_tot.setdefault(k_m, []).extend(lst_m)
        contornos_tot.extend(mod_p.get("contornos_base", []))
        hum3d_tot.extend(mod_p.get("humanizacao_3d", []))
        for ch_e in ("alimentadores", "circuitos"):
            eletrodutos_tot[ch_e].extend(mod_p.get("eletrodutos_3d", {}).get(ch_e, []))
        for ch_h in ("af", "aq", "esg", "ap"):
            tubulacoes_tot[ch_h].extend(mod_p.get("tubulacoes_3d", {}).get(ch_h, []))
        colisoes_tot.extend(mod_p.get("colisoes_mep", []))

        ti = mod_p.get("telhado_info", {})
        if ti.get("lista"):
            tel_lista.extend(ti["lista"])
            tel_faces.extend(ti.get("faces", []))
            tel_oitoes.extend(ti.get("oitoes", []))
            z_base_tels.append(float(ti.get("z_base", 0.0)))
            z_cum_tels.append(float(ti.get("z_cumeeira", 0.0)))
            h_cum_tels.append(float(ti.get("h_cumeeira", 0.0)))

        if eh_ativo:
            quadros_portas_tot.extend(mod_p.get("quadros_portas", []))
            quadros_janelas_tot.extend(mod_p.get("quadros_janelas", []))
            rotulos_tot.extend(mod_p.get("rotulos_ambientes", []))
            eletrica_tot.extend(mod_p.get("pontos_eletrica", []))
            moveis_tot.extend(mod_p.get("pontos_moveis", []))
            ilum_tot.extend(mod_p.get("pontos_iluminacao", []))
            hvac_tot.extend(mod_p.get("pontos_hvac", []))
            quadros_tot.extend(mod_p.get("pontos_quadros", []))
            marm_tot.extend(mod_p.get("pontos_marmoraria", []))
            nos_hid_tot.extend(mod_p.get("pontos_nos_hidro", []))
            pts_hid_tot.extend(mod_p.get("pontos_pecas_hidro", []))
        else:
            pref_lbl = f"[{pav.get('nome', pav.get('id', 'Pav'))}]"
            for q in mod_p.get("quadros_portas", []):
                qc = dict(q)
                qc["id"] = f"{pav['id']}__{q['id']}"
                qc["info"] = f"<b>{pref_lbl}</b> {q['id']} — <i>ative este pavimento para editar</i>"
                quadros_portas_tot.append(qc)
            for q in mod_p.get("quadros_janelas", []):
                qc = dict(q)
                qc["id"] = f"{pav['id']}__{q['id']}"
                qc["info"] = f"<b>{pref_lbl}</b> {q['id']} — <i>ative este pavimento para editar</i>"
                quadros_janelas_tot.append(qc)

    ti_ref = modelo_ativo.get("telhado_info", {})
    telhado_merged = {
        "lista": tel_lista,
        "faces": tel_faces,
        "oitoes": tel_oitoes,
        "z_base": min(z_base_tels) if z_base_tels else ti_ref.get("z_base", 3.02),
        "z_cumeeira": max(z_cum_tels) if z_cum_tels else ti_ref.get("z_cumeeira", 3.02),
        "h_cumeeira": max(h_cum_tels) if h_cum_tels else 0.0,
        "tipo_telha": tel_lista[0]["tipo_telha"] if tel_lista else ti_ref.get("tipo_telha", "Telha Colonial"),
        "tipo_geometria": tel_lista[0]["num_aguas"] if tel_lista else "Sem Telhado",
    }

    return {
        "malhas": malhas_tot,
        "telhado_info": telhado_merged,
        "contornos_base": contornos_tot,
        "quadros_portas": quadros_portas_tot,
        "quadros_janelas": quadros_janelas_tot,
        "rotulos_ambientes": rotulos_tot,
        "pontos_eletrica": eletrica_tot,
        "pontos_moveis": moveis_tot,
        "pontos_iluminacao": ilum_tot,
        "pontos_hvac": hvac_tot,
        "pontos_quadros": quadros_tot,
        "pontos_marmoraria": marm_tot,
        "eletrodutos_3d": eletrodutos_tot,
        "pontos_nos_hidro": nos_hid_tot,
        "pontos_pecas_hidro": pts_hid_tot,
        "tubulacoes_3d": tubulacoes_tot,
        "colisoes_mep": colisoes_tot,
        "humanizacao_3d": hum3d_tot,
    }


def renderizar_aba_3d(
    dados: dict,
    cfg: dict,
    modelo_3d_ativo: dict,
    plano_ativo: dict | None,
    m3d_mod,
    mm3d_mod,
    opcoes_ele_4x2: list[str],
    opcoes_ele_4x4: list[str],
) -> None:
    vis_cfg = _garantir_estado_vis_3d(cfg)

    st.caption(
        "Arraste para orbitar • Scroll para zoom • **Clique em qualquer Porta, Janela, Caixa Elétrica, Quadro, Nó/Tê Hidráulico (`HDN:`), Peça Sanitária (`HDP:`), Móvel, Marmoraria ou Ambiente** para editar diretamente no 3D."
    )

    with st.expander("👁️ Controle Rápido de Camadas 3D (Arquitetura, Elétrica, Hidráulica AF/AQ/ESG/AP & Colisões MEP)", expanded=True):
        b1, b2, b3 = st.columns([1.4, 1.1, 1.5])
        b1.button(
            "🎯 Modo Edição Livre (Ocultar Telhados, Paredes, Gesso e Lajes)",
            on_click=_aplicar_preset_edicao,
            args=(cfg,),
            use_container_width=True,
            key="btn_preset_edicao_3d",
        )
        b2.button(
            "👁️ Mostrar Todas as Camadas",
            on_click=_aplicar_preset_completo,
            args=(cfg,),
            use_container_width=True,
            key="btn_preset_completo_3d",
        )
        pavs = dados.get("pavimentos", [])
        empilhar_3d = False
        if len(pavs) > 1:
            empilhar_3d = b3.toggle(
                f"🏢 Empilhar todos os {len(pavs)} pavimentos no 3D",
                value=bool(vis_cfg.get("tog_empilhar_pavimentos_3d", True)),
                key="tog_empilhar_pavimentos_3d",
            )
            vis_cfg["tog_empilhar_pavimentos_3d"] = bool(empilhar_3d)
        else:
            b3.caption("Ative ou desative toda a Hidráulica e cada rede de tubulação separadamente abaixo ou na legenda do 3D.")

        c1, c2, c3, c4, c5, c6, c7, c8, c9 = st.columns(9)
        ver_tel = c1.checkbox("Telhados", key="vis3d_telhado")
        ver_par = c2.checkbox("Paredes 3D", key="vis3d_paredes")
        ver_ges = c3.checkbox("Gesso/Sancas", key="vis3d_gesso")
        ver_lsup = c4.checkbox("Laje Sup.", key="vis3d_laje_sup")
        ver_lpis = c5.checkbox("Laje Piso", key="vis3d_laje_piso")
        ver_est = c6.checkbox("Pilares/Vigas", key="vis3d_estrutura")
        ver_mov = c7.checkbox("Móveis", key="vis3d_moveis")
        ver_inf = c8.checkbox("⚡ Elét./Luz/AC", key="vis3d_infra")
        ver_hid = c9.checkbox("💧 Hidráulica", key="vis3d_hidro")

        h1, h2, h3, h4, h5, h6, h7 = st.columns(7)
        ver_haf = h1.checkbox("🔵 Tubos AF", key="vis3d_hidro_af", disabled=not ver_hid)
        ver_haq = h2.checkbox("🔴 Tubos AQ", key="vis3d_hidro_aq", disabled=not ver_hid)
        ver_hesg = h3.checkbox("🟤 Tubos ESG", key="vis3d_hidro_esg", disabled=not ver_hid)
        ver_hap = h4.checkbox("🟢 Tubos AP", key="vis3d_hidro_ap", disabled=not ver_hid)
        ver_hpec = h5.checkbox("🚿 Nós/Peças", key="vis3d_hidro_pecas", disabled=not ver_hid)
        ver_cftv = h6.checkbox("📹 CFTV", key="vis3d_cftv")
        ver_clash = h7.checkbox("⚠️ Colisões", key="vis3d_clash_mep")
        for _k_vis in _CHAVES_VIS_3D:
            vis_cfg[_k_vis] = bool(st.session_state.get(_k_vis, _CHAVES_VIS_3D[_k_vis]))

    camadas_ocultas: set[str] = set()
    if not ver_tel:
        camadas_ocultas.add("telhado")
    if not ver_par:
        camadas_ocultas.update({"paredes", "vergas"})
    if not ver_ges:
        camadas_ocultas.update({"gesso", "gesso_complexo"})
    if not ver_lsup:
        camadas_ocultas.add("laje_sup")
    if not ver_lpis:
        camadas_ocultas.add("laje_piso")
    if not ver_est:
        camadas_ocultas.update({"pilares", "vigas"})
    if not ver_mov:
        camadas_ocultas.update({"moveis", "bancadas", "moveis_internos", "humanizacao"})
    if not ver_inf:
        camadas_ocultas.update({"eletrica", "iluminacao", "led_indireto", "hvac", "quadros_eletricos", "eletrodutos_3d"})
    if not ver_hid:
        camadas_ocultas.update({"hidro_equipamentos", "hidro_pontos", "hidro_af", "hidro_aq", "hidro_esg", "hidro_ap"})
    else:
        if not ver_haf:
            camadas_ocultas.add("hidro_af")
        if not ver_haq:
            camadas_ocultas.add("hidro_aq")
        if not ver_hesg:
            camadas_ocultas.add("hidro_esg")
        if not ver_hap:
            camadas_ocultas.add("hidro_ap")
        if not ver_hpec:
            camadas_ocultas.update({"hidro_equipamentos", "hidro_pontos"})
    if not ver_cftv:
        camadas_ocultas.add("cftv")
    if not ver_clash:
        camadas_ocultas.add("colisoes_mep")

    modelo_exib = modelo_3d_ativo
    if len(pavs) > 1 and empilhar_3d:
        modelo_exib = construir_modelo_3d_empilhado(dados, cfg, m3d_mod, modelo_3d_ativo)

    sig_fig = inspect.signature(m3d_mod.criar_figura_3d_plotly)
    if "camadas_ocultas" in sig_fig.parameters:
        fig_3d = m3d_mod.criar_figura_3d_plotly(
            modelo_exib,
            plano_corte=plano_ativo,
            camadas_ocultas=camadas_ocultas,
        )
    else:
        fig_3d = m3d_mod.criar_figura_3d_plotly(modelo_exib, plano_corte=plano_ativo)

    st.plotly_chart(fig_3d, use_container_width=True, key="grafico_3d_vistas_bim")
    mm3d_mod.renderizar_ponte_edicao_3d(
        dados,
        opcoes_ele_4x2=opcoes_ele_4x2,
        opcoes_ele_4x4=opcoes_ele_4x4,
    )
