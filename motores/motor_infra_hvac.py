"""
Motor Paramétrico de Climatização e Infraestrutura (Ar-Condicionado / HVAC).

Entrega saídas padronizadas:
- Cadastro/normalização de evaporadoras (Hi-Wall / Cassete) e condensadoras externas
- Cálculo de trecho estimado de linha frigorígena, dreno e ponto elétrico 220V dedicado
- Adaptador 3D (`gerar_malhas_3d_hvac`)
- Adaptador 2D com oclusão (`projetar_hvac_para_vista_2d`)
- Exportador DXF 1:1 da Planta de Climatização (`exportar_planta_hvac_dxf`)
"""

import io
import math
import re
from shapely.geometry import box as sh_box

from catalogos.catalogo_infra import CATALOGO_HVAC, OPCOES_HVAC


def _eixos_hvac(rotacao_graus: float):
    rad = math.radians(float(rotacao_graus))
    c, s = math.cos(rad), math.sin(rad)
    return (c, s), (-s, c)


def _local_para_mundo(eq: dict, u_loc: float, d_loc: float, z_loc: float):
    (ux, uy), (dx, dy) = _eixos_hvac(eq["rotacao_graus"])
    return (
        float(eq["cx"]) + u_loc * ux + d_loc * dx,
        float(eq["cy"]) + u_loc * uy + d_loc * dy,
        float(eq["z_inst"]) + z_loc,
    )


def criar_equipamento_hvac(
    modelo: str = "Split Hi-Wall 12.000 BTU/h Inverter",
    idx: int = 1,
    cx: float = 2.0,
    cy: float = 2.0,
    ambiente: str = "",
    rotacao_graus: float = 0.0,
    z_piso_ambiente: float = 0.0,
) -> dict:
    mod = modelo if modelo in CATALOGO_HVAC else OPCOES_HVAC[1]
    spec = CATALOGO_HVAC[mod]
    eq = {
        "id": f"AC{idx:02d}",
        "ativo": True,
        "modelo": mod,
        "tipo": spec["tipo"],
        "ambiente": str(ambiente or "").strip(),
        "btu": int(spec["btu"]),
        "potencia_w": int(spec["potencia_w"]),
        "tensao": str(spec["tensao"]),
        "disjuntor_a": int(spec["disjuntor_a"]),
        "cx": round(float(cx), 4),
        "cy": round(float(cy), 4),
        "z_inst": round(float(z_piso_ambiente) + float(spec["z_padrao"]), 3),
        "rotacao_graus": round(float(rotacao_graus) % 360.0, 1),
        "largura": float(spec["largura"]),
        "profundidade": float(spec["profundidade"]),
        "altura": float(spec["altura"]),
        "dreno_embutido": True,
        "obs": "",
    }
    return normalizar_equipamento_hvac(eq, idx=idx)


def normalizar_equipamento_hvac(eq: dict, idx: int = 1) -> dict:
    mod = str(eq.get("modelo") or OPCOES_HVAC[1])
    spec = CATALOGO_HVAC.get(mod, CATALOGO_HVAC[OPCOES_HVAC[1]])
    eq["id"] = str(eq.get("id") or f"AC{idx:02d}")
    eq["ativo"] = bool(eq.get("ativo", True))
    eq["modelo"] = mod
    eq["tipo"] = str(eq.get("tipo") or spec["tipo"])
    eq["ambiente"] = str(eq.get("ambiente") or "").strip()
    eq["btu"] = max(0, int(eq.get("btu", spec["btu"])))
    eq["potencia_w"] = max(0, int(eq.get("potencia_w", spec["potencia_w"])))
    eq["tensao"] = str(eq.get("tensao") or spec["tensao"])
    eq["disjuntor_a"] = max(10, int(eq.get("disjuntor_a", spec["disjuntor_a"])))
    eq["cx"] = round(float(eq.get("cx", 2.0)), 4)
    eq["cy"] = round(float(eq.get("cy", 2.0)), 4)
    eq["z_inst"] = round(float(eq.get("z_inst", spec["z_padrao"])), 3)
    eq["rotacao_graus"] = round(float(eq.get("rotacao_graus", 0.0)) % 360.0, 1)
    eq["largura"] = round(max(0.30, min(2.50, float(eq.get("largura", spec["largura"])))), 3)
    eq["profundidade"] = round(max(0.15, min(1.50, float(eq.get("profundidade", spec["profundidade"])))), 3)
    eq["altura"] = round(max(0.18, min(1.50, float(eq.get("altura", spec["altura"])))), 3)
    eq["dreno_embutido"] = bool(eq.get("dreno_embutido", True))
    eq["obs"] = str(eq.get("obs") or "").strip()
    return eq


def calcular_rotas_frigorigenas(lista_hvac: list[dict]) -> list[dict]:
    """Calcula a ligação estimada (distância Manhattan + desnível Z) entre cada evaporadora e a condensadora mais próxima."""
    ativos = [normalizar_equipamento_hvac(dict(x), idx=i) for i, x in enumerate(lista_hvac or [], start=1) if x.get("ativo", True)]
    evaps = [e for e in ativos if e["tipo"] != "condensadora"]
    conds = [c for c in ativos if c["tipo"] == "condensadora"]

    rotas = []
    for ev in evaps:
        if conds:
            melhor_c = min(conds, key=lambda c: math.hypot(ev["cx"] - c["cx"], ev["cy"] - c["cy"]))
            dist_h = abs(ev["cx"] - melhor_c["cx"]) + abs(ev["cy"] - melhor_c["cy"])
            dist_z = abs(ev["z_inst"] - melhor_c["z_inst"])
            comp_est = round(dist_h + dist_z + 0.60, 2)
            rotas.append(
                {
                    "evap_id": ev["id"],
                    "cond_id": melhor_c["id"],
                    "p1": (ev["cx"], ev["cy"]),
                    "p2": (melhor_c["cx"], melhor_c["cy"]),
                    "comprimento_cobre_m": comp_est,
                    "alerta_limite": comp_est > 15.0,
                }
            )
    return rotas


def gerar_malhas_3d_hvac(lista_hvac: list[dict]) -> dict:
    """Gera prismas 3D de evaporadoras e condensadoras + marcadores informativos."""
    malhas_hvac = []
    pontos_hvac = []
    for i, eq_in in enumerate(lista_hvac or [], start=1):
        eq = normalizar_equipamento_hvac(dict(eq_in), idx=i)
        if not eq["ativo"]:
            continue
        hw, hd, h = eq["largura"] / 2.0, eq["profundidade"] / 2.0, eq["altura"]
        v = [
            _local_para_mundo(eq, -hw, -hd, 0.0), _local_para_mundo(eq, hw, -hd, 0.0),
            _local_para_mundo(eq, hw, hd, 0.0), _local_para_mundo(eq, -hw, hd, 0.0),
            _local_para_mundo(eq, -hw, -hd, h), _local_para_mundo(eq, hw, -hd, h),
            _local_para_mundo(eq, hw, hd, h), _local_para_mundo(eq, -hw, hd, h),
        ]
        quads = [
            (0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
            (2, 3, 7, 6), (1, 2, 6, 5), (3, 0, 4, 7),
        ]
        malhas_hvac.append((v, quads))
        pontos_hvac.append(
            {
                "id": eq["id"],
                "x": eq["cx"],
                "y": eq["cy"],
                "z": round(eq["z_inst"] + h * 0.5, 4),
                "info": (
                    f"<b>❄️ {eq['id']} — {eq['modelo']}</b><br>"
                    f"Ambiente: {eq['ambiente'] or '(Externo)'} | {eq['btu']} BTU/h | {eq['potencia_w']}W ({eq['tensao']})<br>"
                    f"Cota Z: {eq['z_inst']:+.2f}m | Disjuntor: {eq['disjuntor_a']}A"
                ),
            }
        )
    return {"malhas": malhas_hvac, "pontos_hvac": pontos_hvac}


def projetar_hvac_para_vista_2d(
    lista_hvac: list[dict],
    proj_fn,
    L_plano: float,
    profundidade: float,
    eh_vista_interna: bool = False,
    eh_fachada: bool = False,
    amb_alvo: str | None = None,
) -> list[dict]:
    """Projeta evaporadoras e condensadoras com oclusão ortogonal para vistas, cortes e fachadas."""
    itens = []
    for i, eq_in in enumerate(lista_hvac or [], start=1):
        eq = normalizar_equipamento_hvac(dict(eq_in), idx=i)
        if not eq["ativo"]:
            continue
        if eh_fachada and eq["tipo"] != "condensadora":
            continue
        if eh_vista_interna and amb_alvo and eq["ambiente"] and eq["ambiente"] != amb_alvo:
            continue

        hw, hd = eq["largura"] / 2.0, eq["profundidade"] / 2.0
        cantos = [
            _local_para_mundo(eq, -hw, -hd, 0.0)[:2],
            _local_para_mundo(eq, hw, -hd, 0.0)[:2],
            _local_para_mundo(eq, hw, hd, 0.0)[:2],
            _local_para_mundo(eq, -hw, hd, 0.0)[:2],
        ]
        uvs = [proj_fn(px, py) for px, py in cantos]
        us, vs = [p[0] for p in uvs], [p[1] for p in uvs]
        if max(vs) < 0.005 or min(vs) > profundidade:
            continue
        ua, ub = max(0.0, min(us)), min(L_plano, max(us))
        if ub - ua < 0.02:
            continue
        z0 = eq["z_inst"]
        z1 = z0 + eq["altura"]
        itens.append(
            {
                "kind": "objeto",
                "v": max(0.005, min(vs)),
                "poly": sh_box(ua, z0, ub, z1),
                "camada": "objetos",
                "chave_oculta": "objetos",
                "opaco": True,
                "obj": eq,
            }
        )
    return itens


def exportar_planta_hvac_dxf(dados: dict) -> bytes:
    """Exporta Planta de Climatização (Evaporadoras, Condensadoras e Linhas Frigorígenas) em DXF 1:1."""
    import ezdxf

    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    if "DASHED" not in doc.linetypes:
        try:
            doc.linetypes.add("DASHED", pattern=[0.20, 0.12, -0.08], description="Tracejado _ _ _")
        except Exception:
            pass
    lt_dash = "DASHED" if "DASHED" in doc.linetypes else "CONTINUOUS"

    for nome, cor, lw, lt in [
        ("ARQ_PAREDES_BASE", 8, 18, "CONTINUOUS"),
        ("HVAC_EVAPORADORA", 4, 25, "CONTINUOUS"),
        ("HVAC_CONDENSADORA", 1, 25, "CONTINUOUS"),
        ("HVAC_LINHA_FRIGO", 3, 18, lt_dash),
        ("HVAC_TEXTOS", 7, 15, "CONTINUOUS"),
    ]:
        if nome not in doc.layers:
            doc.layers.add(nome, color=cor, lineweight=lw, linetype=lt)

    for w in dados.get("paredes", []):
        msp.add_line((w["x1"], w["y1"]), (w["x2"], w["y2"]), dxfattribs={"layer": "ARQ_PAREDES_BASE"})

    lista_h = dados.get("hvac", [])
    for i, eq_in in enumerate(lista_h, start=1):
        eq = normalizar_equipamento_hvac(dict(eq_in), idx=i)
        if not eq["ativo"]:
            continue
        hw, hd = eq["largura"] / 2.0, eq["profundidade"] / 2.0
        pts = [
            _local_para_mundo(eq, -hw, -hd, 0.0)[:2],
            _local_para_mundo(eq, hw, -hd, 0.0)[:2],
            _local_para_mundo(eq, hw, hd, 0.0)[:2],
            _local_para_mundo(eq, -hw, hd, 0.0)[:2],
        ]
        ly = "HVAC_CONDENSADORA" if eq["tipo"] == "condensadora" else "HVAC_EVAPORADORA"
        msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": ly})
        rot_txt = f"{eq['id']} {eq['btu']//1000}k BTU" if eq["btu"] > 0 else f"{eq['id']} COND."
        msp.add_text(rot_txt, dxfattribs={"layer": "HVAC_TEXTOS", "height": 0.09}).set_placement((eq["cx"] - 0.25, eq["cy"] + 0.18))

    for r in calcular_rotas_frigorigenas(lista_h):
        p1, p2 = r["p1"], r["p2"]
        p_mid = (p2[0], p1[1])
        msp.add_lwpolyline([p1, p_mid, p2], dxfattribs={"layer": "HVAC_LINHA_FRIGO"})
        msp.add_text(
            f"L~{r['comprimento_cobre_m']:.1f}m",
            dxfattribs={"layer": "HVAC_TEXTOS", "height": 0.075},
        ).set_placement((p_mid[0] + 0.08, p_mid[1] + 0.08))

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")
