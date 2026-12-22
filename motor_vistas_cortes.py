import io
import math
import re
import ezdxf
import numpy as np
import plotly.graph_objects as go
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union
import motor_esquadrias as mesq
import motor_moveis as mmov
from motor_dxf import (
    calcular_analise_telhado,
    consultar_cota_telhado_no_ponto,
    normalizar_telhado_dict,
    preparar_superficies_telhados,
    recortar_segmento_vertical_por_telhados,
)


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
    "moveis": ("ARQ_MOVEIS_VISTA", 3),
    "moveis_internos": ("ARQ_MOVEIS_INTERNOS", 30),
    "bancadas": ("ARQ_BANCADAS_VISTA", 8),
    "objetos": ("ARQ_OBJETOS_VISTA", 9),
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
    "moveis": "#80cbc4",
    "moveis_internos": "#ffb74d",
    "bancadas": "#b0bec5",
    "objetos": "#a5d6a7",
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
    "layers_ocultas_tracejadas": [],
}

OPCOES_LAYERS_OCULTAS_TRACEJADAS = {
    "paredes_vista": "Paredes atrás",
    "esquadrias_vista": "Portas / Janelas / Vidros atrás",
    "pilares": "Pilares atrás",
    "vigas": "Vigas atrás",
    "eletrica": "Caixas Elétricas atrás",
    "gesso": "Forros de Gesso atrás",
    "telhado": "Telhados atrás",
    "moveis": "Móveis / Bancadas atrás",
    "moveis_internos": "Modulação Interna de Móveis (portas fechadas)",
    "objetos": "Objetos atrás",
}


def _emitir_poligono_com_oclusao(
    geom,
    occ_ativo,
    camada_vis: str,
    chave_oculta: str,
    camadas_tracejadas: set[str],
    segmentos: list[dict],
    ocultar_ocultas: bool = True,
):
    """Emite a parte visível (linha sólida) e, se a layer estiver marcada, a parte oculta (tracejada)."""
    if geom is None or geom.is_empty:
        return geom
    if not ocultar_ocultas or occ_ativo is None or occ_ativo.is_empty:
        segmentos.extend(_poligonos_para_segmentos(geom, camada_vis))
        return geom

    vis = geom.difference(occ_ativo)
    if not vis.is_empty:
        segmentos.extend(_poligonos_para_segmentos(vis, camada_vis))

    if chave_oculta in camadas_tracejadas:
        hid = geom.intersection(occ_ativo)
        if not hid.is_empty:
            for seg in _poligonos_para_segmentos(hid, camada_vis):
                seg["tracejado"] = True
                segmentos.append(seg)
    return vis


def _emitir_segmentos_com_oclusao(
    segs_list: list[dict],
    occ_ativo,
    chave_oculta: str,
    camadas_tracejadas: set[str],
    segmentos: list[dict],
    ocultar_ocultas: bool = True,
    forcar_tracejado: bool = False,
):
    """Recorta segmentos contra o oclusor: sólido no visível e tracejado apenas nas layers escolhidas."""
    if not ocultar_ocultas or occ_ativo is None or occ_ativo.is_empty:
        for seg in segs_list:
            item_s = dict(seg)
            if forcar_tracejado:
                item_s["tracejado"] = True
            segmentos.append(item_s)
        return

    try:
        occ_clip = occ_ativo.buffer(0.004)
    except Exception:
        occ_clip = occ_ativo

    mostrar_oculto = chave_oculta in camadas_tracejadas
    for seg in segs_list:
        pts = seg.get("pts", [])
        if len(pts) < 2:
            continue
        cam = seg["camada"]
        try:
            ls_orig = LineString(pts)
            vis = ls_orig.difference(occ_clip)
            for ls in _extrair_linhas_sh(vis):
                if ls.length >= 0.015:
                    item_s = {"camada": cam, "pts": list(ls.coords)}
                    if forcar_tracejado or seg.get("tracejado"):
                        item_s["tracejado"] = True
                    segmentos.append(item_s)
            if mostrar_oculto:
                hid = ls_orig.intersection(occ_clip)
                for ls in _extrair_linhas_sh(hid):
                    if ls.length >= 0.015:
                        segmentos.append({"camada": cam, "pts": list(ls.coords), "tracejado": True})
        except Exception:
            segmentos.append(dict(seg))


def _label_colide(
    u_novo: float,
    z_novo: float,
    texto_novo: str,
    labels_usados: list[tuple[float, float, float]],
    h_txt: float = 0.09,
) -> bool:
    meia_w = max(0.35, 0.5 * len(texto_novo) * h_txt * 0.62)
    for uc, zc, mw_ex in labels_usados:
        if abs(z_novo - zc) < (h_txt * 1.55) and abs(u_novo - uc) < (meia_w + mw_ex):
            return True
    return False 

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
    """Remove intervalos verticais (vãos e vergas/contravergas) de um trecho de parede em corte."""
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
    """Recorta segmentos 2D removendo qualquer trecho escondido atrás do polígono oclusor."""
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

def _trapezio_linhas_e_hachura(u0: float, u1: float, z_bot: float, z_ta: float, z_tb: float, camada: str, mat_hach: str | None = None):
    """Desenha um quadrilátero vertical (retângulo ou trapézio cortado pelo telhado) e sua hachura opcional."""
    if (u1 - u0) < 0.005 or max(z_ta, z_tb) <= z_bot + 0.005:
        return [], None
    za = max(z_bot, float(z_ta))
    zb = max(z_bot, float(z_tb))
    poly_pts = [(u0, z_bot), (u1, z_bot), (u1, zb), (u0, za)]
    segs = [{"camada": camada, "pts": poly_pts + [(u0, z_bot)]}]
    hach = {"tipo": mat_hach, "camada": f"hachura_{mat_hach}", "poly": poly_pts} if mat_hach else None
    return segs, hach


def _recortar_segmento_profundidade_com_z(u1: float, v1: float, z1: float, u2: float, v2: float, z2: float, v_min: float, v_max: float):
    """Recorta (u, v, z_top) ao intervalo de profundidade [v_min, v_max], interpolando z_top linearmente."""
    if max(v1, v2) < v_min or min(v1, v2) > v_max:
        return None
    dv = v2 - v1
    if abs(dv) < 1e-6:
        if v_min <= v1 <= v_max:
            return u1, v1, z1, u2, v2, z2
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
        z1 + a * (z2 - z1),
        u1 + b * (u2 - u1),
        v1 + b * dv,
        z1 + b * (z2 - z1),
    )

def _recortar_segmento_profundidade(u1: float, v1: float, u2: float, v2: float, v_min: float, v_max: float):
    """Recorta um segmento (u, v) ao intervalo de profundidade [v_min, v_max]."""
    if max(v1, v2) < v_min or min(v1, v2) > v_max:
        return None
    dv = v2 - v1
    if abs(dv) < 1e-6:
        if v_min <= v1 <= v_max:
            return u1, v1, u2, v2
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
    )


def _desenhar_esquadria_vista_segs(
    e_min: float,
    e_max: float,
    z_ref: float,
    z_inf: float,
    z_sup: float,
    eh_porta: bool,
    sol: float,
    esq: dict | None = None,
) -> list[dict]:
    segs = []
    if eh_porta and sol > 0.002:
        segs.extend(_retangulo_linhas(e_min, z_ref, e_max, z_inf, "esquadrias_vista"))

    if esq is not None:
        segs_det = mesq.gerar_segmentos_vista_esquadria(
            e_min, e_max, z_ref, z_inf, z_sup, esq, camada="esquadrias_vista"
        )
        if segs_det:
            segs.extend(segs_det)
            return segs

    if eh_porta:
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

    f_low = (funcao or "").lower()

    if "cega" in f_low:
        segs.append({"camada": "eletrica", "pts": [(u0 + 0.01, z0 + 0.01), (u1 - 0.01, z1 - 0.01)]})
        textos = [{"camada": "eletrica", "u": u_c, "z": z1 + 0.05, "texto": f"{caixa} Cega h={altura_label:.2f}", "h": 0.055}]
        return segs, textos

    eh_4x4 = caixa == "4x4"

    if "6 interruptores" in f_low or ("4 interruptores" in f_low and "2 tomadas" in f_low):
        total_mod = 6
    elif "5 interruptores" in f_low or ("4 interruptores" in f_low and "tomada" in f_low):
        total_mod = 5
    elif "tripl" in f_low or "usb central" in f_low or ("duplo" in f_low and "tomada" in f_low):
        total_mod = 3
    elif "dupl" in f_low or "+" in f_low or "2 tomadas" in f_low:
        total_mod = 2
    else:
        total_mod = 1

    if eh_4x4:
        if total_mod == 1:
            mods_por_col = [1]
        elif total_mod == 2:
            mods_por_col = [1, 1]
        else:
            mods_por_col = [min(3, (total_mod + 1) // 2), min(3, total_mod // 2)]
    else:
        mods_por_col = [min(3, total_mod)]

    marg_u, marg_z = 0.014, 0.016
    n_cols_des = len(mods_por_col)
    mw = (larg - 2 * marg_u - (n_cols_des - 1) * 0.008) / max(1, n_cols_des)

    for c_idx, n_lin in enumerate(mods_por_col):
        mh = (alt - 2 * marg_z - (n_lin - 1) * 0.008) / max(1, n_lin)
        for r in range(n_lin):
            mu0 = u0 + marg_u + c_idx * (mw + 0.008)
            mz0 = z0 + marg_z + r * (mh + 0.008)
            segs.extend(_retangulo_linhas(mu0, mz0, mu0 + mw, mz0 + mh, "eletrica"))

    textos = [{"camada": "eletrica", "u": u_c, "z": z1 + 0.05, "texto": f"{caixa} h={altura_label:.2f}", "h": 0.055}]
    return segs, textos


def calcular_metricas_telhado(tel: dict, z_topo_laje: float) -> dict:
    """
    Calcula altura real da cumeeira, inclinações por água e cotas Z (4 casas decimais)
    usando o motor analítico unificado (pontas individuais e cumeeira X/Y).
    """
    analise = calcular_analise_telhado(tel, z_topo_laje=z_topo_laje)
    t = analise["tel"]
    aguas = analise["aguas"]
    vao_max = max([a["projecao_horiz_m"] for a in aguas], default=0.0)
    return {
        "bounds_exp": analise["bounds_ef"],
        "lx": analise["lx"],
        "ly": analise["ly"],
        "vao": round(vao_max, 4),
        "rx": analise["rx"],
        "ry": analise["ry"],
        "linha_cumeeira": analise["linha_cumeeira"],
        "z_base": analise["z_base"],
        "z_base_min": analise["z_base_min"],
        "z_cumeeira": analise["z_cumeeira"],
        "h_cumeeira": analise["h_cumeeira"],
        "inclinacao_efetiva": analise["inclinacao_efetiva_pct"],
        "inclinacao_resumo_txt": analise["inclinacao_resumo_txt"],
        "num_aguas_norm": t["num_aguas"],
        "direcao_norm": t["direcao_queda"],
        "aguas": aguas,
        "analise": analise,
    }

    if "1" in num_aguas:
        num_norm = "1 Água"
        if any(k in direcao for k in ("Leste", "Oeste", "+X", "-X")):
            vao = lx
        else:
            vao = ly
    elif "4" in num_aguas:
        num_norm = "4 Águas"
        vao = min(lx, ly) / 2.0
    else:
        num_norm = "2 Águas"
        if any(k in direcao for k in ("Leste", "Oeste", "Cumeeira Y", "Eixo Y")) or "Cumeeira Y" in num_aguas:
            vao = lx / 2.0
        else:
            vao = ly / 2.0

    modo = str(tel.get("modo_altura") or "Por Inclinação (%)")
    incl_in = float(tel.get("inclinacao_pct", 30.0))
    h_in = float(tel.get("altura_cumeeira", 1.20))

    if "Inclina" in modo:
        h_cum = max(0.05, vao * (incl_in / 100.0))
        incl_ef = incl_in
    else:
        h_cum = max(0.05, h_in)
        incl_ef = (h_cum / max(vao, 0.10)) * 100.0

    z_b = z_topo_laje + float(tel.get("nivel_base_offset", 0.0))
    return {
        "bounds_exp": [x0, y0, x1, y1],
        "lx": lx,
        "ly": ly,
        "vao": vao,
        "z_base": round(z_b, 3),
        "z_cumeeira": round(z_b + h_cum, 3),
        "h_cumeeira": round(h_cum, 3),
        "inclinacao_efetiva": round(incl_ef, 1),
        "num_aguas_norm": num_norm,
        "direcao_norm": direcao,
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


def _fatiar_poligono_3d_em_v0(pts_3d: list[tuple[float, float, float]], proj_fn) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """Interseca um polígono 3D (x, y, z) com o plano de corte v = 0, retornando segmentos 2D [(u0, z0), (u1, z1)]."""
    if len(pts_3d) < 3:
        return []
    uvz = [(proj_fn(x, y)[0], proj_fn(x, y)[1], z) for x, y, z in pts_3d]
    if uvz[0] == uvz[-1]:
        uvz = uvz[:-1]
    n = len(uvz)
    if n < 3:
        return []

    inter_pts = []
    tol = 1e-5
    for i in range(n):
        u1, v1, z1 = uvz[i]
        u2, v2, z2 = uvz[(i + 1) % n]
        if abs(v1) <= tol:
            inter_pts.append((u1, z1))
        if (v1 > tol and v2 < -tol) or (v1 < -tol and v2 > tol):
            t = -v1 / (v2 - v1)
            inter_pts.append((u1 + t * (u2 - u1), z1 + t * (z2 - z1)))

    if len(inter_pts) < 2:
        return []

    inter_pts.sort(key=lambda p: (p[0], p[1]))
    unicos = [inter_pts[0]]
    for pt in inter_pts[1:]:
        if math.hypot(pt[0] - unicos[-1][0], pt[1] - unicos[-1][1]) > 1e-4:
            unicos.append(pt)
    if len(unicos) < 2:
        return []
    return [(unicos[0], unicos[-1])]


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
    """Projeta com precisão geométrica telhados com cumeeira X/Y personalizada e pontas individuais em cortes e fachadas."""
    met = calcular_metricas_telhado(tel, z_topo_laje)
    analise = met["analise"]
    aguas = analise["aguas"]
    if met["num_aguas_norm"] == "Sem Telhado" or not aguas:
        return [], met["z_base"], met["z_base"]

    poly_ef = analise["poly_ef"]
    uvs_ext = [proj_fn(px, py) for px, py in list(poly_ef.exterior.coords)]
    us_ext = [p[0] for p in uvs_ext]
    vs_ext = [p[1] for p in uvs_ext]

    if modo_corte:
        if max(vs_ext) < -0.15 or min(vs_ext) > profundidade:
            return [], met["z_base_min"], met["z_base_min"]
    else:
        if max(vs_ext) < -0.05 or min(vs_ext) > profundidade:
            return [], met["z_base_min"], met["z_base_min"]

    if max(us_ext) < -0.5 or min(us_ext) > L_plano + 0.5 or (max(us_ext) - min(us_ext)) < 0.15:
        return [], met["z_base_min"], met["z_base_min"]

    tipo_telha = str(analise["tel"].get("tipo_telha") or "Telha Colonial")
    esp_telha = 0.08 if "Sanduíche" in tipo_telha else (0.06 if "Colonial" in tipo_telha else 0.04)
    z_base_min = float(analise["z_base_min"])
    z_cum_max = float(analise["z_cumeeira"])
    segs = []

    # 1) CORTE: fatiamento exato de cada plano de água em v = 0
    if modo_corte and min(vs_ext) <= 0.05 and max(vs_ext) >= -0.05:
        cortes_segs = []
        for agua in aguas:
            z_fn = agua["z_fn"]
            for poly_sub in agua["polys_2d"]:
                coords = list(poly_sub.exterior.coords)
                pts_3d = [(c[0], c[1], float(z_fn(c[0], c[1]))) for c in coords]
                for pa, pb in _fatiar_poligono_3d_em_v0(pts_3d, proj_fn):
                    if abs(pb[0] - pa[0]) > 0.02 or abs(pb[1] - pa[1]) > 0.01:
                        cortes_segs.append((pa, pb))

        if cortes_segs:
            cortes_segs.sort(key=lambda s: min(s[0][0], s[1][0]))
            u_min_c = min(min(pa[0], pb[0]) for pa, pb in cortes_segs)
            u_max_c = max(max(pa[0], pb[0]) for pa, pb in cortes_segs)
            z_min_c = min(min(pa[1], pb[1]) for pa, pb in cortes_segs)
            z_max_c = max(max(pa[1], pb[1]) for pa, pb in cortes_segs)

            z_apoio = min(z_base_min, z_min_c)
            segs.append({"camada": "telhado", "pts": [(u_min_c, z_apoio), (u_max_c, z_apoio)]})

            for pa, pb in cortes_segs:
                segs.append({"camada": "telhado", "pts": [pa, pb]})
                segs.append({"camada": "telhado", "pts": [(pa[0], pa[1] + esp_telha), (pb[0], pb[1] + esp_telha)]})
                segs.extend(_desenhar_detalhe_telha_trecho(pa, pb, esp_telha, tipo_telha, modo_corte=True))

            for pa, pb in cortes_segs:
                for u_e, z_e in (pa, pb):
                    if abs(u_e - u_min_c) <= 0.03 or abs(u_e - u_max_c) <= 0.03:
                        segs.append({"camada": "telhado", "pts": [(u_e, z_e), (u_e, z_e + esp_telha)]})
                        if z_e > z_apoio + 0.015:
                            segs.append({"camada": "telhado", "pts": [(u_e, z_apoio), (u_e, z_e)]})

            return segs, round(z_apoio, 4), round(z_max_c + esp_telha, 4)

    # 2) FACHADA (ou telhado em vista atrás do corte): projeção exata das faces 3D
    polys_proj_total = []
    faces_vis = []
    z_min_vis = z_cum_max
    z_max_vis = z_base_min

    for agua in aguas:
        z_fn = agua["z_fn"]
        vx, vy = agua["vetor_queda"]
        voltada_para_observador = (vx * (-nx) + vy * (-ny)) > 0.25

        for poly_sub in agua["polys_2d"]:
            coords = list(poly_sub.exterior.coords)
            pts_uvz = [(proj_fn(c[0], c[1])[0], proj_fn(c[0], c[1])[1], float(z_fn(c[0], c[1]))) for c in coords]
            vs_sub = [p[1] for p in pts_uvz]
            if max(vs_sub) < -0.05 or min(vs_sub) > profundidade + 0.05:
                continue

            pts_uz = [(p[0], p[2]) for p in pts_uvz]
            for _, _, zv in pts_uvz:
                z_min_vis = min(z_min_vis, zv)
                z_max_vis = max(z_max_vis, zv)

            p2d = Polygon(pts_uz).buffer(0)
            v_medio = sum(vs_sub) / max(1, len(vs_sub))
            faces_vis.append(
                {
                    "v_medio": v_medio,
                    "pts_uz": pts_uz,
                    "poly_2d": p2d,
                    "frontal": voltada_para_observador,
                    "z_ponta": agua["z_ponta"],
                }
            )
            if not p2d.is_empty and p2d.area >= 0.005:
                polys_proj_total.append(p2d)

    if not faces_vis:
        return [], z_base_min, z_base_min

    faces_vis.sort(key=lambda f: f["v_medio"])
    occ_tel = None
    passo_telha = 0.28 if "Colonial" in tipo_telha else 0.38

    for f_info in faces_vis:
        p2d = f_info["poly_2d"]
        if p2d.is_empty or p2d.area < 0.005:
            pts_ord = sorted(f_info["pts_uz"], key=lambda p: p[0])
            pa_l, pb_l = pts_ord[0], pts_ord[-1]
            if math.hypot(pb_l[0] - pa_l[0], pb_l[1] - pa_l[1]) > 0.03:
                segs.append({"camada": "telhado", "pts": [pa_l, pb_l]})
                segs.append({"camada": "telhado", "pts": [(pa_l[0], pa_l[1] + esp_telha), (pb_l[0], pb_l[1] + esp_telha)]})
                segs.extend(_desenhar_detalhe_telha_trecho(pa_l, pb_l, esp_telha, tipo_telha, modo_corte=False))
            continue

        vis_f = p2d.difference(occ_tel) if occ_tel is not None else p2d
        if vis_f.is_empty:
            continue

        segs.extend(_poligonos_para_segmentos(vis_f, "telhado"))

        if f_info["frontal"]:
            for p_v in _extrair_poligonos_sh(vis_f):
                if p_v.area < 0.05:
                    continue
                bx0, bz0, bx1, bz1 = p_v.bounds
                if (bx1 - bx0) < 0.25 or (bz1 - bz0) < 0.08:
                    continue
                n_lin = max(2, min(60, int((bx1 - bx0) / passo_telha)))
                for k in range(1, n_lin):
                    uk = bx0 + (bx1 - bx0) * (k / n_lin)
                    inter_l = p_v.intersection(LineString([(uk, bz0 - 0.1), (uk, bz1 + 0.1)]))
                    for ls in _extrair_linhas_sh(inter_l):
                        if ls.length >= 0.05:
                            segs.append({"camada": "telhado", "pts": list(ls.coords)})

        occ_tel = p2d if occ_tel is None else unary_union([occ_tel, p2d])

    if polys_proj_total:
        uniao_t = unary_union(polys_proj_total).buffer(0)
        for p_u in _extrair_poligonos_sh(uniao_t):
            coords_u = list(p_u.exterior.coords)
            for i in range(len(coords_u) - 1):
                pa, pb = coords_u[i], coords_u[i + 1]
                if abs(pb[0] - pa[0]) < 0.02:
                    continue
                um, zm = 0.5 * (pa[0] + pb[0]), 0.5 * (pa[1] + pb[1])
                if not p_u.contains(Point(um, zm + 0.03)):
                    p_esq, p_dir = (pa, pb) if pa[0] <= pb[0] else (pb, pa)
                    segs.append({"camada": "telhado", "pts": [(p_esq[0], p_esq[1] + esp_telha), (p_dir[0], p_dir[1] + esp_telha)]})
                    if abs(p_dir[1] - p_esq[1]) > 0.03:
                        segs.extend(_desenhar_detalhe_telha_trecho(p_esq, p_dir, esp_telha, tipo_telha, modo_corte=False))

        bx0_t, bz0_t, bx1_t, _ = uniao_t.bounds
        z_ref_base = min(z_base_min, bz0_t)
        segs.append({"camada": "telhado", "pts": [(bx0_t, z_ref_base), (bx1_t, z_ref_base)]})

    return segs, round(min(z_base_min, z_min_vis), 4), round(max(z_cum_max, z_max_vis) + esp_telha, 4)


def _coletar_telhados_ativos(dados: dict, cfg_global: dict, telhado_info) -> list[dict]:
    """Unifica múltiplos telhados (dados['telhados']) com compatibilidade ao telhado único legado."""
    z_topo_laje = float(cfg_global.get("nivel_laje_sup", 2.90)) + float(cfg_global.get("espessura_laje_sup", 0.12))

    def _esta_ativo(t: dict) -> bool:
        ativo_ok = bool(t.get("ativo", t.get("ativa", True)))
        num_s = str(t.get("num_aguas", t.get("tipo_geometria", "2 Águas")))
        return ativo_ok and ("Sem" not in num_s)

    lista_dados = [normalizar_telhado_dict(dict(t), z_topo_laje=z_topo_laje, idx=i) for i, t in enumerate(dados.get("telhados", []), start=1) if _esta_ativo(t)]
    if lista_dados:
        return lista_dados

    if isinstance(telhado_info, list):
        return [normalizar_telhado_dict(dict(t), z_topo_laje=z_topo_laje, idx=i) for i, t in enumerate(telhado_info, start=1) if _esta_ativo(t)]

    if isinstance(telhado_info, dict) and telhado_info.get("telhados"):
        return [normalizar_telhado_dict(dict(t), z_topo_laje=z_topo_laje, idx=i) for i, t in enumerate(telhado_info["telhados"], start=1) if _esta_ativo(t)]

    if dados.get("telhados"):
        return []
    tcfg = cfg_global.get("telhado", {})
    if tcfg.get("tipo_geometria", "Sem Telhado") == "Sem Telhado":
        return []
    b = dados.get("bounds_gerais", [0.0, 0.0, 8.0, 6.0])
    tg = str(tcfg.get("tipo_geometria", "2 Águas (Cumeeira X)"))
    if "1" in tg:
        na, dq = "1 Água", tcfg.get("direcao_queda", "Sul (-Y)")
    elif "4" in tg:
        na, dq = "4 Águas", "4 Lados (Perimetral)"
    elif "Cumeeira Y" in tg:
        na, dq = "2 Águas", "Leste / Oeste (Cumeeira Y)"
    else:
        na, dq = "2 Águas", "Norte / Sul (Cumeeira X)"

    return [
        normalizar_telhado_dict(
            {
                "id": "TEL_01",
                "ativo": True,
                "nome": "Telhado Geral",
                "bounds": b,
                "poligono": [(b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3]), (b[0], b[1])],
                "tipo_telha": tcfg.get("tipo_telha", "Telha Colonial"),
                "num_aguas": na,
                "direcao_queda": dq,
                "modo_altura": tcfg.get("modo_altura", "Por Inclinação (%)"),
                "inclinacao_pct": float(tcfg.get("inclinacao_pct", 30.0)),
                "altura_cumeeira": float(tcfg.get("altura_cumeeira", 1.20)),
                "beiral": float(tcfg.get("beiral", 0.60)),
                "z_base": z_topo_laje,
            },
            z_topo_laje=z_topo_laje,
            idx=1,
        )
    ]


def _fatiar_poligono_3d_em_v0(pts_3d: list[tuple[float, float, float]], proj_fn) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """Interseca um polígono 3D (x, y, z) com o plano de corte v = 0, retornando segmentos 2D [(u0, z0), (u1, z1)]."""
    if len(pts_3d) < 3:
        return []
    uvz = [(proj_fn(x, y)[0], proj_fn(x, y)[1], z) for x, y, z in pts_3d]
    if uvz[0] == uvz[-1]:
        uvz = uvz[:-1]
    n = len(uvz)
    if n < 3:
        return []

    inter_pts = []
    tol = 1e-5
    for i in range(n):
        u1, v1, z1 = uvz[i]
        u2, v2, z2 = uvz[(i + 1) % n]
        if abs(v1) <= tol:
            inter_pts.append((u1, z1))
        if (v1 > tol and v2 < -tol) or (v1 < -tol and v2 > tol):
            t = -v1 / (v2 - v1)
            inter_pts.append((u1 + t * (u2 - u1), z1 + t * (z2 - z1)))

    if len(inter_pts) < 2:
        return []

    inter_pts.sort(key=lambda p: (p[0], p[1]))
    unicos = [inter_pts[0]]
    for pt in inter_pts[1:]:
        if math.hypot(pt[0] - unicos[-1][0], pt[1] - unicos[-1][1]) > 1e-4:
            unicos.append(pt)
    if len(unicos) < 2:
        return []
    return [(unicos[0], unicos[-1])]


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
    """Projeta com precisão geométrica telhados com cumeeira X/Y personalizada e pontas individuais em cortes e fachadas."""
    met = calcular_metricas_telhado(tel, z_topo_laje)
    analise = met["analise"]
    aguas = analise["aguas"]
    if met["num_aguas_norm"] == "Sem Telhado" or not aguas:
        return [], met["z_base"], met["z_base"]

    poly_ef = analise["poly_ef"]
    uvs_ext = [proj_fn(px, py) for px, py in list(poly_ef.exterior.coords)]
    us_ext = [p[0] for p in uvs_ext]
    vs_ext = [p[1] for p in uvs_ext]

    if modo_corte:
        if max(vs_ext) < -0.15 or min(vs_ext) > profundidade:
            return [], met["z_base_min"], met["z_base_min"]
    else:
        if max(vs_ext) < -0.05 or min(vs_ext) > profundidade:
            return [], met["z_base_min"], met["z_base_min"]

    if max(us_ext) < -0.5 or min(us_ext) > L_plano + 0.5 or (max(us_ext) - min(us_ext)) < 0.15:
        return [], met["z_base_min"], met["z_base_min"]

    tipo_telha = str(analise["tel"].get("tipo_telha") or "Telha Colonial")
    esp_telha = 0.08 if "Sanduíche" in tipo_telha else (0.06 if "Colonial" in tipo_telha else 0.04)
    z_base_min = float(analise["z_base_min"])
    z_cum_max = float(analise["z_cumeeira"])
    segs = []

    # 1) CORTE: fatiamento exato de cada plano de água em v = 0
    if modo_corte and min(vs_ext) <= 0.05 and max(vs_ext) >= -0.05:
        cortes_segs = []
        for agua in aguas:
            z_fn = agua["z_fn"]
            for poly_sub in agua["polys_2d"]:
                coords = list(poly_sub.exterior.coords)
                pts_3d = [(c[0], c[1], float(z_fn(c[0], c[1]))) for c in coords]
                for pa, pb in _fatiar_poligono_3d_em_v0(pts_3d, proj_fn):
                    if abs(pb[0] - pa[0]) > 0.02 or abs(pb[1] - pa[1]) > 0.01:
                        cortes_segs.append((pa, pb))

        if cortes_segs:
            cortes_segs.sort(key=lambda s: min(s[0][0], s[1][0]))
            u_min_c = min(min(pa[0], pb[0]) for pa, pb in cortes_segs)
            u_max_c = max(max(pa[0], pb[0]) for pa, pb in cortes_segs)
            z_min_c = min(min(pa[1], pb[1]) for pa, pb in cortes_segs)
            z_max_c = max(max(pa[1], pb[1]) for pa, pb in cortes_segs)

            z_apoio = min(z_base_min, z_min_c)
            segs.append({"camada": "telhado", "pts": [(u_min_c, z_apoio), (u_max_c, z_apoio)]})

            for pa, pb in cortes_segs:
                segs.append({"camada": "telhado", "pts": [pa, pb]})
                segs.append({"camada": "telhado", "pts": [(pa[0], pa[1] + esp_telha), (pb[0], pb[1] + esp_telha)]})
                segs.extend(_desenhar_detalhe_telha_trecho(pa, pb, esp_telha, tipo_telha, modo_corte=True))

            for pa, pb in cortes_segs:
                for u_e, z_e in (pa, pb):
                    if abs(u_e - u_min_c) <= 0.03 or abs(u_e - u_max_c) <= 0.03:
                        segs.append({"camada": "telhado", "pts": [(u_e, z_e), (u_e, z_e + esp_telha)]})
                        if z_e > z_apoio + 0.015:
                            segs.append({"camada": "telhado", "pts": [(u_e, z_apoio), (u_e, z_e)]})

            return segs, round(z_apoio, 4), round(z_max_c + esp_telha, 4)

    # 2) FACHADA (ou telhado em vista atrás do corte): projeção exata das faces 3D
    polys_proj_total = []
    faces_vis = []
    z_min_vis = z_cum_max
    z_max_vis = z_base_min

    for agua in aguas:
        z_fn = agua["z_fn"]
        vx, vy = agua["vetor_queda"]
        voltada_para_observador = (vx * (-nx) + vy * (-ny)) > 0.25

        for poly_sub in agua["polys_2d"]:
            coords = list(poly_sub.exterior.coords)
            pts_uvz = [(proj_fn(c[0], c[1])[0], proj_fn(c[0], c[1])[1], float(z_fn(c[0], c[1]))) for c in coords]
            vs_sub = [p[1] for p in pts_uvz]
            if max(vs_sub) < -0.05 or min(vs_sub) > profundidade + 0.05:
                continue

            pts_uz = [(p[0], p[2]) for p in pts_uvz]
            for _, _, zv in pts_uvz:
                z_min_vis = min(z_min_vis, zv)
                z_max_vis = max(z_max_vis, zv)

            p2d = Polygon(pts_uz).buffer(0)
            v_medio = sum(vs_sub) / max(1, len(vs_sub))
            faces_vis.append(
                {
                    "v_medio": v_medio,
                    "pts_uz": pts_uz,
                    "poly_2d": p2d,
                    "frontal": voltada_para_observador,
                    "z_ponta": agua["z_ponta"],
                }
            )
            if not p2d.is_empty and p2d.area >= 0.005:
                polys_proj_total.append(p2d)

    if not faces_vis:
        return [], z_base_min, z_base_min

    faces_vis.sort(key=lambda f: f["v_medio"])
    occ_tel = None
    passo_telha = 0.28 if "Colonial" in tipo_telha else 0.38

    for f_info in faces_vis:
        p2d = f_info["poly_2d"]
        if p2d.is_empty or p2d.area < 0.005:
            pts_ord = sorted(f_info["pts_uz"], key=lambda p: p[0])
            pa_l, pb_l = pts_ord[0], pts_ord[-1]
            if math.hypot(pb_l[0] - pa_l[0], pb_l[1] - pa_l[1]) > 0.03:
                segs.append({"camada": "telhado", "pts": [pa_l, pb_l]})
                segs.append({"camada": "telhado", "pts": [(pa_l[0], pa_l[1] + esp_telha), (pb_l[0], pb_l[1] + esp_telha)]})
                segs.extend(_desenhar_detalhe_telha_trecho(pa_l, pb_l, esp_telha, tipo_telha, modo_corte=False))
            continue

        vis_f = p2d.difference(occ_tel) if occ_tel is not None else p2d
        if vis_f.is_empty:
            continue

        segs.extend(_poligonos_para_segmentos(vis_f, "telhado"))

        if f_info["frontal"]:
            for p_v in _extrair_poligonos_sh(vis_f):
                if p_v.area < 0.05:
                    continue
                bx0, bz0, bx1, bz1 = p_v.bounds
                if (bx1 - bx0) < 0.25 or (bz1 - bz0) < 0.08:
                    continue
                n_lin = max(2, min(60, int((bx1 - bx0) / passo_telha)))
                for k in range(1, n_lin):
                    uk = bx0 + (bx1 - bx0) * (k / n_lin)
                    inter_l = p_v.intersection(LineString([(uk, bz0 - 0.1), (uk, bz1 + 0.1)]))
                    for ls in _extrair_linhas_sh(inter_l):
                        if ls.length >= 0.05:
                            segs.append({"camada": "telhado", "pts": list(ls.coords)})

        occ_tel = p2d if occ_tel is None else unary_union([occ_tel, p2d])

    if polys_proj_total:
        uniao_t = unary_union(polys_proj_total).buffer(0)
        for p_u in _extrair_poligonos_sh(uniao_t):
            coords_u = list(p_u.exterior.coords)
            for i in range(len(coords_u) - 1):
                pa, pb = coords_u[i], coords_u[i + 1]
                if abs(pb[0] - pa[0]) < 0.02:
                    continue
                um, zm = 0.5 * (pa[0] + pb[0]), 0.5 * (pa[1] + pb[1])
                if not p_u.contains(Point(um, zm + 0.03)):
                    p_esq, p_dir = (pa, pb) if pa[0] <= pb[0] else (pb, pa)
                    segs.append({"camada": "telhado", "pts": [(p_esq[0], p_esq[1] + esp_telha), (p_dir[0], p_dir[1] + esp_telha)]})
                    if abs(p_dir[1] - p_esq[1]) > 0.03:
                        segs.extend(_desenhar_detalhe_telha_trecho(p_esq, p_dir, esp_telha, tipo_telha, modo_corte=False))

        bx0_t, bz0_t, bx1_t, _ = uniao_t.bounds
        z_ref_base = min(z_base_min, bz0_t)
        segs.append({"camada": "telhado", "pts": [(bx0_t, z_ref_base), (bx1_t, z_ref_base)]})

    return segs, round(min(z_base_min, z_min_vis), 4), round(max(z_cum_max, z_max_vis) + esp_telha, 4)


def _coletar_telhados_ativos(dados: dict, cfg_global: dict, telhado_info) -> list[dict]:
    """Unifica múltiplos telhados (dados['telhados']) com compatibilidade ao telhado único legado."""
    z_topo_laje = float(cfg_global.get("nivel_laje_sup", 2.90)) + float(cfg_global.get("espessura_laje_sup", 0.12))

    def _esta_ativo(t: dict) -> bool:
        ativo_ok = bool(t.get("ativo", t.get("ativa", True)))
        num_s = str(t.get("num_aguas", t.get("tipo_geometria", "2 Águas")))
        return ativo_ok and ("Sem" not in num_s)

    lista_dados = [normalizar_telhado_dict(dict(t), z_topo_laje=z_topo_laje, idx=i) for i, t in enumerate(dados.get("telhados", []), start=1) if _esta_ativo(t)]
    if lista_dados:
        return lista_dados

    if isinstance(telhado_info, list):
        return [normalizar_telhado_dict(dict(t), z_topo_laje=z_topo_laje, idx=i) for i, t in enumerate(telhado_info, start=1) if _esta_ativo(t)]

    if isinstance(telhado_info, dict) and telhado_info.get("telhados"):
        return [normalizar_telhado_dict(dict(t), z_topo_laje=z_topo_laje, idx=i) for i, t in enumerate(telhado_info["telhados"], start=1) if _esta_ativo(t)]

    if dados.get("telhados"):
        return []
    tcfg = cfg_global.get("telhado", {})
    if tcfg.get("tipo_geometria", "Sem Telhado") == "Sem Telhado":
        return []
    b = dados.get("bounds_gerais", [0.0, 0.0, 8.0, 6.0])
    tg = str(tcfg.get("tipo_geometria", "2 Águas (Cumeeira X)"))
    if "1" in tg:
        na, dq = "1 Água", tcfg.get("direcao_queda", "Sul (-Y)")
    elif "4" in tg:
        na, dq = "4 Águas", "4 Lados (Perimetral)"
    elif "Cumeeira Y" in tg:
        na, dq = "2 Águas", "Leste / Oeste (Cumeeira Y)"
    else:
        na, dq = "2 Águas", "Norte / Sul (Cumeeira X)"

    return [
        normalizar_telhado_dict(
            {
                "id": "TEL_01",
                "ativo": True,
                "nome": "Telhado Geral",
                "bounds": b,
                "poligono": [(b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3]), (b[0], b[1])],
                "tipo_telha": tcfg.get("tipo_telha", "Telha Colonial"),
                "num_aguas": na,
                "direcao_queda": dq,
                "modo_altura": tcfg.get("modo_altura", "Por Inclinação (%)"),
                "inclinacao_pct": float(tcfg.get("inclinacao_pct", 30.0)),
                "altura_cumeeira": float(tcfg.get("altura_cumeeira", 1.20)),
                "beiral": float(tcfg.get("beiral", 0.60)),
                "z_base": z_topo_laje,
            },
            z_topo_laje=z_topo_laje,
            idx=1,
        )
    ]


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
    camadas_tracejadas = set(opc.get("layers_ocultas_tracejadas") or [])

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
    # Orientação não-espelhada do observador (mão direita = +u): tx*ny - ty*nx deve ser > 0.
    if (tx * ny - ty * nx) < 0:
        x1, y1, x2, y2 = x2, y2, x1, y1
        tx, ty = -tx, -ty

    profundidade = float(plano.get("profundidade", 6.0))
    eh_vista_interna = plano.get("tipo") == "vista_ambiente"
    eh_fachada = plano.get("tipo") == "fachada"
    eh_corte = plano.get("tipo") == "corte"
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
    superficies_tel = preparar_superficies_telhados(dados, cfg_global, z_topo_laje=z_topo_laje)

    segmentos = []
    hachuras = []
    cotas_verticais = []
    textos = []
    labels_amb_usados = []
    itens_vista = []
    trechos_ambientes = []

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

    # 1. Forro de gesso (1,5 cm) e rótulos de ambientes:
    #    - Se cortado pelo plano v=0 -> desenha em corte (gesso_corte + hachura + rótulo).
    #    - Se estiver atrás (min(vs) > 0.05) -> envia para itens_vista (respeita oclusão!).
    for amb in dados.get("ambientes", []):
        if eh_vista_interna and amb_alvo and amb["nome"] != amb_alvo:
            continue
        if eh_fachada:
            continue
        bx0, by0, bx1, by1 = amb["bounds"]
        uvs = [proj(px, py) for px, py in [(bx0, by0), (bx1, by0), (bx1, by1), (bx0, by1)]]
        us, vs = [p[0] for p in uvs], [p[1] for p in uvs]
        if max(vs) < -0.05 or min(vs) > profundidade:
            continue
        ua, ub = max(0.0, min(us)), min(L_plano, max(us))
        if ub - ua < 0.1:
            continue

        z_p = float(amb["nivel_piso"])
        tem_gesso = bool(amb.get("tem_gesso", True))
        z_g0 = z_p + float(amb["altura_gesso"]) if tem_gesso else z_laje_sup
        esp_g = float(amb["espessura_gesso"]) if tem_gesso else 0.0
        z_g1 = z_g0 + esp_g
        esta_cortado = (min(vs) <= 0.05 and max(vs) >= -0.05) or (eh_vista_interna and amb["nome"] == amb_alvo)

        if esta_cortado:
            if abs(z_p - z_piso_base) > 0.002:
                segmentos.append({"camada": "lajes_corte", "pts": [(ua, z_p), (ub, z_p)]})
            if tem_gesso:
                segmentos.extend(_retangulo_linhas(ua, z_g0, ub, z_g1, "gesso_corte"))
                add_hachura(ua, z_g0, ub, z_g1, "gesso")
                rot_amb = f"{amb['nome']} (PD={amb['altura_gesso']:.2f}m)"
            else:
                pd_laje = max(0.10, z_laje_sup - z_p)
                rot_amb = f"{amb['nome']} (PD={pd_laje:.2f}m - sem gesso)"
            trechos_ambientes.append((ua, ub, z_p, z_g0, z_g1, tem_gesso, amb["nome"]))
            u_lbl_a, z_lbl_a = 0.5 * (ua + ub), z_g0 - 0.14
            textos.append({"camada": "textos", "u": u_lbl_a, "z": z_lbl_a, "texto": rot_amb, "h": 0.09})
            labels_amb_usados.append((u_lbl_a, z_lbl_a, max(0.35, 0.5 * len(rot_amb) * 0.09 * 0.62)))
        else:
            itens_vista.append(
                {
                    "kind": "forro_vista",
                    "v": max(0.06, min(vs)),
                    "poly": box(ua, z_g0, ub, max(z_g0 + 0.015, z_g1)),
                    "amb": amb,
                    "ua": ua,
                    "ub": ub,
                    "z_p": z_p,
                    "z_g0": z_g0,
                    "z_g1": z_g1,
                    "tem_gesso": tem_gesso,
                }
            )

    # 2. Esquadrias em corte (v = 0) e em vista (0.005 <= v <= profundidade)
    esquadrias_cortadas = []
    for esq in dados.get("esquadrias", []):
        p1, p2 = esq["p1_vao"], esq["p2_vao"]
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

        z_inf = z_ref + (sol if eh_porta else peit)
        z_teto_e1 = consultar_cota_telhado_no_ponto(p1[0], p1[1], superficies_tel)
        z_teto_e2 = consultar_cota_telhado_no_ponto(p2[0], p2[1], superficies_tel)
        z_teto_em = consultar_cota_telhado_no_ponto(0.5 * (p1[0] + p2[0]), 0.5 * (p1[1] + p2[1]), superficies_tel)
        zs_tel_e = [zv for zv in (z_teto_e1, z_teto_e2, z_teto_em) if zv is not None]
        z_topo_esq_lim = min(z_laje_sup, min(zs_tel_e)) if zs_tel_e else z_laje_sup
        z_sup = min(z_topo_esq_lim, z_inf + alt)

        cruza = (v1 <= 0.08 and v2 >= -0.08) or (v2 <= 0.08 and v1 >= -0.08)
        if not eh_fachada and cruza and abs(v2 - v1) > 0.10 and z_sup > z_inf + 0.02:
            t_int = (0.0 - v1) / (v2 - v1)
            if -0.05 <= t_int <= 1.05:
                uc = u1 + t_int * (u2 - u1)
                if -0.05 <= uc <= L_plano + 0.05:
                    hw = esp_w / 2.0
                    z_tvg = min(z_topo_esq_lim, z_sup + alt_vg) if (z_sup < z_topo_esq_lim - 0.01 and alt_vg > 0.005) else z_sup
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

        z_te1 = min(z_laje_sup, z_teto_e1) if z_teto_e1 is not None else z_laje_sup
        z_te2 = min(z_laje_sup, z_teto_e2) if z_teto_e2 is not None else z_laje_sup
        rec_e = _recortar_segmento_profundidade_com_z(u1, v1, z_te1, u2, v2, z_te2, 0.005, profundidade)
        if rec_e is not None and z_sup > z_inf + 0.02:
            ru1, rv1, rz1, ru2, rv2, rz2 = rec_e
            if abs(ru2 - ru1) > 0.10:
                if ru1 <= ru2:
                    ua_r, za_r, ub_r, zb_r = ru1, rz1, ru2, rz2
                else:
                    ua_r, za_r, ub_r, zb_r = ru2, rz2, ru1, rz1
                e_min, e_max = max(0.0, ua_r), min(L_plano, ub_r)
                if e_max - e_min >= 0.08:
                    du_r = max(1e-6, ub_r - ua_r)
                    z_top_a = za_r + (zb_r - za_r) * ((e_min - ua_r) / du_r)
                    z_top_b = za_r + (zb_r - za_r) * ((e_max - ua_r) / du_r)
                    v_front = max(0.005, 0.5 * (rv1 + rv2) - esp_w / 2.0)
                    z_bot_col = min(z_piso_base, z_ref)
                    poly_col_e = Polygon(
                        [(e_min, z_bot_col), (e_max, z_bot_col), (e_max, max(z_bot_col + 0.01, z_top_b)), (e_min, max(z_bot_col + 0.01, z_top_a))]
                    ).buffer(0)
                    itens_vista.append(
                        {
                            "kind": "esquadria",
                            "v": v_front,
                            "poly": poly_col_e,
                            "poly_ab": box(e_min, z_inf, e_max, z_sup),
                            "data": (e_min, e_max, z_ref, z_inf, z_sup, eh_porta, sol, alt, esq),
                        }
                    )

    # 3. Paredes em corte (v = 0) e em vista (com corte automático pelos telhados)
    cortes_u = []
    for w in dados.get("paredes", []):
        u1, v1 = proj(w["x1"], w["y1"])
        u2, v2 = proj(w["x2"], w["y2"])
        if max(u1, u2) < -0.25 or min(u1, u2) > L_plano + 0.25:
            continue

        if not eh_fachada and ((v1 <= 0.05 and v2 >= -0.05) or (v2 <= 0.05 and v1 >= -0.05)):
            if abs(v2 - v1) > 0.05:
                t_int = (0.0 - v1) / (v2 - v1)
                if -0.02 <= t_int <= 1.02:
                    uc = u1 + t_int * (u2 - u1)
                    if -0.05 <= uc <= L_plano + 0.05:
                        cortes_u.append(uc)

        trechos_w = recortar_segmento_vertical_por_telhados(
            (w["x1"], w["y1"]), (w["x2"], w["y2"]), z_piso_base, z_laje_sup, superficies_tel
        )
        for sa, sb, zb_w, zta_w, ztb_w in trechos_w:
            su1, sv1 = proj(sa[0], sa[1])
            su2, sv2 = proj(sb[0], sb[1])
            rec_w = _recortar_segmento_profundidade_com_z(su1, sv1, zta_w, su2, sv2, ztb_w, 0.005, profundidade)
            if rec_w is not None:
                ru1, rv1, rz1, ru2, rv2, rz2 = rec_w
                if abs(ru2 - ru1) > 0.03:
                    if ru1 <= ru2:
                        ua_r, za_r, ub_r, zb_r = ru1, rz1, ru2, rz2
                    else:
                        ua_r, za_r, ub_r, zb_r = ru2, rz2, ru1, rz1
                    ua, ub = max(0.0, ua_r), min(L_plano, ub_r)
                    if ub > ua + 0.02:
                        du_r = max(1e-6, ub_r - ua_r)
                        za_c = za_r + (zb_r - za_r) * ((ua - ua_r) / du_r)
                        zb_c = za_r + (zb_r - za_r) * ((ub - ua_r) / du_r)
                        if max(za_c, zb_c) > zb_w + 0.005:
                            poly_w = Polygon(
                                [(ua, zb_w), (ub, zb_w), (ub, max(zb_w + 0.002, zb_c)), (ua, max(zb_w + 0.002, za_c))]
                            ).buffer(0)
                            if not poly_w.is_empty and poly_w.area >= 0.002:
                                itens_vista.append(
                                    {
                                        "kind": "parede",
                                        "v": 0.5 * (rv1 + rv2),
                                        "poly": poly_w,
                                    }
                                )

    def _z_topo_no_corte(u_val: float) -> float:
        if not superficies_tel:
            return z_laje_sup
        xw, yw = x1 + u_val * tx, y1 + u_val * ty
        zt = consultar_cota_telhado_no_ponto(xw, yw, superficies_tel)
        return min(z_laje_sup, zt) if zt is not None else z_laje_sup

    cortes_u.sort()
    i = 0
    while i < len(cortes_u):
        if i + 1 < len(cortes_u) and 0.05 <= (cortes_u[i + 1] - cortes_u[i]) <= 0.36:
            ua_c, ub_c = cortes_u[i], cortes_u[i + 1]
            um_c = 0.5 * (ua_c + ub_c)
            z_ta_c = _z_topo_no_corte(ua_c)
            z_tb_c = _z_topo_no_corte(ub_c)
            z_t_max = max(z_ta_c, z_tb_c)
            if z_t_max > z_piso_base + 0.01:
                recortes_locais = [
                    (z_bcv, z_tvg)
                    for (uc_e, hw_e, z_bcv, z_tvg) in esquadrias_cortadas
                    if abs(uc_e - um_c) <= (hw_e + 0.16)
                ]
                trechos_alv = _subtrair_intervalos_z(z_piso_base, z_t_max, recortes_locais)
                for za, zb in trechos_alv:
                    za_top = min(zb, z_ta_c)
                    zb_top = min(zb, z_tb_c)
                    if max(za_top, zb_top) <= za + 0.005:
                        continue
                    segs_t, h_t = _trapezio_linhas_e_hachura(ua_c, ub_c, za, za_top, zb_top, "paredes_corte", "alvenaria")
                    segmentos.extend(segs_t)
                    if incluir_hachuras and h_t:
                        hachuras.append(h_t)
            i += 2
        else:
            z_tl = _z_topo_no_corte(cortes_u[i])
            if z_tl > z_piso_base + 0.01:
                segmentos.append({"camada": "paredes_corte", "pts": [(cortes_u[i], z_piso_base), (cortes_u[i], z_tl)]})
            i += 1

    # 4. Pilares / Colunas em corte ou em vista (com corte automático pelos telhados)
    for pil in dados.get("pilares", []):
        up, vp = proj(pil["cx"], pil["cy"])
        if -0.2 <= up <= L_plano + 0.2 and -0.25 <= vp <= profundidade:
            em_corte = (not eh_fachada) and (abs(vp) <= max(pil["bx"], pil["by"]) * 0.7)
            larg_p = pil["bx"] if abs(tx) >= abs(ty) else pil["by"]
            prof_p = pil["by"] if abs(tx) >= abs(ty) else pil["bx"]
            p_esq = (pil["cx"] - 0.5 * larg_p * tx, pil["cy"] - 0.5 * larg_p * ty)
            p_dir = (pil["cx"] + 0.5 * larg_p * tx, pil["cy"] + 0.5 * larg_p * ty)
            zt_e = consultar_cota_telhado_no_ponto(p_esq[0], p_esq[1], superficies_tel)
            zt_d = consultar_cota_telhado_no_ponto(p_dir[0], p_dir[1], superficies_tel)
            zt_c = consultar_cota_telhado_no_ponto(pil["cx"], pil["cy"], superficies_tel)
            z_top_e = min(z_laje_sup, zt_e) if zt_e is not None else (min(z_laje_sup, zt_c) if zt_c is not None else z_laje_sup)
            z_top_d = min(z_laje_sup, zt_d) if zt_d is not None else (min(z_laje_sup, zt_c) if zt_c is not None else z_laje_sup)

            if max(z_top_e, z_top_d) <= z_piso_base + 0.01:
                continue

            if em_corte:
                segs_p, h_p = _trapezio_linhas_e_hachura(
                    up - larg_p / 2.0, up + larg_p / 2.0, z_piso_base, z_top_e, z_top_d, "pilares_corte", "concreto"
                )
                segmentos.extend(segs_p)
                if incluir_hachuras and h_p:
                    hachuras.append(h_p)
            elif vp > 0.005:
                pa, pb = max(0.0, up - larg_p / 2.0), min(L_plano, up + larg_p / 2.0)
                if pb > pa + 0.02:
                    poly_p = Polygon(
                        [(pa, z_piso_base), (pb, z_piso_base), (pb, max(z_piso_base + 0.005, z_top_d)), (pa, max(z_piso_base + 0.005, z_top_e))]
                    ).buffer(0)
                    if not poly_p.is_empty and poly_p.area >= 0.002:
                        itens_vista.append(
                            {
                                "kind": "pilar",
                                "v": max(0.005, vp - prof_p / 2.0),
                                "poly": poly_p,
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
            rec_v = _recortar_segmento_profundidade(u1, v1, u2, v2, 0.005, profundidade)
            if rec_v is not None:
                ru1, rv1, ru2, rv2 = rec_v
                if abs(ru2 - ru1) > 0.10:
                    ua, ub = max(0.0, min(ru1, ru2)), min(L_plano, max(ru1, ru2))
                    if ub > ua + 0.04:
                        itens_vista.append(
                            {
                                "kind": "viga",
                                "v": max(0.005, 0.5 * (rv1 + rv2) - vg["largura"] / 2.0),
                                "poly": box(ua, z0_v, ub, z1_v),
                            }
                        )

    # 6. Pontos elétricos (caixas 4x2 / 4x4)
    #    Offset curto (-0.02m): mantém caixas da face FRONTAL visíveis e esconde as da face TRASEIRA.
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
            larg_el = 0.12 if el.get("caixa") == "4x4" else 0.075
            alt_el = 0.12
            itens_vista.append(
                {
                    "kind": "eletrica",
                    "v": max(0.002, ve - 0.02),
                    "ue": ue,
                    "zc": zc,
                    "z_ref": z_ref,
                    "el": el,
                    "poly_el": box(ue - larg_el / 2.0, zc - alt_el / 2.0, ue + larg_el / 2.0, zc + alt_el / 2.0),
                }
            )

    # 6b. Móveis paramétricos (motor_moveis.py) + objetos genéricos
    if dados.get("moveis"):
        itens_mov, segs_corte_mov = mmov.projetar_moveis_para_vista_2d(
            dados.get("moveis", []),
            proj_fn=proj,
            L_plano=L_plano,
            profundidade=profundidade,
            eh_vista_interna=eh_vista_interna,
            eh_fachada=eh_fachada,
            amb_alvo=amb_alvo,
        )
        itens_vista.extend(itens_mov)
        segmentos.extend(segs_corte_mov)

    for obj in dados.get("objetos_vista", []):
        if eh_fachada and not bool(obj.get("visivel_fachada", False)):
            continue
        if eh_vista_interna and amb_alvo and obj.get("ambiente") and obj["ambiente"] != amb_alvo:
            continue
        pts_o = obj.get("poligono")
        if pts_o and len(pts_o) >= 3:
            uvs_o = [proj(p[0], p[1]) for p in pts_o]
        else:
            ox1, oy1 = float(obj.get("x1", 0.0)), float(obj.get("y1", 0.0))
            ox2, oy2 = float(obj.get("x2", 0.0)), float(obj.get("y2", 0.0))
            uvs_o = [proj(ox1, oy1), proj(ox2, oy1), proj(ox2, oy2), proj(ox1, oy2)]
        us_o = [p[0] for p in uvs_o]
        vs_o = [p[1] for p in uvs_o]
        if max(vs_o) < 0.005 or min(vs_o) > profundidade:
            continue
        ua_o, ub_o = max(0.0, min(us_o)), min(L_plano, max(us_o))
        z0_o, z1_o = float(obj.get("z0", z_piso_base)), float(obj.get("z1", z_piso_base + 0.90))
        if (ub_o - ua_o) < 0.01 or (z1_o - z0_o) < 0.01:
            continue
        cam_o = str(obj.get("camada", "objetos"))
        chave_oc = cam_o if cam_o in OPCOES_LAYERS_OCULTAS_TRACEJADAS else "objetos"
        itens_vista.append(
            {
                "kind": "objeto",
                "v": max(0.005, min(vs_o)),
                "poly": box(ua_o, z0_o, ub_o, z1_o),
                "camada": cam_o,
                "chave_oculta": chave_oc,
                "opaco": bool(obj.get("opaco", chave_oc != "moveis_internos")),
                "obj": obj,
            }
        )

    # 6c. Telhados (em cortes e fachadas):
    #     - Cortados em v=0 desenham direto.
    #     - Atrás (min(vs) > 0.05) entram na fila de oclusão para serem escondidos por paredes mais altas.
    z_cumeeira_max = z_topo_laje
    z_base_tel_min = z_topo_laje
    telhados_em_corte_segs = []
    if not eh_vista_interna:
        telhados_ativos = _coletar_telhados_ativos(dados, cfg_global, telhado_info)
        for tel in telhados_ativos:
            met_t = calcular_metricas_telhado(tel, z_topo_laje)
            if met_t["num_aguas_norm"] == "Sem Telhado" or not met_t["analise"]["aguas"]:
                continue
            uvs_t = [proj(px, py) for px, py in list(met_t["analise"]["poly_ef"].exterior.coords)]
            vs_t = [p[1] for p in uvs_t]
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
                modo_corte=eh_corte,
            )
            if not segs_t:
                continue
            z_cumeeira_max = max(z_cumeeira_max, z_ct)
            z_base_tel_min = min(z_base_tel_min, z_bt)
            v_min_t = min(vs_t)
            if eh_corte and v_min_t <= 0.05 and max(vs_t) >= -0.05:
                telhados_em_corte_segs.extend(segs_t)
            else:
                itens_vista.append(
                    {
                        "kind": "telhado_vista",
                        "v": max(0.06, v_min_t),
                        "segs": segs_t,
                    }
                )

    # 7. MOTOR DE REMOÇÃO ORTOGONAL DE LINHAS OCULTAS (PROFUNDIDADE + TRACEJADO SELETIVO)
    itens_vista.sort(key=lambda it: it["v"])

    planos_prof = []
    tol_plano_v = 0.025  # 2,5 cm: separa com precisão até paredes finas de 10 cm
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
                vis_par = _emitir_poligono_com_oclusao(
                    uniao_plano, occ_ativo, "paredes_vista", "paredes_vista", camadas_tracejadas, segmentos, True
                )
                if vis_par is not None:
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
            _emitir_poligono_com_oclusao(
                it["poly"], occ_ativo, "paredes_vista", "pilares", camadas_tracejadas, segmentos, ocultar_ocultas
            )

        for it in grupo:
            if it["kind"] != "viga":
                continue
            _emitir_poligono_com_oclusao(
                it["poly"], occ_ativo, "vigas_corte", "vigas", camadas_tracejadas, segmentos, ocultar_ocultas
            )

        for it in grupo:
            if it["kind"] != "objeto":
                continue
            cam_o = it["camada"] if it["camada"] in CORES_PLOTLY_CAMADA else "paredes_vista"
            _emitir_poligono_com_oclusao(
                it["poly"], occ_ativo, cam_o, it["chave_oculta"], camadas_tracejadas, segmentos, ocultar_ocultas
            )

        for it in grupo:
            if it["kind"] != "linha_movel":
                continue
            _emitir_segmentos_com_oclusao(
                [it["seg"]], occ_ativo, it.get("chave_oculta", "moveis"), camadas_tracejadas, segmentos, ocultar_ocultas
            )

        for it in grupo:
            if it["kind"] != "esquadria":
                continue
            e_min, e_max, z_ref, z_inf, z_sup, eh_porta, sol, alt, esq = it["data"]
            poly_ab = it["poly_ab"]
            vis_ab = poly_ab.difference(occ_ativo) if (ocultar_ocultas and occ_ativo is not None) else poly_ab
            frac_vis = vis_ab.area / max(poly_ab.area, 1e-6)
            segs_esq = _desenhar_esquadria_vista_segs(e_min, e_max, z_ref, z_inf, z_sup, eh_porta, sol, esq=esq)

            if ocultar_ocultas and frac_vis < 0.15:
                if "esquadrias_vista" in camadas_tracejadas:
                    _emitir_segmentos_com_oclusao(
                        segs_esq, occ_ativo, "esquadrias_vista", camadas_tracejadas, segmentos, True
                    )
                continue

            _emitir_segmentos_com_oclusao(
                segs_esq, occ_ativo, "esquadrias_vista", camadas_tracejadas, segmentos, ocultar_ocultas
            )
            u_vis_lista.extend([e_min, e_max])

            if (not ocultar_ocultas) or frac_vis >= 0.30:
                u_lbl = 0.5 * (vis_ab.bounds[0] + vis_ab.bounds[2]) if not vis_ab.is_empty else 0.5 * (e_min + e_max)
                z_lbl = z_sup + 0.06
                if (not ocultar_ocultas) or occ_ativo is None or not occ_ativo.contains(Point(u_lbl, z_lbl)):
                    textos.append(
                        {
                            "camada": "textos",
                            "u": u_lbl,
                            "z": z_lbl,
                            "texto": f"{esq['id']} ({esq['largura']:.2f}x{alt:.2f})",
                            "h": 0.065,
                        }
                    )
                    esquadrias_em_vista.append((e_min, e_max, z_ref, z_inf, z_sup, eh_porta, esq))

        for it in grupo:
            if it["kind"] != "forro_vista":
                continue
            vis_f = _emitir_poligono_com_oclusao(
                it["poly"], occ_ativo, "gesso_corte", "gesso", camadas_tracejadas, segmentos, ocultar_ocultas
            )
            if vis_f is not None and not vis_f.is_empty:
                ps_f = list(_extrair_poligonos_sh(vis_f))
                if ps_f:
                    maior_f = max(ps_f, key=lambda p: p.bounds[2] - p.bounds[0])
                    larg_vis = maior_f.bounds[2] - maior_f.bounds[0]
                    if larg_vis >= 0.80:
                        amb_f = it["amb"]
                        u_lbl_f = 0.5 * (maior_f.bounds[0] + maior_f.bounds[2])
                        z_lbl_f = it["z_g0"] - 0.14
                        rot_f = (
                            f"{amb_f['nome']} (PD={amb_f['altura_gesso']:.2f}m)"
                            if it["tem_gesso"]
                            else f"{amb_f['nome']} (PD={max(0.10, z_laje_sup - it['z_p']):.2f}m - sem gesso)"
                        )
                        if (not ocultar_ocultas) or occ_ativo is None or not occ_ativo.contains(Point(u_lbl_f, z_lbl_f)):
                            if _label_colide(u_lbl_f, z_lbl_f, rot_f, labels_amb_usados):
                                z_lbl_f -= 0.22
                            if not _label_colide(u_lbl_f, z_lbl_f, rot_f, labels_amb_usados):
                                textos.append({"camada": "textos", "u": u_lbl_f, "z": z_lbl_f, "texto": rot_f, "h": 0.085})
                                labels_amb_usados.append((u_lbl_f, z_lbl_f, max(0.35, 0.5 * len(rot_f) * 0.085 * 0.62)))
                                trechos_ambientes.append(
                                    (maior_f.bounds[0], maior_f.bounds[2], it["z_p"], it["z_g0"], it["z_g1"], it["tem_gesso"], amb_f["nome"])
                                )

        for it in grupo:
            if it["kind"] != "telhado_vista":
                continue
            _emitir_segmentos_com_oclusao(
                it["segs"], occ_ativo, "telhado", camadas_tracejadas, segmentos, ocultar_ocultas
            )

        for it in grupo:
            if it["kind"] != "eletrica":
                continue
            ue, zc, z_ref, el, p_el = it["ue"], it["zc"], it["z_ref"], it["el"], it["poly_el"]
            vis_el = p_el.difference(occ_ativo) if (ocultar_ocultas and occ_ativo is not None) else p_el
            frac_el = vis_el.area / max(p_el.area, 1e-6)
            eh_vis_el = (not ocultar_ocultas) or (frac_el >= 0.50)

            segs_el, txts_el = _desenhar_caixa_eletrica_2d(
                ue, zc, el.get("caixa", "4x2"), el.get("funcao", "Tomada Simples"), float(el.get("altura_m", 0.30))
            )
            if eh_vis_el:
                segmentos.extend(segs_el)
                textos.extend(txts_el)
                if cotar_eletrica and eh_vista_interna:
                    u_cota_el = ue + 0.14
                    if all(abs(u_cota_el - u_ex) > 0.22 for u_ex in pos_cotas_usadas):
                        add_cota_v(u_cota_el, ue, z_ref, zc, "")
                        pos_cotas_usadas.append(u_cota_el)
            elif "eletrica" in camadas_tracejadas:
                for seg_e in segs_el:
                    seg_e["tracejado"] = True
                    segmentos.append(seg_e)

        if ocultar_ocultas:
            opacos_plano = [
                it["poly"]
                for it in grupo
                if (
                    it["kind"] in ("parede", "esquadria", "pilar", "viga")
                    or (it["kind"] == "objeto" and it.get("opaco", True))
                    or (it["kind"] == "forro_vista" and it.get("tem_gesso", True))
                )
                and it.get("poly") is not None
                and not it["poly"].is_empty
            ]
            if opacos_plano:
                try:
                    bloco_op = unary_union(opacos_plano)
                    occluder = bloco_op if occluder is None else unary_union([occluder, bloco_op])
                except Exception:
                    pass

    if telhados_em_corte_segs:
        segmentos.extend(telhados_em_corte_segs)

    # 8. Lajes inferior e superior
    if eh_fachada and u_vis_lista:
        u_edif_min, u_edif_max = min(u_vis_lista), max(u_vis_lista)
    else:
        u_edif_min, u_edif_max = 0.0, L_plano

    segmentos.extend(_retangulo_linhas(u_edif_min, z_piso_base - esp_piso, u_edif_max, z_piso_base, "lajes_corte"))
    segmentos.extend(_retangulo_linhas(u_edif_min, z_laje_sup, u_edif_max, z_topo_laje, "lajes_corte"))
    if not eh_fachada:
        add_hachura(u_edif_min, z_piso_base - esp_piso, u_edif_max, z_piso_base, "concreto")
        add_hachura(u_edif_min, z_laje_sup, u_edif_max, z_topo_laje, "concreto")
    else:
        segmentos.append({"camada": "simbolos", "pts": [(u_edif_min - 0.50, z_piso_base), (u_edif_max + 0.50, z_piso_base)]})

    # 10. Cotas verticais automáticas (apenas para elementos e ambientes realmente visíveis)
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
        if not eh_fachada:
            add_cota_v(u_cad1, u_edif_max, z_laje_sup, z_topo_laje, "")
        if tem_g_ref:
            add_cota_v(u_cad2, u_edif_max, z_piso_base, z_laje_sup, "P-LAJE")
    else:
        if not eh_fachada:
            add_cota_v(u_cad1, u_edif_max, z_piso_base - esp_piso, z_piso_base, "")
        add_cota_v(u_cad1, u_edif_max, z_piso_base, z_laje_sup, "PD")
        if not eh_fachada:
            add_cota_v(u_cad1, u_edif_max, z_laje_sup, z_topo_laje, "")

    if not eh_vista_interna and (z_cumeeira_max - z_base_tel_min) >= 0.05:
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
            (cx, maxy, cx, miny, 1.0, 0.0, (maxx - cx) + 0.35, "E"),   # VISTA 1 -> Direita (Leste: esq=Norte, dir=Sul)
            (maxx, cy, minx, cy, 0.0, -1.0, (cy - miny) + 0.35, "S"),  # VISTA 2 -> Baixo (Sul: esq=Leste, dir=Oeste)
            (cx, miny, cx, maxy, -1.0, 0.0, (cx - minx) + 0.35, "W"),  # VISTA 3 -> Esquerda (Oeste: esq=Sul, dir=Norte)
            (minx, cy, maxx, cy, 0.0, 1.0, (maxy - cy) + 0.35, "N"),   # VISTA 4 -> Cima (Norte: esq=Oeste, dir=Leste)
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

    movs_ativos = [
        mmov.normalizar_movel_dict(dict(m), idx=i)
        for i, m in enumerate(dados.get("moveis", []), start=1)
        if m.get("ativo", True)
    ]
    if movs_ativos:
        mx_p, my_p, fx_p, fy_p = [], [], [], []
        lm_x, lm_y, lm_txt, lm_hov = [], [], [], []
        for m in movs_ativos:
            poly_m, (pf0, pf1) = mmov.poligono_planta_movel(m)
            mx_p.extend([pt[0] for pt in poly_m] + [None])
            my_p.extend([pt[1] for pt in poly_m] + [None])
            fx_p.extend([pf0[0], pf1[0], None])
            fy_p.extend([pf0[1], pf1[1], None])
            lm_x.append(m["cx"])
            lm_y.append(m["cy"])
            lm_txt.append(m["id"])
            lm_hov.append(f"{m['id']} - {m['nome']} ({m['largura']:.2f}x{m['profundidade']:.2f}x{m['altura']:.2f}m)")
        fig.add_trace(
            go.Scatter(
                x=mx_p,
                y=my_p,
                mode="lines",
                fill="toself",
                fillcolor="rgba(16, 185, 129, 0.22)",
                line=dict(color="#10b981", width=1.8),
                name="Móveis / Marcenaria",
                hoverinfo="skip",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=fx_p,
                y=fy_p,
                mode="lines",
                line=dict(color="#fde047", width=2.0),
                showlegend=False,
                hoverinfo="skip",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=lm_x,
                y=lm_y,
                mode="text",
                text=lm_txt,
                hovertext=lm_hov,
                hoverinfo="text",
                textfont=dict(color="#6ee7b7", size=9.5),
                showlegend=False,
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
    Mapa 2D em planta dos telhados exibindo a posição exata da cumeeira (X, Y),
    divisões reais das águas (espigões) e setas com a % de inclinação e cota Z de cada ponta.
    """
    fig = go.Figure()
    cfg_uso = cfg_global or {}
    z_topo_laje = float(cfg_uso.get("nivel_laje_sup", 2.90)) + float(cfg_uso.get("espessura_laje_sup", 0.12))

    wx, wy = [], []
    for w in dados.get("paredes", []):
        wx.extend([w["x1"], w["x2"], None])
        wy.extend([w["y1"], w["y2"], None])
    if wx:
        fig.add_trace(
            go.Scatter(
                x=wx, y=wy, mode="lines",
                line=dict(color="rgba(226, 232, 240, 0.38)", width=1.4),
                name="Paredes", hoverinfo="skip",
            )
        )

    cores_telha = {
        "Telha Colonial": ("rgba(217, 119, 6, 0.25)", "#f59e0b"),
        "Telha Metálica Trapezoidal": ("rgba(56, 189, 248, 0.22)", "#38bdf8"),
        "Telha Sanduíche": ("rgba(167, 139, 250, 0.24)", "#a78bfa"),
    }

    annotations = []
    cx_tx, cy_tx, txt_lbl = [], [], []
    cum_pts_x, cum_pts_y, cum_pts_txt = [], [], []

    for tel in dados.get("telhados", []):
        ativo = bool(tel.get("ativo", tel.get("ativa", True)))
        analise = calcular_analise_telhado(tel, z_topo_laje=z_topo_laje)
        t_norm = analise["tel"]
        poly_ef = analise["poly_ef"]
        coords_ext = list(poly_ef.exterior.coords)
        px = [c[0] for c in coords_ext]
        py = [c[1] for c in coords_ext]

        fill_c, borda_c = (
            cores_telha.get(t_norm.get("tipo_telha", ""), ("rgba(244, 114, 182, 0.24)", "#f472b6"))
            if ativo
            else ("rgba(100,116,139,0.10)", "#64748b")
        )

        detalhes_hover = "<br>".join(
            f"• {a['lado']}: i={a['inclinacao_pct']:.2f}% | Ponta Z={a['z_ponta']:.4f}m | Lh={a['projecao_horiz_m']:.4f}m | Lreal={a['comprimento_real_m']:.4f}m"
            for a in analise["aguas"]
        )
        hover_tel = (
            f"<b>{t_norm['id']} — {t_norm['nome']}</b><br>"
            f"{t_norm['num_aguas']} | {t_norm['tipo_telha']}<br>"
            f"Base Z: +{analise['z_base']:.4f}m | Cumeeira Z: +{analise['z_cumeeira']:.4f}m (h={analise['h_cumeeira']:.4f}m)<br>"
            f"Cumeeira (X, Y): ({analise['rx']:.4f}, {analise['ry']:.4f})<br>"
            f"{detalhes_hover}"
        )

        fig.add_trace(
            go.Scatter(
                x=px, y=py, mode="lines", fill="toself",
                fillcolor=fill_c,
                line=dict(color=borda_c, width=2.4 if ativo else 1.2, dash="solid" if ativo else "dot"),
                name=f"{t_norm['id']} - {t_norm['nome']}",
                hovertext=hover_tel,
                hoverinfo="text",
            )
        )

        if not ativo or not analise["aguas"]:
            continue

        div_x, div_y = [], []
        for ag in analise["aguas"]:
            for p_sub in ag["polys_2d"]:
                cs = list(p_sub.exterior.coords)
                div_x.extend([c[0] for c in cs] + [None])
                div_y.extend([c[1] for c in cs] + [None])

                pt_r = p_sub.representative_point()
                bx0, by0, bx1, by1 = p_sub.bounds
                span_local = min(max(0.25, bx1 - bx0), max(0.25, by1 - by0))
                comp_seta = min(0.85, max(0.22, 0.35 * span_local))
                vx, vy = ag["vetor_queda"]
                ax = pt_r.x - vx * (0.45 * comp_seta)
                ay = pt_r.y - vy * (0.45 * comp_seta)
                bx = pt_r.x + vx * (0.55 * comp_seta)
                by = pt_r.y + vy * (0.55 * comp_seta)

                annotations.append(
                    dict(
                        x=bx, y=by, ax=ax, ay=ay,
                        xref="x", yref="y", axref="x", ayref="y",
                        showarrow=True, arrowhead=3, arrowsize=1.15, arrowwidth=2.0,
                        arrowcolor="#00e676",
                    )
                )
                cx_tx.append(pt_r.x)
                cy_tx.append(pt_r.y)
                txt_lbl.append(f"<b>{ag['codigo']}: {ag['inclinacao_pct']:.1f}%</b><br>Z={ag['z_ponta']:.4f}")

        if div_x:
            fig.add_trace(
                go.Scatter(
                    x=div_x, y=div_y, mode="lines",
                    line=dict(color="rgba(253, 224, 71, 0.65)", width=1.4, dash="dot"),
                    showlegend=False, hoverinfo="skip",
                )
            )

        lc = analise.get("linha_cumeeira", [])
        if len(lc) >= 2:
            fig.add_trace(
                go.Scatter(
                    x=[lc[0][0], lc[1][0]], y=[lc[0][1], lc[1][1]],
                    mode="lines",
                    line=dict(color="#fde047", width=3.0, dash="dash"),
                    showlegend=False, hoverinfo="skip",
                )
            )

        if t_norm["num_aguas"] in ("2 Águas", "4 Águas"):
            cum_pts_x.append(analise["rx"])
            cum_pts_y.append(analise["ry"])
            cum_pts_txt.append(
                f"<b>Cumeeira {t_norm['id']}</b><br>X={analise['rx']:.4f}m | Y={analise['ry']:.4f}m<br>Z={analise['z_cumeeira']:.4f}m"
            )

    if cum_pts_x:
        fig.add_trace(
            go.Scatter(
                x=cum_pts_x, y=cum_pts_y, mode="markers",
                marker=dict(size=9, color="#fde047", symbol="diamond", line=dict(color="#0f172a", width=1.2)),
                name="Posição da Cumeeira (X, Y)",
                hovertext=cum_pts_txt, hoverinfo="text",
            )
        )

    if cx_tx:
        fig.add_trace(
            go.Scatter(
                x=cx_tx, y=cy_tx, mode="text", text=txt_lbl,
                textfont=dict(color="#ffffff", size=9.5),
                showlegend=False, hoverinfo="skip",
            )
        )

    fig.update_layout(
        title=dict(text="<b>Planta de Cobertura — Cumeeira (X, Y) em Amarelo e Inclinações por Água</b>", x=0.5, font=dict(size=13)),
        annotations=annotations,
        plot_bgcolor="#263238",
        paper_bgcolor="#1e272e",
        font=dict(color="#eceff1"),
        xaxis=dict(scaleanchor="y", scaleratio=1, gridcolor="#37474f", title="X (m)"),
        yaxis=dict(gridcolor="#37474f", title="Y (m)"),
        margin=dict(l=10, r=10, t=40, b=10),
        height=460,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, x=0),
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

    por_camada_sol = {}
    por_camada_dash = {}
    for seg in vista.get("segmentos", []):
        cam = seg["camada"]
        alvo = por_camada_dash if seg.get("tracejado") else por_camada_sol
        alvo.setdefault(cam, ([], []))
        xs, ys = alvo[cam]
        for u, z in seg["pts"]:
            xs.append(u)
            ys.append(z)
        xs.append(None)
        ys.append(None)

    for cam, (xs, ys) in por_camada_sol.items():
        cor = CORES_PLOTLY_CAMADA.get(cam, "#ffffff")
        if not fundo_escuro and cor == "#ffffff":
            cor = "#111111"
        esp = 2.6 if "corte" in cam else 1.5
        fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", line=dict(color=cor, width=esp), name=cam.upper()))

    for cam, (xs, ys) in por_camada_dash.items():
        cor = CORES_PLOTLY_CAMADA.get(cam, "#cbd5e1")
        if not fundo_escuro and cor == "#ffffff":
            cor = "#333333"
        fig.add_trace(
            go.Scatter(
                x=xs,
                y=ys,
                mode="lines",
                line=dict(color=cor, width=1.1, dash="dash"),
                name=f"{cam.upper()} (OCULTO)",
            )
        )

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
    """Mapa 2D dos polígonos dos ambientes com destaque e prévia ao vivo da linha divisória manual."""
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
    if "DASHED" not in doc.linetypes:
        try:
            doc.linetypes.add("DASHED", pattern=[0.20, 0.12, -0.08], description="Tracejado _ _ _")
        except Exception:
            pass
    tem_dashed = "DASHED" in doc.linetypes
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
                attribs_seg = {"layer": layer_dxf}
                if seg.get("tracejado") and tem_dashed:
                    attribs_seg["linetype"] = "DASHED"
                msp.add_lwpolyline(pts, dxfattribs=attribs_seg)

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
    """
    Prepara cabeçalhos e linhas limpas no padrão de projeto executivo:
    - Portas: sem soleira, sem peitoril, sem vergas, sem Layer CAD e sem X/Y.
    - Janelas: sem soleira, sem vergas, sem Layer CAD e sem X/Y.
    """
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
            en = mesq.normalizar_esquadria_campos(dict(e))
            larg = round(float(en.get("largura", 0.0)), 2)
            alt = round(float(en.get("altura", 0.0)), 2)
            peit = 0.0 if eh_porta else round(float(en.get("peitoril", 0.0)), 2)
            tip = en["tipologia"]
            mat = en["material"]
            band_ok = en["bandeira_fixa"]
            alt_b = round(float(en["altura_bandeira"]), 2)
            desc = mesq.gerar_descricao_executiva(en)
            chave = (larg, alt, peit, tip, mat, band_ok, alt_b, desc)
            grupos.setdefault(chave, []).append(en)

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
            larg, alt, peit, _, _, _, _, desc = chave
            cods = ", ".join(str(x.get("id", "")) for x in itens)
            ambs_unicos = list(dict.fromkeys((str(x.get("ambiente", "")).strip() or "-") for x in itens))
            ambs_txt = ", ".join(ambs_unicos)
            if eh_porta:
                row = [cods, str(len(itens)), ambs_txt, f"{larg:.2f}", f"{alt:.2f}"]
            else:
                row = [cods, str(len(itens)), ambs_txt, f"{larg:.2f}", f"{alt:.2f}", f"{peit:.2f}"]
            if incluir_obs:
                row.append(desc)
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
        en = mesq.normalizar_esquadria_campos(dict(e))
        amb = str(en.get("ambiente", "")).strip() or "-"
        larg = float(en.get("largura", 0.0))
        alt = float(en.get("altura", 0.0))
        if eh_porta:
            row = [str(en.get("id", "")), amb, f"{larg:.2f}", f"{alt:.2f}"]
        else:
            peit = float(en.get("peitoril", 0.0))
            row = [str(en.get("id", "")), amb, f"{larg:.2f}", f"{alt:.2f}", f"{peit:.2f}"]
        if incluir_obs:
            row.append(mesq.gerar_descricao_executiva(en))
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
    """Desenha uma tabela arquitetônica executiva em DXF e retorna sua largura total."""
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
        "MATERIAL / OBS.": 5.60,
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
    incluir_detalhes: bool = True,
    colunas_detalhes: int = 3,
    escala_detalhes: float = 1.0,
) -> bytes:
    """
    Gera arquivo DXF com o Quadro de Portas, Quadro de Janelas ou ambos lado a lado,
    e opcionalmente a prancha de elevações vetoriais cotadas em escala 1:1 (via motor_esquadrias.py).
    """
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
    esqs_detalhe = []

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
        esqs_detalhe.extend([e for e in esquadrias if e.get("ativa", True) and e.get("tipo") == "Porta"])

    if tipo_quadro in ("Janela", "ambos"):
        cols_j, rows_j, tot_j = montar_dados_quadro_esquadrias(
            esquadrias, "Janela", agrupar_iguais=agrupar_iguais, incluir_obs=incluir_obs
        )
        larg_j = _desenhar_quadro_dxf(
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
        x_cursor += larg_j + gap
        esqs_detalhe.extend([e for e in esquadrias if e.get("ativa", True) and e.get("tipo") == "Janela"])

    if incluir_detalhes and esqs_detalhe:
        titulo_det = (
            "DETALHAMENTO DE PORTAS"
            if tipo_quadro == "Porta"
            else ("DETALHAMENTO DE JANELAS" if tipo_quadro == "Janela" else "DETALHAMENTO DE ESQUADRIAS (PORTAS E JANELAS)")
        )
        mesq.desenhar_prancha_detalhes_esquadrias_dxf(
            doc,
            msp,
            esqs_detalhe,
            x0=x_cursor,
            y0=0.0,
            titulo_prancha=titulo_det,
            agrupar_iguais=agrupar_iguais,
            colunas=max(1, int(colunas_detalhes)),
            escala=float(escala_detalhes),
        )

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")
