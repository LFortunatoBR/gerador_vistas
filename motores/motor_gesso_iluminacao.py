"""
Motor Paramétrico de Gesso Complexo (Sancas, Rebaixos, Cortineiros, Rasgos de Luz)
e Iluminação (Spots, Plafons, Pendentes, Arandelas, Fitas/Perfis de LED).

Entrega saídas padronizadas:
- Normalização e criação de elementos (`dados['gesso_complexo']` e `dados['iluminacao']`)
- Gerador automático de grade de spots e perímetro de fita de LED por ambiente
- Adaptador 3D (`gerar_malhas_3d_gesso_luz`)
- Adaptador 2D com oclusão (`projetar_gesso_luz_para_vista_2d`)
- Exportação da Planta de Forro + Luminotécnico em DXF 1:1 (`exportar_planta_forro_luminotecnico_dxf`)
"""

import io
import math
import re
from shapely.geometry import Polygon, box as sh_box

from catalogos.catalogo_infra import (
    CATALOGO_LUMINARIAS,
    OPCOES_LUMINARIAS,
    OPCOES_TEMPERATURA_COR,
    OPCOES_TIPO_GESSO,
    PRESETS_GESSO,
)


def _chave_id(codigo: str) -> tuple[str, int, str]:
    m = re.match(r"^([A-Za-z]+)(\d+)$", str(codigo or "").strip())
    if m:
        return (m.group(1).upper(), int(m.group(2)), str(codigo))
    return (str(codigo).upper(), 999999, str(codigo))


def _prisma_eixo_alinhado(xmin, ymin, xmax, ymax, z0, z1):
    if xmax <= xmin + 1e-4 or ymax <= ymin + 1e-4 or z1 <= z0 + 1e-4:
        return [], []
    v = [
        (xmin, ymin, z0), (xmax, ymin, z0), (xmax, ymax, z0), (xmin, ymax, z0),
        (xmin, ymin, z1), (xmax, ymin, z1), (xmax, ymax, z1), (xmin, ymax, z1),
    ]
    quads = [
        (0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
        (2, 3, 7, 6), (1, 2, 6, 5), (3, 0, 4, 7),
    ]
    return v, quads


def _prisma_segmento(p1, p2, largura: float, z0: float, z1: float):
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    L = math.hypot(dx, dy)
    if L < 1e-4 or z1 <= z0 + 1e-4:
        return [], []
    ox, oy = -dy / L * (largura / 2.0), dx / L * (largura / 2.0)
    v = [
        (p1[0] - ox, p1[1] - oy, z0), (p2[0] - ox, p2[1] - oy, z0),
        (p2[0] + ox, p2[1] + oy, z0), (p1[0] + ox, p1[1] + oy, z0),
        (p1[0] - ox, p1[1] - oy, z1), (p2[0] - ox, p2[1] - oy, z1),
        (p2[0] + ox, p2[1] + oy, z1), (p1[0] + ox, p1[1] + oy, z1),
    ]
    quads = [
        (0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
        (2, 3, 7, 6), (1, 2, 6, 5), (3, 0, 4, 7),
    ]
    return v, quads


# ==============================================================================
# NORMALIZAÇÃO E CRIAÇÃO: GESSO COMPLEXO
# ==============================================================================

def criar_gesso_complexo(
    ambiente: str,
    tipo_gesso: str = "Sanca Aberta (Luz Indireta)",
    idx: int = 1,
    z_laje_sup: float = 2.90,
    z_piso_amb: float = 0.0,
) -> dict:
    tg = tipo_gesso if tipo_gesso in PRESETS_GESSO else OPCOES_TIPO_GESSO[0]
    p = PRESETS_GESSO[tg]
    alt_forro = round(max(1.90, z_laje_sup - z_piso_amb - float(p["rebaixo_m"])), 3)
    item = {
        "id": f"GS{idx:02d}",
        "ativo": True,
        "ambiente": str(ambiente or "").strip(),
        "tipo_gesso": tg,
        "altura_forro_m": alt_forro,
        "espessura_m": float(p["espessura_m"]),
        "largura_faixa": float(p["largura_faixa"]),
        "altura_testeira": float(p["altura_testeira"]),
        "tem_led_indireto": bool(p["tem_led_indireto"]),
        "potencia_led_wm": float(p["potencia_led_wm"]),
        "fluxo_led_lmm": float(p["fluxo_led_lmm"]),
        "tensao_led": "24V" if float(p["potencia_led_wm"]) >= 12.0 else "12V",
        "temp_cor_led": "3000K (Branco Quente)",
        "lado_cortineiro": "Norte (+Y)",
        "obs": "",
    }
    return normalizar_gesso_complexo(item, idx=idx)


def normalizar_gesso_complexo(g: dict, idx: int = 1) -> dict:
    tg = str(g.get("tipo_gesso") or OPCOES_TIPO_GESSO[0])
    if tg not in PRESETS_GESSO:
        tg = OPCOES_TIPO_GESSO[0]
    p = PRESETS_GESSO[tg]
    g["id"] = str(g.get("id") or f"GS{idx:02d}")
    g["ativo"] = bool(g.get("ativo", True))
    g["ambiente"] = str(g.get("ambiente") or "").strip()
    g["tipo_gesso"] = tg
    g["altura_forro_m"] = round(max(1.80, min(6.00, float(g.get("altura_forro_m", 2.65)))), 3)
    g["espessura_m"] = round(max(0.010, min(0.060, float(g.get("espessura_m", p["espessura_m"])))), 3)
    g["largura_faixa"] = round(max(0.0, min(2.0, float(g.get("largura_faixa", p["largura_faixa"])))), 3)
    g["altura_testeira"] = round(max(0.04, min(0.60, float(g.get("altura_testeira", p["altura_testeira"])))), 3)
    g["tem_led_indireto"] = bool(g.get("tem_led_indireto", p["tem_led_indireto"]))
    g["potencia_led_wm"] = round(max(0.0, min(60.0, float(g.get("potencia_led_wm", p["potencia_led_wm"])))), 2)
    g["fluxo_led_lmm"] = round(max(0.0, min(5000.0, float(g.get("fluxo_led_lmm", p["fluxo_led_lmm"])))), 1)
    g["tensao_led"] = "12V" if str(g.get("tensao_led", "24V")) == "12V" else "24V"
    g["temp_cor_led"] = str(g.get("temp_cor_led") or OPCOES_TEMPERATURA_COR[1])
    g["lado_cortineiro"] = str(g.get("lado_cortineiro") or "Norte (+Y)")
    g["obs"] = str(g.get("obs") or "").strip()
    return g


def calcular_perimetro_led_gesso(g: dict, amb_obj: dict | None) -> tuple[float, list[tuple[tuple[float, float], tuple[float, float]]]]:
    """
    Calcula o comprimento total (m) e os segmentos 2D da fita de LED indireta vinculada a um elemento
    de gesso complexo (sanca aberta, tabica perimetral, cortineiro, rasgo de luz ou ilha flutuante).
    """
    if not amb_obj or not g.get("ativo", True) or not g.get("tem_led_indireto", False):
        return 0.0, []

    bx0, by0, bx1, by1 = amb_obj["bounds"]
    lx, ly = max(0.2, bx1 - bx0), max(0.2, by1 - by0)
    tg = g["tipo_gesso"]
    faixa = max(0.06, float(g.get("largura_faixa", 0.25)))
    segs = []

    if tg == "Cortineiro Iluminado":
        lado = g.get("lado_cortineiro", "Norte (+Y)")
        rec = min(faixa * 0.7, min(lx, ly) * 0.35)
        if "Norte" in lado:
            segs.append(((bx0 + 0.05, by1 - rec), (bx1 - 0.05, by1 - rec)))
        elif "Sul" in lado:
            segs.append(((bx0 + 0.05, by0 + rec), (bx1 - 0.05, by0 + rec)))
        elif "Leste" in lado:
            segs.append(((bx1 - rec, by0 + 0.05), (bx1 - rec, by1 - 0.05)))
        else:
            segs.append(((bx0 + rec, by0 + 0.05), (bx0 + rec, by1 - 0.05)))
    elif tg == "Rasgo de Luz / Perfil Embutido":
        if lx >= ly:
            ym = 0.5 * (by0 + by1)
            segs.append(((bx0 + 0.35, ym), (bx1 - 0.35, ym)))
        else:
            xm = 0.5 * (bx0 + bx1)
            segs.append(((xm, by0 + 0.35), (xm, by1 - 0.35)))
    else:
        # Sanca aberta, invertida/tabica ou ilha flutuante: perímetro interno recuado
        rec = min(faixa, min(lx, ly) * 0.38)
        ix0, iy0, ix1, iy1 = bx0 + rec, by0 + rec, bx1 - rec, by1 - rec
        if ix1 > ix0 + 0.10 and iy1 > iy0 + 0.10:
            segs.extend([
                ((ix0, iy0), (ix1, iy0)),
                ((ix1, iy0), (ix1, iy1)),
                ((ix1, iy1), (ix0, iy1)),
                ((ix0, iy1), (ix0, iy0)),
            ])

    comp = sum(math.hypot(p2[0] - p1[0], p2[1] - p1[1]) for p1, p2 in segs)
    return round(comp, 3), segs


# ==============================================================================
# NORMALIZAÇÃO E CRIAÇÃO: PONTOS DE ILUMINAÇÃO & FITAS LED LINEARES
# ==============================================================================

def criar_ponto_iluminacao(
    modelo: str = "Spot Embutido DICROICA 7W",
    idx: int = 1,
    cx: float = 2.0,
    cy: float = 2.0,
    ambiente: str = "",
    altura_z: float = 2.70,
    comprimento_m: float = 1.50,
    rotacao_graus: float = 0.0,
    circuito: str = "C1",
) -> dict:
    mod = modelo if modelo in CATALOGO_LUMINARIAS else OPCOES_LUMINARIAS[0]
    spec = CATALOGO_LUMINARIAS[mod]
    item = {
        "id": f"IL{idx:02d}",
        "ativo": True,
        "modelo": mod,
        "ambiente": str(ambiente or "").strip(),
        "circuito": str(circuito or "C1").strip()[:10],
        "cx": round(float(cx), 4),
        "cy": round(float(cy), 4),
        "altura_z": round(float(altura_z), 3),
        "rotacao_graus": round(float(rotacao_graus) % 360.0, 1),
        "linear": bool(spec["linear"]),
        "comprimento_m": round(float(comprimento_m), 3) if spec["linear"] else 0.0,
        "potencia_w": float(spec["potencia_w"]),
        "fluxo_lm": float(spec["fluxo_lm"]),
        "tensao": str(spec["tensao"]),
        "temp_cor": str(spec["temp_cor"]),
        "qtd_no_ponto": 1,
    }
    return normalizar_ponto_iluminacao(item, idx=idx)


def normalizar_ponto_iluminacao(il: dict, idx: int = 1) -> dict:
    mod = str(il.get("modelo") or OPCOES_LUMINARIAS[0])
    spec = CATALOGO_LUMINARIAS.get(mod, CATALOGO_LUMINARIAS[OPCOES_LUMINARIAS[0]])
    il["id"] = str(il.get("id") or f"IL{idx:02d}")
    il["ativo"] = bool(il.get("ativo", True))
    il["modelo"] = mod
    il["ambiente"] = str(il.get("ambiente") or "").strip()
    il["circuito"] = str(il.get("circuito") or "C1").strip()[:10]
    il["cx"] = round(float(il.get("cx", 2.0)), 4)
    il["cy"] = round(float(il.get("cy", 2.0)), 4)
    il["altura_z"] = round(float(il.get("altura_z", 2.70)), 3)
    il["rotacao_graus"] = round(float(il.get("rotacao_graus", 0.0)) % 360.0, 1)
    eh_lin = bool(il.get("linear", spec["linear"]))
    il["linear"] = eh_lin
    il["comprimento_m"] = round(max(0.20, min(30.0, float(il.get("comprimento_m", 1.50)))), 3) if eh_lin else 0.0
    il["potencia_w"] = round(max(0.5, float(il.get("potencia_w", spec["potencia_w"]))), 2)
    il["fluxo_lm"] = round(max(10.0, float(il.get("fluxo_lm", spec["fluxo_lm"]))), 1)
    il["tensao"] = str(il.get("tensao") or spec["tensao"])
    il["temp_cor"] = str(il.get("temp_cor") or spec["temp_cor"])
    il["qtd_no_ponto"] = max(1, min(20, int(il.get("qtd_no_ponto", 1))))
    return il


def gerar_grade_spots_ambiente(
    amb_obj: dict,
    modelo: str,
    nx: int,
    ny: int,
    prox_idx: int,
    altura_z: float,
    circuito: str = "C1",
) -> list[dict]:
    """Distribui automaticamente uma malha ortogonal regular (nx x ny) de luminárias dentro do ambiente."""
    bx0, by0, bx1, by1 = amb_obj["bounds"]
    nx = max(1, min(10, int(nx)))
    ny = max(1, min(10, int(ny)))
    poly_sh = Polygon(amb_obj["poligono"]).buffer(0) if len(amb_obj.get("poligono", [])) >= 4 else sh_box(bx0, by0, bx1, by1)
    dx, dy = (bx1 - bx0) / float(nx), (by1 - by0) / float(ny)
    novos = []
    idx = prox_idx
    from shapely.geometry import Point
    for ix in range(nx):
        for iy in range(ny):
            px = bx0 + (ix + 0.5) * dx
            py = by0 + (iy + 0.5) * dy
            if not poly_sh.buffer(0.05).contains(Point(px, py)):
                continue
            novos.append(
                criar_ponto_iluminacao(
                    modelo=modelo,
                    idx=idx,
                    cx=px,
                    cy=py,
                    ambiente=amb_obj["nome"],
                    altura_z=altura_z,
                    circuito=circuito,
                )
            )
            idx += 1
    return novos


def segmento_luminaria_linear(il: dict) -> tuple[tuple[float, float], tuple[float, float]]:
    comp = float(il.get("comprimento_m", 1.50))
    rad = math.radians(float(il.get("rotacao_graus", 0.0)))
    dx, dy = 0.5 * comp * math.cos(rad), 0.5 * comp * math.sin(rad)
    cx, cy = float(il["cx"]), float(il["cy"])
    return (cx - dx, cy - dy), (cx + dx, cy + dy)


# ==============================================================================
# ADAPTADOR 3D (motor_3d_ifc.py)
# ==============================================================================

def gerar_malhas_3d_gesso_luz(dados: dict, cfg_global: dict) -> dict:
    """
    Gera prismas 3D de:
      - `gesso_complexo`: testeiras/sancas/rebaixos de gesso
      - `led_indireto`: fitas e perfis de LED (de sancas + pontos lineares)
      - `iluminacao`: corpos de spots, plafons, pendentes e arandelas
    """
    amb_por_nome = {a["nome"]: a for a in dados.get("ambientes", [])}
    z_piso_base = float(cfg_global.get("nivel_piso_base", 0.0))
    malhas = {"gesso_complexo": [], "led_indireto": [], "iluminacao": []}
    pontos_ilum = []

    for idx_g, g_in in enumerate(dados.get("gesso_complexo", []), start=1):
        g = normalizar_gesso_complexo(dict(g_in), idx=idx_g)
        if not g["ativo"]:
            continue
        amb = amb_por_nome.get(g["ambiente"])
        if not amb:
            continue
        z_p = float(amb.get("nivel_piso", z_piso_base))
        z_f0 = z_p + g["altura_forro_m"]
        z_f1 = z_f0 + g["espessura_m"]
        z_t1 = z_f1 + g["altura_testeira"]
        bx0, by0, bx1, by1 = amb["bounds"]
        faixa = max(0.06, g["largura_faixa"])
        tg = g["tipo_gesso"]

        if tg in ("Sanca Aberta (Luz Indireta)", "Sanca Fechada", "Sanca Invertida / Tabica Perimetral"):
            # 4 faixas perimetrais de rebaixo + testeira vertical
            f_x = min(faixa, (bx1 - bx0) * 0.35)
            f_y = min(faixa, (by1 - by0) * 0.35)
            faixas = [
                (bx0, by0, bx1, by0 + f_y),
                (bx0, by1 - f_y, bx1, by1),
                (bx0, by0 + f_y, bx0 + f_x, by1 - f_y),
                (bx1 - f_x, by0 + f_y, bx1, by1 - f_y),
            ]
            for xa, ya, xb, yb in faixas:
                malhas["gesso_complexo"].append(_prisma_eixo_alinhado(xa, ya, xb, yb, z_f0, z_f1))
            # Testeira interna da sanca
            ix0, iy0, ix1, iy1 = bx0 + f_x, by0 + f_y, bx1 - f_x, by1 - f_y
            if ix1 > ix0 + 0.10 and iy1 > iy0 + 0.10:
                for p1, p2 in [((ix0, iy0), (ix1, iy0)), ((ix1, iy0), (ix1, iy1)), ((ix1, iy1), (ix0, iy1)), ((ix0, iy1), (ix0, iy0))]:
                    malhas["gesso_complexo"].append(_prisma_segmento(p1, p2, 0.02, z_f0, z_t1))
        elif tg == "Ilha / Nuvem de Gesso Flutuante":
            rec = min(faixa, min(bx1 - bx0, by1 - by0) * 0.35)
            malhas["gesso_complexo"].append(_prisma_eixo_alinhado(bx0 + rec, by0 + rec, bx1 - rec, by1 - rec, z_f0, z_f1 + 0.04))
        elif tg == "Cortineiro Iluminado":
            _, segs_c = calcular_perimetro_led_gesso(g, amb)
            for p1, p2 in segs_c:
                malhas["gesso_complexo"].append(_prisma_segmento(p1, p2, 0.025, z_f0, z_t1))

        _, segs_led = calcular_perimetro_led_gesso(g, amb)
        for p1, p2 in segs_led:
            malhas["led_indireto"].append(_prisma_segmento(p1, p2, 0.03, z_f1, z_f1 + 0.025))

    for idx_i, il_in in enumerate(dados.get("iluminacao", []), start=1):
        il = normalizar_ponto_iluminacao(dict(il_in), idx=idx_i)
        if not il["ativo"]:
            continue
        spec = CATALOGO_LUMINARIAS.get(il["modelo"], CATALOGO_LUMINARIAS[OPCOES_LUMINARIAS[0]])
        amb = amb_por_nome.get(il["ambiente"], {})
        z_p = float(amb.get("nivel_piso", z_piso_base))
        z_top = z_p + il["altura_z"]
        h_lum = float(spec.get("altura_m", 0.04))
        diam = float(spec.get("diametro_m", 0.10))

        if il["linear"]:
            p1, p2 = segmento_luminaria_linear(il)
            malhas["led_indireto"].append(_prisma_segmento(p1, p2, max(0.03, diam), z_top - h_lum, z_top))
        else:
            r = diam / 2.0
            malhas["iluminacao"].append(_prisma_eixo_alinhado(il["cx"] - r, il["cy"] - r, il["cx"] + r, il["cy"] + r, z_top - h_lum, z_top))

        pot_tot = il["potencia_w"] * (il["comprimento_m"] if il["linear"] else il["qtd_no_ponto"])
        pontos_ilum.append(
            {
                "id": il["id"],
                "x": il["cx"],
                "y": il["cy"],
                "z": round(z_top - h_lum * 0.5, 4),
                "info": (
                    f"<b>💡 {il['id']} — {il['modelo']}</b><br>"
                    f"Ambiente: {il['ambiente'] or '(Geral)'} | Circuito: {il['circuito']}<br>"
                    f"Potência: {pot_tot:.1f}W | {il['temp_cor']} | H={il['altura_z']:.2f}m"
                ),
            }
        )

    return {"malhas": malhas, "pontos_iluminacao": pontos_ilum}


# ==============================================================================
# ADAPTADOR 2D COM OCLUSÃO (motor_vistas_cortes.py)
# ==============================================================================

def projetar_gesso_luz_para_vista_2d(
    dados: dict,
    cfg_global: dict,
    proj_fn,
    L_plano: float,
    profundidade: float,
    eh_vista_interna: bool = False,
    eh_fachada: bool = False,
    amb_alvo: str | None = None,
) -> list[dict]:
    """Projeta sancas/rebaixos de gesso e luminárias para a fila de profundidade de `gerar_vista_ou_corte`."""
    if eh_fachada:
        return []

    amb_por_nome = {a["nome"]: a for a in dados.get("ambientes", [])}
    z_piso_base = float(cfg_global.get("nivel_piso_base", 0.0))
    itens = []

    for idx_g, g_in in enumerate(dados.get("gesso_complexo", []), start=1):
        g = normalizar_gesso_complexo(dict(g_in), idx=idx_g)
        if not g["ativo"]:
            continue
        if eh_vista_interna and amb_alvo and g["ambiente"] != amb_alvo:
            continue
        amb = amb_por_nome.get(g["ambiente"])
        if not amb:
            continue
        bx0, by0, bx1, by1 = amb["bounds"]
        uvs = [proj_fn(px, py) for px, py in [(bx0, by0), (bx1, by0), (bx1, by1), (bx0, by1)]]
        us, vs = [p[0] for p in uvs], [p[1] for p in uvs]
        if max(vs) < 0.005 or min(vs) > profundidade:
            continue
        ua, ub = max(0.0, min(us)), min(L_plano, max(us))
        if ub - ua < 0.08:
            continue
        z_p = float(amb.get("nivel_piso", z_piso_base))
        z0 = z_p + g["altura_forro_m"]
        z1 = z0 + g["altura_testeira"]
        itens.append(
            {
                "kind": "objeto",
                "v": max(0.01, min(vs)),
                "poly": sh_box(ua, z0, ub, z1),
                "camada": "gesso_corte",
                "chave_oculta": "gesso",
                "opaco": True,
                "obj": g,
            }
        )

    for idx_i, il_in in enumerate(dados.get("iluminacao", []), start=1):
        il = normalizar_ponto_iluminacao(dict(il_in), idx=idx_i)
        if not il["ativo"]:
            continue
        if eh_vista_interna and amb_alvo and il["ambiente"] and il["ambiente"] != amb_alvo:
            continue
        spec = CATALOGO_LUMINARIAS.get(il["modelo"], CATALOGO_LUMINARIAS[OPCOES_LUMINARIAS[0]])
        amb = amb_por_nome.get(il["ambiente"], {})
        z_p = float(amb.get("nivel_piso", z_piso_base))
        z_top = z_p + il["altura_z"]
        h_l = float(spec.get("altura_m", 0.04))
        diam = float(spec.get("diametro_m", 0.10))

        if il["linear"]:
            p1, p2 = segmento_luminaria_linear(il)
            u1, v1 = proj_fn(p1[0], p1[1])
            u2, v2 = proj_fn(p2[0], p2[1])
            if max(v1, v2) < 0.005 or min(v1, v2) > profundidade:
                continue
            ua, ub = max(0.0, min(u1, u2)), min(L_plano, max(u1, u2))
            if ub - ua < 0.02:
                continue
            v_pos = max(0.005, min(v1, v2))
        else:
            u, v = proj_fn(il["cx"], il["cy"])
            if v < 0.005 or v > profundidade or u < 0.0 or u > L_plano:
                continue
            ua, ub = max(0.0, u - diam / 2.0), min(L_plano, u + diam / 2.0)
            v_pos = max(0.005, v)

        itens.append(
            {
                "kind": "objeto",
                "v": v_pos,
                "poly": sh_box(ua, z_top - h_l, ub, z_top),
                "camada": "objetos",
                "chave_oculta": "objetos",
                "opaco": False,
                "obj": il,
            }
        )

    return itens


# ==============================================================================
# EXPORTADOR DXF 1:1: PLANTA DE FORRO & LUMINOTÉCNICO
# ==============================================================================

def exportar_planta_forro_luminotecnico_dxf(dados: dict, cfg_global: dict) -> bytes:
    """Exporta Planta de Forro (gesso, sancas, cortineiros) + Pontos de Iluminação + Quadro de Luminárias em DXF 1:1."""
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
        ("ARQ_GESSO_CONTORNO", 6, 25, "CONTINUOUS"),
        ("ARQ_GESSO_SANCA", 141, 18, lt_dash),
        ("LUM_LED_INDIRETO", 40, 20, lt_dash),
        ("LUM_PONTOS", 2, 20, "CONTINUOUS"),
        ("LUM_TEXTOS", 7, 15, "CONTINUOUS"),
    ]:
        if nome not in doc.layers:
            doc.layers.add(nome, color=cor, lineweight=lw, linetype=lt)

    for w in dados.get("paredes", []):
        msp.add_line((w["x1"], w["y1"]), (w["x2"], w["y2"]), dxfattribs={"layer": "ARQ_PAREDES_BASE"})

    amb_por_nome = {a["nome"]: a for a in dados.get("ambientes", [])}
    for amb in dados.get("ambientes", []):
        if len(amb.get("poligono", [])) >= 4 and amb.get("tem_gesso", True):
            msp.add_lwpolyline(amb["poligono"], close=True, dxfattribs={"layer": "ARQ_GESSO_CONTORNO"})
            msp.add_text(
                f"{amb['nome']} | FORRO H={float(amb.get('altura_gesso', 2.70)):.2f}m",
                dxfattribs={"layer": "LUM_TEXTOS", "height": 0.11},
            ).set_placement((float(amb["cx"]) - 0.55, float(amb["cy"])))

    for g_in in dados.get("gesso_complexo", []):
        g = normalizar_gesso_complexo(dict(g_in))
        if not g["ativo"]:
            continue
        amb = amb_por_nome.get(g["ambiente"])
        if not amb:
            continue
        _, segs_led = calcular_perimetro_led_gesso(g, amb)
        for p1, p2 in segs_led:
            msp.add_line(p1, p2, dxfattribs={"layer": "LUM_LED_INDIRETO"})
        bx0, by0, bx1, by1 = amb["bounds"]
        rec = min(max(0.06, g["largura_faixa"]), min(bx1 - bx0, by1 - by0) * 0.35)
        if g["tipo_gesso"] != "Cortineiro Iluminado" and (bx1 - bx0) > 2 * rec + 0.1 and (by1 - by0) > 2 * rec + 0.1:
            msp.add_lwpolyline(
                [(bx0 + rec, by0 + rec), (bx1 - rec, by0 + rec), (bx1 - rec, by1 - rec), (bx0 + rec, by1 - rec)],
                close=True,
                dxfattribs={"layer": "ARQ_GESSO_SANCA"},
            )
        msp.add_text(
            f"{g['id']} {g['tipo_gesso']} H={g['altura_forro_m']:.2f}m",
            dxfattribs={"layer": "LUM_TEXTOS", "height": 0.085},
        ).set_placement((bx0 + 0.12, by1 - 0.18))

    for il_in in dados.get("iluminacao", []):
        il = normalizar_ponto_iluminacao(dict(il_in))
        if not il["ativo"]:
            continue
        spec = CATALOGO_LUMINARIAS.get(il["modelo"], CATALOGO_LUMINARIAS[OPCOES_LUMINARIAS[0]])
        cx, cy = il["cx"], il["cy"]
        if il["linear"]:
            p1, p2 = segmento_luminaria_linear(il)
            msp.add_line(p1, p2, dxfattribs={"layer": "LUM_LED_INDIRETO"})
        else:
            r = max(0.06, float(spec.get("diametro_m", 0.10)) / 2.0)
            if spec.get("forma") in ("quadrado", "retangular"):
                msp.add_lwpolyline([(cx - r, cy - r), (cx + r, cy - r), (cx + r, cy + r), (cx - r, cy + r)], close=True, dxfattribs={"layer": "LUM_PONTOS"})
            else:
                msp.add_circle((cx, cy), radius=r, dxfattribs={"layer": "LUM_PONTOS"})
                msp.add_line((cx - r, cy), (cx + r, cy), dxfattribs={"layer": "LUM_PONTOS"})
                msp.add_line((cx, cy - r), (cx, cy + r), dxfattribs={"layer": "LUM_PONTOS"})
        msp.add_text(
            f"{il['id']} ({il['circuito']})",
            dxfattribs={"layer": "LUM_TEXTOS", "height": 0.07},
        ).set_placement((cx + 0.08, cy + 0.06))

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")
