"""
Motor de Confrontação Espacial 3D (Clash Detection: Elétrica × Hidráulica) e Evasão Automática.
"""

import math


def _dist_3d(p1: tuple[float, float, float], p2: tuple[float, float, float]) -> float:
    return math.sqrt((p2[0] - p1[0]) ** 2 + (p2[1] - p1[1]) ** 2 + (p2[2] - p1[2]) ** 2)


def _dist_seg_seg_3d(a0, a1, b0, b1) -> tuple[float, tuple[float, float, float]]:
    ux, uy, uz = a1[0] - a0[0], a1[1] - a0[1], a1[2] - a0[2]
    vx, vy, vz = b1[0] - b0[0], b1[1] - b0[1], b1[2] - b0[2]
    wx, wy, wz = a0[0] - b0[0], a0[1] - b0[1], a0[2] - b0[2]

    a = ux * ux + uy * uy + uz * uz
    b = ux * vx + uy * vy + uz * vz
    c = vx * vx + vy * vy + vz * vz
    d = ux * wx + uy * wy + uz * wz
    e = vx * wx + vy * wy + vz * wz
    D = a * c - b * b

    eps = 1e-8
    sN = 0.0
    sD = D
    tN = 0.0
    tD = D

    if D < eps:
        sN, sD, tN, tD = 0.0, 1.0, e, c
    else:
        sN = b * e - c * d
        tN = a * e - b * d
        if sN < 0.0:
            sN, tN, tD = 0.0, e, c
        elif sN > sD:
            sN, tN, tD = sD, e + b, c

    if tN < 0.0:
        tN = 0.0
        if -d < 0.0:
            sN = 0.0
        elif -d > a:
            sN = sD
        else:
            sN, sD = -d, a
    elif tN > tD:
        tN = tD
        if (-d + b) < 0.0:
            sN = 0.0
        elif (-d + b) > a:
            sN = sD
        else:
            sN, sD = -d + b, a

    sc = 0.0 if abs(sN) < eps else (sN / sD if abs(sD) > eps else 0.0)
    tc = 0.0 if abs(tN) < eps else (tN / tD if abs(tD) > eps else 0.0)
    sc = max(0.0, min(1.0, sc))
    tc = max(0.0, min(1.0, tc))

    pa = (a0[0] + sc * ux, a0[1] + sc * uy, a0[2] + sc * uz)
    pb = (b0[0] + tc * vx, b0[1] + tc * vy, b0[2] + tc * vz)
    dist = _dist_3d(pa, pb)
    pm = (round(0.5 * (pa[0] + pb[0]), 3), round(0.5 * (pa[1] + pb[1]), 3), round(0.5 * (pa[2] + pb[2]), 3))
    return dist, pm


def _bbox_seg(p0, p1, pad: float):
    return (
        min(p0[0], p1[0]) - pad, min(p0[1], p1[1]) - pad, min(p0[2], p1[2]) - pad,
        max(p0[0], p1[0]) + pad, max(p0[1], p1[1]) + pad, max(p0[2], p1[2]) + pad,
    )


def _bboxes_intersect(b1, b2) -> bool:
    return not (b1[3] < b2[0] or b1[0] > b2[3] or b1[4] < b2[1] or b1[1] > b2[4] or b1[5] < b2[2] or b1[2] > b2[5])


def detectar_colisoes_eletrica_hidraulica(
    dados: dict,
    cfg_global: dict,
    analise_ele: dict | None = None,
    analise_hid: dict | None = None,
    tolerancia_hard_m: float = 0.12,
    tolerancia_soft_m: float = 0.25,
) -> dict:
    if analise_ele is None:
        try:
            from motores import motor_eletrica_nbr5410 as mel
            analise_ele = mel.analisar_sistema_eletrico_nbr5410(dados, cfg_global)
        except Exception:
            analise_ele = {"rotas_3d": {"alimentadores": [], "circuitos": []}}

    if analise_hid is None:
        try:
            from motores import motor_hidraulica as mhidro
            analise_hid = mhidro.analisar_sistema_hidrossanitario(dados, cfg_global)
        except Exception:
            analise_hid = {"rotas_3d": {"af": [], "aq": [], "esg": [], "ap": []}}

    tol_hard = max(0.03, float(tolerancia_hard_m))
    tol_soft = max(tol_hard, float(tolerancia_soft_m))

    segs_el = []
    rotas_e = (analise_ele or {}).get("rotas_3d", {})
    for al in rotas_e.get("alimentadores", []):
        pts = al.get("pts", [])
        lbl = al.get("label") or f"Alimentador {al.get('origem','')}→{al.get('destino','')}"
        for i in range(len(pts) - 1):
            if _dist_3d(pts[i], pts[i + 1]) > 0.02:
                segs_el.append((pts[i], pts[i + 1], lbl, "Alimentador Elétrico", _bbox_seg(pts[i], pts[i + 1], tol_soft)))

    for cr in rotas_e.get("circuitos", []):
        pts = cr.get("pts", [])
        lbl = f"Circuito {cr.get('quadro_id','QDG')}/{cr.get('circuito','C01')} ({cr.get('tipo','Elétrica')})"
        for i in range(len(pts) - 1):
            if _dist_3d(pts[i], pts[i + 1]) > 0.02:
                segs_el.append((pts[i], pts[i + 1], lbl, "Eletroduto Circuito", _bbox_seg(pts[i], pts[i + 1], tol_soft)))

    segs_hd = []
    rotas_h = (analise_hid or {}).get("rotas_3d", {})
    nomes_rede = {"af": "Água Fria (AF)", "aq": "Água Quente (AQ)", "esg": "Esgoto (ESG)", "ap": "Águas Pluviais (AP)"}
    for ch_r, nm_r in nomes_rede.items():
        for rt in rotas_h.get(ch_r, []):
            pts = rt.get("pts", [])
            lbl = rt.get("label") or f"Tubo {nm_r}"
            for i in range(len(pts) - 1):
                if _dist_3d(pts[i], pts[i + 1]) > 0.02:
                    segs_hd.append((pts[i], pts[i + 1], lbl, nm_r, _bbox_seg(pts[i], pts[i + 1], tol_soft)))

    colisoes_brutas = []
    for a0, a1, lbl_e, tipo_e, bb_e in segs_el:
        for b0, b1, lbl_h, tipo_h, bb_h in segs_hd:
            if not _bboxes_intersect(bb_e, bb_h):
                continue
            d, pm = _dist_seg_seg_3d(a0, a1, b0, b1)
            if d <= tol_soft:
                eh_hard = d <= tol_hard
                colisoes_brutas.append(
                    {
                        "severidade": "❌ HARD CLASH (Colisão)" if eh_hard else "⚠️ SOFT CLASH (Folga < mín.)",
                        "eh_hard": eh_hard,
                        "tipo_choque": "Eletroduto × Tubulação",
                        "elemento_eletrico": lbl_e,
                        "elemento_hidraulico": lbl_h,
                        "rede_hidro": tipo_h,
                        "distancia_cm": round(d * 100.0, 1),
                        "x": pm[0],
                        "y": pm[1],
                        "z": pm[2],
                        "sugestao": (
                            "Ajustar cota Z do eletroduto no teto (+15 cm acima do tubo) ou usar curva de transposição."
                            if pm[2] >= 2.0
                            else "Manter afastamento horizontal ≥ 20 cm ou desviar eletroduto por cima da tubulação."
                        ),
                    }
                )

    z_piso_base = float(cfg_global.get("nivel_piso_base", 0.0))
    amb_map = {a["nome"]: a for a in dados.get("ambientes", [])}
    for el in dados.get("eletrica", []):
        if not el.get("ativa", True):
            continue
        z_ref = float(amb_map.get(el.get("ambiente", ""), {}).get("nivel_piso", z_piso_base))
        pe = (float(el["x"]), float(el["y"]), z_ref + float(el.get("altura_m", 0.30)))
        for hp in dados.get("hidro_pontos", []):
            if not hp.get("ativo", True):
                continue
            pc_u = str(hp.get("peca", "")).upper()
            eq_u = str(el.get("equipamento", "")).upper()
            if ("CHUVEIRO" in pc_u and "CHUVEIRO" in eq_u) or ("MAQUINA" in pc_u and "MAQUINA" in eq_u):
                continue
            zh_ref = float(amb_map.get(hp.get("ambiente", ""), {}).get("nivel_piso", z_piso_base))
            ph = (float(hp["cx"]), float(hp["cy"]), zh_ref + float(hp.get("altura_m", 0.60)))
            d_pt = _dist_3d(pe, ph)
            if d_pt <= tol_soft:
                eh_hard = d_pt <= tol_hard
                pm = (round(0.5 * (pe[0] + ph[0]), 3), round(0.5 * (pe[1] + ph[1]), 3), round(0.5 * (pe[2] + ph[2]), 3))
                colisoes_brutas.append(
                    {
                        "severidade": "❌ HARD CLASH (Colisão)" if eh_hard else "⚠️ SOFT CLASH (Proximidade)",
                        "eh_hard": eh_hard,
                        "tipo_choque": "Caixa Elétrica × Ponto Hidráulico",
                        "elemento_eletrico": f"{el['id']} ({el.get('funcao','Tomada')} H={float(el.get('altura_m',0.3)):.2f}m)",
                        "elemento_hidraulico": f"{hp['id']} ({hp.get('peca','Ponto')} H={float(hp.get('altura_m',0.6)):.2f}m)",
                        "rede_hidro": "Ponto Sanitário",
                        "distancia_cm": round(d_pt * 100.0, 1),
                        "x": pm[0],
                        "y": pm[1],
                        "z": pm[2],
                        "sugestao": "Deslocar caixa elétrica lateralmente (mín. 20–30 cm do ponto de água; NBR 5410 item 9.1).",
                    }
                )

    colisoes_brutas.sort(key=lambda c: (not c["eh_hard"], c["distancia_cm"]))
    finais = []
    for c in colisoes_brutas:
        if any(abs(c["x"] - f["x"]) < 0.35 and abs(c["y"] - f["y"]) < 0.35 and abs(c["z"] - f["z"]) < 0.35 for f in finais):
            continue
        c_copy = dict(c)
        c_copy["id"] = f"CL_{len(finais) + 1:02d}"
        finais.append(c_copy)

    qtd_hard = sum(1 for c in finais if c["eh_hard"])
    qtd_soft = len(finais) - qtd_hard
    if not finais:
        status = "✅ Nenhuma colisão detectada entre Elétrica e Hidrossanitário!"
    elif qtd_hard > 0:
        status = f"❌ {qtd_hard} Hard Clash(es) e {qtd_soft} Soft Clash(es) encontrados — recomenda-se ajuste de cota Z."
    else:
        status = f"⚠️ {qtd_soft} alerta(s) de proximidade (Soft Clash) entre Elétrica e Hidrossanitário."

    return {"colisoes": finais, "qtd_hard": qtd_hard, "qtd_soft": qtd_soft, "total": len(finais), "status_geral": status}


def aplicar_desvio_automatico_clash_mep(dados: dict, cfg_global: dict) -> tuple[bool, str]:
    ce = cfg_global.setdefault("eletrica_nbr5410", {})
    ch = cfg_global.setdefault("hidraulica_nbr", {})
    z_laje_sup = float(cfg_global.get("nivel_laje_sup", 2.90))
    z_piso = float(cfg_global.get("nivel_piso_base", 0.0))

    h_el_atual = float(ce.get("altura_eletroduto_teto_m", 2.85))
    z_alvo_el = round(min(z_laje_sup - z_piso - 0.05, max(2.45, h_el_atual + 0.15)), 2)
    if abs(z_alvo_el - h_el_atual) < 0.05:
        z_alvo_el = round(max(2.45, h_el_atual - 0.18), 2)
    ce["altura_eletroduto_teto_m"] = z_alvo_el

    h_bar = float(ch.get("altura_barrilete_sobre_laje_m", 0.55))
    ch["altura_barrilete_sobre_laje_m"] = round(max(0.65, h_bar + 0.15), 2)

    ajustadas = 0
    for n in dados.get("hidro_nos", []):
        if n.get("tipo") in ("COLUNA_AF", "COLUNA_AQ", "CONEXAO_AF", "CONEXAO_AQ"):
            if abs(float(n.get("z_inst", 2.60)) - (z_piso + z_alvo_el)) < 0.22:
                n["z_inst"] = round(z_piso + max(2.15, z_alvo_el - 0.28), 3)
                ajustadas += 1

    return True, (
        f"Coordenação vertical aplicada: eletrodutos de teto em +{z_alvo_el:.2f} m, "
        f"barrilete em +{ch['altura_barrilete_sobre_laje_m']:.2f} m sobre a laje e {ajustadas} nó(s) de derivação AF/AQ afastados!"
    )
