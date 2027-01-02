import io
import math
import uuid
import ezdxf
import plotly.graph_objects as go
from shapely.geometry import LineString, Point, Polygon, box

from motor_dxf import (
    calcular_analise_telhado,
    consultar_cota_telhado_no_ponto,
    dist_2d,
    normalizar_telhado_dict,
    normalizar_texto,
    preparar_superficies_telhados,
    recortar_segmento_vertical_por_telhados,
)

try:
    import motor_moveis as mmov
except Exception:
    mmov = None

try:
    from motores import motor_gesso_iluminacao as mgl
except Exception:
    mgl = None

try:
    from motores import motor_infra_hvac as mhvac
except Exception:
    mhvac = None

try:
    from motores import motor_lajes as mlaj
except Exception:
    mlaj = None

try:
    from motores import motor_eletrica_nbr5410 as mel
except Exception:
    mel = None

try:
    from motores import motor_eletrica_cargas_circuitos as mcirc
except Exception:
    mcirc = None

try:
    from motores import motor_marmoraria as mmarm
except Exception:
    mmarm = None

try:
    from motores import motor_quantitativos_ifc as mqifc
except Exception:
    mqifc = None

try:
    from motores import motor_hidraulica as mhidro
except Exception:
    mhidro = None

try:
    from motores import motor_clash_mep as mclash
except Exception:
    mclash = None

try:
    from motores import motor_humanizacao as mhum
except Exception:
    mhum = None

try:
    from motores import motor_elementos_especiais as mesp
except Exception:
    mesp = None

try:
    from motores import motor_planta_refletida_teto as mrcp
except Exception:
    mrcp = None

try:
    from motores import motor_cftv as mcftv
except Exception:
    mcftv = None

try:
    from motores import motor_orientacao_eletrica as morient
except Exception:
    morient = None


# ==============================================================================
# UTILITÁRIOS GEOMÉTRICOS 3D (VÉRTICES MÍNIMOS / PRISMAS QUADRILÁTEROS)
# ==============================================================================

def _iterar_poligonos_sh(geom):
    if geom is None or geom.is_empty:
        return
    if geom.geom_type == "Polygon":
        yield geom
    elif geom.geom_type in ("MultiPolygon", "GeometryCollection"):
        for g in geom.geoms:
            yield from _iterar_poligonos_sh(g)


def _prisma_quad_base(p1, p2, p3, p4, z0: float, z1: float):
    if z1 <= z0 + 1e-4:
        return [], []
    verts = [
        (float(p1[0]), float(p1[1]), float(z0)),
        (float(p2[0]), float(p2[1]), float(z0)),
        (float(p3[0]), float(p3[1]), float(z0)),
        (float(p4[0]), float(p4[1]), float(z0)),
        (float(p1[0]), float(p1[1]), float(z1)),
        (float(p2[0]), float(p2[1]), float(z1)),
        (float(p3[0]), float(p3[1]), float(z1)),
        (float(p4[0]), float(p4[1]), float(z1)),
    ]
    quads = [
        (0, 3, 2, 1),
        (4, 5, 6, 7),
        (0, 1, 5, 4),
        (2, 3, 7, 6),
        (1, 2, 6, 5),
        (3, 0, 4, 7),
    ]
    return verts, quads


def _prisma_retangular_inclinado(pa, pb, esp: float, z_bot: float, z_top_a: float, z_top_b: float):
    """Cria prisma 3D de espessura `esp` ao longo de pa->pb com topo inclinado (z_top_a -> z_top_b)."""
    dx, dy = float(pb[0]) - float(pa[0]), float(pb[1]) - float(pa[1])
    L = math.hypot(dx, dy)
    if L < 1e-4 or max(z_top_a, z_top_b) <= z_bot + 1e-4:
        return [], []
    za = max(z_bot + 1e-3, float(z_top_a))
    zb = max(z_bot + 1e-3, float(z_top_b))
    nx, ny = -dy / L * (esp / 2.0), dx / L * (esp / 2.0)
    verts = [
        (pa[0] - nx, pa[1] - ny, z_bot),
        (pb[0] - nx, pb[1] - ny, z_bot),
        (pb[0] + nx, pb[1] + ny, z_bot),
        (pa[0] + nx, pa[1] + ny, z_bot),
        (pa[0] - nx, pa[1] - ny, za),
        (pb[0] - nx, pb[1] - ny, zb),
        (pb[0] + nx, pb[1] + ny, zb),
        (pa[0] + nx, pa[1] + ny, za),
    ]
    quads = [
        (0, 3, 2, 1),
        (4, 5, 6, 7),
        (0, 1, 5, 4),
        (2, 3, 7, 6),
        (1, 2, 6, 5),
        (3, 0, 4, 7),
    ]
    return verts, quads


def _face_vertical_inclinada(pa, pb, z_bot: float, z_top_a: float, z_top_b: float):
    """Cria uma face vertical fina (parede em wireframe/face real) de vértices mínimos."""
    if dist_2d(pa, pb) < 1e-4 or max(z_top_a, z_top_b) <= z_bot + 1e-4:
        return [], []
    za = max(z_bot + 1e-3, float(z_top_a))
    zb = max(z_bot + 1e-3, float(z_top_b))
    verts = [
        (float(pa[0]), float(pa[1]), float(z_bot)),
        (float(pb[0]), float(pb[1]), float(z_bot)),
        (float(pb[0]), float(pb[1]), zb),
        (float(pa[0]), float(pa[1]), za),
    ]
    quads = [(0, 1, 2, 3)]
    return verts, quads


def _prisma_eixo_alinhado(xmin, ymin, xmax, ymax, z0, z1):
    if xmax <= xmin + 1e-4 or ymax <= ymin + 1e-4 or z1 <= z0 + 1e-4:
        return [], []
    return _prisma_quad_base((xmin, ymin), (xmax, ymin), (xmax, ymax), (xmin, ymax), z0, z1)


def _prisma_poligono_2d(poly_pts: list, z0: float, z1: float):
    """Extruda um polígono 2D convexo ou arbitrário (lajes/forro de gesso) em triângulos/quads mínimos."""
    if z1 <= z0 + 1e-4 or len(poly_pts) < 3:
        return [], []
    pts = list(poly_pts)
    if len(pts) >= 4 and dist_2d(pts[0], pts[-1]) < 1e-5:
        pts = pts[:-1]
    n = len(pts)
    if n < 3:
        return [], []

    # Centroide para fan seguro na tampa e base
    cx = sum(p[0] for p in pts) / n
    cy = sum(p[1] for p in pts) / n
    verts = [(float(p[0]), float(p[1]), float(z0)) for p in pts]
    verts += [(float(p[0]), float(p[1]), float(z1)) for p in pts]
    idx_cb = 2 * n
    idx_ct = 2 * n + 1
    verts.append((cx, cy, float(z0)))
    verts.append((cx, cy, float(z1)))

    quads = []
    for i in range(n):
        j = (i + 1) % n
        # Face lateral
        quads.append((i, j, n + j, n + i))
        # Tampa superior e inferior (quad degenerado em triângulo p/ compatibilidade 3DFACE)
        quads.append((idx_ct, n + i, n + j, n + j))
        quads.append((idx_cb, j, i, i))
    return verts, quads


def _malha_para_faces_3d(verts: list, quads: list) -> list[list[tuple[float, float, float]]]:
    faces = []
    if not verts or not quads:
        return faces
    for q in quads:
        pts = [verts[i] for i in q]
        if len(pts) == 4 and pts[2] == pts[3]:
            faces.append(pts[:3])
        else:
            faces.append(pts)
    return faces


# ==============================================================================
# GERADOR DE GEOMETRIA 3D DE MÚLTIPLOS TELHADOS (CIRCUNSCRITOS ÀS POLILINHAS)
# ==============================================================================

def _recortar_e_elevar_agua(poly_ef: Polygon, poly_recorte: Polygon, fn_z) -> list[list[tuple[float, float, float]]]:
    """Recorta o polígono efetivo do telhado pela região da água e gera faces 3D inclinadas."""
    faces = []
    try:
        inter = poly_ef.intersection(poly_recorte)
    except Exception:
        return faces

    for p in _iterar_poligonos_sh(inter):
        if p.area < 1e-3:
            continue
        coords = list(p.exterior.coords)
        if len(coords) >= 4 and dist_2d(coords[0], coords[-1]) < 1e-5:
            coords = coords[:-1]
        if len(coords) == 3:
            faces.append([(x, y, float(fn_z(x, y))) for x, y in coords])
        elif len(coords) == 4:
            faces.append([(x, y, float(fn_z(x, y))) for x, y in coords])
        elif len(coords) > 4:
            rp = p.representative_point()
            c_pt = (rp.x, rp.y, float(fn_z(rp.x, rp.y)))
            for i in range(len(coords)):
                a = coords[i]
                b = coords[(i + 1) % len(coords)]
                faces.append([c_pt, (a[0], a[1], float(fn_z(a[0], a[1]))), (b[0], b[1], float(fn_z(b[0], b[1])))])
    return faces


def _gerar_geometria_um_telhado(tel: dict, z_base_padrao: float) -> dict:
    t = normalizar_telhado_dict(dict(tel), z_topo_laje=z_base_padrao)
    an = calcular_analise_telhado(t, z_topo_laje=z_base_padrao)
    num_ag = t.get("num_aguas", "2 Águas")
    if num_ag == "Sem Telhado" or not t.get("ativo", True):
        return {
            "id": t["id"],
            "nome": t.get("nome", t["id"]),
            "tipo_telha": t.get("tipo_telha", "Telha Colonial"),
            "num_aguas": "Sem Telhado",
            "faces": [],
            "oitoes": [],
            "z_base": float(an["z_base"]),
            "z_cumeeira": float(an["z_base"]),
            "h_cumeeira": 0.0,
            "inclinacao_pct": 0.0,
            "aguas": [],
        }

    bx0, by0, bx1, by1 = an["bounds_ef"]
    poly_ef = an.get("poly_ef")
    if poly_ef is None or poly_ef.is_empty:
        poly_ef = box(bx0, by0, bx1, by1)

    z_base = float(an["z_base"])
    z_cum = float(an["z_cumeeira"])
    rx = float(an["rx"])
    ry = float(an["ry"])
    dir_u = normalizar_texto(t.get("direcao_queda", "Norte / Sul (Cumeeira X)"))

    # Cota Z nas pontas por direção (respeita modo Por Cumeeira e Pontas (Z))
    modo_pontas = t.get("modo_altura") == "Por Cumeeira e Pontas (Z)"
    zp_n = float(t.get("z_ponta_norte", z_base)) if modo_pontas else z_base
    zp_s = float(t.get("z_ponta_sul", z_base)) if modo_pontas else z_base
    zp_l = float(t.get("z_ponta_leste", z_base)) if modo_pontas else z_base
    zp_o = float(t.get("z_ponta_oeste", z_base)) if modo_pontas else z_base

    faces = []
    oitoes = []
    dx_tot = max(0.05, bx1 - bx0)
    dy_tot = max(0.05, by1 - by0)

    if num_ag == "1 Água":
        if "SUL" in dir_u:
            fn_z = lambda x, y: zp_s + (z_cum - zp_s) * max(0.0, min(1.0, (y - by0) / dy_tot))
            faces.extend(_recortar_e_elevar_agua(poly_ef, box(bx0 - 1, by0 - 1, bx1 + 1, by1 + 1), fn_z))
        elif "LESTE" in dir_u:
            fn_z = lambda x, y: zp_l + (z_cum - zp_l) * max(0.0, min(1.0, (bx1 - x) / dx_tot))
            faces.extend(_recortar_e_elevar_agua(poly_ef, box(bx0 - 1, by0 - 1, bx1 + 1, by1 + 1), fn_z))
        elif "OESTE" in dir_u:
            fn_z = lambda x, y: zp_o + (z_cum - zp_o) * max(0.0, min(1.0, (x - bx0) / dx_tot))
            faces.extend(_recortar_e_elevar_agua(poly_ef, box(bx0 - 1, by0 - 1, bx1 + 1, by1 + 1), fn_z))
        else:  # Norte (+Y)
            fn_z = lambda x, y: zp_n + (z_cum - zp_n) * max(0.0, min(1.0, (by1 - y) / dy_tot))
            faces.extend(_recortar_e_elevar_agua(poly_ef, box(bx0 - 1, by0 - 1, bx1 + 1, by1 + 1), fn_z))

        # Fechamento perimetral (oitões) até z_base
        coords_p = list(poly_ef.exterior.coords)
        for i in range(len(coords_p) - 1):
            a, b = coords_p[i], coords_p[i + 1]
            za, zb = fn_z(a[0], a[1]), fn_z(b[0], b[1])
            z_b_min = min(z_base, za, zb)
            if max(za, zb) > z_b_min + 0.01:
                oitoes.append([(a[0], a[1], z_b_min), (b[0], b[1], z_b_min), (b[0], b[1], zb), (a[0], a[1], za)])

    elif num_ag == "2 Águas":
        cumeeira_em_y = ("LESTE" in dir_u) or ("OESTE" in dir_u) or ("CUMEEIRA Y" in dir_u)
        if cumeeira_em_y:
            span_o = max(0.05, rx - bx0)
            span_l = max(0.05, bx1 - rx)
            fn_o = lambda x, y: zp_o + (z_cum - zp_o) * max(0.0, min(1.0, (x - bx0) / span_o))
            fn_l = lambda x, y: zp_l + (z_cum - zp_l) * max(0.0, min(1.0, (bx1 - x) / span_l))
            faces.extend(_recortar_e_elevar_agua(poly_ef, box(bx0 - 1, by0 - 1, rx, by1 + 1), fn_o))
            faces.extend(_recortar_e_elevar_agua(poly_ef, box(rx, by0 - 1, bx1 + 1, by1 + 1), fn_l))
            # Oitões Sul e Norte
            oitoes.append([(bx0, by0, zp_o), (bx1, by0, zp_l), (rx, by0, z_cum)])
            oitoes.append([(bx0, by1, zp_o), (rx, by1, z_cum), (bx1, by1, zp_l)])
        else:
            span_s = max(0.05, ry - by0)
            span_n = max(0.05, by1 - ry)
            fn_s = lambda x, y: zp_s + (z_cum - zp_s) * max(0.0, min(1.0, (y - by0) / span_s))
            fn_n = lambda x, y: zp_n + (z_cum - zp_n) * max(0.0, min(1.0, (by1 - y) / span_n))
            faces.extend(_recortar_e_elevar_agua(poly_ef, box(bx0 - 1, by0 - 1, bx1 + 1, ry), fn_s))
            faces.extend(_recortar_e_elevar_agua(poly_ef, box(bx0 - 1, ry, bx1 + 1, by1 + 1), fn_n))
            # Oitões Oeste e Leste
            oitoes.append([(bx0, by0, zp_s), (bx0, by1, zp_n), (bx0, ry, z_cum)])
            oitoes.append([(bx1, by0, zp_s), (bx1, ry, z_cum), (bx1, by1, zp_n)])

    else:  # 4 Águas
        comp_c = float(t.get("comp_cumeeira", 0.0))
        if comp_c <= 0.02 and not bool(t.get("usar_cumeeira_xy", False)):
            comp_c = max(0.0, abs(dx_tot - dy_tot))
        eixo_x = dx_tot >= dy_tot
        half_c = min(0.45 * (dx_tot if eixo_x else dy_tot), 0.5 * comp_c)

        if eixo_x:
            c1 = (max(bx0 + 0.05, rx - half_c), ry)
            c2 = (min(bx1 - 0.05, rx + half_c), ry)
            p_s = Polygon([(bx0, by0), (bx1, by0), c2, c1])
            p_n = Polygon([(bx1, by1), (bx0, by1), c1, c2])
            p_o = Polygon([(bx0, by0), c1, (bx0, by1)])
            p_l = Polygon([(bx1, by0), (bx1, by1), c2])
            span_s = max(0.05, ry - by0)
            span_n = max(0.05, by1 - ry)
            span_o = max(0.05, c1[0] - bx0)
            span_l = max(0.05, bx1 - c2[0])
            fn_s = lambda x, y: zp_s + (z_cum - zp_s) * max(0.0, min(1.0, (y - by0) / span_s))
            fn_n = lambda x, y: zp_n + (z_cum - zp_n) * max(0.0, min(1.0, (by1 - y) / span_n))
            fn_o = lambda x, y: zp_o + (z_cum - zp_o) * max(0.0, min(1.0, (x - bx0) / span_o))
            fn_l = lambda x, y: zp_l + (z_cum - zp_l) * max(0.0, min(1.0, (bx1 - x) / span_l))
        else:
            c1 = (rx, max(by0 + 0.05, ry - half_c))
            c2 = (rx, min(by1 - 0.05, ry + half_c))
            p_o = Polygon([(bx0, by0), c1, c2, (bx0, by1)])
            p_l = Polygon([(bx1, by0), (bx1, by1), c2, c1])
            p_s = Polygon([(bx0, by0), (bx1, by0), c1])
            p_n = Polygon([(bx1, by1), (bx0, by1), c2])
            span_o = max(0.05, rx - bx0)
            span_l = max(0.05, bx1 - rx)
            span_s = max(0.05, c1[1] - by0)
            span_n = max(0.05, by1 - c2[1])
            fn_o = lambda x, y: zp_o + (z_cum - zp_o) * max(0.0, min(1.0, (x - bx0) / span_o))
            fn_l = lambda x, y: zp_l + (z_cum - zp_l) * max(0.0, min(1.0, (bx1 - x) / span_l))
            fn_s = lambda x, y: zp_s + (z_cum - zp_s) * max(0.0, min(1.0, (y - by0) / span_s))
            fn_n = lambda x, y: zp_n + (z_cum - zp_n) * max(0.0, min(1.0, (by1 - y) / span_n))

        for reg, fn in ((p_s, fn_s), (p_n, fn_n), (p_o, fn_o), (p_l, fn_l)):
            faces.extend(_recortar_e_elevar_agua(poly_ef, reg, fn))

    return {
        "id": t["id"],
        "nome": t.get("nome", t["id"]),
        "tipo_telha": t.get("tipo_telha", "Telha Colonial"),
        "num_aguas": num_ag,
        "faces": faces,
        "oitoes": oitoes,
        "z_base": round(z_base, 4),
        "z_cumeeira": round(z_cum, 4),
        "h_cumeeira": round(max(0.0, z_cum - z_base), 4),
        "inclinacao_pct": round(float(an.get("inclinacao_efetiva_pct", 0.0)), 2),
        "aguas": an.get("aguas", []),
    }


def gerar_geometria_telhados(dados: dict, cfg_global: dict, z_base_padrao: float = 3.02) -> dict:
    """Gera a geometria 3D de todos os telhados ativos (por polilinhas ou fallback global)."""
    telhados_in = [t for t in dados.get("telhados", []) if t.get("ativo", True) and t.get("num_aguas") != "Sem Telhado"]

    if not telhados_in:
        tcfg = cfg_global.get("telhado", {})
        tg = str(tcfg.get("tipo_geometria", "Sem Telhado"))
        if tg != "Sem Telhado" and dados.get("bounds_gerais"):
            bx0, by0, bx1, by1 = dados["bounds_gerais"]
            num_a = "1 Água" if "1" in tg else ("4 Águas" if "4" in tg else "2 Águas")
            dir_q = tcfg.get("direcao_queda", "Leste / Oeste (Cumeeira Y)" if "Y" in tg else "Norte / Sul (Cumeeira X)")
            telhados_in = [
                {
                    "id": "TEL_GLOBAL",
                    "nome": "Telhado Geral",
                    "ativo": True,
                    "poligono": [(bx0, by0), (bx1, by0), (bx1, by1), (bx0, by1), (bx0, by0)],
                    "bounds": [bx0, by0, bx1, by1],
                    "tipo_telha": tcfg.get("tipo_telha", "Telha Colonial"),
                    "num_aguas": num_a,
                    "direcao_queda": dir_q,
                    "modo_altura": tcfg.get("modo_altura", "Por Inclinação (%)"),
                    "inclinacao_pct": float(tcfg.get("inclinacao_pct", 30.0)),
                    "altura_cumeeira": float(tcfg.get("altura_cumeeira", 1.20)),
                    "beiral": float(tcfg.get("beiral", 0.0)),
                    "z_base": float(z_base_padrao),
                }
            ]

    lista_res = []
    todas_faces = []
    todos_oitoes = []
    for tel in telhados_in:
        r = _gerar_geometria_um_telhado(tel, z_base_padrao=z_base_padrao)
        if r["faces"]:
            lista_res.append(r)
            todas_faces.extend(r["faces"])
            todos_oitoes.extend(r["oitoes"])

    if lista_res:
        z_b_min = min(r["z_base"] for r in lista_res)
        z_c_max = max(r["z_cumeeira"] for r in lista_res)
        return {
            "lista": lista_res,
            "faces": todas_faces,
            "oitoes": todos_oitoes,
            "z_base": round(z_b_min, 4),
            "z_cumeeira": round(z_c_max, 4),
            "h_cumeeira": round(max(0.0, z_c_max - z_b_min), 4),
            "tipo_telha": lista_res[0]["tipo_telha"],
            "tipo_geometria": lista_res[0]["num_aguas"],
        }

    return {
        "lista": [],
        "faces": [],
        "oitoes": [],
        "z_base": round(float(z_base_padrao), 4),
        "z_cumeeira": round(float(z_base_padrao), 4),
        "h_cumeeira": 0.0,
        "tipo_telha": cfg_global.get("telhado", {}).get("tipo_telha", "Telha Colonial"),
        "tipo_geometria": "Sem Telhado",
    }


# ==============================================================================
# CONSTRUTOR PRINCIPAL DO MODELO 3D (PAREDES, ESQUADRIAS, MÓVEIS, GESSO, LUZ, AC)
# ==============================================================================

def construir_modelo_3d(dados: dict, cfg_global: dict) -> dict:
    z_piso_base = float(cfg_global.get("nivel_piso_base", 0.0))
    tem_laje_piso = bool(cfg_global.get("tem_laje_piso", True))
    esp_laje_piso = float(cfg_global.get("espessura_laje_piso", 0.12))
    z_laje_sup = float(cfg_global.get("nivel_laje_sup", 2.90))
    tem_laje_sup = bool(cfg_global.get("tem_laje_sup", True))
    esp_laje_sup = float(cfg_global.get("espessura_laje_sup", 0.12))
    z_topo_laje = z_laje_sup + (esp_laje_sup if tem_laje_sup else 0.0)

    amb_por_nome = {a["nome"]: a for a in dados.get("ambientes", [])}

    malhas = {
        "paredes": [],
        "vergas": [],
        "portas": [],
        "soleiras": [],
        "alizares": [],
        "janelas": [],
        "pilares": [],
        "vigas": [],
        "laje_piso": [],
        "laje_sup": [],
        "gesso": [],
        "eletrica": [],
        "moveis": [],
        "bancadas": [],
        "moveis_internos": [],
        "humanizacao": [],
        "escadas": [],
        "rampas": [],
        "piscinas": [],
        "piscina_agua": [],
        "terreno_platos": [],
        "gesso_complexo": [],
        "led_indireto": [],
        "iluminacao": [],
        "iluminacao_desligada": [],
        "trilhos_magneticos": [],
        "hvac": [],
        "quadros_eletricos": [],
        "marmoraria": [],
        "hidro_equipamentos": [],
        "hidro_pontos": [],
        "cftv": [],
        "telhado": [],
        "telhado_oitoes": [],
    }
    contornos_base = []
    quadros_portas = []
    quadros_janelas = []

    superficies_tel = preparar_superficies_telhados(dados, cfg_global, z_topo_laje=z_topo_laje)

    def _add_prisma_recortado(chave_malha: str, pa, pb, z_bot: float, z_top: float, esp_orientada: float | None = None):
        for sa, sb, zb, zta, ztb in recortar_segmento_vertical_por_telhados(pa, pb, z_bot, z_top, superficies_tel):
            if esp_orientada is not None:
                v, q = _prisma_retangular_inclinado(sa, sb, esp_orientada, zb, zta, ztb)
            else:
                v, q = _face_vertical_inclinada(sa, sb, zb, zta, ztb)
            if v and q:
                malhas[chave_malha].append((v, q))

    # 1. Faces reais das paredes (recortadas automaticamente pelos telhados)
    for w in dados.get("paredes", []):
        pa = (float(w["x1"]), float(w["y1"]))
        pb = (float(w["x2"]), float(w["y2"]))
        if dist_2d(pa, pb) < 0.02:
            continue
        contornos_base.append((pa, pb, z_piso_base))
        _add_prisma_recortado("paredes", pa, pb, z_piso_base, z_laje_sup, esp_orientada=None)

    # 2. Portas, Janelas, Fechamentos de Peitoril/Bandeira e Vergas/Contravergas
    for esq in dados.get("esquadrias", []):
        if not esq.get("ativa", True):
            continue
        p1 = tuple(esq.get("p1_vao", [esq["cx"] - 0.4, esq["cy"]]))
        p2 = tuple(esq.get("p2_vao", [esq["cx"] + 0.4, esq["cy"]]))
        L_vao = dist_2d(p1, p2)
        if L_vao < 0.08:
            continue

        amb = amb_por_nome.get(esq.get("ambiente", ""), {})
        z_ref = float(amb.get("nivel_piso", z_piso_base))
        eh_porta = esq.get("tipo") == "Porta"
        sol = float(esq.get("soleira", 0.02)) if eh_porta else 0.0
        peit = float(esq.get("peitoril", 0.0)) if not eh_porta else 0.0
        alt = float(esq.get("altura", 2.10 if eh_porta else 1.20))
        alt_vg = float(esq.get("alt_verga", 0.10))
        ext_vg = float(esq.get("ext_verga", 0.30))
        esp_w = max(0.08, float(esq.get("espessura", 0.15)))

        z_inf = z_ref + (sol if eh_porta else peit)
        zt_m = consultar_cota_telhado_no_ponto(0.5 * (p1[0] + p2[0]), 0.5 * (p1[1] + p2[1]), superficies_tel)
        z_lim = min(z_laje_sup, zt_m) if zt_m is not None else z_laje_sup
        z_sup = min(z_lim, z_inf + alt)
        if z_sup <= z_inf + 0.05:
            continue

        # Soleira da porta
        if eh_porta and sol > 0.002:
            v_s, q_s = _prisma_retangular_inclinado(p1, p2, esp_w + 0.01, z_ref, z_inf, z_inf)
            if v_s:
                malhas["soleiras"].append((v_s, q_s))

        # Fechamento de alvenaria abaixo da janela (peitoril)
        if (not eh_porta) and z_inf > z_piso_base + 0.02:
            z_bcv = max(z_piso_base, z_inf - alt_vg) if (peit >= 0.15 and alt_vg > 0.005) else z_inf
            if z_bcv > z_piso_base + 0.01:
                _add_prisma_recortado("paredes", p1, p2, z_piso_base, z_bcv, esp_orientada=esp_w)
            if z_inf > z_bcv + 0.005:
                dx_e, dy_e = (p2[0] - p1[0]) / L_vao, (p2[1] - p1[1]) / L_vao
                p1_cv = (p1[0] - dx_e * ext_vg, p1[1] - dy_e * ext_vg)
                p2_cv = (p2[0] + dx_e * ext_vg, p2[1] + dy_e * ext_vg)
                _add_prisma_recortado("vergas", p1_cv, p2_cv, z_bcv, z_inf, esp_orientada=esp_w)

        # Verga + Bandeira de alvenaria acima da esquadria
        if z_sup < z_lim - 0.01:
            z_tvg = min(z_lim, z_sup + alt_vg) if alt_vg > 0.005 else z_sup
            if z_tvg > z_sup + 0.005:
                dx_e, dy_e = (p2[0] - p1[0]) / L_vao, (p2[1] - p1[1]) / L_vao
                p1_vg = (p1[0] - dx_e * ext_vg, p1[1] - dy_e * ext_vg)
                p2_vg = (p2[0] + dx_e * ext_vg, p2[1] + dy_e * ext_vg)
                _add_prisma_recortado("vergas", p1_vg, p2_vg, z_sup, z_tvg, esp_orientada=esp_w)
            if z_lim > z_tvg + 0.01:
                _add_prisma_recortado("paredes", p1, p2, z_tvg, z_laje_sup, esp_orientada=esp_w)

        # Folha 3D fina (p/ DXF 3D e IFC4)
        v_f, q_f = _prisma_retangular_inclinado(p1, p2, 0.04, z_inf, z_sup, z_sup)
        if v_f:
            malhas["portas" if eh_porta else "janelas"].append((v_f, q_f))

        # Alizares / Guarnições 3D (Interno voltado ao ambiente + Externo na face oposta)
        # Evita sobreposição se a esquadria já foi importada e está ativa na Humanização 3D!
        ja_em_hum = any(
            h.get("ativo", True) and str(h.get("origem_esq_id") or "").upper() == str(esq.get("id", "")).upper()
            for h in dados.get("humanizacao", [])
        )
        if not ja_em_hum:
            ai_w = max(0.0, float(esq.get("alizar_int_larg", 0.07 if eh_porta else 0.05)))
            ai_e = max(0.0, float(esq.get("alizar_int_esp", 0.015)))
            ae_w = max(0.0, float(esq.get("alizar_ext_larg", 0.07 if eh_porta else 0.05)))
            ae_e = max(0.0, float(esq.get("alizar_ext_esp", 0.015)))
            ux_e, uy_e = (p2[0] - p1[0]) / L_vao, (p2[1] - p1[1]) / L_vao
            nx_e, ny_e = -uy_e, ux_e
            mx_e, my_e = 0.5 * (p1[0] + p2[0]), 0.5 * (p1[1] + p2[1])
            side_int = 1.0
            if amb and "cx" in amb and "cy" in amb:
                dot_a = (float(amb["cx"]) - mx_e) * nx_e + (float(amb["cy"]) - my_e) * ny_e
                side_int = 1.0 if dot_a >= 0.0 else -1.0

            for al_w, al_e, sgn in ((ai_w, ai_e, side_int), (ae_w, ae_e, -side_int)):
                if al_w <= 0.002 or al_e <= 0.001:
                    continue
                off_c = sgn * (esp_w / 2.0 + al_e / 2.0)
                ov = min(0.015, al_w * 0.4)
                z_ba = z_inf if eh_porta else max(z_piso_base, z_inf - al_w)
                z_ta = min(z_lim, z_sup + al_w)
                # Montante esquerdo
                pa_l = (p1[0] - ux_e * al_w + nx_e * off_c, p1[1] - uy_e * al_w + ny_e * off_c)
                pb_l = (p1[0] + ux_e * ov + nx_e * off_c, p1[1] + uy_e * ov + ny_e * off_c)
                vl, ql = _prisma_retangular_inclinado(pa_l, pb_l, al_e, z_ba, z_ta, z_ta)
                if vl:
                    malhas["alizares"].append((vl, ql))
                # Montante direito
                pa_r = (p2[0] - ux_e * ov + nx_e * off_c, p2[1] - uy_e * ov + ny_e * off_c)
                pb_r = (p2[0] + ux_e * al_w + nx_e * off_c, p2[1] + uy_e * al_w + ny_e * off_c)
                vr, qr = _prisma_retangular_inclinado(pa_r, pb_r, al_e, z_ba, z_ta, z_ta)
                if vr:
                    malhas["alizares"].append((vr, qr))
                # Cabeceira superior
                pa_t = (p1[0] + ux_e * ov + nx_e * off_c, p1[1] + uy_e * ov + ny_e * off_c)
                pb_t = (p2[0] - ux_e * ov + nx_e * off_c, p2[1] - uy_e * ov + ny_e * off_c)
                vt_a, qt_a = _prisma_retangular_inclinado(pa_t, pb_t, al_e, max(z_inf, z_sup - ov), z_ta, z_ta)
                if vt_a:
                    malhas["alizares"].append((vt_a, qt_a))
                # Guarnição inferior em janelas
                if not eh_porta:
                    vb_a, qb_a = _prisma_retangular_inclinado(pa_t, pb_t, al_e, z_ba, min(z_sup, z_inf + ov), min(z_sup, z_inf + ov))
                    if vb_a:
                        malhas["alizares"].append((vb_a, qb_a))

        tip_txt = esq.get("tipologia") or ""
        mat_txt = esq.get("material") or ""
        sub_tip = f"<br>{tip_txt} • {mat_txt}" if tip_txt else ""
        item_quadro = {
            "id": esq["id"],
            "p1": p1,
            "p2": p2,
            "z0": round(z_inf, 4),
            "z1": round(z_sup, 4),
            "info": (
                f"<b>{'🚪' if eh_porta else '🪟'} {esq['id']} ({esq['tipo']})</b><br>"
                f"Ambiente: {esq.get('ambiente') or '(Sem ambiente)'}<br>"
                f"Larg: {float(esq['largura']):.2f}m | Alt: {alt:.2f}m | "
                f"{'Soleira' if eh_porta else 'Peitoril'}: {(sol if eh_porta else peit):.2f}m"
                f"{sub_tip}<br><i>Clique na linha para editar</i>"
            ),
        }
        if eh_porta:
            quadros_portas.append(item_quadro)
        else:
            quadros_janelas.append(item_quadro)

    # 3. Pilares estruturais (cortados automaticamente pelo telhado)
    for pil in dados.get("pilares", []):
        cx_p, cy_p = float(pil["cx"]), float(pil["cy"])
        bx_p, by_p = float(pil.get("bx", 0.20)), float(pil.get("by", 0.20))
        zt_p = consultar_cota_telhado_no_ponto(cx_p, cy_p, superficies_tel)
        z_top_p = min(z_laje_sup, zt_p) if zt_p is not None else z_laje_sup
        v_p, q_p = _prisma_eixo_alinhado(cx_p - bx_p / 2.0, cy_p - by_p / 2.0, cx_p + bx_p / 2.0, cy_p + by_p / 2.0, z_piso_base, z_top_p)
        if v_p:
            malhas["pilares"].append((v_p, q_p))

    # 4. Vigas estruturais
    for vg in dados.get("vigas", []):
        pa = (float(vg["x1"]), float(vg["y1"]))
        pb = (float(vg["x2"]), float(vg["y2"]))
        z0_v = z_piso_base + float(vg.get("altura_fundo_piso", 2.50))
        z1_v = z0_v + float(vg.get("altura", 0.40))
        v_v, q_v = _prisma_retangular_inclinado(pa, pb, float(vg.get("largura", 0.15)), z0_v, z1_v, z1_v)
        if v_v:
            malhas["vigas"].append((v_v, q_v))

    # 5. Lajes de Piso e Superior (opcionais e restritas às layers reais quando mapeadas)
    if mlaj is not None:
        lajes_piso_at = mlaj.obter_poligonos_laje_ativos(dados, cfg_global, tipo="piso")
        lajes_sup_at = mlaj.obter_poligonos_laje_ativos(dados, cfg_global, tipo="sup")
        if lajes_piso_at:
            malhas["laje_piso"].extend(mlaj.gerar_malhas_3d_laje(lajes_piso_at, z_piso_base - esp_laje_piso, z_piso_base))
        if lajes_sup_at:
            malhas["laje_sup"].extend(mlaj.gerar_malhas_3d_laje(lajes_sup_at, z_laje_sup, z_laje_sup + esp_laje_sup))
    else:
        bminx, bminy, bmaxx, bmaxy = dados.get("bounds_gerais", [0.0, 0.0, 8.0, 6.0])
        if tem_laje_piso:
            v_lp, q_lp = _prisma_eixo_alinhado(bminx - 0.15, bminy - 0.15, bmaxx + 0.15, bmaxy + 0.15, z_piso_base - esp_laje_piso, z_piso_base)
            if v_lp:
                malhas["laje_piso"].append((v_lp, q_lp))
        if tem_laje_sup:
            v_ls, q_ls = _prisma_eixo_alinhado(bminx - 0.15, bminy - 0.15, bmaxx + 0.15, bmaxy + 0.15, z_laje_sup, z_laje_sup + esp_laje_sup)
            if v_ls:
                malhas["laje_sup"].append((v_ls, q_ls))

    # 6. Ambientes (forros de gesso 1,5cm + rótulos clicáveis)
    rotulos_ambientes = []
    for amb in dados.get("ambientes", []):
        z_p = float(amb.get("nivel_piso", z_piso_base))
        tem_g = bool(amb.get("tem_gesso", True))
        alt_g = float(amb.get("altura_gesso", 2.70))
        esp_g = float(amb.get("espessura_gesso", 0.015))
        if tem_g:
            poly_a = amb.get("poligono")
            if poly_a and len(poly_a) >= 4:
                vg, qg = _prisma_poligono_2d(poly_a, z_p + alt_g, z_p + alt_g + esp_g)
            else:
                bx0, by0, bx1, by1 = amb["bounds"]
                vg, qg = _prisma_eixo_alinhado(bx0, by0, bx1, by1, z_p + alt_g, z_p + alt_g + esp_g)
            if vg:
                malhas["gesso"].append((vg, qg))

        txt_g = f"Forro Gesso: {alt_g:.2f}m" if tem_g else "Sem forro de gesso"
        rotulos_ambientes.append(
            {
                "id": amb["id"],
                "nome": amb["nome"],
                "x": float(amb["cx"]),
                "y": float(amb["cy"]),
                "z": round(z_p + 0.12, 4),
                "info": (
                    f"<b>{amb['nome']} ({float(amb.get('area', 0.0)):.2f} m²)</b><br>"
                    f"Piso: {z_p:+.2f}m | {txt_g}<br>"
                    f"<i>Clique para renomear/editar ambiente</i>"
                ),
            }
        )

    # Auto-orienta caixas 4x2/4x4 e quadros de luz para ficarem com a frente voltada ao ambiente
    if morient is not None:
        try:
            morient.orientar_eletrica_e_quadros_para_ambiente(dados, forcar=False)
        except Exception:
            pass

    def _prisma_orientado_frente(cx_o: float, cy_o: float, rot_deg: float, hw_x: float, y_tras: float, y_frente: float, z0_o: float, z1_o: float):
        rad_o = math.radians(float(rot_deg) % 360.0)
        co, so = math.cos(rad_o), math.sin(rad_o)
        pts_o = [
            (cx_o + ux * co - uy * so, cy_o + ux * so + uy * co)
            for ux, uy in [(-hw_x, y_tras), (hw_x, y_tras), (hw_x, y_frente), (-hw_x, y_frente)]
        ]
        return _prisma_quad_base(pts_o[0], pts_o[1], pts_o[2], pts_o[3], z0_o, z1_o)

    # 7. Pontos elétricos (caixas 4x2 / 4x4 com frente + espelho voltados para o ambiente!)
    pontos_eletrica = []
    for el in dados.get("eletrica", []):
        if not el.get("ativa", True):
            continue
        amb = amb_por_nome.get(el.get("ambiente", ""), {})
        z_ref = float(amb.get("nivel_piso", z_piso_base))
        alt_m = float(el.get("altura_m", 0.30))
        zc = z_ref + alt_m
        caixa = el.get("caixa", "4x2")
        funcao = el.get("funcao", "Tomada Simples")
        hw_e = 0.06 if caixa == "4x4" else 0.0375
        rot_el = float(el.get("rotacao_graus", 0.0)) % 360.0
        ex_c, ey_c = float(el["x"]), float(el["y"])
        # Caixa embutida + face frontal avançando para dentro do ambiente (+uy)
        ve, qe = _prisma_orientado_frente(ex_c, ey_c, rot_el, hw_e, -0.015, 0.028, zc - 0.06, zc + 0.06)
        if ve:
            malhas["eletrica"].append((ve, qe))
        # Espelho frontal sutil indicando claramente a frente voltada ao ambiente
        vf, qf = _prisma_orientado_frente(ex_c, ey_c, rot_el, hw_e + 0.008, 0.028, 0.037, zc - 0.066, zc + 0.066)
        if vf:
            malhas["eletrica"].append((vf, qf))
        eh_sem_carga_el = bool(mcirc is not None and mcirc.eh_ponto_sem_carga(el))
        eh_sem_q_el = bool(mcirc is not None and mcirc.eh_ponto_sem_quadro(el))
        if eh_sem_carga_el:
            bloco_carga_hov = (
                f"<br>Quadro: {'Sem ligação com Quadro de Luz' if eh_sem_q_el else (el.get('quadro_id') or 'Sem ligação com Quadro de Luz')}"
                + "<br>Carga / Tensão: Sem carga elétrica / Sem tensão (Passagem / Telecom)<br>"
            )
        else:
            bloco_carga_hov = (
                (f"<br>Tomadas: {mel.resumir_tomadas_caixa(funcao, el.get('qtd_tomadas_20a', 0), el.get('qtd_tomadas_220v', 0))}" if (mel is not None and mel.obter_contagem_modulos_caixa(funcao)[0] > 0) else "")
                + (
                    f"<br>Comanda: {' + '.join([x for x in [str(el.get('comando_iluminacao') or '').strip(), 'Exaustor de Banheiro' if el.get('comanda_exaustor') else ''] if x and x != 'Nenhuma / Não definida'])}"
                    if (str(el.get("comando_iluminacao") or "").strip() not in ("", "Nenhuma / Não definida") or el.get("comanda_exaustor"))
                    else ""
                )
                + f"<br>Quadro: {el.get('quadro_id') or 'QDG'} | Circuito: {el.get('circuito') or '-'}<br>"
                + f"Carga: {el.get('equipamento') or 'TUG'} ({float(el.get('potencia_w', 100)):.0f}W / {int(el.get('tensao_v', 127))}V)<br>"
            )
        pontos_eletrica.append(
            {
                "id": el["id"],
                "x": float(el["x"]),
                "y": float(el["y"]),
                "z": round(zc, 4),
                "altura_m": round(alt_m, 3),
                "caixa": caixa,
                "funcao": funcao,
                "ambiente": el.get("ambiente", ""),
                "info": (
                    f"<b>{'📡' if eh_sem_carga_el else '⚡'} {el['id']} ({caixa})</b><br>"
                    f"Função: {funcao}"
                    + bloco_carga_hov
                    + f"Ambiente: {el.get('ambiente') or '(Sem ambiente)'} | H: {alt_m:.2f}m"
                    + (f"<br>📝 Apoio/Obs: {str(el.get('obs')).strip()}" if str(el.get("obs") or "").strip() else "")
                    + "<br><i>Clique na caixa para editar função, quadro, apoio/obs e carga</i>"
                ),
            }
        )

    # 8. Móveis paramétricos (motor_moveis.py)
    pontos_moveis = []
    if mmov is not None and dados.get("moveis"):
        mov_3d = mmov.gerar_malhas_3d_moveis(dados.get("moveis", []))
        malhas["moveis"] = mov_3d["malhas"].get("moveis", [])
        malhas["bancadas"] = mov_3d["malhas"].get("bancadas", [])
        malhas["moveis_internos"] = mov_3d["malhas"].get("moveis_internos", [])
        pontos_moveis = mov_3d.get("pontos_moveis", [])

    # 8c. Escadas (Blondel), Rampas (NBR 9050), Piscinas & Platôs de Terreno
    if mesp is not None and (dados.get("escadas") or dados.get("rampas") or dados.get("piscinas") or dados.get("terreno_platos")):
        try:
            esp_3d = mesp.gerar_malhas_3d_elementos_especiais(dados, cfg_global)
            for ch_e in ("escadas", "rampas", "piscinas", "piscina_agua", "terreno_platos"):
                malhas[ch_e] = esp_3d.get(ch_e, [])
        except Exception:
            pass

    # 8b. Humanização Paramétrica 2D/3D (camas, sofás, mesas, cadeiras, eletros, plantas)
    humanizacao_3d = []
    pontos_humanizacao = []
    if mhum is not None and dados.get("humanizacao"):
        try:
            hum_res = mhum.gerar_malhas_3d_humanizacao(dados, cfg_global)
            malhas["humanizacao"] = hum_res.get("malhas", [])
            humanizacao_3d = hum_res.get("humanizacao_3d", [])
            pontos_humanizacao = hum_res.get("pontos_humanizacao", [])
        except Exception:
            pass

    # 9. Gesso complexo + Iluminação LED/Spots/Plafons (ON emissivo vs OFF apagado vs Trilhos Magnéticos)
    pontos_iluminacao = []
    if mrcp is not None and dados.get("iluminacao") and hasattr(mrcp, "sincronizar_luminarias_de_trilhos"):
        try:
            mrcp.sincronizar_luminarias_de_trilhos(dados)
        except Exception:
            pass

    trilhos_st_3d = (
        mrcp.obter_mapa_estado_trilhos(dados)
        if (mrcp is not None and hasattr(mrcp, "obter_mapa_estado_trilhos"))
        else {}
    )

    def _ilum_eh_trilho_3d(x: dict) -> bool:
        if mrcp is not None and hasattr(mrcp, "eh_trilho_magnetico"):
            return mrcp.eh_trilho_magnetico(x)
        return str(x.get("subtipo") or "") == "trilho_magnetico"

    def _ilum_esta_ligada_3d(x: dict) -> bool:
        if mrcp is not None and hasattr(mrcp, "esta_luminaria_ligada"):
            return mrcp.esta_luminaria_ligada(x, trilhos_st_3d)
        return bool(x.get("ativo", True)) and bool(x.get("ligada", True)) and not _ilum_eh_trilho_3d(x)

    ilums_todas_3d = [x for x in (dados.get("iluminacao") or []) if isinstance(x, dict) and x.get("ativo", True)]
    ilums_ligadas_3d = [x for x in ilums_todas_3d if _ilum_esta_ligada_3d(x)]
    ilums_desligadas_3d = [x for x in ilums_todas_3d if (not _ilum_eh_trilho_3d(x)) and (not _ilum_esta_ligada_3d(x))]
    gesso_ids_off_3d = {
        str(x.get("origem_gesso_id") or "").strip()
        for x in ilums_desligadas_3d
        if str(x.get("origem_gesso_id") or "").strip()
    }

    if mgl is not None and (dados.get("gesso_complexo") or ilums_todas_3d):
        try:
            gesso_para_mgl = [
                ({**gs, "tem_led_indireto": False} if (isinstance(gs, dict) and str(gs.get("id") or "").strip() in gesso_ids_off_3d) else gs)
                for gs in (dados.get("gesso_complexo") or [])
            ]
            ilum_on_mgl = [
                x for x in ilums_ligadas_3d
                if not (x.get("linear") and x.get("pontos_path") and len(x.get("pontos_path") or []) >= 2)
            ]
            dados_mgl_on = {**dados, "gesso_complexo": gesso_para_mgl, "iluminacao": ilum_on_mgl}
            gl_3d = mgl.gerar_malhas_3d_gesso_luz(dados_mgl_on, cfg_global)
            malhas["gesso_complexo"] = gl_3d["malhas"].get("gesso_complexo", [])
            malhas["led_indireto"] = gl_3d["malhas"].get("led_indireto", [])
            malhas["iluminacao"] = gl_3d["malhas"].get("iluminacao", [])
            pontos_iluminacao = list(gl_3d.get("pontos_iluminacao", []))

            ilum_off_mgl = [
                x for x in ilums_desligadas_3d
                if not (x.get("linear") and x.get("pontos_path") and len(x.get("pontos_path") or []) >= 2)
            ]
            if ilum_off_mgl:
                gl_3d_off = mgl.gerar_malhas_3d_gesso_luz({**dados, "gesso_complexo": [], "iluminacao": ilum_off_mgl}, cfg_global)
                malhas["iluminacao_desligada"].extend(gl_3d_off["malhas"].get("iluminacao", []))
                pontos_iluminacao.extend(gl_3d_off.get("pontos_iluminacao", []))

            obs_ilu_map = {str(x.get("id", "")): str(x.get("obs") or "").strip() for x in ilums_todas_3d}
            lig_ilu_map = {str(x.get("id", "")): _ilum_esta_ligada_3d(x) for x in ilums_todas_3d}
            for _pi in pontos_iluminacao:
                _pid = str(_pi.get("id", ""))
                _est_p = lig_ilu_map.get(_pid, True)
                _pi["ligada"] = _est_p
                if not _est_p and "DESLIGADA" not in str(_pi.get("info", "")).upper():
                    _pi["info"] = f"{_pi.get('info', '')}<br>🌑 Estado: <b>DESLIGADA (OFF)</b>"
                _ob_i = obs_ilu_map.get(_pid, "")
                if _ob_i and "Apoio/Obs" not in str(_pi.get("info", "")):
                    _pi["info"] = f"{_pi.get('info', '')}<br>📝 Apoio/Obs: {_ob_i}"
        except Exception:
            pass
    if mrcp is not None and ilums_todas_3d:
        try:
            if ilums_ligadas_3d:
                malhas["iluminacao"].extend(mrcp.gerar_malhas_3d_iluminacao_extra({**dados, "iluminacao": ilums_ligadas_3d}))
            if ilums_desligadas_3d:
                malhas["iluminacao_desligada"].extend(mrcp.gerar_malhas_3d_iluminacao_extra({**dados, "iluminacao": ilums_desligadas_3d}))
            if hasattr(mrcp, "gerar_malhas_3d_trilhos_magneticos"):
                malhas["trilhos_magneticos"].extend(mrcp.gerar_malhas_3d_trilhos_magneticos(dados))
        except Exception:
            pass

    # 10. Ar-Condicionado / HVAC (motores/motor_infra_hvac.py)
    pontos_hvac = []
    if mhvac is not None and dados.get("hvac"):
        hv_3d = mhvac.gerar_malhas_3d_hvac(dados.get("hvac", []))
        malhas["hvac"] = hv_3d.get("malhas", [])
        pontos_hvac = hv_3d.get("pontos_hvac", [])

    # 10b. Quadros de Luz (Entrada, QDG, QDS) e Eletrodutos / Alimentadores 3D (NBR 5410)
    pontos_quadros = []
    eletrodutos_3d = {"alimentadores": [], "circuitos": []}
    if mel is not None and (dados.get("quadros_eletricos") or dados.get("eletrica")):
        try:
            dados_redes_el = mcirc.filtrar_dados_eletricos_com_quadro(dados) if mcirc is not None else dados
            el_redes = mel.gerar_malhas_3d_eletrica_redes(dados_redes_el, cfg_global)
            malhas["quadros_eletricos"] = el_redes.get("quadros_eletricos", [])
            pontos_quadros = el_redes.get("pontos_quadros", [])
            eletrodutos_3d = el_redes.get("eletrodutos_3d", {"alimentadores": [], "circuitos": []})
        except Exception:
            pass
    # Garante malhas 3D dos quadros de luz SEMPRE orientadas com a tampa frontal voltada ao ambiente!
    qds_ativos = [q for q in (dados.get("quadros_eletricos") or []) if isinstance(q, dict) and q.get("ativo", True)]
    if qds_ativos:
        malhas_qd_rot = []
        for qd in qds_ativos:
            tp_q = str(qd.get("tipo") or "QDG").upper()
            amb_q = amb_por_nome.get(str(qd.get("ambiente") or ""), {})
            zp_q = float(amb_q.get("nivel_piso", z_piso_base))
            zc_q = zp_q + float(qd.get("z_inst", 1.50))
            larg_q = float(qd.get("largura", 0.40 if tp_q == "ENTRADA" else (0.36 if tp_q == "QDG" else 0.28)))
            alt_q = float(qd.get("altura", 0.50 if tp_q == "ENTRADA" else (0.42 if tp_q == "QDG" else 0.34)))
            prof_q = float(qd.get("profundidade", 0.16 if tp_q == "ENTRADA" else 0.10))
            qx_c, qy_c = float(qd.get("cx", qd.get("x", 0.0))), float(qd.get("cy", qd.get("y", 0.0)))
            rot_q = float(qd.get("rotacao_graus", 0.0)) % 360.0
            # Caixa embutida + tampa frontal com moldura voltada para dentro do ambiente (+uy)
            vq, qq = _prisma_orientado_frente(qx_c, qy_c, rot_q, larg_q * 0.5, -prof_q * 0.45, prof_q * 0.55, zc_q - alt_q * 0.5, zc_q + alt_q * 0.5)
            if vq:
                malhas_qd_rot.append((vq, qq))
            vqf, qqf = _prisma_orientado_frente(qx_c, qy_c, rot_q, larg_q * 0.5 + 0.015, prof_q * 0.55, prof_q * 0.55 + 0.016, zc_q - alt_q * 0.5 - 0.015, zc_q + alt_q * 0.5 + 0.015)
            if vqf:
                malhas_qd_rot.append((vqf, qqf))
        if malhas_qd_rot:
            malhas["quadros_eletricos"] = malhas_qd_rot

    # 10c. Marmoraria / Pedras Ornamentais (motores/motor_marmoraria.py)
    pontos_marmoraria = []
    if mmarm is not None and dados.get("marmoraria"):
        marm_3d = mmarm.gerar_malhas_3d_marmoraria(dados.get("marmoraria", []))
        malhas["marmoraria"] = marm_3d.get("malhas", [])
        pontos_marmoraria = marm_3d.get("pontos_marmoraria", [])

    # 10d. Hidrossanitário Completo (AF, AQ, ESG e AP — motores/motor_hidraulica.py)
    pontos_nos_hidro = []
    pontos_pecas_hidro = []
    tubulacoes_3d = {"af": [], "aq": [], "esg": [], "ap": []}
    if mhidro is not None and (dados.get("hidro_nos") or dados.get("hidro_pontos")):
        try:
            hid_3d = mhidro.gerar_malhas_3d_hidraulica(dados, cfg_global)
            malhas["hidro_equipamentos"] = hid_3d.get("hidro_equipamentos", [])
            malhas["hidro_pontos"] = hid_3d.get("hidro_pontos", [])
            pontos_nos_hidro = hid_3d.get("pontos_nos_hidro", [])
            pontos_pecas_hidro = hid_3d.get("pontos_pecas_hidro", [])
            tubulacoes_3d = hid_3d.get("tubulacoes_3d", {"af": [], "aq": [], "esg": [], "ap": []})
        except Exception:
            pass

    # 10e. Confrontação Elétrica × Hidráulica (Clash Detection 3D)
    colisoes_mep = []
    if mclash is not None and (dados.get("eletrica") or dados.get("quadros_eletricos")) and (dados.get("hidro_pontos") or dados.get("hidro_nos")):
        try:
            res_cl = mclash.detectar_colisoes_eletrica_hidraulica(
                dados, cfg_global,
                analise_ele={"rotas_3d": eletrodutos_3d},
                analise_hid={"rotas_3d": tubulacoes_3d},
            )
            colisoes_mep = res_cl.get("colisoes", [])
        except Exception:
            colisoes_mep = []

    # 10f. Sistema de Câmeras de Segurança (CFTV — Blocos 3D, Cones FOV e Cabos)
    cftv_3d = {"pontos_cameras": [], "rotas_cabos_3d": [], "rota_tomada_3d": None, "cones_3d": []}
    if mcftv is not None and dados.get("cftv_cameras"):
        try:
            res_cf = mcftv.gerar_malhas_3d_cftv(dados, cfg_global)
            malhas["cftv"] = res_cf.get("malhas", [])
            cftv_3d = res_cf
        except Exception:
            pass

    # 11. Múltiplos Telhados
    telhado_info = gerar_geometria_telhados(dados, cfg_global, z_base_padrao=z_topo_laje)
    malhas["telhado"] = telhado_info["faces"]
    malhas["telhado_oitoes"] = telhado_info["oitoes"]

    return {
        "malhas": malhas,
        "telhado_info": telhado_info,
        "contornos_base": contornos_base,
        "quadros_portas": quadros_portas,
        "quadros_janelas": quadros_janelas,
        "rotulos_ambientes": rotulos_ambientes,
        "pontos_eletrica": pontos_eletrica,
        "pontos_moveis": pontos_moveis,
        "pontos_iluminacao": pontos_iluminacao,
        "pontos_hvac": pontos_hvac,
        "pontos_quadros": pontos_quadros,
        "pontos_marmoraria": pontos_marmoraria,
        "eletrodutos_3d": eletrodutos_3d,
        "pontos_nos_hidro": pontos_nos_hidro,
        "pontos_pecas_hidro": pontos_pecas_hidro,
        "tubulacoes_3d": tubulacoes_3d,
        "colisoes_mep": colisoes_mep,
        "humanizacao_3d": humanizacao_3d,
        "pontos_humanizacao": pontos_humanizacao,
        "cftv_3d": cftv_3d,
    }


# ==============================================================================
# VISUALIZAÇÃO INTERATIVA 3D EM PLOTLY (RAIO-X BIM + CLIQUES DE EDIÇÃO)
# ==============================================================================

def _combinar_para_plotly_mesh(lista_prismas: list):
    xs, ys, zs = [], [], []
    ii, jj, kk = [], [], []
    edge_x, edge_y, edge_z = [], [], []
    offset = 0

    for item in lista_prismas or []:
        if not item or len(item) != 2:
            continue
        verts, quads = item
        if not verts or not quads:
            continue
        for vx, vy, vz in verts:
            xs.append(vx)
            ys.append(vy)
            zs.append(vz)
        for q in quads:
            a, b, c, d = q[0] + offset, q[1] + offset, q[2] + offset, q[3] + offset
            ii.append(a); jj.append(b); kk.append(c)
            if q[2] != q[3]:
                ii.append(a); jj.append(c); kk.append(d)
            for idx_u, idx_v in ((q[0], q[1]), (q[1], q[2]), (q[2], q[3]), (q[3], q[0])):
                if idx_u == idx_v:
                    continue
                p_u, p_v = verts[idx_u], verts[idx_v]
                edge_x.extend([p_u[0], p_v[0], None])
                edge_y.extend([p_u[1], p_v[1], None])
                edge_z.extend([p_u[2], p_v[2], None])
        offset += len(verts)

    return xs, ys, zs, ii, jj, kk, edge_x, edge_y, edge_z


def criar_figura_3d_plotly(
    modelo_3d: dict,
    plano_corte: dict | None = None,
    camadas_ocultas: set[str] | list[str] | None = None,
) -> go.Figure:
    fig = go.Figure()
    malhas = modelo_3d.get("malhas", {})
    ocultas = set(camadas_ocultas or ())

    # 1. Paredes 3D (translúcidas + arestas em wireframe) — showlegend=True obrigatório em Mesh3d!
    if "paredes" not in ocultas:
        px, py, pz, pi, pj, pk, pex, pey, pez = _combinar_para_plotly_mesh(malhas.get("paredes", []))
        if px:
            fig.add_trace(
                go.Mesh3d(
                    x=px, y=py, z=pz, i=pi, j=pj, k=pk,
                    color="#94a3b8", opacity=0.22,
                    name="Paredes 3D (Wireframe)", legendgroup="paredes",
                    showlegend=True,
                    flatshading=True, hoverinfo="skip",
                )
            )
            fig.add_trace(
                go.Scatter3d(
                    x=pex, y=pey, z=pez, mode="lines",
                    line=dict(color="#475569", width=1.4),
                    legendgroup="paredes", showlegend=False, hoverinfo="skip",
                )
            )

    # 2. Contorno da base das paredes (fica visível mesmo ocultando paredes 3D p/ referência espacial)
    if "contorno_base" not in ocultas:
        cb = modelo_3d.get("contornos_base", [])
        if cb:
            bx, by, bz = [], [], []
            for pa, pb, zb in cb:
                bx.extend([pa[0], pb[0], None])
                by.extend([pa[1], pb[1], None])
                bz.extend([zb, zb, None])
            fig.add_trace(
                go.Scatter3d(
                    x=bx, y=by, z=bz, mode="lines",
                    line=dict(color="#1e293b", width=2.2),
                    name="Contorno das Paredes (Base)", hoverinfo="skip",
                )
            )

    # 3. Portas (Laranja) e Janelas (Azul) clicáveis -> customdata ESQ:ID
    for lista_q, cor_q, nome_q, grp_q in [
        (modelo_3d.get("quadros_portas", []), "#d97706", "Vãos de Porta (3D)", "portas"),
        (modelo_3d.get("quadros_janelas", []), "#0284c7", "Vãos de Janela (3D)", "janelas"),
    ]:
        if grp_q in ocultas or not lista_q:
            continue
        qx, qy, qz, qcd, qhov = [], [], [], [], []
        for q in lista_q:
            p1, p2, z0, z1 = q["p1"], q["p2"], q["z0"], q["z1"]
            cd = f"ESQ:{q['id']}"
            hv = q["info"]
            pts_loop = [
                (p1[0], p1[1], z0), (p2[0], p2[1], z0),
                (p2[0], p2[1], z1), (p1[0], p1[1], z1), (p1[0], p1[1], z0),
            ]
            for pt in pts_loop:
                qx.append(pt[0]); qy.append(pt[1]); qz.append(pt[2])
                qcd.append(cd); qhov.append(hv)
            qx.append(None); qy.append(None); qz.append(None)
            qcd.append(None); qhov.append(None)
        fig.add_trace(
            go.Scatter3d(
                x=qx, y=qy, z=qz, mode="lines",
                line=dict(color=cor_q, width=4.5),
                customdata=qcd, hovertext=qhov, hoverinfo="text",
                name=nome_q, legendgroup=grp_q,
            )
        )

    # 4. Marcadores clicáveis de Ambientes -> customdata AMB:ID
    if "ambientes" not in ocultas:
        rots_amb = modelo_3d.get("rotulos_ambientes", [])
        if rots_amb:
            fig.add_trace(
                go.Scatter3d(
                    x=[r["x"] for r in rots_amb],
                    y=[r["y"] for r in rots_amb],
                    z=[r["z"] for r in rots_amb],
                    mode="markers+text",
                    text=[r["nome"] for r in rots_amb],
                    textposition="top center",
                    textfont=dict(size=10, color="#1e293b"),
                    marker=dict(size=6, color="#0284c7", symbol="diamond"),
                    customdata=[f"AMB:{r['id']}" for r in rots_amb],
                    hovertext=[r["info"] for r in rots_amb],
                    hoverinfo="text",
                    name="Ambientes (Clique p/ Editar)",
                )
            )

    # 5. Camadas extras 3D (todas com showlegend=True para aparecerem e ocultarem na legenda)
    camadas_extras = [
        ("vergas", "Vergas / Contravergas", "#64748b", 0.45, "#334155", 1.2, "legendonly"),
        ("soleiras", "Soleiras de Portas", "#6d4c41", 0.75, "#4e342e", 1.2, True),
        ("alizares", "Alizares / Guarnições (Int. & Ext.)", "#8d6e63", 0.85, "#4e342e", 1.3, True),
        ("pilares", "Pilares Estruturais", "#334155", 0.70, "#1e293b", 2.0, True),
        ("vigas", "Vigas Estruturais", "#8d6e63", 0.55, "#4e342e", 1.8, True),
        ("gesso", "Forro de Gesso (1,5 cm)", "#e0f7fa", 0.25, "#00acc1", 1.0, True),
        ("laje_piso", "Laje de Piso (Inferior)", "#cbd5e1", 0.30, "#64748b", 1.0, True),
        ("laje_sup", "Laje Superior", "#b0bec5", 0.22, "#607d8b", 1.0, True),
        ("eletrica", "Caixas Elétricas (4x2 / 4x4)", "#e53935", 0.85, "#b71c1c", 2.0, True),
        ("moveis", "Móveis / Marcenaria (Portas e Caixaria)", "#a1887f", 0.72, "#5d4037", 1.6, True),
        ("bancadas", "Bancadas / Tampos", "#607d8b", 0.82, "#263238", 1.8, True),
        ("moveis_internos", "Marcenaria Interna (Prat. / Gavetas)", "#ffb74d", 0.45, "#ef6c00", 1.2, "legendonly"),
        ("humanizacao", "Humanização (Camas, Sofás, Mesas, Plantas)", "#c084fc", 0.72, "#6b21a8", 1.4, True),
        ("escadas", "Escadas Paramétricas (Blondel)", "#f59e0b", 0.82, "#92400e", 1.6, True),
        ("rampas", "Rampas Acessíveis (NBR 9050)", "#a855f7", 0.78, "#581c87", 1.5, True),
        ("piscinas", "Piscinas & Deck", "#cbd5e1", 0.85, "#475569", 1.5, True),
        ("piscina_agua", "Lâmina d'Água (Piscina)", "#38bdf8", 0.55, "#0284c7", 1.0, True),
        ("terreno_platos", "Platôs de Terreno", "#84cc16", 0.35, "#4d7c0f", 1.0, True),
        ("gesso_complexo", "Gesso Complexo / Sancas", "#bae6fd", 0.48, "#0284c7", 1.5, True),
        ("led_indireto", "Fitas / Perfis LED", "#facc15", 0.92, "#eab308", 2.4, True),
        ("iluminacao", "Luminárias Acesas (ON)", "#fef08a", 0.88, "#ca8a04", 1.6, True),
        ("iluminacao_desligada", "Luminárias Desligadas (OFF)", "#475569", 0.78, "#1e293b", 1.5, True),
        ("trilhos_magneticos", "Trilhos Magnéticos 48V (Sem Emissão)", "#1e293b", 0.96, "#94a3b8", 1.8, True),
        ("hvac", "Ar-Condicionado (Evap. / Cond.)", "#22d3ee", 0.82, "#0891b2", 1.8, True),
        ("quadros_eletricos", "Quadros de Luz (Entrada / QDG / QDS)", "#2563eb", 0.90, "#1e3a8a", 2.2, True),
        ("marmoraria", "Marmoraria / Pedras (Bancadas, Ilhargas, Soleiras)", "#334155", 0.88, "#0f172a", 2.0, True),
        ("hidro_equipamentos", "Hidráulica: Reservatório / Caixas / Conexões", "#0284c7", 0.36, "#0c4a6e", 1.4, True),
        ("hidro_pontos", "Hidráulica: Pontos / Conexões Sanitárias", "#38bdf8", 0.42, "#0369a1", 1.3, True),
        ("cftv", "📹 Câmeras CFTV & Caixa 4x2 Central", "#10b981", 0.90, "#064e3b", 2.0, True),
    ]

    for chave, nome_leg, cor, opac, cor_borda, larg_borda, vis in camadas_extras:
        if chave in ocultas:
            continue
        cxs, cys, czs, cii, cjj, ckk, cex, cey, cez = _combinar_para_plotly_mesh(malhas.get(chave, []))
        if not cxs:
            continue
        fig.add_trace(
            go.Mesh3d(
                x=cxs, y=cys, z=czs, i=cii, j=cjj, k=ckk,
                color=cor, opacity=opac,
                name=nome_leg, legendgroup=chave, visible=vis,
                showlegend=True,
                flatshading=True, hoverinfo="skip",
            )
        )
        fig.add_trace(
            go.Scatter3d(
                x=cex, y=cey, z=cez, mode="lines",
                line=dict(color=cor_borda, width=larg_borda),
                legendgroup=chave, showlegend=False, visible=vis, hoverinfo="skip",
            )
        )

    # 6. Marcadores clicáveis de Elétrica (ELE:)
    if "eletrica" not in ocultas:
        pts_ele = modelo_3d.get("pontos_eletrica", [])
        if pts_ele:
            fig.add_trace(
                go.Scatter3d(
                    x=[p["x"] for p in pts_ele],
                    y=[p["y"] for p in pts_ele],
                    z=[p["z"] for p in pts_ele],
                    mode="markers",
                    marker=dict(size=8, color="#ff1744", symbol="square", line=dict(color="#fde047", width=1.6)),
                    customdata=[f"ELE:{p['id']}" for p in pts_ele],
                    hovertext=[p["info"] for p in pts_ele],
                    hoverinfo="text",
                    legendgroup="eletrica", showlegend=False,
                    name="Caixas Elétricas (Clique p/ Editar)",
                )
            )

    # 7. Marcadores clicáveis de Móveis (MOV:)
    if "moveis" not in ocultas:
        pts_mov = modelo_3d.get("pontos_moveis", [])
        if pts_mov:
            fig.add_trace(
                go.Scatter3d(
                    x=[p["x"] for p in pts_mov],
                    y=[p["y"] for p in pts_mov],
                    z=[p["z"] for p in pts_mov],
                    mode="markers",
                    marker=dict(size=8, color="#10b981", symbol="diamond", line=dict(color="#fef08a", width=1.6)),
                    customdata=[f"MOV:{p['id']}" for p in pts_mov],
                    hovertext=[p["info"] for p in pts_mov],
                    hoverinfo="text",
                    legendgroup="moveis", showlegend=False,
                    name="Móveis (Clique p/ Editar)",
                )
            )

    # 8. Marcadores clicáveis de Iluminação (ILU:), Ar-Condicionado (HVC:) e Marmoraria (MRM:)
    if "iluminacao" not in ocultas:
        pts_ilum = modelo_3d.get("pontos_iluminacao", [])
        if pts_ilum:
            fig.add_trace(
                go.Scatter3d(
                    x=[p["x"] for p in pts_ilum],
                    y=[p["y"] for p in pts_ilum],
                    z=[p["z"] for p in pts_ilum],
                    mode="markers",
                    marker=dict(size=6.5, color=["#facc15" if p.get("ligada", True) else "#64748b" for p in pts_ilum], symbol="circle", line=dict(color="#a16207", width=1.6)),
                    customdata=[f"ILU:{p['id']}" for p in pts_ilum],
                    hovertext=[f"{p['info']}<br><i>Clique no ponto para editar iluminação</i>" for p in pts_ilum],
                    hoverinfo="text",
                    legendgroup="iluminacao", showlegend=False,
                    name="Iluminação (Clique p/ Editar)",
                )
            )

    if "hvac" not in ocultas:
        pts_hvac = modelo_3d.get("pontos_hvac", [])
        if pts_hvac:
            fig.add_trace(
                go.Scatter3d(
                    x=[p["x"] for p in pts_hvac],
                    y=[p["y"] for p in pts_hvac],
                    z=[p["z"] for p in pts_hvac],
                    mode="markers",
                    marker=dict(size=8.5, color="#06b6d4", symbol="square", line=dict(color="#ecfeff", width=1.8)),
                    customdata=[f"HVC:{p['id']}" for p in pts_hvac],
                    hovertext=[f"{p['info']}<br><i>Clique para editar ar-condicionado</i>" for p in pts_hvac],
                    hoverinfo="text",
                    legendgroup="hvac", showlegend=False,
                    name="Ar-Condicionado (Clique p/ Editar)",
                )
            )

    if "marmoraria" not in ocultas:
        pts_marm = modelo_3d.get("pontos_marmoraria", [])
        if pts_marm:
            fig.add_trace(
                go.Scatter3d(
                    x=[p["x"] for p in pts_marm],
                    y=[p["y"] for p in pts_marm],
                    z=[p["z"] for p in pts_marm],
                    mode="markers",
                    marker=dict(size=8, color="#e2e8f0", symbol="diamond", line=dict(color="#0f172a", width=1.8)),
                    customdata=[f"MRM:{p['id']}" for p in pts_marm],
                    hovertext=[f"{p['info']}<br><i>Clique para editar peça de marmoraria</i>" for p in pts_marm],
                    hoverinfo="text",
                    legendgroup="marmoraria", showlegend=False,
                    name="Marmoraria (Clique p/ Editar)",
                )
            )

    # 8b. Marcadores clicáveis dos Quadros Elétricos (QDR:) + Eletrodutos / Alimentadores 3D (NBR 5410)
    if "quadros_eletricos" not in ocultas:
        pts_qd = modelo_3d.get("pontos_quadros", [])
        if pts_qd:
            fig.add_trace(
                go.Scatter3d(
                    x=[p["x"] for p in pts_qd],
                    y=[p["y"] for p in pts_qd],
                    z=[p["z"] for p in pts_qd],
                    mode="markers+text",
                    text=[p["id"] for p in pts_qd],
                    textposition="top center",
                    textfont=dict(size=10, color="#1d4ed8"),
                    marker=dict(size=10, color="#2563eb", symbol="square", line=dict(color="#fde047", width=2.2)),
                    customdata=[f"QDR:{p['id']}" for p in pts_qd],
                    hovertext=[f"{p['info']}<br><i>Clique no marcador para editar quadro</i>" for p in pts_qd],
                    hoverinfo="text",
                    legendgroup="quadros_eletricos", showlegend=False,
                    name="Quadros de Luz (Clique p/ Editar)",
                )
            )

    if "eletrodutos_3d" not in ocultas:
        redes_3d = modelo_3d.get("eletrodutos_3d", {})
        alims_3d = redes_3d.get("alimentadores", [])
        if alims_3d:
            al_teto = [al for al in alims_3d if al.get("passagem") != "chao"]
            al_chao = [al for al in alims_3d if al.get("passagem") == "chao"]
            if al_teto:
                ax_l, ay_l, az_l = [], [], []
                for al in al_teto:
                    for pt in al.get("pts", []):
                        ax_l.append(pt[0]); ay_l.append(pt[1]); az_l.append(pt[2])
                    ax_l.append(None); ay_l.append(None); az_l.append(None)
                fig.add_trace(
                    go.Scatter3d(
                        x=ax_l, y=ay_l, z=az_l, mode="lines",
                        line=dict(color="#dc2626", width=5.0),
                        name="Alimentadores Elétricos (Teto / Acima do Gesso)",
                        legendgroup="eletrodutos_3d",
                        hoverinfo="skip",
                    )
                )
            if al_chao:
                sx_l, sy_l, sz_l = [], [], []
                for al in al_chao:
                    for pt in al.get("pts", []):
                        sx_l.append(pt[0]); sy_l.append(pt[1]); sz_l.append(pt[2])
                    sx_l.append(None); sy_l.append(None); sz_l.append(None)
                fig.add_trace(
                    go.Scatter3d(
                        x=sx_l, y=sy_l, z=sz_l, mode="lines",
                        line=dict(color="#991b1b", width=5.5, dash="dash"),
                        name="Alimentadores Elétricos (Embaixo do Chão / Subterrâneo)",
                        legendgroup="eletrodutos_3d",
                        hoverinfo="skip",
                    )
                )

        circs_3d = redes_3d.get("circuitos", [])
        if circs_3d:
            cx_l, cy_l, cz_l = [], [], []
            for cr in circs_3d:
                for pt in cr.get("pts", []):
                    cx_l.append(pt[0]); cy_l.append(pt[1]); cz_l.append(pt[2])
                cx_l.append(None); cy_l.append(None); cz_l.append(None)
            fig.add_trace(
                go.Scatter3d(
                    x=cx_l, y=cy_l, z=cz_l, mode="lines",
                    line=dict(color="#f97316", width=2.2),
                    name="Eletrodutos / Circuitos Elétricos 3D",
                    legendgroup="eletrodutos_3d",
                    hoverinfo="skip",
                )
            )

    # 8c. Marcadores clicáveis Hidrossanitários (HDN: Nós / HDP: Pontos) + Redes 3D AF / AQ / ESG / AP
    if "hidro_equipamentos" not in ocultas:
        pts_hn = modelo_3d.get("pontos_nos_hidro", [])
        if pts_hn:
            fig.add_trace(
                go.Scatter3d(
                    x=[p["x"] for p in pts_hn],
                    y=[p["y"] for p in pts_hn],
                    z=[p["z"] for p in pts_hn],
                    mode="markers+text",
                    text=[p["id"] for p in pts_hn],
                    textposition="top center",
                    textfont=dict(size=9.0, color="#0369a1"),
                    marker=dict(
                        size=8.5,
                        color=[p.get("cor", "#0284c7") for p in pts_hn],
                        symbol="square",
                        line=dict(color="#fef08a", width=1.8),
                    ),
                    customdata=[f"HDN:{p['id']}" for p in pts_hn],
                    hovertext=[p["info"] for p in pts_hn],
                    hoverinfo="text",
                    legendgroup="hidro_equipamentos", showlegend=False,
                    name="Nós Hidráulicos (Clique p/ Editar)",
                )
            )

    if "hidro_pontos" not in ocultas:
        pts_hp = modelo_3d.get("pontos_pecas_hidro", [])
        if pts_hp:
            fig.add_trace(
                go.Scatter3d(
                    x=[p["x"] for p in pts_hp],
                    y=[p["y"] for p in pts_hp],
                    z=[p["z"] for p in pts_hp],
                    mode="markers+text",
                    text=[p["id"] for p in pts_hp],
                    textposition="top center",
                    textfont=dict(size=8.0, color="#0f172a"),
                    marker=dict(
                        size=8.0,
                        color=[p.get("cor", "#0ea5e9") for p in pts_hp],
                        symbol="circle",
                        line=dict(color="#fef08a", width=1.8),
                    ),
                    customdata=[f"HDP:{p['id']}" for p in pts_hp],
                    hovertext=[p["info"] for p in pts_hp],
                    hoverinfo="text",
                    legendgroup="hidro_pontos", showlegend=False,
                    name="Pontos Hidrossanitários (Clique p/ Editar)",
                )
            )

    tubos_3d = modelo_3d.get("tubulacoes_3d", {})
    for ch_t, grp_t, cor_t, larg_t, nome_t in [
        ("af", "hidro_af", "#2563eb", 3.6, "🔵 Tubulação Água Fria (AF)"),
        ("aq", "hidro_aq", "#dc2626", 3.4, "🔴 Tubulação Água Quente (AQ)"),
        ("esg", "hidro_esg", "#b45309", 4.2, "🟤 Tubulação Esgoto (ESG)"),
        ("ap", "hidro_ap", "#0d9488", 3.8, "🟢 Tubulação Águas Pluviais (AP)"),
    ]:
        if grp_t in ocultas:
            continue
        lista_r = tubos_3d.get(ch_t, [])
        if not lista_r:
            continue
        tx_l, ty_l, tz_l = [], [], []
        for r in lista_r:
            for pt in r.get("pts", []):
                tx_l.append(pt[0]); ty_l.append(pt[1]); tz_l.append(pt[2])
            tx_l.append(None); ty_l.append(None); tz_l.append(None)
        fig.add_trace(
            go.Scatter3d(
                x=tx_l, y=ty_l, z=tz_l, mode="lines",
                line=dict(color=cor_t, width=larg_t),
                name=nome_t, legendgroup=grp_t, hoverinfo="skip",
            )
        )

    # 8c-2. Câmeras CFTV (Marcadores, Cones 3D e Cabos até Caixa 4x2 + Tomada)
    if "cftv" not in ocultas:
        cf3 = modelo_3d.get("cftv_3d") or {}
        pts_cf = cf3.get("pontos_cameras") or []
        if pts_cf:
            fig.add_trace(
                go.Scatter3d(
                    x=[p["x"] for p in pts_cf],
                    y=[p["y"] for p in pts_cf],
                    z=[p["z"] for p in pts_cf],
                    mode="markers+text",
                    text=[p["id"] for p in pts_cf],
                    textposition="top center",
                    textfont=dict(size=9.5, color="#059669"),
                    marker=dict(size=8, color=["#10b981" if p.get("cabeada") else "#a855f7" for p in pts_cf], symbol="diamond", line=dict(color="#fef08a", width=1.6)),
                    hovertext=[p["info"] for p in pts_cf],
                    hoverinfo="text",
                    legendgroup="cftv", showlegend=False,
                    name="📹 Câmeras CFTV",
                )
            )
        rot_cf = cf3.get("rotas_cabos_3d") or []
        if rot_cf:
            cx_f, cy_f, cz_f = [], [], []
            for r in rot_cf:
                for pt in r.get("pts_3d", []):
                    cx_f.append(pt[0]); cy_f.append(pt[1]); cz_f.append(pt[2])
                cx_f.append(None); cy_f.append(None); cz_f.append(None)
            rt_t = cf3.get("rota_tomada_3d")
            if rt_t:
                for pt in rt_t.get("pts_3d", []):
                    cx_f.append(pt[0]); cy_f.append(pt[1]); cz_f.append(pt[2])
                cx_f.append(None); cy_f.append(None); cz_f.append(None)
            fig.add_trace(
                go.Scatter3d(
                    x=cx_f, y=cy_f, z=cz_f, mode="lines",
                    line=dict(color="#10b981", width=3.5),
                    name="📹 Cabos CFTV (Câmeras ➔ Caixa 4x2 ➔ Tomada)",
                    legendgroup="cftv", hoverinfo="skip",
                )
            )
        cones_cf = cf3.get("cones_3d") or []
        if cones_cf:
            kx, ky, kz = [], [], []
            for seg in cones_cf:
                kx.extend([seg[0][0], seg[1][0], None])
                ky.extend([seg[0][1], seg[1][1], None])
                kz.extend([seg[0][2], seg[1][2], None])
            fig.add_trace(
                go.Scatter3d(
                    x=kx, y=ky, z=kz, mode="lines",
                    line=dict(color="#34d399", width=1.5, dash="dash"),
                    legendgroup="cftv", showlegend=False, hoverinfo="skip",
                )
            )

    # 8d. Marcadores de Colisões 3D (Confrontação Elétrica × Hidráulica)
    if "colisoes_mep" not in ocultas:
        cls_mep = modelo_3d.get("colisoes_mep", [])
        if cls_mep:
            fig.add_trace(
                go.Scatter3d(
                    x=[c["x"] for c in cls_mep],
                    y=[c["y"] for c in cls_mep],
                    z=[c["z"] for c in cls_mep],
                    mode="markers+text",
                    text=[c["id"] for c in cls_mep],
                    textposition="top center",
                    textfont=dict(size=9.5, color="#dc2626"),
                    marker=dict(size=6.5, color="#ef4444", symbol="x", line=dict(color="#fef08a", width=1.4)),
                    hovertext=[
                        f"<b>⚠️ {c['id']} — {c['severidade']}</b><br>"
                        f"Elétrica: {c['elemento_eletrico']}<br>"
                        f"Hidráulica: {c['elemento_hidraulico']}<br>"
                        f"Distância: {c['distancia_cm']:.1f} cm | Z={c['z']:.2f}m<br>"
                        f"<i>{c['sugestao']}</i>"
                        for c in cls_mep
                    ],
                    hoverinfo="text",
                    name=f"⚠️ Colisões Elét. × Hidro ({len(cls_mep)})",
                    legendgroup="colisoes_mep",
                )
            )

    # 9. Múltiplos Telhados (legendgroup individual por telhado + showlegend=True!)
    if "telhado" not in ocultas:
        for t_res in modelo_3d.get("telhado_info", {}).get("lista", []):
            if t_res["id"] in ocultas:
                continue
            tipo_telha = t_res.get("tipo_telha", "Telha Colonial")
            cor_telha = "#bf5b37" if "Colonial" in tipo_telha else ("#607d8b" if "Trapezoidal" in tipo_telha else "#90a4ae")
            cor_borda = "#5d2906" if "Colonial" in tipo_telha else "#263238"
            grp_tel = f"tel_{t_res['id']}"

            tx, ty, tz, ti, tj, tk = [], [], [], [], [], []
            ex, ey, ez = [], [], []
            off = 0
            for f in list(t_res.get("faces", [])) + list(t_res.get("oitoes", [])):
                if len(f) < 3:
                    continue
                for p in f:
                    tx.append(p[0]); ty.append(p[1]); tz.append(p[2])
                ti.append(off); tj.append(off + 1); tk.append(off + 2)
                if len(f) == 4:
                    ti.append(off); tj.append(off + 2); tk.append(off + 3)
                for k_e in range(len(f)):
                    a_e, b_e = f[k_e], f[(k_e + 1) % len(f)]
                    ex.extend([a_e[0], b_e[0], None])
                    ey.extend([a_e[1], b_e[1], None])
                    ez.extend([a_e[2], b_e[2], None])
                off += len(f)

            if tx:
                aguas_res = t_res.get("aguas", [])
                inc_str = " | ".join(f"{a['codigo']}:{a['inclinacao_pct']:.1f}%" for a in aguas_res[:2]) if aguas_res else f"{t_res.get('inclinacao_pct', 0):.1f}%"
                fig.add_trace(
                    go.Mesh3d(
                        x=tx, y=ty, z=tz, i=ti, j=tj, k=tk,
                        color=cor_telha, opacity=0.55,
                        name=f"Telhado: {t_res['nome']} ({t_res['num_aguas']} • {inc_str})",
                        legendgroup=grp_tel, showlegend=True, flatshading=True, hoverinfo="skip",
                    )
                )
                fig.add_trace(
                    go.Scatter3d(
                        x=ex, y=ey, z=ez, mode="lines",
                        line=dict(color=cor_borda, width=1.6),
                        legendgroup=grp_tel, showlegend=False, hoverinfo="skip",
                    )
                )

    # 10. Plano de corte/vista ativo (se houver)
    if plano_corte and "plano_corte" not in ocultas:
        x1, y1, x2, y2 = plano_corte["x1"], plano_corte["y1"], plano_corte["x2"], plano_corte["y2"]
        nx, ny = plano_corte["nx"], plano_corte["ny"]
        xm, ym = 0.5 * (x1 + x2), 0.5 * (y1 + y2)
        z_ref_c = float(modelo_3d.get("telhado_info", {}).get("z_base", 3.0)) * 0.5
        fig.add_trace(
            go.Scatter3d(
                x=[x1, x2, None, xm, xm + nx * 1.1],
                y=[y1, y2, None, ym, ym + ny * 1.1],
                z=[0.05, 0.05, None, z_ref_c, z_ref_c],
                mode="lines+markers",
                line=dict(color="#10b981", width=5),
                marker=dict(size=4, color="#fde047"),
                name="Direção da Vista/Corte", hoverinfo="skip",
            )
        )

    fig.update_layout(
        scene=dict(
            aspectmode="data",
            xaxis=dict(title="X (m)", backgroundcolor="#f1f5f9", gridcolor="#cbd5e1", showbackground=True),
            yaxis=dict(title="Y (m)", backgroundcolor="#f1f5f9", gridcolor="#cbd5e1", showbackground=True),
            zaxis=dict(title="Z (m)", backgroundcolor="#e2e8f0", gridcolor="#cbd5e1", showbackground=True),
        ),
        paper_bgcolor="#ffffff",
        margin=dict(l=0, r=0, t=10, b=0),
        height=680,
        uirevision="gv_cam_3d_keep",
        legend=dict(
            title=dict(text="<b>Camadas 3D (Clique p/ Ocultar):</b>", font=dict(color="#f8fafc", size=11)),
            bgcolor="rgba(15, 23, 42, 0.88)",
            bordercolor="#334155",
            borderwidth=1,
            font=dict(color="#e2e8f0", size=10.5),
            x=0.99, y=0.99, xanchor="right", yanchor="top",
        ),
    )
    return fig


# ==============================================================================
# EXPORTAÇÃO DXF 3D (3DFACE QUADRILÁTEROS DE VÉRTICES MÍNIMOS)
# ==============================================================================

def exportar_maquete_3d_dxf(modelo_3d: dict) -> bytes:
    """Exporta toda a maquete 3D em DXF (3DFACE quadriláteros + móveis + gesso + LED + HVAC + telhados)."""
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    mapa_layers = {
        "paredes": ("3D_PAREDES", 7),
        "vergas": ("3D_VERGAS_CONTRAVERGAS", 8),
        "portas": ("3D_PORTAS", 30),
        "soleiras": ("3D_SOLEIRAS", 42),
        "alizares": ("3D_ALIZARES", 34),
        "janelas": ("3D_JANELAS", 4),
        "pilares": ("3D_PILARES", 9),
        "vigas": ("3D_VIGAS", 32),
        "gesso": ("3D_GESSO", 141),
        "laje_piso": ("3D_LAJE_PISO", 252),
        "laje_sup": ("3D_LAJE_SUPERIOR", 252),
        "eletrica": ("3D_ELETRICA", 1),
        "moveis": ("3D_MOVEIS", 32),
        "bancadas": ("3D_BANCADAS", 8),
        "moveis_internos": ("3D_MOVEIS_INTERNOS", 40),
        "humanizacao": ("3D_HUMANIZACAO", 140),
        "escadas": ("3D_ESCADAS", 30),
        "rampas": ("3D_RAMPAS", 200),
        "piscinas": ("3D_PISCINAS", 140),
        "piscina_agua": ("3D_PISCINA_AGUA", 4),
        "terreno_platos": ("3D_TERRENO", 92),
        "gesso_complexo": ("3D_GESSO_COMPLEXO", 140),
        "led_indireto": ("3D_LED_INDIRETO", 2),
        "iluminacao": ("3D_ILUMINACAO", 50),
        "iluminacao_desligada": ("3D_ILUMINACAO_OFF", 8),
        "trilhos_magneticos": ("3D_TRILHOS_MAGNETICOS", 8),
        "hvac": ("3D_HVAC", 4),
        "quadros_eletricos": ("3D_QUADROS_ELETRICOS", 5),
        "marmoraria": ("3D_MARMORARIA", 250),
        "hidro_equipamentos": ("3D_HIDRO_EQUIP", 5),
        "hidro_pontos": ("3D_HIDRO_PONTOS", 4),
        "cftv": ("3D_CFTV_CAMERAS", 3),
    }

    for layer, cor in list(mapa_layers.values()) + [("3D_TELHADO", 14), ("3D_TELHADO_OITOES", 8)]:
        if layer not in doc.layers:
            doc.layers.add(layer, color=cor)

    malhas = modelo_3d.get("malhas", {})
    for chave, (layer, _) in mapa_layers.items():
        for item in malhas.get(chave, []):
            if not item or len(item) != 2:
                continue
            verts, quads = item
            if not verts or not quads:
                continue
            for q in quads:
                pts = [verts[i] for i in q]
                msp.add_3dface(pts, dxfattribs={"layer": layer})

    for face in malhas.get("telhado", []):
        if len(face) >= 3:
            pts = list(face[:4]) if len(face) >= 4 else [face[0], face[1], face[2], face[2]]
            msp.add_3dface(pts, dxfattribs={"layer": "3D_TELHADO"})

    for face in malhas.get("telhado_oitoes", []):
        if len(face) >= 3:
            pts = list(face[:4]) if len(face) >= 4 else [face[0], face[1], face[2], face[2]]
            msp.add_3dface(pts, dxfattribs={"layer": "3D_TELHADO_OITOES"})

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")


# ==============================================================================
# EXPORTAÇÃO NATIVA IFC4 (BLENDER / BONSAI / REVIT / ARCHICAD)
# ==============================================================================

def _ifc_guid() -> str:
    chars = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$"
    n = uuid.uuid4().int
    out = []
    for _ in range(22):
        out.append(chars[n % 64])
        n //= 64
    return "".join(reversed(out))


def exportar_maquete_ifc4(dados: dict, cfg_global: dict, modelo_3d: dict) -> bytes:
    """Exporta maquete BIM nativa em IFC4 (paredes, portas, janelas, vergas, estrutura, lajes, gesso, telhados, móveis e HVAC)."""
    linhas = []
    seq = [0]

    def add(ent: str) -> int:
        seq[0] += 1
        linhas.append(f"#{seq[0]}={ent};")
        return seq[0]

    person = add("IFCPERSON($,'Arquiteto',$,$,$,$,$,$)")
    org = add("IFCORGANIZATION($,'Gerador Vistas BIM',$,$,$)")
    p_org = add(f"IFCPERSONANDORGANIZATION(#{person},#{org},$)")
    app = add(f"IFCAPPLICATION(#{org},'2.0','Gerador Vistas BIM','GVBIM')")
    owner = add(f"IFCOWNERHISTORY(#{p_org},#{app},$,.ADDED.,$,$,$,1735000000)")

    orig = add("IFCCARTESIANPOINT((0.,0.,0.))")
    dir_z = add("IFCDIRECTION((0.,0.,1.))")
    dir_x = add("IFCDIRECTION((1.,0.,0.))")
    ax_w = add(f"IFCAXIS2PLACEMENT3D(#{orig},#{dir_z},#{dir_x})")
    ctx = add(f"IFCGEOMETRICREPRESENTATIONCONTEXT($,'Model',3,1.E-05,#{ax_w},$)")
    sub_ctx = add(f"IFCGEOMETRICREPRESENTATIONSUBCONTEXT('Body','Model',*,*,*,*,#{ctx},$,.MODEL_VIEW.,$)")

    u_len = add("IFCSIUNIT(*,.LENGTHUNIT.,$,.METRE.)")
    u_area = add("IFCSIUNIT(*,.AREAUNIT.,$,.SQUARE_METRE.)")
    u_vol = add("IFCSIUNIT(*,.VOLUMEUNIT.,$,.CUBIC_METRE.)")
    u_ass = add(f"IFCUNITASSIGNMENT((#{u_len},#{u_area},#{u_vol}))")

    proj = add(f"IFCPROJECT('{_ifc_guid()}',#{owner},'Projeto_BIM',$,$,$,$,(#{ctx}),#{u_ass})")
    pl_site = add(f"IFCLOCALPLACEMENT($,#{ax_w})")
    site = add(f"IFCSITE('{_ifc_guid()}',#{owner},'Terreno',$,$,#{pl_site},$,$,.ELEMENT.,$,$,$,$,$)")
    pl_bldg = add(f"IFCLOCALPLACEMENT(#{pl_site},#{ax_w})")
    bldg = add(f"IFCBUILDING('{_ifc_guid()}',#{owner},'Edificacao',$,$,#{pl_bldg},$,$,.ELEMENT.,$,$,$)")
    z_piso = float(cfg_global.get("nivel_piso_base", 0.0))
    z_laje = float(cfg_global.get("nivel_laje_sup", 2.90))
    pt_st = add(f"IFCCARTESIANPOINT((0.,0.,{z_piso:.4f}))")
    ax_st = add(f"IFCAXIS2PLACEMENT3D(#{pt_st},#{dir_z},#{dir_x})")
    pl_st = add(f"IFCLOCALPLACEMENT(#{pl_bldg},#{ax_st})")
    storey = add(f"IFCBUILDINGSTOREY('{_ifc_guid()}',#{owner},'Pavimento',$,$,#{pl_st},$,$,.ELEMENT.,{z_piso:.4f})")

    add(f"IFCRELAGGREGATES('{_ifc_guid()}',#{owner},$,$,#{proj},(#{site}))")
    add(f"IFCRELAGGREGATES('{_ifc_guid()}',#{owner},$,$,#{site},(#{bldg}))")
    add(f"IFCRELAGGREGATES('{_ifc_guid()}',#{owner},$,$,#{bldg},(#{storey}))")

    def criar_extrusao_retangular(cx, cy, z0, lx, ly, h, ang_rad=0.0):
        if lx < 1e-3 or ly < 1e-3 or h < 1e-3:
            return None, None
        c, s = math.cos(ang_rad), math.sin(ang_rad)
        pt = add(f"IFCCARTESIANPOINT(({cx:.4f},{cy:.4f},{z0:.4f}))")
        dx_r = add(f"IFCDIRECTION(({c:.6f},{s:.6f},0.))")
        ax = add(f"IFCAXIS2PLACEMENT3D(#{pt},#{dir_z},#{dx_r})")
        pl = add(f"IFCLOCALPLACEMENT(#{pl_bldg},#{ax})")
        pt2 = add("IFCCARTESIANPOINT((0.,0.))")
        ax2 = add(f"IFCAXIS2PLACEMENT2D(#{pt2},$)")
        prof = add(f"IFCRECTANGLEPROFILEDEF(.AREA.,$,#{ax2},{lx:.4f},{ly:.4f})")
        solid = add(f"IFCEXTRUDEDAREASOLID(#{prof},#{ax_w},#{dir_z},{h:.4f})")
        rep = add(f"IFCSHAPEREPRESENTATION(#{sub_ctx},'Body','SweptSolid',(#{solid}))")
        pds = add(f"IFCPRODUCTDEFINITIONSHAPE($,$,(#{rep}))")
        return pl, pds

    def criar_superficie_faces(faces_list):
        ifc_faces = []
        for f_pts in faces_list:
            if len(f_pts) < 3:
                continue
            p_ids = [add(f"IFCCARTESIANPOINT(({p[0]:.4f},{p[1]:.4f},{p[2]:.4f}))") for p in f_pts]
            loop = add(f"IFCPOLYLOOP(({','.join(f'#{i}' for i in p_ids)}))")
            bnd = add(f"IFCFACEOUTERBOUND(#{loop},.T.)")
            ifc_faces.append(add(f"IFCFACE((#{bnd}))"))
        if not ifc_faces:
            return None, None
        shell = add(f"IFCOPENSHELL(({','.join(f'#{i}' for i in ifc_faces)}))")
        sbm = add(f"IFCSHELLBASEDSURFACEMODEL((#{shell}))")
        rep = add(f"IFCSHAPEREPRESENTATION(#{sub_ctx},'Body','SurfaceModel',(#{sbm}))")
        pds = add(f"IFCPRODUCTDEFINITIONSHAPE($,$,(#{rep}))")
        pl = add(f"IFCLOCALPLACEMENT(#{pl_bldg},#{ax_w})")
        return pl, pds

    elementos = []
    malhas = modelo_3d.get("malhas", {})

    # Paredes (faces agrupadas por superfície real cortada pelos telhados)
    faces_paredes = []
    for vm, qm in malhas.get("paredes", []):
        faces_paredes.extend(_malha_para_faces_3d(vm, qm))
    pl_w, pds_w = criar_superficie_faces(faces_paredes)
    wall_ent_id = None
    if pl_w and pds_w:
        wall_ent_id = add(f"IFCWALL('{_ifc_guid()}',#{owner},'Alvenaria_Geral',$,$,#{pl_w},#{pds_w},$,.STANDARD.)")
        elementos.append(wall_ent_id)

    # Alizares / Guarnições (IFCCOVERING .MOLDING.)
    faces_al = []
    for vm, qm in malhas.get("alizares", []):
        faces_al.extend(_malha_para_faces_3d(vm, qm))
    pl_al, pds_al = criar_superficie_faces(faces_al)
    if pl_al and pds_al:
        elementos.append(add(f"IFCCOVERING('{_ifc_guid()}',#{owner},'Alizares_Guarnicoes',$,$,#{pl_al},#{pds_al},$,.MOLDING.)"))

    # Vergas
    faces_vg = []
    for vm, qm in malhas.get("vergas", []):
        faces_vg.extend(_malha_para_faces_3d(vm, qm))
    pl_vg, pds_vg = criar_superficie_faces(faces_vg)
    if pl_vg and pds_vg:
        elementos.append(add(f"IFCBEAM('{_ifc_guid()}',#{owner},'Vergas_Contravergas',$,$,#{pl_vg},#{pds_vg},$,.LINTEL.)"))

    # Portas e Janelas
    for esq in dados.get("esquadrias", []):
        if not esq.get("ativa", True):
            continue
        p1, p2 = esq["p1_vao"], esq["p2_vao"]
        L = dist_2d(p1, p2)
        if L < 0.08:
            continue
        ang = math.atan2(p2[1] - p1[1], p2[0] - p1[0])
        eh_p = esq["tipo"] == "Porta"
        z0 = z_piso + (float(esq.get("soleira", 0.02)) if eh_p else float(esq.get("peitoril", 0.0)))
        alt = float(esq.get("altura", 2.10 if eh_p else 1.20))
        pl_e, pds_e = criar_extrusao_retangular(0.5 * (p1[0] + p2[0]), 0.5 * (p1[1] + p2[1]), z0, L, 0.05, alt, ang)
        if pl_e and pds_e:
            nome_e = normalizar_texto(esq["id"])
            if eh_p:
                elementos.append(add(f"IFCDOOR('{_ifc_guid()}',#{owner},'{nome_e}',$,$,#{pl_e},#{pds_e},$,{alt:.3f},{L:.3f},.DOOR.,.SINGLE_SWING_LEFT.,$)"))
            else:
                elementos.append(add(f"IFCWINDOW('{_ifc_guid()}',#{owner},'{nome_e}',$,$,#{pl_e},#{pds_e},$,{alt:.3f},{L:.3f},.WINDOW.,.DOUBLE_PANEL_HORIZONTAL.,$)"))

    # Pilares e Vigas
    for pil in dados.get("pilares", []):
        pl_p, pds_p = criar_extrusao_retangular(pil["cx"], pil["cy"], z_piso, pil["bx"], pil["by"], max(0.2, z_laje - z_piso), 0.0)
        if pl_p and pds_p:
            elementos.append(add(f"IFCCOLUMN('{_ifc_guid()}',#{owner},'{normalizar_texto(pil['id'])}',$,$,#{pl_p},#{pds_p},$,.COLUMN.)"))

    for vg in dados.get("vigas", []):
        L = dist_2d((vg["x1"], vg["y1"]), (vg["x2"], vg["y2"]))
        ang = math.atan2(vg["y2"] - vg["y1"], vg["x2"] - vg["x1"])
        pl_v, pds_v = criar_extrusao_retangular(0.5 * (vg["x1"] + vg["x2"]), 0.5 * (vg["y1"] + vg["y2"]), z_piso + float(vg["altura_fundo_piso"]), L, float(vg["largura"]), float(vg["altura"]), ang)
        if pl_v and pds_v:
            elementos.append(add(f"IFCBEAM('{_ifc_guid()}',#{owner},'{normalizar_texto(vg['id'])}',$,$,#{pl_v},#{pds_v},$,.BEAM.)"))

    # Lajes (respeitando ativação/exclusão e geometria real extraída das layers)
    slab_p_id = None
    slab_s_id = None
    tem_lp_ifc = bool(cfg_global.get("tem_laje_piso", True))
    tem_ls_ifc = bool(cfg_global.get("tem_laje_sup", True))
    if tem_lp_ifc and malhas.get("laje_piso"):
        faces_lp = []
        for vm, qm in malhas.get("laje_piso", []):
            faces_lp.extend(_malha_para_faces_3d(vm, qm))
        pl_lp, pds_lp = criar_superficie_faces(faces_lp)
        if pl_lp and pds_lp:
            slab_p_id = add(f"IFCSLAB('{_ifc_guid()}',#{owner},'Laje_Piso',$,$,#{pl_lp},#{pds_lp},$,.FLOOR.)")
            elementos.append(slab_p_id)

    if tem_ls_ifc and malhas.get("laje_sup"):
        faces_ls = []
        for vm, qm in malhas.get("laje_sup", []):
            faces_ls.extend(_malha_para_faces_3d(vm, qm))
        pl_ls, pds_ls = criar_superficie_faces(faces_ls)
        if pl_ls and pds_ls:
            slab_s_id = add(f"IFCSLAB('{_ifc_guid()}',#{owner},'Laje_Superior',$,$,#{pl_ls},#{pds_ls},$,.ROOF.)")
            elementos.append(slab_s_id)

    for amb in dados.get("ambientes", []):
        if not amb.get("tem_gesso", True):
            continue
        bx0, by0, bx1, by1 = amb["bounds"]
        z_g = float(amb["nivel_piso"]) + float(amb["altura_gesso"])
        pl_g, pds_g = criar_extrusao_retangular(0.5 * (bx0 + bx1), 0.5 * (by0 + by1), z_g, bx1 - bx0, by1 - by0, float(amb["espessura_gesso"]), 0.0)
        if pl_g:
            elementos.append(add(f"IFCCOVERING('{_ifc_guid()}',#{owner},'Gesso_{normalizar_texto(amb['nome'])}',$,$,#{pl_g},#{pds_g},$,.CEILING.)"))

    # Telhados
    roof_ids = []
    for t_res in modelo_3d.get("telhado_info", {}).get("lista", []):
        faces_all = list(t_res.get("faces", [])) + list(t_res.get("oitoes", []))
        pl_r, pds_r = criar_superficie_faces(faces_all)
        if pl_r and pds_r:
            na_r = t_res.get("num_aguas", "2 Águas")
            enum_r = ".SHED_ROOF." if na_r == "1 Água" else (".GABLE_ROOF." if na_r == "2 Águas" else ".HIP_ROOF.")
            nome_r = normalizar_texto(t_res.get("nome", t_res["id"]))
            rid = add(f"IFCROOF('{_ifc_guid()}',#{owner},'{nome_r}',$,$,#{pl_r},#{pds_r},$,{enum_r})")
            roof_ids.append(rid)
            elementos.append(rid)

    # Móveis (IFCFURNISHINGELEMENT)
    if mmov is not None:
        for idx_m, mov_in in enumerate(dados.get("moveis", []), start=1):
            mov_n = mmov.normalizar_movel_dict(dict(mov_in), idx=idx_m)
            if not mov_n["ativo"]:
                continue
            mov_m3d = mmov.gerar_malhas_3d_moveis([mov_n])["malhas"]
            faces_mov = []
            for ch_m in ("moveis", "bancadas", "moveis_internos"):
                for vm, qm in mov_m3d.get(ch_m, []):
                    faces_mov.extend(_malha_para_faces_3d(vm, qm))
            pl_m, pds_m = criar_superficie_faces(faces_mov)
            if pl_m and pds_m:
                nome_m = normalizar_texto(mov_n.get("nome", mov_n["id"]))
                elementos.append(add(f"IFCFURNISHINGELEMENT('{_ifc_guid()}',#{owner},'{nome_m}',$,$,#{pl_m},#{pds_m},$)"))

    # Recortes Automáticos na Laje Superior (IFCOPENINGELEMENT + IFCRELVOIDSELEMENT)
    if slab_s_id and mesp is not None and hasattr(mesp, "obter_poligonos_recorte_laje_superior"):
        try:
            for rc in mesp.obter_poligonos_recorte_laje_superior(dados, cfg_global):
                pg_rc = rc.get("polygon")
                if pg_rc is None or pg_rc.is_empty:
                    continue
                bx0_r, by0_r, bx1_r, by1_r = pg_rc.bounds
                pl_op, pds_op = criar_extrusao_retangular(
                    0.5 * (bx0_r + bx1_r), 0.5 * (by0_r + by1_r),
                    z_laje - 0.02, max(0.2, bx1_r - bx0_r), max(0.2, by1_r - by0_r),
                    float(cfg_global.get("espessura_laje_sup", 0.12)) + 0.04, 0.0,
                )
                if pl_op and pds_op:
                    op_id = add(f"IFCOPENINGELEMENT('{_ifc_guid()}',#{owner},'{normalizar_texto(rc.get('nome', 'Vao_Laje'))}',$,$,#{pl_op},#{pds_op},$,.OPENING.)")
                    add(f"IFCRELVOIDSELEMENT('{_ifc_guid()}',#{owner},$,$,#{slab_s_id},#{op_id})")
        except Exception:
            pass

    def _anexar_qto_e_pset_ifc(ent_id: int, qto_nome: str, quantidades: list[tuple[str, str, float]], pset_nome: str, props: list[tuple[str, str]], mat_nome: str = ""):
        q_ids = []
        for q_cls, q_lbl, q_val in quantidades:
            if q_cls == "COUNT":
                q_ids.append(add(f"IFCQUANTITYCOUNT('{q_lbl}',$,$,{int(round(q_val))},$)"))
            elif q_cls == "LENGTH":
                q_ids.append(add(f"IFCQUANTITYLENGTH('{q_lbl}',$,$,{float(q_val):.4f},$)"))
            elif q_cls == "AREA":
                q_ids.append(add(f"IFCQUANTITYAREA('{q_lbl}',$,$,{float(q_val):.4f},$)"))
            elif q_cls == "VOLUME":
                q_ids.append(add(f"IFCQUANTITYVOLUME('{q_lbl}',$,$,{float(q_val):.4f},$)"))
            elif q_cls == "WEIGHT":
                q_ids.append(add(f"IFCQUANTITYWEIGHT('{q_lbl}',$,$,{float(q_val):.2f},$)"))
        if q_ids:
            qset = add(f"IFCELEMENTQUANTITY('{_ifc_guid()}',#{owner},'{qto_nome}',$,$,({','.join(f'#{x}' for x in q_ids)}))")
            add(f"IFCRELDEFINESBYPROPERTIES('{_ifc_guid()}',#{owner},$,$,(#{ent_id}),#{qset})")
        p_ids = []
        for p_k, p_v in props:
            val_limpo = str(p_v).replace("'", "")[:64]
            p_ids.append(add(f"IFCPROPERTYSINGLEVALUE('{p_k}',$,IFCTEXT('{val_limpo}'),$)"))
        if p_ids:
            pset = add(f"IFCPROPERTYSET('{_ifc_guid()}',#{owner},'{pset_nome}',$,({','.join(f'#{x}' for x in p_ids)}))")
            add(f"IFCRELDEFINESBYPROPERTIES('{_ifc_guid()}',#{owner},$,$,(#{ent_id}),#{pset})")
        if mat_nome:
            mat_id = add(f"IFCMATERIAL('{str(mat_nome).replace(chr(39), '')[:48]}',$,$)")
            add(f"IFCRELASSOCIATESMATERIAL('{_ifc_guid()}',#{owner},$,$,(#{ent_id}),#{mat_id})")

    # Escadas Individualizadas em IFC4 (IFCSTAIR + IFCSTAIRFLIGHT + IFCSLAB .LANDING. + IFCBEAM + IFCRAILING + Qto_StairBaseQuantities)
    if mesp is not None and hasattr(mesp, "gerar_malhas_3d_escada_detalhada"):
        for idx_es, esc_raw in enumerate(dados.get("escadas", []) or [], start=1):
            if not esc_raw.get("ativo", True):
                continue
            esc_n = mesp.normalizar_escada(dict(esc_raw), idx=idx_es)
            q_es = mesp.calcular_quantitativos_escada_ifc(esc_n, cfg_global)
            det_es = mesp.gerar_malhas_3d_escada_detalhada(esc_n)
            pl_st = add(f"IFCLOCALPLACEMENT(#{pl_bldg},#{ax_w})")
            st_id = add(f"IFCSTAIR('{_ifc_guid()}',#{owner},'{normalizar_texto(esc_n['id'])}','{normalizar_texto(esc_n['nome'])}',$,#{pl_st},$,$,{q_es['ifc_enum']})")
            elementos.append(st_id)
            filhos_st = []
            for ch_sub, cls_sub, nm_sub, en_sub in (
                ("flight", "IFCSTAIRFLIGHT", f"{esc_n['id']}_Lance", ".SPIRAL." if "Espiral" in esc_n["tipo"] else ".STRAIGHT."),
                ("landings", "IFCSLAB", f"{esc_n['id']}_Patamar", ".LANDING."),
                ("structure", "IFCBEAM", f"{esc_n['id']}_Sustentacao", ".BEAM."),
                ("railings", "IFCRAILING", f"{esc_n['id']}_Corrimao", ".HANDRAIL."),
            ):
                f_sub = []
                for vm, qm in det_es.get(ch_sub, []):
                    f_sub.extend(_malha_para_faces_3d(vm, qm))
                pl_sb, pds_sb = criar_superficie_faces(f_sub)
                if pl_sb and pds_sb:
                    if cls_sub == "IFCSTAIRFLIGHT":
                        fid = add(f"IFCSTAIRFLIGHT('{_ifc_guid()}',#{owner},'{normalizar_texto(nm_sub)}',$,$,#{pl_sb},#{pds_sb},$,{q_es['num_degraus']},{q_es['num_degraus']},{q_es['espelho_m']:.4f},{q_es['piso_m']:.4f},{en_sub})")
                    else:
                        fid = add(f"{cls_sub}('{_ifc_guid()}',#{owner},'{normalizar_texto(nm_sub)}',$,$,#{pl_sb},#{pds_sb},$,{en_sub})")
                    filhos_st.append(fid)
            if filhos_st:
                add(f"IFCRELAGGREGATES('{_ifc_guid()}',#{owner},$,$,#{st_id},({','.join(f'#{x}' for x in filhos_st)}))")
            _anexar_qto_e_pset_ifc(
                st_id,
                "Qto_StairBaseQuantities",
                [
                    ("COUNT", "NumberOfRiser", q_es["num_degraus"]),
                    ("LENGTH", "Length", q_es["comp_inclinado_m"]),
                    ("LENGTH", "HandrailLength", q_es["comp_corrimao_m"]),
                    ("AREA", "TreadArea", q_es["area_pisos_m2"]),
                    ("AREA", "RiserArea", q_es["area_espelhos_m2"]),
                    ("AREA", "LandingArea", q_es["area_patamares_m2"]),
                    ("AREA", "OpeningArea", q_es["area_recorte_laje_m2"]),
                    ("VOLUME", "GrossVolume", q_es["volume_material_m3"]),
                    ("WEIGHT", "SteelWeightKg", q_es["peso_aco_kg"]),
                ],
                "Pset_StairCommon",
                [
                    ("TipoEscada", esc_n["tipo"]),
                    ("Material", esc_n["material"]),
                    ("SistemaSustentacao", esc_n["sistema_sustentacao"]),
                    ("ComEspelho", "Sim" if esc_n["com_espelho"] else "Nao (Vazada)"),
                    ("LadoCorrimao", esc_n["lado_corrimao"]),
                    ("GuardaCorpo", esc_n["tipo_guarda_corpo"]),
                    ("Blondel", f"{q_es['blondel_m']:.3f} m"),
                ],
                mat_nome=esc_n["material"],
            )

        # Rampas Individualizadas em IFC4 (IFCRAMP + IFCRAMPFLIGHT + IFCSLAB .LANDING. + IFCRAILING + Qto_RampBaseQuantities)
        for idx_rm, rmp_raw in enumerate(dados.get("rampas", []) or [], start=1):
            if not rmp_raw.get("ativo", True):
                continue
            rmp_n = mesp.normalizar_rampa(dict(rmp_raw), idx=idx_rm)
            q_rm = mesp.calcular_quantitativos_rampa_ifc(rmp_n, cfg_global)
            det_rm = mesp.gerar_malhas_3d_rampa_detalhada(rmp_n)
            pl_rm = add(f"IFCLOCALPLACEMENT(#{pl_bldg},#{ax_w})")
            rm_id = add(f"IFCRAMP('{_ifc_guid()}',#{owner},'{normalizar_texto(rmp_n['id'])}','{normalizar_texto(rmp_n['nome'])}',$,#{pl_rm},$,$,{q_rm['ifc_enum']})")
            elementos.append(rm_id)
            filhos_rm = []
            for ch_sub, cls_sub, nm_sub, en_sub in (
                ("flight", "IFCRAMPFLIGHT", f"{rmp_n['id']}_Rampa", ".STRAIGHT."),
                ("landings", "IFCSLAB", f"{rmp_n['id']}_Patamar", ".LANDING."),
                ("railings", "IFCRAILING", f"{rmp_n['id']}_Corrimao", ".HANDRAIL."),
            ):
                f_sub = []
                for vm, qm in det_rm.get(ch_sub, []):
                    f_sub.extend(_malha_para_faces_3d(vm, qm))
                pl_sb, pds_sb = criar_superficie_faces(f_sub)
                if pl_sb and pds_sb:
                    filhos_rm.append(add(f"{cls_sub}('{_ifc_guid()}',#{owner},'{normalizar_texto(nm_sub)}',$,$,#{pl_sb},#{pds_sb},$,{en_sub})"))
            if filhos_rm:
                add(f"IFCRELAGGREGATES('{_ifc_guid()}',#{owner},$,$,#{rm_id},({','.join(f'#{x}' for x in filhos_rm)}))")
            _anexar_qto_e_pset_ifc(
                rm_id,
                "Qto_RampBaseQuantities",
                [
                    ("LENGTH", "Length", q_rm["comp_total_m"]),
                    ("LENGTH", "HandrailLength", q_rm["comp_corrimao_m"]),
                    ("AREA", "GrossFloorArea", q_rm["area_piso_total_m2"]),
                    ("AREA", "LandingArea", q_rm["area_patamares_m2"]),
                    ("AREA", "OpeningArea", q_rm["area_recorte_laje_m2"]),
                    ("VOLUME", "GrossVolume", q_rm["volume_material_m3"]),
                    ("WEIGHT", "SteelWeightKg", q_rm["peso_aco_kg"]),
                ],
                "Pset_RampCommon",
                [
                    ("TipoRampa", rmp_n["tipo"]),
                    ("InclinacaoPct", f"{q_rm['inclinacao_pct']:.2f}%"),
                    ("Material", rmp_n["material"]),
                    ("SistemaSustentacao", rmp_n["sistema_sustentacao"]),
                    ("LadoCorrimao", rmp_n["lado_corrimao"]),
                ],
                mat_nome=rmp_n["material"],
            )

    # Piscinas (IFCSLAB .BASESLAB.)
    faces_pisc = []
    for vm, qm in malhas.get("piscinas", []):
        faces_pisc.extend(_malha_para_faces_3d(vm, qm))
    pl_pi, pds_pi = criar_superficie_faces(faces_pisc)
    if pl_pi and pds_pi:
        elementos.append(add(f"IFCSLAB('{_ifc_guid()}',#{owner},'Piscinas_Deck',$,$,#{pl_pi},#{pds_pi},$,.BASESLAB.)"))

    # Humanização 3D (IFCFURNISHINGELEMENT — Camas, Sofás, Mesas, Plantas, Eletros)
    faces_hm = []
    for vm, qm in malhas.get("humanizacao", []):
        faces_hm.extend(_malha_para_faces_3d(vm, qm))
    pl_hm, pds_hm = criar_superficie_faces(faces_hm)
    if pl_hm and pds_hm:
        elementos.append(add(f"IFCFURNISHINGELEMENT('{_ifc_guid()}',#{owner},'Humanizacao_Mobiliario_Decor',$,$,#{pl_hm},#{pds_hm},$)"))

    # Marmoraria (IFCFURNISHINGELEMENT — Bancadas, Ilhargas, Soleiras, Peitoris)
    faces_mr = []
    for vm, qm in malhas.get("marmoraria", []):
        faces_mr.extend(_malha_para_faces_3d(vm, qm))
    pl_mr, pds_mr = criar_superficie_faces(faces_mr)
    if pl_mr and pds_mr:
        elementos.append(add(f"IFCFURNISHINGELEMENT('{_ifc_guid()}',#{owner},'Marmoraria_Pedras',$,$,#{pl_mr},#{pds_mr},$)"))

    # Quadros Elétricos (IFCELECTRICDISTRIBUTIONBOARD)
    faces_qd = []
    for vm, qm in malhas.get("quadros_eletricos", []):
        faces_qd.extend(_malha_para_faces_3d(vm, qm))
    pl_qd, pds_qd = criar_superficie_faces(faces_qd)
    if pl_qd and pds_qd:
        elementos.append(add(f"IFCELECTRICDISTRIBUTIONBOARD('{_ifc_guid()}',#{owner},'Quadros_Eletricos',$,$,#{pl_qd},#{pds_qd},$,.DISTRIBUTIONBOARD.)"))

    # HVAC (IFCFLOWTERMINAL)
    faces_hv = []
    for vm, qm in malhas.get("hvac", []):
        faces_hv.extend(_malha_para_faces_3d(vm, qm))
    pl_hv, pds_hv = criar_superficie_faces(faces_hv)
    if pl_hv and pds_hv:
        elementos.append(add(f"IFCFLOWTERMINAL('{_ifc_guid()}',#{owner},'Climatizacao_HVAC',$,$,#{pl_hv},#{pds_hv},$)"))

    # Hidrossanitário (IFCTANK / IFCSANITARYTERMINAL)
    faces_heq = []
    for vm, qm in malhas.get("hidro_equipamentos", []):
        faces_heq.extend(_malha_para_faces_3d(vm, qm))
    pl_heq, pds_heq = criar_superficie_faces(faces_heq)
    if pl_heq and pds_heq:
        elementos.append(add(f"IFCTANK('{_ifc_guid()}',#{owner},'Hidraulica_Reservatorio_Caixas',$,$,#{pl_heq},#{pds_heq},$,.STORAGE.)"))

    faces_hpt = []
    for vm, qm in malhas.get("hidro_pontos", []):
        faces_hpt.extend(_malha_para_faces_3d(vm, qm))
    pl_hpt, pds_hpt = criar_superficie_faces(faces_hpt)
    if pl_hpt and pds_hpt:
        elementos.append(add(f"IFCSANITARYTERMINAL('{_ifc_guid()}',#{owner},'Hidraulica_Pecas_Sanitarias',$,$,#{pl_hpt},#{pds_hpt},$,.NOTDEFINED.)"))

    # Quantidades padronizadas IFC4 (Qto_*BaseQuantities) para Blender Bonsai / orçamento BIM
    if mqifc is not None:
        try:
            qto = mqifc.calcular_quantitativos_ifc4_modelo(dados, cfg_global)["resumo"]

            def _anexar_qto(alvo_id: int | None, nome_qto: str, q_ids: list[int]):
                if alvo_id and q_ids:
                    eq_id = add(f"IFCELEMENTQUANTITY('{_ifc_guid()}',#{owner},'{nome_qto}',$,'GeradorVistasBIM',({','.join(f'#{i}' for i in q_ids)}))")
                    add(f"IFCRELDEFINESBYPROPERTIES('{_ifc_guid()}',#{owner},$,$,(#{alvo_id}),#{eq_id})")

            if wall_ent_id:
                qw_area_b = add(f"IFCQUANTITYAREA('GrossSideArea',$,$,{qto['area_paredes_bruta_m2']:.4f},$)")
                qw_area_n = add(f"IFCQUANTITYAREA('NetSideArea',$,$,{qto['area_paredes_liquida_m2']:.4f},$)")
                qw_vol = add(f"IFCQUANTITYVOLUME('NetVolume',$,$,{qto['vol_alvenaria_m3']:.4f},$)")
                qw_len = add(f"IFCQUANTITYLENGTH('Length',$,$,{qto['comp_paredes_eixo_m']:.4f},$)")
                _anexar_qto(wall_ent_id, "Qto_WallBaseQuantities", [qw_area_b, qw_area_n, qw_vol, qw_len])
            if slab_p_id:
                qsp_a = add(f"IFCQUANTITYAREA('NetArea',$,$,{qto['area_laje_piso_m2']:.4f},$)")
                qsp_v = add(f"IFCQUANTITYVOLUME('NetVolume',$,$,{qto['vol_laje_piso_m3']:.4f},$)")
                _anexar_qto(slab_p_id, "Qto_SlabBaseQuantities", [qsp_a, qsp_v])
            if slab_s_id:
                qss_a = add(f"IFCQUANTITYAREA('NetArea',$,$,{qto['area_laje_sup_m2']:.4f},$)")
                qss_v = add(f"IFCQUANTITYVOLUME('NetVolume',$,$,{qto['vol_laje_sup_m3']:.4f},$)")
                _anexar_qto(slab_s_id, "Qto_SlabBaseQuantities", [qss_a, qss_v])
            if roof_ids and qto["area_telhado_real_m2"] > 0:
                qr_a = add(f"IFCQUANTITYAREA('TotalSurfaceArea',$,$,{qto['area_telhado_real_m2']:.4f},$)")
                _anexar_qto(roof_ids[0], "Qto_RoofBaseQuantities", [qr_a])
        except Exception:
            pass

    if elementos:
        refs = ",".join(f"#{e}" for e in elementos)
        add(f"IFCRELCONTAINEDINSPATIALSTRUCTURE('{_ifc_guid()}',#{owner},$,$,({refs}),#{storey})")

    header = """ISO-10303-21;
HEADER;
FILE_DESCRIPTION(('ViewDefinition [CoordinationView]'),'2;1');
FILE_NAME('maquete_3d.ifc','2026-12-23T15:00:00',('Arquiteto'),('Gerador Vistas BIM'),'Python Native IFC4','Gerador Vistas BIM','');
FILE_SCHEMA(('IFC4'));
ENDSEC;
DATA;
"""
    return (header + "\n".join(linhas) + "\nENDSEC;\nEND-ISO-10303-21;\n").encode("utf-8")
