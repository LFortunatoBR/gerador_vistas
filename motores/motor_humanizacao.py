"""
Motor Paramétrico de Humanização Arquitetônica (2D Planta Baixa, 2D Vistas/Cortes/DXF e 3D Passeio).

Gera:
- Blocos CAD detalhados em planta baixa 2D (camas com travesseiros e dobra, sofás com almofadas/chaise,
  mesas retangulares e redondas com cadeiras automáticas, geladeiras, fogões, utensílios de bancada, plantas);
- Malhas 3D multiparte coloridas (usadas tanto no Raio-X BIM / DXF 3D / IFC4 quanto no Passeio 3D 1ª Pessoa);
- Projeção em vistas internas, cortes e fachadas compatível com remoção de linhas ocultas e exportação DXF;
- Exportação dedicada de Planta Baixa Humanizada em DXF.
"""

import io
import json
import math
from shapely.geometry import Point, Polygon, box

from catalogos.catalogo_humanizacao import (
    CATALOGO_HUMANIZACAO,
    OPCOES_CORES_HUM,
    OPCOES_MODELOS_HUM,
    PALETA_CORES_HUMANIZACAO,
)


def _cor_hex_hum(cor_nome: str) -> str:
    if str(cor_nome or "").startswith("#") and len(str(cor_nome)) in (4, 7):
        return str(cor_nome)
    return PALETA_CORES_HUMANIZACAO.get(str(cor_nome or ""), "#c7b8a3")


def _tf_pt(cx: float, cy: float, ang_deg: float, lx: float, ly: float, sx: float = 1.0, sy: float = 1.0) -> tuple[float, float]:
    rad = math.radians(float(ang_deg))
    c, s = math.cos(rad), math.sin(rad)
    mx, my = float(lx) * float(sx), float(ly) * float(sy)
    return (cx + mx * c - my * s, cy + mx * s + my * c)


def _prisma_local(cx: float, cy: float, ang_deg: float, x0: float, y0: float, x1: float, y1: float, z0: float, z1: float, sx: float = 1.0, sy: float = 1.0):
    if x1 <= x0 + 1e-4 or y1 <= y0 + 1e-4 or z1 <= z0 + 1e-4:
        return [], []
    xa, xb = (x0 * sx, x1 * sx) if sx >= 0 else (x1 * sx, x0 * sx)
    ya, yb = (y0 * sy, y1 * sy) if sy >= 0 else (y1 * sy, y0 * sy)
    p1 = _tf_pt(cx, cy, ang_deg, xa, ya)
    p2 = _tf_pt(cx, cy, ang_deg, xb, ya)
    p3 = _tf_pt(cx, cy, ang_deg, xb, yb)
    p4 = _tf_pt(cx, cy, ang_deg, xa, yb)
    verts = [
        (p1[0], p1[1], float(z0)),
        (p2[0], p2[1], float(z0)),
        (p3[0], p3[1], float(z0)),
        (p4[0], p4[1], float(z0)),
        (p1[0], p1[1], float(z1)),
        (p2[0], p2[1], float(z1)),
        (p3[0], p3[1], float(z1)),
        (p4[0], p4[1], float(z1)),
    ]
    quads = [
        (0, 3, 2, 1),
        (4, 5, 6, 7),
        (0, 1, 5, 4),
        (2, 3, 7, 6),
        (1, 2, 6, 5),
        (3, 0, 4, 7),
    ]
    return verts, quads


def _cilindro_local(cx: float, cy: float, ang_deg: float, lx: float, ly: float, r_bot: float, r_top: float, z0: float, z1: float, lados: int = 10, sx: float = 1.0, sy: float = 1.0):
    if max(r_bot, r_top) < 1e-3 or z1 <= z0 + 1e-4:
        return [], []
    gx, gy = _tf_pt(cx, cy, ang_deg, lx, ly, sx=sx, sy=sy)
    verts = []
    for k in range(lados):
        a = 2.0 * math.pi * k / lados
        verts.append((gx + r_bot * math.cos(a), gy + r_bot * math.sin(a), float(z0)))
    for k in range(lados):
        a = 2.0 * math.pi * k / lados
        verts.append((gx + r_top * math.cos(a), gy + r_top * math.sin(a), float(z1)))
    idx_cb = 2 * lados
    idx_ct = 2 * lados + 1
    verts.append((gx, gy, float(z0)))
    verts.append((gx, gy, float(z1)))
    quads = []
    for k in range(lados):
        kn = (k + 1) % lados
        quads.append((k, kn, lados + kn, lados + k))
        quads.append((idx_ct, lados + k, lados + kn, lados + kn))
        quads.append((idx_cb, kn, k, k))
    return verts, quads


def _resolver_modelo(modelo: str) -> str:
    if modelo in CATALOGO_HUMANIZACAO:
        return modelo
    return OPCOES_MODELOS_HUM[0]


def criar_objeto_humanizacao(
    modelo: str = "Cama Casal Padrão (1,38×1,88m)",
    idx: int = 1,
    cx: float = 2.0,
    cy: float = 2.0,
    ambiente: str = "",
    rotacao_graus: float = 0.0,
    largura: float | None = None,
    profundidade: float | None = None,
    altura: float | None = None,
    z_base: float | None = None,
    qtd_lugares: int | None = None,
    cor: str | None = None,
    nome: str = "",
    espelhar_x: bool = False,
    espelhar_y: bool = False,
) -> dict:
    mod_ok = _resolver_modelo(modelo)
    spec = CATALOGO_HUMANIZACAO[mod_ok]
    return {
        "id": f"HUM{idx:02d}",
        "ativo": True,
        "modelo": mod_ok,
        "categoria": spec["categoria"],
        "nome": str(nome or mod_ok.split("(")[0].strip())[:40],
        "ambiente": str(ambiente or "").strip(),
        "cx": round(float(cx), 4),
        "cy": round(float(cy), 4),
        "largura": round(max(0.10, float(spec["largura"] if largura is None else largura)), 3),
        "profundidade": round(max(0.03, float(spec["profundidade"] if profundidade is None else profundidade)), 3),
        "altura": round(max(0.01, float(spec["altura"] if altura is None else altura)), 3),
        "z_base": round(max(-15.0, min(30.0, float(spec["z_base"] if z_base is None else z_base))), 3),
        "rotacao_graus": round(float(rotacao_graus) % 360.0, 1),
        "espelhar_x": bool(espelhar_x),
        "espelhar_y": bool(espelhar_y),
        "qtd_lugares": max(0, min(14, int(spec["qtd_lugares"] if qtd_lugares is None else qtd_lugares))),
        "cor": str(cor or spec["cor_padrao"]),
    }


def normalizar_objeto_humanizacao(obj: dict, idx: int = 1) -> dict:
    mod_ok = _resolver_modelo(str(obj.get("modelo") or ""))
    spec = CATALOGO_HUMANIZACAO[mod_ok]
    obj["id"] = str(obj.get("id") or f"HUM{idx:02d}").strip().upper()
    obj["ativo"] = bool(obj.get("ativo", True))
    obj["modelo"] = mod_ok
    obj["categoria"] = spec["categoria"]
    obj["nome"] = str(obj.get("nome") or mod_ok.split("(")[0].strip())[:40]
    obj["ambiente"] = str(obj.get("ambiente") or "").strip()
    obj["cx"] = round(float(obj.get("cx", 2.0)), 4)
    obj["cy"] = round(float(obj.get("cy", 2.0)), 4)
    obj["largura"] = round(max(0.10, min(8.0, float(obj.get("largura", spec["largura"])))), 3)
    obj["profundidade"] = round(max(0.03, min(8.0, float(obj.get("profundidade", spec["profundidade"])))), 3)
    obj["altura"] = round(max(0.01, min(4.0, float(obj.get("altura", spec["altura"])))), 3)
    obj["z_base"] = round(max(-15.0, min(30.0, float(obj.get("z_base", spec["z_base"])))), 3)
    obj["rotacao_graus"] = round(float(obj.get("rotacao_graus", 0.0)) % 360.0, 1)
    obj["espelhar_x"] = bool(obj.get("espelhar_x", False))
    obj["espelhar_y"] = bool(obj.get("espelhar_y", False))
    obj["qtd_lugares"] = max(0, min(14, int(obj.get("qtd_lugares", spec["qtd_lugares"]) or 0)))
    cor_v = str(obj.get("cor") or spec["cor_padrao"])
    obj["cor"] = cor_v if (cor_v in PALETA_CORES_HUMANIZACAO or cor_v.startswith("#")) else spec["cor_padrao"]
    return obj


def _posicoes_cadeiras_mesa_ret(w: float, d: float, n_lug: int) -> list[tuple[float, float, float]]:
    """Retorna lista de `(lx, ly, ang_rel_deg)` das cadeiras ao redor de mesa retangular centrada em (0,0)."""
    if n_lug <= 0:
        return []
    out = []
    # 2 ou mais lugares: distribui nas faces longas (+Y / -Y) e cabeceiras se >=6 ou ímpar
    if n_lug == 1:
        return [(0.0, -d / 2.0 - 0.24, 0.0)]
    if n_lug == 2:
        return [(0.0, -d / 2.0 - 0.24, 0.0), (0.0, d / 2.0 + 0.24, 180.0)]
    tem_pontas = (n_lug >= 6 and n_lug % 2 == 0) or (n_lug % 2 == 1)
    n_pontas = 2 if (tem_pontas and n_lug >= 6) else (1 if n_lug % 2 == 1 else 0)
    if n_lug == 4 and abs(w - d) < 0.25:
        # Mesa quadrada 4 lugares: 1 em cada lado
        return [
            (0.0, -d / 2.0 - 0.24, 0.0),
            (0.0, d / 2.0 + 0.24, 180.0),
            (-w / 2.0 - 0.24, 0.0, 270.0),
            (w / 2.0 + 0.24, 0.0, 90.0),
        ]
    n_lados = max(0, n_lug - n_pontas)
    n_top = (n_lados + 1) // 2
    n_bot = n_lados - n_top
    for k in range(n_top):
        lx = -w / 2.0 + (k + 0.5) * (w / max(1, n_top))
        out.append((lx, d / 2.0 + 0.24, 180.0))
    for k in range(n_bot):
        lx = -w / 2.0 + (k + 0.5) * (w / max(1, n_bot))
        out.append((lx, -d / 2.0 - 0.24, 0.0))
    if n_pontas >= 1:
        out.append((-w / 2.0 - 0.24, 0.0, 270.0))
    if n_pontas >= 2:
        out.append((w / 2.0 + 0.24, 0.0, 90.0))
    return out


def _posicoes_cadeiras_mesa_red(diam: float, n_lug: int) -> list[tuple[float, float, float]]:
    if n_lug <= 0:
        return []
    r = diam / 2.0 + 0.24
    out = []
    for k in range(n_lug):
        ang = 2.0 * math.pi * k / n_lug
        lx = r * math.cos(ang)
        ly = r * math.sin(ang)
        ang_deg = math.degrees(ang) + 90.0
        out.append((lx, ly, ang_deg))
    return out


# ==============================================================================
# 1. GERADOR DE GEOMETRIA 2D EM PLANTA BAIXA (LINHAS & CÍRCULOS CAD)
# ==============================================================================

def gerar_geometria_planta_2d_objeto(obj: dict) -> dict:
    """
    Retorna `{"linhas": [((x1,y1),(x2,y2)), ...], "circulos": [(cx,cy,r), ...], "contorno": [(x,y),...]}`
    em coordenadas globais da planta baixa, com riqueza arquitetônica CAD.
    """
    o = normalizar_objeto_humanizacao(dict(obj))
    spec = CATALOGO_HUMANIZACAO[o["modelo"]]
    forma = spec["forma"]
    cx, cy, ang = o["cx"], o["cy"], o["rotacao_graus"]
    sx_m = -1.0 if o.get("espelhar_x", False) else 1.0
    sy_m = -1.0 if o.get("espelhar_y", False) else 1.0
    w, d = o["largura"], o["profundidade"]
    hw, hd = w / 2.0, d / 2.0

    linhas: list[tuple[tuple[float, float], tuple[float, float]]] = []
    circulos: list[tuple[float, float, float]] = []

    def add_seg(ax, ay, bx, by):
        linhas.append((_tf_pt(cx, cy, ang, ax, ay, sx=sx_m, sy=sy_m), _tf_pt(cx, cy, ang, bx, by, sx=sx_m, sy=sy_m)))

    def add_rect(x0, y0, x1, y1):
        add_seg(x0, y0, x1, y0)
        add_seg(x1, y0, x1, y1)
        add_seg(x1, y1, x0, y1)
        add_seg(x0, y1, x0, y0)

    def add_circ(lx, ly, r):
        px, py = _tf_pt(cx, cy, ang, lx, ly, sx=sx_m, sy=sy_m)
        circulos.append((px, py, float(r)))

    def add_cadeira_local(ccx, ccy, cang, cw=0.44, cd=0.44):
        rad = math.radians(cang)
        c, s = math.cos(rad), math.sin(rad)

        def loc(u, v):
            return (ccx + u * c - v * s, ccy + u * s + v * c)

        pts = [loc(-cw / 2, -cd / 2), loc(cw / 2, -cd / 2), loc(cw / 2, cd / 2), loc(-cw / 2, cd / 2)]
        for k in range(4):
            a, b = pts[k], pts[(k + 1) % 4]
            add_seg(a[0], a[1], b[0], b[1])
        # Encosto na face -Y da cadeira
        e0, e1 = loc(-cw / 2, -cd / 2 + 0.07), loc(cw / 2, -cd / 2 + 0.07)
        add_seg(e0[0], e0[1], e1[0], e1[1])

    if forma == "cama":
        add_rect(-hw, -hd, hw, hd)
        # Cabeceira no topo (+Y)
        add_seg(-hw, hd - 0.10, hw, hd - 0.10)
        # Dobra do edredom / lençol
        add_seg(-hw, 0.12 * d, hw, 0.12 * d)
        add_seg(-hw, 0.04 * d, hw, 0.04 * d)
        # Travesseiros
        n_tr = 1 if w < 1.15 else 2
        tw = (w - 0.16 - (n_tr - 1) * 0.08) / n_tr
        for k in range(n_tr):
            tx0 = -hw + 0.08 + k * (tw + 0.08)
            add_rect(tx0, hd - 0.48, tx0 + tw, hd - 0.14)

    elif forma == "sofa_reto":
        add_rect(-hw, -hd, hw, hd)
        br = min(0.16, w * 0.10)
        enc = min(0.22, d * 0.25)
        # Braços laterais + encosto (+Y)
        add_rect(-hw, -hd, -hw + br, hd)
        add_rect(hw - br, -hd, hw, hd)
        add_rect(-hw + br, hd - enc, hw - br, hd)
        # Divisão de assentos
        n_ass = max(2, min(6, o["qtd_lugares"] or 3))
        span_i = max(0.2, w - 2 * br)
        for k in range(1, n_ass):
            lx = -hw + br + k * (span_i / n_ass)
            add_seg(lx, -hd, lx, hd - enc)

    elif forma == "sofa_l":
        br = 0.16
        enc = 0.22
        prof_corpo = min(0.95, d * 0.56)
        larg_chaise = min(1.05, w * 0.38)
        # Corpo principal no fundo (+Y) + chaise à direita (+X) descendo até -hd
        y_frente_c = hd - prof_corpo
        x_chaise_l = hw - larg_chaise
        # Contorno em L
        add_seg(-hw, hd, hw, hd)
        add_seg(hw, hd, hw, -hd)
        add_seg(hw, -hd, x_chaise_l, -hd)
        add_seg(x_chaise_l, -hd, x_chaise_l, y_frente_c)
        add_seg(x_chaise_l, y_frente_c, -hw, y_frente_c)
        add_seg(-hw, y_frente_c, -hw, hd)
        # Encosto + braços
        add_seg(-hw, hd - enc, hw, hd - enc)
        add_seg(-hw + br, y_frente_c, -hw + br, hd)
        add_seg(hw - br, -hd, hw - br, hd)
        # Divisões de assento
        n_div = max(2, min(5, o["qtd_lugares"] or 4))
        for k in range(1, n_div):
            lx = -hw + br + k * ((w - 2 * br) / n_div)
            y_lim = -hd if lx >= x_chaise_l else y_frente_c
            add_seg(lx, y_lim, lx, hd - enc)

    elif forma == "poltrona":
        add_rect(-hw, -hd, hw, hd)
        br = min(0.13, w * 0.16)
        enc = min(0.18, d * 0.24)
        add_rect(-hw, -hd, -hw + br, hd)
        add_rect(hw - br, -hd, hw, hd)
        add_rect(-hw + br, hd - enc, hw - br, hd)

    elif forma == "mesa_ret":
        add_rect(-hw, -hd, hw, hd)
        for lx, ly, cang in _posicoes_cadeiras_mesa_ret(w, d, o["qtd_lugares"]):
            add_cadeira_local(lx, ly, cang)

    elif forma == "mesa_red":
        diam = 0.5 * (w + d)
        add_circ(0.0, 0.0, diam / 2.0)
        for lx, ly, cang in _posicoes_cadeiras_mesa_red(diam, o["qtd_lugares"]):
            add_cadeira_local(lx, ly, cang)

    elif forma == "cadeira":
        add_cadeira_local(0.0, 0.0, 180.0, cw=w, cd=d)

    elif forma in ("banqueta", "pufe", "utensilio_red", "fruteira", "luminaria_piso"):
        r = 0.5 * min(w, d)
        add_circ(0.0, 0.0, r)
        add_circ(0.0, 0.0, r * 0.45)

    elif forma == "escrivaninha":
        add_rect(-hw, -hd, hw, hd)
        add_cadeira_local(0.0, -hd - 0.24, 0.0)

    elif forma in ("geladeira", "geladeira_side"):
        add_rect(-hw, -hd, hw, hd)
        # Linha da porta na frente (-Y)
        add_seg(-hw, -hd + 0.06, hw, -hd + 0.06)
        if forma == "geladeira_side":
            add_seg(0.0, -hd, 0.0, -hd + 0.06)
        # Marcação diagonal sutil de eletrodoméstico
        add_seg(-hw + 0.05, -hd + 0.10, hw - 0.05, hd - 0.05)

    elif forma == "fogao":
        add_rect(-hw, -hd, hw, hd)
        add_seg(-hw, -hd + 0.08, hw, -hd + 0.08)
        # 4 ou 5 bocas
        bocas = [(-hw * 0.48, -hd * 0.30, 0.08), (hw * 0.48, -hd * 0.30, 0.08), (-hw * 0.48, hd * 0.36, 0.09), (hw * 0.48, hd * 0.36, 0.09)]
        if w >= 0.68:
            bocas.append((0.0, 0.04, 0.11))
        for bx, by, br in bocas:
            add_circ(bx, by, br)

    elif forma == "lavadora":
        add_rect(-hw, -hd, hw, hd)
        add_circ(0.0, 0.0, min(hw, hd) * 0.68)
        add_seg(-hw, hd - 0.09, hw, hd - 0.09)

    elif forma == "planta_red":
        r = 0.5 * min(w, d)
        add_circ(0.0, 0.0, r * 0.62)
        # Folhas radiais orgânicas em estrela (CAD clássico)
        n_f = 8
        for k in range(n_f):
            a = 2.0 * math.pi * k / n_f
            add_seg(0.0, 0.0, r * math.cos(a), r * math.sin(a))
            a2 = a + math.pi / n_f
            add_seg(r * 0.45 * math.cos(a), r * 0.45 * math.sin(a), r * 0.82 * math.cos(a2), r * 0.82 * math.sin(a2))

    elif forma == "jardineira":
        add_rect(-hw, -hd, hw, hd)
        n_pl = max(2, int(round(w / 0.38)))
        r_p = min(hd * 0.82, (w / n_pl) * 0.42)
        for k in range(n_pl):
            lx = -hw + (k + 0.5) * (w / n_pl)
            add_circ(lx, 0.0, r_p)
            for m in range(6):
                a = m * math.pi / 3.0
                add_seg(lx, 0.0, lx + r_p * math.cos(a), r_p * math.sin(a))

    elif forma == "tapete":
        add_rect(-hw, -hd, hw, hd)
        add_rect(-hw + 0.08, -hd + 0.08, hw - 0.08, hd - 0.08)

    else:
        add_rect(-hw, -hd, hw, hd)
        if forma == "utensilio_cafe":
            add_circ(-hw * 0.30, 0.0, min(hw, hd) * 0.35)
            add_circ(hw * 0.35, 0.0, min(hw, hd) * 0.28)

    contorno = [
        _tf_pt(cx, cy, ang, -hw, -hd),
        _tf_pt(cx, cy, ang, hw, -hd),
        _tf_pt(cx, cy, ang, hw, hd),
        _tf_pt(cx, cy, ang, -hw, hd),
        _tf_pt(cx, cy, ang, -hw, -hd),
    ]
    return {"linhas": linhas, "circulos": circulos, "contorno": contorno}


# ==============================================================================
# 2. GERADOR 3D MULTIPARTE COLORIDO (PASSEIO 3D + RAIO-X BIM + DXF 3D + IFC4)
# ==============================================================================

def gerar_malhas_3d_humanizacao(dados: dict, cfg_global: dict | None = None) -> dict:
    """
    Constrói geometria 3D detalhada e colorida para todos os blocos de humanização ativos.
    Retorna:
      - `malhas`: lista de `(verts, quads)` unificada (p/ Plotly 3D, DXF 3D e IFC4)
      - `humanizacao_3d`: lista de grupos coloridos `{"cor", "bordas", "opac", "rough", "metal", "malhas"}` (p/ Passeio 3D!)
      - `pontos_humanizacao`: marcadores informativos no 3D
    """
    objs = [normalizar_objeto_humanizacao(dict(o), idx=i) for i, o in enumerate(dados.get("humanizacao", []), start=1) if o.get("ativo", True)]
    if not objs:
        return {"malhas": [], "humanizacao_3d": [], "pontos_humanizacao": []}

    z_piso_base = float((cfg_global or {}).get("nivel_piso_base", 0.0))
    amb_map = {a["nome"]: a for a in dados.get("ambientes", [])}

    malhas_todas = []
    grupos_por_chave: dict[tuple, dict] = {}
    pontos_marc = []

    def add_parte(verts, quads, cor: str, bordas: str = "#334155", opac: float = 1.0, rough: float = 0.72, metal: float = 0.04):
        if not verts or not quads:
            return
        malhas_todas.append((verts, quads))
        chave = (cor, bordas, round(opac, 2), round(rough, 2), round(metal, 2))
        grp = grupos_por_chave.get(chave)
        if grp is None:
            grp = {"cor": cor, "bordas": bordas, "opac": opac, "rough": rough, "metal": metal, "malhas": []}
            grupos_por_chave[chave] = grp
        grp["malhas"].append((verts, quads))

    def add_cadeira_3d(cx, cy, ang_o, ccx, ccy, cang, z0, cor_est, cor_perna, cw=0.44, cd=0.44, h_ass=0.46, h_tot=0.84, sx_m=1.0, sy_m=1.0):
        gx, gy = _tf_pt(cx, cy, ang_o, ccx, ccy, sx=sx_m, sy=sy_m)
        rad_c = math.radians(float(cang))
        cang_eff = math.degrees(math.atan2(sx_m * math.sin(rad_c), sy_m * math.cos(rad_c)))
        ang_g = ang_o + cang_eff
        # 4 pés finos
        for px_c in (-cw / 2 + 0.03, cw / 2 - 0.03):
            for py_c in (-cd / 2 + 0.03, cd / 2 - 0.03):
                add_parte(*_prisma_local(gx, gy, ang_g, px_c - 0.02, py_c - 0.02, px_c + 0.02, py_c + 0.02, z0, z0 + h_ass), cor_perna, "#334155", 1.0, 0.55, 0.15)
        # Assento estofado
        add_parte(*_prisma_local(gx, gy, ang_g, -cw / 2, -cd / 2, cw / 2, cd / 2, z0 + h_ass - 0.04, z0 + h_ass + 0.03), cor_est, "#475569", 1.0, 0.80, 0.0)
        # Encosto (-Y local da cadeira)
        add_parte(*_prisma_local(gx, gy, ang_g, -cw / 2, -cd / 2, cw / 2, -cd / 2 + 0.05, z0 + h_ass + 0.03, z0 + h_tot), cor_est, "#475569", 1.0, 0.80, 0.0)

    for o in objs:
        spec = CATALOGO_HUMANIZACAO[o["modelo"]]
        forma = spec["forma"]
        amb = amb_map.get(o["ambiente"], {})
        z0 = float(amb.get("nivel_piso", z_piso_base)) + o["z_base"]
        cx, cy, ang = o["cx"], o["cy"], o["rotacao_graus"]
        sx_m = -1.0 if o.get("espelhar_x", False) else 1.0
        sy_m = -1.0 if o.get("espelhar_y", False) else 1.0
        w, d, h = o["largura"], o["profundidade"], o["altura"]
        hw, hd = w / 2.0, d / 2.0
        cor1 = _cor_hex_hum(o["cor"])
        cor2 = spec["cor_sec"]
        cor3 = spec["cor_det"]

        def p_loc(x0, y0, x1, y1, zb, zt):
            return _prisma_local(cx, cy, ang, x0, y0, x1, y1, zb, zt, sx=sx_m, sy=sy_m)

        def c_loc(lx, ly, rb, rt, zb, zt, lados=10):
            return _cilindro_local(cx, cy, ang, lx, ly, rb, rt, zb, zt, lados=lados, sx=sx_m, sy=sy_m)

        if forma == "cama":
            # Base box + colchão + cabeceira + 2 travesseiros
            add_parte(*p_loc(-hw, -hd, hw, hd - 0.08, z0, z0 + 0.30), cor3, "#3f2e21", 1.0, 0.78, 0.02)
            add_parte(*p_loc(-hw + 0.02, -hd + 0.02, hw - 0.02, hd - 0.10, z0 + 0.30, z0 + 0.54), cor2, "#cbd5e1", 1.0, 0.90, 0.0)
            # Edredom / manta dobrada na parte inferior
            add_parte(*p_loc(-hw, -hd, hw, 0.12 * d, z0 + 0.53, z0 + 0.58), cor1, "#78716c", 1.0, 0.92, 0.0)
            # Cabeceira estofada (+Y)
            add_parte(*p_loc(-hw - 0.04, hd - 0.10, hw + 0.04, hd, z0, z0 + h), cor1, "#57534e", 1.0, 0.86, 0.0)
            # Travesseiros
            n_tr = 1 if w < 1.15 else 2
            tw = (w - 0.16 - (n_tr - 1) * 0.08) / n_tr
            for k in range(n_tr):
                tx0 = -hw + 0.08 + k * (tw + 0.08)
                add_parte(*p_loc(tx0, hd - 0.46, tx0 + tw, hd - 0.14, z0 + 0.54, z0 + 0.68), "#ffffff", "#cbd5e1", 1.0, 0.92, 0.0)

        elif forma == "sofa_reto":
            br = min(0.16, w * 0.10)
            enc = min(0.22, d * 0.25)
            # Base / pés + assento + braços + encosto
            add_parte(*p_loc(-hw, -hd, hw, hd, z0 + 0.08, z0 + 0.44), cor1, "#475569", 1.0, 0.88, 0.0)
            add_parte(*p_loc(-hw, -hd, -hw + br, hd, z0 + 0.44, z0 + 0.64), cor1, "#475569", 1.0, 0.88, 0.0)
            add_parte(*p_loc(hw - br, -hd, hw, hd, z0 + 0.44, z0 + 0.64), cor1, "#475569", 1.0, 0.88, 0.0)
            add_parte(*p_loc(-hw + br, hd - enc, hw - br, hd, z0 + 0.44, z0 + h), cor2, "#475569", 1.0, 0.90, 0.0)

        elif forma == "sofa_l":
            br = 0.16
            enc = 0.22
            prof_c = min(0.95, d * 0.56)
            larg_ch = min(1.05, w * 0.38)
            y_fc = hd - prof_c
            x_chl = hw - larg_ch
            # Corpo principal + Chaise
            add_parte(*p_loc(-hw, y_fc, hw, hd, z0 + 0.08, z0 + 0.44), cor1, "#475569", 1.0, 0.88, 0.0)
            add_parte(*p_loc(x_chl, -hd, hw, y_fc, z0 + 0.08, z0 + 0.44), cor1, "#475569", 1.0, 0.88, 0.0)
            # Braços + Encosto
            add_parte(*p_loc(-hw, y_fc, -hw + br, hd, z0 + 0.44, z0 + 0.64), cor1, "#475569", 1.0, 0.88, 0.0)
            add_parte(*p_loc(hw - br, -hd, hw, hd, z0 + 0.44, z0 + 0.64), cor1, "#475569", 1.0, 0.88, 0.0)
            add_parte(*p_loc(-hw + br, hd - enc, hw - br, hd, z0 + 0.44, z0 + h), cor2, "#475569", 1.0, 0.90, 0.0)

        elif forma == "poltrona":
            br = min(0.13, w * 0.16)
            enc = min(0.18, d * 0.24)
            add_parte(*p_loc(-hw, -hd, hw, hd, z0 + 0.12, z0 + 0.44), cor1, "#475569", 1.0, 0.82, 0.0)
            add_parte(*p_loc(-hw, -hd, -hw + br, hd, z0 + 0.44, z0 + 0.62), cor1, "#475569", 1.0, 0.82, 0.0)
            add_parte(*p_loc(hw - br, -hd, hw, hd, z0 + 0.44, z0 + 0.62), cor1, "#475569", 1.0, 0.82, 0.0)
            add_parte(*p_loc(-hw + br, hd - enc, hw - br, hd, z0 + 0.44, z0 + h), cor1, "#475569", 1.0, 0.82, 0.0)

        elif forma == "mesa_ret":
            # Tampo + 4 pernas + cadeiras automáticas
            add_parte(*p_loc(-hw, -hd, hw, hd, z0 + h - 0.045, z0 + h), cor1, "#5c3d24", 1.0, 0.55, 0.04)
            for sx in (-hw + 0.08, hw - 0.08):
                for sy in (-hd + 0.08, hd - 0.08):
                    add_parte(*p_loc(sx - 0.035, sy - 0.035, sx + 0.035, sy + 0.035, z0, z0 + h - 0.045), cor3, "#3f2e21", 1.0, 0.60, 0.08)
            for lx, ly, cang in _posicoes_cadeiras_mesa_ret(w, d, o["qtd_lugares"]):
                add_cadeira_3d(cx, cy, ang, lx, ly, cang, z0, cor2, cor3, sx_m=sx_m, sy_m=sy_m)

        elif forma == "mesa_red":
            diam = 0.5 * (w + d)
            add_parte(*c_loc(0.0, 0.0, diam / 2.0, diam / 2.0, z0 + h - 0.045, z0 + h, lados=16), cor1, "#5c3d24", 1.0, 0.55, 0.04)
            add_parte(*c_loc(0.0, 0.0, diam * 0.22, diam * 0.08, z0, z0 + h - 0.045, lados=10), cor3, "#3f2e21", 1.0, 0.60, 0.10)
            for lx, ly, cang in _posicoes_cadeiras_mesa_red(diam, o["qtd_lugares"]):
                add_cadeira_3d(cx, cy, ang, lx, ly, cang, z0, cor2, cor3, sx_m=sx_m, sy_m=sy_m)

        elif forma == "cadeira":
            add_cadeira_3d(cx, cy, ang, 0.0, 0.0, 180.0, z0, cor2, cor1, cw=w, cd=d, h_ass=0.46, h_tot=h, sx_m=sx_m, sy_m=sy_m)

        elif forma == "banqueta":
            r = 0.5 * min(w, d)
            add_parte(*c_loc(0.0, 0.0, r * 0.85, r * 0.85, z0 + 0.66, z0 + 0.72, lados=12), cor2, "#334155", 1.0, 0.72, 0.05)
            add_parte(*c_loc(0.0, 0.0, 0.04, 0.04, z0, z0 + 0.66, lados=8), cor1, "#0f172a", 1.0, 0.35, 0.45)
            add_parte(*c_loc(0.0, 0.0, r * 0.75, r * 0.75, z0, z0 + 0.025, lados=12), cor1, "#0f172a", 1.0, 0.35, 0.45)

        elif forma == "pufe":
            r = 0.5 * min(w, d)
            add_parte(*c_loc(0.0, 0.0, r, r, z0, z0 + h, lados=14), cor1, "#64748b", 1.0, 0.88, 0.0)

        elif forma == "escrivaninha":
            add_parte(*p_loc(-hw, -hd, hw, hd, z0 + h - 0.04, z0 + h), cor1, "#5c3d24", 1.0, 0.58, 0.04)
            add_parte(*p_loc(-hw + 0.04, -hd + 0.04, -hw + 0.10, hd - 0.04, z0, z0 + h - 0.04), cor2, "#0f172a", 1.0, 0.45, 0.30)
            add_parte(*p_loc(hw - 0.40, -hd + 0.04, hw - 0.04, hd - 0.04, z0, z0 + h - 0.04), cor1, "#5c3d24", 1.0, 0.62, 0.02)
            add_cadeira_3d(cx, cy, ang, 0.0, -hd - 0.24, 0.0, z0, cor3, cor2, sx_m=sx_m, sy_m=sy_m)

        elif forma in ("geladeira", "geladeira_side"):
            # Corpo inox/branco + puxadores escuros na face frontal (-Y)
            add_parte(*p_loc(-hw, -hd + 0.05, hw, hd, z0, z0 + h), cor1, "#475569", 1.0, 0.28, 0.45)
            if forma == "geladeira_side":
                add_parte(*p_loc(-hw, -hd, -0.006, -hd + 0.05, z0 + 0.04, z0 + h - 0.01), cor1, "#334155", 1.0, 0.25, 0.50)
                add_parte(*p_loc(0.006, -hd, hw, -hd + 0.05, z0 + 0.04, z0 + h - 0.01), cor1, "#334155", 1.0, 0.25, 0.50)
                add_parte(*p_loc(-0.04, -hd - 0.025, -0.02, -hd, z0 + 0.85, z0 + 1.45), cor3, "#0f172a", 1.0, 0.30, 0.60)
                add_parte(*p_loc(0.02, -hd - 0.025, 0.04, -hd, z0 + 0.85, z0 + 1.45), cor3, "#0f172a", 1.0, 0.30, 0.60)
            else:
                add_parte(*p_loc(-hw, -hd, hw, -hd + 0.05, z0 + 0.04, z0 + h * 0.64), cor1, "#334155", 1.0, 0.25, 0.50)
                add_parte(*p_loc(-hw, -hd, hw, -hd + 0.05, z0 + h * 0.66, z0 + h), cor1, "#334155", 1.0, 0.25, 0.50)
                add_parte(*p_loc(-hw + 0.05, -hd - 0.025, -hw + 0.075, -hd, z0 + 0.85, z0 + 1.55), cor3, "#0f172a", 1.0, 0.30, 0.60)

        elif forma == "fogao":
            add_parte(*p_loc(-hw, -hd, hw, hd, z0, z0 + h - 0.03), cor1, "#334155", 1.0, 0.35, 0.35)
            add_parte(*p_loc(-hw + 0.04, -hd - 0.01, hw - 0.04, -hd, z0 + 0.14, z0 + h - 0.18), cor2, "#0f172a", 1.0, 0.18, 0.40)
            add_parte(*p_loc(-hw, -hd, hw, hd, z0 + h - 0.03, z0 + h), cor2, "#0f172a", 1.0, 0.22, 0.30)

        elif forma == "lavadora":
            add_parte(*p_loc(-hw, -hd, hw, hd, z0, z0 + h), cor1, "#94a3b8", 1.0, 0.35, 0.15)
            add_parte(*p_loc(-hw * 0.55, -hd - 0.02, hw * 0.55, -hd, z0 + 0.22, z0 + 0.62), cor2, "#0f172a", 1.0, 0.15, 0.40)

        elif forma == "planta_red":
            r = 0.5 * min(w, d)
            h_vaso = min(0.42, h * 0.36)
            # Vaso cerâmico cônico + tronco + copa em camadas verdes!
            add_parte(*c_loc(0.0, 0.0, r * 0.44, r * 0.58, z0, z0 + h_vaso, lados=12), cor2, "#475569", 1.0, 0.72, 0.02)
            add_parte(*c_loc(0.0, 0.0, r * 0.10, r * 0.07, z0 + h_vaso, z0 + h * 0.68, lados=8), "#6b4423", "#3f2e21", 1.0, 0.85, 0.0)
            add_parte(*c_loc(0.0, 0.0, r * 0.92, r * 0.55, z0 + h * 0.46, z0 + h * 0.78, lados=10), cor1, cor3, 1.0, 0.85, 0.0)
            add_parte(*c_loc(0.0, 0.0, r * 0.68, r * 0.18, z0 + h * 0.72, z0 + h, lados=10), cor3, cor1, 1.0, 0.85, 0.0)

        elif forma == "jardineira":
            h_vaso = min(0.45, h * 0.48)
            add_parte(*p_loc(-hw, -hd, hw, hd, z0, z0 + h_vaso), cor2, "#334155", 1.0, 0.78, 0.02)
            n_pl = max(2, int(round(w / 0.38)))
            r_p = min(hd * 0.85, (w / n_pl) * 0.46)
            for k in range(n_pl):
                lx = -hw + (k + 0.5) * (w / n_pl)
                add_parte(*c_loc(lx, 0.0, r_p, r_p * 0.35, z0 + h_vaso, z0 + h, lados=8), cor1, cor3, 1.0, 0.85, 0.0)

        elif forma == "luminaria_piso":
            r = 0.5 * min(w, d)
            add_parte(*c_loc(0.0, 0.0, r * 0.65, r * 0.65, z0, z0 + 0.03, lados=12), cor2, "#0f172a", 1.0, 0.35, 0.45)
            add_parte(*c_loc(0.0, 0.0, 0.02, 0.02, z0 + 0.03, z0 + h - 0.32, lados=8), cor2, "#0f172a", 1.0, 0.35, 0.45)
            add_parte(*c_loc(0.0, 0.0, r, r * 0.72, z0 + h - 0.34, z0 + h, lados=14), cor1, "#78716c", 0.92, 0.78, 0.0)

        elif forma == "fruteira":
            r = 0.5 * min(w, d)
            add_parte(*c_loc(0.0, 0.0, r * 0.55, r, z0, z0 + h * 0.65, lados=12), cor1, "#5c3d24", 1.0, 0.60, 0.04)
            add_parte(*c_loc(0.0, 0.0, r * 0.72, r * 0.35, z0 + h * 0.55, z0 + h, lados=10), cor2, cor3, 1.0, 0.65, 0.0)

        elif forma == "utensilio_red":
            r = 0.5 * min(w, d)
            add_parte(*c_loc(0.0, 0.0, r * 0.85, r * 0.80, z0, z0 + h, lados=12), cor1, "#0f172a", 1.0, 0.30, 0.35)

        elif forma == "mesa_centro":
            add_parte(*p_loc(-hw, -hd, hw, hd, z0 + h - 0.04, z0 + h), cor1, "#5c3d24", 1.0, 0.55, 0.04)
            for sx in (-hw + 0.06, hw - 0.06):
                for sy in (-hd + 0.06, hd - 0.06):
                    add_parte(*p_loc(sx - 0.025, sy - 0.025, sx + 0.025, sy + 0.025, z0, z0 + h - 0.04), cor2, "#0f172a", 1.0, 0.40, 0.35)

        else:
            # Criado, TV, quadro, micro-ondas, tapete, cafeteira
            add_parte(*p_loc(-hw, -hd, hw, hd, z0, z0 + h), cor1, "#334155", 1.0, 0.65, 0.08)

        pontos_marc.append({
            "id": o["id"],
            "x": cx,
            "y": cy,
            "z": round(z0 + h + 0.06, 4),
            "info": (
                f"<b>🛋️ {o['id']} — {o['nome']}</b> ({o['categoria']})<br>"
                f"Dim: {w:.2f} × {d:.2f} × {h:.2f}m | Base Z: {o['z_base']:+.2f}m | Rot: {ang:.0f}°<br>"
                f"Ambiente: {o['ambiente'] or '(Geral)'}"
            ),
        })

    return {
        "malhas": malhas_todas,
        "humanizacao_3d": list(grupos_por_chave.values()),
        "pontos_humanizacao": pontos_marc,
    }


# ==============================================================================
# 3. PROJEÇÃO EM VISTAS INTERNAS, CORTES E FACHADAS (2D PLOTLY & DXF)
# ==============================================================================

def projetar_humanizacao_para_vista_2d(
    dados: dict,
    cfg_global: dict,
    proj_fn,
    L_plano: float,
    profundidade: float,
    eh_vista_interna: bool = False,
    eh_fachada: bool = False,
    amb_alvo: str | None = None,
) -> list[dict]:
    """
    Projeta os volumes e detalhes arquitetônicos dos blocos de humanização no plano da vista/corte,
    retornando itens compatíveis com a fila de oclusão de `motor_vistas_cortes.py`.
    """
    if eh_fachada:
        return []
    objs = [normalizar_objeto_humanizacao(dict(o), idx=i) for i, o in enumerate(dados.get("humanizacao", []), start=1) if o.get("ativo", True)]
    if not objs:
        return []

    z_piso_base = float((cfg_global or {}).get("nivel_piso_base", 0.0))
    amb_map = {a["nome"]: a for a in dados.get("ambientes", [])}
    itens: list[dict] = []

    def _emit_box_local(cx, cy, ang, x0, y0, x1, y1, z0, z1, opaco=True, sx=1.0, sy=1.0):
        cantos = [
            _tf_pt(cx, cy, ang, x0, y0, sx=sx, sy=sy),
            _tf_pt(cx, cy, ang, x1, y0, sx=sx, sy=sy),
            _tf_pt(cx, cy, ang, x1, y1, sx=sx, sy=sy),
            _tf_pt(cx, cy, ang, x0, y1, sx=sx, sy=sy),
        ]
        uvs = [proj_fn(px, py) for px, py in cantos]
        us, vs = [p[0] for p in uvs], [p[1] for p in uvs]
        if max(vs) < 0.005 or min(vs) > profundidade:
            return
        ua, ub = max(0.0, min(us)), min(L_plano, max(us))
        if (ub - ua) < 0.015 or (z1 - z0) < 0.01:
            return
        itens.append({
            "kind": "objeto",
            "v": max(0.005, min(vs)),
            "poly": box(ua, z0, ub, z1),
            "camada": "humanizacao",
            "chave_oculta": "humanizacao",
            "opaco": opaco,
            "obj": {},
        })

    for o in objs:
        if eh_vista_interna and amb_alvo and o["ambiente"] and o["ambiente"] != amb_alvo:
            continue
        spec = CATALOGO_HUMANIZACAO[o["modelo"]]
        forma = spec["forma"]
        amb = amb_map.get(o["ambiente"], {})
        z0 = float(amb.get("nivel_piso", z_piso_base)) + o["z_base"]
        cx, cy, ang = o["cx"], o["cy"], o["rotacao_graus"]
        sx_m = -1.0 if o.get("espelhar_x", False) else 1.0
        sy_m = -1.0 if o.get("espelhar_y", False) else 1.0
        w, d, h = o["largura"], o["profundidade"], o["altura"]
        hw, hd = w / 2.0, d / 2.0

        def emit_m(x0, y0, x1, y1, zb, zt, opaco=True):
            _emit_box_local(cx, cy, ang, x0, y0, x1, y1, zb, zt, opaco=opaco, sx=sx_m, sy=sy_m)

        if forma == "cama":
            emit_m(-hw, -hd, hw, hd - 0.08, z0, z0 + 0.54)
            emit_m(-hw - 0.04, hd - 0.10, hw + 0.04, hd, z0, z0 + h)
            emit_m(-hw + 0.08, hd - 0.46, hw - 0.08, hd - 0.14, z0 + 0.54, z0 + 0.68, opaco=False)
        elif forma == "sofa_l":
            enc = 0.22
            prof_c = min(0.95, d * 0.56)
            larg_ch = min(1.05, w * 0.38)
            y_fc = hd - prof_c
            x_chl = hw - larg_ch
            emit_m(-hw, y_fc, hw, hd, z0 + 0.08, z0 + 0.44)
            emit_m(x_chl, -hd, hw, y_fc, z0 + 0.08, z0 + 0.44)
            emit_m(-hw, hd - enc, hw, hd, z0 + 0.44, z0 + h)
        elif forma in ("sofa_reto", "poltrona"):
            enc = min(0.22, d * 0.25)
            emit_m(-hw, -hd, hw, hd, z0 + 0.08, z0 + 0.44)
            emit_m(-hw, hd - enc, hw, hd, z0 + 0.44, z0 + h)
        elif forma == "mesa_ret":
            emit_m(-hw, -hd, hw, hd, z0 + h - 0.045, z0 + h)
            emit_m(-hw + 0.06, -hd + 0.06, -hw + 0.12, hd - 0.06, z0, z0 + h - 0.045, opaco=False)
            emit_m(hw - 0.12, -hd + 0.06, hw - 0.06, hd - 0.06, z0, z0 + h - 0.045, opaco=False)
            for lx, ly, cang in _posicoes_cadeiras_mesa_ret(w, d, o["qtd_lugares"]):
                gx, gy = _tf_pt(cx, cy, ang, lx, ly, sx=sx_m, sy=sy_m)
                rad_c = math.radians(float(cang))
                cang_e = math.degrees(math.atan2(sx_m * math.sin(rad_c), sy_m * math.cos(rad_c)))
                _emit_box_local(gx, gy, ang + cang_e, -0.22, -0.22, 0.22, 0.22, z0 + 0.42, z0 + 0.48, opaco=False)
                _emit_box_local(gx, gy, ang + cang_e, -0.22, -0.22, 0.22, -0.16, z0, z0 + 0.84, opaco=False)
        elif forma == "mesa_red":
            r = 0.25 * (w + d)
            emit_m(-r, -r, r, r, z0 + h - 0.045, z0 + h)
            emit_m(-r * 0.22, -r * 0.22, r * 0.22, r * 0.22, z0, z0 + h - 0.045, opaco=False)
            for lx, ly, cang in _posicoes_cadeiras_mesa_red(2.0 * r, o["qtd_lugares"]):
                gx, gy = _tf_pt(cx, cy, ang, lx, ly, sx=sx_m, sy=sy_m)
                rad_c = math.radians(float(cang))
                cang_e = math.degrees(math.atan2(sx_m * math.sin(rad_c), sy_m * math.cos(rad_c)))
                _emit_box_local(gx, gy, ang + cang_e, -0.22, -0.22, 0.22, -0.16, z0, z0 + 0.84, opaco=False)
        elif forma == "planta_red":
            r = 0.5 * min(w, d)
            hv = min(0.42, h * 0.36)
            emit_m(-r * 0.55, -r * 0.55, r * 0.55, r * 0.55, z0, z0 + hv)
            emit_m(-r * 0.90, -r * 0.90, r * 0.90, r * 0.90, z0 + hv, z0 + h, opaco=False)
        else:
            emit_m(-hw, -hd, hw, hd, z0, z0 + h)

    return itens


# ==============================================================================
# 4. EXPORTAÇÃO DXF DA PLANTA BAIXA HUMANIZADA 2D
# ==============================================================================

def exportar_planta_humanizada_dxf(dados: dict) -> bytes:
    """Exporta Planta Baixa 2D com Paredes, Esquadrias, Textos de Ambientes e todos os Blocos de Humanização em CAD."""
    import ezdxf
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    for ly, cor in (
        ("ARQ_PAREDES", 7),
        ("ARQ_ESQUADRIAS", 4),
        ("ARQ_AMBIENTES", 2),
        ("ARQ_MOVEIS", 3),
        ("ARQ_HUMANIZACAO", 140),
        ("ARQ_HUMANIZACAO_PLANTAS", 92),
        ("ARQ_HUMANIZACAO_ELETROS", 8),
        ("ARQ_HUMANIZACAO_TEXTOS", 9),
    ):
        if ly not in doc.layers:
            doc.layers.add(ly, color=cor)

    for w in dados.get("paredes", []):
        msp.add_line((float(w["x1"]), float(w["y1"])), (float(w["x2"]), float(w["y2"])), dxfattribs={"layer": "ARQ_PAREDES"})

    for e in dados.get("esquadrias", []):
        if not e.get("ativa", True):
            continue
        p1, p2 = e.get("p1_vao"), e.get("p2_vao")
        if p1 and p2:
            msp.add_line((float(p1[0]), float(p1[1])), (float(p2[0]), float(p2[1])), dxfattribs={"layer": "ARQ_ESQUADRIAS"})

    for a in dados.get("ambientes", []):
        msp.add_text(
            f"{a['nome']} ({float(a.get('area', 0)):.2f} m2)",
            dxfattribs={"layer": "ARQ_AMBIENTES", "height": 0.14, "insert": (float(a["cx"]), float(a["cy"]))},
        )

    for o_raw in dados.get("humanizacao", []):
        if not o_raw.get("ativo", True):
            continue
        o = normalizar_objeto_humanizacao(dict(o_raw))
        cat = o["categoria"]
        ly = "ARQ_HUMANIZACAO_PLANTAS" if "Planta" in cat else ("ARQ_HUMANIZACAO_ELETROS" if "Eletros" in cat else "ARQ_HUMANIZACAO")
        geom = gerar_geometria_planta_2d_objeto(o)
        for p1, p2 in geom["linhas"]:
            msp.add_line(p1, p2, dxfattribs={"layer": ly})
        for ccx, ccy, cr in geom["circulos"]:
            msp.add_circle((ccx, ccy), cr, dxfattribs={"layer": ly})
        msp.add_text(
            o["id"],
            dxfattribs={"layer": "ARQ_HUMANIZACAO_TEXTOS", "height": 0.08, "insert": (o["cx"], o["cy"])},
        )

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")


# ==============================================================================
# 5. PROCESSAMENTO DOS COMANDOS DA PLANTA 2D INTERATIVA (CLIQUE / ARRASTAR / GIRAR)
# ==============================================================================

def _detectar_ambiente_ponto(dados: dict, px: float, py: float) -> str:
    pt = Point(float(px), float(py))
    for a in dados.get("ambientes", []):
        poly = a.get("poligono")
        if poly and len(poly) >= 4:
            try:
                if Polygon(poly).buffer(0.08).contains(pt):
                    return str(a["nome"])
            except Exception:
                pass
    return ""


def processar_comando_humanizacao_2d(dados: dict, raw_json: str, ultimo_proc: str = "") -> tuple[bool, str, str]:
    """
    Processa ações vindas do canvas HTML5 2D interativo:
      - `ADD_HUM`: clique direto na planta para posicionar novo bloco paramétrico
      - `UPDATE_HUM`: arrastar/girar/redimensionar/trocar cor/lugares/altura Z de bloco existente
      - `DUP_HUM`: duplicar bloco selecionado
      - `DEL_HUM`: excluir bloco selecionado
      - `BATCH_MOVE_HUM`: mover/girar vários blocos de uma vez
    """
    if not raw_json or raw_json == ultimo_proc:
        return False, "", ultimo_proc
    try:
        cmd = json.loads(raw_json)
    except Exception:
        return False, "", raw_json

    dados.setdefault("humanizacao", [])
    lista = dados["humanizacao"]
    acao = str(cmd.get("action") or "").upper()

    if acao == "ADD_HUM":
        usados = {str(x.get("id", "")).upper() for x in lista}
        nx = 1
        while f"HUM{nx:02d}" in usados:
            nx += 1
        px, py = float(cmd.get("cx", 2.0)), float(cmd.get("cy", 2.0))
        amb = _detectar_ambiente_ponto(dados, px, py)
        novo = criar_objeto_humanizacao(
            modelo=str(cmd.get("modelo") or OPCOES_MODELOS_HUM[0]),
            idx=nx,
            cx=px,
            cy=py,
            ambiente=amb,
            rotacao_graus=float(cmd.get("rotacao_graus", 0.0)),
            largura=cmd.get("largura"),
            profundidade=cmd.get("profundidade"),
            altura=cmd.get("altura"),
            z_base=cmd.get("z_base"),
            qtd_lugares=cmd.get("qtd_lugares"),
            cor=cmd.get("cor"),
            espelhar_x=bool(cmd.get("espelhar_x", False)),
            espelhar_y=bool(cmd.get("espelhar_y", False)),
        )
        lista.append(novo)
        return True, f"🛋️ {novo['id']} ({novo['nome']}) posicionado em {amb or 'planta'}!", raw_json

    if acao == "UPDATE_HUM":
        hid = str(cmd.get("id") or "").upper()
        alvo = next((x for x in lista if str(x.get("id", "")).upper() == hid), None)
        if alvo is None:
            return False, "", raw_json
        for campo in ("modelo", "nome", "cor", "ativo", "espelhar_x", "espelhar_y"):
            if campo in cmd and cmd[campo] is not None:
                alvo[campo] = cmd[campo]
        for campo in ("cx", "cy", "largura", "profundidade", "altura", "z_base", "rotacao_graus"):
            if campo in cmd and cmd[campo] is not None:
                alvo[campo] = float(cmd[campo])
        if "qtd_lugares" in cmd and cmd["qtd_lugares"] is not None:
            alvo["qtd_lugares"] = int(cmd["qtd_lugares"])
        amb_det = _detectar_ambiente_ponto(dados, alvo["cx"], alvo["cy"])
        if amb_det:
            alvo["ambiente"] = amb_det
        normalizar_objeto_humanizacao(alvo)
        return True, f"✅ {alvo['id']} ({alvo['nome']}) atualizado!", raw_json

    if acao == "DUP_HUM":
        hid = str(cmd.get("id") or "").upper()
        orig = next((x for x in lista if str(x.get("id", "")).upper() == hid), None)
        if orig is None:
            return False, "", raw_json
        usados = {str(x.get("id", "")).upper() for x in lista}
        nx = 1
        while f"HUM{nx:02d}" in usados:
            nx += 1
        copia = dict(orig)
        copia["id"] = f"HUM{nx:02d}"
        copia["cx"] = round(float(orig["cx"]) + 0.35, 4)
        copia["cy"] = round(float(orig["cy"]) - 0.35, 4)
        copia["ambiente"] = _detectar_ambiente_ponto(dados, copia["cx"], copia["cy"]) or orig.get("ambiente", "")
        normalizar_objeto_humanizacao(copia, idx=nx)
        lista.append(copia)
        return True, f"📋 Duplicado para {copia['id']} ({copia['nome']})!", raw_json

    if acao == "DEL_HUM":
        hid = str(cmd.get("id") or "").upper()
        antes = len(lista)
        dados["humanizacao"] = [x for x in lista if str(x.get("id", "")).upper() != hid]
        if len(dados["humanizacao"]) < antes:
            return True, f"🗑️ {hid} removido da planta!", raw_json
        return False, "", raw_json

    if acao == "BATCH_SYNC_HUM":
        itens_in = cmd.get("itens") or []
        mapa_at = {str(x.get("id", "")).upper(): x for x in lista}
        alterados = 0
        for it in itens_in:
            hid = str(it.get("id") or "").upper()
            alvo = mapa_at.get(hid)
            if alvo is None:
                continue
            for campo in ("cx", "cy", "largura", "profundidade", "altura", "z_base", "rotacao_graus"):
                if campo in it and it[campo] is not None:
                    alvo[campo] = float(it[campo])
            if "qtd_lugares" in it and it["qtd_lugares"] is not None:
                alvo["qtd_lugares"] = int(it["qtd_lugares"])
            if "cor" in it and it["cor"]:
                alvo["cor"] = str(it["cor"])
            if "espelhar_x" in it and it["espelhar_x"] is not None:
                alvo["espelhar_x"] = bool(it["espelhar_x"])
            if "espelhar_y" in it and it["espelhar_y"] is not None:
                alvo["espelhar_y"] = bool(it["espelhar_y"])
            amb_det = _detectar_ambiente_ponto(dados, alvo["cx"], alvo["cy"])
            if amb_det:
                alvo["ambiente"] = amb_det
            normalizar_objeto_humanizacao(alvo)
            alterados += 1
        return (alterados > 0), f"💾 {alterados} objeto(s) sincronizado(s) com Vistas, 3D e Passeio!", raw_json

    return False, "", raw_json
