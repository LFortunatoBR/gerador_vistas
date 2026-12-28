"""
Motor de Reforma v2.1 — Planta de Demolir (Amarelo), Construir (Vermelho) e Manter (Cinza):
- Comparação geométrica colinear por ângulo entre Levantamento Existente × Projeto Proposto:
  * Paredes perpendiculares e encontros em T encostam com 0 cm de folga (sem buracos);
  * Limpeza automática de micro-cortes de face (<= 22 cm) onde uma parede nova entronca em uma parede mantida;
  * Micro-snap (<= 3 cm) das extremidades de paredes novas/demolidas às faces mantidas;
- Extração e comparação completa de Esquadrias (Portas e Janelas) a Manter, Demolir e Construir,
  desenhadas com batentes, folha + arco de giro 90° (ou correr) e janelas em 3 linhas no Plotly e no DXF;
- Cálculo de extensão linear, área de alvenaria, entulho empolado (+35%), caçambas (4 m³) e blocos cerâmicos.
"""

import io
import math
import os
import tempfile
import plotly.graph_objects as go


VERSAO_MOTOR_REFORMA = "v2.1 (Colinear + Esquadrias)"


def _extrair_linhas_segs_dxf(dxf_bytes: bytes, layers_alvo: list[str], escala: float = 1.0, mdxf_mod=None) -> list[dict]:
    """Extrai segmentos de paredes (inclusive dentro de blocos INSERT) das layers selecionadas."""
    if mdxf_mod is not None and hasattr(mdxf_mod, "_ler_doc_dxf") and hasattr(mdxf_mod, "extrair_segmentos_entidade_dxf"):
        try:
            doc = mdxf_mod._ler_doc_dxf(dxf_bytes)
            msp = doc.modelspace()
            por_layer = mdxf_mod._indexar_entidades_msp_por_layer(msp)
            segs_raw = []
            for la in (layers_alvo or []):
                for ent in por_layer.get(la, ()):
                    for p1, p2 in mdxf_mod.extrair_segmentos_entidade_dxf(ent, escala=escala, modo="parede"):
                        if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) >= 0.04:
                            segs_raw.append((p1, p2))
            vistos = set()
            out = []
            for p1, p2 in segs_raw:
                a = (round(p1[0], 3), round(p1[1], 3))
                b = (round(p2[0], 3), round(p2[1], 3))
                ch = (a, b) if a <= b else (b, a)
                if ch not in vistos:
                    vistos.add(ch)
                    out.append({
                        "x1": round(float(p1[0]), 4), "y1": round(float(p1[1]), 4),
                        "x2": round(float(p2[0]), 4), "y2": round(float(p2[1]), 4),
                    })
            return out
        except Exception:
            pass

    import ezdxf
    segs = []
    set_ly = {str(x).strip().upper() for x in (layers_alvo or [])}
    with tempfile.NamedTemporaryFile(suffix=".dxf", delete=False) as tf:
        tf.write(dxf_bytes)
        tmp = tf.name
    try:
        try:
            doc = ezdxf.readfile(tmp)
        except Exception:
            from ezdxf import recover
            doc, _ = recover.readfile(tmp)
        msp = doc.modelspace()
        for ent in msp:
            ly = str(getattr(ent.dxf, "layer", "") or "").strip().upper()
            if set_ly and ly not in set_ly:
                continue
            tp = ent.dxftype()
            if tp == "LINE":
                s, e = ent.dxf.start, ent.dxf.end
                segs.append({"x1": float(s.x) * escala, "y1": float(s.y) * escala, "x2": float(e.x) * escala, "y2": float(e.y) * escala})
            elif tp == "LWPOLYLINE":
                pts = [(float(p[0]) * escala, float(p[1]) * escala) for p in ent.get_points("xy")]
                if ent.closed and len(pts) >= 3:
                    pts.append(pts[0])
                for k in range(len(pts) - 1):
                    segs.append({"x1": pts[k][0], "y1": pts[k][1], "x2": pts[k + 1][0], "y2": pts[k + 1][1]})
    finally:
        try:
            os.remove(tmp)
        except Exception:
            pass
    return segs


def extrair_levantamento_existente_dxf(
    dxf_bytes: bytes,
    layers_paredes: list[str],
    layers_portas: list[str] | None = None,
    layers_janelas: list[str] | None = None,
    escala: float = 1.0,
    exigir_vao_aberto_janelas: bool = False,
    mdxf_mod=None,
) -> dict:
    """
    Extrai paredes E esquadrias (portas e janelas) do DXF de levantamento existente.
    Usa `exigir_vao_aberto_janelas=False` por padrão para capturar janelas mesmo quando há
    linhas de peitoril contínuas na planta de levantamento.
    """
    lp = list(layers_paredes or [])
    lpo = list(layers_portas or [])
    lja = list(layers_janelas or [])

    if mdxf_mod is not None and hasattr(mdxf_mod, "_ler_doc_dxf") and hasattr(mdxf_mod, "_extrair_esquadrias_separadas"):
        try:
            doc = mdxf_mod._ler_doc_dxf(dxf_bytes)
            msp = doc.modelspace()
            por_layer = mdxf_mod._indexar_entidades_msp_por_layer(msp)

            paredes_segs = []
            for la in lp:
                for ent in por_layer.get(la, ()):
                    for p1, p2 in mdxf_mod.extrair_segmentos_entidade_dxf(ent, escala=escala, modo="parede"):
                        if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) >= 0.04:
                            paredes_segs.append((p1, p2))

            vistos = set()
            paredes_limpas = []
            for p1, p2 in paredes_segs:
                a = (round(p1[0], 3), round(p1[1], 3))
                b = (round(p2[0], 3), round(p2[1], 3))
                ch = (a, b) if a <= b else (b, a)
                if ch not in vistos:
                    vistos.add(ch)
                    paredes_limpas.append((p1, p2))

            esqs = []
            if lpo or lja:
                indice_p = mdxf_mod._IndiceEspacialSegs(paredes_limpas, passo=1.0) if hasattr(mdxf_mod, "_IndiceEspacialSegs") else None
                esqs = mdxf_mod._extrair_esquadrias_separadas(
                    msp,
                    layers_portas=lpo,
                    layers_janelas=lja,
                    paredes_segs=paredes_limpas,
                    escala=escala,
                    exigir_vao_aberto_janelas=bool(exigir_vao_aberto_janelas),
                    por_layer=por_layer,
                    indice_paredes=indice_p,
                )

            paredes_out = [
                {"x1": round(float(p1[0]), 4), "y1": round(float(p1[1]), 4), "x2": round(float(p2[0]), 4), "y2": round(float(p2[1]), 4)}
                for p1, p2 in paredes_limpas
            ]
            return {"paredes": paredes_out, "esquadrias": esqs}
        except Exception:
            pass

    return {
        "paredes": _extrair_linhas_segs_dxf(dxf_bytes, lp, escala=escala, mdxf_mod=mdxf_mod),
        "esquadrias": [],
    }


# ==============================================================================
# COMPARAÇÃO COLINEAR DE PAREDES (ZERO GAPS EM ENCONTROS EM T, CANTOS E PILARES)
# ==============================================================================

def _preparar_segs_colinear(paredes: list[dict]) -> list[tuple]:
    """Pré-calcula `(x1, y1, x2, y2, L, ux, uy, nx, ny, minx, miny, maxx, maxy)` para cada face."""
    out = []
    for w in (paredes or []):
        x1, y1 = float(w["x1"]), float(w["y1"])
        x2, y2 = float(w["x2"]), float(w["y2"])
        dx, dy = x2 - x1, y2 - y1
        L = math.hypot(dx, dy)
        if L < 0.04:
            continue
        ux, uy = dx / L, dy / L
        nx, ny = -uy, ux
        out.append((x1, y1, x2, y2, L, ux, uy, nx, ny, min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)))
    return out


def _particionar_segmento_colinear(
    seg_a: tuple,
    alvo_segs: list[tuple],
    tol_lat: float,
    cos_ang_min: float = 0.94,
) -> tuple[list[tuple[float, float, float, float]], list[tuple[float, float, float, float]]]:
    """
    Divide `seg_a` em `(trechos_coincidentes, trechos_diferentes)` comparando SOMENTE
    contra segmentos aproximadamente paralelos (`|u_a · u_b| >= cos(20°)`), sem arredondar
    as extremidades — preservando encontros exatos em T, cantos e faces de pilares!
    """
    x1, y1, x2, y2, L, ux, uy, nx, ny, aminx, aminy, amaxx, amaxy = seg_a
    pad_bb = tol_lat + 0.04
    matched_intervals: list[tuple[float, float]] = []

    for b in alvo_segs:
        bx1, by1, bx2, by2, Lb, bux, buy, _, _, bminx, bminy, bmaxx, bmaxy = b
        if bmaxx < aminx - pad_bb or bminx > amaxx + pad_bb or bmaxy < aminy - pad_bb or bminy > amaxy + pad_bb:
            continue
        # Somente segmentos paralelos (perpendiculares NUNCA consomem a ponta da parede!)
        if abs(ux * bux + uy * buy) < cos_ang_min:
            continue

        s1 = (bx1 - x1) * ux + (by1 - y1) * uy
        d1 = (bx1 - x1) * nx + (by1 - y1) * ny
        s2 = (bx2 - x1) * ux + (by2 - y1) * uy
        d2 = (bx2 - x1) * nx + (by2 - y1) * ny

        if s1 <= s2:
            sa, da, sb, db = s1, d1, s2, d2
        else:
            sa, da, sb, db = s2, d2, s1, d1

        ov0 = max(0.0, sa)
        ov1 = min(L, sb)
        if ov1 - ov0 <= 0.02:
            continue

        s_mid = 0.5 * (ov0 + ov1)
        frac = max(0.0, min(1.0, (s_mid - sa) / max(1e-9, sb - sa)))
        d_mid = da + frac * (db - da)
        if abs(d_mid) <= tol_lat:
            matched_intervals.append((ov0, ov1))

    if not matched_intervals:
        return [], [(x1, y1, x2, y2)]

    matched_intervals.sort(key=lambda iv: iv[0])
    merged: list[list[float]] = [[matched_intervals[0][0], matched_intervals[0][1]]]
    for a0, a1 in matched_intervals[1:]:
        if a0 <= merged[-1][1] + 0.03:
            if a1 > merged[-1][1]:
                merged[-1][1] = a1
        else:
            merged.append([a0, a1])

    # Absorve micro-pontas residuais <= 2,5 cm nas extremidades para evitar artefatos numéricos
    if merged[0][0] <= 0.025:
        merged[0][0] = 0.0
    if L - merged[-1][1] <= 0.025:
        merged[-1][1] = L

    def _emit_iv(t0: float, t1: float):
        return (x1 + t0 * ux, y1 + t0 * uy, x1 + t1 * ux, y1 + t1 * uy)

    segs_match = [_emit_iv(t0, t1) for t0, t1 in merged if (t1 - t0) >= 0.03]
    segs_diff = []
    cur = 0.0
    for t0, t1 in merged:
        if t0 - cur >= 0.03:
            segs_diff.append(_emit_iv(cur, t0))
        cur = max(cur, t1)
    if L - cur >= 0.03:
        segs_diff.append(_emit_iv(cur, L))

    return segs_match, segs_diff


def _limpar_cortes_entroncamento_t(
    segs_demolir: list[tuple[float, float, float, float]],
    segs_construir: list[tuple[float, float, float, float]],
    segs_manter: list[tuple[float, float, float, float]],
) -> list[tuple[float, float, float, float]]:
    """
    Quando uma parede NOVA (vermelha) encosta em T numa parede MANTIDA (cinza),
    o AutoCAD costuma abrir um micro-recorte de 10–22 cm na face da parede existente.
    Remove esse micro-recorte amarelo de dentro do encontro em T para deixar o desenho limpo.
    """
    if not segs_demolir or not segs_construir:
        return segs_demolir

    pontas_const = []
    for cx1, cy1, cx2, cy2 in segs_construir:
        pontas_const.append((cx1, cy1))
        pontas_const.append((cx2, cy2))

    limpos = []
    for x1, y1, x2, y2 in segs_demolir:
        L = math.hypot(x2 - x1, y2 - y1)
        if L <= 0.24:
            # Verifica se as duas extremidades tocam pontas de paredes novas (típico entroncamento em T de parede 15–20 cm)
            p1_toca = any(math.hypot(x1 - px, y1 - py) <= 0.06 for px, py in pontas_const)
            p2_toca = any(math.hypot(x2 - px, y2 - py) <= 0.06 for px, py in pontas_const)
            if p1_toca and p2_toca:
                continue
        limpos.append((x1, y1, x2, y2))
    return limpos


# ==============================================================================
# COMPARAÇÃO DE ESQUADRIAS (PORTAS & JANELAS: MANTER / DEMOLIR / CONSTRUIR)
# ==============================================================================

def _normalizar_esq_ref(e: dict, idx: int, origem: str) -> dict | None:
    p1 = e.get("p1_vao")
    p2 = e.get("p2_vao")
    if not p1 or not p2:
        # Fallback caso venha apenas cx, cy, largura
        cx_v = e.get("cx")
        cy_v = e.get("cy")
        lg_v = float(e.get("largura", 0.0) or 0.0)
        if cx_v is None or cy_v is None or lg_v < 0.20:
            return None
        p1 = (float(cx_v) - 0.5 * lg_v, float(cy_v))
        p2 = (float(cx_v) + 0.5 * lg_v, float(cy_v))
    x1, y1 = float(p1[0]), float(p1[1])
    x2, y2 = float(p2[0]), float(p2[1])
    L = math.hypot(x2 - x1, y2 - y1)
    if L < 0.20:
        return None
    tipo = "Porta" if str(e.get("tipo", "")).strip().lower().startswith("p") else "Janela"
    return {
        "id": str(e.get("id") or (f"{'P' if tipo == 'Porta' else 'J'}{idx:02d}")),
        "tipo": tipo,
        "p1": (x1, y1),
        "p2": (x2, y2),
        "cx": 0.5 * (x1 + x2),
        "cy": 0.5 * (y1 + y2),
        "largura": round(float(e.get("largura", L) or L), 2),
        "altura": round(float(e.get("altura", 2.10 if tipo == "Porta" else 1.20) or (2.10 if tipo == "Porta" else 1.20)), 2),
        "espessura": max(0.10, min(0.35, float(e.get("espessura", 0.15) or 0.15))),
        "tipologia": str(e.get("tipologia") or ""),
        "ambiente": str(e.get("ambiente") or ""),
        "ux": (x2 - x1) / L,
        "uy": (y2 - y1) / L,
        "origem": origem,
    }


def comparar_esquadrias_reforma(
    esqs_existentes: list[dict],
    esqs_propostas: list[dict],
    tolerancia_m: float = 0.08,
) -> dict:
    ex_n = [x for i, e in enumerate(esqs_existentes or [], 1) if (x := _normalizar_esq_ref(e, i, "ex")) is not None]
    pr_n = [x for i, e in enumerate(esqs_propostas or [], 1) if e.get("ativa", True) and (x := _normalizar_esq_ref(e, i, "pr")) is not None]

    tol_pos = max(0.30, float(tolerancia_m) * 3.0)
    usados_pr: set[int] = set()
    manter, demolir, construir = [], [], []

    for e in ex_n:
        melhor_j = None
        melhor_d = 1e9
        for j, p in enumerate(pr_n):
            if j in usados_pr or p["tipo"] != e["tipo"]:
                continue
            d_c = math.hypot(e["cx"] - p["cx"], e["cy"] - p["cy"])
            if d_c > tol_pos:
                continue
            if abs(e["largura"] - p["largura"]) > 0.25:
                continue
            if abs(e["ux"] * p["ux"] + e["uy"] * p["uy"]) < 0.85:
                continue
            if d_c < melhor_d:
                melhor_d = d_c
                melhor_j = j
        if melhor_j is not None:
            usados_pr.add(melhor_j)
            manter.append(pr_n[melhor_j])
        else:
            demolir.append(e)

    for j, p in enumerate(pr_n):
        if j not in usados_pr:
            construir.append(p)

    return {"manter": manter, "demolir": demolir, "construir": construir}


def comparar_paredes_reforma(
    paredes_existentes: list[dict],
    paredes_propostas: list[dict],
    tolerancia_m: float = 0.06,
    altura_parede_m: float = 2.80,
    espessura_m: float = 0.15,
    esquadrias_existentes: list[dict] | None = None,
    esquadrias_propostas: list[dict] | None = None,
) -> dict:
    segs_ex_p = _preparar_segs_colinear(paredes_existentes)
    segs_pr_p = _preparar_segs_colinear(paredes_propostas)
    tol_lat = max(0.02, min(0.35, float(tolerancia_m)))

    segs_manter, segs_demolir, segs_construir = [], [], []

    for sa in segs_ex_p:
        m_s, d_s = _particionar_segmento_colinear(sa, segs_pr_p, tol_lat=tol_lat)
        segs_manter.extend(m_s)
        segs_demolir.extend(d_s)

    for sb in segs_pr_p:
        _, c_s = _particionar_segmento_colinear(sb, segs_ex_p, tol_lat=tol_lat)
        segs_construir.extend(c_s)

    segs_demolir = _limpar_cortes_entroncamento_t(segs_demolir, segs_construir, segs_manter)

    def _comp_eixo(segs):
        return 0.5 * sum(math.hypot(x2 - x1, y2 - y1) for x1, y1, x2, y2 in segs)

    m_manter = _comp_eixo(segs_manter)
    m_demolir = _comp_eixo(segs_demolir)
    m_construir = _comp_eixo(segs_construir)

    area_dem = m_demolir * altura_parede_m
    area_con = m_construir * altura_parede_m
    area_man = m_manter * altura_parede_m

    vol_entulho_solido = area_dem * espessura_m
    vol_entulho_empolado = vol_entulho_solido * 1.35
    cacambas_4m3 = int(math.ceil(vol_entulho_empolado / 4.0)) if vol_entulho_empolado > 0.1 else 0
    blocos_novos = int(math.ceil(area_con * 13.5 * 1.08))

    res_esqs = comparar_esquadrias_reforma(
        esquadrias_existentes or [],
        esquadrias_propostas or [],
        tolerancia_m=tol_lat,
    )

    tabela_esqs = []
    for acao_lbl, lst_e in (
        ("🟨 Demolir / Retirar", res_esqs["demolir"]),
        ("🟥 Construir / Instalar", res_esqs["construir"]),
        ("⬜ Manter", res_esqs["manter"]),
    ):
        for eq in lst_e:
            tabela_esqs.append({
                "Ação": acao_lbl,
                "Código": eq["id"],
                "Tipo": eq["tipo"],
                "Largura (m)": eq["largura"],
                "Altura (m)": eq["altura"],
                "Ambiente": eq["ambiente"] or "-",
            })

    return {
        "versao_motor": VERSAO_MOTOR_REFORMA,
        "segs_manter": segs_manter,
        "segs_demolir": segs_demolir,
        "segs_construir": segs_construir,
        "esqs_manter": res_esqs["manter"],
        "esqs_demolir": res_esqs["demolir"],
        "esqs_construir": res_esqs["construir"],
        "tabela_esquadrias": tabela_esqs,
        "comp_manter_m": round(m_manter, 2),
        "comp_demolir_m": round(m_demolir, 2),
        "comp_construir_m": round(m_construir, 2),
        "area_manter_m2": round(area_man, 2),
        "area_demolir_m2": round(area_dem, 2),
        "area_construir_m2": round(area_con, 2),
        "vol_entulho_m3": round(vol_entulho_empolado, 2),
        "cacambas_4m3": cacambas_4m3,
        "blocos_ceramicos_un": blocos_novos,
    }


# ==============================================================================
# DESENHO ARQUITETÔNICO DE ESQUADRIAS EM PLANTA (PLOTLY & DXF)
# ==============================================================================

def _geometria_planta_esquadria(eq: dict) -> list[list[tuple[float, float]]]:
    """Gera polilinhas técnicas 2D da porta (batentes + folha + arco 90° / correr) ou janela (3 linhas + batentes)."""
    (x1, y1), (x2, y2) = eq["p1"], eq["p2"]
    ux, uy = eq["ux"], eq["uy"]
    nx, ny = -uy, ux
    L = math.hypot(x2 - x1, y2 - y1)
    hw = eq["espessura"] * 0.5
    linhas = []

    linhas.append([(x1 - nx * hw, y1 - ny * hw), (x1 + nx * hw, y1 + ny * hw)])
    linhas.append([(x2 - nx * hw, y2 - ny * hw), (x2 + nx * hw, y2 + ny * hw)])

    if eq["tipo"] == "Janela":
        linhas.append([(x1 - nx * hw, y1 - ny * hw), (x2 - nx * hw, y2 - ny * hw)])
        linhas.append([(x1, y1), (x2, y2)])
        linhas.append([(x1 + nx * hw, y1 + ny * hw), (x2 + nx * hw, y2 + ny * hw)])
    else:
        tip_u = eq.get("tipologia", "").upper()
        if "CORRER" in tip_u:
            xm, ym = 0.5 * (x1 + x2), 0.5 * (y1 + y2)
            off = hw * 0.35
            linhas.append([(x1 + nx * off, y1 + ny * off), (xm + ux * 0.04 + nx * off, ym + uy * 0.04 + ny * off)])
            linhas.append([(xm - ux * 0.04 - nx * off, ym - uy * 0.04 - ny * off), (x2 - nx * off, y2 - ny * off)])
        else:
            folha_tip = (x1 + nx * L, y1 + ny * L)
            linhas.append([(x1, y1), folha_tip])
            ang0 = math.atan2(y2 - y1, x2 - x1)
            ang1 = math.atan2(folha_tip[1] - y1, folha_tip[0] - x1)
            da = (ang1 - ang0 + math.pi) % (2 * math.pi) - math.pi
            arco = [(x1 + L * math.cos(ang0 + da * (k / 12.0)), y1 + L * math.sin(ang0 + da * (k / 12.0))) for k in range(13)]
            linhas.append(arco)
    return linhas


def criar_figura_reforma_plotly(res_ref: dict, dados: dict) -> go.Figure:
    fig = go.Figure()

    def _add_grupo_segs(segs, cor, nome, dash="solid", width=2.4):
        if not segs:
            return
        xs, ys = [], []
        for x1, y1, x2, y2 in segs:
            xs.extend([x1, x2, None])
            ys.extend([y1, y2, None])
        fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", line=dict(color=cor, width=width, dash=dash), name=nome))

    def _add_grupo_esqs(esqs, cor, nome, dash="solid", width=2.4, prefixo_lbl=""):
        if not esqs:
            return
        xs, ys, lx, ly, ltxt = [], [], [], [], []
        for eq in esqs:
            for poly in _geometria_planta_esquadria(eq):
                for px, py in poly:
                    xs.append(px); ys.append(py)
                xs.append(None); ys.append(None)
            lx.append(eq["cx"]); ly.append(eq["cy"])
            ltxt.append(f"{prefixo_lbl}{eq['id']}")
        fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", line=dict(color=cor, width=width, dash=dash), name=nome))
        fig.add_trace(go.Scatter(x=lx, y=ly, mode="text", text=ltxt, textfont=dict(color=cor, size=9.0), showlegend=False, hoverinfo="skip"))

    _add_grupo_segs(res_ref["segs_manter"], "#94a3b8", f"⬜ Paredes Manter ({res_ref['comp_manter_m']:.1f} m)", "solid", 2.0)
    _add_grupo_segs(res_ref["segs_demolir"], "#facc15", f"🟨 Paredes Demolir ({res_ref['comp_demolir_m']:.1f} m)", "dash", 3.0)
    _add_grupo_segs(res_ref["segs_construir"], "#ef4444", f"🟥 Paredes Construir ({res_ref['comp_construir_m']:.1f} m)", "solid", 3.2)

    _add_grupo_esqs(res_ref.get("esqs_manter", []), "#cbd5e1", f"🚪 Esquadrias Manter ({len(res_ref.get('esqs_manter', []))})", "solid", 1.8)
    _add_grupo_esqs(res_ref.get("esqs_demolir", []), "#fde047", f"🟨 Esquadrias Demolir ({len(res_ref.get('esqs_demolir', []))})", "dot", 2.6, prefixo_lbl="×")
    _add_grupo_esqs(res_ref.get("esqs_construir", []), "#ff3b5c", f"🟥 Esquadrias Construir ({len(res_ref.get('esqs_construir', []))})", "solid", 2.8, prefixo_lbl="+")

    ambs = dados.get("ambientes", [])
    if ambs:
        fig.add_trace(go.Scatter(
            x=[a["cx"] for a in ambs], y=[a["cy"] for a in ambs], mode="text",
            text=[a["nome"] for a in ambs], textfont=dict(color="#cbd5e1", size=9.5), showlegend=False, hoverinfo="skip",
        ))

    fig.update_layout(
        title=dict(text="<b>🔨 Planta de Reforma v2.1 — Paredes & Esquadrias (Demolir × Construir × Manter)</b>", x=0.5, font=dict(color="#f8fafc")),
        plot_bgcolor="#0b1220", paper_bgcolor="#0f172a", font=dict(color="#f8fafc"),
        xaxis=dict(scaleanchor="y", scaleratio=1, gridcolor="#1e293b", title="X (m)"),
        yaxis=dict(gridcolor="#1e293b", title="Y (m)"),
        margin=dict(l=12, r=12, t=54, b=12), height=600,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, x=0),
    )
    return fig


def exportar_planta_reforma_dxf(res_ref: dict, dados: dict) -> bytes:
    import ezdxf
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    if "DASHED" not in doc.linetypes:
        try:
            doc.linetypes.add("DASHED", pattern=[0.20, 0.12, -0.08], description="Tracejado")
        except Exception:
            pass
    tem_dashed = "DASHED" in doc.linetypes

    for ly, cor in (
        ("ARQ_REF_MANTER", 8),
        ("ARQ_REF_DEMOLIR", 2),
        ("ARQ_REF_CONSTRUIR", 1),
        ("ARQ_REF_ESQ_MANTER", 8),
        ("ARQ_REF_ESQ_DEMOLIR", 2),
        ("ARQ_REF_ESQ_CONSTRUIR", 1),
        ("ARQ_REF_TEXTOS", 7),
    ):
        doc.layers.add(ly, color=cor)

    for x1, y1, x2, y2 in res_ref["segs_manter"]:
        msp.add_line((x1, y1), (x2, y2), dxfattribs={"layer": "ARQ_REF_MANTER"})
    for x1, y1, x2, y2 in res_ref["segs_demolir"]:
        att = {"layer": "ARQ_REF_DEMOLIR"}
        if tem_dashed:
            att["linetype"] = "DASHED"
        msp.add_line((x1, y1), (x2, y2), dxfattribs=att)
    for x1, y1, x2, y2 in res_ref["segs_construir"]:
        msp.add_line((x1, y1), (x2, y2), dxfattribs={"layer": "ARQ_REF_CONSTRUIR"})

    for ch_e, ly_e, eh_dash, pref in (
        ("esqs_manter", "ARQ_REF_ESQ_MANTER", False, ""),
        ("esqs_demolir", "ARQ_REF_ESQ_DEMOLIR", True, "DEM "),
        ("esqs_construir", "ARQ_REF_ESQ_CONSTRUIR", False, "NOV "),
    ):
        for eq in res_ref.get(ch_e, []):
            att = {"layer": ly_e}
            if eh_dash and tem_dashed:
                att["linetype"] = "DASHED"
            for poly in _geometria_planta_esquadria(eq):
                if len(poly) >= 2:
                    msp.add_lwpolyline(poly, dxfattribs=att)
            msp.add_text(f"{pref}{eq['id']}", dxfattribs={"layer": ly_e, "height": 0.10, "insert": (eq["cx"], eq["cy"])})

    for a in dados.get("ambientes", []):
        msp.add_text(a["nome"], dxfattribs={"layer": "ARQ_REF_TEXTOS", "height": 0.13, "insert": (float(a["cx"]), float(a["cy"]))})

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")
