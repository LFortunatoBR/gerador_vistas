"""
Catálogo Normativo do Caderno de Projetos Executivos em PDF A3 (ABNT NBR 16752 / NBR 6492 / NBR 16861).

Calibrado segundo os padrões gráficos dos cadernos executivos profissionais de arquitetura:
- Formato A3 Paisagem (420 x 297 mm), margens normativas (25 mm esquerda, 10 mm demais) e dobramento A3->A4
- Penas em milímetros conforme ABNT NBR 6492 / NBR 16861 / ISO 128
- Cotas em vermelho técnico (0,13 mm) com tick 45°, títulos numerados ① com linha horizontal + ESCALA
- Dois estilos de Carimbo Profissional:
  1) Executivo Limpo Branco (Padrão Escritório — econômico na plotagem, linhas pretas finas, Nº PRANCHA em destaque)
  2) Executivo Moderno (Cabeçalho Azul Escuro)
- Legendas técnicas com simbologia NBR 5444 (elétrica), AF/AQ/ESG/AP (hidráulica), paginação (● com 2 setas) e cortes
"""

import datetime

# ==============================================================================
# DIMENSÕES A3 PAISAGEM (ABNT NBR 16752:2020) EM MILÍMETROS
# ==============================================================================
A3_LARG_MM = 420.0
A3_ALT_MM = 297.0
MARGEM_ESQ_MM = 25.0
MARGEM_DIR_MM = 10.0
MARGEM_SUP_MM = 10.0
MARGEM_INF_MM = 10.0

CARIMBO_LARG_MM = 178.0
CARIMBO_ALT_MM = 48.0
LEGENDA_LARG_MM = 86.0

# ==============================================================================
# ESCALAS ARQUITETÔNICAS NORMATIVAS (ABNT NBR 8196)
# ==============================================================================
ESCALAS_PLANTA = [
    "Auto (Melhor Escala ABNT)",
    "1:75",
    "1:50",
    "1:100",
    "1:25",
    "1:125",
]

ESCALAS_VISTA = [
    "Auto (Melhor Escala ABNT)",
    "1:25",
    "1:50",
    "1:75",
    "1:20",
]

ESCALAS_DETALHE = [
    "1:25",
    "1:20",
    "1:15",
    "1:10",
    "1:50",
    "Auto (Melhor Escala ABNT)",
]

ESCALAS_PADRAO_NUM = [10, 15, 20, 25, 50, 75, 100, 125, 150, 200]

ESTILOS_CARIMBO = [
    "Executivo Limpo Branco (Padrão Escritório)",
    "Executivo Moderno (Cabeçalho Azul Escuro)",
]

MODOS_PLOTAGEM_PDF = [
    "Colorido Técnico Executivo (Cotas Vermelhas + Instalações Coloridas)",
    "Monocromático Técnico ABNT (Preto & Cinzas — Estilo CTB)",
]

# ==============================================================================
# TABELA DE PENAS NORMATIVAS (ABNT NBR 6492 / NBR 16861 / ISO 128)
# ==============================================================================
PENAS_ABNT_PADRAO = {
    "borda_folha":       {"mm": 0.70, "mono": (0.00, 0.00, 0.00), "cor": (0.00, 0.00, 0.00), "dash": None,                 "desc": "Moldura externa da prancha (0,70 mm)"},
    "borda_carimbo":     {"mm": 0.50, "mono": (0.00, 0.00, 0.00), "cor": (0.00, 0.00, 0.00), "dash": None,                 "desc": "Contorno do carimbo e linha de terra (0,50 mm)"},
    "paredes_corte":     {"mm": 0.50, "mono": (0.00, 0.00, 0.00), "cor": (0.00, 0.00, 0.00), "dash": None,                 "desc": "Alvenaria / paredes em corte (0,50 mm)"},
    "estrutura_corte":   {"mm": 0.50, "mono": (0.00, 0.00, 0.00), "cor": (0.05, 0.05, 0.05), "dash": None,                 "desc": "Pilares, vigas e lajes em corte (0,50 mm)"},
    "linha_corte":       {"mm": 0.35, "mono": (0.00, 0.00, 0.00), "cor": (0.05, 0.05, 0.05), "dash": [6.0, 2.0, 1.2, 2.0], "desc": "Linha de corte traço-ponto (0,35 mm)"},
    "esquadrias_corte":  {"mm": 0.25, "mono": (0.08, 0.08, 0.08), "cor": (0.08, 0.08, 0.08), "dash": None,                 "desc": "Portas e janelas em corte (0,25 mm)"},
    "esquadrias_vista":  {"mm": 0.18, "mono": (0.15, 0.15, 0.15), "cor": (0.12, 0.12, 0.12), "dash": None,                 "desc": "Esquadrias, folhas e vidros em vista (0,18 mm)"},
    "paredes_vista":     {"mm": 0.18, "mono": (0.25, 0.25, 0.25), "cor": (0.28, 0.30, 0.34), "dash": None,                 "desc": "Paredes e arestas em vista / base atenuada (0,18 mm)"},
    "gesso_corte":       {"mm": 0.25, "mono": (0.15, 0.15, 0.15), "cor": (0.35, 0.18, 0.52), "dash": None,                 "desc": "Forro de gesso / sancas em corte (0,25 mm)"},
    "telhado":           {"mm": 0.25, "mono": (0.12, 0.12, 0.12), "cor": (0.15, 0.15, 0.15), "dash": None,                 "desc": "Cobertura / telhados (0,25 mm)"},
    "moveis":            {"mm": 0.20, "mono": (0.18, 0.18, 0.18), "cor": (0.15, 0.15, 0.15), "dash": None,                 "desc": "Marcenaria / móveis fixos (0,20 mm)"},
    "moveis_internos":   {"mm": 0.13, "mono": (0.32, 0.32, 0.32), "cor": (0.32, 0.32, 0.32), "dash": [2.2, 1.4],           "desc": "Projeção / sentido de abertura / interno (0,13 mm)"},
    "bancadas":          {"mm": 0.22, "mono": (0.12, 0.12, 0.12), "cor": (0.10, 0.12, 0.16), "dash": None,                 "desc": "Marmoraria / bancadas e pedras (0,22 mm)"},
    "eletrica":          {"mm": 0.22, "mono": (0.08, 0.08, 0.08), "cor": (0.08, 0.18, 0.78), "dash": None,                 "desc": "Eletrodutos iluminação (curva azul) e pontos (0,22 mm)"},
    "eletrica_tomadas":  {"mm": 0.22, "mono": (0.12, 0.12, 0.12), "cor": (0.86, 0.36, 0.04), "dash": None,                 "desc": "Circuitos de tomadas (laranja técnico — 0,22 mm)"},
    "eletrica_alim":     {"mm": 0.35, "mono": (0.05, 0.05, 0.05), "cor": (0.82, 0.10, 0.10), "dash": None,                 "desc": "Alimentadores principais ENTRADA->QDG->QDS (0,35 mm)"},
    "iluminacao":        {"mm": 0.20, "mono": (0.15, 0.15, 0.15), "cor": (0.68, 0.50, 0.00), "dash": None,                 "desc": "Luminárias, painéis, spots e perfis LED (0,20 mm)"},
    "hvac":              {"mm": 0.22, "mono": (0.15, 0.15, 0.15), "cor": (0.04, 0.48, 0.58), "dash": None,                 "desc": "Climatização / Split / Dreno AC (0,22 mm)"},
    "hidro_af":          {"mm": 0.28, "mono": (0.08, 0.08, 0.08), "cor": (0.06, 0.34, 0.85), "dash": None,                 "desc": "Água Fria — AF (azul contínuo — 0,28 mm)"},
    "hidro_aq":          {"mm": 0.25, "mono": (0.15, 0.15, 0.15), "cor": (0.85, 0.24, 0.06), "dash": [3.2, 1.4],           "desc": "Água Quente — AQ (vermelho/laranja tracejado — 0,25 mm)"},
    "hidro_esg":         {"mm": 0.30, "mono": (0.05, 0.05, 0.05), "cor": (0.58, 0.16, 0.06), "dash": None,                 "desc": "Esgoto Sanitário — ESG (marrom contínuo — 0,30 mm)"},
    "hidro_ap":          {"mm": 0.25, "mono": (0.18, 0.18, 0.18), "cor": (0.08, 0.38, 0.78), "dash": [3.6, 1.5],           "desc": "Águas Pluviais — AP (azul tracejado — 0,25 mm)"},
    "paginacao":         {"mm": 0.15, "mono": (0.35, 0.35, 0.35), "cor": (0.22, 0.24, 0.28), "dash": None,                 "desc": "Juntas reais da paginação de revestimentos (0,15 mm)"},
    "pag_zona":          {"mm": 0.25, "mono": (0.15, 0.15, 0.15), "cor": (0.02, 0.42, 0.70), "dash": None,                 "desc": "Divisória de zonas de revestimento (0,25 mm)"},
    "pag_pintura":       {"mm": 0.13, "mono": (0.48, 0.48, 0.48), "cor": (0.45, 0.32, 0.72), "dash": [2.0, 1.4],           "desc": "Área líquida de pintura (0,13 mm)"},
    "cotas":             {"mm": 0.13, "mono": (0.18, 0.18, 0.18), "cor": (0.82, 0.08, 0.08), "dash": None,                 "desc": "Cotas técnicas com tick 45° (vermelho — 0,13 mm)"},
    "hachura":           {"mm": 0.11, "mono": (0.48, 0.48, 0.48), "cor": (0.48, 0.50, 0.54), "dash": None,                 "desc": "Hachuras de alvenaria, concreto e solo (0,11 mm)"},
    "chamada_detalhe":   {"mm": 0.28, "mono": (0.05, 0.05, 0.05), "cor": (0.82, 0.08, 0.22), "dash": [3.5, 1.8],           "desc": "Chamada de detalhe ampliado DET. XX (0,28 mm)"},
    "simbolos":          {"mm": 0.18, "mono": (0.12, 0.12, 0.12), "cor": (0.10, 0.10, 0.10), "dash": None,                 "desc": "Símbolos de vistas (VISTA 1..4), níveis e norte (0,18 mm)"},
    "linha_tabela":      {"mm": 0.13, "mono": (0.30, 0.30, 0.30), "cor": (0.35, 0.38, 0.42), "dash": None,                 "desc": "Grade interna de tabelas e carimbo (0,13 mm)"},
    "borda_tabela":      {"mm": 0.25, "mono": (0.08, 0.08, 0.08), "cor": (0.08, 0.08, 0.08), "dash": None,                 "desc": "Contorno de tabelas e quadros (0,25 mm)"},
}

# ==============================================================================
# LEGENDAS TÉCNICAS PERTINENTES POR TIPO DE PRANCHA (COM SIMBOLOGIA REAL)
# ==============================================================================
LEGENDAS_PRANCHA = {
    "ARQ_PLANTA": [
        ("linha", "paredes_corte", "Alvenaria / Paredes em corte (0,50 mm)"),
        ("linha", "esquadrias_corte", "Esquadrias P1..Pn / J1..Jn (0,25 mm)"),
        ("linha", "moveis", "Layout e Marcenaria fixa (0,20 mm)"),
        ("linha", "bancadas", "Bancadas / Marmoraria (0,22 mm)"),
        ("linha", "linha_corte", "Indicação de planos de Corte AA / BB (0,35 mm)"),
        ("simb_vista", "simbolos", "Rosa de Vistas Internas (VISTA 1..4)"),
        ("linha", "chamada_detalhe", "Chamada de Detalhe Ampliado (DET. XX)"),
        ("cota", "cotas", "Cotas gerais em metros — tick 45° (0,13 mm)"),
    ],
    "ARQ_COBERTURA": [
        ("linha", "telhado", "Perímetro e águas da cobertura (0,25 mm)"),
        ("linha", "linha_corte", "Eixo de Cumeeira / Espigão (0,35 mm)"),
        ("tri_caim", "telhado", "Sentido de caimento e inclinação (CAIM. %)"),
        ("linha", "paredes_vista", "Projeção da alvenaria sob a cobertura (0,18 mm)"),
        ("linha", "hidro_ap", "Calhas e drenagem pluvial AP (0,25 mm)"),
    ],
    "ARQ_CORTES": [
        ("hachura", "alvenaria", "Alvenaria cortada — ANSI31 (0,11 mm)"),
        ("hachura", "concreto", "Concreto — Lajes, Vigas, Pilares e Vergas"),
        ("hachura", "gesso", "Forro de Gesso 1,5 cm"),
        ("hachura", "solo", "Corte de terreno / solo natural (0,11 mm)"),
        ("linha", "paredes_corte", "Contorno de elementos em corte (0,50 mm)"),
        ("linha", "paredes_vista", "Elementos em elevação ao fundo (0,18 mm)"),
        ("cota", "cotas", "Cotas verticais, PD e níveis N.P. (0,13 mm)"),
    ],
    "ARQ_FACHADAS": [
        ("linha", "borda_carimbo", "Linha de terra / nível base (0,50 mm)"),
        ("hachura", "solo", "Faixa de terreno natural abaixo da linha de terra"),
        ("linha", "paredes_vista", "Planos de fachada em elevação (0,18 mm)"),
        ("linha", "esquadrias_vista", "Esquadrias externas / caixilhos (0,18 mm)"),
        ("linha", "telhado", "Cobertura, telhas e beirais (0,25 mm)"),
        ("cota", "cotas", "Cotas externas e cumeeira (0,13 mm)"),
    ],
    "ARQ_VISTAS": [
        ("linha", "paredes_corte", "Limites do cômodo em corte (0,50 mm)"),
        ("linha", "esquadrias_vista", "Portas e janelas internas (0,18 mm)"),
        ("linha", "moveis", "Marcenaria externa / bancadas (0,20 mm)"),
        ("linha", "moveis_internos", "Sentido de abertura / interno tracejado (0,13 mm)"),
        ("linha", "paginacao", "Juntas de paginação de revestimento (0,15 mm)"),
        ("simb_pag", "simbolos", "Ponto de partida da paginação (● → ↓)"),
        ("linha", "eletrica", "Caixas 4x2 / 4x4 e pontos elétricos (0,22 mm)"),
        ("cota", "cotas", "Cotas de alturas, peitoril e PD (0,13 mm)"),
    ],
    "ARQ_ESQUADRIAS": [
        ("linha", "esquadrias_corte", "Marco e folha principal (0,25 mm)"),
        ("linha", "esquadrias_vista", "Divisões de folhas e bandeiras (0,18 mm)"),
        ("linha", "moveis_internos", "Sentido de abertura / basculante (tracejado)"),
        ("cota", "cotas", "Dimensões em metros — conf. tabela (0,13 mm)"),
    ],
    "PAG_PISOS": [
        ("linha", "paredes_corte", "Alvenaria de contorno (0,50 mm)"),
        ("linha", "paginacao", "Juntas reais da paginação de pisos (0,15 mm)"),
        ("simb_pag", "simbolos", "Ponto de Partida do assentamento (● → ↓)"),
        ("cota", "cotas", "Cotas de referência e recortes (0,13 mm)"),
    ],
    "PAG_PAREDES": [
        ("linha", "paredes_corte", "Contorno da parede em elevação (0,50 mm)"),
        ("linha", "pag_zona", "Divisória de zonas de revestimento (0,25 mm)"),
        ("linha", "paginacao", "Juntas reais do revestimento (0,15 mm)"),
        ("linha", "pag_pintura", "Área líquida de Pintura (0,13 mm)"),
        ("simb_pag", "simbolos", "Ponto de Partida da zona (● → ↓)"),
        ("linha", "esquadrias_vista", "Vãos descontados — Portas/Janelas (0,18 mm)"),
    ],
    "FORRO_LUZ": [
        ("linha", "paredes_vista", "Alvenaria de referência atenuada (0,18 mm)"),
        ("linha", "gesso_corte", "Forro de gesso, sancas e cortineiros (0,25 mm)"),
        ("lum_spot", "iluminacao", "Spot / Painel LED embutir (amarelo técnico)"),
        ("lum_perfil", "iluminacao", "Perfil / Fita LED linear embutida"),
        ("linha", "hvac", "Ar-Condicionado Split / Dreno AC (0,22 mm)"),
    ],
    "ELE_PLANTA": [
        ("ele_qdg", "eletrica_alim", "Quadro Geral / Distribuição (QDG / QDS)"),
        ("ele_int1", "eletrica", "Interruptor 1 seção (h=1,10 m)"),
        ("ele_int2", "eletrica", "Interruptor 2 / 3+ seções"),
        ("ele_tb", "eletrica", "Tomada baixa (h=0,30/0,35 m)"),
        ("ele_tm", "eletrica", "Tomada meia altura (h=1,10/1,20 m)"),
        ("ele_ta", "eletrica", "Tomada alta / TUE (h=2,00/2,10 m)"),
        ("lum_spot", "iluminacao", "Ponto de luz / Painel / Spot LED"),
        ("linha", "eletrica", "Eletroduto iluminação / comando (curva azul)"),
        ("linha", "eletrica_tomadas", "Eletroduto circuitos de tomadas (laranja)"),
        ("linha", "eletrica_alim", "Alimentador principal (vermelho 0,35 mm)"),
    ],
    "HID_PLANTA": [
        ("linha", "paredes_vista", "Arquitetura base atenuada (0,18 mm)"),
        ("linha", "hidro_af", "Água Fria — AF (PVC Soldável azul 0,28 mm)"),
        ("linha", "hidro_aq", "Água Quente — AQ (PPR/CPVC tracejado 0,25 mm)"),
        ("linha", "hidro_esg", "Esgoto Sanitário — ESG (decliv. 1%–2% 0,30 mm)"),
        ("linha", "hidro_ap", "Águas Pluviais — AP (azul tracejado 0,25 mm)"),
        ("hid_cx", "hidro_esg", "Caixas (RES / AQC / CXG / CXI / CXAP)"),
    ],
    "DETALHES": [
        ("linha", "paredes_corte", "Alvenaria / estrutura ampliada (0,50 mm)"),
        ("linha", "esquadrias_corte", "Esquadrias em detalhe (0,25 mm)"),
        ("linha", "moveis", "Marcenaria e modulação (0,20 mm)"),
        ("linha", "paginacao", "Paginação de piso/parede (0,15 mm)"),
        ("simb_pag", "simbolos", "Ponto de Partida da paginação (● → ↓)"),
        ("linha", "eletrica", "Pontos elétricos e alturas (0,22 mm)"),
        ("linha", "hidro_af", "Redes hidráulicas AF / AQ / ESG / AP"),
        ("cota", "cotas", "Cotas ampliadas em metros (0,13 mm)"),
    ],
}

# ==============================================================================
# CONFIGURAÇÃO PADRÃO DO CARIMBO E SELEÇÃO DE PRANCHAS (PERSISTENTE EM cfg_global)
# ==============================================================================
CARIMBO_PADRAO = {
    "estilo_carimbo": ESTILOS_CARIMBO[0],
    "escritorio": "LUÍS FORTUNATO — ARQUITETURA & URBANISMO",
    "responsavel": "LUÍS FORTUNATO",
    "registro_cau": "CAU/RJ",
    "email": "",
    "cliente": "CLIENTE RESIDENCIAL",
    "projeto": "PROJETO ARQ. RESIDENCIAL — EXECUTIVO",
    "obra_endereco": "Itaipuaçu, Maricá — RJ",
    "fase": "PROJETO EXECUTIVO",
    "revisao": "R00",
    "data": datetime.date.today().strftime("%B/%Y").capitalize() if False else datetime.date.today().strftime("%d/%m/%Y"),
    "arquivo_ref": "Projeto_Executivo_BIM.dwg",
    "unidade_desenho": "METROS (m)",
    "modo_plotagem": MODOS_PLOTAGEM_PDF[0],
    "marcas_dobramento": True,
    "logo_b64": "",
    "notas_gerais": (
        "1. Medidas em metros (m); conferir todas as cotas em obra antes da execução.\n"
        "2. Penas conforme ABNT NBR 6492 / NBR 16861; folha A3 (420x297 mm) NBR 16752.\n"
        "3. Instalações conforme NBR 5410 (Elétrica) e NBR 5626 / 8160 / 10844 (Hidrossanitário)."
    ),
}

SELECAO_PRANCHAS_PADRAO = {
    "capa_indice": True,
    "arq_planta": True,
    "arq_cobertura": True,
    "arq_cortes": True,
    "arq_fachadas": True,
    "arq_vistas_internas": True,
    "incluir_planta_na_prancha_vistas": True,  # Padrão Gustavo & Júlia: Planta 1:25 + Vistas 1..4 na mesma folha!
    "arq_esquadrias": True,
    "pag_pisos": True,
    "pag_paredes": True,
    "forro_luz": True,
    "ele_planta": True,
    "ele_quadros": True,
    "hid_planta": True,
    "hid_memorial": True,
    "marc_marm": True,
    "detalhes_ampliados": True,
    "orc_ifc4": True,
    "escala_planta": "Auto (Melhor Escala ABNT)",
    "escala_vistas": "Auto (Melhor Escala ABNT)",
    "incluir_paginacao_nas_vistas": True,
    "max_ambientes_vistas": 0,  # 0 = todos
}


def garantir_cfg_caderno_a3(cfg_global: dict) -> dict:
    bloco = cfg_global.setdefault("caderno_a3", {})
    car = bloco.setdefault("carimbo", {})
    for k, v in CARIMBO_PADRAO.items():
        car.setdefault(k, v)
    sel = bloco.setdefault("selecao", {})
    for k, v in SELECAO_PRANCHAS_PADRAO.items():
        sel.setdefault(k, v)
    penas = bloco.setdefault("penas_mm", {})
    for k, spec in PENAS_ABNT_PADRAO.items():
        penas.setdefault(k, float(spec["mm"]))
    bloco.setdefault("fonte_arial_b64", "")
    bloco.setdefault("fonte_arial_bold_b64", "")
    return bloco


def criar_chamada_detalhe(
    idx: int = 1,
    titulo: str = "Ampliação de Ambiente",
    origem: str = "Planta Baixa",
    ambiente_ref: str = "",
    x0: float = 0.0,
    y0: float = 0.0,
    x1: float = 3.0,
    y1: float = 3.0,
    escala: str = "1:25",
    formato_chamada: str = "Retângulo Tracejado",
    incluir_moveis: bool = True,
    incluir_marmoraria: bool = True,
    incluir_eletrica: bool = True,
    incluir_hidraulica: bool = True,
    incluir_paginacao: bool = True,
    notas: str = "",
) -> dict:
    xa, xb = min(float(x0), float(x1)), max(float(x0), float(x1))
    ya, yb = min(float(y0), float(y1)), max(float(y0), float(y1))
    if xb - xa < 0.30:
        xb = xa + 1.0
    if yb - ya < 0.30:
        yb = ya + 1.0
    return {
        "id": f"DET.{idx:02d}",
        "ativo": True,
        "titulo": str(titulo or f"Detalhe {idx:02d}").strip()[:55],
        "origem": origem if origem in ("Planta Baixa", "Vista Interna", "Corte") else "Planta Baixa",
        "ambiente_ref": str(ambiente_ref or "").strip(),
        "x0": round(xa, 3),
        "y0": round(ya, 3),
        "x1": round(xb, 3),
        "y1": round(yb, 3),
        "escala": escala if escala in ESCALAS_DETALHE else "1:25",
        "formato_chamada": formato_chamada if formato_chamada in ("Retângulo Tracejado", "Círculo Tracejado") else "Retângulo Tracejado",
        "incluir_moveis": bool(incluir_moveis),
        "incluir_marmoraria": bool(incluir_marmoraria),
        "incluir_eletrica": bool(incluir_eletrica),
        "incluir_hidraulica": bool(incluir_hidraulica),
        "incluir_paginacao": bool(incluir_paginacao),
        "notas": str(notas or "").strip(),
    }
