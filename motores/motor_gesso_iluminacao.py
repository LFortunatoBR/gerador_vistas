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
        "acabamento": "Chapa ST 12,5/15mm + Perfil F530 + Pintura PVA Branco Neve",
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
    g["acabamento"] = str(g.get("acabamento") or "Chapa ST 12,5/15mm + Perfil F530 + Pintura PVA Branco Neve").strip()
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


# ==============================================================================
# QUADRO EXECUTIVO DE GESSO + CORTES CONSTRUTIVOS SVG + PRANCHA DXF (GESSEIRO)
# ==============================================================================

def _coletar_itens_gesso_executivo(dados: dict, cfg_global: dict, incluir_forros_simples: bool = True) -> list[dict]:
    """
    Monta lista unificada de todos os tipos/detalhes de gesso no projeto para o gesseiro:
    - Todos os itens ativos de `gesso_complexo` (sancas, tabicas, cortineiros, rasgos, nuvens)
    - Opcionalmente, os forros de gesso lisos (`1,5 cm`) dos ambientes que possuem `tem_gesso=True`
      e ainda não possuem um registro em `gesso_complexo`.
    """
    z_laje = float(cfg_global.get("nivel_laje_sup", 2.90))
    z_piso_base = float(cfg_global.get("nivel_piso_base", 0.0))
    amb_por_nome = {a["nome"]: a for a in dados.get("ambientes", [])}
    ambs_com_complexo = set()
    itens = []

    for idx, g_in in enumerate(dados.get("gesso_complexo", []), start=1):
        g = normalizar_gesso_complexo(dict(g_in), idx=idx)
        if not g.get("ativo", True):
            continue
        amb = amb_por_nome.get(g["ambiente"], {})
        ambs_com_complexo.add(g["ambiente"])
        z_p = float(amb.get("nivel_piso", z_piso_base))
        alt_forro = float(g.get("altura_forro_m", amb.get("altura_gesso", 2.70)))
        esp_g = float(amb.get("espessura_gesso", 0.015))
        comp_led, _ = calcular_perimetro_led_gesso(g, amb if amb else None)
        rebaixo_total = max(0.05, z_laje - (z_p + alt_forro))
        tipo_g = str(g["tipo_gesso"])
        larg_f = float(g.get("largura_faixa", 0.35))
        alt_t = float(g.get("altura_testeira", 0.15))
        reb_det = alt_t if any(k in tipo_g for k in ("Sanca", "Ilha", "Nuvem", "Rasgo")) else 0.0
        tem_led = bool(g.get("tem_led_indireto", False))
        pot_wm = float(g.get("potencia_led_wm", 14.0))
        tens_l = str(g.get("tensao_led", "24V"))
        temp_l = str(g.get("temp_cor_led", "3000K (Branco Quente)"))

        itens.append(
            {
                "id": g["id"],
                "ambiente": g["ambiente"] or "-",
                "tipo": tipo_g,
                "area_m2": round(float(amb.get("area", 0.0)), 2),
                "pd_forro_m": round(alt_forro, 2),
                "rebaixo_laje_m": round(rebaixo_total, 2),
                "rebaixo_detalhe_m": round(reb_det, 3),
                "largura_faixa_m": round(larg_f, 3),
                "altura_testeira_m": round(alt_t, 3),
                "espessura_placa_mm": int(round(esp_g * 1000)),
                "lado_cortineiro": str(g.get("lado_cortineiro", "Norte (+Y)")),
                "tem_led": tem_led,
                "comp_led_m": round(comp_led, 2) if tem_led else 0.0,
                "led_spec": f"{pot_wm:.0f}W/m {tens_l} • {temp_l}" if tem_led else "Sem LED",
                "acabamento": g.get("acabamento") or "Chapa ST 12,5/15mm + Perfil F530 + Pintura PVA Branco Neve",
                "obs": g.get("obs") or "",
                "eh_simples": False,
            }
        )

    if incluir_forros_simples:
        cnt_s = 1
        for amb in dados.get("ambientes", []):
            if not amb.get("tem_gesso", True):
                continue
            if amb["nome"] in ambs_com_complexo:
                continue
            z_p = float(amb.get("nivel_piso", z_piso_base))
            alt_forro = float(amb.get("altura_gesso", 2.70))
            esp_g = float(amb.get("espessura_gesso", 0.015))
            rebaixo_total = max(0.05, z_laje - (z_p + alt_forro))
            itens.append(
                {
                    "id": f"GF{cnt_s:02d}",
                    "ambiente": amb["nome"],
                    "tipo": "Forro Liso Tabicado (1,5 cm)",
                    "area_m2": round(float(amb.get("area", 0.0)), 2),
                    "pd_forro_m": round(alt_forro, 2),
                    "rebaixo_laje_m": round(rebaixo_total, 2),
                    "rebaixo_detalhe_m": 0.00,
                    "largura_faixa_m": 0.03,
                    "altura_testeira_m": 0.04,
                    "espessura_placa_mm": int(round(esp_g * 1000)),
                    "lado_cortineiro": "Todos",
                    "tem_led": False,
                    "comp_led_m": 0.0,
                    "led_spec": "Sem LED",
                    "acabamento": "Forro acartonado ST/RU + Tabica metálica 3cm + Pintura PVA Branco Fosco",
                    "obs": "Usar chapa RU (Verde) se área molhada",
                    "eh_simples": True,
                }
            )
            cnt_s += 1

    return itens


def montar_dados_quadro_gesso(
    dados: dict,
    cfg_global: dict,
    incluir_forros_simples: bool = True,
) -> tuple[list[str], list[list[str]], list[dict]]:
    """Retorna `(colunas, linhas, itens_estruturados)` do Quadro Executivo de Forros e Detalhes em Gesso."""
    itens = _coletar_itens_gesso_executivo(dados, cfg_global, incluir_forros_simples=incluir_forros_simples)
    colunas = [
        "CÓD.",
        "AMBIENTE",
        "TIPO DE GESSO / DETALHE",
        "ÁREA (m²)",
        "PD FORRO (m)",
        "REBAIXO LAJE (m)",
        "LARG. FAIXA (m)",
        "TESTEIRA (m)",
        "LED INDIRETO",
        "ACABAMENTO & OBS. P/ GESSEIRO",
    ]
    linhas = []
    for it in itens:
        led_txt = f"{it['comp_led_m']:.1f}m ({it['led_spec']})" if it["tem_led"] else "Sem LED"
        obs_txt = it["acabamento"] + (f" | Lado: {it['lado_cortineiro']}" if "Cortineiro" in it["tipo"] else "") + (f" | {it['obs']}" if it["obs"] else "")
        linhas.append(
            [
                it["id"],
                it["ambiente"],
                it["tipo"],
                f"{it['area_m2']:.2f}",
                f"{it['pd_forro_m']:.2f}",
                f"{it['rebaixo_laje_m']:.2f}",
                f"{it['largura_faixa_m']:.2f}",
                f"{it['altura_testeira_m']:.2f}",
                led_txt,
                obs_txt,
            ]
        )
    return colunas, linhas, itens


def gerar_svg_detalhe_gesso(
    item: dict,
    largura_px: int = 470,
    altura_px: int = 290,
    tema_escuro: bool = True,
) -> str:
    """
    Gera Corte Construtivo Esquemático em SVG de um detalhe de gesso para o gesseiro:
    mostra laje de concreto, alvenaria lateral, tirantes F530, placas de gesso (1,5 cm),
    rebaixos, testeiras, fita LED (com feixe indireto), vão de cortineiro ou tabica e todas as cotas.
    """
    import html as _html

    bg = "#0f172a" if tema_escuro else "#ffffff"
    borda = "#334155" if tema_escuro else "#cbd5e1"
    txt_pri = "#f8fafc" if tema_escuro else "#0f172a"
    txt_sec = "#94a3b8" if tema_escuro else "#475569"
    cor_conc = "#64748b" if tema_escuro else "#94a3b8"
    cor_gesso = "#e0f2fe" if tema_escuro else "#0369a1"
    cor_gesso_fill = "rgba(186, 230, 253, 0.25)" if tema_escuro else "rgba(56, 189, 248, 0.22)"
    cor_cota = "#f87171" if tema_escuro else "#dc2626"
    cor_led = "#facc15"

    tipo = str(item.get("tipo", ""))
    reb_laje = max(0.08, float(item.get("rebaixo_laje_m", 0.20)))
    reb_det = float(item.get("rebaixo_detalhe_m", 0.15))
    larg_f = max(0.03, float(item.get("largura_faixa_m", 0.35)))
    tem_led = bool(item.get("tem_led", False))

    x_par0, x_par1 = 22, 62
    y_laje0, y_laje1 = 56, 84
    y_forro_sup = 148
    y_forro_reb = min(218, y_forro_sup + max(32, int(reb_det * 240))) if reb_det > 0.01 else y_forro_sup
    x_fim = largura_px - 36

    elems = [
        f'<rect x="1" y="1" width="{largura_px - 2}" height="{altura_px - 2}" rx="8" fill="{bg}" stroke="{borda}" stroke-width="1.2"/>',
        f'<text x="14" y="20" font-family="sans-serif" font-size="11.5" font-weight="bold" fill="{txt_pri}">🏛️ {_html.escape(item["id"])} — {_html.escape(item["ambiente"])} ({_html.escape(tipo)})</text>',
        f'<text x="14" y="34" font-family="sans-serif" font-size="8.8" fill="{txt_sec}">PD Forro: {item["pd_forro_m"]:.2f}m | Rebaixo Laje: {reb_laje:.2f}m | Chapa: {item["espessura_placa_mm"]}mm | {_html.escape(item["led_spec"])}</text>',
        f'<text x="14" y="46" font-family="sans-serif" font-size="8.2" fill="#38bdf8">{_html.escape(item["acabamento"][:84])}</text>',
        f'<rect x="{x_par0}" y="{y_laje0}" width="{x_fim - x_par0}" height="{y_laje1 - y_laje0}" fill="rgba(100,116,139,0.35)" stroke="{cor_conc}" stroke-width="1.4"/>',
        f'<text x="{x_par1 + 10}" y="{y_laje0 + 18}" font-family="sans-serif" font-size="9" font-weight="bold" fill="{txt_sec}">LAJE SUPERIOR (CONCRETO)</text>',
        f'<rect x="{x_par0}" y="{y_laje1}" width="{x_par1 - x_par0}" height="{altura_px - y_laje1 - 22}" fill="rgba(148,163,184,0.22)" stroke="{cor_conc}" stroke-width="1.3"/>',
        f'<text x="{x_par0 + 20}" y="{y_laje1 + 78}" text-anchor="middle" font-family="sans-serif" font-size="8.5" fill="{txt_sec}" transform="rotate(-90 {x_par0 + 20} {y_laje1 + 78})">PAREDE</text>',
    ]

    for xt in (x_par1 + 95, x_par1 + 220, x_fim - 55):
        if xt < x_fim - 15:
            elems.append(f'<line x1="{xt}" y1="{y_laje1}" x2="{xt}" y2="{y_forro_sup}" stroke="#94a3b8" stroke-width="1.0" stroke-dasharray="3,2"/>')
            elems.append(f'<rect x="{xt - 7}" y="{y_forro_sup - 8}" width="14" height="8" fill="none" stroke="#94a3b8" stroke-width="1.0"/>')

    def _cota_v_svg(x_c, ya, yb, lbl):
        elems.append(f'<line x1="{x_c}" y1="{ya}" x2="{x_c}" y2="{yb}" stroke="{cor_cota}" stroke-width="1.0"/>')
        elems.append(f'<line x1="{x_c - 4}" y1="{ya}" x2="{x_c + 4}" y2="{ya}" stroke="{cor_cota}" stroke-width="1.0"/>')
        elems.append(f'<line x1="{x_c - 4}" y1="{yb}" x2="{x_c + 4}" y2="{yb}" stroke="{cor_cota}" stroke-width="1.0"/>')
        elems.append(f'<text x="{x_c + 6}" y="{0.5 * (ya + yb) + 3:.1f}" font-family="sans-serif" font-size="8.5" font-weight="bold" fill="{cor_cota}">{_html.escape(lbl)}</text>')

    def _cota_h_svg(xa, xb, y_c, lbl):
        elems.append(f'<line x1="{xa}" y1="{y_c}" x2="{xb}" y2="{y_c}" stroke="{cor_cota}" stroke-width="1.0"/>')
        elems.append(f'<line x1="{xa}" y1="{y_c - 4}" x2="{xa}" y2="{y_c + 4}" stroke="{cor_cota}" stroke-width="1.0"/>')
        elems.append(f'<line x1="{xb}" y1="{y_c - 4}" x2="{xb}" y2="{y_c + 4}" stroke="{cor_cota}" stroke-width="1.0"/>')
        elems.append(f'<text x="{0.5 * (xa + xb):.1f}" y="{y_c + 12}" text-anchor="middle" font-family="sans-serif" font-size="8.5" font-weight="bold" fill="{cor_cota}">{_html.escape(lbl)}</text>')

    if "Sanca Aberta" in tipo:
        x_sanca = x_par1 + 150
        elems.append(f'<rect x="{x_par1}" y="{y_forro_sup}" width="{x_fim - x_par1}" height="10" fill="{cor_gesso_fill}" stroke="{cor_gesso}" stroke-width="1.4"/>')
        elems.append(f'<rect x="{x_par1}" y="{y_forro_reb}" width="{x_sanca - x_par1}" height="10" fill="{cor_gesso_fill}" stroke="{cor_gesso}" stroke-width="1.5"/>')
        elems.append(f'<rect x="{x_sanca - 10}" y="{y_forro_reb - 24}" width="10" height="24" fill="{cor_gesso_fill}" stroke="{cor_gesso}" stroke-width="1.5"/>')
        if tem_led:
            elems.append(f'<rect x="{x_sanca - 18}" y="{y_forro_reb - 7}" width="7" height="7" fill="{cor_led}" stroke="#ca8a04" stroke-width="1"/>')
            elems.append(f'<line x1="{x_sanca - 14}" y1="{y_forro_reb - 10}" x2="{x_sanca + 28}" y2="{y_forro_sup + 14}" stroke="{cor_led}" stroke-width="1.2" stroke-dasharray="3,2"/>')
            elems.append(f'<text x="{x_sanca + 32}" y="{y_forro_sup + 26}" font-family="sans-serif" font-size="8.5" fill="{cor_led}">FITA LED INDIRETA</text>')
        _cota_h_svg(x_par1, x_sanca, y_forro_reb + 24, f"Faixa Sanca {larg_f:.2f}m")
        _cota_v_svg(x_sanca + 12, y_forro_sup + 10, y_forro_reb + 10, f"Test. {item['altura_testeira_m']:.2f}m")
        _cota_v_svg(x_fim - 55, y_laje1, y_forro_sup, f"{reb_laje:.2f}m")

    elif "Sanca Fechada" in tipo:
        x_sanca = x_par1 + 150
        elems.append(f'<rect x="{x_sanca}" y="{y_forro_sup}" width="{x_fim - x_sanca}" height="10" fill="{cor_gesso_fill}" stroke="{cor_gesso}" stroke-width="1.4"/>')
        elems.append(f'<rect x="{x_par1}" y="{y_forro_reb}" width="{x_sanca - x_par1 + 10}" height="10" fill="{cor_gesso_fill}" stroke="{cor_gesso}" stroke-width="1.5"/>')
        elems.append(f'<rect x="{x_sanca}" y="{y_forro_sup}" width="10" height="{y_forro_reb - y_forro_sup + 10}" fill="{cor_gesso_fill}" stroke="{cor_gesso}" stroke-width="1.5"/>')
        _cota_h_svg(x_par1, x_sanca + 10, y_forro_reb + 24, f"Faixa Rebaixada {larg_f:.2f}m")
        _cota_v_svg(x_sanca + 18, y_forro_sup + 10, y_forro_reb + 10, f"Test. {item['altura_testeira_m']:.2f}m")
        _cota_v_svg(x_fim - 55, y_laje1, y_forro_sup, f"{reb_laje:.2f}m")

    elif "Invertida" in tipo or "Tabica" in tipo:
        x_rec = x_par1 + 78
        elems.append(f'<rect x="{x_rec}" y="{y_forro_reb}" width="{x_fim - x_rec}" height="10" fill="{cor_gesso_fill}" stroke="{cor_gesso}" stroke-width="1.5"/>')
        elems.append(f'<rect x="{x_rec}" y="{y_forro_reb - 24}" width="10" height="24" fill="{cor_gesso_fill}" stroke="{cor_gesso}" stroke-width="1.5"/>')
        if tem_led:
            elems.append(f'<rect x="{x_rec + 11}" y="{y_forro_reb - 7}" width="7" height="7" fill="{cor_led}" stroke="#ca8a04" stroke-width="1"/>')
            elems.append(f'<line x1="{x_rec + 8}" y1="{y_forro_reb - 10}" x2="{x_par1 + 8}" y2="{y_forro_reb + 32}" stroke="{cor_led}" stroke-width="1.2" stroke-dasharray="3,2"/>')
            elems.append(f'<text x="{x_par1 + 8}" y="{y_forro_reb - 32}" font-family="sans-serif" font-size="8.2" fill="{cor_led}">LED P/ PAREDE</text>')
        _cota_h_svg(x_par1, x_rec, y_forro_reb + 24, f"Recuo {larg_f:.2f}m")
        _cota_v_svg(x_fim - 55, y_laje1, y_forro_reb, f"{reb_laje:.2f}m")

    elif "Cortineiro" in tipo:
        x_cort = x_par1 + 108
        elems.append(f'<rect x="{x_cort}" y="{y_forro_reb}" width="{x_fim - x_cort}" height="10" fill="{cor_gesso_fill}" stroke="{cor_gesso}" stroke-width="1.5"/>')
        elems.append(f'<rect x="{x_cort}" y="{y_laje1}" width="10" height="{y_forro_reb - y_laje1 + 10}" fill="{cor_gesso_fill}" stroke="{cor_gesso}" stroke-width="1.5"/>')
        elems.append(f'<rect x="{x_par1 + 24}" y="{y_laje1}" width="18" height="6" fill="#cbd5e1"/>')
        elems.append(f'<path d="M {x_par1 + 33} {y_laje1 + 6} Q {x_par1 + 26} {y_forro_reb} {x_par1 + 34} {altura_px - 24}" fill="none" stroke="#94a3b8" stroke-width="1.6" stroke-dasharray="4,2"/>')
        elems.append(f'<text x="{x_par1 + 48}" y="{y_laje1 + 40}" font-family="sans-serif" font-size="8" fill="{txt_sec}">CORTINA</text>')
        if tem_led:
            elems.append(f'<rect x="{x_cort - 8}" y="{y_forro_reb - 2}" width="7" height="7" fill="{cor_led}" stroke="#ca8a04" stroke-width="1"/>')
            elems.append(f'<line x1="{x_cort - 5}" y1="{y_forro_reb + 8}" x2="{x_par1 + 34}" y2="{y_forro_reb + 42}" stroke="{cor_led}" stroke-width="1.2" stroke-dasharray="3,2"/>')
        _cota_h_svg(x_par1, x_cort, y_forro_reb + 26, f"Vão Cortineiro {larg_f:.2f}m")
        _cota_v_svg(x_cort + 18, y_laje1, y_forro_reb + 10, f"Alt. {reb_laje:.2f}m")

    elif "Rasgo" in tipo:
        x_r0, x_r1 = x_par1 + 125, x_par1 + 175
        elems.append(f'<rect x="{x_par1}" y="{y_forro_sup}" width="{x_r0 - x_par1}" height="10" fill="{cor_gesso_fill}" stroke="{cor_gesso}" stroke-width="1.5"/>')
        elems.append(f'<rect x="{x_r1}" y="{y_forro_sup}" width="{x_fim - x_r1}" height="10" fill="{cor_gesso_fill}" stroke="{cor_gesso}" stroke-width="1.5"/>')
        elems.append(f'<polyline points="{x_r0},{y_forro_sup} {x_r0},{y_forro_sup - 26} {x_r1},{y_forro_sup - 26} {x_r1},{y_forro_sup}" fill="none" stroke="{cor_gesso}" stroke-width="1.5"/>')
        if tem_led:
            elems.append(f'<rect x="{x_r0 + 8}" y="{y_forro_sup - 24}" width="{x_r1 - x_r0 - 16}" height="6" fill="{cor_led}" stroke="#ca8a04" stroke-width="1"/>')
            elems.append(f'<text x="{x_r1 + 10}" y="{y_forro_sup - 12}" font-family="sans-serif" font-size="8.2" fill="{cor_led}">PERFIL / FITA LED</text>')
        _cota_h_svg(x_r0, x_r1, y_forro_sup + 28, f"Rasgo {larg_f:.2f}m")
        _cota_v_svg(x_fim - 55, y_laje1, y_forro_sup, f"{reb_laje:.2f}m")

    elif "Ilha" in tipo or "Nuvem" in tipo:
        x_i0, x_i1 = x_par1 + 70, x_fim - 70
        elems.append(f'<rect x="{x_par1}" y="{y_forro_sup}" width="{x_fim - x_par1}" height="10" fill="{cor_gesso_fill}" stroke="{cor_gesso}" stroke-width="1.2"/>')
        elems.append(f'<rect x="{x_i0}" y="{y_forro_reb}" width="{x_i1 - x_i0}" height="14" fill="{cor_gesso_fill}" stroke="{cor_gesso}" stroke-width="1.6"/>')
        if tem_led:
            elems.append(f'<rect x="{x_i0 + 4}" y="{y_forro_reb - 6}" width="8" height="6" fill="{cor_led}"/>')
            elems.append(f'<rect x="{x_i1 - 12}" y="{y_forro_reb - 6}" width="8" height="6" fill="{cor_led}"/>')
            elems.append(f'<text x="{0.5 * (x_i0 + x_i1):.1f}" y="{y_forro_reb - 10}" text-anchor="middle" font-family="sans-serif" font-size="8.5" fill="{cor_led}">ILHA FLUTUANTE C/ LED PERIMETRAL</text>')
        _cota_v_svg(x_i1 + 12, y_forro_sup + 10, y_forro_reb + 14, f"Test. {item['altura_testeira_m']:.2f}m")
        _cota_v_svg(x_fim - 38, y_laje1, y_forro_sup, f"{reb_laje:.2f}m")

    else:
        x_tab = x_par1 + 18
        elems.append(f'<rect x="{x_tab}" y="{y_forro_sup}" width="{x_fim - x_tab}" height="10" fill="{cor_gesso_fill}" stroke="{cor_gesso}" stroke-width="1.5"/>')
        elems.append(f'<polyline points="{x_par1},{y_forro_sup - 12} {x_tab},{y_forro_sup - 12} {x_tab},{y_forro_sup}" fill="none" stroke="#38bdf8" stroke-width="1.6"/>')
        elems.append(f'<text x="{x_tab + 12}" y="{y_forro_sup + 28}" font-family="sans-serif" font-size="8.5" fill="#38bdf8">TABICA METÁLICA PERIMETRAL (3cm)</text>')
        _cota_v_svg(x_fim - 55, y_laje1, y_forro_sup, f"Reb. {reb_laje:.2f}m")

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{largura_px}" height="{altura_px}" '
        f'viewBox="0 0 {largura_px} {altura_px}">' + "".join(elems) + "</svg>"
    )


def exportar_detalhes_gesso_dxf(
    dados: dict,
    cfg_global: dict,
    incluir_forros_simples: bool = True,
    incluir_quadro: bool = True,
    colunas: int = 2,
    escala: float = 1.0,
) -> bytes:
    """
    Exporta Prancha Executiva de Detalhamento de Gesso 1:1 em DXF para o gesseiro:
    - Quadro Executivo completo (CÓD., Ambiente, Tipo, Área, PD, Rebaixos, Largura Faixa, Testeira, LED, Acabamento)
    - Cortes Construtivos Cotados em 1:1 (Laje, Parede, Tirantes F530, Chapas de Gesso 1,5cm, Testeira, Fita LED).
    """
    import io
    import ezdxf

    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    if "DASHED" not in doc.linetypes:
        try:
            doc.linetypes.add("DASHED", pattern=[0.12, 0.08, -0.04], description="Tracejado _ _ _")
        except Exception:
            pass
    lt_dash = "DASHED" if "DASHED" in doc.linetypes else "CONTINUOUS"

    for ly, cor, lw, lt in [
        ("ARQ_GES_CONCRETO", 8, 25, "CONTINUOUS"),
        ("ARQ_GES_PLACA", 6, 25, "CONTINUOUS"),
        ("ARQ_GES_TIRANTE", 9, 13, lt_dash),
        ("ARQ_GES_LED", 2, 20, "CONTINUOUS"),
        ("ARQ_GES_COTAS", 1, 13, "CONTINUOUS"),
        ("ARQ_GES_TEXTO", 7, 18, "CONTINUOUS"),
        ("ARQ_GES_QUADRO", 8, 13, "CONTINUOUS"),
        ("ARQ_GES_TAB_BORDAS", 7, 35, "CONTINUOUS"),
        ("ARQ_GES_TAB_FUNDO", 253, 9, "CONTINUOUS"),
    ]:
        if ly not in doc.layers:
            doc.layers.add(ly, color=cor, lineweight=lw, linetype=lt)

    colunas_tab, linhas_tab, itens = montar_dados_quadro_gesso(dados, cfg_global, incluir_forros_simples=incluir_forros_simples)
    if not itens:
        stream = io.StringIO()
        doc.write(stream)
        return stream.getvalue().encode("utf-8")

    s = max(0.20, float(escala))
    x_prancha = 0.0

    if incluir_quadro:
        h_tit, h_cab, h_lin, h_rod = 0.48 * s, 0.38 * s, 0.32 * s, 0.36 * s
        largs = []
        for c_i, col in enumerate(colunas_tab):
            mc = max([len(col)] + [len(str(r[c_i])) for r in linhas_tab])
            cu = col.upper()
            if "ACABAMENTO" in cu or "OBS" in cu:
                wc = max(4.8, min(11.0, mc * 0.085 + 0.5)) * s
            elif "TIPO" in cu or "LED" in cu:
                wc = max(2.8, min(5.5, mc * 0.095 + 0.4)) * s
            elif "AMBIENTE" in cu:
                wc = max(2.0, min(4.0, mc * 0.105 + 0.4)) * s
            else:
                wc = max(1.15, mc * 0.105 + 0.30) * s
            largs.append(wc)
        ltot = sum(largs)
        yc = 0.0
        try:
            ht = msp.add_hatch(dxfattribs={"layer": "ARQ_GES_TAB_FUNDO"})
            ht.set_solid_fill()
            ht.paths.add_polyline_path([(0, yc), (ltot, yc), (ltot, yc - h_tit), (0, yc - h_tit)], is_closed=True)
        except Exception:
            pass
        msp.add_lwpolyline([(0, yc), (ltot, yc), (ltot, yc - h_tit), (0, yc - h_tit)], close=True, dxfattribs={"layer": "ARQ_GES_TAB_BORDAS"})
        msp.add_text("QUADRO EXECUTIVO DE FORROS E DETALHES EM GESSO (GESSEIRO)", dxfattribs={"layer": "ARQ_GES_TEXTO", "height": 0.16 * s}).set_placement((0.15 * s, yc - 0.32 * s))
        yc -= h_tit

        try:
            hc = msp.add_hatch(dxfattribs={"layer": "ARQ_GES_TAB_FUNDO"})
            hc.set_solid_fill()
            hc.paths.add_polyline_path([(0, yc), (ltot, yc), (ltot, yc - h_cab), (0, yc - h_cab)], is_closed=True)
        except Exception:
            pass
        msp.add_lwpolyline([(0, yc), (ltot, yc), (ltot, yc - h_cab), (0, yc - h_cab)], close=True, dxfattribs={"layer": "ARQ_GES_TAB_BORDAS"})
        xc = 0.0
        for wc, col in zip(largs, colunas_tab):
            msp.add_text(col, dxfattribs={"layer": "ARQ_GES_TEXTO", "height": 0.10 * s}).set_placement((xc + 0.07 * s, yc - 0.25 * s))
            xc += wc
        yc -= h_cab
        y_top_d = yc
        for row in linhas_tab:
            xc = 0.0
            for wc, val in zip(largs, row):
                msp.add_text(str(val)[:120], dxfattribs={"layer": "ARQ_GES_TEXTO", "height": 0.088 * s}).set_placement((xc + 0.07 * s, yc - 0.21 * s))
                xc += wc
            yc -= h_lin
            msp.add_line((0, yc), (ltot, yc), dxfattribs={"layer": "ARQ_GES_QUADRO"})
        xc = 0.0
        for wc in largs[:-1]:
            xc += wc
            msp.add_line((xc, y_top_d + h_cab), (xc, yc), dxfattribs={"layer": "ARQ_GES_QUADRO"})
        msp.add_lwpolyline([(0, y_top_d), (ltot, y_top_d), (ltot, yc), (0, yc)], close=True, dxfattribs={"layer": "ARQ_GES_TAB_BORDAS"})
        tot_led = sum(it["comp_led_m"] for it in itens)
        msp.add_lwpolyline([(0, yc), (ltot, yc), (ltot, yc - h_rod), (0, yc - h_rod)], close=True, dxfattribs={"layer": "ARQ_GES_TAB_BORDAS"})
        msp.add_text(f"TOTAL DE ITENS DE GESSO: {len(itens)} | METRAGEM ESTIMADA DE FITA LED INDIRETA: {tot_led:.2f} m", dxfattribs={"layer": "ARQ_GES_TEXTO", "height": 0.105 * s}).set_placement((0.14 * s, yc - 0.24 * s))
        x_prancha = ltot + 1.50 * s

    cel_w, cel_h = 2.60 * s, 1.85 * s
    n_cols = max(1, min(colunas, len(itens)))
    msp.add_text("CORTES CONSTRUTIVOS DE GESSO — DETALHAMENTO EXECUTIVO PARA GESSEIRO (ESC. 1:1)", dxfattribs={"layer": "ARQ_GES_TEXTO", "height": 0.15 * s}).set_placement((x_prancha, 0.25 * s))

    def _cota_v_g(ya, yb, xc, txt):
        if abs(yb - ya) < 0.01:
            return
        ht = 0.055 * s
        msp.add_line((xc, ya), (xc, yb), dxfattribs={"layer": "ARQ_GES_COTAS"})
        msp.add_line((xc - 0.03 * s, ya), (xc + 0.03 * s, ya), dxfattribs={"layer": "ARQ_GES_COTAS"})
        msp.add_line((xc - 0.03 * s, yb), (xc + 0.03 * s, yb), dxfattribs={"layer": "ARQ_GES_COTAS"})
        msp.add_text(txt, dxfattribs={"layer": "ARQ_GES_COTAS", "height": ht}).set_placement((xc + 0.04 * s, 0.5 * (ya + yb) - ht * 0.4))

    def _cota_h_g(xa, xb, yc, txt):
        if abs(xb - xa) < 0.01:
            return
        ht = 0.055 * s
        msp.add_line((xa, yc), (xb, yc), dxfattribs={"layer": "ARQ_GES_COTAS"})
        msp.add_line((xa, yc - 0.03 * s), (xa, yc + 0.03 * s), dxfattribs={"layer": "ARQ_GES_COTAS"})
        msp.add_line((xb, yc - 0.03 * s), (xb, yc + 0.03 * s), dxfattribs={"layer": "ARQ_GES_COTAS"})
        msp.add_text(txt, dxfattribs={"layer": "ARQ_GES_COTAS", "height": ht}).set_placement((0.5 * (xa + xb) - len(txt) * ht * 0.28, yc - 0.09 * s))

    for idx, it in enumerate(itens):
        col, lin = idx % n_cols, idx // n_cols
        cx0, cy_top = x_prancha + col * cel_w, -lin * cel_h
        cy_bot = cy_top - cel_h
        msp.add_lwpolyline([(cx0, cy_top), (cx0 + cel_w, cy_top), (cx0 + cel_w, cy_bot), (cx0, cy_bot)], close=True, dxfattribs={"layer": "ARQ_GES_QUADRO"})

        msp.add_text(f"{it['id']} - {it['ambiente']} | {it['tipo']}", dxfattribs={"layer": "ARQ_GES_TEXTO", "height": 0.085 * s}).set_placement((cx0 + 0.10 * s, cy_top - 0.18 * s))
        msp.add_text(f"PD={it['pd_forro_m']:.2f}m | Reb.Laje={it['rebaixo_laje_m']:.2f}m | {it['led_spec']}", dxfattribs={"layer": "ARQ_GES_TEXTO", "height": 0.058 * s}).set_placement((cx0 + 0.10 * s, cy_top - 0.30 * s))

        x_p0 = cx0 + 0.18 * s
        x_p1 = x_p0 + 0.15 * s
        x_dir = cx0 + cel_w - 0.50 * s
        y_lj_top = cy_top - 0.42 * s
        y_lj_bot = y_lj_top - 0.12 * s
        reb_l = min(0.55, max(0.10, it["rebaixo_laje_m"])) * s
        reb_d = min(0.35, max(0.0, it["rebaixo_detalhe_m"])) * s
        larg_f = min(0.85, max(0.03, it["largura_faixa_m"])) * s
        alt_t = min(0.25, max(0.04, it["altura_testeira_m"])) * s
        esp_g = max(0.015, it["espessura_placa_mm"] / 1000.0) * s

        msp.add_lwpolyline([(x_p0, y_lj_top), (x_dir, y_lj_top), (x_dir, y_lj_bot), (x_p0, y_lj_bot)], close=True, dxfattribs={"layer": "ARQ_GES_CONCRETO"})
        msp.add_lwpolyline([(x_p0, y_lj_bot), (x_p1, y_lj_bot), (x_p1, cy_bot + 0.22 * s), (x_p0, cy_bot + 0.22 * s)], close=True, dxfattribs={"layer": "ARQ_GES_CONCRETO"})

        y_f0 = y_lj_bot - reb_l
        y_fr = y_f0 - reb_d
        tipo_g = it["tipo"]

        for xt in (x_p1 + 0.40 * s, x_p1 + 1.05 * s, x_dir - 0.25 * s):
            if xt < x_dir - 0.08 * s:
                msp.add_line((xt, y_lj_bot), (xt, y_f0 + esp_g), dxfattribs={"layer": "ARQ_GES_TIRANTE"})

        if "Sanca Aberta" in tipo_g:
            xs = min(x_dir - 0.35 * s, x_p1 + larg_f)
            msp.add_lwpolyline([(x_p1, y_f0), (x_dir, y_f0), (x_dir, y_f0 + esp_g), (x_p1, y_f0 + esp_g)], close=True, dxfattribs={"layer": "ARQ_GES_PLACA"})
            msp.add_lwpolyline([(x_p1, y_fr), (xs, y_fr), (xs, y_fr + esp_g), (x_p1, y_fr + esp_g)], close=True, dxfattribs={"layer": "ARQ_GES_PLACA"})
            msp.add_lwpolyline([(xs - esp_g, y_fr + esp_g), (xs, y_fr + esp_g), (xs, y_fr + esp_g + alt_t), (xs - esp_g, y_fr + esp_g + alt_t)], close=True, dxfattribs={"layer": "ARQ_GES_PLACA"})
            if it["tem_led"]:
                msp.add_lwpolyline([(xs - 3 * esp_g, y_fr + esp_g), (xs - 1.5 * esp_g, y_fr + esp_g), (xs - 1.5 * esp_g, y_fr + 2.5 * esp_g), (xs - 3 * esp_g, y_fr + 2.5 * esp_g)], close=True, dxfattribs={"layer": "ARQ_GES_LED"})
            _cota_h_g(x_p1, xs, y_fr - 0.10 * s, f"Faixa {it['largura_faixa_m']:.2f}m")
            _cota_v_g(y_fr, y_f0, xs + 0.08 * s, f"Test {it['altura_testeira_m']:.2f}m")
        elif "Sanca Fechada" in tipo_g:
            xs = min(x_dir - 0.35 * s, x_p1 + larg_f)
            msp.add_lwpolyline([(xs, y_f0), (x_dir, y_f0), (x_dir, y_f0 + esp_g), (xs, y_f0 + esp_g)], close=True, dxfattribs={"layer": "ARQ_GES_PLACA"})
            msp.add_lwpolyline([(x_p1, y_fr), (xs + esp_g, y_fr), (xs + esp_g, y_fr + esp_g), (x_p1, y_fr + esp_g)], close=True, dxfattribs={"layer": "ARQ_GES_PLACA"})
            msp.add_lwpolyline([(xs, y_fr + esp_g), (xs + esp_g, y_fr + esp_g), (xs + esp_g, y_f0 + esp_g), (xs, y_f0 + esp_g)], close=True, dxfattribs={"layer": "ARQ_GES_PLACA"})
            _cota_h_g(x_p1, xs + esp_g, y_fr - 0.10 * s, f"Faixa {it['largura_faixa_m']:.2f}m")
            _cota_v_g(y_fr, y_f0, xs + 0.08 * s, f"Test {it['altura_testeira_m']:.2f}m")
        elif "Cortineiro" in tipo_g:
            xc_c = min(x_dir - 0.45 * s, x_p1 + max(0.15 * s, larg_f))
            msp.add_lwpolyline([(xc_c, y_f0), (x_dir, y_f0), (x_dir, y_f0 + esp_g), (xc_c, y_f0 + esp_g)], close=True, dxfattribs={"layer": "ARQ_GES_PLACA"})
            msp.add_lwpolyline([(xc_c, y_f0 + esp_g), (xc_c + esp_g, y_f0 + esp_g), (xc_c + esp_g, y_lj_bot), (xc_c, y_lj_bot)], close=True, dxfattribs={"layer": "ARQ_GES_PLACA"})
            if it["tem_led"]:
                msp.add_lwpolyline([(xc_c - 2 * esp_g, y_f0 + esp_g), (xc_c - 0.5 * esp_g, y_f0 + esp_g), (xc_c - 0.5 * esp_g, y_f0 + 2.5 * esp_g), (xc_c - 2 * esp_g, y_f0 + 2.5 * esp_g)], close=True, dxfattribs={"layer": "ARQ_GES_LED"})
            _cota_h_g(x_p1, xc_c, y_f0 - 0.10 * s, f"Cortineiro {it['largura_faixa_m']:.2f}m")
        elif "Invertida" in tipo_g or "Tabica" in tipo_g:
            xr_i = min(x_dir - 0.45 * s, x_p1 + max(0.06 * s, larg_f))
            msp.add_lwpolyline([(xr_i, y_f0), (x_dir, y_f0), (x_dir, y_f0 + esp_g), (xr_i, y_f0 + esp_g)], close=True, dxfattribs={"layer": "ARQ_GES_PLACA"})
            msp.add_lwpolyline([(xr_i, y_f0 + esp_g), (xr_i + esp_g, y_f0 + esp_g), (xr_i + esp_g, y_f0 + esp_g + alt_t), (xr_i, y_f0 + esp_g + alt_t)], close=True, dxfattribs={"layer": "ARQ_GES_PLACA"})
            if it["tem_led"]:
                msp.add_lwpolyline([(xr_i + 1.5 * esp_g, y_f0 + esp_g), (xr_i + 3 * esp_g, y_f0 + esp_g), (xr_i + 3 * esp_g, y_f0 + 2.5 * esp_g), (xr_i + 1.5 * esp_g, y_f0 + 2.5 * esp_g)], close=True, dxfattribs={"layer": "ARQ_GES_LED"})
            _cota_h_g(x_p1, xr_i, y_f0 - 0.10 * s, f"Recuo {it['largura_faixa_m']:.2f}m")
        elif "Rasgo" in tipo_g:
            xr0 = x_p1 + 0.55 * s
            xr1 = min(x_dir - 0.30 * s, xr0 + max(0.08 * s, larg_f))
            msp.add_lwpolyline([(x_p1, y_f0), (xr0, y_f0), (xr0, y_f0 + esp_g), (x_p1, y_f0 + esp_g)], close=True, dxfattribs={"layer": "ARQ_GES_PLACA"})
            msp.add_lwpolyline([(xr1, y_f0), (x_dir, y_f0), (x_dir, y_f0 + esp_g), (xr1, y_f0 + esp_g)], close=True, dxfattribs={"layer": "ARQ_GES_PLACA"})
            msp.add_lwpolyline([(xr0, y_f0 + esp_g), (xr0, y_f0 + esp_g + alt_t), (xr1, y_f0 + esp_g + alt_t), (xr1, y_f0 + esp_g)], close=True, dxfattribs={"layer": "ARQ_GES_PLACA"})
            if it["tem_led"]:
                msp.add_line((xr0 + 0.02 * s, y_f0 + esp_g + alt_t - 0.015 * s), (xr1 - 0.02 * s, y_f0 + esp_g + alt_t - 0.015 * s), dxfattribs={"layer": "ARQ_GES_LED"})
            _cota_h_g(xr0, xr1, y_f0 - 0.10 * s, f"Rasgo {it['largura_faixa_m']:.2f}m")
        else:
            msp.add_lwpolyline([(x_p1 + 0.03 * s, y_f0), (x_dir, y_f0), (x_dir, y_f0 + esp_g), (x_p1 + 0.03 * s, y_f0 + esp_g)], close=True, dxfattribs={"layer": "ARQ_GES_PLACA"})

        _cota_v_g(y_f0, y_lj_bot, x_dir + 0.06 * s, f"{it['rebaixo_laje_m']:.2f}m")
        msp.add_text(it["acabamento"][:72], dxfattribs={"layer": "ARQ_GES_TEXTO", "height": 0.052 * s}).set_placement((cx0 + 0.10 * s, cy_bot + 0.08 * s))

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")
