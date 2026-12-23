import streamlit as st

from core import projeto_schema as pschema


def _filtrar_ativos_pavimento(pav: dict) -> dict:
    return {
        **pav,
        "esquadrias": [e for e in pav.get("esquadrias", []) if e.get("ativa", True)],
        "eletrica": [el for el in pav.get("eletrica", []) if el.get("ativa", True)],
        "moveis": [m for m in pav.get("moveis", []) if m.get("ativo", True)],
        "telhados": [
            t for t in pav.get("telhados", [])
            if t.get("ativo", True) and t.get("num_aguas") != "Sem Telhado"
        ],
    }


def construir_modelo_3d_empilhado(dados: dict, cfg: dict, m3d_mod, modelo_ativo: dict) -> dict:
    """
    Combina as malhas 3D de todos os pavimentos ativos empilhados em suas respectivas cotas Z.
    Os elementos clicáveis editáveis pertencem ao pavimento ativo; portas/janelas dos demais
    pavimentos permanecem visíveis com ID prefixado para evitar conflito de edição.
    """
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
    tel_lista = []
    tel_faces = []
    tel_oitoes = []
    z_base_tels = []
    z_cum_tels = []
    h_cum_tels = []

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
    """Renderiza a aba Maquete 3D com suporte a visualização empilhada multi-pavimentos e edição por clique."""
    st.caption(
        "Arraste para orbitar • Scroll para zoom • **Clique em qualquer linha azul (Janela), laranja (Porta), caixa vermelha (Elétrica), marcador verde (Móvel) ou marcador do Ambiente** para editar diretamente na tela."
    )

    pavs = dados.get("pavimentos", [])
    modelo_exib = modelo_3d_ativo
    if len(pavs) > 1:
        empilhar_3d = st.toggle(
            f"🏢 Exibir todos os {len(pavs)} pavimentos empilhados no 3D (edição direta no pavimento ativo)",
            value=True,
            key="tog_empilhar_pavimentos_3d",
        )
        if empilhar_3d:
            modelo_exib = construir_modelo_3d_empilhado(dados, cfg, m3d_mod, modelo_3d_ativo)

    fig_3d = m3d_mod.criar_figura_3d_plotly(modelo_exib, plano_corte=plano_ativo)
    st.plotly_chart(fig_3d, use_container_width=True, key="grafico_3d_vistas_bim")
    mm3d_mod.renderizar_ponte_edicao_3d(
        dados,
        opcoes_ele_4x2=opcoes_ele_4x2,
        opcoes_ele_4x4=opcoes_ele_4x4,
    )
