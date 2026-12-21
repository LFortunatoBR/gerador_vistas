import io
import math
import uuid
import ezdxf
import plotly.graph_objects as go
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import nearest_points, split, unary_union

from motor_dxf import (
    calcular_extensao_verga_na_parede,
    dist_2d,
    normalizar_telhado_dict,
    normalizar_texto,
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
    """Gera 1 face vertical retangular limpa com 4 vértices e 1 quad (vértices mínimos)."""
    return _painel_trapezoidal_vertical(p1, p2, z0, z0, z1, z1)


def _painel_trapezoidal_vertical(p1, p2, z0_a: float, z0_b: float, z1_a: float, z1_b: float):
    """Gera 1 face vertical trapezoidal (topo inclinado acompanhando o telhado) com 4 vértices."""
    if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) < 1e-4:
        return [], []
    if max(z1_a - z0_a, z1_b - z0_b) <= 0.005:
        return [], []
    za_top = max(z0_a + 0.002, z1_a)
    zb_top = max(z0_b + 0.002, z1_b)
    verts = [
        (p1[0], p1[1], z0_a),
        (p2[0], p2[1], z0_b),
        (p2[0], p2[1], zb_top),
        (p1[0], p1[1], za_top),
    ]
    return verts, [(0, 1, 2, 3)]


def _prisma_por_offset(p1, p2, offset_norm, z0: float, z1: float):
    return _prisma_por_offset_inclinado(p1, p2, offset_norm, z0, z0, z1, z1)


def _prisma_por_offset_inclinado(p1, p2, offset_norm, z0_a: float, z0_b: float, z1_a: float, z1_b: float):
    """Prisma de 8 vértices e 6 faces quadriláteras com topo inclinado entre (p1, z1_a) e (p2, z1_b)."""
    if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) < 1e-4:
        return [], []
    if max(z1_a - z0_a, z1_b - z0_b) <= 0.005:
        return [], []
    za1 = max(z0_a + 0.002, z1_a)
    zb1 = max(z0_b + 0.002, z1_b)
    ox, oy = offset_norm
    v = [
        (p1[0] - ox, p1[1] - oy, z0_a),
        (p2[0] - ox, p2[1] - oy, z0_b),
        (p2[0] + ox, p2[1] + oy, z0_b),
        (p1[0] + ox, p1[1] + oy, z0_a),
        (p1[0] - ox, p1[1] - oy, za1),
        (p2[0] - ox, p2[1] - oy, zb1),
        (p2[0] + ox, p2[1] + oy, zb1),
        (p1[0] + ox, p1[1] + oy, za1),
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
    return _prisma_eixo_alinhado_topo_inclinado(xmin, ymin, xmax, ymax, z0, z1, z1, z1, z1)


def _prisma_eixo_alinhado_topo_inclinado(xmin, ymin, xmax, ymax, z0, z00, z10, z11, z01):
    """Prisma de 8 vértices e 6 quads cujo topo segue exatamente a inclinação do telhado nos 4 cantos."""
    if xmax <= xmin or ymax <= ymin:
        return [], []
    if max(z00, z10, z11, z01) <= z0 + 0.005:
        return [], []
    z00 = max(z0 + 0.002, z00)
    z10 = max(z0 + 0.002, z10)
    z11 = max(z0 + 0.002, z11)
    z01 = max(z0 + 0.002, z01)
    v = [
        (xmin, ymin, z0),
        (xmax, ymin, z0),
        (xmax, ymax, z0),
        (xmin, ymax, z0),
        (xmin, ymin, z00),
        (xmax, ymin, z10),
        (xmax, ymax, z11),
        (xmin, ymax, z01),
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
    com suporte a:
    - 4 casas decimais em z_base, z_cumeeira e cumeeira_x / cumeeira_y
    - Modo 'Por Cotas (Ponta Z e Cumeeira Z)' sem precisar informar % de inclinação
    - Posição livre da cumeeira (cumeeira_x / cumeeira_y) para 2 e 4 águas (águas simétricas ou assimétricas)
    - Cálculo automático de inclinação (%), ângulo (°), comprimento inclinado real e área real por água
    """
    t = normalizar_telhado_dict(dict(telhado_cfg), z_topo_laje=z_ref_laje_topo)
    z0 = float(t["z_base"])
    num_aguas = t["num_aguas"]

    vazio = {
        "id": t["id"],
        "nome": t["nome"],
        "tipo_telha": t["tipo_telha"],
        "num_aguas": num_aguas,
        "direcao_queda": t["direcao_queda"],
        "faces": [],
        "oitoes": [],
        "arestas_contorno": [],
        "panos": [],
        "linhas_quebra": [],
        "cumeeira_segmentos": [],
        "aguas_detalhes": [],
        "poly_ef": None,
        "z_base": round(z0, 4),
        "z_cumeeira": round(z0, 4),
        "h_cumeeira": 0.0,
        "inclinacao_efetiva_pct": 0.0,
        "cumeeira_x": float(t["cumeeira_x"]),
        "cumeeira_y": float(t["cumeeira_y"]),
    }

    if (not t["ativo"]) or num_aguas == "Sem Telhado":
        return vazio

    poly_base = Polygon(t["poligono"]).buffer(0)
    if poly_base.is_empty:
        return vazio

    beiral = float(t["beiral"])
    if abs(beiral) > 1e-4:
        poly_ef = poly_base.buffer(beiral, join_style=2, mitre_limit=2.0)
        if poly_ef.is_empty:
            poly_ef = poly_base
        elif poly_ef.geom_type != "Polygon":
            subs = list(_iterar_poligonos_sh(poly_ef))
            poly_ef = max(subs, key=lambda g: g.area) if subs else poly_base
    else:
        poly_ef = poly_base

    minx, miny, maxx, maxy = poly_ef.bounds
    lx = max(0.10, maxx - minx)
    ly = max(0.10, maxy - miny)
    xm, ym = 0.5 * (minx + maxx), 0.5 * (miny + maxy)

    # Posição exata da cumeeira (limitada internamente com margem de 5 cm)
    cx_r = max(minx + 0.05, min(maxx - 0.05, float(t["cumeeira_x"]))) if lx > 0.12 else xm
    cy_r = max(miny + 0.05, min(maxy - 0.05, float(t["cumeeira_y"]))) if ly > 0.12 else ym

    dir_queda = t["direcao_queda"]
    tipo_telha = t["tipo_telha"]
    modo_altura = t["modo_altura"]
    incl_user = max(0.0, float(t["inclinacao_pct"]))
    h_user = max(0.0, float(t["altura_cumeeira"]))
    z_cum_user = float(t["z_cumeeira_abs"])

    # Vão de referência para modo Por Inclinação (%)
    if num_aguas == "1 Água":
        vao_ref = ly if dir_queda in ("Sul (-Y)", "Norte (+Y)") else lx
    elif num_aguas == "2 Águas":
        vao_ref = (ly / 2.0) if "X" in dir_queda else (lx / 2.0)
    else:
        vao_ref = min(lx, ly) / 2.0

    if modo_altura == "Por Cotas (Ponta Z e Cumeeira Z)":
        h_cum = max(0.0, z_cum_user - z0)
    elif modo_altura == "Por Desnível Relativo (h)":
        h_cum = h_user
    else:  # Por Inclinação (%)
        h_cum = vao_ref * (incl_user / 100.0)

    faces_total = []
    oitoes_total = []
    arestas_total = []
    panos_info = []      # [{"nome", "poly", "z_fn", "vao", "inclinacao_pct", "angulo_deg", "comp_inclinado", "area_real_m2"}]
    linhas_quebra = []   # LineStrings 2D (cumeeira, espigões, bordas) para recorte de paredes
    cumeeira_segs = []   # Lista de [(x1, y1), (x2, y2)] da linha de cumeeira / espigões para mapa 2D

    # Adiciona contorno externo do polígono como linha de quebra
    ext_coords = list(poly_ef.exterior.coords)
    for i in range(len(ext_coords) - 1):
        linhas_quebra.append(LineString([ext_coords[i], ext_coords[i + 1]]))

    def _aplicar_pano(nome_agua: str, regiao_clip: Polygon, z_fn, vao_agua: float):
        inter = poly_ef.intersection(regiao_clip)
        area_horiz_total = 0.0
        for sub in _iterar_poligonos_sh(inter):
            if sub.area < 0.02:
                continue
            area_horiz_total += float(sub.area)
            f_sub, o_sub, a_sub = _levantar_poligono_plano(sub, z_fn, z0)
            faces_total.extend(f_sub)
            oitoes_total.extend(o_sub)
            arestas_total.extend(a_sub)
            panos_info.append({"nome": nome_agua, "poly": sub, "z_fn": z_fn})

        if area_horiz_total >= 0.02:
            v_ok = max(0.05, float(vao_agua))
            incl_a = (h_cum / v_ok) * 100.0
            ang_rad = math.atan2(h_cum, v_ok)
            comp_incl = math.hypot(v_ok, h_cum)
            fator_area = 1.0 / max(math.cos(ang_rad), 1e-4)
            area_real = area_horiz_total * fator_area
            return {
                "agua": nome_agua,
                "vao_m": round(v_ok, 4),
                "desnivel_m": round(h_cum, 4),
                "comprimento_real_m": round(comp_incl, 4),
                "inclinacao_pct": round(incl_a, 2),
                "angulo_graus": round(math.degrees(ang_rad), 2),
                "area_proj_m2": round(area_horiz_total, 2),
                "area_real_m2": round(area_real, 2),
            }
        return None

    aguas_detalhes = []
    pad = 1.0

    if num_aguas == "1 Água":
        if dir_queda == "Sul (-Y)":
            det = _aplicar_pano("Água Sul (-Y)", poly_ef, lambda x, y, _z0=z0, _h=h_cum, _my=miny, _ly=ly: _z0 + _h * (y - _my) / _ly, ly)
            cumeeira_segs.append([(minx, maxy), (maxx, maxy)])
        elif dir_queda == "Norte (+Y)":
            det = _aplicar_pano("Água Norte (+Y)", poly_ef, lambda x, y, _z0=z0, _h=h_cum, _My=maxy, _ly=ly: _z0 + _h * (_My - y) / _ly, ly)
            cumeeira_segs.append([(minx, miny), (maxx, miny)])
        elif dir_queda == "Leste (+X)":
            det = _aplicar_pano("Água Leste (+X)", poly_ef, lambda x, y, _z0=z0, _h=h_cum, _Mx=maxx, _lx=lx: _z0 + _h * (_Mx - x) / _lx, lx)
            cumeeira_segs.append([(minx, miny), (minx, maxy)])
        else:  # Oeste (-X)
            det = _aplicar_pano("Água Oeste (-X)", poly_ef, lambda x, y, _z0=z0, _h=h_cum, _mx=minx, _lx=lx: _z0 + _h * (x - _mx) / _lx, lx)
            cumeeira_segs.append([(maxx, miny), (maxx, maxy)])
        if det:
            aguas_detalhes.append(det)

    elif num_aguas == "2 Águas":
        if "X" in dir_queda:
            # Cumeeira em X na coordenada Y = cy_r
            d_s = max(0.05, cy_r - miny)
            d_n = max(0.05, maxy - cy_r)
            reg_sul = box(minx - pad, miny - pad, maxx + pad, cy_r)
            reg_norte = box(minx - pad, cy_r, maxx + pad, maxy + pad)
            linha_cum = LineString([(minx - pad, cy_r), (maxx + pad, cy_r)])
            linhas_quebra.append(linha_cum)
            inter_c = poly_ef.intersection(linha_cum)
            if not inter_c.is_empty:
                for seg_c in (list(inter_c.geoms) if hasattr(inter_c, "geoms") else [inter_c]):
                    if seg_c.geom_type == "LineString" and seg_c.length > 0.05:
                        cumeeira_segs.append(list(seg_c.coords))
            det_s = _aplicar_pano("Água Sul (-Y)", reg_sul, lambda x, y, _z0=z0, _h=h_cum, _my=miny, _ds=d_s: _z0 + _h * (y - _my) / _ds, d_s)
            det_n = _aplicar_pano("Água Norte (+Y)", reg_norte, lambda x, y, _z0=z0, _h=h_cum, _My=maxy, _dn=d_n: _z0 + _h * (_My - y) / _dn, d_n)
            for d_item in (det_s, det_n):
                if d_item:
                    aguas_detalhes.append(d_item)
        else:
            # Cumeeira em Y na coordenada X = cx_r
            d_w = max(0.05, cx_r - minx)
            d_e = max(0.05, maxx - cx_r)
            reg_oeste = box(minx - pad, miny - pad, cx_r, maxy + pad)
            reg_leste = box(cx_r, miny - pad, maxx + pad, maxy + pad)
            linha_cum = LineString([(cx_r, miny - pad), (cx_r, maxy + pad)])
            linhas_quebra.append(linha_cum)
            inter_c = poly_ef.intersection(linha_cum)
            if not inter_c.is_empty:
                for seg_c in (list(inter_c.geoms) if hasattr(inter_c, "geoms") else [inter_c]):
                    if seg_c.geom_type == "LineString" and seg_c.length > 0.05:
                        cumeeira_segs.append(list(seg_c.coords))
            det_w = _aplicar_pano("Água Oeste (-X)", reg_oeste, lambda x, y, _z0=z0, _h=h_cum, _mx=minx, _dw=d_w: _z0 + _h * (x - _mx) / _dw, d_w)
            det_e = _aplicar_pano("Água Leste (+X)", reg_leste, lambda x, y, _z0=z0, _h=h_cum, _Mx=maxx, _de=d_e: _z0 + _h * (_Mx - x) / _de, d_e)
            for d_item in (det_w, det_e):
                if d_item:
                    aguas_detalhes.append(d_item)

    else:  # 4 Águas (com suporte a cumeeira linear ou ápice deslocado em cumeeira_x / cumeeira_y)
        d_s = max(0.05, cy_r - miny)
        d_n = max(0.05, maxy - cy_r)
        d_w = max(0.05, cx_r - minx)
        d_e = max(0.05, maxx - cx_r)

        usa_cum_x = (abs(cx_r - xm) <= 0.02) and (lx > ly + 0.10) and (min(d_s, d_n) * 2.0 < lx - 0.08)
        usa_cum_y = (not usa_cum_x) and (abs(cy_r - ym) <= 0.02) and (ly > lx + 0.10) and (min(d_w, d_e) * 2.0 < ly - 0.08)

        if usa_cum_x:
            d_hip = min(d_s, d_n)
            rx0, rx1 = minx + d_hip, maxx - d_hip
            reg_s = Polygon([(minx, miny), (maxx, miny), (rx1, cy_r), (rx0, cy_r)])
            reg_n = Polygon([(maxx, maxy), (minx, maxy), (rx0, cy_r), (rx1, cy_r)])
            reg_w = Polygon([(minx, maxy), (minx, miny), (rx0, cy_r)])
            reg_e = Polygon([(maxx, miny), (maxx, maxy), (rx1, cy_r)])
            arestas_hip = [
                [(rx0, cy_r), (rx1, cy_r)],
                [(minx, miny), (rx0, cy_r)],
                [(minx, maxy), (rx0, cy_r)],
                [(maxx, miny), (rx1, cy_r)],
                [(maxx, maxy), (rx1, cy_r)],
            ]
            for seg_h in arestas_hip:
                linhas_quebra.append(LineString(seg_h))
                cumeeira_segs.append(seg_h)
            itens_4 = [
                ("Água Sul (-Y)", reg_s, lambda x, y, _z0=z0, _h=h_cum, _my=miny, _ds=d_s: _z0 + _h * (y - _my) / _ds, d_s),
                ("Água Norte (+Y)", reg_n, lambda x, y, _z0=z0, _h=h_cum, _My=maxy, _dn=d_n: _z0 + _h * (_My - y) / _dn, d_n),
                ("Água Oeste (-X)", reg_w, lambda x, y, _z0=z0, _h=h_cum, _mx=minx, _dh=d_hip: _z0 + _h * (x - _mx) / _dh, d_hip),
                ("Água Leste (+X)", reg_e, lambda x, y, _z0=z0, _h=h_cum, _Mx=maxx, _dh=d_hip: _z0 + _h * (_Mx - x) / _dh, d_hip),
            ]
        elif usa_cum_y:
            d_hip = min(d_w, d_e)
            ry0, ry1 = miny + d_hip, maxy - d_hip
            reg_w = Polygon([(minx, miny), (cx_r, ry0), (cx_r, ry1), (minx, maxy)])
            reg_e = Polygon([(maxx, maxy), (cx_r, ry1), (cx_r, ry0), (maxx, miny)])
            reg_s = Polygon([(minx, miny), (maxx, miny), (cx_r, ry0)])
            reg_n = Polygon([(maxx, maxy), (minx, maxy), (cx_r, ry1)])
            arestas_hip = [
                [(cx_r, ry0), (cx_r, ry1)],
                [(minx, miny), (cx_r, ry0)],
                [(maxx, miny), (cx_r, ry0)],
                [(minx, maxy), (cx_r, ry1)],
                [(maxx, maxy), (cx_r, ry1)],
            ]
            for seg_h in arestas_hip:
                linhas_quebra.append(LineString(seg_h))
                cumeeira_segs.append(seg_h)
            itens_4 = [
                ("Água Oeste (-X)", reg_w, lambda x, y, _z0=z0, _h=h_cum, _mx=minx, _dw=d_w: _z0 + _h * (x - _mx) / _dw, d_w),
                ("Água Leste (+X)", reg_e, lambda x, y, _z0=z0, _h=h_cum, _Mx=maxx, _de=d_e: _z0 + _h * (_Mx - x) / _de, d_e),
                ("Água Sul (-Y)", reg_s, lambda x, y, _z0=z0, _h=h_cum, _my=miny, _dh=d_hip: _z0 + _h * (y - _my) / _dh, d_hip),
                ("Água Norte (+Y)", reg_n, lambda x, y, _z0=z0, _h=h_cum, _My=maxy, _dh=d_hip: _z0 + _h * (_My - y) / _dh, d_hip),
            ]
        else:
            # 4 Águas convergindo exatamente ao ponto de cumeeira (cx_r, cy_r) escolhido pelo usuário!
            reg_s = Polygon([(minx, miny), (maxx, miny), (cx_r, cy_r)])
            reg_n = Polygon([(maxx, maxy), (minx, maxy), (cx_r, cy_r)])
            reg_w = Polygon([(minx, maxy), (minx, miny), (cx_r, cy_r)])
            reg_e = Polygon([(maxx, miny), (maxx, maxy), (cx_r, cy_r)])
            arestas_hip = [
                [(minx, miny), (cx_r, cy_r)],
                [(maxx, miny), (cx_r, cy_r)],
                [(maxx, maxy), (cx_r, cy_r)],
                [(minx, maxy), (cx_r, cy_r)],
            ]
            for seg_h in arestas_hip:
                linhas_quebra.append(LineString(seg_h))
                cumeeira_segs.append(seg_h)
            itens_4 = [
                ("Água Sul (-Y)", reg_s, lambda x, y, _z0=z0, _h=h_cum, _my=miny, _ds=d_s: _z0 + _h * (y - _my) / _ds, d_s),
                ("Água Norte (+Y)", reg_n, lambda x, y, _z0=z0, _h=h_cum, _My=maxy, _dn=d_n: _z0 + _h * (_My - y) / _dn, d_n),
                ("Água Oeste (-X)", reg_w, lambda x, y, _z0=z0, _h=h_cum, _mx=minx, _dw=d_w: _z0 + _h * (x - _mx) / _dw, d_w),
                ("Água Leste (+X)", reg_e, lambda x, y, _z0=z0, _h=h_cum, _Mx=maxx, _de=d_e: _z0 + _h * (_Mx - x) / _de, d_e),
            ]

        for nome_a, reg_a, fn_a, vao_a in itens_4:
            det = _aplicar_pano(nome_a, reg_a, fn_a, vao_a)
            if det:
                aguas_detalhes.append(det)

    oitoes_externos = []
    if t.get("incluir_oitoes", True):
        borda_ext = poly_ef.boundary
        for f_o in oitoes_total:
            xm_o = sum(p[0] for p in f_o) / len(f_o)
            ym_o = sum(p[1] for p in f_o) / len(f_o)
            if borda_ext.distance(Point(xm_o, ym_o)) <= 0.04:
                oitoes_externos.append(f_o)

    z_max_real = max([p[2] for f in faces_total for p in f] + [z0])
    incl_principal = aguas_detalhes[0]["inclinacao_pct"] if aguas_detalhes else 0.0

    return {
        "id": t["id"],
        "nome": t["nome"],
        "tipo_telha": tipo_telha,
        "num_aguas": num_aguas,
        "direcao_queda": dir_queda,
        "z_base": round(z0, 4),
        "z_cumeeira": round(z_max_real, 4),
        "h_cumeeira": round(max(0.0, z_max_real - z0), 4),
        "inclinacao_efetiva_pct": round(incl_principal, 2),
        "cumeeira_x": round(cx_r, 4),
        "cumeeira_y": round(cy_r, 4),
        "faces": faces_total,
        "oitoes": oitoes_externos,
        "arestas_contorno": arestas_total,
        "panos": panos_info,
        "linhas_quebra": linhas_quebra,
        "cumeeira_segmentos": cumeeira_segs,
        "aguas_detalhes": aguas_detalhes,
        "poly_ef": poly_ef,
        "poligono_efetivo": [(round(c[0], 4), round(c[1], 4)) for c in list(poly_ef.exterior.coords)],
        "bounds_telhado": [round(minx, 4), round(miny, 4), round(maxx, 4), round(maxy, 4)],
    }


def gerar_geometria_telhados(dados: dict, cfg_global: dict, z_base_padrao: float) -> dict:
    """
    Gera a geometria 3D de todos os telhados ativos (múltiplas polilinhas fechadas).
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
            "z_base": round(z_base_padrao, 4),
            "z_cumeeira": round(z_base_padrao, 4),
            "h_cumeeira": 0.0,
            "tipo_telha": "Telha Colonial",
            "tipo_geometria": "Sem Telhado",
        }

    return {
        "lista": resultados,
        "faces": todas_faces,
        "oitoes": todos_oitoes,
        "z_base": round(min(r["z_base"] for r in resultados), 4),
        "z_cumeeira": round(max(r["z_cumeeira"] for r in resultados), 4),
        "h_cumeeira": round(max(r["h_cumeeira"] for r in resultados), 4),
        "tipo_telha": resultados[0]["tipo_telha"],
        "tipo_geometria": resultados[0]["num_aguas"],
    }


class AvaliadorTelhados:
    """
    Avaliador espacial exato da cobertura (múltiplos telhados):
    - Calcula z_telhado(x, y) em qualquer coordenada do projeto (com tolerância de borda de 24 cm para paredes perimetrais)
    - Divide segmentos de parede/bandeira exatamente nas linhas de cumeeira, espigões e fronteiras de telhados
    para cortar ou estender paredes e pilares exatamente até a face do telhado com mínimo de vértices.
    """

    def __init__(self, lista_telhados_3d: list[dict], z_fallback: float, tol_borda: float = 0.24):
        self.telhados = [t for t in (lista_telhados_3d or []) if t.get("poly_ef") is not None and t.get("panos")]
        self.z_fallback = float(z_fallback)
        self.tol_borda = float(tol_borda)
        self.ativo = len(self.telhados) > 0

        self.linhas_quebra = []
        self._polys_prep = []
        for t in self.telhados:
            pef = t["poly_ef"]
            pb_in = pef.buffer(0.015)
            pb_out = pef.buffer(self.tol_borda, join_style=2, mitre_limit=2.0)
            self._polys_prep.append((t, pef, pb_in, pb_out))
            self.linhas_quebra.extend(t.get("linhas_quebra", []))
            if not pb_out.is_empty:
                self.linhas_quebra.append(pb_out.boundary)

    def _avaliar_em_telhado(self, tel: dict, x: float, y: float) -> float:
        pt = Point(x, y)
        # 1. Busca pano que contém o ponto
        for pano in tel["panos"]:
            if pano["poly"].buffer(0.008).contains(pt):
                return float(pano["z_fn"](x, y))
        # 2. Caso contrário, usa o pano mais próximo dentro do telhado
        melhor = min(tel["panos"], key=lambda p: p["poly"].distance(pt))
        return float(melhor["z_fn"](x, y))

    def cota_no_ponto(self, x: float, y: float) -> tuple[float, bool]:
        """Retorna (z_topo, coberto_por_telhado)."""
        if not self.ativo:
            return self.z_fallback, False

        pt = Point(x, y)
        zs_diretos = []
        zs_borda = []

        for tel, pef, pb_in, pb_out in self._polys_prep:
            if pb_in.contains(pt):
                zs_diretos.append(self._avaliar_em_telhado(tel, x, y))
            elif pb_out.contains(pt):
                # Parede perimetral adjacente à polilinha do telhado -> projeta na borda mais próxima
                _, pt_snap = nearest_points(pt, pef)
                zs_borda.append(self._avaliar_em_telhado(tel, pt_snap.x, pt_snap.y))

        if zs_diretos:
            return max(zs_diretos), True
        if zs_borda:
            return max(zs_borda), True
        return self.z_fallback, False

    def dividir_segmento(self, p1: tuple[float, float], p2: tuple[float, float]) -> list[tuple[tuple[float, float], tuple[float, float], float, float]]:
        """
        Divide um segmento 2D (p1 -> p2) em sub-segmentos lineares onde a altura do telhado
        varia linearmente, retornando lista de (pa, pb, z_top_a, z_top_b).
        """
        dx, dy = p2[0] - p1[0], p2[1] - p1[1]
        L = math.hypot(dx, dy)
        if L < 1e-4:
            return []
        if not self.ativo:
            return [(p1, p2, self.z_fallback, self.z_fallback)]

        ls = LineString([p1, p2])
        ts = [0.0, 1.0]

        for lq in self.linhas_quebra:
            if not ls.intersects(lq):
                continue
            inter = ls.intersection(lq)
            if inter.is_empty:
                continue
            pts_corte = []
            gt = inter.geom_type
            if gt == "Point":
                pts_corte.append(inter)
            elif gt == "MultiPoint":
                pts_corte.extend(list(inter.geoms))
            elif gt == "LineString":
                coords_i = list(inter.coords)
                if coords_i:
                    pts_corte.append(Point(coords_i[0]))
                    pts_corte.append(Point(coords_i[-1]))
            elif gt in ("MultiLineString", "GeometryCollection"):
                for g in inter.geoms:
                    if g.geom_type == "Point":
                        pts_corte.append(g)
                    elif g.geom_type == "LineString":
                        ci = list(g.coords)
                        if ci:
                            pts_corte.append(Point(ci[0]))
                            pts_corte.append(Point(ci[-1]))

            for pt_c in pts_corte:
                t_val = ((pt_c.x - p1[0]) * dx + (pt_c.y - p1[1]) * dy) / (L * L)
                if 0.002 < t_val < 0.998:
                    ts.append(t_val)

        ts.sort()
        ts_limpos = [ts[0]]
        tol_t = 0.01 / max(L, 0.10)
        for t in ts[1:]:
            if (t - ts_limpos[-1]) > tol_t:
                ts_limpos.append(t)
        if ts_limpos[-1] < 1.0:
            ts_limpos[-1] = 1.0

        resultado = []
        for i in range(len(ts_limpos) - 1):
            ta, tb = ts_limpos[i], ts_limpos[i + 1]
            if (tb - ta) * L < 0.01:
                continue
            pa = (p1[0] + ta * dx, p1[1] + ta * dy)
            pb = (p1[0] + tb * dx, p1[1] + tb * dy)

            # Amostra 0.5 mm para dentro de cada extremidade para pegar o plano exato deste sub-trecho
            eps = min(0.05, 0.0005 / max((tb - ta) * L, 0.01))
            pa_in = (pa[0] + eps * (pb[0] - pa[0]), pa[1] + eps * (pb[1] - pa[1]))
            pb_in = (pb[0] - eps * (pb[0] - pa[0]), pb[1] - eps * (pb[1] - pa[1]))

            za, _ = self.cota_no_ponto(pa_in[0], pa_in[1])
            zb, _ = self.cota_no_ponto(pb_in[0], pb_in[1])
            resultado.append((pa, pb, round(za, 4), round(zb, 4)))

        return resultado


def construir_avaliador_telhados(telhado_info: dict, z_fallback: float, cortar_no_telhado: bool = True) -> AvaliadorTelhados:
    if not cortar_no_telhado or not telhado_info:
        return AvaliadorTelhados([], z_fallback)
    return AvaliadorTelhados(telhado_info.get("lista", []), z_fallback)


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
    cortar_no_telhado = bool(cfg_global.get("cortar_paredes_no_telhado", True))

    amb_por_nome = {a["nome"]: a for a in dados.get("ambientes", [])}
    paredes_segs = [((w["x1"], w["y1"]), (w["x2"], w["y2"])) for w in dados.get("paredes", [])]

    # 1. Constrói primeiro os telhados para usar a cobertura como limite real de paredes e pilares!
    telhado_info = gerar_geometria_telhados(dados, cfg_global, z_base_padrao=z_laje_sup + esp_laje_sup)
    avaliador = construir_avaliador_telhados(telhado_info, z_fallback=z_laje_sup, cortar_no_telhado=cortar_no_telhado)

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
        "telhado": telhado_info["faces"],
        "telhado_oitoes": telhado_info["oitoes"],
    }
    contornos_base = []
    quadros_portas = []
    quadros_janelas = []

    # 2. Paredes (cortadas/estendidas automaticamente exatamente até a superfície inclinada do telhado)
    for p1, p2 in paredes_segs:
        contornos_base.append((p1, p2, z_piso_base))
        for pa, pb, z_top_a, z_top_b in avaliador.dividir_segmento(p1, p2):
            za = max(z_piso_base + 0.05, z_top_a)
            zb = max(z_piso_base + 0.05, z_top_b)
            malhas["paredes"].append(_painel_trapezoidal_vertical(pa, pb, z_piso_base, z_piso_base, za, zb))

    # 3. Esquadrias + Peitoril/Bandeira + Vergas/Contravergas (bandeira acompanha exatamente o telhado!)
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

        trechos_vao = avaliador.dividir_segmento(p1_v, p2_v)
        z_lim_min = min([min(za, zb) for _, _, za, zb in trechos_vao] + [z_laje_sup]) if trechos_vao else z_laje_sup

        z_inf = z_ref + (sol if eh_porta else peit)
        z_sup = min(z_lim_min, z_inf + alt_vao)
        if z_sup <= z_inf + 0.05:
            z_sup = z_inf + 0.05

        rot_peit = f"Soleira: {sol:.2f}m" if eh_porta else f"Peitoril: {peit:.2f}m"
        item_quadro = {
            "id": esq["id"],
            "p1": p1_v,
            "p2": p2_v,
            "z0": z_inf,
            "z1": z_sup,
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
                malhas["soleiras"].append(_prisma_por_offset(p1_v, p2_v, off_n, z_ref, z_ref + sol))
            malhas["portas"].append(_prisma_retangular_orientado(p1_v, p2_v, 0.04, z_inf, z_sup))
        else:
            quadros_janelas.append(item_quadro)
            malhas["janelas"].append(_prisma_retangular_orientado(p1_v, p2_v, 0.05, z_inf, z_sup))

        # Contraverga + Alvenaria de peitoril
        if not eh_porta and peit >= 0.15 and alt_verga > 0.005:
            z_base_cv = max(z_piso_base, z_inf - alt_verga)
            malhas["vergas"].append(_prisma_por_offset(p1_ext, p2_ext, off_n, z_base_cv, z_inf))
            if z_base_cv > z_piso_base + 0.01:
                malhas["paredes"].append(_prisma_por_offset(p1_v, p2_v, off_n, z_piso_base, z_base_cv))
        elif z_inf > z_piso_base + 0.01 and not eh_porta:
            malhas["paredes"].append(_prisma_por_offset(p1_v, p2_v, off_n, z_piso_base, z_inf))

        # Verga superior + Bandeira inclinada até o telhado
        z_topo_vg = min(z_lim_min, z_sup + alt_verga)
        if alt_verga > 0.005 and z_topo_vg > z_sup + 0.005:
            malhas["vergas"].append(_prisma_por_offset(p1_ext, p2_ext, off_n, z_sup, z_topo_vg))
        for pa, pb, za, zb in trechos_vao:
            if max(za, zb) > z_topo_vg + 0.01:
                malhas["paredes"].append(
                    _prisma_por_offset_inclinado(
                        pa, pb, off_n,
                        z_topo_vg, z_topo_vg,
                        max(z_topo_vg, za), max(z_topo_vg, zb),
                    )
                )

    # 4. Pilares (cortados/estendidos automaticamente nos 4 cantos pelo plano do telhado!)
    for pil in dados.get("pilares", []):
        cx, cy = pil["cx"], pil["cy"]
        hx, hy = pil["bx"] / 2.0, pil["by"] / 2.0
        x0, y0, x1, y1 = cx - hx, cy - hy, cx + hx, cy + hy
        z00, _ = avaliador.cota_no_ponto(x0, y0)
        z10, _ = avaliador.cota_no_ponto(x1, y0)
        z11, _ = avaliador.cota_no_ponto(x1, y1)
        z01, _ = avaliador.cota_no_ponto(x0, y1)
        malhas["pilares"].append(_prisma_eixo_alinhado_topo_inclinado(x0, y0, x1, y1, z_piso_base, z00, z10, z11, z01))

    # 5. Vigas
    for vg in dados.get("vigas", []):
        z0_v = z_piso_base + float(vg["altura_fundo_piso"])
        z1_v = z0_v + float(vg["altura"])
        malhas["vigas"].append(
            _prisma_retangular_orientado((vg["x1"], vg["y1"]), (vg["x2"], vg["y2"]), float(vg["largura"]), z0_v, z1_v)
        )

    # 6. Lajes (laje superior só sobre ambientes onde o telhado está acima da laje, se corte ativo)
    bminx, bminy, bmaxx, bmaxy = dados.get("bounds_gerais", [0, 0, 8, 6])
    malhas["laje_piso"].append(
        _prisma_eixo_alinhado(bminx - 0.15, bminy - 0.15, bmaxx + 0.15, bmaxy + 0.15, z_piso_base - esp_laje_piso, z_piso_base)
    )
    if avaliador.ativo and dados.get("ambientes"):
        for amb in dados.get("ambientes", []):
            z_tel_c, cob = avaliador.cota_no_ponto(amb["cx"], amb["cy"])
            if (not cob) or (z_tel_c >= z_laje_sup - 0.02):
                malhas["laje_sup"].append(_poligono_extrusao_quads(amb["poligono"], z_laje_sup, z_laje_sup + esp_laje_sup))
    else:
        malhas["laje_sup"].append(
            _prisma_eixo_alinhado(bminx - 0.15, bminy - 0.15, bmaxx + 0.15, bmaxy + 0.15, z_laje_sup, z_laje_sup + esp_laje_sup)
        )

    # 7. Forro de gesso opcional e marcadores clicáveis de ambientes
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

    # 8. Caixas elétricas 4x2 e 4x4
    for el in dados.get("eletrica", []):
        amb = amb_por_nome.get(el.get("ambiente", ""), {})
        z_ref = float(amb.get("nivel_piso", z_piso_base))
        zc = z_ref + float(el.get("altura_m", 0.30))
        larg = 0.12 if el.get("caixa") == "4x4" else 0.075
        alt = 0.12
        malhas["eletrica"].append(
            _prisma_eixo_alinhado(el["x"] - larg / 2.0, el["y"] - 0.04, el["x"] + larg / 2.0, el["y"] + 0.04, zc - alt / 2.0, zc + alt / 2.0)
        )

    return {
        "malhas": malhas,
        "telhado_info": telhado_info,
        "avaliador_telhados": avaliador,
        "contornos_base": contornos_base,
        "quadros_portas": quadros_portas,
        "quadros_janelas": quadros_janelas,
        "rotulos_ambientes": rotulos_ambientes,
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
                marker=dict(size=5, color="#0ea5e9", symbol="diamond", line=dict(color="#0369a1", width=1)),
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

            det_linhas = "<br>".join(
                f"• {a['agua']}: {a['inclinacao_pct']:.2f}% ({a['angulo_graus']:.1f}°) | L={a['comprimento_real_m']:.3f}m"
                for a in t_res.get("aguas_detalhes", [])
            )
            rot_t = f"Telhado: {t_res['id']} ({t_res['num_aguas']})"
            hover_t = (
                f"<b>{t_res['id']} — {t_res['nome']}</b><br>"
                f"{tipo_telha} | {t_res['num_aguas']}<br>"
                f"Ponta Z: +{t_res['z_base']:.4f}m | Cumeeira Z: +{t_res['z_cumeeira']:.4f}m (h={t_res['h_cumeeira']:.4f}m)<br>"
                f"Cumeeira (X,Y): ({t_res['cumeeira_x']:.4f}, {t_res['cumeeira_y']:.4f})<br>"
                f"{det_linhas}"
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

    fig.update_layout(
        uirevision="manter_camera_3d_vistas",
        scene=dict(
            uirevision="manter_camera_3d_vistas",
            aspectmode="data",
            bgcolor="#f8fafc",
            xaxis=dict(title="X (m)", backgroundcolor="#f1f5f9", gridcolor="#cbd5e1"),
            yaxis=dict(title="Y (m)", backgroundcolor="#f1f5f9", gridcolor="#cbd5e1"),
            zaxis=dict(title="Z (m)", backgroundcolor="#e2e8f0", gridcolor="#cbd5e1"),
        ),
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
    """Exporta a maquete 3D em DXF (3DFACE quadriláteros de vértices mínimos + paredes cortadas pelo telhado)."""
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
    """Exporta IFC4 nativo com paredes e pilares cortados exatamente pelo telhado, esquadrias, vergas, gesso e telhados."""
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
    add("IFCAPPLICATION(#4,'2.3','Gerador Vistas 3D & IFC','GV3D')")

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

    def _malha_para_faces(verts, quads):
        out_f = []
        for q in quads:
            pts = [verts[i] for i in q]
            if len(q) == 4 and q[2] == q[3]:
                pts = pts[:3]
            out_f.append(pts)
        return out_f

    z_piso = float(cfg_global.get("nivel_piso_base", 0.0))
    z_laje = float(cfg_global.get("nivel_laje_sup", 2.90))
    amb_por_nome = {a["nome"]: a for a in dados.get("ambientes", [])}
    avaliador = modelo_3d.get("avaliador_telhados") or AvaliadorTelhados([], z_laje)

    # Paredes cortadas pelo telhado (extrusão quando retas, superfície exata quando inclinadas)
    for w in dados.get("paredes", []):
        p1, p2 = (w["x1"], w["y1"]), (w["x2"], w["y2"])
        for idx_s, (pa, pb, za, zb) in enumerate(avaliador.dividir_segmento(p1, p2)):
            L_sub = dist_2d(pa, pb)
            if L_sub < 0.04:
                continue
            za_ok = max(z_piso + 0.05, za)
            zb_ok = max(z_piso + 0.05, zb)
            nome_w = w["id"] if idx_s == 0 else f"{w['id']}_{idx_s + 1}"
            if abs(za_ok - zb_ok) <= 0.005:
                mx, my = 0.5 * (pa[0] + pb[0]), 0.5 * (pa[1] + pb[1])
                ang = math.atan2(pb[1] - pa[1], pb[0] - pa[0])
                pl_w, pds_w = criar_extrusao_retangular(mx, my, z_piso, L_sub, 0.015, za_ok - z_piso, ang)
                elementos.append(add(f"IFCWALL('{_ifc_guid()}',#{owner},'{nome_w}',$,$,#{pl_w},#{pds_w},$,.STANDARD.)"))
            else:
                v_w, q_w = _prisma_por_offset_inclinado(pa, pb, (-(pb[1] - pa[1]) / L_sub * 0.0075, (pb[0] - pa[0]) / L_sub * 0.0075), z_piso, z_piso, za_ok, zb_ok)
                pl_w, pds_w = criar_superficie_faces(_malha_para_faces(v_w, q_w))
                if pl_w and pds_w:
                    elementos.append(add(f"IFCWALL('{_ifc_guid()}',#{owner},'{nome_w}',$,$,#{pl_w},#{pds_w},$,.STANDARD.)"))

    # Esquadrias, vergas e bandeiras acompanhando o telhado
    for esq in dados.get("esquadrias", []):
        p1_v, p2_v = _reajustar_p1_p2_por_largura(esq["p1_vao"], esq["p2_vao"], float(esq["largura"]))
        p1_e, p2_e = esq.get("p1_ext", p1_v), esq.get("p2_ext", p2_v)
        esp = float(esq.get("espessura", 0.15))
        off_n = tuple(esq.get("offset_norm", (0.0, esp / 2.0)))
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

        trechos_v = avaliador.dividir_segmento(p1_v, p2_v)
        z_lim_min = min([min(za, zb) for _, _, za, zb in trechos_v] + [z_laje]) if trechos_v else z_laje
        z_inf = z_ref + (sol if eh_porta else peit)
        z_sup = max(z_inf + 0.05, min(z_lim_min, z_inf + alt))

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

        z_tvg = min(z_lim_min, z_sup + alt_vg)
        if alt_vg > 0.005 and z_tvg > z_sup + 0.005:
            pl_vg, pds_vg = criar_extrusao_retangular(mxe, mye, z_sup, L_ext, esp, z_tvg - z_sup, ang)
            elementos.append(add(f"IFCBEAM('{_ifc_guid()}',#{owner},'Verga_{esq['id']}',$,$,#{pl_vg},#{pds_vg},$,.LINTEL.)"))
        for pa, pb, za, zb in trechos_v:
            if max(za, zb) > z_tvg + 0.01:
                v_bd, q_bd = _prisma_por_offset_inclinado(pa, pb, off_n, z_tvg, z_tvg, max(z_tvg, za), max(z_tvg, zb))
                pl_bd, pds_bd = criar_superficie_faces(_malha_para_faces(v_bd, q_bd))
                if pl_bd and pds_bd:
                    elementos.append(add(f"IFCWALL('{_ifc_guid()}',#{owner},'Bandeira_{esq['id']}',$,$,#{pl_bd},#{pds_bd},$,.STANDARD.)"))

    # Pilares cortados pelo telhado
    for p in dados.get("pilares", []):
        cx, cy = p["cx"], p["cy"]
        hx, hy = p["bx"] / 2.0, p["by"] / 2.0
        x0, y0, x1, y1 = cx - hx, cy - hy, cx + hx, cy + hy
        z00, _ = avaliador.cota_no_ponto(x0, y0)
        z10, _ = avaliador.cota_no_ponto(x1, y0)
        z11, _ = avaliador.cota_no_ponto(x1, y1)
        z01, _ = avaliador.cota_no_ponto(x0, y1)
        if max(z00, z10, z11, z01) - min(z00, z10, z11, z01) <= 0.005:
            pl_p, pds_p = criar_extrusao_retangular(cx, cy, z_piso, p["bx"], p["by"], max(0.05, z00 - z_piso), 0.0)
        else:
            v_p, q_p = _prisma_eixo_alinhado_topo_inclinado(x0, y0, x1, y1, z_piso, z00, z10, z11, z01)
            pl_p, pds_p = criar_superficie_faces(_malha_para_faces(v_p, q_p))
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

    for amb in dados.get("ambientes", []):
        z_tel_c, cob = avaliador.cota_no_ponto(amb["cx"], amb["cy"])
        if (not cob) or (z_tel_c >= z_laje - 0.02):
            bx0, by0, bx1, by1 = amb["bounds"]
            pl_ls, pds_ls = criar_extrusao_retangular(0.5 * (bx0 + bx1), 0.5 * (by0 + by1), z_laje, bx1 - bx0, by1 - by0, esp_s, 0.0)
            elementos.append(add(f"IFCSLAB('{_ifc_guid()}',#{owner},'Laje_{amb['nome']}',$,$,#{pl_ls},#{pds_ls},$,.ROOF.)"))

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

    if elementos:
        refs = ",".join(f"#{e}" for e in elementos)
        add(f"IFCRELCONTAINEDINSPATIALSTRUCTURE('{_ifc_guid()}',#{owner},$,$,({refs}),#{storey})")

    header = """ISO-10303-21;
HEADER;
FILE_DESCRIPTION(('ViewDefinition [CoordinationView]'),'2;1');
FILE_NAME('maquete_3d.ifc','2026-12-21T13:15:00',('Arquiteto'),('Gerador Vistas BIM'),'Python Native IFC4','Gerador Vistas BIM','');
FILE_SCHEMA(('IFC4'));
ENDSEC;
DATA;
"""
    return (header + "\n".join(linhas) + "\nENDSEC;\nEND-ISO-10303-21;\n").encode("utf-8")
'''

with open("motor_3d_ifc.py", "w", encoding="utf-8") as f:
    f.write(motor_3d_ifc_code)

print("motor_3d_ifc.py salvo:", len(motor_3d_ifc_code), "bytes")
