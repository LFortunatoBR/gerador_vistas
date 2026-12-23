import pandas as pd
import streamlit as st

from core import projeto_schema as pschema


def _incrementar_versoes_editores():
    for k in (
        "versao_editor_esq",
        "versao_editor_amb",
        "versao_editor_tel",
        "versao_editor_ele",
        "versao_editor_mov",
    ):
        st.session_state[k] = st.session_state.get(k, 0) + 1


def aplicar_dxf_no_pavimento_ativo(
    dados_atual: dict,
    dados_novos: dict,
    cfg: dict,
    preservar_moveis: bool = True,
) -> dict:
    """
    Atualiza apenas o pavimento ativo com os dados recém-lidos/sincronizados do DXF,
    preservando integralmente os demais pavimentos em `dados_atual['pavimentos']`.
    """
    pschema.garantir_estrutura_projeto(dados_atual, cfg)
    pavs_salvos = dados_atual["pavimentos"]
    ativo_id = dados_atual["pavimento_ativo_id"]
    moveis_ant = list(dados_atual.get("moveis", []))
    gesso_ant = list(dados_atual.get("gesso_complexo", []))
    ilum_ant = list(dados_atual.get("iluminacao", []))
    hvac_ant = list(dados_atual.get("hvac", []))
    vazios_ant = list(dados_atual.get("vazios_laje", []))

    dados_atual.clear()
    dados_atual.update(dados_novos)
    dados_atual["pavimentos"] = pavs_salvos
    dados_atual["pavimento_ativo_id"] = ativo_id

    if preservar_moveis and not dados_atual.get("moveis"):
        dados_atual["moveis"] = moveis_ant
    dados_atual.setdefault("gesso_complexo", gesso_ant)
    dados_atual.setdefault("iluminacao", ilum_ant)
    dados_atual.setdefault("hvac", hvac_ant)
    dados_atual.setdefault("vazios_laje", vazios_ant)

    pschema.sincronizar_pavimento_ativo(dados_atual, cfg)
    return dados_atual


def renderizar_painel_pavimentos(dados: dict, cfg: dict, limpar_cache_fn=None) -> dict:
    """
    Renderiza a barra de seleção de pavimento ativo e o gerenciador de múltiplos pavimentos
    (adição de 2º pavimento/superior, empilhamento automático de cotas Z e remoção).
    """
    pschema.garantir_estrutura_projeto(dados, cfg)
    pavs = sorted(dados.get("pavimentos", []), key=lambda p: int(p.get("ordem", 1)))
    pav_ativo = pschema.obter_pavimento_ativo(dados)
    pav_ativo_id = pav_ativo.get("id", "PAV_01")

    ids_pavs = [p["id"] for p in pavs]
    rotulos_pavs = {
        p["id"]: f"{p['nome']}  (Piso {float(p['z_piso_base']):+.2f}m → Laje {float(p['nivel_laje_sup']):+.2f}m)"
        for p in pavs
    }

    c_sel, c_info = st.columns([1.8, 1.2])
    idx_atual = ids_pavs.index(pav_ativo_id) if pav_ativo_id in ids_pavs else 0
    escolhido_id = c_sel.selectbox(
        "🏢 Pavimento Ativo em Edição:",
        options=ids_pavs,
        index=idx_atual,
        format_func=lambda pid: rotulos_pavs.get(pid, pid),
        key="sel_pavimento_ativo_topo",
    )

    if escolhido_id != pav_ativo_id:
        pav_ativo["operacoes_ambientes"] = list(st.session_state.get("operacoes_ambientes", []))
        if pschema.trocar_pavimento_ativo(dados, cfg, escolhido_id):
            novo_ativo = pschema.obter_pavimento_ativo(dados)
            st.session_state.operacoes_ambientes = list(novo_ativo.get("operacoes_ambientes", []))
            st.session_state.historico_ambientes = []
            _incrementar_versoes_editores()
            if callable(limpar_cache_fn):
                limpar_cache_fn()
            st.toast(f"Alternado para: {novo_ativo['nome']}", icon="🏢")
            st.rerun()

    c_info.markdown(
        f"<div style='padding-top:28px; font-size:13px; color:#94a3b8;'>"
        f"Total de pavimentos: <b style='color:#38bdf8;'>{len(pavs)}</b> • "
        f"Cota piso ativo: <b style='color:#f8fafc;'>{float(cfg['nivel_piso_base']):+.2f} m</b>"
        f"</div>",
        unsafe_allow_html=True,
    )

    with st.expander("🏗️ Gerenciar Pavimentos (Adicionar 2º Pavimento / Empilhar Cotas Z)", expanded=False):
        st.caption(
            "Cada pavimento possui sua própria planta DXF, paredes, esquadrias, ambientes, móveis, gesso e elétrica. "
            "Ao adicionar um **2º Pavimento**, a cota do piso já nasce alinhada ao topo da laje do pavimento inferior; "
            "em seguida, suba o DXF do pavimento superior na barra lateral e clique em **Sincronizar DXF** ou **Re-ler DXF do Zero**."
        )

        resumo = pschema.listar_resumo_pavimentos(dados)
        df_pav = pd.DataFrame(resumo)
        st.dataframe(
            df_pav[["id", "nome", "z_piso_base", "nivel_laje_sup", "pe_direito", "espessura_laje_sup", "qtd_ambientes", "qtd_esquadrias", "qtd_moveis"]],
            use_container_width=True,
            hide_index=True,
            column_config={
                "id": "ID",
                "nome": "Pavimento",
                "z_piso_base": st.column_config.NumberColumn("Piso Z (m)", format="%.2f"),
                "nivel_laje_sup": st.column_config.NumberColumn("Fundo Laje (m)", format="%.2f"),
                "pe_direito": st.column_config.NumberColumn("Pé-Dir. Laje (m)", format="%.2f"),
                "espessura_laje_sup": st.column_config.NumberColumn("Esp. Laje (m)", format="%.2f"),
                "qtd_ambientes": "Amb.",
                "qtd_esquadrias": "Esq.",
                "qtd_moveis": "Móveis",
            },
        )

        st.markdown("**➕ Adicionar Novo Pavimento Acima:**")
        ca1, ca2, ca3, ca4 = st.columns([1.4, 0.9, 0.9, 1.3])
        prox_num = len(pavs) + 1
        nome_novo_pav = ca1.text_input("Nome do Novo Pavimento", value=f"{prox_num}º Pavimento", key="inp_nome_novo_pav")
        pd_novo_pav = ca2.number_input("Pé-Direito até Laje (m)", 2.20, 6.00, 2.90, 0.05, key="inp_pd_novo_pav")
        esp_novo_pav = ca3.number_input("Esp. Laje Sup. (m)", 0.05, 0.40, 0.12, 0.01, key="inp_esp_novo_pav")
        copiar_pil = ca4.checkbox("Copiar pilares (prumada)", value=True, key="chk_cop_pil_pav")
        copiar_par = ca4.checkbox("Copiar paredes do pavimento abaixo", value=False, key="chk_cop_par_pav")

        b1, b2, b3 = st.columns([1.4, 1.2, 1.0])
        if b1.button("➕ Criar e Ativar Pavimento Superior", type="primary", use_container_width=True, key="btn_add_pav_sup"):
            pav_ativo["operacoes_ambientes"] = list(st.session_state.get("operacoes_ambientes", []))
            novo_p = pschema.adicionar_pavimento_superior(
                dados,
                cfg,
                nome=nome_novo_pav,
                pe_direito_laje=pd_novo_pav,
                espessura_laje_sup=esp_novo_pav,
                copiar_pilares=copiar_pil,
                copiar_paredes_externas=copiar_par,
                ativar_imediatamente=True,
            )
            st.session_state.operacoes_ambientes = []
            st.session_state.historico_ambientes = []
            _incrementar_versoes_editores()
            if callable(limpar_cache_fn):
                limpar_cache_fn()
            st.toast(f"'{novo_p['nome']}' criado na cota Z={novo_p['z_piso_base']:+.2f}m!", icon="🏗️")
            st.rerun()

        if b2.button("🔄 Recalcular Cotas Empilhadas", use_container_width=True, key="btn_recalc_cotas_pav"):
            pschema.recalcular_cotas_empilhadas(dados, cfg)
            if callable(limpar_cache_fn):
                limpar_cache_fn()
            st.toast("Cotas Z de todos os pavimentos realinhadas!", icon="✅")
            st.rerun()

        if len(pavs) > 1:
            if b3.button(f"🗑️ Remover '{pav_ativo['nome']}'", use_container_width=True, key="btn_rem_pav_ativo"):
                ok_rem, msg_rem = pschema.remover_pavimento(dados, cfg, pav_ativo_id)
                if ok_rem:
                    st.session_state.operacoes_ambientes = list(pschema.obter_pavimento_ativo(dados).get("operacoes_ambientes", []))
                    st.session_state.historico_ambientes = []
                    _incrementar_versoes_editores()
                    if callable(limpar_cache_fn):
                        limpar_cache_fn()
                    st.toast(msg_rem, icon="🗑️")
                    st.rerun()
                else:
                    st.warning(msg_rem)

    return pschema.obter_pavimento_ativo(dados)
