import io
import math
import os
import tempfile
from collections import Counter

import ezdxf
import numpy as np
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import polygonize, unary_union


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

    for ent in msp:
        layer = ent.dxf.layer if ent.dxf.hasattr("layer") else "0"
        contagem_layers[layer] += 1
        if ent.dxftype() == "INSERT":
            blocos[ent.dxf.name] += 1

    layers_ordenados = sorted(contagem_layers.keys())

    def _sugerir(chaves: list[str]) -> list[str]:
        return [l for l in layers_ordenados if any(k in l.upper() for k in chaves)]

    return {
        "layers": layers_ordenados,
        "contagem_layers": dict(contagem_layers),
        "blocos": dict(blocos),
        "sugestoes": {
            "paredes": _sugerir(["PARED", "ALVEN", "WALL", "ARQ_PAR"]),
            "portas": _sugerir(["PORTA", "DOOR", "ESQ_P"]),
            "janelas": _sugerir(["JANEL", "WIND", "ESQ_J", "ESQUAD"]),
            "pilares": _sugerir(["PILAR", "COLUN", "ESTR_P"]),
            "vigas": _sugerir(["VIGA", "BEAM", "ESTR_V"]),
            "eletrica": _sugerir(["ELE", "TOMAD", "INTERR", "PONTO", "CAIXA"]),
            "textos": _sugerir(["TEXT", "AMB", "NOME", "ARQ_TXT", "TIT"]),
        },
    }


def _entidade_para_segmentos(ent, escala: float) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    segs = []
    tipo = ent.dxftype()

    if tipo == "LINE":
        p1 = (ent.dxf.start.x * escala, ent.dxf.start.y * escala)
        p2 = (ent.dxf.end.x * escala, ent.dxf.end.y * escala)
        if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) > 1e-4:
            segs.append((p1, p2))

    elif tipo == "LWPOLYLINE":
        pts = [(p[0] * escala, p[1] * escala) for p in ent.get_points()]
        if len(pts) >= 2:
            for i in range(len(pts) - 1):
                if math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) > 1e-4:
                    segs.append((pts[i], pts[i + 1]))
            if ent.closed and len(pts) > 2:
                if math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) > 1e-4:
                    segs.append((pts[-1], pts[0]))

    elif tipo == "POLYLINE":
        pts = [(v.dxf.location.x * escala, v.dxf.location.y * escala) for v in ent.vertices]
        if len(pts) >= 2:
            for i in range(len(pts) - 1):
                if math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) > 1e-4:
                    segs.append((pts[i], pts[i + 1]))
            if ent.is_closed and len(pts) > 2:
                segs.append((pts[-1], pts[0]))

    elif tipo == "MLINE":
        try:
            for sub in ent.virtual_entities():
                segs.extend(_entidade_para_segmentos(sub, escala))
        except Exception:
            pass

    elif tipo == "INSERT":
        try:
            for sub in ent.virtual_entities():
                if sub.dxftype() in ("LINE", "LWPOLYLINE", "POLYLINE"):
                    segs.extend(_entidade_para_segmentos(sub, escala))
        except Exception:
            pass

    return segs


def _segmento_para_angulo_norm(p1, p2):
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    L = math.hypot(dx, dy)
    if L < 1e-6:
        return 0.0, (1.0, 0.0), 0.0
    ux, uy = dx / L, dy / L
    if ux < -1e-6 or (abs(ux) <= 1e-6 and uy < 0):
        ux, uy = -ux, -uy
    ang = math.atan2(uy, ux)
    return ang, (ux, uy), L


def _parear_paredes_duplas(
    segmentos: list[tuple[tuple[float, float], tuple[float, float]]],
    espessura_padrao: float = 0.15,
    esp_min: float = 0.06,
    esp_max: float = 0.38,
) -> list[dict]:
    """
    Reconhece paredes desenhadas em linha dupla no AutoCAD e converte em eixo único
    (centro + espessura exata), minimizando vértices. Segmentos isolados recebem espessura padrão.
    """
    info = []
    for idx, (p1, p2) in enumerate(segmentos):
        ang, (ux, uy), L = _segmento_para_angulo_norm(p1, p2)
        if L < 0.08:
            continue
        nx, ny = -uy, ux
        t1 = p1[0] * ux + p1[1] * uy
        t2 = p2[0] * ux + p2[1] * uy
        tmin, tmax = (t1, t2) if t1 <= t2 else (t2, t1)
        offset = p1[0] * nx + p1[1] * ny
        info.append(
            {
                "idx": idx,
                "p1": p1,
                "p2": p2,
                "ang": ang,
                "u": (ux, uy),
                "n": (nx, ny),
                "tmin": tmin,
                "tmax": tmax,
                "offset": offset,
                "L": L,
            }
        )

    usados = set()
    paredes_raw = []

    info.sort(key=lambda s: s["L"], reverse=True)

    for i in range(len(info)):
        if i in usados:
            continue
        s1 = info[i]
        melhor_j = None
        melhor_score = -1.0

        for j in range(i + 1, len(info)):
            if j in usados:
                continue
            s2 = info[j]
            dang = abs(s1["ang"] - s2["ang"])
            dang = min(dang, abs(math.pi - dang))
            if dang > math.radians(3.5):
                continue

            dist = abs(s1["offset"] - s2["offset"])
            if not (esp_min <= dist <= esp_max):
                continue

            ov_min = max(s1["tmin"], s2["tmin"])
            ov_max = min(s1["tmax"], s2["tmax"])
            overlap = ov_max - ov_min
            if overlap < 0.15:
                continue

            score = overlap - dist * 0.5
            if score > melhor_score:
                melhor_score = score
                melhor_j = j

        if melhor_j is not None:
            s2 = info[melhor_j]
            usados.add(i)
            usados.add(melhor_j)
            ux, uy = s1["u"]
            nx, ny = s1["n"]
            off_med = 0.5 * (s1["offset"] + s2["offset"])
            esp = abs(s1["offset"] - s2["offset"])
            tmin = min(s1["tmin"], s2["tmin"])
            tmax = max(s1["tmax"], s2["tmax"])
            # Mantém somente o trecho sobreposto + fechamento de cantos até metade da espessura
            p1 = (ux * tmin + nx * off_med, uy * tmin + ny * off_med)
            p2 = (ux * tmax + nx * off_med, uy * tmax + ny * off_med)
            paredes_raw.append(
                {
                    "p1": p1,
                    "p2": p2,
                    "espessura": round(esp, 3),
                }
            )

    # Segmentos longos não pareados (planta desenhada em eixo simples ou contorno isolado)
    for i, s1 in enumerate(info):
        if i in usados:
            continue
        if s1["L"] >= 0.35:
            paredes_raw.append(
                {
                    "p1": s1["p1"],
                    "p2": s1["p2"],
                    "espessura": round(espessura_padrao, 3),
                }
            )

    # Fundir paredes colineares contíguas para reduzir vértices ao mínimo
    paredes_fundidas = _fundir_paredes_colineares(paredes_raw)
    resultado = []
    for k, w in enumerate(paredes_fundidas, start=1):
        p1, p2 = w["p1"], w["p2"]
        L = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        if L < 0.10:
            continue
        resultado.append(
            {
                "id": f"W{k:03d}",
                "x1": round(p1[0], 4),
                "y1": round(p1[1], 4),
                "x2": round(p2[0], 4),
                "y2": round(p2[1], 4),
                "comprimento": round(L, 4),
                "espessura": w["espessura"],
                "ambientes": [],
            }
        )
    return resultado


def _fundir_paredes_colineares(paredes: list[dict], tol_dist: float = 0.04, tol_gap: float = 0.08) -> list[dict]:
    if not paredes:
        return []
    grupos = []
    for w in paredes:
        ang, (ux, uy), _ = _segmento_para_angulo_norm(w["p1"], w["p2"])
        nx, ny = -uy, ux
        t1 = w["p1"][0] * ux + w["p1"][1] * uy
        t2 = w["p2"][0] * ux + w["p2"][1] * uy
        tmin, tmax = (t1, t2) if t1 <= t2 else (t2, t1)
        off = w["p1"][0] * nx + w["p1"][1] * ny

        inserido = False
        for g in grupos:
            dang = abs(ang - g["ang"])
            dang = min(dang, abs(math.pi - dang))
            if dang < math.radians(2.0) and abs(off - g["off"]) < tol_dist and abs(w["espessura"] - g["esp"]) < 0.05:
                g["intervalos"].append((tmin, tmax))
                inserido = True
                break
        if not inserido:
            grupos.append(
                {
                    "ang": ang,
                    "u": (ux, uy),
                    "n": (nx, ny),
                    "off": off,
                    "esp": w["espessura"],
                    "intervalos": [(tmin, tmax)],
                }
            )

    out = []
    for g in grupos:
        ints = sorted(g["intervalos"])
        merged = [ints[0]]
        for a, b in ints[1:]:
            la, lb = merged[-1]
            if a <= lb + tol_gap:
                merged[-1] = (la, max(lb, b))
            else:
                merged.append((a, b))
        ux, uy = g["u"]
        nx, ny = g["n"]
        off = g["off"]
        for a, b in merged:
            p1 = (ux * a + nx * off, uy * a + ny * off)
            p2 = (ux * b + nx * off, uy * b + ny * off)
            out.append({"p1": p1, "p2": p2, "espessura": g["esp"]})
    return out


def _extrair_esquadrias(msp, layers_portas: list[str], layers_janelas: list[str], paredes: list[dict], escala: float) -> list[dict]:
    def _coletar_geoms(layers_alvo: list[str]):
        geoms = []
        if not layers_alvo:
            return geoms
        set_layers = set(layers_alvo)
        for ent in msp:
            if ent.dxf.layer not in set_layers:
                continue
            tipo = ent.dxftype()
            if tipo in ("LINE", "LWPOLYLINE", "POLYLINE", "MLINE", "INSERT"):
                for p1, p2 in _entidade_para_segmentos(ent, escala):
                    geoms.append(LineString([p1, p2]))
            elif tipo == "ARC":
                cx, cy = ent.dxf.center.x * escala, ent.dxf.center.y * escala
                r = ent.dxf.radius * escala
                if 0.4 <= r <= 2.5:
                    geoms.append(Point(cx, cy).buffer(r * 0.15))
        return geoms

    esquadrias = []
    contador = {"porta": 0, "janela": 0}

    for tipo_esq, layers in [("porta", layers_portas), ("janela", layers_janelas)]:
        geoms = _coletar_geoms(layers)
        if not geoms:
            continue
        uniao = unary_union([g.buffer(0.06) for g in geoms])
        clusters = list(uniao.geoms) if hasattr(uniao, "geoms") else [uniao]

        for poly in clusters:
            minx, miny, maxx, maxy = poly.bounds
            cx, cy = poly.centroid.x, poly.centroid.y
            melhor_w = None
            melhor_dist = 0.55
            melhor_proj = None

            for w in paredes:
                linha = LineString([(w["x1"], w["y1"]), (w["x2"], w["y2"])])
                d = linha.distance(poly)
                if d < melhor_dist:
                    # Projeta vértices do cluster na reta da parede
                    dx, dy = w["x2"] - w["x1"], w["y2"] - w["y1"]
                    L = w["comprimento"]
                    ux, uy = dx / L, dy / L
                    cantos = [(minx, miny), (maxx, miny), (maxx, maxy), (minx, maxy)]
                    us = [(px - w["x1"]) * ux + (py - w["y1"]) * uy for px, py in cantos]
                    u0 = max(0.02, min(us))
                    u1 = min(L - 0.02, max(us))
                    larg = u1 - u0
                    if larg >= 0.35:
                        melhor_dist = d
                        melhor_w = w
                        melhor_proj = (u0, u1, larg)

            if melhor_w and melhor_proj:
                u0, u1, larg = melhor_proj
                # Para portas com arco de abertura, evita superestimar além de 2.4m se o arco alargar
                if tipo_esq == "porta" and larg > 2.2:
                    larg = min(larg, 1.2)
                    u1 = min(melhor_w["comprimento"] - 0.02, u0 + larg)
                contador[tipo_esq] += 1
                prefixo = "P" if tipo_esq == "porta" else "J"
                dx, dy = melhor_w["x2"] - melhor_w["x1"], melhor_w["y2"] - melhor_w["y1"]
                L = melhor_w["comprimento"]
                ux, uy = dx / L, dy / L
                um = 0.5 * (u0 + u1)
                esquadrias.append(
                    {
                        "id": f"{prefixo}{contador[tipo_esq]:02d}",
                        "tipo": tipo_esq,
                        "wall_id": melhor_w["id"],
                        "u0": round(u0, 3),
                        "u1": round(u1, 3),
                        "largura": round(u1 - u0, 3),
                        "cx": round(melhor_w["x1"] + ux * um, 4),
                        "cy": round(melhor_w["y1"] + uy * um, 4),
                        "peitoril": 0.0 if tipo_esq == "porta" else 1.10,
                        "altura": 2.10 if tipo_esq == "porta" else 1.20,
                        "soleira": 0.02 if tipo_esq == "porta" else 0.0,
                        "ambiente": "",
                    }
                )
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
            x, y = ent.dxf.insert.x * escala, ent.dxf.insert.y * escala
        else:
            conteudo = ent.plain_text().strip().replace("\n", " ")
            x, y = ent.dxf.insert.x * escala, ent.dxf.insert.y * escala
        if conteudo and len(conteudo) <= 45:
            # Ignora textos puramente numéricos de cotas
            limpo = conteudo.replace(".", "").replace(",", "").replace("m²", "").replace(" ", "")
            if not limpo.isdigit():
                textos.append({"texto": conteudo, "x": x, "y": y})
    return textos


def _detectar_ambientes(paredes: list[dict], textos: list[dict]) -> list[dict]:
    if not paredes:
        return []
    linhas = []
    for w in paredes:
        # Pequena extensão nas pontas para garantir fechamento de cruzamentos em T/L
        dx, dy = w["x2"] - w["x1"], w["y2"] - w["y1"]
        L = w["comprimento"]
        ux, uy = dx / L, dy / L
        ext = max(w["espessura"], 0.18)
        linhas.append(
            LineString(
                [
                    (w["x1"] - ux * ext, w["y1"] - uy * ext),
                    (w["x2"] + ux * ext, w["y2"] + uy * ext),
                ]
            )
        )

    noded = unary_union(linhas)
    polys = list(polygonize(noded))

    ambientes = []
    idx = 0
    for p in polys:
        area = p.area
        if not (0.8 <= area <= 250.0):
            continue
        idx += 1
        nome = f"Ambiente {idx:02d}"
        candidatos = []
        for t in textos:
            if p.contains(Point(t["x"], t["y"])):
                candidatos.append(t["texto"])
        if candidatos:
            # Prioriza textos sem "PD=" ou "VISTA"
            filtrados = [c for c in candidatos if "VISTA" not in c.upper() and "PD" not in c.upper()]
            nome = (filtrados[0] if filtrados else candidatos[0])[:32]

        eh_molhada = any(k in nome.upper() for k in ["BANH", "LAV", "WC", "COZ", "AREA", "SERV", "VARAND", "SACAD"])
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
                "peitoril_janela": 1.60 if "BANH" in nome.upper() or "WC" in nome.upper() else 1.10,
                "altura_janela": 0.60 if "BANH" in nome.upper() or "WC" in nome.upper() else 1.20,
                "altura_porta": 2.10,
                "altura_soleira": 0.02,
            }
        )

    # Caso a planta não forme polígonos fechados, cria um ambiente envolvente geral
    if not ambientes:
        xs = [w["x1"] for w in paredes] + [w["x2"] for w in paredes]
        ys = [w["y1"] for w in paredes] + [w["y2"] for w in paredes]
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
                "peitoril_janela": 1.10,
                "altura_janela": 1.20,
                "altura_porta": 2.10,
                "altura_soleira": 0.02,
            }
        )
    return ambientes


def _classificar_bloco_eletrico(nome_bloco: str) -> tuple[str, str, float]:
    up = nome_bloco.upper()
    caixa = "4x4" if "4X4" in up or "DUPL" in up and "4" in up or "QUAD" in up else "4x2"
    if "INT" in up and "TOM" in up:
        funcao = "Interruptor + Tomada"
        altura = 1.10
    elif "INT" in up:
        funcao = "Interruptor Duplo" if ("2" in up or "DUP" in up) else "Interruptor Simples"
        altura = 1.10
    elif "ALT" in up or "AR" in up or "CHUV" in up or "TV" in up:
        funcao = "Tomada Simples"
        altura = 2.00
    elif "MED" in up or "BANC" in up:
        funcao = "Tomada Dupla" if ("2" in up or "DUP" in up) else "Tomada Simples"
        altura = 1.10
    elif "3" in up or "TRIP" in up:
        funcao = "Tomada Tripla"
        altura = 0.30
    elif "2" in up or "DUP" in up:
        funcao = "Tomada Dupla"
        altura = 0.30
    else:
        funcao = "Tomada Simples"
        altura = 0.30
    return caixa, funcao, altura


def _extrair_eletrica(msp, layers_ele: list[str], paredes: list[dict], ambientes: list[dict], escala: float) -> list[dict]:
    if not layers_ele:
        return []
    set_layers = set(layers_ele)
    pontos = []
    idx = 0

    amb_polys = [(a["nome"], Polygon(a["poligono"])) for a in ambientes if len(a["poligono"]) >= 4]

    for ent in msp:
        if ent.dxf.layer not in set_layers:
            continue
        tipo = ent.dxftype()
        if tipo == "INSERT":
            x = ent.dxf.insert.x * escala
            y = ent.dxf.insert.y * escala
            nome_bloco = ent.dxf.name
        elif tipo == "CIRCLE":
            x = ent.dxf.center.x * escala
            y = ent.dxf.center.y * escala
            nome_bloco = f"PONTO_{ent.dxf.layer}"
        else:
            continue

        idx += 1
        caixa, funcao, altura = _classificar_bloco_eletrico(nome_bloco)

        # Associa à parede mais próxima e ao ambiente
        melhor_w = None
        melhor_d = 0.65
        u_proj = 0.0
        lado = 1
        for w in paredes:
            linha = LineString([(w["x1"], w["y1"]), (w["x2"], w["y2"])])
            d = linha.distance(Point(x, y))
            if d < melhor_d:
                melhor_d = d
                melhor_w = w
                dx, dy = w["x2"] - w["x1"], w["y2"] - w["y1"]
                L = w["comprimento"]
                ux, uy = dx / L, dy / L
                nx, ny = -uy, ux
                u_proj = max(0.05, min(L - 0.05, (x - w["x1"]) * ux + (y - w["y1"]) * uy))
                lado = 1 if ((x - w["x1"]) * nx + (y - w["y1"]) * ny) >= 0 else -1

        amb_nome = ""
        pt = Point(x, y)
        for anome, apoly in amb_polys:
            if apoly.buffer(0.18).contains(pt):
                amb_nome = anome
                break

        pontos.append(
            {
                "id": f"EL{idx:02d}",
                "bloco_dxf": nome_bloco,
                "x": round(x, 4),
                "y": round(y, 4),
                "wall_id": melhor_w["id"] if melhor_w else "",
                "u_parede": round(u_proj, 3),
                "lado": lado,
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
                [(p[0] * escala, p[1] * escala) for p in ent.get_points()]
                if tipo == "LWPOLYLINE"
                else [(v.dxf.location.x * escala, v.dxf.location.y * escala) for v in ent.vertices]
            )
            if len(pts) >= 3:
                geoms.append(Polygon(pts).buffer(0))
        elif tipo == "LINE":
            p1 = (ent.dxf.start.x * escala, ent.dxf.start.y * escala)
            p2 = (ent.dxf.end.x * escala, ent.dxf.end.y * escala)
            geoms.append(LineString([p1, p2]).buffer(0.02))
        elif tipo == "INSERT":
            cx, cy = ent.dxf.insert.x * escala, ent.dxf.insert.y * escala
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


def _extrair_vigas(msp, layers_vigas: list[str], escala: float, largura_padrao: float = 0.15, altura_padrao: float = 0.40, fundo_padrao: float = 2.40) -> list[dict]:
    if not layers_vigas:
        return []
    set_layers = set(layers_vigas)
    segs = []
    for ent in msp:
        if ent.dxf.layer not in set_layers:
            continue
        segs.extend(_entidade_para_segmentos(ent, escala))

    if not segs:
        return []
    eixos = _parear_paredes_duplas(segs, espessura_padrao=largura_padrao, esp_min=0.08, esp_max=0.45)
    vigas = []
    for i, v in enumerate(eixos, start=1):
        vigas.append(
            {
                "id": f"V{i:02d}",
                "x1": v["x1"],
                "y1": v["y1"],
                "x2": v["x2"],
                "y2": v["y2"],
                "largura": v["espessura"],
                "altura": altura_padrao,
                "altura_fundo_piso": fundo_padrao,
            }
        )
    return vigas


def processar_planta_dxf(
    dxf_bytes: bytes,
    mapa_layers: dict,
    escala: float = 1.0,
    espessura_parede_padrao: float = 0.15,
    viga_larg_padrao: float = 0.15,
    viga_alt_padrao: float = 0.40,
    viga_fundo_padrao: float = 2.40,
) -> dict:
    doc = _ler_doc_dxf(dxf_bytes)
    msp = doc.modelspace()

    segs_paredes = []
    set_par = set(mapa_layers.get("paredes", []))
    for ent in msp:
        if ent.dxf.layer in set_par:
            segs_paredes.extend(_entidade_para_segmentos(ent, escala))

    paredes = _parear_paredes_duplas(segs_paredes, espessura_padrao=espessura_parede_padrao)
    textos = _extrair_textos(msp, mapa_layers.get("textos", []), escala)
    ambientes = _detectar_ambientes(paredes, textos)
    esquadrias = _extrair_esquadrias(
        msp,
        mapa_layers.get("portas", []),
        mapa_layers.get("janelas", []),
        paredes,
        escala,
    )

    # Associa cada esquadria ao ambiente adjacente e herda parâmetros iniciais do ambiente
    amb_polys = [(a, Polygon(a["poligono"])) for a in ambientes if len(a["poligono"]) >= 4]
    for esq in esquadrias:
        pt = Point(esq["cx"], esq["cy"])
        for amb, poly in amb_polys:
            if poly.buffer(0.25).contains(pt):
                esq["ambiente"] = amb["nome"]
                if esq["tipo"] == "janela":
                    esq["peitoril"] = amb["peitoril_janela"]
                    esq["altura"] = amb["altura_janela"]
                else:
                    esq["altura"] = amb["altura_porta"]
                    esq["soleira"] = amb["altura_soleira"]
                break

    eletrica = _extrair_eletrica(msp, mapa_layers.get("eletrica", []), paredes, ambientes, escala)
    pilares = _extrair_pilares(msp, mapa_layers.get("pilares", []), escala)
    vigas = _extrair_vigas(
        msp,
        mapa_layers.get("vigas", []),
        escala,
        largura_padrao=viga_larg_padrao,
        altura_padrao=viga_alt_padrao,
        fundo_padrao=viga_fundo_padrao,
    )

    xs = [w["x1"] for w in paredes] + [w["x2"] for w in paredes] or [0.0, 10.0]
    ys = [w["y1"] for w in paredes] + [w["y2"] for w in paredes] or [0.0, 8.0]

    return {
        "paredes": paredes,
        "esquadrias": esquadrias,
        "ambientes": ambientes,
        "eletrica": eletrica,
        "pilares": pilares,
        "vigas": vigas,
        "bounds_gerais": [round(min(xs), 4), round(min(ys), 4), round(max(xs), 4), round(max(ys), 4)],
    }


def gerar_dxf_exemplo() -> bytes:
    """Gera uma planta baixa arquitetônica completa em DXF (em metros) para teste imediato."""
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    for layer, cor in [
        ("ARQ_PAREDES", 7),
        ("ARQ_PORTAS", 5),
        ("ARQ_JANELAS", 4),
        ("ESTR_PILARES", 8),
        ("ESTR_VIGAS", 30),
        ("ELE_PONTOS", 1),
        ("ARQ_TEXTOS", 3),
    ]:
        doc.layers.add(layer, color=cor)

    # Paredes em linha dupla (espessura 0.15 m) formando Sala/Cozinha, Quarto Suíte e Banheiro Suíte
    def parede_dupla(x1, y1, x2, y2, esp=0.15):
        dx, dy = x2 - x1, y2 - y1
        L = math.hypot(dx, dy)
        nx, ny = -dy / L * (esp / 2), dx / L * (esp / 2)
        msp.add_line((x1 + nx, y1 + ny), (x2 + nx, y2 + ny), dxfattribs={"layer": "ARQ_PAREDES"})
        msp.add_line((x1 - nx, y1 - ny), (x2 - nx, y2 - ny), dxfattribs={"layer": "ARQ_PAREDES"})

    # Perímetro externo (8.0m x 6.5m)
    parede_dupla(0.0, 0.0, 8.0, 0.0)
    parede_dupla(8.0, 0.0, 8.0, 6.5)
    parede_dupla(8.0, 6.5, 0.0, 6.5)
    parede_dupla(0.0, 6.5, 0.0, 0.0)
    # Divisórias internas
    parede_dupla(4.2, 0.0, 4.2, 6.5)      # Divide Sala/Cozinha (dir) e Suíte/Banh (esq)
    parede_dupla(0.0, 3.6, 4.2, 3.6)      # Divide Quarto Suíte (baixo) e Banh. Suíte (cima)

    # Portas
    msp.add_lwpolyline([(5.5, -0.05), (6.5, -0.05), (6.5, 0.05), (5.5, 0.05)], close=True, dxfattribs={"layer": "ARQ_PORTAS"})
    msp.add_lwpolyline([(4.15, 1.2), (4.25, 1.2), (4.25, 2.0), (4.15, 2.0)], close=True, dxfattribs={"layer": "ARQ_PORTAS"})
    msp.add_lwpolyline([(2.2, 3.55), (2.9, 3.55), (2.9, 3.65), (2.2, 3.65)], close=True, dxfattribs={"layer": "ARQ_PORTAS"})

    # Janelas
    msp.add_lwpolyline([(1.2, -0.05), (2.8, -0.05), (2.8, 0.05), (1.2, 0.05)], close=True, dxfattribs={"layer": "ARQ_JANELAS"})
    msp.add_lwpolyline([(1.2, 6.45), (2.4, 6.45), (2.4, 6.55), (1.2, 6.55)], close=True, dxfattribs={"layer": "ARQ_JANELAS"})
    msp.add_lwpolyline([(7.95, 2.0), (8.05, 2.0), (8.05, 3.8), (7.95, 3.8)], close=True, dxfattribs={"layer": "ARQ_JANELAS"})
    msp.add_lwpolyline([(5.2, 6.45), (6.8, 6.45), (6.8, 6.55), (5.2, 6.55)], close=True, dxfattribs={"layer": "ARQ_JANELAS"})

    # Pilares 20x20 nos cantos e encontros
    for px, py in [(0.0, 0.0), (4.2, 0.0), (8.0, 0.0), (0.0, 3.6), (4.2, 3.6), (0.0, 6.5), (4.2, 6.5), (8.0, 6.5)]:
        msp.add_lwpolyline(
            [(px - 0.10, py - 0.10), (px + 0.10, py - 0.10), (px + 0.10, py + 0.10), (px - 0.10, py + 0.10)],
            close=True,
            dxfattribs={"layer": "ESTR_PILARES"},
        )

    # Vigas
    msp.add_line((0.0, 3.6), (8.0, 3.6), dxfattribs={"layer": "ESTR_VIGAS"})
    msp.add_line((4.2, 0.0), (4.2, 6.5), dxfattribs={"layer": "ESTR_VIGAS"})

    # Blocos elétricos (4x2 e 4x4)
    for bname in ["TOM_BAIXA_4X2", "TOM_DUPLA_4X2", "INT_SIMPLES_4X2", "INT_TOM_4X4", "TOM_ALTA_CHUV_4X2"]:
        blk = doc.blocks.new(name=bname)
        blk.add_circle((0, 0), radius=0.06, dxfattribs={"layer": "ELE_PONTOS"})

    msp.add_blockref("INT_SIMPLES_4X2", (4.05, 2.25), dxfattribs={"layer": "ELE_PONTOS"})
    msp.add_blockref("TOM_BAIXA_4X2", (0.15, 1.80), dxfattribs={"layer": "ELE_PONTOS"})
    msp.add_blockref("TOM_DUPLA_4X2", (2.00, 3.45), dxfattribs={"layer": "ELE_PONTOS"})
    msp.add_blockref("INT_TOM_4X4", (4.35, 2.30), dxfattribs={"layer": "ELE_PONTOS"})
    msp.add_blockref("TOM_DUPLA_4X2", (7.85, 5.20), dxfattribs={"layer": "ELE_PONTOS"})
    msp.add_blockref("TOM_ALTA_CHUV_4X2", (0.15, 5.40), dxfattribs={"layer": "ELE_PONTOS"})
    msp.add_blockref("INT_TOM_4X4", (3.60, 4.80), dxfattribs={"layer": "ELE_PONTOS"})

    # Textos de ambientes
    msp.add_text("QUARTO SUITE", dxfattribs={"layer": "ARQ_TEXTOS", "height": 0.25}).set_placement((1.5, 1.8))
    msp.add_text("BANH. SUITE", dxfattribs={"layer": "ARQ_TEXTOS", "height": 0.25}).set_placement((1.5, 5.0))
    msp.add_text("SALA / COZINHA", dxfattribs={"layer": "ARQ_TEXTOS", "height": 0.25}).set_placement((5.6, 3.2))

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")