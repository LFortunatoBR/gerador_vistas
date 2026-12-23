"""
Catálogo puro de Forros de Gesso Complexos, Iluminação (LED, Spots, Plafons)
e Climatização / Infraestrutura (Ar-Condicionado / HVAC).

Edite este arquivo para adicionar novos tipos de luminárias, fitas LED, perfis
de sanca ou modelos de ar-condicionado sem mexer nos motores de cálculo ou 3D.
"""

# ------------------------------------------------------------------------------
# GESSO COMPLEXO (REBAIXOS, SANCAS, CORTINEIROS, RASGOS DE LUZ)
# ------------------------------------------------------------------------------
OPCOES_TIPO_GESSO = [
    "Forro Liso Rebaixado",
    "Sanca Aberta (Luz Indireta)",
    "Sanca Fechada",
    "Sanca Invertida / Tabica Perimetral",
    "Cortineiro Iluminado",
    "Rasgo de Luz / Perfil Embutido",
    "Ilha / Nuvem de Gesso Flutuante",
]

PRESETS_GESSO = {
    "Forro Liso Rebaixado": {
        "rebaixo_m": 0.20, "espessura_m": 0.015, "largura_faixa": 0.0,
        "altura_testeira": 0.12, "tem_led_indireto": False, "potencia_led_wm": 0.0, "fluxo_led_lmm": 0.0,
    },
    "Sanca Aberta (Luz Indireta)": {
        "rebaixo_m": 0.22, "espessura_m": 0.015, "largura_faixa": 0.35,
        "altura_testeira": 0.14, "tem_led_indireto": True, "potencia_led_wm": 14.4, "fluxo_led_lmm": 1200.0,
    },
    "Sanca Fechada": {
        "rebaixo_m": 0.22, "espessura_m": 0.015, "largura_faixa": 0.40,
        "altura_testeira": 0.15, "tem_led_indireto": False, "potencia_led_wm": 0.0, "fluxo_led_lmm": 0.0,
    },
    "Sanca Invertida / Tabica Perimetral": {
        "rebaixo_m": 0.20, "espessura_m": 0.015, "largura_faixa": 0.12,
        "altura_testeira": 0.12, "tem_led_indireto": True, "potencia_led_wm": 9.6, "fluxo_led_lmm": 850.0,
    },
    "Cortineiro Iluminado": {
        "rebaixo_m": 0.20, "espessura_m": 0.015, "largura_faixa": 0.18,
        "altura_testeira": 0.16, "tem_led_indireto": True, "potencia_led_wm": 9.6, "fluxo_led_lmm": 850.0,
    },
    "Rasgo de Luz / Perfil Embutido": {
        "rebaixo_m": 0.20, "espessura_m": 0.015, "largura_faixa": 0.08,
        "altura_testeira": 0.08, "tem_led_indireto": True, "potencia_led_wm": 18.0, "fluxo_led_lmm": 1600.0,
    },
    "Ilha / Nuvem de Gesso Flutuante": {
        "rebaixo_m": 0.25, "espessura_m": 0.025, "largura_faixa": 0.45,
        "altura_testeira": 0.10, "tem_led_indireto": True, "potencia_led_wm": 14.4, "fluxo_led_lmm": 1200.0,
    },
}

# ------------------------------------------------------------------------------
# ILUMINAÇÃO (SPOTS, PLAFONS, FITAS/PERFIS DE LED, PENDENTES, ARANDELAS)
# ------------------------------------------------------------------------------
OPCOES_TEMPERATURA_COR = [
    "2700K (Quente Aconchegante)",
    "3000K (Branco Quente)",
    "4000K (Branco Neutro)",
    "6500K (Branco Frio)",
]

CATALOGO_LUMINARIAS = {
    "Spot Embutido MR16 5W": {
        "forma": "ponto", "potencia_w": 5.0, "fluxo_lm": 400.0, "diametro_m": 0.09,
        "altura_m": 0.04, "tensao": "Bivolt", "temp_cor": "3000K (Branco Quente)", "linear": False,
    },
    "Spot Embutido DICROICA 7W": {
        "forma": "ponto", "potencia_w": 7.0, "fluxo_lm": 560.0, "diametro_m": 0.10,
        "altura_m": 0.04, "tensao": "Bivolt", "temp_cor": "3000K (Branco Quente)", "linear": False,
    },
    "Spot Duplo Embutido 14W": {
        "forma": "retangular", "potencia_w": 14.0, "fluxo_lm": 1120.0, "diametro_m": 0.20,
        "altura_m": 0.05, "tensao": "Bivolt", "temp_cor": "3000K (Branco Quente)", "linear": False,
    },
    "Plafon LED Embutir 18W (22x22)": {
        "forma": "quadrado", "potencia_w": 18.0, "fluxo_lm": 1440.0, "diametro_m": 0.22,
        "altura_m": 0.03, "tensao": "Bivolt", "temp_cor": "4000K (Branco Neutro)", "linear": False,
    },
    "Plafon LED Embutir 24W (30x30)": {
        "forma": "quadrado", "potencia_w": 24.0, "fluxo_lm": 2040.0, "diametro_m": 0.30,
        "altura_m": 0.03, "tensao": "Bivolt", "temp_cor": "4000K (Branco Neutro)", "linear": False,
    },
    "Painel LED Embutir 36W (60x30)": {
        "forma": "retangular", "potencia_w": 36.0, "fluxo_lm": 3240.0, "diametro_m": 0.60,
        "altura_m": 0.03, "tensao": "Bivolt", "temp_cor": "4000K (Branco Neutro)", "linear": False,
    },
    "Pendente Decorativo 12W": {
        "forma": "pendente", "potencia_w": 12.0, "fluxo_lm": 960.0, "diametro_m": 0.28,
        "altura_m": 0.55, "tensao": "Bivolt", "temp_cor": "2700K (Quente Aconchegante)", "linear": False,
    },
    "Arandela Parede 8W": {
        "forma": "arandela", "potencia_w": 8.0, "fluxo_lm": 640.0, "diametro_m": 0.14,
        "altura_m": 0.22, "tensao": "Bivolt", "temp_cor": "3000K (Branco Quente)", "linear": False,
    },
    "Fita LED 12V 9.6W/m (Indireta)": {
        "forma": "linear", "potencia_w": 9.6, "fluxo_lm": 850.0, "diametro_m": 0.02,
        "altura_m": 0.02, "tensao": "12V", "temp_cor": "3000K (Branco Quente)", "linear": True,
    },
    "Fita LED 24V 14.4W/m (Sanca / Perfil)": {
        "forma": "linear", "potencia_w": 14.4, "fluxo_lm": 1250.0, "diametro_m": 0.025,
        "altura_m": 0.02, "tensao": "24V", "temp_cor": "3000K (Branco Quente)", "linear": True,
    },
    "Perfil LED Embutido 24V 18W/m": {
        "forma": "linear", "potencia_w": 18.0, "fluxo_lm": 1620.0, "diametro_m": 0.035,
        "altura_m": 0.025, "tensao": "24V", "temp_cor": "4000K (Branco Neutro)", "linear": True,
    },
}

OPCOES_LUMINARIAS = list(CATALOGO_LUMINARIAS.keys())

# Iluminância recomendada (lux) conforme NBR ISO/CIE 8995-1 / prática residencial
LUX_ALVO_POR_AMBIENTE = [
    (("COZINH", "GOURMET", "COPA"), 300.0, "Cozinha / Bancada (NBR 8995-1: 300 lux)"),
    (("ESCRIT", "HOME OFFICE", "ESTUD", "ATELIE"), 500.0, "Trabalho / Leitura (NBR 8995-1: 500 lux)"),
    (("BANH", "LAVAB", "SUITE WC", "WC"), 200.0, "Banheiro / Lavabo (200 lux)"),
    (("LAVAND", "SERVIC", "AREA DE SERV"), 200.0, "Lavanderia / Serviço (200 lux)"),
    (("QUARTO", "DORMIT", "SUITE"), 150.0, "Quarto / Dormitório (150 lux)"),
    (("SALA", "ESTAR", "JANTAR", "LIVING", "HOME"), 150.0, "Sala de Estar / Jantar (150 lux)"),
    (("CIRCUL", "CORRED", "HALL", "ESCAD"), 100.0, "Circulação / Hall (100 lux)"),
    (("GARAG", "VARAND", "SACAD", "EXTER"), 100.0, "Garagem / Varanda (100 lux)"),
]

# ------------------------------------------------------------------------------
# INFRAESTRUTURA HVAC (AR-CONDICIONADO / RESFRIAMENTO)
# ------------------------------------------------------------------------------
CATALOGO_HVAC = {
    "Split Hi-Wall 9.000 BTU/h Inverter": {
        "tipo": "evaporadora", "btu": 9000, "potencia_w": 820, "tensao": "220V", "disjuntor_a": 10,
        "largura": 0.80, "profundidade": 0.21, "altura": 0.29, "z_padrao": 2.30,
    },
    "Split Hi-Wall 12.000 BTU/h Inverter": {
        "tipo": "evaporadora", "btu": 12000, "potencia_w": 1080, "tensao": "220V", "disjuntor_a": 16,
        "largura": 0.85, "profundidade": 0.22, "altura": 0.30, "z_padrao": 2.30,
    },
    "Split Hi-Wall 18.000 BTU/h Inverter": {
        "tipo": "evaporadora", "btu": 18000, "potencia_w": 1650, "tensao": "220V", "disjuntor_a": 16,
        "largura": 0.98, "profundidade": 0.23, "altura": 0.32, "z_padrao": 2.30,
    },
    "Split Hi-Wall 24.000 BTU/h Inverter": {
        "tipo": "evaporadora", "btu": 24000, "potencia_w": 2200, "tensao": "220V", "disjuntor_a": 20,
        "largura": 1.10, "profundidade": 0.25, "altura": 0.33, "z_padrao": 2.30,
    },
    "Split Hi-Wall 30.000 BTU/h Inverter": {
        "tipo": "evaporadora", "btu": 30000, "potencia_w": 2850, "tensao": "220V", "disjuntor_a": 25,
        "largura": 1.25, "profundidade": 0.26, "altura": 0.35, "z_padrao": 2.30,
    },
    "Cassete 4 Vias Embutido 18.000 BTU/h": {
        "tipo": "evaporadora_teto", "btu": 18000, "potencia_w": 1680, "tensao": "220V", "disjuntor_a": 16,
        "largura": 0.84, "profundidade": 0.84, "altura": 0.24, "z_padrao": 2.65,
    },
    "Cassete 4 Vias Embutido 24.000 BTU/h": {
        "tipo": "evaporadora_teto", "btu": 24000, "potencia_w": 2250, "tensao": "220V", "disjuntor_a": 20,
        "largura": 0.84, "profundidade": 0.84, "altura": 0.26, "z_padrao": 2.65,
    },
    "Cassete 4 Vias Embutido 36.000 BTU/h": {
        "tipo": "evaporadora_teto", "btu": 36000, "potencia_w": 3400, "tensao": "220V", "disjuntor_a": 25,
        "largura": 0.95, "profundidade": 0.95, "altura": 0.29, "z_padrao": 2.65,
    },
    "Condensadora Externa (Unidade Condensadora)": {
        "tipo": "condensadora", "btu": 0, "potencia_w": 0, "tensao": "220V", "disjuntor_a": 20,
        "largura": 0.78, "profundidade": 0.32, "altura": 0.56, "z_padrao": 0.10,
    },
}

OPCOES_HVAC = list(CATALOGO_HVAC.keys())

CAPACIDADES_COMERCIAIS_BTU = [9000, 12000, 18000, 24000, 30000, 36000, 48000, 60000]

OPCOES_INSOLACAO_AMBIENTE = [
    "Sombra / Pouco Sol",
    "Sol da Manhã (Leste)",
    "Sol da Tarde (Oeste / Norte Forte)",
]
