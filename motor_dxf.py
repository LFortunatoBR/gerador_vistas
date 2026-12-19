import io
import math
import os
import tempfile
import unicodedata
from collections import Counter

import ezdxf
import ezdxf.path
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import polygonize, unary_union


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

    return {
        "layers": layers_ordenados,
        "contagem_layers": dict(contagem_layers),
        "blocos": dict(blocos),
        "sugestoes": {
            "paredes": _sugerir(
                ["ALVENARIA", "PAREDE", "MURO", "WALL", "ARQ"],
                ["ESQUADRIA", "PORTA", "JANELA", "COTA", "TEXT", "PISO", "FORRO", "TELHA", "PROJ", "MOBIL", "VEGET"],
            ),
            "esquadrias": _sugerir(["ESQUADRIA", "PORTA", "JANELA", "DOOR", "WIND"], ["COTA", "TEXT"]),
            "pilares": _sugerir(["PILAR", "COLUN", "ESTR P"], ["COTA", "TEXT"]),
            "vigas": _sugerir(["VIGA", "BEAM", "ESTR V"], ["COTA", "TEXT"]),
            "eletrica": _sugerir(["ELE", "TOMAD", "INTERR", "PONTO", "CAIXA", "LUZ"], ["COTA", "TEXT", "DIM", "LEGENDA"]),
            "textos": _sugerir(["TEXT", "AMB", "NOME", "TIT"], ["COTA"]),
        },
    }


def extrair_segmentos_entidade_dxf(ent, escala: float = 1.0, modo: str = "parede") -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """
    Extrai segmentos 2D reais das entidades do AutoCAD preservando cantos, batentes e faces exatas.
    Suporta LINE, LWPOLYLINE, POLYLINE, MLINE, ARC, CIRCLE, ELLIPSE, SPLINE e INSERT.
    """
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
            pontos = [(float(p[0]) * escala, float(p[1]) * escala) for p in ent.get_points(format="xy")]
            if len(pontos) >= 2:
                for i in range(len(pontos) - 1):
                    if dist_2d(pontos[i], pontos[i + 1]) > 1e-4:
                        segs.append((pontos[i], pontos[i + 1]))
                if getattr(ent, "closed", False) and len(pontos) > 2:
                    if dist_2d(pontos[-1], pontos[0]) > 1e-4:
                        segs.append((pontos[-1], pontos[0]))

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
    """
    Retorna True se as 2 faces da alvenaria atravessarem continuamente o terço central
    do trecho (pa, pb), evitando criar vão falso sobre parede cega onde a folha da porta encosta.
    """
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
            if dist_perp <= 0.22:
                s1 = (w1[0] - pa[0]) * ux + (w1[1] - pa[1]) * uy
                s2 = (w2[0] - pa[0]) * ux + (w2[1] - pa[1]) * uy
                s_min, s_max = min(s1, s2), max(s1, s2)
                if s_min <= comp * 0.25 and s_max >= comp * 0.75:
                    linhas_paralelas_no_meio += 1

    return linhas_paralelas_no_meio >= 2


def centralizar_segmento_na_espessura_da_parede(p1_in, p2_in, paredes_segs: list, exigir_abertura: bool = False):
    """
    Mantém o comprimento e a orientação exatos da esquadria e centraliza na espessura real
    da parede hospedeira usando os batentes transversais (bonecas) e paredes colineares.
    """
    vx, vy = p2_in[0] - p1_in[0], p2_in[1] - p1_in[1]
    comp = math.hypot(vx, vy)
    if comp < 0.38 or comp > 4.20 or not paredes_segs:
        return None, None, comp, (0.0, 0.075), 0.15, False

    ux, uy = vx / comp, vy / comp
    nx, ny = -uy, ux

    if exigir_abertura and verificar_parede_continua_no_trecho(p1_in, p2_in, paredes_segs):
        return None, None, comp, (0.0, 0.075), 0.15, False

    deslocamentos_n = []
    espessuras = []
    tem_apoio_esq = False
    tem_apoio_dir = False

    for w1, w2 in paredes_segs:
        w_len = dist_2d(w1, w2)
        if w_len < 0.06:
            continue
        wux, wuy = (w2[0] - w1[0]) / w_len, (w2[1] - w1[1]) / w_len
        alinhamento = abs(ux * wux + uy * wuy)

        # Batente perpendicular (boneca de 8cm a 32cm) nas extremidades
        if alinhamento <= 0.25 and 0.08 <= w_len <= 0.34:
            bmx, bmy = (w1[0] + w2[0]) / 2.0, (w1[1] + w2[1]) / 2.0
            if math.hypot(bmx - p1_in[0], bmy - p1_in[1]) <= 0.26:
                tem_apoio_esq = True
                deslocamentos_n.append((bmx - p1_in[0]) * nx + (bmy - p1_in[1]) * ny)
                espessuras.append(w_len)
            if math.hypot(bmx - p2_in[0], bmy - p2_in[1]) <= 0.26:
                tem_apoio_dir = True
                deslocamentos_n.append((bmx - p2_in[0]) * nx + (bmy - p2_in[1]) * ny)
                espessuras.append(w_len)

        # Parede colinear chegando até as extremidades
        elif alinhamento >= 0.88:
            dist_n = (w1[0] - p1_in[0]) * nx + (w1[1] - p1_in[1]) * ny
            if abs(dist_n) <= 0.26:
                s1 = (w1[0] - p1_in[0]) * ux + (w1[1] - p1_in[1]) * uy
                s2 = (w2[0] - p1_in[0]) * ux + (w2[1] - p1_in[1]) * uy
                s_min, s_max = min(s1, s2), max(s1, s2)
                if s_max >= -0.18 and s_min <= 0.18:
                    tem_apoio_esq = True
                    deslocamentos_n.append(dist_n)
                if s_min <= comp + 0.18 and s_max >= comp - 0.18:
                    tem_apoio_dir = True
                    deslocamentos_n.append(dist_n)

    if not (tem_apoio_esq and tem_apoio_dir):
        return None, None, comp, (0.0, 0.075), 0.15, False

    if deslocamentos_n:
        d_medio = (min(deslocamentos_n) + max(deslocamentos_n)) / 2.0
        if abs(d_medio) > 0.20:
            d_medio = 0.0
    else:
        d_medio = 0.0

    esp_uso = sum(espessuras) / len(espessuras) if espessuras else 0.15
    esp_uso = round(max(0.10, min(0.30, esp_uso)), 3)
    p1_c = (round(p1_in[0] + d_medio * nx, 4), round(p1_in[1] + d_medio * ny, 4))
    p2_c = (round(p2_in[0] + d_medio * nx, 4), round(p2_in[1] + d_medio * ny, 4))
    offset_norm = (round(nx * (esp_uso / 2.0), 4), round(ny * (esp_uso / 2.0), 4))
    return p1_c, p2_c, round(comp, 3), offset_norm, esp_uso, True


def extrair_vao_porta_por_arco_dxf(arc_ent, escala: float, paredes_segs: list, segs_folhas_porta: list):
    """
    A partir de um arco de giro de porta (~90°), identifica qual raio é o vão real na parede
    e descarta o raio correspondente à folha aberta.
    """
    try:
        cx = float(arc_ent.dxf.center.x) * escala
        cy = float(arc_ent.dxf.center.y) * escala
        r = float(arc_ent.dxf.radius) * escala
        if not (0.48 <= r <= 1.45):
            return None
        ang1 = float(arc_ent.dxf.start_angle)
        ang2 = float(arc_ent.dxf.end_angle)
        span = (ang2 - ang1) % 360.0
        if not (55.0 <= span <= 115.0):
            return None

        e1 = (cx + r * math.cos(math.radians(ang1)), cy + r * math.sin(math.radians(ang1)))
        e2 = (cx + r * math.cos(math.radians(ang2)), cy + r * math.sin(math.radians(ang2)))
        candidatos = [((cx, cy), e1), ((cx, cy), e2)]

        melhor_cand = None
        melhor_score = -999.0

        for p_ini, p_fim in candidatos:
            vx, vy = p_fim[0] - p_ini[0], p_fim[1] - p_ini[1]
            comp_c = math.hypot(vx, vy)
            ux, uy = vx / comp_c, vy / comp_c
            mx, my = (p_ini[0] + p_fim[0]) / 2.0, (p_ini[1] + p_fim[1]) / 2.0

            tem_folha_em_cima = False
            for f1, f2 in segs_folhas_porta:
                f_len = dist_2d(f1, f2)
                if 0.45 <= f_len <= 1.45:
                    fux, fuy = (f2[0] - f1[0]) / f_len, (f2[1] - f1[1]) / f_len
                    if abs(ux * fux + uy * fuy) >= 0.90:
                        if distancia_ponto_segmento_2d(mx, my, f1[0], f1[1], f2[0], f2[1]) <= 0.14:
                            tem_folha_em_cima = True
                            break

            p1_c, p2_c, larg_c, off_c, esp_c, ok_w = centralizar_segmento_na_espessura_da_parede(
                p_ini, p_fim, paredes_segs, exigir_abertura=True
            )
            if not ok_w:
                continue

            score = 100.0 - (80.0 if tem_folha_em_cima else 0.0)
            if score > melhor_score:
                melhor_score = score
                melhor_cand = (p1_c, p2_c, larg_c, off_c, esp_c)

        return melhor_cand
    except Exception:
        return None


def calcular_extensao_verga_na_parede(p1_vao, p2_vao, paredes_segs: list, max_ext: float = 0.30, offset_padrao=(0.0, 0.075)):
    """
    Calcula o avanço real da Verga e Contraverga para cada lado do vão (máx. 30 cm por lado),
    parando exatamente na quina quando a parede contínua terminar antes dos 30 cm.
    """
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


def _extrair_esquadrias_fiel(
    msp,
    layers_esquadrias: list[str],
    paredes_segs: list,
    escala: float,
    soleira_padrao: float = 0.02,
    alt_porta_padrao: float = 2.10,
    peitoril_padrao: float = 1.00,
    alt_janela_padrao: float = 1.20,
    alt_verga_padrao: float = 0.10,
    ext_verga_padrao: float = 0.30,
) -> list[dict]:
    if not layers_esquadrias or not paredes_segs:
        return []

    arcos_portas_dxf = []
    segs_folhas_porta = []
    candidatos_janela = []
    candidatos_porta_sem_arco = []

    for le in layers_esquadrias:
        le_u = normalizar_texto(le)
        eh_layer_porta = any(k in le_u for k in ["PORTA", "MADEIRA", "DOOR"]) and not any(k in le_u for k in ["JANELA", "JAN", "WIND"])
        eh_layer_janela = any(k in le_u for k in ["JANELA", "JAN", "WIND"])

        for ent in msp.query(f'*[layer=="{le}"]'):
            dxft = ent.dxftype()
            if dxft == "INSERT":
                nome_b = str(ent.dxf.name)
                nome_b_u = normalizar_texto(nome_b)
                arcos_bloco = []
                segs_bloco = []
                try:
                    for ve in ent.virtual_entities():
                        if ve.dxftype() == "ARC":
                            arcos_bloco.append(ve)
                        else:
                            segs_bloco.extend(extrair_segmentos_entidade_dxf(ve, escala=escala, modo="esquadria"))
                except Exception:
                    pass

                eh_p_bloco = bool(arcos_bloco) or eh_layer_porta or any(k in nome_b_u for k in ["PORTA", "PT", "MADEIRA", "GIRO", "DOOR"])
                if eh_layer_janela or "JANELA" in nome_b_u or "WIND" in nome_b_u:
                    eh_p_bloco = False

                if eh_p_bloco:
                    segs_folhas_porta.extend(segs_bloco)
                    if arcos_bloco:
                        for arc_v in arcos_bloco:
                            arcos_portas_dxf.append((arc_v, nome_b, le))
                    elif segs_bloco:
                        maior_seg = max(segs_bloco, key=lambda s: dist_2d(s[0], s[1]))
                        candidatos_porta_sem_arco.append((maior_seg[0], maior_seg[1], nome_b, le))
                else:
                    if segs_bloco:
                        maior_seg = max(segs_bloco, key=lambda s: dist_2d(s[0], s[1]))
                        candidatos_janela.append((maior_seg[0], maior_seg[1], nome_b, le))

            elif dxft == "ARC":
                arcos_portas_dxf.append((ent, f"Porta ({le})", le))

            elif dxft == "MLINE" and not eh_layer_porta:
                for s1, s2 in extrair_segmentos_entidade_dxf(ent, escala=escala, modo="esquadria"):
                    candidatos_janela.append((s1, s2, f"Janela MLine ({le})", le))

            elif dxft in ("LINE", "LWPOLYLINE", "POLYLINE"):
                segs_e = extrair_segmentos_entidade_dxf(ent, escala=escala, modo="esquadria")
                if eh_layer_porta:
                    segs_folhas_porta.extend(segs_e)
                    for s1, s2 in segs_e:
                        candidatos_porta_sem_arco.append((s1, s2, f"Porta ({le})", le))
                else:
                    for s1, s2 in segs_e:
                        candidatos_janela.append((s1, s2, f"Janela ({le})", le))

    # Busca arcos de giro de porta desenhados em outra layer (ex.: arco cinza tocando folha da porta)
    if segs_folhas_porta:
        set_le = set(layers_esquadrias)
        for arc_geral in msp.query("ARC"):
            if arc_geral.dxf.layer not in set_le:
                r_g = float(arc_geral.dxf.radius) * escala
                if 0.48 <= r_g <= 1.45:
                    c_gx = float(arc_geral.dxf.center.x) * escala
                    c_gy = float(arc_geral.dxf.center.y) * escala
                    if any(
                        min(math.hypot(c_gx - f1[0], c_gy - f1[1]), math.hypot(c_gx - f2[0], c_gy - f2[1])) <= 0.22
                        for f1, f2 in segs_folhas_porta
                    ):
                        arcos_portas_dxf.append((arc_geral, "Porta", layers_esquadrias[0]))

    vaos_registrados = []
    esquadrias = []
    cnt_p, cnt_j = 0, 0

    def vao_ja_existe(p1_n, p2_n) -> bool:
        mx_n, my_n = (p1_n[0] + p2_n[0]) / 2.0, (p1_n[1] + p2_n[1]) / 2.0
        for v_p1, v_p2 in vaos_registrados:
            vmx, vmy = (v_p1[0] + v_p2[0]) / 2.0, (v_p1[1] + v_p2[1]) / 2.0
            if math.hypot(mx_n - vmx, my_n - vmy) <= 0.42:
                return True
            if distancia_ponto_segmento_2d(mx_n, my_n, v_p1[0], v_p1[1], v_p2[0], v_p2[1]) <= 0.24:
                return True
        return False

    def _adicionar_esquadria(subtipo: str, p1_v, p2_v, larg_r: float, off_n, esp_w: float, nome_b: str, ly_b: str):
        nonlocal cnt_p, cnt_j
        vaos_registrados.append((p1_v, p2_v))
        p1_ext, p2_ext, av_e, av_d, off_cor = calcular_extensao_verga_na_parede(
            p1_v, p2_v, paredes_segs, max_ext=ext_verga_padrao, offset_padrao=off_n
        )
        cx_f = round((p1_v[0] + p2_v[0]) / 2.0, 4)
        cy_f = round((p1_v[1] + p2_v[1]) / 2.0, 4)

        if subtipo == "Porta":
            cnt_p += 1
            eid = f"P{cnt_p:02d}"
            peit = 0.0
            alt = alt_porta_padrao
            sol = soleira_padrao
        else:
            cnt_j += 1
            eid = f"J{cnt_j:02d}"
            eh_basc = any(k in normalizar_texto(nome_b) for k in ["BASC", "BANH", "WC", "ALTA"])
            peit = 1.60 if eh_basc else peitoril_padrao
            alt = 0.60 if eh_basc else alt_janela_padrao
            sol = 0.0

        esquadrias.append(
            {
                "id": eid,
                "tipo": subtipo,  # "Porta" ou "Janela"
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
                "peitoril": round(peit, 3),
                "altura": round(alt, 3),
                "soleira": round(sol, 3),
                "alt_verga": round(alt_verga_padrao, 3),
                "ext_verga": round(ext_verga_padrao, 3),
                "cx": cx_f,
                "cy": cy_f,
            }
        )

    # 1. Portas detectadas pelos arcos de giro (precisão máxima)
    for arc_e, nome_p, ly_p in arcos_portas_dxf:
        res_p = extrair_vao_porta_por_arco_dxf(arc_e, escala, paredes_segs, segs_folhas_porta)
        if res_p is not None:
            p1_v, p2_v, larg_r, off_n, esp_w = res_p
            if not vao_ja_existe(p1_v, p2_v):
                _adicionar_esquadria("Porta", p1_v, p2_v, larg_r, off_n, esp_w, nome_p, ly_p)

    # 2. Portas sem arco (ex.: portas de correr ou vãos em layer exclusiva de porta)
    candidatos_porta_sem_arco.sort(key=lambda item: dist_2d(item[0], item[1]), reverse=True)
    for s1, s2, nome_p, ly_p in candidatos_porta_sem_arco:
        comp_p = dist_2d(s1, s2)
        if not (0.55 <= comp_p <= 3.20):
            continue
        p1_v, p2_v, larg_r, off_n, esp_w, ok_w = centralizar_segmento_na_espessura_da_parede(
            s1, s2, paredes_segs, exigir_abertura=True
        )
        if ok_w and not vao_ja_existe(p1_v, p2_v):
            _adicionar_esquadria("Porta", p1_v, p2_v, larg_r, off_n, esp_w, nome_p, ly_p)

    # 3. Janelas (priorizando os segmentos principais mais longos)
    candidatos_janela.sort(key=lambda item: dist_2d(item[0], item[1]), reverse=True)
    for s1, s2, nome_j, ly_j in candidatos_janela:
        comp_j = dist_2d(s1, s2)
        if not (0.40 <= comp_j <= 3.80):
            continue
        p1_v, p2_v, larg_r, off_n, esp_w, ok_w = centralizar_segmento_na_espessura_da_parede(
            s1, s2, paredes_segs, exigir_abertura=False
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


def _detectar_ambientes(paredes_segs: list, esquadrias: list[dict], textos: list[dict]) -> list[dict]:
    """
    Fecha temporariamente os vãos das esquadrias com as faces das paredes para poligonizar
    cada cômodo real e descarta os polígonos finos do interior da própria alvenaria.
    """
    if not paredes_segs:
        return []

    linhas = []
    for p1, p2 in paredes_segs:
        L = dist_2d(p1, p2)
        if L < 0.04:
            continue
        ux, uy = (p2[0] - p1[0]) / L, (p2[1] - p1[1]) / L
        # Pequeno prolongamento de 2 cm para garantir fechamento de vértices no CAD
        linhas.append(LineString([(p1[0] - ux * 0.02, p1[1] - uy * 0.02), (p2[0] + ux * 0.02, p2[1] + uy * 0.02)]))

    # Fecha os vãos nas duas faces da parede para fechar os polígonos dos ambientes
    for esq in esquadrias:
        p1, p2 = esq["p1_vao"], esq["p2_vao"]
        ox, oy = esq["offset_norm"]
        for sgn in (1.0, -1.0):
            linhas.append(LineString([(p1[0] + ox * sgn, p1[1] + oy * sgn), (p2[0] + ox * sgn, p2[1] + oy * sgn)]))

    noded = unary_union(linhas)
    polys = list(polygonize(noded))

    ambientes = []
    idx = 0
    for p in polys:
        area = p.area
        perim = p.length
        if perim < 1e-4 or not (0.9 <= area <= 220.0):
            continue
        # Filtra polígonos estreitos que são o miolo da alvenaria (15 cm -> 2*A/P <= 0.16)
        largura_media = (2.0 * area) / perim
        if largura_media < 0.35:
            continue

        idx += 1
        nome = f"Ambiente {idx:02d}"
        candidatos = [t["texto"] for t in textos if p.contains(Point(t["x"], t["y"]))]
        if candidatos:
            filtrados = [c for c in candidatos if "VISTA" not in c.upper() and "PD" not in c.upper()]
            nome = (filtrados[0] if filtrados else candidatos[0])[:32]

        eh_molhada = any(k in normalizar_texto(nome) for k in ["BANH", "LAV", "WC", "COZ", "AREA", "SERV", "VARAND", "SACAD"])
        eh_banh = any(k in normalizar_texto(nome) for k in ["BANH", "WC", "LAVABO"])
        minx, miny, maxx, maxy = p.bounds
        coords = [(round(c[0], 4), round(c[1], 4)) for c in list(p.exterior.coords)]

        ambientes.append(
            {
                "id": f"AMB_{idx:02d}",
                "nome": nome,
                "area": round(area, 2),
                "cx": round(p.centroid.x, 4),
                "cy": round(p.centroid.y, 4),
                "bounds": [round(minx, 4), round(miny, 4), round(maxx, 4), round(maxy, 4)],
                "poligono": coords,
                "nivel_piso": -0.02 if eh_molhada else 0.00,
                "altura_gesso": 2.55 if eh_molhada else 2.70,
                "espessura_gesso": 0.015,
                "peitoril_janela": 1.60 if eh_banh else 1.00,
                "altura_janela": 0.60 if eh_banh else 1.20,
                "altura_porta": 2.10,
                "altura_soleira": 0.02,
            }
        )

    if not ambientes:
        xs = [p[0] for s in paredes_segs for p in s]
        ys = [p[1] for s in paredes_segs for p in s]
        minx, maxx, miny, maxy = min(xs), max(xs), min(ys), max(ys)
        ambientes.append(
            {
                "id": "AMB_01",
                "nome": "Planta Geral",
                "area": round((maxx - minx) * (maxy - miny), 2),
                "cx": round(0.5 * (minx + maxx), 4),
                "cy": round(0.5 * (miny + maxy), 4),
                "bounds": [round(minx, 4), round(miny, 4), round(maxx, 4), round(maxy, 4)],
                "poligono": [(minx, miny), (maxx, miny), (maxx, maxy), (minx, maxy), (minx, miny)],
                "nivel_piso": 0.00,
                "altura_gesso": 2.70,
                "espessura_gesso": 0.015,
                "peitoril_janela": 1.00,
                "altura_janela": 1.20,
                "altura_porta": 2.10,
                "altura_soleira": 0.02,
            }
        )

    return ambientes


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
    soleira_padrao: float = 0.02,
    alt_porta_padrao: float = 2.10,
    peitoril_padrao: float = 1.00,
    alt_janela_padrao: float = 1.20,
    alt_verga_padrao: float = 0.10,
    ext_verga_padrao: float = 0.30,
    viga_larg_padrao: float = 0.15,
    viga_alt_padrao: float = 0.40,
    viga_fundo_padrao: float = 2.40,
) -> dict:
    doc = _ler_doc_dxf(dxf_bytes)
    msp = doc.modelspace()

    # 1. Faces reais das paredes (exatamente como no AutoCAD e no app_bim_master.py)
    paredes_segs = []
    for la in mapa_layers.get("paredes", []):
        for ent in msp.query(f'*[layer=="{la}"]'):
            for p1, p2 in extrair_segmentos_entidade_dxf(ent, escala=escala, modo="parede"):
                if dist_2d(p1, p2) >= 0.04:
                    paredes_segs.append((p1, p2))

    # Remove segmentos duplicados idênticos
    vistos = set()
    paredes_limpas = []
    for p1, p2 in paredes_segs:
        a = (round(p1[0], 3), round(p1[1], 3))
        b = (round(p2[0], 3), round(p2[1], 3))
        chave = (a, b) if a <= b else (b, a)
        if chave not in vistos:
            vistos.add(chave)
            paredes_limpas.append((p1, p2))

    # 2. Esquadrias reais com detecção de arcos de porta, janelas e extensão real das vergas (+30cm)
    esquadrias = _extrair_esquadrias_fiel(
        msp,
        mapa_layers.get("esquadrias", []),
        paredes_limpas,
        escala=escala,
        soleira_padrao=soleira_padrao,
        alt_porta_padrao=alt_porta_padrao,
        peitoril_padrao=peitoril_padrao,
        alt_janela_padrao=alt_janela_padrao,
        alt_verga_padrao=alt_verga_padrao,
        ext_verga_padrao=ext_verga_padrao,
    )

    # 3. Textos e Ambientes
    textos = _extrair_textos(msp, mapa_layers.get("textos", []), escala)
    ambientes = _detectar_ambientes(paredes_limpas, esquadrias, textos)

    # Associa cada esquadria ao ambiente mais próximo (sem sobrescrever padrões exceto banheiros)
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
        "eletrica": eletrica,
        "pilares": pilares,
        "vigas": vigas,
        "bounds_gerais": [round(min(xs), 4), round(min(ys), 4), round(max(xs), 4), round(max(ys), 4)],
    }


def gerar_dxf_exemplo() -> bytes:
    """Planta baixa DXF padrão AutoCAD (faces de alvenaria com aberturas reais + arcos de porta + janelas)."""
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    for layer, cor in [
        ("ARQ_PAREDES", 7),
        ("ARQ_ESQUADRIAS", 5),
        ("ESTR_PILARES", 8),
        ("ESTR_VIGAS", 30),
        ("ELE_PONTOS", 1),
        ("ARQ_TEXTOS", 3),
    ]:
        doc.layers.add(layer, color=cor)

    # Retângulo fechado de trecho de parede (faces externas + batentes nas extremidades)
    def trecho_parede(x1, y1, x2, y2, esp=0.15):
        dx, dy = x2 - x1, y2 - y1
        L = math.hypot(dx, dy)
        nx, ny = -dy / L * (esp / 2.0), dx / L * (esp / 2.0)
        pts = [
            (x1 - nx, y1 - ny),
            (x2 - nx, y2 - ny),
            (x2 + nx, y2 + ny),
            (x1 + nx, y1 + ny),
        ]
        msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "ARQ_PAREDES"})

    # Parede inferior (y=0) com janela 1.2..2.8 e porta 5.5..6.4
    trecho_parede(0.0, 0.0, 1.2, 0.0)
    trecho_parede(2.8, 0.0, 5.5, 0.0)
    trecho_parede(6.4, 0.0, 8.0, 0.0)

    # Parede direita (x=8.0) com janela 2.0..3.8
    trecho_parede(8.0, 0.0, 8.0, 2.0)
    trecho_parede(8.0, 3.8, 8.0, 6.5)

    # Parede superior (y=6.5) com janela banh 1.2..2.2 e janela cozinha 5.2..6.8
    trecho_parede(0.0, 6.5, 1.2, 6.5)
    trecho_parede(2.2, 6.5, 5.2, 6.5)
    trecho_parede(6.8, 6.5, 8.0, 6.5)

    # Parede esquerda (x=0.0) contínua
    trecho_parede(0.0, 0.0, 0.0, 6.5)

    # Divisória vertical (x=4.2) com porta do quarto 1.2..2.0
    trecho_parede(4.2, 0.0, 4.2, 1.2)
    trecho_parede(4.2, 2.0, 4.2, 6.5)

    # Divisória horizontal (y=3.6) com porta do banheiro 2.2..2.9
    trecho_parede(0.0, 3.6, 2.2, 3.6)
    trecho_parede(2.9, 3.6, 4.2, 3.6)

    # Portas com arco de 90° + folha aberta (exatamente como no AutoCAD)
    def add_porta(cx, cy, r, ang1, ang2, folha_ang):
        msp.add_arc((cx, cy), radius=r, start_angle=ang1, end_angle=ang2, dxfattribs={"layer": "ARQ_ESQUADRIAS"})
        fx = cx + r * math.cos(math.radians(folha_ang))
        fy = cy + r * math.sin(math.radians(folha_ang))
        msp.add_line((cx, cy), (fx, fy), dxfattribs={"layer": "ARQ_ESQUADRIAS"})

    add_porta(5.5, 0.0, 0.90, 0, 90, 90)     # Porta Entrada (5.5 -> 6.4)
    add_porta(4.2, 1.2, 0.80, 90, 180, 180)  # Porta Quarto (1.2 -> 2.0)
    add_porta(2.2, 3.6, 0.70, 0, 90, 90)     # Porta Banheiro (2.2 -> 2.9)

    # Janelas (linhas duplas no vão)
    for (x1, y1, x2, y2) in [
        (1.2, 0.0, 2.8, 0.0),
        (8.0, 2.0, 8.0, 3.8),
        (1.2, 6.5, 2.2, 6.5),
        (5.2, 6.5, 6.8, 6.5),
    ]:
        msp.add_line((x1, y1), (x2, y2), dxfattribs={"layer": "ARQ_ESQUADRIAS"})

    # Pilares 20x20
    for px, py in [(0.0, 0.0), (4.2, 0.0), (8.0, 0.0), (0.0, 3.6), (4.2, 3.6), (0.0, 6.5), (4.2, 6.5), (8.0, 6.5)]:
        msp.add_lwpolyline(
            [(px - 0.10, py - 0.10), (px + 0.10, py - 0.10), (px + 0.10, py + 0.10), (px - 0.10, py + 0.10)],
            close=True,
            dxfattribs={"layer": "ESTR_PILARES"},
        )

    # Vigas
    msp.add_line((0.0, 3.6), (8.0, 3.6), dxfattribs={"layer": "ESTR_VIGAS"})
    msp.add_line((4.2, 0.0), (4.2, 6.5), dxfattribs={"layer": "ESTR_VIGAS"})

    # Blocos elétricos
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
