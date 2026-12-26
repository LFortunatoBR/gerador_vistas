import io
import math
import os
import re
import tempfile
import unicodedata
from collections import Counter

import ezdxf
import ezdxf.math
import ezdxf.path
from shapely.geometry import LineString, MultiLineString, Point, Polygon, box
from shapely.prepared import prep as _sh_prep
from shapely.ops import split, unary_union
import motor_esquadrias as mesq


OPCOES_TIPO_TELHA = [
    "Telha Colonial",
    "Telha Metálica Trapezoidal",
    "Telha Sanduíche",
]

OPCOES_QTD_AGUAS = [
    "1 Água",
    "2 Águas",
    "4 Águas",
    "Sem Telhado",
]

DIRECOES_POR_AGUAS = {
    "1 Água": ["Sul (-Y)", "Norte (+Y)", "Leste (+X)", "Oeste (-X)"],
    "2 Águas": ["Norte / Sul (Cumeeira X)", "Leste / Oeste (Cumeeira Y)"],
    "4 Águas": ["4 Lados (Perimetral)"],
    "Sem Telhado": ["Norte / Sul (Cumeeira X)"],
}

OPCOES_DIRECAO_QUEDA = [
    "Sul (-Y)",
    "Norte (+Y)",
    "Leste (+X)",
    "Oeste (-X)",
    "Norte / Sul (Cumeeira X)",
    "Leste / Oeste (Cumeeira Y)",
    "4 Lados (Perimetral)",
]

OPCOES_MODO_ALTURA_TEL = [
    "Por Inclinação (%)",
    "Por Altura Fixa (m)",
    "Por Cumeeira e Pontas (Z)",
]


def normalizar_texto(txt: str) -> str:
    if not txt:
        return ""
    s = "".join(c for c in unicodedata.normalize("NFD", str(txt)) if unicodedata.category(c) != "Mn")
    return s.upper().replace("_", " ").replace("-", " ").strip()


def dist_2d(p1, p2) -> float:
    return math.hypot(p2[0] - p1[0], p2[1] - p1[1])


def distancia_ponto_segmento_2d(px, py, x1, y1, x2, y2) -> float:
    dx, dy = x2 - x1, y2 - y1
    if dx == 0 and dy == 0:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def normalizar_num_aguas(valor) -> str:
    s = normalizar_texto(str(valor if valor is not None else "2 Águas"))
    if s in ("0", "SEM", "SEM TELHADO") or "SEM" in s:
        return "Sem Telhado"
    if s.startswith("1") or "MEIA AGUA" in s:
        return "1 Água"
    if s.startswith("4"):
        return "4 Águas"
    return "2 Águas"


def normalizar_direcao_queda(num_aguas: str, direcao: str, lx: float = 1.0, ly: float = 1.0) -> str:
    na = normalizar_num_aguas(num_aguas)
    du = normalizar_texto(direcao)

    if na == "4 Águas":
        return "4 Lados (Perimetral)"
    if na == "1 Água":
        if "NORTE" in du or "+Y" in du:
            return "Norte (+Y)"
        if "LESTE" in du or "+X" in du:
            return "Leste (+X)"
        if "OESTE" in du or "-X" in du:
            return "Oeste (-X)"
        return "Sul (-Y)"
    if "LESTE" in du or "OESTE" in du or "CUMEEIRA Y" in du or "EIXO Y" in du:
        return "Leste / Oeste (Cumeeira Y)"
    if "NORTE" in du or "SUL" in du or "CUMEEIRA X" in du or "EIXO X" in du:
        return "Norte / Sul (Cumeeira X)"
    return "Norte / Sul (Cumeeira X)" if lx >= ly else "Leste / Oeste (Cumeeira Y)"


def _iterar_poligonos(geom):
    if geom is None or geom.is_empty:
        return
    gt = geom.geom_type
    if gt == "Polygon":
        yield geom
    elif gt in ("MultiPolygon", "GeometryCollection"):
        for g in geom.geoms:
            yield from _iterar_poligonos(g)


def _normalizar_modo_altura_tel(valor) -> str:
    s = normalizar_texto(str(valor or "Por Inclinação (%)"))
    if "PONTA" in s or "COTA" in s:
        return "Por Cota Ponta Z e Cota Cumeeira Z"
    if "RELATIVA" in s or "FIXA" in s or "ALTURA" in s:
        return "Por Altura Relativa (h)"
    return "Por Inclinação (%)"


def normalizar_telhado_dict(tel: dict, z_topo_laje: float = 3.02, idx: int = 1) -> dict:
    """
    Garante o contrato único de chaves para um telhado em todos os 4 módulos (4 casas decimais),
    incluindo alturas individuais das pontas por água e posição personalizada (X, Y) da cumeeira,
    migrando automaticamente projetos antigos salvos no Neon ou .bim.json.
    """
    poly = tel.get("poligono") or []
    bounds = tel.get("bounds")
    if (not bounds or len(bounds) != 4) and len(poly) >= 3:
        xs = [float(p[0]) for p in poly]
        ys = [float(p[1]) for p in poly]
        bounds = [round(min(xs), 4), round(min(ys), 4), round(max(xs), 4), round(max(ys), 4)]
    if not bounds or len(bounds) != 4:
        bounds = [0.0, 0.0, 8.0, 6.0]
    if len(poly) < 3:
        bx0, by0, bx1, by1 = bounds
        poly = [(bx0, by0), (bx1, by0), (bx1, by1), (bx0, by1), (bx0, by0)]

    lx = max(0.10, float(bounds[2]) - float(bounds[0]))
    ly = max(0.10, float(bounds[3]) - float(bounds[1]))
    xm_box = 0.5 * (float(bounds[0]) + float(bounds[2]))
    ym_box = 0.5 * (float(bounds[1]) + float(bounds[3]))

    if "ativo" in tel:
        ativo = bool(tel["ativo"])
    elif "ativa" in tel:
        ativo = bool(tel["ativa"])
    else:
        ativo = True

    bruto_aguas = tel.get("num_aguas")
    if bruto_aguas is None:
        bruto_aguas = tel.get("qtd_aguas", tel.get("aguas", tel.get("tipo_geometria", "2 Águas")))
    num_aguas = normalizar_num_aguas(bruto_aguas)

    bruto_dir = tel.get("direcao_queda", tel.get("direcao", ""))
    if not bruto_dir and "Cumeeira Y" in str(tel.get("tipo_geometria", "")):
        bruto_dir = "Leste / Oeste (Cumeeira Y)"
    direcao_queda = normalizar_direcao_queda(num_aguas, str(bruto_dir), lx=lx, ly=ly)

    if tel.get("z_base") is not None:
        z_base = float(tel["z_base"])
    elif tel.get("nivel_base_z") is not None:
        z_base = float(tel["nivel_base_z"])
    elif tel.get("nivel_base") is not None:
        z_base = float(tel["nivel_base"])
    else:
        off = float(tel.get("cota_base_offset", tel.get("nivel_base_offset", 0.0)))
        z_base = float(z_topo_laje) + off

    tipo_telha = str(tel.get("tipo_telha", "Telha Colonial"))
    if tipo_telha not in OPCOES_TIPO_TELHA:
        if "Trapezoidal" in tipo_telha:
            tipo_telha = "Telha Metálica Trapezoidal"
        elif "Sandu" in tipo_telha:
            tipo_telha = "Telha Sanduíche"
        else:
            tipo_telha = "Telha Colonial"

    modo_altura = str(tel.get("modo_altura", "Por Inclinação (%)"))
    if modo_altura not in OPCOES_MODO_ALTURA_TEL:
        if "Ponta" in modo_altura or "Cumeeira" in modo_altura:
            modo_altura = "Por Cumeeira e Pontas (Z)"
        elif "Altura" in modo_altura:
            modo_altura = "Por Altura Fixa (m)"
        else:
            modo_altura = "Por Inclinação (%)"

    area_val = float(tel.get("area", 0.0))
    if area_val <= 0.0 and len(poly) >= 3:
        try:
            area_val = float(Polygon(poly).buffer(0).area)
        except Exception:
            area_val = lx * ly

    cx = float(tel.get("cx", xm_box))
    cy = float(tel.get("cy", ym_box))
    z_base_r = round(z_base, 4)

    z_ponta_n = float(tel["z_ponta_norte"]) if tel.get("z_ponta_norte") is not None else z_base_r
    z_ponta_s = float(tel["z_ponta_sul"]) if tel.get("z_ponta_sul") is not None else z_base_r
    z_ponta_l = float(tel["z_ponta_leste"]) if tel.get("z_ponta_leste") is not None else z_base_r
    z_ponta_o = float(tel["z_ponta_oeste"]) if tel.get("z_ponta_oeste") is not None else z_base_r

    cum_x = float(tel["cumeeira_x"]) if tel.get("cumeeira_x") is not None else xm_box
    cum_y = float(tel["cumeeira_y"]) if tel.get("cumeeira_y") is not None else ym_box
    usar_cum_xy = bool(tel.get("usar_cumeeira_xy", False))
    comp_cum = max(0.0, float(tel.get("comp_cumeeira", 0.0)))

    tel["id"] = str(tel.get("id") or f"TEL_{idx:02d}")
    tel["ativo"] = ativo
    tel["nome"] = str(tel.get("nome") or f"Telhado {idx:02d}")[:32]
    tel["layer"] = str(tel.get("layer", ""))
    tel["area"] = round(area_val, 2)
    tel["cx"] = round(cx, 4)
    tel["cy"] = round(cy, 4)
    tel["bounds"] = [round(float(v), 4) for v in bounds]
    tel["poligono"] = [(round(float(p[0]), 4), round(float(p[1]), 4)) for p in poly]
    tel["tipo_telha"] = tipo_telha
    tel["num_aguas"] = num_aguas
    tel["direcao_queda"] = direcao_queda
    tel["modo_altura"] = modo_altura
    tel["inclinacao_pct"] = round(max(0.0, min(200.0, float(tel.get("inclinacao_pct", 30.0)))), 2)
    tel["altura_cumeeira"] = round(max(0.0, min(15.0, float(tel.get("altura_cumeeira", 1.20)))), 4)
    tel["beiral"] = round(max(-0.50, min(2.50, float(tel.get("beiral", 0.00)))), 4)
    tel["z_base"] = z_base_r
    tel["z_ponta_norte"] = round(z_ponta_n, 4)
    tel["z_ponta_sul"] = round(z_ponta_s, 4)
    tel["z_ponta_leste"] = round(z_ponta_l, 4)
    tel["z_ponta_oeste"] = round(z_ponta_o, 4)
    tel["usar_cumeeira_xy"] = usar_cum_xy
    tel["cumeeira_x"] = round(cum_x, 4)
    tel["cumeeira_y"] = round(cum_y, 4)
    tel["comp_cumeeira"] = round(comp_cum, 4)
    tel["incluir_oitoes"] = bool(tel.get("incluir_oitoes", True))
    return tel


def _meio_plano_polygon(a: float, b: float, c: float, ref_x: float, ref_y: float, alcance: float) -> Polygon | None:
    """Retorna um polígono amplo representando o semiplano linear a*x + b*y + c <= 0."""
    norma = math.hypot(a, b)
    if norma < 1e-12:
        if c <= 1e-12:
            return box(ref_x - alcance, ref_y - alcance, ref_x + alcance, ref_y + alcance)
        return None
    ux, uy = a / norma, b / norma
    d = -c / norma
    dist_c = ux * ref_x + uy * ref_y - d
    p0x, p0y = ref_x - dist_c * ux, ref_y - dist_c * uy
    tx, ty = -uy, ux
    ax, ay = p0x + alcance * tx, p0y + alcance * ty
    bx, by = p0x - alcance * tx, p0y - alcance * ty
    cx_, cy_ = bx - alcance * ux, by - alcance * uy
    dx_, dy_ = ax - alcance * ux, ay - alcance * uy
    return Polygon([(ax, ay), (bx, by), (cx_, cy_), (dx_, dy_)])

def calcular_analise_telhado(telhado_cfg: dict, z_topo_laje: float = 3.02) -> dict:
    """
    Motor analítico único de telhados (usado por 3D, IFC, Cortes, Fachadas e Interface):
    - Precisão de 4 casas decimais em altura da cumeeira, nível base Z, pontas e cumeeira (X, Y).
    - Calcula automaticamente inclinação (%), ângulo (°), projeção horizontal, comprimento real inclinado e área real por água.
    - Interseção plana contínua (envelope inferior em 4 Águas) sem degraus/frestas nos espigões mesmo com pontas em cotas diferentes.
    """
    t = normalizar_telhado_dict(dict(telhado_cfg), z_topo_laje=z_topo_laje)
    z0 = float(t["z_base"])
    num_aguas = t["num_aguas"]
    dir_queda = t["direcao_queda"]

    poly_base = Polygon(t["poligono"]).buffer(0)
    if poly_base.is_empty:
        bx0, by0, bx1, by1 = t["bounds"]
        poly_base = box(bx0, by0, bx1, by1)

    beiral = float(t["beiral"])
    if abs(beiral) > 1e-4:
        poly_ef = poly_base.buffer(beiral, join_style=2, mitre_limit=2.0)
        if poly_ef.is_empty:
            poly_ef = poly_base
        elif poly_ef.geom_type != "Polygon":
            subs = list(_iterar_poligonos(poly_ef))
            poly_ef = max(subs, key=lambda g: g.area) if subs else poly_base
    else:
        poly_ef = poly_base

    minx, miny, maxx, maxy = poly_ef.bounds
    lx = max(0.10, maxx - minx)
    ly = max(0.10, maxy - miny)
    xm = 0.5 * (minx + maxx)
    ym = 0.5 * (miny + maxy)

    marg_x = min(0.05, lx * 0.15)
    marg_y = min(0.05, ly * 0.15)
    usar_cum_xy = bool(t.get("usar_cumeeira_xy", False))
    if usar_cum_xy:
        rx = min(maxx - marg_x, max(minx + marg_x, float(t["cumeeira_x"])))
        ry = min(maxy - marg_y, max(miny + marg_y, float(t["cumeeira_y"])))
    else:
        rx, ry = xm, ym

    vazio = {
        "tel": t,
        "poly_ef": poly_ef,
        "bounds_ef": [round(minx, 4), round(miny, 4), round(maxx, 4), round(maxy, 4)],
        "lx": round(lx, 4),
        "ly": round(ly, 4),
        "rx": round(rx, 4),
        "ry": round(ry, 4),
        "rx0": round(rx, 4),
        "rx1": round(rx, 4),
        "ry0": round(ry, 4),
        "ry1": round(ry, 4),
        "linha_cumeeira": [],
        "z_base": round(z0, 4),
        "z_base_min": round(z0, 4),
        "z_cumeeira": round(z0, 4),
        "h_cumeeira": 0.0,
        "inclinacao_efetiva_pct": 0.0,
        "inclinacao_min_pct": 0.0,
        "inclinacao_max_pct": 0.0,
        "inclinacao_resumo_txt": "0.0%",
        "aguas": [],
    }
    if (not t["ativo"]) or num_aguas == "Sem Telhado":
        return vazio

    modo_altura = t["modo_altura"]
    incl_user = float(t["inclinacao_pct"])
    h_user = float(t["altura_cumeeira"])
    usa_pontas = (modo_altura == "Por Cumeeira e Pontas (Z)")

    z_ponta_map = {
        "N": float(t["z_ponta_norte"]) if usa_pontas else z0,
        "S": float(t["z_ponta_sul"]) if usa_pontas else z0,
        "L": float(t["z_ponta_leste"]) if usa_pontas else z0,
        "O": float(t["z_ponta_oeste"]) if usa_pontas else z0,
    }

    rx0, rx1, ry0, ry1 = rx, rx, ry, ry
    linha_cumeeira = []

    if num_aguas == "1 Água":
        if dir_queda == "Sul (-Y)":
            cod_ativo, vao_ref = "S", ly
            linha_cumeeira = [(minx, maxy), (maxx, maxy)]
        elif dir_queda == "Norte (+Y)":
            cod_ativo, vao_ref = "N", ly
            linha_cumeeira = [(minx, miny), (maxx, miny)]
        elif dir_queda == "Leste (+X)":
            cod_ativo, vao_ref = "L", lx
            linha_cumeeira = [(minx, miny), (minx, maxy)]
        else:
            cod_ativo, vao_ref = "O", lx
            linha_cumeeira = [(maxx, miny), (maxx, maxy)]

        z_cum = (z0 + vao_ref * (incl_user / 100.0)) if modo_altura == "Por Inclinação (%)" else (z0 + h_user)
        z_p = z_ponta_map[cod_ativo]
        dz = z_cum - z_p
        slope_r = dz / max(vao_ref, 1e-4)

        if cod_ativo == "S":
            z_fn = lambda x, y, _zp=z_p, _sr=slope_r, _my=miny: _zp + _sr * (y - _my)
            vec_q, lado_lbl = (0.0, -1.0), "Sul (-Y)"
        elif cod_ativo == "N":
            z_fn = lambda x, y, _zp=z_p, _sr=slope_r, _my=maxy: _zp + _sr * (_my - y)
            vec_q, lado_lbl = (0.0, 1.0), "Norte (+Y)"
        elif cod_ativo == "L":
            z_fn = lambda x, y, _zp=z_p, _sr=slope_r, _mx=maxx: _zp + _sr * (_mx - x)
            vec_q, lado_lbl = (1.0, 0.0), "Leste (+X)"
        else:
            z_fn = lambda x, y, _zp=z_p, _sr=slope_r, _mx=minx: _zp + _sr * (x - _mx)
            vec_q, lado_lbl = (-1.0, 0.0), "Oeste (-X)"

        planos_aguas = [
            {
                "codigo": cod_ativo,
                "lado": lado_lbl,
                "poly_2d": poly_ef,
                "z_ponta": z_p,
                "run_h": vao_ref,
                "z_fn": z_fn,
                "vetor_queda": vec_q,
            }
        ]

    elif num_aguas == "2 Águas":
        pad = max(lx, ly) + 2.0
        if "X" in dir_queda:
            run_s = max(0.05, ry - miny)
            run_n = max(0.05, maxy - ry)
            vao_ref = max(run_s, run_n)
            linha_cumeeira = [(minx, ry), (maxx, ry)]
            z_cum = (z0 + vao_ref * (incl_user / 100.0)) if modo_altura == "Por Inclinação (%)" else (z0 + h_user)

            zs, zn = z_ponta_map["S"], z_ponta_map["N"]
            ss = (z_cum - zs) / run_s
            sn = (z_cum - zn) / run_n

            reg_s = poly_ef.intersection(box(minx - pad, miny - pad, maxx + pad, ry))
            reg_n = poly_ef.intersection(box(minx - pad, ry, maxx + pad, maxy + pad))
            planos_aguas = [
                {
                    "codigo": "S",
                    "lado": "Sul (-Y)",
                    "poly_2d": reg_s,
                    "z_ponta": zs,
                    "run_h": run_s,
                    "z_fn": lambda x, y, _zp=zs, _sr=ss, _my=miny: _zp + _sr * (y - _my),
                    "vetor_queda": (0.0, -1.0),
                },
                {
                    "codigo": "N",
                    "lado": "Norte (+Y)",
                    "poly_2d": reg_n,
                    "z_ponta": zn,
                    "run_h": run_n,
                    "z_fn": lambda x, y, _zp=zn, _sr=sn, _my=maxy: _zp + _sr * (_my - y),
                    "vetor_queda": (0.0, 1.0),
                },
            ]
        else:
            run_o = max(0.05, rx - minx)
            run_l = max(0.05, maxx - rx)
            vao_ref = max(run_o, run_l)
            linha_cumeeira = [(rx, miny), (rx, maxy)]
            z_cum = (z0 + vao_ref * (incl_user / 100.0)) if modo_altura == "Por Inclinação (%)" else (z0 + h_user)

            zo, zl = z_ponta_map["O"], z_ponta_map["L"]
            so = (z_cum - zo) / run_o
            sl = (z_cum - zl) / run_l

            reg_o = poly_ef.intersection(box(minx - pad, miny - pad, rx, maxy + pad))
            reg_l = poly_ef.intersection(box(rx, miny - pad, maxx + pad, maxy + pad))
            planos_aguas = [
                {
                    "codigo": "O",
                    "lado": "Oeste (-X)",
                    "poly_2d": reg_o,
                    "z_ponta": zo,
                    "run_h": run_o,
                    "z_fn": lambda x, y, _zp=zo, _sr=so, _mx=minx: _zp + _sr * (x - _mx),
                    "vetor_queda": (-1.0, 0.0),
                },
                {
                    "codigo": "L",
                    "lado": "Leste (+X)",
                    "poly_2d": reg_l,
                    "z_ponta": zl,
                    "run_h": run_l,
                    "z_fn": lambda x, y, _zp=zl, _sr=sl, _mx=maxx: _zp + _sr * (_mx - x),
                    "vetor_queda": (1.0, 0.0),
                },
            ]

    else:  # 4 Águas
        if not usar_cum_xy:
            if lx >= ly:
                d_auto = ly / 2.0
                rx0, rx1 = minx + d_auto, maxx - d_auto
                ry0, ry1 = ym, ym
            else:
                d_auto = lx / 2.0
                ry0, ry1 = miny + d_auto, maxy - d_auto
                rx0, rx1 = xm, xm
        else:
            comp_c = max(0.0, float(t.get("comp_cumeeira", 0.0)))
            if comp_c > 1e-4:
                if lx >= ly:
                    max_half = max(0.0, min(rx - minx - marg_x, maxx - rx - marg_x))
                    half = min(comp_c / 2.0, max_half)
                    rx0, rx1 = rx - half, rx + half
                    ry0, ry1 = ry, ry
                else:
                    max_half = max(0.0, min(ry - miny - marg_y, maxy - ry - marg_y))
                    half = min(comp_c / 2.0, max_half)
                    ry0, ry1 = ry - half, ry + half
                    rx0, rx1 = rx, rx
            else:
                rx0, rx1, ry0, ry1 = rx, rx, ry, ry

        linha_cumeeira = [(rx0, ry0), (rx1, ry1)]
        run_s = max(0.05, ry0 - miny)
        run_n = max(0.05, maxy - ry1)
        run_o = max(0.05, rx0 - minx)
        run_l = max(0.05, maxx - rx1)
        vao_ref = max(run_s, run_n, run_o, run_l)

        z_cum = (z0 + vao_ref * (incl_user / 100.0)) if modo_altura == "Por Inclinação (%)" else (z0 + h_user)

        zs, zn, zo, zl = z_ponta_map["S"], z_ponta_map["N"], z_ponta_map["O"], z_ponta_map["L"]
        ss = (z_cum - zs) / run_s
        sn = (z_cum - zn) / run_n
        so = (z_cum - zo) / run_o
        sl = (z_cum - zl) / run_l

        ss_c = ss if ss > 1e-5 else 0.05 / run_s
        sn_c = sn if sn > 1e-5 else 0.05 / run_n
        so_c = so if so > 1e-5 else 0.05 / run_o
        sl_c = sl if sl > 1e-5 else 0.05 / run_l

        coefs = {
            "S": (0.0, ss_c, z_cum - ss_c * ry0),
            "N": (0.0, -sn_c, z_cum + sn_c * ry1),
            "O": (so_c, 0.0, z_cum - so_c * rx0),
            "L": (-sl_c, 0.0, z_cum + sl_c * rx1),
        }
        alcance = max(lx, ly) * 8.0 + 40.0

        def _regiao_envelope(cod_i: str) -> Polygon:
            reg = poly_ef
            ai, bi, ci = coefs[cod_i]
            for cod_j, (aj, bj, cj) in coefs.items():
                if cod_j == cod_i:
                    continue
                hp = _meio_plano_polygon(ai - aj, bi - bj, ci - cj, xm, ym, alcance)
                if hp is None:
                    return Polygon()
                reg = reg.intersection(hp)
                if reg.is_empty:
                    break
            return reg

        planos_aguas = [
            {
                "codigo": "S",
                "lado": "Sul (-Y)",
                "poly_2d": _regiao_envelope("S"),
                "z_ponta": zs,
                "run_h": run_s,
                "z_fn": lambda x, y, _zc=z_cum, _sr=ss, _r=ry0: _zc - _sr * (_r - y),
                "vetor_queda": (0.0, -1.0),
            },
            {
                "codigo": "N",
                "lado": "Norte (+Y)",
                "poly_2d": _regiao_envelope("N"),
                "z_ponta": zn,
                "run_h": run_n,
                "z_fn": lambda x, y, _zc=z_cum, _sr=sn, _r=ry1: _zc - _sr * (y - _r),
                "vetor_queda": (0.0, 1.0),
            },
            {
                "codigo": "O",
                "lado": "Oeste (-X)",
                "poly_2d": _regiao_envelope("O"),
                "z_ponta": zo,
                "run_h": run_o,
                "z_fn": lambda x, y, _zc=z_cum, _sr=so, _r=rx0: _zc - _sr * (_r - x),
                "vetor_queda": (-1.0, 0.0),
            },
            {
                "codigo": "L",
                "lado": "Leste (+X)",
                "poly_2d": _regiao_envelope("L"),
                "z_ponta": zl,
                "run_h": run_l,
                "z_fn": lambda x, y, _zc=z_cum, _sr=sl, _r=rx1: _zc - _sr * (x - _r),
                "vetor_queda": (1.0, 0.0),
            },
        ]

    aguas_final = []
    for item in planos_aguas:
        geom_2d = item["poly_2d"]
        polys_ok = [g for g in _iterar_poligonos(geom_2d) if g.area >= 0.01]
        if not polys_ok:
            continue
        area_proj = sum(g.area for g in polys_ok)
        z_p = float(item["z_ponta"])
        run_h = float(item["run_h"])
        dz = z_cum - z_p
        slope_r = dz / max(run_h, 1e-4)
        incl_pct = slope_r * 100.0
        ang_deg = math.degrees(math.atan2(dz, max(run_h, 1e-4)))
        comp_real = math.hypot(run_h, dz)
        area_real = area_proj * math.sqrt(1.0 + slope_r * slope_r)

        aguas_final.append(
            {
                "codigo": item["codigo"],
                "lado": item["lado"],
                "z_cumeeira": round(z_cum, 4),
                "z_ponta": round(z_p, 4),
                "desnivel_m": round(dz, 4),
                "projecao_horiz_m": round(run_h, 4),
                "comprimento_real_m": round(comp_real, 4),
                "inclinacao_pct": round(incl_pct, 2),
                "angulo_graus": round(ang_deg, 2),
                "area_proj_m2": round(area_proj, 4),
                "area_real_m2": round(area_real, 4),
                "vetor_queda": item["vetor_queda"],
                "polys_2d": polys_ok,
                "z_fn": item["z_fn"],
            }
        )

    if not aguas_final:
        return vazio

    incls = [a["inclinacao_pct"] for a in aguas_final]
    incl_min = min(incls)
    incl_max = max(incls)
    if abs(incl_max - incl_min) < 0.05:
        resumo_incl = f"{incl_min:.1f}%"
    else:
        resumo_incl = " | ".join(f"{a['codigo']}:{a['inclinacao_pct']:.1f}%" for a in aguas_final)

    z_base_min = min([z0] + [a["z_ponta"] for a in aguas_final])

    return {
        "tel": t,
        "poly_ef": poly_ef,
        "bounds_ef": [round(minx, 4), round(miny, 4), round(maxx, 4), round(maxy, 4)],
        "lx": round(lx, 4),
        "ly": round(ly, 4),
        "rx": round(rx, 4),
        "ry": round(ry, 4),
        "rx0": round(rx0, 4),
        "rx1": round(rx1, 4),
        "ry0": round(ry0, 4),
        "ry1": round(ry1, 4),
        "linha_cumeeira": [(round(p[0], 4), round(p[1], 4)) for p in linha_cumeeira],
        "z_base": round(z0, 4),
        "z_base_min": round(z_base_min, 4),
        "z_cumeeira": round(z_cum, 4),
        "h_cumeeira": round(z_cum - z0, 4),
        "inclinacao_efetiva_pct": round(incl_max, 2),
        "inclinacao_min_pct": round(incl_min, 2),
        "inclinacao_max_pct": round(incl_max, 2),
        "inclinacao_resumo_txt": resumo_incl,
        "aguas": aguas_final,
    }


def poligono_efetivo_telhado(tel_norm: dict) -> Polygon:
    """Retorna o polígono 2D efetivo do telhado já considerando o beiral."""
    poly_base = Polygon(tel_norm["poligono"]).buffer(0)
    if poly_base.is_empty:
        bx0, by0, bx1, by1 = tel_norm["bounds"]
        poly_base = box(bx0, by0, bx1, by1)

    beiral = float(tel_norm.get("beiral", 0.0))
    if abs(beiral) > 1e-4:
        poly_ef = poly_base.buffer(beiral, join_style=2, mitre_limit=2.0)
        if not poly_ef.is_empty:
            if poly_ef.geom_type == "Polygon":
                return poly_ef
            subs = list(_iterar_poligonos(poly_ef))
            if subs:
                return max(subs, key=lambda g: g.area)
    return poly_base


def calcular_metricas_telhado(tel: dict, z_topo_laje: float = 3.02) -> dict:
    """
    Fonte única de cálculo de telhados (usada no 3D, cortes, fachadas, planta 2D e resumos):
    - 4 casas decimais em todas as cotas e dimensões reais;
    - Suporta posição personalizada (cumeeira_x, cumeeira_y) em 2 e 4 águas;
    - Calcula automaticamente vão horizontal, comprimento inclinado real e inclinação (%) de cada água.
    """
    t = normalizar_telhado_dict(dict(tel), z_topo_laje=z_topo_laje)
    poly_ef = poligono_efetivo_telhado(t)
    minx, miny, maxx, maxy = poly_ef.bounds
    lx = max(0.10, maxx - minx)
    ly = max(0.10, maxy - miny)

    num_norm = t["num_aguas"]
    direcao = t["direcao_queda"]
    z_b = float(t["z_base"])

    x_cum = min(maxx - 0.05, max(minx + 0.05, float(t["cumeeira_x"]))) if lx > 0.12 else 0.5 * (minx + maxx)
    y_cum = min(maxy - 0.05, max(miny + 0.05, float(t["cumeeira_y"]))) if ly > 0.12 else 0.5 * (miny + maxy)

    if (not t["ativo"]) or num_norm == "Sem Telhado":
        return {
            "tel_norm": t,
            "poly_ef": poly_ef,
            "bounds_exp": [round(minx, 4), round(miny, 4), round(maxx, 4), round(maxy, 4)],
            "lx": round(lx, 4),
            "ly": round(ly, 4),
            "vao": 0.0,
            "z_base": round(z_b, 4),
            "z_cumeeira": round(z_b, 4),
            "h_cumeeira": 0.0,
            "inclinacao_efetiva": 0.0,
            "num_aguas_norm": "Sem Telhado",
            "direcao_norm": direcao,
            "cumeeira_x": round(x_cum, 4),
            "cumeeira_y": round(y_cum, 4),
            "ridge_p0": (round(x_cum, 4), round(y_cum, 4)),
            "ridge_p1": (round(x_cum, 4), round(y_cum, 4)),
            "orientacao_cumeeira": "X",
            "aguas_detalhe": [],
        }

    # Determina vãos horizontais e segmentos da cumeeira conforme geometria e (x_cum, y_cum)
    aguas_vaos = []  # lista de (nome_agua, vao_horizontal)
    ridge_p0 = (x_cum, y_cum)
    ridge_p1 = (x_cum, y_cum)
    orient_cum = "X"

    if num_norm == "1 Água":
        if direcao == "Norte (+Y)":
            vao_ref = ly
            ridge_p0, ridge_p1 = (minx, miny), (maxx, miny)
            aguas_vaos = [("Norte (+Y)", ly)]
        elif direcao == "Leste (+X)":
            vao_ref = lx
            orient_cum = "Y"
            ridge_p0, ridge_p1 = (minx, miny), (minx, maxy)
            aguas_vaos = [("Leste (+X)", lx)]
        elif direcao == "Oeste (-X)":
            vao_ref = lx
            orient_cum = "Y"
            ridge_p0, ridge_p1 = (maxx, miny), (maxx, maxy)
            aguas_vaos = [("Oeste (-X)", lx)]
        else:  # Sul (-Y)
            vao_ref = ly
            ridge_p0, ridge_p1 = (minx, maxy), (maxx, maxy)
            aguas_vaos = [("Sul (-Y)", ly)]

    elif num_norm == "2 Águas":
        if "Y" in direcao:
            orient_cum = "Y"
            d_oeste = max(0.05, x_cum - minx)
            d_leste = max(0.05, maxx - x_cum)
            vao_ref = max(d_oeste, d_leste)
            ridge_p0, ridge_p1 = (x_cum, miny), (x_cum, maxy)
            aguas_vaos = [("Oeste (-X)", d_oeste), ("Leste (+X)", d_leste)]
        else:
            orient_cum = "X"
            d_sul = max(0.05, y_cum - miny)
            d_norte = max(0.05, maxy - y_cum)
            vao_ref = max(d_sul, d_norte)
            ridge_p0, ridge_p1 = (minx, y_cum), (maxx, y_cum)
            aguas_vaos = [("Sul (-Y)", d_sul), ("Norte (+Y)", d_norte)]

    else:  # 4 Águas
        if lx >= ly:
            orient_cum = "X"
            hr = max(0.0, (lx - ly) / 2.0)
            rx0 = max(minx + 0.05, min(maxx - 0.05, x_cum - hr))
            rx1 = max(minx + 0.05, min(maxx - 0.05, x_cum + hr))
            if rx1 < rx0:
                rx0 = rx1 = x_cum
            d_sul = max(0.05, y_cum - miny)
            d_norte = max(0.05, maxy - y_cum)
            d_oeste = max(0.05, rx0 - minx)
            d_leste = max(0.05, maxx - rx1)
            vao_ref = max(d_sul, d_norte, d_oeste, d_leste)
            ridge_p0, ridge_p1 = (rx0, y_cum), (rx1, y_cum)
            aguas_vaos = [
                ("Sul (-Y)", d_sul),
                ("Norte (+Y)", d_norte),
                ("Oeste (-X)", d_oeste),
                ("Leste (+X)", d_leste),
            ]
        else:
            orient_cum = "Y"
            hr = max(0.0, (ly - lx) / 2.0)
            ry0 = max(miny + 0.05, min(maxy - 0.05, y_cum - hr))
            ry1 = max(miny + 0.05, min(maxy - 0.05, y_cum + hr))
            if ry1 < ry0:
                ry0 = ry1 = y_cum
            d_oeste = max(0.05, x_cum - minx)
            d_leste = max(0.05, maxx - x_cum)
            d_sul = max(0.05, ry0 - miny)
            d_norte = max(0.05, maxy - ry1)
            vao_ref = max(d_sul, d_norte, d_oeste, d_leste)
            ridge_p0, ridge_p1 = (x_cum, ry0), (x_cum, ry1)
            aguas_vaos = [
                ("Oeste (-X)", d_oeste),
                ("Leste (+X)", d_leste),
                ("Sul (-Y)", d_sul),
                ("Norte (+Y)", d_norte),
            ]

    modo = t["modo_altura"]
    if modo == "Por Cota Ponta Z e Cota Cumeeira Z":
        z_cum = float(t["cota_cumeeira_z"])
        h_cum = max(0.0, z_cum - z_b)
        z_cum = z_b + h_cum
        incl_ef = (h_cum / max(vao_ref, 0.05)) * 100.0
    elif modo == "Por Altura Relativa (h)":
        h_cum = max(0.0, float(t["altura_cumeeira"]))
        z_cum = z_b + h_cum
        incl_ef = (h_cum / max(vao_ref, 0.05)) * 100.0
    else:  # Por Inclinação (%)
        incl_ef = max(0.0, float(t["inclinacao_pct"]))
        h_cum = vao_ref * (incl_ef / 100.0)
        z_cum = z_b + h_cum

    aguas_detalhe = []
    for nome_ag, d_horiz in aguas_vaos:
        incl_ag = (h_cum / max(d_horiz, 0.01)) * 100.0
        comp_real = math.hypot(d_horiz, h_cum)
        ang_deg = math.degrees(math.atan2(h_cum, max(d_horiz, 0.01)))
        aguas_detalhe.append(
            {
                "agua": nome_ag,
                "vao_horiz_m": round(d_horiz, 4),
                "comp_real_m": round(comp_real, 4),
                "inclinacao_pct": round(incl_ag, 2),
                "angulo_graus": round(ang_deg, 2),
            }
        )

    return {
        "tel_norm": t,
        "poly_ef": poly_ef,
        "bounds_exp": [round(minx, 4), round(miny, 4), round(maxx, 4), round(maxy, 4)],
        "lx": round(lx, 4),
        "ly": round(ly, 4),
        "vao": round(vao_ref, 4),
        "z_base": round(z_b, 4),
        "z_cumeeira": round(z_cum, 4),
        "h_cumeeira": round(h_cum, 4),
        "inclinacao_efetiva": round(incl_ef, 2),
        "num_aguas_norm": num_norm,
        "direcao_norm": direcao,
        "cumeeira_x": round(x_cum, 4),
        "cumeeira_y": round(y_cum, 4),
        "ridge_p0": (round(ridge_p0[0], 4), round(ridge_p0[1], 4)),
        "ridge_p1": (round(ridge_p1[0], 4), round(ridge_p1[1], 4)),
        "orientacao_cumeeira": orient_cum,
        "aguas_detalhe": aguas_detalhe,
    }

def preparar_superficies_telhados(dados: dict, cfg_global: dict, z_topo_laje: float | None = None) -> list[dict]:
    """
    Prepara as superfícies planas dos telhados ativos para corte automático de paredes,
    vergas/bandeiras e pilares/colunas (no 3D, DXF 3D, IFC4, Cortes e Fachadas).
    """
    tcfg = cfg_global.get("telhado", {})
    if not bool(tcfg.get("cortar_paredes_colunas", True)):
        return []

    if z_topo_laje is None:
        z_topo_laje = float(cfg_global.get("nivel_laje_sup", 2.90)) + float(cfg_global.get("espessura_laje_sup", 0.12))

    lista_cfg = [
        t for t in dados.get("telhados", [])
        if bool(t.get("ativo", t.get("ativa", True)))
        and ("Sem" not in str(t.get("num_aguas", t.get("tipo_geometria", "2 Águas"))))
    ]

    if not lista_cfg and not dados.get("telhados"):
        if tcfg.get("tipo_geometria", "Sem Telhado") != "Sem Telhado":
            b = dados.get("bounds_gerais", [0.0, 0.0, 8.0, 6.0])
            lista_cfg = [
                normalizar_telhado_dict(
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
                        "z_base": z_topo_laje,
                    },
                    z_topo_laje=z_topo_laje,
                    idx=1,
                )
            ]

    superficies = []
    for t_cfg in lista_cfg:
        an = calcular_analise_telhado(t_cfg, z_topo_laje=z_topo_laje)
        if not an["aguas"]:
            continue
        poly_ef = an["poly_ef"]
        aguas_prep = []
        bordas_corte = [poly_ef.boundary]
        for ag in an["aguas"]:
            for sub in ag["polys_2d"]:
                if sub.area < 0.005:
                    continue
                aguas_prep.append({"poly": sub, "z_fn": ag["z_fn"]})
                bordas_corte.append(sub.boundary)
        if not aguas_prep:
            continue
        superficies.append(
            {
                "id": an["tel"]["id"],
                "poly_ef": poly_ef,
                "poly_inner": poly_ef.buffer(-0.005),
                "poly_outer": poly_ef.buffer(0.025),
                "aguas": aguas_prep,
                "bordas": bordas_corte,
            }
        )
    return superficies


def _avaliar_z_superficie_telhado(x: float, y: float, sup: dict) -> float:
    """Retorna a cota Z exata do plano do telhado `sup` no ponto (x, y)."""
    pt = Point(x, y)
    melhor_z = None
    melhor_d = 1e18
    for ag in sup["aguas"]:
        d = ag["poly"].distance(pt)
        if d < melhor_d - 1e-6:
            melhor_d = d
            melhor_z = float(ag["z_fn"](x, y))
        elif abs(d - melhor_d) <= 1e-6 and melhor_z is not None:
            melhor_z = min(melhor_z, float(ag["z_fn"](x, y)))
    return melhor_z if melhor_z is not None else 1e9


def consultar_cota_telhado_no_ponto(x: float, y: float, superficies: list[dict], folga_corte: float = 0.0) -> float | None:
    """
    Retorna a cota Z de corte do telhado no ponto (x, y), ou None se o ponto estiver fora de todos os telhados.
    - Estritamente dentro de 1 ou mais telhados: usa o menor Z (nada fura o telhado).
    - Na borda (<= 2,5 cm) de 1 telhado: corta por ele (cobre faces de perímetro).
    - Na borda compartilhada entre telhado alto e telhado baixo encostado: usa o maior Z.
    """
    if not superficies:
        return None
    pt = Point(x, y)
    zs_inner = []
    zs_outer = []

    for sup in superficies:
        if not sup["poly_outer"].contains(pt):
            continue
        z_val = _avaliar_z_superficie_telhado(x, y, sup) - folga_corte
        if not sup["poly_inner"].is_empty and sup["poly_inner"].contains(pt):
            zs_inner.append(z_val)
        else:
            zs_outer.append(z_val)

    if zs_inner:
        return min(zs_inner)
    if zs_outer:
        return max(zs_outer) if len(zs_outer) > 1 else zs_outer[0]
    return None


def _coletar_parametros_corte_linha(p1, p2, superficies: list[dict]) -> list[float]:
    """Encontra todos os parâmetros t em [0, 1] onde o segmento p1->p2 cruza bordas, cumeeiras ou espigões."""
    L = dist_2d(p1, p2)
    if L < 1e-5 or not superficies:
        return [0.0, 1.0]
    linha = LineString([p1, p2])
    ts = [0.0, 1.0]

    def _add_pt(px, py):
        t = ((px - p1[0]) * (p2[0] - p1[0]) + (py - p1[1]) * (p2[1] - p1[1])) / (L * L)
        if 0.0005 < t < 0.9995:
            ts.append(t)

    def _extrair_inter(geom):
        if geom is None or geom.is_empty:
            return
        gt = geom.geom_type
        if gt == "Point":
            _add_pt(geom.x, geom.y)
        elif gt == "LineString":
            for c in geom.coords:
                _add_pt(c[0], c[1])
        elif hasattr(geom, "geoms"):
            for g in geom.geoms:
                _extrair_inter(g)

    for sup in superficies:
        if not linha.intersects(sup["poly_outer"]):
            continue
        for borda in sup["bordas"]:
            if linha.intersects(borda):
                _extrair_inter(linha.intersection(borda))

    ts.sort()
    limpos = [ts[0]]
    for t in ts[1:]:
        if t - limpos[-1] > 1e-4:
            limpos.append(t)
    if limpos[-1] < 1.0:
        limpos[-1] = 1.0
    return limpos


def recortar_segmento_vertical_por_telhados(
    p1: tuple[float, float],
    p2: tuple[float, float],
    z_bot: float,
    z_top: float,
    superficies: list[dict],
) -> list[tuple[tuple[float, float], tuple[float, float], float, float, float]]:
    """
    Fatia o segmento vertical (p1->p2, de z_bot até z_top) contra todos os planos de telhado ativos.
    Retorna lista de sub-trechos exatos [(qa, qb, z_bot, z_top_a, z_top_b)], cada um com topo perfeitamente linear.
    """
    if z_top <= z_bot + 0.005 or dist_2d(p1, p2) < 1e-4:
        return []
    if not superficies:
        return [(tuple(p1), tuple(p2), z_bot, z_top, z_top)]

    ts = _coletar_parametros_corte_linha(p1, p2, superficies)
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    saida = []

    for i in range(len(ts) - 1):
        ta, tb = ts[i], ts[i + 1]
        if tb - ta < 1e-4:
            continue
        qa = (p1[0] + dx * ta, p1[1] + dy * ta)
        qb = (p1[0] + dx * tb, p1[1] + dy * tb)
        tm = 0.5 * (ta + tb)
        qm = (p1[0] + dx * tm, p1[1] + dy * tm)

        pt_m = Point(qm[0], qm[1])
        sups_inner = [s for s in superficies if not s["poly_inner"].is_empty and s["poly_inner"].contains(pt_m)]
        sups_outer = [s for s in superficies if s["poly_outer"].contains(pt_m)] if not sups_inner else []

        if sups_inner:
            sup_alvo = min(sups_inner, key=lambda s: _avaliar_z_superficie_telhado(qm[0], qm[1], s))
        elif sups_outer:
            sup_alvo = max(sups_outer, key=lambda s: _avaliar_z_superficie_telhado(qm[0], qm[1], s)) if len(sups_outer) > 1 else sups_outer[0]
        else:
            saida.append((qa, qb, z_bot, z_top, z_top))
            continue

        ag_alvo = min(sup_alvo["aguas"], key=lambda a: a["poly"].distance(pt_m))
        z_ra = float(ag_alvo["z_fn"](qa[0], qa[1]))
        z_rb = float(ag_alvo["z_fn"](qb[0], qb[1]))

        if z_ra >= z_top - 1e-4 and z_rb >= z_top - 1e-4:
            saida.append((qa, qb, z_bot, z_top, z_top))
            continue

        if z_ra <= z_bot + 0.005 and z_rb <= z_bot + 0.005:
            continue

        sub_ts = [0.0, 1.0]
        dz_r = z_rb - z_ra
        if abs(dz_r) > 1e-6:
            for z_lim in (z_bot, z_top):
                t_c = (z_lim - z_ra) / dz_r
                if 0.0005 < t_c < 0.9995:
                    sub_ts.append(t_c)
        sub_ts.sort()

        for k in range(len(sub_ts) - 1):
            sa_t, sb_t = sub_ts[k], sub_ts[k + 1]
            if sb_t - sa_t < 1e-4:
                continue
            pa_s = (qa[0] + (qb[0] - qa[0]) * sa_t, qa[1] + (qb[1] - qa[1]) * sa_t)
            pb_s = (qa[0] + (qb[0] - qa[0]) * sb_t, qa[1] + (qb[1] - qa[1]) * sb_t)
            za_s = min(z_top, z_ra + dz_r * sa_t)
            zb_s = min(z_top, z_ra + dz_r * sb_t)
            if max(za_s, zb_s) <= z_bot + 0.005:
                continue
            za_s = max(z_bot, za_s)
            zb_s = max(z_bot, zb_s)
            if (za_s - z_bot) < 0.005 and (zb_s - z_bot) < 0.005:
                continue
            saida.append((pa_s, pb_s, z_bot, round(za_s, 4), round(zb_s, 4)))

    return saida

_KW_BLOCO_VEG_PESADO = (
    "ARVOR", "ARV ", "VEG", "TREE", "PAISAG", "JARDIM", "GRAMA", "FOLH",
    "PALMEIR", "COQUEIR", "ARBUSTO", "CERCA VIVA", "CERCAVIVA", "FLORA",
    "VASO PLANTA", "TREPADEIR", "BUSH", "SHRUB", "GRASS", "LEAF",
    "CARRO", "CAR ", "VEIC", "AUTO ", "AUTOMOV", "SUV", "SEDAN", "MOTO ",
    "CAMINH", "BICICL", "BIKE", "VEHICLE", "PESSOA", "HUMAN", "BONECO",
    "SILHUET", "PEOPLE", "MAN ", "WOMAN ", "CACHORRO", "GATO", "HACH",
)
_KW_BLOCO_PROTEGIDO = (
    "PORTA", "DOOR", "JANEL", "WIND", "ESQUAD", "VAO",
    "PARED", "ALVEN", "WALL", "TELH", "COBERT", "ROOF", "LAJE", "SLAB",
    "PILAR", "COLUN", "VIGA", "BEAM", "ESTRUT",
    "ELETR", "TOMAD", "INTERR", "QUADRO", "QDG", "QDS", "DISJ", "LUZ", "ILUM",
    "HIDR", "AGUA", "ESG", "SANIT", "BACIA", "WC", "PIA", "CUBA", "LAVAT", "CHUV", "RALO",
    "PLANTA BAIXA", "PAVIM", "TERREO", "SUPERIOR", "PROJETO", "CASA", "XREF",
)
_DXF_ENTIDADES_IGNORAR = {
    "HATCH", "WIPEOUT", "IMAGE", "OLE2FRAME", "OLEFRAME",
    "ACAD_PROXY_ENTITY", "3DSOLID", "BODY", "REGION", "SURFACE", "MESH", "MPOLYGON",
}


def _eh_bloco_vegetacao_ou_muito_pesado(ent, max_ent_bloco: int = 400) -> bool:
    """Identifica blocos de vegetação/veículos/pessoas ou blocos não-técnicos excessivamente densos."""
    if ent is None or ent.dxftype() != "INSERT":
        return False
    nome_u = normalizar_texto(getattr(ent.dxf, "name", ""))
    if not nome_u:
        return False
    if any(k in nome_u for k in _KW_BLOCO_PROTEGIDO):
        return False
    if any(k in nome_u for k in _KW_BLOCO_VEG_PESADO):
        return True
    try:
        blk = ent.block()
        if blk is not None and len(blk) > max_ent_bloco:
            return True
    except Exception:
        pass
    return False


class _IndiceEspacialSegs:
    """Grade espacial 2D O(1) para consulta instantânea de segmentos de parede próximos."""

    def __init__(self, segs: list, passo: float = 1.0):
        self.segs = segs or []
        self.passo = max(0.25, float(passo))
        self.celulas: dict[tuple[int, int], list[int]] = {}
        inv = 1.0 / self.passo
        for idx, (p1, p2) in enumerate(self.segs):
            ix0 = int(math.floor(min(p1[0], p2[0]) * inv))
            ix1 = int(math.floor(max(p1[0], p2[0]) * inv))
            iy0 = int(math.floor(min(p1[1], p2[1]) * inv))
            iy1 = int(math.floor(max(p1[1], p2[1]) * inv))
            for ix in range(ix0, ix1 + 1):
                for iy in range(iy0, iy1 + 1):
                    self.celulas.setdefault((ix, iy), []).append(idx)

    def consultar_bbox(self, minx: float, miny: float, maxx: float, maxy: float, margem: float = 0.40) -> list:
        inv = 1.0 / self.passo
        ix0 = int(math.floor((minx - margem) * inv))
        ix1 = int(math.floor((maxx + margem) * inv))
        iy0 = int(math.floor((miny - margem) * inv))
        iy1 = int(math.floor((maxy + margem) * inv))
        vistos = set()
        out = []
        segs = self.segs
        celulas = self.celulas
        for ix in range(ix0, ix1 + 1):
            for iy in range(iy0, iy1 + 1):
                lst = celulas.get((ix, iy))
                if not lst:
                    continue
                for idx in lst:
                    if idx not in vistos:
                        vistos.add(idx)
                        out.append(segs[idx])
        return out


def _indexar_entidades_msp_por_layer(msp) -> dict[str, list]:
    """Faz uma única varredura no modelspace agrupando entidades úteis por layer (elimina N×msp.query)."""
    por_layer: dict[str, list] = {}
    for ent in msp:
        dxft = ent.dxftype()
        if dxft in _DXF_ENTIDADES_IGNORAR:
            continue
        ly = ent.dxf.layer if ent.dxf.hasattr("layer") else "0"
        por_layer.setdefault(ly, []).append(ent)
    return por_layer


def _ler_doc_dxf(dxf_bytes: bytes):
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".dxf", delete=False) as tmp:
            tmp.write(dxf_bytes)
            tmp_path = tmp.name
        try:
            return ezdxf.readfile(tmp_path)
        except Exception:
            from ezdxf import recover
            doc, _ = recover.readfile(tmp_path)
            return doc
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def inspecionar_dxf(dxf_bytes: bytes) -> dict:
    doc = _ler_doc_dxf(dxf_bytes)
    msp = doc.modelspace()
    contagem_layers = Counter()
    blocos = Counter()

    for layer in doc.layers:
        contagem_layers[layer.dxf.name] += 0
    for ent in msp:
        layer = ent.dxf.layer if ent.dxf.hasattr("layer") else "0"
        contagem_layers[layer] += 1
        if ent.dxftype() == "INSERT":
            blocos[ent.dxf.name] += 1

    layers_ordenados = sorted(contagem_layers.keys())

    def _sugerir(inc: list[str], exc: list[str] | None = None) -> list[str]:
        exc = exc or []
        out = []
        for ly in layers_ordenados:
            ln = normalizar_texto(ly)
            if any(p in ln for p in inc) and not any(ex in ln for ex in exc):
                out.append(ly)
        return out

    sug_esq_geral = _sugerir(["ESQUADRIA"], ["COTA", "TEXT"])
    sug_portas = _sugerir(["PORTA", "DOOR", "MADEIRA", "ESQ P"], ["COTA", "TEXT", "JANEL"]) or sug_esq_geral
    sug_janelas = _sugerir(["JANEL", "WIND", "VIDRO", "ESQ J"], ["COTA", "TEXT", "PORTA"]) or sug_esq_geral

    return {
        "layers": layers_ordenados,
        "contagem_layers": dict(contagem_layers),
        "blocos": dict(blocos),
        "sugestoes": {
            "paredes": _sugerir(
                ["ALVENARIA", "PAREDE", "MURO", "WALL", "ARQ"],
                ["ESQUADRIA", "PORTA", "JANELA", "COTA", "TEXT", "PISO", "FORRO", "TELHA", "COBERT", "PROJ", "MOBIL", "VEGET", "SOLEIR"],
            ),
            "portas": sug_portas,
            "janelas": sug_janelas,
            "soleiras": _sugerir(["SOLEIR", "DESNIV", "DIVIS", "LIMITE", "PEITOR"], ["COTA", "TEXT", "HACH"]),
            "telhados": _sugerir(["TELH", "COBERT", "BEIRAL", "PLATIB", "ROOF", "PROJ"], ["COTA", "TEXT", "HACH", "HIDR", "ESG"]),
            "pilares": _sugerir(["PILAR", "COLUN", "ESTR P"], ["COTA", "TEXT"]),
            "vigas": _sugerir(["VIGA", "BEAM", "ESTR V"], ["COTA", "TEXT"]),
            "eletrica": _sugerir(["ELE", "TOMAD", "INTERR", "PONTO", "CAIXA", "LUZ"], ["COTA", "TEXT", "DIM", "LEGENDA"]),
            "textos": _sugerir(["TEXT", "AMB", "NOME", "TIT"], ["COTA"]),
        },
    }


def _extrair_arcos_porta_de_entidade(ent, escala: float) -> list[tuple[tuple[float, float], float, tuple[float, float], tuple[float, float]]]:
    arcos = []
    if ent is None:
        return arcos
    dxft = ent.dxftype()

    try:
        if dxft == "ARC":
            cx = float(ent.dxf.center.x) * escala
            cy = float(ent.dxf.center.y) * escala
            r = float(ent.dxf.radius) * escala
            ang1 = float(ent.dxf.start_angle)
            ang2 = float(ent.dxf.end_angle)
            span = (ang2 - ang1) % 360.0
            if 0.45 <= r <= 1.65 and 50.0 <= span <= 125.0:
                e1 = (cx + r * math.cos(math.radians(ang1)), cy + r * math.sin(math.radians(ang1)))
                e2 = (cx + r * math.cos(math.radians(ang2)), cy + r * math.sin(math.radians(ang2)))
                arcos.append(((cx, cy), r, e1, e2))

        elif dxft == "LWPOLYLINE":
            pts = list(ent.get_points("xyb"))
            n = len(pts)
            total_segs = n if getattr(ent, "closed", False) else n - 1
            for i in range(max(0, total_segs)):
                x1, y1, bulge = pts[i]
                if abs(bulge) < 0.15:
                    continue
                x2, y2, _ = pts[(i + 1) % n]
                p1 = (float(x1) * escala, float(y1) * escala)
                p2 = (float(x2) * escala, float(y2) * escala)
                span_deg = abs(math.degrees(4.0 * math.atan(bulge)))
                if 50.0 <= span_deg <= 125.0:
                    center, _, _, r = ezdxf.math.bulge_to_arc(p1, p2, bulge)
                    if 0.45 <= r <= 1.65:
                        arcos.append(((float(center.x), float(center.y)), float(r), p1, p2))
    except Exception:
        pass

    return arcos


def extrair_segmentos_entidade_dxf(ent, escala: float = 1.0, modo: str = "parede") -> list[tuple[tuple[float, float], tuple[float, float]]]:
    segs = []
    if ent is None:
        return segs
    dxft = ent.dxftype()

    try:
        if dxft == "LINE":
            p1 = (float(ent.dxf.start.x) * escala, float(ent.dxf.start.y) * escala)
            p2 = (float(ent.dxf.end.x) * escala, float(ent.dxf.end.y) * escala)
            if dist_2d(p1, p2) > 1e-4:
                segs.append((p1, p2))

        elif dxft == "MLINE":
            pts_ml = []
            try:
                for v in ent.vertices:
                    loc = getattr(v, "location", None)
                    if loc is not None:
                        pts_ml.append((float(loc.x) * escala, float(loc.y) * escala))
            except Exception:
                pass

            if modo == "esquadria" and len(pts_ml) >= 2:
                for i in range(len(pts_ml) - 1):
                    if dist_2d(pts_ml[i], pts_ml[i + 1]) > 1e-4:
                        segs.append((pts_ml[i], pts_ml[i + 1]))
            else:
                segs_virt = []
                for ve in ent.virtual_entities():
                    segs_virt.extend(extrair_segmentos_entidade_dxf(ve, escala=escala, modo="parede"))
                if modo == "esquadria" and segs_virt:
                    segs.append(max(segs_virt, key=lambda s: dist_2d(s[0], s[1])))
                elif segs_virt:
                    segs.extend(segs_virt)
                elif len(pts_ml) >= 2:
                    for i in range(len(pts_ml) - 1):
                        segs.append((pts_ml[i], pts_ml[i + 1]))

        elif dxft == "LWPOLYLINE":
            pts_xyb = list(ent.get_points("xyb"))
            n = len(pts_xyb)
            if n >= 2:
                total_segs = n if getattr(ent, "closed", False) else n - 1
                for i in range(total_segs):
                    x1, y1, bulge = pts_xyb[i]
                    if modo == "esquadria" and abs(bulge) >= 0.15:
                        continue
                    x2, y2, _ = pts_xyb[(i + 1) % n]
                    p1 = (float(x1) * escala, float(y1) * escala)
                    p2 = (float(x2) * escala, float(y2) * escala)
                    if dist_2d(p1, p2) > 1e-4:
                        segs.append((p1, p2))

        elif dxft == "POLYLINE":
            pts_pl = [(float(v.dxf.location.x) * escala, float(v.dxf.location.y) * escala) for v in ent.vertices]
            if len(pts_pl) >= 2:
                for i in range(len(pts_pl) - 1):
                    if dist_2d(pts_pl[i], pts_pl[i + 1]) > 1e-4:
                        segs.append((pts_pl[i], pts_pl[i + 1]))
                if getattr(ent, "is_closed", False) and len(pts_pl) > 2:
                    if dist_2d(pts_pl[-1], pts_pl[0]) > 1e-4:
                        segs.append((pts_pl[-1], pts_pl[0]))

        elif dxft == "ARC" and modo == "parede":
            cx, cy = float(ent.dxf.center.x) * escala, float(ent.dxf.center.y) * escala
            r = float(ent.dxf.radius) * escala
            if r > 1e-3:
                ang_ini = float(ent.dxf.start_angle)
                ang_fim = float(ent.dxf.end_angle)
                if ang_fim < ang_ini:
                    ang_fim += 360.0
                n_div = max(6, min(24, int((ang_fim - ang_ini) / 12.0) + 1))
                pts_arc = [
                    (
                        cx + r * math.cos(math.radians(ang_ini + (ang_fim - ang_ini) * k / n_div)),
                        cy + r * math.sin(math.radians(ang_ini + (ang_fim - ang_ini) * k / n_div)),
                    )
                    for k in range(n_div + 1)
                ]
                for i in range(len(pts_arc) - 1):
                    segs.append((pts_arc[i], pts_arc[i + 1]))

        elif dxft == "CIRCLE" and modo == "parede":
            cx, cy = float(ent.dxf.center.x) * escala, float(ent.dxf.center.y) * escala
            r = float(ent.dxf.radius) * escala
            if r > 1e-3:
                n_div = 16
                pts_cir = [
                    (cx + r * math.cos(2.0 * math.pi * k / n_div), cy + r * math.sin(2.0 * math.pi * k / n_div))
                    for k in range(n_div + 1)
                ]
                for i in range(len(pts_cir) - 1):
                    segs.append((pts_cir[i], pts_cir[i + 1]))

        elif dxft in ("ELLIPSE", "SPLINE") and modo == "parede":
            caminho_p = ezdxf.path.make_path(ent)
            pts_fl = [(float(v.x) * escala, float(v.y) * escala) for v in caminho_p.flattening(0.08 / max(escala, 1e-4))]
            for i in range(len(pts_fl) - 1):
                if dist_2d(pts_fl[i], pts_fl[i + 1]) > 1e-4:
                    segs.append((pts_fl[i], pts_fl[i + 1]))

        elif dxft == "INSERT" and modo == "parede":
            if _eh_bloco_vegetacao_ou_muito_pesado(ent):
                return segs
            for ve in ent.virtual_entities():
                segs.extend(extrair_segmentos_entidade_dxf(ve, escala=escala, modo="parede"))
    except Exception:
        pass

    return segs


def verificar_parede_continua_no_trecho(pa, pb, paredes_segs: list, indice_paredes: _IndiceEspacialSegs | None = None) -> bool:
    vx, vy = pb[0] - pa[0], pb[1] - pa[1]
    comp = math.hypot(vx, vy)
    if comp < 0.20:
        return False
    ux, uy = vx / comp, vy / comp
    nx, ny = -uy, ux
    mx, my = (pa[0] + pb[0]) / 2.0, (pa[1] + pb[1]) / 2.0

    candidatas = (
        indice_paredes.consultar_bbox(min(pa[0], pb[0]), min(pa[1], pb[1]), max(pa[0], pb[0]), max(pa[1], pb[1]), margem=0.35)
        if indice_paredes is not None
        else paredes_segs
    )
    linhas_paralelas_no_meio = 0
    for w1, w2 in candidatas:
        w_len = dist_2d(w1, w2)
        if w_len < comp * 0.65:
            continue
        wux, wuy = (w2[0] - w1[0]) / w_len, (w2[1] - w1[1]) / w_len
        if abs(ux * wux + uy * wuy) >= 0.90:
            dist_perp = abs((w1[0] - mx) * nx + (w1[1] - my) * ny)
            if dist_perp <= 0.24:
                s1 = (w1[0] - pa[0]) * ux + (w1[1] - pa[1]) * uy
                s2 = (w2[0] - pa[0]) * ux + (w2[1] - pa[1]) * uy
                s_min, s_max = min(s1, s2), max(s1, s2)
                if s_min <= comp * 0.25 and s_max >= comp * 0.75:
                    linhas_paralelas_no_meio += 1

    return linhas_paralelas_no_meio >= 2


def centralizar_segmento_na_espessura_da_parede(
    p1_in,
    p2_in,
    paredes_segs: list,
    exigir_abertura: bool = True,
    exigir_hospedeira: bool = True,
    indice_paredes: _IndiceEspacialSegs | None = None,
):
    vx, vy = p2_in[0] - p1_in[0], p2_in[1] - p1_in[1]
    comp = math.hypot(vx, vy)
    if comp < 0.38 or comp > 4.20 or not paredes_segs:
        return None, None, comp, (0.0, 0.075), 0.15, False, False

    ux, uy = vx / comp, vy / comp
    nx, ny = -uy, ux

    if exigir_abertura and verificar_parede_continua_no_trecho(p1_in, p2_in, paredes_segs, indice_paredes=indice_paredes):
        return None, None, comp, (0.0, 0.075), 0.15, False, False

    deslocamentos_n = []
    espessuras = []
    tem_apoio_esq = False
    tem_apoio_dir = False
    tem_batente_esq = False
    tem_batente_dir = False
    tem_colinear_esq = False
    tem_colinear_dir = False

    candidatas = (
        indice_paredes.consultar_bbox(min(p1_in[0], p2_in[0]), min(p1_in[1], p2_in[1]), max(p1_in[0], p2_in[0]), max(p1_in[1], p2_in[1]), margem=0.40)
        if indice_paredes is not None
        else paredes_segs
    )
    for w1, w2 in candidatas:
        w_len = dist_2d(w1, w2)
        if w_len < 0.05:
            continue
        wux, wuy = (w2[0] - w1[0]) / w_len, (w2[1] - w1[1]) / w_len
        alinhamento = abs(ux * wux + uy * wuy)

        if alinhamento <= 0.25:
            d1 = distancia_ponto_segmento_2d(p1_in[0], p1_in[1], w1[0], w1[1], w2[0], w2[1])
            d2 = distancia_ponto_segmento_2d(p2_in[0], p2_in[1], w1[0], w1[1], w2[0], w2[1])
            eh_batente = 0.07 <= w_len <= 0.35

            if d1 <= 0.25:
                tem_apoio_esq = True
                if eh_batente:
                    tem_batente_esq = True
                    bmx, bmy = 0.5 * (w1[0] + w2[0]), 0.5 * (w1[1] + w2[1])
                    deslocamentos_n.append((bmx - p1_in[0]) * nx + (bmy - p1_in[1]) * ny)
                    espessuras.append(w_len)
            if d2 <= 0.25:
                tem_apoio_dir = True
                if eh_batente:
                    tem_batente_dir = True
                    bmx, bmy = 0.5 * (w1[0] + w2[0]), 0.5 * (w1[1] + w2[1])
                    deslocamentos_n.append((bmx - p2_in[0]) * nx + (bmy - p2_in[1]) * ny)
                    espessuras.append(w_len)

        elif alinhamento >= 0.88:
            dist_n = (w1[0] - p1_in[0]) * nx + (w1[1] - p1_in[1]) * ny
            if abs(dist_n) <= 0.26:
                s1 = (w1[0] - p1_in[0]) * ux + (w1[1] - p1_in[1]) * uy
                s2 = (w2[0] - p1_in[0]) * ux + (w2[1] - p1_in[1]) * uy
                s_min, s_max = min(s1, s2), max(s1, s2)
                if s_max >= -0.22 and s_min <= 0.22:
                    tem_apoio_esq = True
                    tem_colinear_esq = True
                    deslocamentos_n.append(dist_n)
                if s_min <= comp + 0.22 and s_max >= comp - 0.22:
                    tem_apoio_dir = True
                    tem_colinear_dir = True
                    deslocamentos_n.append(dist_n)

    if not (tem_apoio_esq and tem_apoio_dir):
        return None, None, comp, (0.0, 0.075), 0.15, False, False

    tem_hospedeira = tem_colinear_esq or tem_colinear_dir or (tem_batente_esq and tem_batente_dir)
    if exigir_hospedeira and not tem_hospedeira:
        return None, None, comp, (0.0, 0.075), 0.15, False, False

    if deslocamentos_n:
        d_min, d_max = min(deslocamentos_n), max(deslocamentos_n)
        d_medio = 0.5 * (d_min + d_max)
        if abs(d_medio) > 0.22:
            d_medio = 0.0
        if not espessuras and 0.08 <= (d_max - d_min) <= 0.34:
            espessuras.append(d_max - d_min)
    else:
        d_medio = 0.0

    esp_uso = sum(espessuras) / len(espessuras) if espessuras else 0.15
    esp_uso = round(max(0.10, min(0.30, esp_uso)), 3)
    p1_c = (round(p1_in[0] + d_medio * nx, 4), round(p1_in[1] + d_medio * ny, 4))
    p2_c = (round(p2_in[0] + d_medio * nx, 4), round(p2_in[1] + d_medio * ny, 4))
    offset_norm = (round(nx * (esp_uso / 2.0), 4), round(ny * (esp_uso / 2.0), 4))
    return p1_c, p2_c, round(comp, 3), offset_norm, esp_uso, True, tem_hospedeira


def _segmento_tem_folha(p_ini, p_fim, segs_folhas: list) -> bool:
    vx, vy = p_fim[0] - p_ini[0], p_fim[1] - p_ini[1]
    comp_c = math.hypot(vx, vy)
    if comp_c < 0.35:
        return False
    ux, uy = vx / comp_c, vy / comp_c
    mx, my = 0.5 * (p_ini[0] + p_fim[0]), 0.5 * (p_ini[1] + p_fim[1])
    for f1, f2 in segs_folhas:
        f_len = dist_2d(f1, f2)
        if 0.42 <= f_len <= 1.65:
            fux, fuy = (f2[0] - f1[0]) / f_len, (f2[1] - f1[1]) / f_len
            if abs(ux * fux + uy * fuy) >= 0.88:
                if distancia_ponto_segmento_2d(mx, my, f1[0], f1[1], f2[0], f2[1]) <= 0.16:
                    return True
    return False


def extrair_vao_porta_por_arco_tuple(arco_info, paredes_segs: list, segs_folhas_porta: list, indice_paredes: _IndiceEspacialSegs | None = None):
    centro, r, e1, e2 = arco_info
    candidatos = [(centro, e1, e2), (centro, e2, e1)]
    melhor_cand = None
    melhor_score = -999.0

    for p_ini, p_fim, e_outro in candidatos:
        p1_c, p2_c, larg_c, off_c, esp_c, ok_w, tem_hosp = centralizar_segmento_na_espessura_da_parede(
            p_ini, p_fim, paredes_segs, exigir_abertura=True, exigir_hospedeira=False, indice_paredes=indice_paredes
        )
        if not ok_w:
            continue

        tem_folha_aqui = _segmento_tem_folha(p_ini, p_fim, segs_folhas_porta)
        outro_tem_folha = _segmento_tem_folha(p_ini, e_outro, segs_folhas_porta)

        score = 100.0
        if tem_hosp:
            score += 55.0
        if outro_tem_folha:
            score += 45.0
        if tem_folha_aqui:
            score -= 95.0

        if score > melhor_score:
            melhor_score = score
            melhor_cand = (p1_c, p2_c, larg_c, off_c, esp_c, (p_ini, e_outro))

    return melhor_cand


def calcular_extensao_verga_na_parede(
    p1_vao,
    p2_vao,
    paredes_segs: list,
    max_ext: float = 0.30,
    offset_padrao=(0.0, 0.075),
    indice_paredes: _IndiceEspacialSegs | None = None,
):
    vx, vy = p2_vao[0] - p1_vao[0], p2_vao[1] - p1_vao[1]
    comp_vao = math.hypot(vx, vy)
    if comp_vao < 1e-4:
        return p1_vao, p2_vao, 0.0, 0.0, offset_padrao
    ux, uy = vx / comp_vao, vy / comp_vao
    nx, ny = -uy, ux

    esp_metade = math.hypot(offset_padrao[0], offset_padrao[1])
    if esp_metade < 0.04 or esp_metade > 0.18:
        esp_metade = 0.075
    offset_correto = (round(nx * esp_metade, 4), round(ny * esp_metade, 4))

    candidatas = (
        indice_paredes.consultar_bbox(min(p1_vao[0], p2_vao[0]), min(p1_vao[1], p2_vao[1]), max(p1_vao[0], p2_vao[0]), max(p1_vao[1], p2_vao[1]), margem=max_ext + 0.35)
        if indice_paredes is not None
        else paredes_segs
    )
    avan_esq, avan_dir = 0.0, 0.0
    for w1, w2 in candidatas:
        wx, wy = w2[0] - w1[0], w2[1] - w1[1]
        w_len = math.hypot(wx, wy)
        if w_len < 0.06:
            continue
        wux, wuy = wx / w_len, wy / w_len
        if abs(ux * wux + uy * wuy) >= 0.90:
            dist_perp = abs((w1[0] - p1_vao[0]) * nx + (w1[1] - p1_vao[1]) * ny)
            if dist_perp <= 0.24:
                s1 = (w1[0] - p1_vao[0]) * ux + (w1[1] - p1_vao[1]) * uy
                s2 = (w2[0] - p1_vao[0]) * ux + (w2[1] - p1_vao[1]) * uy
                s_min, s_max = min(s1, s2), max(s1, s2)
                if -0.08 <= s_max <= 0.10 and s_min < -0.02:
                    avan_esq = max(avan_esq, min(max_ext, abs(s_min)))
                if (comp_vao - 0.10) <= s_min <= (comp_vao + 0.08) and s_max > (comp_vao + 0.02):
                    avan_dir = max(avan_dir, min(max_ext, s_max - comp_vao))

    p1_ext = (round(p1_vao[0] - ux * avan_esq, 4), round(p1_vao[1] - uy * avan_esq, 4))
    p2_ext = (round(p2_vao[0] + ux * avan_dir, 4), round(p2_vao[1] + uy * avan_dir, 4))
    return p1_ext, p2_ext, round(avan_esq, 3), round(avan_dir, 3), offset_correto


def _extrair_esquadrias_separadas(
    msp,
    layers_portas: list[str],
    layers_janelas: list[str],
    paredes_segs: list,
    escala: float,
    exigir_vao_aberto_janelas: bool = True,
    soleira_padrao: float = 0.02,
    alt_porta_padrao: float = 2.10,
    peitoril_padrao: float = 1.00,
    alt_janela_padrao: float = 1.20,
    alt_verga_padrao: float = 0.10,
    ext_verga_padrao: float = 0.30,
    por_layer: dict | None = None,
    indice_paredes: _IndiceEspacialSegs | None = None,
) -> list[dict]:
    if (not layers_portas and not layers_janelas) or not paredes_segs:
        return []

    set_portas = set(layers_portas)
    set_janelas = set(layers_janelas)

    arcos_portas = []
    segs_folhas_porta = []
    candidatos_porta_sem_arco = []
    candidatos_janela = []

    def _coletar_entidade_porta(ent, nome_ref: str, ly: str, prof: int = 0):
        if prof > 2 or ent is None:
            return
        dxft = ent.dxftype()
        if dxft == "INSERT":
            nb = str(ent.dxf.name)
            try:
                for ve in ent.virtual_entities():
                    _coletar_entidade_porta(ve, nb, ly, prof + 1)
            except Exception:
                pass
        elif dxft in ("ARC", "LWPOLYLINE"):
            for arc in _extrair_arcos_porta_de_entidade(ent, escala):
                arcos_portas.append((arc, nome_ref, ly))
            if dxft == "LWPOLYLINE":
                segs_e = extrair_segmentos_entidade_dxf(ent, escala=escala, modo="esquadria")
                segs_folhas_porta.extend(segs_e)
                for s1, s2 in segs_e:
                    candidatos_porta_sem_arco.append((s1, s2, nome_ref, ly))
        elif dxft in ("LINE", "POLYLINE", "MLINE"):
            segs_e = extrair_segmentos_entidade_dxf(ent, escala=escala, modo="esquadria")
            segs_folhas_porta.extend(segs_e)
            for s1, s2 in segs_e:
                candidatos_porta_sem_arco.append((s1, s2, nome_ref, ly))

    def _coletar_entidade_janela(ent, nome_ref: str, ly: str, prof: int = 0):
        if prof > 2 or ent is None:
            return
        dxft = ent.dxftype()
        if dxft == "INSERT":
            nb = str(ent.dxf.name)
            arcos_b = []
            segs_b = []
            try:
                for ve in ent.virtual_entities():
                    arcos_b.extend(_extrair_arcos_porta_de_entidade(ve, escala))
                    segs_b.extend(extrair_segmentos_entidade_dxf(ve, escala=escala, modo="esquadria"))
            except Exception:
                pass
            if arcos_b:
                return
            if segs_b:
                maior_s = max(segs_b, key=lambda s: dist_2d(s[0], s[1]))
                candidatos_janela.append((maior_s[0], maior_s[1], nb, ly))
        elif dxft in ("LINE", "LWPOLYLINE", "POLYLINE", "MLINE"):
            for s1, s2 in extrair_segmentos_entidade_dxf(ent, escala=escala, modo="esquadria"):
                candidatos_janela.append((s1, s2, nome_ref, ly))

    if indice_paredes is None:
        indice_paredes = _IndiceEspacialSegs(paredes_segs, passo=1.0)
    if por_layer is None:
        por_layer = _indexar_entidades_msp_por_layer(msp)

    for lp in layers_portas:
        for ent in por_layer.get(lp, ()):
            if not _eh_bloco_vegetacao_ou_muito_pesado(ent):
                _coletar_entidade_porta(ent, f"Porta ({lp})", lp)

    if segs_folhas_porta and layers_portas:
        grade_pontas: dict[tuple[int, int], list[tuple[float, float]]] = {}
        for f1, f2 in segs_folhas_porta:
            if 0.42 <= dist_2d(f1, f2) <= 1.65:
                for px, py in (f1, f2):
                    grade_pontas.setdefault((int(math.floor(px * 2.0)), int(math.floor(py * 2.0))), []).append((px, py))

        def _ponta_proxima(ax: float, ay: float) -> bool:
            gx, gy = int(math.floor(ax * 2.0)), int(math.floor(ay * 2.0))
            for dx_g in (-1, 0, 1):
                for dy_g in (-1, 0, 1):
                    for px, py in grade_pontas.get((gx + dx_g, gy + dy_g), ()):
                        if math.hypot(ax - px, ay - py) <= 0.25:
                            return True
            return False

        if grade_pontas:
            ly_ref_p = layers_portas[0]
            for ly_ent, ents_ly in por_layer.items():
                if ly_ent in set_portas:
                    continue
                for ent in ents_ly:
                    dxft = ent.dxftype()
                    if dxft in ("ARC", "LWPOLYLINE"):
                        for arc in _extrair_arcos_porta_de_entidade(ent, escala):
                            (cx, cy), _, e1, e2 = arc
                            if _ponta_proxima(cx, cy) or _ponta_proxima(e1[0], e1[1]) or _ponta_proxima(e2[0], e2[1]):
                                arcos_portas.append((arc, f"Porta ({ly_ref_p})", ly_ref_p))

    for lj in layers_janelas:
        for ent in por_layer.get(lj, ()):
            if not _eh_bloco_vegetacao_ou_muito_pesado(ent):
                _coletar_entidade_janela(ent, f"Janela ({lj})", lj)

    vaos_registrados = []
    folhas_portas_confirmadas = []
    esquadrias = []
    cnt_p, cnt_j = 0, 0

    def vao_ja_existe(p1_n, p2_n) -> bool:
        mx_n, my_n = 0.5 * (p1_n[0] + p2_n[0]), 0.5 * (p1_n[1] + p2_n[1])
        for v_p1, v_p2 in vaos_registrados:
            vmx, vmy = 0.5 * (v_p1[0] + v_p2[0]), 0.5 * (v_p1[1] + v_p2[1])
            if math.hypot(mx_n - vmx, my_n - vmy) <= 0.42:
                return True
            if distancia_ponto_segmento_2d(mx_n, my_n, v_p1[0], v_p1[1], v_p2[0], v_p2[1]) <= 0.24:
                return True
        return False

    def _adicionar_esquadria(subtipo: str, p1_v, p2_v, larg_r: float, off_n, esp_w: float, nome_b: str, ly_b: str):
        nonlocal cnt_p, cnt_j
        vaos_registrados.append((p1_v, p2_v))
        p1_ext, p2_ext, _, _, off_cor = calcular_extensao_verga_na_parede(
            p1_v, p2_v, paredes_segs, max_ext=ext_verga_padrao, offset_padrao=off_n, indice_paredes=indice_paredes
        )
        cx_f = round(0.5 * (p1_v[0] + p2_v[0]), 4)
        cy_f = round(0.5 * (p1_v[1] + p2_v[1]), 4)

        if subtipo == "Porta":
            cnt_p += 1
            eid = f"P{cnt_p:02d}"
            peit, alt, sol = 0.0, alt_porta_padrao, soleira_padrao
        else:
            cnt_j += 1
            eid = f"J{cnt_j:02d}"
            eh_basc = any(k in normalizar_texto(nome_b) for k in ["BASC", "BANH", "WC", "ALTA"])
            peit = 1.60 if eh_basc else peitoril_padrao
            alt = 0.60 if eh_basc else alt_janela_padrao
            sol = 0.0

        esq_nova = {
            "id": eid,
            "ativa": True,
            "tipo": subtipo,
            "nome_bloco": nome_b,
            "layer": ly_b,
            "ambiente": "",
            "p1_vao": list(p1_v),
            "p2_vao": list(p2_v),
            "p1_ext": list(p1_ext),
            "p2_ext": list(p2_ext),
            "offset_norm": list(off_cor),
            "espessura": esp_w,
            "largura": round(larg_r, 3),
            "largura_dxf": round(larg_r, 3),
            "peitoril": round(peit, 3),
            "altura": round(alt, 3),
            "soleira": round(sol, 3),
            "alt_verga": round(alt_verga_padrao, 3),
            "ext_verga": round(ext_verga_padrao, 3),
            "cx": cx_f,
            "cy": cy_f,
        }
        mesq.normalizar_esquadria_campos(esq_nova)
        esquadrias.append(esq_nova)

    for arc_tuple, nome_p, ly_p in arcos_portas:
        res_p = extrair_vao_porta_por_arco_tuple(arc_tuple, paredes_segs, segs_folhas_porta, indice_paredes=indice_paredes)
        if res_p is not None:
            p1_v, p2_v, larg_r, off_n, esp_w, seg_folha = res_p
            folhas_portas_confirmadas.append(seg_folha)
            if not vao_ja_existe(p1_v, p2_v):
                _adicionar_esquadria("Porta", p1_v, p2_v, larg_r, off_n, esp_w, nome_p, ly_p)

    candidatos_porta_sem_arco.sort(key=lambda item: dist_2d(item[0], item[1]), reverse=True)
    for s1, s2, nome_p, ly_p in candidatos_porta_sem_arco:
        comp_p = dist_2d(s1, s2)
        if not (0.55 <= comp_p <= 3.60):
            continue
        if _segmento_tem_folha(s1, s2, folhas_portas_confirmadas):
            continue
        if ly_p in set_janelas and comp_p < 1.55:
            continue
        p1_v, p2_v, larg_r, off_n, esp_w, ok_w, _ = centralizar_segmento_na_espessura_da_parede(
            s1, s2, paredes_segs, exigir_abertura=True, exigir_hospedeira=True, indice_paredes=indice_paredes
        )
        if ok_w and not vao_ja_existe(p1_v, p2_v):
            _adicionar_esquadria("Porta", p1_v, p2_v, larg_r, off_n, esp_w, nome_p, ly_p)

    candidatos_janela.sort(key=lambda item: dist_2d(item[0], item[1]), reverse=True)
    for s1, s2, nome_j, ly_j in candidatos_janela:
        comp_j = dist_2d(s1, s2)
        if not (0.40 <= comp_j <= 3.80):
            continue
        if _segmento_tem_folha(s1, s2, folhas_portas_confirmadas):
            continue
        p1_v, p2_v, larg_r, off_n, esp_w, ok_w, _ = centralizar_segmento_na_espessura_da_parede(
            s1, s2, paredes_segs, exigir_abertura=exigir_vao_aberto_janelas, exigir_hospedeira=True, indice_paredes=indice_paredes
        )
        if ok_w and not vao_ja_existe(p1_v, p2_v):
            _adicionar_esquadria("Janela", p1_v, p2_v, larg_r, off_n, esp_w, nome_j, ly_j)

    return esquadrias


def _extrair_textos(msp, layers_textos: list[str], escala: float) -> list[dict]:
    textos = []
    set_layers = set(layers_textos) if layers_textos else None
    for ent in msp:
        tipo = ent.dxftype()
        if tipo not in ("TEXT", "MTEXT"):
            continue
        if set_layers and ent.dxf.layer not in set_layers:
            continue
        if tipo == "TEXT":
            conteudo = ent.dxf.text.strip()
            x, y = float(ent.dxf.insert.x) * escala, float(ent.dxf.insert.y) * escala
        else:
            conteudo = ent.plain_text().strip().replace("\n", " ")
            x, y = float(ent.dxf.insert.x) * escala, float(ent.dxf.insert.y) * escala
        if conteudo and len(conteudo) <= 45:
            limpo = conteudo.replace(".", "").replace(",", "").replace("m²", "").replace(" ", "")
            if not limpo.isdigit():
                textos.append({"texto": conteudo, "x": x, "y": y})
    return textos


def _detectar_ambientes(
    paredes_segs: list,
    esquadrias: list[dict],
    textos: list[dict],
    soleiras_segs: list | None = None,
) -> list[dict]:
    if not paredes_segs:
        return []

    r_barreira = 0.055
    linhas_por_raio: dict[float, list] = {}

    def _add_linha_bar(r_val: float, pa, pb):
        rk = round(float(r_val), 3)
        linhas_por_raio.setdefault(rk, []).append((pa, pb))

    for p1, p2 in paredes_segs:
        L = dist_2d(p1, p2)
        if L < 0.04:
            continue
        ux, uy = (p2[0] - p1[0]) / L, (p2[1] - p1[1]) / L
        _add_linha_bar(r_barreira, (p1[0] - ux * 0.03, p1[1] - uy * 0.03), (p2[0] + ux * 0.03, p2[1] + uy * 0.03))

    for esq in esquadrias:
        p1, p2 = esq["p1_vao"], esq["p2_vao"]
        L = dist_2d(p1, p2)
        if L < 0.15:
            continue
        ux, uy = (p2[0] - p1[0]) / L, (p2[1] - p1[1]) / L
        ext = 0.25
        r_esq = max(r_barreira, float(esq.get("espessura", 0.15)) / 2.0 + r_barreira)
        _add_linha_bar(r_esq, (p1[0] - ux * ext, p1[1] - uy * ext), (p2[0] + ux * ext, p2[1] + uy * ext))

    for p1, p2 in (soleiras_segs or []):
        L = dist_2d(p1, p2)
        if L < 0.10:
            continue
        ux, uy = (p2[0] - p1[0]) / L, (p2[1] - p1[1]) / L
        _add_linha_bar(r_barreira, (p1[0] - ux * 0.15, p1[1] - uy * 0.15), (p2[0] + ux * 0.15, p2[1] + uy * 0.15))

    xs = [p[0] for s in paredes_segs for p in s]
    ys = [p[1] for s in paredes_segs for p in s]
    minx_g, maxx_g, miny_g, maxy_g = min(xs), max(xs), min(ys), max(ys)

    envelope = box(minx_g - 2.0, miny_g - 2.0, maxx_g + 2.0, maxy_g + 2.0)
    # Buffer em lote (1 chamada C++ GEOS por espessura com cantos chanfrados/quadrados -> 5x a 20x mais rápido!)
    camadas_bar = [
        MultiLineString(segs_r).buffer(r_val, cap_style=2, join_style=2, quad_segs=1)
        for r_val, segs_r in linhas_por_raio.items()
        if segs_r
    ]
    barreira_total = camadas_bar[0] if len(camadas_bar) == 1 else unary_union(camadas_bar)
    espacos_livres = envelope.difference(barreira_total)

    ambientes = []
    idx = 0

    for p_encolhido in _iterar_poligonos(espacos_livres):
        if p_encolhido.intersects(envelope.exterior):
            continue

        area_s = p_encolhido.area
        perim_s = p_encolhido.length
        if perim_s < 1e-4 or area_s < 0.35 or (2.0 * area_s) / perim_s < 0.25:
            continue

        p_real = p_encolhido.buffer(r_barreira, join_style=2, mitre_limit=2.0).simplify(0.02, preserve_topology=True)
        if p_real.is_empty:
            continue
        if p_real.geom_type != "Polygon":
            candidatos_p = list(_iterar_poligonos(p_real))
            if not candidatos_p:
                continue
            p_real = max(candidatos_p, key=lambda g: g.area)

        area = p_real.area
        if not (0.70 <= area <= 250.0):
            continue

        idx += 1
        nome = f"Ambiente {idx:02d}"
        minx_r, miny_r, maxx_r, maxy_r = p_real.bounds
        p_real_prep = _sh_prep(p_real)
        candidatos = [
            t["texto"]
            for t in textos
            if minx_r <= t["x"] <= maxx_r and miny_r <= t["y"] <= maxy_r and p_real_prep.contains(Point(t["x"], t["y"]))
        ]
        if candidatos:
            filtrados = [c for c in candidatos if "VISTA" not in c.upper() and "PD" not in c.upper()]
            nome = (filtrados[0] if filtrados else candidatos[0])[:32]

        nome_u = normalizar_texto(nome)
        eh_molhada = any(k in nome_u for k in ["BANH", "LAV", "WC", "COZ", "AREA", "SERV", "VARAND", "SACAD"])
        eh_banh = any(k in nome_u for k in ["BANH", "WC", "LAVABO"])
        tem_gesso = not any(k in nome_u for k in ["VARAND", "SACAD", "GARAG", "QUINTAL", "EXTER"])
        minx, miny, maxx, maxy = p_real.bounds
        pt_interno = p_real.representative_point()
        coords = [(round(c[0], 4), round(c[1], 4)) for c in list(p_real.exterior.coords)]

        ambientes.append(
            {
                "id": f"AMB_{idx:02d}",
                "nome": nome,
                "area": round(area, 2),
                "cx": round(pt_interno.x, 4),
                "cy": round(pt_interno.y, 4),
                "bounds": [round(minx, 4), round(miny, 4), round(maxx, 4), round(maxy, 4)],
                "poligono": coords,
                "nivel_piso": -0.02 if eh_molhada else 0.00,
                "tem_gesso": tem_gesso,
                "altura_gesso": 2.55 if eh_molhada else 2.70,
                "espessura_gesso": 0.015,
                "peitoril_janela": 1.60 if eh_banh else 1.00,
                "altura_janela": 0.60 if eh_banh else 1.20,
                "altura_porta": 2.10,
                "altura_soleira": 0.02,
            }
        )

    ambientes.sort(key=lambda a: (-round(a["cy"], 1), round(a["cx"], 1)))
    for k, a in enumerate(ambientes, start=1):
        a["id"] = f"AMB_{k:02d}"
        if a["nome"].startswith("Ambiente "):
            a["nome"] = f"Ambiente {k:02d}"

    if not ambientes:
        ambientes.append(
            {
                "id": "AMB_01",
                "nome": "Planta Geral",
                "area": round((maxx_g - minx_g) * (maxy_g - miny_g), 2),
                "cx": round(0.5 * (minx_g + maxx_g), 4),
                "cy": round(0.5 * (miny_g + maxy_g), 4),
                "bounds": [round(minx_g, 4), round(miny_g, 4), round(maxx_g, 4), round(maxy_g, 4)],
                "poligono": [(minx_g, miny_g), (maxx_g, miny_g), (maxx_g, maxy_g), (minx_g, maxy_g), (minx_g, miny_g)],
                "nivel_piso": 0.00,
                "tem_gesso": True,
                "altura_gesso": 2.70,
                "espessura_gesso": 0.015,
                "peitoril_janela": 1.00,
                "altura_janela": 1.20,
                "altura_porta": 2.10,
                "altura_soleira": 0.02,
            }
        )
    return ambientes


def criar_telhado_dict(
    poly: Polygon,
    idx: int = 1,
    nome: str = "",
    layer: str = "",
    z_base: float = 3.02,
    tipo_telha: str = "Telha Colonial",
    num_aguas: str = "2 Águas",
    direcao_queda: str | None = None,
    modo_altura: str = "Por Inclinação (%)",
    inclinacao_pct: float = 30.0,
    altura_cumeeira: float = 1.20,
    cota_cumeeira_z: float | None = None,
    cumeeira_x: float | None = None,
    cumeeira_y: float | None = None,
    beiral: float = 0.00,
    incluir_oitoes: bool = True,
) -> dict:
    """Cria o dicionário padronizado de um telhado circunscrito ao polígono fechado `poly`."""
    poly_limpo = poly.buffer(0).simplify(0.01, preserve_topology=True)
    if poly_limpo.geom_type != "Polygon":
        cands = list(_iterar_poligonos(poly_limpo))
        poly_limpo = max(cands, key=lambda g: g.area) if cands else poly

    minx, miny, maxx, maxy = poly_limpo.bounds
    lx, ly = maxx - minx, maxy - miny
    pt_int = poly_limpo.representative_point()
    coords = [(round(c[0], 4), round(c[1], 4)) for c in list(poly_limpo.exterior.coords)]

    na = normalizar_num_aguas(num_aguas)
    dir_ok = normalizar_direcao_queda(na, direcao_queda or "", lx=lx, ly=ly)
    z_b_ok = round(float(z_base), 4)
    h_ok = round(float(altura_cumeeira), 4)
    z_c_ok = round(float(cota_cumeeira_z), 4) if cota_cumeeira_z is not None else round(z_b_ok + h_ok, 4)

    tel = {
        "id": f"TEL_{idx:02d}",
        "ativo": True,
        "nome": (nome or f"Telhado {idx:02d}")[:32],
        "layer": layer,
        "area": round(float(poly_limpo.area), 2),
        "cx": round(float(pt_int.x), 4),
        "cy": round(float(pt_int.y), 4),
        "bounds": [round(minx, 4), round(miny, 4), round(maxx, 4), round(maxy, 4)],
        "poligono": coords,
        "tipo_telha": tipo_telha,
        "num_aguas": na,
        "direcao_queda": dir_ok,
        "z_base": round(float(z_base), 4),
        "cota_cumeeira_z": z_c_ok,
        "modo_altura": modo_altura,
        "inclinacao_pct": round(float(inclinacao_pct), 2),
        "altura_cumeeira": round(float(altura_cumeeira), 4),
        "cumeeira_x": round(float(cumeeira_x), 4) if cumeeira_x is not None else round(0.5 * (minx + maxx), 4),
        "cumeeira_y": round(float(cumeeira_y), 4) if cumeeira_y is not None else round(0.5 * (miny + maxy), 4),
        "beiral": round(float(beiral), 4),
        "incluir_oitoes": bool(incluir_oitoes),
    }
    return normalizar_telhado_dict(tel, z_topo_laje=z_b_ok, idx=idx)


def _extrair_telhados_por_polilinhas(
    msp,
    layers_telhados: list[str],
    escala: float,
    nivel_base_padrao: float = 3.02,
    tipo_telha_padrao: str = "Telha Colonial",
    inclinacao_padrao: float = 30.0,
    por_layer: dict | None = None,
) -> list[dict]:
    if not layers_telhados:
        return []

    poligonos_fechados = []
    segs_abertos = []

    def _coletar_entidade_telhado(ent, ly: str, prof: int = 0):
        if prof > 2 or ent is None:
            return
        dxft = ent.dxftype()
        if dxft == "INSERT":
            try:
                for ve in ent.virtual_entities():
                    _coletar_entidade_telhado(ve, ly, prof + 1)
            except Exception:
                pass
            return

        if dxft == "LWPOLYLINE":
            pts = [(float(p[0]) * escala, float(p[1]) * escala) for p in ent.get_points(format="xy")]
            eh_fechada = getattr(ent, "closed", False) or (len(pts) >= 4 and dist_2d(pts[0], pts[-1]) <= 0.08)
            if eh_fechada and len(pts) >= 3:
                poly = Polygon(pts).buffer(0)
                for p_ok in _iterar_poligonos(poly):
                    if p_ok.area >= 0.80 and (2.0 * p_ok.area) / max(p_ok.length, 1e-4) >= 0.35:
                        poligonos_fechados.append((p_ok, ly))
                return
            for p1, p2 in extrair_segmentos_entidade_dxf(ent, escala=escala, modo="parede"):
                segs_abertos.append(((p1, p2), ly))

        elif dxft == "POLYLINE":
            pts = [(float(v.dxf.location.x) * escala, float(v.dxf.location.y) * escala) for v in ent.vertices]
            eh_fechada = getattr(ent, "is_closed", False) or (len(pts) >= 4 and dist_2d(pts[0], pts[-1]) <= 0.08)
            if eh_fechada and len(pts) >= 3:
                poly = Polygon(pts).buffer(0)
                for p_ok in _iterar_poligonos(poly):
                    if p_ok.area >= 0.80 and (2.0 * p_ok.area) / max(p_ok.length, 1e-4) >= 0.35:
                        poligonos_fechados.append((p_ok, ly))
                return
            for p1, p2 in extrair_segmentos_entidade_dxf(ent, escala=escala, modo="parede"):
                segs_abertos.append(((p1, p2), ly))

        elif dxft in ("LINE", "MLINE", "ARC", "CIRCLE"):
            for p1, p2 in extrair_segmentos_entidade_dxf(ent, escala=escala, modo="parede"):
                segs_abertos.append(((p1, p2), ly))

    if por_layer is None:
        por_layer = _indexar_entidades_msp_por_layer(msp)
    for lt in layers_telhados:
        for ent in por_layer.get(lt, ()):
            if not _eh_bloco_vegetacao_ou_muito_pesado(ent):
                _coletar_entidade_telhado(ent, lt)

    resultados_polys = []

    if poligonos_fechados:
        unicos = []
        for poly, ly in poligonos_fechados:
            duplicado = False
            for p_ex, _ in unicos:
                if poly.intersects(p_ex):
                    inter = poly.intersection(p_ex).area
                    iou = inter / max(poly.area + p_ex.area - inter, 1e-6)
                    if iou >= 0.96:
                        duplicado = True
                        break
            if not duplicado:
                unicos.append((poly, ly))

        for i, (p_out, ly_out) in enumerate(unicos):
            eh_casca_externa = False
            for j, (p_in, _) in enumerate(unicos):
                if i == j or p_in.area >= p_out.area:
                    continue
                if p_out.buffer(0.05).contains(p_in):
                    anel = p_out.difference(p_in)
                    if not anel.is_empty and anel.length > 1e-4:
                        esp_anel = (2.0 * anel.area) / anel.length
                        if esp_anel <= 0.45:
                            eh_casca_externa = True
                            break
            if not eh_casca_externa:
                resultados_polys.append((p_out, ly_out))

    if segs_abertos:
        r_bar = 0.045
        segs_bar_t = []
        xs, ys = [], []
        for (p1, p2), _ in segs_abertos:
            L = dist_2d(p1, p2)
            if L < 0.04:
                continue
            ux, uy = (p2[0] - p1[0]) / L, (p2[1] - p1[1]) / L
            segs_bar_t.append(((p1[0] - ux * 0.03, p1[1] - uy * 0.03), (p2[0] + ux * 0.03, p2[1] + uy * 0.03)))
            xs.extend([p1[0], p2[0]])
            ys.extend([p1[1], p2[1]])

        if segs_bar_t and xs and ys:
            envelope = box(min(xs) - 2.0, min(ys) - 2.0, max(xs) + 2.0, max(ys) + 2.0)
            livres = envelope.difference(MultiLineString(segs_bar_t).buffer(r_bar, cap_style=2, join_style=2, quad_segs=1))
            ly_ref = segs_abertos[0][1]
            for p_enc in _iterar_poligonos(livres):
                if p_enc.intersects(envelope.exterior):
                    continue
                if p_enc.area < 0.60 or (2.0 * p_enc.area) / max(p_enc.length, 1e-4) < 0.35:
                    continue
                p_real = p_enc.buffer(r_bar, join_style=2, mitre_limit=2.0).simplify(0.02, preserve_topology=True)
                for p_ok in _iterar_poligonos(p_real):
                    if p_ok.area < 0.80:
                        continue
                    ja_coberto = any(
                        p_ok.intersects(p_ex) and (p_ok.intersection(p_ex).area / min(p_ok.area, p_ex.area)) >= 0.80
                        for p_ex, _ in resultados_polys
                    )
                    if not ja_coberto:
                        resultados_polys.append((p_ok, ly_ref))

    resultados_polys.sort(key=lambda item: (-round(item[0].representative_point().y, 1), round(item[0].representative_point().x, 1)))
    telhados = []
    for idx, (poly, ly) in enumerate(resultados_polys, start=1):
        telhados.append(
            criar_telhado_dict(
                poly,
                idx=idx,
                nome=f"Telhado {idx:02d}",
                layer=ly,
                z_base=nivel_base_padrao,
                tipo_telha=tipo_telha_padrao,
                num_aguas="2 Águas",
                inclinacao_pct=inclinacao_padrao,
                beiral=0.00,
                incluir_oitoes=True,
            )
        )
    return telhados


def _classificar_bloco_eletrico(nome_bloco: str) -> tuple[str, str, float]:
    up = normalizar_texto(nome_bloco)
    caixa = "4x4" if ("4X4" in up or "QUAD" in up) else "4x2"
    if "INT" in up and "TOM" in up:
        return caixa, "Interruptor + Tomada", 1.10
    if "INT" in up:
        return caixa, ("Interruptor Duplo" if ("2" in up or "DUP" in up) else "Interruptor Simples"), 1.10
    if any(k in up for k in ["ALT", "AR ", "CHUV", "TV"]):
        return caixa, "Tomada Simples", 2.00
    if any(k in up for k in ["MED", "BANC"]):
        return caixa, ("Tomada Dupla" if ("2" in up or "DUP" in up) else "Tomada Simples"), 1.10
    if "3" in up or "TRIP" in up:
        return caixa, "Tomada Tripla", 0.30
    if "2" in up or "DUP" in up:
        return caixa, "Tomada Dupla", 0.30
    return caixa, "Tomada Simples", 0.30


def _extrair_eletrica(msp, layers_ele: list[str], ambientes: list[dict], escala: float) -> list[dict]:
    if not layers_ele:
        return []
    set_layers = set(layers_ele)
    amb_polys = [(a["nome"], Polygon(a["poligono"])) for a in ambientes if len(a["poligono"]) >= 4]
    pontos = []
    idx = 0

    for ent in msp:
        if ent.dxf.layer not in set_layers:
            continue
        tipo = ent.dxftype()
        if tipo == "INSERT":
            x, y = float(ent.dxf.insert.x) * escala, float(ent.dxf.insert.y) * escala
            nome_bloco = ent.dxf.name
        elif tipo == "CIRCLE":
            x, y = float(ent.dxf.center.x) * escala, float(ent.dxf.center.y) * escala
            nome_bloco = f"PONTO_{ent.dxf.layer}"
        else:
            continue

        idx += 1
        caixa, funcao, altura = _classificar_bloco_eletrico(nome_bloco)
        amb_nome = ""
        pt = Point(x, y)
        for anome, apoly in amb_polys:
            if apoly.buffer(0.22).contains(pt):
                amb_nome = anome
                break

        pontos.append(
            {
                "id": f"EL{idx:02d}",
                "bloco_dxf": nome_bloco,
                "x": round(x, 4),
                "y": round(y, 4),
                "ambiente": amb_nome,
                "caixa": caixa,
                "funcao": funcao,
                "altura_m": altura,
            }
        )
    return pontos


def _extrair_pilares(msp, layers_pilares: list[str], escala: float) -> list[dict]:
    if not layers_pilares:
        return []
    set_layers = set(layers_pilares)
    geoms = []
    for ent in msp:
        if ent.dxf.layer not in set_layers:
            continue
        tipo = ent.dxftype()
        if tipo in ("LWPOLYLINE", "POLYLINE"):
            pts = (
                [(float(p[0]) * escala, float(p[1]) * escala) for p in ent.get_points()]
                if tipo == "LWPOLYLINE"
                else [(float(v.dxf.location.x) * escala, float(v.dxf.location.y) * escala) for v in ent.vertices]
            )
            if len(pts) >= 3:
                geoms.append(Polygon(pts).buffer(0))
        elif tipo == "LINE":
            p1 = (float(ent.dxf.start.x) * escala, float(ent.dxf.start.y) * escala)
            p2 = (float(ent.dxf.end.x) * escala, float(ent.dxf.end.y) * escala)
            geoms.append(LineString([p1, p2]).buffer(0.02))
        elif tipo == "INSERT":
            cx, cy = float(ent.dxf.insert.x) * escala, float(ent.dxf.insert.y) * escala
            geoms.append(box(cx - 0.10, cy - 0.10, cx + 0.10, cy + 0.10))

    if not geoms:
        return []
    uniao = unary_union(geoms)
    polys = list(uniao.geoms) if hasattr(uniao, "geoms") else [uniao]
    pilares = []
    for i, p in enumerate(polys, start=1):
        minx, miny, maxx, maxy = p.bounds
        bx, by = maxx - minx, maxy - miny
        if 0.08 <= bx <= 2.5 and 0.08 <= by <= 2.5:
            pilares.append(
                {
                    "id": f"PIL_{i:02d}",
                    "cx": round(0.5 * (minx + maxx), 4),
                    "cy": round(0.5 * (miny + maxy), 4),
                    "bx": round(bx, 3),
                    "by": round(by, 3),
                }
            )
    return pilares


def _extrair_vigas(msp, layers_vigas: list[str], escala: float, larg_padrao: float = 0.15, alt_padrao: float = 0.40, fundo_padrao: float = 2.40) -> list[dict]:
    if not layers_vigas:
        return []
    set_layers = set(layers_vigas)
    vigas = []
    idx = 0
    for ent in msp:
        if ent.dxf.layer not in set_layers:
            continue
        for p1, p2 in extrair_segmentos_entidade_dxf(ent, escala=escala, modo="parede"):
            if dist_2d(p1, p2) < 0.30:
                continue
            idx += 1
            vigas.append(
                {
                    "id": f"V{idx:02d}",
                    "x1": round(p1[0], 4),
                    "y1": round(p1[1], 4),
                    "x2": round(p2[0], 4),
                    "y2": round(p2[1], 4),
                    "largura": larg_padrao,
                    "altura": alt_padrao,
                    "altura_fundo_piso": fundo_padrao,
                }
            )
    return vigas


def processar_planta_dxf(
    dxf_bytes: bytes,
    mapa_layers: dict,
    escala: float = 1.0,
    exigir_vao_aberto_janelas: bool = True,
    soleira_padrao: float = 0.02,
    alt_porta_padrao: float = 2.10,
    peitoril_padrao: float = 1.00,
    alt_janela_padrao: float = 1.20,
    alt_verga_padrao: float = 0.10,
    ext_verga_padrao: float = 0.30,
    viga_larg_padrao: float = 0.15,
    viga_alt_padrao: float = 0.40,
    viga_fundo_padrao: float = 2.40,
    nivel_base_telhado_padrao: float = 3.02,
) -> dict:
    doc = _ler_doc_dxf(dxf_bytes)
    msp = doc.modelspace()
    por_layer = _indexar_entidades_msp_por_layer(msp)

    paredes_segs = []
    for la in mapa_layers.get("paredes", []):
        for ent in por_layer.get(la, ()):
            for p1, p2 in extrair_segmentos_entidade_dxf(ent, escala=escala, modo="parede"):
                if dist_2d(p1, p2) >= 0.04:
                    paredes_segs.append((p1, p2))

    vistos = set()
    paredes_limpas = []
    for p1, p2 in paredes_segs:
        a = (round(p1[0], 3), round(p1[1], 3))
        b = (round(p2[0], 3), round(p2[1], 3))
        chave = (a, b) if a <= b else (b, a)
        if chave not in vistos:
            vistos.add(chave)
            paredes_limpas.append((p1, p2))

    indice_paredes = _IndiceEspacialSegs(paredes_limpas, passo=1.0)

    soleiras_segs = []
    for ls in mapa_layers.get("soleiras", []):
        for ent in por_layer.get(ls, ()):
            for p1, p2 in extrair_segmentos_entidade_dxf(ent, escala=escala, modo="parede"):
                if dist_2d(p1, p2) >= 0.10:
                    soleiras_segs.append((p1, p2))

    layers_portas = mapa_layers.get("portas", [])
    layers_janelas = mapa_layers.get("janelas", [])

    esquadrias = _extrair_esquadrias_separadas(
        msp,
        layers_portas=layers_portas,
        layers_janelas=layers_janelas,
        paredes_segs=paredes_limpas,
        escala=escala,
        exigir_vao_aberto_janelas=exigir_vao_aberto_janelas,
        soleira_padrao=soleira_padrao,
        alt_porta_padrao=alt_porta_padrao,
        peitoril_padrao=peitoril_padrao,
        alt_janela_padrao=alt_janela_padrao,
        alt_verga_padrao=alt_verga_padrao,
        ext_verga_padrao=ext_verga_padrao,
        por_layer=por_layer,
        indice_paredes=indice_paredes,
    )

    textos = _extrair_textos(msp, mapa_layers.get("textos", []), escala)
    ambientes = _detectar_ambientes(paredes_limpas, esquadrias, textos, soleiras_segs=soleiras_segs)

    amb_polys = [(a, Polygon(a["poligono"])) for a in ambientes if len(a["poligono"]) >= 4]
    for esq in esquadrias:
        pt = Point(esq["cx"], esq["cy"])
        for amb, poly in amb_polys:
            if poly.buffer(0.28).contains(pt):
                esq["ambiente"] = amb["nome"]
                if esq["tipo"] == "Janela" and any(k in normalizar_texto(amb["nome"]) for k in ["BANH", "WC", "LAVABO"]):
                    esq["peitoril"] = amb["peitoril_janela"]
                    esq["altura"] = amb["altura_janela"]
                break

    layers_tel = mapa_layers.get("telhados") or mapa_layers.get("telhado") or []
    telhados = _extrair_telhados_por_polilinhas(
        msp,
        layers_tel,
        escala=escala,
        nivel_base_padrao=nivel_base_telhado_padrao,
        por_layer=por_layer,
    )

    eletrica = _extrair_eletrica(msp, mapa_layers.get("eletrica", []), ambientes, escala)
    pilares = _extrair_pilares(msp, mapa_layers.get("pilares", []), escala)
    vigas = _extrair_vigas(
        msp,
        mapa_layers.get("vigas", []),
        escala,
        larg_padrao=viga_larg_padrao,
        alt_padrao=viga_alt_padrao,
        fundo_padrao=viga_fundo_padrao,
    )

    xs = [p[0] for s in paredes_limpas for p in s] or [0.0, 10.0]
    ys = [p[1] for s in paredes_limpas for p in s] or [0.0, 8.0]

    paredes_dict = [
        {
            "id": f"F{i:04d}",
            "x1": round(p1[0], 4),
            "y1": round(p1[1], 4),
            "x2": round(p2[0], 4),
            "y2": round(p2[1], 4),
            "comprimento": round(dist_2d(p1, p2), 4),
        }
        for i, (p1, p2) in enumerate(paredes_limpas, start=1)
    ]

    return {
        "paredes": paredes_dict,
        "esquadrias": esquadrias,
        "ambientes": ambientes,
        "telhados": telhados,
        "eletrica": eletrica,
        "pilares": pilares,
        "vigas": vigas,
        "bounds_gerais": [round(min(xs), 4), round(min(ys), 4), round(max(xs), 4), round(max(ys), 4)],
    }


def gerar_dxf_exemplo() -> bytes:
    """Planta baixa DXF com layers separadas (incluindo 2 polilinhas fechadas na layer ARQ_TELHADO)."""
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    for layer, cor in [
        ("ARQ_PAREDES", 7),
        ("ARQ_PORTAS", 5),
        ("ARQ_JANELAS", 4),
        ("ARQ_TELHADO", 14),
        ("ESTR_PILARES", 8),
        ("ESTR_VIGAS", 30),
        ("ELE_PONTOS", 1),
        ("ARQ_TEXTOS", 3),
    ]:
        doc.layers.add(layer, color=cor)

    def trecho_parede(x1, y1, x2, y2, esp=0.15):
        dx, dy = x2 - x1, y2 - y1
        L = math.hypot(dx, dy)
        nx, ny = -dy / L * (esp / 2.0), dx / L * (esp / 2.0)
        pts = [(x1 - nx, y1 - ny), (x2 - nx, y2 - ny), (x2 + nx, y2 + ny), (x1 + nx, y1 + ny)]
        msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "ARQ_PAREDES"})

    trecho_parede(0.0, 0.0, 1.2, 0.0)
    trecho_parede(2.8, 0.0, 5.5, 0.0)
    trecho_parede(6.4, 0.0, 8.0, 0.0)
    trecho_parede(8.0, 0.0, 8.0, 2.0)
    trecho_parede(8.0, 3.8, 8.0, 6.5)
    trecho_parede(0.0, 6.5, 1.2, 6.5)
    trecho_parede(2.2, 6.5, 5.2, 6.5)
    trecho_parede(6.8, 6.5, 8.0, 6.5)
    trecho_parede(0.0, 0.0, 0.0, 6.5)
    trecho_parede(4.2, 0.0, 4.2, 1.2)
    trecho_parede(4.2, 2.0, 4.2, 6.5)
    trecho_parede(0.0, 3.6, 3.5, 3.6)

    def add_porta(cx, cy, r, ang1, ang2, folha_ang):
        msp.add_arc((cx, cy), radius=r, start_angle=ang1, end_angle=ang2, dxfattribs={"layer": "ARQ_PORTAS"})
        fx = cx + r * math.cos(math.radians(folha_ang))
        fy = cy + r * math.sin(math.radians(folha_ang))
        msp.add_line((cx, cy), (fx, fy), dxfattribs={"layer": "ARQ_PORTAS"})

    add_porta(5.5, 0.0, 0.90, 0, 90, 90)
    add_porta(4.2, 1.2, 0.80, 90, 180, 180)
    add_porta(3.5, 3.6, 0.70, 0, 90, 90)

    for (x1, y1, x2, y2) in [
        (1.2, 0.0, 2.8, 0.0),
        (8.0, 2.0, 8.0, 3.8),
        (1.2, 6.5, 2.2, 6.5),
        (5.2, 6.5, 6.8, 6.5),
    ]:
        msp.add_line((x1, y1), (x2, y2), dxfattribs={"layer": "ARQ_JANELAS"})

    msp.add_lwpolyline([(0.075, 0.075), (7.925, 0.075), (7.925, 6.425), (0.075, 6.425)], close=True, dxfattribs={"layer": "ARQ_TELHADO"})
    msp.add_lwpolyline([(4.2, -2.4), (8.0, -2.4), (8.0, -0.075), (4.2, -0.075)], close=True, dxfattribs={"layer": "ARQ_TELHADO"})

    for px, py in [(0.0, 0.0), (4.2, 0.0), (8.0, 0.0), (0.0, 3.6), (4.2, 3.6), (0.0, 6.5), (4.2, 6.5), (8.0, 6.5)]:
        msp.add_lwpolyline(
            [(px - 0.10, py - 0.10), (px + 0.10, py - 0.10), (px + 0.10, py + 0.10), (px - 0.10, py + 0.10)],
            close=True,
            dxfattribs={"layer": "ESTR_PILARES"},
        )

    msp.add_line((0.0, 3.6), (8.0, 3.6), dxfattribs={"layer": "ESTR_VIGAS"})
    msp.add_line((4.2, 0.0), (4.2, 6.5), dxfattribs={"layer": "ESTR_VIGAS"})

    for bname in ["TOM_BAIXA_4X2", "TOM_DUPLA_4X2", "INT_SIMPLES_4X2", "INT_TOM_4X4", "TOM_ALTA_CHUV_4X2"]:
        blk = doc.blocks.new(name=bname)
        blk.add_circle((0, 0), radius=0.06, dxfattribs={"layer": "ELE_PONTOS"})

    msp.add_blockref("INT_SIMPLES_4X2", (4.05, 2.25), dxfattribs={"layer": "ELE_PONTOS"})
    msp.add_blockref("TOM_BAIXA_4X2", (0.15, 1.80), dxfattribs={"layer": "ELE_PONTOS"})
    msp.add_blockref("TOM_DUPLA_4X2", (2.00, 3.45), dxfattribs={"layer": "ELE_PONTOS"})
    msp.add_blockref("INT_TOM_4X4", (4.35, 2.30), dxfattribs={"layer": "ELE_PONTOS"})
    msp.add_blockref("TOM_DUPLA_4X2", (7.85, 5.20), dxfattribs={"layer": "ELE_PONTOS"})
    msp.add_blockref("TOM_ALTA_CHUV_4X2", (0.15, 5.40), dxfattribs={"layer": "ELE_PONTOS"})

    msp.add_text("QUARTO SUITE", dxfattribs={"layer": "ARQ_TEXTOS", "height": 0.25}).set_placement((1.5, 1.8))
    msp.add_text("BANH. SUITE", dxfattribs={"layer": "ARQ_TEXTOS", "height": 0.25}).set_placement((1.5, 5.0))
    msp.add_text("SALA / COZINHA", dxfattribs={"layer": "ARQ_TEXTOS", "height": 0.25}).set_placement((5.6, 3.2))

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")


def _garantir_nome_unico(nome_base: str, existentes: set[str]) -> str:
    nome = (nome_base or "Ambiente").strip()[:32]
    if nome not in existentes:
        return nome
    n = 2
    while f"{nome[:28]} {n}" in existentes:
        n += 1
    return f"{nome[:28]} {n}"


def _construir_dict_ambiente(poly: Polygon, nome: str, referencia: dict | None = None, idx: int = 1) -> dict:
    ref = referencia or {}
    nome_u = normalizar_texto(nome)
    eh_molhada = any(k in nome_u for k in ["BANH", "LAV", "WC", "COZ", "AREA", "SERV", "VARAND", "SACAD"])
    eh_banh = any(k in nome_u for k in ["BANH", "WC", "LAVABO"])
    tem_gesso_pad = not any(k in nome_u for k in ["VARAND", "SACAD", "GARAG", "QUINTAL", "EXTER"])
    minx, miny, maxx, maxy = poly.bounds
    pt_interno = poly.representative_point()
    coords = [(round(c[0], 4), round(c[1], 4)) for c in list(poly.exterior.coords)]

    return {
        "id": f"AMB_{idx:02d}",
        "nome": nome,
        "area": round(float(poly.area), 2),
        "cx": round(float(pt_interno.x), 4),
        "cy": round(float(pt_interno.y), 4),
        "bounds": [round(minx, 4), round(miny, 4), round(maxx, 4), round(maxy, 4)],
        "poligono": coords,
        "nivel_piso": float(ref.get("nivel_piso", -0.02 if eh_molhada else 0.00)),
        "tem_gesso": bool(ref.get("tem_gesso", tem_gesso_pad)),
        "altura_gesso": float(ref.get("altura_gesso", 2.55 if eh_molhada else 2.70)),
        "espessura_gesso": float(ref.get("espessura_gesso", 0.015)),
        "peitoril_janela": float(ref.get("peitoril_janela", 1.60 if eh_banh else 1.00)),
        "altura_janela": float(ref.get("altura_janela", 0.60 if eh_banh else 1.20)),
        "altura_porta": float(ref.get("altura_porta", 2.10)),
        "altura_soleira": float(ref.get("altura_soleira", 0.02)),
    }


def reassociar_elementos_aos_ambientes(dados: dict, preservar_validos: bool = False) -> None:
    amb_preps = []
    nomes_validos = set()
    for a in dados.get("ambientes", []):
        nomes_validos.add(a["nome"])
        if len(a.get("poligono", [])) >= 4:
            pb = Polygon(a["poligono"]).buffer(0.26, join_style=2, quad_segs=1)
            amb_preps.append((a["nome"], pb.bounds, _sh_prep(pb)))

    def _buscar_amb(px: float, py: float) -> str:
        pt = Point(px, py)
        for nome, (x0, y0, x1, y1), p_prep in amb_preps:
            if x0 <= px <= x1 and y0 <= py <= y1 and p_prep.contains(pt):
                return nome
        return ""

    for esq in dados.get("esquadrias", []):
        if preservar_validos and esq.get("ambiente") in nomes_validos:
            continue
        esq["ambiente"] = _buscar_amb(float(esq["cx"]), float(esq["cy"]))

    for el in dados.get("eletrica", []):
        if preservar_validos and el.get("ambiente") in nomes_validos:
            continue
        el["ambiente"] = _buscar_amb(float(el["x"]), float(el["y"]))

    for mov in dados.get("moveis", []):
        if preservar_validos and mov.get("ambiente") in nomes_validos:
            continue
        mov["ambiente"] = _buscar_amb(float(mov.get("cx", 0.0)), float(mov.get("cy", 0.0)))


def dividir_ambiente_por_linha(
    dados: dict,
    nome_ambiente: str,
    p1: tuple[float, float],
    p2: tuple[float, float],
    nome_parte_1: str = "",
    nome_parte_2: str = "",
) -> tuple[bool, str]:
    ambs = dados.get("ambientes", [])
    idx_alvo = next((i for i, a in enumerate(ambs) if a["nome"] == nome_ambiente), None)
    if idx_alvo is None:
        return False, f"Ambiente '{nome_ambiente}' não encontrado."

    L = dist_2d(p1, p2)
    if L < 0.05:
        return False, "Os pontos P1 e P2 da linha divisória precisam estar separados."

    amb_orig = ambs[idx_alvo]
    poly = Polygon(amb_orig["poligono"]).buffer(0)
    if poly.is_empty:
        return False, "Polígono do ambiente inválido."

    ux, uy = (p2[0] - p1[0]) / L, (p2[1] - p1[1]) / L
    ext = 0.08
    linha = LineString([(p1[0] - ux * ext, p1[1] - uy * ext), (p2[0] + ux * ext, p2[1] + uy * ext)])

    try:
        resultado = split(poly, linha)
    except Exception as exc:
        return False, f"Não foi possível dividir o polígono: {exc}"

    partes = [p for p in _iterar_poligonos(resultado) if p.area >= 0.30]
    if len(partes) < 2:
        return False, "A linha divisória não cruzou o ambiente de ponta a ponta. Ajuste a posição ou extensão da linha."

    partes.sort(key=lambda g: (-round(g.representative_point().y, 1), round(g.representative_point().x, 1)))

    nomes_usados = {a["nome"] for i, a in enumerate(ambs) if i != idx_alvo}
    novos_ambs = []
    sugestoes_nome = [
        (nome_parte_1 or f"{nome_ambiente} A").strip(),
        (nome_parte_2 or f"{nome_ambiente} B").strip(),
    ]

    for k, p_sub in enumerate(partes):
        base_n = sugestoes_nome[k] if k < len(sugestoes_nome) else f"{nome_ambiente} {k + 1}"
        nome_final = _garantir_nome_unico(base_n, nomes_usados)
        nomes_usados.add(nome_final)
        novos_ambs.append(_construir_dict_ambiente(p_sub, nome_final, referencia=amb_orig))

    dados["ambientes"] = ambs[:idx_alvo] + novos_ambs + ambs[idx_alvo + 1 :]
    for k, a in enumerate(dados["ambientes"], start=1):
        a["id"] = f"AMB_{k:02d}"

    reassociar_elementos_aos_ambientes(dados)
    nomes_criados = ", ".join(a["nome"] for a in novos_ambs)
    return True, f"'{nome_ambiente}' dividido em {len(novos_ambs)} ambientes: {nomes_criados}."


def unir_ambientes(dados: dict, nomes_ambientes: list[str], novo_nome: str) -> tuple[bool, str]:
    if len(nomes_ambientes) < 2:
        return False, "Selecione pelo menos 2 ambientes para unir."

    set_alvo = set(nomes_ambientes)
    ambs = dados.get("ambientes", [])
    selecionados = [a for a in ambs if a["nome"] in set_alvo]
    restantes = [a for a in ambs if a["nome"] not in set_alvo]

    if len(selecionados) < 2:
        return False, "Não foi possível localizar todos os ambientes selecionados."

    polys = [Polygon(a["poligono"]).buffer(0) for a in selecionados if len(a.get("poligono", [])) >= 4]
    uniao = unary_union(polys)

    if uniao.geom_type != "Polygon":
        for raio_ponte in (0.08, 0.14, 0.22):
            fechado = unary_union([p.buffer(raio_ponte, join_style=2, mitre_limit=2.0) for p in polys]).buffer(
                -raio_ponte, join_style=2, mitre_limit=2.0
            )
            if fechado.geom_type == "Polygon" and not fechado.is_empty:
                uniao = fechado.simplify(0.015, preserve_topology=True)
                break

    if uniao.geom_type != "Polygon" or uniao.is_empty:
        return False, "Os ambientes selecionados não são adjacentes (estão muito distantes para formar um único cômodo)."

    nomes_usados = {a["nome"] for a in restantes}
    nome_final = _garantir_nome_unico(novo_nome or f"{selecionados[0]['nome']} + {selecionados[1]['nome']}", nomes_usados)
    amb_unido = _construir_dict_ambiente(uniao, nome_final, referencia=selecionados[0])

    dados["ambientes"] = restantes + [amb_unido]
    dados["ambientes"].sort(key=lambda a: (-round(a["cy"], 1), round(a["cx"], 1)))
    for k, a in enumerate(dados["ambientes"], start=1):
        a["id"] = f"AMB_{k:02d}"

    reassociar_elementos_aos_ambientes(dados)
    return True, f"{len(selecionados)} ambientes unidos em '{nome_final}' ({amb_unido['area']:.2f} m²)."


def _extrair_numero_id(codigo: str, prefixo: str) -> int:
    m = re.match(rf"^{re.escape(prefixo)}(\d+)$", str(codigo or "").strip(), flags=re.IGNORECASE)
    return int(m.group(1)) if m else 0


def _vetor_direcao_esquadria(esq: dict) -> tuple[float, float]:
    p1 = esq.get("p1_vao", [0.0, 0.0])
    p2 = esq.get("p2_vao", [1.0, 0.0])
    dx, dy = float(p2[0]) - float(p1[0]), float(p2[1]) - float(p1[1])
    L = math.hypot(dx, dy)
    if L < 1e-5:
        return (1.0, 0.0)
    return (dx / L, dy / L)


def _reaplicar_operacoes_ambientes(dados_novos: dict, operacoes_ambientes: list[dict]) -> int:
    aplicadas = 0
    for op in (operacoes_ambientes or []):
        tipo_op = op.get("tipo")
        if tipo_op == "dividir":
            p1 = tuple(op.get("p1", [0.0, 0.0]))
            p2 = tuple(op.get("p2", [0.0, 0.0]))
            linha_op = LineString([p1, p2])
            mid_pt = Point(0.5 * (p1[0] + p2[0]), 0.5 * (p1[1] + p2[1]))
            alvo_nome = None
            melhor_len = 0.0
            for a in dados_novos.get("ambientes", []):
                if len(a.get("poligono", [])) < 4:
                    continue
                poly = Polygon(a["poligono"]).buffer(0)
                if poly.contains(mid_pt):
                    alvo_nome = a["nome"]
                    break
                inter = poly.intersection(linha_op)
                if not inter.is_empty and inter.length > max(0.15, melhor_len):
                    melhor_len = inter.length
                    alvo_nome = a["nome"]
            if alvo_nome:
                ok, _ = dividir_ambiente_por_linha(
                    dados_novos,
                    alvo_nome,
                    p1,
                    p2,
                    op.get("nome_1", ""),
                    op.get("nome_2", ""),
                )
                if ok:
                    aplicadas += 1

        elif tipo_op == "unir":
            pontos = op.get("pontos", [])
            nomes_encontrados = []
            for pt_xy in pontos:
                pt = Point(float(pt_xy[0]), float(pt_xy[1]))
                for a in dados_novos.get("ambientes", []):
                    if len(a.get("poligono", [])) < 4:
                        continue
                    if Polygon(a["poligono"]).buffer(0.05).contains(pt):
                        if a["nome"] not in nomes_encontrados:
                            nomes_encontrados.append(a["nome"])
                        break
            if len(nomes_encontrados) >= 2:
                ok, _ = unir_ambientes(dados_novos, nomes_encontrados, op.get("novo_nome", ""))
                if ok:
                    aplicadas += 1
    return aplicadas


def mesclar_projeto_dxf(
    dados_antigos: dict,
    dados_novos: dict,
    operacoes_ambientes: list[dict] | None = None,
    reaplicar_ops_ambientes: bool = True,
) -> tuple[dict, dict]:
    """
    Smart Sync (Atualização Diferencial):
    Combina a geometria recém-lida do AutoCAD (.dxf) com todas as edições salvas
    (ambientes, gesso, portas/janelas, múltiplos telhados com cumeeira X/Y, pontos elétricos e vigas).
    """
    if not dados_antigos:
        return dados_novos, {
            "amb_mantidos": 0,
            "amb_novos": len(dados_novos.get("ambientes", [])),
            "esq_mantidas": 0,
            "esq_novas": len(dados_novos.get("esquadrias", [])),
            "esq_removidas": 0,
            "tel_mantidos": 0,
            "tel_novos": len(dados_novos.get("telhados", [])),
            "el_mantidos": 0,
            "ops_reaplicadas": 0,
        }

    ops_reaplicadas = 0
    if reaplicar_ops_ambientes and operacoes_ambientes:
        ops_reaplicadas = _reaplicar_operacoes_ambientes(dados_novos, operacoes_ambientes)

    # 1. MESCLAGEM DE AMBIENTES
    ambs_ant = dados_antigos.get("ambientes", [])
    ambs_nov = dados_novos.get("ambientes", [])
    polys_ant = [Polygon(a["poligono"]).buffer(0) if len(a.get("poligono", [])) >= 4 else None for a in ambs_ant]
    polys_nov = [Polygon(a["poligono"]).buffer(0) if len(a.get("poligono", [])) >= 4 else None for a in ambs_nov]

    pares_amb = []
    for in_idx, pn in enumerate(polys_nov):
        if pn is None or pn.is_empty or pn.area < 1e-4:
            continue
        for ia_idx, pa in enumerate(polys_ant):
            if pa is None or pa.is_empty or pa.area < 1e-4 or not pn.intersects(pa):
                continue
            inter_a = pn.intersection(pa).area
            if inter_a < 0.25:
                continue
            razao_min = inter_a / min(pn.area, pa.area)
            iou = inter_a / max(pn.area + pa.area - inter_a, 1e-6)
            contem_centro = pn.contains(Point(ambs_ant[ia_idx]["cx"], ambs_ant[ia_idx]["cy"]))
            if razao_min >= 0.35 or (contem_centro and razao_min >= 0.20):
                pares_amb.append((iou, inter_a, in_idx, ia_idx))

    pares_amb.sort(key=lambda x: (x[0], x[1]), reverse=True)
    usados_amb_n = set()
    usados_amb_a = set()
    nomes_amb_usados = set()

    for _, _, in_idx, ia_idx in pares_amb:
        if in_idx in usados_amb_n or ia_idx in usados_amb_a:
            continue
        usados_amb_n.add(in_idx)
        usados_amb_a.add(ia_idx)
        ant = ambs_ant[ia_idx]
        nov = ambs_nov[in_idx]

        nome_preservado = _garantir_nome_unico(ant.get("nome", nov["nome"]), nomes_amb_usados)
        nomes_amb_usados.add(nome_preservado)
        nov["nome"] = nome_preservado
        for campo in (
            "nivel_piso",
            "tem_gesso",
            "altura_gesso",
            "espessura_gesso",
            "peitoril_janela",
            "altura_janela",
            "altura_porta",
            "altura_soleira",
        ):
            if campo in ant:
                nov[campo] = ant[campo]

    for in_idx, nov in enumerate(ambs_nov):
        if in_idx not in usados_amb_n:
            nov["nome"] = _garantir_nome_unico(nov["nome"], nomes_amb_usados)
            nomes_amb_usados.add(nov["nome"])

    for k, a in enumerate(ambs_nov, start=1):
        a["id"] = f"AMB_{k:02d}"

    # 2. MESCLAGEM DE PORTAS E JANELAS
    esqs_ant = dados_antigos.get("esquadrias", [])
    esqs_nov = dados_novos.get("esquadrias", [])

    usados_esq_n = set()
    usados_esq_a = set()
    pares_esq_f1 = []
    pares_esq_f2 = []

    for in_idx, en in enumerate(esqs_nov):
        unx, uny = _vetor_direcao_esquadria(en)
        for ia_idx, ea in enumerate(esqs_ant):
            uax, uay = _vetor_direcao_esquadria(ea)
            dot = abs(unx * uax + uny * uay)
            if dot < 0.78:
                continue
            d = math.hypot(float(en["cx"]) - float(ea["cx"]), float(en["cy"]) - float(ea["cy"]))
            if d <= 0.22:
                pares_esq_f1.append((d, in_idx, ia_idx))
            elif d <= 1.20:
                mesmo_tipo = en.get("tipo") == ea.get("tipo")
                dlarg = abs(float(en["largura"]) - float(ea.get("largura_dxf", ea["largura"])))
                if mesmo_tipo or dlarg <= 0.30:
                    pares_esq_f2.append((d + (0.0 if mesmo_tipo else 0.25), in_idx, ia_idx))

    pares_esq_f1.sort(key=lambda x: x[0])
    pares_esq_f2.sort(key=lambda x: x[0])

    ids_usados_esq = set()
    max_num_p = max([_extrair_numero_id(e.get("id", ""), "P") for e in esqs_ant] + [0])
    max_num_j = max([_extrair_numero_id(e.get("id", ""), "J") for e in esqs_ant] + [0])

    def _aplicar_match_esq(in_idx: int, ia_idx: int):
        en = esqs_nov[in_idx]
        ea = esqs_ant[ia_idx]

        id_ant = str(ea.get("id", en["id"]))
        if id_ant not in ids_usados_esq:
            en["id"] = id_ant
        ids_usados_esq.add(en["id"])

        en["ativa"] = bool(ea.get("ativa", True))
        en["tipo"] = ea.get("tipo", en["tipo"])
        en["peitoril"] = float(ea.get("peitoril", en["peitoril"]))
        en["altura"] = float(ea.get("altura", en["altura"]))
        en["soleira"] = float(ea.get("soleira", en["soleira"]))
        en["alt_verga"] = float(ea.get("alt_verga", en["alt_verga"]))
        en["ext_verga"] = float(ea.get("ext_verga", en["ext_verga"]))
        for campo_tip in (
            "tipologia",
            "material",
            "sentido_abertura",
            "bandeira_fixa",
            "altura_bandeira",
            "obs_manual",
        ):
            if campo_tip in ea:
                en[campo_tip] = ea[campo_tip]
        mesq.normalizar_esquadria_campos(en)

        larg_dxf_nova = float(en.get("largura_dxf", en["largura"]))
        larg_dxf_ant = float(ea.get("largura_dxf", ea["largura"]))
        if abs(larg_dxf_nova - larg_dxf_ant) <= 0.03:
            en["largura"] = float(ea["largura"])

        amb_ant = str(ea.get("ambiente", "")).strip()
        if amb_ant and amb_ant in nomes_amb_usados:
            en["ambiente"] = amb_ant

    for lista_pares in (pares_esq_f1, pares_esq_f2):
        for _, in_idx, ia_idx in lista_pares:
            if in_idx in usados_esq_n or ia_idx in usados_esq_a:
                continue
            usados_esq_n.add(in_idx)
            usados_esq_a.add(ia_idx)
            _aplicar_match_esq(in_idx, ia_idx)

    for in_idx, en in enumerate(esqs_nov):
        if in_idx in usados_esq_n:
            continue
        if en.get("tipo") == "Porta":
            max_num_p += 1
            en["id"] = f"P{max_num_p:02d}"
        else:
            max_num_j += 1
            en["id"] = f"J{max_num_j:02d}"
        ids_usados_esq.add(en["id"])

    # 3. MESCLAGEM DE TELHADOS (preserva cota_cumeeira_z, cumeeira_x, cumeeira_y e 4 casas decimais)
    tels_ant = [normalizar_telhado_dict(dict(t), idx=i) for i, t in enumerate(dados_antigos.get("telhados", []), start=1)]
    tels_nov = [normalizar_telhado_dict(dict(t), idx=i) for i, t in enumerate(dados_novos.get("telhados", []), start=1)]
    dados_novos["telhados"] = tels_nov
    usados_tel_n = set()
    usados_tel_a = set()

    if tels_nov and tels_ant:
        pt_ant = [Polygon(t["poligono"]).buffer(0) if len(t.get("poligono", [])) >= 4 else None for t in tels_ant]
        pt_nov = [Polygon(t["poligono"]).buffer(0) if len(t.get("poligono", [])) >= 4 else None for t in tels_nov]
        pares_tel = []
        for in_idx, pn in enumerate(pt_nov):
            if pn is None or pn.is_empty or pn.area < 1e-4:
                continue
            for ia_idx, pa in enumerate(pt_ant):
                if pa is None or pa.is_empty or pa.area < 1e-4 or not pn.intersects(pa):
                    continue
                inter_a = pn.intersection(pa).area
                if inter_a < 0.30:
                    continue
                iou = inter_a / max(pn.area + pa.area - inter_a, 1e-6)
                razao = inter_a / min(pn.area, pa.area)
                if razao >= 0.35:
                    pares_tel.append((iou, inter_a, in_idx, ia_idx))
        pares_tel.sort(key=lambda x: (x[0], x[1]), reverse=True)

        ids_tel_usados = set()
        for _, _, in_idx, ia_idx in pares_tel:
            if in_idx in usados_tel_n or ia_idx in usados_tel_a:
                continue
            usados_tel_n.add(in_idx)
            usados_tel_a.add(ia_idx)
            ant = tels_ant[ia_idx]
            nov = tels_nov[in_idx]
            if ant["id"] not in ids_tel_usados:
                nov["id"] = ant["id"]
            ids_tel_usados.add(nov["id"])
            for campo in (
                "ativo",
                "nome",
                "tipo_telha",
                "num_aguas",
                "direcao_queda",
                "z_base",
                "modo_altura",
                "inclinacao_pct",
                "altura_cumeeira",
                "beiral",
                "z_ponta_norte",
                "z_ponta_sul",
                "z_ponta_leste",
                "z_ponta_oeste",
                "usar_cumeeira_xy",
                "cumeeira_x",
                "cumeeira_y",
                "comp_cumeeira",
                "incluir_oitoes",
            ):
                if campo in ant:
                    nov[campo] = ant[campo]
            normalizar_telhado_dict(nov, z_topo_laje=nov["z_base"], idx=in_idx + 1)

        prox_t = 1
        for in_idx, nov in enumerate(tels_nov):
            if in_idx not in usados_tel_n:
                while f"TEL_{prox_t:02d}" in ids_tel_usados:
                    prox_t += 1
                nov["id"] = f"TEL_{prox_t:02d}"
                ids_tel_usados.add(nov["id"])
    elif (not tels_nov) and tels_ant:
        dados_novos["telhados"] = tels_ant
        usados_tel_n = set(range(len(tels_ant)))

    # 4. MESCLAGEM DE PONTOS ELÉTRICOS
    els_ant = dados_antigos.get("eletrica", [])
    els_nov = dados_novos.get("eletrica", [])
    usados_el_n = set()
    usados_el_a = set()
    pares_el = []

    for in_idx, en in enumerate(els_nov):
        for ia_idx, ea in enumerate(els_ant):
            d = math.hypot(float(en["x"]) - float(ea["x"]), float(en["y"]) - float(ea["y"]))
            mesmo_blk = str(en.get("bloco_dxf", "")) == str(ea.get("bloco_dxf", ""))
            if d <= 0.18 or (d <= 1.00 and mesmo_blk):
                pares_el.append((d + (0.0 if mesmo_blk else 0.15), in_idx, ia_idx))

    pares_el.sort(key=lambda x: x[0])
    max_num_el = max([_extrair_numero_id(e.get("id", ""), "EL") for e in els_ant] + [0])
    ids_el_usados = set()

    for _, in_idx, ia_idx in pares_el:
        if in_idx in usados_el_n or ia_idx in usados_el_a:
            continue
        usados_el_n.add(in_idx)
        usados_el_a.add(ia_idx)
        en = els_nov[in_idx]
        ea = els_ant[ia_idx]
        if ea.get("id") and ea["id"] not in ids_el_usados:
            en["id"] = ea["id"]
        ids_el_usados.add(en["id"])
        en["caixa"] = ea.get("caixa", en["caixa"])
        en["funcao"] = ea.get("funcao", en["funcao"])
        en["altura_m"] = float(ea.get("altura_m", en["altura_m"]))
        en["ativa"] = bool(ea.get("ativa", True))
        for campo_el in (
            "quadro_id", "circuito", "equipamento", "potencia_w", "tensao_v",
            "qtd_tomadas_20a", "qtd_tomadas_220v", "comando_iluminacao",
            "comanda_exaustor", "rotacao_graus",
        ):
            if campo_el in ea:
                en[campo_el] = ea[campo_el]
        if ea.get("ambiente") in nomes_amb_usados:
            en["ambiente"] = ea["ambiente"]

    for in_idx, en in enumerate(els_nov):
        if in_idx not in usados_el_n:
            max_num_el += 1
            en["id"] = f"EL{max_num_el:02d}"

    # 5. MESCLAGEM DE VIGAS
    vgs_ant = dados_antigos.get("vigas", [])
    vgs_nov = dados_novos.get("vigas", [])
    usados_vg_a = set()
    for vn in vgs_nov:
        mxn, myn = 0.5 * (vn["x1"] + vn["x2"]), 0.5 * (vn["y1"] + vn["y2"])
        melhor = None
        melhor_d = 0.40
        for ia_idx, va in enumerate(vgs_ant):
            if ia_idx in usados_vg_a:
                continue
            mxa, mya = 0.5 * (va["x1"] + va["x2"]), 0.5 * (va["y1"] + va["y2"])
            d = math.hypot(mxn - mxa, myn - mya)
            if d < melhor_d:
                melhor_d = d
                melhor = ia_idx
        if melhor is not None:
            usados_vg_a.add(melhor)
            va = vgs_ant[melhor]
            vn["largura"] = float(va.get("largura", vn["largura"]))
            vn["altura"] = float(va.get("altura", vn["altura"]))
            vn["altura_fundo_piso"] = float(va.get("altura_fundo_piso", vn["altura_fundo_piso"]))

    # 6. PRESERVAÇÃO DE TODOS OS MÓDULOS BIM NO SMART SYNC (MÓVEIS, QUADROS, GESSO, LUZ, AC, MARMORARIA, PAGINAÇÃO, HIDRÁULICA, DETALHES)
    for ch_pres in (
        "moveis", "quadros_eletricos", "gesso_complexo", "iluminacao", "hvac",
        "marmoraria", "revestimentos_ambientes", "hidro_nos", "hidro_pontos", "detalhes_executivo",
    ):
        ant_lst = dados_antigos.get(ch_pres)
        if ant_lst and not dados_novos.get(ch_pres):
            dados_novos[ch_pres] = [dict(it) if isinstance(it, dict) else it for it in ant_lst]
        
    reassociar_elementos_aos_ambientes(dados_novos, preservar_validos=True)

    resumo = {
        "amb_mantidos": len(usados_amb_n),
        "amb_novos": len(ambs_nov) - len(usados_amb_n),
        "esq_mantidas": len(usados_esq_n),
        "esq_novas": len(esqs_nov) - len(usados_esq_n),
        "esq_removidas": max(0, len(esqs_ant) - len(usados_esq_a)),
        "tel_mantidos": len(usados_tel_n),
        "tel_novos": max(0, len(dados_novos.get("telhados", [])) - len(usados_tel_n)),
        "el_mantidos": len(usados_el_n),
        "ops_reaplicadas": ops_reaplicadas,
    }
    return dados_novos, resumo
