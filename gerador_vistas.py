import copy
import hashlib
import inspect
import io
import json
import math
import re
import zipfile
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components

import motor_3d_ifc as m3d
import motor_db_neon as db
import motor_dxf as mdxf
import motor_esquadrias as mesq
import motor_moveis as mmov
import motor_vistas_cortes as mvc

st.set_page_config(
    page_title="Gerador BIM 3D, Vistas, Cortes & Fachadas (DXF/IFC)",
    page_icon="🏛️",
    layout="wide",
    initial_sidebar_state="expanded",
)

if "dxf_bytes" not in st.session_state:
    st.session_state.dxf_bytes = None
if "dxf_hash" not in st.session_state:
    st.session_state.dxf_hash = ""
if "inspecao" not in st.session_state:
    st.session_state.inspecao = None
if "dados_planta" not in st.session_state:
    st.session_state.dados_planta = None
if "cortes_personalizados" not in st.session_state:
    st.session_state.cortes_personalizados = []
if "operacoes_ambientes" not in st.session_state:
    st.session_state.operacoes_ambientes = []
if "versao_editor_esq" not in st.session_state:
    st.session_state.versao_editor_esq = 0
if "versao_editor_amb" not in st.session_state:
    st.session_state.versao_editor_amb = 0
if "versao_editor_tel" not in st.session_state:
    st.session_state.versao_editor_tel = 0
if "versao_editor_ele" not in st.session_state:
    st.session_state.versao_editor_ele = 0
if "versao_editor_mov" not in st.session_state:
    st.session_state.versao_editor_mov = 0
if "versao_widgets_dxf" not in st.session_state:
    st.session_state.versao_widgets_dxf = 0
if "historico_ambientes" not in st.session_state:
    st.session_state.historico_ambientes = []
if "ultimo_cmd_3d_proc" not in st.session_state:
    st.session_state.ultimo_cmd_3d_proc = ""
if "resumo_sync_dxf" not in st.session_state:
    st.session_state.resumo_sync_dxf = ""
if "lote_export_cache" not in st.session_state:
    st.session_state.lote_export_cache = None
if "lote_cortes_cache" not in st.session_state:
    st.session_state.lote_cortes_cache = None
if "cfg_global" not in st.session_state:
    st.session_state.cfg_global = {}


OPCOES_TELHA = [
    "Telha Colonial",
    "Telha Metálica Trapezoidal",
    "Telha Sanduíche",
]

OPCOES_AGUAS = [
    "1 Água",
    "2 Águas",
    "4 Águas",
    "Sem Telhado",
]

OPCOES_DIRECAO_QUEDA = [
    "Norte (+Y)",
    "Sul (-Y)",
    "Leste (+X)",
    "Oeste (-X)",
    "Norte / Sul (Cumeeira X)",
    "Leste / Oeste (Cumeeira Y)",
    "4 Lados (Perimetral)",
]

OPCOES_MODO_ALTURA_TEL = [
    "Por Inclinação (%)",
    "Por Altura Fixa (m)",
    "Por Cumeeira e Pontas (Z)",
]

OPCOES_FUNCAO_ELE_4X2 = [
    "Tomada Simples",
    "Tomada Dupla",
    "Tomada Tripla",
    "Tomada + USB",
    "2 Tomadas + USB Central",
    "Interruptor Simples",
    "Interruptor Duplo",
    "Interruptor Triplo",
    "Interruptor + Tomada",
    "Interruptor Duplo + Tomada",
    "Campainha",
    "Caixa Cega",
    "Rede",
    "Telefone",
    "Antena TV",
]

OPCOES_FUNCAO_ELE_4X4 = OPCOES_FUNCAO_ELE_4X2 + [
    "4 Interruptores + Tomada",
    "4 Interruptores + 2 Tomadas",
    "5 Interruptores",
    "6 Interruptores",
    "Dados + Interfone",
    "Rede + Antena TV",
]

def _garantir_estrutura_cfg():
    cfg_atual = st.session_state.cfg_global
    cfg_atual.setdefault("nivel_piso_base", 0.00)
    cfg_atual.setdefault("espessura_laje_piso", 0.12)
    cfg_atual.setdefault("nivel_laje_sup", 2.90)
    cfg_atual.setdefault("espessura_laje_sup", 0.12)
    cfg_atual.setdefault(
        "entrada_dxf",
        {
            "unidade": "Metros (1.0)",
            "exigir_vao_aberto_janelas": True,
            "mapa_layers": {},
        },
    )
    cfg_atual["entrada_dxf"].setdefault("unidade", "Metros (1.0)")
    cfg_atual["entrada_dxf"].setdefault("exigir_vao_aberto_janelas", True)
    cfg_atual["entrada_dxf"].setdefault("mapa_layers", {})
    cfg_atual.setdefault(
        "padrao_esquadrias",
        {
            "soleira_porta": 0.02,
            "altura_porta": 2.10,
            "peitoril_janela": 1.00,
            "altura_janela": 1.20,
            "altura_verga": 0.10,
            "extensao_verga": 0.30,
        },
    )
    cfg_atual.setdefault(
        "telhado",
        {
            "tipo_geometria": "2 Águas (Cumeeira X)",
            "tipo_telha": "Telha Colonial",
            "modo_altura": "Por Inclinação (%)",
            "inclinacao_pct": 32.0,
            "altura_cumeeira": 1.30,
            "beiral": 0.00,
            "direcao_queda": "Norte / Sul (Cumeeira X)",
        },
    )
    cfg_atual["telhado"].setdefault("direcao_queda", "Norte / Sul (Cumeeira X)")
    cfg_atual["telhado"].setdefault("cortar_paredes_colunas", True)
    cfg_atual.setdefault(
        "simbolo_vista",
        {
            "prefixo": "VISTA",
            "numero_inicial": 1,
            "sequencial_global": False,
        },
    )
    cfg_atual.setdefault("layers_saida", {k: v[0] for k, v in mvc.LAYERS_PADRAO_SAIDA.items()})
    cfg_atual.setdefault("opcoes_dxf", dict(mvc.OPCOES_DXF_PADRAO))
    for k_op, v_op in mvc.OPCOES_DXF_PADRAO.items():
        cfg_atual["opcoes_dxf"].setdefault(k_op, v_op)
    for k_ly, (v_ly, _) in mvc.LAYERS_PADRAO_SAIDA.items():
        cfg_atual["layers_saida"].setdefault(k_ly, v_ly)


_garantir_estrutura_cfg()


def _limpar_cache_lotes():
    st.session_state.lote_export_cache = None
    st.session_state.lote_cortes_cache = None


def _nome_seguro_arquivo(texto: str) -> str:
    limpo = mdxf.normalizar_texto(texto)
    limpo = re.sub(r"[^A-Za-z0-9]+", "_", limpo).strip("_")
    return limpo or "VISTA"


def _chamar_processar_planta_dxf(dxf_bytes: bytes, mapa_layers: dict, **kwargs) -> dict:
    """Chama mdxf.processar_planta_dxf enviando apenas os parâmetros aceitos pela assinatura atual."""
    sig = inspect.signature(mdxf.processar_planta_dxf)
    aceita_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values())
    if aceita_var_kw:
        return mdxf.processar_planta_dxf(dxf_bytes, mapa_layers, **kwargs)
    filtrados = {k: v for k, v in kwargs.items() if k in sig.parameters}
    return mdxf.processar_planta_dxf(dxf_bytes, mapa_layers, **filtrados)


def _chamar_mesclar_projeto_dxf(dados_antigos: dict, dados_novos: dict, operacoes_ambientes: list, reaplicar_ops: bool):
    sig = inspect.signature(mdxf.mesclar_projeto_dxf)
    kwargs = {}
    if "operacoes_ambientes" in sig.parameters:
        kwargs["operacoes_ambientes"] = operacoes_ambientes
    if "reaplicar_ops_ambientes" in sig.parameters:
        kwargs["reaplicar_ops_ambientes"] = reaplicar_ops
    return mdxf.mesclar_projeto_dxf(dados_antigos, dados_novos, **kwargs)


def _sugerir_layers_telhado(layers_disp: list[str], sugestoes: dict) -> list[str]:
    if sugestoes.get("telhados"):
        return list(sugestoes["telhados"])
    if sugestoes.get("telhado"):
        return list(sugestoes["telhado"])
    out = []
    for ly in layers_disp:
        ln = mdxf.normalizar_texto(ly)
        if any(k in ln for k in ["TELH", "COBERT", "ROOF", "CUMEEIR", "AGUA", "BEIRAL"]) and not any(
            ex in ln for ex in ["COTA", "TEXT", "DIM", "HIDR", "ESG"]
        ):
            out.append(ly)
    return out


def _normalizar_num_aguas_str(valor) -> str:
    s = str(valor or "2 Águas").strip()
    if s in ("0", "Sem Telhado") or "SEM" in s.upper():
        return "Sem Telhado"
    if s.startswith("1") or "1 AGUA" in mdxf.normalizar_texto(s):
        return "1 Água"
    if s.startswith("4") or "4 AGUA" in mdxf.normalizar_texto(s):
        return "4 Águas"
    return "2 Águas"


def _num_aguas_para_int(num_aguas_str: str) -> int:
    if num_aguas_str == "1 Água":
        return 1
    if num_aguas_str == "2 Águas":
        return 2
    if num_aguas_str == "4 Águas":
        return 4
    return 0


def _sincronizar_aliases_telhado(t: dict, z_topo_laje: float):
    """Mantém o contrato padronizado (4 casas decimais, pontas individuais e cumeeira X/Y) e aliases legados."""
    mdxf.normalizar_telhado_dict(t, z_topo_laje=z_topo_laje)
    num_str = t["num_aguas"]
    num_int = _num_aguas_para_int(num_str)
    if "aguas" in t and isinstance(t["aguas"], str):
        t["aguas"] = num_str
    else:
        t["aguas"] = num_int

    dir_q = t["direcao_queda"]
    t["direcao"] = dir_q

    if num_str == "Sem Telhado":
        t["tipo_geometria"] = "Sem Telhado"
    elif num_str == "1 Água":
        t["tipo_geometria"] = "1 Água"
    elif num_str == "4 Águas":
        t["tipo_geometria"] = "4 Águas"
    else:
        du = mdxf.normalizar_texto(dir_q)
        if "LESTE" in du or "OESTE" in du or "CUMEEIRA Y" in du:
            t["tipo_geometria"] = "2 Águas (Cumeeira Y)"
        else:
            t["tipo_geometria"] = "2 Águas (Cumeeira X)"

    t["inclinacao"] = t["inclinacao_pct"]
    t["h_cumeeira"] = t["altura_cumeeira"]
    t["nivel_base"] = t["z_base"]


def _garantir_telhados_estrutura(dados_atual: dict, cfg_atual: dict):
    z_topo_laje = float(cfg_atual.get("nivel_laje_sup", 2.90)) + float(cfg_atual.get("espessura_laje_sup", 0.12))
    dados_atual.setdefault("telhados", [])
    for i, t in enumerate(dados_atual["telhados"], start=1):
        t.setdefault("id", f"TEL_{i:02d}")
        t.setdefault("nome", f"Telhado {i:02d}")
        t.setdefault("area", 0.0)
        poly = t.get("poligono", [])
        if poly and "bounds" not in t:
            xs = [p[0] for p in poly]
            ys = [p[1] for p in poly]
            t["bounds"] = [round(min(xs), 4), round(min(ys), 4), round(max(xs), 4), round(max(ys), 4)]
        if "bounds" in t and ("cx" not in t or "cy" not in t):
            bx0, by0, bx1, by1 = t["bounds"]
            t["cx"] = round(0.5 * (bx0 + bx1), 4)
            t["cy"] = round(0.5 * (by0 + by1), 4)
        _sincronizar_aliases_telhado(t, z_topo_laje)


def _estimar_resumo_telhado(t: dict, z_topo_laje: float | None = None) -> tuple[float, float]:
    """Calcula (altura_cumeeira_resultante_m, inclinacao_max_pct) com 4 casas decimais."""
    z_ref = float(t.get("z_base", 3.02)) if z_topo_laje is None else float(z_topo_laje)
    analise = mdxf.calcular_analise_telhado(t, z_topo_laje=z_ref)
    return round(float(analise["h_cumeeira"]), 4), round(float(analise["inclinacao_efetiva_pct"]), 2)


def _criar_figura_telhados_2d_plotly(dados_atual: dict, cfg_atual: dict | None = None) -> go.Figure:
    """Mapa 2D dos polígonos de telhado com posição real da cumeeira (X, Y) e inclinações por água."""
    return mvc.criar_figura_telhados_2d_plotly(dados_atual, cfg_atual or st.session_state.get("cfg_global", {}))


def _gerar_dxf_ambiente_completo(
    dados_ativos: dict,
    cfg_atual: dict,
    telhado_info: dict,
    amb_obj: dict,
    planos_do_amb: list[dict],
    opc: dict,
    incluir_planta_chave: bool = True,
) -> bytes:
    """Gera um único arquivo DXF contendo todas as 4 vistas internas de um ambiente lado a lado."""
    vistas_amb = [
        mvc.gerar_vista_ou_corte(dados_ativos, cfg_atual, telhado_info, p, opcoes_dxf=opc)
        for p in planos_do_amb
    ]
    dados_chave_amb = {**dados_ativos, "ambientes": [amb_obj]}
    num_ini_amb = planos_do_amb[0].get("numero", cfg_atual["simbolo_vista"]["numero_inicial"]) if planos_do_amb else 1
    return mvc.exportar_vistas_dxf(
        vistas_amb,
        cfg_atual["layers_saida"],
        dados_planta=dados_chave_amb,
        incluir_planta_chave=incluir_planta_chave,
        prefixo_vista=cfg_atual["simbolo_vista"]["prefixo"],
        num_inicial=num_ini_amb,
        sequencial_global=False,
        colunas_grade=4,
        opcoes_dxf=opc,
    )


def _gerar_pacote_lote_dxf_e_zip(
    dados_ativos: dict,
    cfg_atual: dict,
    telhado_info: dict,
    opc: dict,
    nomes_ambientes: list[str],
    incluir_ambs: bool = True,
    incluir_fachadas: bool = False,
    incluir_cortes: bool = False,
    cortes_salvos: list[dict] | None = None,
    incluir_planta_chave: bool = True,
    colunas_grade: int = 4,
) -> dict:
    sv = cfg_atual["simbolo_vista"]
    set_ambs = set(nomes_ambientes)
    ambs_filtrados = [a for a in dados_ativos.get("ambientes", []) if a["nome"] in set_ambs]
    dados_filtrados = {**dados_ativos, "ambientes": ambs_filtrados}

    planos_todos_amb = (
        mvc.gerar_planos_ambientes_lote(
            dados_filtrados,
            prefixo=sv["prefixo"],
            num_inicial=sv["numero_inicial"],
            sequencial_global=sv["sequencial_global"],
        )
        if incluir_ambs
        else []
    )

    planos_fach = mvc.gerar_planos_fachadas(dados_ativos) if incluir_fachadas else []
    planos_cort = list(cortes_salvos or []) if incluir_cortes else []

    planos_lote_unico = planos_todos_amb + planos_fach + planos_cort
    if not planos_lote_unico:
        return {"qtd_vistas": 0, "qtd_ambientes": 0, "qtd_arquivos_zip": 0, "dxf_unico": b"", "zip_separado": b""}

    vistas_unicas = [
        mvc.gerar_vista_ou_corte(dados_ativos, cfg_atual, telhado_info, p, opcoes_dxf=opc)
        for p in planos_lote_unico
    ]
    dxf_unico = mvc.exportar_vistas_dxf(
        vistas_unicas,
        cfg_atual["layers_saida"],
        dados_planta=dados_filtrados if incluir_ambs else dados_ativos,
        incluir_planta_chave=incluir_planta_chave,
        prefixo_vista=sv["prefixo"],
        num_inicial=sv["numero_inicial"],
        sequencial_global=sv["sequencial_global"],
        colunas_grade=colunas_grade,
        opcoes_dxf=opc,
    )

    buf_zip = io.BytesIO()
    qtd_arquivos = 0
    with zipfile.ZipFile(buf_zip, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        if incluir_ambs:
            for idx_a, amb in enumerate(ambs_filtrados, start=1):
                planos_a = [p for p in planos_todos_amb if p["ambiente_alvo"] == amb["nome"]]
                if not planos_a:
                    continue
                bytes_a = _gerar_dxf_ambiente_completo(
                    dados_ativos,
                    cfg_atual,
                    telhado_info,
                    amb,
                    planos_a,
                    opc,
                    incluir_planta_chave=incluir_planta_chave,
                )
                nome_arq = f"{idx_a:02d}_{_nome_seguro_arquivo(amb['nome'])}_4_VISTAS.dxf"
                zf.writestr(nome_arq, bytes_a)
                qtd_arquivos += 1

        if planos_fach:
            vistas_f = [
                mvc.gerar_vista_ou_corte(dados_ativos, cfg_atual, telhado_info, p, opcoes_dxf=opc)
                for p in planos_fach
            ]
            bytes_f = mvc.exportar_vistas_dxf(
                vistas_f,
                cfg_atual["layers_saida"],
                incluir_planta_chave=False,
                colunas_grade=2,
                opcoes_dxf=opc,
            )
            zf.writestr("FACHADAS_EXTERNAS.dxf", bytes_f)
            qtd_arquivos += 1

        if planos_cort:
            vistas_c = [
                mvc.gerar_vista_ou_corte(dados_ativos, cfg_atual, telhado_info, p, opcoes_dxf=opc)
                for p in planos_cort
            ]
            bytes_c = mvc.exportar_vistas_dxf(
                vistas_c,
                cfg_atual["layers_saida"],
                incluir_planta_chave=False,
                colunas_grade=2,
                opcoes_dxf=opc,
            )
            zf.writestr("CORTES_GERAIS.dxf", bytes_c)
            qtd_arquivos += 1

    return {
        "qtd_vistas": len(vistas_unicas),
        "qtd_ambientes": len(ambs_filtrados) if incluir_ambs else 0,
        "qtd_arquivos_zip": qtd_arquivos,
        "dxf_unico": dxf_unico,
        "zip_separado": buf_zip.getvalue(),
    }


def _salvar_snapshot_ambientes(dados_atual: dict):
    hist = st.session_state.historico_ambientes
    hist.append(
        (
            copy.deepcopy(dados_atual["ambientes"]),
            copy.deepcopy(st.session_state.operacoes_ambientes),
        )
    )
    if len(hist) > 10:
        hist.pop(0)


def _renomear_ambiente_em_todo_projeto(dados_atual: dict, nome_antigo: str, nome_novo: str) -> str:
    """Renomeia o ambiente e propaga o novo nome para todas as esquadrias e pontos elétricos."""
    novo = (nome_novo or "").strip()[:32]
    if not novo or not nome_antigo or novo == nome_antigo:
        return nome_antigo

    nomes_outros = {a["nome"] for a in dados_atual.get("ambientes", []) if a["nome"] != nome_antigo}
    if novo in nomes_outros:
        base = novo
        n = 2
        while f"{base[:28]} {n}" in nomes_outros:
            n += 1
        novo = f"{base[:28]} {n}"

    for a in dados_atual.get("ambientes", []):
        if a["nome"] == nome_antigo:
            a["nome"] = novo
    for e in dados_atual.get("esquadrias", []):
        if e.get("ambiente") == nome_antigo:
            e["ambiente"] = novo
    for el in dados_atual.get("eletrica", []):
        if el.get("ambiente") == nome_antigo:
            el["ambiente"] = novo
    for mov in dados_atual.get("moveis", []):
        if mov.get("ambiente") == nome_antigo:
            mov["ambiente"] = novo
    return novo


def _processar_comando_edicao_3d(dados_atual: dict) -> bool:
    """Processa o payload JSON enviado pelo modal flutuante no gráfico 3D."""
    raw = st.session_state.get("bridge_3d_edit_input", "")
    if not raw or raw == st.session_state.get("ultimo_cmd_3d_proc", ""):
        return False

    st.session_state.ultimo_cmd_3d_proc = raw
    try:
        cmd = json.loads(raw)
    except Exception:
        return False

    acao = cmd.get("action")
    if acao == "EDIT_ESQ":
        eid = str(cmd.get("id", ""))
        esq_alvo = next((e for e in dados_atual.get("esquadrias", []) if e["id"] == eid), None)
        if not esq_alvo:
            return False

        tipo_novo = "Porta" if cmd.get("tipo") == "Porta" else "Janela"
        amb_sel = str(cmd.get("ambiente_sel", "")).strip()
        novo_nome_amb = str(cmd.get("novo_nome_amb", "")).strip()
        altura_n = max(0.30, min(4.00, float(cmd.get("altura", esq_alvo["altura"]))))
        larg_n = max(0.35, min(5.00, float(cmd.get("largura", esq_alvo["largura"]))))
        peit_sol_n = max(0.0, min(3.00, float(cmd.get("peit_sol", 0.0))))
        ativa_n = bool(cmd.get("ativa", True))
        aplicar_amb = bool(cmd.get("aplicar_ambiente", False))

        amb_final = amb_sel
        if amb_sel and novo_nome_amb and novo_nome_amb != amb_sel:
            amb_final = _renomear_ambiente_em_todo_projeto(dados_atual, amb_sel, novo_nome_amb)

        tipologia_n = str(cmd.get("tipologia", esq_alvo.get("tipologia", ""))).strip()
        material_n = str(cmd.get("material", esq_alvo.get("material", ""))).strip()
        sentido_n = str(cmd.get("sentido_abertura", esq_alvo.get("sentido_abertura", "Direita"))).strip()
        bandeira_n = bool(cmd.get("bandeira_fixa", esq_alvo.get("bandeira_fixa", False)))
        alt_band_n = max(0.0, min(1.20, float(cmd.get("altura_bandeira", esq_alvo.get("altura_bandeira", 0.35 if bandeira_n else 0.0)))))
        obs_manual_n = str(cmd.get("obs_manual", esq_alvo.get("obs_manual", ""))).strip()

        esq_alvo["tipo"] = tipo_novo
        esq_alvo["ambiente"] = amb_final
        esq_alvo["altura"] = round(altura_n, 3)
        esq_alvo["largura"] = round(larg_n, 3)
        esq_alvo["ativa"] = ativa_n
        if tipo_novo == "Porta":
            esq_alvo["soleira"] = round(peit_sol_n, 3)
            esq_alvo["peitoril"] = 0.0
        else:
            esq_alvo["peitoril"] = round(peit_sol_n, 3)
            esq_alvo["soleira"] = 0.0
        if tipologia_n:
            esq_alvo["tipologia"] = tipologia_n
        if material_n:
            esq_alvo["material"] = material_n
        esq_alvo["sentido_abertura"] = sentido_n
        esq_alvo["bandeira_fixa"] = bandeira_n
        esq_alvo["altura_bandeira"] = round(alt_band_n, 3)
        esq_alvo["obs_manual"] = obs_manual_n
        mesq.normalizar_esquadria_campos(esq_alvo)

        if aplicar_amb and amb_final:
            for e in dados_atual.get("esquadrias", []):
                if e.get("ambiente") == amb_final and e.get("tipo") == tipo_novo:
                    e["altura"] = round(altura_n, 3)
                    if tipo_novo == "Porta":
                        e["soleira"] = round(peit_sol_n, 3)
                    else:
                        e["peitoril"] = round(peit_sol_n, 3)
                    if tipologia_n:
                        e["tipologia"] = tipologia_n
                    if material_n:
                        e["material"] = material_n
                    e["sentido_abertura"] = sentido_n
                    e["bandeira_fixa"] = bandeira_n
                    e["altura_bandeira"] = round(alt_band_n, 3)
                    mesq.normalizar_esquadria_campos(e)

        st.session_state.versao_editor_esq += 1
        st.session_state.versao_editor_amb += 1
        _limpar_cache_lotes()
        st.toast(f"{eid} atualizado ({tipo_novo} • Alt {altura_n:.2f}m • {amb_final or 'Sem ambiente'})!", icon="✅")
        return True

    if acao == "EDIT_AMB":
        aid = str(cmd.get("id", ""))
        amb_alvo = next((a for a in dados_atual.get("ambientes", []) if a["id"] == aid), None)
        if not amb_alvo:
            return False

        nome_antigo = amb_alvo["nome"]
        nome_novo = str(cmd.get("nome", nome_antigo)).strip()
        if nome_novo and nome_novo != nome_antigo:
            _renomear_ambiente_em_todo_projeto(dados_atual, nome_antigo, nome_novo)

        amb_alvo["tem_gesso"] = bool(cmd.get("tem_gesso", True))
        amb_alvo["nivel_piso"] = round(float(cmd.get("nivel_piso", amb_alvo["nivel_piso"])), 3)
        amb_alvo["altura_gesso"] = round(max(1.80, min(6.00, float(cmd.get("altura_gesso", amb_alvo["altura_gesso"])))), 3)
        st.session_state.versao_editor_amb += 1
        st.session_state.versao_editor_esq += 1
        _limpar_cache_lotes()
        txt_g = f"Gesso {amb_alvo['altura_gesso']:.2f}m" if amb_alvo["tem_gesso"] else "Sem forro de gesso"
        st.toast(f"Ambiente '{amb_alvo['nome']}' atualizado (Piso {amb_alvo['nivel_piso']:+.2f}m | {txt_g})!", icon="✅")
        return True

    if acao == "EDIT_ELE":
        elid = str(cmd.get("id", ""))
        el_alvo = next((el for el in dados_atual.get("eletrica", []) if el["id"] == elid), None)
        if not el_alvo:
            return False

        caixa_n = "4x4" if cmd.get("caixa") == "4x4" else "4x2"
        funcao_n = str(cmd.get("funcao", el_alvo.get("funcao", "Tomada Simples"))).strip() or "Tomada Simples"
        amb_sel = str(cmd.get("ambiente_sel", "")).strip()
        novo_nome_amb = str(cmd.get("novo_nome_amb", "")).strip()
        altura_n = max(0.05, min(4.00, float(cmd.get("altura_m", el_alvo.get("altura_m", 0.30)))))
        ativa_n = bool(cmd.get("ativa", True))
        aplicar_amb = bool(cmd.get("aplicar_ambiente", False))

        amb_final = amb_sel
        if amb_sel and novo_nome_amb and novo_nome_amb != amb_sel:
            amb_final = _renomear_ambiente_em_todo_projeto(dados_atual, amb_sel, novo_nome_amb)

        el_alvo["caixa"] = caixa_n
        el_alvo["funcao"] = funcao_n
        el_alvo["ambiente"] = amb_final
        el_alvo["altura_m"] = round(altura_n, 3)
        el_alvo["ativa"] = ativa_n

        if aplicar_amb and amb_final:
            for el in dados_atual.get("eletrica", []):
                if el.get("ambiente") == amb_final and el.get("funcao") == funcao_n:
                    el["altura_m"] = round(altura_n, 3)

        st.session_state.versao_editor_ele += 1
        st.session_state.versao_editor_amb += 1
        _limpar_cache_lotes()
        st.toast(f"{elid} atualizado ({caixa_n} • {funcao_n} • h={altura_n:.2f}m • {amb_final or 'Sem ambiente'})!", icon="⚡")
        return True

        if acao == "EDIT_MOV":
            mid = str(cmd.get("id", ""))
            mov_alvo = next((m for m in dados_atual.get("moveis", []) if m["id"] == mid), None)
            if not mov_alvo:
                return False
    
            amb_sel = str(cmd.get("ambiente_sel", "")).strip()
            novo_nome_amb = str(cmd.get("novo_nome_amb", "")).strip()
            amb_final = amb_sel
            if amb_sel and novo_nome_amb and novo_nome_amb != amb_sel:
                amb_final = _renomear_ambiente_em_todo_projeto(dados_atual, amb_sel, novo_nome_amb)
    
            mov_alvo["nome"] = str(cmd.get("nome", mov_alvo["nome"])).strip() or mov_alvo["id"]
            mov_alvo["categoria"] = str(cmd.get("categoria", mov_alvo["categoria"]))
            mov_alvo["tipo_frente"] = str(cmd.get("tipo_frente", mov_alvo["tipo_frente"]))
            mov_alvo["portas_abertas"] = bool(cmd.get("portas_abertas", mov_alvo.get("portas_abertas", False)))
            mov_alvo["material_caixa"] = str(cmd.get("material_caixa", mov_alvo["material_caixa"]))
            mov_alvo["material_tampo"] = str(cmd.get("material_tampo", mov_alvo["material_tampo"]))
            mov_alvo["ambiente"] = amb_final
            mov_alvo["largura"] = float(cmd.get("largura", mov_alvo["largura"]))
            mov_alvo["profundidade"] = float(cmd.get("profundidade", mov_alvo["profundidade"]))
            mov_alvo["altura"] = float(cmd.get("altura", mov_alvo["altura"]))
            mov_alvo["z_base"] = float(cmd.get("z_base", mov_alvo["z_base"]))
            mov_alvo["cx"] = float(cmd.get("cx", mov_alvo["cx"]))
            mov_alvo["cy"] = float(cmd.get("cy", mov_alvo["cy"]))
            mov_alvo["rotacao_graus"] = float(cmd.get("rotacao_graus", mov_alvo["rotacao_graus"]))
            mov_alvo["qtd_modulos"] = int(cmd.get("qtd_modulos", mov_alvo.get("qtd_modulos", 2)))
            mov_alvo["qtd_prateleiras"] = int(cmd.get("qtd_prateleiras", mov_alvo.get("qtd_prateleiras", 1)))
            mov_alvo["qtd_gavetas"] = int(cmd.get("qtd_gavetas", mov_alvo.get("qtd_gavetas", 0)))
            mov_alvo["tem_cabideiro"] = bool(cmd.get("tem_cabideiro", mov_alvo.get("tem_cabideiro", False)))
            mov_alvo["tem_maleiro"] = bool(cmd.get("tem_maleiro", mov_alvo.get("tem_maleiro", False)))
            mov_alvo["ativo"] = bool(cmd.get("ativo", True))
            mmov.normalizar_movel_dict(mov_alvo)
    
            st.session_state.versao_editor_mov += 1
            st.session_state.versao_editor_amb += 1
            _limpar_cache_lotes()
            st.toast(
                f"{mid} ({mov_alvo['nome']}) atualizado ({mov_alvo['largura']:.2f}x{mov_alvo['profundidade']:.2f}x{mov_alvo['altura']:.2f}m)!",
                icon="🪑",
            )
            return True
    
        return False


def _carregar_bytes_dxf(conteudo: bytes):
    """Carrega o DXF em memória sem apagar dados_planta já abertos do Neon ou .bim.json."""
    h = hashlib.md5(conteudo).hexdigest()[:10]
    if h != st.session_state.dxf_hash:
        st.session_state.dxf_bytes = conteudo
        st.session_state.dxf_hash = h
        st.session_state.inspecao = mdxf.inspecionar_dxf(conteudo)
        st.session_state.versao_widgets_dxf += 1


def _defaults_layer_com_memoria(chave: str, layers_disp: list[str], sugestoes: dict, mapa_salvo: dict) -> list[str]:
    if chave in mapa_salvo:
        return [ly for ly in mapa_salvo.get(chave, []) if ly in layers_disp]
    if chave == "telhados":
        if "telhado" in mapa_salvo:
            return [ly for ly in mapa_salvo.get("telhado", []) if ly in layers_disp]
        return _sugerir_layers_telhado(layers_disp, sugestoes)
    sug_cat = sugestoes.get(chave, [])
    if chave == "paredes" and not sug_cat:
        return layers_disp[:1]
    return sug_cat


# ==============================================================================
# SIDEBAR: NEON / JSON + UPLOAD DXF + SMART SYNC + LAYER DE TELHADOS
# ==============================================================================
with st.sidebar:
    st.title("🏛️ Gerador BIM & Vistas")

    with st.expander("💾 Projeto (Neon DB / Arquivo Local)", expanded=False):
        if db.db_disponivel():
            st.success("Neon PostgreSQL conectado.")
            nome_proj = st.text_input("Nome do Projeto no Neon", value="Residencial_Executivo")
            c_s1, c_s2 = st.columns(2)
            if c_s1.button("Salvar no Neon", use_container_width=True, disabled=st.session_state.dados_planta is None):
                payload = {
                    "dados_planta": st.session_state.dados_planta,
                    "cfg_global": st.session_state.cfg_global,
                    "cortes_personalizados": st.session_state.cortes_personalizados,
                    "operacoes_ambientes": st.session_state.operacoes_ambientes,
                }
                ok, msg = db.salvar_projeto_neon(nome_proj, payload)
                st.toast(msg)
                (st.success if ok else st.error)(msg)

            projs = db.listar_projetos_neon()
            if projs:
                escolhido = st.selectbox("Projetos salvos", [p["nome"] for p in projs])
                if c_s2.button("Carregar Neon", use_container_width=True):
                    carregado = db.carregar_projeto_neon(escolhido)
                    if carregado:
                        st.session_state.dados_planta = carregado.get("dados_planta")
                        st.session_state.cfg_global = carregado.get("cfg_global", {})
                        _garantir_estrutura_cfg()
                        st.session_state.cortes_personalizados = carregado.get("cortes_personalizados", [])
                        st.session_state.operacoes_ambientes = carregado.get("operacoes_ambientes", [])
                        st.session_state.historico_ambientes = []
                        st.session_state.resumo_sync_dxf = ""
                        st.session_state.versao_editor_esq += 1
                        st.session_state.versao_editor_amb += 1
                        st.session_state.versao_editor_tel += 1
                        st.session_state.versao_widgets_dxf += 1
                        _limpar_cache_lotes()
                        st.rerun()
        else:
            st.info("Configure `DATABASE_URL` nos Secrets para ativar o Neon PostgreSQL.")

        if st.session_state.dados_planta:
            json_bytes = json.dumps(
                {
                    "dados_planta": st.session_state.dados_planta,
                    "cfg_global": st.session_state.cfg_global,
                    "cortes_personalizados": st.session_state.cortes_personalizados,
                    "operacoes_ambientes": st.session_state.operacoes_ambientes,
                },
                ensure_ascii=False,
                indent=2,
            ).encode("utf-8")
            st.download_button(
                "⬇️ Salvar Projeto (.bim.json)",
                data=json_bytes,
                file_name="projeto_vistas.bim.json",
                mime="application/json",
                use_container_width=True,
            )
        up_json = st.file_uploader("Abrir Projeto (.bim.json)", type=["json"], key="up_json_proj")
        if up_json and st.button("Carregar JSON", use_container_width=True):
            pacote = json.loads(up_json.read().decode("utf-8"))
            st.session_state.dados_planta = pacote["dados_planta"]
            st.session_state.cfg_global = pacote.get("cfg_global", {})
            _garantir_estrutura_cfg()
            st.session_state.cortes_personalizados = pacote.get("cortes_personalizados", [])
            st.session_state.operacoes_ambientes = pacote.get("operacoes_ambientes", [])
            st.session_state.historico_ambientes = []
            st.session_state.resumo_sync_dxf = ""
            st.session_state.versao_editor_esq += 1
            st.session_state.versao_editor_amb += 1
            st.session_state.versao_editor_tel += 1
            st.session_state.versao_widgets_dxf += 1
            _limpar_cache_lotes()
            st.rerun()

    st.divider()
    st.subheader("📐 Planta Baixa AutoCAD (.DXF)")
    up_dxf = st.file_uploader("Upload / Atualizar arquivo .dxf", type=["dxf"])
    if up_dxf is not None:
        _carregar_bytes_dxf(up_dxf.read())

    if st.button("⚡ Carregar Planta Exemplo (Teste Rápido)", use_container_width=True):
        _carregar_bytes_dxf(mdxf.gerar_dxf_exemplo())
        insp = st.session_state.inspecao
        pe = st.session_state.cfg_global["padrao_esquadrias"]
        sug_ex = dict(insp["sugestoes"])
        sug_ex.setdefault("telhados", _sugerir_layers_telhado(insp["layers"], sug_ex))
        sug_ex["telhado"] = sug_ex["telhados"]
        st.session_state.cfg_global["entrada_dxf"]["mapa_layers"] = sug_ex
        st.session_state.dados_planta = _chamar_processar_planta_dxf(
            st.session_state.dxf_bytes,
            sug_ex,
            escala=1.0,
            exigir_vao_aberto_janelas=True,
            soleira_padrao=pe["soleira_porta"],
            alt_porta_padrao=pe["altura_porta"],
            peitoril_padrao=pe["peitoril_janela"],
            alt_janela_padrao=pe["altura_janela"],
            alt_verga_padrao=pe["altura_verga"],
            ext_verga_padrao=pe["extensao_verga"],
        )
        st.session_state.operacoes_ambientes = []
        st.session_state.historico_ambientes = []
        st.session_state.resumo_sync_dxf = ""
        st.session_state.versao_editor_esq += 1
        st.session_state.versao_editor_amb += 1
        st.session_state.versao_editor_tel += 1
        st.session_state.versao_widgets_dxf += 1
        _limpar_cache_lotes()
        st.rerun()

    if st.session_state.inspecao:
        insp = st.session_state.inspecao
        layers_disp = insp["layers"]
        sug = insp["sugestoes"]
        ent_cfg = st.session_state.cfg_global["entrada_dxf"]
        mapa_salvo = ent_cfg.get("mapa_layers", {})
        vw = st.session_state.versao_widgets_dxf

        st.caption(f"DXF em memória (`{st.session_state.dxf_hash}`) • {len(layers_disp)} layers detectadas")
        op_unid = ["Metros (1.0)", "Centímetros (0.01)", "Milímetros (0.001)"]
        idx_u = op_unid.index(ent_cfg["unidade"]) if ent_cfg.get("unidade") in op_unid else 0
        unidade = st.selectbox("Unidade do desenho DXF", op_unid, index=idx_u, key=f"sel_unid_dxf_{vw}")
        escala = 1.0 if "Metros" in unidade else (0.01 if "Centímetros" in unidade else 0.001)

        st.markdown("**Mapeamento de Layers:**")
        l_paredes = st.multiselect(
            "Paredes (Faces da Alvenaria)",
            layers_disp,
            default=_defaults_layer_com_memoria("paredes", layers_disp, sug, mapa_salvo),
            key=f"ms_par_{vw}",
        )
        l_portas = st.multiselect(
            "Portas (Layers de Portas / Arcos)",
            layers_disp,
            default=_defaults_layer_com_memoria("portas", layers_disp, sug, mapa_salvo),
            key=f"ms_por_{vw}",
        )
        l_janelas = st.multiselect(
            "Janelas (Layers de Janelas)",
            layers_disp,
            default=_defaults_layer_com_memoria("janelas", layers_disp, sug, mapa_salvo),
            key=f"ms_jan_{vw}",
        )
        exigir_vao_jan = st.checkbox(
            "Exigir vão aberto na parede p/ Janelas (evita falsas janelas)",
            value=bool(ent_cfg.get("exigir_vao_aberto_janelas", True)),
            key=f"chk_vao_jan_{vw}",
        )
        l_soleiras = st.multiselect(
            "Soleiras / Divisores de Ambiente (Opcional)",
            layers_disp,
            default=_defaults_layer_com_memoria("soleiras", layers_disp, sug, mapa_salvo),
            key=f"ms_sol_{vw}",
        )
        l_telhados = st.multiselect(
            "Telhados / Cobertura (Polilinhas Fechadas)",
            layers_disp,
            default=_defaults_layer_com_memoria("telhados", layers_disp, sug, mapa_salvo),
            key=f"ms_tel_{vw}",
        )
        l_pilares = st.multiselect(
            "Pilares (Opcional)",
            layers_disp,
            default=_defaults_layer_com_memoria("pilares", layers_disp, sug, mapa_salvo),
            key=f"ms_pil_{vw}",
        )
        l_vigas = st.multiselect(
            "Vigas (Opcional)",
            layers_disp,
            default=_defaults_layer_com_memoria("vigas", layers_disp, sug, mapa_salvo),
            key=f"ms_vig_{vw}",
        )
        l_eletrica = st.multiselect(
            "Blocos Elétricos (4x2/4x4)",
            layers_disp,
            default=_defaults_layer_com_memoria("eletrica", layers_disp, sug, mapa_salvo),
            key=f"ms_ele_{vw}",
        )
        l_textos = st.multiselect(
            "Textos de Ambientes",
            layers_disp,
            default=_defaults_layer_com_memoria("textos", layers_disp, sug, mapa_salvo),
            key=f"ms_txt_{vw}",
        )

        mapa_atual = {
            "paredes": l_paredes,
            "portas": l_portas,
            "janelas": l_janelas,
            "soleiras": l_soleiras,
            "telhados": l_telhados,
            "telhado": l_telhados,
            "pilares": l_pilares,
            "vigas": l_vigas,
            "eletrica": l_eletrica,
            "textos": l_textos,
        }

        if st.session_state.dados_planta is not None:
            reaplicar_ops = st.checkbox(
                f"Reaplicar divisões/uniões manuais ({len(st.session_state.operacoes_ambientes)})",
                value=True,
                key="chk_reaplicar_ops_sync",
            )
            if st.button("🔄 Sincronizar DXF (Manter Edições Salvas)", type="primary", use_container_width=True):
                ent_cfg["unidade"] = unidade
                ent_cfg["exigir_vao_aberto_janelas"] = exigir_vao_jan
                ent_cfg["mapa_layers"] = mapa_atual
                pe = st.session_state.cfg_global["padrao_esquadrias"]

                dados_novos = _chamar_processar_planta_dxf(
                    st.session_state.dxf_bytes,
                    mapa_atual,
                    escala=escala,
                    exigir_vao_aberto_janelas=exigir_vao_jan,
                    soleira_padrao=pe["soleira_porta"],
                    alt_porta_padrao=pe["altura_porta"],
                    peitoril_padrao=pe["peitoril_janela"],
                    alt_janela_padrao=pe["altura_janela"],
                    alt_verga_padrao=pe["altura_verga"],
                    ext_verga_padrao=pe["extensao_verga"],
                )
                dados_sync, resumo = _chamar_mesclar_projeto_dxf(
                    st.session_state.dados_planta,
                    dados_novos,
                    operacoes_ambientes=st.session_state.operacoes_ambientes,
                    reaplicar_ops=reaplicar_ops,
                )
                st.session_state.dados_planta = dados_sync
                st.session_state.historico_ambientes = []
                st.session_state.versao_editor_esq += 1
                st.session_state.versao_editor_amb += 1
                st.session_state.versao_editor_tel += 1
                _limpar_cache_lotes()
                st.session_state.resumo_sync_dxf = (
                    f"Smart Sync concluído: {resumo.get('amb_mantidos', 0)} amb. mantidos ({resumo.get('amb_novos', 0)} novos) | "
                    f"{resumo.get('esq_mantidas', 0)} esq. mantidas ({resumo.get('esq_novas', 0)} novas, {resumo.get('esq_removidas', 0)} remov.) | "
                    f"{len(dados_sync.get('telhados', []))} telhado(s) | {resumo.get('el_mantidos', 0)} elét. mantidos."
                )
                st.toast("DXF sincronizado preservando suas edições!", icon="✅")
                st.rerun()

            if st.button("🧹 Re-ler DXF do Zero (Resetar Edições)", use_container_width=True):
                ent_cfg["unidade"] = unidade
                ent_cfg["exigir_vao_aberto_janelas"] = exigir_vao_jan
                ent_cfg["mapa_layers"] = mapa_atual
                pe = st.session_state.cfg_global["padrao_esquadrias"]
                st.session_state.dados_planta = _chamar_processar_planta_dxf(
                    st.session_state.dxf_bytes,
                    mapa_atual,
                    escala=escala,
                    exigir_vao_aberto_janelas=exigir_vao_jan,
                    soleira_padrao=pe["soleira_porta"],
                    alt_porta_padrao=pe["altura_porta"],
                    peitoril_padrao=pe["peitoril_janela"],
                    alt_janela_padrao=pe["altura_janela"],
                    alt_verga_padrao=pe["altura_verga"],
                    ext_verga_padrao=pe["extensao_verga"],
                )
                st.session_state.operacoes_ambientes = []
                st.session_state.historico_ambientes = []
                st.session_state.resumo_sync_dxf = "Planta recarregada do zero a partir do DXF."
                st.session_state.versao_editor_esq += 1
                st.session_state.versao_editor_amb += 1
                st.session_state.versao_editor_tel += 1
                _limpar_cache_lotes()
                st.rerun()
        else:
            if st.button("🔄 Processar DXF", type="primary", use_container_width=True):
                ent_cfg["unidade"] = unidade
                ent_cfg["exigir_vao_aberto_janelas"] = exigir_vao_jan
                ent_cfg["mapa_layers"] = mapa_atual
                pe = st.session_state.cfg_global["padrao_esquadrias"]
                st.session_state.dados_planta = _chamar_processar_planta_dxf(
                    st.session_state.dxf_bytes,
                    mapa_atual,
                    escala=escala,
                    exigir_vao_aberto_janelas=exigir_vao_jan,
                    soleira_padrao=pe["soleira_porta"],
                    alt_porta_padrao=pe["altura_porta"],
                    peitoril_padrao=pe["peitoril_janela"],
                    alt_janela_padrao=pe["altura_janela"],
                    alt_verga_padrao=pe["altura_verga"],
                    ext_verga_padrao=pe["extensao_verga"],
                )
                st.session_state.operacoes_ambientes = []
                st.session_state.historico_ambientes = []
                st.session_state.resumo_sync_dxf = ""
                st.session_state.versao_editor_esq += 1
                st.session_state.versao_editor_amb += 1
                st.session_state.versao_editor_tel += 1
                _limpar_cache_lotes()
                st.success("Planta lida com sucesso!")
                st.rerun()

        if st.session_state.resumo_sync_dxf:
            st.caption(f"✅ {st.session_state.resumo_sync_dxf}")


# ==============================================================================
# ÁREA PRINCIPAL
# ==============================================================================
if st.session_state.dados_planta is None:
    st.info(
        "👈 Carregue um projeto salvo no **Neon / `.bim.json`** ou suba o arquivo **.DXF** na barra lateral, "
        "mapeie as layers de **Paredes**, **Portas**, **Janelas**, **Soleiras** e **Telhados** e clique em **Processar DXF**."
    )
    st.stop()

dados = st.session_state.dados_planta
cfg = st.session_state.cfg_global

# Compatibilidade com projetos antigos salvos no Neon ou JSON
for e_chk in dados.get("esquadrias", []):
    e_chk.setdefault("ativa", True)
    e_chk.setdefault("largura_dxf", e_chk.get("largura", 0.80))
for el_chk in dados.get("eletrica", []):
    el_chk.setdefault("ativa", True)
for a_chk in dados.get("ambientes", []):
    if "tem_gesso" not in a_chk:
        nome_u = mdxf.normalizar_texto(a_chk.get("nome", ""))
        a_chk["tem_gesso"] = not any(k in nome_u for k in ["VARAND", "SACAD", "GARAG", "QUINTAL", "EXTER"])
_garantir_telhados_estrutura(dados, cfg)
dados.setdefault("moveis", [])
for i_mv, mv_chk in enumerate(dados["moveis"], start=1):
    mmov.normalizar_movel_dict(mv_chk, idx=i_mv)

# Aplica imediatamente qualquer edição enviada pelo clique no gráfico 3D
if _processar_comando_edicao_3d(dados):
    st.rerun()

if st.session_state.resumo_sync_dxf:
    st.info(f"🔄 **{st.session_state.resumo_sync_dxf}** — salve no Neon ou em `.bim.json` para persistir a nova versão.")

esq_ativas = [e for e in dados.get("esquadrias", []) if e.get("ativa", True)]
tel_ativos = [t for t in dados.get("telhados", []) if t.get("ativo", True) and t.get("num_aguas") != "Sem Telhado"]
mov_ativos = [m for m in dados.get("moveis", []) if m.get("ativo", True)]
m1, m2, m3, m4, m5, m6, m7 = st.columns(7)
m1.metric("Faces de Paredes", len(dados["paredes"]))
m2.metric("Portas / Janelas", f"{sum(1 for e in esq_ativas if e['tipo'] == 'Porta')} / {sum(1 for e in esq_ativas if e['tipo'] == 'Janela')}")
m3.metric("Ambientes", len(dados["ambientes"]))
m4.metric("Telhados Ativos", len(tel_ativos))
m5.metric("Pilares / Vigas", f"{len(dados['pilares'])} / {len(dados['vigas'])}")
m6.metric("Pontos Elétricos", sum(1 for el in dados.get("eletrica", []) if el.get("ativa", True)))
m7.metric("Móveis Ativos", len(mov_ativos))

aba_3d, aba_esq, aba_moveis, aba_param, aba_cortes, aba_export = st.tabs(
    [
        "🧊 Maquete 3D (Raio-X BIM)",
        "🚪🪟 Portas & Janelas (Uma por Uma)",
        "🪑 Móveis & Marcenaria",
        "⚙️ Ambientes, Telhados, Elétrica & Estrutura",
        "✂️ Cortes, Vistas Internas & Fachadas",
        "📦 Exportar Lote DXF & Maquete 3D / IFC",
    ]
)

# ==============================================================================
# ABA 2: EDIÇÃO INDIVIDUAL DE PORTAS E JANELAS + QUADROS EXECUTIVOS EM DXF
# ==============================================================================
with aba_esq:
    st.subheader("🚪🪟 Ajuste Individual de Portas, Janelas, Peitoris e Vergas")
    st.caption("Você pode editar diretamente clicando nas linhas laranjas (Portas) e azuis (Janelas) no gráfico 3D ou usar a tabela completa abaixo.")

    pe = cfg["padrao_esquadrias"]
    with st.expander("📐 Padrões Globais (Aplicar em Lote se desejar)", expanded=False):
        cp1, cp2, cp3, cp4, cp5, cp6 = st.columns(6)
        pe["soleira_porta"] = cp1.number_input("Soleira Porta (m)", 0.0, 0.50, float(pe["soleira_porta"]), 0.01)
        pe["altura_porta"] = cp2.number_input("Altura Porta (m)", 1.50, 3.50, float(pe["altura_porta"]), 0.05)
        pe["peitoril_janela"] = cp3.number_input("Peitoril Janela (m)", 0.0, 2.50, float(pe["peitoril_janela"]), 0.05)
        pe["altura_janela"] = cp4.number_input("Altura Janela (m)", 0.30, 3.00, float(pe["altura_janela"]), 0.05)
        pe["altura_verga"] = cp5.number_input("Alt. Verga/Contrav. (m)", 0.0, 0.40, float(pe["altura_verga"]), 0.02)
        pe["extensao_verga"] = cp6.number_input("Avanço Verga (m)", 0.0, 0.60, float(pe["extensao_verga"]), 0.05)

        if st.button("Aplicar Padrões Globais a Todas as Portas e Janelas", use_container_width=True):
            for esq in dados["esquadrias"]:
                esq["alt_verga"] = float(pe["altura_verga"])
                esq["ext_verga"] = float(pe["extensao_verga"])
                if esq["tipo"] == "Porta":
                    esq["peitoril"] = 0.0
                    esq["soleira"] = float(pe["soleira_porta"])
                    esq["altura"] = float(pe["altura_porta"])
                else:
                    esq["soleira"] = 0.0
                    esq["peitoril"] = float(pe["peitoril_janela"])
                    esq["altura"] = float(pe["altura_janela"])
            st.session_state.versao_editor_esq += 1
            _limpar_cache_lotes()
            st.success("Padrões globais aplicados!")
            st.rerun()

    if dados["esquadrias"]:
        for e_n in dados["esquadrias"]:
            mesq.normalizar_esquadria_campos(e_n)

        df_esq = pd.DataFrame(
            [
                {
                    "ativa": bool(e.get("ativa", True)),
                    "id": e["id"],
                    "tipo": e["tipo"],
                    "ambiente": e.get("ambiente", ""),
                    "tipologia": e["tipologia"],
                    "material": e["material"],
                    "sentido_abertura": e["sentido_abertura"],
                    "bandeira_fixa": bool(e.get("bandeira_fixa", False)),
                    "altura_bandeira": float(e.get("altura_bandeira", 0.0)),
                    "largura": float(e["largura"]),
                    "peitoril": float(e.get("peitoril", 0.0)),
                    "altura": float(e.get("altura", 2.10)),
                    "soleira": float(e.get("soleira", 0.0)),
                    "alt_verga": float(e.get("alt_verga", 0.10)),
                    "ext_verga": float(e.get("ext_verga", 0.30)),
                    "obs_manual": str(e.get("obs_manual", "")),
                    "layer": e.get("layer", ""),
                    "cx": float(e["cx"]),
                    "cy": float(e["cy"]),
                }
                for e in dados["esquadrias"]
            ]
        )

        ed_esq = st.data_editor(
            df_esq,
            use_container_width=True,
            hide_index=True,
            key=f"editor_esquadrias_v{st.session_state.versao_editor_esq}",
            column_config={
                "ativa": st.column_config.CheckboxColumn("Ativa"),
                "id": st.column_config.TextColumn("ID", disabled=True),
                "tipo": st.column_config.SelectboxColumn("Tipo", options=["Porta", "Janela"]),
                "ambiente": st.column_config.TextColumn("Ambiente"),
                "tipologia": st.column_config.SelectboxColumn("Tipologia / Abertura", options=mesq.OPCOES_TIPOLOGIA_TODAS),
                "material": st.column_config.SelectboxColumn("Material / Preench.", options=mesq.OPCOES_MATERIAL_TODAS),
                "sentido_abertura": st.column_config.SelectboxColumn("Sentido", options=mesq.OPCOES_SENTIDO_ABERTURA),
                "bandeira_fixa": st.column_config.CheckboxColumn("Bandeira Fixa"),
                "altura_bandeira": st.column_config.NumberColumn("Alt. Band. (m)", min_value=0.0, max_value=1.20, step=0.05, format="%.2f"),
                "largura": st.column_config.NumberColumn("Largura (m)", min_value=0.35, max_value=5.0, step=0.05, format="%.2f"),
                "peitoril": st.column_config.NumberColumn("Peitoril Janela (m)", min_value=0.0, max_value=3.0, step=0.05, format="%.2f"),
                "altura": st.column_config.NumberColumn("Altura do Vão (m)", min_value=0.30, max_value=4.0, step=0.05, format="%.2f"),
                "soleira": st.column_config.NumberColumn("Soleira Porta (m)", min_value=0.0, max_value=0.50, step=0.005, format="%.3f"),
                "alt_verga": st.column_config.NumberColumn("Alt. Verga (m)", min_value=0.0, max_value=0.40, step=0.02, format="%.2f"),
                "ext_verga": st.column_config.NumberColumn("Avanço Verga (m)", min_value=0.0, max_value=0.60, step=0.05, format="%.2f"),
                "obs_manual": st.column_config.TextColumn("Obs. Extra"),
                "layer": st.column_config.TextColumn("Layer CAD", disabled=True),
                "cx": st.column_config.NumberColumn("X (m)", disabled=True, format="%.2f"),
                "cy": st.column_config.NumberColumn("Y (m)", disabled=True, format="%.2f"),
            },
        )

        for i, row in ed_esq.iterrows():
            esq_i = dados["esquadrias"][i]
            esq_i["ativa"] = bool(row["ativa"])
            esq_i["tipo"] = row["tipo"]
            esq_i["ambiente"] = row["ambiente"]
            esq_i["tipologia"] = str(row["tipologia"])
            esq_i["material"] = str(row["material"])
            esq_i["sentido_abertura"] = str(row["sentido_abertura"])
            esq_i["bandeira_fixa"] = bool(row["bandeira_fixa"])
            esq_i["altura_bandeira"] = float(row["altura_bandeira"])
            esq_i["largura"] = float(row["largura"])
            esq_i["peitoril"] = float(row["peitoril"])
            esq_i["altura"] = float(row["altura"])
            esq_i["soleira"] = float(row["soleira"])
            esq_i["alt_verga"] = float(row["alt_verga"])
            esq_i["ext_verga"] = float(row["ext_verga"])
            esq_i["obs_manual"] = str(row["obs_manual"] or "").strip()
            mesq.normalizar_esquadria_campos(esq_i)
    else:
        st.warning("Nenhuma porta ou janela foi detectada nas layers selecionadas.")

    st.divider()
    st.subheader("🖼️ Galeria de Detalhes das Esquadrias (Prévia SVG -> Vetor 1:1 no DXF)")
    st.caption(
        "As elevações abaixo refletem exatamente o que será desenhado nas **Vistas Internas, Cortes, Fachadas** "
        "e na prancha vetorial cotada que acompanha as **Tabelas de Portas e Janelas em DXF**."
    )

    cg1, cg2, cg3 = st.columns([1.1, 1.0, 1.0])
    filtro_galeria = cg1.radio("Exibir na galeria:", ["Todas", "Portas", "Janelas"], horizontal=True, key="rad_filtro_gal_esq")
    agrupar_galeria = cg2.checkbox("Agrupar tipologias/medidas iguais", value=True, key="chk_agrupar_gal_esq")
    tema_escuro_svg = cg3.toggle("Fundo Escuro nas Prévias", value=True, key="tog_tema_svg_esq")

    esqs_gal = [
        e for e in dados.get("esquadrias", [])
        if e.get("ativa", True)
        and (
            filtro_galeria == "Todas"
            or (filtro_galeria == "Portas" and e.get("tipo") == "Porta")
            or (filtro_galeria == "Janelas" and e.get("tipo") == "Janela")
        )
    ]

    if esqs_gal:
        itens_svg = []
        if agrupar_galeria:
            grupos_svg = {}
            for e in esqs_gal:
                en = mesq.normalizar_esquadria_campos(dict(e))
                ch = (
                    en["tipo"],
                    round(float(en.get("largura", 0.0)), 2),
                    round(float(en.get("altura", 0.0)), 2),
                    0.0 if en["tipo"] == "Porta" else round(float(en.get("peitoril", 0.0)), 2),
                    en["tipologia"],
                    en["material"],
                    en["bandeira_fixa"],
                    round(float(en["altura_bandeira"]), 2),
                )
                grupos_svg.setdefault(ch, []).append(en)
            for lst in sorted(grupos_svg.values(), key=lambda g: mesq._chave_ordenacao_id(g[0].get("id", ""))):
                cod_lbl = ", ".join(str(x.get("id", "")) for x in lst)
                itens_svg.append((cod_lbl, len(lst), lst[0]))
        else:
            for en in sorted([mesq.normalizar_esquadria_campos(dict(e)) for e in esqs_gal], key=lambda x: mesq._chave_ordenacao_id(x.get("id", ""))):
                itens_svg.append((str(en.get("id", "")), 1, en))

        cards_html = "".join(
            mesq.gerar_svg_esquadria(
                esq_item,
                cod_label=cod_lbl,
                qtd=qtd_item,
                largura_px=290,
                altura_px=255,
                tema_escuro=tema_escuro_svg,
            )
            for cod_lbl, qtd_item, esq_item in itens_svg
        )
        linhas_est = (len(itens_svg) + 3) // 4
        alt_gal = max(290, min(620, linhas_est * 272 + 24))
        html_gal = (
            "<div style='display:grid; grid-template-columns:repeat(auto-fill, minmax(285px, 1fr)); "
            "gap:10px; padding:4px; align-items:start;'>"
            + cards_html
            + "</div>"
        )
        components.html(html_gal, height=alt_gal, scrolling=True)
    else:
        st.caption("Nenhuma esquadria ativa para o filtro selecionado.")

    st.divider()
    st.subheader("📋 Quadros de Esquadrias em DXF (Padrão Projeto Executivo)")
    st.caption(
        "Exporta somente as esquadrias ativas. **Portas:** Código, Ambiente, Largura e Altura (sem soleira, peitoril, vergas, Layer CAD ou X/Y). "
        "**Janelas:** Código, Ambiente, Largura, Altura e Peitoril (sem soleira, vergas, Layer CAD ou X/Y). "
        "A coluna **MATERIAL / OBS.** é preenchida automaticamente com a tipologia, material e bandeira escolhidos."
    )

    cq1, cq2, cq3, cq4 = st.columns([1.3, 1.3, 1.1, 1.0])
    agrupar_quadro = cq1.checkbox("Agrupar medidas iguais (com Qtd.)", value=False, key="chk_agrupar_quadro_esq")
    incluir_obs_quadro = cq2.checkbox("Incluir coluna 'Material / Obs.'", value=True, key="chk_obs_quadro_esq")
    incluir_fundo_quadro = cq3.checkbox("Fundo cinza no cabeçalho", value=True, key="chk_fundo_quadro_esq")
    escala_quadro = cq4.number_input("Escala da Tabela", 0.25, 5.0, 1.0, 0.25, key="num_escala_quadro_esq")

    cd1, cd2, cd3 = st.columns([1.8, 1.0, 1.0])
    incluir_detalhes_dxf = cd1.checkbox(
        "Incluir Elevações Cotadas das Esquadrias ao lado da Tabela (DXF 1:1)",
        value=True,
        key="chk_detalhes_dxf_esq",
    )
    colunas_det_dxf = cd2.number_input("Colunas na Prancha de Detalhes", 1, 6, 3, 1, key="num_cols_det_esq")
    escala_det_dxf = cd3.number_input("Escala dos Detalhes", 0.25, 5.0, 1.0, 0.25, key="num_esc_det_esq")

    cols_p, rows_p, tot_p = mvc.montar_dados_quadro_esquadrias(
        dados["esquadrias"], "Porta", agrupar_iguais=agrupar_quadro, incluir_obs=incluir_obs_quadro
    )
    cols_j, rows_j, tot_j = mvc.montar_dados_quadro_esquadrias(
        dados["esquadrias"], "Janela", agrupar_iguais=agrupar_quadro, incluir_obs=incluir_obs_quadro
    )

    cp_prev, cj_prev = st.columns(2)
    with cp_prev:
        st.markdown(f"**🚪 Prévia — Quadro de Portas ({tot_p} un.)**")
        st.dataframe(pd.DataFrame(rows_p, columns=cols_p), use_container_width=True, hide_index=True)
    with cj_prev:
        st.markdown(f"**🪟 Prévia — Quadro de Janelas ({tot_j} un.)**")
        st.dataframe(pd.DataFrame(rows_j, columns=cols_j), use_container_width=True, hide_index=True)

    b_dl1, b_dl2, b_dl3 = st.columns(3)
    if tot_p > 0:
        dxf_q_portas = mvc.exportar_quadro_esquadrias_dxf(
            dados["esquadrias"],
            tipo_quadro="Porta",
            agrupar_iguais=agrupar_quadro,
            incluir_obs=incluir_obs_quadro,
            escala_tabela=escala_quadro,
            incluir_fundo=incluir_fundo_quadro,
            incluir_detalhes=incluir_detalhes_dxf,
            colunas_detalhes=int(colunas_det_dxf),
            escala_detalhes=escala_det_dxf,
        )
        b_dl1.download_button(
            "⬇️ Baixar Tabela de Portas (.DXF)",
            data=dxf_q_portas,
            file_name="QUADRO_DE_PORTAS.dxf",
            mime="application/dxf",
            type="primary",
            use_container_width=True,
        )
    else:
        b_dl1.button("⬇️ Baixar Tabela de Portas (.DXF)", disabled=True, use_container_width=True)

    if tot_j > 0:
        dxf_q_janelas = mvc.exportar_quadro_esquadrias_dxf(
            dados["esquadrias"],
            tipo_quadro="Janela",
            agrupar_iguais=agrupar_quadro,
            incluir_obs=incluir_obs_quadro,
            escala_tabela=escala_quadro,
            incluir_fundo=incluir_fundo_quadro,
            incluir_detalhes=incluir_detalhes_dxf,
            colunas_detalhes=int(colunas_det_dxf),
            escala_detalhes=escala_det_dxf,
        )
        b_dl2.download_button(
            "⬇️ Baixar Tabela de Janelas (.DXF)",
            data=dxf_q_janelas,
            file_name="QUADRO_DE_JANELAS.dxf",
            mime="application/dxf",
            type="primary",
            use_container_width=True,
        )
    else:
        b_dl2.button("⬇️ Baixar Tabela de Janelas (.DXF)", disabled=True, use_container_width=True)

    if (tot_p + tot_j) > 0:
        dxf_q_ambos = mvc.exportar_quadro_esquadrias_dxf(
            dados["esquadrias"],
            tipo_quadro="ambos",
            agrupar_iguais=agrupar_quadro,
            incluir_obs=incluir_obs_quadro,
            escala_tabela=escala_quadro,
            incluir_fundo=incluir_fundo_quadro,
            incluir_detalhes=incluir_detalhes_dxf,
            colunas_detalhes=int(colunas_det_dxf),
            escala_detalhes=escala_det_dxf,
        )
        b_dl3.download_button(
            "⬇️ Baixar Portas + Janelas (1 DXF)",
            data=dxf_q_ambos,
            file_name="QUADRO_DE_ESQUADRIAS_COMPLETO.dxf",
            mime="application/dxf",
            use_container_width=True,
        )
    else:
        b_dl3.button("⬇️ Baixar Portas + Janelas (1 DXF)", disabled=True, use_container_width=True)

# ==============================================================================
# ABA MÓVEIS & MARCENARIA PARAMÉTRICA (3D + OCLUSÃO 2D + TRACEJADO INTERNO + DXF)
# ==============================================================================
with aba_moveis:
    st.subheader("🪑 Móveis & Marcenaria Paramétrica")
    st.caption(
        "Crie armários, bancadas, closets, racks e mobiliário com dimensões exatas. "
        "As frentes atuam como **barreiras físicas opacas** nos cortes e vistas, enquanto prateleiras, divisórias e gaveteiros internos "
        "ficam na camada **`moveis_internos`** (exibíveis em **linhas tracejadas** na aba de Cortes/Vistas mesmo com portas fechadas)."
    )

    nomes_amb_mov = [a["nome"] for a in dados.get("ambientes", [])]
    mapa_amb_mov = {a["nome"]: a for a in dados.get("ambientes", [])}

    with st.expander("➕ Adicionar Novo Móvel Paramétrico", expanded=len(dados["moveis"]) == 0):
        cm1, cm2, cm3 = st.columns([1.3, 1.1, 1.1])
        cat_novo = cm1.selectbox("Categoria do Móvel", mmov.OPCOES_CATEGORIA_MOVEL, key="sel_cat_novo_mov")
        amb_novo = cm2.selectbox("Ambiente", ["(Livre)"] + nomes_amb_mov, key="sel_amb_novo_mov")
        encosto_novo = cm3.selectbox(
            "Posição Inicial no Ambiente",
            [
                "Centro do Ambiente",
                "Parede Norte (+Y) — frente p/ Sul",
                "Parede Sul (-Y) — frente p/ Norte",
                "Parede Leste (+X) — frente p/ Oeste",
                "Parede Oeste (-X) — frente p/ Leste",
            ],
            key="sel_encosto_novo_mov",
        )

        preset_sel = mmov.PRESETS_CATEGORIA[cat_novo]
        if amb_novo in mapa_amb_mov:
            a_ref = mapa_amb_mov[amb_novo]
            bx0_m, by0_m, bx1_m, by1_m = a_ref["bounds"]
            cx_sug, cy_sug = float(a_ref["cx"]), float(a_ref["cy"])
            z_piso_sug = float(a_ref.get("nivel_piso", cfg["nivel_piso_base"]))
            prof_p = float(preset_sel["profundidade"])
            rot_sug = 0.0
            if "Parede Norte" in encosto_novo:
                cy_sug = by1_m - prof_p / 2.0 - 0.01
                rot_sug = 0.0
            elif "Parede Sul" in encosto_novo:
                cy_sug = by0_m + prof_p / 2.0 + 0.01
                rot_sug = 180.0
            elif "Parede Leste" in encosto_novo:
                cx_sug = bx1_m - prof_p / 2.0 - 0.01
                rot_sug = 270.0
            elif "Parede Oeste" in encosto_novo:
                cx_sug = bx0_m + prof_p / 2.0 + 0.01
                rot_sug = 90.0
        else:
            bx0_m, by0_m, bx1_m, by1_m = dados.get("bounds_gerais", [0.0, 0.0, 8.0, 6.0])
            cx_sug = round(0.5 * (bx0_m + bx1_m), 3)
            cy_sug = round(0.5 * (by0_m + by1_m), 3)
            z_piso_sug = float(cfg["nivel_piso_base"])
            rot_sug = 0.0

        cn1, cn2, cn3, cn4, cn5 = st.columns(5)
        larg_n_m = cn1.number_input("Largura (m)", 0.25, 12.0, float(preset_sel["largura"]), 0.05, key=f"nm_w_{cat_novo}")
        prof_n_m = cn2.number_input("Profundidade (m)", 0.15, 4.0, float(preset_sel["profundidade"]), 0.05, key=f"nm_p_{cat_novo}")
        alt_n_m = cn3.number_input("Altura (m)", 0.20, 4.5, float(preset_sel["altura"]), 0.05, key=f"nm_h_{cat_novo}")
        zb_n_m = cn4.number_input("Base Z (m)", -2.0, 6.0, round(z_piso_sug + float(preset_sel["z_base"]), 3), 0.05, key=f"nm_z_{cat_novo}_{amb_novo}")
        op_rots = [0.0, 90.0, 180.0, 270.0]
        rot_n_m = cn5.selectbox(
            "Frente voltada para",
            op_rots,
            index=op_rots.index(rot_sug) if rot_sug in op_rots else 0,
            format_func=lambda r: mmov.OPCOES_ORIENTACAO_MOVEL[r],
            key=f"nm_rot_{encosto_novo}",
        )

        if st.button("➕ Inserir Móvel no Projeto", type="primary", use_container_width=True, key="btn_add_movel_param"):
            nums_exist = []
            for mv_ex in dados["moveis"]:
                m_id = re.match(r"^M(\d+)$", str(mv_ex.get("id", "")), flags=re.IGNORECASE)
                if m_id:
                    nums_exist.append(int(m_id.group(1)))
            prox_idx = max(nums_exist + [0]) + 1
            amb_grava = "" if amb_novo == "(Livre)" else amb_novo
            novo_mv = mmov.criar_movel_padrao(
                categoria=cat_novo,
                idx=prox_idx,
                cx=cx_sug,
                cy=cy_sug,
                ambiente=amb_grava,
                rotacao_graus=rot_n_m,
                z_piso_ambiente=z_piso_sug,
            )
            novo_mv["largura"] = round(float(larg_n_m), 4)
            novo_mv["profundidade"] = round(float(prof_n_m), 4)
            novo_mv["altura"] = round(float(alt_n_m), 4)
            novo_mv["z_base"] = round(float(zb_n_m), 4)
            if amb_grava in mapa_amb_mov:
                bx0_m, by0_m, bx1_m, by1_m = mapa_amb_mov[amb_grava]["bounds"]
                if "Parede Norte" in encosto_novo:
                    novo_mv["cy"] = round(by1_m - novo_mv["profundidade"] / 2.0 - 0.01, 4)
                elif "Parede Sul" in encosto_novo:
                    novo_mv["cy"] = round(by0_m + novo_mv["profundidade"] / 2.0 + 0.01, 4)
                elif "Parede Leste" in encosto_novo:
                    novo_mv["cx"] = round(bx1_m - novo_mv["profundidade"] / 2.0 - 0.01, 4)
                elif "Parede Oeste" in encosto_novo:
                    novo_mv["cx"] = round(bx0_m + novo_mv["profundidade"] / 2.0 + 0.01, 4)
            mmov.normalizar_movel_dict(novo_mv, idx=prox_idx)
            dados["moveis"].append(novo_mv)
            st.session_state.versao_editor_mov += 1
            _limpar_cache_lotes()
            st.toast(f"Móvel {novo_mv['id']} ({novo_mv['nome']}) adicionado!", icon="🪑")
            st.rerun()

    if dados["moveis"]:
        df_mov = pd.DataFrame(
            [
                {
                    "ativo": bool(m["ativo"]),
                    "id": m["id"],
                    "nome": m["nome"],
                    "categoria": m["categoria"],
                    "ambiente": m["ambiente"],
                    "tipo_frente": m["tipo_frente"],
                    "portas_abertas": bool(m["portas_abertas"]),
                    "largura": float(m["largura"]),
                    "profundidade": float(m["profundidade"]),
                    "altura": float(m["altura"]),
                    "z_base": float(m["z_base"]),
                    "cx": float(m["cx"]),
                    "cy": float(m["cy"]),
                    "rotacao_graus": float(m["rotacao_graus"]),
                    "material_caixa": m["material_caixa"],
                    "material_tampo": m["material_tampo"],
                    "qtd_modulos": int(m["qtd_modulos"]),
                    "qtd_prateleiras": int(m["qtd_prateleiras"]),
                    "qtd_gavetas": int(m["qtd_gavetas"]),
                    "tem_cabideiro": bool(m["tem_cabideiro"]),
                    "tem_maleiro": bool(m["tem_maleiro"]),
                    "obs_manual": m["obs_manual"],
                }
                for m in dados["moveis"]
            ]
        )

        ed_mov = st.data_editor(
            df_mov,
            use_container_width=True,
            hide_index=True,
            key=f"ed_moveis_v{st.session_state.versao_editor_mov}_{st.session_state.versao_editor_amb}_{st.session_state.versao_editor_tel}",
            column_config={
                "ativo": st.column_config.CheckboxColumn("Ativo"),
                "id": st.column_config.TextColumn("ID", disabled=True),
                "nome": st.column_config.TextColumn("Nome"),
                "categoria": st.column_config.SelectboxColumn("Categoria", options=mmov.OPCOES_CATEGORIA_MOVEL),
                "ambiente": st.column_config.TextColumn("Ambiente"),
                "tipo_frente": st.column_config.SelectboxColumn("Frente / Portas", options=mmov.OPCOES_TIPO_FRENTE),
                "portas_abertas": st.column_config.CheckboxColumn("Portas Abertas?"),
                "largura": st.column_config.NumberColumn("Larg. (m)", min_value=0.25, max_value=12.0, step=0.05, format="%.2f"),
                "profundidade": st.column_config.NumberColumn("Prof. (m)", min_value=0.15, max_value=4.0, step=0.05, format="%.2f"),
                "altura": st.column_config.NumberColumn("Alt. (m)", min_value=0.20, max_value=4.5, step=0.05, format="%.2f"),
                "z_base": st.column_config.NumberColumn("Base Z (m)", min_value=-2.0, max_value=6.0, step=0.05, format="%.2f"),
                "cx": st.column_config.NumberColumn("X (m)", step=0.05, format="%.3f"),
                "cy": st.column_config.NumberColumn("Y (m)", step=0.05, format="%.3f"),
                "rotacao_graus": st.column_config.NumberColumn("Rot. (°)", min_value=0.0, max_value=359.0, step=90.0, format="%.0f"),
                "material_caixa": st.column_config.SelectboxColumn("Material Caixa", options=mmov.OPCOES_MATERIAL_CAIXA),
                "material_tampo": st.column_config.SelectboxColumn("Tampo / Bancada", options=mmov.OPCOES_MATERIAL_TAMPO),
                "qtd_modulos": st.column_config.NumberColumn("Mód.", min_value=1, max_value=10, step=1),
                "qtd_prateleiras": st.column_config.NumberColumn("Prat.", min_value=0, max_value=12, step=1),
                "qtd_gavetas": st.column_config.NumberColumn("Gav.", min_value=0, max_value=12, step=1),
                "tem_cabideiro": st.column_config.CheckboxColumn("Cabid."),
                "tem_maleiro": st.column_config.CheckboxColumn("Maleiro"),
                "obs_manual": st.column_config.TextColumn("Obs."),
            },
        )

        for i, row in ed_mov.iterrows():
            mv_i = dados["moveis"][i]
            mv_i["ativo"] = bool(row["ativo"])
            mv_i["nome"] = str(row["nome"]).strip() or mv_i["id"]
            mv_i["categoria"] = str(row["categoria"])
            mv_i["ambiente"] = str(row["ambiente"] or "").strip()
            mv_i["tipo_frente"] = str(row["tipo_frente"])
            mv_i["portas_abertas"] = bool(row["portas_abertas"])
            mv_i["largura"] = float(row["largura"])
            mv_i["profundidade"] = float(row["profundidade"])
            mv_i["altura"] = float(row["altura"])
            mv_i["z_base"] = float(row["z_base"])
            mv_i["cx"] = float(row["cx"])
            mv_i["cy"] = float(row["cy"])
            mv_i["rotacao_graus"] = float(row["rotacao_graus"])
            mv_i["material_caixa"] = str(row["material_caixa"])
            mv_i["material_tampo"] = str(row["material_tampo"])
            mv_i["qtd_modulos"] = int(row["qtd_modulos"])
            mv_i["qtd_prateleiras"] = int(row["qtd_prateleiras"])
            mv_i["qtd_gavetas"] = int(row["qtd_gavetas"])
            mv_i["tem_cabideiro"] = bool(row["tem_cabideiro"])
            mv_i["tem_maleiro"] = bool(row["tem_maleiro"])
            mv_i["obs_manual"] = str(row["obs_manual"] or "").strip()
            mmov.normalizar_movel_dict(mv_i, idx=i + 1)

        ca_m1, ca_m2, ca_m3 = st.columns([1.4, 0.8, 0.8])
        ops_mov_acao = [f"{m['id']} — {m['nome']}" for m in dados["moveis"]]
        idx_mv_ac = ca_m1.selectbox("Ação rápida em um móvel:", range(len(dados["moveis"])), format_func=lambda k: ops_mov_acao[k], key="sel_acao_mov")
        if ca_m2.button("📄 Duplicar Móvel", use_container_width=True, key="btn_dup_mov"):
            base_m = copy.deepcopy(dados["moveis"][idx_mv_ac])
            nums_ex = [int(re.match(r"^M(\d+)$", str(x["id"]), re.I).group(1)) for x in dados["moveis"] if re.match(r"^M(\d+)$", str(x["id"]), re.I)]
            prox_id = max(nums_ex + [0]) + 1
            base_m["id"] = f"M{prox_id:02d}"
            base_m["nome"] = f"{base_m['nome'][:28]} (Cópia)"
            base_m["cx"] = round(float(base_m["cx"]) + 0.40, 4)
            dados["moveis"].append(mmov.normalizar_movel_dict(base_m, idx=prox_id))
            st.session_state.versao_editor_mov += 1
            _limpar_cache_lotes()
            st.rerun()
        if ca_m3.button("🗑️ Remover Móvel", use_container_width=True, key="btn_del_mov"):
            dados["moveis"].pop(idx_mv_ac)
            st.session_state.versao_editor_mov += 1
            _limpar_cache_lotes()
            st.rerun()

        st.divider()
        st.subheader("🖼️ Prévia Técnica de Marcenaria (Elevação Frontal + Modulação Interna)")
        cgm1, cgm2 = st.columns(2)
        mostrar_int_svg_mov = cgm1.checkbox("Mostrar modulação interna tracejada (portas fechadas)", value=True, key="chk_int_svg_mov")
        tema_esc_svg_mov = cgm2.toggle("Fundo Escuro nas Prévias", value=True, key="tog_tema_svg_mov")

        movs_vis_gal = [m for m in dados["moveis"] if m.get("ativo", True)]
        if movs_vis_gal:
            cards_mov_html = "".join(
                mmov.gerar_svg_movel(
                    mv,
                    mostrar_interno_tracejado=mostrar_int_svg_mov,
                    largura_px=310,
                    altura_px=260,
                    tema_escuro=tema_esc_svg_mov,
                )
                for mv in movs_vis_gal
            )
            lin_mv = (len(movs_vis_gal) + 2) // 3
            alt_gal_mv = max(290, min(600, lin_mv * 275 + 20))
            components.html(
                "<div style='display:grid; grid-template-columns:repeat(auto-fill, minmax(300px, 1fr)); gap:10px; padding:4px;'>"
                + cards_mov_html
                + "</div>",
                height=alt_gal_mv,
                scrolling=True,
            )

        st.divider()
        st.subheader("📋 Quadro de Marcenaria & Prancha Executiva em DXF (1:1)")
        cols_mv, rows_mv, tot_mv = mmov.montar_dados_quadro_moveis(dados["moveis"])
        st.dataframe(pd.DataFrame(rows_mv, columns=cols_mv), use_container_width=True, hide_index=True)

        cm_d1, cm_d2, cm_d3 = st.columns([1.6, 1.0, 1.0])
        inc_int_dxf_mov = cm_d1.checkbox("Incluir modulação interna tracejada no DXF", value=True, key="chk_int_dxf_mov")
        cols_dxf_mov = cm_d2.number_input("Colunas na Prancha", 1, 5, 2, 1, key="num_cols_dxf_mov")
        esc_dxf_mov = cm_d3.number_input("Escala DXF", 0.25, 5.0, 1.0, 0.25, key="num_esc_dxf_mov")
        if tot_mv > 0:
            dxf_mov_bytes = mmov.exportar_detalhes_moveis_dxf(
                dados["moveis"],
                incluir_interno_tracejado=inc_int_dxf_mov,
                colunas=int(cols_dxf_mov),
                escala=esc_dxf_mov,
            )
            st.download_button(
                f"⬇️ Baixar Prancha de Marcenaria — {tot_mv} Móvel(is) (.DXF)",
                data=dxf_mov_bytes,
                file_name="DETALHAMENTO_MARCENARIA_MOVEIS.dxf",
                mime="application/dxf",
                type="primary",
                use_container_width=True,
            )
    else:
        st.info("Nenhum móvel cadastrado ainda. Use o painel **➕ Adicionar Novo Móvel Paramétrico** acima para começar.")

# ==============================================================================
# ABA 3: AMBIENTES, MULTI-TELHADOS (POR POLILINHAS), ELÉTRICA E VIGAS
# ==============================================================================
with aba_param:
    st.subheader("1. Lajes e Níveis Estruturais")
    c1, c2, c3, c4 = st.columns(4)
    cfg["nivel_piso_base"] = c1.number_input("Nível Piso Base (m)", -5.0, 20.0, float(cfg["nivel_piso_base"]), 0.05)
    cfg["espessura_laje_piso"] = c2.number_input("Espessura Laje Piso (m)", 0.05, 0.50, float(cfg["espessura_laje_piso"]), 0.01)
    cfg["nivel_laje_sup"] = c3.number_input("Nível Fundo Laje Superior (m)", 2.0, 10.0, float(cfg["nivel_laje_sup"]), 0.05)
    cfg["espessura_laje_sup"] = c4.number_input("Espessura Laje Superior (m)", 0.05, 0.50, float(cfg["espessura_laje_sup"]), 0.01)

    z_topo_laje_atual = float(cfg["nivel_laje_sup"]) + float(cfg["espessura_laje_sup"])

    st.divider()
    st.subheader("2. Ambientes Reconhecidos (Nível do Piso e Forro de Gesso 1,5 cm)")
    df_amb = pd.DataFrame(
        [
            {
                "nome": a["nome"],
                "area": a["area"],
                "nivel_piso": a["nivel_piso"],
                "tem_gesso": bool(a.get("tem_gesso", True)),
                "altura_gesso": a["altura_gesso"],
                "espessura_gesso": a["espessura_gesso"],
                "peitoril_janela": a["peitoril_janela"],
                "altura_janela": a["altura_janela"],
                "altura_porta": a["altura_porta"],
                "altura_soleira": a["altura_soleira"],
            }
            for a in dados["ambientes"]
        ]
    )
    ed_amb = st.data_editor(
        df_amb,
        use_container_width=True,
        hide_index=True,
        key=f"ed_ambientes_v{st.session_state.versao_editor_amb}",
        column_config={
            "nome": st.column_config.TextColumn("Ambiente"),
            "area": st.column_config.NumberColumn("Área (m²)", disabled=True, format="%.2f"),
            "nivel_piso": st.column_config.NumberColumn("Nível Piso (m)", step=0.01, format="%.2f"),
            "tem_gesso": st.column_config.CheckboxColumn("Forro Gesso?"),
            "altura_gesso": st.column_config.NumberColumn("Alt. Gesso (m)", step=0.05, format="%.2f"),
            "espessura_gesso": st.column_config.NumberColumn("Esp. Gesso (m)", step=0.005, format="%.3f"),
            "peitoril_janela": st.column_config.NumberColumn("Peitoril Padrão (m)", step=0.05, format="%.2f"),
            "altura_janela": st.column_config.NumberColumn("Alt. Janela Padrão (m)", step=0.05, format="%.2f"),
            "altura_porta": st.column_config.NumberColumn("Alt. Porta Padrão (m)", step=0.05, format="%.2f"),
            "altura_soleira": st.column_config.NumberColumn("Soleira Padrão (m)", step=0.005, format="%.3f"),
        },
    )
    for i, row in ed_amb.iterrows():
        nome_ant = dados["ambientes"][i]["nome"]
        nome_nv = str(row["nome"]).strip()
        if nome_nv and nome_nv != nome_ant:
            _renomear_ambiente_em_todo_projeto(dados, nome_ant, nome_nv)
        dados["ambientes"][i]["tem_gesso"] = bool(row["tem_gesso"])
        for col in ["nivel_piso", "altura_gesso", "espessura_gesso", "peitoril_janela", "altura_janela", "altura_porta", "altura_soleira"]:
            dados["ambientes"][i][col] = float(row[col])

    if st.button("Copiar Peitoris/Alturas dos Ambientes para as Esquadrias daquele Ambiente"):
        mapa_amb = {a["nome"]: a for a in dados["ambientes"]}
        for esq in dados["esquadrias"]:
            if esq.get("ambiente") in mapa_amb:
                a = mapa_amb[esq["ambiente"]]
                if esq["tipo"] == "Janela":
                    esq["peitoril"] = float(a["peitoril_janela"])
                    esq["altura"] = float(a["altura_janela"])
                else:
                    esq["altura"] = float(a["altura_porta"])
                    esq["soleira"] = float(a["altura_soleira"])
        st.session_state.versao_editor_esq += 1
        _limpar_cache_lotes()
        st.success("Alturas das esquadrias atualizadas por ambiente!")
        st.rerun()

    with st.expander("✂️ Dividir Ambiente Aberto ou 🔗 Unir Dois Ambientes Manualmente", expanded=False):
        col_ferr, col_mapa_amb = st.columns([1.05, 1.35])
        nomes_amb_atual = [a["nome"] for a in dados["ambientes"]]
        destaques_mapa = []
        linha_previa = None

        with col_ferr:
            acao_amb = st.radio("Operação:", ["✂️ Dividir Ambiente Aberto", "🔗 Unir Ambientes"], horizontal=True)

            if acao_amb == "✂️ Dividir Ambiente Aberto" and nomes_amb_atual:
                amb_div_nome = st.selectbox("Ambiente a dividir:", nomes_amb_atual, key="sel_amb_div")
                amb_div = next(a for a in dados["ambientes"] if a["nome"] == amb_div_nome)
                destaques_mapa = [amb_div_nome]
                ax0, ay0, ax1, ay1 = amb_div["bounds"]
                dy_a = max(0.20, ay1 - ay0)

                modo_linha = st.radio(
                    "Tipo de linha divisória:",
                    ["Horizontal (corta em Y)", "Vertical (corta em X)", "Livre (P1 → P2)"],
                    horizontal=True,
                )

                if modo_linha == "Horizontal (corta em Y)":
                    y_corte = st.slider(
                        "Posição Y da linha divisória (m):",
                        float(ay0 + 0.05),
                        float(ay1 - 0.05),
                        float(round(0.5 * (ay0 + ay1), 2)),
                        0.05,
                        key=f"div_y_{amb_div_nome}",
                    )
                    x_ini, x_fim = st.slider(
                        "Trecho em X (ajuste para cômodos em L):",
                        float(ax0),
                        float(ax1),
                        (float(ax0), float(ax1)),
                        0.05,
                        key=f"div_xspan_{amb_div_nome}",
                    )
                    p1_div, p2_div = (x_ini, y_corte), (x_fim, y_corte)

                elif modo_linha == "Vertical (corta em X)":
                    x_corte = st.slider(
                        "Posição X da linha divisória (m):",
                        float(ax0 + 0.05),
                        float(ax1 - 0.05),
                        float(round(0.5 * (ax0 + ax1), 2)),
                        0.05,
                        key=f"div_x_{amb_div_nome}",
                    )
                    y_ini, y_fim = st.slider(
                        "Trecho em Y (ajuste para cômodos em L):",
                        float(ay0),
                        float(ay1),
                        (float(ay0), float(ay1)),
                        0.05,
                        key=f"div_yspan_{amb_div_nome}",
                    )
                    p1_div, p2_div = (x_corte, y_ini), (x_corte, y_fim)

                else:
                    cp1, cp2 = st.columns(2)
                    x1_l = cp1.number_input("P1 X (m)", value=float(round(ax0, 2)), step=0.10, key=f"p1x_{amb_div_nome}")
                    y1_l = cp2.number_input("P1 Y (m)", value=float(round(ay0 + 0.5 * dy_a, 2)), step=0.10, key=f"p1y_{amb_div_nome}")
                    x2_l = cp1.number_input("P2 X (m)", value=float(round(ax1, 2)), step=0.10, key=f"p2x_{amb_div_nome}")
                    y2_l = cp2.number_input("P2 Y (m)", value=float(round(ay0 + 0.5 * dy_a, 2)), step=0.10, key=f"p2y_{amb_div_nome}")
                    p1_div, p2_div = (x1_l, y1_l), (x2_l, y2_l)

                linha_previa = (p1_div, p2_div)
                cn1, cn2 = st.columns(2)
                nome_p1 = cn1.text_input("Nome da Parte 1", value=f"{amb_div_nome} 1")
                nome_p2 = cn2.text_input("Nome da Parte 2", value=f"{amb_div_nome} 2")

                if st.button("✂️ Dividir Ambiente Agora", type="primary", use_container_width=True):
                    _salvar_snapshot_ambientes(dados)
                    tem_g_orig = bool(amb_div.get("tem_gesso", True))
                    ok, msg = mdxf.dividir_ambiente_por_linha(dados, amb_div_nome, p1_div, p2_div, nome_p1, nome_p2)
                    if ok:
                        for a_novo in dados["ambientes"]:
                            a_novo.setdefault("tem_gesso", tem_g_orig)
                        st.session_state.operacoes_ambientes.append(
                            {
                                "tipo": "dividir",
                                "p1": [round(float(p1_div[0]), 4), round(float(p1_div[1]), 4)],
                                "p2": [round(float(p2_div[0]), 4), round(float(p2_div[1]), 4)],
                                "nome_1": nome_p1,
                                "nome_2": nome_p2,
                            }
                        )
                        st.session_state.versao_editor_amb += 1
                        st.session_state.versao_editor_esq += 1
                        _limpar_cache_lotes()
                        st.success(msg)
                        st.rerun()
                    else:
                        st.session_state.historico_ambientes.pop()
                        st.warning(msg)

            elif acao_amb == "🔗 Unir Ambientes":
                ambs_unir = st.multiselect("Selecione 2 ou mais ambientes adjacentes:", nomes_amb_atual, key="ms_amb_unir")
                destaques_mapa = ambs_unir
                sug_uniao = " / ".join(ambs_unir[:2])[:32] if len(ambs_unir) >= 2 else "Ambiente Integrado"
                novo_nome_uniao = st.text_input("Nome do Ambiente Unificado:", value=sug_uniao)

                if st.button("🔗 Unir Ambientes Selecionados", type="primary", use_container_width=True, disabled=len(ambs_unir) < 2):
                    _salvar_snapshot_ambientes(dados)
                    pontos_unir = [
                        [round(float(a["cx"]), 4), round(float(a["cy"]), 4)]
                        for a in dados["ambientes"]
                        if a["nome"] in set(ambs_unir)
                    ]
                    ok, msg = mdxf.unir_ambientes(dados, ambs_unir, novo_nome_uniao)
                    if ok:
                        st.session_state.operacoes_ambientes.append(
                            {
                                "tipo": "unir",
                                "pontos": pontos_unir,
                                "novo_nome": novo_nome_uniao,
                            }
                        )
                        st.session_state.versao_editor_amb += 1
                        st.session_state.versao_editor_esq += 1
                        _limpar_cache_lotes()
                        st.success(msg)
                        st.rerun()
                    else:
                        st.session_state.historico_ambientes.pop()
                        st.warning(msg)

            if st.session_state.historico_ambientes:
                if st.button("↩️ Desfazer Última Divisão / União", use_container_width=True):
                    snap = st.session_state.historico_ambientes.pop()
                    if isinstance(snap, tuple):
                        dados["ambientes"], st.session_state.operacoes_ambientes = snap
                    else:
                        dados["ambientes"] = snap
                    mdxf.reassociar_elementos_aos_ambientes(dados)
                    st.session_state.versao_editor_amb += 1
                    st.session_state.versao_editor_esq += 1
                    _limpar_cache_lotes()
                    st.rerun()

            if st.session_state.operacoes_ambientes:
                st.caption(
                    f"📌 {len(st.session_state.operacoes_ambientes)} operação(ões) manual(is) gravada(s) para reaplicação automática no Smart Sync."
                )

        with col_mapa_amb:
            fig_amb = mvc.criar_figura_ambientes_2d_plotly(
                dados,
                ambientes_destaque=destaques_mapa,
                linha_divisoria=linha_previa,
            )
            st.plotly_chart(fig_amb, use_container_width=True)

    # ==========================================================================
    # SEÇÃO 3: SISTEMA MULTI-TELHADOS (CIRCUNSCRITOS ÀS POLILINHAS FECHADAS)
    # ==========================================================================
    st.divider()
    st.subheader("3. Telhados (Circunscritos às Polilinhas Fechadas da Layer Escolhida)")
    st.caption(
        "Cada polilinha fechada na layer **Telhados / Cobertura** gera um telhado independente. "
        "Suporta **4 casas decimais** em alturas e nível base Z, modo **Por Cumeeira e Pontas (Z)** "
        "(com altura da ponta diferente em cada água) e escolha do **eixo X e Y da cumeeira** em 2 ou 4 águas "
        "com cálculo automático de todas as inclinações (%) e dimensões reais."
    )
    cfg["telhado"]["cortar_paredes_colunas"] = st.checkbox(
        "✂️ Cortar automaticamente paredes, vergas/bandeiras e colunas/pilares pelos telhados (evita elementos atravessando a cobertura)",
        value=bool(cfg["telhado"].get("cortar_paredes_colunas", True)),
        key="chk_cortar_paredes_telhado",
    )

    if dados["telhados"]:
        op_telha_dyn = list(dict.fromkeys(OPCOES_TELHA + [str(t.get("tipo_telha", "")) for t in dados["telhados"] if t.get("tipo_telha")]))
        op_aguas_dyn = list(dict.fromkeys(OPCOES_AGUAS + [str(t.get("num_aguas", "")) for t in dados["telhados"] if t.get("num_aguas")]))
        op_dir_dyn = list(dict.fromkeys(OPCOES_DIRECAO_QUEDA + [str(t.get("direcao_queda", "")) for t in dados["telhados"] if t.get("direcao_queda")]))
        op_modo_dyn = list(dict.fromkeys(OPCOES_MODO_ALTURA_TEL + [str(t.get("modo_altura", "")) for t in dados["telhados"] if t.get("modo_altura")]))

        df_tel = pd.DataFrame(
            [
                {
                    "ativo": bool(t.get("ativo", True)),
                    "id": t["id"],
                    "nome": t.get("nome", t["id"]),
                    "area": float(t.get("area", 0.0)),
                    "tipo_telha": t.get("tipo_telha", "Telha Colonial"),
                    "num_aguas": t.get("num_aguas", "2 Águas"),
                    "direcao_queda": t.get("direcao_queda", "Norte / Sul (Cumeeira X)"),
                    "modo_altura": t.get("modo_altura", "Por Inclinação (%)"),
                    "inclinacao_pct": float(t.get("inclinacao_pct", 30.0)),
                    "altura_cumeeira": float(t.get("altura_cumeeira", 1.2000)),
                    "z_base": float(t.get("z_base", z_topo_laje_atual)),
                    "z_ponta_norte": float(t.get("z_ponta_norte", t.get("z_base", z_topo_laje_atual))),
                    "z_ponta_sul": float(t.get("z_ponta_sul", t.get("z_base", z_topo_laje_atual))),
                    "z_ponta_leste": float(t.get("z_ponta_leste", t.get("z_base", z_topo_laje_atual))),
                    "z_ponta_oeste": float(t.get("z_ponta_oeste", t.get("z_base", z_topo_laje_atual))),
                    "usar_cumeeira_xy": bool(t.get("usar_cumeeira_xy", False)),
                    "cumeeira_x": float(t.get("cumeeira_x", t.get("cx", 0.0))),
                    "cumeeira_y": float(t.get("cumeeira_y", t.get("cy", 0.0))),
                    "beiral": float(t.get("beiral", 0.0000)),
                }
                for t in dados["telhados"]
            ]
        )

        ed_tel = st.data_editor(
            df_tel,
            use_container_width=True,
            hide_index=True,
            key=f"ed_telhados_v{st.session_state.versao_editor_tel}",
            column_config={
                "ativo": st.column_config.CheckboxColumn("Ativo"),
                "id": st.column_config.TextColumn("ID", disabled=True),
                "nome": st.column_config.TextColumn("Nome do Telhado"),
                "area": st.column_config.NumberColumn("Área (m²)", disabled=True, format="%.2f"),
                "tipo_telha": st.column_config.SelectboxColumn("Tipo de Telha", options=op_telha_dyn),
                "num_aguas": st.column_config.SelectboxColumn("Águas", options=op_aguas_dyn),
                "direcao_queda": st.column_config.SelectboxColumn("Direção das Quedas", options=op_dir_dyn),
                "modo_altura": st.column_config.SelectboxColumn("Definir por", options=op_modo_dyn),
                "inclinacao_pct": st.column_config.NumberColumn("Inclinação (%)", min_value=0.0, max_value=200.0, step=0.5, format="%.2f"),
                "altura_cumeeira": st.column_config.NumberColumn("Alt. Cumeeira (m)", min_value=0.0000, max_value=15.0000, step=0.0001, format="%.4f"),
                "z_base": st.column_config.NumberColumn("Nível Base Z (m)", min_value=-5.0000, max_value=30.0000, step=0.0001, format="%.4f"),
                "z_ponta_norte": st.column_config.NumberColumn("Ponta Norte Z (m)", min_value=-5.0000, max_value=30.0000, step=0.0001, format="%.4f"),
                "z_ponta_sul": st.column_config.NumberColumn("Ponta Sul Z (m)", min_value=-5.0000, max_value=30.0000, step=0.0001, format="%.4f"),
                "z_ponta_leste": st.column_config.NumberColumn("Ponta Leste Z (m)", min_value=-5.0000, max_value=30.0000, step=0.0001, format="%.4f"),
                "z_ponta_oeste": st.column_config.NumberColumn("Ponta Oeste Z (m)", min_value=-5.0000, max_value=30.0000, step=0.0001, format="%.4f"),
                "usar_cumeeira_xy": st.column_config.CheckboxColumn("Cumeeira X/Y Manual"),
                "cumeeira_x": st.column_config.NumberColumn("Cumeeira X (m)", step=0.0001, format="%.4f"),
                "cumeeira_y": st.column_config.NumberColumn("Cumeeira Y (m)", step=0.0001, format="%.4f"),
                "beiral": st.column_config.NumberColumn("Beiral (m)", min_value=-0.5000, max_value=2.5000, step=0.0001, format="%.4f"),
            },
        )

        for i, row in ed_tel.iterrows():
            tel = dados["telhados"][i]
            z_base_ant = float(tel.get("z_base", z_topo_laje_atual))
            cum_x_ant = float(tel.get("cumeeira_x", tel.get("cx", 0.0)))
            cum_y_ant = float(tel.get("cumeeira_y", tel.get("cy", 0.0)))
            pontas_ant = (
                float(tel.get("z_ponta_norte", z_base_ant)),
                float(tel.get("z_ponta_sul", z_base_ant)),
                float(tel.get("z_ponta_leste", z_base_ant)),
                float(tel.get("z_ponta_oeste", z_base_ant)),
            )

            tel["ativo"] = bool(row["ativo"])
            tel["nome"] = str(row["nome"]).strip() or tel["id"]
            tel["tipo_telha"] = str(row["tipo_telha"])
            tel["num_aguas"] = str(row["num_aguas"])
            tel["direcao_queda"] = str(row["direcao_queda"])
            tel["modo_altura"] = str(row["modo_altura"])
            tel["inclinacao_pct"] = float(row["inclinacao_pct"])
            tel["altura_cumeeira"] = round(float(row["altura_cumeeira"]), 4)
            tel["beiral"] = round(float(row["beiral"]), 4)
            tel["z_base"] = round(float(row["z_base"]), 4)

            p_n = round(float(row["z_ponta_norte"]), 4)
            p_s = round(float(row["z_ponta_sul"]), 4)
            p_l = round(float(row["z_ponta_leste"]), 4)
            p_o = round(float(row["z_ponta_oeste"]), 4)
            pontas_editadas = (
                abs(p_n - pontas_ant[0]) > 1e-6
                or abs(p_s - pontas_ant[1]) > 1e-6
                or abs(p_l - pontas_ant[2]) > 1e-6
                or abs(p_o - pontas_ant[3]) > 1e-6
            )

            if pontas_editadas:
                tel["z_ponta_norte"] = p_n
                tel["z_ponta_sul"] = p_s
                tel["z_ponta_leste"] = p_l
                tel["z_ponta_oeste"] = p_o
                if tel["modo_altura"] != "Por Cumeeira e Pontas (Z)":
                    tel["modo_altura"] = "Por Cumeeira e Pontas (Z)"
            elif abs(tel["z_base"] - z_base_ant) > 1e-6 and tel["modo_altura"] != "Por Cumeeira e Pontas (Z)":
                tel["z_ponta_norte"] = tel["z_base"]
                tel["z_ponta_sul"] = tel["z_base"]
                tel["z_ponta_leste"] = tel["z_base"]
                tel["z_ponta_oeste"] = tel["z_base"]
            else:
                tel["z_ponta_norte"] = p_n
                tel["z_ponta_sul"] = p_s
                tel["z_ponta_leste"] = p_l
                tel["z_ponta_oeste"] = p_o

            cx_nv = round(float(row["cumeeira_x"]), 4)
            cy_nv = round(float(row["cumeeira_y"]), 4)
            usar_xy_nv = bool(row["usar_cumeeira_xy"])
            if abs(cx_nv - cum_x_ant) > 1e-6 or abs(cy_nv - cum_y_ant) > 1e-6:
                usar_xy_nv = True
            tel["usar_cumeeira_xy"] = usar_xy_nv
            tel["cumeeira_x"] = cx_nv
            tel["cumeeira_y"] = cy_nv

            _sincronizar_aliases_telhado(tel, z_topo_laje_atual)

        with st.expander("🎯 Ajuste Fino de Cumeeira (X, Y), Pontas por Água e Tabela de Inclinações Reais", expanded=True):
            opcoes_tel_sel = [f"{t['id']} — {t['nome']}" for t in dados["telhados"]]
            idx_t_sel = st.selectbox(
                "Selecione o telhado para configurar Cumeeira (X, Y) e Pontas:",
                range(len(dados["telhados"])),
                format_func=lambda idx: opcoes_tel_sel[idx],
                key="sel_tel_ajuste_fino",
            )
            tel_sel = dados["telhados"][idx_t_sel]
            analise_sel = mdxf.calcular_analise_telhado(tel_sel, z_topo_laje=z_topo_laje_atual)
            bx0_t, by0_t, bx1_t, by1_t = analise_sel["bounds_ef"]
            xm_t = round(0.5 * (bx0_t + bx1_t), 4)
            ym_t = round(0.5 * (by0_t + by1_t), 4)
            vt = st.session_state.versao_editor_tel
            tid = tel_sel["id"]

            cf1, cf2, cf3, cf4 = st.columns(4)
            modo_novo_f = cf1.selectbox(
                "Modo de Definição da Altura",
                OPCOES_MODO_ALTURA_TEL,
                index=OPCOES_MODO_ALTURA_TEL.index(tel_sel["modo_altura"]) if tel_sel["modo_altura"] in OPCOES_MODO_ALTURA_TEL else 0,
                key=f"tf_modo_{tid}_{vt}",
            )
            z_base_f = cf2.number_input(
                "Nível Base Z (m)",
                min_value=-5.0000,
                max_value=30.0000,
                value=float(tel_sel["z_base"]),
                step=0.0001,
                format="%.4f",
                key=f"tf_zbase_{tid}_{vt}",
            )
            h_cum_f = cf3.number_input(
                "Alt. Cumeeira sobre Base (m)",
                min_value=0.0000,
                max_value=15.0000,
                value=float(tel_sel["altura_cumeeira"]),
                step=0.0001,
                format="%.4f",
                key=f"tf_hcum_{tid}_{vt}",
            )
            z_cum_abs_atual = round(float(tel_sel["z_base"]) + float(tel_sel["altura_cumeeira"]), 4)
            z_cum_abs_f = cf4.number_input(
                "Cota Z Absoluta da Cumeeira (m)",
                min_value=-5.0000,
                max_value=45.0000,
                value=z_cum_abs_atual,
                step=0.0001,
                format="%.4f",
                key=f"tf_zcumabs_{tid}_{vt}",
            )

            st.markdown("**Altura Z da Ponta do Telhado em Cada Lado (para modo 'Por Cumeeira e Pontas (Z)'):**")
            cpn, cps, cpl, cpo = st.columns(4)
            zp_n_f = cpn.number_input(
                "Ponta Norte (+Y) Z (m)",
                min_value=-5.0000, max_value=30.0000,
                value=float(tel_sel["z_ponta_norte"]),
                step=0.0001, format="%.4f",
                key=f"tf_zpn_{tid}_{vt}",
            )
            zp_s_f = cps.number_input(
                "Ponta Sul (-Y) Z (m)",
                min_value=-5.0000, max_value=30.0000,
                value=float(tel_sel["z_ponta_sul"]),
                step=0.0001, format="%.4f",
                key=f"tf_zps_{tid}_{vt}",
            )
            zp_l_f = cpl.number_input(
                "Ponta Leste (+X) Z (m)",
                min_value=-5.0000, max_value=30.0000,
                value=float(tel_sel["z_ponta_leste"]),
                step=0.0001, format="%.4f",
                key=f"tf_zpl_{tid}_{vt}",
            )
            zp_o_f = cpo.number_input(
                "Ponta Oeste (-X) Z (m)",
                min_value=-5.0000, max_value=30.0000,
                value=float(tel_sel["z_ponta_oeste"]),
                step=0.0001, format="%.4f",
                key=f"tf_zpo_{tid}_{vt}",
            )

            usar_xy_f = bool(tel_sel.get("usar_cumeeira_xy", False))
            cum_x_f = float(tel_sel.get("cumeeira_x", xm_t))
            cum_y_f = float(tel_sel.get("cumeeira_y", ym_t))
            comp_cum_f = float(tel_sel.get("comp_cumeeira", 0.0))

            if tel_sel["num_aguas"] in ("2 Águas", "4 Águas"):
                st.markdown(
                    f"**Posição da Cumeeira no Projeto (Limites reais do telhado: X ∈ `[{bx0_t:.4f}, {bx1_t:.4f}]` | Y ∈ `[{by0_t:.4f}, {by1_t:.4f}]`):**"
                )
                cxy1, cxy2, cxy3, cxy4 = st.columns([1.0, 1.1, 1.1, 1.1])
                usar_xy_f = cxy1.checkbox(
                    "Usar Cumeeira X/Y Personalizada",
                    value=usar_xy_f,
                    key=f"tf_usarxy_{tid}_{vt}",
                )
                min_x_ok = round(bx0_t + min(0.05, 0.15 * max(0.1, bx1_t - bx0_t)), 4)
                max_x_ok = round(bx1_t - min(0.05, 0.15 * max(0.1, bx1_t - bx0_t)), 4)
                min_y_ok = round(by0_t + min(0.05, 0.15 * max(0.1, by1_t - by0_t)), 4)
                max_y_ok = round(by1_t - min(0.05, 0.15 * max(0.1, by1_t - by0_t)), 4)

                cum_x_val = min(max_x_ok, max(min_x_ok, cum_x_f))
                cum_y_val = min(max_y_ok, max(min_y_ok, cum_y_f))

                cum_x_f = cxy2.number_input(
                    "Eixo X da Cumeeira (m)",
                    min_value=min_x_ok,
                    max_value=max_x_ok,
                    value=float(cum_x_val),
                    step=0.0001,
                    format="%.4f",
                    key=f"tf_cumx_{tid}_{vt}",
                )
                cum_y_f = cxy3.number_input(
                    "Eixo Y da Cumeeira (m)",
                    min_value=min_y_ok,
                    max_value=max_y_ok,
                    value=float(cum_y_val),
                    step=0.0001,
                    format="%.4f",
                    key=f"tf_cumy_{tid}_{vt}",
                )
                if tel_sel["num_aguas"] == "4 Águas":
                    comp_cum_f = cxy4.number_input(
                        "Compr. Cumeeira (m) [0 = Ponto X,Y]",
                        min_value=0.0000,
                        max_value=round(max(bx1_t - bx0_t, by1_t - by0_t), 4),
                        value=float(comp_cum_f),
                        step=0.0001,
                        format="%.4f",
                        key=f"tf_compc_{tid}_{vt}",
                    )
                else:
                    eixo_ativo_txt = "Eixo Y altera as águas Norte/Sul" if "X" in tel_sel["direcao_queda"] else "Eixo X altera as águas Leste/Oeste"
                    cxy4.caption(f"ℹ️ {eixo_ativo_txt}")

            ba1, ba2, ba3 = st.columns(3)
            if ba1.button("💾 Aplicar Ajustes Neste Telhado", type="primary", use_container_width=True, key=f"btn_apply_tf_{tid}"):
                tel_sel["modo_altura"] = modo_novo_f
                tel_sel["z_base"] = round(float(z_base_f), 4)
                if abs(float(z_cum_abs_f) - z_cum_abs_atual) > 1e-6 and abs(float(h_cum_f) - float(tel_sel["altura_cumeeira"])) <= 1e-6:
                    tel_sel["altura_cumeeira"] = round(max(0.0, float(z_cum_abs_f) - float(z_base_f)), 4)
                else:
                    tel_sel["altura_cumeeira"] = round(float(h_cum_f), 4)

                tel_sel["z_ponta_norte"] = round(float(zp_n_f), 4)
                tel_sel["z_ponta_sul"] = round(float(zp_s_f), 4)
                tel_sel["z_ponta_leste"] = round(float(zp_l_f), 4)
                tel_sel["z_ponta_oeste"] = round(float(zp_o_f), 4)

                if tel_sel["num_aguas"] in ("2 Águas", "4 Águas"):
                    if abs(cum_x_f - float(tel_sel.get("cumeeira_x", xm_t))) > 1e-6 or abs(cum_y_f - float(tel_sel.get("cumeeira_y", ym_t))) > 1e-6:
                        usar_xy_f = True
                    tel_sel["usar_cumeeira_xy"] = bool(usar_xy_f)
                    tel_sel["cumeeira_x"] = round(float(cum_x_f), 4)
                    tel_sel["cumeeira_y"] = round(float(cum_y_f), 4)
                    tel_sel["comp_cumeeira"] = round(float(comp_cum_f), 4)

                _sincronizar_aliases_telhado(tel_sel, z_topo_laje_atual)
                st.session_state.versao_editor_tel += 1
                _limpar_cache_lotes()
                st.rerun()

            if ba2.button("🎯 Centralizar Cumeeira (X, Y)", use_container_width=True, key=f"btn_center_tf_{tid}"):
                tel_sel["usar_cumeeira_xy"] = False
                tel_sel["cumeeira_x"] = xm_t
                tel_sel["cumeeira_y"] = ym_t
                tel_sel["comp_cumeeira"] = 0.0
                _sincronizar_aliases_telhado(tel_sel, z_topo_laje_atual)
                st.session_state.versao_editor_tel += 1
                _limpar_cache_lotes()
                st.rerun()

            if ba3.button("📏 Igualar Pontas ao Nível Base Z", use_container_width=True, key=f"btn_eq_pontas_{tid}"):
                zb_eq = round(float(z_base_f), 4)
                tel_sel["z_base"] = zb_eq
                tel_sel["z_ponta_norte"] = zb_eq
                tel_sel["z_ponta_sul"] = zb_eq
                tel_sel["z_ponta_leste"] = zb_eq
                tel_sel["z_ponta_oeste"] = zb_eq
                _sincronizar_aliases_telhado(tel_sel, z_topo_laje_atual)
                st.session_state.versao_editor_tel += 1
                _limpar_cache_lotes()
                st.rerun()

            analise_exib = mdxf.calcular_analise_telhado(tel_sel, z_topo_laje=z_topo_laje_atual)
            if analise_exib["aguas"]:
                st.markdown(f"**📊 Inclinações e Dimensões Reais Calculadas Automaticamente — `{tel_sel['id']} ({tel_sel['nome']})`:**")
                df_aguas = pd.DataFrame(
                    [
                        {
                            "Água / Lado": a["lado"],
                            "Z Cumeeira (m)": f"{a['z_cumeeira']:.4f}",
                            "Z Ponta (m)": f"{a['z_ponta']:.4f}",
                            "Desnível ΔZ (m)": f"{a['desnivel_m']:.4f}",
                            "Projeção Horiz. (m)": f"{a['projecao_horiz_m']:.4f}",
                            "Compr. Real Inclinado (m)": f"{a['comprimento_real_m']:.4f}",
                            "Inclinação (%)": f"{a['inclinacao_pct']:.2f}%",
                            "Ângulo (°)": f"{a['angulo_graus']:.2f}°",
                            "Área Real (m²)": f"{a['area_real_m2']:.2f}",
                        }
                        for a in analise_exib["aguas"]
                    ]
                )
                st.dataframe(df_aguas, use_container_width=True, hide_index=True)

        c_tmap1, c_tmap2 = st.columns([1.4, 1.0])
        with c_tmap1:
            st.plotly_chart(_criar_figura_telhados_2d_plotly(dados, cfg), use_container_width=True)
        with c_tmap2:
            st.markdown("**📐 Resumo Calculado de Cada Telhado:**")
            for tel in dados["telhados"]:
                an_t = mdxf.calcular_analise_telhado(tel, z_topo_laje=z_topo_laje_atual)
                status_t = "Ativo" if tel["ativo"] else "Oculto"
                det_aguas_md = " • ".join(
                    f"`{a['codigo']}: {a['inclinacao_pct']:.2f}%` (Ponta `{a['z_ponta']:.4f}m`, Lreal `{a['comprimento_real_m']:.4f}m`)"
                    for a in an_t["aguas"]
                )
                st.markdown(
                    f"* **{tel['id']} ({tel['nome']})** — `{status_t}`  \n"
                    f"  {tel['num_aguas']} • {tel['tipo_telha']} • *{tel['modo_altura']}*  \n"
                    f"  Base Z: `+{an_t['z_base']:.4f}m` | Cumeeira Z: `+{an_t['z_cumeeira']:.4f}m` (`h={an_t['h_cumeeira']:.4f}m`)  \n"
                    f"  Cumeeira (X, Y): `({an_t['rx']:.4f}, {an_t['ry']:.4f})`  \n"
                    f"  {det_aguas_md}"
                )

            if st.button("🔄 Alinhar Nível Base de Todos os Telhados ao Topo da Laje", use_container_width=True):
                zb_laje = round(z_topo_laje_atual, 4)
                for tel in dados["telhados"]:
                    tel["z_base"] = zb_laje
                    tel["nivel_base"] = zb_laje
                    if tel.get("modo_altura") != "Por Cumeeira e Pontas (Z)":
                        tel["z_ponta_norte"] = zb_laje
                        tel["z_ponta_sul"] = zb_laje
                        tel["z_ponta_leste"] = zb_laje
                        tel["z_ponta_oeste"] = zb_laje
                    _sincronizar_aliases_telhado(tel, z_topo_laje_atual)
                st.session_state.versao_editor_tel += 1
                _limpar_cache_lotes()
                st.rerun()
    else:
        st.info(
            "Nenhuma polilinha fechada de telhado foi detectada ainda. Mapeie a layer em **Telhados / Cobertura (Polilinhas Fechadas)** na barra lateral e clique em **Sincronizar DXF**, "
            "ou use a configuração global abaixo / crie um telhado pelo perímetro geral."
        )
        c_tsem1, c_tsem2 = st.columns([1.0, 1.2])
        with c_tsem1:
            if st.button("➕ Criar Telhado Retangular pelo Perímetro Geral", use_container_width=True):
                bx0, by0, bx1, by1 = dados.get("bounds_gerais", [0.0, 0.0, 8.0, 6.0])
                poly_g = [(bx0, by0), (bx1, by0), (bx1, by1), (bx0, by1), (bx0, by0)]
                zb_init = round(z_topo_laje_atual, 4)
                novo_t = {
                    "id": "TEL_01",
                    "nome": "Telhado Principal",
                    "ativo": True,
                    "area": round((bx1 - bx0) * (by1 - by0), 2),
                    "poligono": poly_g,
                    "bounds": [bx0, by0, bx1, by1],
                    "cx": round(0.5 * (bx0 + bx1), 4),
                    "cy": round(0.5 * (by0 + by1), 4),
                    "tipo_telha": cfg["telhado"].get("tipo_telha", "Telha Colonial"),
                    "num_aguas": "2 Águas",
                    "direcao_queda": cfg["telhado"].get("direcao_queda", "Norte / Sul (Cumeeira X)"),
                    "modo_altura": cfg["telhado"].get("modo_altura", "Por Inclinação (%)"),
                    "inclinacao_pct": float(cfg["telhado"].get("inclinacao_pct", 30.0)),
                    "altura_cumeeira": round(float(cfg["telhado"].get("altura_cumeeira", 1.20)), 4),
                    "beiral": 0.0000,
                    "z_base": zb_init,
                    "z_ponta_norte": zb_init,
                    "z_ponta_sul": zb_init,
                    "z_ponta_leste": zb_init,
                    "z_ponta_oeste": zb_init,
                    "usar_cumeeira_xy": False,
                    "cumeeira_x": round(0.5 * (bx0 + bx1), 4),
                    "cumeeira_y": round(0.5 * (by0 + by1), 4),
                    "comp_cumeeira": 0.0000,
                }
                _sincronizar_aliases_telhado(novo_t, z_topo_laje_atual)
                dados["telhados"] = [novo_t]
                st.session_state.versao_editor_tel += 1
                _limpar_cache_lotes()
                st.rerun()

        with c_tsem2:
            with st.expander("⚙️ Configuração Global de Telhado (Fallback sem polilinhas)", expanded=False):
                tcfg = cfg["telhado"]
                op_geom = ["Sem Telhado", "1 Água", "2 Águas (Cumeeira X)", "2 Águas (Cumeeira Y)", "4 Águas"]
                tcfg["tipo_geometria"] = st.selectbox(
                    "Geometria do Telhado",
                    op_geom,
                    index=op_geom.index(tcfg["tipo_geometria"]) if tcfg.get("tipo_geometria") in op_geom else 2,
                )
                tcfg["tipo_telha"] = st.selectbox(
                    "Tipo de Telha",
                    OPCOES_TELHA,
                    index=OPCOES_TELHA.index(tcfg["tipo_telha"]) if tcfg.get("tipo_telha") in OPCOES_TELHA else 0,
                )
                tcfg["direcao_queda"] = st.selectbox(
                    "Direção das Quedas",
                    OPCOES_DIRECAO_QUEDA,
                    index=OPCOES_DIRECAO_QUEDA.index(tcfg["direcao_queda"]) if tcfg.get("direcao_queda") in OPCOES_DIRECAO_QUEDA else 4,
                )
                tcfg["modo_altura"] = st.radio("Definir Cumeeira por:", OPCOES_MODO_ALTURA_TEL, horizontal=True)
                ct1, ct2 = st.columns(2)
                if tcfg["modo_altura"] == "Por Inclinação (%)":
                    tcfg["inclinacao_pct"] = ct1.number_input("Inclinação (%)", 0.0, 200.0, float(tcfg["inclinacao_pct"]), 0.5)
                else:
                    tcfg["altura_cumeeira"] = ct1.number_input("Altura da Cumeeira (m)", 0.0000, 15.0000, float(tcfg["altura_cumeeira"]), 0.0001, format="%.4f")
                tcfg["beiral"] = ct2.number_input("Beiral (m)", 0.0000, 2.5000, float(tcfg["beiral"]), 0.0001, format="%.4f")

    st.divider()
    col_ele, col_vig = st.columns([1.35, 1.0])
    with col_ele:
        st.subheader("4. Pontos Elétricos nas Vistas (Caixas 4x2 e 4x4)")
        if dados["eletrica"]:
            df_el = pd.DataFrame(dados["eletrica"])
            ed_el = st.data_editor(
                df_el[["ativa", "id", "bloco_dxf", "ambiente", "caixa", "funcao", "altura_m"]],
                use_container_width=True,
                hide_index=True,
                key=f"ed_eletrica_v{st.session_state.versao_editor_ele}_{st.session_state.versao_editor_amb}_{st.session_state.versao_editor_tel}",
                column_config={
                    "ativa": st.column_config.CheckboxColumn("Ativa"),
                    "id": st.column_config.TextColumn("ID", disabled=True),
                    "bloco_dxf": st.column_config.TextColumn("Bloco DXF", disabled=True),
                    "ambiente": st.column_config.TextColumn("Ambiente"),
                    "caixa": st.column_config.SelectboxColumn("Caixa", options=["4x2", "4x4"]),
                    "funcao": st.column_config.SelectboxColumn(
                        "Função / Módulos",
                        options=OPCOES_FUNCAO_ELE_4X4,
                    ),
                    "altura_m": st.column_config.NumberColumn("Altura do Piso (m)", min_value=0.05, max_value=4.00, step=0.05, format="%.2f"),
                },
            )


            for i, row in ed_el.iterrows():
                dados["eletrica"][i]["ativa"] = bool(row["ativa"])
                dados["eletrica"][i]["ambiente"] = row["ambiente"]
                dados["eletrica"][i]["caixa"] = row["caixa"]
                dados["eletrica"][i]["funcao"] = row["funcao"]
                dados["eletrica"][i]["altura_m"] = float(row["altura_m"])
        else:
            st.caption("Nenhum bloco elétrico detectado nas layers selecionadas.")

    with col_vig:
        st.subheader("5. Vigas Estruturais")
        if dados["vigas"]:
            df_v = pd.DataFrame(dados["vigas"])
            ed_v = st.data_editor(
                df_v[["id", "largura", "altura", "altura_fundo_piso"]],
                use_container_width=True,
                hide_index=True,
                key="ed_vigas",
                column_config={
                    "id": st.column_config.TextColumn("Viga", disabled=True),
                    "largura": st.column_config.NumberColumn("Largura (m)", step=0.01, format="%.2f"),
                    "altura": st.column_config.NumberColumn("Altura (m)", step=0.05, format="%.2f"),
                    "altura_fundo_piso": st.column_config.NumberColumn("Fundo frente ao Piso (m)", step=0.05, format="%.2f"),
                },
            )
            for i, row in ed_v.iterrows():
                dados["vigas"][i]["largura"] = float(row["largura"])
                dados["vigas"][i]["altura"] = float(row["altura"])
                dados["vigas"][i]["altura_fundo_piso"] = float(row["altura_fundo_piso"])
        else:
            st.caption("Nenhuma viga detectada.")

dados_ativos = {
    **dados,
    "esquadrias": [e for e in dados.get("esquadrias", []) if e.get("ativa", True)],
    "eletrica": [el for el in dados.get("eletrica", []) if el.get("ativa", True)],
    "moveis": [m for m in dados.get("moveis", []) if m.get("ativo", True)],
    "telhados": [t for t in dados.get("telhados", []) if t.get("ativo", True) and t.get("num_aguas") != "Sem Telhado"],
}

modelo_3d = m3d.construir_modelo_3d(dados_ativos, cfg)
telhado_info = modelo_3d.get("telhado_info", {})

# ==============================================================================
# ABA 4: CORTES, VISTAS INTERNAS E FACHADAS (OCLUSÃO + AVANÇO + LOTE DXF/ZIP)
# ==============================================================================
with aba_cortes:
    bminx, bminy, bmaxx, bmaxy = dados_ativos["bounds_gerais"]
    col_ctrl, col_planta = st.columns([1.05, 1.35])

    amb_sel = None
    planos_do_amb = []
    fachadas = []

    with col_ctrl:
        st.subheader("🎯 Controle da Linha de Corte / Vista")
        modo_selecao = st.radio(
            "Escopo da Vista/Corte:",
            ["Corte Horizontal / Vertical (Maquete Inteira)", "Vistas Internas por Ambiente", "Fachadas Externas"],
        )

        with st.expander("🧭 Símbolo de Indicação de Vista (VISTA 1..4)", expanded=False):
            sv = cfg["simbolo_vista"]
            sv["prefixo"] = st.text_input("Nome / Prefixo", value=sv["prefixo"])
            sv["numero_inicial"] = st.number_input("Número Inicial da Ordem", 1, 99, int(sv["numero_inicial"]), 1)
            sv["sequencial_global"] = st.checkbox("Numeração contínua entre ambientes (1..4, 5..8...)", value=sv["sequencial_global"])

        plano_ativo = None
        if modo_selecao == "Corte Horizontal / Vertical (Maquete Inteira)":
            orientacao = st.radio("Orientação da Linha:", ["Horizontal (Eixo X)", "Vertical (Eixo Y)"], horizontal=True)
            nome_corte = st.text_input("Identificação do Corte", value="CORTE AA")

            if orientacao == "Horizontal (Eixo X)":
                pos_y = st.slider("Posição Y da Linha de Corte (m)", float(bminy), float(bmaxy), float(0.5 * (bminy + bmaxy)), 0.05)
                sentido = st.radio("Olhando para:", ["Cima (Norte +Y)", "Baixo (Sul -Y)"], horizontal=True)
                ny = 1.0 if "Cima" in sentido else -1.0
                prof = st.slider("Profundidade da Vista (m)", 0.5, float(max(bmaxy - bminy, 4.0) + 2.0), float(bmaxy - bminy), 0.25)
                plano_ativo = {"nome": nome_corte, "tipo": "corte", "x1": bminx - 0.6, "y1": pos_y, "x2": bmaxx + 0.6, "y2": pos_y, "nx": 0.0, "ny": ny, "profundidade": prof}
            else:
                pos_x = st.slider("Posição X da Linha de Corte (m)", float(bminx), float(bmaxx), float(0.5 * (bminx + bmaxx)), 0.05)
                sentido = st.radio("Olhando para:", ["Direita (Leste +X)", "Esquerda (Oeste -X)"], horizontal=True)
                nx = 1.0 if "Direita" in sentido else -1.0
                prof = st.slider("Profundidade da Vista (m)", 0.5, float(max(bmaxx - bminx, 4.0) + 2.0), float(bmaxx - bminx), 0.25)
                plano_ativo = {"nome": nome_corte, "tipo": "corte", "x1": pos_x, "y1": bminy - 0.6, "x2": pos_x, "y2": bmaxy + 0.6, "nx": nx, "ny": 0.0, "profundidade": prof}

            if st.button("➕ Adicionar este Corte ao Lote DXF", use_container_width=True):
                st.session_state.cortes_personalizados.append(plano_ativo.copy())
                _limpar_cache_lotes()
                st.success(f"'{plano_ativo['nome']}' adicionado ao lote!")

        elif modo_selecao == "Vistas Internas por Ambiente":
            planos_amb = mvc.gerar_planos_ambientes_lote(
                dados_ativos,
                prefixo=cfg["simbolo_vista"]["prefixo"],
                num_inicial=cfg["simbolo_vista"]["numero_inicial"],
                sequencial_global=cfg["simbolo_vista"]["sequencial_global"],
            )
            nomes_amb = [a["nome"] for a in dados_ativos["ambientes"]]
            amb_sel = st.selectbox("Selecione o Ambiente", nomes_amb)
            planos_do_amb = [p for p in planos_amb if p["ambiente_alvo"] == amb_sel]
            vista_sel = st.selectbox("Direção da Vista", [p["nome"] for p in planos_do_amb])
            plano_ativo = next(p for p in planos_do_amb if p["nome"] == vista_sel)
        else:
            fachadas = mvc.gerar_planos_fachadas(dados_ativos)
            fach_sel = st.selectbox("Selecione a Fachada", [f["nome"] for f in fachadas])
            plano_base = next(f for f in fachadas if f["nome"] == fach_sel).copy()
            max_avanco = float(max(bmaxx - bminx, bmaxy - bminy))
            avanco_fach = st.slider(
                "Avançar plano da fachada (m) — pule muros na frente:",
                0.0,
                max(1.0, round(max_avanco * 0.8, 1)),
                0.0,
                0.25,
                key=f"avanco_fach_{fach_sel}",
            )
            if avanco_fach > 0.0:
                plano_base["x1"] += plano_base["nx"] * avanco_fach
                plano_base["y1"] += plano_base["ny"] * avanco_fach
                plano_base["x2"] += plano_base["nx"] * avanco_fach
                plano_base["y2"] += plano_base["ny"] * avanco_fach
            plano_ativo = plano_base

        if st.session_state.cortes_personalizados:
            st.caption(f"Cortes no lote: {', '.join(c['nome'] for c in st.session_state.cortes_personalizados)}")
            if st.button("Limpar cortes salvos"):
                st.session_state.cortes_personalizados = []
                _limpar_cache_lotes()
                st.rerun()

    with col_planta:
        fig_2d = mvc.criar_figura_planta_2d_plotly(
            dados_ativos,
            plano_ativo=plano_ativo,
            prefixo_vista=cfg["simbolo_vista"]["prefixo"],
            num_inicial=cfg["simbolo_vista"]["numero_inicial"],
            sequencial_global=cfg["simbolo_vista"]["sequencial_global"],
        )
        st.plotly_chart(fig_2d, use_container_width=True)

    st.divider()
    opc = cfg["opcoes_dxf"]
    c_t1, c_t2, c_t3, c_t4 = st.columns(4)
    fundo_esc = c_t1.toggle("Fundo CAD Escuro", value=True)
    opc["ocultar_linhas_ocultas"] = c_t2.toggle("Ocultar Linhas Atrás", value=bool(opc.get("ocultar_linhas_ocultas", True)))
    opc["incluir_hachuras"] = c_t3.toggle("Hachuras em Corte", value=bool(opc["incluir_hachuras"]))
    opc["incluir_cotas"] = c_t4.toggle("Cotas Verticais", value=bool(opc["incluir_cotas"]))
    op_ocultas_map = mvc.OPCOES_LAYERS_OCULTAS_TRACEJADAS
    opc_sel_atual = [k for k in opc.get("layers_ocultas_tracejadas", []) if k in op_ocultas_map]
    opc["layers_ocultas_tracejadas"] = st.multiselect(
        "Exibir atrás em linhas tracejadas (opcional — ex.: modulação interna de móveis):",
        options=list(op_ocultas_map.keys()),
        default=opc_sel_atual,
        format_func=lambda k: op_ocultas_map[k],
        key="ms_layers_ocultas_tracejadas_cortes",
    )

    vista_atual = mvc.gerar_vista_ou_corte(dados_ativos, cfg, telhado_info, plano_ativo, opcoes_dxf=opc)
    dxf_indiv = mvc.exportar_vistas_dxf(
        [vista_atual],
        cfg["layers_saida"],
        incluir_planta_chave=False,
        opcoes_dxf=opc,
    )

    if modo_selecao == "Vistas Internas por Ambiente" and amb_sel and planos_do_amb:
        amb_obj_atual = next(a for a in dados_ativos["ambientes"] if a["nome"] == amb_sel)
        dxf_4_vistas_amb = _gerar_dxf_ambiente_completo(
            dados_ativos,
            cfg,
            telhado_info,
            amb_obj_atual,
            planos_do_amb,
            opc,
            incluir_planta_chave=True,
        )
        cd1, cd2, cd3 = st.columns([1.15, 1.35, 1.35])
        cd1.download_button(
            f"⬇️ Só esta Vista ({vista_atual['nome']})",
            data=dxf_indiv,
            file_name=f"{_nome_seguro_arquivo(vista_atual['nome'])}.dxf",
            mime="application/dxf",
            use_container_width=True,
        )
        cd2.download_button(
            f"⬇️ Todas as 4 Vistas: {amb_sel} (1 DXF)",
            data=dxf_4_vistas_amb,
            file_name=f"VISTAS_{_nome_seguro_arquivo(amb_sel)}.dxf",
            mime="application/dxf",
            type="primary",
            use_container_width=True,
        )
        if cd3.button(
            f"📦 Gerar Lote: Todos os {len(dados_ativos['ambientes'])} Ambientes",
            use_container_width=True,
            key="btn_lote_rapido_cortes",
        ):
            st.session_state.lote_cortes_cache = _gerar_pacote_lote_dxf_e_zip(
                dados_ativos,
                cfg,
                telhado_info,
                opc,
                nomes_ambientes=[a["nome"] for a in dados_ativos["ambientes"]],
                incluir_ambs=True,
                incluir_fachadas=False,
                incluir_cortes=False,
                incluir_planta_chave=True,
                colunas_grade=4,
            )

        lote_r = st.session_state.lote_cortes_cache
        if lote_r and lote_r.get("qtd_vistas", 0) > 0:
            st.success(
                f"Lote pronto: {lote_r['qtd_ambientes']} ambientes ({lote_r['qtd_vistas']} vistas organizadas em 4 vistas/linha)."
            )
            cl_a, cl_b = st.columns(2)
            cl_a.download_button(
                "⬇️ Baixar Todos os Ambientes em 1 Único DXF",
                data=lote_r["dxf_unico"],
                file_name="TODAS_VISTAS_TODOS_AMBIENTES.dxf",
                mime="application/dxf",
                use_container_width=True,
                key="dl_rapido_dxf_unico",
            )
            cl_b.download_button(
                f"⬇️ Baixar Pacote .ZIP ({lote_r['qtd_arquivos_zip']} arquivos DXF — 1 por Ambiente)",
                data=lote_r["zip_separado"],
                file_name="VISTAS_POR_AMBIENTE_LOTE.zip",
                mime="application/zip",
                use_container_width=True,
                key="dl_rapido_zip_ambs",
            )

    elif modo_selecao == "Fachadas Externas" and fachadas:
        vistas_4_fach = [
            mvc.gerar_vista_ou_corte(dados_ativos, cfg, telhado_info, f, opcoes_dxf=opc)
            for f in fachadas
        ]
        dxf_4_fach = mvc.exportar_vistas_dxf(
            vistas_4_fach,
            cfg["layers_saida"],
            incluir_planta_chave=False,
            colunas_grade=2,
            opcoes_dxf=opc,
        )
        cf1, cf2 = st.columns(2)
        cf1.download_button(
            f"⬇️ Baixar DXF ({vista_atual['nome']})",
            data=dxf_indiv,
            file_name=f"{_nome_seguro_arquivo(vista_atual['nome'])}.dxf",
            mime="application/dxf",
            use_container_width=True,
        )
        cf2.download_button(
            "⬇️ Baixar Todas as 4 Fachadas (1 DXF)",
            data=dxf_4_fach,
            file_name="TODAS_4_FACHADAS.dxf",
            mime="application/dxf",
            type="primary",
            use_container_width=True,
        )

    else:
        if st.session_state.cortes_personalizados:
            vistas_cortes_salvos = [
                mvc.gerar_vista_ou_corte(dados_ativos, cfg, telhado_info, c_p, opcoes_dxf=opc)
                for c_p in st.session_state.cortes_personalizados
            ]
            dxf_cortes_salvos = mvc.exportar_vistas_dxf(
                vistas_cortes_salvos,
                cfg["layers_saida"],
                incluir_planta_chave=False,
                colunas_grade=2,
                opcoes_dxf=opc,
            )
            cc1, cc2 = st.columns(2)
            cc1.download_button(
                f"⬇️ Baixar DXF ({vista_atual['nome']})",
                data=dxf_indiv,
                file_name=f"{_nome_seguro_arquivo(vista_atual['nome'])}.dxf",
                mime="application/dxf",
                use_container_width=True,
            )
            cc2.download_button(
                f"⬇️ Baixar Todos os {len(st.session_state.cortes_personalizados)} Cortes Salvos (1 DXF)",
                data=dxf_cortes_salvos,
                file_name="TODOS_CORTES_SALVOS.dxf",
                mime="application/dxf",
                type="primary",
                use_container_width=True,
            )
        else:
            st.download_button(
                f"⬇️ Baixar DXF ({vista_atual['nome']})",
                data=dxf_indiv,
                file_name=f"{_nome_seguro_arquivo(vista_atual['nome'])}.dxf",
                mime="application/dxf",
                use_container_width=True,
            )

    st.plotly_chart(mvc.criar_figura_vista_2d_plotly(vista_atual, fundo_escuro=fundo_esc), use_container_width=True)

# ==============================================================================
# ABA 1: MAQUETE 3D RAIO-X BIM COM EDIÇÃO DIRETA POR CLIQUE (MODAL FLUTUANTE)
# ==============================================================================
with aba_3d:
    st.caption(
        "Arraste para orbitar • Scroll para zoom • **Clique em qualquer linha azul (Janela), laranja (Porta), caixa vermelha (Elétrica), marcador verde (Móvel) ou marcador do Ambiente** para editar diretamente na tela."
    )
    fig_3d = m3d.criar_figura_3d_plotly(modelo_3d, plano_corte=plano_ativo)
    st.plotly_chart(fig_3d, use_container_width=True, key="grafico_3d_vistas_bim")

    st.markdown(
        """
        <style>
        div[data-testid="stTextInput"]:has(input[aria-label="BRIDGE_3D_EDIT_INPUT"]) {
            opacity: 0.01 !important;
            height: 1px !important;
            width: 1px !important;
            overflow: hidden !important;
            position: fixed !important;
            bottom: 0px !important;
            right: 0px !important;
            pointer-events: none !important;
            z-index: -10 !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    st.text_input("BRIDGE_3D_EDIT_INPUT", key="bridge_3d_edit_input", label_visibility="collapsed")

    meta_esq_3d = {
        e["id"]: {
            "id": e["id"],
            "tipo": e["tipo"],
            "ambiente": e.get("ambiente", ""),
            "tipologia": e.get("tipologia", ""),
            "material": e.get("material", ""),
            "sentido_abertura": e.get("sentido_abertura", "Direita"),
            "bandeira_fixa": bool(e.get("bandeira_fixa", False)),
            "altura_bandeira": round(float(e.get("altura_bandeira", 0.0)), 3),
            "obs_manual": str(e.get("obs_manual", "")),
            "largura": round(float(e["largura"]), 3),
            "altura": round(float(e["altura"]), 3),
            "peitoril": round(float(e.get("peitoril", 0.0)), 3),
            "soleira": round(float(e.get("soleira", 0.0)), 3),
            "ativa": bool(e.get("ativa", True)),
            "layer": e.get("layer", ""),
        }
        for e in dados.get("esquadrias", [])
    }
    cat_esq_3d = {
        "tip_porta": mesq.OPCOES_TIPOLOGIA_PORTA,
        "tip_janela": mesq.OPCOES_TIPOLOGIA_JANELA,
        "mat_porta": mesq.OPCOES_MATERIAL_PORTA,
        "mat_janela": mesq.OPCOES_MATERIAL_JANELA,
        "sentidos": mesq.OPCOES_SENTIDO_ABERTURA,
    }
    meta_amb_3d = {
        a["id"]: {
            "id": a["id"],
            "nome": a["nome"],
            "area": round(float(a.get("area", 0.0)), 2),
            "nivel_piso": round(float(a.get("nivel_piso", 0.0)), 3),
            "tem_gesso": bool(a.get("tem_gesso", True)),
            "altura_gesso": round(float(a.get("altura_gesso", 2.70)), 3),
        }
        for a in dados.get("ambientes", [])
    }
    meta_ele_3d = {
        el["id"]: {
            "id": el["id"],
            "bloco_dxf": el.get("bloco_dxf", ""),
            "ambiente": el.get("ambiente", ""),
            "caixa": el.get("caixa", "4x2"),
            "funcao": el.get("funcao", "Tomada Simples"),
            "altura_m": round(float(el.get("altura_m", 0.30)), 3),
            "ativa": bool(el.get("ativa", True)),
        }
        for el in dados.get("eletrica", [])
    }
    meta_mov_3d = {
        m["id"]: {
            "id": m["id"],
            "nome": m["nome"],
            "categoria": m["categoria"],
            "ambiente": m.get("ambiente", ""),
            "tipo_frente": m["tipo_frente"],
            "portas_abertas": bool(m.get("portas_abertas", False)),
            "material_caixa": m["material_caixa"],
            "material_tampo": m["material_tampo"],
            "largura": round(float(m["largura"]), 3),
            "profundidade": round(float(m["profundidade"]), 3),
            "altura": round(float(m["altura"]), 3),
            "z_base": round(float(m["z_base"]), 3),
            "cx": round(float(m["cx"]), 4),
            "cy": round(float(m["cy"]), 4),
            "rotacao_graus": round(float(m["rotacao_graus"]), 1),
            "qtd_modulos": int(m["qtd_modulos"]),
            "qtd_prateleiras": int(m["qtd_prateleiras"]),
            "qtd_gavetas": int(m["qtd_gavetas"]),
            "tem_cabideiro": bool(m["tem_cabideiro"]),
            "tem_maleiro": bool(m["tem_maleiro"]),
            "ativo": bool(m.get("ativo", True)),
        }
        for m in dados.get("moveis", [])
    }
    cat_mov_3d = {
        "categorias": mmov.OPCOES_CATEGORIA_MOVEL,
        "frentes": mmov.OPCOES_TIPO_FRENTE,
        "mat_caixa": mmov.OPCOES_MATERIAL_CAIXA,
        "mat_tampo": mmov.OPCOES_MATERIAL_TAMPO,
    }
    lista_nomes_amb = [a["nome"] for a in dados.get("ambientes", [])]

    st.session_state["_gv3d_render_seq"] = st.session_state.get("_gv3d_render_seq", 0) + 1
    render_seq = st.session_state["_gv3d_render_seq"]

    html_modal_3d = """
    <div id="gv-status-bar" style="font-family:sans-serif; font-size:12px; color:#94a3b8; background:#0f172a; border:1px solid #334155; border-radius:6px; padding:4px 10px; display:flex; align-items:center; justify-content:space-between;">
        <span id="gv-status-txt">⏳ Conectando edição 3D e trava de câmera...</span>
        <span style="font-size:11px; color:#64748b;">render #__RENDER_SEQ__</span>
    </div>
    <script>
    (function() {
        const statusEl = document.getElementById('gv-status-txt');
        function setStatus(msg, cor) {
            if (statusEl) {
                statusEl.textContent = msg;
                if (cor) statusEl.style.color = cor;
            }
        }

        try {
            const parentWin = window.parent;
            const parentDoc = parentWin.document;

            parentWin.__gvMetaEsq = __JSON_ESQ__;
            parentWin.__gvCatEsq = __JSON_CAT_ESQ__;
            parentWin.__gvMetaAmb = __JSON_AMB__;
            parentWin.__gvMetaEle = __JSON_ELE__;
            parentWin.__gvMetaMov = __JSON_MOV__;
            parentWin.__gvCatMov = __JSON_CAT_MOV__;
            parentWin.__gvListaAmbs = __JSON_LISTA_AMBS__;
            parentWin.__gvSetStatus = setStatus;

            function obterPlot3D() {
                const plots = parentDoc.querySelectorAll('.js-plotly-plot');
                for (const p of plots) {
                    const temScene = Boolean(
                        (p._fullLayout && p._fullLayout.scene) ||
                        p.querySelector('.gl-container canvas') ||
                        p.querySelector('canvas.gl-canvas')
                    );
                    if (temScene && typeof p.on === 'function') {
                        return p;
                    }
                }
                return null;
            }

            function lerCamera3D(plot3d) {
                try {
                    const sc = plot3d && plot3d._fullLayout && plot3d._fullLayout.scene && plot3d._fullLayout.scene._scene;
                    if (sc && typeof sc.getCamera === 'function') {
                        const c = sc.getCamera();
                        if (c && c.eye) return JSON.parse(JSON.stringify(c));
                    }
                    const cam = (plot3d && plot3d._fullLayout && plot3d._fullLayout.scene && plot3d._fullLayout.scene.camera)
                        || (plot3d && plot3d.layout && plot3d.layout.scene && plot3d.layout.scene.camera);
                    return (cam && cam.eye) ? JSON.parse(JSON.stringify(cam)) : null;
                } catch (_) {
                    return null;
                }
            }

            function aplicarCamera3D(plot3d, cam) {
                if (!plot3d || !cam || !cam.eye) return;
                try {
                    const copia = JSON.parse(JSON.stringify(cam));
                    if (plot3d.layout && plot3d.layout.scene) {
                        plot3d.layout.scene.camera = copia;
                    }
                    if (plot3d._fullLayout && plot3d._fullLayout.scene) {
                        plot3d._fullLayout.scene.camera = copia;
                        const sc = plot3d._fullLayout.scene._scene;
                        if (sc && typeof sc.setCamera === 'function') {
                            sc.setCamera(copia);
                        }
                        if (sc && sc.glplot && typeof sc.glplot.redraw === 'function') {
                            sc.glplot.redraw();
                        }
                    }
                } catch (_) {}
            }

            function enviarParaStreamlit(obj) {
                const inputBridge = parentDoc.querySelector('input[aria-label="BRIDGE_3D_EDIT_INPUT"]');
                if (!inputBridge) {
                    setStatus('🔴 Campo ponte BRIDGE_3D_EDIT_INPUT não encontrado.', '#f87171');
                    return;
                }
                const plotAtual = obterPlot3D();
                const camAtual = lerCamera3D(plotAtual);
                if (camAtual) parentWin.__gvLastCam3D = camAtual;

                obj.ts = Date.now();
                const payload = JSON.stringify(obj);
                const setter = Object.getOwnPropertyDescriptor(parentWin.HTMLInputElement.prototype, 'value').set;
                inputBridge.focus();
                setter.call(inputBridge, payload);
                inputBridge.dispatchEvent(new parentWin.Event('input', { bubbles: true }));
                inputBridge.dispatchEvent(new parentWin.Event('change', { bubbles: true }));
                inputBridge.dispatchEvent(new parentWin.KeyboardEvent('keydown', { key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true }));
                inputBridge.blur();
            }

            function escHtml(str) {
                return String(str || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
            }

            function garantirModal() {
                let m = parentDoc.getElementById('gv-modal-edit-3d');
                if (!m) {
                    m = parentDoc.createElement('div');
                    m.id = 'gv-modal-edit-3d';
                    m.style.cssText = 'display:none; position:fixed; top:50%; left:50%; transform:translate(-50%, -50%); width:440px; max-width:94vw; max-height:90vh; overflow-y:auto; background:#0f172a; color:#f8fafc; border:2px solid #38bdf8; border-radius:12px; padding:18px 20px; z-index:999999; box-shadow:0 22px 55px rgba(0,0,0,0.78); font-family:sans-serif; font-size:13px;';
                    parentDoc.body.appendChild(m);
                }
                return m;
            }
            const modal = garantirModal();

            parentWin.__gvFecharModal = function() {
                const m = parentDoc.getElementById('gv-modal-edit-3d');
                if (m) m.style.display = 'none';
            };

            parentWin.__gvStepInput = function(idInput, delta, minVal) {
                const el = parentDoc.getElementById(idInput);
                if (!el) return;
                let v = parseFloat(String(el.value || '0').replace(',', '.'));
                if (isNaN(v)) v = 0;
                v = Math.max(minVal, v + delta);
                el.value = v.toFixed(2);
            };

            parentWin.__gvSyncAmbInput = function() {
                const sel = parentDoc.getElementById('gv-esq-amb-sel');
                const inp = parentDoc.getElementById('gv-esq-amb-rename');
                if (sel && inp) inp.value = sel.value;
            };

            function _preencherOpts(selEl, lista, valorAtual) {
                if (!selEl) return;
                const itens = (lista || []).slice();
                if (valorAtual && !itens.includes(valorAtual)) itens.unshift(valorAtual);
                let out = '';
                for (const item of itens) {
                    const sel = (item === valorAtual) ? ' selected' : '';
                    out += '<option value="' + escHtml(item) + '"' + sel + '>' + escHtml(item) + '</option>';
                }
                selEl.innerHTML = out;
            }

            parentWin.__gvSyncTipoLabel = function() {
                const selTipo = parentDoc.getElementById('gv-esq-tipo');
                const lbl = parentDoc.getElementById('gv-lbl-peitsol');
                const selTip = parentDoc.getElementById('gv-esq-tipologia');
                const selMat = parentDoc.getElementById('gv-esq-material');
                const cat = parentWin.__gvCatEsq || {};
                if (selTipo && lbl) {
                    const ehP = selTipo.value === 'Porta';
                    lbl.textContent = ehP ? 'Soleira da Porta (m):' : 'Peitoril da Janela (m):';
                    _preencherOpts(selTip, ehP ? cat.tip_porta : cat.tip_janela, selTip ? selTip.value : '');
                    _preencherOpts(selMat, ehP ? cat.mat_porta : cat.mat_janela, selMat ? selMat.value : '');
                }
            };

            parentWin.__gvToggleBandeiraEsq = function() {
                const chk = parentDoc.getElementById('gv-esq-bandeira');
                const wrap = parentDoc.getElementById('gv-esq-band-wrap');
                if (chk && wrap) {
                    wrap.style.opacity = chk.checked ? '1' : '0.38';
                    wrap.style.pointerEvents = chk.checked ? 'auto' : 'none';
                }
            };

            parentWin.__gvToggleGessoAmb = function() {
                const chk = parentDoc.getElementById('gv-amb-tem-gesso');
                const wrap = parentDoc.getElementById('gv-amb-gesso-wrap');
                if (chk && wrap) {
                    wrap.style.opacity = chk.checked ? '1' : '0.38';
                    wrap.style.pointerEvents = chk.checked ? 'auto' : 'none';
                }
            };

            parentWin.__gvSyncEleAmbInput = function() {
                const sel = parentDoc.getElementById('gv-ele-amb-sel');
                const inp = parentDoc.getElementById('gv-ele-amb-rename');
                if (sel && inp) inp.value = sel.value;
            };

            parentWin.__gvSetEleAlt = function(val) {
                const inp = parentDoc.getElementById('gv-ele-alt');
                if (inp) inp.value = Number(val).toFixed(2);
            };

            const FUNCOES_ELE_4X2 = [
                'Tomada Simples',
                'Tomada Dupla',
                'Tomada Tripla',
                'Tomada + USB',
                '2 Tomadas + USB Central',
                'Interruptor Simples',
                'Interruptor Duplo',
                'Interruptor Triplo',
                'Interruptor + Tomada',
                'Interruptor Duplo + Tomada',
                'Campainha',
                'Caixa Cega',
                'Rede',
                'Telefone',
                'Antena TV'
            ];

            const FUNCOES_ELE_4X4 = FUNCOES_ELE_4X2.concat([
                '4 Interruptores + Tomada',
                '4 Interruptores + 2 Tomadas',
                '5 Interruptores',
                '6 Interruptores',
                'Dados + Interfone',
                'Rede + Antena TV'
            ]);

            parentWin.__gvSyncEleCaixaOpcoes = function(elid) {
                const selCaixa = parentDoc.getElementById('gv-ele-caixa');
                const selFunc = parentDoc.getElementById('gv-ele-funcao');
                const tit = parentDoc.getElementById('gv-ele-modal-titulo');
                if (!selCaixa || !selFunc) return;
                const caixaAtual = selCaixa.value;
                const funcAtual = selFunc.value;
                const lista = (caixaAtual === '4x4' ? FUNCOES_ELE_4X4 : FUNCOES_ELE_4X2).slice();
                if (funcAtual && !lista.includes(funcAtual)) {
                    lista.unshift(funcAtual);
                }
                let htmlOpts = '';
                for (const f of lista) {
                    const selF = (f === funcAtual) ? ' selected' : '';
                    htmlOpts += '<option value="' + escHtml(f) + '"' + selF + '>' + escHtml(f) + '</option>';
                }
                selFunc.innerHTML = htmlOpts;
                if (tit && elid) {
                    tit.textContent = '⚡ Editar ' + elid + ' (Caixa ' + caixaAtual + ')';
                }
            };

            parentWin.__gvSalvarEsq = function(eid) {
                const tipo = parentDoc.getElementById('gv-esq-tipo').value;
                const tipologia = parentDoc.getElementById('gv-esq-tipologia').value;
                const material = parentDoc.getElementById('gv-esq-material').value;
                const sentido = parentDoc.getElementById('gv-esq-sentido').value;
                const bandeira = parentDoc.getElementById('gv-esq-bandeira').checked;
                const altBand = parseFloat(String(parentDoc.getElementById('gv-esq-alt-band').value).replace(',', '.'));
                const obsManual = parentDoc.getElementById('gv-esq-obs').value;
                const ambSel = parentDoc.getElementById('gv-esq-amb-sel').value;
                const novoNomeAmb = parentDoc.getElementById('gv-esq-amb-rename').value;
                const peitSol = parseFloat(String(parentDoc.getElementById('gv-esq-peitsol').value).replace(',', '.'));
                const altura = parseFloat(String(parentDoc.getElementById('gv-esq-alt').value).replace(',', '.'));
                const largura = parseFloat(String(parentDoc.getElementById('gv-esq-larg').value).replace(',', '.'));
                const ativa = parentDoc.getElementById('gv-esq-ativa').checked;
                const aplicarAmb = parentDoc.getElementById('gv-esq-all-amb').checked;

                enviarParaStreamlit({
                    action: 'EDIT_ESQ',
                    id: eid,
                    tipo: tipo,
                    tipologia: tipologia,
                    material: material,
                    sentido_abertura: sentido,
                    bandeira_fixa: bandeira,
                    altura_bandeira: isNaN(altBand) ? 0.35 : altBand,
                    obs_manual: obsManual,
                    ambiente_sel: ambSel,
                    novo_nome_amb: novoNomeAmb,
                    peit_sol: isNaN(peitSol) ? 0.0 : peitSol,
                    altura: isNaN(altura) ? 1.20 : altura,
                    largura: isNaN(largura) ? 0.80 : largura,
                    ativa: ativa,
                    aplicar_ambiente: aplicarAmb
                });
                parentWin.__gvFecharModal();
            };

            parentWin.__gvSalvarAmb = function(aid) {
                const nome = parentDoc.getElementById('gv-amb-nome').value;
                const nivelPiso = parseFloat(String(parentDoc.getElementById('gv-amb-piso').value).replace(',', '.'));
                const temGesso = parentDoc.getElementById('gv-amb-tem-gesso').checked;
                const altGesso = parseFloat(String(parentDoc.getElementById('gv-amb-gesso').value).replace(',', '.'));

                enviarParaStreamlit({
                    action: 'EDIT_AMB',
                    id: aid,
                    nome: nome,
                    nivel_piso: isNaN(nivelPiso) ? 0.0 : nivelPiso,
                    tem_gesso: temGesso,
                    altura_gesso: isNaN(altGesso) ? 2.70 : altGesso
                });
                parentWin.__gvFecharModal();
            };

            parentWin.__gvSalvarEle = function(elid) {
                const caixa = parentDoc.getElementById('gv-ele-caixa').value;
                const funcao = parentDoc.getElementById('gv-ele-funcao').value;
                const ambSel = parentDoc.getElementById('gv-ele-amb-sel').value;
                const novoNomeAmb = parentDoc.getElementById('gv-ele-amb-rename').value;
                const alturaM = parseFloat(String(parentDoc.getElementById('gv-ele-alt').value).replace(',', '.'));
                const ativa = parentDoc.getElementById('gv-ele-ativa').checked;
                const aplicarAmb = parentDoc.getElementById('gv-ele-all-amb').checked;

                enviarParaStreamlit({
                    action: 'EDIT_ELE',
                    id: elid,
                    caixa: caixa,
                    funcao: funcao,
                    ambiente_sel: ambSel,
                    novo_nome_amb: novoNomeAmb,
                    altura_m: isNaN(alturaM) ? 0.30 : alturaM,
                    ativa: ativa,
                    aplicar_ambiente: aplicarAmb
                });
                parentWin.__gvFecharModal();
            };

            function abrirModalEsq(eid) {
                const info = parentWin.__gvMetaEsq && parentWin.__gvMetaEsq[eid];
                if (!info) return;
                const modal = garantirModal();
                const ehPorta = info.tipo === 'Porta';
                const valPeitSol = ehPorta ? info.soleira : info.peitoril;
                const cat = parentWin.__gvCatEsq || {};
                const ambs = parentWin.__gvListaAmbs || [];
                let optsAmb = '<option value="">(Sem ambiente)</option>';
                for (const a of ambs) {
                    const sel = (a === info.ambiente) ? ' selected' : '';
                    optsAmb += '<option value="' + escHtml(a) + '"' + sel + '>' + escHtml(a) + '</option>';
                }
                const montarOpts = function(lista, atual) {
                    const itens = (lista || []).slice();
                    if (atual && !itens.includes(atual)) itens.unshift(atual);
                    return itens.map(function(it) {
                        return '<option value="' + escHtml(it) + '"' + (it === atual ? ' selected' : '') + '>' + escHtml(it) + '</option>';
                    }).join('');
                };
                const optsTip = montarOpts(ehPorta ? cat.tip_porta : cat.tip_janela, info.tipologia);
                const optsMat = montarOpts(ehPorta ? cat.mat_porta : cat.mat_janela, info.material);
                const optsSent = montarOpts(cat.sentidos || ['Direita', 'Esquerda', 'Simétrico / Central'], info.sentido_abertura || 'Direita');
                const bandOn = Boolean(info.bandeira_fixa);
                const altBandVal = Number(info.altura_bandeira || (bandOn ? 0.35 : 0.00)).toFixed(2);

                modal.innerHTML = `
                    <div style="display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid #334155; padding-bottom:10px; margin-bottom:12px;">
                        <span style="font-size:16px; font-weight:bold; color:${ehPorta ? '#fb923c' : '#38bdf8'};">${ehPorta ? '🚪' : '🪟'} Editar ${escHtml(info.id)} (${escHtml(info.tipo)})</span>
                        <button onclick="window.__gvFecharModal()" style="background:transparent; border:none; color:#94a3b8; font-size:20px; cursor:pointer;">✖</button>
                    </div>

                    <div style="display:grid; grid-template-columns:1fr 1fr; gap:10px; margin-bottom:10px;">
                        <div>
                            <label style="display:block; font-size:12px; color:#cbd5e1; margin-bottom:4px;">Tipo de Vão:</label>
                            <select id="gv-esq-tipo" onchange="window.__gvSyncTipoLabel()" style="width:100%; background:#1e293b; color:#fff; border:1px solid #475569; border-radius:6px; padding:7px;">
                                <option value="Porta"${ehPorta ? ' selected' : ''}>Porta</option>
                                <option value="Janela"${!ehPorta ? ' selected' : ''}>Janela</option>
                            </select>
                        </div>
                        <div>
                            <label style="display:block; font-size:12px; color:#cbd5e1; margin-bottom:4px;">Largura (m):</label>
                            <input id="gv-esq-larg" type="number" step="0.05" value="${Number(info.largura).toFixed(2)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:6px; padding:7px; font-weight:bold; text-align:center;" />
                        </div>
                    </div>

                    <div style="background:#1e293b; padding:10px 12px; border-radius:8px; margin-bottom:10px;">
                        <label style="display:block; font-size:12px; color:#38bdf8; margin-bottom:4px;">Tipologia / Sistema de Abertura:</label>
                        <select id="gv-esq-tipologia" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px; margin-bottom:8px;">
                            ${optsTip}
                        </select>
                        <div style="display:grid; grid-template-columns:1.3fr 0.9fr; gap:8px; margin-bottom:8px;">
                            <div>
                                <label style="display:block; font-size:12px; color:#cbd5e1; margin-bottom:4px;">Material / Preenchimento:</label>
                                <select id="gv-esq-material" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px;">
                                    ${optsMat}
                                </select>
                            </div>
                            <div>
                                <label style="display:block; font-size:12px; color:#cbd5e1; margin-bottom:4px;">Sentido:</label>
                                <select id="gv-esq-sentido" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px;">
                                    ${optsSent}
                                </select>
                            </div>
                        </div>
                        <div style="display:flex; align-items:center; justify-content:space-between; gap:8px; margin-bottom:6px;">
                            <label style="font-size:12px; color:#e2e8f0; cursor:pointer;"><input id="gv-esq-bandeira" type="checkbox" ${bandOn ? 'checked' : ''} onchange="window.__gvToggleBandeiraEsq()" /> Bandeira fixa superior</label>
                            <div id="gv-esq-band-wrap" style="display:flex; align-items:center; gap:6px; opacity:${bandOn ? '1' : '0.38'}; pointer-events:${bandOn ? 'auto' : 'none'};">
                                <span style="font-size:11px; color:#cbd5e1;">Alt. (m):</span>
                                <input id="gv-esq-alt-band" type="number" step="0.05" min="0" max="1.20" value="${altBandVal}" style="width:68px; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:4px; text-align:center;" />
                            </div>
                        </div>
                        <input id="gv-esq-obs" type="text" value="${escHtml(info.obs_manual || '')}" placeholder="Obs. extra p/ tabela DXF (opcional)..." style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px 8px; font-size:12px;" />
                    </div>

                    <div style="background:#1e293b; padding:10px 12px; border-radius:8px; margin-bottom:10px;">
                        <label style="display:block; font-size:12px; color:#cbd5e1; margin-bottom:4px;">Ambiente Associado:</label>
                        <select id="gv-esq-amb-sel" onchange="window.__gvSyncAmbInput()" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px; margin-bottom:8px;">
                            ${optsAmb}
                        </select>
                        <label style="display:block; font-size:12px; color:#fde047; margin-bottom:4px;">Nome do Ambiente (edite para renomear no projeto):</label>
                        <input id="gv-esq-amb-rename" type="text" value="${escHtml(info.ambiente)}" placeholder="Ex: Quarto Casal, Banheiro Suíte..." style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:7px 10px;" />
                    </div>

                    <div style="margin-bottom:10px;">
                        <label id="gv-lbl-peitsol" style="display:block; font-size:12px; font-weight:bold; color:#e2e8f0; margin-bottom:5px;">${ehPorta ? 'Soleira da Porta (m):' : 'Peitoril da Janela (m):'}</label>
                        <div style="display:flex; gap:6px;">
                            <button onclick="window.__gvStepInput('gv-esq-peitsol', -0.05, 0)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:7px 12px; cursor:pointer; font-weight:bold;">-0.05</button>
                            <input id="gv-esq-peitsol" type="number" step="0.05" value="${Number(valPeitSol).toFixed(2)}" style="flex:1; background:#020617; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:7px; font-size:15px; font-weight:bold; text-align:center;" />
                            <button onclick="window.__gvStepInput('gv-esq-peitsol', 0.05, 0)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:7px 12px; cursor:pointer; font-weight:bold;">+0.05</button>
                        </div>
                    </div>

                    <div style="margin-bottom:12px;">
                        <label style="display:block; font-size:12px; font-weight:bold; color:#e2e8f0; margin-bottom:5px;">Altura do Vão (m):</label>
                        <div style="display:flex; gap:6px;">
                            <button onclick="window.__gvStepInput('gv-esq-alt', -0.05, 0.30)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:7px 12px; cursor:pointer; font-weight:bold;">-0.05</button>
                            <input id="gv-esq-alt" type="number" step="0.05" value="${Number(info.altura).toFixed(2)}" style="flex:1; background:#020617; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:7px; font-size:15px; font-weight:bold; text-align:center;" />
                            <button onclick="window.__gvStepInput('gv-esq-alt', 0.05, 0.30)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:7px 12px; cursor:pointer; font-weight:bold;">+0.05</button>
                        </div>
                    </div>

                    <div style="margin-bottom:14px; display:flex; flex-direction:column; gap:6px; font-size:12px; color:#cbd5e1;">
                        <label style="cursor:pointer;"><input id="gv-esq-all-amb" type="checkbox" /> Aplicar medidas, tipologia e material a todas as ${ehPorta ? 'Portas' : 'Janelas'} deste ambiente</label>
                        <label style="cursor:pointer;"><input id="gv-esq-ativa" type="checkbox" ${info.ativa ? 'checked' : ''} /> Esquadria ativa no 3D e nas vistas (desmarque para remover)</label>
                    </div>

                    <div style="display:flex; gap:8px;">
                        <button onclick="window.__gvSalvarEsq('${escHtml(info.id)}')" style="flex:2; background:#0284c7; color:#fff; border:none; border-radius:8px; padding:10px; font-size:14px; font-weight:bold; cursor:pointer;">💾 Salvar e Atualizar 3D</button>
                        <button onclick="window.__gvFecharModal()" style="flex:0.8; background:#475569; color:#fff; border:none; border-radius:8px; padding:10px; cursor:pointer;">Cancelar</button>
                    </div>
                `;
                modal.style.display = 'block';
            }

            function abrirModalAmb(aid) {
                const info = parentWin.__gvMetaAmb && parentWin.__gvMetaAmb[aid];
                if (!info) return;
                const modal = garantirModal();
                const temGesso = info.tem_gesso !== false;
                modal.innerHTML = `
                    <div style="display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid #334155; padding-bottom:10px; margin-bottom:12px;">
                        <span style="font-size:16px; font-weight:bold; color:#38bdf8;">🏷️ Editar Ambiente (${Number(info.area).toFixed(2)} m²)</span>
                        <button onclick="window.__gvFecharModal()" style="background:transparent; border:none; color:#94a3b8; font-size:20px; cursor:pointer;">✖</button>
                    </div>

                    <div style="margin-bottom:12px;">
                        <label style="display:block; font-size:12px; color:#fde047; margin-bottom:4px;">Nome do Ambiente:</label>
                        <input id="gv-amb-nome" type="text" value="${escHtml(info.nome)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:8px 10px; font-size:14px;" />
                    </div>

                    <div style="margin-bottom:12px;">
                        <label style="display:block; font-size:12px; font-weight:bold; color:#e2e8f0; margin-bottom:5px;">Nível do Piso (m):</label>
                        <div style="display:flex; gap:6px;">
                            <button onclick="window.__gvStepInput('gv-amb-piso', -0.01, -2.0)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:7px 12px; cursor:pointer; font-weight:bold;">-0.01</button>
                            <input id="gv-amb-piso" type="number" step="0.01" value="${Number(info.nivel_piso).toFixed(2)}" style="flex:1; background:#020617; color:#fff; border:1px solid #475569; border-radius:6px; padding:7px; font-size:15px; font-weight:bold; text-align:center;" />
                            <button onclick="window.__gvStepInput('gv-amb-piso', 0.01, -2.0)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:7px 12px; cursor:pointer; font-weight:bold;">+0.01</button>
                        </div>
                    </div>

                    <div style="background:#1e293b; padding:10px 12px; border-radius:8px; margin-bottom:14px;">
                        <label style="display:flex; align-items:center; gap:8px; font-size:13px; font-weight:bold; color:#f8fafc; cursor:pointer; margin-bottom:8px;">
                            <input id="gv-amb-tem-gesso" type="checkbox" ${temGesso ? 'checked' : ''} onchange="window.__gvToggleGessoAmb()" style="width:16px; height:16px; cursor:pointer;" />
                            Possui forro de gesso (espessura 1,5 cm)
                        </label>
                        <div id="gv-amb-gesso-wrap" style="opacity:${temGesso ? '1' : '0.38'}; pointer-events:${temGesso ? 'auto' : 'none'}; transition:opacity 0.15s;">
                            <label style="display:block; font-size:12px; color:#cbd5e1; margin-bottom:5px;">Altura do Forro de Gesso (m):</label>
                            <div style="display:flex; gap:6px;">
                                <button onclick="window.__gvStepInput('gv-amb-gesso', -0.05, 1.80)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:7px 12px; cursor:pointer; font-weight:bold;">-0.05</button>
                                <input id="gv-amb-gesso" type="number" step="0.05" value="${Number(info.altura_gesso).toFixed(2)}" style="flex:1; background:#020617; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:7px; font-size:15px; font-weight:bold; text-align:center;" />
                                <button onclick="window.__gvStepInput('gv-amb-gesso', 0.05, 1.80)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:7px 12px; cursor:pointer; font-weight:bold;">+0.05</button>
                            </div>
                        </div>
                    </div>

                    <div style="display:flex; gap:8px;">
                        <button onclick="window.__gvSalvarAmb('${escHtml(info.id)}')" style="flex:2; background:#0284c7; color:#fff; border:none; border-radius:8px; padding:10px; font-size:14px; font-weight:bold; cursor:pointer;">💾 Salvar Ambiente</button>
                        <button onclick="window.__gvFecharModal()" style="flex:0.8; background:#475569; color:#fff; border:none; border-radius:8px; padding:10px; cursor:pointer;">Cancelar</button>
                    </div>
                `;
                modal.style.display = 'block';
            }

            function abrirModalEle(elid) {
                const info = parentWin.__gvMetaEle && parentWin.__gvMetaEle[elid];
                if (!info) return;
                const modal = garantirModal();
                const ambs = parentWin.__gvListaAmbs || [];
                let optsAmb = '<option value="">(Sem ambiente)</option>';
                for (const a of ambs) {
                    const sel = (a === info.ambiente) ? ' selected' : '';
                    optsAmb += '<option value="' + escHtml(a) + '"' + sel + '>' + escHtml(a) + '</option>';
                }

                const funcoesPadrao = (info.caixa === '4x4' ? FUNCOES_ELE_4X4 : FUNCOES_ELE_4X2).slice();
                if (info.funcao && !funcoesPadrao.includes(info.funcao)) {
                    funcoesPadrao.unshift(info.funcao);
                }
                let optsFunc = '';
                for (const f of funcoesPadrao) {
                    const selF = (f === info.funcao) ? ' selected' : '';
                    optsFunc += '<option value="' + escHtml(f) + '"' + selF + '>' + escHtml(f) + '</option>';
                }

                modal.innerHTML = `
                    <div style="display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid #334155; padding-bottom:10px; margin-bottom:12px;">
                        <span id="gv-ele-modal-titulo" style="font-size:16px; font-weight:bold; color:#f87171;">⚡ Editar ${escHtml(info.id)} (Caixa ${escHtml(info.caixa)})</span>
                        <button onclick="window.__gvFecharModal()" style="background:transparent; border:none; color:#94a3b8; font-size:20px; cursor:pointer;">✖</button>
                    </div>

                    <div style="display:grid; grid-template-columns:0.8fr 1.6fr; gap:10px; margin-bottom:12px;">
                        <div>
                            <label style="display:block; font-size:12px; color:#cbd5e1; margin-bottom:4px;">Caixa:</label>
                            <select id="gv-ele-caixa" onchange="window.__gvSyncEleCaixaOpcoes('${escHtml(info.id)}')" style="width:100%; background:#1e293b; color:#fff; border:1px solid #475569; border-radius:6px; padding:7px;">
                                <option value="4x2"${info.caixa === '4x2' ? ' selected' : ''}>4x2</option>
                                <option value="4x4"${info.caixa === '4x4' ? ' selected' : ''}>4x4</option>
                            </select>
                        </div>
                        <div>
                            <label style="display:block; font-size:12px; color:#cbd5e1; margin-bottom:4px;">Função / Módulos:</label>
                            <select id="gv-ele-funcao" style="width:100%; background:#1e293b; color:#fff; border:1px solid #475569; border-radius:6px; padding:7px;">
                                ${optsFunc}
                            </select>
                        </div>
                    </div>

                    <div style="background:#1e293b; padding:10px 12px; border-radius:8px; margin-bottom:12px;">
                        <label style="display:block; font-size:12px; color:#cbd5e1; margin-bottom:4px;">Ambiente Associado:</label>
                        <select id="gv-ele-amb-sel" onchange="window.__gvSyncEleAmbInput()" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px; margin-bottom:8px;">
                            ${optsAmb}
                        </select>
                        <label style="display:block; font-size:12px; color:#fde047; margin-bottom:4px;">Nome do Ambiente (edite para renomear no projeto):</label>
                        <input id="gv-ele-amb-rename" type="text" value="${escHtml(info.ambiente)}" placeholder="Ex: Sala, Cozinha, Quarto..." style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:7px 10px;" />
                    </div>

                    <div style="margin-bottom:10px;">
                        <label style="display:block; font-size:12px; font-weight:bold; color:#e2e8f0; margin-bottom:5px;">Altura do Piso (m):</label>
                        <div style="display:flex; gap:6px; margin-bottom:7px;">
                            <button onclick="window.__gvStepInput('gv-ele-alt', -0.05, 0.05)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:7px 12px; cursor:pointer; font-weight:bold;">-0.05</button>
                            <input id="gv-ele-alt" type="number" step="0.05" value="${Number(info.altura_m).toFixed(2)}" style="flex:1; background:#020617; color:#fff; border:1px solid #f87171; border-radius:6px; padding:7px; font-size:15px; font-weight:bold; text-align:center;" />
                            <button onclick="window.__gvStepInput('gv-ele-alt', 0.05, 0.05)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:7px 12px; cursor:pointer; font-weight:bold;">+0.05</button>
                        </div>
                        <div style="display:flex; gap:6px;">
                            <button onclick="window.__gvSetEleAlt(0.30)" style="flex:1; background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:4px; font-size:11px; cursor:pointer;">Baixa 0.30</button>
                            <button onclick="window.__gvSetEleAlt(1.10)" style="flex:1; background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:4px; font-size:11px; cursor:pointer;">Média 1.10</button>
                            <button onclick="window.__gvSetEleAlt(1.20)" style="flex:1; background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:4px; font-size:11px; cursor:pointer;">Bancada 1.20</button>
                            <button onclick="window.__gvSetEleAlt(2.00)" style="flex:1; background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:4px; font-size:11px; cursor:pointer;">Alta 2.00</button>
                        </div>
                    </div>

                    <div style="margin-bottom:14px; display:flex; flex-direction:column; gap:6px; font-size:12px; color:#cbd5e1;">
                        <label style="cursor:pointer;"><input id="gv-ele-all-amb" type="checkbox" /> Aplicar altura a todos os pontos desta mesma função neste ambiente</label>
                        <label style="cursor:pointer;"><input id="gv-ele-ativa" type="checkbox" ${info.ativa ? 'checked' : ''} /> Ponto elétrico ativo no 3D e nas vistas (desmarque para remover)</label>
                    </div>

                    <div style="display:flex; gap:8px;">
                        <button onclick="window.__gvSalvarEle('${escHtml(info.id)}')" style="flex:2; background:#dc2626; color:#fff; border:none; border-radius:8px; padding:10px; font-size:14px; font-weight:bold; cursor:pointer;">💾 Salvar e Atualizar 3D</button>
                        <button onclick="window.__gvFecharModal()" style="flex:0.8; background:#475569; color:#fff; border:none; border-radius:8px; padding:10px; cursor:pointer;">Cancelar</button>
                    </div>
                `;
                modal.style.display = 'block';
            }

            parentWin.__gvSyncMovAmbInput = function() {
                const sel = parentDoc.getElementById('gv-mov-amb-sel');
                const inp = parentDoc.getElementById('gv-mov-amb-rename');
                if (sel && inp) inp.value = sel.value;
            };

            parentWin.__gvRotMov = function(delta) {
                const inp = parentDoc.getElementById('gv-mov-rot');
                if (!inp) return;
                let v = parseFloat(String(inp.value || '0').replace(',', '.'));
                if (isNaN(v)) v = 0;
                v = ((v + delta) % 360 + 360) % 360;
                inp.value = v.toFixed(0);
            };

            parentWin.__gvSalvarMov = function(mid) {
                const pf = function(id, defVal) {
                    const el = parentDoc.getElementById(id);
                    if (!el) return defVal;
                    const v = parseFloat(String(el.value || '').replace(',', '.'));
                    return isNaN(v) ? defVal : v;
                };
                enviarParaStreamlit({
                    action: 'EDIT_MOV',
                    id: mid,
                    nome: parentDoc.getElementById('gv-mov-nome').value,
                    categoria: parentDoc.getElementById('gv-mov-cat').value,
                    tipo_frente: parentDoc.getElementById('gv-mov-frente').value,
                    portas_abertas: parentDoc.getElementById('gv-mov-abertas').checked,
                    material_caixa: parentDoc.getElementById('gv-mov-matc').value,
                    material_tampo: parentDoc.getElementById('gv-mov-matt').value,
                    ambiente_sel: parentDoc.getElementById('gv-mov-amb-sel').value,
                    novo_nome_amb: parentDoc.getElementById('gv-mov-amb-rename').value,
                    largura: pf('gv-mov-larg', 1.20),
                    profundidade: pf('gv-mov-prof', 0.60),
                    altura: pf('gv-mov-alt', 0.90),
                    z_base: pf('gv-mov-zbase', 0.00),
                    cx: pf('gv-mov-cx', 2.0),
                    cy: pf('gv-mov-cy', 2.0),
                    rotacao_graus: pf('gv-mov-rot', 0.0),
                    qtd_modulos: Math.max(1, Math.round(pf('gv-mov-mod', 2))),
                    qtd_prateleiras: Math.max(0, Math.round(pf('gv-mov-prat', 1))),
                    qtd_gavetas: Math.max(0, Math.round(pf('gv-mov-gav', 0))),
                    tem_cabideiro: parentDoc.getElementById('gv-mov-cabid').checked,
                    tem_maleiro: parentDoc.getElementById('gv-mov-maleiro').checked,
                    ativo: parentDoc.getElementById('gv-mov-ativo').checked
                });
                parentWin.__gvFecharModal();
            };

            function abrirModalMov(mid) {
                const info = parentWin.__gvMetaMov && parentWin.__gvMetaMov[mid];
                if (!info) return;
                const modal = garantirModal();
                const cat = parentWin.__gvCatMov || {};
                const ambs = parentWin.__gvListaAmbs || [];
                const montarOpts = function(lista, atual) {
                    const itens = (lista || []).slice();
                    if (atual && !itens.includes(atual)) itens.unshift(atual);
                    return itens.map(function(it) {
                        return '<option value="' + escHtml(it) + '"' + (it === atual ? ' selected' : '') + '>' + escHtml(it) + '</option>';
                    }).join('');
                };
                let optsAmb = '<option value="">(Sem ambiente)</option>' + montarOpts(ambs, info.ambiente);

                modal.innerHTML = `
                    <div style="display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid #334155; padding-bottom:10px; margin-bottom:12px;">
                        <span style="font-size:16px; font-weight:bold; color:#34d399;">🪑 Editar ${escHtml(info.id)} — ${escHtml(info.nome)}</span>
                        <button onclick="window.__gvFecharModal()" style="background:transparent; border:none; color:#94a3b8; font-size:20px; cursor:pointer;">✖</button>
                    </div>

                    <div style="display:grid; grid-template-columns:1fr 1fr; gap:8px; margin-bottom:10px;">
                        <div>
                            <label style="display:block; font-size:12px; color:#cbd5e1; margin-bottom:3px;">Nome do Móvel:</label>
                            <input id="gv-mov-nome" type="text" value="${escHtml(info.nome)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #34d399; border-radius:6px; padding:6px 8px;" />
                        </div>
                        <div>
                            <label style="display:block; font-size:12px; color:#cbd5e1; margin-bottom:3px;">Categoria:</label>
                            <select id="gv-mov-cat" style="width:100%; background:#1e293b; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px;">
                                ${montarOpts(cat.categorias, info.categoria)}
                            </select>
                        </div>
                    </div>

                    <div style="background:#1e293b; padding:9px 11px; border-radius:8px; margin-bottom:10px;">
                        <div style="display:grid; grid-template-columns:1fr 1fr; gap:8px; margin-bottom:8px;">
                            <div>
                                <label style="display:block; font-size:11px; color:#38bdf8; margin-bottom:3px;">Tipo de Frente:</label>
                                <select id="gv-mov-frente" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px;">
                                    ${montarOpts(cat.frentes, info.tipo_frente)}
                                </select>
                            </div>
                            <div>
                                <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Material Caixa:</label>
                                <select id="gv-mov-matc" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px;">
                                    ${montarOpts(cat.mat_caixa, info.material_caixa)}
                                </select>
                            </div>
                        </div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Tampo / Bancada:</label>
                        <select id="gv-mov-matt" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px;">
                            ${montarOpts(cat.mat_tampo, info.material_tampo)}
                        </select>
                    </div>

                    <div style="display:grid; grid-template-columns:1fr 1fr 1fr 1fr; gap:6px; margin-bottom:10px;">
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Larg (m):</label>
                            <input id="gv-mov-larg" type="number" step="0.05" value="${Number(info.largura).toFixed(2)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #34d399; border-radius:5px; padding:6px; text-align:center; font-weight:bold;" />
                        </div>
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Prof (m):</label>
                            <input id="gv-mov-prof" type="number" step="0.05" value="${Number(info.profundidade).toFixed(2)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:6px; text-align:center;" />
                        </div>
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Alt (m):</label>
                            <input id="gv-mov-alt" type="number" step="0.05" value="${Number(info.altura).toFixed(2)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #34d399; border-radius:5px; padding:6px; text-align:center; font-weight:bold;" />
                        </div>
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Base Z:</label>
                            <input id="gv-mov-zbase" type="number" step="0.05" value="${Number(info.z_base).toFixed(2)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:6px; text-align:center;" />
                        </div>
                    </div>

                    <div style="display:grid; grid-template-columns:1fr 1fr 1.2fr; gap:6px; margin-bottom:10px;">
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Posição X (m):</label>
                            <input id="gv-mov-cx" type="number" step="0.05" value="${Number(info.cx).toFixed(3)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:6px; text-align:center;" />
                        </div>
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Posição Y (m):</label>
                            <input id="gv-mov-cy" type="number" step="0.05" value="${Number(info.cy).toFixed(3)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:6px; text-align:center;" />
                        </div>
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Rotação (°):</label>
                            <div style="display:flex; gap:4px;">
                                <input id="gv-mov-rot" type="number" step="90" value="${Number(info.rotacao_graus).toFixed(0)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:6px; text-align:center;" />
                                <button onclick="window.__gvRotMov(90)" style="background:#334155; color:#fff; border:none; border-radius:5px; padding:0 8px; cursor:pointer; font-weight:bold;">+90°</button>
                            </div>
                        </div>
                    </div>

                    <div style="background:#1e293b; padding:8px 11px; border-radius:8px; margin-bottom:10px;">
                        <div style="font-size:11px; color:#fde047; margin-bottom:6px; font-weight:bold;">Modulação Interna (camada tracejada):</div>
                        <div style="display:grid; grid-template-columns:1fr 1fr 1fr; gap:6px; margin-bottom:6px;">
                            <div>
                                <label style="display:block; font-size:11px; color:#cbd5e1;">Módulos:</label>
                                <input id="gv-mov-mod" type="number" min="1" max="10" step="1" value="${Number(info.qtd_modulos)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px; text-align:center;" />
                            </div>
                            <div>
                                <label style="display:block; font-size:11px; color:#cbd5e1;">Prateleiras:</label>
                                <input id="gv-mov-prat" type="number" min="0" max="12" step="1" value="${Number(info.qtd_prateleiras)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px; text-align:center;" />
                            </div>
                            <div>
                                <label style="display:block; font-size:11px; color:#cbd5e1;">Gavetas:</label>
                                <input id="gv-mov-gav" type="number" min="0" max="12" step="1" value="${Number(info.qtd_gavetas)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px; text-align:center;" />
                            </div>
                        </div>
                        <div style="display:flex; gap:12px; font-size:12px; color:#cbd5e1;">
                            <label style="cursor:pointer;"><input id="gv-mov-cabid" type="checkbox" ${info.tem_cabideiro ? 'checked' : ''} /> Cabideiro</label>
                            <label style="cursor:pointer;"><input id="gv-mov-maleiro" type="checkbox" ${info.tem_maleiro ? 'checked' : ''} /> Maleiro</label>
                            <label style="cursor:pointer;"><input id="gv-mov-abertas" type="checkbox" ${info.portas_abertas ? 'checked' : ''} /> Portas Abertas</label>
                        </div>
                    </div>

                    <div style="background:#1e293b; padding:8px 11px; border-radius:8px; margin-bottom:10px;">
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Ambiente Associado:</label>
                        <select id="gv-mov-amb-sel" onchange="window.__gvSyncMovAmbInput()" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:5px; margin-bottom:6px;">
                            ${optsAmb}
                        </select>
                        <input id="gv-mov-amb-rename" type="text" value="${escHtml(info.ambiente)}" placeholder="Renomear ambiente (opcional)..." style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:6px 8px; font-size:12px;" />
                    </div>

                    <div style="margin-bottom:12px; font-size:12px; color:#cbd5e1;">
                        <label style="cursor:pointer;"><input id="gv-mov-ativo" type="checkbox" ${info.ativo ? 'checked' : ''} /> Móvel ativo no 3D, vistas e marcenaria (desmarque para ocultar)</label>
                    </div>

                    <div style="display:flex; gap:8px;">
                        <button onclick="window.__gvSalvarMov('${escHtml(info.id)}')" style="flex:2; background:#059669; color:#fff; border:none; border-radius:8px; padding:10px; font-size:14px; font-weight:bold; cursor:pointer;">💾 Salvar e Atualizar 3D</button>
                        <button onclick="window.__gvFecharModal()" style="flex:0.8; background:#475569; color:#fff; border:none; border-radius:8px; padding:10px; cursor:pointer;">Cancelar</button>
                    </div>
                `;
                modal.style.display = 'block';
            }

            parentWin.__gvAbrirPorCodigo = function(cod) {
                if (!cod) return;
                try {
                    const s = String(cod);
                    if (s.startsWith('ESQ:')) abrirModalEsq(s.slice(4));
                    else if (s.startsWith('AMB:')) abrirModalAmb(s.slice(4));
                    else if (s.startsWith('ELE:')) abrirModalEle(s.slice(4));
                    else if (s.startsWith('MOV:')) abrirModalMov(s.slice(4));
                } catch (err) {
                    console.error('[GV3D AbrirModal Error]', err);
                    if (typeof parentWin.__gvSetStatus === 'function') {
                        parentWin.__gvSetStatus('🔴 Erro ao abrir edição: ' + (err && err.message ? err.message : String(err)), '#f87171');
                    }
                }
            };

            function extrairCodDePontos(points) {
                if (!Array.isArray(points)) return null;
                for (const pt of points) {
                    if (!pt) continue;
                    let raw = pt.customdata;
                    if ((raw === undefined || raw === null) && typeof pt.pointNumber === 'number') {
                        if (pt.data && Array.isArray(pt.data.customdata)) {
                            raw = pt.data.customdata[pt.pointNumber];
                        } else if (pt.fullData && Array.isArray(pt.fullData.customdata)) {
                            raw = pt.fullData.customdata[pt.pointNumber];
                        }
                    }
                    if (raw === undefined || raw === null) continue;
                    const cd = Array.isArray(raw) ? String(raw[0]) : String(raw);
                    if (
                        cd.startsWith('ESQ:') ||
                        cd.startsWith('AMB:') ||
                        cd.startsWith('ELE:') ||
                        cd.startsWith('MOV:')
                    ) {
                        return cd;
                    }
                }
                return null;
            }

            if (cd.startsWith('ESQ:') || cd.startsWith('AMB:') || cd.startsWith('ELE:') || cd.startsWith('MOV:')) {
                        return cd;
                    }
            
            if (!parentWin.__gvEscListener) {
                parentWin.__gvEscListener = true;
                parentWin.addEventListener('keydown', function(e) {
                    if (e.key === 'Escape') {
                        const m = parentDoc.getElementById('gv-modal-edit-3d');
                        if (m) m.style.display = 'none';
                    }
                });
            }

            let tentativas = 0;
            function vincularEventos3D() {
                const plot3d = obterPlot3D();
                if (!plot3d) {
                    tentativas += 1;
                    if (tentativas < 60) {
                        setTimeout(vincularEventos3D, 250);
                    } else {
                        setStatus('⚠️ Gráfico 3D ainda não detectado nesta aba.', '#fbbf24');
                    }
                    return;
                }

                // Restaura a câmera salva após rerun do Streamlit
                if (parentWin.__gvLastCam3D) {
                    const camSalva = parentWin.__gvLastCam3D;
                    [0, 80, 220, 450].forEach(function(ms) {
                        setTimeout(function() { aplicarCamera3D(plot3d, camSalva); }, ms);
                    });
                }

                setStatus('🟢 Edição 3D e trava de câmera ativas — passe o mouse e clique em qualquer Porta, Janela, Caixa Elétrica ou Ambiente.', '#4ade80');

                if (plot3d.__gvClickBoundV4) return;
                plot3d.__gvClickBoundV4 = true;

                let ultimoHoverCod = null;
                let clearTimer = null;
                let downPos = null;
                let ultimoCliqueTs = 0;
                let precisaRestaurarCam = false;

                function salvarCamAtual() {
                    const c = lerCamera3D(plot3d);
                    if (c) {
                        parentWin.__gvLastCam3D = c;
                    }
                }

                function agendarRestauracaoCam() {
                    const alvoCam = parentWin.__gvLastCam3D;
                    if (!alvoCam) return;
                    [0, 40, 120, 260].forEach(function(ms) {
                        setTimeout(function() { aplicarCamera3D(plot3d, alvoCam); }, ms);
                    });
                }

                plot3d.on('plotly_relayout', function(ev) {
                    if (ev && (ev['scene.camera'] || ev['scene.camera.eye'])) {
                        salvarCamAtual();
                    }
                });

                plot3d.on('plotly_legendclick', function() {
                    salvarCamAtual();
                    precisaRestaurarCam = true;
                });

                plot3d.on('plotly_legenddoubleclick', function() {
                    salvarCamAtual();
                    precisaRestaurarCam = true;
                });

                plot3d.on('plotly_restyle', function() {
                    if (precisaRestaurarCam || parentWin.__gvLastCam3D) {
                        precisaRestaurarCam = true;
                        agendarRestauracaoCam();
                    }
                });

                plot3d.on('plotly_afterplot', function() {
                    if (precisaRestaurarCam && parentWin.__gvLastCam3D) {
                        precisaRestaurarCam = false;
                        agendarRestauracaoCam();
                    }
                });

                plot3d.on('plotly_hover', function(data) {
                    if (data && data.points && data.points.length > 0) {
                        const cod = extrairCodDePontos(data.points);
                        if (cod) {
                            if (clearTimer) { clearTimeout(clearTimer); clearTimer = null; }
                            ultimoHoverCod = cod;
                            if (typeof parentWin.__gvSetStatus === 'function') {
                                parentWin.__gvSetStatus('🟢 Em foco: ' + cod + ' — clique agora para abrir a edição.', '#38bdf8');
                            }
                        }
                    }
                });

                plot3d.on('plotly_unhover', function() {
                    if (clearTimer) clearTimeout(clearTimer);
                    clearTimer = setTimeout(function() { ultimoHoverCod = null; }, 260);
                });

                plot3d.on('plotly_click', function(data) {
                    if (data && data.points && data.points.length > 0) {
                        const cod = extrairCodDePontos(data.points) || ultimoHoverCod;
                        if (cod && (Date.now() - ultimoCliqueTs > 220)) {
                            ultimoCliqueTs = Date.now();
                            salvarCamAtual();
                            if (typeof parentWin.__gvAbrirPorCodigo === 'function') {
                                parentWin.__gvAbrirPorCodigo(cod);
                            }
                        }
                    }
                });

                // Permite que o botão "Reset camera" da barra superior do Plotly continue funcionando
                plot3d.addEventListener('click', function(e) {
                    const btn = e.target && e.target.closest ? e.target.closest('a.modebar-btn') : null;
                    if (btn) {
                        const attr = btn.getAttribute('data-attr') || '';
                        if (attr === 'resetDefault' || attr === 'resetLastSave') {
                            parentWin.__gvLastCam3D = null;
                            precisaRestaurarCam = false;
                        }
                    }
                }, true);

                const glContainer = plot3d.querySelector('.gl-container') || plot3d;
                if (glContainer) {
                    glContainer.addEventListener('mousedown', function(e) {
                        if (e.button === 0) downPos = { x: e.clientX, y: e.clientY };
                    }, true);
                    glContainer.addEventListener('mouseup', function(e) {
                        setTimeout(salvarCamAtual, 30);
                        if (e.button === 0 && downPos) {
                            const d = Math.hypot(e.clientX - downPos.x, e.clientY - downPos.y);
                            downPos = null;
                            if (d < 8 && ultimoHoverCod && (Date.now() - ultimoCliqueTs > 220)) {
                                const alvo = ultimoHoverCod;
                                setTimeout(function() {
                                    if (Date.now() - ultimoCliqueTs > 220) {
                                        ultimoCliqueTs = Date.now();
                                        salvarCamAtual();
                                        if (typeof parentWin.__gvAbrirPorCodigo === 'function') {
                                            parentWin.__gvAbrirPorCodigo(alvo);
                                        }
                                    }
                                }, 40);
                            }
                        }
                    }, true);
                    glContainer.addEventListener('wheel', function() {
                        setTimeout(salvarCamAtual, 60);
                    }, { passive: true });
                }
            }

            vincularEventos3D();
        } catch (err) {
            console.error('[GV3D Modal Error]', err);
            setStatus('🔴 Erro na ponte 3D: ' + (err && err.message ? err.message : String(err)), '#f87171');
        }
    })();
    </script>
    """

    html_modal_3d = (
        html_modal_3d.replace("__RENDER_SEQ__", str(render_seq))
        .replace("__JSON_ESQ__", json.dumps(meta_esq_3d, ensure_ascii=False).replace("</", "<\\/"))
        .replace("__JSON_CAT_ESQ__", json.dumps(cat_esq_3d, ensure_ascii=False).replace("</", "<\\/"))
        .replace("__JSON_AMB__", json.dumps(meta_amb_3d, ensure_ascii=False).replace("</", "<\\/"))
        .replace("__JSON_ELE__", json.dumps(meta_ele_3d, ensure_ascii=False).replace("</", "<\\/"))
        .replace("__JSON_MOV__", json.dumps(meta_mov_3d, ensure_ascii=False).replace("</", "<\\/"))
        .replace("__JSON_CAT_MOV__", json.dumps(cat_mov_3d, ensure_ascii=False).replace("</", "<\\/"))
        .replace("__JSON_LISTA_AMBS__", json.dumps(lista_nomes_amb, ensure_ascii=False).replace("</", "<\\/"))
    )
    components.html(html_modal_3d, height=34)

# ==============================================================================
# ABA 5: EXPORTAÇÃO EM LOTE DXF (ÚNICO OU ZIP POR AMBIENTE) & MAQUETE 3D / IFC4
# ==============================================================================
with aba_export:
    col_lote, col_3d_exp = st.columns([1.35, 1.0])

    with col_lote:
        st.subheader("📑 Exportação em Lote de Vistas, Cortes e Fachadas (.DXF / .ZIP)")

        opc = cfg["opcoes_dxf"]
        with st.expander("🎨 Configurar Hachuras Automáticas, Oclusão e Cotas Verticais no DXF", expanded=True):
            ch1, ch2, ch3, ch4 = st.columns(4)
            opc["incluir_hachuras"] = ch1.checkbox("Hachuras em Corte", value=bool(opc["incluir_hachuras"]))
            opc["incluir_cotas"] = ch2.checkbox("Cotas Verticais", value=bool(opc["incluir_cotas"]))
            opc["cotar_eletrica"] = ch3.checkbox("Cotar Elétrica", value=bool(opc["cotar_eletrica"]))
            opc["ocultar_linhas_ocultas"] = ch4.checkbox("Ocultar Linhas Atrás", value=bool(opc.get("ocultar_linhas_ocultas", True)))

            p1, p2, p3 = st.columns(3)
            op_alv = ["ANSI31", "ANSI32", "ANSI37", "SOLID"]
            op_conc = ["AR-CONC", "ANSI37", "ANSI31", "SOLID"]
            op_gess = ["SOLID", "DOTS", "ANSI31"]

            opc["padrao_alvenaria"] = p1.selectbox("Hachura Alvenaria", op_alv, index=op_alv.index(opc["padrao_alvenaria"]) if opc["padrao_alvenaria"] in op_alv else 0)
            opc["escala_alvenaria"] = p1.number_input("Escala Alvenaria", 0.01, 5.0, float(opc["escala_alvenaria"]), 0.05)

            opc["padrao_concreto"] = p2.selectbox("Hachura Concreto", op_conc, index=op_conc.index(opc["padrao_concreto"]) if opc["padrao_concreto"] in op_conc else 0)
            opc["escala_concreto"] = p2.number_input("Escala Concreto", 0.005, 2.0, float(opc["escala_concreto"]), 0.01, format="%.3f")

            opc["padrao_gesso"] = p3.selectbox("Hachura Gesso (1,5cm)", op_gess, index=op_gess.index(opc["padrao_gesso"]) if opc["padrao_gesso"] in op_gess else 0)
            opc["escala_gesso"] = p3.number_input("Escala Gesso", 0.01, 2.0, float(opc["escala_gesso"]), 0.02)

            op_modo_cota = ["Cota Nativa AutoCAD (DIMENSION)", "Cota Vetorial (Traço 45° + Texto)"]
            opc["modo_cota_dxf"] = st.radio(
                "Tipo de Cota Vertical no DXF:",
                op_modo_cota,
                index=op_modo_cota.index(opc["modo_cota_dxf"]) if opc["modo_cota_dxf"] in op_modo_cota else 0,
                horizontal=True,
            )

        with st.expander("🗂️ Layers de Saída no DXF", expanded=False):
            ls = cfg["layers_saida"]
            cl1, cl2 = st.columns(2)
            ls["paredes_corte"] = cl1.text_input("Layer Paredes em Corte", ls["paredes_corte"])
            ls["paredes_vista"] = cl2.text_input("Layer Paredes em Vista", ls["paredes_vista"])
            ls["esquadrias_corte"] = cl1.text_input("Layer Esquadrias em Corte", ls["esquadrias_corte"])
            ls["esquadrias_vista"] = cl2.text_input("Layer Esquadrias em Vista", ls["esquadrias_vista"])
            ls["vergas_corte"] = cl1.text_input("Layer Vergas / Contravergas", ls["vergas_corte"])
            ls["gesso_corte"] = cl2.text_input("Layer Gesso em Corte", ls["gesso_corte"])
            ls["pilares_corte"] = cl1.text_input("Layer Pilares em Corte", ls["pilares_corte"])
            ls["vigas_corte"] = cl2.text_input("Layer Vigas em Corte", ls["vigas_corte"])
            ls["lajes_corte"] = cl1.text_input("Layer Lajes / Piso em Corte", ls["lajes_corte"])
            ls["telhado"] = cl2.text_input("Layer Telhado", ls["telhado"])
            ls["eletrica"] = cl1.text_input("Layer Caixas Elétricas (4x2/4x4)", ls["eletrica"])
            ls["cotas"] = cl2.text_input("Layer Cotas Verticais", ls["cotas"])
            ls["hachura_alvenaria"] = cl1.text_input("Layer Hachura Alvenaria", ls["hachura_alvenaria"])
            ls["hachura_concreto"] = cl2.text_input("Layer Hachura Concreto", ls["hachura_concreto"])
            ls["hachura_gesso"] = cl1.text_input("Layer Hachura Gesso", ls["hachura_gesso"])
            ls["simbolos"] = cl2.text_input("Layer Símbolos de Vista", ls["simbolos"])
            ls["textos"] = cl1.text_input("Layer Títulos e Níveis", ls["textos"])

        todos_nomes_amb = [a["nome"] for a in dados_ativos["ambientes"]]
        inc_ambs = st.checkbox("Incluir as 4 Vistas Internas dos Ambientes", value=True)
        ambs_sel_lote = []
        if inc_ambs:
            ambs_sel_lote = st.multiselect(
                "Ambientes a exportar (deixe todos ou selecione apenas os desejados):",
                todos_nomes_amb,
                default=todos_nomes_amb,
                key="ms_ambs_export_lote",
            )
        inc_fach = st.checkbox("Todas as 4 Fachadas Externas (Norte, Sul, Leste, Oeste)", value=True)
        inc_cortes = st.checkbox(f"Cortes Personalizados Salvos ({len(st.session_state.cortes_personalizados)})", value=True)
        inc_planta_chave = st.checkbox("Incluir Planta-Chave com Símbolos VISTA 1..4", value=True)
        col_grade = st.slider("Número de colunas na grade do DXF único (4 = 1 ambiente por linha)", 1, 6, 4)

        if st.button("🚀 Gerar Lote Completo (DXF Único + Pacote .ZIP por Ambiente)", type="primary", use_container_width=True):
            pacote = _gerar_pacote_lote_dxf_e_zip(
                dados_ativos,
                cfg,
                telhado_info,
                opc,
                nomes_ambientes=ambs_sel_lote,
                incluir_ambs=inc_ambs,
                incluir_fachadas=inc_fach,
                incluir_cortes=inc_cortes,
                cortes_salvos=st.session_state.cortes_personalizados,
                incluir_planta_chave=inc_planta_chave,
                colunas_grade=col_grade,
            )
            if pacote["qtd_vistas"] == 0:
                st.warning("Selecione ao menos um ambiente, fachada ou corte para gerar o lote.")
            else:
                st.session_state.lote_export_cache = pacote

        lote_exp = st.session_state.lote_export_cache
        if lote_exp and lote_exp.get("qtd_vistas", 0) > 0:
            st.success(
                f"{lote_exp['qtd_vistas']} vistas/cortes prontos! Baixe tudo junto em 1 DXF ou separado em {lote_exp['qtd_arquivos_zip']} arquivos DXF dentro do .ZIP:"
            )
            ce1, ce2 = st.columns(2)
            ce1.download_button(
                "⬇️ Baixar Tudo em 1 Único DXF",
                data=lote_exp["dxf_unico"],
                file_name="executivo_vistas_cortes_fachadas.dxf",
                mime="application/dxf",
                use_container_width=True,
                key="dl_lote_dxf_unico",
            )
            ce2.download_button(
                f"⬇️ Baixar Pacote .ZIP ({lote_exp['qtd_arquivos_zip']} DXFs por Ambiente)",
                data=lote_exp["zip_separado"],
                file_name="executivo_vistas_por_ambiente.zip",
                mime="application/zip",
                use_container_width=True,
                key="dl_lote_zip_sep",
            )

        if todos_nomes_amb:
            st.divider()
            st.markdown("**🎯 Download Rápido de 1 Ambiente Específico (4 Vistas em 1 DXF):**")
            c_ind1, c_ind2 = st.columns([1.4, 1.0])
            amb_rapido = c_ind1.selectbox("Escolha o ambiente:", todos_nomes_amb, key="sel_amb_dl_rapido")
            planos_todos_r = mvc.gerar_planos_ambientes_lote(
                dados_ativos,
                prefixo=cfg["simbolo_vista"]["prefixo"],
                num_inicial=cfg["simbolo_vista"]["numero_inicial"],
                sequencial_global=cfg["simbolo_vista"]["sequencial_global"],
            )
            amb_obj_r = next(a for a in dados_ativos["ambientes"] if a["nome"] == amb_rapido)
            planos_r = [p for p in planos_todos_r if p["ambiente_alvo"] == amb_rapido]
            bytes_r = _gerar_dxf_ambiente_completo(
                dados_ativos,
                cfg,
                telhado_info,
                amb_obj_r,
                planos_r,
                opc,
                incluir_planta_chave=inc_planta_chave,
            )
            c_ind2.download_button(
                f"⬇️ Baixar 4 Vistas ({amb_rapido})",
                data=bytes_r,
                file_name=f"VISTAS_{_nome_seguro_arquivo(amb_rapido)}.dxf",
                mime="application/dxf",
                use_container_width=True,
                key="dl_amb_unico_aba_export",
            )

    with col_3d_exp:
        st.subheader("🧊 Exportar Maquete 3D (Vértices Mínimos)")
        st.markdown(
            """
            * **DXF 3D (`3DFACE` Quadrilátero):** Faces reais das paredes + fechamentos de peitoril/bandeira + vergas/contravergas (`3D_VERGAS_CONTRAVERGAS`) + telhados circunscritos às polilinhas, pronto para **SketchUp**, **AutoCAD** e **Ingetrazo**.
            * **IFC4 Nativo:** Paredes, portas, janelas, vergas (`IfcBeam`), pilares, vigas, lajes e forro de gesso (apenas nos ambientes com gesso ativo) para **Blender (Bonsai)** e plataformas BIM.
            """
        )

        st.download_button(
            "⬇️ Baixar Maquete 3D (.DXF)",
            data=m3d.exportar_maquete_3d_dxf(modelo_3d),
            file_name="maquete_3d_vertices_minimos.dxf",
            mime="application/dxf",
            use_container_width=True,
        )
        st.download_button(
            "⬇️ Baixar Maquete BIM (.IFC4)",
            data=m3d.exportar_maquete_ifc4(dados_ativos, cfg, modelo_3d),
            file_name="maquete_3d_arquitetura.ifc",
            mime="application/octet-stream",
            use_container_width=True,
        )
