"""
Catálogo Técnico de Marmoraria (Pedras Ornamentais, Bordas, Recortes e Presets).
Edite este arquivo para adicionar novas pedras, cubas ou tipos de peças sem alterar
a geometria 3D/2D/DXF em `motores/motor_marmoraria.py`.
"""

OPCOES_PEDRA_MARMORARIA = [
    "Granito Preto São Gabriel",
    "Granito Preto Absoluto",
    "Granito Verde Ubatuba",
    "Granito Branco Itaúnas",
    "Granito Branco Siena",
    "Granito Cinza Andorinha",
    "Quartzo Branco Stellar",
    "Quartzo Branco Puro (Supernano)",
    "Quartzo Cinza",
    "Quartzo Calacatta",
    "Mármore Branco Paraná",
    "Mármore Travertino Romano",
    "Mármore Travertino Nacional",
    "Mármore Carrara",
    "Quartzito Taj Mahal",
    "Quartzito Mont Blanc",
    "Porcelanato Esculpido (Portinari/Portobello)",
]

OPCOES_ACABAMENTO_SUPERFICIE = [
    "Polido",
    "Escovado / Levigado (Fosco)",
    "Acetinado",
    "Flameado (Antiderrapante)",
]

OPCOES_ACABAMENTO_BORDA = [
    "Meia-Esquadria 45°",
    "Reto Polido",
    "Boleado / Meia-Cana",
    "Chanfrado 45°",
    "Borda Dupla (4 cm)",
    "Com Pingadeira (Friso Inferior)",
]

OPCOES_ILHARGA = [
    "Sem Ilharga",
    "Ilharga Esquerda",
    "Ilharga Direita",
    "Ambas (Cascata / Pórtico)",
]

OPCOES_TIPO_CUBA = [
    "Sem Cuba",
    "Cuba Embutir Inox (50x40)",
    "Cuba Embutir Inox Dupla (80x42)",
    "Cuba Louça Embutir (45x32)",
    "Cuba Apoio / Sobrepor (Furo Válvula)",
    "Cuba Esculpida na Própria Pedra",
]

DIMS_CUBA_PADRAO = {
    "Sem Cuba": (0.0, 0.0),
    "Cuba Embutir Inox (50x40)": (0.50, 0.40),
    "Cuba Embutir Inox Dupla (80x42)": (0.80, 0.42),
    "Cuba Louça Embutir (45x32)": (0.45, 0.32),
    "Cuba Apoio / Sobrepor (Furo Válvula)": (0.12, 0.12),
    "Cuba Esculpida na Própria Pedra": (0.50, 0.34),
}

OPCOES_TIPO_COOKTOP = [
    "Sem Cooktop",
    "Cooktop 4 Bocas (56x48)",
    "Cooktop 5 Bocas (73x48)",
    "Cooktop 2 Bocas (30x48)",
]

DIMS_COOKTOP_PADRAO = {
    "Sem Cooktop": (0.0, 0.0),
    "Cooktop 4 Bocas (56x48)": (0.56, 0.48),
    "Cooktop 5 Bocas (73x48)": (0.73, 0.48),
    "Cooktop 2 Bocas (30x48)": (0.30, 0.48),
}

PRESETS_MARMORARIA = {
    "Bancada de Cozinha": {
        "classe": "bancada",
        "pedra": "Granito Preto São Gabriel",
        "acabamento_sup": "Polido",
        "borda": "Meia-Esquadria 45°",
        "comprimento": 2.40, "profundidade": 0.62, "espessura": 0.02, "z_topo": 0.90,
        "alt_saia": 0.06, "alt_frontao": 0.12,
        "frontao_esq": False, "frontao_dir": False,
        "ilharga": "Sem Ilharga", "alt_ilharga": 0.90,
        "tipo_cuba": "Cuba Embutir Inox (50x40)", "pos_cuba_x": 0.70,
        "tipo_cooktop": "Cooktop 4 Bocas (56x48)", "pos_cooktop_x": 1.80,
        "pingadeira": False, "orelha_m": 0.00,
    },
    "Bancada Cozinha / Ilha c/ Ilharga (Cascata)": {
        "classe": "bancada",
        "pedra": "Granito Preto São Gabriel",
        "acabamento_sup": "Polido",
        "borda": "Meia-Esquadria 45°",
        "comprimento": 2.20, "profundidade": 0.80, "espessura": 0.02, "z_topo": 0.92,
        "alt_saia": 0.06, "alt_frontao": 0.00,
        "frontao_esq": False, "frontao_dir": False,
        "ilharga": "Ambas (Cascata / Pórtico)", "alt_ilharga": 0.92,
        "tipo_cuba": "Sem Cuba", "pos_cuba_x": 1.10,
        "tipo_cooktop": "Sem Cooktop", "pos_cooktop_x": 1.10,
        "pingadeira": False, "orelha_m": 0.00,
    },
    "Bancada de Banheiro / Lavabo": {
        "classe": "bancada",
        "pedra": "Granito Preto São Gabriel",
        "acabamento_sup": "Polido",
        "borda": "Meia-Esquadria 45°",
        "comprimento": 1.10, "profundidade": 0.50, "espessura": 0.02, "z_topo": 0.88,
        "alt_saia": 0.15, "alt_frontao": 0.10,
        "frontao_esq": True, "frontao_dir": False,
        "ilharga": "Sem Ilharga", "alt_ilharga": 0.88,
        "tipo_cuba": "Cuba Esculpida na Própria Pedra", "pos_cuba_x": 0.68,
        "tipo_cooktop": "Sem Cooktop", "pos_cooktop_x": 0.55,
        "pingadeira": False, "orelha_m": 0.00,
    },
    "Bancada de Lavanderia / Tanque": {
        "classe": "bancada",
        "pedra": "Granito Cinza Andorinha",
        "acabamento_sup": "Polido",
        "borda": "Reto Polido",
        "comprimento": 1.50, "profundidade": 0.60, "espessura": 0.02, "z_topo": 0.90,
        "alt_saia": 0.05, "alt_frontao": 0.10,
        "frontao_esq": True, "frontao_dir": False,
        "ilharga": "Ilharga Direita", "alt_ilharga": 0.90,
        "tipo_cuba": "Cuba Embutir Inox (50x40)", "pos_cuba_x": 0.55,
        "tipo_cooktop": "Sem Cooktop", "pos_cooktop_x": 0.75,
        "pingadeira": False, "orelha_m": 0.00,
    },
    "Soleira de Porta": {
        "classe": "soleira",
        "pedra": "Granito Preto São Gabriel",
        "acabamento_sup": "Polido",
        "borda": "Reto Polido",
        "comprimento": 0.82, "profundidade": 0.15, "espessura": 0.02, "z_topo": 0.02,
        "alt_saia": 0.00, "alt_frontao": 0.00,
        "frontao_esq": False, "frontao_dir": False,
        "ilharga": "Sem Ilharga", "alt_ilharga": 0.00,
        "tipo_cuba": "Sem Cuba", "pos_cuba_x": 0.00,
        "tipo_cooktop": "Sem Cooktop", "pos_cooktop_x": 0.00,
        "pingadeira": False, "orelha_m": 0.00,
    },
    "Peitoril / Pingadeira de Janela": {
        "classe": "peitoril",
        "pedra": "Granito Branco Itaúnas",
        "acabamento_sup": "Polido",
        "borda": "Com Pingadeira (Friso Inferior)",
        "comprimento": 1.56, "profundidade": 0.18, "espessura": 0.02, "z_topo": 1.00,
        "alt_saia": 0.00, "alt_frontao": 0.00,
        "frontao_esq": False, "frontao_dir": False,
        "ilharga": "Sem Ilharga", "alt_ilharga": 0.00,
        "tipo_cuba": "Sem Cuba", "pos_cuba_x": 0.00,
        "tipo_cooktop": "Sem Cooktop", "pos_cooktop_x": 0.00,
        "pingadeira": True, "orelha_m": 0.03,
    },
    "Tento de Box (Bagete / Divisor)": {
        "classe": "tento",
        "pedra": "Granito Preto São Gabriel",
        "acabamento_sup": "Polido",
        "borda": "Reto Polido",
        "comprimento": 1.20, "profundidade": 0.05, "espessura": 0.03, "z_topo": 0.03,
        "alt_saia": 0.00, "alt_frontao": 0.00,
        "frontao_esq": False, "frontao_dir": False,
        "ilharga": "Sem Ilharga", "alt_ilharga": 0.00,
        "tipo_cuba": "Sem Cuba", "pos_cuba_x": 0.00,
        "tipo_cooktop": "Sem Cooktop", "pos_cooktop_x": 0.00,
        "pingadeira": False, "orelha_m": 0.00,
    },
    "Sóculo de Alvenaria / Pedra (Base Armário)": {
        "classe": "soculo",
        "pedra": "Granito Preto São Gabriel",
        "acabamento_sup": "Polido",
        "borda": "Meia-Esquadria 45°",
        "comprimento": 2.40, "profundidade": 0.54, "espessura": 0.02, "z_topo": 0.10,
        "alt_saia": 0.10, "alt_frontao": 0.00,
        "frontao_esq": False, "frontao_dir": False,
        "ilharga": "Sem Ilharga", "alt_ilharga": 0.00,
        "tipo_cuba": "Sem Cuba", "pos_cuba_x": 0.00,
        "tipo_cooktop": "Sem Cooktop", "pos_cooktop_x": 0.00,
        "pingadeira": False, "orelha_m": 0.00,
    },
    "Nicho de Box (Embutido)": {
        "classe": "nicho",
        "pedra": "Granito Preto São Gabriel",
        "acabamento_sup": "Polido",
        "borda": "Meia-Esquadria 45°",
        "comprimento": 0.60, "profundidade": 0.12, "espessura": 0.02, "z_topo": 1.45,
        "alt_saia": 0.35, "alt_frontao": 0.00,
        "frontao_esq": False, "frontao_dir": False,
        "ilharga": "Sem Ilharga", "alt_ilharga": 0.00,
        "tipo_cuba": "Sem Cuba", "pos_cuba_x": 0.00,
        "tipo_cooktop": "Sem Cooktop", "pos_cooktop_x": 0.00,
        "pingadeira": False, "orelha_m": 0.00,
    },
    "Pingadeira de Muro / Rufo de Pedra": {
        "classe": "peitoril",
        "pedra": "Granito Cinza Andorinha",
        "acabamento_sup": "Polido",
        "borda": "Com Pingadeira (Friso Inferior)",
        "comprimento": 2.00, "profundidade": 0.22, "espessura": 0.025, "z_topo": 2.20,
        "alt_saia": 0.00, "alt_frontao": 0.00,
        "frontao_esq": False, "frontao_dir": False,
        "ilharga": "Sem Ilharga", "alt_ilharga": 0.00,
        "tipo_cuba": "Sem Cuba", "pos_cuba_x": 0.00,
        "tipo_cooktop": "Sem Cooktop", "pos_cooktop_x": 0.00,
        "pingadeira": True, "orelha_m": 0.00,
    },
}

OPCOES_TIPO_PECA_MARMORARIA = list(PRESETS_MARMORARIA.keys())
