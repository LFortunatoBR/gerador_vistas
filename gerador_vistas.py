import copy
import hashlib
import inspect
import io
import json
import math
import os
import re
import tempfile
import zipfile
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components

import motor_3d_ifc as m3d
import motor_db_neon as db
import motor_dxf as mdxf
import motor_esquadrias as mesq
import motor_modal_3d as mm3d
import motor_moveis as mmov
import motor_planta_moveis_2d as mp2d
import motor_vistas_cortes as mvc

from core import projeto_schema as pschema
from core import escritorio_config as ecfg
from core import persistencia_projeto as pproj
from core import white_label_persistencia as wlp
try:
    from motores import motor_dxf_otimizador as mdxf_opt
except Exception:
    try:
        import motor_dxf_otimizador as mdxf_opt
    except Exception:
        mdxf_opt = None
from motores import motor_eletrica_nbr5410 as mel
from motores import motor_eletrica_cargas_circuitos as mcirc
from motores import motor_orientacao_eletrica as morient
from motores import motor_gesso_iluminacao as mgl
from motores import motor_planta_refletida_teto as mrcp
from motores import motor_cenas_luz_3d as mcena3d
from motores import motor_caderno_rcp_pdf as mrcp_pdf
from motores import motor_diagramacao_2d as mdiag
from motores import motor_integracao_ambientes as mint
from motores import motor_cftv as mcftv
from motores import motor_hidraulica as mhidro
from motores import motor_humanizacao as mhum
from motores import motor_infra_hvac as mhvac
from motores import motor_lajes as mlaj
from motores import motor_marmoraria as mmarm
from motores import motor_planta_infra_2d as mpi2d
from abas import aba_3d as ui_3d
from abas import aba_caderno_executivo as ui_caderno
from abas import aba_eletrica_nbr5410 as ui_ele_nbr
from abas import aba_esquadrias as ui_esq
from abas import aba_gesso_luz as ui_gesso
from abas import aba_planta_refletida_teto as ui_rcp
from abas import aba_cftv as ui_cftv
from abas import aba_fundacao_estrutura as ui_estrutura
from abas import aba_terraplanagem as ui_terraplanagem
from abas import aba_hidraulica as ui_hidro
from abas import aba_humanizacao as ui_hum
from abas import aba_hvac_analises as ui_hvac
from abas import aba_mapa_calor as ui_calor
from abas import aba_marmoraria as ui_marm
from abas import aba_moveis as ui_moveis
from abas import aba_orcamento_obra as ui_orc
from abas import aba_paginacao_revestimentos as ui_pag
from abas import aba_passeio_3d as ui_passeio
from abas import aba_render_blender as ui_render_blender
from abas import aba_pavimentos as ui_pav
from abas import aba_elementos_especiais as ui_esp
from abas import aba_projeto_legal as ui_legal
from abas import aba_reforma_demolir as ui_ref
from abas import aba_memorial_compras as ui_mem
from abas import aba_auditoria_revisoes as ui_qa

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
if "versao_editor_gesso" not in st.session_state:
    st.session_state.versao_editor_gesso = 0
if "versao_editor_ilum" not in st.session_state:
    st.session_state.versao_editor_ilum = 0
if "versao_editor_hvac" not in st.session_state:
    st.session_state.versao_editor_hvac = 0
if "versao_editor_quadros" not in st.session_state:
    st.session_state.versao_editor_quadros = 0
if "versao_editor_marm" not in st.session_state:
    st.session_state.versao_editor_marm = 0
if "versao_editor_hidro" not in st.session_state:
    st.session_state.versao_editor_hidro = 0
if "versao_editor_hum" not in st.session_state:
    st.session_state.versao_editor_hum = 0
mrcp.injetar_modelos_em_catalogo_infra()
mrcp.corrigir_canvas_distorcido_infra_2d(mpi2d, mp2d)
if "ultimo_cmd_hum_proc" not in st.session_state:
    st.session_state.ultimo_cmd_hum_proc = ""
if "ultimo_cmd_rcp_proc" not in st.session_state:
    st.session_state.ultimo_cmd_rcp_proc = ""
if "ultimo_cmd_cftv_proc" not in st.session_state:
    st.session_state.ultimo_cmd_cftv_proc = ""
if "ultimo_cmd_diag_proc" not in st.session_state:
    st.session_state.ultimo_cmd_diag_proc = ""
if "versao_editor_cftv" not in st.session_state:
    st.session_state.versao_editor_cftv = 0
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
if "plano_ativo_corte" not in st.session_state:
    st.session_state.plano_ativo_corte = None
if "nome_projeto_neon" not in st.session_state:
    st.session_state.nome_projeto_neon = "Residencial_Executivo"
if "autosave_neon_ativo" not in st.session_state:
    st.session_state.autosave_neon_ativo = True
if "_autosave_status" not in st.session_state:
    st.session_state._autosave_status = ""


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

from catalogos import catalogo_eletrica as _cele_mod

OPCOES_FUNCAO_ELE_4X2 = mcirc.expandir_opcoes_funcao_ele(list(_cele_mod.OPCOES_FUNCAO_ELE_4X2))
OPCOES_FUNCAO_ELE_4X4 = mcirc.expandir_opcoes_funcao_ele(list(_cele_mod.OPCOES_FUNCAO_ELE_4X4))


def _garantir_estrutura_cfg():
    cfg_atual = st.session_state.cfg_global
    cfg_atual.setdefault("nivel_piso_base", 0.00)
    cfg_atual.setdefault("tem_laje_piso", True)
    cfg_atual.setdefault("espessura_laje_piso", 0.12)
    cfg_atual.setdefault("nivel_laje_sup", 2.90)
    cfg_atual.setdefault("tem_laje_sup", True)
    cfg_atual.setdefault("espessura_laje_sup", 0.12)
    cfg_atual.setdefault("restringir_lajes_a_layers", False)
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
    cfg_atual["entrada_dxf"].setdefault("otimizar_dxf", True)
    cfg_atual["entrada_dxf"].setdefault("max_entidades_bloco", 400)
    cfg_atual["entrada_dxf"].setdefault("filtrar_layers_no_sync", True)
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
    cfg_atual["opcoes_dxf"].setdefault("layers_ocultas_tracejadas", [])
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
    for ch_extra in ("moveis", "gesso_complexo", "iluminacao", "hvac", "quadros_eletricos", "marmoraria", "hidro_nos", "hidro_pontos", "humanizacao", "cftv_cameras"):
        for it in dados_atual.get(ch_extra, []):
            if it.get("ambiente") == nome_antigo:
                it["ambiente"] = novo
    for rv in dados_atual.get("revestimentos_ambientes", []):
        if rv.get("ambiente_nome") == nome_antigo:
            rv["ambiente_nome"] = novo
    for dt in dados_atual.get("detalhes_executivo", []):
        if dt.get("ambiente_ref") == nome_antigo:
            dt["ambiente_ref"] = novo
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
        al_def_n = 0.07 if tipo_novo == "Porta" else 0.05
        ai_l_n = round(max(0.0, min(0.30, float(cmd.get("alizar_int_larg", esq_alvo.get("alizar_int_larg", al_def_n))))), 4)
        ai_e_n = round(max(0.0, min(0.10, float(cmd.get("alizar_int_esp", esq_alvo.get("alizar_int_esp", 0.015))))), 4)
        ae_l_n = round(max(0.0, min(0.30, float(cmd.get("alizar_ext_larg", esq_alvo.get("alizar_ext_larg", al_def_n))))), 4)
        ae_e_n = round(max(0.0, min(0.10, float(cmd.get("alizar_ext_esp", esq_alvo.get("alizar_ext_esp", 0.015))))), 4)

        esq_alvo["bandeira_fixa"] = bandeira_n
        esq_alvo["altura_bandeira"] = round(alt_band_n, 3)
        esq_alvo["obs_manual"] = obs_manual_n
        esq_alvo["alizar_int_larg"] = ai_l_n
        esq_alvo["alizar_int_esp"] = ai_e_n
        esq_alvo["alizar_ext_larg"] = ae_l_n
        esq_alvo["alizar_ext_esp"] = ae_e_n
        mesq.normalizar_esquadria_campos(esq_alvo)

        ids_alizar_sync = {eid.upper()}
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
                    e["alizar_int_larg"] = ai_l_n
                    e["alizar_int_esp"] = ai_e_n
                    e["alizar_ext_larg"] = ae_l_n
                    e["alizar_ext_esp"] = ae_e_n
                    mesq.normalizar_esquadria_campos(e)
                    ids_alizar_sync.add(str(e.get("id", "")).upper())

        # Sincroniza alizares nos blocos de humanização importados da mesma esquadria
        for hm_e in dados_atual.get("humanizacao", []):
            if str(hm_e.get("origem_esq_id") or "").upper() in ids_alizar_sync:
                hm_e["alizar_int_larg"] = ai_l_n
                hm_e["alizar_int_esp"] = ai_e_n
                hm_e["alizar_ext_larg"] = ae_l_n
                hm_e["alizar_ext_esp"] = ae_e_n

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

        quadro_n = str(cmd.get("quadro_id", el_alvo.get("quadro_id", "QDG"))).strip() or "QDG"
        sem_quadro_n = bool(cmd.get("sem_quadro_luz", False)) or (quadro_n == mcirc.QUADRO_SEM_LIGACAO)
        func_passiva_n = mcirc.eh_funcao_sem_carga_eletrica(funcao_n)
        sem_carga_n = sem_quadro_n or func_passiva_n

        circ_n = "" if sem_quadro_n else (str(cmd.get("circuito", el_alvo.get("circuito", "C01"))).strip().upper() or "C01")
        equip_n = mcirc.EQUIP_SEM_CARGA if sem_carga_n else str(cmd.get("equipamento", el_alvo.get("equipamento", ""))).strip()
        pot_n = 0.0 if sem_carga_n else max(0.0, min(20000.0, float(cmd.get("potencia_w", el_alvo.get("potencia_w", 100.0)))))
        tens_n = 0 if sem_carga_n else int(cmd.get("tensao_v", el_alvo.get("tensao_v", 127)) or 127)

        n_tom_e, _ = mcirc.contar_tomadas_funcao(funcao_n, cele_mod=_cele_mod)
        q20_n = 0 if sem_carga_n else max(0, min(n_tom_e, int(cmd.get("qtd_tomadas_20a", el_alvo.get("qtd_tomadas_20a", 0)) or 0)))
        q220_n = 0 if sem_carga_n else max(0, min(n_tom_e, int(cmd.get("qtd_tomadas_220v", el_alvo.get("qtd_tomadas_220v", 0)) or 0)))
        cmd_ilum_n = "" if sem_carga_n else str(cmd.get("comando_iluminacao", el_alvo.get("comando_iluminacao", ""))).strip()
        cmd_ex_n = False if sem_carga_n else bool(cmd.get("comanda_exaustor", el_alvo.get("comanda_exaustor", False)))

        el_alvo["caixa"] = caixa_n
        el_alvo["funcao"] = funcao_n
        el_alvo["sem_quadro_luz"] = sem_quadro_n
        el_alvo["qtd_tomadas_20a"] = q20_n
        el_alvo["qtd_tomadas_220v"] = q220_n
        el_alvo["comando_iluminacao"] = cmd_ilum_n
        el_alvo["comanda_exaustor"] = cmd_ex_n
        el_alvo["quadro_id"] = mcirc.QUADRO_SEM_LIGACAO if sem_quadro_n else quadro_n
        el_alvo["circuito"] = circ_n
        if equip_n:
            el_alvo["equipamento"] = equip_n
        el_alvo["potencia_w"] = round(pot_n, 1)
        el_alvo["tensao_v"] = tens_n
        amb_ant_el = str(el_alvo.get("ambiente") or "")
        rot_ant_el = round(float(el_alvo.get("rotacao_graus", 0.0)) % 360.0, 1)
        rot_nov_el = round(float(cmd.get("rotacao_graus", rot_ant_el)) % 360.0, 1)
        el_alvo["ambiente"] = amb_final
        el_alvo["altura_m"] = round(altura_n, 3)
        if abs(rot_nov_el - rot_ant_el) > 0.2:
            el_alvo["rotacao_graus"] = rot_nov_el
            el_alvo["rotacao_manual"] = True
        elif amb_final != amb_ant_el:
            el_alvo["rotacao_manual"] = False
            morient.orientar_eletrica_e_quadros_para_ambiente(dados_atual, forcar=False)
        else:
            el_alvo["rotacao_graus"] = rot_nov_el
        el_alvo["obs"] = str(cmd.get("obs", el_alvo.get("obs", ""))).strip()
        el_alvo["ativa"] = ativa_n

        if aplicar_amb and amb_final:
            for el in dados_atual.get("eletrica", []):
                if el.get("ambiente") == amb_final and el.get("funcao") == funcao_n:
                    el["altura_m"] = round(altura_n, 3)

        st.session_state.versao_editor_ele += 1
        st.session_state.versao_editor_amb += 1
        _limpar_cache_lotes()
        if sem_carga_n:
            q_msg = mcirc.QUADRO_SEM_LIGACAO if sem_quadro_n else el_alvo["quadro_id"]
            st.toast(f"📡 {elid} atualizado ({funcao_n} • {q_msg} • Sem carga/tensão)!", icon="📡")
        else:
            res_t_str = f" • {_cele_mod.resumir_tomadas_caixa(funcao_n, q20_n, q220_n)}" if n_tom_e > 0 else ""
            st.toast(f"{elid} atualizado ({funcao_n}{res_t_str} • {quadro_n}/{circ_n} • {pot_n:.0f}W)!", icon="⚡")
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

    if acao == "EDIT_QDR":
        qid = str(cmd.get("id", ""))
        q_alvo = next((q for q in dados_atual.get("quadros_eletricos", []) if q["id"] == qid), None)
        if not q_alvo:
            return False

        amb_sel = str(cmd.get("ambiente_sel", "")).strip()
        novo_nome_amb = str(cmd.get("novo_nome_amb", "")).strip()
        amb_final = amb_sel
        if amb_sel and novo_nome_amb and novo_nome_amb != amb_sel:
            amb_final = _renomear_ambiente_em_todo_projeto(dados_atual, amb_sel, novo_nome_amb)

        tipo_n = str(cmd.get("tipo", q_alvo.get("tipo", "QDS"))).upper()
        if tipo_n not in ("ENTRADA", "QDG", "QDS"):
            tipo_n = q_alvo.get("tipo", "QDS")

        q_alvo["tipo"] = tipo_n
        q_alvo["nome"] = str(cmd.get("nome", q_alvo.get("nome", qid))).strip() or qid
        q_alvo["pai_id"] = "" if tipo_n == "ENTRADA" else str(cmd.get("pai_id", q_alvo.get("pai_id", "QDG"))).strip()
        if tipo_n != "ENTRADA":
            q_alvo["rota_alimentacao"] = mel._normalizar_rota_alimentador(cmd.get("rota_alimentacao", q_alvo.get("rota_alimentacao")))
        amb_ant_q = str(q_alvo.get("ambiente") or "")
        rot_ant_q = round(float(q_alvo.get("rotacao_graus", 0.0)) % 360.0, 1)
        rot_nov_q = round(float(cmd.get("rotacao_graus", rot_ant_q)) % 360.0, 1)
        q_alvo["ambiente"] = amb_final
        q_alvo["cx"] = round(float(cmd.get("cx", q_alvo.get("cx", 2.0))), 4)
        q_alvo["cy"] = round(float(cmd.get("cy", q_alvo.get("cy", 2.0))), 4)
        q_alvo["z_inst"] = round(max(0.20, min(3.50, float(cmd.get("z_inst", q_alvo.get("z_inst", 1.50))))), 3)
        if abs(rot_nov_q - rot_ant_q) > 0.2:
            q_alvo["rotacao_graus"] = rot_nov_q
            q_alvo["rotacao_manual"] = True
        elif amb_final != amb_ant_q:
            q_alvo["rotacao_manual"] = False
            morient.orientar_eletrica_e_quadros_para_ambiente(dados_atual, forcar=False)
        else:
            q_alvo["rotacao_graus"] = rot_nov_q
        q_alvo["distancia_pai_manual_m"] = round(max(0.0, min(300.0, float(cmd.get("distancia_pai_manual_m", q_alvo.get("distancia_pai_manual_m", 0.0))))), 2)
        q_alvo["tem_dps"] = bool(cmd.get("tem_dps", q_alvo.get("tem_dps", True)))
        q_alvo["tem_idr"] = bool(cmd.get("tem_idr", q_alvo.get("tem_idr", True)))
        q_alvo["reserva_pct"] = round(max(0.0, min(100.0, float(cmd.get("reserva_pct", q_alvo.get("reserva_pct", 25.0))))), 1)
        q_alvo["obs"] = str(cmd.get("obs", q_alvo.get("obs", ""))).strip()
        q_alvo["ativo"] = bool(cmd.get("ativo", True))

        if tipo_n == "ENTRADA":
            ce_g = mel._obter_cfg_eletrica(st.session_state.cfg_global)
            sys_n = str(cmd.get("sistema_fornecimento", "")).strip()
            if sys_n:
                ce_g["sistema_fornecimento"] = sys_n
            disj_e = int(cmd.get("disjuntor_entrada_a", ce_g.get("disjuntor_entrada_a", 63)))
            if disj_e >= 20:
                ce_g["disjuntor_entrada_a"] = disj_e

        mel.normalizar_quadro_dict(q_alvo)
        mcirc.normalizar_pontos_eletricos_seguro(dados_atual, st.session_state.cfg_global, mel, cele_mod=_cele_mod)
        st.session_state.versao_editor_quadros += 1
        st.session_state.versao_editor_amb += 1
        _limpar_cache_lotes()
        st.toast(f"⚡ {qid} ({q_alvo['nome']}) atualizado no 3D e na análise NBR 5410!", icon="⚡")
        return True

    if acao == "EDIT_MRM":
        pid = str(cmd.get("id", ""))
        p_alvo = next((p for p in dados_atual.get("marmoraria", []) if p["id"] == pid), None)
        if not p_alvo:
            return False

        amb_sel = str(cmd.get("ambiente_sel", "")).strip()
        novo_nome_amb = str(cmd.get("novo_nome_amb", "")).strip()
        amb_final = amb_sel
        if amb_sel and novo_nome_amb and novo_nome_amb != amb_sel:
            amb_final = _renomear_ambiente_em_todo_projeto(dados_atual, amb_sel, novo_nome_amb)

        p_alvo["nome"] = str(cmd.get("nome", p_alvo.get("nome", pid))).strip() or pid
        p_alvo["pedra"] = str(cmd.get("pedra", p_alvo.get("pedra", "Granito Preto São Gabriel")))
        p_alvo["acabamento_sup"] = str(cmd.get("acabamento_sup", p_alvo.get("acabamento_sup", "Polido")))
        p_alvo["borda"] = str(cmd.get("borda", p_alvo.get("borda", "Meia-Esquadria 45°")))
        p_alvo["comprimento"] = float(cmd.get("comprimento", p_alvo.get("comprimento", 1.50)))
        p_alvo["profundidade"] = float(cmd.get("profundidade", p_alvo.get("profundidade", 0.60)))
        p_alvo["espessura"] = round(max(15, min(100, int(cmd.get("espessura_mm", 20)))) / 1000.0, 4)
        p_alvo["z_topo"] = float(cmd.get("z_topo", p_alvo.get("z_topo", 0.90)))
        p_alvo["alt_saia"] = float(cmd.get("alt_saia", p_alvo.get("alt_saia", 0.0)))
        p_alvo["alt_frontao"] = float(cmd.get("alt_frontao", p_alvo.get("alt_frontao", 0.0)))
        p_alvo["frontao_esq"] = bool(cmd.get("frontao_esq", p_alvo.get("frontao_esq", False)))
        p_alvo["frontao_dir"] = bool(cmd.get("frontao_dir", p_alvo.get("frontao_dir", False)))
        p_alvo["ilharga"] = str(cmd.get("ilharga", p_alvo.get("ilharga", "Sem Ilharga")))
        p_alvo["alt_ilharga"] = float(cmd.get("alt_ilharga", p_alvo.get("alt_ilharga", 0.90)))
        p_alvo["tipo_cuba"] = str(cmd.get("tipo_cuba", p_alvo.get("tipo_cuba", "Sem Cuba")))
        p_alvo["pos_cuba_x"] = float(cmd.get("pos_cuba_x", p_alvo.get("pos_cuba_x", 0.70)))
        p_alvo["tipo_cooktop"] = str(cmd.get("tipo_cooktop", p_alvo.get("tipo_cooktop", "Sem Cooktop")))
        p_alvo["pos_cooktop_x"] = float(cmd.get("pos_cooktop_x", p_alvo.get("pos_cooktop_x", 1.50)))
        p_alvo["ambiente"] = amb_final
        p_alvo["cx"] = float(cmd.get("cx", p_alvo.get("cx", 2.0)))
        p_alvo["cy"] = float(cmd.get("cy", p_alvo.get("cy", 2.0)))
        p_alvo["rotacao_graus"] = float(cmd.get("rotacao_graus", p_alvo.get("rotacao_graus", 0.0)))
        p_alvo["obs_manual"] = str(cmd.get("obs_manual", p_alvo.get("obs_manual", ""))).strip()
        p_alvo["ativo"] = bool(cmd.get("ativo", True))
        mmarm.normalizar_peca_marmoraria(p_alvo)

        st.session_state.versao_editor_marm += 1
        st.session_state.versao_editor_amb += 1
        _limpar_cache_lotes()
        st.toast(f"🪨 {pid} ({p_alvo['nome']} • {p_alvo['pedra']}) atualizada no 3D!", icon="🪨")
        return True

    if acao == "EDIT_ILU":
        iid = str(cmd.get("id", ""))
        il_alvo = next((il for il in dados_atual.get("iluminacao", []) if il["id"] == iid), None)
        if not il_alvo:
            return False

        amb_sel = str(cmd.get("ambiente_sel", "")).strip()
        novo_nome_amb = str(cmd.get("novo_nome_amb", "")).strip()
        amb_final = amb_sel
        if amb_sel and novo_nome_amb and novo_nome_amb != amb_sel:
            amb_final = _renomear_ambiente_em_todo_projeto(dados_atual, amb_sel, novo_nome_amb)

        il_alvo["modelo"] = str(cmd.get("modelo", il_alvo.get("modelo", "Spot Embutido DICROICA 7W")))
        il_alvo["quadro_id"] = str(cmd.get("quadro_id", il_alvo.get("quadro_id", "QDG"))).strip() or "QDG"
        il_alvo["circuito"] = str(cmd.get("circuito", il_alvo.get("circuito", "IL01"))).strip().upper() or "IL01"
        il_alvo["potencia_w"] = float(cmd.get("potencia_w", il_alvo.get("potencia_w", 7.0)))
        il_alvo["fluxo_lm"] = float(cmd.get("fluxo_lm", il_alvo.get("fluxo_lm", 560.0)))
        il_alvo["temp_cor"] = str(cmd.get("temp_cor", il_alvo.get("temp_cor", "3000K (Branco Quente)")))
        il_alvo["tensao"] = str(cmd.get("tensao", il_alvo.get("tensao", "Bivolt")))
        il_alvo["linear"] = bool(cmd.get("linear", il_alvo.get("linear", False)))
        il_alvo["comprimento_m"] = float(cmd.get("comprimento_m", il_alvo.get("comprimento_m", 1.50)))
        il_alvo["qtd_no_ponto"] = int(cmd.get("qtd_no_ponto", il_alvo.get("qtd_no_ponto", 1)))
        il_alvo["ambiente"] = amb_final
        il_alvo["cx"] = float(cmd.get("cx", il_alvo.get("cx", 2.0)))
        il_alvo["cy"] = float(cmd.get("cy", il_alvo.get("cy", 2.0)))
        il_alvo["altura_z"] = float(cmd.get("altura_z", il_alvo.get("altura_z", 2.70)))
        il_alvo["rotacao_graus"] = float(cmd.get("rotacao_graus", il_alvo.get("rotacao_graus", 0.0)))
        il_alvo["obs"] = str(cmd.get("obs", il_alvo.get("obs", ""))).strip()
        il_alvo["ativo"] = bool(cmd.get("ativo", True))
        mgl.normalizar_ponto_iluminacao(il_alvo)
        mcirc.normalizar_pontos_eletricos_seguro(dados_atual, st.session_state.cfg_global, mel, cele_mod=_cele_mod)

        st.session_state.versao_editor_ilum += 1
        st.session_state.versao_editor_amb += 1
        _limpar_cache_lotes()
        st.toast(f"💡 {iid} ({il_alvo['quadro_id']}/{il_alvo['circuito']} • {il_alvo['potencia_w']:.1f}W) atualizado!", icon="💡")
        return True

    if acao == "EDIT_HVC":
        hid = str(cmd.get("id", ""))
        hv_alvo = next((eq for eq in dados_atual.get("hvac", []) if eq["id"] == hid), None)
        if not hv_alvo:
            return False

        amb_sel = str(cmd.get("ambiente_sel", "")).strip()
        novo_nome_amb = str(cmd.get("novo_nome_amb", "")).strip()
        amb_final = amb_sel
        if amb_sel and novo_nome_amb and novo_nome_amb != amb_sel:
            amb_final = _renomear_ambiente_em_todo_projeto(dados_atual, amb_sel, novo_nome_amb)

        tens_v = int(cmd.get("tensao_v", hv_alvo.get("tensao_v", 220)))
        hv_alvo["modelo"] = str(cmd.get("modelo", hv_alvo.get("modelo", "Split Hi-Wall 12.000 BTU/h Inverter")))
        hv_alvo["tipo"] = "condensadora" if cmd.get("tipo") == "condensadora" else "evaporadora"
        hv_alvo["quadro_id"] = str(cmd.get("quadro_id", hv_alvo.get("quadro_id", "QDG"))).strip() or "QDG"
        hv_alvo["circuito"] = str(cmd.get("circuito", hv_alvo.get("circuito", f"AC_{hid}"))).strip().upper() or f"AC_{hid}"
        hv_alvo["btu"] = int(cmd.get("btu", hv_alvo.get("btu", 12000)))
        hv_alvo["potencia_w"] = int(cmd.get("potencia_w", hv_alvo.get("potencia_w", 1080)))
        hv_alvo["tensao_v"] = tens_v
        hv_alvo["tensao"] = f"{tens_v}V"
        hv_alvo["disjuntor_a"] = int(cmd.get("disjuntor_a", hv_alvo.get("disjuntor_a", 16)))
        hv_alvo["ambiente"] = amb_final
        hv_alvo["cx"] = float(cmd.get("cx", hv_alvo.get("cx", 2.0)))
        hv_alvo["cy"] = float(cmd.get("cy", hv_alvo.get("cy", 2.0)))
        hv_alvo["z_inst"] = float(cmd.get("z_inst", hv_alvo.get("z_inst", 2.30)))
        hv_alvo["rotacao_graus"] = float(cmd.get("rotacao_graus", hv_alvo.get("rotacao_graus", 0.0)))
        hv_alvo["dreno_embutido"] = bool(cmd.get("dreno_embutido", hv_alvo.get("dreno_embutido", True)))
        hv_alvo["obs"] = str(cmd.get("obs", hv_alvo.get("obs", ""))).strip()
        hv_alvo["ativo"] = bool(cmd.get("ativo", True))
        mhvac.normalizar_equipamento_hvac(hv_alvo)
        mcirc.normalizar_pontos_eletricos_seguro(dados_atual, st.session_state.cfg_global, mel, cele_mod=_cele_mod)

        st.session_state.versao_editor_hvac += 1
        st.session_state.versao_editor_amb += 1
        _limpar_cache_lotes()
        st.toast(f"❄️ {hid} ({hv_alvo['btu']} BTU/h • {hv_alvo['quadro_id']}/{hv_alvo['circuito']}) atualizado!", icon="❄️")
        return True

    if acao == "EDIT_HDN":
        nid = str(cmd.get("id", ""))
        n_alvo = next((n for n in dados_atual.get("hidro_nos", []) if n["id"] == nid), None)
        if not n_alvo:
            return False
        amb_sel = str(cmd.get("ambiente_sel", "")).strip()
        novo_nome_amb = str(cmd.get("novo_nome_amb", "")).strip()
        amb_final = amb_sel
        if amb_sel and novo_nome_amb and novo_nome_amb != amb_sel:
            amb_final = _renomear_ambiente_em_todo_projeto(dados_atual, amb_sel, novo_nome_amb)
        n_alvo["tipo"] = str(cmd.get("tipo", n_alvo.get("tipo", "COLUNA_AF"))).upper()
        n_alvo["nome"] = str(cmd.get("nome", n_alvo.get("nome", nid))).strip() or nid
        ant_p_n = str(n_alvo.get("pai_id", ""))
        ant_j1_n = str(n_alvo.get("jusante_id", ""))
        ant_j2_n = str(n_alvo.get("jusante_2_id", ""))
        n_alvo["pai_id"] = str(cmd.get("pai_id", n_alvo.get("pai_id", ""))).strip().upper()
        n_alvo["jusante_id"] = str(cmd.get("jusante_id", n_alvo.get("jusante_id", ""))).strip().upper()
        n_alvo["jusante_2_id"] = str(cmd.get("jusante_2_id", n_alvo.get("jusante_2_id", ""))).strip().upper()
        if (n_alvo["pai_id"], n_alvo["jusante_id"], n_alvo["jusante_2_id"]) != (ant_p_n, ant_j1_n, ant_j2_n):
            n_alvo["ligacao_manual"] = True
            mhidro.sincronizar_edicao_links_elemento(
                dados_atual, nid,
                [(n_alvo.get("sistema", "AF"), "origem", ant_p_n, n_alvo["pai_id"]), (n_alvo.get("sistema", "AF"), "destino", ant_j1_n, n_alvo["jusante_id"]), (n_alvo.get("sistema", "AF"), "destino", ant_j2_n, n_alvo["jusante_2_id"])],
            )
        n_alvo["tipo_conexao"] = str(cmd.get("tipo_conexao", n_alvo.get("tipo_conexao", "Joelho 90°"))).strip()
        n_alvo["dn_manual_mm"] = int(cmd.get("dn_manual_mm", n_alvo.get("dn_manual_mm", 0)) or 0)
        n_alvo["ambiente"] = amb_final
        n_alvo["cx"] = float(cmd.get("cx", n_alvo.get("cx", 2.0)))
        n_alvo["cy"] = float(cmd.get("cy", n_alvo.get("cy", 2.0)))
        n_alvo["z_inst"] = float(cmd.get("z_inst", n_alvo.get("z_inst", 0.0)))
        n_alvo["rotacao_graus"] = float(cmd.get("rotacao_graus", n_alvo.get("rotacao_graus", 0.0)))
        n_alvo["volume_l"] = int(cmd.get("volume_l", n_alvo.get("volume_l", 0)) or 0)
        n_alvo["obs"] = str(cmd.get("obs", n_alvo.get("obs", ""))).strip()
        n_alvo["ativo"] = bool(cmd.get("ativo", True))
        mhidro.normalizar_no_hidro(n_alvo)
        st.session_state.versao_editor_hidro += 1
        st.session_state.versao_editor_amb += 1
        _limpar_cache_lotes()
        st.toast(f"💧 Nó {nid} ({n_alvo['nome']}) atualizado no 3D e na Hidráulica!", icon="💧")
        return True

    if acao == "EDIT_HDP":
        pid = str(cmd.get("id", ""))
        p_alvo = next((p for p in dados_atual.get("hidro_pontos", []) if p["id"] == pid), None)
        if not p_alvo:
            return False
        amb_sel = str(cmd.get("ambiente_sel", "")).strip()
        novo_nome_amb = str(cmd.get("novo_nome_amb", "")).strip()
        amb_final = amb_sel
        if amb_sel and novo_nome_amb and novo_nome_amb != amb_sel:
            amb_final = _renomear_ambiente_em_todo_projeto(dados_atual, amb_sel, novo_nome_amb)
        p_alvo["peca"] = str(cmd.get("peca", p_alvo.get("peca", "Lavatório / Cuba de Banheiro")))
        p_alvo["usa_af"] = bool(cmd.get("usa_af", p_alvo.get("usa_af", True)))
        p_alvo["usa_aq"] = bool(cmd.get("usa_aq", p_alvo.get("usa_aq", False)))
        p_alvo["usa_esg"] = bool(cmd.get("usa_esg", p_alvo.get("usa_esg", True)))
        p_alvo["usa_ap"] = bool(cmd.get("usa_ap", p_alvo.get("usa_ap", False)))
        ant_lks_p = (str(p_alvo.get("coluna_af", "")), str(p_alvo.get("coluna_aq", "")), str(p_alvo.get("destino_esg", "")), str(p_alvo.get("destino_ap", "")))
        p_alvo["coluna_af"] = str(cmd.get("coluna_af", p_alvo.get("coluna_af", ""))).strip().upper()
        p_alvo["coluna_aq"] = str(cmd.get("coluna_aq", p_alvo.get("coluna_aq", ""))).strip().upper()
        p_alvo["destino_esg"] = str(cmd.get("destino_esg", p_alvo.get("destino_esg", ""))).strip().upper()
        p_alvo["destino_ap"] = str(cmd.get("destino_ap", p_alvo.get("destino_ap", ""))).strip().upper()
        nov_lks_p = (p_alvo["coluna_af"], p_alvo["coluna_aq"], p_alvo["destino_esg"], p_alvo["destino_ap"])
        if nov_lks_p != ant_lks_p:
            p_alvo["ligacao_manual"] = True
            mhidro.sincronizar_edicao_links_elemento(
                dados_atual, pid,
                [("AF", "origem", ant_lks_p[0], nov_lks_p[0]), ("AQ", "origem", ant_lks_p[1], nov_lks_p[1]), ("ESG", "destino", ant_lks_p[2], nov_lks_p[2]), ("AP", "destino", ant_lks_p[3], nov_lks_p[3])],
            )
        p_alvo["tipo_conexao_af"] = str(cmd.get("tipo_conexao_af", p_alvo.get("tipo_conexao_af", "Joelho 90° c/ Bucha Latão"))).strip()
        p_alvo["tipo_conexao_aq"] = str(cmd.get("tipo_conexao_aq", p_alvo.get("tipo_conexao_aq", "Joelho 90° c/ Bucha Latão"))).strip()
        p_alvo["tipo_conexao_esg"] = str(cmd.get("tipo_conexao_esg", p_alvo.get("tipo_conexao_esg", "Joelho 45°"))).strip()
        p_alvo["dn_af_manual_mm"] = int(cmd.get("dn_af_manual_mm", p_alvo.get("dn_af_manual_mm", 0)) or 0)
        p_alvo["dn_aq_manual_mm"] = int(cmd.get("dn_aq_manual_mm", p_alvo.get("dn_aq_manual_mm", 0)) or 0)
        p_alvo["dn_esg_manual_mm"] = int(cmd.get("dn_esg_manual_mm", p_alvo.get("dn_esg_manual_mm", 0)) or 0)
        p_alvo["ambiente"] = amb_final
        p_alvo["cx"] = float(cmd.get("cx", p_alvo.get("cx", 2.0)))
        p_alvo["cy"] = float(cmd.get("cy", p_alvo.get("cy", 2.0)))
        p_alvo["altura_m"] = float(cmd.get("altura_m", p_alvo.get("altura_m", 0.60)))
        p_alvo["rotacao_graus"] = float(cmd.get("rotacao_graus", p_alvo.get("rotacao_graus", 0.0)))
        p_alvo["obs"] = str(cmd.get("obs", p_alvo.get("obs", ""))).strip()
        p_alvo["ativo"] = bool(cmd.get("ativo", True))
        mhidro.normalizar_ponto_hidro(p_alvo)
        st.session_state.versao_editor_hidro += 1
        st.session_state.versao_editor_amb += 1
        _limpar_cache_lotes()
        st.toast(f"🚿 Ponto {pid} ({p_alvo['peca']}) atualizado no 3D e na Hidráulica!", icon="🚿")
        return True

    if acao == "CONVERT_HDP_TO_HDN":
        pid = str(cmd.get("id", ""))
        ok_cv, msg_cv, _ = mhidro.converter_ponto_para_no(
            dados_atual,
            st.session_state.cfg_global,
            pid,
            novo_tipo_no=str(cmd.get("novo_tipo_no", "CONEXAO_ESG")),
            tipo_conexao=str(cmd.get("tipo_conexao", "")),
            dn_manual_mm=int(cmd.get("dn_manual_mm", 0) or 0),
        )
        if ok_cv:
            st.session_state.versao_editor_hidro += 1
            _limpar_cache_lotes()
            st.toast(msg_cv, icon="🔄")
            return True
        return False

    if acao == "CONVERT_HDN_TO_HDP":
        nid = str(cmd.get("id", ""))
        ok_cv, msg_cv, _ = mhidro.converter_no_para_ponto(
            dados_atual,
            st.session_state.cfg_global,
            nid,
            nova_peca=str(cmd.get("nova_peca", "Ralo Seco / Ralo Linear (Box)")),
        )
        if ok_cv:
            st.session_state.versao_editor_hidro += 1
            _limpar_cache_lotes()
            st.toast(msg_cv, icon="🔄")
            return True
        return False

    if acao == "CHAIN_HIDRO":
        pares_raw = cmd.get("pares") or []
        pares_ok = [(str(pr[0]), str(pr[1])) for pr in pares_raw if isinstance(pr, (list, tuple)) and len(pr) >= 2]
        ok_ch, msg_ch = mhidro.aplicar_sequencia_ligacoes_hidro(
            dados_atual,
            st.session_state.cfg_global,
            pares_ok,
            rede=str(cmd.get("rede", "ESG")),
            dn_mm=int(cmd.get("dn_mm", 0) or 0),
        )
        if ok_ch:
            st.session_state.versao_editor_hidro += 1
            _limpar_cache_lotes()
            st.toast(msg_ch, icon="🔗")
            return True
        return False

    return False


def _inspecionar_dxf_fallback_rapido(conteudo: bytes) -> dict:
    """
    Fallback resiliente para DXFs muito grandes (20MB+) ou com entidades fora do padrão:
    extrai layers da seção TABLES / ENTITIES diretamente sem depender de parse estrito,
    usando ezdxf.recover como segunda tentativa antes do scanner textual.
    """
    layers_set: set[str] = set()
    # Tentativa 1: ezdxf.recover (aceita DXFs corrompidos/exportados de outros CADs)
    try:
        import ezdxf
        from ezdxf import recover
        with tempfile.NamedTemporaryFile(suffix=".dxf", delete=False) as tf:
            tf.write(conteudo)
            tmp_path = tf.name
        try:
            doc, _ = recover.readfile(tmp_path)
            for ly in doc.layers:
                nome_l = str(getattr(ly.dxf, "name", "") or "").strip()
                if nome_l:
                    layers_set.add(nome_l)
            for ent in doc.modelspace():
                nome_l = str(getattr(ent.dxf, "layer", "") or "").strip()
                if nome_l:
                    layers_set.add(nome_l)
        finally:
            try:
                os.remove(tmp_path)
            except Exception:
                pass
    except Exception:
        pass

    # Tentativa 2: scanner textual rápido para código de grupo 8 (Layer) em DXF ASCII
    if not layers_set:
        try:
            txt = conteudo.decode("utf-8", errors="ignore")
            linhas = txt.splitlines()
            n_l = len(linhas)
            for idx_l in range(0, n_l - 1, 2):
                if linhas[idx_l].strip() == "8":
                    cand = linhas[idx_l + 1].strip()
                    if cand and len(cand) <= 64 and not cand.startswith("$"):
                        layers_set.add(cand)
        except Exception:
            pass

    layers_ord = sorted(layers_set, key=lambda s: s.upper())
    sug = {k: [] for k in ("paredes", "portas", "janelas", "soleiras", "telhados", "pilares", "vigas", "eletrica", "textos")}
    for ly in layers_ord:
        ln = mdxf.normalizar_texto(ly)
        if any(k in ln for k in ("PARED", "ALVEN", "WALL")) and not any(ex in ln for ex in ("COTA", "TEXT", "HACH")):
            sug["paredes"].append(ly)
        elif any(k in ln for k in ("PORTA", "DOOR")):
            sug["portas"].append(ly)
        elif any(k in ln for k in ("JANEL", "WIND", "ESQUAD")):
            sug["janelas"].append(ly)
        elif any(k in ln for k in ("SOLEIR", "DIVIS")):
            sug["soleiras"].append(ly)
        elif any(k in ln for k in ("TELH", "COBERT", "ROOF")):
            sug["telhados"].append(ly)
        elif any(k in ln for k in ("PILAR", "COLUN")):
            sug["pilares"].append(ly)
        elif "VIGA" in ln:
            sug["vigas"].append(ly)
        elif any(k in ln for k in ("ELETR", "TOMAD", "INTERR")):
            sug["eletrica"].append(ly)
        elif any(k in ln for k in ("TEXT", "AMBIENT", "NOME", "TXT")):
            sug["textos"].append(ly)

    return {"layers": layers_ord, "sugestoes": sug}


def _preparar_dxf_para_processamento(dxf_bytes: bytes, mapa_layers: dict) -> bytes:
    """Recorta o DXF somente para as layers mapeadas + blocos referenciados antes de chamar ezdxf."""
    if mdxf_opt is None:
        return dxf_bytes
    ent_cfg = st.session_state.cfg_global.get("entrada_dxf", {})
    if not bool(ent_cfg.get("filtrar_layers_no_sync", True)):
        return dxf_bytes
    try:
        filtrado, st_f = mdxf_opt.filtrar_dxf_para_layers_mapeadas(dxf_bytes, mapa_layers, incluir_layer_zero=True)
        st.session_state["stats_filtro_sync_dxf"] = st_f
        return filtrado or dxf_bytes
    except Exception:
        return dxf_bytes


def _carregar_bytes_dxf(conteudo: bytes, forcar: bool = False):
    """
    Carrega, otimiza (removendo vegetação/veículos/hachuras/blocos pesados) e inspeciona o DXF
    em streaming puro Python — sem travar o Streamlit Cloud em arquivos de 20–100 MB.
    """
    if not conteudo:
        return
    ent_cfg = st.session_state.cfg_global.get("entrada_dxf", {})
    usar_otim = (mdxf_opt is not None) and bool(ent_cfg.get("otimizar_dxf", True))
    max_ent_blk = int(ent_cfg.get("max_entidades_bloco", 400))
    h_raw = hashlib.md5(conteudo).hexdigest()[:10]
    chave_cfg = f"{h_raw}_{int(usar_otim)}_{max_ent_blk}"

    if forcar or chave_cfg != st.session_state.dxf_hash or not st.session_state.get("inspecao"):
        st.session_state.dxf_hash = chave_cfg
        st.session_state["erro_leitura_dxf"] = ""
        st.session_state["stats_otim_dxf"] = None
        tam_mb = len(conteudo) / (1024.0 * 1024.0)
        msg_spin = f"Otimizando e inspecionando DXF ({tam_mb:.1f} MB)..." if usar_otim else f"Lendo e inspecionando DXF ({tam_mb:.1f} MB)..."

        with st.spinner(msg_spin):
            insp_res = None
            err_msg = ""
            bytes_finais = conteudo

            # Caminho 1 (Ultra-rápido em Python puro — não chama ezdxf no arquivo bruto!)
            if usar_otim and mdxf_opt is not None and not mdxf_opt.eh_dxf_binario(conteudo):
                try:
                    res_opt = mdxf_opt.otimizar_e_inspecionar_dxf(
                        conteudo,
                        ignorar_vegetacao_pesados=True,
                        max_entidades_bloco=max_ent_blk,
                        remover_hachuras=True,
                    )
                    if res_opt.get("inspecao") and res_opt["inspecao"].get("layers"):
                        bytes_finais = res_opt["dxf_bytes"]
                        insp_res = res_opt["inspecao"]
                        st.session_state["stats_otim_dxf"] = res_opt.get("stats")
                except Exception as exc_opt:
                    err_msg = f"Otimizador: {type(exc_opt).__name__}: {exc_opt}"

            # Caminho 2 (Fallback padrão ou DXF binário ou otimização desligada)
            if not insp_res or not insp_res.get("layers"):
                try:
                    insp_res = mdxf.inspecionar_dxf(bytes_finais)
                except Exception as exc:
                    err_msg = f"{err_msg} | {type(exc).__name__}: {exc}".strip(" |")

            if not insp_res or not insp_res.get("layers"):
                try:
                    insp_fb = _inspecionar_dxf_fallback_rapido(bytes_finais)
                    if insp_fb.get("layers"):
                        insp_res = insp_fb
                        if err_msg:
                            st.session_state["erro_leitura_dxf"] = (
                                f"DXF lido em modo de recuperação ({len(insp_fb['layers'])} layers). Aviso: {err_msg}"
                            )
                except Exception as exc2:
                    err_msg = f"{err_msg} | Fallback: {type(exc2).__name__}: {exc2}".strip(" |")

            st.session_state["dxf_bytes_raw"] = conteudo
            st.session_state.dxf_bytes = bytes_finais
            if insp_res and insp_res.get("layers"):
                st.session_state.inspecao = insp_res
                st.session_state.versao_widgets_dxf += 1
            else:
                st.session_state.inspecao = None
                st.session_state["erro_leitura_dxf"] = (
                    f"Não foi possível extrair layers deste DXF ({tam_mb:.1f} MB). "
                    + (f"Detalhe: {err_msg}. " if err_msg else "")
                    + "Salve em DXF ASCII (AutoCAD 2010/2018 DXF) e rode PURGE se necessário."
                )


def _defaults_layer_com_memoria(chave: str, layers_disp: list[str], sugestoes: dict, mapa_salvo: dict) -> list[str]:
    if chave in mapa_salvo:
        return [ly for ly in mapa_salvo.get(chave, []) if ly in layers_disp]
    if chave == "telhados":
        if "telhado" in mapa_salvo:
            return [ly for ly in mapa_salvo.get("telhado", []) if ly in layers_disp]
        return _sugerir_layers_telhado(layers_disp, sugestoes)
    if chave == "laje_piso":
        return mlaj.sugerir_layers_laje(layers_disp, tipo="piso")
    if chave == "laje_sup":
        return mlaj.sugerir_layers_laje(layers_disp, tipo="sup")
    if chave == "quadros_eletricos":
        return mel.sugerir_layers_quadros_eletricos(layers_disp)
    if chave == "hidraulica":
        return mhidro.sugerir_layers_hidraulica(layers_disp)
    if chave == "iluminacao":
        return mrcp.sugerir_layers_iluminacao(layers_disp)
    sug_cat = sugestoes.get(chave, [])
    if chave == "paredes" and not sug_cat:
        return layers_disp[:1]
    return sug_cat


# ==============================================================================
# SIDEBAR: NEON / JSON + UPLOAD DXF + SMART SYNC + LAYER DE TELHADOS
# ==============================================================================
with st.sidebar:
    st.title("🏛️ Gerador BIM & Vistas")
    wlp.carregar_perfil_global_neon_uma_vez(st.session_state, st.session_state.cfg_global, db, ecfg)
    wlp.renderizar_sidebar_white_label_persistente(st, st.session_state.cfg_global, db, ecfg, pproj)

    placeholder_autosave_st = None
    placeholder_dl_json = None
    with st.expander("💾 Projeto (Neon DB / Auto-Save / .bim.json)", expanded=False):
        if db.db_disponivel():
            st.success("Neon PostgreSQL conectado.")
            st.session_state["nome_projeto_neon"] = st.text_input(
                "Nome do Projeto no Neon",
                value=str(st.session_state.get("nome_projeto_neon") or "Residencial_Executivo"),
                key="txt_nome_proj_neon_sb",
            )
            st.session_state["autosave_neon_ativo"] = st.toggle(
                "🔄 Auto-Save automático no Neon a cada ajuste",
                value=bool(st.session_state.get("autosave_neon_ativo", True)),
                key="tog_autosave_neon_sb",
            )
            placeholder_autosave_st = st.empty()
            if st.session_state.get("_autosave_status"):
                placeholder_autosave_st.caption(st.session_state["_autosave_status"])

            c_s1, c_s2 = st.columns(2)
            if c_s1.button("💾 Salvar Agora", use_container_width=True, disabled=st.session_state.dados_planta is None):
                payload = pproj.montar_payload_projeto_completo(st.session_state)
                res_p = pproj.resumir_persistencia_projeto(payload)
                try:
                    ok, msg = db.salvar_projeto_neon(st.session_state["nome_projeto_neon"], payload)
                except Exception as exc_sv:
                    ok, msg = False, f"Erro ao gravar no Neon: {type(exc_sv).__name__}: {exc_sv}"
                if ok:
                    st.session_state["_autosave_erro_neon"] = ""
                    st.session_state["_autosave_hash_salvo"] = pproj.hash_payload_projeto(payload)
                    st.session_state["_autosave_json_bytes"] = pproj.serializar_payload_json_bytes(payload)
                    det_sv = (
                        f" ({res_p['luminarias']} lum., {res_p['lum_vinculadas']} ligadas, "
                        f"{res_p['caixas_interruptor']} caixas int., {res_p['teclas_configuradas']} teclas indiv.)"
                    )
                    st.toast(f"{msg}{det_sv}", icon="✅")
                    st.success(f"{msg}{det_sv}")
                else:
                    st.session_state["_autosave_erro_neon"] = str(msg)
                    st.toast(msg, icon="🔴")
                    st.error(msg)

            projs = [p for p in (db.listar_projetos_neon() or []) if str(p.get('nome', '')) != wlp.CHAVE_PERFIL_NEON]
            if projs:
                nomes_p = [p["nome"] for p in projs]
                idx_p = nomes_p.index(st.session_state["nome_projeto_neon"]) if st.session_state["nome_projeto_neon"] in nomes_p else 0
                escolhido = st.selectbox("Projetos salvos", nomes_p, index=idx_p, key="sel_proj_neon_sb")
                if c_s2.button("📂 Carregar Neon", use_container_width=True):
                    carregado = db.carregar_projeto_neon(escolhido)
                    if carregado:
                        pproj.aplicar_payload_projeto_completo(
                            st.session_state,
                            carregado,
                            _garantir_estrutura_cfg,
                            _limpar_cache_lotes,
                            nome_projeto_neon=escolhido,
                        )
                        wlp.sincronizar_escritorio_para_carimbo(st.session_state.cfg_global, ecfg_mod=ecfg)
                        st.session_state["wl_widget_ver"] = int(st.session_state.get("wl_widget_ver", 0)) + 1
                        st.rerun()
        else:
            st.info("Configure `DATABASE_URL` nos Secrets para ativar o Neon PostgreSQL.")
            placeholder_autosave_st = st.empty()
            if st.session_state.get("_autosave_status"):
                placeholder_autosave_st.caption(st.session_state["_autosave_status"])

        placeholder_dl_json = st.empty()
        if st.session_state.dados_planta is not None:
            _bytes_dl_ini = st.session_state.get("_autosave_json_bytes") or pproj.serializar_payload_json_bytes(
                pproj.montar_payload_projeto_completo(st.session_state)
            )
            _nome_dl_ini = _nome_seguro_arquivo(st.session_state.get("nome_projeto_neon") or "projeto_vistas")
            placeholder_dl_json.download_button(
                "⬇️ Baixar Backup Completo (.bim.json)",
                data=_bytes_dl_ini,
                file_name=f"{_nome_dl_ini}.bim.json",
                mime="application/json",
                use_container_width=True,
                key="dl_bim_json_sb_ini",
            )

        up_json = st.file_uploader("Abrir Projeto (.bim.json)", type=["json"], key="up_json_proj")
        if up_json and st.button("📂 Carregar JSON", use_container_width=True):
            pacote = json.loads(up_json.getvalue().decode("utf-8"))
            pproj.aplicar_payload_projeto_completo(
                st.session_state,
                pacote,
                _garantir_estrutura_cfg,
                _limpar_cache_lotes,
            )
            wlp.sincronizar_escritorio_para_carimbo(st.session_state.cfg_global, ecfg_mod=ecfg)
            st.session_state["wl_widget_ver"] = int(st.session_state.get("wl_widget_ver", 0)) + 1
            st.rerun()

    st.divider()
    st.subheader("📐 Planta Baixa AutoCAD (.DXF)")
    ent_opt_cfg = st.session_state.cfg_global["entrada_dxf"]
    with st.expander("⚡ Otimização DXF (Vegetação / Blocos Pesados)", expanded=False):
        if mdxf_opt is None:
            st.info(
                "Modo padrão ativo (fallback seguro): `motores/motor_dxf_otimizador.py` não foi encontrado. "
                "A leitura e a sincronização continuam funcionando normalmente pelo `motor_dxf.py`."
            )
        ent_opt_cfg["otimizar_dxf"] = st.checkbox(
            "Ignorar vegetação, carros, hachuras e blocos pesados automaticamente",
            value=bool(ent_opt_cfg.get("otimizar_dxf", True)),
            disabled=(mdxf_opt is None),
            key="chk_otim_dxf_auto",
        )
        ent_opt_cfg["max_entidades_bloco"] = st.number_input(
            "Ignorar blocos não-técnicos acima de N entidades (0 = só por nome)",
            min_value=0,
            max_value=5000,
            value=int(ent_opt_cfg.get("max_entidades_bloco", 400)),
            step=50,
            disabled=(mdxf_opt is None),
            key="num_max_ent_blk",
        )
        ent_opt_cfg["filtrar_layers_no_sync"] = st.checkbox(
            "Filtrar somente layers mapeadas ao Processar / Sincronizar (muito mais rápido)",
            value=bool(ent_opt_cfg.get("filtrar_layers_no_sync", True)),
            disabled=(mdxf_opt is None),
            key="chk_filtrar_layers_sync",
        )

    up_dxf = st.file_uploader("Upload / Atualizar arquivo .dxf", type=["dxf"], key="up_dxf_planta")
    if up_dxf is not None:
        raw_dxf = up_dxf.getvalue()
        if raw_dxf:
            _carregar_bytes_dxf(raw_dxf)
            if not st.session_state.inspecao:
                if st.button("🔍 Tentar Ler / Inspecionar DXF Novamente", use_container_width=True, key="btn_retry_insp_dxf"):
                    _carregar_bytes_dxf(raw_dxf, forcar=True)
                    st.rerun()

    st_ot = st.session_state.get("stats_otim_dxf")
    if st_ot and st.session_state.inspecao:
        st.success(
            f"⚡ DXF otimizado: **{st_ot['mb_antes']:.1f} MB → {st_ot['mb_depois']:.2f} MB** "
            f"(-{st_ot['reducao_pct']:.1f}%) em {st_ot['tempo_s']:.2f}s • "
            f"{st_ot['blocos_limpos']} bloco(s) pesado(s) e {st_ot['hachuras_removidas']} hachura(s) ignorados."
        )
        if st_ot.get("blocos_limpos_nomes"):
            with st.expander(f"Ver blocos ignorados ({st_ot['blocos_limpos']})", expanded=False):
                st.caption(", ".join(st_ot["blocos_limpos_nomes"]))

    if st.session_state.get("erro_leitura_dxf"):
        if st.session_state.inspecao:
            st.warning(st.session_state["erro_leitura_dxf"])
        else:
            st.error(st.session_state["erro_leitura_dxf"])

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
        l_laje_piso = st.multiselect(
            "Laje de Piso (Polilinhas Fechadas - Opcional)",
            layers_disp,
            default=_defaults_layer_com_memoria("laje_piso", layers_disp, sug, mapa_salvo),
            key=f"ms_lpiso_{vw}",
        )
        l_laje_sup = st.multiselect(
            "Laje Superior (Polilinhas Fechadas - Opcional)",
            layers_disp,
            default=_defaults_layer_com_memoria("laje_sup", layers_disp, sug, mapa_salvo),
            key=f"ms_lsup_{vw}",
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
        l_quadros_ele = st.multiselect(
            "Quadros de Luz / Disj. Entrada (QDG, QDS - Opcional)",
            layers_disp,
            default=_defaults_layer_com_memoria("quadros_eletricos", layers_disp, sug, mapa_salvo),
            key=f"ms_qele_{vw}",
        )
        l_hidraulica = st.multiselect(
            "Blocos Hidrossanitários (AF/AQ/ESG/AP - Opcional)",
            layers_disp,
            default=_defaults_layer_com_memoria("hidraulica", layers_disp, sug, mapa_salvo),
            key=f"ms_hidro_{vw}",
        )
        l_iluminacao = st.multiselect(
            "Luminárias / Iluminação (Blocos / Pontos - Opcional)",
            layers_disp,
            default=_defaults_layer_com_memoria("iluminacao", layers_disp, sug, mapa_salvo),
            key=f"ms_ilum_{vw}",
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
            "laje_piso": l_laje_piso,
            "laje_sup": l_laje_sup,
            "pilares": l_pilares,
            "vigas": l_vigas,
            "eletrica": l_eletrica,
            "quadros_eletricos": l_quadros_ele,
            "hidraulica": l_hidraulica,
            "iluminacao": l_iluminacao,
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

                with st.spinner("Filtrando layers mapeadas e sincronizando DXF..."):
                    dxf_proc = _preparar_dxf_para_processamento(st.session_state.dxf_bytes, mapa_atual)
                    dados_novos = _chamar_processar_planta_dxf(
                        dxf_proc,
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
                    lp_ext, ls_ext = mlaj.extrair_lajes_do_dxf(dxf_proc, l_laje_piso, l_laje_sup, escala=escala)
                    dados_sync["lajes_piso"] = lp_ext
                    dados_sync["lajes_sup"] = ls_ext
                    qds_ext = mel.extrair_quadros_dxf(dxf_proc, l_quadros_ele, escala=escala, ambientes=dados_sync.get("ambientes", []))
                    if qds_ext:
                        dados_sync["quadros_eletricos"] = qds_ext
                    nos_h_ext, pts_h_ext = mhidro.extrair_hidraulica_completa_dxf(st.session_state.dxf_bytes, l_hidraulica, cfg_global=st.session_state.cfg_global, escala=escala, ambientes=dados_sync.get("ambientes", []))
                    ilum_ext_dxf = mrcp.extrair_iluminacao_dxf(st.session_state.get("dxf_bytes_raw") or dxf_proc, l_iluminacao, escala=escala, ambientes=dados_sync.get("ambientes", []), cfg_global=st.session_state.cfg_global, mdxf_mod=mdxf)
                    if ilum_ext_dxf:
                        mrcp.mesclar_iluminacao_extraida_no_projeto(dados_sync, ilum_ext_dxf)
                if nos_h_ext or pts_h_ext:
                    mhidro.mesclar_hidraulica_extraida_no_projeto(dados_sync, st.session_state.cfg_global, nos_h_ext, pts_h_ext)
                ui_pav.aplicar_dxf_no_pavimento_ativo(st.session_state.dados_planta, dados_sync, st.session_state.cfg_global, preservar_moveis=True)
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
                with st.spinner("Filtrando layers mapeadas e re-lendo DXF..."):
                    dxf_proc = _preparar_dxf_para_processamento(st.session_state.dxf_bytes, mapa_atual)
                    dados_zero = _chamar_processar_planta_dxf(
                        dxf_proc,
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
                    lp_ext, ls_ext = mlaj.extrair_lajes_do_dxf(dxf_proc, l_laje_piso, l_laje_sup, escala=escala)
                    dados_zero["lajes_piso"] = lp_ext
                    dados_zero["lajes_sup"] = ls_ext
                    qds_ext = mel.extrair_quadros_dxf(dxf_proc, l_quadros_ele, escala=escala, ambientes=dados_zero.get("ambientes", []))
                    if qds_ext:
                        dados_zero["quadros_eletricos"] = qds_ext
                    nos_h_ext, pts_h_ext = mhidro.extrair_hidraulica_completa_dxf(st.session_state.dxf_bytes, l_hidraulica, cfg_global=st.session_state.cfg_global, escala=escala, ambientes=dados_zero.get("ambientes", []))
                    ilum_ext_dxf = mrcp.extrair_iluminacao_dxf(st.session_state.get("dxf_bytes_raw") or dxf_proc, l_iluminacao, escala=escala, ambientes=dados_zero.get("ambientes", []), cfg_global=st.session_state.cfg_global, mdxf_mod=mdxf)
                    if ilum_ext_dxf:
                        mrcp.mesclar_iluminacao_extraida_no_projeto(dados_zero, ilum_ext_dxf)
                if nos_h_ext or pts_h_ext:
                    mhidro.mesclar_hidraulica_extraida_no_projeto(dados_zero, st.session_state.cfg_global, nos_h_ext, pts_h_ext)
                ui_pav.aplicar_dxf_no_pavimento_ativo(st.session_state.dados_planta, dados_zero, st.session_state.cfg_global, preservar_moveis=False)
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
                with st.spinner("Filtrando layers mapeadas e processando DXF..."):
                    dxf_proc = _preparar_dxf_para_processamento(st.session_state.dxf_bytes, mapa_atual)
                    st.session_state.dados_planta = _chamar_processar_planta_dxf(
                        dxf_proc,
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
                    lp_ext, ls_ext = mlaj.extrair_lajes_do_dxf(dxf_proc, l_laje_piso, l_laje_sup, escala=escala)
                    st.session_state.dados_planta["lajes_piso"] = lp_ext
                    st.session_state.dados_planta["lajes_sup"] = ls_ext
                    qds_ext = mel.extrair_quadros_dxf(dxf_proc, l_quadros_ele, escala=escala, ambientes=st.session_state.dados_planta.get("ambientes", []))
                    if qds_ext:
                        st.session_state.dados_planta["quadros_eletricos"] = qds_ext
                    nos_h_ext, pts_h_ext = mhidro.extrair_hidraulica_completa_dxf(st.session_state.dxf_bytes, l_hidraulica, cfg_global=st.session_state.cfg_global, escala=escala, ambientes=st.session_state.dados_planta.get("ambientes", []))
                    ilum_ext_dxf = mrcp.extrair_iluminacao_dxf(st.session_state.get("dxf_bytes_raw") or dxf_proc, l_iluminacao, escala=escala, ambientes=st.session_state.dados_planta.get("ambientes", []), cfg_global=st.session_state.cfg_global, mdxf_mod=mdxf)
                    if ilum_ext_dxf:
                        mrcp.mesclar_iluminacao_extraida_no_projeto(st.session_state.dados_planta, ilum_ext_dxf)
                if nos_h_ext or pts_h_ext:
                    mhidro.mesclar_hidraulica_extraida_no_projeto(st.session_state.dados_planta, st.session_state.cfg_global, nos_h_ext, pts_h_ext)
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
    al_pad_i = 0.07 if e_chk.get("tipo") == "Porta" else 0.05
    e_chk.setdefault("alizar_int_larg", al_pad_i)
    e_chk.setdefault("alizar_int_esp", 0.015)
    e_chk.setdefault("alizar_ext_larg", al_pad_i)
    e_chk.setdefault("alizar_ext_esp", 0.015)
    mesq.normalizar_esquadria_campos(e_chk)
for el_chk in dados.get("eletrica", []):
    el_chk.setdefault("ativa", True)
for a_chk in dados.get("ambientes", []):
    if "tem_gesso" not in a_chk:
        nome_u = mdxf.normalizar_texto(a_chk.get("nome", ""))
        a_chk["tem_gesso"] = not any(k in nome_u for k in ["VARAND", "SACAD", "GARAG", "QUINTAL", "EXTER"])
_garantir_telhados_estrutura(dados, cfg)
dados.setdefault("moveis", [])
dados.setdefault("integracoes_fisicas", [])
for i_mv, mv_chk in enumerate(dados["moveis"], start=1):
    mmov.normalizar_movel_dict(mv_chk, idx=i_mv)
pschema.garantir_estrutura_projeto(dados, cfg)
mcirc.normalizar_pontos_eletricos_seguro(dados, cfg, mel, cele_mod=_cele_mod)
morient.orientar_eletrica_e_quadros_para_ambiente(dados, forcar=False)
mrcp.normalizar_campos_rcp_iluminacao(dados)

# Aplica imediatamente qualquer edição enviada pelo clique 3D ou plantas 2D interativas
if _processar_comando_edicao_3d(dados):
    pproj.executar_autosave_pos_edicao(st.session_state, db)
    st.rerun()

ok_mov_2d, msg_mov_2d = mp2d.processar_comando_planta_moveis_2d(
    dados,
    reassociar_fn=mdxf.reassociar_elementos_aos_ambientes,
)
if ok_mov_2d:
    _limpar_cache_lotes()
    st.toast(msg_mov_2d, icon="📐")
    st.rerun()

ok_inf_2d, msg_inf_2d = mpi2d.processar_comando_planta_infra_2d(dados)
if ok_inf_2d:
    _limpar_cache_lotes()
    st.toast(msg_inf_2d, icon="💡")
    st.rerun()

ok_hum_2d, msg_hum_2d, ult_hum = mhum.processar_comando_humanizacao_2d(
    dados,
    st.session_state.get("bridge_hum_2d_input", ""),
    st.session_state.get("ultimo_cmd_hum_proc", ""),
)
if ult_hum != st.session_state.get("ultimo_cmd_hum_proc", ""):
    st.session_state.ultimo_cmd_hum_proc = ult_hum
if ok_hum_2d:
    st.session_state.versao_editor_hum += 1
    _limpar_cache_lotes()
    pproj.executar_autosave_pos_edicao(st.session_state, db)
    st.toast(msg_hum_2d, icon="🛋️")
    st.rerun()

ok_rcp_2d, msg_rcp_2d, ult_rcp = mrcp.processar_comando_rcp_2d(
    dados,
    st.session_state.get("bridge_rcp_2d_input", ""),
    st.session_state.get("ultimo_cmd_rcp_proc", ""),
    cfg_global=cfg,
)
if ult_rcp != st.session_state.get("ultimo_cmd_rcp_proc", ""):
    st.session_state.ultimo_cmd_rcp_proc = ult_rcp
if ok_rcp_2d:
    st.session_state.versao_editor_ilum += 1
    st.session_state.versao_editor_ele += 1
    _limpar_cache_lotes()
    pproj.executar_autosave_pos_edicao(st.session_state, db)
    st.toast(msg_rcp_2d, icon="💡")
    st.rerun()

ok_cftv_2d, msg_cftv_2d, ult_cftv = mcftv.processar_comando_cftv_2d(
    dados,
    cfg,
    st.session_state.get("bridge_cftv_2d_input", ""),
    st.session_state.get("ultimo_cmd_cftv_proc", ""),
)
if ult_cftv != st.session_state.get("ultimo_cmd_cftv_proc", ""):
    st.session_state.ultimo_cmd_cftv_proc = ult_cftv
if ok_cftv_2d:
    st.session_state.versao_editor_cftv += 1
    st.session_state.versao_editor_ele += 1
    _limpar_cache_lotes()
    pproj.executar_autosave_pos_edicao(st.session_state, db)
    st.toast(msg_cftv_2d, icon="📹")
    st.rerun()

ok_diag_2d, msg_diag_2d, ult_diag = mdiag.processar_comando_diagramacao_2d(
    dados,
    st.session_state.get("bridge_diag_2d_input", ""),
    st.session_state.get("ultimo_cmd_diag_proc", ""),
)
if ult_diag != st.session_state.get("ultimo_cmd_diag_proc", ""):
    st.session_state.ultimo_cmd_diag_proc = ult_diag
if ok_diag_2d:
    _limpar_cache_lotes()
    pproj.executar_autosave_pos_edicao(st.session_state, db)
    st.toast(msg_diag_2d, icon="📐")
    st.rerun()

# Cabeçalho White-Label do Escritório (Logo, Obra, Cliente, Revisão)
ecfg.renderizar_cabecalho_escritorio(st, cfg, dados)

# Seletor e gerenciador de múltiplos pavimentos (Térreo, 2º Pavimento+)
ui_pav.renderizar_painel_pavimentos(dados, cfg, limpar_cache_fn=_limpar_cache_lotes)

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


# Sincroniza pavimento ativo e constrói modelo 3D uma única vez (compartilhado por todos os 6 Macro-Módulos)
pschema.sincronizar_pavimento_ativo(dados, cfg)

dados_ativos = {
    **dados,
    "esquadrias": [e for e in dados.get("esquadrias", []) if e.get("ativa", True)],
    "eletrica": [el for el in dados.get("eletrica", []) if el.get("ativa", True)],
    "moveis": [m for m in dados.get("moveis", []) if m.get("ativo", True)],
    "humanizacao": [h for h in dados.get("humanizacao", []) if h.get("ativo", True)],
    "escadas": [x for x in dados.get("escadas", []) if x.get("ativo", True)],
    "rampas": [x for x in dados.get("rampas", []) if x.get("ativo", True)],
    "piscinas": [x for x in dados.get("piscinas", []) if x.get("ativo", True)],
    "terreno_platos": [x for x in dados.get("terreno_platos", []) if x.get("ativo", True)],
    "gesso_complexo": [g for g in dados.get("gesso_complexo", []) if g.get("ativo", True)],
    "iluminacao": [il for il in dados.get("iluminacao", []) if il.get("ativo", True)],
    "hvac": [eq for eq in dados.get("hvac", []) if eq.get("ativo", True)],
    "marmoraria": [mr for mr in dados.get("marmoraria", []) if mr.get("ativo", True)],
    "hidro_nos": dados.get("hidro_nos", []),
    "hidro_pontos": [hp for hp in dados.get("hidro_pontos", []) if hp.get("ativo", True)],
    "hidro_ligacoes": [lg for lg in dados.get("hidro_ligacoes", []) if lg.get("ativo", True)],
    "cftv_cameras": [cm for cm in dados.get("cftv_cameras", []) if cm.get("ativo", True)],
    "telhados": [t for t in dados.get("telhados", []) if t.get("ativo", True) and t.get("num_aguas") != "Sem Telhado"],
}

modelo_3d = m3d.construir_modelo_3d(dados_ativos, cfg)
telhado_info = modelo_3d.get("telhado_info", {})


def _render_aba_param_inline():

    st.subheader("1. Lajes e Níveis Estruturais")
    cl_opt1, cl_opt2, cl_opt3 = st.columns([1.0, 1.15, 1.45])
    cfg["tem_laje_piso"] = cl_opt1.checkbox(
        "Possui Laje de Piso (Inferior)",
        value=bool(cfg.get("tem_laje_piso", True)),
        key="chk_tem_laje_piso",
    )
    cfg["tem_laje_sup"] = cl_opt2.checkbox(
        "Possui Laje Superior (desmarque p/ térrea sem laje)",
        value=bool(cfg.get("tem_laje_sup", True)),
        key="chk_tem_laje_sup",
    )
    cfg["restringir_lajes_a_layers"] = cl_opt3.checkbox(
        "Restringir lajes somente às layers mapeadas (sem retângulo genérico)",
        value=bool(cfg.get("restringir_lajes_a_layers", False)),
        key="chk_restringir_lajes_layers",
    )

    c1, c2, c3, c4 = st.columns(4)
    cfg["nivel_piso_base"] = c1.number_input("Nível Piso Base (m)", -5.0, 20.0, float(cfg["nivel_piso_base"]), 0.05)
    cfg["espessura_laje_piso"] = c2.number_input(
        "Espessura Laje Piso (m)",
        0.05, 0.50, float(cfg["espessura_laje_piso"]), 0.01,
        disabled=not bool(cfg["tem_laje_piso"]),
    )
    lbl_topo_par = "Nível Fundo Laje Superior (m)" if cfg["tem_laje_sup"] else "Altura Máx. Paredes / Respaldo (m)"
    cfg["nivel_laje_sup"] = c3.number_input(lbl_topo_par, 2.0, 10.0, float(cfg["nivel_laje_sup"]), 0.05)
    cfg["espessura_laje_sup"] = c4.number_input(
        "Espessura Laje Superior (m)",
        0.05, 0.50, float(cfg["espessura_laje_sup"]), 0.01,
        disabled=not bool(cfg["tem_laje_sup"]),
    )

    lps_reais = [lj for lj in dados.get("lajes_piso", []) if lj.get("ativo", True)]
    lss_reais = [lj for lj in dados.get("lajes_sup", []) if lj.get("ativo", True)]
    mapa_ly_atual = (cfg.get("entrada_dxf") or {}).get("mapa_layers") or {}
    txt_lp = (
        "Excluída"
        if not cfg["tem_laje_piso"]
        else (
            f"{len(lps_reais)} polígono(s) real(is) • {sum(float(x.get('area', 0)) for x in lps_reais):.2f} m²"
            if lps_reais
            else (
                "Layer mapeada sem polígonos fechados"
                if (mapa_ly_atual.get("laje_piso") or cfg["restringir_lajes_a_layers"])
                else "Perímetro geral (mapeie a layer na barra lateral p/ dimensão real)"
            )
        )
    )
    txt_ls = (
        "Excluída (casa sem laje superior)"
        if not cfg["tem_laje_sup"]
        else (
            f"{len(lss_reais)} polígono(s) real(is) • {sum(float(x.get('area', 0)) for x in lss_reais):.2f} m²"
            if lss_reais
            else (
                "Layer mapeada sem polígonos fechados"
                if (mapa_ly_atual.get("laje_sup") or cfg["restringir_lajes_a_layers"])
                else "Perímetro geral (mapeie a layer na barra lateral p/ dimensão real)"
            )
        )
    )
    cs_l1, cs_l2 = st.columns([2.2, 1.0])
    cs_l1.caption(f"📐 **Laje de Piso:** {txt_lp}  \n📐 **Laje Superior:** {txt_ls}")
    if st.session_state.dxf_bytes and st.session_state.inspecao:
        if cs_l2.button("🔄 Re-extrair Lajes das Layers DXF", use_container_width=True, key="btn_reextrair_lajes_dxf"):
            unid_s = str((cfg.get("entrada_dxf") or {}).get("unidade", "Metros (1.0)"))
            esc_s = 1.0 if "Metros" in unid_s else (0.01 if "Centímetros" in unid_s else 0.001)
            lp_r, ls_r = mlaj.extrair_lajes_do_dxf(
                st.session_state.dxf_bytes,
                list(mapa_ly_atual.get("laje_piso") or []),
                list(mapa_ly_atual.get("laje_sup") or []),
                escala=esc_s,
            )
            dados["lajes_piso"] = lp_r
            dados["lajes_sup"] = ls_r
            _limpar_cache_lotes()
            st.toast(f"Lajes atualizadas: {len(lp_r)} de piso e {len(ls_r)} superior(es)!", icon="📐")
            st.rerun()

    z_topo_laje_atual = float(cfg["nivel_laje_sup"]) + (float(cfg["espessura_laje_sup"]) if cfg["tem_laje_sup"] else 0.0)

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

    n_int_gv = len(mint.garantir_integracoes_fisicas(dados))
    with st.expander(
        f"🔗 Integrar Ambientes Fisicamente — Manter Nomes/Funções, Mesmo Teto (RCP/Gesso), Luz (Lux) & Clima ({n_int_gv} manual(is))",
        expanded=False,
    ):
        st.caption(
            "Diferente de fundir em um único nome, a **Integração Física** preserva cada ambiente separado em nome, área e função "
            "(ex.: **Sala Estar + Sala Jantar + Cozinha + Circulação**), unindo o **teto/forro na RCP e PDFs** (quando na mesma cota) "
            "e permitindo que **iluminância (Lux), ventilação natural, carga térmica (BTU/h) e ar-condicionado** atuem sobre o espaço aberto contínuo."
        )
        mint.renderizar_ui_integracao_ambientes(st, dados, cfg, prefixo_key="gv_int_amb", limpar_cache_fn=_limpar_cache_lotes)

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
        c_eh1, c_eh2 = st.columns([1.4, 1.0])
        c_eh1.subheader("4. Pontos Elétricos (Caixas 4x2 e 4x4)")
        if c_eh2.button("🧭 Voltar Frente p/ Ambiente (Caixas & Quadros)", use_container_width=True, key="btn_reorientar_ele_qdr"):
            st_or = morient.orientar_eletrica_e_quadros_para_ambiente(dados, forcar=True)
            st.session_state.versao_editor_ele += 1
            st.session_state.versao_editor_quadros += 1
            _limpar_cache_lotes()
            st.toast(
                f"🧭 Orientação recalculada: {st_or['eletrica_orientadas']} caixa(s) 4x2/4x4 e {st_or['quadros_orientados']} quadro(s) voltados para seus ambientes!",
                icon="🧭",
            )
            st.rerun()
        if dados["eletrica"]:
            df_el = pd.DataFrame(dados["eletrica"])
            if "rotacao_graus" not in df_el.columns:
                df_el["rotacao_graus"] = 0.0
            ed_el = st.data_editor(
                df_el[["ativa", "id", "bloco_dxf", "ambiente", "caixa", "funcao", "altura_m", "rotacao_graus"]],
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
                    "altura_m": st.column_config.NumberColumn("Altura (m)", min_value=0.05, max_value=4.00, step=0.05, format="%.2f"),
                    "rotacao_graus": st.column_config.NumberColumn("Frente (°)", min_value=0.0, max_value=360.0, step=90.0, format="%.1f"),
                },
            )
            for i, row in ed_el.iterrows():
                rot_ant_t = round(float(dados["eletrica"][i].get("rotacao_graus", 0.0)) % 360.0, 1)
                rot_nov_t = round(float(row["rotacao_graus"]) % 360.0, 1)
                amb_ant_t = str(dados["eletrica"][i].get("ambiente") or "")
                dados["eletrica"][i]["ativa"] = bool(row["ativa"])
                dados["eletrica"][i]["ambiente"] = row["ambiente"]
                dados["eletrica"][i]["caixa"] = row["caixa"]
                dados["eletrica"][i]["funcao"] = row["funcao"]
                dados["eletrica"][i]["altura_m"] = float(row["altura_m"])
                if abs(rot_nov_t - rot_ant_t) > 0.2:
                    dados["eletrica"][i]["rotacao_graus"] = rot_nov_t
                    dados["eletrica"][i]["rotacao_manual"] = True
                elif str(row["ambiente"] or "") != amb_ant_t:
                    dados["eletrica"][i]["rotacao_manual"] = False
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



def _render_aba_cortes_inline():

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
    c_t1, c_t2, c_t3, c_t4, c_t5, c_t6 = st.columns(6)
    fundo_esc = c_t1.toggle("Fundo CAD Escuro", value=True)
    opc["ocultar_linhas_ocultas"] = c_t2.toggle("Ocultar Linhas Atrás", value=bool(opc.get("ocultar_linhas_ocultas", True)))
    opc["incluir_hachuras"] = c_t3.toggle("Hachuras em Corte", value=bool(opc["incluir_hachuras"]))
    opc["incluir_cotas"] = c_t4.toggle("Cotas (Vert./Hidro)", value=bool(opc["incluir_cotas"]))
    opc["incluir_faixa_perigo_hidro"] = c_t5.toggle(
        "Perigo Furo ±10cm",
        value=bool(opc.get("incluir_faixa_perigo_hidro", True)),
        help="Desenha a faixa hachurada de 10 cm para cada lado do eixo das tubulações hidráulicas nas vistas 2D e no DXF.",
    )
    opc["incluir_paginacao_revestimentos"] = c_t6.toggle(
        "Paginação Revest.",
        value=bool(opc.get("incluir_paginacao_revestimentos", False)),
        help="Projeta as juntas e zonas de revestimentos das paredes nas vistas internas (e no DXF).",
    )

    op_ocultas_map = getattr(mvc, "OPCOES_LAYERS_OCULTAS_TRACEJADAS", {})
    if op_ocultas_map:
        opc_sel_atual = [k for k in opc.get("layers_ocultas_tracejadas", []) if k in op_ocultas_map]
        opc["layers_ocultas_tracejadas"] = st.multiselect(
            "Exibir atrás em linhas tracejadas (opcional — ex.: modulação interna de móveis):",
            options=list(op_ocultas_map.keys()),
            default=opc_sel_atual,
            format_func=lambda k: op_ocultas_map[k],
            key="ms_layers_ocultas_tracejadas_cortes",
        )

    st.session_state.plano_ativo_corte = plano_ativo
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



def _render_aba_export_inline():

    col_lote, col_3d_exp = st.columns([1.35, 1.0])

    with col_lote:
        st.subheader("📑 Exportação em Lote de Vistas, Cortes e Fachadas (.DXF / .ZIP)")

        opc = cfg["opcoes_dxf"]
        with st.expander("🎨 Configurar Hachuras Automáticas, Oclusão e Cotas Verticais no DXF", expanded=True):
            ch1, ch2, ch3, ch4, ch5, ch6 = st.columns(6)
            opc["incluir_hachuras"] = ch1.checkbox("Hachuras em Corte", value=bool(opc["incluir_hachuras"]))
            opc["incluir_cotas"] = ch2.checkbox("Cotas Vert./Horiz.", value=bool(opc["incluir_cotas"]))
            opc["cotar_eletrica"] = ch3.checkbox("Cotar Elétrica", value=bool(opc["cotar_eletrica"]))
            opc["cotar_hidraulica"] = ch4.checkbox("Cotar Conexões Hidro", value=bool(opc.get("cotar_hidraulica", True)))
            opc["incluir_faixa_perigo_hidro"] = ch5.checkbox("Faixa Perigo ±10cm", value=bool(opc.get("incluir_faixa_perigo_hidro", True)))
            opc["incluir_paginacao_revestimentos"] = ch6.checkbox("Paginação Vistas", value=bool(opc.get("incluir_paginacao_revestimentos", False)))
            opc["ocultar_linhas_ocultas"] = st.checkbox("Ocultar Linhas Atrás (Remoção Ortogonal de Linhas Ocultas)", value=bool(opc.get("ocultar_linhas_ocultas", True)), key="chk_lote_oc_linhas")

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

        modelo_3d_export = (
            ui_3d.construir_modelo_3d_empilhado(dados, cfg, m3d, modelo_3d)
            if len(dados.get("pavimentos", [])) > 1
            else modelo_3d
        )
        st.download_button(
            "⬇️ Baixar Maquete 3D (.DXF)",
            data=m3d.exportar_maquete_3d_dxf(modelo_3d_export),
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


# ==============================================================================
# NAVEGAÇÃO PROFISSIONAL EM 6 MACRO-MÓDULOS (RÁPIDA & ORGANIZADA)
# ==============================================================================
MACRO_MODULOS = [
    "🏛️ 1. Arquitetura & Legal",
    "🛋️ 2. Interiores & Humanização",
    "⚡ 3. Engenharia (MEP, Estrutura & Terra)",
    "🚶 4. Passeio 3D & Simulações",
    "📋 5. QA BIM, Revisões & Custos",
    "📐 6. Pranchas & Exportação",
]

if hasattr(st, "segmented_control"):
    macro_sel = st.segmented_control(
        "Módulo de Trabalho:",
        options=MACRO_MODULOS,
        default=st.session_state.get("gv_macro_modulo_sel", MACRO_MODULOS[0]),
        key="gv_macro_seg_ctrl",
        label_visibility="collapsed",
    ) or MACRO_MODULOS[0]
else:
    macro_sel = st.radio(
        "Módulo de Trabalho:",
        options=MACRO_MODULOS,
        index=MACRO_MODULOS.index(st.session_state.get("gv_macro_modulo_sel", MACRO_MODULOS[0])) if st.session_state.get("gv_macro_modulo_sel") in MACRO_MODULOS else 0,
        horizontal=True,
        key="gv_macro_radio_ctrl",
        label_visibility="collapsed",
    )
st.session_state["gv_macro_modulo_sel"] = macro_sel

if macro_sel == MACRO_MODULOS[0]:
    t_3d, t_esq, t_esp, t_leg, t_ref, t_par = st.tabs([
        "🧊 Maquete 3D (Raio-X BIM)",
        "🚪🪟 Portas & Janelas",
        "🪜🏊 Escadas, Rampas & Piscina",
        "📜 Projeto Legal & Quadro Áreas",
        "🔨 Demolir / Construir (Reforma)",
        "⚙️ Ambientes, Telhados & Estrutura",
    ])
    with t_3d:
        pschema.executar_aba_segura(
            st, "Maquete 3D", ui_3d.renderizar_aba_3d,
            dados, cfg, modelo_3d, st.session_state.get("plano_ativo_corte"),
            m3d, mm3d, OPCOES_FUNCAO_ELE_4X2, OPCOES_FUNCAO_ELE_4X4,
        )
    with t_esq:
        pschema.executar_aba_segura(st, "Portas & Janelas", ui_esq.renderizar_aba_esquadrias, dados, cfg, mesq, mvc, _limpar_cache_lotes)
    with t_esp:
        pschema.executar_aba_segura(st, "Escadas, Rampas & Piscina", ui_esp.renderizar_aba_elementos_especiais, dados, cfg, _limpar_cache_lotes)
    with t_leg:
        pschema.executar_aba_segura(st, "Projeto Legal & Quadro Áreas", ui_legal.renderizar_aba_projeto_legal, dados, cfg, _limpar_cache_lotes)
    with t_ref:
        pschema.executar_aba_segura(st, "Demolir / Construir (Reforma)", ui_ref.renderizar_aba_reforma_demolir, dados, cfg, mdxf)
    with t_par:
        _render_aba_param_inline()

elif macro_sel == MACRO_MODULOS[1]:
    t_hum, t_mov, t_mrm, t_pag, t_ges, t_rcp = st.tabs([
        "🛋️ Humanização 2D / 3D",
        "🪑 Móveis & Marcenaria",
        "🪨 Marmoraria (Pedras)",
        "🧱 Paginação & Pintura",
        "💡 Gesso Complexo & Iluminação",
        "🌟 Planta Refletida de Teto (RCP)",
    ])
    with t_hum:
        pschema.executar_aba_segura(st, "Humanização 2D / 3D", ui_hum.renderizar_aba_humanizacao, dados, cfg, mmov, _limpar_cache_lotes)
    with t_mov:
        pschema.executar_aba_segura(st, "Móveis & Marcenaria", ui_moveis.renderizar_aba_moveis, dados, cfg, mmov, mp2d, _limpar_cache_lotes)
    with t_mrm:
        pschema.executar_aba_segura(st, "Marmoraria", ui_marm.renderizar_aba_marmoraria, dados, cfg, _limpar_cache_lotes)
    with t_pag:
        pschema.executar_aba_segura(st, "Paginação & Pintura", ui_pag.renderizar_aba_paginacao_revestimentos, dados, cfg, _limpar_cache_lotes)
    with t_ges:
        pschema.executar_aba_segura(st, "Gesso & Iluminação", ui_gesso.renderizar_aba_gesso_luz, dados, cfg, _limpar_cache_lotes)
    with t_rcp:
        pschema.executar_aba_segura(st, "Planta Refletida de Teto (RCP)", ui_rcp.renderizar_aba_planta_refletida_teto, dados, cfg, mdxf, _limpar_cache_lotes)

elif macro_sel == MACRO_MODULOS[2]:
    t_est, t_ter, t_ele, t_hid, t_ac, t_cftv = st.tabs([
        "🏗️ Fundação & Estrutura",
        "🚜 Terraplanagem",
        "⚡ Elétrica & NBR 5410",
        "💧 Hidráulica (AF / AQ / ESG / AP)",
        "❄️ AC & Análises (Lux / BTU)",
        "📹 Câmeras & CFTV",
    ])
    with t_est:
        pschema.executar_aba_segura(st, "Fundação & Estrutura", ui_estrutura.renderizar_aba_fundacao_estrutura, dados, cfg, _limpar_cache_lotes)
    with t_ter:
        pschema.executar_aba_segura(st, "Terraplanagem", ui_terraplanagem.renderizar_aba_terraplanagem, dados, cfg, _limpar_cache_lotes)
    with t_ele:
        pschema.executar_aba_segura(st, "Elétrica & NBR 5410", ui_ele_nbr.renderizar_aba_eletrica_nbr5410, dados, cfg, _limpar_cache_lotes)
    with t_hid:
        pschema.executar_aba_segura(st, "Hidráulica (AF / AQ / ESG / AP)", ui_hidro.renderizar_aba_hidraulica, dados, cfg, _limpar_cache_lotes)
    with t_ac:
        pschema.executar_aba_segura(st, "AC & Análises", ui_hvac.renderizar_aba_hvac_analises, dados, cfg, _limpar_cache_lotes)
    with t_cftv:
        pschema.executar_aba_segura(st, "Câmeras & CFTV", ui_cftv.renderizar_aba_cftv, dados, cfg, _limpar_cache_lotes)

elif macro_sel == MACRO_MODULOS[3]:
    t_pas, t_ren, t_cal = st.tabs([
        "🚶 Passeio 3D (1ª Pessoa HD)",
        "🎬 Render Blender (Enscape)",
        "🌡️💡 Mapa de Calor (Luz & Clima)",
    ])
    with t_pas:
        pschema.executar_aba_segura(
            st, "Passeio 3D (1ª Pessoa)", mcena3d.renderizar_aba_passeio_3d_com_interruptores,
            st, ui_passeio, dados, cfg, modelo_3d, m3d, ui_3d, _limpar_cache_lotes,
        )
    with t_ren:
        pschema.executar_aba_segura(
            st, "Render Blender (Enscape)", mcena3d.renderizar_aba_render_blender_com_interruptores,
            st, ui_render_blender, dados, cfg, modelo_3d, m3d, ui_3d, _limpar_cache_lotes,
        )
    with t_cal:
        pschema.executar_aba_segura(st, "Mapa de Calor (Luz & Clima)", ui_calor.renderizar_aba_mapa_calor, dados, cfg, _limpar_cache_lotes)

elif macro_sel == MACRO_MODULOS[4]:
    t_qa, t_mem, t_orc = st.tabs([
        "🛡️ Auditoria QA BIM & Revisões",
        "📄 Memorial Descritivo & Compras (PDF/XLSX)",
        "💰 Quantitativos IFC4 & Orçamento",
    ])
    with t_qa:
        pschema.executar_aba_segura(st, "Auditoria QA BIM & Revisões", ui_qa.renderizar_aba_auditoria_revisoes, dados, cfg)
    with t_mem:
        pschema.executar_aba_segura(st, "Memorial Descritivo & Compras", ui_mem.renderizar_aba_memorial_compras, dados, cfg)
    with t_orc:
        pschema.executar_aba_segura(st, "Quantitativos IFC4 & Orçamento", ui_orc.renderizar_aba_orcamento_obra, dados, cfg, _limpar_cache_lotes)

else:
    t_cor, t_cad, t_exp = st.tabs([
        "✂️ Cortes, Vistas Internas & Fachadas",
        "📑 Caderno Executivo PDF (A3)",
        "📦 Exportar Lote DXF & Maquete 3D / IFC",
    ])
    with t_cor:
        _render_aba_cortes_inline()
    with t_cad:
        pschema.executar_aba_segura(
            st, "Caderno Executivo PDF (A3)", mrcp_pdf.renderizar_aba_caderno_com_rcp,
            st, ui_caderno, dados, cfg, telhado_info, st.session_state.cortes_personalizados, _limpar_cache_lotes,
        )
    with t_exp:
        _render_aba_export_inline()

# ==============================================================================
# AUTO-SAVE AUTOMÁTICO (SESSÃO + NEON DB + BACKUP .BIM.JSON SEMPRE ATUALIZADO)
# ==============================================================================
_res_as = pproj.executar_autosave_pos_edicao(st.session_state, db)
if placeholder_autosave_st is not None:
    _pay_chk = pproj.montar_payload_projeto_completo(st.session_state)
    _rp_live = pproj.resumir_persistencia_projeto(_pay_chk)
    _res_txt = (
        f"💡 {_rp_live['luminarias']} lum. ({_rp_live['lum_vinculadas']} ligadas) • "
        f"🔴 {_rp_live['caixas_interruptor']} caixas ({_rp_live['teclas_configuradas']} teclas indiv.)"
    )
    if _res_as.get("erro_neon") or st.session_state.get("_autosave_erro_neon"):
        placeholder_autosave_st.error(f"Neon: {_res_as.get('erro_neon') or st.session_state.get('_autosave_erro_neon')}\n\n{_res_txt}")
    elif _res_as.get("status"):
        placeholder_autosave_st.caption(f"{_res_as['status']}  \n{_res_txt}")
if placeholder_dl_json is not None and _res_as.get("json_bytes"):
    _nome_dl_fim = _nome_seguro_arquivo(st.session_state.get("nome_projeto_neon") or "projeto_vistas")
    placeholder_dl_json.download_button(
        "⬇️ Baixar Backup Completo (.bim.json)",
        data=_res_as["json_bytes"],
        file_name=f"{_nome_dl_fim}.bim.json",
        mime="application/json",
        use_container_width=True,
        key="dl_bim_json_sb_live",
    )
