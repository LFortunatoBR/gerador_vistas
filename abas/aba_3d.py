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
    "vis3d_quadros_ele": True,
    "vis3d_eletrodutos": False,
    "vis3d_marmoraria": True,
}


def _garantir_estado_vis_3d() -> None:
    for k, val_pad in _CHAVES_VIS_3D.items():
        if k not in st.session_state:
            st.session_state[k] = val_pad


def _aplicar_preset_edicao() -> None:
    st.session_state["vis3d_telhado"] = False
    st.session_state["vis3d_paredes"] = False
    st.session_state["vis3d_gesso"] = False
    st.session_state["vis3d_laje_sup"] = False
    st.session_state["vis3d_laje_piso"] = False
    st.session_state["vis3d_estrutura"] = True
    st.session_state["vis3d_moveis"] = True
    st.session_state["vis3d_infra"] = True
    st.session_state["vis3d_quadros_ele"] = True
    st.session_state["vis3d_eletrodutos"] = False
    st.session_state["vis3d_marmoraria"] = True


def _aplicar_preset_completo() -> None:
    for k in _CHAVES_VIS_3D:
        st.session_state[k] = True


def _filtrar_ativos_pavimento(pav: dict) -> dict:
    return {
        **pav,
        "esquadrias": [e for e in pav.get("esquadrias", []) if e.get("ativa", True)],
        "eletrica": [el for el in pav.get("eletrica", []) if el.get("ativa", True)],
        "moveis": [m for m in pav.get("moveis", []) if m.get("ativo", True)],
        "gesso_complexo": [g for g in pav.get("gesso_complexo", []) if g.get("ativo", True)],
        "iluminacao": [il for il in pav.get("iluminacao", []) if il.get("ativo", True)],
        "hvac": [eq for eq in pav.get("hvac", []) if eq.get("ativo", True)],
        "marmoraria": [mr for mr in pav.get("marmoraria", []) if mr.get("ativo", True)],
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
    ilum_tot = []
    hvac_tot = []
    quadros_tot = []
    marm_tot = []
    alims_tot = []
    circs_tot = []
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
            ed_p = mod_p.get("eletrodutos_3d", {})
            alims_tot.extend(ed_p.get("alimentadores", []))
            circs_tot.extend(ed_p.get("circuitos", []))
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
        "eletrodutos_3d": {"alimentadores": alims_tot, "circuitos": circs_tot},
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
    _garantir_estado_vis_3d()

    st.caption(
        "Arraste para orbitar • Scroll para zoom • **Clique em qualquer linha azul (Janela), laranja (Porta), caixa vermelha (Elétrica), marcador verde (Móvel) ou marcador do Ambiente** para editar diretamente na tela."
    )

    with st.expander("👁️ Controle Rápido de Camadas 3D (Ocultar Telhados, Paredes, Gesso e Lajes para Editar)", expanded=True):
        b1, b2, b3 = st.columns([1.4, 1.1, 1.5])
        b1.button(
            "🎯 Modo Edição Livre (Ocultar Telhados, Paredes, Gesso e Lajes)",
            on_click=_aplicar_preset_edicao,
            use_container_width=True,
            key="btn_preset_edicao_3d",
        )
        b2.button(
            "👁️ Mostrar Todas as Camadas",
            on_click=_aplicar_preset_completo,
            use_container_width=True,
            key="btn_preset_completo_3d",
        )
        pavs = dados.get("pavimentos", [])
        empilhar_3d = False
        if len(pavs) > 1:
            empilhar_3d = b3.toggle(
                f"🏢 Empilhar todos os {len(pavs)} pavimentos no 3D",
                value=True,
                key="tog_empilhar_pavimentos_3d",
            )
        else:
            b3.caption("Dica: você também pode clicar na legenda à direita do 3D para ocultar cada camada ou telhado individualmente.")

        r1c1, r1c2, r1c3, r1c4, r1c5 = st.columns(5)
        ver_tel = r1c1.checkbox("Telhados", key="vis3d_telhado")
        ver_par = r1c2.checkbox("Paredes 3D", key="vis3d_paredes")
        ver_ges = r1c3.checkbox("Gesso/Sancas", key="vis3d_gesso")
        ver_lsup = r1c4.checkbox("Laje Superior", key="vis3d_laje_sup")
        ver_lpis = r1c5.checkbox("Laje Piso", key="vis3d_laje_piso")

        r2c1, r2c2, r2c3, r2c4, r2c5, r2c6 = st.columns(6)
        ver_est = r2c1.checkbox("Pilares/Vigas", key="vis3d_estrutura")
        ver_mov = r2c2.checkbox("Móveis", key="vis3d_moveis")
        ver_mar = r2c3.checkbox("Marmoraria", key="vis3d_marmoraria")
        ver_inf = r2c4.checkbox("Elét./Luz/AC", key="vis3d_infra")
        ver_qds = r2c5.checkbox("Quadros Elét.", key="vis3d_quadros_ele")
        ver_edut = r2c6.checkbox("Eletrodutos 3D", key="vis3d_eletrodutos")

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
        camadas_ocultas.update({"moveis", "bancadas", "moveis_internos"})
    if not ver_inf:
        camadas_ocultas.update({"eletrica", "iluminacao", "led_indireto", "hvac"})
    if not ver_qds:
        camadas_ocultas.add("quadros_eletricos")
    if not ver_edut:
        camadas_ocultas.add("eletrodutos_3d")
    if not ver_mar:
        camadas_ocultas.add("marmoraria")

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
