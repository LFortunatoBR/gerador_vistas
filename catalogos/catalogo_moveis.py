"""
Catálogo puro de Móveis e Marcenaria Paramétrica.
Edite este arquivo para adicionar novos tipos de móveis, materiais ou presets
sem precisar alterar a lógica 3D/2D em motor_moveis.py.
"""

OPCOES_TIPO_FRENTE = [
    "Portas de Abrir",
    "Portas de Correr",
    "Gavetas",
    "Misto (Portas + Gavetas)",
    "Basculante",
    "Aberto (Sem Portas)",
]

OPCOES_MATERIAL_CAIXA = [
    "MDF Tapuã",
    "MDF Branco TX",
    "MDF Freijó",
    "MDF Grafite",
    "MDF Cinza",
    "Madeira Maciça",
    "Metalon Preto Fosco",
    "Alvenaria / Drywall",
]

OPCOES_MATERIAL_TAMPO = [
    "Sem Tampo",
    "Granito Preto São Gabriel",
    "Quartzo Branco",
    "Mármore Travertino",
    "Porcelanato",
    "MDF Tapuã",
    "Vidro Temperado",
]

OPCOES_ORIENTACAO_MOVEL = {
    0.0: "Sul (-Y) [0°]",
    90.0: "Leste (+X) [90°]",
    180.0: "Norte (+Y) [180°]",
    270.0: "Oeste (-X) [270°]",
}

# Para adicionar um novo tipo de móvel, basta incluir uma nova entrada neste dicionário.
# `modelo_geom` define a família geométrica:
#   "armario" (padrão), "bancada", "cama", "sofa"
PRESETS_CATEGORIA = {
    "Armário Baixo / Balcão": {
        "modelo_geom": "armario",
        "largura": 1.80, "profundidade": 0.60, "altura": 0.88, "z_base": 0.00,
        "tipo_frente": "Misto (Portas + Gavetas)", "material_caixa": "MDF Tapuã",
        "material_tampo": "Granito Preto São Gabriel", "esp_tampo": 0.04, "alt_rodape": 0.10,
        "qtd_modulos": 3, "qtd_prateleiras": 1, "qtd_gavetas": 3,
        "tem_cabideiro": False, "tem_maleiro": False,
    },
    "Armário Aéreo": {
        "modelo_geom": "armario",
        "largura": 1.80, "profundidade": 0.35, "altura": 0.70, "z_base": 1.50,
        "tipo_frente": "Portas de Abrir", "material_caixa": "MDF Branco TX",
        "material_tampo": "Sem Tampo", "esp_tampo": 0.00, "alt_rodape": 0.00,
        "qtd_modulos": 3, "qtd_prateleiras": 1, "qtd_gavetas": 0,
        "tem_cabideiro": False, "tem_maleiro": False,
    },
    "Guarda-Roupa / Closet": {
        "modelo_geom": "armario",
        "largura": 2.40, "profundidade": 0.60, "altura": 2.50, "z_base": 0.00,
        "tipo_frente": "Portas de Correr", "material_caixa": "MDF Tapuã",
        "material_tampo": "Sem Tampo", "esp_tampo": 0.00, "alt_rodape": 0.08,
        "qtd_modulos": 3, "qtd_prateleiras": 4, "qtd_gavetas": 4,
        "tem_cabideiro": True, "tem_maleiro": True,
    },
    "Torre Quente / Cristaleira": {
        "modelo_geom": "armario",
        "largura": 0.75, "profundidade": 0.60, "altura": 2.30, "z_base": 0.00,
        "tipo_frente": "Misto (Portas + Gavetas)", "material_caixa": "MDF Grafite",
        "material_tampo": "Sem Tampo", "esp_tampo": 0.00, "alt_rodape": 0.10,
        "qtd_modulos": 1, "qtd_prateleiras": 4, "qtd_gavetas": 2,
        "tem_cabideiro": False, "tem_maleiro": False,
    },
    "Gabinete de Banheiro": {
        "modelo_geom": "armario",
        "largura": 1.00, "profundidade": 0.48, "altura": 0.62, "z_base": 0.25,
        "tipo_frente": "Gavetas", "material_caixa": "MDF Tapuã",
        "material_tampo": "Quartzo Branco", "esp_tampo": 0.04, "alt_rodape": 0.00,
        "qtd_modulos": 2, "qtd_prateleiras": 1, "qtd_gavetas": 2,
        "tem_cabideiro": False, "tem_maleiro": False,
    },
    "Bancada / Ilha / Mesa": {
        "modelo_geom": "bancada",
        "largura": 1.80, "profundidade": 0.85, "altura": 0.76, "z_base": 0.00,
        "tipo_frente": "Aberto (Sem Portas)", "material_caixa": "Metalon Preto Fosco",
        "material_tampo": "Granito Preto São Gabriel", "esp_tampo": 0.04, "alt_rodape": 0.00,
        "qtd_modulos": 1, "qtd_prateleiras": 0, "qtd_gavetas": 0,
        "tem_cabideiro": False, "tem_maleiro": False,
    },
    "Bancada Gourmet / Ilha Alta": {
        "modelo_geom": "bancada",
        "largura": 2.20, "profundidade": 0.75, "altura": 0.92, "z_base": 0.00,
        "tipo_frente": "Aberto (Sem Portas)", "material_caixa": "MDF Tapuã",
        "material_tampo": "Granito Preto São Gabriel", "esp_tampo": 0.04, "alt_rodape": 0.00,
        "qtd_modulos": 1, "qtd_prateleiras": 1, "qtd_gavetas": 0,
        "tem_cabideiro": False, "tem_maleiro": False,
    },
    "Escrivaninha / Home Office": {
        "modelo_geom": "bancada",
        "largura": 1.50, "profundidade": 0.60, "altura": 0.75, "z_base": 0.00,
        "tipo_frente": "Aberto (Sem Portas)", "material_caixa": "Metalon Preto Fosco",
        "material_tampo": "MDF Tapuã", "esp_tampo": 0.03, "alt_rodape": 0.00,
        "qtd_modulos": 1, "qtd_prateleiras": 0, "qtd_gavetas": 0,
        "tem_cabideiro": False, "tem_maleiro": False,
    },
    "Rack / Home TV": {
        "modelo_geom": "armario",
        "largura": 2.20, "profundidade": 0.45, "altura": 0.55, "z_base": 0.00,
        "tipo_frente": "Gavetas", "material_caixa": "MDF Tapuã",
        "material_tampo": "MDF Tapuã", "esp_tampo": 0.03, "alt_rodape": 0.06,
        "qtd_modulos": 3, "qtd_prateleiras": 1, "qtd_gavetas": 3,
        "tem_cabideiro": False, "tem_maleiro": False,
    },
    "Painel Ripado / TV": {
        "modelo_geom": "armario",
        "largura": 2.40, "profundidade": 0.06, "altura": 2.40, "z_base": 0.00,
        "tipo_frente": "Aberto (Sem Portas)", "material_caixa": "MDF Tapuã",
        "material_tampo": "Sem Tampo", "esp_tampo": 0.00, "alt_rodape": 0.00,
        "qtd_modulos": 6, "qtd_prateleiras": 0, "qtd_gavetas": 0,
        "tem_cabideiro": False, "tem_maleiro": False,
    },
    "Estante / Nicho Aberto": {
        "modelo_geom": "armario",
        "largura": 1.40, "profundidade": 0.35, "altura": 2.10, "z_base": 0.00,
        "tipo_frente": "Aberto (Sem Portas)", "material_caixa": "MDF Tapuã",
        "material_tampo": "Sem Tampo", "esp_tampo": 0.00, "alt_rodape": 0.06,
        "qtd_modulos": 2, "qtd_prateleiras": 5, "qtd_gavetas": 0,
        "tem_cabideiro": False, "tem_maleiro": False,
    },
    "Armário Lavanderia / Tanque": {
        "modelo_geom": "armario",
        "largura": 1.40, "profundidade": 0.60, "altura": 0.88, "z_base": 0.00,
        "tipo_frente": "Portas de Abrir", "material_caixa": "MDF Branco TX",
        "material_tampo": "Granito Preto São Gabriel", "esp_tampo": 0.04, "alt_rodape": 0.12,
        "qtd_modulos": 3, "qtd_prateleiras": 1, "qtd_gavetas": 0,
        "tem_cabideiro": False, "tem_maleiro": False,
    },
    "Cama / Cabeceira": {
        "modelo_geom": "cama",
        "largura": 1.68, "profundidade": 2.08, "altura": 1.15, "z_base": 0.00,
        "tipo_frente": "Aberto (Sem Portas)", "material_caixa": "MDF Tapuã",
        "material_tampo": "Sem Tampo", "esp_tampo": 0.00, "alt_rodape": 0.00,
        "qtd_modulos": 1, "qtd_prateleiras": 0, "qtd_gavetas": 0,
        "tem_cabideiro": False, "tem_maleiro": False,
    },
    "Sofá / Poltrona": {
        "modelo_geom": "sofa",
        "largura": 2.20, "profundidade": 0.95, "altura": 0.85, "z_base": 0.00,
        "tipo_frente": "Aberto (Sem Portas)", "material_caixa": "MDF Cinza",
        "material_tampo": "Sem Tampo", "esp_tampo": 0.00, "alt_rodape": 0.00,
        "qtd_modulos": 3, "qtd_prateleiras": 0, "qtd_gavetas": 0,
        "tem_cabideiro": False, "tem_maleiro": False,
    },
}

OPCOES_CATEGORIA_MOVEL = list(PRESETS_CATEGORIA.keys())
