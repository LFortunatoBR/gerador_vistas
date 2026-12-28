"""
Motor de Reforma — Planta de Demolir (Amarelo), Construir (Vermelho) e Manter (Cinza):
- Compara geometricamente um DXF de Levantamento Existente contra as paredes do Projeto Proposto;
- Suporta classificação manual de paredes quando o usuário trabalha a partir de um único DXF;
- Calcula extensão linear, área de alvenaria, volume de entulho empolado (+35%), número de caçambas
  e estimativa de blocos/tijolos para a alvenaria nova;
- Exporta Planta de Demolir / Construir em DXF com layers e cores ABNT (Amarelo tracejado = Demolir,
  Vermelho = Construir, Cinza = Manter).
"""

import io
import math
import plotly.graph_objects as go
from shapely.geometry import LineString
from shapely.ops import unary_union


def _extrair_linhas_segs_dxf(dxf_bytes: bytes, layers_alvo: list[str], escala: float = 1.0) -> list[dict]:
    import ezdxf
    import tempfile, os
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


def _extrair_linhas_sh(geom) -> list[tuple[float, float, float, float]]:
    out = []
    if geom is None or geom.is_empty:
        return out
    if geom.geom_type == "LineString":
        c = list(geom.coords)
        if len(c) >= 2 and geom.length >= 0.08:
            for k in range(len(c) - 1):
                if math.hypot(c[k + 1][0] - c[k][0], c[k + 1][1] - c[k][1]) >= 0.06:
                    out.append((c[k][0], c[k][1], c[k + 1][0], c[k + 1][1]))
    elif geom.geom_type in ("MultiLineString", "GeometryCollection"):
        for g in geom.geoms:
            out.extend(_extrair_linhas_sh(g))
    return out


def comparar_paredes_reforma(
    paredes_existentes: list[dict],
    paredes_propostas: list[dict],
    tolerancia_m: float = 0.14,
    altura_parede_m: float = 2.80,
    espessura_m: float = 0.15,
) -> dict:
    """
    Classifica cada trecho de parede em:
      - MANTER: trechos coincidentes dentro de `tolerancia_m`
      - DEMOLIR: trechos do existente que não aparecem no proposto
      - CONSTRUIR: trechos do proposto que não existiam no levantamento
    Obs.: como plantas DXF têm duas faces por parede, divide a extensão de faces por 2 para obter metros lineares de parede!
    """
    ls_ex = [LineString([(w["x1"], w["y1"]), (w["x2"], w["y2"])]) for w in (paredes_existentes or []) if math.hypot(w["x2"] - w["x1"], w["y2"] - w["y1"]) >= 0.08]
    ls_pr = [LineString([(w["x1"], w["y1"]), (w["x2"], w["y2"])]) for w in (paredes_propostas or []) if math.hypot(w["x2"] - w["x1"], w["y2"] - w["y1"]) >= 0.08]

    buf_pr = unary_union([l.buffer(tolerancia_m) for l in ls_pr]) if ls_pr else None
    buf_ex = unary_union([l.buffer(tolerancia_m) for l in ls_ex]) if ls_ex else None

    segs_manter, segs_demolir, segs_construir = [], [], []

    for l in ls_ex:
        if buf_pr is None:
            segs_demolir.extend(_extrair_linhas_sh(l))
        else:
            segs_manter.extend(_extrair_linhas_sh(l.intersection(buf_pr)))
            segs_demolir.extend(_extrair_linhas_sh(l.difference(buf_pr)))

    for l in ls_pr:
        if buf_ex is None:
            segs_construir.extend(_extrair_linhas_sh(l))
        else:
            segs_construir.extend(_extrair_linhas_sh(l.difference(buf_ex)))

    def _comp_eixo(segs):
        # 2 faces paralelas no DXF = 1 parede -> divide por 2.0
        return 0.5 * sum(math.hypot(x2 - x1, y2 - y1) for x1, y1, x2, y2 in segs)

    m_manter = _comp_eixo(segs_manter)
    m_demolir = _comp_eixo(segs_demolir)
    m_construir = _comp_eixo(segs_construir)

    area_dem = m_demolir * altura_parede_m
    area_con = m_construir * altura_parede_m
    area_man = m_manter * altura_parede_m

    vol_entulho_solido = area_dem * espessura_m
    vol_entulho_empolado = vol_entulho_solido * 1.35  # Empolamento alvenaria + reboco
    cacambas_4m3 = int(math.ceil(vol_entulho_empolado / 4.0)) if vol_entulho_empolado > 0.1 else 0
    blocos_novos = int(math.ceil(area_con * 13.5 * 1.08))  # 13,5 blocos/m² + 8% perda

    return {
        "segs_manter": segs_manter,
        "segs_demolir": segs_demolir,
        "segs_construir": segs_construir,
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


def criar_figura_reforma_plotly(res_ref: dict, dados: dict) -> go.Figure:
    fig = go.Figure()

    def _add_grupo(segs, cor, nome, dash="solid", width=2.4):
        if not segs:
            return
        xs, ys = [], []
        for x1, y1, x2, y2 in segs:
            xs.extend([x1, x2, None])
            ys.extend([y1, y2, None])
        fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", line=dict(color=cor, width=width, dash=dash), name=nome))

    _add_grupo(res_ref["segs_manter"], "#94a3b8", f"⬜ Manter ({res_ref['comp_manter_m']:.1f} m)", "solid", 2.0)
    _add_grupo(res_ref["segs_demolir"], "#facc15", f"🟨 Demolir ({res_ref['comp_demolir_m']:.1f} m)", "dash", 3.2)
    _add_grupo(res_ref["segs_construir"], "#ef4444", f"🟥 Construir ({res_ref['comp_construir_m']:.1f} m)", "solid", 3.4)

    ambs = dados.get("ambientes", [])
    if ambs:
        fig.add_trace(go.Scatter(
            x=[a["cx"] for a in ambs], y=[a["cy"] for a in ambs], mode="text",
            text=[a["nome"] for a in ambs], textfont=dict(color="#cbd5e1", size=9.5), showlegend=False,
        ))

    fig.update_layout(
        title=dict(text="<b>🔨 Planta de Reforma — Demolir (Amarelo) × Construir (Vermelho) × Manter (Cinza)</b>", x=0.5, font=dict(color="#f8fafc")),
        plot_bgcolor="#0b1220", paper_bgcolor="#0f172a", font=dict(color="#f8fafc"),
        xaxis=dict(scaleanchor="y", scaleratio=1, gridcolor="#1e293b", title="X (m)"),
        yaxis=dict(gridcolor="#1e293b", title="Y (m)"),
        margin=dict(l=12, r=12, t=42, b=12), height=540,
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
    doc.layers.add("ARQ_REF_MANTER", color=8)
    doc.layers.add("ARQ_REF_DEMOLIR", color=2)
    doc.layers.add("ARQ_REF_CONSTRUIR", color=1)
    doc.layers.add("ARQ_REF_TEXTOS", color=7)

    for x1, y1, x2, y2 in res_ref["segs_manter"]:
        msp.add_line((x1, y1), (x2, y2), dxfattribs={"layer": "ARQ_REF_MANTER"})
    for x1, y1, x2, y2 in res_ref["segs_demolir"]:
        att = {"layer": "ARQ_REF_DEMOLIR"}
        if "DASHED" in doc.linetypes:
            att["linetype"] = "DASHED"
        msp.add_line((x1, y1), (x2, y2), dxfattribs=att)
    for x1, y1, x2, y2 in res_ref["segs_construir"]:
        msp.add_line((x1, y1), (x2, y2), dxfattribs={"layer": "ARQ_REF_CONSTRUIR"})

    for a in dados.get("ambientes", []):
        msp.add_text(a["nome"], dxfattribs={"layer": "ARQ_REF_TEXTOS", "height": 0.13, "insert": (float(a["cx"]), float(a["cy"]))})

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")
