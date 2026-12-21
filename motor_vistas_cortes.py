import io
import math
import re
import ezdxf
import numpy as np
import plotly.graph_objects as go
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from motor_3d_ifc import construir_avaliador_telhados, gerar_geometria_um_telhado
from motor_dxf import normalizar_telhado_dict


LAYERS_PADRAO_SAIDA = {
    "paredes_corte": ("ARQ_PAREDE_CORTE", 7),
    "paredes_vista": ("ARQ_PAREDE_VISTA", 8),
    "esquadrias_corte": ("ARQ_ESQ_CORTE", 5),
    "esquadrias_vista": ("ARQ_ESQ_VISTA", 4),
    "vergas_corte": ("EST_VERGA_CORTE", 252),
    "gesso_corte": ("ARQ_GESSO_CORTE", 6),
    "pilares_corte": ("EST_PILAR_CORTE", 30),
    "vigas_corte": ("EST_VIGA_CORTE", 40),
    "lajes_corte": ("EST_LAJE_CORTE", 9),
    "telhado": ("ARQ_TELHADO", 14),
    "eletrica": ("ELE_CAIXAS_4X2_4X4", 1),
    "simbolos": ("ARQ_SIMBOLOS_VISTAS", 3),
    "textos": ("ARQ_TITULOS_COTAS", 2),
    "hachura_alvenaria": ("ARQ_HACHURA_ALVENARIA", 253),
    "hachura_concreto": ("EST_HACHURA_CONCRETO", 252),
    "hachura_gesso": ("ARQ_HACHURA_GESSO", 254),
    "cotas": ("ARQ_COTAS_VERTICAIS", 1),
}

CORES_PLOTLY_CAMADA = {
    "paredes_corte": "#ffffff",
    "paredes_vista": "#90a4ae",
    "esquadrias_corte": "#29b6f6",
    "esquadrias_vista": "#4fc3f7",
    "vergas_corte": "#b0bec5",
    "gesso_corte": "#ce93d8",
    "pilares_corte": "#ffb74d",
    "vigas_corte": "#ff8a65",
    "lajes_corte": "#cfd8dc",
    "telhado": "#e57373",
    "eletrica": "#ff1744",
    "simbolos": "#00e676",
    "textos": "#ffee58",
    "hachura_alvenaria": "#90a4ae",
    "hachura_concreto": "#b0bec5",
    "hachura_gesso": "#e1bee7",
    "cotas": "#ff5252",
}

OPCOES_DXF_PADRAO = {
    "incluir_hachuras": True,
    "padrao_alvenaria": "ANSI31",
    "escala_alvenaria": 0.40,
    "padrao_concreto": "AR-CONC",
    "escala_concreto": 0.04,
    "padrao_gesso": "SOLID",
    "escala_gesso": 0.10,
    "incluir_cotas": True,
    "cotar_eletrica": True,
    "ocultar_linhas_ocultas": True,
    "modo_cota_dxf": "Cota Nativa AutoCAD (DIMENSION)",
}


def _retangulo_linhas(u0, z0, u1, z1, camada: str, fechado=True) -> list[dict]:
    pts = [(u0, z0), (u1, z0), (u1, z1), (u0, z1)]
    if fechado:
        pts.append((u0, z0))
    return [{"camada": camada, "pts": pts}]


def _retangulo_hachura(u0, z0, u1, z1, tipo_material: str) -> dict | None:
    if (u1 - u0) < 0.005 or (z1 - z0) < 0.005:
        return None
    camada = f"hachura_{tipo_material}"
    return {
        "tipo": tipo_material,
        "camada": camada,
        "poly": [(u0, z0), (u1, z0), (u1, z1), (u0, z1)],
    }


def _subtrair_intervalos_z(z_min: float, z_max: float, recortes: list[tuple[float, float]]) -> list[tuple[float, float]]:
    livres = [(z_min, z_max)]
    for ra, rb in sorted(recortes):
        novos = []
        for a, b in livres:
            if rb <= a + 1e-4 or ra >= b - 1e-4:
                novos.append((a, b))
            else:
                if ra > a + 0.01:
                    novos.append((a, ra))
                if rb < b - 0.01:
                    novos.append((rb, b))
        livres = novos
    return [(a, b) for a, b in livres if (b - a) >= 0.01]


def _extrair_poligonos_sh(geom):
    if geom is None or geom.is_empty:
        return
    gt = geom.geom_type
    if gt == "Polygon":
        yield geom
    elif gt in ("MultiPolygon", "GeometryCollection"):
        for g in geom.geoms:
            yield from _extrair_poligonos_sh(g)


def _extrair_linhas_sh(geom):
    if geom is None or geom.is_empty:
        return
    gt = geom.geom_type
    if gt == "LineString":
        yield geom
    elif gt in ("MultiLineString", "GeometryCollection"):
        for g in geom.geoms:
            yield from _extrair_linhas_sh(g)


def _poligonos_para_segmentos(geom, camada: str) -> list[dict]:
    segs = []
    for poly in _extrair_poligonos_sh(geom):
        if poly.area < 0.015:
            continue
        ext = list(poly.exterior.coords)
        if len(ext) >= 4:
            segs.append({"camada": camada, "pts": ext})
        for interior in poly.interiors:
            coords_int = list(interior.coords)
            if len(coords_int) >= 4:
                segs.append({"camada": camada, "pts": coords_int})
    return segs


def _clip_segmentos_contra_oclusor(segs_list: list[dict], occluder) -> list[dict]:
    if occluder is None or occluder.is_empty:
        return segs_list
    try:
        occ_clip = occluder.buffer(0.004)
    except Exception:
        occ_clip = occluder

    saida = []
    for seg in segs_list:
        pts = seg.get("pts", [])
        if len(pts) < 2:
            continue
        try:
            vis = LineString(pts).difference(occ_clip)
            for ls in _extrair_linhas_sh(vis):
                if ls.length >= 0.015:
                    saida.append({"camada": seg["camada"], "pts": list(ls.coords)})
        except Exception:
            saida.append(seg)
    return saida


def _recortar_segmento_profundidade(u1: float, v1: float, u2: float, v2: float, v_min: float, v_max: float):
    if max(v1, v2) < v_min or min(v1, v2) > v_max:
        return None
    dv = v2 - v1
    if abs(dv) < 1e-6:
        if v_min <= v1 <= v_max:
            return u1, v1, u2, v2, 0.0, 1.0
        return None
    t0 = (v_min - v1) / dv
    t1 = (v_max - v1) / dv
    tmin, tmax = (t0, t1) if t0 <= t1 else (t1, t0)
    a = max(0.0, tmin)
    b = min(1.0, tmax)
    if b <= a + 1e-5:
        return None
    return (
        u1 + a * (u2 - u1),
        v1 + a * dv,
        u1 + b * (u2 - u1),
        v1 + b * dv,
        a,
        b,
    )


def _desenhar_esquadria_vista_segs(e_min: float, e_max: float, z_ref: float, z_inf: float, z_sup: float, eh_porta: bool, sol: float) -> list[dict]:
    segs = []
    if eh_porta:
        if sol > 0.002:
            segs.extend(_retangulo_linhas(e_min, z_ref, e_max, z_inf, "esquadrias_vista"))
        segs.extend(_retangulo_linhas(e_min, z_inf, e_max, z_sup, "esquadrias_vista"))
        if (e_max - e_min) > 0.12 and (z_sup - z_inf) > 0.12:
            segs.extend(_retangulo_linhas(e_min + 0.04, z_inf + 0.03, e_max - 0.04, z_sup - 0.04, "esquadrias_vista"))
            segs.append(
                {
                    "camada": "esquadrias_vista",
                    "pts": [
                        (e_min + 0.04, z_inf + 0.03),
                        (e_max - 0.04, 0.5 * (z_inf + z_sup)),
                        (e_min + 0.04, z_sup - 0.04),
                    ],
                }
            )
    else:
        segs.extend(_retangulo_linhas(e_min, z_inf, e_max, z_sup, "esquadrias_vista"))
        if (e_max - e_min) > 0.12 and (z_sup - z_inf) > 0.12:
            segs.extend(_retangulo_linhas(e_min + 0.04, z_inf + 0.04, e_max - 0.04, z_sup - 0.04, "esquadrias_vista"))
            em = 0.5 * (e_min + e_max)
            segs.append({"camada": "esquadrias_vista", "pts": [(em, z_inf + 0.04), (em, z_sup - 0.04)]})
    return segs


def _desenhar_caixa_eletrica_2d(u_c: float, z_c: float, caixa: str, funcao: str, altura_label: float):
    segs = []
    larg = 0.12 if caixa == "4x4" else 0.075
    alt = 0.12
    u0, u1 = u_c - larg / 2.0, u_c + larg / 2.0
    z0, z1 = z_c - alt / 2.0, z_c + alt / 2.0
    segs.extend(_retangulo_linhas(u0, z0, u1, z1, "eletrica"))

    colunas = 2 if caixa == "4x4" else 1
    if "Tripla" in funcao or "3" in funcao:
        linhas_mod = 3
    elif "Dupl" in funcao or "+" in funcao or "2" in funcao:
        linhas_mod = 2
    else:
        linhas_mod = 1

    marg_u, marg_z = 0.014, 0.016
    mw = (larg - 2 * marg_u - (colunas - 1) * 0.008) / colunas
    mh = (alt - 2 * marg_z - (linhas_mod - 1) * 0.008) / linhas_mod

    for c in range(colunas):
        for r in range(linhas_mod):
            mu0 = u0 + marg_u + c * (mw + 0.008)
            mz0 = z0 + marg_z + r * (mh + 0.008)
            segs.extend(_retangulo_linhas(mu0, mz0, mu0 + mw, mz0 + mh, "eletrica"))

    textos = [{"camada": "eletrica", "u": u_c, "z": z1 + 0.05, "texto": f"{caixa} h={altura_label:.2f}", "h": 0.055}]
    return segs, textos


def calcular_metricas_telhado(tel: dict, z_topo_laje: float) -> dict:
    """
    Usa exatamente a mesma geometria do motor_3d_ifc.py (fonte única de verdade)
    para retornar cotas com 4 casas decimais, inclinação (%) e dimensões reais de cada água.
    """
    t = normalizar_telhado_dict(dict(tel), z_topo_laje=z_topo_laje)
    res3d = gerar_geometria_um_telhado(t, z_topo_laje)
    poly_ef = res3d.get("poly_ef")
    if poly_ef is None or poly_ef.is_empty:
        bx0, by0, bx1, by1 = t["bounds"]
        poly_ef = box(bx0, by0, bx1, by1)
    minx, miny, maxx, maxy = poly_ef.bounds

    return {
        "tel_norm": t,
        "res_3d": res3d,
        "poly_ef": poly_ef,
        "bounds_exp": [round(minx, 4), round(miny, 4), round(maxx, 4), round(maxy, 4)],
        "lx": max(0.10, maxx - minx),
        "ly": max(0.10, maxy - miny),
        "z_base": res3d["z_base"],
        "z_cumeeira": res3d["z_cumeeira"],
        "h_cumeeira": res3d["h_cumeeira"],
        "inclinacao_efetiva": res3d["inclinacao_efetiva_pct"],
        "cumeeira_x": res3d["cumeeira_x"],
        "cumeeira_y": res3d["cumeeira_y"],
        "cumeeira_segmentos": res3d.get("cumeeira_segmentos", []),
        "aguas_detalhes": res3d.get("aguas_detalhes", []),
        "num_aguas_norm": t["num_aguas"],
        "direcao_norm": t["direcao_queda"],
    }


def _desenhar_detalhe_telha_trecho(p0, p1, esp_telha: float, tipo_telha: str, modo_corte: bool) -> list[dict]:
    segs = []
    comp = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
    if comp < 0.15:
        return segs

    if "Colonial" in tipo_telha:
        n_ondas = max(5, int(comp / 0.22))
        ts = np.linspace(0, 1, n_ondas * 4)
        pts_onda = [
            (
                p0[0] + (p1[0] - p0[0]) * t,
                p0[1] + (p1[1] - p0[1]) * t + esp_telha + 0.022 * abs(math.sin(t * n_ondas * math.pi)),
            )
            for t in ts
        ]
        segs.append({"camada": "telhado", "pts": pts_onda})
    elif "Trapezoidal" in tipo_telha:
        n_trap = max(4, int(comp / 0.30))
        pts_trap = []
        for k in range(n_trap):
            for dt, dz in [(0.0, 0.0), (0.25, 0.035), (0.65, 0.035), (0.90, 0.0)]:
                t = (k + dt) / n_trap
                pts_trap.append((p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t + esp_telha + dz))
        segs.append({"camada": "telhado", "pts": pts_trap})
    else:
        segs.append({"camada": "telhado", "pts": [(p0[0], p0[1] + esp_telha * 0.5), (p1[0], p1[1] + esp_telha * 0.5)]})
        if modo_corte:
            n_hach = max(5, int(comp / 0.35))
            for k in range(1, n_hach):
                t = k / n_hach
                u = p0[0] + (p1[0] - p0[0]) * t
                z = p0[1] + (p1[1] - p0[1]) * t
                segs.append({"camada": "telhado", "pts": [(u, z), (u + 0.05, z + esp_telha)]})
    return segs


def _desenhar_telhado_em_vista_2d(
    tel: dict,
    z_topo_laje: float,
    proj_fn,
    tx: float,
    ty: float,
    nx: float,
    ny: float,
    L_plano: float,
    profundidade: float,
    modo_corte: bool,
) -> tuple[list[dict], float, float]:
    """
    Projeta o telhado circunscrito à sua polilinha fechada no corte ou fachada,
    respeitando a posição real (cumeeira_x, cumeeira_y) inclusive em telhados assimétricos.
    """
    met = calcular_metricas_telhado(tel, z_topo_laje)
    if met["num_aguas_norm"] == "Sem Telhado" or met["h_cumeeira"] <= 0.01:
        return [], met["z_base"], met["z_base"]

    t = met["tel_norm"]
    poly_ef = met["poly_ef"]
    poly_pts = list(poly_ef.exterior.coords)

    uvs = [proj_fn(px, py) for px, py in poly_pts]
    us = [p[0] for p in uvs]
    vs = [p[1] for p in uvs]

    if modo_corte:
        if max(vs) < -0.15 or min(vs) > profundidade:
            return [], met["z_base"], met["z_base"]
    else:
        if max(vs) < 0.0 or min(vs) > profundidade:
            return [], met["z_base"], met["z_base"]

    u_a = min(us)
    u_b = max(us)
    if u_b < -0.5 or u_a > L_plano + 0.5 or (u_b - u_a) < 0.15:
        return [], met["z_base"], met["z_base"]

    z0 = met["z_base"]
    zc = met["z_cumeeira"]
    cx_r = met["cumeeira_x"]
    cy_r = met["cumeeira_y"]
    u_cum, _ = proj_fn(cx_r, cy_r)
    u_cum = max(u_a + 0.05, min(u_b - 0.05, u_cum))

    tipo_telha = t["tipo_telha"]
    esp_telha = 0.08 if "Sanduíche" in tipo_telha else (0.06 if "Colonial" in tipo_telha else 0.04)
    num_norm = met["num_aguas_norm"]
    direcao = met["direcao_norm"]
    incluir_oitoes = bool(t.get("incluir_oitoes", True))

    segs = []
    perfil_topo = []
    face_frontal_retangular = False

    if num_norm == "1 Água":
        if direcao == "Norte (+Y)":
            dqx, dqy = 0.0, 1.0
        elif direcao == "Leste (+X)":
            dqx, dqy = 1.0, 0.0
        elif direcao == "Oeste (-X)":
            dqx, dqy = -1.0, 0.0
        else:
            dqx, dqy = 0.0, -1.0

        dot_t = dqx * tx + dqy * ty
        if abs(dot_t) >= 0.5:
            perfil_topo = [(u_a, zc), (u_b, z0)] if dot_t > 0 else [(u_a, z0), (u_b, zc)]
        else:
            face_frontal_retangular = True
            perfil_topo = [(u_a, zc), (u_b, zc)]

    elif num_norm == "2 Águas":
        rx, ry = (0.0, 1.0) if "Y" in direcao else (1.0, 0.0)
        dot_r = abs(rx * tx + ry * ty)
        if dot_r < 0.5:
            # Oitão: cumeeira na posição real projetada u_cum (suporta águas assimétricas!)
            perfil_topo = [(u_a, z0), (u_cum, zc), (u_b, z0)]
        else:
            face_frontal_retangular = True
            perfil_topo = [(u_a, zc), (u_b, zc)]

    else:  # 4 Águas: projeta exatamente o segmento ou ápice da cumeeira real!
        segs_cum = met.get("cumeeira_segmentos", [])
        # Encontra os pontos no topo (presentes em 2+ segmentos ou nos extremos da cumeeira)
        u_topos = []
        if segs_cum and len(segs_cum) == 5:
            # Caso cumeeira linear (1º segmento é a cumeeira!)
            for p_c in segs_cum[0]:
                uc_p, _ = proj_fn(p_c[0], p_c[1])
                u_topos.append(max(u_a + 0.04, min(u_b - 0.04, uc_p)))
        if len(u_topos) == 2 and abs(u_topos[1] - u_topos[0]) > 0.08:
            ua_c, ub_c = min(u_topos), max(u_topos)
            perfil_topo = [(u_a, z0), (ua_c, zc), (ub_c, zc), (u_b, z0)]
        else:
            perfil_topo = [(u_a, z0), (u_cum, zc), (u_b, z0)]

    segs.append({"camada": "telhado", "pts": [(u_a, z0), (u_b, z0)]})

    if face_frontal_retangular:
        segs.append({"camada": "telhado", "pts": [(u_a, z0), (u_a, zc), (u_b, zc), (u_b, z0)]})
        segs.append({"camada": "telhado", "pts": [(u_a, zc + esp_telha), (u_b, zc + esp_telha)]})
        passo = 0.25 if "Colonial" in tipo_telha else 0.35
        n_lin = max(3, int((u_b - u_a) / passo))
        for k in range(1, n_lin):
            uk = u_a + (u_b - u_a) * (k / n_lin)
            segs.append({"camada": "telhado", "pts": [(uk, z0), (uk, zc)]})
    else:
        if num_norm == "1 Água" and incluir_oitoes:
            if perfil_topo[0][1] > z0 + 0.01:
                segs.append({"camada": "telhado", "pts": [(u_a, z0), (u_a, zc)]})
            if perfil_topo[-1][1] > z0 + 0.01:
                segs.append({"camada": "telhado", "pts": [(u_b, z0), (u_b, zc)]})

        segs.append({"camada": "telhado", "pts": perfil_topo})
        segs.append({"camada": "telhado", "pts": [(p[0], p[1] + esp_telha) for p in perfil_topo]})
        for i in range(len(perfil_topo) - 1):
            segs.extend(_desenhar_detalhe_telha_trecho(perfil_topo[i], perfil_topo[i + 1], esp_telha, tipo_telha, modo_corte))

    return segs, z0, zc


def _coletar_telhados_ativos(dados: dict, cfg_global: dict, telhado_info, z_topo_laje: float) -> list[dict]:
    brutos = dados.get("telhados")
    if brutos:
        ativos = []
        for idx, t in enumerate(brutos, start=1):
            tn = normalizar_telhado_dict(dict(t), z_topo_laje=z_topo_laje, idx=idx)
            if tn["ativo"] and tn["num_aguas"] != "Sem Telhado":
                ativos.append(tn)
        return ativos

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
                "z_base": z_topo_laje,
                "incluir_oitoes": True,
            },
            z_topo_laje=z_topo_laje,
            idx=1,
        )
        return [fb]

    return []


def gerar_vista_ou_corte(
    dados: dict,
    cfg_global: dict,
    telhado_info,
    plano: dict,
    opcoes_dxf: dict | None = None,
) -> dict:
    opc = {**OPCOES_DXF_PADRAO, **(opcoes_dxf or cfg_global.get("opcoes_dxf", {}))}
    incluir_hachuras = bool(opc.get("incluir_hachuras", True))
    incluir_cotas = bool(opc.get("incluir_cotas", True))
    cotar_eletrica = bool(opc.get("cotar_eletrica", True))
    ocultar_ocultas = bool(opc.get("ocultar_linhas_ocultas", True))
    cortar_no_telhado = bool(cfg_global.get("cortar_paredes_no_telhado", True))

    x1, y1, x2, y2 = plano["x1"], plano["y1"], plano["x2"], plano["y2"]
    dx, dy = x2 - x1, y2 - y1
    L_plano = math.hypot(dx, dy)
    if L_plano < 1e-4:
        return {
            "nome": plano.get("nome", "Vista"),
            "tipo": plano.get("tipo", "corte"),
            "u_max": 1.0,
            "z_max": 3.2,
            "segmentos": [],
            "hachuras": [],
            "cotas_verticais": [],
            "textos": [],
        }

    tx, ty = dx / L_plano, dy / L_plano
    nx, ny = plano["nx"], plano["ny"]
    if (tx * ny - ty * nx) > 0:
        x1, y1, x2, y2 = x2, y2, x1, y1
        tx, ty = -tx, -ty

    profundidade = float(plano.get("profundidade", 6.0))
    eh_vista_interna = plano.get("tipo") == "vista_ambiente"
    eh_fachada = plano.get("tipo") == "fachada"
    amb_alvo = plano.get("ambiente_alvo")

    def proj(px, py):
        rx, ry = px - x1, py - y1
        return rx * tx + ry * ty, rx * nx + ry * ny

    z_piso_base = float(cfg_global.get("nivel_piso_base", 0.0))
    esp_piso = float(cfg_global.get("espessura_laje_piso", 0.12))
    z_laje_sup = float(cfg_global.get("nivel_laje_sup", 2.90))
    esp_laje_sup = float(cfg_global.get("espessura_laje_sup", 0.12))
    z_topo_laje = z_laje_sup + esp_laje_sup
    amb_por_nome = {a["nome"]: a for a in dados.get("ambientes", [])}

    avaliador = construir_avaliador_telhados(telhado_info, z_fallback=z_laje_sup, cortar_no_telhado=cortar_no_telhado)

    segmentos = []
    hachuras = []
    cotas_verticais = []
    textos = []

    def add_hachura(u0, z0, u1, z1, mat: str):
        if incluir_hachuras:
            h = _retangulo_hachura(u0, z0, u1, z1, mat)
            if h:
                hachuras.append(h)

    def add_cota_v(u_cota: float, u_ref: float, z0: float, z1: float, rotulo: str = ""):
        if incluir_cotas and (z1 - z0) >= 0.015:
            cotas_verticais.append(
                {
                    "u": round(u_cota, 4),
                    "u_ref": round(u_ref, 4),
                    "z0": round(z0, 4),
                    "z1": round(z1, 4),
                    "rotulo": rotulo,
                }
            )

    # 1. Forro de gesso (1,5 cm) opcional por ambiente
    trechos_ambientes = []
    for amb in dados.get("ambientes", []):
        if eh_vista_interna and amb_alvo and amb["nome"] != amb_alvo:
            continue
        if eh_fachada:
            continue
        bx0, by0, bx1, by1 = amb["bounds"]
        uvs = [proj(px, py) for px, py in [(bx0, by0), (bx1, by0), (bx1, by1), (bx0, by1)]]
        us, vs = [p[0] for p in uvs], [p[1] for p in uvs]
        if max(vs) < -0.1 or min(vs) > profundidade:
            continue
        ua, ub = max(0.0, min(us)), min(L_plano, max(us))
        if ub - ua < 0.1:
            continue
        z_p = float(amb["nivel_piso"])
        tem_gesso = bool(amb.get("tem_gesso", True))
        if abs(z_p - z_piso_base) > 0.002:
            segmentos.append({"camada": "lajes_corte", "pts": [(ua, z_p), (ub, z_p)]})

        if tem_gesso:
            z_g0 = z_p + float(amb["altura_gesso"])
            esp_g = float(amb["espessura_gesso"])
            z_g1 = z_g0 + esp_g
            segmentos.extend(_retangulo_linhas(ua, z_g0, ub, z_g1, "gesso_corte"))
            add_hachura(ua, z_g0, ub, z_g1, "gesso")
            trechos_ambientes.append((ua, ub, z_p, z_g0, z_g1, True, amb["nome"]))
            textos.append(
                {
                    "camada": "textos",
                    "u": 0.5 * (ua + ub),
                    "z": z_g0 - 0.14,
                    "texto": f"{amb['nome']} (PD={amb['altura_gesso']:.2f}m)",
                    "h": 0.09,
                }
            )
        else:
            z_teto_real, _ = avaliador.cota_no_ponto(amb["cx"], amb["cy"])
            pd_laje = max(0.10, z_teto_real - z_p)
            trechos_ambientes.append((ua, ub, z_p, z_teto_real, z_teto_real, False, amb["nome"]))
            textos.append(
                {
                    "camada": "textos",
                    "u": 0.5 * (ua + ub),
                    "z": z_teto_real - 0.14,
                    "texto": f"{amb['nome']} (PD={pd_laje:.2f}m - sem gesso)",
                    "h": 0.09,
                }
            )

    # 2. Esquadrias em corte (v = 0) e em vista (0.02 < v <= profundidade)
    esquadrias_cortadas = []
    itens_vista = []

    for esq in dados.get("esquadrias", []):
        p1, p2 = tuple(esq["p1_vao"]), tuple(esq["p2_vao"])
        u1, v1 = proj(p1[0], p1[1])
        u2, v2 = proj(p2[0], p2[1])
        if max(u1, u2) < -0.25 or min(u1, u2) > L_plano + 0.25:
            continue

        amb = amb_por_nome.get(esq.get("ambiente", ""), {})
        z_ref = float(amb.get("nivel_piso", z_piso_base))
        eh_porta = esq["tipo"] == "Porta"
        sol = float(esq.get("soleira", 0.02)) if eh_porta else 0.0
        peit = float(esq.get("peitoril", 0.0))
        alt = float(esq.get("altura", 2.10 if eh_porta else 1.20))
        alt_vg = float(esq.get("alt_verga", 0.10))
        esp_w = float(esq.get("espessura", 0.15))

        z_t1, _ = avaliador.cota_no_ponto(p1[0], p1[1])
        z_t2, _ = avaliador.cota_no_ponto(p2[0], p2[1])
        z_top_esq_min = min(z_t1, z_t2)

        z_inf = z_ref + (sol if eh_porta else peit)
        z_sup = max(z_inf + 0.05, min(z_top_esq_min, z_inf + alt))

        cruza = (v1 <= 0.08 and v2 >= -0.08) or (v2 <= 0.08 and v1 >= -0.08)
        if not eh_fachada and cruza and abs(v2 - v1) > 0.10:
            t_int = (0.0 - v1) / (v2 - v1)
            if -0.05 <= t_int <= 1.05:
                uc = u1 + t_int * (u2 - u1)
                if -0.05 <= uc <= L_plano + 0.05:
                    hw = esp_w / 2.0
                    z_tvg = min(z_top_esq_min, z_sup + alt_vg) if (z_sup < z_top_esq_min - 0.01 and alt_vg > 0.005) else z_sup
                    z_bcv = max(z_piso_base, z_inf - alt_vg) if (not eh_porta and peit >= 0.15 and alt_vg > 0.005) else z_inf

                    segmentos.extend(_retangulo_linhas(uc - hw, z_inf, uc + hw, z_sup, "esquadrias_corte"))
                    segmentos.append({"camada": "esquadrias_corte", "pts": [(uc, z_inf), (uc, z_sup)]})
                    if z_tvg > z_sup + 0.005:
                        segmentos.extend(_retangulo_linhas(uc - hw, z_sup, uc + hw, z_tvg, "vergas_corte"))
                        add_hachura(uc - hw, z_sup, uc + hw, z_tvg, "concreto")
                    if z_bcv < z_inf - 0.005:
                        segmentos.extend(_retangulo_linhas(uc - hw, z_bcv, uc + hw, z_inf, "vergas_corte"))
                        add_hachura(uc - hw, z_bcv, uc + hw, z_inf, "concreto")

                    esquadrias_cortadas.append((uc, hw, z_bcv, z_tvg))

        rec_e = _recortar_segmento_profundidade(u1, v1, u2, v2, 0.02, profundidade)
        if rec_e is not None:
            ru1, rv1, ru2, rv2, _, _ = rec_e
            if abs(ru2 - ru1) > 0.15:
                e_min, e_max = max(0.0, min(ru1, ru2)), min(L_plano, max(ru1, ru2))
                if e_max - e_min >= 0.10:
                    v_front = max(0.02, 0.5 * (rv1 + rv2) - esp_w / 2.0)
                    z_bot_col = min(z_piso_base, z_ref)
                    # Topo inclinado sobre a coluna da esquadria acompanhando o telhado
                    z_left = z_t1 if ru1 <= ru2 else z_t2
                    z_right = z_t2 if ru1 <= ru2 else z_t1
                    poly_col = Polygon([
                        (e_min, z_bot_col),
                        (e_max, z_bot_col),
                        (e_max, max(z_sup, z_right)),
                        (e_min, max(z_sup, z_left)),
                    ]).buffer(0)
                    itens_vista.append(
                        {
                            "kind": "esquadria",
                            "v": v_front,
                            "poly": poly_col,
                            "poly_ab": box(e_min, z_inf, e_max, z_sup),
                            "data": (e_min, e_max, z_ref, z_inf, z_sup, eh_porta, sol, alt, esq),
                        }
                    )

    # 3. Paredes em corte (altura exata cortada pelo telhado!) e em vista (trapezoidais até o telhado!)
    cortes_info = []  # lista de (uc, z_topo_corte)
    for w in dados.get("paredes", []):
        p1_w, p2_w = (w["x1"], w["y1"]), (w["x2"], w["y2"])
        u1, v1 = proj(p1_w[0], p1_w[1])
        u2, v2 = proj(p2_w[0], p2_w[1])
        if max(u1, u2) < -0.25 or min(u1, u2) > L_plano + 0.25:
            continue

        if not eh_fachada and ((v1 <= 0.05 and v2 >= -0.05) or (v2 <= 0.05 and v1 >= -0.05)):
            if abs(v2 - v1) > 0.05:
                t_int = (0.0 - v1) / (v2 - v1)
                if -0.02 <= t_int <= 1.02:
                    uc = u1 + t_int * (u2 - u1)
                    if -0.05 <= uc <= L_plano + 0.05:
                        xc = p1_w[0] + t_int * (p2_w[0] - p1_w[0])
                        yc = p1_w[1] + t_int * (p2_w[1] - p1_w[1])
                        z_tc, _ = avaliador.cota_no_ponto(xc, yc)
                        cortes_info.append((uc, max(z_piso_base + 0.05, z_tc)))

        # Divide a face da parede pelas cumeeiras/telhados para projetar trapézios exatos em vista
        for pa, pb, z_ta, z_tb in avaliador.dividir_segmento(p1_w, p2_w):
            ua1, va1 = proj(pa[0], pa[1])
            ub1, vb1 = proj(pb[0], pb[1])
            rec_w = _recortar_segmento_profundidade(ua1, va1, ub1, vb1, 0.02, profundidade)
            if rec_w is None:
                continue
            ru1, rv1, ru2, rv2, ta_c, tb_c = rec_w
            if abs(ru2 - ru1) <= 0.04:
                continue
            za_c = z_ta + ta_c * (z_tb - z_ta)
            zb_c = z_ta + tb_c * (z_tb - z_ta)

            # Clipa lateralmente ao intervalo [0, L_plano] preservando a inclinação exata do topo
            if ru1 <= ru2:
                ul, ur, zl, zr = ru1, ru2, za_c, zb_c
            else:
                ul, ur, zl, zr = ru2, ru1, zb_c, za_c

            if ur <= 0.0 or ul >= L_plano:
                continue
            span_u = max(ur - ul, 1e-6)
            if ul < 0.0:
                zl = zl + ((0.0 - ul) / span_u) * (zr - zl)
                ul = 0.0
            if ur > L_plano:
                zr = zl + ((L_plano - ul) / max(ur - ul, 1e-6)) * (zr - zl)
                ur = L_plano

            if ur > ul + 0.03:
                zl_ok = max(z_piso_base + 0.05, zl)
                zr_ok = max(z_piso_base + 0.05, zr)
                poly_w = Polygon([(ul, z_piso_base), (ur, z_piso_base), (ur, zr_ok), (ul, zl_ok)]).buffer(0)
                if not poly_w.is_empty and poly_w.area >= 0.01:
                    itens_vista.append({"kind": "parede", "v": 0.5 * (rv1 + rv2), "poly": poly_w})

    cortes_info.sort(key=lambda item: item[0])
    i = 0
    while i < len(cortes_info):
        if i + 1 < len(cortes_info) and 0.05 <= (cortes_info[i + 1][0] - cortes_info[i][0]) <= 0.36:
            ua_c, z_tc_a = cortes_info[i]
            ub_c, z_tc_b = cortes_info[i + 1]
            z_topo_corte = max(z_tc_a, z_tc_b)
            um_c = 0.5 * (ua_c + ub_c)
            recortes_locais = [
                (z_bcv, z_tvg)
                for (uc_e, hw_e, z_bcv, z_tvg) in esquadrias_cortadas
                if abs(uc_e - um_c) <= (hw_e + 0.16)
            ]
            trechos_alv = _subtrair_intervalos_z(z_piso_base, z_topo_corte, recortes_locais)
            for za, zb in trechos_alv:
                segmentos.extend(_retangulo_linhas(ua_c, za, ub_c, zb, "paredes_corte"))
                add_hachura(ua_c, za, ub_c, zb, "alvenaria")
            i += 2
        else:
            uc_s, z_tc_s = cortes_info[i]
            segmentos.append({"camada": "paredes_corte", "pts": [(uc_s, z_piso_base), (uc_s, z_tc_s)]})
            i += 1

    # 4. Pilares em corte ou em vista (cortados automaticamente pelo telhado!)
    for pil in dados.get("pilares", []):
        up, vp = proj(pil["cx"], pil["cy"])
        if -0.2 <= up <= L_plano + 0.2 and -0.25 <= vp <= profundidade:
            z_pil_top, _ = avaliador.cota_no_ponto(pil["cx"], pil["cy"])
            z_pil_top = max(z_piso_base + 0.05, z_pil_top)
            em_corte = (not eh_fachada) and (abs(vp) <= max(pil["bx"], pil["by"]) * 0.7)
            larg_p = pil["bx"] if abs(tx) >= abs(ty) else pil["by"]
            prof_p = pil["by"] if abs(tx) >= abs(ty) else pil["bx"]
            if em_corte:
                segmentos.extend(_retangulo_linhas(up - larg_p / 2.0, z_piso_base, up + larg_p / 2.0, z_pil_top, "pilares_corte"))
                add_hachura(up - larg_p / 2.0, z_piso_base, up + larg_p / 2.0, z_pil_top, "concreto")
            elif vp > 0.02:
                pa, pb = max(0.0, up - larg_p / 2.0), min(L_plano, up + larg_p / 2.0)
                if pb > pa + 0.02:
                    itens_vista.append(
                        {
                            "kind": "pilar",
                            "v": max(0.02, vp - prof_p / 2.0),
                            "poly": box(pa, z_piso_base, pb, z_pil_top),
                        }
                    )

    # 5. Vigas em corte ou em vista
    for vg in dados.get("vigas", []):
        u1, v1 = proj(vg["x1"], vg["y1"])
        u2, v2 = proj(vg["x2"], vg["y2"])
        z0_v = z_piso_base + float(vg["altura_fundo_piso"])
        z1_v = z0_v + float(vg["altura"])

        cruza = (v1 <= 0.08 and v2 >= -0.08) or (v2 <= 0.08 and v1 >= -0.08)
        if not eh_fachada and cruza and abs(v2 - v1) > 0.15:
            t_int = (0.0 - v1) / (v2 - v1)
            if -0.05 <= t_int <= 1.05:
                uc = u1 + t_int * (u2 - u1)
                if 0.0 <= uc <= L_plano:
                    hw_v = vg["largura"] / 2.0
                    segmentos.extend(_retangulo_linhas(uc - hw_v, z0_v, uc + hw_v, z1_v, "vigas_corte"))
                    add_hachura(uc - hw_v, z0_v, uc + hw_v, z1_v, "concreto")
        elif not eh_fachada:
            rec_v = _recortar_segmento_profundidade(u1, v1, u2, v2, 0.02, profundidade)
            if rec_v is not None:
                ru1, rv1, ru2, rv2, _, _ = rec_v
                if abs(ru2 - ru1) > 0.15:
                    ua, ub = max(0.0, min(ru1, ru2)), min(L_plano, max(ru1, ru2))
                    if ub > ua + 0.05:
                        itens_vista.append(
                            {
                                "kind": "viga",
                                "v": max(0.02, 0.5 * (rv1 + rv2) - vg["largura"] / 2.0),
                                "poly": box(ua, z0_v, ub, z1_v),
                            }
                        )

    # 6. Pontos elétricos
    for el in dados.get("eletrica", []):
        if eh_fachada:
            continue
        if eh_vista_interna and amb_alvo and el.get("ambiente") and el["ambiente"] != amb_alvo:
            continue
        ue, ve = proj(el["x"], el["y"])
        if 0.0 <= ue <= L_plano and 0.0 <= ve <= profundidade:
            amb = amb_por_nome.get(el.get("ambiente", ""), {})
            z_ref = float(amb.get("nivel_piso", z_piso_base))
            zc = z_ref + float(el.get("altura_m", 0.30))
            itens_vista.append(
                {
                    "kind": "eletrica",
                    "v": max(0.02, ve - 0.10),
                    "ue": ue,
                    "zc": zc,
                    "z_ref": z_ref,
                    "el": el,
                }
            )

    # 7. MOTOR DE REMOÇÃO DE LINHAS OCULTAS (OCLUSÃO POR PLANOS DE PROFUNDIDADE)
    itens_vista.sort(key=lambda it: it["v"])

    planos_prof = []
    tol_plano_v = 0.08
    for it in itens_vista:
        if not planos_prof or (it["v"] - planos_prof[-1][0]["v"]) > tol_plano_v:
            planos_prof.append([it])
        else:
            planos_prof[-1].append(it)

    occluder = None
    esquadrias_em_vista = []
    pos_cotas_usadas = []
    u_vis_lista = []

    for grupo in planos_prof:
        occ_ativo = occluder if ocultar_ocultas else None

        polys_par = [it["poly"] for it in grupo if it["kind"] in ("parede", "esquadria")]
        if polys_par:
            if ocultar_ocultas:
                try:
                    uniao_plano = unary_union(polys_par).buffer(0.015, join_style=2, mitre_limit=2.0).buffer(
                        -0.015, join_style=2, mitre_limit=2.0
                    )
                except Exception:
                    uniao_plano = unary_union(polys_par)
                vis_par = uniao_plano.difference(occ_ativo) if occ_ativo is not None else uniao_plano
                segmentos.extend(_poligonos_para_segmentos(vis_par, "paredes_vista"))
                for p_vis in _extrair_poligonos_sh(vis_par):
                    if p_vis.area >= 0.015:
                        b0, _, b2, _ = p_vis.bounds
                        u_vis_lista.extend([b0, b2])
            else:
                for it in grupo:
                    if it["kind"] == "parede":
                        segmentos.extend(_poligonos_para_segmentos(it["poly"], "paredes_vista"))
                        b0, _, b2, _ = it["poly"].bounds
                        u_vis_lista.extend([b0, b2])

        for it in grupo:
            if it["kind"] != "pilar":
                continue
            vis_p = it["poly"].difference(occ_ativo) if occ_ativo is not None else it["poly"]
            segmentos.extend(_poligonos_para_segmentos(vis_p, "paredes_vista"))

        for it in grupo:
            if it["kind"] != "viga":
                continue
            vis_v = it["poly"].difference(occ_ativo) if occ_ativo is not None else it["poly"]
            segmentos.extend(_poligonos_para_segmentos(vis_v, "vigas_corte"))

        for it in grupo:
            if it["kind"] != "esquadria":
                continue
            e_min, e_max, z_ref, z_inf, z_sup, eh_porta, sol, alt, esq = it["data"]
            poly_ab = it["poly_ab"]
            vis_ab = poly_ab.difference(occ_ativo) if occ_ativo is not None else poly_ab
            frac_vis = vis_ab.area / max(poly_ab.area, 1e-6)
            if ocultar_ocultas and frac_vis < 0.15:
                continue

            segs_esq = _desenhar_esquadria_vista_segs(e_min, e_max, z_ref, z_inf, z_sup, eh_porta, sol)
            segmentos.extend(_clip_segmentos_contra_oclusor(segs_esq, occ_ativo))
            u_vis_lista.extend([e_min, e_max])

            if (not ocultar_ocultas) or frac_vis >= 0.30:
                u_lbl = 0.5 * (vis_ab.bounds[0] + vis_ab.bounds[2]) if not vis_ab.is_empty else 0.5 * (e_min + e_max)
                textos.append(
                    {
                        "camada": "textos",
                        "u": u_lbl,
                        "z": z_sup + 0.06,
                        "texto": f"{esq['id']} ({esq['largura']:.2f}x{alt:.2f})",
                        "h": 0.065,
                    }
                )
                esquadrias_em_vista.append((e_min, e_max, z_ref, z_inf, z_sup, eh_porta, esq))

        for it in grupo:
            if it["kind"] != "eletrica":
                continue
            ue, zc, z_ref, el = it["ue"], it["zc"], it["z_ref"], it["el"]
            if occ_ativo is not None and occ_ativo.contains(Point(ue, zc)):
                continue
            segs_el, txts_el = _desenhar_caixa_eletrica_2d(
                ue, zc, el.get("caixa", "4x2"), el.get("funcao", "Tomada Simples"), float(el.get("altura_m", 0.30))
            )
            segmentos.extend(segs_el)
            textos.extend(txts_el)
            if cotar_eletrica and eh_vista_interna:
                u_cota_el = ue + 0.14
                if all(abs(u_cota_el - u_ex) > 0.22 for u_ex in pos_cotas_usadas):
                    add_cota_v(u_cota_el, ue, z_ref, zc, "")
                    pos_cotas_usadas.append(u_cota_el)

        if ocultar_ocultas:
            opacos_plano = [it["poly"] for it in grupo if it["kind"] in ("parede", "esquadria", "pilar", "viga")]
            if opacos_plano:
                try:
                    bloco_op = unary_union(opacos_plano)
                    occluder = bloco_op if occluder is None else unary_union([occluder, bloco_op])
                except Exception:
                    pass

    # 8. Lajes inferior e superior
    if eh_fachada and u_vis_lista:
        u_edif_min, u_edif_max = min(u_vis_lista), max(u_vis_lista)
    else:
        u_edif_min, u_edif_max = 0.0, L_plano

    segmentos.extend(_retangulo_linhas(u_edif_min, z_piso_base - esp_piso, u_edif_max, z_piso_base, "lajes_corte"))
    if not eh_fachada:
        add_hachura(u_edif_min, z_piso_base - esp_piso, u_edif_max, z_piso_base, "concreto")
        if not avaliador.ativo:
            segmentos.extend(_retangulo_linhas(u_edif_min, z_laje_sup, u_edif_max, z_topo_laje, "lajes_corte"))
            add_hachura(u_edif_min, z_laje_sup, u_edif_max, z_topo_laje, "concreto")
    else:
        segmentos.append({"camada": "simbolos", "pts": [(u_edif_min - 0.50, z_piso_base), (u_edif_max + 0.50, z_piso_base)]})

    # 9. Múltiplos Telhados circunscritos às suas polilinhas fechadas (em cortes e fachadas)
    z_cumeeira_max = z_topo_laje
    z_base_tel_min = z_topo_laje
    teve_telhado_visivel = False
    if not eh_vista_interna:
        telhados_ativos = _coletar_telhados_ativos(dados, cfg_global, telhado_info, z_topo_laje=z_topo_laje)
        for tel in telhados_ativos:
            segs_t, z_bt, z_ct = _desenhar_telhado_em_vista_2d(
                tel,
                z_topo_laje=z_topo_laje,
                proj_fn=proj,
                tx=tx,
                ty=ty,
                nx=nx,
                ny=ny,
                L_plano=L_plano,
                profundidade=profundidade,
                modo_corte=(plano.get("tipo") == "corte"),
            )
            if segs_t:
                segmentos.extend(segs_t)
                if not teve_telhado_visivel:
                    z_base_tel_min = z_bt
                    z_cumeeira_max = z_ct
                    teve_telhado_visivel = True
                else:
                    z_base_tel_min = min(z_base_tel_min, z_bt)
                    z_cumeeira_max = max(z_cumeeira_max, z_ct)

    # 10. Cotas verticais automáticas
    for e_min, e_max, z_ref, z_inf, z_sup, eh_porta, esq in sorted(esquadrias_em_vista, key=lambda x: x[0]):
        u_mid = 0.5 * (e_min + e_max)
        z_teto_ref = z_laje_sup
        for ua_g, ub_g, _, z_teto_a, _, _, _ in trechos_ambientes:
            if ua_g - 0.15 <= u_mid <= ub_g + 0.15:
                z_teto_ref = z_teto_a
                break

        u_cota = e_max + 0.12 if (e_max + 0.25) <= u_edif_max else (e_min - 0.12 if e_min >= u_edif_min + 0.25 else e_min + 0.16)
        u_ref = e_max if u_cota >= e_max else e_min
        if any(abs(u_cota - u_ex) < 0.28 for u_ex in pos_cotas_usadas):
            u_cota = e_min + 0.14
            u_ref = e_min
        if any(abs(u_cota - u_ex) < 0.24 for u_ex in pos_cotas_usadas):
            continue
        pos_cotas_usadas.append(u_cota)

        if not eh_porta:
            if z_inf - z_ref >= 0.05:
                add_cota_v(u_cota, u_ref, z_ref, z_inf, "PEIT")
            add_cota_v(u_cota, u_ref, z_inf, z_sup, esq["id"])
        else:
            add_cota_v(u_cota, u_ref, z_inf, z_sup, esq["id"])

        if z_teto_ref - z_sup >= 0.08:
            add_cota_v(u_cota, u_ref, z_sup, z_teto_ref, "")

    u_cad1 = u_edif_max + 0.38
    u_cad2 = u_edif_max + 0.78

    if trechos_ambientes:
        _, _, z_p_ref, z_teto_ref, z_g1_ref, tem_g_ref, _ = trechos_ambientes[0]
        if not eh_fachada:
            add_cota_v(u_cad1, u_edif_max, z_piso_base - esp_piso, z_piso_base, "")
        add_cota_v(u_cad1, u_edif_max, z_p_ref, z_teto_ref, "PD")
        if tem_g_ref and (z_laje_sup - z_g1_ref) >= 0.04:
            add_cota_v(u_cad1, u_edif_max, z_g1_ref, z_laje_sup, "")
        if tem_g_ref:
            add_cota_v(u_cad2, u_edif_max, z_piso_base, z_laje_sup, "P-LAJE")
    else:
        if not eh_fachada:
            add_cota_v(u_cad1, u_edif_max, z_piso_base - esp_piso, z_piso_base, "")
        z_ref_pd = z_base_tel_min if teve_telhado_visivel else z_laje_sup
        add_cota_v(u_cad1, u_edif_max, z_piso_base, z_ref_pd, "PONTA" if teve_telhado_visivel else "PD")

    if teve_telhado_visivel and (z_cumeeira_max - z_base_tel_min) >= 0.05:
        add_cota_v(u_cad1, u_edif_max, z_base_tel_min, z_cumeeira_max, "CUM")
        add_cota_v(u_cad2, u_edif_max, z_piso_base, z_cumeeira_max, "TOTAL")

    if len(trechos_ambientes) > 1:
        for ua_g, ub_g, z_p, z_teto_a, _, _, _ in trechos_ambientes:
            u_pd_int = ua_g + 0.20
            if (ub_g - ua_g) >= 0.90 and all(abs(u_pd_int - u_ex) > 0.28 for u_ex in pos_cotas_usadas):
                add_cota_v(u_pd_int, u_pd_int, z_p, z_teto_a, "PD")
                pos_cotas_usadas.append(u_pd_int)

    # 11. Cotas de nível à esquerda
    for z_val, rot in [(z_piso_base, f"N.P. {z_piso_base:+.2f}"), (z_laje_sup, f"LAJE {z_laje_sup:+.2f}")]:
        segmentos.append({"camada": "simbolos", "pts": [(u_edif_min - 0.45, z_val), (u_edif_min - 0.05, z_val)]})
        textos.append({"camada": "textos", "u": u_edif_min - 0.50, "z": z_val + 0.04, "texto": rot, "h": 0.08})

    return {
        "nome": plano.get("nome", "VISTA 1"),
        "tipo": plano.get("tipo", "corte"),
        "u_max": max(L_plano, u_edif_max) + 1.0,
        "z_max": max(z_topo_laje, z_cumeeira_max + 0.3),
        "segmentos": segmentos,
        "hachuras": hachuras,
        "cotas_verticais": cotas_verticais,
        "textos": textos,
    }


def gerar_planos_ambientes_lote(
    dados: dict,
    prefixo: str = "VISTA",
    num_inicial: int = 1,
    sequencial_global: bool = False,
) -> list[dict]:
    planos = []
    contador = num_inicial
    for amb in dados.get("ambientes", []):
        minx, miny, maxx, maxy = amb["bounds"]
        cx, cy = amb["cx"], amb["cy"]
        if not sequencial_global:
            contador = num_inicial
        definicoes = [
            (cx, miny, cx, maxy, 1.0, 0.0, (maxx - cx) + 0.35, "E"),
            (minx, cy, maxx, cy, 0.0, -1.0, (cy - miny) + 0.35, "S"),
            (cx, maxy, cx, miny, -1.0, 0.0, (cx - minx) + 0.35, "W"),
            (maxx, cy, minx, cy, 0.0, 1.0, (maxy - cy) + 0.35, "N"),
        ]
        for x1, y1, x2, y2, nx, ny, prof, cod_dir in definicoes:
            planos.append(
                {
                    "nome": f"{prefixo} {contador} - {amb['nome']}",
                    "rotulo_curto": f"{prefixo} {contador}",
                    "numero": contador,
                    "direcao": cod_dir,
                    "tipo": "vista_ambiente",
                    "ambiente_alvo": amb["nome"],
                    "x1": x1,
                    "y1": y1,
                    "x2": x2,
                    "y2": y2,
                    "nx": nx,
                    "ny": ny,
                    "profundidade": prof,
                }
            )
            contador += 1
    return planos


def gerar_planos_fachadas(dados: dict) -> list[dict]:
    minx, miny, maxx, maxy = dados.get("bounds_gerais", [0, 0, 8, 6])
    marg = 0.8
    prof = max(maxx - minx, maxy - miny) + 2.0
    return [
        {"nome": "FACHADA SUL (FRONTAL)", "tipo": "fachada", "x1": minx - marg, "y1": miny - marg, "x2": maxx + marg, "y2": miny - marg, "nx": 0.0, "ny": 1.0, "profundidade": prof},
        {"nome": "FACHADA NORTE (FUNDOS)", "tipo": "fachada", "x1": maxx + marg, "y1": maxy + marg, "x2": minx - marg, "y2": maxy + marg, "nx": 0.0, "ny": -1.0, "profundidade": prof},
        {"nome": "FACHADA LESTE (DIREITA)", "tipo": "fachada", "x1": maxx + marg, "y1": miny - marg, "x2": maxx + marg, "y2": maxy + marg, "nx": -1.0, "ny": 0.0, "profundidade": prof},
        {"nome": "FACHADA OESTE (ESQUERDA)", "tipo": "fachada", "x1": minx - marg, "y1": maxy + marg, "x2": minx - marg, "y2": miny - marg, "nx": 1.0, "ny": 0.0, "profundidade": prof},
    ]


def criar_figura_planta_2d_plotly(
    dados: dict,
    plano_ativo: dict | None = None,
    prefixo_vista: str = "VISTA",
    num_inicial: int = 1,
    sequencial_global: bool = False,
) -> go.Figure:
    fig = go.Figure()

    wx, wy = [], []
    for w in dados.get("paredes", []):
        wx.extend([w["x1"], w["x2"], None])
        wy.extend([w["y1"], w["y2"], None])
    fig.add_trace(go.Scatter(x=wx, y=wy, mode="lines", line=dict(color="#ffffff", width=2.2), name="Paredes"))

    for tipo, cor, nome in [("Porta", "#ff9800", "Portas"), ("Janela", "#29b6f6", "Janelas")]:
        ex, ey, lx, ly, ltxt = [], [], [], [], []
        for e in dados.get("esquadrias", []):
            if e["tipo"] == tipo:
                p1, p2 = e["p1_vao"], e["p2_vao"]
                ex.extend([p1[0], p2[0], None])
                ey.extend([p1[1], p2[1], None])
                lx.append(e["cx"])
                ly.append(e["cy"])
                ltxt.append(e["id"])
        if ex:
            fig.add_trace(go.Scatter(x=ex, y=ey, mode="lines", line=dict(color=cor, width=5), name=nome))
            fig.add_trace(
                go.Scatter(
                    x=lx,
                    y=ly,
                    mode="text",
                    text=ltxt,
                    textfont=dict(color=cor, size=11),
                    showlegend=False,
                    hoverinfo="skip",
                )
            )

    px_l = [p["cx"] for p in dados.get("pilares", [])]
    py_l = [p["cy"] for p in dados.get("pilares", [])]
    if px_l:
        fig.add_trace(
            go.Scatter(
                x=px_l,
                y=py_l,
                mode="markers",
                marker=dict(size=9, color="#ffb74d", symbol="square-open", line=dict(width=2)),
                name="Pilares",
            )
        )

    el_x = [e["x"] for e in dados.get("eletrica", [])]
    el_y = [e["y"] for e in dados.get("eletrica", [])]
    el_txt = [f"{e['id']} ({e['caixa']} {e['funcao']} h={e['altura_m']:.2f}m)" for e in dados.get("eletrica", [])]
    if el_x:
        fig.add_trace(
            go.Scatter(
                x=el_x,
                y=el_y,
                mode="markers",
                marker=dict(size=8, color="#ff1744"),
                text=el_txt,
                hoverinfo="text",
                name="Elétrica (4x2/4x4)",
            )
        )

    sx, sy, tx, ty, t_labels = [], [], [], [], []
    cnt = num_inicial
    for amb in dados.get("ambientes", []):
        cx, cy = amb["cx"], amb["cy"]
        r = 0.25
        if not sequencial_global:
            cnt = num_inicial
        sx.extend([cx + r, cx + r + 0.14, cx + r, cx + r, None])
        sy.extend([cy - 0.09, cy, cy + 0.09, cy - 0.09, None])
        sx.extend([cx - 0.09, cx, cx + 0.09, cx - 0.09, None])
        sy.extend([cy - r, cy - r - 0.14, cy - r, cy - r, None])
        sx.extend([cx - r, cx - r - 0.14, cx - r, cx - r, None])
        sy.extend([cy - 0.09, cy, cy + 0.09, cy - 0.09, None])
        sx.extend([cx - 0.09, cx, cx + 0.09, cx - 0.09, None])
        sy.extend([cy + r, cy + r + 0.14, cy + r, cy + r, None])
        tx.append(cx)
        ty.append(cy)
        t_labels.append(f"<b>{amb['nome']}</b><br>{amb['area']:.2f}m² | {prefixo_vista} {cnt}..{cnt + 3}")
        cnt += 4

    fig.add_trace(go.Scatter(x=sx, y=sy, mode="lines", line=dict(color="#00e676", width=1.5), name="Símbolo de Vistas"))
    fig.add_trace(go.Scatter(x=tx, y=ty, mode="text", text=t_labels, textfont=dict(color="#90caf9", size=10), showlegend=False))

    if plano_ativo:
        x1, y1, x2, y2 = plano_ativo["x1"], plano_ativo["y1"], plano_ativo["x2"], plano_ativo["y2"]
        xm, ym = 0.5 * (x1 + x2), 0.5 * (y1 + y2)
        nx, ny = plano_ativo["nx"], plano_ativo["ny"]
        fig.add_trace(
            go.Scatter(
                x=[x1, x2],
                y=[y1, y2],
                mode="lines+markers",
                line=dict(color="#00e676", width=3.5, dash="dashdot"),
                marker=dict(size=9, color="#00e676"),
                name=f"Corte/Vista: {plano_ativo['nome']}",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=[xm, xm + nx * 0.9],
                y=[ym, ym + ny * 0.9],
                mode="lines+markers",
                line=dict(color="#ffea00", width=3),
                marker=dict(size=[4, 11], symbol=["circle", "triangle-up"], color="#ffea00"),
                name="Sentido da Visão",
            )
        )

    fig.update_layout(
        plot_bgcolor="#2e3b46",
        paper_bgcolor="#1e272e",
        font=dict(color="#eceff1"),
        xaxis=dict(scaleanchor="y", scaleratio=1, gridcolor="#3e4e5c", title="X (m)"),
        yaxis=dict(gridcolor="#3e4e5c", title="Y (m)"),
        margin=dict(l=10, r=10, t=30, b=10),
        height=540,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, x=0),
    )
    return fig


def criar_figura_telhados_2d_plotly(dados: dict, cfg_global: dict | None = None) -> go.Figure:
    """
    Mapa 2D em planta dos telhados detectados (polilinhas fechadas), exibindo a posição exata
    da cumeeira (X, Y) em amarelo, espigões e setas verdes de queda d'água com as inclinações reais.
    """
    fig = go.Figure()
    cfg = cfg_global or {}
    z_topo_laje = float(cfg.get("nivel_laje_sup", 2.90)) + float(cfg.get("espessura_laje_sup", 0.12))

    wx, wy = [], []
    for w in dados.get("paredes", []):
        wx.extend([w["x1"], w["x2"], None])
        wy.extend([w["y1"], w["y2"], None])
    if wx:
        fig.add_trace(
            go.Scatter(
                x=wx,
                y=wy,
                mode="lines",
                line=dict(color="rgba(226, 232, 240, 0.38)", width=1.4),
                name="Paredes",
                hoverinfo="skip",
            )
        )

    cores_telha = {
        "Telha Colonial": ("rgba(217, 119, 6, 0.28)", "#f59e0b"),
        "Telha Metálica Trapezoidal": ("rgba(56, 189, 248, 0.24)", "#38bdf8"),
        "Telha Sanduíche": ("rgba(167, 139, 250, 0.26)", "#a78bfa"),
    }

    annotations = []
    cx_tx, cy_tx, txt_lbl = [], [], []
    cum_pts_x, cum_pts_y, cum_pts_txt = [], [], []

    for tel_raw in dados.get("telhados", []):
        met = calcular_metricas_telhado(tel_raw, z_topo_laje)
        tel = met["tel_norm"]
        poly_ef = met["poly_ef"]
        poly_coords = list(poly_ef.exterior.coords)

        x0, y0, x1, y1 = met["bounds_exp"]
        xm, ym = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
        lx, ly = met["lx"], met["ly"]
        cx_r, cy_r = met["cumeeira_x"], met["cumeeira_y"]
        ativo = bool(tel["ativo"]) and met["num_aguas_norm"] != "Sem Telhado"

        if ativo:
            fill_c, borda_c = cores_telha.get(tel["tipo_telha"], ("rgba(244, 114, 182, 0.24)", "#f472b6"))
        else:
            fill_c, borda_c = ("rgba(100, 116, 139, 0.12)", "#64748b")

        px = [p[0] for p in poly_coords]
        py = [p[1] for p in poly_coords]
        if px[0] != px[-1] or py[0] != py[-1]:
            px.append(px[0])
            py.append(py[0])

        det_hover = "<br>".join(
            f"• {a['agua']}: i={a['inclinacao_pct']:.2f}% | vão={a['vao_m']:.3f}m | L={a['comprimento_real_m']:.3f}m"
            for a in met.get("aguas_detalhes", [])
        )
        hover_txt = (
            f"<b>{tel['id']} — {tel['nome']}</b> ({'Ativo' if ativo else 'Inativo'})<br>"
            f"{met['num_aguas_norm']} | {tel['tipo_telha']}<br>"
            f"Ponta Z: +{met['z_base']:.4f}m | Cumeeira Z: +{met['z_cumeeira']:.4f}m (h={met['h_cumeeira']:.4f}m)<br>"
            f"Eixo Cumeeira: X={cx_r:.4f}m, Y={cy_r:.4f}m<br>"
            f"{det_hover}"
        )

        fig.add_trace(
            go.Scatter(
                x=px,
                y=py,
                mode="lines",
                fill="toself",
                fillcolor=fill_c,
                line=dict(color=borda_c, width=2.4 if ativo else 1.2, dash="solid" if ativo else "dot"),
                name=f"{tel['id']} - {tel['nome']}",
                hovertext=hover_txt,
                hoverinfo="text",
            )
        )

        if ativo:
            num_norm = met["num_aguas_norm"]
            direcao = met["direcao_norm"]

            # Desenha linhas exatas de cumeeira / espigões vindas do motor 3D
            rx_l, ry_l = [], []
            for seg_c in met.get("cumeeira_segmentos", []):
                if len(seg_c) >= 2:
                    for pt_c in seg_c:
                        rx_l.append(pt_c[0])
                        ry_l.append(pt_c[1])
                    rx_l.append(None)
                    ry_l.append(None)
            if rx_l:
                fig.add_trace(
                    go.Scatter(
                        x=rx_l,
                        y=ry_l,
                        mode="lines",
                        line=dict(color="#fde047", width=2.4, dash="dash"),
                        showlegend=False,
                        hoverinfo="skip",
                    )
                )

            if num_norm in ("2 Águas", "4 Águas"):
                cum_pts_x.append(cx_r)
                cum_pts_y.append(cy_r)
                cum_pts_txt.append(f"Cumeeira {tel['id']}: X={cx_r:.4f}m, Y={cy_r:.4f}m, Z=+{met['z_cumeeira']:.4f}m")

            setas = []
            if num_norm == "1 Água":
                if direcao == "Norte (+Y)":
                    setas.append(((xm, y0 + 0.25 * ly), (xm, y0 + 0.78 * ly)))
                elif direcao == "Leste (+X)":
                    setas.append(((x0 + 0.25 * lx, ym), (x0 + 0.78 * lx, ym)))
                elif direcao == "Oeste (-X)":
                    setas.append(((x0 + 0.75 * lx, ym), (x0 + 0.22 * lx, ym)))
                else:
                    setas.append(((xm, y0 + 0.75 * ly), (xm, y0 + 0.22 * ly)))
            elif num_norm == "2 Águas":
                if "Y" in direcao:
                    setas.append(((cx_r - 0.15 * max(0.2, cx_r - x0), ym), (x0 + 0.15 * max(0.2, cx_r - x0), ym)))
                    setas.append(((cx_r + 0.15 * max(0.2, x1 - cx_r), ym), (x1 - 0.15 * max(0.2, x1 - cx_r), ym)))
                else:
                    setas.append(((xm, cy_r + 0.15 * max(0.2, y1 - cy_r)), (xm, y1 - 0.15 * max(0.2, y1 - cy_r))))
                    setas.append(((xm, cy_r - 0.15 * max(0.2, cy_r - y0)), (xm, y0 + 0.15 * max(0.2, cy_r - y0))))
            elif num_norm == "4 Águas":
                setas.extend(
                    [
                        ((cx_r, cy_r + 0.15 * max(0.2, y1 - cy_r)), (cx_r, y1 - 0.15 * max(0.2, y1 - cy_r))),
                        ((cx_r, cy_r - 0.15 * max(0.2, cy_r - y0)), (cx_r, y0 + 0.15 * max(0.2, cy_r - y0))),
                        ((cx_r - 0.15 * max(0.2, cx_r - x0), cy_r), (x0 + 0.15 * max(0.2, cx_r - x0), cy_r)),
                        ((cx_r + 0.15 * max(0.2, x1 - cx_r), cy_r), (x1 - 0.15 * max(0.2, x1 - cx_r), cy_r)),
                    ]
                )

            for (ax, ay), (bx, by) in setas:
                annotations.append(
                    dict(
                        x=bx, y=by, ax=ax, ay=ay,
                        xref="x", yref="y", axref="x", ayref="y",
                        showarrow=True, arrowhead=3, arrowsize=1.2, arrowwidth=2.2,
                        arrowcolor="#00e676",
                    )
                )

        pt_in = poly_ef.representative_point()
        cx_tx.append(pt_in.x)
        cy_tx.append(pt_in.y)
        if ativo:
            incls = "/".join(f"{a['inclinacao_pct']:.1f}%" for a in met.get("aguas_detalhes", []))
            txt_lbl.append(f"<b>{tel['id']}</b> ({met['num_aguas_norm']})<br>i={incls} | Zc=+{met['z_cumeeira']:.4f}m")
        else:
            txt_lbl.append(f"<b>{tel['id']}</b> (inativo)")

    if cum_pts_x:
        fig.add_trace(
            go.Scatter(
                x=cum_pts_x,
                y=cum_pts_y,
                mode="markers",
                marker=dict(size=8, color="#fde047", symbol="cross", line=dict(width=1.5, color="#0f172a")),
                text=cum_pts_txt,
                hoverinfo="text",
                name="Eixo Cumeeira (X,Y)",
            )
        )

    if cx_tx:
        fig.add_trace(
            go.Scatter(
                x=cx_tx,
                y=cy_tx,
                mode="text",
                text=txt_lbl,
                textfont=dict(color="#ffffff", size=10),
                showlegend=False,
                hoverinfo="skip",
            )
        )

    fig.update_layout(
        title=dict(
            text="<b>Planta de Cobertura — Cumeeira (amarelo) e Quedas d'Água (setas verdes)</b>",
            x=0.5,
            font=dict(size=13),
        ),
        annotations=annotations,
        plot_bgcolor="#263238",
        paper_bgcolor="#1e272e",
        font=dict(color="#eceff1"),
        xaxis=dict(scaleanchor="y", scaleratio=1, gridcolor="#37474f", title="X (m)"),
        yaxis=dict(gridcolor="#37474f", title="Y (m)"),
        margin=dict(l=10, r=10, t=48, b=10),
        height=460,
        legend=dict(orientation="h", yanchor="top", y=-0.12, x=0),
    )
    return fig


def criar_figura_vista_2d_plotly(vista: dict, fundo_escuro: bool = True) -> go.Figure:
    fig = go.Figure()

    estilo_hach = {
        "alvenaria": ("Hachura Alvenaria", "rgba(144, 164, 174, 0.25)", "#78909c"),
        "concreto": ("Hachura Concreto", "rgba(255, 183, 77, 0.28)", "#ffb74d"),
        "gesso": ("Hachura Gesso (1,5cm)", "rgba(206, 147, 216, 0.55)", "#ce93d8"),
    }
    agrup_hach = {}
    for h in vista.get("hachuras", []):
        agrup_hach.setdefault(h["tipo"], []).append(h["poly"])

    for mat, polys in agrup_hach.items():
        nome_h, fill_rgba, line_col = estilo_hach.get(mat, (mat, "rgba(180,180,180,0.2)", "#999999"))
        hx, hy = [], []
        for poly in polys:
            for p in poly:
                hx.append(p[0])
                hy.append(p[1])
            hx.append(poly[0][0])
            hy.append(poly[0][1])
            hx.append(None)
            hy.append(None)
        fig.add_trace(
            go.Scatter(
                x=hx,
                y=hy,
                mode="lines",
                fill="toself",
                fillcolor=fill_rgba,
                line=dict(color=line_col, width=0.6),
                name=nome_h,
                hoverinfo="name",
            )
        )

    por_camada = {}
    for seg in vista.get("segmentos", []):
        cam = seg["camada"]
        por_camada.setdefault(cam, ([], []))
        xs, ys = por_camada[cam]
        for u, z in seg["pts"]:
            xs.append(u)
            ys.append(z)
        xs.append(None)
        ys.append(None)

    for cam, (xs, ys) in por_camada.items():
        cor = CORES_PLOTLY_CAMADA.get(cam, "#ffffff")
        if not fundo_escuro and cor == "#ffffff":
            cor = "#111111"
        esp = 2.6 if "corte" in cam else 1.5
        fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", line=dict(color=cor, width=esp), name=cam.upper()))

    cotas_v = vista.get("cotas_verticais", [])
    if cotas_v:
        cx, cy = [], []
        tx_c, tz_c, tt_c = [], [], []
        tk = 0.045
        for c in cotas_v:
            u, u_ref, z0, z1 = c["u"], c["u_ref"], c["z0"], c["z1"]
            cx.extend([u, u, None])
            cy.extend([z0 - 0.03, z1 + 0.03, None])
            cx.extend([u - tk, u + tk, None, u - tk, u + tk, None])
            cy.extend([z0 - tk, z0 + tk, None, z1 - tk, z1 + tk, None])
            if abs(u - u_ref) > 0.04:
                s = 1.0 if u >= u_ref else -1.0
                cx.extend([u_ref + s * 0.03, u + s * 0.04, None, u_ref + s * 0.03, u + s * 0.04, None])
                cy.extend([z0, z0, None, z1, z1, None])
            val = z1 - z0
            rot = f"{c['rotulo']} {val:.2f}" if c.get("rotulo") else f"{val:.2f}"
            tx_c.append(u + 0.07)
            tz_c.append(0.5 * (z0 + z1))
            tt_c.append(rot)

        cor_cota = "#ff5252" if fundo_escuro else "#c62828"
        fig.add_trace(go.Scatter(x=cx, y=cy, mode="lines", line=dict(color=cor_cota, width=1.2), name="COTAS VERTICAIS"))
        fig.add_trace(
            go.Scatter(
                x=tx_c,
                y=tz_c,
                mode="text",
                text=tt_c,
                textfont=dict(size=9, color=cor_cota),
                textposition="middle right",
                showlegend=False,
            )
        )

    tx = [t["u"] for t in vista.get("textos", [])]
    tz = [t["z"] for t in vista.get("textos", [])]
    tt = [t["texto"] for t in vista.get("textos", [])]
    if tx:
        fig.add_trace(
            go.Scatter(
                x=tx,
                y=tz,
                mode="text",
                text=tt,
                textfont=dict(size=10, color="#ffee58" if fundo_escuro else "#222222"),
                showlegend=False,
            )
        )

    fig.update_layout(
        title=dict(text=f"<b>{vista['nome']}</b>", x=0.5),
        plot_bgcolor="#2b3742" if fundo_escuro else "#ffffff",
        paper_bgcolor="#1e272e" if fundo_escuro else "#f5f5f5",
        font=dict(color="#eceff1" if fundo_escuro else "#111111"),
        xaxis=dict(scaleanchor="y", scaleratio=1, gridcolor="#3e4e5c" if fundo_escuro else "#e0e0e0", title="Extensão (m)"),
        yaxis=dict(gridcolor="#3e4e5c" if fundo_escuro else "#e0e0e0", title="Cota Z (m)"),
        margin=dict(l=15, r=15, t=45, b=15),
        height=500,
    )
    return fig


def criar_figura_ambientes_2d_plotly(
    dados: dict,
    ambientes_destaque: list[str] | None = None,
    linha_divisoria: tuple[tuple[float, float], tuple[float, float]] | None = None,
) -> go.Figure:
    fig = go.Figure()
    destaques = set(ambientes_destaque or [])
    paleta = [
        "rgba(56, 189, 248, 0.22)",
        "rgba(52, 211, 153, 0.22)",
        "rgba(251, 191, 36, 0.22)",
        "rgba(167, 139, 250, 0.22)",
        "rgba(244, 114, 182, 0.22)",
        "rgba(96, 165, 250, 0.22)",
        "rgba(163, 230, 53, 0.22)",
    ]

    tx, ty, ttxt = [], [], []
    for idx, amb in enumerate(dados.get("ambientes", [])):
        poly = amb.get("poligono", [])
        if len(poly) < 3:
            continue
        px = [p[0] for p in poly]
        py = [p[1] for p in poly]
        if px[0] != px[-1] or py[0] != py[-1]:
            px.append(px[0])
            py.append(py[0])

        eh_dest = amb["nome"] in destaques
        cor_fill = "rgba(255, 234, 0, 0.34)" if eh_dest else paleta[idx % len(paleta)]
        cor_borda = "#ffea00" if eh_dest else "#64748b"
        larg_borda = 2.6 if eh_dest else 1.2

        fig.add_trace(
            go.Scatter(
                x=px,
                y=py,
                mode="lines",
                fill="toself",
                fillcolor=cor_fill,
                line=dict(color=cor_borda, width=larg_borda),
                name=f"{amb['nome']} ({amb['area']:.1f}m²)",
                hoverinfo="name",
            )
        )
        tx.append(amb["cx"])
        ty.append(amb["cy"])
        ttxt.append(f"<b>{amb['nome']}</b><br>{amb['area']:.2f} m²")

    wx, wy = [], []
    for w in dados.get("paredes", []):
        wx.extend([w["x1"], w["x2"], None])
        wy.extend([w["y1"], w["y2"], None])
    if wx:
        fig.add_trace(
            go.Scatter(
                x=wx,
                y=wy,
                mode="lines",
                line=dict(color="#ffffff", width=2.0),
                name="Paredes",
                hoverinfo="skip",
            )
        )

    if tx:
        fig.add_trace(
            go.Scatter(
                x=tx,
                y=ty,
                mode="text",
                text=ttxt,
                textfont=dict(color="#f8fafc", size=10),
                showlegend=False,
                hoverinfo="skip",
            )
        )

    if linha_divisoria:
        (x1, y1), (x2, y2) = linha_divisoria
        fig.add_trace(
            go.Scatter(
                x=[x1, x2],
                y=[y1, y2],
                mode="lines+markers+text",
                line=dict(color="#ff1744", width=3.5, dash="dash"),
                marker=dict(size=10, color="#ff1744", symbol="diamond"),
                text=["P1", "P2"],
                textposition="top center",
                textfont=dict(color="#ff8a80", size=11),
                name="Linha Divisória",
            )
        )

    fig.update_layout(
        plot_bgcolor="#263238",
        paper_bgcolor="#1e272e",
        font=dict(color="#eceff1"),
        xaxis=dict(scaleanchor="y", scaleratio=1, gridcolor="#37474f", title="X (m)"),
        yaxis=dict(gridcolor="#37474f", title="Y (m)"),
        margin=dict(l=10, r=10, t=25, b=10),
        height=480,
        showlegend=False,
    )
    return fig


def _desenhar_simbolo_4_vistas_dxf(msp, cx: float, cy: float, layer: str, prefixo: str, n_ini: int, escala: float = 1.0):
    r, h_tri, b_tri, h_txt = 0.25 * escala, 0.18 * escala, 0.11 * escala, 0.085 * escala
    msp.add_lwpolyline([(cx + r, cy - b_tri), (cx + r + h_tri, cy), (cx + r, cy + b_tri)], close=True, dxfattribs={"layer": layer})
    msp.add_text(f"{prefixo} {n_ini}", dxfattribs={"layer": layer, "height": h_txt, "rotation": 90}).set_placement((cx + r - 0.06 * escala, cy - 0.14 * escala))
    msp.add_lwpolyline([(cx - b_tri, cy - r), (cx, cy - r - h_tri), (cx + b_tri, cy - r)], close=True, dxfattribs={"layer": layer})
    msp.add_text(f"{prefixo} {n_ini + 1}", dxfattribs={"layer": layer, "height": h_txt}).set_placement((cx - 0.16 * escala, cy - r + 0.05 * escala))
    msp.add_lwpolyline([(cx - r, cy - b_tri), (cx - r - h_tri, cy), (cx - r, cy + b_tri)], close=True, dxfattribs={"layer": layer})
    msp.add_text(f"{prefixo} {n_ini + 2}", dxfattribs={"layer": layer, "height": h_txt, "rotation": 90}).set_placement((cx - r + 0.12 * escala, cy - 0.14 * escala))
    msp.add_lwpolyline([(cx - b_tri, cy + r), (cx, cy + r + h_tri), (cx + b_tri, cy + r)], close=True, dxfattribs={"layer": layer})
    msp.add_text(f"{prefixo} {n_ini + 3}", dxfattribs={"layer": layer, "height": h_txt}).set_placement((cx - 0.16 * escala, cy + r - 0.12 * escala))


def _configurar_dimstyle_arquitetura(doc):
    if "ARQ_METROS" in doc.dimstyles:
        return
    ds = doc.dimstyles.new("ARQ_METROS")
    ds.dxf.dimtxt = 0.075
    ds.dxf.dimasz = 0.045
    ds.dxf.dimexo = 0.03
    ds.dxf.dimexe = 0.045
    ds.dxf.dimgap = 0.025
    ds.dxf.dimdec = 2
    ds.dxf.dimzin = 0
    ds.dxf.dimtad = 1
    ds.dxf.dimtih = 0
    ds.dxf.dimtoh = 0
    try:
        ds.set_arrows(ezdxf.ARROWS.architectural_tick)
    except Exception:
        pass


def _adicionar_hachura_dxf(msp, pts_poly: list[tuple[float, float]], layer_dxf: str, padrao: str, escala: float):
    if len(pts_poly) < 3:
        return
    try:
        hatch = msp.add_hatch(dxfattribs={"layer": layer_dxf})
        p_up = (padrao or "ANSI31").strip().upper()
        if p_up == "SOLID":
            hatch.set_solid_fill(color=ezdxf.const.BYLAYER)
        else:
            try:
                hatch.set_pattern_fill(p_up, scale=max(0.005, float(escala)))
            except Exception:
                hatch.set_pattern_fill("ANSI31", scale=0.35)
        hatch.paths.add_polyline_path(pts_poly, is_closed=True)
    except Exception:
        pass


def _adicionar_cota_vertical_dxf(
    msp,
    x_cota: float,
    x_ref: float,
    y0: float,
    y1: float,
    rotulo: str,
    layer_dxf: str,
    modo_nativo: bool = True,
):
    val = abs(y1 - y0)
    if val < 0.015:
        return

    texto_fmt = f"{rotulo} <>" if rotulo else "<>"
    texto_vet = f"{rotulo} {val:.2f}" if rotulo else f"{val:.2f}"

    if modo_nativo:
        try:
            dim = msp.add_linear_dim(
                base=(x_cota, 0.5 * (y0 + y1)),
                p1=(x_ref, y0),
                p2=(x_ref, y1),
                angle=90,
                text=texto_fmt,
                dimstyle="ARQ_METROS",
                dxfattribs={"layer": layer_dxf},
            )
            dim.render()
            return
        except Exception:
            pass

    tk = 0.04
    msp.add_line((x_cota, y0 - 0.04), (x_cota, y1 + 0.04), dxfattribs={"layer": layer_dxf})
    msp.add_line((x_cota - tk, y0 - tk), (x_cota + tk, y0 + tk), dxfattribs={"layer": layer_dxf})
    msp.add_line((x_cota - tk, y1 - tk), (x_cota + tk, y1 + tk), dxfattribs={"layer": layer_dxf})
    if abs(x_cota - x_ref) > 0.04:
        s = 1.0 if x_cota >= x_ref else -1.0
        msp.add_line((x_ref + s * 0.03, y0), (x_cota + s * 0.045, y0), dxfattribs={"layer": layer_dxf})
        msp.add_line((x_ref + s * 0.03, y1), (x_cota + s * 0.045, y1), dxfattribs={"layer": layer_dxf})
    msp.add_text(
        texto_vet,
        dxfattribs={"layer": layer_dxf, "height": 0.075, "rotation": 90},
    ).set_placement((x_cota - 0.035, 0.5 * (y0 + y1) - 0.12))


def exportar_vistas_dxf(
    vistas: list[dict],
    layers_saida: dict,
    dados_planta: dict | None = None,
    incluir_planta_chave: bool = True,
    prefixo_vista: str = "VISTA",
    num_inicial: int = 1,
    sequencial_global: bool = False,
    colunas_grade: int = 4,
    opcoes_dxf: dict | None = None,
) -> bytes:
    opc = {**OPCOES_DXF_PADRAO, **(opcoes_dxf or {})}
    modo_cota_nativo = "Nativa" in str(opc.get("modo_cota_dxf", "Nativa"))

    doc = ezdxf.new("R2010")
    _configurar_dimstyle_arquitetura(doc)
    msp = doc.modelspace()

    mapa_real = {}
    for chave, (nome_padrao, cor_padrao) in LAYERS_PADRAO_SAIDA.items():
        nome_user = layers_saida.get(chave, nome_padrao).strip() or nome_padrao
        mapa_real[chave] = nome_user
        if nome_user not in doc.layers:
            doc.layers.add(nome_user, color=cor_padrao)

    y_base_grade = 0.0
    if incluir_planta_chave and dados_planta:
        for w in dados_planta.get("paredes", []):
            msp.add_line((w["x1"], w["y1"]), (w["x2"], w["y2"]), dxfattribs={"layer": mapa_real["paredes_corte"]})
        cnt = num_inicial
        for amb in dados_planta.get("ambientes", []):
            if not sequencial_global:
                cnt = num_inicial
            _desenhar_simbolo_4_vistas_dxf(msp, amb["cx"], amb["cy"], mapa_real["simbolos"], prefixo_vista, cnt)
            msp.add_text(
                f"{amb['nome']} ({amb['area']:.2f}m2)",
                dxfattribs={"layer": mapa_real["textos"], "height": 0.14},
            ).set_placement((amb["cx"] - 0.45, amb["cy"] - 0.65))
            cnt += 4
        bminx, bminy, bmaxx, bmaxy = dados_planta.get("bounds_gerais", [0, 0, 8, 6])
        y_base_grade = bminy - 7.5

    esp_x = max([v.get("u_max", 4.0) for v in vistas] + [4.0]) + 3.2
    esp_y = max([v.get("z_max", 3.5) for v in vistas] + [3.5]) + 3.2

    cfg_hach = {
        "alvenaria": (opc["padrao_alvenaria"], opc["escala_alvenaria"]),
        "concreto": (opc["padrao_concreto"], opc["escala_concreto"]),
        "gesso": (opc["padrao_gesso"], opc["escala_gesso"]),
    }

    for idx, vista in enumerate(vistas):
        col = idx % max(1, colunas_grade)
        lin = idx // max(1, colunas_grade)
        ox = col * esp_x
        oy = y_base_grade - lin * esp_y

        if opc.get("incluir_hachuras", True):
            for h in vista.get("hachuras", []):
                mat = h["tipo"]
                padrao_h, esc_h = cfg_hach.get(mat, ("ANSI31", 0.40))
                layer_h = mapa_real.get(h["camada"], mapa_real["hachura_alvenaria"])
                pts_h = [(ox + p[0], oy + p[1]) for p in h["poly"]]
                _adicionar_hachura_dxf(msp, pts_h, layer_h, padrao_h, esc_h)

        for seg in vista.get("segmentos", []):
            layer_dxf = mapa_real.get(seg["camada"], mapa_real["paredes_vista"])
            pts = [(ox + p[0], oy + p[1]) for p in seg["pts"]]
            if len(pts) >= 2:
                msp.add_lwpolyline(pts, dxfattribs={"layer": layer_dxf})

        if opc.get("incluir_cotas", True):
            layer_cota = mapa_real["cotas"]
            for c in vista.get("cotas_verticais", []):
                _adicionar_cota_vertical_dxf(
                    msp,
                    x_cota=ox + c["u"],
                    x_ref=ox + c["u_ref"],
                    y0=oy + c["z0"],
                    y1=oy + c["z1"],
                    rotulo=c.get("rotulo", ""),
                    layer_dxf=layer_cota,
                    modo_nativo=modo_cota_nativo,
                )

        for txt in vista.get("textos", []):
            layer_dxf = mapa_real.get(txt["camada"], mapa_real["textos"])
            msp.add_text(
                txt["texto"],
                dxfattribs={"layer": layer_dxf, "height": txt.get("h", 0.08)},
            ).set_placement((ox + txt["u"], oy + txt["z"]))

        u_max = vista.get("u_max", 4.0)
        msp.add_line((ox - 0.3, oy - 0.55), (ox + u_max + 0.3, oy - 0.55), dxfattribs={"layer": mapa_real["simbolos"]})
        msp.add_text(vista["nome"], dxfattribs={"layer": mapa_real["textos"], "height": 0.18}).set_placement((ox, oy - 0.90))

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")


def _chave_ordenacao_id(codigo: str) -> tuple[str, int, str]:
    m = re.match(r"^([A-Za-z]+)(\d+)$", str(codigo or "").strip())
    if m:
        return (m.group(1).upper(), int(m.group(2)), str(codigo))
    return (str(codigo).upper(), 999999, str(codigo))


def montar_dados_quadro_esquadrias(
    esquadrias: list[dict],
    tipo: str,
    agrupar_iguais: bool = False,
    incluir_obs: bool = True,
) -> tuple[list[str], list[list[str]], int]:
    eh_porta = tipo == "Porta"
    filtradas = [
        e for e in esquadrias
        if e.get("ativa", True) and e.get("tipo") == tipo
    ]
    filtradas.sort(key=lambda e: _chave_ordenacao_id(e.get("id", "")))
    total_un = len(filtradas)

    if agrupar_iguais:
        grupos = {}
        for e in filtradas:
            larg = round(float(e.get("largura", 0.0)), 2)
            alt = round(float(e.get("altura", 0.0)), 2)
            peit = 0.0 if eh_porta else round(float(e.get("peitoril", 0.0)), 2)
            chave = (larg, alt) if eh_porta else (larg, alt, peit)
            grupos.setdefault(chave, []).append(e)

        if eh_porta:
            colunas = ["CÓD.", "QTD.", "AMBIENTES", "LARG. (m)", "ALT. (m)"]
        else:
            colunas = ["CÓD.", "QTD.", "AMBIENTES", "LARG. (m)", "ALT. (m)", "PEITORIL (m)"]
        if incluir_obs:
            colunas.append("MATERIAL / OBS.")

        linhas = []
        itens_ord = sorted(
            grupos.items(),
            key=lambda kv: _chave_ordenacao_id(kv[1][0].get("id", "")),
        )
        for chave, itens in itens_ord:
            cods = ", ".join(str(x.get("id", "")) for x in itens)
            ambs_unicos = list(dict.fromkeys((str(x.get("ambiente", "")).strip() or "-") for x in itens))
            ambs_txt = ", ".join(ambs_unicos)
            if eh_porta:
                larg, alt = chave
                row = [cods, str(len(itens)), ambs_txt, f"{larg:.2f}", f"{alt:.2f}"]
            else:
                larg, alt, peit = chave
                row = [cods, str(len(itens)), ambs_txt, f"{larg:.2f}", f"{alt:.2f}", f"{peit:.2f}"]
            if incluir_obs:
                row.append("")
            linhas.append(row)
        return colunas, linhas, total_un

    if eh_porta:
        colunas = ["CÓD.", "AMBIENTE", "LARG. (m)", "ALT. (m)"]
    else:
        colunas = ["CÓD.", "AMBIENTE", "LARG. (m)", "ALT. (m)", "PEITORIL (m)"]
    if incluir_obs:
        colunas.append("MATERIAL / OBS.")

    linhas = []
    for e in filtradas:
        amb = str(e.get("ambiente", "")).strip() or "-"
        larg = float(e.get("largura", 0.0))
        alt = float(e.get("altura", 0.0))
        if eh_porta:
            row = [str(e.get("id", "")), amb, f"{larg:.2f}", f"{alt:.2f}"]
        else:
            peit = float(e.get("peitoril", 0.0))
            row = [str(e.get("id", "")), amb, f"{larg:.2f}", f"{alt:.2f}", f"{peit:.2f}"]
        if incluir_obs:
            row.append("")
        linhas.append(row)

    return colunas, linhas, total_un


def _desenhar_quadro_dxf(
    msp,
    x0: float,
    y0: float,
    titulo: str,
    colunas: list[str],
    linhas: list[list[str]],
    rodape_texto: str,
    escala: float = 1.0,
    incluir_fundo: bool = True,
) -> float:
    from ezdxf.enums import TextEntityAlignment

    s = max(0.20, float(escala))
    mapa_larg = {
        "CÓD.": 1.15,
        "QTD.": 0.85,
        "AMBIENTE": 3.60,
        "AMBIENTES": 4.40,
        "LARG. (m)": 1.45,
        "ALT. (m)": 1.45,
        "PEITORIL (m)": 1.70,
        "MATERIAL / OBS.": 3.80,
    }
    larguras = [mapa_larg.get(c, 1.80) * s for c in colunas]
    if "QTD." in colunas and colunas[0] == "CÓD.":
        larguras[0] = 1.95 * s

    larg_total = sum(larguras)
    h_titulo = 0.48 * s
    h_cab = 0.38 * s
    h_linha = 0.30 * s
    h_rodape = 0.34 * s

    n_linhas = max(1, len(linhas))
    alt_total = h_titulo + h_cab + n_linhas * h_linha + h_rodape

    def _add_fill(xa, ya, xb, yb, rgb):
        if not incluir_fundo:
            return
        try:
            h = msp.add_hatch(dxfattribs={"layer": "ARQ_TABELA_FUNDO"})
            h.set_solid_fill()
            h.rgb = rgb
            h.paths.add_polyline_path([(xa, ya), (xb, ya), (xb, yb), (xa, yb)], is_closed=True)
        except Exception:
            pass

    def _add_texto_celula(txt: str, xa: float, xb: float, yc: float, h_txt: float, layer: str, alinhar_esq: bool = False):
        texto = str(txt or "").strip()
        if not texto:
            return
        col_w = xb - xa
        marg = 0.12 * s
        larg_util = max(0.10, col_w - 2.0 * marg)
        est_larg = len(texto) * h_txt * 0.66
        fator_w = min(0.90, max(0.48, larg_util / est_larg)) if est_larg > larg_util else 0.90

        ent = msp.add_text(
            texto,
            dxfattribs={
                "layer": layer,
                "height": h_txt,
                "width": round(fator_w, 2),
            },
        )
        if alinhar_esq:
            ent.set_placement((xa + marg, yc), align=TextEntityAlignment.MIDDLE_LEFT)
        else:
            ent.set_placement((0.5 * (xa + xb), yc), align=TextEntityAlignment.MIDDLE_CENTER)

    _add_fill(x0, y0 - h_titulo, x0 + larg_total, y0, (220, 226, 232))
    _add_fill(x0, y0 - h_titulo - h_cab, x0 + larg_total, y0 - h_titulo, (238, 241, 245))
    _add_fill(x0, y0 - alt_total, x0 + larg_total, y0 - alt_total + h_rodape, (238, 241, 245))

    msp.add_lwpolyline(
        [(x0, y0), (x0 + larg_total, y0), (x0 + larg_total, y0 - alt_total), (x0, y0 - alt_total)],
        close=True,
        dxfattribs={"layer": "ARQ_TABELA_BORDAS"},
    )
    y_cab_top = y0 - h_titulo
    y_cab_bot = y_cab_top - h_cab
    y_rod_top = y_cab_bot - n_linhas * h_linha

    msp.add_line((x0, y_cab_top), (x0 + larg_total, y_cab_top), dxfattribs={"layer": "ARQ_TABELA_BORDAS"})
    msp.add_line((x0, y_cab_bot), (x0 + larg_total, y_cab_bot), dxfattribs={"layer": "ARQ_TABELA_BORDAS"})
    msp.add_line((x0, y_rod_top), (x0 + larg_total, y_rod_top), dxfattribs={"layer": "ARQ_TABELA_BORDAS"})

    _add_texto_celula(titulo, x0, x0 + larg_total, y0 - 0.5 * h_titulo, 0.15 * s, "ARQ_TABELA_TITULO", alinhar_esq=False)

    xc = x0
    xs_cols = [x0]
    for col_nome, col_w in zip(colunas, larguras):
        _add_texto_celula(col_nome, xc, xc + col_w, y_cab_top - 0.5 * h_cab, 0.105 * s, "ARQ_TABELA_TITULO", alinhar_esq=False)
        xc += col_w
        xs_cols.append(xc)
        if xc < x0 + larg_total - 1e-4:
            msp.add_line((xc, y_cab_top), (xc, y_rod_top), dxfattribs={"layer": "ARQ_TABELA_LINHAS"})

    linhas_render = linhas if linhas else [["-" for _ in colunas]]
    for idx_r, row in enumerate(linhas_render):
        y_top_r = y_cab_bot - idx_r * h_linha
        y_bot_r = y_top_r - h_linha
        if idx_r > 0:
            msp.add_line((x0, y_top_r), (x0 + larg_total, y_top_r), dxfattribs={"layer": "ARQ_TABELA_LINHAS"})

        yc_r = 0.5 * (y_top_r + y_bot_r)
        for idx_c, val in enumerate(row):
            col_nome = colunas[idx_c]
            alinhar_esq = col_nome in ("AMBIENTE", "AMBIENTES", "MATERIAL / OBS.")
            _add_texto_celula(val, xs_cols[idx_c], xs_cols[idx_c + 1], yc_r, 0.095 * s, "ARQ_TABELA_TEXTO", alinhar_esq=alinhar_esq)

    _add_texto_celula(rodape_texto, x0, x0 + larg_total, y_rod_top - 0.5 * h_rodape, 0.105 * s, "ARQ_TABELA_TITULO", alinhar_esq=True)

    return larg_total


def exportar_quadro_esquadrias_dxf(
    esquadrias: list[dict],
    tipo_quadro: str = "ambos",
    agrupar_iguais: bool = False,
    incluir_obs: bool = True,
    escala_tabela: float = 1.0,
    incluir_fundo: bool = True,
) -> bytes:
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    for layer, cor, lw in [
        ("ARQ_TABELA_BORDAS", 7, 35),
        ("ARQ_TABELA_LINHAS", 8, 13),
        ("ARQ_TABELA_TITULO", 2, 25),
        ("ARQ_TABELA_TEXTO", 7, 18),
        ("ARQ_TABELA_FUNDO", 253, 9),
    ]:
        if layer not in doc.layers:
            doc.layers.add(layer, color=cor, lineweight=lw)

    x_cursor = 0.0
    gap = 1.50 * max(0.20, float(escala_tabela))

    if tipo_quadro in ("Porta", "ambos"):
        cols_p, rows_p, tot_p = montar_dados_quadro_esquadrias(
            esquadrias, "Porta", agrupar_iguais=agrupar_iguais, incluir_obs=incluir_obs
        )
        larg_p = _desenhar_quadro_dxf(
            msp,
            x_cursor,
            0.0,
            "QUADRO DE PORTAS",
            cols_p,
            rows_p,
            f"TOTAL DE PORTAS: {tot_p} un.",
            escala=escala_tabela,
            incluir_fundo=incluir_fundo,
        )
        x_cursor += larg_p + gap

    if tipo_quadro in ("Janela", "ambos"):
        cols_j, rows_j, tot_j = montar_dados_quadro_esquadrias(
            esquadrias, "Janela", agrupar_iguais=agrupar_iguais, incluir_obs=incluir_obs
        )
        _desenhar_quadro_dxf(
            msp,
            x_cursor,
            0.0,
            "QUADRO DE JANELAS",
            cols_j,
            rows_j,
            f"TOTAL DE JANELAS: {tot_j} un.",
            escala=escala_tabela,
            incluir_fundo=incluir_fundo,
        )

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")
'''

with open("motor_vistas_cortes.py", "w", encoding="utf-8") as f:
    f.write(motor_vistas_cortes_code)

print("motor_vistas_cortes.py salvo:", len(motor_vistas_cortes_code), "bytes")
