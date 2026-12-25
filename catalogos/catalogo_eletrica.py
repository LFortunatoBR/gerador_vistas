"""
Catálogo Técnico de Equipamentos Elétricos, Eletrônicos e Tabelas ABNT NBR 5410.

Edite este arquivo para acrescentar novos eletrodomésticos, cargas especiais ou
parâmetros normativos sem alterar os cálculos em `motores/motor_eletrica_nbr5410.py`.
"""

# ==============================================================================
# SISTEMAS DE FORNECIMENTO (CONCESSIONÁRIA)
# ==============================================================================
OPCOES_SISTEMA_FORNECIMENTO = [
    "Monofásico 127V (F+N+T)",
    "Monofásico 220V (F+N+T)",
    "Bifásico 127/220V (2F+N+T)",
    "Trifásico 127/220V (3F+N+T)",
    "Trifásico 220/380V (3F+N+T)",
]

INFO_SISTEMA_FORNECIMENTO = {
    "Monofásico 127V (F+N+T)": {"n_fases": 1, "v_fn": 127.0, "v_ff": 127.0, "polos_geral": 1, "polos_idr": 2, "mod_dps": 2, "tensoes_disp": [127]},
    "Monofásico 220V (F+N+T)": {"n_fases": 1, "v_fn": 220.0, "v_ff": 220.0, "polos_geral": 1, "polos_idr": 2, "mod_dps": 2, "tensoes_disp": [220]},
    "Bifásico 127/220V (2F+N+T)": {"n_fases": 2, "v_fn": 127.0, "v_ff": 220.0, "polos_geral": 2, "polos_idr": 4, "mod_dps": 3, "tensoes_disp": [127, 220]},
    "Trifásico 127/220V (3F+N+T)": {"n_fases": 3, "v_fn": 127.0, "v_ff": 220.0, "polos_geral": 3, "polos_idr": 4, "mod_dps": 4, "tensoes_disp": [127, 220]},
    "Trifásico 220/380V (3F+N+T)": {"n_fases": 3, "v_fn": 220.0, "v_ff": 380.0, "polos_geral": 3, "polos_idr": 4, "mod_dps": 4, "tensoes_disp": [220, 380]},
}

DISJUNTORES_ENTRADA_A = [32, 40, 50, 63, 70, 80, 100, 125, 150, 175, 200]
DISJUNTORES_DIN_A = [10, 16, 20, 25, 32, 40, 50, 63, 70, 80, 100, 125]

# ==============================================================================
# TABELAS ABNT NBR 5410 (COBRE PVC 70°C — MÉTODO B1 EM ELETRODUTO EMBUTIDO)
# ==============================================================================
# Tabela 36 (NBR 5410): Capacidade de condução Iz (A) p/ 2 condutores carregados e 3 condutores carregados
SECOES_COMERCIAIS_MM2 = [1.5, 2.5, 4.0, 6.0, 10.0, 16.0, 25.0, 35.0, 50.0, 70.0]

AMPACIDADE_B1_PVC_2C = {
    1.5: 17.5,
    2.5: 24.0,
    4.0: 32.0,
    6.0: 41.0,
    10.0: 57.0,
    16.0: 76.0,
    25.0: 101.0,
    35.0: 125.0,
    50.0: 151.0,
    70.0: 192.0,
}

AMPACIDADE_B1_PVC_3C = {
    1.5: 15.5,
    2.5: 21.0,
    4.0: 28.0,
    6.0: 36.0,
    10.0: 50.0,
    16.0: 68.0,
    25.0: 89.0,
    35.0: 110.0,
    50.0: 134.0,
    70.0: 171.0,
}

# Diâmetro externo aproximado (mm) de cabo flexível 450/750V PVC (NBR NM 247-3) para cálculo de taxa de ocupação (<= 40%)
DIAMETRO_EXTERNO_CABO_MM = {
    1.5: 3.0,
    2.5: 3.6,
    4.0: 4.3,
    6.0: 5.0,
    10.0: 6.4,
    16.0: 7.7,
    25.0: 9.6,
    35.0: 11.0,
    50.0: 13.2,
    70.0: 15.3,
}

# Eletrodutos corrugados / PVC rígido comerciais (DN mm -> diâmetro interno útil aproximado em mm)
ELETRODUTOS_COMERCIAIS_MM = [
    (20, 15.2, '20 mm (1/2")'),
    (25, 19.6, '25 mm (3/4")'),
    (32, 26.0, '32 mm (1")'),
    (40, 32.8, '40 mm (1.1/4")'),
    (50, 41.0, '50 mm (1.1/2")'),
    (63, 52.0, '63 mm (2")'),
]

# Tamanhos comerciais padrão de quadros de distribuição DIN (com barramentos N e PE separados)
QUADROS_DIN_COMERCIAIS = [
    (6, "Quadro DIN 6/8 módulos (Embutir/Sobrepor) c/ barramentos N + PE"),
    (12, "Quadro DIN 12 módulos (Embutir/Sobrepor) c/ barramentos N + PE"),
    (16, "Quadro DIN 16/18 módulos (Embutir/Sobrepor) c/ barramentos N + PE"),
    (24, "Quadro DIN 24 módulos (Embutir/Sobrepor) c/ barramentos N + PE"),
    (36, "Quadro DIN 36 módulos (Embutir/Sobrepor) c/ barramentos N + PE"),
    (48, "Quadro DIN 48 módulos (Embutir/Sobrepor) c/ barramentos N + PE"),
    (54, "Quadro DIN 54 módulos (Embutir/Sobrepor) c/ barramentos N + PE"),
    (60, "Quadro DIN 60 módulos (Embutir/Sobrepor) c/ barramentos N + PE"),
    (72, "Quadro DIN 72 módulos (Embutir/Sobrepor) c/ barramentos N + PE"),
    (96, "Quadro DIN 96 módulos / Painel Metálico c/ barramentos N + PE"),
]

# ==============================================================================
# CATÁLOGO AMPLO DE EQUIPAMENTOS ELÉTRICOS & ELETRÔNICOS (BASE DE CARGAS)
# Campos:
#   potencia_w: potência nominal típica (W)
#   fp: fator de potência típico
#   tensao_pref: 127 ou 220 (ajustado automaticamente ao sistema)
#   tipo_circuito: "TUG", "TUE", "ILUMINACAO", "HVAC"
#   dedicado: True quando exige/recomenda circuito exclusivo (NBR 5410 item 9.5.3)
#   curva: "B" (resistivo/iluminação) ou "C" (indutivo/motores/fontes)
#   categoria: agrupamento para organização
# ==============================================================================
CATALOGO_EQUIPAMENTOS_ELETRICOS = {
    # --- TOMADAS DE USO GERAL (TUG) & ELETRÔNICOS ---
    "Tomada de Uso Geral (TUG 100 VA)": {"potencia_w": 100, "fp": 0.92, "tensao_pref": 127, "tipo_circuito": "TUG", "dedicado": False, "curva": "C", "categoria": "TUG / Geral"},
    "Tomada Cozinha / Bancada (TUG 600 VA)": {"potencia_w": 600, "fp": 0.92, "tensao_pref": 127, "tipo_circuito": "TUG", "dedicado": False, "curva": "C", "categoria": "Cozinha"},
    "Smart TV Grande (65\" a 85\" OLED/QLED)": {"potencia_w": 320, "fp": 0.92, "tensao_pref": 127, "tipo_circuito": "TUG", "dedicado": False, "curva": "C", "categoria": "Sala / Mídia"},
    "Smart TV Média (43\" a 55\")": {"potencia_w": 160, "fp": 0.92, "tensao_pref": 127, "tipo_circuito": "TUG", "dedicado": False, "curva": "C", "categoria": "Sala / Mídia"},
    "Home Theater / Soundbar + Subwoofer": {"potencia_w": 350, "fp": 0.90, "tensao_pref": 127, "tipo_circuito": "TUG", "dedicado": False, "curva": "C", "categoria": "Sala / Mídia"},
    "PlayStation 5 / Xbox Series X (Console)": {"potencia_w": 250, "fp": 0.95, "tensao_pref": 127, "tipo_circuito": "TUG", "dedicado": False, "curva": "C", "categoria": "Sala / Mídia"},
    "Desktop / PC Workstation / Gamer (Fonte 750W)": {"potencia_w": 650, "fp": 0.95, "tensao_pref": 127, "tipo_circuito": "TUG", "dedicado": False, "curva": "C", "categoria": "Home Office / TI"},
    "Setup Home Office (Notebook + 2 Monitores)": {"potencia_w": 220, "fp": 0.92, "tensao_pref": 127, "tipo_circuito": "TUG", "dedicado": False, "curva": "C", "categoria": "Home Office / TI"},
    "Roteador / Modem Fibra / Rack TI / Nobreak": {"potencia_w": 180, "fp": 0.90, "tensao_pref": 127, "tipo_circuito": "TUG", "dedicado": False, "curva": "C", "categoria": "Home Office / TI"},
    "Impressora Laser / Multifuncional": {"potencia_w": 600, "fp": 0.90, "tensao_pref": 127, "tipo_circuito": "TUG", "dedicado": False, "curva": "C", "categoria": "Home Office / TI"},
    "Carregador Celular / USB / Abajur": {"potencia_w": 60, "fp": 0.90, "tensao_pref": 127, "tipo_circuito": "TUG", "dedicado": False, "curva": "B", "categoria": "TUG / Geral"},
    "Ventilador de Teto / Coluna": {"potencia_w": 130, "fp": 0.85, "tensao_pref": 127, "tipo_circuito": "TUG", "dedicado": False, "curva": "C", "categoria": "Climatização"},
    "Aspirador de Pó / Robô Aspirador": {"potencia_w": 1200, "fp": 0.90, "tensao_pref": 127, "tipo_circuito": "TUG", "dedicado": False, "curva": "C", "categoria": "TUG / Geral"},

    # --- COZINHA & ÁREA GOURMET ---
    "Geladeira Side-by-Side / French Door": {"potencia_w": 450, "fp": 0.85, "tensao_pref": 127, "tipo_circuito": "TUE", "dedicado": True, "curva": "C", "categoria": "Cozinha"},
    "Geladeira Duplex / Inverse Frost-Free": {"potencia_w": 300, "fp": 0.85, "tensao_pref": 127, "tipo_circuito": "TUE", "dedicado": True, "curva": "C", "categoria": "Cozinha"},
    "Freezer Vertical / Cervejeira / Adega": {"potencia_w": 320, "fp": 0.85, "tensao_pref": 127, "tipo_circuito": "TUG", "dedicado": False, "curva": "C", "categoria": "Cozinha"},
    "Forno Micro-ondas (30L a 38L)": {"potencia_w": 1500, "fp": 0.92, "tensao_pref": 127, "tipo_circuito": "TUE", "dedicado": True, "curva": "C", "categoria": "Cozinha"},
    "Forno Elétrico de Embutir (60L a 80L)": {"potencia_w": 3000, "fp": 1.00, "tensao_pref": 220, "tipo_circuito": "TUE", "dedicado": True, "curva": "B", "categoria": "Cozinha"},
    "Forno Elétrico de Bancada (45L)": {"potencia_w": 1800, "fp": 1.00, "tensao_pref": 127, "tipo_circuito": "TUE", "dedicado": True, "curva": "B", "categoria": "Cozinha"},
    "Cooktop Indução 4 Bocas (7.200W)": {"potencia_w": 7200, "fp": 0.98, "tensao_pref": 220, "tipo_circuito": "TUE", "dedicado": True, "curva": "B", "categoria": "Cozinha"},
    "Cooktop Indução 2 Bocas (3.500W)": {"potencia_w": 3500, "fp": 0.98, "tensao_pref": 220, "tipo_circuito": "TUE", "dedicado": True, "curva": "B", "categoria": "Cozinha"},
    "Cooktop a Gás (Acendimento Elétrico)": {"potencia_w": 100, "fp": 0.95, "tensao_pref": 127, "tipo_circuito": "TUG", "dedicado": False, "curva": "B", "categoria": "Cozinha"},
    "Coifa de Ilha / Parede / Depurador": {"potencia_w": 300, "fp": 0.85, "tensao_pref": 127, "tipo_circuito": "TUG", "dedicado": False, "curva": "C", "categoria": "Cozinha"},
    "Airfryer (Fritadeira Elétrica)": {"potencia_w": 1700, "fp": 1.00, "tensao_pref": 127, "tipo_circuito": "TUE", "dedicado": True, "curva": "B", "categoria": "Cozinha"},
    "Cafeteira Expresso / Automática": {"potencia_w": 1450, "fp": 1.00, "tensao_pref": 127, "tipo_circuito": "TUG", "dedicado": False, "curva": "B", "categoria": "Cozinha"},
    "Chaleira Elétrica / Sanduicheira / Torradeira": {"potencia_w": 1200, "fp": 1.00, "tensao_pref": 127, "tipo_circuito": "TUG", "dedicado": False, "curva": "B", "categoria": "Cozinha"},
    "Purificador de Água Refrigerado": {"potencia_w": 120, "fp": 0.85, "tensao_pref": 127, "tipo_circuito": "TUG", "dedicado": False, "curva": "C", "categoria": "Cozinha"},
    "Máquina de Lavar Louça (10 a 14 Serviços)": {"potencia_w": 1800, "fp": 0.95, "tensao_pref": 220, "tipo_circuito": "TUE", "dedicado": True, "curva": "C", "categoria": "Cozinha"},
    "Triturador de Alimentos (Pia)": {"potencia_w": 550, "fp": 0.85, "tensao_pref": 127, "tipo_circuito": "TUG", "dedicado": False, "curva": "C", "categoria": "Cozinha"},
    "Churrasqueira Elétrica / Grill Gourmet": {"potencia_w": 2200, "fp": 1.00, "tensao_pref": 220, "tipo_circuito": "TUE", "dedicado": True, "curva": "B", "categoria": "Área Gourmet"},

    # --- LAVANDERIA ---
    "Máquina de Lavar Roupa (11 a 15 kg)": {"potencia_w": 1200, "fp": 0.85, "tensao_pref": 127, "tipo_circuito": "TUE", "dedicado": True, "curva": "C", "categoria": "Lavanderia"},
    "Lava e Seca (Ciclo Secagem)": {"potencia_w": 2200, "fp": 0.92, "tensao_pref": 220, "tipo_circuito": "TUE", "dedicado": True, "curva": "C", "categoria": "Lavanderia"},
    "Secadora de Roupas": {"potencia_w": 2400, "fp": 0.95, "tensao_pref": 220, "tipo_circuito": "TUE", "dedicado": True, "curva": "C", "categoria": "Lavanderia"},
    "Ferro de Passar / Vaporizador": {"potencia_w": 1800, "fp": 1.00, "tensao_pref": 127, "tipo_circuito": "TUG", "dedicado": False, "curva": "B", "categoria": "Lavanderia"},

    # --- BANHEIROS & AQUECIMENTO ---
    "Chuveiro Elétrico 5.500W": {"potencia_w": 5500, "fp": 1.00, "tensao_pref": 220, "tipo_circuito": "TUE", "dedicado": True, "curva": "B", "categoria": "Banheiro"},
    "Chuveiro Elétrico 6.800W": {"potencia_w": 6800, "fp": 1.00, "tensao_pref": 220, "tipo_circuito": "TUE", "dedicado": True, "curva": "B", "categoria": "Banheiro"},
    "Chuveiro Elétrico 7.500W / 7.800W": {"potencia_w": 7500, "fp": 1.00, "tensao_pref": 220, "tipo_circuito": "TUE", "dedicado": True, "curva": "B", "categoria": "Banheiro"},
    "Torneira Elétrica (5.500W)": {"potencia_w": 5500, "fp": 1.00, "tensao_pref": 220, "tipo_circuito": "TUE", "dedicado": True, "curva": "B", "categoria": "Banheiro"},
    "Secador de Cabelo / Prancha (Banheiro)": {"potencia_w": 2000, "fp": 1.00, "tensao_pref": 127, "tipo_circuito": "TUG", "dedicado": False, "curva": "B", "categoria": "Banheiro"},
    "Exaustor de Banheiro": {"potencia_w": 40, "fp": 0.85, "tensao_pref": 127, "tipo_circuito": "ILUMINACAO", "dedicado": False, "curva": "C", "categoria": "Banheiro"},
    "Toalheiro Térmico / Espelho LED Desembaçador": {"potencia_w": 180, "fp": 0.98, "tensao_pref": 127, "tipo_circuito": "TUG", "dedicado": False, "curva": "B", "categoria": "Banheiro"},
    "Aquecedor Elétrico / Boiler / Apoio Solar": {"potencia_w": 3000, "fp": 1.00, "tensao_pref": 220, "tipo_circuito": "TUE", "dedicado": True, "curva": "B", "categoria": "Aquecimento"},

    # --- AR-CONDICIONADO (HVAC) ---
    "Ar-Condicionado Split 9.000 BTU/h Inverter": {"potencia_w": 820, "fp": 0.92, "tensao_pref": 220, "tipo_circuito": "HVAC", "dedicado": True, "curva": "C", "categoria": "Climatização"},
    "Ar-Condicionado Split 12.000 BTU/h Inverter": {"potencia_w": 1080, "fp": 0.92, "tensao_pref": 220, "tipo_circuito": "HVAC", "dedicado": True, "curva": "C", "categoria": "Climatização"},
    "Ar-Condicionado Split 18.000 BTU/h Inverter": {"potencia_w": 1650, "fp": 0.92, "tensao_pref": 220, "tipo_circuito": "HVAC", "dedicado": True, "curva": "C", "categoria": "Climatização"},
    "Ar-Condicionado Split 24.000 BTU/h Inverter": {"potencia_w": 2200, "fp": 0.92, "tensao_pref": 220, "tipo_circuito": "HVAC", "dedicado": True, "curva": "C", "categoria": "Climatização"},
    "Ar-Condicionado Split 30.000 BTU/h Inverter": {"potencia_w": 2850, "fp": 0.92, "tensao_pref": 220, "tipo_circuito": "HVAC", "dedicado": True, "curva": "C", "categoria": "Climatização"},
    "Ar-Condicionado Cassete 36.000 BTU/h": {"potencia_w": 3400, "fp": 0.92, "tensao_pref": 220, "tipo_circuito": "HVAC", "dedicado": True, "curva": "C", "categoria": "Climatização"},

    # --- ILUMINAÇÃO (SPOTS, PLAFONS, PERFIL LED, INTERRUPTORES) ---
    "Interruptor / Comando Iluminação / Exaustor de Banheiro": {"potencia_w": 40, "fp": 0.85, "tensao_pref": 127, "tipo_circuito": "ILUMINACAO", "dedicado": False, "curva": "B", "categoria": "Iluminação"},
    "Interruptor / Comando Iluminação (Sem Carga Direta)": {"potencia_w": 0, "fp": 0.92, "tensao_pref": 127, "tipo_circuito": "ILUMINACAO", "dedicado": False, "curva": "B", "categoria": "Iluminação"},
    "Iluminação — Spots LED (Conjunto 60W)": {"potencia_w": 60, "fp": 0.92, "tensao_pref": 127, "tipo_circuito": "ILUMINACAO", "dedicado": False, "curva": "B", "categoria": "Iluminação"},
    "Iluminação — Plafon LED (18W a 36W)": {"potencia_w": 24, "fp": 0.92, "tensao_pref": 127, "tipo_circuito": "ILUMINACAO", "dedicado": False, "curva": "B", "categoria": "Iluminação"},
    "Iluminação — Perfil / Fita LED + Fonte (120W)": {"potencia_w": 120, "fp": 0.92, "tensao_pref": 127, "tipo_circuito": "ILUMINACAO", "dedicado": False, "curva": "B", "categoria": "Iluminação"},
    "Iluminação — Pendente / Lustre / Arandela": {"potencia_w": 40, "fp": 0.92, "tensao_pref": 127, "tipo_circuito": "ILUMINACAO", "dedicado": False, "curva": "B", "categoria": "Iluminação"},
    "Iluminação — Jardim / Refletor Externo LED": {"potencia_w": 100, "fp": 0.92, "tensao_pref": 127, "tipo_circuito": "ILUMINACAO", "dedicado": False, "curva": "B", "categoria": "Iluminação"},

    # --- EXTERNO / MOTORIZAÇÃO / MOBILIDADE ---
    "Bomba de Recalque / Cisterna / Piscina (1 CV)": {"potencia_w": 900, "fp": 0.80, "tensao_pref": 220, "tipo_circuito": "TUE", "dedicado": True, "curva": "C", "categoria": "Externo / Motores"},
    "Portão Eletrônico / Interfone / CFTV": {"potencia_w": 350, "fp": 0.85, "tensao_pref": 127, "tipo_circuito": "TUG", "dedicado": False, "curva": "C", "categoria": "Externo / Motores"},
    "Carregador Moto Elétrica (Tomada 20A)": {"potencia_w": 1200, "fp": 0.95, "tensao_pref": 220, "tipo_circuito": "TUE", "dedicado": True, "curva": "C", "categoria": "Mobilidade"},
    "Carregador Veículo Elétrico Wallbox 7.4kW": {"potencia_w": 7400, "fp": 0.98, "tensao_pref": 220, "tipo_circuito": "TUE", "dedicado": True, "curva": "C", "categoria": "Mobilidade"},
    "Carga Personalizada (Editar Potência Manual)": {"potencia_w": 500, "fp": 0.92, "tensao_pref": 127, "tipo_circuito": "TUG", "dedicado": False, "curva": "C", "categoria": "Personalizado"},
}

OPCOES_EQUIPAMENTOS_ELETRICOS = list(CATALOGO_EQUIPAMENTOS_ELETRICOS.keys())


# ==============================================================================
# MÓDULOS DE CAIXAS ELÉTRICAS 4x2 E 4x4 (CONTAGEM EXATA DE TOMADAS E INTERRUPTORES)
# Regra: todas as tomadas são 10A e 127V por padrão; marcar 20A e/ou 220V apenas
# sobrepõe a especificação nas tomadas já existentes (nunca aumenta o total!).
# ==============================================================================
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
    "1 Interruptor + 2 Tomadas",
    "Interruptor Duplo + Tomada",
    "Campainha",
    "Caixa Cega",
    "Rede",
    "Telefone",
    "Antena TV",
]

OPCOES_FUNCAO_ELE_4X4 = OPCOES_FUNCAO_ELE_4X2 + [
    "3 Interruptores + Tomada",
    "3 Interruptores + 2 Tomadas",
    "3 Interruptores + 3 Tomadas",
    "4 Interruptores + Tomada",
    "4 Interruptores + 2 Tomadas",
    "5 Interruptores",
    "5 Interruptores + Tomada",
    "6 Interruptores",
    "Dados + Interfone",
    "Rede + Antena TV",
]

ESPEC_MODULOS_CAIXA = {
    "Tomada Simples": {"tomadas": 1, "interruptores": 0},
    "Tomada Dupla": {"tomadas": 2, "interruptores": 0},
    "Tomada Tripla": {"tomadas": 3, "interruptores": 0},
    "Tomada + USB": {"tomadas": 1, "interruptores": 0},
    "2 Tomadas + USB Central": {"tomadas": 2, "interruptores": 0},
    "Interruptor Simples": {"tomadas": 0, "interruptores": 1},
    "Interruptor Duplo": {"tomadas": 0, "interruptores": 2},
    "Interruptor Triplo": {"tomadas": 0, "interruptores": 3},
    "Interruptor + Tomada": {"tomadas": 1, "interruptores": 1},
    "1 Interruptor + 2 Tomadas": {"tomadas": 2, "interruptores": 1},
    "Interruptor Duplo + Tomada": {"tomadas": 1, "interruptores": 2},
    "Campainha": {"tomadas": 0, "interruptores": 1},
    "Caixa Cega": {"tomadas": 0, "interruptores": 0},
    "Rede": {"tomadas": 0, "interruptores": 0},
    "Telefone": {"tomadas": 0, "interruptores": 0},
    "Antena TV": {"tomadas": 0, "interruptores": 0},
    "3 Interruptores + Tomada": {"tomadas": 1, "interruptores": 3},
    "3 Interruptores + 2 Tomadas": {"tomadas": 2, "interruptores": 3},
    "3 Interruptores + 3 Tomadas": {"tomadas": 3, "interruptores": 3},
    "4 Interruptores + Tomada": {"tomadas": 1, "interruptores": 4},
    "4 Interruptores + 2 Tomadas": {"tomadas": 2, "interruptores": 4},
    "5 Interruptores": {"tomadas": 0, "interruptores": 5},
    "5 Interruptores + Tomada": {"tomadas": 1, "interruptores": 5},
    "6 Interruptores": {"tomadas": 0, "interruptores": 6},
    "Dados + Interfone": {"tomadas": 0, "interruptores": 0},
    "Rede + Antena TV": {"tomadas": 0, "interruptores": 0},
}


def obter_contagem_modulos_caixa(funcao: str) -> tuple[int, int]:
    """Retorna `(qtd_tomadas, qtd_interruptores)` para a função/módulo da caixa 4x2 ou 4x4."""
    f = str(funcao or "").strip()
    if f in ESPEC_MODULOS_CAIXA:
        sp = ESPEC_MODULOS_CAIXA[f]
        return int(sp["tomadas"]), int(sp["interruptores"])
    fu = f.upper()
    n_tom = 0
    if "TOMADA" in fu:
        if "TRIPL" in fu or "3 TOMAD" in fu:
            n_tom = 3
        elif "DUPL" in fu and "INTERRUPT" not in fu:
            n_tom = 2
        elif "2 TOMAD" in fu:
            n_tom = 2
        else:
            n_tom = 1
    n_int = 0
    if "INTERRUPT" in fu:
        if "6 " in fu:
            n_int = 6
        elif "5 " in fu:
            n_int = 5
        elif "4 " in fu:
            n_int = 4
        elif "3 " in fu or "TRIPL" in fu:
            n_int = 3
        elif "2 " in fu or "DUPL" in fu:
            n_int = 2
        else:
            n_int = 1
    return n_tom, n_int


def resumir_tomadas_caixa(funcao: str, qtd_20a: int = 0, qtd_220v: int = 0) -> str:
    """
    Gera o resumo exato das tomadas de uma caixa sem jamais aumentar o total de tomadas:
    Ex.: '2 tom.: 1×10A + 1×20A | 1×127V + 1×220V'.
    """
    n_tom, _ = obter_contagem_modulos_caixa(funcao)
    if n_tom <= 0:
        return "Sem tomadas"
    q20 = max(0, min(n_tom, int(qtd_20a or 0)))
    q10 = n_tom - q20
    q220 = max(0, min(n_tom, int(qtd_220v or 0)))
    q127 = n_tom - q220

    partes_a = []
    if q10 > 0:
        partes_a.append(f"{q10}×10A")
    if q20 > 0:
        partes_a.append(f"{q20}×20A")

    partes_v = []
    if q127 > 0:
        partes_v.append(f"{q127}×127V")
    if q220 > 0:
        partes_v.append(f"{q220}×220V")

    return f"{n_tom} tom.: {' + '.join(partes_a)} | {' + '.join(partes_v)}"
