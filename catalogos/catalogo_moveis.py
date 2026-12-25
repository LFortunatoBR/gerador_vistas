"""
Catálogo puro de Móveis e Marcenaria Paramétrica (Simétrica e Assimétrica).
Edite este arquivo para adicionar novos tipos de móveis, materiais, cores ou presets
sem precisar alterar a lógica geométrica 3D/2D em `motor_moveis.py`.
"""

OPCOES_TIPO_FRENTE = [
    "Portas de Abrir",
    "Portas de Correr",
    "Gavetas",
    "Misto (Portas + Gavetas)",
    "Basculante",
    "Aberto (Sem Portas)",
]

OPCOES_TIPO_MODULO = [
    "Portas de Abrir",
    "Portas de Correr",
    "Gaveteiro",
    "Nicho Aberto",
    "Basculante",
    "Cabideiro",
]

OPCOES_ESPESSURA_CHAPA_MM = [15, 18, 25, 30, 36]

OPCOES_MATERIAL_CAIXA = [
    "MDF Tapuã",
    "MDF Branco TX",
    "MDF Freijó",
    "MDF Linho Fendi",
    "MDF Grafite",
    "MDF Cinza",
    "MDF Louro Freijó",
    "MDF Carvalho Hanover",
    "Madeira Maciça",
    "Compensado Naval",
    "Metalon Preto Fosco",
    "Alvenaria / Drywall",
]

OPCOES_COR_ACABAMENTO = [
    "Natural / Padrão do Material",
    "Branco TX Fosco",
    "Off-White / Laca Fosca",
    "Linho Fendi",
    "Tapuã Amadeirado",
    "Freijó Natural",
    "Carvalho Claro",
    "Cinza Sagrado / Chumbo",
    "Grafite Fosco",
    "Preto Fosco",
    "Areia / Gianduia",
    "Verde Sálvia",
    "Azul Petróleo",
]

OPCOES_MATERIAL_TAMPO = [
    "Sem Tampo",
    "Granito Preto São Gabriel",
    "Quartzo Branco",
    "Quartzo Cinza",
    "Mármore Travertino",
    "Mármore Branco Paraná",
    "Porcelanato Esculpido",
    "MDF Tapuã",
    "MDF Branco TX",
    "Madeira Maciça",
    "Vidro Temperado",
]

OPCOES_PUXADOR = [
    "Cava / Perfil Gola 45°",
    "Perfil Alumínio Anodizado",
    "Perfil Preto Fosco",
    "Alça / Barra Metálica",
    "Ponto / Botão",
    "Fecho Toque (Sem Puxador)",
    "Sem Puxador",
]

OPCOES_ORIENTACAO_MOVEL = {
    0.0: "Sul (-Y) [0°]",
    90.0: "Leste (+X) [90°]",
    180.0: "Norte (+Y) [180°]",
    270.0: "Oeste (-X) [270°]",
}

# Cada entrada pode opcionalmente incluir `modulos_custom` para já nascer com
# modulação assimétrica real (ex.: gabinete de banheiro com gaveteiro + 2 portas).
PRESETS_CATEGORIA = {
    "Armário Baixo / Balcão": {
        "modelo_geom": "armario",
        "largura": 1.80, "profundidade": 0.60, "altura": 0.86, "z_base": 0.00,
        "tipo_frente": "Misto (Portas + Gavetas)", "material_caixa": "MDF Tapuã",
        "cor_caixa": "Tapuã Amadeirado", "material_frente": "MDF Tapuã", "cor_frente": "Tapuã Amadeirado",
        "material_tampo": "Granito Preto São Gabriel", "cor_tampo": "Preto São Gabriel Polido",
        "puxador": "Cava / Perfil Gola 45°", "esp_chapa": 0.018, "esp_tampo": 0.04, "alt_rodape": 0.10,
        "qtd_modulos": 3, "qtd_prateleiras": 1, "qtd_gavetas": 3,
        "tem_cabideiro": False, "tem_maleiro": False,
        "modulos_custom": [
            {"largura_m": 0.50, "tipo": "Gaveteiro", "qtd_portas": 0, "nicho_aberto": False, "qtd_prateleiras": 0, "qtd_gavetas": 3, "tem_cabideiro": False, "tem_maleiro": False, "larguras_portas_str": "", "obs_modulo": "Gaveteiro talheres/panos"},
            {"largura_m": 0.80, "tipo": "Portas de Abrir", "qtd_portas": 2, "nicho_aberto": False, "qtd_prateleiras": 1, "qtd_gavetas": 0, "tem_cabideiro": False, "tem_maleiro": False, "larguras_portas_str": "", "obs_modulo": "Armário 2 portas + 1 prateleira"},
            {"largura_m": 0.50, "tipo": "Portas de Abrir", "qtd_portas": 1, "nicho_aberto": False, "qtd_prateleiras": 1, "qtd_gavetas": 0, "tem_cabideiro": False, "tem_maleiro": False, "larguras_portas_str": "", "obs_modulo": "1 porta + 1 prateleira"},
        ],
    },
    "Armário Aéreo Cozinha Inferior (38 cm)": {
        "modelo_geom": "armario",
        "largura": 1.80, "profundidade": 0.38, "altura": 0.60, "z_base": 1.50,
        "tipo_frente": "Portas de Abrir", "material_caixa": "MDF Branco TX",
        "cor_caixa": "Branco TX Fosco", "material_frente": "MDF Tapuã", "cor_frente": "Tapuã Amadeirado",
        "material_tampo": "Sem Tampo", "cor_tampo": "",
        "puxador": "Cava / Perfil Gola 45°", "esp_chapa": 0.018, "esp_tampo": 0.00, "alt_rodape": 0.00,
        "qtd_modulos": 3, "qtd_prateleiras": 1, "qtd_gavetas": 0,
        "tem_cabideiro": False, "tem_maleiro": False,
        "modulos_custom": [
            {"largura_m": 0.60, "tipo": "Portas de Abrir", "qtd_portas": 1, "nicho_aberto": False, "qtd_prateleiras": 1, "qtd_gavetas": 0, "tem_cabideiro": False, "tem_maleiro": False, "larguras_portas_str": "", "obs_modulo": "Aéreo 38cm (60cm acima bancada)"},
            {"largura_m": 0.60, "tipo": "Portas de Abrir", "qtd_portas": 1, "nicho_aberto": False, "qtd_prateleiras": 1, "qtd_gavetas": 0, "tem_cabideiro": False, "tem_maleiro": False, "larguras_portas_str": "", "obs_modulo": "Aéreo 38cm"},
            {"largura_m": 0.60, "tipo": "Nicho Aberto", "qtd_portas": 0, "nicho_aberto": True, "qtd_prateleiras": 1, "qtd_gavetas": 0, "tem_cabideiro": False, "tem_maleiro": False, "larguras_portas_str": "", "obs_modulo": "Nicho temperos/decor"},
        ],
    },
    "Armário Aéreo Cozinha Superior (50 cm)": {
        "modelo_geom": "armario",
        "largura": 1.80, "profundidade": 0.50, "altura": 0.55, "z_base": 2.10,
        "tipo_frente": "Basculante", "material_caixa": "MDF Branco TX",
        "cor_caixa": "Branco TX Fosco", "material_frente": "MDF Branco TX", "cor_frente": "Off-White / Laca Fosca",
        "material_tampo": "Sem Tampo", "cor_tampo": "",
        "puxador": "Fecho Toque (Sem Puxador)", "esp_chapa": 0.018, "esp_tampo": 0.00, "alt_rodape": 0.00,
        "qtd_modulos": 2, "qtd_prateleiras": 0, "qtd_gavetas": 0,
        "tem_cabideiro": False, "tem_maleiro": False,
        "modulos_custom": [
            {"largura_m": 0.90, "tipo": "Basculante", "qtd_portas": 1, "nicho_aberto": False, "qtd_prateleiras": 0, "qtd_gavetas": 0, "tem_cabideiro": False, "tem_maleiro": False, "larguras_portas_str": "", "obs_modulo": "Maleiro superior profundo 50cm"},
            {"largura_m": 0.90, "tipo": "Basculante", "qtd_portas": 1, "nicho_aberto": False, "qtd_prateleiras": 0, "qtd_gavetas": 0, "tem_cabideiro": False, "tem_maleiro": False, "larguras_portas_str": "", "obs_modulo": "Maleiro superior profundo 50cm"},
        ],
    },
    "Armário Aéreo": {
        "modelo_geom": "armario",
        "largura": 1.80, "profundidade": 0.35, "altura": 0.70, "z_base": 1.50,
        "tipo_frente": "Portas de Abrir", "material_caixa": "MDF Branco TX",
        "cor_caixa": "Branco TX Fosco", "material_frente": "MDF Branco TX", "cor_frente": "Branco TX Fosco",
        "material_tampo": "Sem Tampo", "cor_tampo": "",
        "puxador": "Cava / Perfil Gola 45°", "esp_chapa": 0.018, "esp_tampo": 0.00, "alt_rodape": 0.00,
        "qtd_modulos": 3, "qtd_prateleiras": 1, "qtd_gavetas": 0,
        "tem_cabideiro": False, "tem_maleiro": False,
    },
    "Gabinete de Banheiro (Gaveteiro + Portas)": {
        "modelo_geom": "armario",
        "largura": 1.10, "profundidade": 0.48, "altura": 0.62, "z_base": 0.24,
        "tipo_frente": "Misto (Portas + Gavetas)", "material_caixa": "MDF Linho Fendi",
        "cor_caixa": "Linho Fendi", "material_frente": "MDF Linho Fendi", "cor_frente": "Linho Fendi",
        "material_tampo": "Granito Preto São Gabriel", "cor_tampo": "Preto São Gabriel Polido",
        "puxador": "Cava / Perfil Gola 45°", "esp_chapa": 0.018, "esp_tampo": 0.04, "alt_rodape": 0.00,
        "qtd_modulos": 2, "qtd_prateleiras": 1, "qtd_gavetas": 3,
        "tem_cabideiro": False, "tem_maleiro": False,
        "modulos_custom": [
            {"largura_m": 0.38, "tipo": "Gaveteiro", "qtd_portas": 0, "nicho_aberto": False, "qtd_prateleiras": 0, "qtd_gavetas": 3, "tem_cabideiro": False, "tem_maleiro": False, "larguras_portas_str": "", "obs_modulo": "Gaveteiro lateral 3 gavetas"},
            {"largura_m": 0.72, "tipo": "Portas de Abrir", "qtd_portas": 2, "nicho_aberto": False, "qtd_prateleiras": 1, "qtd_gavetas": 0, "tem_cabideiro": False, "tem_maleiro": False, "larguras_portas_str": "", "obs_modulo": "Sob cuba: 2 portas + 1 prateleira"},
        ],
    },
    "Gabinete de Banheiro": {
        "modelo_geom": "armario",
        "largura": 1.00, "profundidade": 0.48, "altura": 0.62, "z_base": 0.25,
        "tipo_frente": "Gavetas", "material_caixa": "MDF Tapuã",
        "cor_caixa": "Tapuã Amadeirado", "material_frente": "MDF Tapuã", "cor_frente": "Tapuã Amadeirado",
        "material_tampo": "Quartzo Branco", "cor_tampo": "Branco Polido",
        "puxador": "Cava / Perfil Gola 45°", "esp_chapa": 0.018, "esp_tampo": 0.04, "alt_rodape": 0.00,
        "qtd_modulos": 2, "qtd_prateleiras": 1, "qtd_gavetas": 2,
        "tem_cabideiro": False, "tem_maleiro": False,
    },
    "Guarda-Roupa / Closet": {
        "modelo_geom": "armario",
        "largura": 2.40, "profundidade": 0.60, "altura": 2.50, "z_base": 0.00,
        "tipo_frente": "Portas de Correr", "material_caixa": "MDF Tapuã",
        "cor_caixa": "Tapuã Amadeirado", "material_frente": "MDF Linho Fendi", "cor_frente": "Linho Fendi",
        "material_tampo": "Sem Tampo", "cor_tampo": "",
        "puxador": "Perfil Alumínio Anodizado", "esp_chapa": 0.018, "esp_tampo": 0.00, "alt_rodape": 0.08,
        "qtd_modulos": 3, "qtd_prateleiras": 4, "qtd_gavetas": 4,
        "tem_cabideiro": True, "tem_maleiro": True,
        "modulos_custom": [
            {"largura_m": 0.80, "tipo": "Portas de Correr", "qtd_portas": 1, "nicho_aberto": False, "qtd_prateleiras": 3, "qtd_gavetas": 4, "tem_cabideiro": False, "tem_maleiro": True, "larguras_portas_str": "", "obs_modulo": "Gaveteiro + prateleiras + maleiro"},
            {"largura_m": 0.80, "tipo": "Portas de Correr", "qtd_portas": 1, "nicho_aberto": False, "qtd_prateleiras": 1, "qtd_gavetas": 0, "tem_cabideiro": True, "tem_maleiro": True, "larguras_portas_str": "", "obs_modulo": "Cabideiro roupas longas"},
            {"largura_m": 0.80, "tipo": "Portas de Correr", "qtd_portas": 1, "nicho_aberto": False, "qtd_prateleiras": 2, "qtd_gavetas": 0, "tem_cabideiro": True, "tem_maleiro": True, "larguras_portas_str": "", "obs_modulo": "Cabideiro + calceiro/prateleiras"},
        ],
    },
    "Torre Quente / Cristaleira": {
        "modelo_geom": "armario",
        "largura": 0.75, "profundidade": 0.60, "altura": 2.30, "z_base": 0.00,
        "tipo_frente": "Misto (Portas + Gavetas)", "material_caixa": "MDF Grafite",
        "cor_caixa": "Grafite Fosco", "material_frente": "MDF Grafite", "cor_frente": "Grafite Fosco",
        "material_tampo": "Sem Tampo", "cor_tampo": "",
        "puxador": "Perfil Preto Fosco", "esp_chapa": 0.018, "esp_tampo": 0.00, "alt_rodape": 0.10,
        "qtd_modulos": 1, "qtd_prateleiras": 4, "qtd_gavetas": 2,
        "tem_cabideiro": False, "tem_maleiro": False,
    },
    "Bancada / Ilha / Mesa": {
        "modelo_geom": "bancada",
        "largura": 1.80, "profundidade": 0.85, "altura": 0.76, "z_base": 0.00,
        "tipo_frente": "Aberto (Sem Portas)", "material_caixa": "Metalon Preto Fosco",
        "cor_caixa": "Preto Fosco", "material_frente": "Metalon Preto Fosco", "cor_frente": "Preto Fosco",
        "material_tampo": "Granito Preto São Gabriel", "cor_tampo": "Preto São Gabriel Polido",
        "puxador": "Sem Puxador", "esp_chapa": 0.025, "esp_tampo": 0.04, "alt_rodape": 0.00,
        "qtd_modulos": 1, "qtd_prateleiras": 0, "qtd_gavetas": 0,
        "tem_cabideiro": False, "tem_maleiro": False,
    },
    "Bancada Gourmet / Ilha Alta": {
        "modelo_geom": "bancada",
        "largura": 2.20, "profundidade": 0.75, "altura": 0.92, "z_base": 0.00,
        "tipo_frente": "Aberto (Sem Portas)", "material_caixa": "MDF Tapuã",
        "cor_caixa": "Tapuã Amadeirado", "material_frente": "MDF Tapuã", "cor_frente": "Tapuã Amadeirado",
        "material_tampo": "Granito Preto São Gabriel", "cor_tampo": "Preto São Gabriel Polido",
        "puxador": "Sem Puxador", "esp_chapa": 0.025, "esp_tampo": 0.04, "alt_rodape": 0.00,
        "qtd_modulos": 1, "qtd_prateleiras": 1, "qtd_gavetas": 0,
        "tem_cabideiro": False, "tem_maleiro": False,
    },
    "Escrivaninha / Home Office": {
        "modelo_geom": "bancada",
        "largura": 1.50, "profundidade": 0.60, "altura": 0.75, "z_base": 0.00,
        "tipo_frente": "Aberto (Sem Portas)", "material_caixa": "Metalon Preto Fosco",
        "cor_caixa": "Preto Fosco", "material_frente": "MDF Tapuã", "cor_frente": "Tapuã Amadeirado",
        "material_tampo": "MDF Tapuã", "cor_tampo": "Tapuã Amadeirado",
        "puxador": "Sem Puxador", "esp_chapa": 0.025, "esp_tampo": 0.03, "alt_rodape": 0.00,
        "qtd_modulos": 1, "qtd_prateleiras": 0, "qtd_gavetas": 0,
        "tem_cabideiro": False, "tem_maleiro": False,
    },
    "Rack / Home TV": {
        "modelo_geom": "armario",
        "largura": 2.20, "profundidade": 0.45, "altura": 0.55, "z_base": 0.00,
        "tipo_frente": "Gavetas", "material_caixa": "MDF Tapuã",
        "cor_caixa": "Tapuã Amadeirado", "material_frente": "MDF Linho Fendi", "cor_frente": "Linho Fendi",
        "material_tampo": "MDF Tapuã", "cor_tampo": "Tapuã Amadeirado",
        "puxador": "Fecho Toque (Sem Puxador)", "esp_chapa": 0.018, "esp_tampo": 0.03, "alt_rodape": 0.06,
        "qtd_modulos": 3, "qtd_prateleiras": 1, "qtd_gavetas": 3,
        "tem_cabideiro": False, "tem_maleiro": False,
    },
    "Painel Ripado / TV": {
        "modelo_geom": "armario",
        "largura": 2.40, "profundidade": 0.06, "altura": 2.40, "z_base": 0.00,
        "tipo_frente": "Aberto (Sem Portas)", "material_caixa": "MDF Tapuã",
        "cor_caixa": "Tapuã Amadeirado", "material_frente": "MDF Tapuã", "cor_frente": "Tapuã Amadeirado",
        "material_tampo": "Sem Tampo", "cor_tampo": "",
        "puxador": "Sem Puxador", "esp_chapa": 0.018, "esp_tampo": 0.00, "alt_rodape": 0.00,
        "qtd_modulos": 6, "qtd_prateleiras": 0, "qtd_gavetas": 0,
        "tem_cabideiro": False, "tem_maleiro": False,
    },
    "Estante / Nicho Aberto": {
        "modelo_geom": "armario",
        "largura": 1.40, "profundidade": 0.35, "altura": 2.10, "z_base": 0.00,
        "tipo_frente": "Aberto (Sem Portas)", "material_caixa": "MDF Tapuã",
        "cor_caixa": "Tapuã Amadeirado", "material_frente": "MDF Tapuã", "cor_frente": "Tapuã Amadeirado",
        "material_tampo": "Sem Tampo", "cor_tampo": "",
        "puxador": "Sem Puxador", "esp_chapa": 0.025, "esp_tampo": 0.00, "alt_rodape": 0.06,
        "qtd_modulos": 2, "qtd_prateleiras": 5, "qtd_gavetas": 0,
        "tem_cabideiro": False, "tem_maleiro": False,
    },
    "Armário Lavanderia / Tanque": {
        "modelo_geom": "armario",
        "largura": 1.40, "profundidade": 0.60, "altura": 0.88, "z_base": 0.00,
        "tipo_frente": "Portas de Abrir", "material_caixa": "MDF Branco TX",
        "cor_caixa": "Branco TX Fosco", "material_frente": "MDF Branco TX", "cor_frente": "Branco TX Fosco",
        "material_tampo": "Granito Preto São Gabriel", "cor_tampo": "Preto São Gabriel Polido",
        "puxador": "Perfil Alumínio Anodizado", "esp_chapa": 0.018, "esp_tampo": 0.04, "alt_rodape": 0.12,
        "qtd_modulos": 3, "qtd_prateleiras": 1, "qtd_gavetas": 0,
        "tem_cabideiro": False, "tem_maleiro": False,
    },
    "Cama / Cabeceira": {
        "modelo_geom": "cama",
        "largura": 1.68, "profundidade": 2.08, "altura": 1.15, "z_base": 0.00,
        "tipo_frente": "Aberto (Sem Portas)", "material_caixa": "MDF Tapuã",
        "cor_caixa": "Tapuã Amadeirado", "material_frente": "MDF Tapuã", "cor_frente": "Tapuã Amadeirado",
        "material_tampo": "Sem Tampo", "cor_tampo": "",
        "puxador": "Sem Puxador", "esp_chapa": 0.025, "esp_tampo": 0.00, "alt_rodape": 0.00,
        "qtd_modulos": 1, "qtd_prateleiras": 0, "qtd_gavetas": 0,
        "tem_cabideiro": False, "tem_maleiro": False,
    },
    "Sofá / Poltrona": {
        "modelo_geom": "sofa",
        "largura": 2.20, "profundidade": 0.95, "altura": 0.85, "z_base": 0.00,
        "tipo_frente": "Aberto (Sem Portas)", "material_caixa": "MDF Cinza",
        "cor_caixa": "Linho Fendi", "material_frente": "MDF Cinza", "cor_frente": "Linho Fendi",
        "material_tampo": "Sem Tampo", "cor_tampo": "",
        "puxador": "Sem Puxador", "esp_chapa": 0.025, "esp_tampo": 0.00, "alt_rodape": 0.00,
        "qtd_modulos": 3, "qtd_prateleiras": 0, "qtd_gavetas": 0,
        "tem_cabideiro": False, "tem_maleiro": False,
    },
}

OPCOES_CATEGORIA_MOVEL = list(PRESETS_CATEGORIA.keys())
