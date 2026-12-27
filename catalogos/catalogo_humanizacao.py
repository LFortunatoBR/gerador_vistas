"""
Catálogo Paramétrico Completo de Blocos de Humanização Arquitetônica
(2D Planta Baixa CAD, 2D Vistas/Cortes/Fachadas/DXF e 3D Maquete/Passeio 1ª Pessoa).
"""

PALETA_CORES_HUMANIZACAO = {
    "Linho Fendi": "#c7b8a3",
    "Madeira Natural (Freijó)": "#b68658",
    "Madeira Escura (Nogueira)": "#6b4423",
    "Branco Fosco": "#f1f5f9",
    "Cinza Urbano": "#64748b",
    "Grafite / Preto Fosco": "#1e293b",
    "Alumínio Preto Fosco": "#18181b",
    "Inox Escovado": "#cbd5e1",
    "Verde Folhagem": "#2f7d4a",
    "Verde Oliva": "#557a46",
    "Verde Floresta": "#1e5631",
    "Terracota / Barro": "#b85d3b",
    "Azul Petróleo": "#2c5f78",
    "Caramelo Couro": "#9e5a2c",
    "Couro Preto": "#27272a",
    "Bege Areia": "#dfd3c3",
    "Vermelho Vinho": "#991b1b",
    "Prata Metálico": "#94a3b8",
    "Azul Metálico": "#1d4ed8",
    "Branco Neve (Pet/Decor)": "#f8fafc",
    "Caramelo Dourado (Pet)": "#c07a3e",
}

OPCOES_CORES_HUM = list(PALETA_CORES_HUMANIZACAO.keys())

CATALOGO_HUMANIZACAO = {
    # ==========================================================================
    # 1. DORMITÓRIO
    # ==========================================================================
    "Cama de Solteiro (0,88×1,88m)": {
        "categoria": "Dormitório", "forma": "cama",
        "largura": 0.96, "profundidade": 1.98, "altura": 1.05, "z_base": 0.00,
        "qtd_lugares": 1, "cor_padrao": "Linho Fendi", "cor_sec": "#ffffff", "cor_det": "#8d6e63", "param_lugares": False,
    },
    "Cama Viúva (1,28×1,88m)": {
        "categoria": "Dormitório", "forma": "cama",
        "largura": 1.36, "profundidade": 1.98, "altura": 1.08, "z_base": 0.00,
        "qtd_lugares": 2, "cor_padrao": "Linho Fendi", "cor_sec": "#ffffff", "cor_det": "#8d6e63", "param_lugares": False,
    },
    "Cama Casal Padrão (1,38×1,88m)": {
        "categoria": "Dormitório", "forma": "cama",
        "largura": 1.46, "profundidade": 1.98, "altura": 1.12, "z_base": 0.00,
        "qtd_lugares": 2, "cor_padrao": "Linho Fendi", "cor_sec": "#f8fafc", "cor_det": "#8d6e63", "param_lugares": False,
    },
    "Cama Queen Size (1,58×1,98m)": {
        "categoria": "Dormitório", "forma": "cama",
        "largura": 1.66, "profundidade": 2.08, "altura": 1.15, "z_base": 0.00,
        "qtd_lugares": 2, "cor_padrao": "Bege Areia", "cor_sec": "#ffffff", "cor_det": "#7c5838", "param_lugares": False,
    },
    "Cama King Size (1,93×2,03m)": {
        "categoria": "Dormitório", "forma": "cama",
        "largura": 2.02, "profundidade": 2.13, "altura": 1.20, "z_base": 0.00,
        "qtd_lugares": 2, "cor_padrao": "Linho Fendi", "cor_sec": "#ffffff", "cor_det": "#6b4423", "param_lugares": False,
    },
    "Beliche (Solteiro Duplo)": {
        "categoria": "Dormitório", "forma": "beliche",
        "largura": 0.98, "profundidade": 1.98, "altura": 1.72, "z_base": 0.00,
        "qtd_lugares": 2, "cor_padrao": "Madeira Natural (Freijó)", "cor_sec": "#f8fafc", "cor_det": "#6b4423", "param_lugares": False,
    },
    "Berço Infantil": {
        "categoria": "Dormitório", "forma": "berco",
        "largura": 0.78, "profundidade": 1.38, "altura": 0.96, "z_base": 0.00,
        "qtd_lugares": 1, "cor_padrao": "Branco Fosco", "cor_sec": "#dfd3c3", "cor_det": "#b68658", "param_lugares": False,
    },
    "Criado-Mudo / Mesa de Cabeceira": {
        "categoria": "Dormitório", "forma": "criado",
        "largura": 0.50, "profundidade": 0.42, "altura": 0.55, "z_base": 0.00,
        "qtd_lugares": 0, "cor_padrao": "Madeira Natural (Freijó)", "cor_sec": "#e2e8f0", "cor_det": "#334155", "param_lugares": False,
    },
    "Escrivaninha / Penteadeira c/ Cadeira": {
        "categoria": "Dormitório", "forma": "escrivaninha",
        "largura": 1.30, "profundidade": 0.55, "altura": 0.76, "z_base": 0.00,
        "qtd_lugares": 1, "cor_padrao": "Madeira Natural (Freijó)", "cor_sec": "#1e293b", "cor_det": "#c7b8a3", "param_lugares": False,
    },

    # ==========================================================================
    # 2. SALA DE ESTAR
    # ==========================================================================
    "Sofá Reto Paramétrico": {
        "categoria": "Sala de Estar", "forma": "sofa_reto",
        "largura": 2.20, "profundidade": 0.95, "altura": 0.85, "z_base": 0.00,
        "qtd_lugares": 3, "cor_padrao": "Linho Fendi", "cor_sec": "#dfd3c3", "cor_det": "#6b4423", "param_lugares": True,
    },
    "Sofá em L / Chaise Paramétrico": {
        "categoria": "Sala de Estar", "forma": "sofa_l",
        "largura": 2.70, "profundidade": 1.75, "altura": 0.85, "z_base": 0.00,
        "qtd_lugares": 4, "cor_padrao": "Cinza Urbano", "cor_sec": "#94a3b8", "cor_det": "#475569", "param_lugares": True,
    },
    "Poltrona Decorativa": {
        "categoria": "Sala de Estar", "forma": "poltrona",
        "largura": 0.82, "profundidade": 0.80, "altura": 0.82, "z_base": 0.00,
        "qtd_lugares": 1, "cor_padrao": "Caramelo Couro", "cor_sec": "#b68658", "cor_det": "#475569", "param_lugares": False,
    },
    "Poltrona de Balanço (Balançadeira)": {
        "categoria": "Sala de Estar", "forma": "poltrona_balanco",
        "largura": 0.74, "profundidade": 0.98, "altura": 0.94, "z_base": 0.00,
        "qtd_lugares": 1, "cor_padrao": "Linho Fendi", "cor_sec": "#b68658", "cor_det": "#6b4423", "param_lugares": False,
    },
    "Pufe / Banqueta Redonda": {
        "categoria": "Sala de Estar", "forma": "pufe",
        "largura": 0.48, "profundidade": 0.48, "altura": 0.44, "z_base": 0.00,
        "qtd_lugares": 1, "cor_padrao": "Bege Areia", "cor_sec": "#c7b8a3", "cor_det": "#6b4423", "param_lugares": False,
    },
    "Mesa de Centro Retangular": {
        "categoria": "Sala de Estar", "forma": "mesa_centro",
        "largura": 1.10, "profundidade": 0.65, "altura": 0.36, "z_base": 0.00,
        "qtd_lugares": 0, "cor_padrao": "Madeira Natural (Freijó)", "cor_sec": "#1e293b", "cor_det": "#334155", "param_lugares": False,
    },
    "Mesa de Centro Redonda": {
        "categoria": "Sala de Estar", "forma": "mesa_centro_red",
        "largura": 0.95, "profundidade": 0.95, "altura": 0.36, "z_base": 0.00,
        "qtd_lugares": 0, "cor_padrao": "Madeira Natural (Freijó)", "cor_sec": "#1e293b", "cor_det": "#6b4423", "param_lugares": False,
    },
    "Mesa Lateral / Apoio Redonda": {
        "categoria": "Sala de Estar", "forma": "mesa_centro_red",
        "largura": 0.50, "profundidade": 0.50, "altura": 0.58, "z_base": 0.00,
        "qtd_lugares": 0, "cor_padrao": "Madeira Escura (Nogueira)", "cor_sec": "#1e293b", "cor_det": "#b68658", "param_lugares": False,
    },
    "Aparador / Buffet": {
        "categoria": "Sala de Estar", "forma": "aparador",
        "largura": 1.60, "profundidade": 0.42, "altura": 0.80, "z_base": 0.00,
        "qtd_lugares": 0, "cor_padrao": "Madeira Natural (Freijó)", "cor_sec": "#1e293b", "cor_det": "#6b4423", "param_lugares": False,
    },
    "Tapete Retangular": {
        "categoria": "Sala de Estar", "forma": "tapete",
        "largura": 2.50, "profundidade": 2.00, "altura": 0.015, "z_base": 0.00,
        "qtd_lugares": 0, "cor_padrao": "Bege Areia", "cor_sec": "#c7b8a3", "cor_det": "#a8a29e", "param_lugares": False,
    },
    "TV / Painel de TV (Parede)": {
        "categoria": "Sala de Estar", "forma": "tv",
        "largura": 1.45, "profundidade": 0.08, "altura": 0.85, "z_base": 1.05,
        "qtd_lugares": 0, "cor_padrao": "Grafite / Preto Fosco", "cor_sec": "#0f172a", "cor_det": "#334155", "param_lugares": False,
    },

    # ==========================================================================
    # 3. POLTRONAS RENOMADAS (CLÁSSICOS DO DESIGN)
    # ==========================================================================
    "Poltrona Mole (Sérgio Rodrigues)": {
        "categoria": "Poltronas Renomadas", "forma": "poltrona_mole",
        "largura": 1.05, "profundidade": 1.00, "altura": 0.84, "z_base": 0.00,
        "qtd_lugares": 1, "cor_padrao": "Caramelo Couro", "cor_sec": "#6b4423", "cor_det": "#b68658", "param_lugares": False,
    },
    "Poltrona Charles Eames Lounge + Puff": {
        "categoria": "Poltronas Renomadas", "forma": "poltrona_eames",
        "largura": 0.86, "profundidade": 1.48, "altura": 0.86, "z_base": 0.00,
        "qtd_lugares": 1, "cor_padrao": "Couro Preto", "cor_sec": "#6b4423", "cor_det": "#94a3b8", "param_lugares": False,
    },
    "Poltrona Barcelona (Mies van der Rohe)": {
        "categoria": "Poltronas Renomadas", "forma": "poltrona_barcelona",
        "largura": 0.78, "profundidade": 0.78, "altura": 0.77, "z_base": 0.00,
        "qtd_lugares": 1, "cor_padrao": "Couro Preto", "cor_sec": "#cbd5e1", "cor_det": "#475569", "param_lugares": False,
    },
    "Poltrona Egg (Arne Jacobsen)": {
        "categoria": "Poltronas Renomadas", "forma": "poltrona_egg",
        "largura": 0.86, "profundidade": 0.82, "altura": 1.07, "z_base": 0.00,
        "qtd_lugares": 1, "cor_padrao": "Azul Petróleo", "cor_sec": "#cbd5e1", "cor_det": "#1e293b", "param_lugares": False,
    },
    "Poltrona Paulistano (Paulo Mendes da Rocha)": {
        "categoria": "Poltronas Renomadas", "forma": "poltrona_paulistano",
        "largura": 0.72, "profundidade": 0.74, "altura": 0.82, "z_base": 0.00,
        "qtd_lugares": 1, "cor_padrao": "Caramelo Couro", "cor_sec": "#1e293b", "cor_det": "#475569", "param_lugares": False,
    },
    "Poltrona Costela (Martin Eisler)": {
        "categoria": "Poltronas Renomadas", "forma": "poltrona_costela",
        "largura": 0.72, "profundidade": 0.86, "altura": 0.86, "z_base": 0.00,
        "qtd_lugares": 1, "cor_padrao": "Linho Fendi", "cor_sec": "#8d5b34", "cor_det": "#1e293b", "param_lugares": False,
    },
    "Poltrona Swan (Arne Jacobsen)": {
        "categoria": "Poltronas Renomadas", "forma": "poltrona_egg",
        "largura": 0.74, "profundidade": 0.68, "altura": 0.78, "z_base": 0.00,
        "qtd_lugares": 1, "cor_padrao": "Vermelho Vinho", "cor_sec": "#cbd5e1", "cor_det": "#64748b", "param_lugares": False,
    },

    # ==========================================================================
    # 4. LAREIRAS & FOGO ECOLÓGICO
    # ==========================================================================
    "Queimador / Lareira Ecológica de Bancada (Etanol)": {
        "categoria": "Lareiras & Fogo", "forma": "lareira_eco",
        "largura": 0.75, "profundidade": 0.24, "altura": 0.22, "z_base": 0.45,
        "qtd_lugares": 0, "cor_padrao": "Inox Escovado", "cor_sec": "#f97316", "cor_det": "#1e293b", "param_lugares": False,
    },
    "Lareira Ecológica Linear de Piso / Embutir": {
        "categoria": "Lareiras & Fogo", "forma": "lareira_eco",
        "largura": 1.20, "profundidade": 0.42, "altura": 0.48, "z_base": 0.00,
        "qtd_lugares": 0, "cor_padrao": "Grafite / Preto Fosco", "cor_sec": "#f97316", "cor_det": "#cbd5e1", "param_lugares": False,
    },
    "Lareira de Parede / Canto c/ Chaminé": {
        "categoria": "Lareiras & Fogo", "forma": "lareira_chamine",
        "largura": 1.10, "profundidade": 0.65, "altura": 2.75, "z_base": 0.00,
        "qtd_lugares": 0, "cor_padrao": "Grafite / Preto Fosco", "cor_sec": "#f97316", "cor_det": "#334155", "param_lugares": False,
    },
    "Fogo de Chão / Fire Pit Externo (Jardim)": {
        "categoria": "Lareiras & Fogo", "forma": "fogo_chao",
        "largura": 1.10, "profundidade": 1.10, "altura": 0.42, "z_base": 0.00,
        "qtd_lugares": 0, "cor_padrao": "Cinza Urbano", "cor_sec": "#f97316", "cor_det": "#1e293b", "param_lugares": False,
    },

    # ==========================================================================
    # 5. JANTAR & MESAS
    # ==========================================================================
    "Mesa Retangular c/ Cadeiras (Paramétrica)": {
        "categoria": "Jantar & Mesas", "forma": "mesa_ret",
        "largura": 1.80, "profundidade": 0.95, "altura": 0.76, "z_base": 0.00,
        "qtd_lugares": 6, "cor_padrao": "Madeira Natural (Freijó)", "cor_sec": "#c7b8a3", "cor_det": "#6b4423", "param_lugares": True,
    },
    "Mesa Redonda c/ Cadeiras (Paramétrica)": {
        "categoria": "Jantar & Mesas", "forma": "mesa_red",
        "largura": 1.20, "profundidade": 1.20, "altura": 0.76, "z_base": 0.00,
        "qtd_lugares": 4, "cor_padrao": "Madeira Natural (Freijó)", "cor_sec": "#c7b8a3", "cor_det": "#6b4423", "param_lugares": True,
    },
    "Cadeira Individual": {
        "categoria": "Jantar & Mesas", "forma": "cadeira",
        "largura": 0.46, "profundidade": 0.48, "altura": 0.84, "z_base": 0.00,
        "qtd_lugares": 1, "cor_padrao": "Madeira Natural (Freijó)", "cor_sec": "#c7b8a3", "cor_det": "#6b4423", "param_lugares": False,
    },
    "Cadeira de Escritório Giratória": {
        "categoria": "Jantar & Mesas", "forma": "cadeira_escritorio",
        "largura": 0.62, "profundidade": 0.62, "altura": 1.05, "z_base": 0.00,
        "qtd_lugares": 1, "cor_padrao": "Grafite / Preto Fosco", "cor_sec": "#64748b", "cor_det": "#cbd5e1", "param_lugares": False,
    },
    "Banqueta Alta (Bancada / Ilha)": {
        "categoria": "Jantar & Mesas", "forma": "banqueta",
        "largura": 0.42, "profundidade": 0.42, "altura": 0.96, "z_base": 0.00,
        "qtd_lugares": 1, "cor_padrao": "Grafite / Preto Fosco", "cor_sec": "#9e5a2c", "cor_det": "#1e293b", "param_lugares": False,
    },

    # ==========================================================================
    # 6. COZINHA, ELETROS & BANHO
    # ==========================================================================
    "Geladeira Duplex / Inverse": {
        "categoria": "Cozinha & Eletros", "forma": "geladeira",
        "largura": 0.72, "profundidade": 0.74, "altura": 1.88, "z_base": 0.00,
        "qtd_lugares": 0, "cor_padrao": "Inox Escovado", "cor_sec": "#94a3b8", "cor_det": "#334155", "param_lugares": False,
    },
    "Geladeira Side-by-Side (2 Portas)": {
        "categoria": "Cozinha & Eletros", "forma": "geladeira_side",
        "largura": 0.92, "profundidade": 0.76, "altura": 1.82, "z_base": 0.00,
        "qtd_lugares": 0, "cor_padrao": "Inox Escovado", "cor_sec": "#64748b", "cor_det": "#1e293b", "param_lugares": False,
    },
    "Fogão de Piso (4 ou 5 Bocas)": {
        "categoria": "Cozinha & Eletros", "forma": "fogao",
        "largura": 0.76, "profundidade": 0.65, "altura": 0.90, "z_base": 0.00,
        "qtd_lugares": 5, "cor_padrao": "Inox Escovado", "cor_sec": "#1e293b", "cor_det": "#0f172a", "param_lugares": False,
    },
    "Churrasqueira Gourmet / Parrilla": {
        "categoria": "Cozinha & Eletros", "forma": "churrasqueira",
        "largura": 1.10, "profundidade": 0.70, "altura": 2.40, "z_base": 0.00,
        "qtd_lugares": 0, "cor_padrao": "Grafite / Preto Fosco", "cor_sec": "#cbd5e1", "cor_det": "#f97316", "param_lugares": False,
    },
    "Cervejeira / Adega Climatizada": {
        "categoria": "Cozinha & Eletros", "forma": "geladeira",
        "largura": 0.52, "profundidade": 0.56, "altura": 0.86, "z_base": 0.00,
        "qtd_lugares": 0, "cor_padrao": "Grafite / Preto Fosco", "cor_sec": "#38bdf8", "cor_det": "#94a3b8", "param_lugares": False,
    },
    "Micro-ondas / Forno de Bancada": {
        "categoria": "Cozinha & Eletros", "forma": "eletro_bancada",
        "largura": 0.52, "profundidade": 0.40, "altura": 0.32, "z_base": 0.90,
        "qtd_lugares": 0, "cor_padrao": "Grafite / Preto Fosco", "cor_sec": "#cbd5e1", "cor_det": "#334155", "param_lugares": False,
    },
    "Máquina de Lavar / Lava-Seca": {
        "categoria": "Cozinha & Eletros", "forma": "lavadora",
        "largura": 0.62, "profundidade": 0.62, "altura": 0.86, "z_base": 0.00,
        "qtd_lugares": 0, "cor_padrao": "Branco Fosco", "cor_sec": "#1e293b", "cor_det": "#94a3b8", "param_lugares": False,
    },
    "Banheira de Imersão (Freestanding)": {
        "categoria": "Cozinha & Eletros", "forma": "banheira",
        "largura": 1.70, "profundidade": 0.82, "altura": 0.60, "z_base": 0.00,
        "qtd_lugares": 0, "cor_padrao": "Branco Fosco", "cor_sec": "#bae6fd", "cor_det": "#94a3b8", "param_lugares": False,
    },

    # ==========================================================================
    # 7. UTENSÍLIOS & DECOR
    # ==========================================================================
    "Cafeteira / Kit Café (Bancada)": {
        "categoria": "Utensílios & Decor", "forma": "utensilio_cafe",
        "largura": 0.34, "profundidade": 0.28, "altura": 0.34, "z_base": 0.90,
        "qtd_lugares": 0, "cor_padrao": "Grafite / Preto Fosco", "cor_sec": "#cbd5e1", "cor_det": "#b85d3b", "param_lugares": False,
    },
    "Airfryer / Liquidificador (Bancada)": {
        "categoria": "Utensílios & Decor", "forma": "utensilio_red",
        "largura": 0.30, "profundidade": 0.30, "altura": 0.34, "z_base": 0.90,
        "qtd_lugares": 0, "cor_padrao": "Grafite / Preto Fosco", "cor_sec": "#94a3b8", "cor_det": "#475569", "param_lugares": False,
    },
    "Fruteira / Centro de Mesa": {
        "categoria": "Utensílios & Decor", "forma": "fruteira",
        "largura": 0.34, "profundidade": 0.34, "altura": 0.16, "z_base": 0.76,
        "qtd_lugares": 0, "cor_padrao": "Madeira Natural (Freijó)", "cor_sec": "#f59e0b", "cor_det": "#2f7d4a", "param_lugares": False,
    },
    "Luminária de Piso (Abajur)": {
        "categoria": "Utensílios & Decor", "forma": "luminaria_piso",
        "largura": 0.38, "profundidade": 0.38, "altura": 1.62, "z_base": 0.00,
        "qtd_lugares": 0, "cor_padrao": "Bege Areia", "cor_sec": "#1e293b", "cor_det": "#fde047", "param_lugares": False,
    },
    "Quadro Decorativo (Parede)": {
        "categoria": "Utensílios & Decor", "forma": "quadro",
        "largura": 0.90, "profundidade": 0.04, "altura": 0.70, "z_base": 1.30,
        "qtd_lugares": 0, "cor_padrao": "Madeira Natural (Freijó)", "cor_sec": "#e2e8f0", "cor_det": "#2c5f78", "param_lugares": False,
    },
    "Espelho de Corpo Inteiro (Piso / Parede)": {
        "categoria": "Utensílios & Decor", "forma": "quadro",
        "largura": 0.70, "profundidade": 0.05, "altura": 1.85, "z_base": 0.00,
        "qtd_lugares": 0, "cor_padrao": "Alumínio Preto Fosco", "cor_sec": "#bae6fd", "cor_det": "#94a3b8", "param_lugares": False,
    },

    # ==========================================================================
    # 8. JARDIM, LAZER & PAISAGISMO (INCL. CHAISE, ESPREGUIÇADEIRA, ÁRVORES & ARBUSTOS)
    # ==========================================================================
    "Chaise de Jardim / Área Externa": {
        "categoria": "Jardim & Paisagismo", "forma": "chaise_jardim",
        "largura": 0.85, "profundidade": 1.75, "altura": 0.82, "z_base": 0.00,
        "qtd_lugares": 1, "cor_padrao": "Bege Areia", "cor_sec": "#b68658", "cor_det": "#dfd3c3", "param_lugares": False,
    },
    "Espreguiçadeira de Piscina (Reclinável)": {
        "categoria": "Jardim & Paisagismo", "forma": "espreguicadeira",
        "largura": 0.72, "profundidade": 1.98, "altura": 0.78, "z_base": 0.00,
        "qtd_lugares": 1, "cor_padrao": "Branco Fosco", "cor_sec": "#b68658", "cor_det": "#64748b", "param_lugares": False,
    },
    "Ombrelone / Guarda-Sol de Jardim": {
        "categoria": "Jardim & Paisagismo", "forma": "ombrelone",
        "largura": 2.60, "profundidade": 2.60, "altura": 2.45, "z_base": 0.00,
        "qtd_lugares": 0, "cor_padrao": "Bege Areia", "cor_sec": "#6b4423", "cor_det": "#475569", "param_lugares": False,
    },
    "Spa / Ofurô / Hidromassagem Externa": {
        "categoria": "Jardim & Paisagismo", "forma": "spa_externo",
        "largura": 2.10, "profundidade": 2.10, "altura": 0.88, "z_base": 0.00,
        "qtd_lugares": 5, "cor_padrao": "Madeira Natural (Freijó)", "cor_sec": "#38bdf8", "cor_det": "#f8fafc", "param_lugares": False,
    },
    "Planta em Vaso Pequeno (Mesa / Piso)": {
        "categoria": "Jardim & Paisagismo", "forma": "planta_red",
        "largura": 0.30, "profundidade": 0.30, "altura": 0.45, "z_base": 0.00,
        "qtd_lugares": 0, "cor_padrao": "Verde Folhagem", "cor_sec": "#b85d3b", "cor_det": "#1f5c34", "param_lugares": False,
    },
    "Planta em Vaso Médio (Ficus / Costela)": {
        "categoria": "Jardim & Paisagismo", "forma": "planta_red",
        "largura": 0.55, "profundidade": 0.55, "altura": 1.25, "z_base": 0.00,
        "qtd_lugares": 0, "cor_padrao": "Verde Folhagem", "cor_sec": "#dfd3c3", "cor_det": "#1f5c34", "param_lugares": False,
    },
    "Planta em Vaso Grande (Palmeira / Oliveira)": {
        "categoria": "Jardim & Paisagismo", "forma": "planta_red",
        "largura": 0.85, "profundidade": 0.85, "altura": 1.95, "z_base": 0.00,
        "qtd_lugares": 0, "cor_padrao": "Verde Oliva", "cor_sec": "#64748b", "cor_det": "#2f7d4a", "param_lugares": False,
    },
    "Jardineira Retangular c/ Plantas": {
        "categoria": "Jardim & Paisagismo", "forma": "jardineira",
        "largura": 1.20, "profundidade": 0.38, "altura": 0.90, "z_base": 0.00,
        "qtd_lugares": 3, "cor_padrao": "Verde Folhagem", "cor_sec": "#64748b", "cor_det": "#1f5c34", "param_lugares": False,
    },
    "Arbusto Ornamental Redondo (Buxinho / Pitósporo)": {
        "categoria": "Jardim & Paisagismo", "forma": "arbusto_red",
        "largura": 0.90, "profundidade": 0.90, "altura": 0.85, "z_base": 0.00,
        "qtd_lugares": 0, "cor_padrao": "Verde Folhagem", "cor_sec": "#1e5631", "cor_det": "#4ade80", "param_lugares": False,
    },
    "Cerca Viva / Sebe Linear de Arbustos": {
        "categoria": "Jardim & Paisagismo", "forma": "arbusto_linear",
        "largura": 2.20, "profundidade": 0.48, "altura": 1.25, "z_base": 0.00,
        "qtd_lugares": 0, "cor_padrao": "Verde Floresta", "cor_sec": "#2f7d4a", "cor_det": "#14532d", "param_lugares": False,
    },
    "Árvore Média / Frutífera (Copa 3,0m)": {
        "categoria": "Jardim & Paisagismo", "forma": "arvore_grande",
        "largura": 3.00, "profundidade": 3.00, "altura": 4.20, "z_base": 0.00,
        "qtd_lugares": 0, "cor_padrao": "Verde Folhagem", "cor_sec": "#6b4423", "cor_det": "#1e5631", "param_lugares": False,
    },
    "Árvore de Grande Porte (Ipê / Jacarandá — Copa 4,5m)": {
        "categoria": "Jardim & Paisagismo", "forma": "arvore_grande",
        "largura": 4.50, "profundidade": 4.50, "altura": 6.50, "z_base": 0.00,
        "qtd_lugares": 0, "cor_padrao": "Verde Floresta", "cor_sec": "#5c3a21", "cor_det": "#2f7d4a", "param_lugares": False,
    },
    "Palmeira Imperial / Coqueiro Alto (Alt 7,5m)": {
        "categoria": "Jardim & Paisagismo", "forma": "palmeira_alta",
        "largura": 3.20, "profundidade": 3.20, "altura": 7.50, "z_base": 0.00,
        "qtd_lugares": 0, "cor_padrao": "Verde Oliva", "cor_sec": "#8d6e63", "cor_det": "#2f7d4a", "param_lugares": False,
    },

    # ==========================================================================
    # 9. VEÍCULOS (CARROS, MOTO & BICICLETA)
    # ==========================================================================
    "Carro Hatch / Compacto (4,10×1,75m)": {
        "categoria": "Veículos", "forma": "carro",
        "largura": 1.75, "profundidade": 4.10, "altura": 1.54, "z_base": 0.00,
        "qtd_lugares": 5, "cor_padrao": "Prata Metálico", "cor_sec": "#1e293b", "cor_det": "#38bdf8", "param_lugares": False,
    },
    "Carro Sedan Médio (4,60×1,82m)": {
        "categoria": "Veículos", "forma": "carro",
        "largura": 1.82, "profundidade": 4.60, "altura": 1.48, "z_base": 0.00,
        "qtd_lugares": 5, "cor_padrao": "Grafite / Preto Fosco", "cor_sec": "#0f172a", "cor_det": "#38bdf8", "param_lugares": False,
    },
    "Carro SUV / Caminhonete (4,90×1,95m)": {
        "categoria": "Veículos", "forma": "carro_suv",
        "largura": 1.95, "profundidade": 4.90, "altura": 1.82, "z_base": 0.00,
        "qtd_lugares": 5, "cor_padrao": "Branco Fosco", "cor_sec": "#1e293b", "cor_det": "#38bdf8", "param_lugares": False,
    },
    "Moto / Motocicleta / Moto Elétrica": {
        "categoria": "Veículos", "forma": "moto",
        "largura": 0.80, "profundidade": 2.05, "altura": 1.15, "z_base": 0.00,
        "qtd_lugares": 2, "cor_padrao": "Azul Metálico", "cor_sec": "#18181b", "cor_det": "#cbd5e1", "param_lugares": False,
    },
    "Bicicleta (Aro 29 / Urbana)": {
        "categoria": "Veículos", "forma": "bicicleta",
        "largura": 0.62, "profundidade": 1.78, "altura": 1.08, "z_base": 0.00,
        "qtd_lugares": 1, "cor_padrao": "Vermelho Vinho", "cor_sec": "#18181b", "cor_det": "#cbd5e1", "param_lugares": False,
    },

    # ==========================================================================
    # 10. PESSOAS & ANIMAIS (ESCALA HUMANA & PETS)
    # ==========================================================================
    "Pessoa em Pé (1,72m)": {
        "categoria": "Pessoas & Animais", "forma": "pessoa_pe",
        "largura": 0.48, "profundidade": 0.30, "altura": 1.72, "z_base": 0.00,
        "qtd_lugares": 0, "cor_padrao": "Azul Petróleo", "cor_sec": "#e2b89b", "cor_det": "#1e293b", "param_lugares": False,
    },
    "Pessoa Sentada (1,22m)": {
        "categoria": "Pessoas & Animais", "forma": "pessoa_sentada",
        "largura": 0.48, "profundidade": 0.62, "altura": 1.22, "z_base": 0.00,
        "qtd_lugares": 0, "cor_padrao": "Cinza Urbano", "cor_sec": "#e2b89b", "cor_det": "#1e293b", "param_lugares": False,
    },
    "Casal / 2 Pessoas em Pé": {
        "categoria": "Pessoas & Animais", "forma": "casal_pe",
        "largura": 0.98, "profundidade": 0.34, "altura": 1.75, "z_base": 0.00,
        "qtd_lugares": 0, "cor_padrao": "Azul Petróleo", "cor_sec": "#e2b89b", "cor_det": "#b85d3b", "param_lugares": False,
    },
    "Criança em Pé (1,15m)": {
        "categoria": "Pessoas & Animais", "forma": "pessoa_pe",
        "largura": 0.36, "profundidade": 0.24, "altura": 1.15, "z_base": 0.00,
        "qtd_lugares": 0, "cor_padrao": "Terracota / Barro", "cor_sec": "#e2b89b", "cor_det": "#2c5f78", "param_lugares": False,
    },
    "Cachorro Porte Grande (Pastor Branco / Alemão)": {
        "categoria": "Pessoas & Animais", "forma": "cachorro",
        "largura": 0.34, "profundidade": 1.05, "altura": 0.78, "z_base": 0.00,
        "qtd_lugares": 0, "cor_padrao": "Branco Neve (Pet/Decor)", "cor_sec": "#d6cfc2", "cor_det": "#1e293b", "param_lugares": False,
    },
    "Cachorro Porte Médio / Pequeno": {
        "categoria": "Pessoas & Animais", "forma": "cachorro",
        "largura": 0.24, "profundidade": 0.68, "altura": 0.48, "z_base": 0.00,
        "qtd_lugares": 0, "cor_padrao": "Caramelo Dourado (Pet)", "cor_sec": "#8d5b34", "cor_det": "#1e293b", "param_lugares": False,
    },
    "Gato Doméstico": {
        "categoria": "Pessoas & Animais", "forma": "gato",
        "largura": 0.18, "profundidade": 0.46, "altura": 0.30, "z_base": 0.00,
        "qtd_lugares": 0, "cor_padrao": "Cinza Urbano", "cor_sec": "#cbd5e1", "cor_det": "#1e293b", "param_lugares": False,
    },

    # ==========================================================================
    # 11. ESQUADRIAS (PORTAS, JANELAS & PORTÕES — COM IMPORTAÇÃO DO PROJETO!)
    # ==========================================================================
    "Porta de Abrir 1 Folha": {
        "categoria": "Esquadrias (Portas & Janelas)", "forma": "esq_porta_abrir", "alizar_int_larg": 0.07, "alizar_int_esp": 0.015, "alizar_ext_larg": 0.07, "alizar_ext_esp": 0.015,
        "largura": 0.80, "profundidade": 0.15, "altura": 2.10, "z_base": 0.00,
        "qtd_lugares": 1, "cor_padrao": "Madeira Natural (Freijó)", "cor_sec": "#6b4423", "cor_det": "#18181b", "param_lugares": False,
    },
    "Porta de Abrir 2 Folhas": {
        "categoria": "Esquadrias (Portas & Janelas)", "forma": "esq_porta_2f", "alizar_int_larg": 0.07, "alizar_int_esp": 0.015, "alizar_ext_larg": 0.07, "alizar_ext_esp": 0.015,
        "largura": 1.60, "profundidade": 0.15, "altura": 2.10, "z_base": 0.00,
        "qtd_lugares": 2, "cor_padrao": "Madeira Natural (Freijó)", "cor_sec": "#6b4423", "cor_det": "#18181b", "param_lugares": False,
    },
    "Porta Pivotante (Entrada)": {
        "categoria": "Esquadrias (Portas & Janelas)", "forma": "esq_porta_pivot", "alizar_int_larg": 0.08, "alizar_int_esp": 0.020, "alizar_ext_larg": 0.08, "alizar_ext_esp": 0.020,
        "largura": 1.10, "profundidade": 0.15, "altura": 2.30, "z_base": 0.00,
        "qtd_lugares": 1, "cor_padrao": "Madeira Escura (Nogueira)", "cor_sec": "#18181b", "cor_det": "#cbd5e1", "param_lugares": False,
    },
    "Porta de Correr 2 Folhas (Vidro / Alumínio)": {
        "categoria": "Esquadrias (Portas & Janelas)", "forma": "esq_correr", "alizar_int_larg": 0.07, "alizar_int_esp": 0.015, "alizar_ext_larg": 0.07, "alizar_ext_esp": 0.015,
        "largura": 1.80, "profundidade": 0.15, "altura": 2.20, "z_base": 0.00,
        "qtd_lugares": 2, "cor_padrao": "Alumínio Preto Fosco", "cor_sec": "#7dd3fc", "cor_det": "#334155", "param_lugares": True,
    },
    "Porta de Correr 4 Folhas (Panorâmica)": {
        "categoria": "Esquadrias (Portas & Janelas)", "forma": "esq_correr", "alizar_int_larg": 0.07, "alizar_int_esp": 0.015, "alizar_ext_larg": 0.07, "alizar_ext_esp": 0.015,
        "largura": 3.60, "profundidade": 0.15, "altura": 2.40, "z_base": 0.00,
        "qtd_lugares": 4, "cor_padrao": "Alumínio Preto Fosco", "cor_sec": "#7dd3fc", "cor_det": "#334155", "param_lugares": True,
    },
    "Janela de Correr 2 Folhas": {
        "categoria": "Esquadrias (Portas & Janelas)", "forma": "esq_correr", "alizar_int_larg": 0.05, "alizar_int_esp": 0.015, "alizar_ext_larg": 0.05, "alizar_ext_esp": 0.015,
        "largura": 1.50, "profundidade": 0.15, "altura": 1.20, "z_base": 1.00,
        "qtd_lugares": 2, "cor_padrao": "Alumínio Preto Fosco", "cor_sec": "#7dd3fc", "cor_det": "#334155", "param_lugares": True,
    },
    "Janela de Correr 4 Folhas": {
        "categoria": "Esquadrias (Portas & Janelas)", "forma": "esq_correr", "alizar_int_larg": 0.05, "alizar_int_esp": 0.015, "alizar_ext_larg": 0.05, "alizar_ext_esp": 0.015,
        "largura": 2.40, "profundidade": 0.15, "altura": 1.20, "z_base": 1.00,
        "qtd_lugares": 4, "cor_padrao": "Alumínio Preto Fosco", "cor_sec": "#7dd3fc", "cor_det": "#334155", "param_lugares": True,
    },
    "Janela Maxim-Ar / Basculante": {
        "categoria": "Esquadrias (Portas & Janelas)", "forma": "esq_basculante", "alizar_int_larg": 0.05, "alizar_int_esp": 0.015, "alizar_ext_larg": 0.05, "alizar_ext_esp": 0.015,
        "largura": 0.80, "profundidade": 0.15, "altura": 0.60, "z_base": 1.60,
        "qtd_lugares": 1, "cor_padrao": "Alumínio Preto Fosco", "cor_sec": "#7dd3fc", "cor_det": "#334155", "param_lugares": False,
    },
    "Janela Fixa / Pele de Vidro": {
        "categoria": "Esquadrias (Portas & Janelas)", "forma": "esq_fixa", "alizar_int_larg": 0.05, "alizar_int_esp": 0.015, "alizar_ext_larg": 0.05, "alizar_ext_esp": 0.015,
        "largura": 1.60, "profundidade": 0.15, "altura": 1.50, "z_base": 0.80,
        "qtd_lugares": 1, "cor_padrao": "Alumínio Preto Fosco", "cor_sec": "#7dd3fc", "cor_det": "#334155", "param_lugares": False,
    },
    "Portão de Garagem (Basculante / Deslizante)": {
        "categoria": "Esquadrias (Portas & Janelas)", "forma": "esq_portao", "alizar_int_larg": 0.00, "alizar_int_esp": 0.000, "alizar_ext_larg": 0.08, "alizar_ext_esp": 0.020,
        "largura": 3.00, "profundidade": 0.15, "altura": 2.40, "z_base": 0.00,
        "qtd_lugares": 0, "cor_padrao": "Alumínio Preto Fosco", "cor_sec": "#334155", "cor_det": "#94a3b8", "param_lugares": False,
    },
}

OPCOES_MODELOS_HUM = list(CATALOGO_HUMANIZACAO.keys())
CATEGORIAS_HUM = list(dict.fromkeys(v["categoria"] for v in CATALOGO_HUMANIZACAO.values()))
