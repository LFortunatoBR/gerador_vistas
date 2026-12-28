"""
Catálogo Climático Brasileiro (ABNT NBR 15220), Propriedades Térmicas da Envoltória
e Níveis de Iluminância Normativos (ABNT NBR ISO/CIE 8995-1).
"""

CIDADES_BRASIL_CLIMA = {
    "Maricá / Itaipuaçu (RJ) — ZB8": {
        "lat": -22.9614, "lon": -42.9878, "fuso": -3, "zb": "ZB8 (Litoral Quente e Úmido)",
        "t_verao_max": 34.5, "t_verao_min": 24.0, "t_inverno_max": 26.0, "t_inverno_min": 17.5,
        "ur_verao": 78, "ur_inverno": 74, "vento_dir": "NE", "vento_vel_ms": 3.8,
    },
    "Niterói (RJ) — ZB8": {
        "lat": -22.9260, "lon": -43.0650, "fuso": -3, "zb": "ZB8 (Litoral Quente e Úmido)",
        "t_verao_max": 35.0, "t_verao_min": 24.5, "t_inverno_max": 26.5, "t_inverno_min": 18.0,
        "ur_verao": 76, "ur_inverno": 72, "vento_dir": "SE", "vento_vel_ms": 3.4,
    },
    "Rio de Janeiro (RJ) — ZB8": {
        "lat": -22.9068, "lon": -43.1729, "fuso": -3, "zb": "ZB8 (Tropical Quente e Úmido)",
        "t_verao_max": 36.5, "t_verao_min": 25.0, "t_inverno_max": 27.0, "t_inverno_min": 18.0,
        "ur_verao": 75, "ur_inverno": 70, "vento_dir": "SE", "vento_vel_ms": 3.0,
    },
    "São Paulo (SP) — ZB3": {
        "lat": -23.5505, "lon": -46.6333, "fuso": -3, "zb": "ZB3 (Tropical de Altitude)",
        "t_verao_max": 30.5, "t_verao_min": 20.0, "t_inverno_max": 22.5, "t_inverno_min": 12.0,
        "ur_verao": 75, "ur_inverno": 65, "vento_dir": "SE", "vento_vel_ms": 2.6,
    },
    "Belo Horizonte (MG) — ZB3": {
        "lat": -19.9167, "lon": -43.9345, "fuso": -3, "zb": "ZB3 (Tropical de Altitude)",
        "t_verao_max": 31.0, "t_verao_min": 20.0, "t_inverno_max": 25.0, "t_inverno_min": 13.5,
        "ur_verao": 72, "ur_inverno": 55, "vento_dir": "L", "vento_vel_ms": 2.5,
    },
    "Brasília (DF) — ZB4": {
        "lat": -15.7975, "lon": -47.8919, "fuso": -3, "zb": "ZB4 (Tropical de Savana / Seco)",
        "t_verao_max": 30.0, "t_verao_min": 18.5, "t_inverno_max": 26.5, "t_inverno_min": 13.0,
        "ur_verao": 68, "ur_inverno": 38, "vento_dir": "L", "vento_vel_ms": 3.2,
    },
    "Curitiba (PR) — ZB1": {
        "lat": -25.4284, "lon": -49.2733, "fuso": -3, "zb": "ZB1 (Subtropical Frio)",
        "t_verao_max": 28.0, "t_verao_min": 17.5, "t_inverno_max": 19.0, "t_inverno_min": 8.0,
        "ur_verao": 80, "ur_inverno": 78, "vento_dir": "L", "vento_vel_ms": 2.8,
    },
    "Porto Alegre (RS) — ZB3": {
        "lat": -30.0346, "lon": -51.2177, "fuso": -3, "zb": "ZB3 (Subtropical Úmido)",
        "t_verao_max": 33.0, "t_verao_min": 21.0, "t_inverno_max": 19.5, "t_inverno_min": 9.5,
        "ur_verao": 74, "ur_inverno": 80, "vento_dir": "SE", "vento_vel_ms": 3.0,
    },
    "Florianópolis (SC) — ZB3": {
        "lat": -27.5954, "lon": -48.5480, "fuso": -3, "zb": "ZB3 (Litoral Subtropical)",
        "t_verao_max": 30.5, "t_verao_min": 22.0, "t_inverno_max": 21.5, "t_inverno_min": 13.5,
        "ur_verao": 82, "ur_inverno": 80, "vento_dir": "NE", "vento_vel_ms": 3.8,
    },
    "Vitória (ES) — ZB8": {
        "lat": -20.3155, "lon": -40.3128, "fuso": -3, "zb": "ZB8 (Litoral Quente e Úmido)",
        "t_verao_max": 33.5, "t_verao_min": 24.0, "t_inverno_max": 27.0, "t_inverno_min": 19.0,
        "ur_verao": 78, "ur_inverno": 74, "vento_dir": "NE", "vento_vel_ms": 4.0,
    },
    "Salvador (BA) — ZB8": {
        "lat": -12.9714, "lon": -38.5014, "fuso": -3, "zb": "ZB8 (Tropical Litorâneo)",
        "t_verao_max": 32.0, "t_verao_min": 24.5, "t_inverno_max": 27.5, "t_inverno_min": 21.5,
        "ur_verao": 79, "ur_inverno": 82, "vento_dir": "SE", "vento_vel_ms": 3.8,
    },
    "Recife (PE) — ZB8": {
        "lat": -8.0476, "lon": -34.8770, "fuso": -3, "zb": "ZB8 (Tropical Litorâneo)",
        "t_verao_max": 32.0, "t_verao_min": 24.5, "t_inverno_max": 28.5, "t_inverno_min": 21.5,
        "ur_verao": 77, "ur_inverno": 84, "vento_dir": "SE", "vento_vel_ms": 4.2,
    },
    "Fortaleza (CE) — ZB8": {
        "lat": -3.7319, "lon": -38.5267, "fuso": -3, "zb": "ZB8 (Equatorial Litorâneo)",
        "t_verao_max": 32.5, "t_verao_min": 25.0, "t_inverno_max": 30.5, "t_inverno_min": 23.5,
        "ur_verao": 76, "ur_inverno": 82, "vento_dir": "L", "vento_vel_ms": 4.8,
    },
    "Goiânia (GO) — ZB6": {
        "lat": -16.6869, "lon": -49.2648, "fuso": -3, "zb": "ZB6 (Tropical Quente e Seco)",
        "t_verao_max": 33.5, "t_verao_min": 21.0, "t_inverno_max": 30.5, "t_inverno_min": 15.0,
        "ur_verao": 70, "ur_inverno": 38, "vento_dir": "L", "vento_vel_ms": 2.4,
    },
    "Manaus (AM) — ZB8": {
        "lat": -3.1190, "lon": -60.0217, "fuso": -4, "zb": "ZB8 (Equatorial Quente e Úmido)",
        "t_verao_max": 34.5, "t_verao_min": 25.0, "t_inverno_max": 32.0, "t_inverno_min": 24.0,
        "ur_verao": 84, "ur_inverno": 86, "vento_dir": "NE", "vento_vel_ms": 2.0,
    },
    "Personalizado (Lat/Lon Manual)": {
        "lat": -22.9068, "lon": -43.1729, "fuso": -3, "zb": "Personalizada",
        "t_verao_max": 34.0, "t_verao_min": 23.0, "t_inverno_max": 25.0, "t_inverno_min": 16.0,
        "ur_verao": 75, "ur_inverno": 70, "vento_dir": "NE", "vento_vel_ms": 3.0,
    },
}

OPCOES_CIDADES_CLIMA = list(CIDADES_BRASIL_CLIMA.keys())

DIRECOES_VENTO_AZIMUTE = {
    "N": 0.0,
    "NE": 45.0,
    "L": 90.0,
    "SE": 135.0,
    "S": 180.0,
    "SO": 225.0,
    "O": 270.0,
    "NO": 315.0,
}
OPCOES_DIRECOES_VENTO = list(DIRECOES_VENTO_AZIMUTE.keys())

# Transmitância U (W/m²K) — ABNT NBR 15220-2
ENVOLTORIA_PAREDES = {
    "Alvenaria Bloco Cerâmico 15cm + Reboco (U=2,35)": {"u": 2.35, "ct": 150.0},
    "Alvenaria Bloco Cerâmico 20cm + Reboco (U=1,95)": {"u": 1.95, "ct": 190.0},
    "Bloco de Concreto 15cm + Reboco (U=2,85)": {"u": 2.85, "ct": 200.0},
    "Concreto Armado 15cm (U=3,60)": {"u": 3.60, "ct": 330.0},
    "Drywall / Steel Frame c/ Lã de Rocha (U=0,65)": {"u": 0.65, "ct": 35.0},
}

CORES_ABSORTANCIA_EXTERNA = {
    "Clara / Branca / Off-White (α=0,30)": 0.30,
    "Média / Bege / Cinza Claro (α=0,55)": 0.55,
    "Escura / Grafite / Tijolo / Madeira Escura (α=0,80)": 0.80,
}

ENVOLTORIA_COBERTURAS = {
    "Laje + Telha Colonial + Forro Gesso (U=1,40 | α=0,65)": {"u": 1.40, "alpha": 0.65},
    "Laje + Telha Sanduíche PU/PIR (U=0,55 | α=0,35)": {"u": 0.55, "alpha": 0.35},
    "Laje + Telha Metálica Clara (U=1,90 | α=0,42)": {"u": 1.90, "alpha": 0.42},
    "Telha Colonial s/ Laje + Forro Gesso (U=1,75 | α=0,65)": {"u": 1.75, "alpha": 0.65},
    "Laje Impermeabilizada Exposta s/ Telhado (U=3,20 | α=0,68)": {"u": 3.20, "alpha": 0.68},
    "Pavimento Intermediário (Sob Outro Pavimento — U=0,25)": {"u": 0.25, "alpha": 0.10},
}

VIDROS_ESQUADRIAS = {
    "Vidro Comum / Temperado Incolor 6–8mm (FS=0,84 | Tv=0,88)": {"fs": 0.84, "tv": 0.88, "u": 5.7},
    "Vidro Temperado Verde / Fumê Claro 8mm (FS=0,62 | Tv=0,74)": {"fs": 0.62, "tv": 0.74, "u": 5.6},
    "Vidro de Controle Solar / Refletivo (FS=0,38 | Tv=0,52)": {"fs": 0.38, "tv": 0.52, "u": 5.2},
    "Vidro Duplo Insulado Low-E (FS=0,28 | Tv=0,68)": {"fs": 0.28, "tv": 0.68, "u": 2.1},
}

SOMBREAMENTO_ABERTURAS = {
    "Sem Sombreamento (Vidro Exposto — 1,00)": 1.00,
    "Beiral / Sacada Padrão (0,72)": 0.72,
    "Cortina / Persiana Interna (0,62)": 0.62,
    "Brise / Veneziana / Pergolado Externo (0,35)": 0.35,
}

DATAS_PRESET_SOL = {
    "Verão (Solstício — 21 Dez)": (12, 21, 355, "verao"),
    "Equinócio (Outono/Primavera — 21 Mar)": (3, 21, 80, "equinocio"),
    "Inverno (Solstício — 21 Jun)": (6, 21, 172, "inverno"),
    "Meio do Verão (15 Fev)": (2, 15, 46, "verao"),
}

CONDICOES_CEU = {
    "Céu Claro (Sol Pleno)": {"kt_dir": 1.00, "kt_dif": 1.00, "desc": "Máxima insolação direta"},
    "Parcialmente Nublado": {"kt_dir": 0.55, "kt_dif": 1.15, "desc": "Sol entre nuvens"},
    "Nublado (Luz Difusa)": {"kt_dir": 0.12, "kt_dif": 0.85, "desc": "Predominância difusa"},
    "Noturno (Somente Artificial)": {"kt_dir": 0.00, "kt_dif": 0.00, "desc": "Sem contribuição solar"},
}

# Iluminância mantida alvo (Em), mínima aceitável e uniformidade U0 = Emin/Eméd (ABNT NBR ISO/CIE 8995-1)
ALVOS_LUX_NBR8995 = [
    (("ESCRIT", "OFFICE", "ESTUD", "ATELIE", "TRABALH"), 500, 300, 0.60, "Escritório / Estudo"),
    (("COZINH", "GOURM", "COPA", "CHURRAS"), 300, 200, 0.50, "Cozinha / Gourmet"),
    (("BANH", "LAVAB", "WC", "TOILET", "SERVIC", "LAVAND"), 200, 150, 0.45, "Banheiro / Serviço"),
    (("CLOSET", "VESTIAR", "DESPENS"), 200, 120, 0.45, "Closet / Apoio"),
    (("SALA", "ESTAR", "JANTAR", "LIVING", "LOUNGE", "TV"), 150, 100, 0.40, "Sala de Estar / Jantar"),
    (("QUART", "SUIT", "DORM", "INFANT"), 150, 100, 0.40, "Dormitório / Suíte"),
    (("CIRCUL", "CORRED", "HALL", "ESCAD", "VARAND", "GARAG", "SACAD"), 100, 60, 0.40, "Circulação / Varanda"),
]

CFG_BIOCLIMATICO_PADRAO = {
    "cidade": "Maricá / Itaipuaçu (RJ) — ZB8",
    "lat": -22.9614,
    "lon": -42.9878,
    "fuso": -3,
    "norte_graus": 0.0,
    "data_preset": "Verão (Solstício — 21 Dez)",
    "hora": 14.5,
    "ceu": "Céu Claro (Sol Pleno)",
    "temp_ext_c": 33.5,
    "temp_auto_cidade": True,
    "umidade_pct": 76,
    "vento_dir": "NE",
    "vento_vel_ms": 3.8,
    "parede_tipo": "Alvenaria Bloco Cerâmico 15cm + Reboco (U=2,35)",
    "cor_externa": "Clara / Branca / Off-White (α=0,30)",
    "cobertura_tipo": "Laje + Telha Colonial + Forro Gesso (U=1,40 | α=0,65)",
    "vidro_tipo": "Vidro Comum / Temperado Incolor 6–8mm (FS=0,84 | Tv=0,88)",
    "sombreamento": "Beiral / Sacada Padrão (0,72)",
    "refl_teto": 0.80,
    "refl_parede": 0.60,
    "refl_piso": 0.25,
    "plano_trabalho_m": 0.75,
    "fator_manutencao": 0.80,
    "temp_setpoint_ac": 23.0,
    "janelas_abertas_passivo": True,
    "resolucao_m": 0.18,
}
