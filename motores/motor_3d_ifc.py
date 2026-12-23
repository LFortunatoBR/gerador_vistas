import io
import math
import uuid
import ezdxf
import plotly.graph_objects as go
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import split
from motores import motor_gesso_iluminacao as mgl
from motores import motor_infra_hvac as mhvac

import motor_moveis as mmov
from motor_dxf import (
    calcular_analise_telhado,
    calcular_extensao_verga_na_parede,
    consultar_cota_telhado_no_ponto,
    dist_2d,
    normalizar_telhado_dict,
    normalizar_texto,
    preparar_superficies_telhados,
    recortar_segmento_vertical_por_telhados,
)


def _iterar_poligonos_sh(geom):
    if geom is None or geom.is_empty:
        return
    gt = geom.geom_type
    if gt == "Polygon":
        yield geom
    elif gt in ("MultiPolygon", "GeometryCollection"):
        for g in geom.geoms:
            yield from _iterar_poligonos_sh(g)


def _painel_vertical(p1, p2, z0: float, z1: float):
    """Gera 1 face vertical limpa com exatamente 4 vértices e 1 quad (vértices mínimos)."""
    if z1 <= z0 + 0.005 or math.hypot(p2[0] - p1[0], p2[1] - p1[1]) < 1e-4:
        return [], []
    verts = [
        (p1[0], p1[1], z0),
        (p2[0], p2[1], z0),
        (p2[0], p2[1], z1),
        (p1[0], p1[1], z1),
    ]
    return verts, [(0, 1, 2, 3)]


def _prisma_por_offset(p1, p2, offset_norm, z0: float, z1: float):
    if z1 <= z0 + 0.005 or math.hypot(p2[0] - p1[0], p2[1] - p1[1]) < 1e-4:
        return [], []
    ox, oy = offset_norm
    v = [
        (p1[0] - ox, p1[1] - oy, z0),
        (p2[0] - ox, p2[1] - oy, z0),
        (p2[0] + ox, p2[1] + oy, z0),
        (p1[0] + ox, p1[1] + oy, z0),
        (p1[0] - ox, p1[1] - oy, z1),
        (p2[0] - ox, p2[1] - oy, z1),
        (p2[0] + ox, p2[1] + oy, z1),
        (p1[0] + ox, p1[1] + oy, z1),
    ]
    quads = [
        (0, 3, 2, 1),
        (4, 5, 6, 7),
        (0, 1, 5, 4),
        (2, 3, 7, 6),
        (1, 2, 6, 5),
        (3, 0, 4, 7),
    ]
    return v, quads


def _prisma_retangular_orientado(p1, p2, espessura: float, z0: float, z1: float):
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    L = math.hypot(dx, dy)
    if L < 1e-4 or z1 <= z0 + 0.005:
        return [], []
    ox, oy = -dy / L * (espessura / 2.0), dx / L * (espessura / 2.0)
    return _prisma_por_offset(p1, p2, (ox, oy), z0, z1)


def _prisma_eixo_alinhado(xmin, ymin, xmax, ymax, z0, z1):
    if xmax <= xmin or ymax <= ymin or z1 <= z0 + 0.005:
        return [], []
    v = [
        (xmin, ymin, z0),
        (xmax, ymin, z0),
        (xmax, ymax, z0),
        (xmin, ymax, z0),
        (xmin, ymin, z1),
        (xmax, ymin, z1),
        (xmax, ymax, z1),
        (xmin, ymax, z1),
    ]
    quads = [
        (0, 3, 2, 1),
        (4, 5, 6, 7),
        (0, 1, 5, 4),
        (2, 3, 7, 6),
        (1, 2, 6, 5),
        (3, 0, 4, 7),
    ]
    return v, quads

def _painel_vertical_inclinado(p1, p2, z0: float, z1_a: float, z1_b: float):
    """Gera 1 face vertical limpa (4 vértices, ou 3 se um lado zerar) acompanhando o corte inclinado do telhado."""
    if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) < 1e-4:
        return [], []
    za = max(z0, float(z1_a))
    zb = max(z0, float(z1_b))
    if max(za, zb) <= z0 + 0.005:
        return [], []
    if za <= z0 + 0.003:
        verts = [(p1[0], p1[1], z0), (p2[0], p2[1], z0), (p2[0], p2[1], zb)]
        return verts, [(0, 1, 2, 2)]
    if zb <= z0 + 0.003:
        verts = [(p1[0], p1[1], z0), (p2[0], p2[1], z0), (p1[0], p1[1], za)]
        return verts, [(0, 1, 2, 2)]
    verts = [
        (p1[0], p1[1], z0),
        (p2[0], p2[1], z0),
        (p2[0], p2[1], zb),
        (p1[0], p1[1], za),
    ]
    return verts, [(0, 1, 2, 3)]


def _prisma_por_offset_inclinado(p1, p2, offset_norm, z0: float, z1_a: float, z1_b: float):
    """Prisma fechado (8 vértices, 6 quads) com topo inclinado de z1_a (em p1) até z1_b (em p2)."""
    if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) < 1e-4:
        return [], []
    za = max(z0, float(z1_a))
    zb = max(z0, float(z1_b))
    if max(za, zb) <= z0 + 0.005:
        return [], []
    za = max(z0 + 0.002, za)
    zb = max(z0 + 0.002, zb)
    ox, oy = offset_norm
    v = [
        (p1[0] - ox, p1[1] - oy, z0),
        (p2[0] - ox, p2[1] - oy, z0),
        (p2[0] + ox, p2[1] + oy, z0),
        (p1[0] + ox, p1[1] + oy, z0),
        (p1[0] - ox, p1[1] - oy, za),
        (p2[0] - ox, p2[1] - oy, zb),
        (p2[0] + ox, p2[1] + oy, zb),
        (p1[0] + ox, p1[1] + oy, za),
    ]
    quads = [
        (0, 3, 2, 1),
        (4, 5, 6, 7),
        (0, 1, 5, 4),
        (2, 3, 7, 6),
        (1, 2, 6, 5),
        (3, 0, 4, 7),
    ]
    return v, quads


def _prisma_retangular_inclinado(p1, p2, espessura: float, z0: float, z1_a: float, z1_b: float):
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    L = math.hypot(dx, dy)
    if L < 1e-4:
        return [], []
    ox, oy = -dy / L * (espessura / 2.0), dx / L * (espessura / 2.0)
    return _prisma_por_offset_inclinado(p1, p2, (ox, oy), z0, z1_a, z1_b)


def _avaliar_cotas_topo_pilar(xmin: float, ymin: float, xmax: float, ymax: float, z1: float, superficies: list[dict]) -> list[float]:
    """Avalia a cota Z de topo nos 4 cantos do pilar, respeitando o corte automático pelos telhados."""
    cantos = [(xmin, ymin), (xmax, ymin), (xmax, ymax), (xmin, ymax)]
    if not superficies:
        return [z1, z1, z1, z1]
    z_cx = consultar_cota_telhado_no_ponto(0.5 * (xmin + xmax), 0.5 * (ymin + ymax), superficies)
    zt = []
    for xk, yk in cantos:
        zk = consultar_cota_telhado_no_ponto(xk, yk, superficies)
        if zk is None and z_cx is not None:
            zk = z_cx
        zt.append(min(z1, zk) if zk is not None else z1)
    return zt


def _prisma_pilar_recortado(xmin: float, ymin: float, xmax: float, ymax: float, z0: float, z1: float, superficies: list[dict]):
    """Gera o prisma de um pilar/coluna com topo automaticamente cortado pelo plano inclinado dos telhados."""
    if xmax <= xmin or ymax <= ymin or z1 <= z0 + 0.005:
        return [], []
    if not superficies:
        return _prisma_eixo_alinhado(xmin, ymin, xmax, ymax, z0, z1)
    zt = _avaliar_cotas_topo_pilar(xmin, ymin, xmax, ymax, z1, superficies)
    if max(zt) <= z0 + 0.005:
        return [], []
    zt = [max(z0 + 0.002, v_z) for v_z in zt]
    v = [
        (xmin, ymin, z0),
        (xmax, ymin, z0),
        (xmax, ymax, z0),
        (xmin, ymax, z0),
        (xmin, ymin, zt[0]),
        (xmax, ymin, zt[1]),
        (xmax, ymax, zt[2]),
        (xmin, ymax, zt[3]),
    ]
    quads = [
        (0, 3, 2, 1),
        (4, 5, 6, 7),
        (0, 1, 5, 4),
        (2, 3, 7, 6),
        (1, 2, 6, 5),
        (3, 0, 4, 7),
    ]
    return v, quads

def _poligono_extrusao_quads(coords_2d: list, z0: float, z1: float):
    pts = list(coords_2d)
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts = pts[:-1]
    n = len(pts)
    if n < 3 or z1 <= z0:
        return [], []
    verts = [(x, y, z0) for x, y in pts] + [(x, y, z1) for x, y in pts]
    quads = []
    for i in range(n):
        j = (i + 1) % n
        quads.append((i, j, n + j, n + i))
    for i in range(1, n - 1):
        quads.append((0, i + 1, i, i))
        quads.append((n, n + i, n + i + 1, n + i + 1))
    return verts, quads


def _area_sinalizada(pts: list[tuple[float, float]]) -> float:
    s = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return 0.5 * s


def _ponto_no_triangulo_2d(p, a, b, c) -> bool:
    def _cr(o, u, v):
        return (u[0] - o[0]) * (v[1] - o[1]) - (u[1] - o[1]) * (v[0] - o[0])

    c1 = _cr(a, b, p)
    c2 = _cr(b, c, p)
    c3 = _cr(c, a, p)
    return (c1 >= -1e-9 and c2 >= -1e-9 and c3 >= -1e-9) or (c1 <= 1e-9 and c2 <= 1e-9 and c3 <= 1e-9)


def _triangular_poligono_simples_2d(pts_in: list[tuple[float, float]]) -> list[list[tuple[float, float]]]:
    """
    Converte polígono 2D simples (convexo ou côncavo, como telhados em L) em triângulos/quads limpos.
    Para 3 ou 4 vértices convexos, mantém 1 única face (vértices mínimos).
    """
    pts = list(pts_in)
    if len(pts) > 1 and dist_2d(pts[0], pts[-1]) < 1e-5:
        pts = pts[:-1]
    if len(pts) < 3:
        return []
    if _area_sinalizada(pts) < 0:
        pts.reverse()

    if len(pts) == 3:
        return [pts]
    if len(pts) == 4:
        convexo = True
        for i in range(4):
            a, b, c = pts[(i - 1) % 4], pts[i], pts[(i + 1) % 4]
            if (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]) < -1e-6:
                convexo = False
                break
        if convexo:
            return [pts]

    rest = list(pts)
    tris = []
    guarda = len(rest) * len(rest) + 10
    while len(rest) > 3 and guarda > 0:
        guarda -= 1
        cortou = False
        n = len(rest)
        for i in range(n):
            a = rest[(i - 1) % n]
            b = rest[i]
            c = rest[(i + 1) % n]
            cross = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
            if cross <= 1e-7:
                continue
            tem_dentro = False
            for j in range(n):
                if j in ((i - 1) % n, i, (i + 1) % n):
                    continue
                if _ponto_no_triangulo_2d(rest[j], a, b, c):
                    tem_dentro = True
                    break
            if not tem_dentro:
                tris.append([a, b, c])
                rest.pop(i)
                cortou = True
                break
        if not cortou:
            break

    if len(rest) == 3:
        tris.append(rest)
    elif len(rest) > 3:
        for i in range(1, len(rest) - 1):
            tris.append([rest[0], rest[i], rest[i + 1]])
    return tris


def _poligono_para_faces_simples(poly: Polygon) -> list[Polygon]:
    if poly.is_empty or poly.area < 0.02:
        return []
    if not poly.interiors:
        return [poly]
    hole = poly.interiors[0]
    cx_h = sum(c[0] for c in hole.coords) / len(hole.coords)
    minx, miny, maxx, maxy = poly.bounds
    linha_corte = LineString([(cx_h, miny - 1.0), (cx_h, maxy + 1.0)])
    partes = []
    try:
        for sub in _iterar_poligonos_sh(split(poly, linha_corte)):
            partes.extend(_poligono_para_faces_simples(sub))
    except Exception:
        partes.append(Polygon(poly.exterior.coords))
    return partes


def _levantar_poligono_plano(poly: Polygon, z_func, z0: float) -> tuple[list, list, list]:
    """
    Eleva um polígono 2D para uma superfície plana inclinada z = z_func(x, y),
    retornando (faces_inclinadas, faces_oitoes, arestas_contorno).
    """
    faces = []
    oitoes = []
    arestas = []

    for sub in _poligono_para_faces_simples(poly):
        sub_s = sub.simplify(0.01, preserve_topology=True)
        if sub_s.is_empty or sub_s.geom_type != "Polygon" or sub_s.area < 0.02:
            continue
        coords = list(sub_s.exterior.coords)
        if len(coords) < 4:
            continue

        for i in range(len(coords) - 1):
            pa, pb = coords[i], coords[i + 1]
            za, zb = z_func(pa[0], pa[1]), z_func(pb[0], pb[1])
            arestas.append(((pa[0], pa[1], za), (pb[0], pb[1], zb)))
            if za > z0 + 0.015 or zb > z0 + 0.015:
                if za > z0 + 0.015 and zb > z0 + 0.015:
                    oitoes.append([(pa[0], pa[1], z0), (pb[0], pb[1], z0), (pb[0], pb[1], zb), (pa[0], pa[1], za)])
                elif za > z0 + 0.015:
                    oitoes.append([(pa[0], pa[1], z0), (pb[0], pb[1], z0), (pa[0], pa[1], za)])
                else:
                    oitoes.append([(pa[0], pa[1], z0), (pb[0], pb[1], z0), (pb[0], pb[1], zb)])

        for face_2d in _triangular_poligono_simples_2d(coords):
            faces.append([(p[0], p[1], z_func(p[0], p[1])) for p in face_2d])

    return faces, oitoes, arestas


def gerar_geometria_um_telhado(telhado_cfg: dict, z_ref_laje_topo: float) -> dict:
    """
    Gera a geometria 3D exata de um único telhado circunscrito ao seu polígono fechado,
    usando calcular_analise_telhado (4 casas decimais, pontas individuais por água e cumeeira X/Y).
    """
    analise = calcular_analise_telhado(telhado_cfg, z_topo_laje=z_ref_laje_topo)
    t = analise["tel"]
    z0 = float(analise["z_base"])
    num_aguas = t["num_aguas"]

    if not analise["aguas"]:
        return {
            "id": t["id"],
            "nome": t["nome"],
            "tipo_telha": t["tipo_telha"],
            "num_aguas": num_aguas,
            "direcao_queda": t["direcao_queda"],
            "faces": [],
            "oitoes": [],
            "arestas_contorno": [],
            "aguas_detalhes": [],
            "linha_cumeeira": [],
            "cumeeira_x": analise["rx"],
            "cumeeira_y": analise["ry"],
            "z_base": round(z0, 4),
            "z_base_min": round(z0, 4),
            "z_cumeeira": round(z0, 4),
            "h_cumeeira": 0.0,
            "inclinacao_efetiva_pct": 0.0,
            "inclinacao_resumo_txt": "0.0%",
        }

    poly_ef = analise["poly_ef"]
    minx, miny, maxx, maxy = analise["bounds_ef"]
    z_oitao_ref = float(analise["z_base_min"])

    faces_total = []
    oitoes_total = []
    arestas_total = []
    aguas_detalhes = []

    for agua in analise["aguas"]:
        z_fn = agua["z_fn"]
        faces_agua = []
        for sub in agua["polys_2d"]:
            if sub.area < 0.01:
                continue
            f_sub, o_sub, a_sub = _levantar_poligono_plano(sub, z_fn, z_oitao_ref)
            faces_total.extend(f_sub)
            faces_agua.extend(f_sub)
            oitoes_total.extend(o_sub)
            arestas_total.extend(a_sub)

        aguas_detalhes.append(
            {
                "codigo": agua["codigo"],
                "lado": agua["lado"],
                "z_cumeeira": agua["z_cumeeira"],
                "z_ponta": agua["z_ponta"],
                "desnivel_m": agua["desnivel_m"],
                "projecao_horiz_m": agua["projecao_horiz_m"],
                "comprimento_real_m": agua["comprimento_real_m"],
                "inclinacao_pct": agua["inclinacao_pct"],
                "angulo_graus": agua["angulo_graus"],
                "area_proj_m2": agua["area_proj_m2"],
                "area_real_m2": agua["area_real_m2"],
                "faces": faces_agua,
            }
        )

    oitoes_externos = []
    if t.get("incluir_oitoes", True):
        borda_ext = poly_ef.boundary
        for f_o in oitoes_total:
            xm_o = sum(p[0] for p in f_o) / len(f_o)
            ym_o = sum(p[1] for p in f_o) / len(f_o)
            if borda_ext.distance(Point(xm_o, ym_o)) <= 0.04:
                oitoes_externos.append(f_o)

    z_max_real = max([p[2] for f in faces_total for p in f] + [z0])
    z_min_real = min([p[2] for f in faces_total for p in f] + [z0])
    return {
        "id": t["id"],
        "nome": t["nome"],
        "tipo_telha": t["tipo_telha"],
        "num_aguas": num_aguas,
        "direcao_queda": t["direcao_queda"],
        "z_base": round(z0, 4),
        "z_base_min": round(z_min_real, 4),
        "z_cumeeira": round(z_max_real, 4),
        "h_cumeeira": round(max(0.0, z_max_real - z0), 4),
        "inclinacao_efetiva_pct": analise["inclinacao_efetiva_pct"],
        "inclinacao_resumo_txt": analise["inclinacao_resumo_txt"],
        "cumeeira_x": analise["rx"],
        "cumeeira_y": analise["ry"],
        "linha_cumeeira": analise["linha_cumeeira"],
        "aguas_detalhes": aguas_detalhes,
        "faces": faces_total,
        "oitoes": oitoes_externos,
        "arestas_contorno": arestas_total,
        "poligono_efetivo": [(round(c[0], 4), round(c[1], 4)) for c in list(poly_ef.exterior.coords)],
        "bounds_telhado": [round(minx, 4), round(miny, 4), round(maxx, 4), round(maxy, 4)],
    }

    def _aplicar_pano(regiao_clip: Polygon, z_fn):
        inter = poly_ef.intersection(regiao_clip)
        for sub in _iterar_poligonos_sh(inter):
            if sub.area < 0.04:
                continue
            f_sub, o_sub, a_sub = _levantar_poligono_plano(sub, z_fn, z0)
            faces_total.extend(f_sub)
            oitoes_total.extend(o_sub)
            arestas_total.extend(a_sub)

    pad = 1.0
    if num_aguas == "1 Água":
        if dir_queda == "Sul (-Y)":
            _aplicar_pano(poly_ef, lambda x, y: z0 + h_cum * (y - miny) / ly)
        elif dir_queda == "Norte (+Y)":
            _aplicar_pano(poly_ef, lambda x, y: z0 + h_cum * (maxy - y) / ly)
        elif dir_queda == "Leste (+X)":
            _aplicar_pano(poly_ef, lambda x, y: z0 + h_cum * (maxx - x) / lx)
        else:  # Oeste (-X)
            _aplicar_pano(poly_ef, lambda x, y: z0 + h_cum * (x - minx) / lx)

    elif num_aguas == "2 Águas":
        if "X" in dir_queda:
            reg_sul = box(minx - pad, miny - pad, maxx + pad, ym)
            reg_norte = box(minx - pad, ym, maxx + pad, maxy + pad)
            _aplicar_pano(reg_sul, lambda x, y: z0 + h_cum * (y - miny) / (ly / 2.0))
            _aplicar_pano(reg_norte, lambda x, y: z0 + h_cum * (maxy - y) / (ly / 2.0))
        else:
            reg_oeste = box(minx - pad, miny - pad, xm, maxy + pad)
            reg_leste = box(xm, miny - pad, maxx + pad, maxy + pad)
            _aplicar_pano(reg_oeste, lambda x, y: z0 + h_cum * (x - minx) / (lx / 2.0))
            _aplicar_pano(reg_leste, lambda x, y: z0 + h_cum * (maxx - x) / (lx / 2.0))

    else:  # 4 Águas
        if lx >= ly:
            d = ly / 2.0
            rx0, rx1 = minx + d, maxx - d
            reg_s = Polygon([(minx - pad, miny - pad), (maxx + pad, miny - pad), (rx1, ym), (rx0, ym)])
            reg_n = Polygon([(maxx + pad, maxy + pad), (minx - pad, maxy + pad), (rx0, ym), (rx1, ym)])
            reg_w = Polygon([(minx - pad, maxy + pad), (minx - pad, miny - pad), (rx0, ym)])
            reg_e = Polygon([(maxx + pad, miny - pad), (maxx + pad, maxy + pad), (rx1, ym)])
            _aplicar_pano(reg_s, lambda x, y: z0 + h_cum * (y - miny) / d)
            _aplicar_pano(reg_n, lambda x, y: z0 + h_cum * (maxy - y) / d)
            _aplicar_pano(reg_w, lambda x, y: z0 + h_cum * (x - minx) / d)
            _aplicar_pano(reg_e, lambda x, y: z0 + h_cum * (maxx - x) / d)
        else:
            d = lx / 2.0
            ry0, ry1 = miny + d, maxy - d
            reg_w = Polygon([(minx - pad, miny - pad), (xm, ry0), (xm, ry1), (minx - pad, maxy + pad)])
            reg_e = Polygon([(maxx + pad, maxy + pad), (xm, ry1), (xm, ry0), (maxx + pad, miny - pad)])
            reg_s = Polygon([(minx - pad, miny - pad), (maxx + pad, miny - pad), (xm, ry0)])
            reg_n = Polygon([(maxx + pad, maxy + pad), (minx - pad, maxy + pad), (xm, ry1)])
            _aplicar_pano(reg_w, lambda x, y: z0 + h_cum * (x - minx) / d)
            _aplicar_pano(reg_e, lambda x, y: z0 + h_cum * (maxx - x) / d)
            _aplicar_pano(reg_s, lambda x, y: z0 + h_cum * (y - miny) / d)
            _aplicar_pano(reg_n, lambda x, y: z0 + h_cum * (maxy - y) / d)

    oitoes_externos = []
    if t.get("incluir_oitoes", True):
        borda_ext = poly_ef.boundary
        for f_o in oitoes_total:
            xm_o = sum(p[0] for p in f_o) / len(f_o)
            ym_o = sum(p[1] for p in f_o) / len(f_o)
            if borda_ext.distance(Point(xm_o, ym_o)) <= 0.04:
                oitoes_externos.append(f_o)

    z_max_real = max([p[2] for f in faces_total for p in f] + [z0])
    return {
        "id": t["id"],
        "nome": t["nome"],
        "tipo_telha": tipo_telha,
        "num_aguas": num_aguas,
        "direcao_queda": dir_queda,
        "z_base": round(z0, 3),
        "z_cumeeira": round(z_max_real, 3),
        "h_cumeeira": round(max(0.0, z_max_real - z0), 3),
        "inclinacao_efetiva_pct": round(incl_ef, 1),
        "faces": faces_total,
        "oitoes": oitoes_externos,
        "arestas_contorno": arestas_total,
        "poligono_efetivo": [(round(c[0], 4), round(c[1], 4)) for c in list(poly_ef.exterior.coords)],
        "bounds_telhado": [round(minx, 4), round(miny, 4), round(maxx, 4), round(maxy, 4)],
    }


def gerar_geometria_telhados(dados: dict, cfg_global: dict, z_base_padrao: float) -> dict:
    """
    Gera a geometria 3D de todos os telhados ativos (múltiplas polilinhas fechadas).
    Se não houver polilinhas e o fallback global `cfg_global['telhado']` estiver ativo, gera o telhado fallback.
    """
    lista_cfg = [t for t in dados.get("telhados", []) if t.get("ativo", True)]

    if not lista_cfg and not dados.get("telhados"):
        tcfg = cfg_global.get("telhado", {})
        if tcfg.get("tipo_geometria", "Sem Telhado") != "Sem Telhado":
            b = dados.get("bounds_gerais", [0.0, 0.0, 8.0, 6.0])
            fb = normalizar_telhado_dict(
                {
                    "id": "TEL_01",
                    "ativo": True,
                    "nome": "Telhado Geral",
                    "bounds": b,
                    "poligono": [(b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3]), (b[0], b[1])],
                    "tipo_telha": tcfg.get("tipo_telha", "Telha Colonial"),
                    "tipo_geometria": tcfg.get("tipo_geometria", "2 Águas (Cumeeira X)"),
                    "direcao_queda": tcfg.get("direcao_queda", ""),
                    "modo_altura": tcfg.get("modo_altura", "Por Inclinação (%)"),
                    "inclinacao_pct": float(tcfg.get("inclinacao_pct", 30.0)),
                    "altura_cumeeira": float(tcfg.get("altura_cumeeira", 1.20)),
                    "beiral": float(tcfg.get("beiral", 0.00)),
                    "z_base": z_base_padrao,
                    "incluir_oitoes": True,
                },
                z_topo_laje=z_base_padrao,
                idx=1,
            )
            lista_cfg = [fb]

    resultados = []
    todas_faces = []
    todos_oitoes = []

    for t_cfg in lista_cfg:
        res = gerar_geometria_um_telhado(t_cfg, z_base_padrao)
        if res["faces"]:
            resultados.append(res)
            todas_faces.extend(res["faces"])
            todos_oitoes.extend(res["oitoes"])

    if not resultados:
        return {
            "lista": [],
            "faces": [],
            "oitoes": [],
            "z_base": z_base_padrao,
            "z_cumeeira": z_base_padrao,
            "h_cumeeira": 0.0,
            "tipo_telha": "Telha Colonial",
            "tipo_geometria": "Sem Telhado",
        }

    return {
        "lista": resultados,
        "faces": todas_faces,
        "oitoes": todos_oitoes,
        "z_base": round(min(r.get("z_base_min", r["z_base"]) for r in resultados), 4),
        "z_cumeeira": round(max(r["z_cumeeira"] for r in resultados), 4),
        "h_cumeeira": round(max(r["h_cumeeira"] for r in resultados), 4),
        "tipo_telha": resultados[0]["tipo_telha"],
        "tipo_geometria": resultados[0]["num_aguas"],
    }


def _reajustar_p1_p2_por_largura(p1_v, p2_v, largura_nova: float):
    cx = 0.5 * (p1_v[0] + p2_v[0])
    cy = 0.5 * (p1_v[1] + p2_v[1])
    dx, dy = p2_v[0] - p1_v[0], p2_v[1] - p1_v[1]
    L = math.hypot(dx, dy)
    if L < 1e-4 or abs(L - largura_nova) < 0.002:
        return tuple(p1_v), tuple(p2_v)
    ux, uy = dx / L, dy / L
    hl = largura_nova / 2.0
    return (cx - ux * hl, cy - uy * hl), (cx + ux * hl, cy + uy * hl)


def construir_modelo_3d(dados: dict, cfg_global: dict) -> dict:
    z_piso_base = float(cfg_global.get("nivel_piso_base", 0.0))
    esp_laje_piso = float(cfg_global.get("espessura_laje_piso", 0.12))
    z_laje_sup = float(cfg_global.get("nivel_laje_sup", 2.90))
    esp_laje_sup = float(cfg_global.get("espessura_laje_sup", 0.12))

    amb_por_nome = {a["nome"]: a for a in dados.get("ambientes", [])}
    paredes_segs = [((w["x1"], w["y1"]), (w["x2"], w["y2"])) for w in dados.get("paredes", [])]

    malhas = {
        "paredes": [],
        "vergas": [],
        "portas": [],
        "soleiras": [],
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
        "telhado": [],
        "telhado_oitoes": [],
    }
    contornos_base = []
    quadros_portas = []
    quadros_janelas = []

    superficies_tel = preparar_superficies_telhados(dados, cfg_global, z_topo_laje=z_laje_sup + esp_laje_sup)

    def _add_prisma_recortado(chave_malha: str, pa, pb, off_v, z_bot: float, z_top: float, esp_orientada: float | None = None):
        for sa, sb, zb, zta, ztb in recortar_segmento_vertical_por_telhados(pa, pb, z_bot, z_top, superficies_tel):
            if esp_orientada is not None:
                malhas[chave_malha].append(_prisma_retangular_inclinado(sa, sb, esp_orientada, zb, zta, ztb))
            else:
                malhas[chave_malha].append(_prisma_por_offset_inclinado(sa, sb, off_v, zb, zta, ztb))

    for p1, p2 in paredes_segs:
        for sa, sb, zb, zta, ztb in recortar_segmento_vertical_por_telhados(p1, p2, z_piso_base, z_laje_sup, superficies_tel):
            malhas["paredes"].append(_painel_vertical_inclinado(sa, sb, zb, zta, ztb))
        contornos_base.append((p1, p2, z_piso_base))

    for esq in dados.get("esquadrias", []):
        p1_v, p2_v = _reajustar_p1_p2_por_largura(esq["p1_vao"], esq["p2_vao"], float(esq["largura"]))
        off_pad = tuple(esq.get("offset_norm", (0.0, 0.075)))
        ext_max = float(esq.get("ext_verga", 0.30))
        alt_verga = float(esq.get("alt_verga", 0.10))

        p1_ext, p2_ext, _, _, off_n = calcular_extensao_verga_na_parede(
            p1_v, p2_v, paredes_segs, max_ext=ext_max, offset_padrao=off_pad
        )
        esq["p1_ext"] = list(p1_ext)
        esq["p2_ext"] = list(p2_ext)
        esq["offset_norm"] = list(off_n)

        amb = amb_por_nome.get(esq.get("ambiente", ""), {})
        z_ref = float(amb.get("nivel_piso", z_piso_base))
        eh_porta = esq.get("tipo") == "Porta"

        peit = float(esq.get("peitoril", 0.0))
        sol = float(esq.get("soleira", 0.02)) if eh_porta else 0.0
        alt_vao = float(esq.get("altura", 2.10 if eh_porta else 1.20))

        z_inf = z_ref + (sol if eh_porta else peit)
        z_sup_raw = min(z_laje_sup, z_inf + alt_vao)

        z_teto_vao = z_laje_sup
        if superficies_tel:
            pts_vao = [p1_v, p2_v, (0.5 * (p1_v[0] + p2_v[0]), 0.5 * (p1_v[1] + p2_v[1]))]
            zs_t_v = [consultar_cota_telhado_no_ponto(px, py, superficies_tel) for px, py in pts_vao]
            zs_t_v = [zv for zv in zs_t_v if zv is not None]
            if zs_t_v:
                z_teto_vao = min(z_laje_sup, min(zs_t_v))
        z_sup = min(z_sup_raw, z_teto_vao)

        rot_peit = f"Soleira: {sol:.2f}m" if eh_porta else f"Peitoril: {peit:.2f}m"
        item_quadro = {
            "id": esq["id"],
            "p1": p1_v,
            "p2": p2_v,
            "z0": z_inf,
            "z1": max(z_inf + 0.02, z_sup),
            "info": (
                f"<b>{esq['id']} ({esq['tipo']})</b><br>"
                f"Ambiente: {esq.get('ambiente') or '(Sem ambiente)'}<br>"
                f"Larg: {esq['largura']:.2f}m | Alt: {alt_vao:.2f}m | {rot_peit}<br>"
                f"<i>Clique na linha para editar</i>"
            ),
        }
        if eh_porta:
            quadros_portas.append(item_quadro)
            if sol > 0.002:
                _add_prisma_recortado("soleiras", p1_v, p2_v, off_n, z_ref, z_ref + sol)
            _add_prisma_recortado("portas", p1_v, p2_v, off_n, z_inf, z_sup_raw, esp_orientada=0.04)
        else:
            quadros_janelas.append(item_quadro)
            _add_prisma_recortado("janelas", p1_v, p2_v, off_n, z_inf, z_sup_raw, esp_orientada=0.05)

        if not eh_porta and peit >= 0.15 and alt_verga > 0.005:
            z_base_cv = max(z_piso_base, z_inf - alt_verga)
            _add_prisma_recortado("vergas", p1_ext, p2_ext, off_n, z_base_cv, z_inf)
            if z_base_cv > z_piso_base + 0.01:
                _add_prisma_recortado("paredes", p1_v, p2_v, off_n, z_piso_base, z_base_cv)
        elif z_inf > z_piso_base + 0.01 and not eh_porta:
            _add_prisma_recortado("paredes", p1_v, p2_v, off_n, z_piso_base, z_inf)

        if z_sup_raw < z_laje_sup - 0.01:
            z_topo_vg = min(z_laje_sup, z_sup_raw + alt_verga)
            if alt_verga > 0.005 and z_topo_vg > z_sup_raw + 0.005:
                _add_prisma_recortado("vergas", p1_ext, p2_ext, off_n, z_sup_raw, z_topo_vg)
            if z_laje_sup > z_topo_vg + 0.01:
                _add_prisma_recortado("paredes", p1_v, p2_v, off_n, z_topo_vg, z_laje_sup)

    for pil in dados.get("pilares", []):
        cx, cy = pil["cx"], pil["cy"]
        hx, hy = pil["bx"] / 2.0, pil["by"] / 2.0
        malhas["pilares"].append(_prisma_pilar_recortado(cx - hx, cy - hy, cx + hx, cy + hy, z_piso_base, z_laje_sup, superficies_tel))

    for vg in dados.get("vigas", []):
        z0_v = z_piso_base + float(vg["altura_fundo_piso"])
        z1_v = z0_v + float(vg["altura"])
        malhas["vigas"].append(
            _prisma_retangular_orientado((vg["x1"], vg["y1"]), (vg["x2"], vg["y2"]), float(vg["largura"]), z0_v, z1_v)
        )

    bminx, bminy, bmaxx, bmaxy = dados.get("bounds_gerais", [0, 0, 8, 6])
    malhas["laje_piso"].append(
        _prisma_eixo_alinhado(bminx - 0.15, bminy - 0.15, bmaxx + 0.15, bmaxy + 0.15, z_piso_base - esp_laje_piso, z_piso_base)
    )
    malhas["laje_sup"].append(
        _prisma_eixo_alinhado(bminx - 0.15, bminy - 0.15, bmaxx + 0.15, bmaxy + 0.15, z_laje_sup, z_laje_sup + esp_laje_sup)
    )

    rotulos_ambientes = []
    for amb in dados.get("ambientes", []):
        z_p_amb = float(amb.get("nivel_piso", 0.0))
        tem_gesso = bool(amb.get("tem_gesso", True))
        alt_gesso = float(amb.get("altura_gesso", 2.60))
        if tem_gesso:
            z_g0 = z_p_amb + alt_gesso
            esp_g = float(amb.get("espessura_gesso", 0.015))
            malhas["gesso"].append(_poligono_extrusao_quads(amb["poligono"], z_g0, z_g0 + esp_g))
        rotulos_ambientes.append(
            {
                "id": amb["id"],
                "nome": amb["nome"],
                "x": float(amb["cx"]),
                "y": float(amb["cy"]),
                "z": z_p_amb + 0.05,
                "area": float(amb.get("area", 0.0)),
                "nivel_piso": z_p_amb,
                "tem_gesso": tem_gesso,
                "altura_gesso": alt_gesso,
            }
        )

    pontos_eletrica = []
    for el in dados.get("eletrica", []):
        amb = amb_por_nome.get(el.get("ambiente", ""), {})
        z_ref = float(amb.get("nivel_piso", z_piso_base))
        alt_m = float(el.get("altura_m", 0.30))
        zc = z_ref + alt_m
        caixa = el.get("caixa", "4x2")
        funcao = el.get("funcao", "Tomada Simples")
        larg = 0.12 if caixa == "4x4" else 0.075
        alt = 0.12
        malhas["eletrica"].append(
            _prisma_eixo_alinhado(el["x"] - larg / 2.0, el["y"] - 0.04, el["x"] + larg / 2.0, el["y"] + 0.04, zc - alt / 2.0, zc + alt / 2.0)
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
                    f"<b>⚡ {el['id']} ({caixa})</b><br>"
                    f"Função: {funcao}<br>"
                    f"Ambiente: {el.get('ambiente') or '(Sem ambiente)'}<br>"
                    f"Altura do Piso: {alt_m:.2f}m (Cota Z: {zc:+.2f}m)<br>"
                    f"<i>Clique na caixa para editar</i>"
                ),
            }
        )

    mov_3d = mmov.gerar_malhas_3d_moveis(dados.get("moveis", []))
    malhas["moveis"] = mov_3d["malhas"]["moveis"]
    malhas["bancadas"] = mov_3d["malhas"]["bancadas"]
    malhas["moveis_internos"] = mov_3d["malhas"]["moveis_internos"]
    pontos_moveis = mov_3d["pontos_moveis"]
    telhado_info = gerar_geometria_telhados(dados, cfg_global, z_base_padrao=z_laje_sup + esp_laje_sup)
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
    }


def _combinar_para_plotly_mesh(lista_prismas: list):
    xs, ys, zs = [], [], []
    ii, jj, kk = [], [], []
    edge_x, edge_y, edge_z = [], [], []
    offset = 0

    for verts, quads in lista_prismas:
        if not verts or not quads:
            continue
        for vx, vy, vz in verts:
            xs.append(vx)
            ys.append(vy)
            zs.append(vz)
        arestas_vistas = set()
        for q in quads:
            a, b, c, d = q
            ii.append(offset + a)
            jj.append(offset + b)
            kk.append(offset + c)
            if c != d:
                ii.append(offset + a)
                jj.append(offset + c)
                kk.append(offset + d)
                lados = [(a, b), (b, c), (c, d), (d, a)]
            else:
                lados = [(a, b), (b, c), (c, a)]
            for u, v in lados:
                chave = (min(u, v), max(u, v))
                if chave not in arestas_vistas:
                    arestas_vistas.add(chave)
                    edge_x.extend([verts[u][0], verts[v][0], None])
                    edge_y.extend([verts[u][1], verts[v][1], None])
                    edge_z.extend([verts[u][2], verts[v][2], None])
        offset += len(verts)

    return xs, ys, zs, ii, jj, kk, edge_x, edge_y, edge_z


def _amostrar_retangulo_3d(p1, p2, z0: float, z1: float, n_div: int = 6):
    cantos = [
        (p1[0], p1[1], z0),
        (p2[0], p2[1], z0),
        (p2[0], p2[1], z1),
        (p1[0], p1[1], z1),
        (p1[0], p1[1], z0),
    ]
    xs, ys, zs = [], [], []
    for i in range(4):
        a, b = cantos[i], cantos[i + 1]
        for k in range(n_div):
            t = k / float(n_div)
            xs.append(a[0] + (b[0] - a[0]) * t)
            ys.append(a[1] + (b[1] - a[1]) * t)
            zs.append(a[2] + (b[2] - a[2]) * t)
    xs.append(cantos[0][0])
    ys.append(cantos[0][1])
    zs.append(cantos[0][2])
    return xs, ys, zs


def criar_figura_3d_plotly(modelo_3d: dict, plano_corte: dict | None = None) -> go.Figure:
    malhas = modelo_3d["malhas"]
    fig = go.Figure()

    xs, ys, zs, ii, jj, kk, ex, ey, ez = _combinar_para_plotly_mesh(malhas.get("paredes", []))
    if xs:
        fig.add_trace(
            go.Mesh3d(
                x=xs, y=ys, z=zs, i=ii, j=jj, k=kk,
                color="#94a3b8", opacity=0.22,
                name="Paredes 3D (Faces Raio-X)",
                legendgroup="paredes_3d",
                flatshading=True, hoverinfo="skip",
            )
        )
        fig.add_trace(
            go.Scatter3d(
                x=ex, y=ey, z=ez, mode="lines",
                line=dict(color="rgba(71, 85, 105, 0.55)", width=1.6),
                name="Paredes 3D (Wireframe)",
                legendgroup="paredes_wire", hoverinfo="skip",
            )
        )

    bx, by, bz = [], [], []
    for p1, p2, zb in modelo_3d.get("contornos_base", []):
        bx.extend([p1[0], p2[0], None])
        by.extend([p1[1], p2[1], None])
        bz.extend([zb, zb, None])
    if bx:
        fig.add_trace(
            go.Scatter3d(
                x=bx, y=by, z=bz, mode="lines",
                line=dict(color="#1e293b", width=3.2),
                name="Contorno das Paredes (Base)",
                hoverinfo="skip",
            )
        )

    vxs, vys, vzs, vii, vjj, vkk, vex, vey, vez = _combinar_para_plotly_mesh(malhas.get("vergas", []))
    if vxs:
        fig.add_trace(
            go.Mesh3d(
                x=vxs, y=vys, z=vzs, i=vii, j=vjj, k=vkk,
                color="#475569", opacity=0.55,
                name="Vergas e Contravergas (10cm | +30cm)",
                legendgroup="vergas_3d",
                flatshading=True, hoverinfo="skip",
            )
        )
        fig.add_trace(
            go.Scatter3d(
                x=vex, y=vey, z=vez, mode="lines",
                line=dict(color="#334155", width=2.0),
                legendgroup="vergas_3d", showlegend=False, hoverinfo="skip",
            )
        )

    for lista_q, cor_q, nome_q in [
        (modelo_3d.get("quadros_portas", []), "#d97706", "Vãos de Porta (3D)"),
        (modelo_3d.get("quadros_janelas", []), "#0284c7", "Vãos de Janela (3D)"),
    ]:
        qx, qy, qz, qtxt, qcd = [], [], [], [], []
        for q in lista_q:
            rxs, rys, rzs = _amostrar_retangulo_3d(q["p1"], q["p2"], q["z0"], q["z1"], n_div=6)
            qx.extend(rxs + [None])
            qy.extend(rys + [None])
            qz.extend(rzs + [None])
            qtxt.extend([q["info"]] * len(rxs) + [""])
            qcd.extend([f"ESQ:{q['id']}"] * len(rxs) + [""])
        if qx:
            fig.add_trace(
                go.Scatter3d(
                    x=qx, y=qy, z=qz, mode="lines",
                    line=dict(color=cor_q, width=4.5),
                    name=nome_q,
                    customdata=qcd,
                    hovertext=qtxt,
                    hoverinfo="text",
                )
            )

    rots_amb = modelo_3d.get("rotulos_ambientes", [])
    if rots_amb:
        fig.add_trace(
            go.Scatter3d(
                x=[a["x"] for a in rots_amb],
                y=[a["y"] for a in rots_amb],
                z=[a["z"] for a in rots_amb],
                mode="markers+text",
                text=[a["nome"] for a in rots_amb],
                textposition="top center",
                textfont=dict(color="#0f172a", size=10),
                marker=dict(size=9, color="#0ea5e9", symbol="diamond", line=dict(color="#0369a1", width=1)),
                customdata=[f"AMB:{a['id']}" for a in rots_amb],
                hovertext=[
                    f"<b>{a['nome']}</b> ({a['area']:.2f} m²)<br>"
                    f"Piso: {a['nivel_piso']:+.2f}m | "
                    f"{'Forro Gesso: ' + format(a['altura_gesso'], '.2f') + 'm' if a.get('tem_gesso', True) else 'Sem forro de gesso'}<br>"
                    f"<i>Clique para renomear/editar ambiente</i>"
                    for a in rots_amb
                ],
                hoverinfo="text",
                name="Ambientes (Clique p/ Editar)",
            )
        )

    camadas_extras = [
        ("soleiras", "Soleiras de Portas", "#6d4c41", 0.75, "#4e342e", 1.2, True),
        ("pilares", "Pilares Estruturais", "#334155", 0.70, "#1e293b", 2.0, True),
        ("vigas", "Vigas Estruturais", "#8d6e63", 0.55, "#4e342e", 1.8, True),
        ("gesso", "Forro de Gesso (1,5 cm)", "#e0f7fa", 0.22, "#00acc1", 1.0, "legendonly"),
        ("laje_piso", "Laje de Piso", "#cbd5e1", 0.30, "#64748b", 1.0, True),
        ("laje_sup", "Laje Superior", "#b0bec5", 0.18, "#607d8b", 1.0, "legendonly"),
        ("eletrica", "Caixas Elétricas (4x2 / 4x4)", "#e53935", 0.85, "#b71c1c", 2.0, True),
        ("moveis", "Móveis / Marcenaria (Portas e Caixaria)", "#a1887f", 0.72, "#5d4037", 1.6, True),
        ("bancadas", "Bancadas / Tampos", "#607d8b", 0.82, "#263238", 1.8, True),
        ("moveis_internos", "Marcenaria Interna (Prat. / Gavetas)", "#ffb74d", 0.45, "#ef6c00", 1.2, "legendonly"),
    ]

    for chave, nome_leg, cor, opac, cor_borda, larg_borda, vis in camadas_extras:
        cxs, cys, czs, cii, cjj, ckk, cex, cey, cez = _combinar_para_plotly_mesh(malhas.get(chave, []))
        if not cxs:
            continue
        fig.add_trace(
            go.Mesh3d(
                x=cxs, y=cys, z=czs, i=cii, j=cjj, k=ckk,
                color=cor, opacity=opac,
                name=nome_leg, legendgroup=chave, visible=vis,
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
    pts_ele = modelo_3d.get("pontos_eletrica", [])
    if pts_ele:
        fig.add_trace(
            go.Scatter3d(
                x=[p["x"] for p in pts_ele],
                y=[p["y"] for p in pts_ele],
                z=[p["z"] for p in pts_ele],
                mode="markers",
                marker=dict(
                    size=15,
                    color="#ff1744",
                    symbol="square",
                    line=dict(color="#fde047", width=1.5),
                ),
                customdata=[f"ELE:{p['id']}" for p in pts_ele],
                hovertext=[p["info"] for p in pts_ele],
                hoverinfo="text",
                legendgroup="eletrica",
                showlegend=False,
                name="Caixas Elétricas (Clique p/ Editar)",
            )
        )

    pts_mov = modelo_3d.get("pontos_moveis", [])
    if pts_mov:
        fig.add_trace(
            go.Scatter3d(
                x=[p["x"] for p in pts_mov],
                y=[p["y"] for p in pts_mov],
                z=[p["z"] for p in pts_mov],
                mode="markers",
                marker=dict(
                    size=8,
                    color="#10b981",
                    symbol="diamond",
                    line=dict(color="#fef08a", width=1.6),
                ),
                customdata=[f"MOV:{p['id']}" for p in pts_mov],
                hovertext=[p["info"] for p in pts_mov],
                hoverinfo="text",
                legendgroup="moveis",
                showlegend=False,
                name="Móveis (Clique p/ Editar)",
            )
        )
    
    # Múltiplos Telhados (cada telhado com seu legendgroup individual para ocultar/exibir separado)
    lista_telhados = modelo_3d.get("telhado_info", {}).get("lista", [])
    if lista_telhados:
        for t_res in lista_telhados:
            tipo_telha = t_res.get("tipo_telha", "Telha Colonial")
            cor_telha = "#bf5b37" if "Colonial" in tipo_telha else ("#607d8b" if "Trapezoidal" in tipo_telha else "#90a4ae")
            cor_borda = "#5d2906" if "Colonial" in tipo_telha else "#263238"
            grp_tel = f"tel_{t_res['id']}"

            tx, ty, tz, ti, tj, tk = [], [], [], [], [], []
            off = 0
            for f in t_res.get("faces", []):
                for p in f:
                    tx.append(p[0]); ty.append(p[1]); tz.append(p[2])
                ti.append(off); tj.append(off + 1); tk.append(off + 2)
                if len(f) == 4:
                    ti.append(off); tj.append(off + 2); tk.append(off + 3)
                off += len(f)

            resumo_incl_3d = t_res.get("inclinacao_resumo_txt", f"{t_res['inclinacao_efetiva_pct']:.1f}%")
            linhas_ag_3d = "<br>".join(
                f"• {ag['lado']}: i={ag['inclinacao_pct']:.2f}% | Ponta Z={ag['z_ponta']:.4f}m | L_real={ag['comprimento_real_m']:.4f}m"
                for ag in t_res.get("aguas_detalhes", [])
            )
            rot_t = f"Telhado: {t_res['id']} ({t_res['num_aguas']} • {resumo_incl_3d})"
            hover_t = (
                f"<b>{t_res['id']} — {t_res['nome']}</b><br>"
                f"{tipo_telha} | {t_res['num_aguas']} | Queda: {t_res['direcao_queda']}<br>"
                f"Base Z: +{t_res['z_base']:.4f}m | Cumeeira Z: +{t_res['z_cumeeira']:.4f}m (h={t_res['h_cumeeira']:.4f}m)<br>"
                f"Cumeeira (X, Y): ({t_res.get('cumeeira_x', 0.0):.4f}, {t_res.get('cumeeira_y', 0.0):.4f})<br>"
                f"{linhas_ag_3d}"
            )
            if tx:
                fig.add_trace(
                    go.Mesh3d(
                        x=tx, y=ty, z=tz, i=ti, j=tj, k=tk,
                        color=cor_telha, opacity=0.45,
                        name=rot_t, legendgroup=grp_tel,
                        showlegend=True, flatshading=True,
                        hovertext=hover_t, hoverinfo="text",
                    )
                )

            ax, ay, az = [], [], []
            for pa, pb in t_res.get("arestas_contorno", []):
                ax.extend([pa[0], pb[0], None])
                ay.extend([pa[1], pb[1], None])
                az.extend([pa[2], pb[2], None])
            if ax:
                fig.add_trace(
                    go.Scatter3d(
                        x=ax, y=ay, z=az, mode="lines",
                        line=dict(color=cor_borda, width=2.4),
                        legendgroup=grp_tel, showlegend=False, hoverinfo="skip",
                    )
                )

            ox, oy, oz, oi, oj, ok = [], [], [], [], [], []
            off_o = 0
            for f in t_res.get("oitoes", []):
                for p in f:
                    ox.append(p[0]); oy.append(p[1]); oz.append(p[2])
                oi.append(off_o); oj.append(off_o + 1); ok.append(off_o + 2)
                if len(f) == 4:
                    oi.append(off_o); oj.append(off_o + 2); ok.append(off_o + 3)
                off_o += len(f)
            if ox:
                fig.add_trace(
                    go.Mesh3d(
                        x=ox, y=oy, z=oz, i=oi, j=oj, k=ok,
                        color="#94a3b8", opacity=0.25,
                        legendgroup=grp_tel, showlegend=False, flatshading=True, hoverinfo="skip",
                    )
                )

    if plano_corte:
        x1, y1 = plano_corte["x1"], plano_corte["y1"]
        x2, y2 = plano_corte["x2"], plano_corte["y2"]
        z_max = modelo_3d["telhado_info"].get("z_cumeeira", 3.5) + 0.4
        fig.add_trace(
            go.Mesh3d(
                x=[x1, x2, x2, x1], y=[y1, y2, y2, y1], z=[-0.2, -0.2, z_max, z_max],
                i=[0, 0], j=[1, 2], k=[2, 3],
                color="#00e676", opacity=0.18,
                name=f"Plano Ativo: {plano_corte.get('nome', 'Corte')}",
                visible="legendonly", hoverinfo="skip",
            )
        )
        xm, ym = 0.5 * (x1 + x2), 0.5 * (y1 + y2)
        nx, ny = plano_corte["nx"], plano_corte["ny"]
        fig.add_trace(
            go.Scatter3d(
                x=[xm, xm + nx * 1.2], y=[ym, ym + ny * 1.2], z=[1.2, 1.2],
                mode="lines+markers", line=dict(color="#00c853", width=6),
                marker=dict(size=[3, 7], color="#00c853"),
                name="Direção da Vista/Corte", hoverinfo="skip",
            )
        )

    all_x, all_y, all_z = [], [], []
    for tr in fig.data:
        for seq, dest in (
            (getattr(tr, "x", None), all_x),
            (getattr(tr, "y", None), all_y),
            (getattr(tr, "z", None), all_z),
        ):
            if seq is None:
                continue
            for v in seq:
                if isinstance(v, (int, float)) and math.isfinite(v):
                    dest.append(float(v))

    if all_x and all_y and all_z:
        pad_xy, pad_z = 0.50, 0.30
        xr = [round(min(all_x) - pad_xy, 3), round(max(all_x) + pad_xy, 3)]
        yr = [round(min(all_y) - pad_xy, 3), round(max(all_y) + pad_xy, 3)]
        zr = [round(min(all_z) - pad_z, 3), round(max(all_z) + pad_z, 3)]
        dx_b = max(0.5, xr[1] - xr[0])
        dy_b = max(0.5, yr[1] - yr[0])
        dz_b = max(0.5, zr[1] - zr[0])
        ref_b = max(dx_b, dy_b, dz_b)
        scene_cfg = dict(
            uirevision="manter_camera_3d_vistas",
            aspectmode="manual",
            aspectratio=dict(
                x=round(dx_b / ref_b, 4),
                y=round(dy_b / ref_b, 4),
                z=round(dz_b / ref_b, 4),
            ),
            bgcolor="#f8fafc",
            xaxis=dict(title="X (m)", range=xr, autorange=False, backgroundcolor="#f1f5f9", gridcolor="#cbd5e1"),
            yaxis=dict(title="Y (m)", range=yr, autorange=False, backgroundcolor="#f1f5f9", gridcolor="#cbd5e1"),
            zaxis=dict(title="Z (m)", range=zr, autorange=False, backgroundcolor="#e2e8f0", gridcolor="#cbd5e1"),
        )
    else:
        scene_cfg = dict(
            uirevision="manter_camera_3d_vistas",
            aspectmode="data",
            bgcolor="#f8fafc",
            xaxis=dict(title="X (m)", backgroundcolor="#f1f5f9", gridcolor="#cbd5e1"),
            yaxis=dict(title="Y (m)", backgroundcolor="#f1f5f9", gridcolor="#cbd5e1"),
            zaxis=dict(title="Z (m)", backgroundcolor="#e2e8f0", gridcolor="#cbd5e1"),
        )

    fig.update_layout(
        uirevision="manter_camera_3d_vistas",
        scene=scene_cfg,
        paper_bgcolor="#ffffff",
        margin=dict(l=0, r=0, t=10, b=0),
        height=680,
        legend=dict(
            title=dict(text="<b>Camadas 3D (Clique p/ Ocultar):</b>", font=dict(color="#ffffff", size=12)),
            bgcolor="rgba(15, 23, 42, 0.92)",
            bordercolor="#475569",
            borderwidth=1,
            font=dict(color="#f8fafc", size=11),
            x=0.99, y=0.99, xanchor="right", yanchor="top",
        ),
    )
    return fig


def exportar_maquete_3d_dxf(modelo_3d: dict) -> bytes:
    """Exporta a maquete 3D em DXF (3DFACE quadriláteros de vértices mínimos + múltiplos telhados)."""
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    mapa_layers = {
        "paredes": ("3D_PAREDES", 7),
        "vergas": ("3D_VERGAS_CONTRAVERGAS", 8),
        "portas": ("3D_PORTAS", 30),
        "soleiras": ("3D_SOLEIRAS", 42),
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
    }

    for layer, cor in list(mapa_layers.values()) + [("3D_TELHADO", 14), ("3D_TELHADO_OITOES", 8)]:
        doc.layers.add(layer, color=cor)

    malhas = modelo_3d["malhas"]
    for chave, (layer, _) in mapa_layers.items():
        for verts, quads in malhas.get(chave, []):
            for q in quads:
                pts = [verts[i] for i in q]
                msp.add_3dface(pts, dxfattribs={"layer": layer})

    for face in malhas.get("telhado", []):
        pts = list(face) if len(face) == 4 else [face[0], face[1], face[2], face[2]]
        msp.add_3dface(pts, dxfattribs={"layer": "3D_TELHADO"})

    for face in malhas.get("telhado_oitoes", []):
        pts = list(face) if len(face) == 4 else [face[0], face[1], face[2], face[2]]
        msp.add_3dface(pts, dxfattribs={"layer": "3D_TELHADO_OITOES"})

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")


def _ifc_guid() -> str:
    chars = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$"
    n = uuid.uuid4().int
    out = []
    for _ in range(22):
        out.append(chars[n % 64])
        n //= 64
    return "".join(out)


def exportar_maquete_ifc4(dados: dict, cfg_global: dict, modelo_3d: dict) -> bytes:
    """Exporta IFC4 (ISO-10303-21) nativo com paredes, esquadrias, vergas, estrutura, gesso e múltiplos telhados (IFCROOF)."""
    linhas = []
    nid = [1]

    def add(texto: str) -> int:
        idx = nid[0]
        nid[0] += 1
        linhas.append(f"#{idx}={texto};")
        return idx

    owner = add("IFCOWNERHISTORY(#2,#5,$,.NOCHANGE.,$,$,$,0)")
    add("IFCPERSONANDORGANIZATION(#3,#4,$)")
    add("IFCPERSON($,'Arquiteto','BIM',$,$,$,$,$)")
    add("IFCORGANIZATION($,'Gerador Vistas BIM',$,$,$)")
    add("IFCAPPLICATION(#4,'2.2','Gerador Vistas 3D & IFC','GV3D')")

    orig = add("IFCCARTESIANPOINT((0.,0.,0.))")
    dir_z = add("IFCDIRECTION((0.,0.,1.))")
    dir_x = add("IFCDIRECTION((1.,0.,0.))")
    ax_world = add(f"IFCAXIS2PLACEMENT3D(#{orig},#{dir_z},#{dir_x})")
    ctx = add(f"IFCGEOMETRICREPRESENTATIONCONTEXT($,'Model',3,1.E-5,#{ax_world},$)")
    subctx = add(f"IFCGEOMETRICREPRESENTATIONSUBCONTEXT('Body','Model',*,*,*,*,#{ctx},$,.MODEL_VIEW.,$)")

    u_len = add("IFCSIUNIT(*,.LENGTHUNIT.,$,.METRE.)")
    u_area = add("IFCSIUNIT(*,.AREAUNIT.,$,.SQUARE_METRE.)")
    u_vol = add("IFCSIUNIT(*,.VOLUMEUNIT.,$,.CUBIC_METRE.)")
    u_assign = add(f"IFCUNITASSIGNMENT((#{u_len},#{u_area},#{u_vol}))")

    proj = add(f"IFCPROJECT('{_ifc_guid()}',#{owner},'Projeto Arquitetonico BIM',$,$,$,$,(#{ctx}),#{u_assign})")
    pl_site = add(f"IFCLOCALPLACEMENT($,#{ax_world})")
    site = add(f"IFCSITE('{_ifc_guid()}',#{owner},'Terreno',$,$,#{pl_site},$,$,.ELEMENT.,$,$,$,$,$)")
    pl_bldg = add(f"IFCLOCALPLACEMENT(#{pl_site},#{ax_world})")
    bldg = add(f"IFCBUILDING('{_ifc_guid()}',#{owner},'Edificacao',$,$,#{pl_bldg},$,$,.ELEMENT.,$,$,$)")
    pl_st = add(f"IFCLOCALPLACEMENT(#{pl_bldg},#{ax_world})")
    storey = add(f"IFCBUILDINGSTOREY('{_ifc_guid()}',#{owner},'Pavimento Terreo',$,$,#{pl_st},$,$,.ELEMENT.,0.)")

    add(f"IFCRELAGGREGATES('{_ifc_guid()}',#{owner},$,$,#{proj},(#{site}))")
    add(f"IFCRELAGGREGATES('{_ifc_guid()}',#{owner},$,$,#{site},(#{bldg}))")
    add(f"IFCRELAGGREGATES('{_ifc_guid()}',#{owner},$,$,#{bldg},(#{storey}))")

    elementos = []

    def criar_extrusao_retangular(cx, cy, z0, lx, ly, altura, ang_rad=0.0):
        c_pt = add(f"IFCCARTESIANPOINT(({cx:.4f},{cy:.4f},{z0:.4f}))")
        dx_r = add(f"IFCDIRECTION(({math.cos(ang_rad):.6f},{math.sin(ang_rad):.6f},0.))")
        ax3 = add(f"IFCAXIS2PLACEMENT3D(#{c_pt},#{dir_z},#{dx_r})")
        pl = add(f"IFCLOCALPLACEMENT(#{pl_st},#{ax3})")
        p0_2d = add("IFCCARTESIANPOINT((0.,0.))")
        ax2 = add(f"IFCAXIS2PLACEMENT2D(#{p0_2d},$)")
        prof = add(f"IFCRECTANGLEPROFILEDEF(.AREA.,$,#{ax2},{max(0.01, lx):.4f},{max(0.01, ly):.4f})")
        ax_ext = add(f"IFCAXIS2PLACEMENT3D(#{orig},#{dir_z},#{dir_x})")
        solid = add(f"IFCEXTRUDEDAREASOLID(#{prof},#{ax_ext},#{dir_z},{max(0.01, altura):.4f})")
        srep = add(f"IFCSHAPEREPRESENTATION(#{subctx},'Body','SweptSolid',(#{solid}))")
        pds = add(f"IFCPRODUCTDEFINITIONSHAPE($,$,(#{srep}))")
        return pl, pds

    def criar_superficie_faces(faces_3d: list):
        face_ids = []
        for f in faces_3d:
            if len(f) < 3:
                continue
            pt_ids = [add(f"IFCCARTESIANPOINT(({p[0]:.4f},{p[1]:.4f},{p[2]:.4f}))") for p in f]
            loop = add(f"IFCPOLYLOOP(({','.join(f'#{i}' for i in pt_ids)}))")
            bound = add(f"IFCFACEOUTERBOUND(#{loop},.T.)")
            face_ids.append(add(f"IFCFACE((#{bound}))"))
        if not face_ids:
            return None, None
        fset = add(f"IFCCONNECTEDFACESET(({','.join(f'#{i}' for i in face_ids)}))")
        fbsm = add(f"IFCFACEBASEDSURFACEMODEL((#{fset}))")
        srep = add(f"IFCSHAPEREPRESENTATION(#{subctx},'Body','SurfaceModel',(#{fbsm}))")
        pds = add(f"IFCPRODUCTDEFINITIONSHAPE($,$,(#{srep}))")
        pl = add(f"IFCLOCALPLACEMENT(#{pl_st},#{ax_world})")
        return pl, pds

    z_piso = float(cfg_global.get("nivel_piso_base", 0.0))
    z_laje = float(cfg_global.get("nivel_laje_sup", 2.90))
    esp_s_ifc = float(cfg_global.get("espessura_laje_sup", 0.12))
    h_parede = max(0.5, z_laje - z_piso)
    amb_por_nome = {a["nome"]: a for a in dados.get("ambientes", [])}
    superficies_ifc = preparar_superficies_telhados(dados, cfg_global, z_topo_laje=z_laje + esp_s_ifc)

    def _malha_para_faces_3d(verts, quads):
        faces_out = []
        for q in quads:
            if q[2] == q[3]:
                faces_out.append([verts[q[0]], verts[q[1]], verts[q[2]]])
            else:
                faces_out.append([verts[q[0]], verts[q[1]], verts[q[2]], verts[q[3]]])
        return faces_out

    for w in dados.get("paredes", []):
        L = float(w["comprimento"])
        if L < 0.05:
            continue
        trechos_w = recortar_segmento_vertical_por_telhados(
            (w["x1"], w["y1"]), (w["x2"], w["y2"]), z_piso, z_laje, superficies_ifc
        )
        for idx_t, (sa, sb, zb, zta, ztb) in enumerate(trechos_w):
            Lt = dist_2d(sa, sb)
            if Lt < 0.03:
                continue
            nome_w = w["id"] if len(trechos_w) == 1 else f"{w['id']}_{idx_t + 1}"
            if abs(zta - ztb) < 0.003:
                mx, my = 0.5 * (sa[0] + sb[0]), 0.5 * (sa[1] + sb[1])
                ang = math.atan2(sb[1] - sa[1], sb[0] - sa[0])
                pl_w, pds_w = criar_extrusao_retangular(mx, my, zb, Lt, 0.015, max(0.01, zta - zb), ang)
                elementos.append(add(f"IFCWALL('{_ifc_guid()}',#{owner},'{nome_w}',$,$,#{pl_w},#{pds_w},$,.STANDARD.)"))
            else:
                vw, qw = _prisma_retangular_inclinado(sa, sb, 0.015, zb, zta, ztb)
                pl_w, pds_w = criar_superficie_faces(_malha_para_faces_3d(vw, qw))
                if pl_w and pds_w:
                    elementos.append(add(f"IFCWALL('{_ifc_guid()}',#{owner},'{nome_w}',$,$,#{pl_w},#{pds_w},$,.STANDARD.)"))

    for esq in dados.get("esquadrias", []):
        p1_v, p2_v = _reajustar_p1_p2_por_largura(esq["p1_vao"], esq["p2_vao"], float(esq["largura"]))
        p1_e, p2_e = esq.get("p1_ext", p1_v), esq.get("p2_ext", p2_v)
        esp = float(esq.get("espessura", 0.15))
        ang = math.atan2(p2_v[1] - p1_v[1], p2_v[0] - p1_v[0])
        mx, my = 0.5 * (p1_v[0] + p2_v[0]), 0.5 * (p1_v[1] + p2_v[1])
        mxe, mye = 0.5 * (p1_e[0] + p2_e[0]), 0.5 * (p1_e[1] + p2_e[1])
        L_ext = math.hypot(p2_e[0] - p1_e[0], p2_e[1] - p1_e[1])

        amb = amb_por_nome.get(esq.get("ambiente", ""), {})
        z_ref = float(amb.get("nivel_piso", z_piso))
        eh_porta = esq["tipo"] == "Porta"
        peit = float(esq.get("peitoril", 0.0))
        sol = float(esq.get("soleira", 0.02)) if eh_porta else 0.0
        alt = float(esq.get("altura", 2.10 if eh_porta else 1.20))
        alt_vg = float(esq.get("alt_verga", 0.10))
        z_inf = z_ref + (sol if eh_porta else peit)
        z_sup = min(z_laje, z_inf + alt)

        pl_e, pds_e = criar_extrusao_retangular(mx, my, z_inf, float(esq["largura"]), 0.05, z_sup - z_inf, ang)
        if eh_porta:
            elementos.append(add(f"IFCDOOR('{_ifc_guid()}',#{owner},'{esq['id']}',$,$,#{pl_e},#{pds_e},$,{alt:.3f},{esq['largura']:.3f},.DOOR.,.SINGLE_SWING_LEFT.,$)"))
        else:
            elementos.append(add(f"IFCWINDOW('{_ifc_guid()}',#{owner},'{esq['id']}',$,$,#{pl_e},#{pds_e},$,{alt:.3f},{esq['largura']:.3f},.WINDOW.,.SINGLE_PANEL.,$)"))

        if not eh_porta and peit >= 0.15:
            z_bcv = max(z_piso, z_inf - alt_vg)
            pl_cv, pds_cv = criar_extrusao_retangular(mxe, mye, z_bcv, L_ext, esp, z_inf - z_bcv, ang)
            elementos.append(add(f"IFCBEAM('{_ifc_guid()}',#{owner},'Contraverga_{esq['id']}',$,$,#{pl_cv},#{pds_cv},$,.LINTEL.)"))
            if z_bcv > z_piso + 0.01:
                pl_pt, pds_pt = criar_extrusao_retangular(mx, my, z_piso, float(esq["largura"]), esp, z_bcv - z_piso, ang)
                elementos.append(add(f"IFCWALL('{_ifc_guid()}',#{owner},'Peitoril_{esq['id']}',$,$,#{pl_pt},#{pds_pt},$,.STANDARD.)"))

        if z_sup < z_laje - 0.01:
            z_tvg = min(z_laje, z_sup + alt_vg)
            pl_vg, pds_vg = criar_extrusao_retangular(mxe, mye, z_sup, L_ext, esp, z_tvg - z_sup, ang)
            elementos.append(add(f"IFCBEAM('{_ifc_guid()}',#{owner},'Verga_{esq['id']}',$,$,#{pl_vg},#{pds_vg},$,.LINTEL.)"))
            if z_laje > z_tvg + 0.01:
                pl_bd, pds_bd = criar_extrusao_retangular(mx, my, z_tvg, float(esq["largura"]), esp, z_laje - z_tvg, ang)
                elementos.append(add(f"IFCWALL('{_ifc_guid()}',#{owner},'Bandeira_{esq['id']}',$,$,#{pl_bd},#{pds_bd},$,.STANDARD.)"))

    for p in dados.get("pilares", []):
        hx, hy = p["bx"] / 2.0, p["by"] / 2.0
        zt_c = _avaliar_cotas_topo_pilar(p["cx"] - hx, p["cy"] - hy, p["cx"] + hx, p["cy"] + hy, z_laje, superficies_ifc)
        if max(zt_c) <= z_piso + 0.005:
            continue
        if (max(zt_c) - min(zt_c)) < 0.003:
            pl_p, pds_p = criar_extrusao_retangular(p["cx"], p["cy"], z_piso, p["bx"], p["by"], max(0.01, zt_c[0] - z_piso), 0.0)
            elementos.append(add(f"IFCCOLUMN('{_ifc_guid()}',#{owner},'{p['id']}',$,$,#{pl_p},#{pds_p},$,.COLUMN.)"))
        else:
            vp, qp = _prisma_pilar_recortado(p["cx"] - hx, p["cy"] - hy, p["cx"] + hx, p["cy"] + hy, z_piso, z_laje, superficies_ifc)
            pl_p, pds_p = criar_superficie_faces(_malha_para_faces_3d(vp, qp))
            if pl_p and pds_p:
                elementos.append(add(f"IFCCOLUMN('{_ifc_guid()}',#{owner},'{p['id']}',$,$,#{pl_p},#{pds_p},$,.COLUMN.)"))

    for v in dados.get("vigas", []):
        mx, my = 0.5 * (v["x1"] + v["x2"]), 0.5 * (v["y1"] + v["y2"])
        Lv = math.hypot(v["x2"] - v["x1"], v["y2"] - v["y1"])
        ang = math.atan2(v["y2"] - v["y1"], v["x2"] - v["x1"])
        pl_v, pds_v = criar_extrusao_retangular(mx, my, z_piso + v["altura_fundo_piso"], Lv, v["largura"], v["altura"], ang)
        elementos.append(add(f"IFCBEAM('{_ifc_guid()}',#{owner},'{v['id']}',$,$,#{pl_v},#{pds_v},$,.BEAM.)"))

    bminx, bminy, bmaxx, bmaxy = dados.get("bounds_gerais", [0, 0, 8, 6])
    cx_b, cy_b = 0.5 * (bminx + bmaxx), 0.5 * (bminy + bmaxy)
    lx_b, ly_b = (bmaxx - bminx) + 0.3, (bmaxy - bminy) + 0.3
    esp_p = float(cfg_global.get("espessura_laje_piso", 0.12))
    esp_s = float(cfg_global.get("espessura_laje_sup", 0.12))

    pl_lp, pds_lp = criar_extrusao_retangular(cx_b, cy_b, z_piso - esp_p, lx_b, ly_b, esp_p, 0.0)
    elementos.append(add(f"IFCSLAB('{_ifc_guid()}',#{owner},'Laje_Piso',$,$,#{pl_lp},#{pds_lp},$,.FLOOR.)"))

    pl_ls, pds_ls = criar_extrusao_retangular(cx_b, cy_b, z_laje, lx_b, ly_b, esp_s, 0.0)
    elementos.append(add(f"IFCSLAB('{_ifc_guid()}',#{owner},'Laje_Superior',$,$,#{pl_ls},#{pds_ls},$,.ROOF.)"))

    for amb in dados.get("ambientes", []):
        if not amb.get("tem_gesso", True):
            continue
        bx0, by0, bx1, by1 = amb["bounds"]
        z_g = float(amb["nivel_piso"]) + float(amb["altura_gesso"])
        pl_g, pds_g = criar_extrusao_retangular(0.5 * (bx0 + bx1), 0.5 * (by0 + by1), z_g, bx1 - bx0, by1 - by0, float(amb["espessura_gesso"]), 0.0)
        elementos.append(add(f"IFCCOVERING('{_ifc_guid()}',#{owner},'Gesso_{amb['nome']}',$,$,#{pl_g},#{pds_g},$,.CEILING.)"))

    for t_res in modelo_3d.get("telhado_info", {}).get("lista", []):
        faces_all = list(t_res.get("faces", [])) + list(t_res.get("oitoes", []))
        pl_r, pds_r = criar_superficie_faces(faces_all)
        if pl_r and pds_r:
            na_r = t_res.get("num_aguas", "2 Águas")
            enum_r = ".SHED_ROOF." if na_r == "1 Água" else (".GABLE_ROOF." if na_r == "2 Águas" else ".HIP_ROOF.")
            nome_r = normalizar_texto(t_res.get("nome", t_res["id"]))
            elementos.append(add(f"IFCROOF('{_ifc_guid()}',#{owner},'{nome_r}',$,$,#{pl_r},#{pds_r},$,{enum_r})"))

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
    
    if elementos:
        refs = ",".join(f"#{e}" for e in elementos)
        add(f"IFCRELCONTAINEDINSPATIALSTRUCTURE('{_ifc_guid()}',#{owner},$,$,({refs}),#{storey})")

    header = """ISO-10303-21;
HEADER;
FILE_DESCRIPTION(('ViewDefinition [CoordinationView]'),'2;1');
FILE_NAME('maquete_3d.ifc','2026-12-21T11:38:00',('Arquiteto'),('Gerador Vistas BIM'),'Python Native IFC4','Gerador Vistas BIM','');
FILE_SCHEMA(('IFC4'));
ENDSEC;
DATA;
"""
    return (header + "\n".join(linhas) + "\nENDSEC;\nEND-ISO-10303-21;\n").encode("utf-8")
