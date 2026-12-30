"""
Motor Paramétrico Avançado de Elementos Arquitetônicos Especiais (2D, 3D BIM & IFC4):
- Escadas Paramétricas (NBR 9077 / Blondel / NR-18 / NR-35):
    * Formatos: Reta (1 Lance), Reta c/ Patamar de Descanso, Em L (90° c/ Patamar),
      Em L (90° em Leque), Em U (180° c/ Patamar), Espiral / Caracol, Escada Marinheiro;
    * Degraus com ou sem espelho (vazada), nariz/bocel, espessura editável, patamar ajustável;
    * Materiais & Sistemas de Sustentação validados no mercado brasileiro (Concreto Armado,
      Estrutura Metálica e Madeira);
    * Corrimãos & Guarda-Corpos por lado (Esquerdo, Direito, Ambos, Nenhum) + tipo e altura;
    * Recorte Automático na Laje Superior (altura livre >= 2,10 m) com folgas ou dimensões manuais;
    * Quantitativos completos para mensuração automática IFC4 (volumes, áreas, comprimentos lineares);
    * Detalhamento 2D normativo (Vista de Topo / Planta, Corte Longitudinal e Elevação Lateral) + DXF!
- Rampas Acessíveis (ABNT NBR 9050):
    * Formatos: Reta, Em L (90° c/ Patamar), Em U (180° c/ Patamar);
    * Validação automática de inclinação (i <= 8,33%), patamares de descanso (>= 1,20 m),
      guias de balizamento (5 cm), corrimão duplo (0,70 m / 0,92 m) por lado, materiais/sustentação
      e recorte automático ajustável na laje superior quando vencer entre pavimentos;
- Piscinas & Platôs de Terreno (compatibilidade total + integração com Terraplanagem).
"""

import io
import math
from typing import Any
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

try:
    import ezdxf
except Exception:
    ezdxf = None

# ==============================================================================
# CATÁLOGOS DE OPÇÕES (MERCADO BRASILEIRO & NORMAS ABNT)
# ==============================================================================

OPCOES_TIPO_ESCADA = [
    "Reta (1 Lance)",
    "Reta c/ Patamar de Descanso",
    "Em L (90° c/ Patamar)",
    "Em L (90° em Leque)",
    "Em U (180° c/ Patamar)",
    "Espiral / Caracol",
    "Escada Marinheiro (NR-18 / NR-35)",
]

OPCOES_SENTIDO_CURVA = ["Direita", "Esquerda"]

OPCOES_MATERIAL_ESCADA = [
    "Concreto Armado",
    "Estrutura Metálica (Aço)",
    "Madeira Maciça",
    "Estrutura Metálica + Degraus de Madeira",
]

SUSTENTACAO_POR_MATERIAL = {
    "Concreto Armado": [
        "Laje Inclinada Armada (Autoportante)",
        "Escada Cascata / Plissada",
        "Viga Central de Concreto",
        "Duas Vigas Laterais de Concreto",
        "Degraus Engastados em Parede Estrutural",
    ],
    "Estrutura Metálica (Aço)": [
        "Viga Central Metálica (Perfil I / Tubular)",
        "Duas Longarinas Laterais Metálicas (Perfil U / Chapa)",
        "Chapa Dobrada Serrilhada (Zigue-Zague)",
        "Degraus em Balanço (Viga Lateral Oculta)",
        "Montantes Laterais Tubulares (Marinheiro)",
    ],
    "Madeira Maciça": [
        "Duas Longarinas Laterais de Madeira Maciça",
        "Viga Central de Madeira Maciça",
        "Degraus Engastados c/ Parede Lateral",
    ],
    "Estrutura Metálica + Degraus de Madeira": [
        "Viga Central Metálica (Perfil I / Tubular)",
        "Duas Longarinas Laterais Metálicas (Perfil U / Chapa)",
        "Chapa Dobrada Serrilhada (Zigue-Zague)",
        "Degraus em Balanço (Viga Lateral Oculta)",
    ],
}

OPCOES_SUSTENTACAO_ESCADA = list(dict.fromkeys(
    s for lst in SUSTENTACAO_POR_MATERIAL.values() for s in lst
))

OPCOES_LADO_CORRIMAO = [
    "Ambos os Lados",
    "Apenas Esquerdo",
    "Apenas Direito",
    "Nenhum",
]

OPCOES_TIPO_GUARDA_CORPO = [
    "Tubular Inox / Aço",
    "Vidro Temperado c/ Torre / Botton",
    "Barras Verticais (Gradil Metálico)",
    "Cabos de Aço Tensionados",
    "Mureta de Alvenaria / Concreto",
    "Só Corrimão (Sem Guarda-Corpo)",
]

OPCOES_MODO_RECORTE_LAJE = [
    "Automático (Altura Livre >= 2,10 m)",
    "Manual (Dimensões Editáveis)",
]

OPCOES_TIPO_RAMPA = [
    "Reta",
    "Em L (90° c/ Patamar)",
    "Em U (180° c/ Patamar)",
]

OPCOES_MATERIAL_RAMPA = [
    "Concreto Armado",
    "Estrutura Metálica (Aço)",
    "Madeira Maciça",
]

OPCOES_SUSTENTACAO_RAMPA = [
    "Laje Armada sobre Aterro / Vigas",
    "Laje Inclinada Autoportante",
    "Duas Vigas Laterais Metálicas",
    "Longarinas de Madeira Maciça",
]

# Mapeamento IFC4 oficial por formato de escada / rampa
IFC_STAIR_ENUM_MAP = {
    "Reta (1 Lance)": ".STRAIGHT_RUN_STAIR.",
    "Reta c/ Patamar de Descanso": ".TWO_STRAIGHT_RUN_STAIR.",
    "Em L (90° c/ Patamar)": ".QUARTER_TURN_STAIR.",
    "Em L (90° em Leque)": ".QUARTER_WINDING_STAIR.",
    "Em U (180° c/ Patamar)": ".HALF_TURN_STAIR.",
    "Espiral / Caracol": ".SPIRAL_STAIR.",
    "Escada Marinheiro (NR-18 / NR-35)": ".USERDEFINED.",
}

IFC_RAMP_ENUM_MAP = {
    "Reta": ".STRAIGHT_RUN_RAMP.",
    "Em L (90° c/ Patamar)": ".QUARTER_TURN_RAMP.",
    "Em U (180° c/ Patamar)": ".HALF_TURN_RAMP.",
}


# ==============================================================================
# UTILITÁRIOS GEOMÉTRICOS 2D & 3D
# ==============================================================================

def _safe_float(v: Any, default: float, vmin: float | None = None, vmax: float | None = None) -> float:
    try:
        x = float(v)
        if math.isnan(x) or math.isinf(x):
            x = float(default)
    except Exception:
        x = float(default)
    if vmin is not None:
        x = max(vmin, x)
    if vmax is not None:
        x = min(vmax, x)
    return x


def _safe_int(v: Any, default: int, vmin: int | None = None, vmax: int | None = None) -> int:
    try:
        x = int(round(float(v)))
    except Exception:
        x = int(default)
    if vmin is not None:
        x = max(vmin, x)
    if vmax is not None:
        x = min(vmax, x)
    return x


def _tf_pt(cx: float, cy: float, ang_deg: float, lx: float, ly: float) -> tuple[float, float]:
    rad = math.radians(float(ang_deg))
    c, s = math.cos(rad), math.sin(rad)
    return (cx + lx * c - ly * s, cy + lx * s + ly * c)


def _prisma_local(cx: float, cy: float, ang_deg: float, x0: float, y0: float, x1: float, y1: float, z0: float, z1: float):
    xa, xb = min(x0, x1), max(x0, x1)
    ya, yb = min(y0, y1), max(y0, y1)
    za, zb = min(z0, z1), max(z0, z1)
    if xb <= xa + 1e-4 or yb <= ya + 1e-4 or zb <= za + 1e-4:
        return [], []
    p1 = _tf_pt(cx, cy, ang_deg, xa, ya)
    p2 = _tf_pt(cx, cy, ang_deg, xb, ya)
    p3 = _tf_pt(cx, cy, ang_deg, xb, yb)
    p4 = _tf_pt(cx, cy, ang_deg, xa, yb)
    verts = [
        (p1[0], p1[1], float(za)), (p2[0], p2[1], float(za)),
        (p3[0], p3[1], float(za)), (p4[0], p4[1], float(za)),
        (p1[0], p1[1], float(zb)), (p2[0], p2[1], float(zb)),
        (p3[0], p3[1], float(zb)), (p4[0], p4[1], float(zb)),
    ]
    quads = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (2, 3, 7, 6), (1, 2, 6, 5), (3, 0, 4, 7)]
    return verts, quads


def _prisma_quad_2d_local(cx: float, cy: float, ang_deg: float, pts4_local: list[tuple[float, float]], z0: float, z1: float):
    """Extruda um quadrilátero genérico (ex.: degrau em leque ou espiral) entre z0 e z1."""
    za, zb = min(z0, z1), max(z0, z1)
    if len(pts4_local) != 4 or zb <= za + 1e-4:
        return [], []
    pts_w = [_tf_pt(cx, cy, ang_deg, p[0], p[1]) for p in pts4_local]
    verts = [(p[0], p[1], float(za)) for p in pts_w] + [(p[0], p[1], float(zb)) for p in pts_w]
    quads = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (2, 3, 7, 6), (1, 2, 6, 5), (3, 0, 4, 7)]
    return verts, quads


def _prisma_inclinado_local(
    cx: float, cy: float, ang_deg: float,
    x0: float, y0: float, x1: float, y1: float,
    z0_a: float, z1_a: float, z0_b: float, z1_b: float,
    eixo_inclinacao: str = "y",
):
    xa, xb = min(x0, x1), max(x0, x1)
    ya, yb = min(y0, y1), max(y0, y1)
    if xb <= xa + 1e-4 or yb <= ya + 1e-4:
        return [], []
    p1 = _tf_pt(cx, cy, ang_deg, xa, ya)
    p2 = _tf_pt(cx, cy, ang_deg, xb, ya)
    p3 = _tf_pt(cx, cy, ang_deg, xb, yb)
    p4 = _tf_pt(cx, cy, ang_deg, xa, yb)
    if eixo_inclinacao == "x":
        verts = [
            (p1[0], p1[1], float(z0_a)), (p2[0], p2[1], float(z0_b)),
            (p3[0], p3[1], float(z0_b)), (p4[0], p4[1], float(z0_a)),
            (p1[0], p1[1], float(z1_a)), (p2[0], p2[1], float(z1_b)),
            (p3[0], p3[1], float(z1_b)), (p4[0], p4[1], float(z1_a)),
        ]
    else:
        verts = [
            (p1[0], p1[1], float(z0_a)), (p2[0], p2[1], float(z0_a)),
            (p3[0], p3[1], float(z0_b)), (p4[0], p4[1], float(z0_b)),
            (p1[0], p1[1], float(z1_a)), (p2[0], p2[1], float(z1_a)),
            (p3[0], p3[1], float(z1_b)), (p4[0], p4[1], float(z1_b)),
        ]
    quads = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (2, 3, 7, 6), (1, 2, 6, 5), (3, 0, 4, 7)]
    return verts, quads


def _segmento_barra_3d_local(cx: float, cy: float, ang_deg: float, p_a: tuple[float, float, float], p_b: tuple[float, float, float], esp: float = 0.045):
    """Cria uma barra/corrimão/longarina 3D inclinada conectando p_a=(x1,y1,z1) a p_b=(x2,y2,z2) em coordenadas locais."""
    dx, dy, dz = p_b[0] - p_a[0], p_b[1] - p_a[1], p_b[2] - p_a[2]
    L_xy = math.hypot(dx, dy)
    if L_xy < 1e-4 and abs(dz) < 1e-4:
        return [], []
    he = esp * 0.5
    if L_xy < 1e-4:
        return _prisma_local(cx, cy, ang_deg, p_a[0] - he, p_a[1] - he, p_a[0] + he, p_a[1] + he, min(p_a[2], p_b[2]), max(p_a[2], p_b[2]))
    nx, ny = -dy / L_xy * he, dx / L_xy * he
    qa = [_tf_pt(cx, cy, ang_deg, p_a[0] - nx, p_a[1] - ny), _tf_pt(cx, cy, ang_deg, p_a[0] + nx, p_a[1] + ny)]
    qb = [_tf_pt(cx, cy, ang_deg, p_b[0] + nx, p_b[1] + ny), _tf_pt(cx, cy, ang_deg, p_b[0] - nx, p_b[1] - ny)]
    verts = [
        (qa[0][0], qa[0][1], p_a[2] - he), (qa[1][0], qa[1][1], p_a[2] - he),
        (qb[0][0], qb[0][1], p_b[2] - he), (qb[1][0], qb[1][1], p_b[2] - he),
        (qa[0][0], qa[0][1], p_a[2] + he), (qa[1][0], qa[1][1], p_a[2] + he),
        (qb[0][0], qb[0][1], p_b[2] + he), (qb[1][0], qb[1][1], p_b[2] + he),
    ]
    quads = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (2, 3, 7, 6), (1, 2, 6, 5), (3, 0, 4, 7)]
    return verts, quads


# ==============================================================================
# 1. ESCADAS PARAMÉTRICAS COMPLETAS (BLONDEL / NBR 9077 / NR-18 / NR-35)
# ==============================================================================

def _migrar_tipo_escada_legado(tipo_raw: str) -> str:
    s = str(tipo_raw or "").strip()
    if s in OPCOES_TIPO_ESCADA:
        return s
    su = s.upper()
    if "MARINHEIR" in su:
        return "Escada Marinheiro (NR-18 / NR-35)"
    if "ESPIRAL" in su or "CARACOL" in su:
        return "Espiral / Caracol"
    if "LEQUE" in su:
        return "Em L (90° em Leque)"
    if "EM U" in su or "180" in su:
        return "Em U (180° c/ Patamar)"
    if "EM L" in su or "90" in su:
        return "Em L (90° c/ Patamar)"
    if "PATAMAR" in su and "RETA" in su:
        return "Reta c/ Patamar de Descanso"
    return OPCOES_TIPO_ESCADA[0]


def normalizar_escada(e: dict, idx: int = 1) -> dict:
    e["id"] = str(e.get("id") or f"ESC{idx:02d}").strip().upper()
    e["ativo"] = bool(e.get("ativo", True))
    e["nome"] = str(e.get("nome") or f"Escada {idx:02d}")[:44]
    tipo = _migrar_tipo_escada_legado(e.get("tipo", OPCOES_TIPO_ESCADA[0]))
    e["tipo"] = tipo
    e["sentido_curva"] = e.get("sentido_curva") if e.get("sentido_curva") in OPCOES_SENTIDO_CURVA else "Direita"

    mat_raw = str(e.get("material") or OPCOES_MATERIAL_ESCADA[0])
    if mat_raw not in OPCOES_MATERIAL_ESCADA:
        mu = mat_raw.upper()
        if "METAL" in mu and "MADEIRA" in mu:
            mat_raw = OPCOES_MATERIAL_ESCADA[3]
        elif "METAL" in mu or "ACO" in mu or "AÇO" in mu:
            mat_raw = OPCOES_MATERIAL_ESCADA[1]
        elif "MADEIRA" in mu:
            mat_raw = OPCOES_MATERIAL_ESCADA[2]
        else:
            mat_raw = OPCOES_MATERIAL_ESCADA[0]
    if tipo == "Escada Marinheiro (NR-18 / NR-35)" and "Metálica" not in mat_raw:
        mat_raw = OPCOES_MATERIAL_ESCADA[1]
    e["material"] = mat_raw

    op_sust = SUSTENTACAO_POR_MATERIAL.get(mat_raw, OPCOES_SUSTENTACAO_ESCADA)
    sust_raw = str(e.get("sistema_sustentacao") or op_sust[0])
    if sust_raw not in OPCOES_SUSTENTACAO_ESCADA:
        sust_raw = "Montantes Laterais Tubulares (Marinheiro)" if tipo == "Escada Marinheiro (NR-18 / NR-35)" else op_sust[0]
    e["sistema_sustentacao"] = sust_raw

    e["cx"] = round(_safe_float(e.get("cx"), 2.0), 3)
    e["cy"] = round(_safe_float(e.get("cy"), 2.0), 3)
    e["z_base"] = round(_safe_float(e.get("z_base"), 0.0), 3)
    e["desnivel_m"] = round(_safe_float(e.get("desnivel_m"), 3.02, 0.30, 12.0), 3)
    larg_def = 0.50 if tipo == "Escada Marinheiro (NR-18 / NR-35)" else 1.10
    e["largura_m"] = round(_safe_float(e.get("largura_m"), larg_def, 0.40, 4.50), 3)
    e["auto_blondel"] = bool(e.get("auto_blondel", True))
    e["num_degraus"] = _safe_int(e.get("num_degraus", 0), 0, 0, 80)
    e["piso_m"] = round(_safe_float(e.get("piso_m"), 0.28, 0.18, 0.45), 3)
    e["com_espelho"] = bool(e.get("com_espelho", tipo != "Escada Marinheiro (NR-18 / NR-35)" and "Metálica" not in mat_raw))
    e["espessura_degrau_m"] = round(_safe_float(e.get("espessura_degrau_m"), 0.045 if not e["com_espelho"] else 0.05, 0.02, 0.22), 3)
    e["nariz_degrau_m"] = round(_safe_float(e.get("nariz_degrau_m"), 0.02, 0.0, 0.05), 3)
    e["espessura_laje_escada_m"] = round(_safe_float(e.get("espessura_laje_escada_m"), 0.14, 0.08, 0.30), 3)

    # Patamar de descanso
    pat_pad = tipo in ("Reta c/ Patamar de Descanso", "Em L (90° c/ Patamar)", "Em U (180° c/ Patamar)")
    e["tem_patamar"] = bool(e.get("tem_patamar", pat_pad)) or pat_pad
    e["comp_patamar_m"] = round(_safe_float(e.get("comp_patamar_m"), max(1.00, e["largura_m"]), 0.60, 4.00), 3)
    e["pos_patamar_degrau"] = _safe_int(e.get("pos_patamar_degrau", 0), 0, 0, 60)
    e["folga_u_m"] = round(_safe_float(e.get("folga_u_m"), 0.10, 0.0, 2.00), 3)

    # Espiral / Caracol
    e["raio_externo_m"] = round(_safe_float(e.get("raio_externo_m"), 0.90, 0.55, 3.00), 3)
    e["raio_eixo_m"] = round(_safe_float(e.get("raio_eixo_m"), 0.10, 0.04, 0.45), 3)
    e["angulo_total_graus"] = round(_safe_float(e.get("angulo_total_graus"), 360.0, 120.0, 720.0), 1)

    # Escada Marinheiro (NR-18 / NR-35)
    e["afastamento_parede_m"] = round(_safe_float(e.get("afastamento_parede_m"), 0.18, 0.12, 0.35), 3)
    e["tem_gaiola_nr18"] = bool(e.get("tem_gaiola_nr18", e["desnivel_m"] >= 2.80))

    # Corrimãos & Guarda-Corpos (controle por lado!)
    if "lado_corrimao" in e and e["lado_corrimao"] in OPCOES_LADO_CORRIMAO:
        lado_c = e["lado_corrimao"]
    else:
        lado_c = "Ambos os Lados" if bool(e.get("tem_guarda_corpo", True)) else "Nenhum"
    e["lado_corrimao"] = lado_c
    e["tem_guarda_corpo"] = lado_c != "Nenhum"
    e["tipo_guarda_corpo"] = e.get("tipo_guarda_corpo") if e.get("tipo_guarda_corpo") in OPCOES_TIPO_GUARDA_CORPO else OPCOES_TIPO_GUARDA_CORPO[0]
    e["altura_corrimao_m"] = round(_safe_float(e.get("altura_corrimao_m"), 0.92, 0.70, 1.15), 2)
    e["altura_guarda_corpo_m"] = round(_safe_float(e.get("altura_guarda_corpo_m"), 1.05, 0.85, 1.30), 2)
    e["corrimao_duplo_nbr9050"] = bool(e.get("corrimao_duplo_nbr9050", False))

    # Recorte Automático na Laje Superior (com ajuste manual/folgas!)
    rec_def = (e["desnivel_m"] >= 1.50) or (tipo == "Escada Marinheiro (NR-18 / NR-35)")
    e["recortar_laje_sup"] = bool(e.get("recortar_laje_sup", rec_def))
    e["modo_recorte_laje"] = e.get("modo_recorte_laje") if e.get("modo_recorte_laje") in OPCOES_MODO_RECORTE_LAJE else OPCOES_MODO_RECORTE_LAJE[0]
    e["altura_livre_min_m"] = round(_safe_float(e.get("altura_livre_min_m"), 2.10, 1.85, 2.80), 2)
    e["folga_recorte_esq"] = round(_safe_float(e.get("folga_recorte_esq"), 0.05, 0.0, 1.50), 3)
    e["folga_recorte_dir"] = round(_safe_float(e.get("folga_recorte_dir"), 0.05, 0.0, 1.50), 3)
    e["folga_recorte_ini"] = round(_safe_float(e.get("folga_recorte_ini"), 0.05, 0.0, 1.50), 3)
    e["folga_recorte_fim"] = round(_safe_float(e.get("folga_recorte_fim"), 0.10, 0.0, 1.50), 3)
    e["recorte_manual_x"] = round(_safe_float(e.get("recorte_manual_x"), e["cx"]), 3)
    e["recorte_manual_y"] = round(_safe_float(e.get("recorte_manual_y"), e["cy"]), 3)
    e["recorte_manual_lx"] = round(_safe_float(e.get("recorte_manual_lx"), max(0.80, e["largura_m"] + 0.10), 0.50, 10.0), 3)
    e["recorte_manual_ly"] = round(_safe_float(e.get("recorte_manual_ly"), 2.40, 0.50, 12.0), 3)

    e["rotacao_graus"] = round(_safe_float(e.get("rotacao_graus"), 0.0) % 360.0, 1)
    e["ambiente"] = str(e.get("ambiente") or "")
    e["acabamento_degrau"] = str(e.get("acabamento_degrau") or "Granito / Porcelanato Antiderrapante")
    return e


def calcular_metricas_escada(esc: dict) -> dict:
    e = normalizar_escada(dict(esc))
    desnivel = e["desnivel_m"]
    tipo = e["tipo"]
    larg = e["largura_m"]

    if tipo == "Escada Marinheiro (NR-18 / NR-35)":
        n_deg = e["num_degraus"] if e["num_degraus"] >= 3 else max(3, int(round(desnivel / 0.28)))
        espelho = desnivel / float(n_deg)
        piso = 0.03
        ok_nr = (0.25 <= espelho <= 0.30) and (0.40 <= larg <= 0.60) and (e["afastamento_parede_m"] >= 0.15)
        status = "🟢 Conforme NR-18 / NR-35" if ok_nr else "🟡 Revisar espaçamento (25–30cm) / largura (40–60cm)"
        return {
            "desnivel_m": round(desnivel, 3),
            "num_degraus": n_deg,
            "espelho_m": round(espelho, 4),
            "piso_m": 0.03,
            "blondel_m": round(2.0 * espelho, 4),
            "largura_m": round(larg, 3),
            "comp_x": round(larg, 3),
            "comp_y": round(max(0.70, e["afastamento_parede_m"] + 0.55), 3),
            "inclinacao_graus": 90.0,
            "inclinacao_pct": 999.0,
            "status": status,
            "conforme": ok_nr,
            "n1": n_deg,
            "n2": 0,
        }

    n_deg = e["num_degraus"] if e["num_degraus"] >= 2 else max(2, int(round(desnivel / 0.178)))
    espelho = desnivel / float(n_deg)

    if tipo == "Espiral / Caracol":
        r_ext = e["raio_externo_m"]
        r_eixo = min(r_ext - 0.35, e["raio_eixo_m"])
        r_linha_passo = r_eixo + 0.65 * (r_ext - r_eixo)
        ang_deg_rad = math.radians(e["angulo_total_graus"] / float(n_deg))
        piso = max(0.20, round(r_linha_passo * ang_deg_rad, 3))
        larg_util = round(r_ext - r_eixo, 3)
        blondel = 2.0 * espelho + piso
        ok_sp = (0.16 <= espelho <= 0.195) and (piso >= 0.22) and (larg_util >= 0.65)
        status = "🟢 Espiral Conforme (Linha de Passo OK)" if ok_sp else "🟡 Espiral Compacta (Aumentar Raio ou Degraus)"
        return {
            "desnivel_m": round(desnivel, 3),
            "num_degraus": n_deg,
            "espelho_m": round(espelho, 4),
            "piso_m": round(piso, 4),
            "blondel_m": round(blondel, 4),
            "largura_m": larg_util,
            "comp_x": round(2.0 * r_ext, 3),
            "comp_y": round(2.0 * r_ext, 3),
            "inclinacao_graus": round(math.degrees(math.atan2(espelho, max(0.10, piso))), 1),
            "inclinacao_pct": round((espelho / max(0.10, piso)) * 100.0, 1),
            "status": status,
            "conforme": ok_sp,
            "n1": n_deg,
            "n2": 0,
        }

    piso = e["piso_m"]
    if e["auto_blondel"]:
        piso = max(0.25, min(0.34, round(0.635 - 2.0 * espelho, 3)))
    blondel = 2.0 * espelho + piso
    ok_e = 0.155 <= espelho <= 0.190
    ok_p = 0.250 <= piso <= 0.340
    ok_b = 0.620 <= blondel <= 0.650
    ok_larg = larg >= 0.90

    if ok_e and ok_p and ok_b and ok_larg:
        status = "🟢 Conforme Blondel / NBR 9077"
    elif (0.145 <= espelho <= 0.200) and (0.60 <= blondel <= 0.67):
        status = "🟡 Aceitável (Ajuste Fino)"
    else:
        status = "🔴 Fora da Norma (Revisar Degraus/Piso)"

    n1_auto = max(1, n_deg // 2)
    n1 = e["pos_patamar_degrau"] if (1 <= e["pos_patamar_degrau"] < n_deg) else n1_auto
    cp = max(larg, e["comp_patamar_m"])

    if tipo == "Reta (1 Lance)":
        comp_x, comp_y = larg, n_deg * piso
        n1_out, n2_out = n_deg, 0
    elif tipo == "Reta c/ Patamar de Descanso":
        n2_out = max(1, n_deg - n1 - 1)
        n1_out = n1
        comp_x, comp_y = larg, n1_out * piso + cp + n2_out * piso
    elif tipo == "Em L (90° c/ Patamar)":
        n2_out = max(1, n_deg - n1 - 1)
        n1_out = n1
        comp_x = larg + n2_out * piso
        comp_y = n1_out * piso + cp
    elif tipo == "Em L (90° em Leque)":
        n_leque = 3
        n1_out = max(1, (n_deg - n_leque) // 2)
        n2_out = max(1, n_deg - n1_out - n_leque)
        comp_x = larg + n2_out * piso
        comp_y = n1_out * piso + larg
    else:  # Em U
        n2_out = max(1, n_deg - n1 - 1)
        n1_out = n1
        comp_x = 2.0 * larg + e["folga_u_m"]
        comp_y = max(n1_out, n2_out) * piso + cp

    return {
        "desnivel_m": round(desnivel, 3),
        "num_degraus": n_deg,
        "espelho_m": round(espelho, 4),
        "piso_m": round(piso, 4),
        "blondel_m": round(blondel, 4),
        "largura_m": round(larg, 3),
        "comp_x": round(comp_x, 3),
        "comp_y": round(comp_y, 3),
        "inclinacao_graus": round(math.degrees(math.atan2(espelho, max(0.10, piso))), 1),
        "inclinacao_pct": round((espelho / max(0.10, piso)) * 100.0, 1),
        "status": status,
        "conforme": ok_e and ok_p and ok_b and ok_larg,
        "n1": n1_out,
        "n2": n2_out,
    }


def _geometria_completa_escada_local(e_in: dict) -> dict:
    """
    Constrói a geometria paramétrica completa da escada em coordenadas locais separada por sub-elementos:
      - `degraus`: lista de dicts {"tipo": "box"|"quad", "box":(...)|"pts4":(...), "z0", "z1", "idx", "piso_z", "centro":(x,y)}
      - `patamares`: lista de boxes `(x0,y0,x1,y1,z0,z1)`
      - `estrutura`: lista de itens `{"kind": "box"|"barra"|"inclinado", ...}` (vigas/longarinas/eixo/laje armada)
      - `corrimao`: lista de itens `{"kind": "box"|"barra", ...}` (postes, barras, corrimão duplo, gaiola NR-18)
      - `linha_passo`: sequência de pontos `(x, y, z)` do caminho central (para seta SOBE em planta!)
      - `bounds_local`: `(xmin, ymin, xmax, ymax)`
    """
    e = normalizar_escada(dict(e_in))
    m = calcular_metricas_escada(e)
    n_deg = m["num_degraus"]
    eh = m["espelho_m"]
    p = m["piso_m"]
    w = m["largura_m"]
    z0_b = e["z_base"]
    tipo = e["tipo"]
    sgn = 1.0 if e["sentido_curva"] == "Direita" else -1.0
    com_esp = e["com_espelho"]
    t_deg = e["espessura_degrau_m"]
    nariz = e["nariz_degrau_m"]
    t_laje_e = e["espessura_laje_escada_m"]
    sust = e["sistema_sustentacao"]
    lado_c = e["lado_corrimao"]
    usa_esq = lado_c in ("Ambos os Lados", "Apenas Esquerdo")
    usa_dir = lado_c in ("Ambos os Lados", "Apenas Direito")
    h_cor = e["altura_corrimao_m"]
    h_gc = e["altura_guarda_corpo_m"] if "Só Corrimão" not in e["tipo_guarda_corpo"] else h_cor
    duplo_9050 = e["corrimao_duplo_nbr9050"]

    degraus, patamares, estrutura, corrimao, linha_passo = [], [], [], [], []

    def _add_degrau_box(idx_d, xa, ya, xb, yb, z_topo):
        za = (z_topo - eh) if com_esp else max(z0_b, z_topo - t_deg)
        degraus.append({
            "tipo": "box",
            "box": (min(xa, xb), min(ya, yb), max(xa, xb), max(ya, yb), za, z_topo),
            "idx": idx_d,
            "piso_z": z_topo,
            "centro": (0.5 * (xa + xb), 0.5 * (ya + yb)),
        })

    def _add_sustentacao_lance(xa, ya, xb, yb, z_ini, z_fim, eixo="y"):
        """Gera a estrutura real de sustentação sob o lance conforme o sistema brasileiro selecionado."""
        su = sust.upper()
        if "ENGASTAD" in su or "BALANCO" in su or "BALANÇO" in su:
            # Viga lateral oculta engastada no lado esquerdo
            if eixo == "y":
                estrutura.append({"kind": "inclinado", "args": (xa - 0.14, ya, xa, yb, z_ini - 0.22, z_ini + 0.05, z_fim - 0.22, z_fim + 0.05, "y")})
            else:
                estrutura.append({"kind": "inclinado", "args": (xa, ya - 0.14, xb, ya, z_ini - 0.22, z_ini + 0.05, z_fim - 0.22, z_fim + 0.05, "x")})
        elif "VIGA CENTRAL" in su:
            if eixo == "y":
                xm = 0.5 * (xa + xb)
                estrutura.append({"kind": "inclinado", "args": (xm - 0.09, ya, xm + 0.09, yb, z_ini - 0.26, z_ini - 0.03, z_fim - 0.26, z_fim - 0.03, "y")})
            else:
                ym = 0.5 * (ya + yb)
                estrutura.append({"kind": "inclinado", "args": (xa, ym - 0.09, xb, ym + 0.09, z_ini - 0.26, z_ini - 0.03, z_fim - 0.26, z_fim - 0.03, "x")})
        elif "LONGARINA" in su or "DUAS VIGAS" in su or "SERRILHADA" in su or "ZIGUE" in su:
            bw = 0.07 if ("METAL" in e["material"].upper() or "CHAPA" in su) else 0.12
            if eixo == "y":
                estrutura.append({"kind": "inclinado", "args": (xa, ya, xa + bw, yb, z_ini - 0.22, z_ini - 0.01, z_fim - 0.22, z_fim - 0.01, "y")})
                estrutura.append({"kind": "inclinado", "args": (xb - bw, ya, xb, yb, z_ini - 0.22, z_ini - 0.01, z_fim - 0.22, z_fim - 0.01, "y")})
            else:
                estrutura.append({"kind": "inclinado", "args": (xa, ya, xb, ya + bw, z_ini - 0.22, z_ini - 0.01, z_fim - 0.22, z_fim - 0.01, "x")})
                estrutura.append({"kind": "inclinado", "args": (xa, yb - bw, xb, yb, z_ini - 0.22, z_ini - 0.01, z_fim - 0.22, z_fim - 0.01, "x")})
        else:
            # Laje inclinada armada / Cascata sob toda a largura do lance
            estrutura.append({"kind": "inclinado", "args": (xa, ya, xb, yb, z_ini - t_laje_e, z_ini - 0.01, z_fim - t_laje_e, z_fim - 0.01, eixo)})

    def _add_corrimao_trecho(p_a: tuple[float, float, float], p_b: tuple[float, float, float]):
        """Gera corrimão + guarda-corpo + montantes + eventual corrimão duplo 0,70m."""
        corrimao.append({"kind": "barra", "p_a": (p_a[0], p_a[1], p_a[2] + h_gc), "p_b": (p_b[0], p_b[1], p_b[2] + h_gc), "esp": 0.045})
        if duplo_9050:
            corrimao.append({"kind": "barra", "p_a": (p_a[0], p_a[1], p_a[2] + 0.70), "p_b": (p_b[0], p_b[1], p_b[2] + 0.70), "esp": 0.038})
        elif abs(h_gc - h_cor) > 0.04:
            corrimao.append({"kind": "barra", "p_a": (p_a[0], p_a[1], p_a[2] + h_cor), "p_b": (p_b[0], p_b[1], p_b[2] + h_cor), "esp": 0.038})
        # Montantes verticais a cada ~0,90m
        L_tr = math.hypot(p_b[0] - p_a[0], p_b[1] - p_a[1])
        n_post = max(2, int(math.ceil(L_tr / 0.90)) + 1)
        for kp in range(n_post):
            t = kp / max(1, n_post - 1)
            px = p_a[0] + t * (p_b[0] - p_a[0])
            py = p_a[1] + t * (p_b[1] - p_a[1])
            pz = p_a[2] + t * (p_b[2] - p_a[2])
            corrimao.append({"kind": "box", "box": (px - 0.02, py - 0.02, px + 0.02, py + 0.02, pz, pz + h_gc)})
        # Painel de vidro / mureta / barras intermediárias
        if "Mureta" in e["tipo_guarda_corpo"]:
            corrimao.append({"kind": "barra", "p_a": (p_a[0], p_a[1], p_a[2] + 0.5 * h_gc), "p_b": (p_b[0], p_b[1], p_b[2] + 0.5 * h_gc), "esp": 0.10})
        elif "Cabos" in e["tipo_guarda_corpo"] or "Vidro" in e["tipo_guarda_corpo"]:
            corrimao.append({"kind": "barra", "p_a": (p_a[0], p_a[1], p_a[2] + 0.50), "p_b": (p_b[0], p_b[1], p_b[2] + 0.50), "esp": 0.02})

    # ==========================================================================
    # FORMATO 7: ESCADA MARINHEIRO (NR-18 / NR-35)
    # ==========================================================================
    if tipo == "Escada Marinheiro (NR-18 / NR-35)":
        afast = e["afastamento_parede_m"]
        z_top = z0_b + e["desnivel_m"]
        # 2 montantes verticais tubulares + prolongamento superior de 1,00 m (NR-18!)
        estrutura.append({"kind": "box", "box": (0.0, afast - 0.025, 0.05, afast + 0.025, z0_b, z_top + 1.00)})
        estrutura.append({"kind": "box", "box": (w - 0.05, afast - 0.025, w, afast + 0.025, z0_b, z_top + 1.00)})
        # Chumbadores na parede a cada ~1,20 m
        for zc in [z0_b + 0.40, z0_b + 0.5 * e["desnivel_m"], z_top - 0.20]:
            estrutura.append({"kind": "box", "box": (0.01, 0.0, 0.04, afast, zc - 0.02, zc + 0.02)})
            estrutura.append({"kind": "box", "box": (w - 0.04, 0.0, w - 0.01, afast, zc - 0.02, zc + 0.02)})
        # Degraus tubulares Ø25 mm
        for k in range(n_deg):
            zk = z0_b + (k + 1) * eh
            degraus.append({
                "tipo": "box",
                "box": (0.04, afast - 0.015, w - 0.04, afast + 0.015, zk - 0.015, zk + 0.015),
                "idx": k + 1, "piso_z": zk, "centro": (0.5 * w, afast),
            })
        # Gaiola de proteção NR-18/NR-35 opcional (acima de 2,00 m do piso)
        if e["tem_gaiola_nr18"] and e["desnivel_m"] >= 2.20:
            z_g0 = z0_b + 2.00
            z_g1 = z_top + 1.00
            r_g = 0.36
            yc_g = afast + r_g
            xc_g = 0.5 * w
            # 3 barras longitudinais verticais da gaiola + arcos a cada 0.90m
            for ang_b in (0.0, 45.0, 90.0, 135.0, 180.0):
                bx = xc_g + r_g * math.cos(math.radians(ang_b))
                by = yc_g + r_g * math.sin(math.radians(ang_b))
                corrimao.append({"kind": "box", "box": (bx - 0.015, by - 0.015, bx + 0.015, by + 0.015, z_g0, z_g1)})
            n_arcos = max(2, int(math.ceil((z_g1 - z_g0) / 0.85)) + 1)
            for ka in range(n_arcos):
                za = z_g0 + ka * ((z_g1 - z_g0) / max(1, n_arcos - 1))
                for s_i in range(6):
                    a1 = math.radians(s_i * 30.0)
                    a2 = math.radians((s_i + 1) * 30.0)
                    corrimao.append({
                        "kind": "barra",
                        "p_a": (xc_g + r_g * math.cos(a1), yc_g + r_g * math.sin(a1), za),
                        "p_b": (xc_g + r_g * math.cos(a2), yc_g + r_g * math.sin(a2), za),
                        "esp": 0.025,
                    })
        linha_passo = [(0.5 * w, 0.0, z0_b), (0.5 * w, afast + 0.35, z_top)]
        return {
            "degraus": degraus, "patamares": patamares, "estrutura": estrutura,
            "corrimao": corrimao, "linha_passo": linha_passo,
            "bounds_local": (0.0, 0.0, w, afast + (0.72 if e["tem_gaiola_nr18"] else 0.45)),
        }

    # ==========================================================================
    # FORMATO 6: ESPIRAL / CARACOL
    # ==========================================================================
    if tipo == "Espiral / Caracol":
        r_ext = e["raio_externo_m"]
        r_eixo = min(r_ext - 0.35, e["raio_eixo_m"])
        cx_s, cy_s = r_ext, r_ext  # origem (0,0) no canto inferior esquerdo do círculo envolvente
        # Coluna / eixo central
        estrutura.append({"kind": "box", "box": (cx_s - r_eixo, cy_s - r_eixo, cx_s + r_eixo, cy_s + r_eixo, z0_b, z0_b + e["desnivel_m"] + h_gc)})
        ang_step = (e["angulo_total_graus"] / float(n_deg)) * (-1.0 if sgn > 0 else 1.0)
        pts_cor_ext = []
        for k in range(n_deg):
            a0 = math.radians(k * ang_step)
            a1 = math.radians((k + 1) * ang_step * 1.04)  # sobreposição de 4%
            zk = z0_b + (k + 1) * eh
            za = (zk - eh) if com_esp else max(z0_b, zk - t_deg)
            p1 = (cx_s + r_eixo * math.cos(a0), cy_s + r_eixo * math.sin(a0))
            p2 = (cx_s + r_ext * math.cos(a0), cy_s + r_ext * math.sin(a0))
            p3 = (cx_s + r_ext * math.cos(a1), cy_s + r_ext * math.sin(a1))
            p4 = (cx_s + r_eixo * math.cos(a1), cy_s + r_eixo * math.sin(a1))
            am = 0.5 * (a0 + a1)
            rm = 0.5 * (r_eixo + r_ext)
            degraus.append({"tipo": "quad", "pts4": [p1, p2, p3, p4], "z0": za, "z1": zk, "idx": k + 1, "piso_z": zk, "centro": (cx_s + rm * math.cos(am), cy_s + rm * math.sin(am))})
            linha_passo.append((cx_s + rm * math.cos(am), cy_s + rm * math.sin(am), zk))
            pts_cor_ext.append((cx_s + (r_ext - 0.03) * math.cos(am), cy_s + (r_ext - 0.03) * math.sin(am), zk))
        if lado_c != "Nenhum" and len(pts_cor_ext) >= 2:
            for k in range(len(pts_cor_ext) - 1):
                pa, pb = pts_cor_ext[k], pts_cor_ext[k + 1]
                corrimao.append({"kind": "barra", "p_a": (pa[0], pa[1], pa[2] + h_gc), "p_b": (pb[0], pb[1], pb[2] + h_gc), "esp": 0.04})
                corrimao.append({"kind": "box", "box": (pa[0] - 0.018, pa[1] - 0.018, pa[0] + 0.018, pa[1] + 0.018, pa[2], pa[2] + h_gc)})
        return {
            "degraus": degraus, "patamares": patamares, "estrutura": estrutura,
            "corrimao": corrimao, "linha_passo": linha_passo,
            "bounds_local": (0.0, 0.0, 2.0 * r_ext, 2.0 * r_ext),
        }

    # ==========================================================================
    # FORMATO 1: RETA (1 LANCE)
    # ==========================================================================
    if tipo == "Reta (1 Lance)":
        for k in range(n_deg):
            _add_degrau_box(k + 1, 0.0, k * p, w, (k + 1) * p + (nariz if k < n_deg - 1 else 0.0), z0_b + (k + 1) * eh)
            linha_passo.append((0.5 * w, (k + 0.5) * p, z0_b + (k + 1) * eh))
        _add_sustentacao_lance(0.0, 0.0, w, n_deg * p, z0_b + eh, z0_b + e["desnivel_m"], "y")
        if usa_esq:
            _add_corrimao_trecho((0.03, 0.0, z0_b), (0.03, n_deg * p, z0_b + e["desnivel_m"]))
        if usa_dir:
            _add_corrimao_trecho((w - 0.03, 0.0, z0_b), (w - 0.03, n_deg * p, z0_b + e["desnivel_m"]))
        return {
            "degraus": degraus, "patamares": patamares, "estrutura": estrutura,
            "corrimao": corrimao, "linha_passo": linha_passo,
            "bounds_local": (0.0, 0.0, w, n_deg * p),
        }

    # ==========================================================================
    # FORMATO 2: RETA C/ PATAMAR DE DESCANSO
    # ==========================================================================
    if tipo == "Reta c/ Patamar de Descanso":
        n1, n2 = m["n1"], m["n2"]
        cp = max(w, e["comp_patamar_m"])
        for k in range(n1):
            _add_degrau_box(k + 1, 0.0, k * p, w, (k + 1) * p + nariz, z0_b + (k + 1) * eh)
            linha_passo.append((0.5 * w, (k + 0.5) * p, z0_b + (k + 1) * eh))
        _add_sustentacao_lance(0.0, 0.0, w, n1 * p, z0_b + eh, z0_b + n1 * eh, "y")
        z_pat = z0_b + (n1 + 1) * eh
        y_p0, y_p1 = n1 * p, n1 * p + cp
        patamares.append((0.0, y_p0, w, y_p1, max(z0_b, z_pat - t_laje_e), z_pat))
        linha_passo.append((0.5 * w, 0.5 * (y_p0 + y_p1), z_pat))
        for j in range(n2):
            _add_degrau_box(n1 + 2 + j, 0.0, y_p1 + j * p, w, y_p1 + (j + 1) * p, z_pat + (j + 1) * eh)
            linha_passo.append((0.5 * w, y_p1 + (j + 0.5) * p, z_pat + (j + 1) * eh))
        y_end = y_p1 + n2 * p
        _add_sustentacao_lance(0.0, y_p1, w, y_end, z_pat + eh, z0_b + e["desnivel_m"], "y")
        for x_c, ativo_l in ((0.03, usa_esq), (w - 0.03, usa_dir)):
            if ativo_l:
                _add_corrimao_trecho((x_c, 0.0, z0_b), (x_c, y_p0, z_pat))
                _add_corrimao_trecho((x_c, y_p0, z_pat), (x_c, y_p1, z_pat))
                _add_corrimao_trecho((x_c, y_p1, z_pat), (x_c, y_end, z0_b + e["desnivel_m"]))
        return {
            "degraus": degraus, "patamares": patamares, "estrutura": estrutura,
            "corrimao": corrimao, "linha_passo": linha_passo,
            "bounds_local": (0.0, 0.0, w, y_end),
        }

    # ==========================================================================
    # FORMATOS 3 & 4: EM L (90° C/ PATAMAR OU EM LEQUE)
    # ==========================================================================
    if tipo in ("Em L (90° c/ Patamar)", "Em L (90° em Leque)"):
        n1, n2 = m["n1"], m["n2"]
        cp = w if "Leque" in tipo else max(w, e["comp_patamar_m"])
        for k in range(n1):
            _add_degrau_box(k + 1, 0.0, k * p, w, (k + 1) * p + nariz, z0_b + (k + 1) * eh)
            linha_passo.append((0.5 * w, (k + 0.5) * p, z0_b + (k + 1) * eh))
        _add_sustentacao_lance(0.0, 0.0, w, n1 * p, z0_b + eh, z0_b + n1 * eh, "y")

        y_p0, y_p1 = n1 * p, n1 * p + cp
        if "Leque" in tipo:
            # 3 degraus em leque girando 90° em torno do canto interno!
            x_piv = w if sgn > 0 else 0.0
            y_piv = y_p0
            r_lq = w * 1.414
            for il in range(3):
                zk = z0_b + (n1 + 1 + il) * eh
                za = (zk - eh) if com_esp else max(z0_b, zk - t_deg)
                # Quadriláteros recortados no quadrado [0,w] x [y_p0, y_p1]
                if sgn > 0:
                    if il == 0:
                        pts4 = [(0.0, y_p0), (w, y_p0), (0.0, y_p0 + 0.58 * w), (0.0, y_p0)]
                    elif il == 1:
                        pts4 = [(0.0, y_p0 + 0.58 * w), (w, y_p0), (w, y_p1), (0.0, y_p1)]
                    else:
                        pts4 = [(0.42 * w, y_p1), (w, y_p0), (w, y_p1), (0.42 * w, y_p1)]
                else:
                    if il == 0:
                        pts4 = [(0.0, y_p0), (w, y_p0), (w, y_p0 + 0.58 * w), (0.0, y_p0)]
                    elif il == 1:
                        pts4 = [(0.0, y_p0), (w, y_p0 + 0.58 * w), (w, y_p1), (0.0, y_p1)]
                    else:
                        pts4 = [(0.0, y_p0), (0.58 * w, y_p1), (0.0, y_p1), (0.0, y_p0)]
                degraus.append({"tipo": "quad", "pts4": pts4, "z0": za, "z1": zk, "idx": n1 + 1 + il, "piso_z": zk, "centro": (0.5 * w, 0.5 * (y_p0 + y_p1))})
            z_pat = z0_b + (n1 + 3) * eh
            idx_l2_ini = n1 + 4
        else:
            z_pat = z0_b + (n1 + 1) * eh
            patamares.append((0.0, y_p0, w, y_p1, max(z0_b, z_pat - t_laje_e), z_pat))
            idx_l2_ini = n1 + 2

        linha_passo.append((0.5 * w, 0.5 * (y_p0 + y_p1), z_pat))
        for j in range(n2):
            xk0 = (w + j * p) if sgn > 0 else (-j * p)
            xk1 = (w + (j + 1) * p) if sgn > 0 else (-(j + 1) * p)
            _add_degrau_box(idx_l2_ini + j, xk0, y_p0, xk1, y_p1, z_pat + (j + 1) * eh)
            linha_passo.append((0.5 * (xk0 + xk1), 0.5 * (y_p0 + y_p1), z_pat + (j + 1) * eh))

        x2_min = w if sgn > 0 else (-n2 * p)
        x2_max = (w + n2 * p) if sgn > 0 else 0.0
        _add_sustentacao_lance(x2_min, y_p0, x2_max, y_p1, z_pat + eh if sgn > 0 else z0_b + e["desnivel_m"], z0_b + e["desnivel_m"] if sgn > 0 else z_pat + eh, "x")

        if usa_esq:
            _add_corrimao_trecho((0.03, 0.0, z0_b), (0.03, y_p1 - 0.03, z_pat))
            _add_corrimao_trecho((0.03, y_p1 - 0.03, z_pat), (x2_max if sgn > 0 else x2_min, y_p1 - 0.03, z0_b + e["desnivel_m"]))
        if usa_dir:
            _add_corrimao_trecho((w - 0.03, 0.0, z0_b), (w - 0.03, y_p0 + 0.03, z_pat))
            _add_corrimao_trecho((w - 0.03, y_p0 + 0.03, z_pat), (x2_max if sgn > 0 else x2_min, y_p0 + 0.03, z0_b + e["desnivel_m"]))

        return {
            "degraus": degraus, "patamares": patamares, "estrutura": estrutura,
            "corrimao": corrimao, "linha_passo": linha_passo,
            "bounds_local": (min(0.0, x2_min), 0.0, max(w, x2_max), y_p1),
        }

    # ==========================================================================
    # FORMATO 5: EM U (180° C/ PATAMAR)
    # ==========================================================================
    n1, n2 = m["n1"], m["n2"]
    cp = max(w, e["comp_patamar_m"])
    folga = e["folga_u_m"]
    for k in range(n1):
        _add_degrau_box(k + 1, 0.0, k * p, w, (k + 1) * p + nariz, z0_b + (k + 1) * eh)
        linha_passo.append((0.5 * w, (k + 0.5) * p, z0_b + (k + 1) * eh))
    _add_sustentacao_lance(0.0, 0.0, w, n1 * p, z0_b + eh, z0_b + n1 * eh, "y")

    z_pat = z0_b + (n1 + 1) * eh
    y_p0, y_p1 = n1 * p, n1 * p + cp
    x_p0 = 0.0 if sgn > 0 else (-w - folga)
    x_p1 = (2.0 * w + folga) if sgn > 0 else w
    patamares.append((x_p0, y_p0, x_p1, y_p1, max(z0_b, z_pat - t_laje_e), z_pat))
    linha_passo.append((0.5 * w, 0.5 * (y_p0 + y_p1), z_pat))

    x2_a = (w + folga) if sgn > 0 else (-w - folga)
    x2_b = (2.0 * w + folga) if sgn > 0 else (-folga)
    linha_passo.append((0.5 * (x2_a + x2_b), 0.5 * (y_p0 + y_p1), z_pat))
    for j in range(n2):
        yj1 = y_p0 - j * p
        yj0 = y_p0 - (j + 1) * p
        _add_degrau_box(n1 + 2 + j, x2_a, yj0, x2_b, yj1, z_pat + (j + 1) * eh)
        linha_passo.append((0.5 * (x2_a + x2_b), 0.5 * (yj0 + yj1), z_pat + (j + 1) * eh))
    y2_end = y_p0 - n2 * p
    _add_sustentacao_lance(x2_a, y2_end, x2_b, y_p0, z0_b + e["desnivel_m"], z_pat + eh, "y")

    if usa_esq:
        x_ext1 = 0.03 if sgn > 0 else (w - 0.03)
        x_ext2 = (x2_b - 0.03) if sgn > 0 else (x2_a + 0.03)
        _add_corrimao_trecho((x_ext1, 0.0, z0_b), (x_ext1, y_p1 - 0.03, z_pat))
        _add_corrimao_trecho((x_ext1, y_p1 - 0.03, z_pat), (x_ext2, y_p1 - 0.03, z_pat))
        _add_corrimao_trecho((x_ext2, y_p1 - 0.03, z_pat), (x_ext2, y2_end, z0_b + e["desnivel_m"]))
    if usa_dir:
        x_in1 = (w - 0.03) if sgn > 0 else 0.03
        x_in2 = (x2_a + 0.03) if sgn > 0 else (x2_b - 0.03)
        _add_corrimao_trecho((x_in1, 0.0, z0_b), (x_in1, y_p0, z_pat))
        _add_corrimao_trecho((x_in1, y_p0, z_pat), (x_in2, y_p0, z_pat))
        _add_corrimao_trecho((x_in2, y_p0, z_pat), (x_in2, y2_end, z0_b + e["desnivel_m"]))

    return {
        "degraus": degraus, "patamares": patamares, "estrutura": estrutura,
        "corrimao": corrimao, "linha_passo": linha_passo,
        "bounds_local": (min(0.0, x_p0), min(0.0, y2_end), max(w, x_p1), y_p1),
    }


def _degraus_locais_escada(e: dict) -> tuple[list[tuple], list[tuple]]:
    """Compatibilidade retroativa: retorna `(caixas_degraus, caixas_gc)` locais."""
    g = _geometria_completa_escada_local(e)
    caixas = [d["box"] for d in g["degraus"] if d["tipo"] == "box"] + list(g["patamares"])
    gcs = [c["box"] for c in g["corrimao"] if c["kind"] == "box"]
    return caixas, gcs


# ==============================================================================
# 2. RECORTE AUTOMÁTICO & AJUSTÁVEL NA LAJE SUPERIOR (ESCADAS E RAMPAS)
# ==============================================================================

def calcular_recorte_laje_escada(esc: dict, cfg_global: dict | None = None) -> dict | None:
    """
    Calcula o polígono exato do recorte na laje superior para a escada:
      - Modo Automático: calcula exatamente a partir de qual degrau a altura livre fica < `altura_livre_min_m`
        (padrão 2,10 m NBR 9077) e estende o vão até o final da escada + folgas nos 4 lados!
      - Modo Manual: usa `recorte_manual_x, recorte_manual_y, recorte_manual_lx, recorte_manual_ly` editados pelo usuário.
    """
    e = normalizar_escada(dict(esc))
    if not e["ativo"] or not e["recortar_laje_sup"]:
        return None
    cfg_g = cfg_global or {}
    z_laje = _safe_float(cfg_g.get("nivel_laje_sup"), 2.90)
    h_livre_min = e["altura_livre_min_m"]

    if e["modo_recorte_laje"] == OPCOES_MODO_RECORTE_LAJE[1]:
        rx, ry = e["recorte_manual_x"], e["recorte_manual_y"]
        lx, ly = e["recorte_manual_lx"], e["recorte_manual_ly"]
        pts_w = [_tf_pt(rx, ry, e["rotacao_graus"], px, py) for px, py in ((0.0, 0.0), (lx, 0.0), (lx, ly), (0.0, ly))]
        poly = Polygon(pts_w).buffer(0)
        return {
            "origem_id": e["id"], "tipo_origem": "Escada", "nome": f"Vao_{e['id']}",
            "polygon": poly, "coords": list(poly.exterior.coords),
            "area_m2": round(float(poly.area), 2), "largura_m": round(lx, 3), "comprimento_m": round(ly, 3),
            "altura_livre_min_m": h_livre_min, "modo": "Manual",
        }

    g = _geometria_completa_escada_local(e)
    bx0, by0, bx1, by1 = g["bounds_local"]

    # No caso Reta (1 Lance), podemos economizar área de laje abrindo o recorte somente onde z_piso + h_livre > z_laje!
    if e["tipo"] == "Reta (1 Lance)":
        m = calcular_metricas_escada(e)
        z_limite_abert = z_laje - h_livre_min
        y_ini_rec = 0.0
        for d in g["degraus"]:
            if d["piso_z"] >= z_limite_abert - 1e-3:
                y_ini_rec = max(0.0, d["box"][1] - m["piso_m"])
                break
        lx0 = bx0 - e["folga_recorte_esq"]
        lx1 = bx1 + e["folga_recorte_dir"]
        ly0 = max(0.0, y_ini_rec - e["folga_recorte_ini"])
        ly1 = by1 + e["folga_recorte_fim"]
    elif e["tipo"] == "Escada Marinheiro (NR-18 / NR-35)":
        # Alçapão confortável 0,80 × 0,90 m (ou maior se largura/folgas maiores)
        lx0 = min(bx0, 0.5 * (bx0 + bx1) - 0.40) - e["folga_recorte_esq"]
        lx1 = max(bx1, 0.5 * (bx0 + bx1) + 0.40) + e["folga_recorte_dir"]
        ly0 = bx0 * 0.0
        ly1 = max(0.90, by1) + e["folga_recorte_fim"]
    else:
        lx0 = bx0 - e["folga_recorte_esq"]
        lx1 = bx1 + e["folga_recorte_dir"]
        ly0 = by0 - e["folga_recorte_ini"]
        ly1 = by1 + e["folga_recorte_fim"]

    pts_w = [_tf_pt(e["cx"], e["cy"], e["rotacao_graus"], px, py) for px, py in ((lx0, ly0), (lx1, ly0), (lx1, ly1), (lx0, ly1))]
    poly = Polygon(pts_w).buffer(0)
    return {
        "origem_id": e["id"], "tipo_origem": "Escada", "nome": f"Vao_{e['id']}",
        "polygon": poly, "coords": list(poly.exterior.coords),
        "bounds_local": (lx0, ly0, lx1, ly1),
        "area_m2": round(float(poly.area), 2),
        "largura_m": round(lx1 - lx0, 3),
        "comprimento_m": round(ly1 - ly0, 3),
        "altura_livre_min_m": h_livre_min,
        "modo": "Automático",
    }


def calcular_recorte_laje_rampa(rmp: dict, cfg_global: dict | None = None) -> dict | None:
    r = normalizar_rampa(dict(rmp))
    if not r["ativo"] or not r["recortar_laje_sup"]:
        return None
    cfg_g = cfg_global or {}
    z_laje = _safe_float(cfg_g.get("nivel_laje_sup"), 2.90)
    h_livre_min = r["altura_livre_min_m"]

    if r["modo_recorte_laje"] == OPCOES_MODO_RECORTE_LAJE[1]:
        rx, ry = r["recorte_manual_x"], r["recorte_manual_y"]
        lx, ly = r["recorte_manual_lx"], r["recorte_manual_ly"]
        pts_w = [_tf_pt(rx, ry, r["rotacao_graus"], px, py) for px, py in ((0.0, 0.0), (lx, 0.0), (lx, ly), (0.0, ly))]
        poly = Polygon(pts_w).buffer(0)
        return {
            "origem_id": r["id"], "tipo_origem": "Rampa", "nome": f"Vao_{r['id']}",
            "polygon": poly, "coords": list(poly.exterior.coords),
            "area_m2": round(float(poly.area), 2), "largura_m": round(lx, 3), "comprimento_m": round(ly, 3),
            "altura_livre_min_m": h_livre_min, "modo": "Manual",
        }

    gr = _geometria_completa_rampa_local(r)
    bx0, by0, bx1, by1 = gr["bounds_local"]
    lx0 = bx0 - r["folga_recorte_esq"]
    lx1 = bx1 + r["folga_recorte_dir"]
    ly0 = by0 - r["folga_recorte_ini"]
    ly1 = by1 + r["folga_recorte_fim"]
    if r["tipo"] == "Reta":
        mr = calcular_metricas_rampa(r)
        dz_lim = max(0.0, (z_laje - h_livre_min) - r["z_base"])
        frac = min(0.85, dz_lim / max(0.10, mr["desnivel_m"]))
        ly0 = max(0.0, frac * mr["comp_total_m"] - r["folga_recorte_ini"])

    pts_w = [_tf_pt(r["cx"], r["cy"], r["rotacao_graus"], px, py) for px, py in ((lx0, ly0), (lx1, ly0), (lx1, ly1), (lx0, ly1))]
    poly = Polygon(pts_w).buffer(0)
    return {
        "origem_id": r["id"], "tipo_origem": "Rampa", "nome": f"Vao_{r['id']}",
        "polygon": poly, "coords": list(poly.exterior.coords),
        "bounds_local": (lx0, ly0, lx1, ly1),
        "area_m2": round(float(poly.area), 2),
        "largura_m": round(lx1 - lx0, 3),
        "comprimento_m": round(ly1 - ly0, 3),
        "altura_livre_min_m": h_livre_min,
        "modo": "Automático",
    }


def obter_poligonos_recorte_laje_superior(dados: dict, cfg_global: dict | None = None) -> list[dict]:
    """Retorna todos os recortes ativos na laje superior gerados por Escadas e Rampas."""
    out = []
    for i, e_raw in enumerate(dados.get("escadas", []) or [], start=1):
        if isinstance(e_raw, dict) and e_raw.get("ativo", True):
            rc = calcular_recorte_laje_escada(e_raw, cfg_global)
            if rc is not None:
                out.append(rc)
    for i, r_raw in enumerate(dados.get("rampas", []) or [], start=1):
        if isinstance(r_raw, dict) and r_raw.get("ativo", True):
            rc = calcular_recorte_laje_rampa(r_raw, cfg_global)
            if rc is not None:
                out.append(rc)
    return out


# ==============================================================================
# 3. RAMPAS ACESSÍVEIS COMPLETAS (ABNT NBR 9050)
# ==============================================================================

def normalizar_rampa(r: dict, idx: int = 1) -> dict:
    r["id"] = str(r.get("id") or f"RMP{idx:02d}").strip().upper()
    r["ativo"] = bool(r.get("ativo", True))
    r["nome"] = str(r.get("nome") or f"Rampa {idx:02d}")[:44]
    r["tipo"] = r.get("tipo") if r.get("tipo") in OPCOES_TIPO_RAMPA else OPCOES_TIPO_RAMPA[0]
    r["sentido_curva"] = r.get("sentido_curva") if r.get("sentido_curva") in OPCOES_SENTIDO_CURVA else "Direita"
    r["material"] = r.get("material") if r.get("material") in OPCOES_MATERIAL_RAMPA else OPCOES_MATERIAL_RAMPA[0]
    r["sistema_sustentacao"] = r.get("sistema_sustentacao") if r.get("sistema_sustentacao") in OPCOES_SUSTENTACAO_RAMPA else OPCOES_SUSTENTACAO_RAMPA[0]
    r["cx"] = round(_safe_float(r.get("cx"), 2.0), 3)
    r["cy"] = round(_safe_float(r.get("cy"), 0.0), 3)
    r["z_base"] = round(_safe_float(r.get("z_base"), -0.50), 3)
    r["desnivel_m"] = round(_safe_float(r.get("desnivel_m"), 0.50, 0.05, 8.0), 3)
    r["inclinacao_pct"] = round(_safe_float(r.get("inclinacao_pct"), 8.33, 1.0, 25.0), 2)
    r["largura_m"] = round(_safe_float(r.get("largura_m"), 1.20, 0.80, 6.0), 3)
    r["espessura_laje_m"] = round(_safe_float(r.get("espessura_laje_m"), 0.14, 0.08, 0.30), 3)
    r["comp_patamar_m"] = round(_safe_float(r.get("comp_patamar_m"), max(1.20, r["largura_m"]), 1.20, 4.0), 3)
    r["folga_u_m"] = round(_safe_float(r.get("folga_u_m"), 0.10, 0.0, 2.0), 3)
    r["rotacao_graus"] = round(_safe_float(r.get("rotacao_graus"), 0.0) % 360.0, 1)

    if "lado_corrimao" in r and r["lado_corrimao"] in OPCOES_LADO_CORRIMAO:
        lc = r["lado_corrimao"]
    else:
        lc = "Ambos os Lados" if bool(r.get("tem_corrimao", True)) else "Nenhum"
    r["lado_corrimao"] = lc
    r["tem_corrimao"] = lc != "Nenhum"
    r["tipo_guarda_corpo"] = r.get("tipo_guarda_corpo") if r.get("tipo_guarda_corpo") in OPCOES_TIPO_GUARDA_CORPO else OPCOES_TIPO_GUARDA_CORPO[0]
    r["corrimao_duplo_nbr9050"] = bool(r.get("corrimao_duplo_nbr9050", True))
    r["tem_guia_balizamento"] = bool(r.get("tem_guia_balizamento", True))

    r["recortar_laje_sup"] = bool(r.get("recortar_laje_sup", r["desnivel_m"] >= 1.80))
    r["modo_recorte_laje"] = r.get("modo_recorte_laje") if r.get("modo_recorte_laje") in OPCOES_MODO_RECORTE_LAJE else OPCOES_MODO_RECORTE_LAJE[0]
    r["altura_livre_min_m"] = round(_safe_float(r.get("altura_livre_min_m"), 2.10, 1.85, 2.80), 2)
    r["folga_recorte_esq"] = round(_safe_float(r.get("folga_recorte_esq"), 0.05, 0.0, 1.50), 3)
    r["folga_recorte_dir"] = round(_safe_float(r.get("folga_recorte_dir"), 0.05, 0.0, 1.50), 3)
    r["folga_recorte_ini"] = round(_safe_float(r.get("folga_recorte_ini"), 0.05, 0.0, 1.50), 3)
    r["folga_recorte_fim"] = round(_safe_float(r.get("folga_recorte_fim"), 0.10, 0.0, 1.50), 3)
    r["recorte_manual_x"] = round(_safe_float(r.get("recorte_manual_x"), r["cx"]), 3)
    r["recorte_manual_y"] = round(_safe_float(r.get("recorte_manual_y"), r["cy"]), 3)
    r["recorte_manual_lx"] = round(_safe_float(r.get("recorte_manual_lx"), r["largura_m"] + 0.10, 0.80, 12.0), 3)
    r["recorte_manual_ly"] = round(_safe_float(r.get("recorte_manual_ly"), 3.00, 0.80, 20.0), 3)
    return r


def calcular_metricas_rampa(r: dict) -> dict:
    rn = normalizar_rampa(dict(r))
    desn = rn["desnivel_m"]
    inc_pct = rn["inclinacao_pct"]
    larg = rn["largura_m"]
    comp_rampa = desn / (inc_pct / 100.0)
    # NBR 9050: desnível máx 0,80m para 6,25%<i<=8,33% (ou 1,00m para i<=6,25%, 1,50m para i<=5%)
    h_max_seg = 1.50 if inc_pct <= 5.0 else (1.00 if inc_pct <= 6.25 else 0.80)
    n_seg = max(1, int(math.ceil(desn / h_max_seg)))
    n_pat = max(0, n_seg - 1)
    if rn["tipo"] in ("Em L (90° c/ Patamar)", "Em U (180° c/ Patamar)"):
        n_pat = max(1, n_pat)
    comp_total = comp_rampa + n_pat * rn["comp_patamar_m"]

    ok_i = inc_pct <= 8.34
    ok_l = larg >= 1.20
    if ok_i and ok_l:
        status = "🟢 Conforme NBR 9050 (Acessível)"
    elif inc_pct <= 10.0 and larg >= 1.00:
        status = "🟡 Reforma (Limite Excepcional NBR 9050)"
    else:
        status = "🔴 Fora da NBR 9050 (i > 8,33% ou L < 1,20m)"

    return {
        "desnivel_m": round(desn, 3),
        "inclinacao_pct": round(inc_pct, 2),
        "inclinacao_graus": round(math.degrees(math.atan(inc_pct / 100.0)), 1),
        "largura_m": round(larg, 3),
        "comp_rampa_m": round(comp_rampa, 2),
        "n_segmentos": n_seg,
        "n_patamares": n_pat,
        "comp_total_m": round(comp_total, 2),
        "status": status,
        "conforme": ok_i and ok_l,
    }


def _geometria_completa_rampa_local(r_in: dict) -> dict:
    r = normalizar_rampa(dict(r_in))
    mr = calcular_metricas_rampa(r)
    w = mr["largura_m"]
    z0 = r["z_base"]
    dz = mr["desnivel_m"]
    esp = r["espessura_laje_m"]
    cp = r["comp_patamar_m"]
    sgn = 1.0 if r["sentido_curva"] == "Direita" else -1.0
    usa_esq = r["lado_corrimao"] in ("Ambos os Lados", "Apenas Esquerdo")
    usa_dir = r["lado_corrimao"] in ("Ambos os Lados", "Apenas Direito")

    lances, patamares, corrimao, linha_passo = [], [], [], []

    def _add_cor_rampa(p_a, p_b):
        for hc in ((0.70, 0.92) if r["corrimao_duplo_nbr9050"] else (0.92,)):
            corrimao.append({"kind": "barra", "p_a": (p_a[0], p_a[1], p_a[2] + hc), "p_b": (p_b[0], p_b[1], p_b[2] + hc), "esp": 0.042})
        if r["tem_guia_balizamento"]:
            corrimao.append({"kind": "barra", "p_a": (p_a[0], p_a[1], p_a[2] + 0.04), "p_b": (p_b[0], p_b[1], p_b[2] + 0.04), "esp": 0.05})
        L_tr = math.hypot(p_b[0] - p_a[0], p_b[1] - p_a[1])
        n_p = max(2, int(math.ceil(L_tr / 1.10)) + 1)
        for kp in range(n_p):
            t = kp / max(1, n_p - 1)
            px = p_a[0] + t * (p_b[0] - p_a[0]); py = p_a[1] + t * (p_b[1] - p_a[1]); pz = p_a[2] + t * (p_b[2] - p_a[2])
            corrimao.append({"kind": "box", "box": (px - 0.02, py - 0.02, px + 0.02, py + 0.02, pz, pz + 0.92)})

    if r["tipo"] == "Reta":
        L_t = mr["comp_total_m"]
        lances.append((0.0, 0.0, w, L_t, z0 - esp, z0, z0 + dz - esp, z0 + dz, "y"))
        linha_passo = [(0.5 * w, 0.0, z0), (0.5 * w, L_t, z0 + dz)]
        if usa_esq: _add_cor_rampa((0.03, 0.0, z0), (0.03, L_t, z0 + dz))
        if usa_dir: _add_cor_rampa((w - 0.03, 0.0, z0), (w - 0.03, L_t, z0 + dz))
        b_loc = (0.0, 0.0, w, L_t)
    elif r["tipo"] == "Em L (90° c/ Patamar)":
        L1 = mr["comp_rampa_m"] * 0.5
        L2 = mr["comp_rampa_m"] * 0.5
        zm = z0 + 0.5 * dz
        lances.append((0.0, 0.0, w, L1, z0 - esp, z0, zm - esp, zm, "y"))
        patamares.append((0.0, L1, w, L1 + cp, zm - esp, zm))
        x2a = w if sgn > 0 else (-L2)
        x2b = (w + L2) if sgn > 0 else 0.0
        lances.append((x2a, L1, x2b, L1 + cp, zm - esp if sgn > 0 else (z0 + dz - esp), zm if sgn > 0 else (z0 + dz), (z0 + dz - esp) if sgn > 0 else zm - esp, (z0 + dz) if sgn > 0 else zm, "x"))
        linha_passo = [(0.5 * w, 0.0, z0), (0.5 * w, L1 + 0.5 * cp, zm), (x2b if sgn > 0 else x2a, L1 + 0.5 * cp, z0 + dz)]
        if usa_esq:
            _add_cor_rampa((0.03, 0.0, z0), (0.03, L1 + cp - 0.03, zm))
            _add_cor_rampa((0.03, L1 + cp - 0.03, zm), (x2b if sgn > 0 else x2a, L1 + cp - 0.03, z0 + dz))
        if usa_dir:
            _add_cor_rampa((w - 0.03, 0.0, z0), (w - 0.03, L1 + 0.03, zm))
            _add_cor_rampa((w - 0.03, L1 + 0.03, zm), (x2b if sgn > 0 else x2a, L1 + 0.03, z0 + dz))
        b_loc = (min(0.0, x2a), 0.0, max(w, x2b), L1 + cp)
    else:  # Em U
        L1 = mr["comp_rampa_m"] * 0.5
        L2 = mr["comp_rampa_m"] * 0.5
        zm = z0 + 0.5 * dz
        folga = r["folga_u_m"]
        lances.append((0.0, 0.0, w, L1, z0 - esp, z0, zm - esp, zm, "y"))
        xp0 = 0.0 if sgn > 0 else (-w - folga)
        xp1 = (2.0 * w + folga) if sgn > 0 else w
        patamares.append((xp0, L1, xp1, L1 + cp, zm - esp, zm))
        x2a = (w + folga) if sgn > 0 else (-w - folga)
        x2b = (2.0 * w + folga) if sgn > 0 else (-folga)
        y2e = L1 - L2
        lances.append((x2a, y2e, x2b, L1, z0 + dz - esp, z0 + dz, zm - esp, zm, "y"))
        linha_passo = [(0.5 * w, 0.0, z0), (0.5 * w, L1 + 0.5 * cp, zm), (0.5 * (x2a + x2b), L1 + 0.5 * cp, zm), (0.5 * (x2a + x2b), y2e, z0 + dz)]
        if usa_esq:
            xe1 = 0.03 if sgn > 0 else (w - 0.03)
            xe2 = (x2b - 0.03) if sgn > 0 else (x2a + 0.03)
            _add_cor_rampa((xe1, 0.0, z0), (xe1, L1 + cp - 0.03, zm))
            _add_cor_rampa((xe1, L1 + cp - 0.03, zm), (xe2, L1 + cp - 0.03, zm))
            _add_cor_rampa((xe2, L1 + cp - 0.03, zm), (xe2, y2e, z0 + dz))
        if usa_dir:
            xi1 = (w - 0.03) if sgn > 0 else 0.03
            xi2 = (x2a + 0.03) if sgn > 0 else (x2b - 0.03)
            _add_cor_rampa((xi1, 0.0, z0), (xi1, L1, zm))
            _add_cor_rampa((xi2, L1, zm), (xi2, y2e, z0 + dz))
        b_loc = (min(0.0, xp0), min(0.0, y2e), max(w, xp1), L1 + cp)

    return {"lances": lances, "patamares": patamares, "corrimao": corrimao, "linha_passo": linha_passo, "bounds_local": b_loc}


# ==============================================================================
# 4. QUANTITATIVOS AUTOMÁTICOS BIM / IFC4 (Qto_Stair / Qto_Ramp)
# ==============================================================================

def calcular_quantitativos_escada_ifc(esc: dict, cfg_global: dict | None = None) -> dict:
    e = normalizar_escada(dict(esc))
    m = calcular_metricas_escada(e)
    g = _geometria_completa_escada_local(e)
    rec = calcular_recorte_laje_escada(e, cfg_global)

    n_deg = m["num_degraus"]
    w = m["largura_m"]
    p = m["piso_m"]
    eh = m["espelho_m"]

    area_pisos = round(n_deg * w * p, 2)
    area_espelhos = round((n_deg * w * eh) if e["com_espelho"] else 0.0, 2)
    area_patamares = round(sum((b[2] - b[0]) * (b[3] - b[1]) for b in g["patamares"]), 2)

    # Comprimento real do caminho inclinado e do corrimão
    comp_incl = 0.0
    for k in range(len(g["linha_passo"]) - 1):
        pa, pb = g["linha_passo"][k], g["linha_passo"][k + 1]
        comp_incl += math.hypot(pb[0] - pa[0], pb[1] - pa[1], pb[2] - pa[2])
    n_lados_cor = 2 if e["lado_corrimao"] == "Ambos os Lados" else (0 if e["lado_corrimao"] == "Nenhum" else 1)
    comp_corrimao = round(comp_incl * n_lados_cor * (2.0 if e["corrimao_duplo_nbr9050"] else 1.0), 2)
    area_guarda_corpo = round(comp_incl * n_lados_cor * e["altura_guarda_corpo_m"], 2) if "Só Corrimão" not in e["tipo_guarda_corpo"] else 0.0

    # Volume de material estrutural estimado (m³ para concreto/madeira, kg para aço)
    if e["tipo"] == "Escada Marinheiro (NR-18 / NR-35)":
        vol_est = round(0.015 * e["desnivel_m"], 3)
        peso_aco_kg = round(e["desnivel_m"] * (24.0 if e["tem_gaiola_nr18"] else 11.5), 1)
    elif "Concreto" in e["material"]:
        vol_laje = comp_incl * w * e["espessura_laje_escada_m"] + area_patamares * e["espessura_laje_escada_m"]
        vol_deg = (n_deg * 0.5 * p * eh * w) if e["com_espelho"] else (n_deg * p * e["espessura_degrau_m"] * w)
        vol_est = round(vol_laje + vol_deg, 3)
        peso_aco_kg = round(vol_est * 95.0, 1)  # ~95 kg/m³ armadura CA-50
    elif "Metálica" in e["material"]:
        vol_est = round(n_deg * p * w * e["espessura_degrau_m"] + area_patamares * 0.05, 3)
        peso_aco_kg = round(comp_incl * (52.0 if "Viga Central" in e["sistema_sustentacao"] else 68.0) + area_patamares * 35.0, 1)
    else:  # Madeira maciça
        vol_est = round(n_deg * p * w * e["espessura_degrau_m"] + comp_incl * 0.045 + area_patamares * 0.05, 3)
        peso_aco_kg = round(n_deg * 1.2, 1)  # ferragens/parafusos

    return {
        "id": e["id"],
        "ifc_enum": IFC_STAIR_ENUM_MAP.get(e["tipo"], ".STRAIGHT_RUN_STAIR."),
        "material": e["material"],
        "sustentacao": e["sistema_sustentacao"],
        "num_degraus": n_deg,
        "espelho_m": eh,
        "piso_m": p,
        "blondel_m": m["blondel_m"],
        "com_espelho": e["com_espelho"],
        "area_pisos_m2": area_pisos,
        "area_espelhos_m2": area_espelhos,
        "area_patamares_m2": area_patamares,
        "area_revestimento_total_m2": round(area_pisos + area_espelhos + area_patamares, 2),
        "comp_inclinado_m": round(comp_incl, 2),
        "comp_corrimao_m": comp_corrimao,
        "area_guarda_corpo_m2": area_guarda_corpo,
        "volume_material_m3": vol_est,
        "peso_aco_kg": peso_aco_kg,
        "area_recorte_laje_m2": rec["area_m2"] if rec else 0.0,
    }


def calcular_quantitativos_rampa_ifc(rmp: dict, cfg_global: dict | None = None) -> dict:
    r = normalizar_rampa(dict(rmp))
    mr = calcular_metricas_rampa(r)
    gr = _geometria_completa_rampa_local(r)
    rec = calcular_recorte_laje_rampa(r, cfg_global)

    area_rampa = round(mr["comp_rampa_m"] * mr["largura_m"], 2)
    area_patamares = round(sum((b[2] - b[0]) * (b[3] - b[1]) for b in gr["patamares"]), 2)
    area_piso_tot = round(area_rampa + area_patamares, 2)
    vol_mat = round(area_piso_tot * r["espessura_laje_m"], 3)
    n_lados = 2 if r["lado_corrimao"] == "Ambos os Lados" else (0 if r["lado_corrimao"] == "Nenhum" else 1)
    comp_cor = round(mr["comp_total_m"] * n_lados * (2.0 if r["corrimao_duplo_nbr9050"] else 1.0), 2)
    peso_aco = round(vol_mat * 85.0, 1) if "Concreto" in r["material"] else round(area_piso_tot * 42.0, 1)

    return {
        "id": r["id"],
        "ifc_enum": IFC_RAMP_ENUM_MAP.get(r["tipo"], ".STRAIGHT_RUN_RAMP."),
        "material": r["material"],
        "sustentacao": r["sistema_sustentacao"],
        "inclinacao_pct": mr["inclinacao_pct"],
        "comp_total_m": mr["comp_total_m"],
        "n_patamares": mr["n_patamares"],
        "area_rampa_m2": area_rampa,
        "area_patamares_m2": area_patamares,
        "area_piso_total_m2": area_piso_tot,
        "comp_corrimao_m": comp_cor,
        "volume_material_m3": vol_mat,
        "peso_aco_kg": peso_aco,
        "area_recorte_laje_m2": rec["area_m2"] if rec else 0.0,
    }


# ==============================================================================
# 5. MALHAS 3D DECOMPOSTAS (FLIGHT, LANDINGS, STRUCTURE, RAILINGS) + PISCINAS
# ==============================================================================

def gerar_malhas_3d_escada_detalhada(e_in: dict) -> dict:
    """Retorna malhas separadas por sub-elemento BIM/IFC4 para uma única escada."""
    e = normalizar_escada(dict(e_in))
    g = _geometria_completa_escada_local(e)
    cx, cy, ang = e["cx"], e["cy"], e["rotacao_graus"]
    flight, landings, structure, railings = [], [], [], []

    for d in g["degraus"]:
        if d["tipo"] == "box":
            v, q = _prisma_local(cx, cy, ang, *d["box"])
        else:
            v, q = _prisma_quad_2d_local(cx, cy, ang, d["pts4"], d["z0"], d["z1"])
        if v:
            flight.append((v, q))
    for pb in g["patamares"]:
        v, q = _prisma_local(cx, cy, ang, *pb)
        if v:
            landings.append((v, q))
    for st_i in g["estrutura"]:
        if st_i["kind"] == "box":
            v, q = _prisma_local(cx, cy, ang, *st_i["box"])
        elif st_i["kind"] == "inclinado":
            v, q = _prisma_inclinado_local(cx, cy, ang, *st_i["args"])
        else:
            v, q = _segmento_barra_3d_local(cx, cy, ang, st_i["p_a"], st_i["p_b"], st_i.get("esp", 0.06))
        if v:
            structure.append((v, q))
    for cr_i in g["corrimao"]:
        if cr_i["kind"] == "box":
            v, q = _prisma_local(cx, cy, ang, *cr_i["box"])
        else:
            v, q = _segmento_barra_3d_local(cx, cy, ang, cr_i["p_a"], cr_i["p_b"], cr_i.get("esp", 0.04))
        if v:
            railings.append((v, q))

    return {"flight": flight, "landings": landings, "structure": structure, "railings": railings}


def gerar_malhas_3d_rampa_detalhada(r_in: dict) -> dict:
    """Retorna malhas separadas por sub-elemento BIM/IFC4 para uma única rampa."""
    r = normalizar_rampa(dict(r_in))
    gr = _geometria_completa_rampa_local(r)
    cx, cy, ang = r["cx"], r["cy"], r["rotacao_graus"]
    flight, landings, railings = [], [], []
    for ln in gr["lances"]:
        v, q = _prisma_inclinado_local(cx, cy, ang, *ln)
        if v:
            flight.append((v, q))
    for pb in gr["patamares"]:
        v, q = _prisma_local(cx, cy, ang, *pb)
        if v:
            landings.append((v, q))
    for cr_i in gr["corrimao"]:
        if cr_i["kind"] == "box":
            v, q = _prisma_local(cx, cy, ang, *cr_i["box"])
        else:
            v, q = _segmento_barra_3d_local(cx, cy, ang, cr_i["p_a"], cr_i["p_b"], cr_i.get("esp", 0.04))
        if v:
            railings.append((v, q))
    return {"flight": flight, "landings": landings, "railings": railings}


# ==============================================================================
# 6. PISCINAS & PLATÔS DE TERRENO (MANTIDOS 100% COMPATÍVEIS)
# ==============================================================================

def normalizar_piscina(p: dict, idx: int = 1) -> dict:
    p["id"] = str(p.get("id") or f"PISC{idx:02d}").strip().upper()
    p["ativo"] = bool(p.get("ativo", True))
    p["nome"] = str(p.get("nome") or f"Piscina {idx:02d}")[:36]
    p["cx"] = round(_safe_float(p.get("cx"), 5.0), 3)
    p["cy"] = round(_safe_float(p.get("cy"), -3.0), 3)
    p["z_borda"] = round(_safe_float(p.get("z_borda"), -0.15), 3)
    p["comprimento_m"] = round(_safe_float(p.get("comprimento_m"), 6.0, 1.5, 30.0), 2)
    p["largura_m"] = round(_safe_float(p.get("largura_m"), 3.0, 1.2, 20.0), 2)
    p["profundidade_m"] = round(_safe_float(p.get("profundidade_m"), 1.40, 0.40, 3.0), 2)
    p["tem_prainha"] = bool(p.get("tem_prainha", True))
    p["comp_prainha_m"] = round(_safe_float(p.get("comp_prainha_m"), 1.50, 0.0, 6.0), 2)
    p["prof_prainha_m"] = round(_safe_float(p.get("prof_prainha_m"), 0.30, 0.15, 0.60), 2)
    p["borda_m"] = round(_safe_float(p.get("borda_m"), 0.35, 0.15, 1.50), 2)
    p["rotacao_graus"] = round(_safe_float(p.get("rotacao_graus"), 0.0) % 360.0, 1)
    return p


def calcular_metricas_piscina(p: dict) -> dict:
    L, W, P = float(p["comprimento_m"]), float(p["largura_m"]), float(p["profundidade_m"])
    c_pr = min(L * 0.45, float(p["comp_prainha_m"])) if p.get("tem_prainha") else 0.0
    p_pr = float(p["prof_prainha_m"]) if c_pr > 0 else 0.0
    vol_m3 = (L - c_pr) * W * P + c_pr * W * p_pr
    vol_l = vol_m3 * 1000.0
    area_espelho = L * W
    area_revest = area_espelho + 2.0 * (L + W) * P
    vazao_m3h = vol_m3 / 6.0
    return {
        "area_espelho_m2": round(area_espelho, 2),
        "volume_m3": round(vol_m3, 2),
        "volume_litros": int(round(vol_l)),
        "area_revestimento_m2": round(area_revest, 2),
        "vazao_filtro_m3h": round(vazao_m3h, 2),
    }


def normalizar_plato_terreno(t: dict, idx: int = 1) -> dict:
    t["id"] = str(t.get("id") or f"TER{idx:02d}").strip().upper()
    t["ativo"] = bool(t.get("ativo", True))
    t["nome"] = str(t.get("nome") or f"Platô Terreno {idx:02d}")[:36]
    t["cx"] = round(_safe_float(t.get("cx"), 5.0), 3)
    t["cy"] = round(_safe_float(t.get("cy"), 4.0), 3)
    t["largura_m"] = round(_safe_float(t.get("largura_m"), 15.0, 1.0, 200.0), 2)
    t["comprimento_m"] = round(_safe_float(t.get("comprimento_m"), 25.0, 1.0, 200.0), 2)
    t["z_natural"] = round(_safe_float(t.get("z_natural"), -0.40), 3)
    t["z_projeto"] = round(_safe_float(t.get("z_projeto"), -0.15), 3)
    t["rotacao_graus"] = round(_safe_float(t.get("rotacao_graus"), 0.0) % 360.0, 1)
    return t


def calcular_movimento_terra(dados: dict) -> dict:
    corte_m3 = 0.0
    aterro_m3 = 0.0
    linhas = []
    for i, t_raw in enumerate(dados.get("terreno_platos", []), start=1):
        t = normalizar_plato_terreno(dict(t_raw), idx=i)
        if not t["ativo"]:
            continue
        area = t["largura_m"] * t["comprimento_m"]
        dz = t["z_projeto"] - t["z_natural"]
        vol = abs(dz) * area
        if dz < 0:
            corte_m3 += vol
            tipo_op = "Escavação / Corte"
        elif dz > 0:
            aterro_m3 += vol
            tipo_op = "Aterro Compactado"
        else:
            tipo_op = "Em Nível"
        linhas.append({
            "ID": t["id"], "Platô": t["nome"], "Área (m²)": round(area, 2),
            "Z Natural (m)": t["z_natural"], "Z Projeto (m)": t["z_projeto"],
            "ΔZ (m)": round(dz, 2), "Operação": tipo_op, "Volume (m³)": round(vol, 2),
        })
    for i, p_raw in enumerate(dados.get("piscinas", []), start=1):
        p = normalizar_piscina(dict(p_raw), idx=i)
        if not p["ativo"]:
            continue
        m_p = calcular_metricas_piscina(p)
        vol_esc = round(m_p["volume_m3"] * 1.18, 2)
        corte_m3 += vol_esc
        linhas.append({
            "ID": p["id"], "Platô": f"Escavação {p['nome']}", "Área (m²)": m_p["area_espelho_m2"],
            "Z Natural (m)": p["z_borda"], "Z Projeto (m)": round(p["z_borda"] - p["profundidade_m"], 2),
            "ΔZ (m)": -p["profundidade_m"], "Operação": "Escavação Piscina", "Volume (m³)": vol_esc,
        })
    saldo = corte_m3 - aterro_m3
    empolado_bota_fora = max(0.0, saldo * 1.25)
    emprestimo = max(0.0, -saldo * 1.15)
    return {
        "corte_m3": round(corte_m3, 2),
        "aterro_m3": round(aterro_m3, 2),
        "saldo_m3": round(saldo, 2),
        "bota_fora_empolado_m3": round(empolado_bota_fora, 2),
        "emprestimo_m3": round(emprestimo, 2),
        "caminhoes_12m3": int(math.ceil(empolado_bota_fora / 12.0)) if empolado_bota_fora > 0.2 else 0,
        "linhas": linhas,
    }


def gerar_malhas_3d_elementos_especiais(dados: dict, cfg_global: dict | None = None) -> dict:
    malhas_esc, malhas_rmp, malhas_pisc, malhas_agua, malhas_ter = [], [], [], [], []

    for i, e_raw in enumerate(dados.get("escadas", []), start=1):
        if not e_raw.get("ativo", True):
            continue
        det = gerar_malhas_3d_escada_detalhada(e_raw)
        for k_m in ("flight", "landings", "structure", "railings"):
            malhas_esc.extend(det[k_m])

    for i, r_raw in enumerate(dados.get("rampas", []), start=1):
        if not r_raw.get("ativo", True):
            continue
        det_r = gerar_malhas_3d_rampa_detalhada(r_raw)
        for k_m in ("flight", "landings", "railings"):
            malhas_rmp.extend(det_r[k_m])

    for i, p_raw in enumerate(dados.get("piscinas", []), start=1):
        if not p_raw.get("ativo", True):
            continue
        p = normalizar_piscina(dict(p_raw), idx=i)
        hL, hW = p["comprimento_m"] / 2.0, p["largura_m"] / 2.0
        bd = p["borda_m"]
        zb = p["z_borda"]
        zf = zb - p["profundidade_m"]
        cx, cy, ang = p["cx"], p["cy"], p["rotacao_graus"]
        for bx in (
            (-hL - 0.15, -hW - 0.15, hL + 0.15, hW + 0.15, zf - 0.15, zf),
            (-hL - bd, -hW - bd, hL + bd, -hW, zf, zb),
            (-hL - bd, hW, hL + bd, hW + bd, zf, zb),
            (-hL - bd, -hW, -hL, hW, zf, zb),
            (hL, -hW, hL + bd, hW, zf, zb),
        ):
            v, q = _prisma_local(cx, cy, ang, *bx)
            if v:
                malhas_pisc.append((v, q))
        if p.get("tem_prainha") and p["comp_prainha_m"] > 0.2:
            c_pr = min(p["comprimento_m"] * 0.45, p["comp_prainha_m"])
            v, q = _prisma_local(cx, cy, ang, -hL, -hW, -hL + c_pr, hW, zf, zb - p["prof_prainha_m"])
            if v:
                malhas_pisc.append((v, q))
        va, qa = _prisma_local(cx, cy, ang, -hL + 0.01, -hW + 0.01, hL - 0.01, hW - 0.01, zb - 0.14, zb - 0.08)
        if va:
            malhas_agua.append((va, qa))

    for i, t_raw in enumerate(dados.get("terreno_platos", []), start=1):
        if not t_raw.get("ativo", True):
            continue
        t = normalizar_plato_terreno(dict(t_raw), idx=i)
        hw, hl = t["largura_m"] / 2.0, t["comprimento_m"] / 2.0
        v, q = _prisma_local(t["cx"], t["cy"], t["rotacao_graus"], -hw, -hl, hw, hl, t["z_projeto"] - 0.25, t["z_projeto"])
        if v:
            malhas_ter.append((v, q))

    return {
        "escadas": malhas_esc,
        "rampas": malhas_rmp,
        "piscinas": malhas_pisc,
        "piscina_agua": malhas_agua,
        "terreno_platos": malhas_ter,
    }


def projetar_elementos_especiais_vista_2d(dados: dict, proj_fn, L_plano: float, profundidade: float) -> list[dict]:
    itens = []

    def _emit_local(cx, cy, ang, x0, y0, x1, y1, z0, z1, camada="vigas_corte", opaco=True):
        uvs = [proj_fn(*_tf_pt(cx, cy, ang, px, py)) for px, py in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
        us, vs = [p[0] for p in uvs], [p[1] for p in uvs]
        if max(vs) < 0.005 or min(vs) > profundidade:
            return
        ua, ub = max(0.0, min(us)), min(L_plano, max(us))
        if (ub - ua) < 0.015 or (z1 - z0) < 0.01:
            return
        itens.append({
            "kind": "objeto", "v": max(0.005, min(vs)), "poly": box(ua, z0, ub, z1),
            "camada": camada, "chave_oculta": "objetos", "opaco": opaco, "obj": {},
        })

    for i, e_raw in enumerate(dados.get("escadas", []), start=1):
        if not e_raw.get("ativo", True):
            continue
        e = normalizar_escada(dict(e_raw), idx=i)
        g = _geometria_completa_escada_local(e)
        for d in g["degraus"]:
            if d["tipo"] == "box":
                _emit_local(e["cx"], e["cy"], e["rotacao_graus"], *d["box"], camada="vigas_corte")
            else:
                xs = [pt[0] for pt in d["pts4"]]; ys = [pt[1] for pt in d["pts4"]]
                _emit_local(e["cx"], e["cy"], e["rotacao_graus"], min(xs), min(ys), max(xs), max(ys), d["z0"], d["z1"], camada="vigas_corte")
        for pb in g["patamares"]:
            _emit_local(e["cx"], e["cy"], e["rotacao_graus"], *pb, camada="lajes_corte")
        for cr in g["corrimao"]:
            if cr["kind"] == "barra":
                u1, v1 = proj_fn(*_tf_pt(e["cx"], e["cy"], e["rotacao_graus"], cr["p_a"][0], cr["p_a"][1]))
                u2, v2 = proj_fn(*_tf_pt(e["cx"], e["cy"], e["rotacao_graus"], cr["p_b"][0], cr["p_b"][1]))
                if max(v1, v2) >= 0.005 and min(v1, v2) <= profundidade:
                    itens.append({"kind": "linha_movel", "v": max(0.005, min(v1, v2)), "chave_oculta": "objetos", "seg": {"camada": "simbolos", "pts": [(max(0.0, min(L_plano, u1)), cr["p_a"][2]), (max(0.0, min(L_plano, u2)), cr["p_b"][2])]}})

    for i, r_raw in enumerate(dados.get("rampas", []), start=1):
        if not r_raw.get("ativo", True):
            continue
        r = normalizar_rampa(dict(r_raw), idx=i)
        gr = _geometria_completa_rampa_local(r)
        for ln in gr["lances"]:
            x0, y0, x1, y1, z0a, z1a, z0b, z1b, _ = ln
            _emit_local(r["cx"], r["cy"], r["rotacao_graus"], x0, y0, x1, y1, min(z0a, z0b), max(z1a, z1b), camada="lajes_corte")
        for pb in gr["patamares"]:
            _emit_local(r["cx"], r["cy"], r["rotacao_graus"], *pb, camada="lajes_corte")

    return itens


# ==============================================================================
# 7. DETALHAMENTO EXECUTIVO 2D (TOPO / CORTE LONGITUDINAL / ELEVAÇÃO) + DXF
# ==============================================================================

def criar_figura_detalhe_escada_rampa_plotly(item: dict, cfg_global: dict | None = None, eh_rampa: bool = False) -> go.Figure:
    """
    Gera prancha interativa 3 em 1 (Vista de Topo / Planta ABNT + Corte Longitudinal + Elevação Lateral)
    seguindo ABNT NBR 6492 / NBR 9077 / NBR 9050, incluindo o contorno tracejado do recorte da laje superior!
    """
    cfg_g = cfg_global or {}
    z_laje = _safe_float(cfg_g.get("nivel_laje_sup"), 2.90)
    esp_laje = _safe_float(cfg_g.get("espessura_laje_sup"), 0.12)
    tem_laje = bool(cfg_g.get("tem_laje_sup", True))

    fig = make_subplots(
        rows=1, cols=3,
        subplot_titles=("📐 Vista de Topo (Planta ABNT)", "✂️ Corte Longitudinal (Altura Livre)", "📏 Elevação Lateral (Corrimão)"),
        horizontal_spacing=0.07,
    )

    if not eh_rampa:
        e = normalizar_escada(dict(item))
        m = calcular_metricas_escada(e)
        g = _geometria_completa_escada_local(e)
        rec = calcular_recorte_laje_escada(e, cfg_g)

        # COL 1: VISTA DE TOPO (PLANTA ABNT)
        for d in g["degraus"]:
            if d["tipo"] == "box":
                x0, y0, x1, y1, _, _ = d["box"]
                xs, ys = [x0, x1, x1, x0, x0], [y0, y0, y1, y1, y0]
            else:
                pts4 = d["pts4"]
                xs = [pt[0] for pt in pts4] + [pts4[0][0]]
                ys = [pt[1] for pt in pts4] + [pts4[0][1]]
            fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", fill="toself", fillcolor="rgba(245,158,11,0.18)", line=dict(color="#f59e0b", width=1.6), showlegend=False), row=1, col=1)
            fig.add_trace(go.Scatter(x=[d["centro"][0]], y=[d["centro"][1]], mode="text", text=[str(d["idx"])], textfont=dict(color="#fde047", size=8.5), showlegend=False), row=1, col=1)

        for pb in g["patamares"]:
            x0, y0, x1, y1, _, _ = pb
            fig.add_trace(go.Scatter(x=[x0, x1, x1, x0, x0], y=[y0, y0, y1, y1, y0], mode="lines", fill="toself", fillcolor="rgba(56,189,248,0.18)", line=dict(color="#38bdf8", width=1.8), showlegend=False), row=1, col=1)

        if g["linha_passo"]:
            fig.add_trace(go.Scatter(x=[pt[0] for pt in g["linha_passo"]], y=[pt[1] for pt in g["linha_passo"]], mode="lines+markers", line=dict(color="#22c55e", width=2.2), marker=dict(size=5), name="SOBE (Linha de Passo)"), row=1, col=1)

        if rec and rec.get("bounds_local"):
            rx0, ry0, rx1, ry1 = rec["bounds_local"]
            fig.add_trace(go.Scatter(x=[rx0, rx1, rx1, rx0, rx0], y=[ry0, ry0, ry1, ry1, ry0], mode="lines", line=dict(color="#f43f5e", width=2.0, dash="dash"), name="Recorte Laje Sup."), row=1, col=1)

        # COL 2: CORTE LONGITUDINAL (Eixo Y local x Cota Z)
        bx0, by0, bx1, by1 = g["bounds_local"]
        for d in g["degraus"]:
            if d["tipo"] == "box":
                _, y0, _, y1, z0, z1 = d["box"]
            else:
                ys = [pt[1] for pt in d["pts4"]]; y0, y1, z0, z1 = min(ys), max(ys), d["z0"], d["z1"]
            fig.add_trace(go.Scatter(x=[y0, y1, y1, y0, y0], y=[z0, z0, z1, z1, z0], mode="lines", fill="toself", fillcolor="rgba(245,158,11,0.38)", line=dict(color="#f59e0b", width=1.5), showlegend=False), row=1, col=2)
        for pb in g["patamares"]:
            _, y0, _, y1, z0, z1 = pb
            fig.add_trace(go.Scatter(x=[y0, y1, y1, y0, y0], y=[z0, z0, z1, z1, z0], mode="lines", fill="toself", fillcolor="rgba(56,189,248,0.35)", line=dict(color="#38bdf8", width=1.6), showlegend=False), row=1, col=2)
        for cr in g["corrimao"]:
            if cr["kind"] == "barra":
                fig.add_trace(go.Scatter(x=[cr["p_a"][1], cr["p_b"][1]], y=[cr["p_a"][2], cr["p_b"][2]], mode="lines", line=dict(color="#22c55e", width=2.0), showlegend=False), row=1, col=2)
        if tem_laje:
            # Laje superior com o vão recortado claramente visível!
            ry0_r = rec["bounds_local"][1] if (rec and rec.get("bounds_local")) else by0
            ry1_r = rec["bounds_local"][3] if (rec and rec.get("bounds_local")) else by1
            if ry0_r > by0 - 0.35:
                fig.add_trace(go.Scatter(x=[by0 - 0.45, ry0_r, ry0_r, by0 - 0.45, by0 - 0.45], y=[z_laje, z_laje, z_laje + esp_laje, z_laje + esp_laje, z_laje], mode="lines", fill="toself", fillcolor="rgba(148,163,184,0.55)", line=dict(color="#cbd5e1", width=1.8), name="Laje Sup. (Recortada)"), row=1, col=2)
            fig.add_trace(go.Scatter(x=[ry1_r, by1 + 0.55, by1 + 0.55, ry1_r, ry1_r], y=[z_laje, z_laje, z_laje + esp_laje, z_laje + esp_laje, z_laje], mode="lines", fill="toself", fillcolor="rgba(148,163,184,0.55)", line=dict(color="#cbd5e1", width=1.8), showlegend=False), row=1, col=2)

        # COL 3: ELEVAÇÃO FRONTAL/LATERAL (Eixo X local x Cota Z)
        for d in g["degraus"]:
            if d["tipo"] == "box":
                x0, _, x1, _, z0, z1 = d["box"]
            else:
                xs = [pt[0] for pt in d["pts4"]]; x0, x1, z0, z1 = min(xs), max(xs), d["z0"], d["z1"]
            fig.add_trace(go.Scatter(x=[x0, x1, x1, x0, x0], y=[z0, z0, z1, z1, z0], mode="lines", fill="toself", fillcolor="rgba(245,158,11,0.22)", line=dict(color="#fbbf24", width=1.3), showlegend=False), row=1, col=3)
        for cr in g["corrimao"]:
            if cr["kind"] == "barra":
                fig.add_trace(go.Scatter(x=[cr["p_a"][0], cr["p_b"][0]], y=[cr["p_a"][2], cr["p_b"][2]], mode="lines", line=dict(color="#22c55e", width=2.0), showlegend=False), row=1, col=3)
            elif cr["kind"] == "box":
                x0, _, x1, _, z0, z1 = cr["box"]
                fig.add_trace(go.Scatter(x=[0.5 * (x0 + x1), 0.5 * (x0 + x1)], y=[z0, z1], mode="lines", line=dict(color="#4ade80", width=1.4), showlegend=False), row=1, col=3)
    else:
        r = normalizar_rampa(dict(item))
        mr = calcular_metricas_rampa(r)
        gr = _geometria_completa_rampa_local(r)
        rec = calcular_recorte_laje_rampa(r, cfg_g)
        bx0, by0, bx1, by1 = gr["bounds_local"]

        for ln in gr["lances"]:
            x0, y0, x1, y1, z0a, z1a, z0b, z1b, eixo = ln
            fig.add_trace(go.Scatter(x=[x0, x1, x1, x0, x0], y=[y0, y0, y1, y1, y0], mode="lines", fill="toself", fillcolor="rgba(168,85,247,0.22)", line=dict(color="#a855f7", width=1.8), showlegend=False), row=1, col=1)
            fig.add_trace(go.Scatter(x=[y0, y1, y1, y0, y0], y=[z0a, z0b, z1b, z1a, z0a], mode="lines", fill="toself", fillcolor="rgba(168,85,247,0.35)", line=dict(color="#a855f7", width=1.6), showlegend=False), row=1, col=2)
            fig.add_trace(go.Scatter(x=[x0, x1, x1, x0, x0], y=[min(z0a, z0b), min(z0a, z0b), max(z1a, z1b), max(z1a, z1b), min(z0a, z0b)], mode="lines", fill="toself", fillcolor="rgba(168,85,247,0.20)", line=dict(color="#c084fc", width=1.5), showlegend=False), row=1, col=3)
        for pb in gr["patamares"]:
            x0, y0, x1, y1, z0, z1 = pb
            fig.add_trace(go.Scatter(x=[x0, x1, x1, x0, x0], y=[y0, y0, y1, y1, y0], mode="lines", fill="toself", fillcolor="rgba(56,189,248,0.22)", line=dict(color="#38bdf8", width=1.6), showlegend=False), row=1, col=1)
            fig.add_trace(go.Scatter(x=[y0, y1, y1, y0, y0], y=[z0, z0, z1, z1, z0], mode="lines", fill="toself", fillcolor="rgba(56,189,248,0.32)", line=dict(color="#38bdf8", width=1.6), showlegend=False), row=1, col=2)
        if gr["linha_passo"]:
            fig.add_trace(go.Scatter(x=[pt[0] for pt in gr["linha_passo"]], y=[pt[1] for pt in gr["linha_passo"]], mode="lines+markers", line=dict(color="#22c55e", width=2.2), name=f"SOBE (i={mr['inclinacao_pct']}%)"), row=1, col=1)
        if rec and rec.get("bounds_local"):
            rx0, ry0, rx1, ry1 = rec["bounds_local"]
            fig.add_trace(go.Scatter(x=[rx0, rx1, rx1, rx0, rx0], y=[ry0, ry0, ry1, ry1, ry0], mode="lines", line=dict(color="#f43f5e", width=2.0, dash="dash"), name="Recorte Laje Sup."), row=1, col=1)
        for cr in gr["corrimao"]:
            if cr["kind"] == "barra":
                fig.add_trace(go.Scatter(x=[cr["p_a"][1], cr["p_b"][1]], y=[cr["p_a"][2], cr["p_b"][2]], mode="lines", line=dict(color="#22c55e", width=1.8), showlegend=False), row=1, col=2)
                fig.add_trace(go.Scatter(x=[cr["p_a"][0], cr["p_b"][0]], y=[cr["p_a"][2], cr["p_b"][2]], mode="lines", line=dict(color="#22c55e", width=1.8), showlegend=False), row=1, col=3)

    fig.update_layout(
        plot_bgcolor="#0b1220", paper_bgcolor="#0f172a", font=dict(color="#f8fafc", size=10),
        margin=dict(l=20, r=20, t=42, b=36), height=390,
        legend=dict(orientation="h", yanchor="top", y=-0.12, x=0.0),
    )
    for col_i in (1, 2, 3):
        fig.update_xaxes(gridcolor="#1e293b", zeroline=False, row=1, col=col_i)
        fig.update_yaxes(gridcolor="#1e293b", zeroline=False, scaleanchor=f"x{'' if col_i == 1 else col_i}", scaleratio=1, row=1, col=col_i)
    return fig


def exportar_detalhe_escada_rampa_dxf(item: dict, cfg_global: dict | None = None, eh_rampa: bool = False) -> bytes:
    """Exporta Vista de Topo (Planta), Corte Longitudinal e Elevação Lateral em DXF 1:1 com layers normativas."""
    if ezdxf is None:
        return b""
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    if "DASHED" not in doc.linetypes:
        try:
            doc.linetypes.add("DASHED", pattern=[0.20, 0.12, -0.08], description="Tracejado")
        except Exception:
            pass
    for ly, cor in (
        ("ARQ_ESC_DEGRAUS", 30), ("ARQ_ESC_ESTRUTURA", 7), ("ARQ_ESC_CORRIMAO", 3),
        ("ARQ_ESC_RECORTE_LAJE", 1), ("ARQ_ESC_TEXTOS", 2),
    ):
        if ly not in doc.layers:
            doc.layers.add(ly, color=cor)

    if not eh_rampa:
        e = normalizar_escada(dict(item))
        g = _geometria_completa_escada_local(e)
        rec = calcular_recorte_laje_escada(e, cfg_global)
        bx0, by0, bx1, by1 = g["bounds_local"]
        span_x = max(2.0, bx1 - bx0) + 1.5
        span_y = max(2.0, by1 - by0) + 1.5

        # 1. Planta (Topo) em (0, 0)
        for d in g["degraus"]:
            if d["tipo"] == "box":
                x0, y0, x1, y1, _, _ = d["box"]
                msp.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)], dxfattribs={"layer": "ARQ_ESC_DEGRAUS"})
            else:
                pts = list(d["pts4"]) + [d["pts4"][0]]
                msp.add_lwpolyline(pts, dxfattribs={"layer": "ARQ_ESC_DEGRAUS"})
            msp.add_text(str(d["idx"]), dxfattribs={"layer": "ARQ_ESC_TEXTOS", "height": 0.08, "insert": d["centro"]})
        for pb in g["patamares"]:
            x0, y0, x1, y1, _, _ = pb
            msp.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)], dxfattribs={"layer": "ARQ_ESC_ESTRUTURA"})
        if rec and rec.get("bounds_local"):
            rx0, ry0, rx1, ry1 = rec["bounds_local"]
            att = {"layer": "ARQ_ESC_RECORTE_LAJE"}
            if "DASHED" in doc.linetypes:
                att["linetype"] = "DASHED"
            msp.add_lwpolyline([(rx0, ry0), (rx1, ry0), (rx1, ry1), (rx0, ry1), (rx0, ry0)], dxfattribs=att)
        msp.add_text(f"PLANTA - {e['id']} ({e['tipo']})", dxfattribs={"layer": "ARQ_ESC_TEXTOS", "height": 0.14, "insert": (bx0, by1 + 0.35)})

        # 2. Corte Longitudinal deslocado em X = span_x
        ox_c = span_x - by0
        for d in g["degraus"]:
            if d["tipo"] == "box":
                _, y0, _, y1, z0, z1 = d["box"]
            else:
                ys = [pt[1] for pt in d["pts4"]]; y0, y1, z0, z1 = min(ys), max(ys), d["z0"], d["z1"]
            msp.add_lwpolyline([(ox_c + y0, z0), (ox_c + y1, z0), (ox_c + y1, z1), (ox_c + y0, z1), (ox_c + y0, z0)], dxfattribs={"layer": "ARQ_ESC_DEGRAUS"})
        for cr in g["corrimao"]:
            if cr["kind"] == "barra":
                msp.add_line((ox_c + cr["p_a"][1], cr["p_a"][2]), (ox_c + cr["p_b"][1], cr["p_b"][2]), dxfattribs={"layer": "ARQ_ESC_CORRIMAO"})
        msp.add_text(f"CORTE LONGITUDINAL - {e['id']}", dxfattribs={"layer": "ARQ_ESC_TEXTOS", "height": 0.14, "insert": (span_x, e["z_base"] + e["desnivel_m"] + 1.3)})

        # 3. Elevação Lateral deslocada em X = span_x + span_y
        ox_e = span_x + span_y - bx0
        for d in g["degraus"]:
            if d["tipo"] == "box":
                x0, _, x1, _, z0, z1 = d["box"]
            else:
                xs = [pt[0] for pt in d["pts4"]]; x0, x1, z0, z1 = min(xs), max(xs), d["z0"], d["z1"]
            msp.add_lwpolyline([(ox_e + x0, z0), (ox_e + x1, z0), (ox_e + x1, z1), (ox_e + x0, z1), (ox_e + x0, z0)], dxfattribs={"layer": "ARQ_ESC_DEGRAUS"})
        for cr in g["corrimao"]:
            if cr["kind"] == "barra":
                msp.add_line((ox_e + cr["p_a"][0], cr["p_a"][2]), (ox_e + cr["p_b"][0], cr["p_b"][2]), dxfattribs={"layer": "ARQ_ESC_CORRIMAO"})
        msp.add_text(f"ELEVACAO - {e['id']}", dxfattribs={"layer": "ARQ_ESC_TEXTOS", "height": 0.14, "insert": (span_x + span_y, e["z_base"] + e["desnivel_m"] + 1.3)})
    else:
        r = normalizar_rampa(dict(item))
        gr = _geometria_completa_rampa_local(r)
        bx0, by0, bx1, by1 = gr["bounds_local"]
        span_x = max(2.0, bx1 - bx0) + 1.5
        for ln in gr["lances"]:
            x0, y0, x1, y1, z0a, z1a, z0b, z1b, _ = ln
            msp.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)], dxfattribs={"layer": "ARQ_ESC_ESTRUTURA"})
            msp.add_lwpolyline([(span_x + y0, z0a), (span_x + y1, z0b), (span_x + y1, z1b), (span_x + y0, z1a), (span_x + y0, z0a)], dxfattribs={"layer": "ARQ_ESC_ESTRUTURA"})
        msp.add_text(f"PLANTA & CORTE RAMPA - {r['id']} (i={r['inclinacao_pct']}%)", dxfattribs={"layer": "ARQ_ESC_TEXTOS", "height": 0.14, "insert": (bx0, by1 + 0.35)})

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")
