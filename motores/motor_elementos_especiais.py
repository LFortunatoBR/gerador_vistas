"""
Motor Paramétrico de Elementos Arquitetônicos Especiais (2D Planta, 2D Cortes/Vistas & 3D BIM/IFC4):
- Escadas (Reta, em L, em U) com cálculo automático pela Fórmula de Blondel (0,63 <= 2e + p <= 0,64m) e NBR 9077;
- Rampas Acessíveis com validação automática da ABNT NBR 9050 (i <= 8,33%, patamares, corrimãos duplos);
- Piscinas (Retangular / com Prainha) em cota Z negativa com volume (L / m³), revestimento e vazão de filtragem;
- Platôs de Terreno com estimativa de movimentação de terra (Corte, Aterro e Saldo com empolamento).
"""

import math
from shapely.geometry import box

OPCOES_TIPO_ESCADA = [
    "Reta (1 Lance)",
    "Em L (2 Lances c/ Patamar)",
    "Em U (2 Lances c/ Patamar)",
]

OPCOES_SENTIDO_CURVA = ["Direita", "Esquerda"]

OPCOES_MATERIAL_ESCADA = [
    "Concreto Armado / Alvenaria",
    "Madeira Maciça (Freijó / Cumaru)",
    "Estrutura Metálica + Degraus Madeira",
]


def _tf_pt(cx: float, cy: float, ang_deg: float, lx: float, ly: float) -> tuple[float, float]:
    rad = math.radians(float(ang_deg))
    c, s = math.cos(rad), math.sin(rad)
    return (cx + lx * c - ly * s, cy + lx * s + ly * c)


def _prisma_local(cx: float, cy: float, ang_deg: float, x0: float, y0: float, x1: float, y1: float, z0: float, z1: float):
    if x1 <= x0 + 1e-4 or y1 <= y0 + 1e-4 or z1 <= z0 + 1e-4:
        return [], []
    p1 = _tf_pt(cx, cy, ang_deg, x0, y0)
    p2 = _tf_pt(cx, cy, ang_deg, x1, y0)
    p3 = _tf_pt(cx, cy, ang_deg, x1, y1)
    p4 = _tf_pt(cx, cy, ang_deg, x0, y1)
    verts = [
        (p1[0], p1[1], float(z0)), (p2[0], p2[1], float(z0)),
        (p3[0], p3[1], float(z0)), (p4[0], p4[1], float(z0)),
        (p1[0], p1[1], float(z1)), (p2[0], p2[1], float(z1)),
        (p3[0], p3[1], float(z1)), (p4[0], p4[1], float(z1)),
    ]
    quads = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (2, 3, 7, 6), (1, 2, 6, 5), (3, 0, 4, 7)]
    return verts, quads


def _prisma_inclinado_local(cx: float, cy: float, ang_deg: float, x0: float, y0: float, x1: float, y1: float, z0_a: float, z1_a: float, z0_b: float, z1_b: float):
    """Rampa inclinada ao longo do eixo +Y local (de y0 com cotas z0_a..z1_a até y1 com cotas z0_b..z1_b)."""
    if x1 <= x0 + 1e-4 or y1 <= y0 + 1e-4:
        return [], []
    p1 = _tf_pt(cx, cy, ang_deg, x0, y0)
    p2 = _tf_pt(cx, cy, ang_deg, x1, y0)
    p3 = _tf_pt(cx, cy, ang_deg, x1, y1)
    p4 = _tf_pt(cx, cy, ang_deg, x0, y1)
    verts = [
        (p1[0], p1[1], float(z0_a)), (p2[0], p2[1], float(z0_a)),
        (p3[0], p3[1], float(z0_b)), (p4[0], p4[1], float(z0_b)),
        (p1[0], p1[1], float(z1_a)), (p2[0], p2[1], float(z1_a)),
        (p3[0], p3[1], float(z1_b)), (p4[0], p4[1], float(z1_b)),
    ]
    quads = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (2, 3, 7, 6), (1, 2, 6, 5), (3, 0, 4, 7)]
    return verts, quads


# ==============================================================================
# 1. ESCADAS PARAMÉTRICAS (FÓRMULA DE BLONDEL + NBR 9077)
# ==============================================================================

def calcular_metricas_escada(esc: dict) -> dict:
    desnivel = max(0.30, float(esc.get("desnivel_m", 3.02)))
    n_deg = int(esc.get("num_degraus", 0) or 0)
    if n_deg <= 1:
        n_deg = max(2, int(round(desnivel / 0.178)))
    espelho = desnivel / float(n_deg)
    piso = float(esc.get("piso_m", 0.28) or 0.28)
    if bool(esc.get("auto_blondel", True)):
        piso = max(0.25, min(0.34, round(0.635 - 2.0 * espelho, 3)))
    blondel = 2.0 * espelho + piso
    ok_e = 0.155 <= espelho <= 0.190
    ok_p = 0.250 <= piso <= 0.340
    ok_b = 0.620 <= blondel <= 0.650
    ok_larg = float(esc.get("largura_m", 1.10)) >= 0.90

    if ok_e and ok_p and ok_b and ok_larg:
        status = "🟢 Conforme Blondel / NBR 9077"
    elif (0.145 <= espelho <= 0.200) and (0.60 <= blondel <= 0.67):
        status = "🟡 Aceitável (Ajuste Fino)"
    else:
        status = "🔴 Fora da Norma (Revisar Degraus/Piso)"

    larg = max(0.60, float(esc.get("largura_m", 1.10)))
    tipo = str(esc.get("tipo", OPCOES_TIPO_ESCADA[0]))
    if tipo == "Reta (1 Lance)":
        comp_x, comp_y = larg, n_deg * piso
    elif tipo == "Em L (2 Lances c/ Patamar)":
        n1 = max(1, n_deg // 2)
        n2 = max(1, n_deg - n1 - 1)
        comp_x = larg + n2 * piso
        comp_y = n1 * piso + larg
    else:  # Em U
        n1 = max(1, n_deg // 2)
        n2 = max(1, n_deg - n1 - 1)
        folga = float(esc.get("folga_u_m", 0.10))
        comp_x = 2.0 * larg + folga
        comp_y = max(n1, n2) * piso + larg

    return {
        "desnivel_m": round(desnivel, 3),
        "num_degraus": n_deg,
        "espelho_m": round(espelho, 4),
        "piso_m": round(piso, 4),
        "blondel_m": round(blondel, 4),
        "largura_m": round(larg, 3),
        "comp_x": round(comp_x, 3),
        "comp_y": round(comp_y, 3),
        "status": status,
        "conforme": ok_e and ok_p and ok_b and ok_larg,
    }


def normalizar_escada(e: dict, idx: int = 1) -> dict:
    e["id"] = str(e.get("id") or f"ESC{idx:02d}").strip().upper()
    e["ativo"] = bool(e.get("ativo", True))
    e["nome"] = str(e.get("nome") or f"Escada {idx:02d}")[:36]
    e["tipo"] = e.get("tipo") if e.get("tipo") in OPCOES_TIPO_ESCADA else OPCOES_TIPO_ESCADA[0]
    e["sentido_curva"] = e.get("sentido_curva") if e.get("sentido_curva") in OPCOES_SENTIDO_CURVA else "Direita"
    e["material"] = e.get("material") if e.get("material") in OPCOES_MATERIAL_ESCADA else OPCOES_MATERIAL_ESCADA[0]
    e["cx"] = round(float(e.get("cx", 2.0)), 3)
    e["cy"] = round(float(e.get("cy", 2.0)), 3)
    e["z_base"] = round(float(e.get("z_base", 0.0)), 3)
    e["desnivel_m"] = round(max(0.30, min(8.0, float(e.get("desnivel_m", 3.02)))), 3)
    e["largura_m"] = round(max(0.60, min(4.0, float(e.get("largura_m", 1.10)))), 3)
    e["auto_blondel"] = bool(e.get("auto_blondel", True))
    e["num_degraus"] = max(0, min(60, int(e.get("num_degraus", 0) or 0)))
    e["piso_m"] = round(max(0.22, min(0.40, float(e.get("piso_m", 0.28)))), 3)
    e["folga_u_m"] = round(max(0.0, min(1.50, float(e.get("folga_u_m", 0.10)))), 3)
    e["rotacao_graus"] = round(float(e.get("rotacao_graus", 0.0)) % 360.0, 1)
    e["tem_guarda_corpo"] = bool(e.get("tem_guarda_corpo", True))
    e["ambiente"] = str(e.get("ambiente") or "")
    return e


def _degraus_locais_escada(e: dict) -> tuple[list[tuple], list[tuple]]:
    """Retorna `(caixas_degraus, caixas_guarda_corpo)` em coordenadas locais `(x0, y0, x1, y1, z0, z1)`."""
    m = calcular_metricas_escada(e)
    n_deg = m["num_degraus"]
    eh = m["espelho_m"]
    p = m["piso_m"]
    w = m["largura_m"]
    z0_b = float(e["z_base"])
    tipo = e["tipo"]
    sgn = 1.0 if e.get("sentido_curva", "Direita") == "Direita" else -1.0
    caixas = []
    gcs = []
    h_gc = 1.05

    def add_box_ord(xa, ya, xb, yb, za, zb, alvo):
        alvo.append((min(xa, xb), min(ya, yb), max(xa, xb), max(ya, yb), za, zb))

    if tipo == "Reta (1 Lance)":
        for k in range(n_deg):
            yk0, yk1 = k * p, (k + 1) * p
            zk0 = z0_b + max(0.0, (k - 1) * eh)
            zk1 = z0_b + (k + 1) * eh
            add_box_ord(0.0, yk0, w, yk1, zk0, zk1, caixas)
            if e.get("tem_guarda_corpo", True):
                add_box_ord(0.0, yk0, 0.04, yk1, zk1, zk1 + h_gc, gcs)
                add_box_ord(w - 0.04, yk0, w, yk1, zk1, zk1 + h_gc, gcs)
    elif tipo == "Em L (2 Lances c/ Patamar)":
        n1 = max(1, n_deg // 2)
        for k in range(n1):
            zk0 = z0_b + max(0.0, (k - 1) * eh)
            zk1 = z0_b + (k + 1) * eh
            add_box_ord(0.0, k * p, w, (k + 1) * p, zk0, zk1, caixas)
            if e.get("tem_guarda_corpo", True):
                add_box_ord(w - 0.04 if sgn > 0 else 0.0, k * p, w if sgn > 0 else 0.04, (k + 1) * p, zk1, zk1 + h_gc, gcs)
        # Patamar
        z_pat = z0_b + (n1 + 1) * eh
        y_pat0, y_pat1 = n1 * p, n1 * p + w
        add_box_ord(0.0, y_pat0, w, y_pat1, max(z0_b, z_pat - 0.16), z_pat, caixas)
        # 2º Lance perpendicular
        n2 = max(1, n_deg - n1 - 1)
        for j in range(n2):
            xk0 = (w + j * p) if sgn > 0 else (-j * p)
            xk1 = (w + (j + 1) * p) if sgn > 0 else (-(j + 1) * p)
            zj0 = z_pat + max(0.0, (j - 1) * eh)
            zj1 = z_pat + (j + 1) * eh
            add_box_ord(xk0, y_pat0, xk1, y_pat1, zj0, zj1, caixas)
            if e.get("tem_guarda_corpo", True):
                add_box_ord(xk0, y_pat0, xk1, y_pat0 + 0.04, zj1, zj1 + h_gc, gcs)
    else:  # Em U
        n1 = max(1, n_deg // 2)
        folga = float(e.get("folga_u_m", 0.10))
        for k in range(n1):
            zk0 = z0_b + max(0.0, (k - 1) * eh)
            zk1 = z0_b + (k + 1) * eh
            add_box_ord(0.0, k * p, w, (k + 1) * p, zk0, zk1, caixas)
            if e.get("tem_guarda_corpo", True):
                gx = (w - 0.04) if sgn > 0 else 0.0
                add_box_ord(gx, k * p, gx + 0.04, (k + 1) * p, zk1, zk1 + h_gc, gcs)
        # Patamar completo conectando os 2 lances
        z_pat = z0_b + (n1 + 1) * eh
        y_pat0, y_pat1 = n1 * p, n1 * p + w
        x_p_fim = (2.0 * w + folga) if sgn > 0 else (-w - folga)
        add_box_ord(0.0 if sgn > 0 else x_p_fim, y_pat0, x_p_fim if sgn > 0 else w, y_pat1, max(z0_b, z_pat - 0.16), z_pat, caixas)
        # 2º Lance voltando (-Y)
        n2 = max(1, n_deg - n1 - 1)
        x2_a = (w + folga) if sgn > 0 else (-w - folga)
        x2_b = (2.0 * w + folga) if sgn > 0 else (-folga)
        for j in range(n2):
            yj1 = y_pat0 - j * p
            yj0 = y_pat0 - (j + 1) * p
            zj0 = z_pat + max(0.0, (j - 1) * eh)
            zj1 = z_pat + (j + 1) * eh
            add_box_ord(x2_a, yj0, x2_b, yj1, zj0, zj1, caixas)
            if e.get("tem_guarda_corpo", True):
                gx2 = x2_a if sgn > 0 else (x2_b - 0.04)
                add_box_ord(gx2, yj0, gx2 + 0.04, yj1, zj1, zj1 + h_gc, gcs)
    return caixas, gcs


# ==============================================================================
# 2. RAMPAS ACESSÍVEIS (ABNT NBR 9050)
# ==============================================================================

def calcular_metricas_rampa(r: dict) -> dict:
    desn = max(0.05, float(r.get("desnivel_m", 0.50)))
    inc_pct = max(1.0, min(25.0, float(r.get("inclinacao_pct", 8.33))))
    larg = max(0.80, float(r.get("largura_m", 1.20)))
    comp_rampa = desn / (inc_pct / 100.0)
    # NBR 9050: desnível máximo por segmento = 0,80m para i até 8,33% (patamar 1,20m entre segmentos)
    n_seg = max(1, int(math.ceil(desn / 0.80)))
    n_pat = max(0, n_seg - 1)
    comp_total = comp_rampa + n_pat * 1.20

    ok_i = inc_pct <= 8.34
    ok_l = larg >= 1.20
    if ok_i and ok_l:
        status = "🟢 Conforme NBR 9050 (Acessível)"
    elif inc_pct <= 10.0 and larg >= 1.00:
        status = "🟡 Reforma (Limite Excepcional NBR 9050)"
    else:
        status = "🔴 Fora da NBR 9050 (i > 8,33% ou L < 1,20m)"

    return {
        "desnivel_m": round(desn, 3),
        "inclinacao_pct": round(inc_pct, 2),
        "largura_m": round(larg, 3),
        "comp_rampa_m": round(comp_rampa, 2),
        "n_patamares": n_pat,
        "comp_total_m": round(comp_total, 2),
        "status": status,
        "conforme": ok_i and ok_l,
    }


def normalizar_rampa(r: dict, idx: int = 1) -> dict:
    r["id"] = str(r.get("id") or f"RMP{idx:02d}").strip().upper()
    r["ativo"] = bool(r.get("ativo", True))
    r["nome"] = str(r.get("nome") or f"Rampa {idx:02d}")[:36]
    r["cx"] = round(float(r.get("cx", 2.0)), 3)
    r["cy"] = round(float(r.get("cy", 0.0)), 3)
    r["z_base"] = round(float(r.get("z_base", -0.50)), 3)
    r["desnivel_m"] = round(max(0.05, min(6.0, float(r.get("desnivel_m", 0.50)))), 3)
    r["inclinacao_pct"] = round(max(1.0, min(25.0, float(r.get("inclinacao_pct", 8.33)))), 2)
    r["largura_m"] = round(max(0.80, min(6.0, float(r.get("largura_m", 1.20)))), 3)
    r["rotacao_graus"] = round(float(r.get("rotacao_graus", 0.0)) % 360.0, 1)
    r["tem_corrimao"] = bool(r.get("tem_corrimao", True))
    return r


# ==============================================================================
# 3. PISCINAS & PLATÔS DE TERRENO (CORTE / ATERRO)
# ==============================================================================

def normalizar_piscina(p: dict, idx: int = 1) -> dict:
    p["id"] = str(p.get("id") or f"PISC{idx:02d}").strip().upper()
    p["ativo"] = bool(p.get("ativo", True))
    p["nome"] = str(p.get("nome") or f"Piscina {idx:02d}")[:36]
    p["cx"] = round(float(p.get("cx", 5.0)), 3)
    p["cy"] = round(float(p.get("cy", -3.0)), 3)
    p["z_borda"] = round(float(p.get("z_borda", -0.15)), 3)
    p["comprimento_m"] = round(max(1.5, min(30.0, float(p.get("comprimento_m", 6.0)))), 2)
    p["largura_m"] = round(max(1.2, min(20.0, float(p.get("largura_m", 3.0)))), 2)
    p["profundidade_m"] = round(max(0.40, min(3.0, float(p.get("profundidade_m", 1.40)))), 2)
    p["tem_prainha"] = bool(p.get("tem_prainha", True))
    p["comp_prainha_m"] = round(max(0.0, min(6.0, float(p.get("comp_prainha_m", 1.50)))), 2)
    p["prof_prainha_m"] = round(max(0.15, min(0.60, float(p.get("prof_prainha_m", 0.30)))), 2)
    p["borda_m"] = round(max(0.15, min(1.50, float(p.get("borda_m", 0.35)))), 2)
    p["rotacao_graus"] = round(float(p.get("rotacao_graus", 0.0)) % 360.0, 1)
    return p


def calcular_metricas_piscina(p: dict) -> dict:
    L, W, P = float(p["comprimento_m"]), float(p["largura_m"]), float(p["profundidade_m"])
    c_pr = min(L * 0.45, float(p["comp_prainha_m"])) if p.get("tem_prainha") else 0.0
    p_pr = float(p["prof_prainha_m"]) if c_pr > 0 else 0.0
    vol_m3 = (L - c_pr) * W * P + c_pr * W * p_pr
    vol_l = vol_m3 * 1000.0
    area_espelho = L * W
    area_revest = area_espelho + 2.0 * (L + W) * P
    vazao_m3h = vol_m3 / 6.0  # Recirculação NBR 10339 (residencial 6h)
    return {
        "area_espelho_m2": round(area_espelho, 2),
        "volume_m3": round(vol_m3, 2),
        "volume_litros": int(round(vol_l)),
        "area_revestimento_m2": round(area_revest, 2),
        "vazao_filtro_m3h": round(vazao_m3h, 2),
    }


def normalizar_plato_terreno(t: dict, idx: int = 1) -> dict:
    t["id"] = str(t.get("id") or f"TER{idx:02d}").strip().upper()
    t["ativo"] = bool(t.get("ativo", True))
    t["nome"] = str(t.get("nome") or f"Platô Terreno {idx:02d}")[:36]
    t["cx"] = round(float(t.get("cx", 5.0)), 3)
    t["cy"] = round(float(t.get("cy", 4.0)), 3)
    t["largura_m"] = round(max(1.0, min(100.0, float(t.get("largura_m", 15.0)))), 2)
    t["comprimento_m"] = round(max(1.0, min(100.0, float(t.get("comprimento_m", 25.0)))), 2)
    t["z_natural"] = round(float(t.get("z_natural", -0.40)), 3)
    t["z_projeto"] = round(float(t.get("z_projeto", -0.15)), 3)
    t["rotacao_graus"] = round(float(t.get("rotacao_graus", 0.0)) % 360.0, 1)
    return t


def calcular_movimento_terra(dados: dict) -> dict:
    corte_m3 = 0.0
    aterro_m3 = 0.0
    linhas = []
    for i, t_raw in enumerate(dados.get("terreno_platos", []), start=1):
        t = normalizar_plato_terreno(dict(t_raw), idx=i)
        if not t["ativo"]:
            continue
        area = t["largura_m"] * t["comprimento_m"]
        dz = t["z_projeto"] - t["z_natural"]
        vol = abs(dz) * area
        if dz < 0:
            corte_m3 += vol
            tipo_op = "Escavação / Corte"
        elif dz > 0:
            aterro_m3 += vol
            tipo_op = "Aterro Compactado"
        else:
            tipo_op = "Em Nível"
        linhas.append({
            "ID": t["id"], "Platô": t["nome"], "Área (m²)": round(area, 2),
            "Z Natural (m)": t["z_natural"], "Z Projeto (m)": t["z_projeto"],
            "ΔZ (m)": round(dz, 2), "Operação": tipo_op, "Volume (m³)": round(vol, 2),
        })
    # Soma escavação das piscinas ativas ao corte!
    for i, p_raw in enumerate(dados.get("piscinas", []), start=1):
        p = normalizar_piscina(dict(p_raw), idx=i)
        if not p["ativo"]:
            continue
        m_p = calcular_metricas_piscina(p)
        vol_esc = round(m_p["volume_m3"] * 1.18, 2)
        corte_m3 += vol_esc
        linhas.append({
            "ID": p["id"], "Platô": f"Escavação {p['nome']}", "Área (m²)": m_p["area_espelho_m2"],
            "Z Natural (m)": p["z_borda"], "Z Projeto (m)": round(p["z_borda"] - p["profundidade_m"], 2),
            "ΔZ (m)": -p["profundidade_m"], "Operação": "Escavação Piscina", "Volume (m³)": vol_esc,
        })

    saldo = (corte_m3 - aterro_m3)
    empolado_bota_fora = max(0.0, saldo * 1.25)
    emprestimo = max(0.0, -saldo * 1.15)
    return {
        "corte_m3": round(corte_m3, 2),
        "aterro_m3": round(aterro_m3, 2),
        "saldo_m3": round(saldo, 2),
        "bota_fora_empolado_m3": round(empolado_bota_fora, 2),
        "emprestimo_m3": round(emprestimo, 2),
        "caminhoes_12m3": int(math.ceil(empolado_bota_fora / 12.0)) if empolado_bota_fora > 0.2 else 0,
        "linhas": linhas,
    }


# ==============================================================================
# 4. GERAÇÃO 3D, PROJEÇÃO EM VISTAS 2D E PLANTA 2D
# ==============================================================================

def gerar_malhas_3d_elementos_especiais(dados: dict, cfg_global: dict | None = None) -> dict:
    malhas_esc, malhas_rmp, malhas_pisc, malhas_agua, malhas_ter = [], [], [], [], []

    for i, e_raw in enumerate(dados.get("escadas", []), start=1):
        if not e_raw.get("ativo", True):
            continue
        e = normalizar_escada(dict(e_raw), idx=i)
        caixas, gcs = _degraus_locais_escada(e)
        for bx in caixas + gcs:
            v, q = _prisma_local(e["cx"], e["cy"], e["rotacao_graus"], *bx)
            if v:
                malhas_esc.append((v, q))

    for i, r_raw in enumerate(dados.get("rampas", []), start=1):
        if not r_raw.get("ativo", True):
            continue
        r = normalizar_rampa(dict(r_raw), idx=i)
        mr = calcular_metricas_rampa(r)
        w = mr["largura_m"]
        L_tot = mr["comp_total_m"]
        z0 = float(r["z_base"])
        z1 = z0 + mr["desnivel_m"]
        v, q = _prisma_inclinado_local(r["cx"], r["cy"], r["rotacao_graus"], 0.0, 0.0, w, L_tot, z0 - 0.14, z0, z1 - 0.14, z1)
        if v:
            malhas_rmp.append((v, q))
        if r.get("tem_corrimao", True):
            for xc in (0.02, w - 0.06):
                vc, qc = _prisma_inclinado_local(r["cx"], r["cy"], r["rotacao_graus"], xc, 0.0, xc + 0.04, L_tot, z0 + 0.88, z0 + 0.94, z1 + 0.88, z1 + 0.94)
                if vc:
                    malhas_rmp.append((vc, qc))

    for i, p_raw in enumerate(dados.get("piscinas", []), start=1):
        if not p_raw.get("ativo", True):
            continue
        p = normalizar_piscina(dict(p_raw), idx=i)
        hL, hW = p["comprimento_m"] / 2.0, p["largura_m"] / 2.0
        bd = p["borda_m"]
        zb = p["z_borda"]
        zf = zb - p["profundidade_m"]
        cx, cy, ang = p["cx"], p["cy"], p["rotacao_graus"]
        # Fundo + 4 paredes + borda perimetral (deck)
        for bx in (
            (-hL - 0.15, -hW - 0.15, hL + 0.15, hW + 0.15, zf - 0.15, zf),
            (-hL - bd, -hW - bd, hL + bd, -hW, zf, zb),
            (-hL - bd, hW, hL + bd, hW + bd, zf, zb),
            (-hL - bd, -hW, -hL, hW, zf, zb),
            (hL, -hW, hL + bd, hW, zf, zb),
        ):
            v, q = _prisma_local(cx, cy, ang, *bx)
            if v:
                malhas_pisc.append((v, q))
        if p.get("tem_prainha") and p["comp_prainha_m"] > 0.2:
            c_pr = min(p["comprimento_m"] * 0.45, p["comp_prainha_m"])
            v, q = _prisma_local(cx, cy, ang, -hL, -hW, -hL + c_pr, hW, zf, zb - p["prof_prainha_m"])
            if v:
                malhas_pisc.append((v, q))
        # Lâmina d'água 8 cm abaixo da borda
        va, qa = _prisma_local(cx, cy, ang, -hL + 0.01, -hW + 0.01, hL - 0.01, hW - 0.01, zb - 0.14, zb - 0.08)
        if va:
            malhas_agua.append((va, qa))

    for i, t_raw in enumerate(dados.get("terreno_platos", []), start=1):
        if not t_raw.get("ativo", True):
            continue
        t = normalizar_plato_terreno(dict(t_raw), idx=i)
        hw, hl = t["largura_m"] / 2.0, t["comprimento_m"] / 2.0
        v, q = _prisma_local(t["cx"], t["cy"], t["rotacao_graus"], -hw, -hl, hw, hl, t["z_projeto"] - 0.25, t["z_projeto"])
        if v:
            malhas_ter.append((v, q))

    return {
        "escadas": malhas_esc,
        "rampas": malhas_rmp,
        "piscinas": malhas_pisc,
        "piscina_agua": malhas_agua,
        "terreno_platos": malhas_ter,
    }


def projetar_elementos_especiais_vista_2d(dados: dict, proj_fn, L_plano: float, profundidade: float) -> list[dict]:
    itens = []

    def _emit_local(cx, cy, ang, x0, y0, x1, y1, z0, z1, camada="objetos"):
        uvs = [proj_fn(*_tf_pt(cx, cy, ang, px, py)) for px, py in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
        us, vs = [p[0] for p in uvs], [p[1] for p in uvs]
        if max(vs) < 0.005 or min(vs) > profundidade:
            return
        ua, ub = max(0.0, min(us)), min(L_plano, max(us))
        if (ub - ua) < 0.015 or (z1 - z0) < 0.01:
            return
        itens.append({
            "kind": "objeto", "v": max(0.005, min(vs)), "poly": box(ua, z0, ub, z1),
            "camada": camada, "chave_oculta": "objetos", "opaco": True, "obj": {},
        })

    for i, e_raw in enumerate(dados.get("escadas", []), start=1):
        if not e_raw.get("ativo", True):
            continue
        e = normalizar_escada(dict(e_raw), idx=i)
        caixas, _ = _degraus_locais_escada(e)
        for bx in caixas:
            _emit_local(e["cx"], e["cy"], e["rotacao_graus"], *bx, camada="vigas_corte")

    for i, r_raw in enumerate(dados.get("rampas", []), start=1):
        if not r_raw.get("ativo", True):
            continue
        r = normalizar_rampa(dict(r_raw), idx=i)
        mr = calcular_metricas_rampa(r)
        _emit_local(r["cx"], r["cy"], r["rotacao_graus"], 0.0, 0.0, mr["largura_m"], mr["comp_total_m"], r["z_base"], r["z_base"] + mr["desnivel_m"], camada="lajes_corte")

    return itens
