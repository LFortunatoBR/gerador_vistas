"""
Motor de Orientação Automática de Caixas Elétricas (4x2 / 4x4) e Quadros de Luz (Entrada / QDG / QDS):
Garante que a frente (`+Y` local, perpendicular à largura da caixa) fique sempre voltada
para o interior do ambiente em que o elemento está inserido, acompanhando exatamente o
alinhamento da parede hospedeira — inclusive em cômodos em L/U côncavos e paredes inclinadas!

Convenção de rotação (100% consistente com `motor_3d_ifc.py`, `motor_caderno_rcp_pdf.py` e `aba_passeio_3d.py`):
  - Eixo local +X (`ux`): largura da caixa/quadro, paralela à parede = `(cos θ, sin θ)`
  - Eixo local +Y (`uy`): normal da frente apontando PARA DENTRO do ambiente = `(-sin θ, cos θ)`
  - Fórmula exata: `θ = degrees(atan2(-nx, ny)) % 360`
    * Parede Sul  (frente para Norte  +Y): θ =   0°
    * Parede Leste(frente para Oeste  -X): θ =  90°
    * Parede Norte(frente para Sul    -Y): θ = 180°
    * Parede Oeste(frente para Leste  +X): θ = 270°
"""

import math
from shapely.geometry import Point, Polygon, box


def _ponto_para_segmento(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> tuple[float, float, float, float, float]:
    """Retorna `(dist, foot_x, foot_y, tx, ty)` do ponto `(px, py)` ao segmento `(x1,y1)-(x2,y2)`."""
    dx, dy = x2 - x1, y2 - y1
    L2 = dx * dx + dy * dy
    if L2 < 1e-8:
        return math.hypot(px - x1, py - y1), x1, y1, 1.0, 0.0
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / L2))
    fx, fy = x1 + t * dx, y1 + t * dy
    L = math.sqrt(L2)
    return math.hypot(px - fx, py - fy), fx, fy, dx / L, dy / L


def _poligono_do_ambiente(amb: dict) -> Polygon | None:
    if not isinstance(amb, dict):
        return None
    pts = amb.get("poligono") or []
    if len(pts) >= 3:
        try:
            pg = Polygon([(float(p[0]), float(p[1])) for p in pts]).buffer(0)
            if not pg.is_empty and pg.area >= 0.05:
                if pg.geom_type == "MultiPolygon":
                    pg = max(pg.geoms, key=lambda g: g.area)
                return pg
        except Exception:
            pass
    b = amb.get("bounds")
    if b and len(b) == 4:
        try:
            pg = box(float(b[0]), float(b[1]), float(b[2]), float(b[3]))
            if not pg.is_empty and pg.area >= 0.05:
                return pg
        except Exception:
            pass
    return None


def _arestas_do_poligono(poly: Polygon) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    arestas = []
    if poly is None or poly.is_empty:
        return arestas
    aneis = [list(poly.exterior.coords)] + [list(intr.coords) for intr in poly.interiors]
    for coords in aneis:
        for k in range(len(coords) - 1):
            p1, p2 = coords[k], coords[k + 1]
            if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) >= 0.08:
                arestas.append(((float(p1[0]), float(p1[1])), (float(p2[0]), float(p2[1]))))
    return arestas


def _normal_para_rotacao_graus(nx: float, ny: float, snap_orto_deg: float = 1.5) -> tuple[float, float, float]:
    """Converte normal unitária `(nx, ny)` apontando para dentro do ambiente em `rotacao_graus`."""
    L = math.hypot(nx, ny)
    if L < 1e-6:
        return 0.0, 0.0, 1.0
    nx, ny = nx / L, ny / L
    ang = math.degrees(math.atan2(-nx, ny)) % 360.0
    for card in (0.0, 90.0, 180.0, 270.0, 360.0):
        if abs(ang - card) <= snap_orto_deg:
            ang = card % 360.0
            rad = math.radians(ang)
            return round(ang, 1), round(-math.sin(rad), 5), round(math.cos(rad), 5)
    return round(ang, 1), round(nx, 5), round(ny, 5)


def rotacao_para_normal_frente(rotacao_graus: float) -> tuple[float, float]:
    """Retorna a normal unitária `(nx, ny)` da frente da caixa/quadro para uma dada `rotacao_graus`."""
    rad = math.radians(float(rotacao_graus) % 360.0)
    return (-math.sin(rad), math.cos(rad))


def _localizar_ambiente_alvo(px: float, py: float, ambiente_nome: str, ambs_cache: list[tuple[dict, Polygon | None]]) -> tuple[dict | None, Polygon | None]:
    nome_alvo = str(ambiente_nome or "").strip()
    if nome_alvo:
        for amb, pg in ambs_cache:
            if str(amb.get("nome") or "").strip() == nome_alvo:
                return amb, pg

    # Fallback: encontra o ambiente que contém o ponto (ou o mais próximo em até 0,45 m)
    pt = Point(px, py)
    melhor_amb, melhor_pg, melhor_d = None, None, 1e9
    for amb, pg in ambs_cache:
        if pg is not None:
            if pg.contains(pt):
                return amb, pg
            d = pg.distance(pt)
            if d < melhor_d:
                melhor_d, melhor_amb, melhor_pg = d, amb, pg
        elif "cx" in amb and "cy" in amb:
            d = math.hypot(float(amb["cx"]) - px, float(amb["cy"]) - py)
            if d < melhor_d:
                melhor_d, melhor_amb, melhor_pg = d, amb, None
    return (melhor_amb, melhor_pg) if melhor_d <= 1.20 else (None, None)


def _calcular_orientacao_com_cache(
    px: float,
    py: float,
    ambiente_nome: str,
    ambs_cache: list[tuple[dict, Polygon | None]],
    paredes: list[dict],
    max_dist_parede: float = 0.65,
) -> tuple[float, float, float]:
    amb, poly_amb = _localizar_ambiente_alvo(px, py, ambiente_nome, ambs_cache)
    rep_x, rep_y = None, None
    if poly_amb is not None:
        rp = poly_amb.representative_point()
        rep_x, rep_y = float(rp.x), float(rp.y)
    elif amb is not None and "cx" in amb and "cy" in amb:
        rep_x, rep_y = float(amb["cx"]), float(amb["cy"])

    # 1) PRIORIDADE MÁXIMA: aresta real do polígono do ambiente (face interna exata das paredes!)
    if poly_amb is not None:
        arestas = _arestas_do_poligono(poly_amb)
        candidatos = []
        for (x1, y1), (x2, y2) in arestas:
            d, fx, fy, tx, ty = _ponto_para_segmento(px, py, x1, y1, x2, y2)
            if d <= max_dist_parede:
                n1 = (-ty, tx)
                n2 = (ty, -tx)
                # Sonda geométrica 8 cm para cada lado do pé da perpendicular:
                # 100% exata inclusive em cômodos em L, U ou corredores irregulares!
                in1 = poly_amb.contains(Point(fx + 0.08 * n1[0], fy + 0.08 * n1[1]))
                in2 = poly_amb.contains(Point(fx + 0.08 * n2[0], fy + 0.08 * n2[1]))
                if in1 and not in2:
                    nx, ny = n1
                elif in2 and not in1:
                    nx, ny = n2
                else:
                    # Desempate pelo ponto interno representativo do cômodo
                    vx, vy = (rep_x - fx), (rep_y - fy)
                    nx, ny = n1 if (vx * n1[0] + vy * n1[1]) >= (vx * n2[0] + vy * n2[1]) else n2
                # Alinhamento da normal com a direção (caixa -> ponto interno) para desempate em cantos
                vx_c, vy_c = (rep_x - px), (rep_y - py)
                vd_c = max(1e-5, math.hypot(vx_c, vy_c))
                alinh = (vx_c * nx + vy_c * ny) / vd_c
                comp_ar = math.hypot(x2 - x1, y2 - y1)
                candidatos.append((d, -alinh, -comp_ar, nx, ny))

        if candidatos:
            candidatos.sort(key=lambda item: (round(item[0], 2), item[1], item[2]))
            _, _, _, nx_best, ny_best = candidatos[0]
            return _normal_para_rotacao_graus(nx_best, ny_best)

    # 2) PRIORIDADE B: parede mais próxima em `dados["paredes"]` orientada para o centro do ambiente
    melhor_p = None
    for w in paredes or []:
        try:
            x1, y1, x2, y2 = float(w["x1"]), float(w["y1"]), float(w["x2"]), float(w["y2"])
        except Exception:
            continue
        if math.hypot(x2 - x1, y2 - y1) < 0.08:
            continue
        d, fx, fy, tx, ty = _ponto_para_segmento(px, py, x1, y1, x2, y2)
        if d <= max_dist_parede and (melhor_p is None or d < melhor_p[0]):
            melhor_p = (d, fx, fy, tx, ty)

    if melhor_p is not None:
        _, fx, fy, tx, ty = melhor_p
        n1 = (-ty, tx)
        n2 = (ty, -tx)
        if poly_amb is not None:
            in1 = poly_amb.contains(Point(fx + 0.12 * n1[0], fy + 0.12 * n1[1]))
            in2 = poly_amb.contains(Point(fx + 0.12 * n2[0], fy + 0.12 * n2[1]))
            if in1 and not in2:
                return _normal_para_rotacao_graus(n1[0], n1[1])
            if in2 and not in1:
                return _normal_para_rotacao_graus(n2[0], n2[1])
        if rep_x is not None and rep_y is not None:
            vx, vy = (rep_x - fx), (rep_y - fy)
            nx, ny = n1 if (vx * n1[0] + vy * n1[1]) >= (vx * n2[0] + vy * n2[1]) else n2
            return _normal_para_rotacao_graus(nx, ny)
        return _normal_para_rotacao_graus(n1[0], n1[1])

    # 3) PRIORIDADE C: sem parede próxima — volta para o centro do ambiente (com snap ortogonal suave)
    if rep_x is not None and rep_y is not None:
        vx, vy = rep_x - px, rep_y - py
        if math.hypot(vx, vy) > 0.05:
            return _normal_para_rotacao_graus(vx, vy, snap_orto_deg=12.0)

    return 0.0, 0.0, 1.0


def calcular_orientacao_para_ambiente(
    px: float,
    py: float,
    ambiente_nome: str,
    dados: dict,
    max_dist_parede: float = 0.65,
) -> tuple[float, float, float]:
    """Calcula `(rotacao_graus, nx, ny)` para que a frente em `(px, py)` fique voltada ao ambiente."""
    ambs_cache = [(a, _poligono_do_ambiente(a)) for a in ((dados or {}).get("ambientes") or []) if isinstance(a, dict)]
    paredes = (dados or {}).get("paredes") or []
    return _calcular_orientacao_com_cache(px, py, ambiente_nome, ambs_cache, paredes, max_dist_parede=max_dist_parede)


def orientar_eletrica_e_quadros_para_ambiente(dados: dict, forcar: bool = False) -> dict:
    """
    Alinha automaticamente todas as caixas elétricas 4x2/4x4 (`dados['eletrica']`) e todos os
    quadros de luz (`dados['quadros_eletricos']`) para que sua frente aponte para o interior
    do ambiente em que estão inseridos.
    - Preserva edições manuais marcadas com `rotacao_manual=True` (exceto quando `forcar=True`).
    """
    if not isinstance(dados, dict):
        return {"eletrica_orientadas": 0, "quadros_orientados": 0}

    ambs_cache = [(a, _poligono_do_ambiente(a)) for a in (dados.get("ambientes") or []) if isinstance(a, dict)]
    paredes = dados.get("paredes") or []
    n_el = 0
    n_qd = 0

    for el in dados.get("eletrica") or []:
        if not isinstance(el, dict):
            continue
        if (not forcar) and bool(el.get("rotacao_manual", False)):
            nx_m, ny_m = rotacao_para_normal_frente(float(el.get("rotacao_graus", 0.0)))
            el["normal_frente"] = [round(nx_m, 4), round(ny_m, 4)]
            continue
        ex, ey = float(el.get("x", 0.0)), float(el.get("y", 0.0))
        rot, nx, ny = _calcular_orientacao_com_cache(ex, ey, str(el.get("ambiente") or ""), ambs_cache, paredes)
        el["rotacao_graus"] = rot
        el["normal_frente"] = [round(nx, 4), round(ny, 4)]
        el["rotacao_auto"] = True
        if forcar:
            el["rotacao_manual"] = False
        n_el += 1

    for q in dados.get("quadros_eletricos") or []:
        if not isinstance(q, dict):
            continue
        if (not forcar) and bool(q.get("rotacao_manual", False)):
            nx_m, ny_m = rotacao_para_normal_frente(float(q.get("rotacao_graus", 0.0)))
            q["normal_frente"] = [round(nx_m, 4), round(ny_m, 4)]
            continue
        qx, qy = float(q.get("cx", q.get("x", 0.0))), float(q.get("cy", q.get("y", 0.0)))
        rot, nx, ny = _calcular_orientacao_com_cache(qx, qy, str(q.get("ambiente") or ""), ambs_cache, paredes)
        q["rotacao_graus"] = rot
        q["normal_frente"] = [round(nx, 4), round(ny, 4)]
        q["rotacao_auto"] = True
        if forcar:
            q["rotacao_manual"] = False
        n_qd += 1

    return {"eletrica_orientadas": n_el, "quadros_orientados": n_qd}
