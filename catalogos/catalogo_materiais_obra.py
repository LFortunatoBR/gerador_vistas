"""
Catálogo Técnico Persistente de Materiais de Obra e Revestimentos.

Integra e aprimora as bibliotecas originais (`biblioteca_materiais.json` e
`biblioteca_revestimentos.json`), adicionando dimensões normalizadas de tijolos/blocos,
espessuras, juntas e amarrações de revestimentos, coeficientes de rejunte, rendimentos
de argamassa colante (colagem simples vs dupla colagem) e sistema completo de pintura.
"""

import copy

# ==============================================================================
# BIBLIOTECA PADRÃO DE REVESTIMENTOS (BASEADA EM biblioteca_revestimentos.json)
# ==============================================================================
BIBLIOTECA_REVESTIMENTOS_PADRAO = [
    {
        "nome": "Portinari Mediterrâneo",
        "altura": 0.90,
        "largura": 0.90,
        "espessura_mm": 10.0,
        "junta_mm": 2.0,
        "amarracao_pct": 0,
        "unid_caixa": 2,
        "m2_caixa": 1.62,
        "m2_unitario": 0.81,
        "marca": "Portinari",
        "argamassa_rec": "Argamassa AC III Branca",
        "preco": 120.00,
    },
    {
        "nome": "Ms Barcelona Cristal Nat Ret",
        "altura": 0.90,
        "largura": 0.90,
        "espessura_mm": 10.0,
        "junta_mm": 2.0,
        "amarracao_pct": 0,
        "unid_caixa": 3,
        "m2_caixa": 2.42,
        "m2_unitario": 0.8067,
        "marca": "Portobello",
        "argamassa_rec": "Argamassa AC III Branca",
        "preco": 250.00,
    },
    {
        "nome": "Cetim Bianco Line Ret",
        "altura": 0.30,
        "largura": 0.60,
        "espessura_mm": 9.0,
        "junta_mm": 2.0,
        "amarracao_pct": 0,
        "unid_caixa": 12,
        "m2_caixa": 2.10,
        "m2_unitario": 0.175,
        "marca": "Portobello",
        "argamassa_rec": "Argamassa AC II",
        "preco": 140.00,
    },
    {
        "nome": "Metrô White",
        "altura": 0.10,
        "largura": 0.20,
        "espessura_mm": 7.5,
        "junta_mm": 2.0,
        "amarracao_pct": 50,
        "unid_caixa": 50,
        "m2_caixa": 1.00,
        "m2_unitario": 0.02,
        "marca": "Eliane",
        "argamassa_rec": "Argamassa AC II",
        "preco": 65.90,
    },
    {
        "nome": "Porcelanato Acetinado 60x60",
        "altura": 0.60,
        "largura": 0.60,
        "espessura_mm": 9.5,
        "junta_mm": 2.0,
        "amarracao_pct": 0,
        "unid_caixa": 4,
        "m2_caixa": 1.44,
        "m2_unitario": 0.36,
        "marca": "Genérica",
        "argamassa_rec": "Argamassa AC II",
        "preco": 80.00,
    },
    {
        "nome": "Porcelanato Amadeirado Régua 20x120",
        "altura": 0.20,
        "largura": 1.20,
        "espessura_mm": 10.0,
        "junta_mm": 2.0,
        "amarracao_pct": 25,
        "unid_caixa": 6,
        "m2_caixa": 1.44,
        "m2_unitario": 0.24,
        "marca": "Eliane",
        "argamassa_rec": "Argamassa AC III Branca",
        "preco": 165.00,
    },
    {
        "nome": "Porcelanato Grande Formato 120x120",
        "altura": 1.20,
        "largura": 1.20,
        "espessura_mm": 10.5,
        "junta_mm": 1.5,
        "amarracao_pct": 0,
        "unid_caixa": 2,
        "m2_caixa": 2.88,
        "m2_unitario": 1.44,
        "marca": "Portobello",
        "argamassa_rec": "Argamassa AC III Branca",
        "preco": 360.00,
    },
]

# ==============================================================================
# CATÁLOGO DE TIJOLOS / BLOCOS DE ALVENARIA (COM DIMENSÕES REAIS)
# ==============================================================================
CATALOGO_TIJOLOS_BLOCOS = {
    "Tijolo Cerâmico 8 Furos (9x19x19 cm)": {
        "espessura_m": 0.09,
        "altura_m": 0.19,
        "comprimento_m": 0.19,
        "junta_m": 0.015,
        "consumo_arg_m3_m2": 0.016,
        "perda_padrao_pct": 10.0,
        "preco_unit": 1.25,
        "unidade": "un",
        "marca": "Cerâmica Local",
    },
    "Bloco Cerâmico Vedação (11,5x14x24 cm)": {
        "espessura_m": 0.115,
        "altura_m": 0.14,
        "comprimento_m": 0.24,
        "junta_m": 0.015,
        "consumo_arg_m3_m2": 0.018,
        "perda_padrao_pct": 10.0,
        "preco_unit": 1.85,
        "unidade": "un",
        "marca": "Cerâmica Local",
    },
    "Bloco Cerâmico Vedação (11,5x19x29 cm)": {
        "espessura_m": 0.115,
        "altura_m": 0.19,
        "comprimento_m": 0.29,
        "junta_m": 0.015,
        "consumo_arg_m3_m2": 0.018,
        "perda_padrao_pct": 10.0,
        "preco_unit": 2.10,
        "unidade": "un",
        "marca": "Cerâmica Local",
    },
    "Bloco Cerâmico Estrutural (14x19x29 cm)": {
        "espessura_m": 0.14,
        "altura_m": 0.19,
        "comprimento_m": 0.29,
        "junta_m": 0.010,
        "consumo_arg_m3_m2": 0.017,
        "perda_padrao_pct": 8.0,
        "preco_unit": 3.40,
        "unidade": "un",
        "marca": "Cerâmica Estrutural",
    },
    "Bloco de Concreto Vedação (14x19x39 cm)": {
        "espessura_m": 0.14,
        "altura_m": 0.19,
        "comprimento_m": 0.39,
        "junta_m": 0.010,
        "consumo_arg_m3_m2": 0.015,
        "perda_padrao_pct": 7.0,
        "preco_unit": 4.90,
        "unidade": "un",
        "marca": "Artefatos Concreto",
    },
    "Tijolo Maciço Comum (5x10x20 cm - 1/2 vez)": {
        "espessura_m": 0.10,
        "altura_m": 0.05,
        "comprimento_m": 0.20,
        "junta_m": 0.015,
        "consumo_arg_m3_m2": 0.028,
        "perda_padrao_pct": 10.0,
        "preco_unit": 1.15,
        "unidade": "un",
        "marca": "Olaria",
    },
}

OPCOES_TIJOLOS_BLOCOS = list(CATALOGO_TIJOLOS_BLOCOS.keys())

# ==============================================================================
# COEFICIENTES DE REJUNTE E PREPARAÇÃO DE PINTURA (DE orcamento_revestimentos.py)
# ==============================================================================
TIPOS_REJUNTE = {
    "Cimentício (Normal)": {"coef": 1.75, "preco_kg": 12.00, "emb_kg": 1.0},
    "Acrílico": {"coef": 1.60, "preco_kg": 22.00, "emb_kg": 1.0},
    "Epóxi": {"coef": 1.55, "preco_kg": 48.00, "emb_kg": 1.0},
}

OPCOES_TIPO_REJUNTE = list(TIPOS_REJUNTE.keys())

SUPERFICIES_PINTURA = [
    "Reboco novo",
    "Reboco antigo",
    "Massa corrida existente",
    "Parede pintada",
    "Parede com pintura descascando",
    "Gesso",
    "Drywall",
    "Concreto",
    "Madeira",
    "Metal",
]


def sugerir_preparador_pintura(superficie: str) -> str:
    """Seleciona automaticamente o produto de preparação conforme o substrato."""
    if superficie in ("Reboco novo", "Gesso", "Drywall"):
        return "Selador Acrílico"
    if superficie in ("Reboco antigo", "Massa corrida existente", "Parede com pintura descascando", "Concreto"):
        return "Fundo Preparador"
    return "Nenhum"


# ==============================================================================
# BANCO DE DADOS PADRÃO DE MATERIAIS DE OBRA (BASEADO EM biblioteca_materiais.json)
# ==============================================================================
BIBLIOTECA_MATERIAIS_PADRAO = [
    {"codigo": "MAT_CIM_CP1", "categoria": "Aglomerante", "material": "Cimento CP I", "dimensao_emb": "50 kg", "unidade": "sc", "rendimento": "Varia (Traço)", "uso": "Uso geral, alvenaria sem propriedades especiais", "marca": "Votorantim", "preco": 35.00},
    {"codigo": "MAT_CIM_CP2", "categoria": "Aglomerante", "material": "Cimento CP II (F/E/Z)", "dimensao_emb": "50 kg", "unidade": "sc", "rendimento": "Varia (Traço)", "uso": "Versátil (reboco, contrapiso, concreto), menor calor de hidratação", "marca": "CSN", "preco": 38.00},
    {"codigo": "MAT_CIM_CP3", "categoria": "Aglomerante", "material": "Cimento CP III", "dimensao_emb": "50 kg", "unidade": "sc", "rendimento": "Varia (Traço)", "uso": "Ambientes agressivos, fundações, esgoto, proteção de armadura", "marca": "Nacional", "preco": 42.00},
    {"codigo": "MAT_CAL", "categoria": "Aglomerante", "material": "Cal Hidratada CH-I", "dimensao_emb": "20 kg", "unidade": "sc", "rendimento": "Varia (Traço)", "uso": "Argamassa de assentamento e emboço/reboco", "marca": "Itaú", "preco": 22.00},
    {"codigo": "MAT_AREIA", "categoria": "Agregado", "material": "Areia Média Lavada", "dimensao_emb": "1 m³", "unidade": "m³", "rendimento": "Conforme traço", "uso": "Concreto, assentamento, chapisco e emboço", "marca": "Areal", "preco": 145.00},
    {"codigo": "MAT_BRITA", "categoria": "Agregado", "material": "Brita 1 (Pedra Britada)", "dimensao_emb": "1 m³", "unidade": "m³", "rendimento": "Conforme traço", "uso": "Concreto de lajes, vigas e pilares", "marca": "Pedreira", "preco": 155.00},
    {"codigo": "MAT_ACO", "categoria": "Estrutura", "material": "Aço CA-50 / CA-60 (Estimado)", "dimensao_emb": "1 kg", "unidade": "kg", "rendimento": "~85 kg/m³ concreto", "uso": "Armadura estimada de pilares, vigas e lajes", "marca": "Gerdau", "preco": 8.90},
    {"codigo": "MAT_IMPERM", "categoria": "Aditivo", "material": "Aditivo Impermeabilizante", "dimensao_emb": "18 L", "unidade": "gl", "rendimento": "2 L / saco cimento", "uso": "Proteção de armaduras, reboco úmido e fundações", "marca": "Vedacit", "preco": 120.00},
    {"codigo": "MAT_AC1", "categoria": "Argamassa Colante", "material": "Argamassa AC I", "dimensao_emb": "20 kg", "unidade": "sc", "rendimento": "4,0 m²/sc (simples)", "uso": "Cerâmicas em áreas internas secas/úmidas", "marca": "Quartzolit", "preco": 18.00},
    {"codigo": "MAT_AC2", "categoria": "Argamassa Colante", "material": "Argamassa AC II", "dimensao_emb": "20 kg", "unidade": "sc", "rendimento": "3,5 m²/sc (dupla)", "uso": "Uso externo/interno, porcelanatos médios, pedras", "marca": "Votorantim", "preco": 32.00},
    {"codigo": "MAT_AC3", "categoria": "Argamassa Colante", "material": "Argamassa AC III Branca", "dimensao_emb": "20 kg", "unidade": "sc", "rendimento": "2,5 m²/sc (dupla 90x90)", "uso": "Porcelanatos grandes formatos (ex: Portinari), fachadas", "marca": "Portokoll", "preco": 65.00},
    {"codigo": "MAT_REJ_CIM", "categoria": "Rejunte", "material": "Rejunte Cimentício (Normal)", "dimensao_emb": "1 kg", "unidade": "kg", "rendimento": "Fórmula d=1,75", "uso": "Juntas cerâmicas e porcelanatos internos", "marca": "Quartzolit", "preco": 12.00},
    {"codigo": "MAT_REJ_ACR", "categoria": "Rejunte", "material": "Rejunte Acrílico", "dimensao_emb": "1 kg", "unidade": "kg", "rendimento": "Fórmula d=1,60", "uso": "Áreas molhadas, porcelanatos retificados", "marca": "Quartzolit", "preco": 22.00},
    {"codigo": "MAT_REJ_EPX", "categoria": "Rejunte", "material": "Rejunte Epóxi", "dimensao_emb": "1 kg", "unidade": "kg", "rendimento": "Fórmula d=1,55", "uso": "Box, cozinhas, máxima impermeabilidade", "marca": "Portokoll", "preco": 48.00},
    {"codigo": "MAT_SELADOR", "categoria": "Pintura", "material": "Selador Acrílico", "dimensao_emb": "18 L", "unidade": "lata", "rendimento": "180 m²/demão (10 m²/L)", "uso": "Preparação de reboco novo, gesso e drywall", "marca": "Suvinil", "preco": 210.00},
    {"codigo": "MAT_FUNDO", "categoria": "Pintura", "material": "Fundo Preparador", "dimensao_emb": "18 L", "unidade": "lata", "rendimento": "180 m²/demão (10 m²/L)", "uso": "Reboco antigo, pintura descascando, concreto", "marca": "Suvinil", "preco": 280.00},
    {"codigo": "MAT_MASSA", "categoria": "Pintura", "material": "Massa Corrida / Acrílica", "dimensao_emb": "25 kg", "unidade": "barrica", "rendimento": "25 m²/barrica (1 kg/m²)", "uso": "Nivelamento de paredes internas/externas", "marca": "Suvinil", "preco": 95.00},
    {"codigo": "MAT_TINTA_ACR", "categoria": "Pintura", "material": "Tinta Acrílica Premium", "dimensao_emb": "18 L", "unidade": "lata", "rendimento": "380 m²/demão (21 m²/L)", "uso": "Acabamento de alto padrão, alta lavabilidade", "marca": "Suvinil", "preco": 450.00},
    {"codigo": "MAT_TINTA_MIN", "categoria": "Pintura", "material": "Tinta Mineral Silicatada", "dimensao_emb": "18 L", "unidade": "lata", "rendimento": "200 m²/demão (11 m²/L)", "uso": "Respirável, evita bolhas, ideal para fachadas", "marca": "Keim", "preco": 600.00},
    {"codigo": "MAT_TIJ_8F", "categoria": "Alvenaria", "material": "Tijolo Cerâmico 8 Furos (9x19x19 cm)", "dimensao_emb": "9x19x19 cm", "unidade": "un", "rendimento": "~25 un/m²", "uso": "Alvenaria de vedação interna/externa", "marca": "Cerâmica Local", "preco": 1.25},
    {"codigo": "MAT_BL_115_14", "categoria": "Alvenaria", "material": "Bloco Cerâmico Vedação (11,5x14x24 cm)", "dimensao_emb": "11,5x14x24 cm", "unidade": "un", "rendimento": "~25,3 un/m²", "uso": "Alvenaria de vedação 15 cm acabada", "marca": "Cerâmica Local", "preco": 1.85},
    {"codigo": "MAT_BL_115", "categoria": "Alvenaria", "material": "Bloco Cerâmico Vedação (11,5x19x29 cm)", "dimensao_emb": "11,5x19x29 cm", "unidade": "un", "rendimento": "~16 un/m²", "uso": "Vedação espessura 15 cm acabada", "marca": "Cerâmica Local", "preco": 2.10},
    {"codigo": "MAT_BL_14C", "categoria": "Alvenaria", "material": "Bloco Cerâmico Estrutural (14x19x29 cm)", "dimensao_emb": "14x19x29 cm", "unidade": "un", "rendimento": "~16,7 un/m²", "uso": "Alvenaria estrutural / vedação robusta", "marca": "Cerâmica Estrutural", "preco": 3.40},
    {"codigo": "MAT_BL_CONC", "categoria": "Alvenaria", "material": "Bloco de Concreto Vedação (14x19x39 cm)", "dimensao_emb": "14x19x39 cm", "unidade": "un", "rendimento": "~12,5 un/m²", "uso": "Muros, fundações e alvenaria estrutural", "marca": "Artefatos", "preco": 4.90},
    {"codigo": "MAT_TELHA_COL", "categoria": "Cobertura", "material": "Telha Colonial Cerâmica", "dimensao_emb": "40x20 cm", "unidade": "un", "rendimento": "16 un/m²", "uso": "Cobertura residencial inclinada", "marca": "Cerâmica", "preco": 3.20},
    {"codigo": "MAT_TELHA_TRAP", "categoria": "Cobertura", "material": "Telha Metálica Trapezoidal", "dimensao_emb": "1,00 m²", "unidade": "m²", "rendimento": "1,00 m²/m²", "uso": "Cobertura metálica / baixa inclinação", "marca": "Galvalume", "preco": 58.00},
    {"codigo": "MAT_TELHA_SAND", "categoria": "Cobertura", "material": "Telha Termoacústica Sanduíche", "dimensao_emb": "1,00 m²", "unidade": "m²", "rendimento": "1,00 m²/m²", "uso": "Cobertura com isolamento térmico/acústico", "marca": "PIR/EPS", "preco": 115.00},
    {"codigo": "MAT_GESSO", "categoria": "Forro", "material": "Forro de Gesso Acartonado / Placa (Material)", "dimensao_emb": "1,00 m²", "unidade": "m²", "rendimento": "1,00 m²/m²", "uso": "Forro interno 1,5 cm + estrutura", "marca": "Knauf/Placo", "preco": 68.00},
]


def garantir_catalogos_obra_no_cfg(cfg_global: dict) -> dict:
    """Garante que bibliotecas de revestimentos, materiais e parâmetros de obra existam em cfg_global."""
    bloco = cfg_global.setdefault("materiais_obra", {})
    if not bloco.get("biblioteca_revestimentos"):
        bloco["biblioteca_revestimentos"] = copy.deepcopy(BIBLIOTECA_REVESTIMENTOS_PADRAO)
    else:
        for item in bloco["biblioteca_revestimentos"]:
            item.setdefault("espessura_mm", 10.0)
            item.setdefault("junta_mm", 2.0)
            item.setdefault("amarracao_pct", 0)
            item.setdefault(
                "argamassa_rec",
                "Argamassa AC III Branca"
                if max(float(item.get("altura", 0.6)), float(item.get("largura", 0.6))) >= 0.6
                else "Argamassa AC II",
            )
            if float(item.get("m2_unitario", 0.0)) <= 0:
                item["m2_unitario"] = round(float(item.get("altura", 0.6)) * float(item.get("largura", 0.6)), 4)

    if not bloco.get("biblioteca_materiais"):
        bloco["biblioteca_materiais"] = copy.deepcopy(BIBLIOTECA_MATERIAIS_PADRAO)

    params = bloco.setdefault("parametros_obra", {})
    params.setdefault("tijolo_padrao", OPCOES_TIJOLOS_BLOCOS[0])
    params.setdefault("pareamento_automatico_paredes", True)
    params.setdefault("paredes_dupla_face_dxf", True)
    params.setdefault("espessura_parede_m", 0.15)
    params.setdefault("espessura_chapisco_cm", 0.5)
    params.setdefault("espessura_emboco_cm", 2.0)
    params.setdefault("usar_impermeabilizante_reboco", False)
    params.setdefault("incluir_aco_estimado", False)
    params.setdefault("taxa_aco_kg_m3", 85.0)
    params.setdefault("perda_alvenaria_pct", 10.0)
    params.setdefault("perda_argamassa_pct", 10.0)
    params.setdefault("perda_concreto_pct", 8.0)
    params.setdefault("perda_telhado_pct", 8.0)
    params.setdefault("sacos_cimento_m3_concreto", 7.0)  # Traço 1:2:3
    params.setdefault("areia_m3_m3_concreto", 0.50)
    params.setdefault("brita_m3_m3_concreto", 0.80)

    pint = bloco.setdefault("parametros_pintura", {})
    pint.setdefault("superficie", "Reboco novo")
    pint.setdefault("produto_prep", "Selador Acrílico")
    pint.setdefault("prep_rend_m2_l", 10.0)
    pint.setdefault("prep_demaos", 1)
    pint.setdefault("prep_perda_pct", 10.0)
    pint.setdefault("usar_massa", True)
    pint.setdefault("massa_kg_m2", 1.0)
    pint.setdefault("massa_perda_pct", 10.0)
    pint.setdefault("tinta_material", "Tinta Acrílica Premium")
    pint.setdefault("tinta_rend_m2_l", 12.0)
    pint.setdefault("tinta_demaos", 2)
    pint.setdefault("tinta_perda_pct", 10.0)
    pint.setdefault("incluir_tetos_pintura", True)

    return bloco


def buscar_preco_material(cfg_global: dict, nome_material: str, padrao: float = 0.0) -> float:
    bloco = garantir_catalogos_obra_no_cfg(cfg_global)
    alvo = str(nome_material or "").strip().lower()
    for m in bloco["biblioteca_materiais"]:
        if str(m.get("material", "")).strip().lower() == alvo:
            return float(m.get("preco", padrao))
    for m in bloco["biblioteca_materiais"]:
        if alvo and alvo in str(m.get("material", "")).strip().lower():
            return float(m.get("preco", padrao))
    return float(padrao)
