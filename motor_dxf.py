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
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import polygonize, split, unary_union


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


def _ler_doc_dxf(dxf_bytes: bytes):
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".dxf", delete=False) as tmp:
            tmp.write(dxf_bytes)
            tmp_path = tmp.name
        return ezdxf.readfile(tmp_path)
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
            "telhados": _sugerir(["TELH", "COBERT", "PLATIB", "BEIRAL", "ROOF"], ["COTA", "TEXT", "HACH"]),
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
            for ve in ent.virtual_entities():
                segs.extend(extrair_segmentos_entidade_dxf(ve, escala=escala, modo="parede"))
    except Exception:
        pass

    return segs


def verificar_parede_continua_no_trecho(pa, pb, paredes_segs: list) -> bool:
    vx, vy = pb[0] - pa[0], pb[1] - pa[1]
    comp = math.hypot(vx, vy)
    if comp < 0.20:
        return False
    ux, uy = vx / comp, vy / comp
    nx, ny = -uy, ux
    mx, my = (pa[0] + pb[0]) / 2.0, (pa[1] + pb[1]) / 2.0

    linhas_paralelas_no_meio = 0
    for w1, w2 in paredes_segs:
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
):
    vx, vy = p2_in[0] - p1_in[0], p2_in[1] - p1_in[1]
    comp = math.hypot(vx, vy)
    if comp < 0.38 or comp > 4.20 or not paredes_segs:
        return None, None, comp, (0.0, 0.075), 0.15, False, False

    ux, uy = vx / comp, vy / comp
    nx, ny = -uy, ux

    if exigir_abertura and verificar_parede_continua_no_trecho(p1_in, p2_in, paredes_segs):
        return None, None, comp, (0.0, 0.075), 0.15, False, False

    deslocamentos_n = []
    espessuras = []
    tem_apoio_esq = False
    tem_apoio_dir = False
    tem_batente_esq = False
    tem_batente_dir = False
    tem_colinear_esq = False
    tem_colinear_dir = False

    for w1, w2 in paredes_segs:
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


def extrair_vao_porta_por_arco_tuple(arco_info, paredes_segs: list, segs_folhas_porta: list):
    centro, r, e1, e2 = arco_info
    candidatos = [(centro, e1, e2), (centro, e2, e1)]
    melhor_cand = None
    melhor_score = -999.0

    for p_ini, p_fim, e_outro in candidatos:
        p1_c, p2_c, larg_c, off_c, esp_c, ok_w, tem_hosp = centralizar_segmento_na_espessura_da_parede(
            p_ini, p_fim, paredes_segs, exigir_abertura=True, exigir_hospedeira=False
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


def calcular_extensao_verga_na_parede(p1_vao, p2_vao, paredes_segs: list, max_ext: float = 0.30, offset_padrao=(0.0, 0.075)):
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

    avan_esq, avan_dir = 0.0, 0.0
    for w1, w2 in paredes_segs:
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
            nb = str(ent
