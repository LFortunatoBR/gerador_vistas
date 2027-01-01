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
# FORMATOS DE FOLHA ABNT NBR 16752:2020 (A3, A2, A1 e A0 PAISAGEM) EM MILÍMETROS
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

ORDEM_FORMATOS_ABNT = ["A3", "A2", "A1", "A0"]

FORMATOS_FOLHA_ABNT = {
    "A3": {
        "nome": "A3 (420 × 297 mm)",
        "larg_mm": 420.0,
        "alt_mm": 297.0,
        "margem_esq": 25.0,
        "margem_dir": 10.0,
        "margem_sup": 10.0,
        "margem_inf": 10.0,
        "dobras_x": [135.0, 232.0],
        "dobras_y": [],
    },
    "A2": {
        "nome": "A2 (594 × 420 mm)",
        "larg_mm": 594.0,
        "alt_mm": 420.0,
        "margem_esq": 25.0,
        "margem_dir": 10.0,
        "margem_sup": 10.0,
        "margem_inf": 10.0,
        "dobras_x": [210.0, 409.0],
        "dobras_y": [297.0],
    },
    "A1": {
        "nome": "A1 (841 × 594 mm)",
        "larg_mm": 841.0,
        "alt_mm": 594.0,
        "margem_esq": 25.0,
        "margem_dir": 10.0,
        "margem_sup": 10.0,
        "margem_inf": 10.0,
        "dobras_x": [210.0, 395.0, 656.0],
        "dobras_y": [297.0],
    },
    "A0": {
        "nome": "A0 (1189 × 841 mm)",
        "larg_mm": 1189.0,
        "alt_mm": 841.0,
        "margem_esq": 25.0,
        "margem_dir": 10.0,
        "margem_sup": 10.0,
        "margem_inf": 10.0,
        "dobras_x": [210.0, 395.0, 580.0, 765.0, 1004.0],
        "dobras_y": [297.0, 594.0],
    },
}

MODOS_AJUSTE_FOLHA = [
    "Priorizar Escala (Aumentar Folha A3 ➔ A0 se não couber)",
    "Priorizar Folha (Ajustar Escala p/ Caber na Folha)",
    "Folha Fixa Manual (Sem Troca de Formato)",
]

# ==============================================================================
# TIPOGRAFIA ANOTATIVA ABNT NBR 16861 / ISO 3098 (ALTURAS MAIÚSCULAS EM MM NO PAPEL)
# ==============================================================================
PRESETS_TIPOGRAFIA_ABNT = {
    "ABNT Padrão (NBR 16861 — 1,8 a 2,5 mm)": {
        "ambientes_mm": 2.2,
        "subtitulo_amb_mm": 1.8,
        "cotas_mm": 2.0,
        "simbolos_mm": 1.8,
        "titulos_mm": 3.5,
        "tabelas_mm": 1.8,
    },
    "ABNT Conforto / Folha Grande (2,0 a 3,0 mm)": {
        "ambientes_mm": 2.6,
        "subtitulo_amb_mm": 2.0,
        "cotas_mm": 2.4,
        "simbolos_mm": 2.0,
        "titulos_mm": 4.0,
        "tabelas_mm": 2.0,
    },
    "Compacto A3 (1,3 a 1,8 mm)": {
        "ambientes_mm": 1.5,
        "subtitulo_amb_mm": 1.25,
        "cotas_mm": 1.45,
        "simbolos_mm": 1.25,
        "titulos_mm": 2.4,
        "tabelas_mm": 1.5,
    },
    "Personalizado (Manual em mm)": None,
}

# ==============================================================================
# ESCALAS ARQUITETÔNICAS NORMATIVAS (ABNT NBR 8196)
# ==============================================================================
ESCALAS_PLANTA = [
    "Auto (Melhor Escala ABNT)",
    "1:50",
    "1:75",
    "1:100",
    "1:125",
    "1:150",
    "1:200",
    "1:25",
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

ESCALAS_PADRAO_NUM = [10, 15, 20, 25, 50, 75, 100, 125, 150, 200, 250, 300, 500]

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
    "gesso_corte":       {"mm": 0.35, "mono": (0.05, 0.05, 0.05), "cor": (0.12, 0.23, 0.54), "dash": None,                 "desc": "Teto / Forro / Gesso mais baixo — linha cheia forte (0,35 mm)"},
    "gesso_medio":       {"mm": 0.25, "mono": (0.18, 0.18, 0.18), "cor": (0.01, 0.41, 0.63), "dash": None,                 "desc": "Teto / Forro nível intermediário e variação de altura (0,25 mm)"},
    "gesso_alto":        {"mm": 0.15, "mono": (0.35, 0.35, 0.35), "cor": (0.28, 0.38, 0.48), "dash": None,                 "desc": "Teto / Laje / Forro mais alto — linha cheia fina (0,15 mm)"},
    "gesso_oculto":      {"mm": 0.13, "mono": (0.42, 0.42, 0.42), "cor": (0.82, 0.15, 0.15), "dash": [2.2, 1.4],           "desc": "Gesso oculto / detalhe ou viga acima do forro (tracejada 0,13 mm)"},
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
        ("linha", "gesso_corte", "Teto / Forro / Gesso mais baixo — cheia forte (0,35 mm)"),
        ("linha", "gesso_medio", "Teto / Forro intermediário / degrau — cheia média (0,25 mm)"),
        ("linha", "gesso_alto", "Teto / Laje / Forro mais alto — cheia fina (0,15 mm)"),
        ("linha", "gesso_oculto", "Gesso oculto / detalhe acima do forro (tracejada 0,13 mm)"),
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
    "formato_folha_base": "A3",
    "modo_ajuste_folha": MODOS_AJUSTE_FOLHA[0],
    "permitir_rotacao_90": True,
    "incluir_paginacao_nas_vistas": True,
    "max_ambientes_vistas": 0,  # 0 = todos
}

TIPOGRAFIA_PADRAO = {
    "preset": "ABNT Padrão (NBR 16861 — 1,8 a 2,5 mm)",
    "fator_global": 1.00,
    "ambientes_mm": 2.2,
    "subtitulo_amb_mm": 1.8,
    "cotas_mm": 2.0,
    "simbolos_mm": 1.8,
    "titulos_mm": 3.5,
    "tabelas_mm": 1.8,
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
    tip = bloco.setdefault("tipografia", {})
    for k, v in TIPOGRAFIA_PADRAO.items():
        tip.setdefault(k, v)
    bloco.setdefault("fonte_arial_b64", "")
    bloco.setdefault("fonte_arial_bold_b64", "")
    return bloco


def mm_para_pt_cap(altura_mm: float, fator_global: float = 1.0) -> float:
    """
    Converte altura maiúscula normativa (cap-height em mm no papel, ABNT NBR 16861)
    para tamanho em pontos (pt) no ReportLab (Arial/Helvetica têm cap-height ≈ 0,72 × em).
    Ex.: 2,0 mm -> ~7,9 pt | 2,5 mm -> ~9,8 pt | 1,8 mm -> ~7,1 pt.
    """
    h_ef = max(0.9, float(altura_mm or 1.8)) * max(0.55, min(2.0, float(fator_global or 1.0)))
    pt = (h_ef * 72.0 / 25.4) / 0.72
    return round(max(3.6, min(28.0, pt)), 2)


def resolver_tipografia_pt(cfg_global: dict | None, formato_folha: str = "A3") -> dict[str, float]:
    """
    Retorna o dicionário pronto em pontos (`pt`) para cada categoria de texto no PDF,
    já respeitando o preset/manual em milímetros e o fator global configurados pelo usuário.
    """
    bloco = garantir_cfg_caderno_a3(cfg_global or {})
    tip = bloco["tipografia"]
    fg = float(tip.get("fator_global", 1.0) or 1.0)
    return {
        "ambientes_pt": mm_para_pt_cap(tip.get("ambientes_mm", 2.2), fg),
        "subtitulo_amb_pt": mm_para_pt_cap(tip.get("subtitulo_amb_mm", 1.8), fg),
        "cotas_pt": mm_para_pt_cap(tip.get("cotas_mm", 2.0), fg),
        "simbolos_pt": mm_para_pt_cap(tip.get("simbolos_mm", 1.8), fg),
        "titulos_pt": mm_para_pt_cap(tip.get("titulos_mm", 3.5), fg),
        "tabelas_pt": mm_para_pt_cap(tip.get("tabelas_mm", 1.8), fg),
        "fator_global": fg,
    }


def obter_dimensoes_folha_abnt(formato: str = "A3", com_legenda: bool = True, reserva_rodape_mm: float = 12.0) -> dict:
    """
    Retorna dimensões exatas da folha ABNT (`A3`, `A2`, `A1`, `A0`) e a área útil do viewport
    (já descontando margens normativas, carimbo `178 × 48 mm` e coluna lateral de legenda `86 mm`).
    """
    cod = str(formato or "A3").strip().upper()
    if cod not in FORMATOS_FOLHA_ABNT:
        cod = "A3"
    spec = FORMATOS_FOLHA_ABNT[cod]
    larg = float(spec["larg_mm"])
    alt = float(spec["alt_mm"])
    xL = float(spec["margem_esq"])
    xR = larg - float(spec["margem_dir"])
    yB = float(spec["margem_inf"])
    yT = alt - float(spec["margem_sup"])

    vp_x = xL + 3.0
    vp_y = yB + CARIMBO_ALT_MM + 4.0
    x_dir_lim = (xR - LEGENDA_LARG_MM - 3.0) if com_legenda else (xR - 3.0)
    vp_w = max(80.0, x_dir_lim - vp_x)
    vp_h = max(80.0, (yT - 4.0) - vp_y)
    return {
        "formato": cod,
        "larg_mm": larg,
        "alt_mm": alt,
        "xL": xL,
        "xR": xR,
        "yB": yB,
        "yT": yT,
        "vp_x": vp_x,
        "vp_y": vp_y,
        "vp_w": vp_w,
        "vp_h": vp_h,
        "vp_full_w": max(100.0, (xR - 3.0) - vp_x),
        "draw_w": max(60.0, vp_w - 14.0),
        "draw_h": max(60.0, vp_h - reserva_rodape_mm - 10.0),
        "dobras_x": list(spec["dobras_x"]),
        "dobras_y": list(spec["dobras_y"]),
    }


def _parse_escala_den(escala_pref: str) -> int | None:
    s = str(escala_pref or "").strip()
    if ":" in s:
        try:
            d = int(s.split(":")[1].strip())
            if d >= 5:
                return d
        except Exception:
            pass
    return None


def _melhor_escala_na_area(w_m: float, h_m: float, area_w_mm: float, area_h_mm: float) -> int:
    w_req = max(0.4, float(w_m))
    h_req = max(0.4, float(h_m))
    esc_min = max((w_req * 1000.0) / max(20.0, area_w_mm * 0.92), (h_req * 1000.0) / max(20.0, area_h_mm * 0.90))
    for esc in ESCALAS_PADRAO_NUM:
        if esc >= esc_min:
            return esc
    return int(math.ceil(esc_min / 25.0) * 25)


def resolver_folha_e_escala_abnt(
    w_m: float,
    h_m: float,
    escala_pref: str = "Auto (Melhor Escala ABNT)",
    modo_ajuste: str | None = None,
    formato_base: str = "A3",
    com_legenda: bool = True,
    reserva_rodape_mm: float = 12.0,
    permitir_rot90: bool = True,
    folga_m: float = 2.4,
) -> dict:
    """
    Motor inteligente de decisão Folha ABNT (A3 ➔ A2 ➔ A1 ➔ A0) × Escala (1:25 .. 1:500):
      - Se `Priorizar Escala` e o usuário escolheu escala fixa (ex.: `1:50`, `1:75`, `1:100`):
        testa a folha base e sobe automaticamente para `A2`, `A1` ou `A0` até o desenho caber
        inteiro com folga para cotas, cortes e Norte (testando 90° se permitido).
      - Se `Priorizar Folha` (ou escala = Auto): mantém a folha base escolhida e calcula
        a melhor escala ABNT que faz o desenho caber inteiramente (testando 90° se melhorar a escala).
      - Se `Folha Fixa Manual`: mantém a folha base; se a escala fixa não couber, avisa e ajusta.
    """
    w_eff = max(0.5, float(w_m) + float(folga_m))
    h_eff = max(0.5, float(h_m) + float(folga_m))
    base_cod = str(formato_base or "A3").strip().upper()
    if base_cod not in FORMATOS_FOLHA_ABNT:
        base_cod = "A3"
    idx_base = ORDEM_FORMATOS_ABNT.index(base_cod)
    modo_s = str(modo_ajuste or MODOS_AJUSTE_FOLHA[0])
    den_fixo = _parse_escala_den(escala_pref)

    def _cabe(dim_d: dict, den: int, rot90: bool) -> bool:
        ww = (h_eff if rot90 else w_eff) * (1000.0 / float(den))
        hh = (w_eff if rot90 else h_eff) * (1000.0 / float(den))
        return ww <= dim_d["draw_w"] * 0.96 and hh <= dim_d["draw_h"] * 0.94

    # CASO 1: Escala fixa + Priorizar Escala (sobe de A3 até A0!)
    if den_fixo is not None and "Priorizar Escala" in modo_s:
        for cod in ORDEM_FORMATOS_ABNT[idx_base:]:
            dim_c = obter_dimensoes_folha_abnt(cod, com_legenda=com_legenda, reserva_rodape_mm=reserva_rodape_mm)
            if _cabe(dim_c, den_fixo, False):
                prom = cod != base_cod
                return {
                    **dim_c,
                    "escala_den": den_fixo,
                    "escala_str": f"1:{den_fixo}",
                    "rot90": False,
                    "coube": True,
                    "promovida": prom,
                    "alerta": f"Folha ampliada {base_cod}➔{cod} p/ caber em 1:{den_fixo}" if prom else "",
                }
            if permitir_rot90 and _cabe(dim_c, den_fixo, True):
                prom = cod != base_cod
                return {
                    **dim_c,
                    "escala_den": den_fixo,
                    "escala_str": f"1:{den_fixo}",
                    "rot90": True,
                    "coube": True,
                    "promovida": prom,
                    "alerta": (f"Folha ampliada {base_cod}➔{cod} (Rot. 90°) p/ 1:{den_fixo}" if prom else f"Rot. 90° p/ caber em {cod} 1:{den_fixo}"),
                }

        dim_a0 = obter_dimensoes_folha_abnt("A0", com_legenda=com_legenda, reserva_rodape_mm=reserva_rodape_mm)
        den_n = _melhor_escala_na_area(w_eff, h_eff, dim_a0["draw_w"], dim_a0["draw_h"])
        den_r = _melhor_escala_na_area(h_eff, w_eff, dim_a0["draw_w"], dim_a0["draw_h"]) if permitir_rot90 else den_n + 999
        usa_r = permitir_rot90 and den_r < den_n
        den_ok = den_r if usa_r else den_n
        return {
            **dim_a0,
            "escala_den": den_ok,
            "escala_str": f"1:{den_ok}",
            "rot90": usa_r,
            "coube": False,
            "promovida": base_cod != "A0",
            "alerta": f"⚠️ 1:{den_fixo} excede A0 — ajustado p/ A0 em 1:{den_ok}",
        }

    # CASO 2: Priorizar Folha / Folha Fixa / Escala Automática
    dim_b = obter_dimensoes_folha_abnt(base_cod, com_legenda=com_legenda, reserva_rodape_mm=reserva_rodape_mm)
    if den_fixo is not None:
        if _cabe(dim_b, den_fixo, False):
            return {**dim_b, "escala_den": den_fixo, "escala_str": f"1:{den_fixo}", "rot90": False, "coube": True, "promovida": False, "alerta": ""}
        if permitir_rot90 and _cabe(dim_b, den_fixo, True):
            return {**dim_b, "escala_den": den_fixo, "escala_str": f"1:{den_fixo}", "rot90": True, "coube": True, "promovida": False, "alerta": f"Rot. 90° p/ caber em {base_cod} 1:{den_fixo}"}
        den_n = _melhor_escala_na_area(w_eff, h_eff, dim_b["draw_w"], dim_b["draw_h"])
        den_r = _melhor_escala_na_area(h_eff, w_eff, dim_b["draw_w"], dim_b["draw_h"]) if permitir_rot90 else den_n + 999
        usa_r = permitir_rot90 and den_r < den_n
        den_ok = den_r if usa_r else den_n
        return {
            **dim_b,
            "escala_den": den_ok,
            "escala_str": f"1:{den_ok}",
            "rot90": usa_r,
            "coube": False,
            "promovida": False,
            "alerta": f"⚠️ 1:{den_fixo} não cabe em {base_cod} — ajustado p/ 1:{den_ok}" + (" (Rot. 90°)" if usa_r else ""),
        }

    den_n = _melhor_escala_na_area(w_eff, h_eff, dim_b["draw_w"], dim_b["draw_h"])
    den_r = _melhor_escala_na_area(h_eff, w_eff, dim_b["draw_w"], dim_b["draw_h"]) if permitir_rot90 else den_n + 999
    usa_r = permitir_rot90 and den_r < den_n
    den_ok = den_r if usa_r else den_n
    return {
        **dim_b,
        "escala_den": den_ok,
        "escala_str": f"1:{den_ok}",
        "rot90": usa_r,
        "coube": True,
        "promovida": False,
        "alerta": f"Rot. 90° (melhor escala em {base_cod})" if usa_r else "",
    }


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
