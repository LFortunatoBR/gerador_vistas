"""
Motor Paramétrico Master de Humanização Arquitetônica
(2D Planta Baixa CAD, 2D Vistas/Cortes/Fachadas/DXF e 3D Maquete/Passeio 1ª Pessoa).

Suporta:
- 85 blocos paramétricos em 11 categorias (Dormitório, Sala, Poltronas Renomadas, Lareiras/Fogo,
  Jantar, Cozinha/Eletros/Banho, Utensílios, Jardim/Árvores/Arbustos, Veículos, Pessoas/Animais e Esquadrias);
- Espelhamento Horizontal (`espelhar_x`) e Vertical (`espelhar_y`) fiel em 2D, Vistas e 3D;
- Cota `z_base` negativa (`-15,00 m` a `+30,00 m`) para jardins rebaixados, desníveis e subsolos;
- Importação em 1 clique de todas as esquadrias do projeto (`dados["esquadrias"]`) em suas posições exatas.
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


def _roda_local(cx: float, cy: float, ang_deg: float, lx: float, ly: float, raio: float, larg_pneu: float, z_centro: float, lados: int = 10, sx: float = 1.0, sy: float = 1.0):
    """Cria cilindro horizontal (eixo paralelo ao eixo X local) para rodas de carro, moto e bicicleta."""
    if raio < 0.02 or larg_pneu < 0.01:
        return [], []
    x_a = lx - larg_pneu / 2.0
    x_b = lx + larg_pneu / 2.0
    xa, xb = (x_a * sx, x_b * sx) if sx >= 0 else (x_b * sx, x_a * sx)
    verts = []
    for x_side in (xa, xb):
        for k in range(lados):
            a = 2.0 * math.pi * k / lados
            py_loc = ly * sy + raio * math.cos(a)
            pz = z_centro + raio * math.sin(a)
            gx, gy = _tf_pt(cx, cy, ang_deg, x_side, py_loc)
            verts.append((gx, gy, float(pz)))
    ic0 = 2 * lados
    ic1 = 2 * lados + 1
    g0 = _tf_pt(cx, cy, ang_deg, xa, ly * sy)
    g1 = _tf_pt(cx, cy, ang_deg, xb, ly * sy)
    verts.append((g0[0], g0[1], float(z_centro)))
    verts.append((g1[0], g1[1], float(z_centro)))
    quads = []
    for k in range(lados):
        kn = (k + 1) % lados
        quads.append((k, lados + k, lados + kn, kn))
        quads.append((ic0, k, kn, kn))
        quads.append((ic1, lados + kn, lados + k, lados + k))
    return verts, quads


def _resolver_modelo(modelo: str) -> str:
    if modelo in CATALOGO_HUMANIZACAO:
        return modelo
    if modelo == "Mesa de Centro":
        return "Mesa de Centro Retangular"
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
    origem_esq_id: str = "",
    alizar_int_larg: float | None = None,
    alizar_int_esp: float | None = None,
    alizar_ext_larg: float | None = None,
    alizar_ext_esp: float | None = None,
) -> dict:
    mod_ok = _resolver_modelo(modelo)
    spec = CATALOGO_HUMANIZACAO[mod_ok]
    def_ai_l = float(spec.get("alizar_int_larg", 0.0))
    def_ai_e = float(spec.get("alizar_int_esp", 0.0))
    def_ae_l = float(spec.get("alizar_ext_larg", 0.0))
    def_ae_e = float(spec.get("alizar_ext_esp", 0.0))
    return {
        "id": f"HUM{idx:02d}",
        "ativo": True,
        "modelo": mod_ok,
        "categoria": spec["categoria"],
        "nome": str(nome or mod_ok.split("(")[0].strip())[:44],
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
        "origem_esq_id": str(origem_esq_id or "").strip(),
        "alizar_int_larg": round(max(0.0, min(0.30, float(def_ai_l if alizar_int_larg is None else alizar_int_larg))), 4),
        "alizar_int_esp": round(max(0.0, min(0.10, float(def_ai_e if alizar_int_esp is None else alizar_int_esp))), 4),
        "alizar_ext_larg": round(max(0.0, min(0.30, float(def_ae_l if alizar_ext_larg is None else alizar_ext_larg))), 4),
        "alizar_ext_esp": round(max(0.0, min(0.10, float(def_ae_e if alizar_ext_esp is None else alizar_ext_esp))), 4),
    }


def normalizar_objeto_humanizacao(obj: dict, idx: int = 1) -> dict:
    mod_ok = _resolver_modelo(str(obj.get("modelo") or ""))
    spec = CATALOGO_HUMANIZACAO[mod_ok]
    obj["id"] = str(obj.get("id") or f"HUM{idx:02d}").strip().upper()
    obj["ativo"] = bool(obj.get("ativo", True))
    obj["modelo"] = mod_ok
    obj["categoria"] = spec["categoria"]
    obj["nome"] = str(obj.get("nome") or mod_ok.split("(")[0].strip())[:44]
    obj["ambiente"] = str(obj.get("ambiente") or "").strip()
    obj["cx"] = round(float(obj.get("cx", 2.0)), 4)
    obj["cy"] = round(float(obj.get("cy", 2.0)), 4)
    obj["largura"] = round(max(0.10, min(12.0, float(obj.get("largura", spec["largura"])))), 3)
    obj["profundidade"] = round(max(0.03, min(12.0, float(obj.get("profundidade", spec["profundidade"])))), 3)
    obj["altura"] = round(max(0.01, min(15.0, float(obj.get("altura", spec["altura"])))), 3)
    obj["z_base"] = round(max(-15.0, min(30.0, float(obj.get("z_base", spec["z_base"])))), 3)
    obj["rotacao_graus"] = round(float(obj.get("rotacao_graus", 0.0)) % 360.0, 1)
    obj["espelhar_x"] = bool(obj.get("espelhar_x", False))
    obj["espelhar_y"] = bool(obj.get("espelhar_y", False))
    obj["qtd_lugares"] = max(0, min(14, int(obj.get("qtd_lugares", spec["qtd_lugares"]) or 0)))
    cor_v = str(obj.get("cor") or spec["cor_padrao"])
    obj["cor"] = cor_v if (cor_v in PALETA_CORES_HUMANIZACAO or cor_v.startswith("#")) else spec["cor_padrao"]
    obj["origem_esq_id"] = str(obj.get("origem_esq_id") or "").strip()
    obj["alizar_int_larg"] = round(max(0.0, min(0.30, float(obj.get("alizar_int_larg", spec.get("alizar_int_larg", 0.0)) if obj.get("alizar_int_larg") is not None else spec.get("alizar_int_larg", 0.0)))), 4)
    obj["alizar_int_esp"] = round(max(0.0, min(0.10, float(obj.get("alizar_int_esp", spec.get("alizar_int_esp", 0.0)) if obj.get("alizar_int_esp") is not None else spec.get("alizar_int_esp", 0.0)))), 4)
    obj["alizar_ext_larg"] = round(max(0.0, min(0.30, float(obj.get("alizar_ext_larg", spec.get("alizar_ext_larg", 0.0)) if obj.get("alizar_ext_larg") is not None else spec.get("alizar_ext_larg", 0.0)))), 4)
    obj["alizar_ext_esp"] = round(max(0.0, min(0.10, float(obj.get("alizar_ext_esp", spec.get("alizar_ext_esp", 0.0)) if obj.get("alizar_ext_esp") is not None else spec.get("alizar_ext_esp", 0.0)))), 4)
    return obj


def _posicoes_cadeiras_mesa_ret(w: float, d: float, n_lug: int) -> list[tuple[float, float, float]]:
    if n_lug <= 0:
        return []
    out = []
    if n_lug == 1:
        return [(0.0, -d / 2.0 - 0.24, 0.0)]
    if n_lug == 2:
        return [(0.0, -d / 2.0 - 0.24, 0.0), (0.0, d / 2.0 + 0.24, 180.0)]
    tem_pontas = (n_lug >= 6 and n_lug % 2 == 0) or (n_lug % 2 == 1)
    n_pontas = 2 if (tem_pontas and n_lug >= 6) else (1 if n_lug % 2 == 1 else 0)
    if n_lug == 4 and abs(w - d) < 0.25:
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
        out.append((r * math.cos(ang), r * math.sin(ang), math.degrees(ang) + 90.0))
    return out


# ==============================================================================
# IMPORTADOR EM 1 CLIQUE DE TODAS AS ESQUADRIAS DO PROJETO
# ==============================================================================

def _mapear_esquadria_para_modelo(esq: dict) -> tuple[str, int, str]:
    """Mapeia (tipo, tipologia, material) de `dados['esquadrias']` para o modelo exato de humanização."""
    eh_porta = str(esq.get("tipo", "Porta")) == "Porta"
    tip_u = str(esq.get("tipologia") or "").upper()
    mat_u = str(esq.get("material") or "").upper()

    if eh_porta:
        if "PIVOT" in tip_u:
            mod, lug = "Porta Pivotante (Entrada)", 1
        elif "CORRER" in tip_u:
            if "4" in tip_u:
                mod, lug = "Porta de Correr 4 Folhas (Panorâmica)", 4
            else:
                mod, lug = "Porta de Correr 2 Folhas (Vidro / Alumínio)", 2
        elif "2 FOLHA" in tip_u or "DUPLA" in tip_u:
            mod, lug = "Porta de Abrir 2 Folhas", 2
        elif "PORTAO" in tip_u or "PORTÃO" in tip_u or "GARAG" in tip_u:
            mod, lug = "Portão de Garagem (Basculante / Deslizante)", 0
        else:
            mod, lug = "Porta de Abrir 1 Folha", 1
        cor = "Alumínio Preto Fosco" if any(k in mat_u for k in ("ALUM", "PRETO", "VIDRO", "FERRO")) else "Madeira Natural (Freijó)"
        return mod, lug, cor
    else:
        if "BASCUL" in tip_u or "MAXIM" in tip_u:
            mod, lug = "Janela Maxim-Ar / Basculante", 1
        elif "FIX" in tip_u or "PELE" in tip_u:
            mod, lug = "Janela Fixa / Pele de Vidro", 1
        elif "4" in tip_u:
            mod, lug = "Janela de Correr 4 Folhas", 4
        else:
            mod, lug = "Janela de Correr 2 Folhas", 2
        cor = "Branco Fosco" if "BRANC" in mat_u else ("Madeira Natural (Freijó)" if "MADEIR" in mat_u else "Alumínio Preto Fosco")
        return mod, lug, cor


def importar_esquadrias_projeto_para_humanizacao(dados: dict, cfg_global: dict | None = None) -> tuple[int, int, str]:
    """
    Insere ou atualiza na camada `dados['humanizacao']` TODAS as esquadrias ativas do projeto
    (`dados['esquadrias']`), posicionadas exatamente nos vãos `(p1_vao, p2_vao)` com largura,
    altura, espessura, peitoril/soleira e ângulo exatos.
    """
    dados.setdefault("humanizacao", [])
    lista = dados["humanizacao"]
    esqs_at = [e for e in dados.get("esquadrias", []) if e.get("ativa", True)]
    if not esqs_at:
        return 0, 0, "Nenhuma esquadria ativa encontrada no projeto."

    mapa_exist = {str(o.get("origem_esq_id") or "").upper(): o for o in lista if o.get("origem_esq_id")}
    usados = {str(o.get("id") or "").upper() for o in lista}
    criadas = 0
    atualizadas = 0

    for esq in esqs_at:
        eid = str(esq.get("id") or "").strip().upper()
        p1 = esq.get("p1_vao")
        p2 = esq.get("p2_vao")
        if p1 and p2:
            cx = 0.5 * (float(p1[0]) + float(p2[0]))
            cy = 0.5 * (float(p1[1]) + float(p2[1]))
            ang = math.degrees(math.atan2(float(p2[1]) - float(p1[1]), float(p2[0]) - float(p1[0]))) % 360.0
            larg_geom = math.hypot(float(p2[0]) - float(p1[0]), float(p2[1]) - float(p1[1]))
        else:
            cx = float(esq.get("cx", 2.0))
            cy = float(esq.get("cy", 2.0))
            ang = 0.0
            larg_geom = float(esq.get("largura", 0.80))

        larg = round(max(0.30, float(esq.get("largura", larg_geom) or larg_geom)), 3)
        alt = round(max(0.30, float(esq.get("altura", 2.10 if esq.get("tipo") == "Porta" else 1.20))), 3)
        esp = round(max(0.08, float(esq.get("espessura", 0.15) or 0.15)), 3)
        eh_porta = str(esq.get("tipo", "Porta")) == "Porta"
        zb = round(float(esq.get("soleira", 0.02)) if eh_porta else float(esq.get("peitoril", 1.00)), 3)
        esp_x = str(esq.get("sentido_abertura") or "").upper() == "ESQUERDA"
        mod, lug, cor = _mapear_esquadria_para_modelo(esq)
        nome_ex = f"{eid} — {esq.get('tipo', 'Porta')} ({larg:.2f}×{alt:.2f}m)"
        sp_m = CATALOGO_HUMANIZACAO.get(mod, {})
        ai_l = float(esq.get("alizar_int_larg", sp_m.get("alizar_int_larg", 0.07 if eh_porta else 0.05)))
        ai_e = float(esq.get("alizar_int_esp", sp_m.get("alizar_int_esp", 0.015)))
        ae_l = float(esq.get("alizar_ext_larg", sp_m.get("alizar_ext_larg", 0.07 if eh_porta else 0.05)))
        ae_e = float(esq.get("alizar_ext_esp", sp_m.get("alizar_ext_esp", 0.015)))

        if eid and eid in mapa_exist:
            alvo = mapa_exist[eid]
            alvo.update({
                "ativo": True,
                "modelo": mod,
                "nome": nome_ex[:44],
                "ambiente": str(esq.get("ambiente") or ""),
                "cx": round(cx, 4),
                "cy": round(cy, 4),
                "largura": larg,
                "profundidade": esp,
                "altura": alt,
                "z_base": zb,
                "rotacao_graus": round(ang, 1),
                "espelhar_x": esp_x,
                "qtd_lugares": lug,
                "cor": cor,
                "origem_esq_id": eid,
                "alizar_int_larg": round(ai_l, 4),
                "alizar_int_esp": round(ai_e, 4),
                "alizar_ext_larg": round(ae_l, 4),
                "alizar_ext_esp": round(ae_e, 4),
            })
            normalizar_objeto_humanizacao(alvo)
            atualizadas += 1
        else:
            nx = 1
            while f"HUM{nx:02d}" in usados:
                nx += 1
            novo = criar_objeto_humanizacao(
                modelo=mod,
                idx=nx,
                cx=cx,
                cy=cy,
                ambiente=str(esq.get("ambiente") or ""),
                rotacao_graus=ang,
                largura=larg,
                profundidade=esp,
                altura=alt,
                z_base=zb,
                qtd_lugares=lug,
                cor=cor,
                nome=nome_ex,
                espelhar_x=esp_x,
                origem_esq_id=eid,
                alizar_int_larg=ai_l,
                alizar_int_esp=ai_e,
                alizar_ext_larg=ae_l,
                alizar_ext_esp=ae_e,
            )
            usados.add(novo["id"])
            lista.append(novo)
            criadas += 1

    return criadas, atualizadas, f"🚪🪟 Esquadrias sincronizadas: {criadas} adicionada(s) e {atualizadas} atualizada(s) em suas posições exatas!"


# ==============================================================================
# 1. GERADOR DE GEOMETRIA 2D EM PLANTA BAIXA (LINHAS & CÍRCULOS CAD)
# ==============================================================================

def gerar_geometria_planta_2d_objeto(obj: dict) -> dict:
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
        add_seg(x0, y0, x1, y0); add_seg(x1, y0, x1, y1); add_seg(x1, y1, x0, y1); add_seg(x0, y1, x0, y0)

    def add_circ(lx, ly, r):
        px, py = _tf_pt(cx, cy, ang, lx, ly, sx=sx_m, sy=sy_m)
        circulos.append((px, py, float(r)))

    def add_arco(lx, ly, r, a0_deg, a1_deg, steps=12):
        pts_a = []
        for k in range(steps + 1):
            a = math.radians(a0_deg + (a1_deg - a0_deg) * (k / steps))
            pts_a.append((lx + r * math.cos(a), ly + r * math.sin(a)))
        for k in range(steps):
            add_seg(pts_a[k][0], pts_a[k][1], pts_a[k + 1][0], pts_a[k + 1][1])

    def add_cadeira_local(ccx, ccy, cang, cw=0.44, cd=0.44):
        rad = math.radians(cang)
        c, s = math.cos(rad), math.sin(rad)

        def loc(u, v):
            return (ccx + u * c - v * s, ccy + u * s + v * c)

        pts = [loc(-cw / 2, -cd / 2), loc(cw / 2, -cd / 2), loc(cw / 2, cd / 2), loc(-cw / 2, cd / 2)]
        for k in range(4):
            a, b = pts[k], pts[(k + 1) % 4]
            add_seg(a[0], a[1], b[0], b[1])
        e0, e1 = loc(-cw / 2, -cd / 2 + 0.07), loc(cw / 2, -cd / 2 + 0.07)
        add_seg(e0[0], e0[1], e1[0], e1[1])

    if forma in ("cama", "beliche", "berco"):
        add_rect(-hw, -hd, hw, hd)
        add_seg(-hw, hd - 0.10, hw, hd - 0.10)
        add_seg(-hw, 0.12 * d, hw, 0.12 * d)
        add_seg(-hw, 0.04 * d, hw, 0.04 * d)
        n_tr = 1 if w < 1.15 else 2
        tw = (w - 0.16 - (n_tr - 1) * 0.08) / n_tr
        for k in range(n_tr):
            tx0 = -hw + 0.08 + k * (tw + 0.08)
            add_rect(tx0, hd - 0.48, tx0 + tw, hd - 0.14)
        if forma == "beliche":
            add_rect(hw - 0.08, -hd + 0.20, hw + 0.04, -hd + 0.65)
        elif forma == "berco":
            add_rect(-hw + 0.05, -hd + 0.05, hw - 0.05, hd - 0.05)

    elif forma == "sofa_reto":
        add_rect(-hw, -hd, hw, hd)
        br, enc = min(0.16, w * 0.10), min(0.22, d * 0.25)
        add_rect(-hw, -hd, -hw + br, hd)
        add_rect(hw - br, -hd, hw, hd)
        add_rect(-hw + br, hd - enc, hw - br, hd)
        n_ass = max(2, min(6, o["qtd_lugares"] or 3))
        span_i = max(0.2, w - 2 * br)
        for k in range(1, n_ass):
            lx = -hw + br + k * (span_i / n_ass)
            add_seg(lx, -hd, lx, hd - enc)

    elif forma == "sofa_l":
        br, enc = 0.16, 0.22
        prof_c, larg_ch = min(0.95, d * 0.56), min(1.05, w * 0.38)
        y_fc, x_chl = hd - prof_c, hw - larg_ch
        add_seg(-hw, hd, hw, hd); add_seg(hw, hd, hw, -hd); add_seg(hw, -hd, x_chl, -hd)
        add_seg(x_chl, -hd, x_chl, y_fc); add_seg(x_chl, y_fc, -hw, y_fc); add_seg(-hw, y_fc, -hw, hd)
        add_seg(-hw, hd - enc, hw, hd - enc)
        add_seg(-hw + br, y_fc, -hw + br, hd)
        add_seg(hw - br, -hd, hw - br, hd)
        n_div = max(2, min(5, o["qtd_lugares"] or 4))
        for k in range(1, n_div):
            lx = -hw + br + k * ((w - 2 * br) / n_div)
            add_seg(lx, -hd if lx >= x_chl else y_fc, lx, hd - enc)

    elif forma in ("poltrona", "poltrona_mole", "poltrona_barcelona", "poltrona_paulistano", "poltrona_costela"):
        add_rect(-hw, -hd, hw, hd)
        br, enc = min(0.14, w * 0.17), min(0.20, d * 0.25)
        if forma == "poltrona_mole":
            add_rect(-hw, -hd + 0.06, -hw + 0.16, hd - 0.06)
            add_rect(hw - 0.16, -hd + 0.06, hw, hd - 0.06)
            add_rect(-hw + 0.14, hd - 0.28, hw - 0.14, hd - 0.04)
            add_seg(-hw + 0.14, 0.0, hw - 0.14, 0.0)
        elif forma == "poltrona_barcelona":
            add_seg(-hw, hd - 0.16, hw, hd - 0.16)
            for k in (1, 2):
                add_seg(-hw + k * w / 3.0, -hd, -hw + k * w / 3.0, hd - 0.16)
            add_seg(-hw, -hd * 0.2, hw, -hd * 0.2)
        elif forma == "poltrona_costela":
            for k in range(1, 6):
                ly = -hd + k * (d / 6.0)
                add_seg(-hw + 0.04, ly, hw - 0.04, ly)
        elif forma == "poltrona_paulistano":
            add_rect(-hw + 0.05, -hd + 0.06, hw - 0.05, hd - 0.06)
            add_seg(-hw, hd - 0.18, hw, hd - 0.18)
        else:
            add_rect(-hw, -hd, -hw + br, hd)
            add_rect(hw - br, -hd, hw, hd)
            add_rect(-hw + br, hd - enc, hw - br, hd)

    elif forma == "poltrona_eames":
        # Poltrona no topo (+Y) + Puff otomana na frente (-Y)
        add_rect(-hw, -0.05 * hd, hw, hd)
        add_rect(-hw + 0.12, hd - 0.26, hw - 0.12, hd - 0.04)
        add_rect(-hw * 0.80, -hd, hw * 0.80, -0.32 * hd)
        add_seg(-hw * 0.80, -0.66 * hd, hw * 0.80, -0.66 * hd)

    elif forma == "poltrona_egg":
        r = 0.5 * min(w, d)
        add_circ(0.0, 0.0, r)
        add_arco(0.0, 0.02 * d, r * 0.72, 15, 165, steps=12)
        add_seg(-r * 0.65, -r * 0.25, r * 0.65, -r * 0.25)

    elif forma == "poltrona_balanco":
        # Dois arcos/trilhos de balanço nas laterais + assento e encosto
        add_rect(-hw, -hd, -hw + 0.06, hd)
        add_rect(hw - 0.06, -hd, hw, hd)
        add_rect(-hw + 0.06, -hd * 0.72, hw - 0.06, hd * 0.72)
        add_rect(-hw + 0.08, hd * 0.42, hw - 0.08, hd * 0.72)

    elif forma in ("chaise_jardim", "espreguicadeira"):
        add_rect(-hw, -hd, hw, hd)
        add_seg(-hw, hd * 0.34, hw, hd * 0.34)
        add_rect(-hw + 0.08, hd - 0.26, hw - 0.08, hd - 0.06)
        if forma == "espreguicadeira":
            add_seg(-hw, -hd * 0.18, hw, -hd * 0.18)
            add_circ(-hw + 0.05, hd - 0.08, 0.05)
            add_circ(hw - 0.05, hd - 0.08, 0.05)
        else:
            add_seg(-hw, 0.0, hw, 0.0)

    elif forma == "ombrelone":
        r = 0.5 * min(w, d)
        add_circ(0.0, 0.0, r)
        add_circ(0.0, 0.0, r * 0.12)
        for k in range(8):
            a = 2.0 * math.pi * k / 8.0
            add_seg(0.0, 0.0, r * math.cos(a), r * math.sin(a))

    elif forma == "spa_externo":
        add_rect(-hw, -hd, hw, hd)
        add_rect(-hw + 0.16, -hd + 0.16, hw - 0.16, hd - 0.16)
        add_circ(0.0, 0.0, min(hw, hd) * 0.36)

    elif forma == "mesa_centro_red":
        r = 0.5 * min(w, d)
        add_circ(0.0, 0.0, r)
        add_circ(0.0, 0.0, r * 0.86)

    elif forma == "lareira_eco":
        add_rect(-hw, -hd, hw, hd)
        add_rect(-hw * 0.72, -hd * 0.32, hw * 0.72, hd * 0.32)
        add_seg(-hw * 0.55, 0.0, hw * 0.55, 0.0)

    elif forma in ("lareira_chamine", "churrasqueira"):
        add_rect(-hw, -hd, hw, hd)
        add_rect(-hw + 0.12, -hd + 0.10, hw - 0.12, hd - 0.12)
        add_seg(-hw + 0.14, -hd + 0.12, hw - 0.14, hd - 0.14)
        add_seg(-hw + 0.14, hd - 0.14, hw - 0.14, -hd + 0.12)

    elif forma == "fogo_chao":
        r = 0.5 * min(w, d)
        add_circ(0.0, 0.0, r)
        add_circ(0.0, 0.0, r * 0.62)
        for k in range(6):
            a = k * math.pi / 3.0
            add_seg(0.0, 0.0, r * 0.50 * math.cos(a), r * 0.50 * math.sin(a))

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

    elif forma == "cadeira_escritorio":
        r = 0.5 * min(w, d)
        add_circ(0.0, 0.0, r * 0.92)
        add_rect(-hw * 0.72, -hd * 0.68, hw * 0.72, hd * 0.72)
        add_seg(-hw * 0.72, hd * 0.52, hw * 0.72, hd * 0.52)

    elif forma in ("banqueta", "pufe", "utensilio_red", "fruteira", "luminaria_piso"):
        r = 0.5 * min(w, d)
        add_circ(0.0, 0.0, r)
        add_circ(0.0, 0.0, r * 0.45)

    elif forma == "escrivaninha":
        add_rect(-hw, -hd, hw, hd)
        add_cadeira_local(0.0, -hd - 0.24, 0.0)

    elif forma in ("geladeira", "geladeira_side"):
        add_rect(-hw, -hd, hw, hd)
        add_seg(-hw, -hd + 0.06, hw, -hd + 0.06)
        if forma == "geladeira_side":
            add_seg(0.0, -hd, 0.0, -hd + 0.06)
        add_seg(-hw + 0.05, -hd + 0.10, hw - 0.05, hd - 0.05)

    elif forma == "fogao":
        add_rect(-hw, -hd, hw, hd)
        add_seg(-hw, -hd + 0.08, hw, -hd + 0.08)
        bocas = [(-hw * 0.48, -hd * 0.30, 0.08), (hw * 0.48, -hd * 0.30, 0.08), (-hw * 0.48, hd * 0.36, 0.09), (hw * 0.48, hd * 0.36, 0.09)]
        if w >= 0.68:
            bocas.append((0.0, 0.04, 0.11))
        for bx, by, br in bocas:
            add_circ(bx, by, br)

    elif forma == "lavadora":
        add_rect(-hw, -hd, hw, hd)
        add_circ(0.0, 0.0, min(hw, hd) * 0.68)
        add_seg(-hw, hd - 0.09, hw, hd - 0.09)

    elif forma == "banheira":
        add_rect(-hw, -hd, hw, hd)
        add_rect(-hw + 0.10, -hd + 0.10, hw - 0.10, hd - 0.10)
        add_circ(-hw + 0.28, 0.0, 0.04)

    elif forma in ("planta_red", "arbusto_red", "arvore_grande", "palmeira_alta"):
        r = 0.5 * min(w, d)
        add_circ(0.0, 0.0, r)
        if forma == "arvore_grande":
            add_circ(0.0, 0.0, r * 0.72)
            add_circ(0.0, 0.0, r * 0.14)
            for k in range(12):
                a = 2.0 * math.pi * k / 12.0
                add_seg(r * 0.16 * math.cos(a), r * 0.16 * math.sin(a), r * 0.96 * math.cos(a), r * 0.96 * math.sin(a))
        elif forma == "palmeira_alta":
            add_circ(0.0, 0.0, r * 0.12)
            for k in range(10):
                a = 2.0 * math.pi * k / 10.0
                add_seg(0.0, 0.0, r * math.cos(a), r * math.sin(a))
                add_seg(r * 0.55 * math.cos(a), r * 0.55 * math.sin(a), r * 0.78 * math.cos(a + 0.18), r * 0.78 * math.sin(a + 0.18))
                add_seg(r * 0.55 * math.cos(a), r * 0.55 * math.sin(a), r * 0.78 * math.cos(a - 0.18), r * 0.78 * math.sin(a - 0.18))
        else:
            add_circ(0.0, 0.0, r * 0.62)
            for k in range(8):
                a = 2.0 * math.pi * k / 8.0
                add_seg(0.0, 0.0, r * math.cos(a), r * math.sin(a))

    elif forma in ("jardineira", "arbusto_linear"):
        add_rect(-hw, -hd, hw, hd)
        n_pl = max(2, int(round(w / 0.42)))
        r_p = min(hd * 0.88, (w / n_pl) * 0.46)
        for k in range(n_pl):
            lx = -hw + (k + 0.5) * (w / n_pl)
            add_circ(lx, 0.0, r_p)
            for m in range(6):
                a = m * math.pi / 3.0
                add_seg(lx, 0.0, lx + r_p * math.cos(a), r_p * math.sin(a))

    elif forma in ("carro", "carro_suv"):
        # Carro em planta CAD: carroceria chanfrada + para-brisa + teto + vidro traseiro + retrovisores
        add_rect(-hw * 0.92, -hd, hw * 0.92, hd)
        add_rect(-hw * 0.74, -hd * 0.36, hw * 0.74, hd * 0.42)
        add_seg(-hw * 0.88, -hd * 0.55, -hw * 0.74, -hd * 0.36)
        add_seg(hw * 0.88, -hd * 0.55, hw * 0.74, -hd * 0.36)
        add_seg(-hw * 0.86, hd * 0.65, -hw * 0.74, hd * 0.42)
        add_seg(hw * 0.86, hd * 0.65, hw * 0.74, hd * 0.42)
        # Retrovisores
        add_rect(-hw, -hd * 0.32, -hw * 0.92, -hd * 0.22)
        add_rect(hw * 0.92, -hd * 0.32, hw, -hd * 0.22)
        # Rodas nos cantos
        for rx_w in (-hw * 0.94, hw * 0.82):
            add_rect(rx_w, -hd * 0.78, rx_w + hw * 0.12, -hd * 0.46)
            add_rect(rx_w, hd * 0.46, rx_w + hw * 0.12, hd * 0.78)

    elif forma in ("moto", "bicicleta"):
        wt = 0.09 if forma == "moto" else 0.04
        add_rect(-wt, -hd, wt, -hd * 0.44)
        add_rect(-wt, hd * 0.44, wt, hd)
        add_rect(-hw * 0.35 if forma == "moto" else -0.05, -hd * 0.44, hw * 0.35 if forma == "moto" else 0.05, hd * 0.44)
        # Guidão frontal (-Y)
        add_seg(-hw, -hd * 0.48, hw, -hd * 0.48)

    elif forma in ("pessoa_pe", "pessoa_sentada"):
        # Ombros + cabeça em planta CAD
        add_rect(-hw, -hd * 0.55, hw, hd * 0.55)
        add_circ(0.0, 0.0, min(hw * 0.46, 0.12))
        if forma == "pessoa_sentada":
            add_rect(-hw * 0.85, -hd, hw * 0.85, -hd * 0.10)

    elif forma == "casal_pe":
        for ox in (-hw * 0.48, hw * 0.48):
            add_rect(ox - 0.22, -hd * 0.50, ox + 0.22, hd * 0.50)
            add_circ(ox, 0.0, 0.11)

    elif forma in ("cachorro", "gato"):
        # Corpo alongado + cabeça (-Y) + cauda (+Y)
        add_rect(-hw * 0.72, -hd * 0.45, hw * 0.72, hd * 0.55)
        add_circ(0.0, -hd * 0.68, min(hw * 0.62, hd * 0.24))
        add_seg(0.0, hd * 0.55, 0.0, hd)

    elif forma in ("esq_porta_abrir", "esq_porta_2f", "esq_porta_pivot", "esq_correr", "esq_basculante", "esq_fixa", "esq_portao"):
        ai_w, ai_e = float(o.get("alizar_int_larg", 0.0)), float(o.get("alizar_int_esp", 0.0))
        ae_w, ae_e = float(o.get("alizar_ext_larg", 0.0)), float(o.get("alizar_ext_esp", 0.0))
        # Alizar Interno (face -Y = -hd) e Alizar Externo (face +Y = +hd) em planta CAD
        if ai_w > 0.002 and ai_e > 0.001:
            ov = min(0.015, ai_w * 0.4)
            add_rect(-hw - ai_w, -hd - ai_e, -hw + ov, -hd)
            add_rect(hw - ov, -hd - ai_e, hw + ai_w, -hd)
        if ae_w > 0.002 and ae_e > 0.001:
            ov = min(0.015, ae_w * 0.4)
            add_rect(-hw - ae_w, hd, -hw + ov, hd + ae_e)
            add_rect(hw - ov, hd, hw + ae_w, hd + ae_e)

        if forma == "esq_porta_abrir":
            add_rect(-hw, -hd, -hw + 0.05, hd)
            add_rect(hw - 0.05, -hd, hw, hd)
            add_rect(-hw, -hd - w, -hw + 0.04, -hd)
            add_arco(-hw, -hd, w, 270, 360, steps=14)
        elif forma == "esq_porta_2f":
            add_rect(-hw, -hd, -hw + 0.05, hd)
            add_rect(hw - 0.05, -hd, hw, hd)
            add_rect(-hw, -hd - hw, -hw + 0.04, -hd)
            add_rect(hw - 0.04, -hd - hw, hw, -hd)
            add_arco(-hw, -hd, hw, 270, 360, steps=10)
            add_arco(hw, -hd, hw, 180, 270, steps=10)
        elif forma == "esq_porta_pivot":
            add_rect(-hw, -hd, -hw + 0.05, hd)
            add_rect(hw - 0.05, -hd, hw, hd)
            piv_x = -hw + w * 0.18
            add_rect(piv_x - 0.025, -hd - w * 0.82, piv_x + 0.025, hd + w * 0.18)
            add_arco(piv_x, 0.0, w * 0.82, 270, 360, steps=12)
        else:
            add_rect(-hw, -hd, hw, hd)
            if forma == "esq_correr":
                nf = max(2, min(6, o["qtd_lugares"] or 2))
                fw = w / nf
                for k in range(nf):
                    yk = -hd * 0.28 if (k % 2 == 0) else hd * 0.28
                    add_seg(-hw + k * fw, yk, -hw + (k + 1) * fw + 0.03, yk)
            elif forma == "esq_basculante":
                add_seg(-hw, 0.0, hw, 0.0)
                add_seg(-hw, -hd, hw, hd)
            else:
                add_seg(-hw, 0.0, hw, 0.0)
                add_seg(-hw, -hd * 0.25, hw, -hd * 0.25)

    elif forma == "tapete":
        add_rect(-hw, -hd, hw, hd)
        add_rect(-hw + 0.08, -hd + 0.08, hw - 0.08, hd - 0.08)

    else:
        add_rect(-hw, -hd, hw, hd)
        if forma == "utensilio_cafe":
            add_circ(-hw * 0.30, 0.0, min(hw, hd) * 0.35)
            add_circ(hw * 0.35, 0.0, min(hw, hd) * 0.28)

    contorno = [
        _tf_pt(cx, cy, ang, -hw, -hd, sx=sx_m, sy=sy_m),
        _tf_pt(cx, cy, ang, hw, -hd, sx=sx_m, sy=sy_m),
        _tf_pt(cx, cy, ang, hw, hd, sx=sx_m, sy=sy_m),
        _tf_pt(cx, cy, ang, -hw, hd, sx=sx_m, sy=sy_m),
        _tf_pt(cx, cy, ang, -hw, -hd, sx=sx_m, sy=sy_m),
    ]
    return {"linhas": linhas, "circulos": circulos, "contorno": contorno}


# ==============================================================================
# 2. GERADOR 3D MULTIPARTE COLORIDO (PASSEIO 3D + RAIO-X BIM + DXF 3D + IFC4)
# ==============================================================================

def gerar_malhas_3d_humanizacao(dados: dict, cfg_global: dict | None = None) -> dict:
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
        for px_c in (-cw / 2 + 0.03, cw / 2 - 0.03):
            for py_c in (-cd / 2 + 0.03, cd / 2 - 0.03):
                add_parte(*_prisma_local(gx, gy, ang_g, px_c - 0.02, py_c - 0.02, px_c + 0.02, py_c + 0.02, z0, z0 + h_ass), cor_perna, "#334155", 1.0, 0.55, 0.15)
        add_parte(*_prisma_local(gx, gy, ang_g, -cw / 2, -cd / 2, cw / 2, cd / 2, z0 + h_ass - 0.04, z0 + h_ass + 0.03), cor_est, "#475569", 1.0, 0.80, 0.0)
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

        def r_loc(lx, ly, raio, lp, zc, lados=10):
            return _roda_local(cx, cy, ang, lx, ly, raio, lp, zc, lados=lados, sx=sx_m, sy=sy_m)

        if forma == "cama":
            add_parte(*p_loc(-hw, -hd, hw, hd - 0.08, z0, z0 + 0.30), cor3, "#3f2e21", 1.0, 0.78, 0.02)
            add_parte(*p_loc(-hw + 0.02, -hd + 0.02, hw - 0.02, hd - 0.10, z0 + 0.30, z0 + 0.54), cor2, "#cbd5e1", 1.0, 0.90, 0.0)
            add_parte(*p_loc(-hw, -hd, hw, 0.12 * d, z0 + 0.53, z0 + 0.58), cor1, "#78716c", 1.0, 0.92, 0.0)
            add_parte(*p_loc(-hw - 0.04, hd - 0.10, hw + 0.04, hd, z0, z0 + h), cor1, "#57534e", 1.0, 0.86, 0.0)
            n_tr = 1 if w < 1.15 else 2
            tw = (w - 0.16 - (n_tr - 1) * 0.08) / n_tr
            for k in range(n_tr):
                tx0 = -hw + 0.08 + k * (tw + 0.08)
                add_parte(*p_loc(tx0, hd - 0.46, tx0 + tw, hd - 0.14, z0 + 0.54, z0 + 0.68), "#ffffff", "#cbd5e1", 1.0, 0.92, 0.0)

        elif forma == "beliche":
            for px_b in (-hw, hw - 0.06):
                for py_b in (-hd, hd - 0.06):
                    add_parte(*p_loc(px_b, py_b, px_b + 0.06, py_b + 0.06, z0, z0 + h), cor1, "#3f2e21", 1.0, 0.65, 0.02)
            add_parte(*p_loc(-hw + 0.04, -hd + 0.04, hw - 0.04, hd - 0.04, z0 + 0.28, z0 + 0.46), cor2, "#cbd5e1", 1.0, 0.90, 0.0)
            add_parte(*p_loc(-hw + 0.04, -hd + 0.04, hw - 0.04, hd - 0.04, z0 + 1.24, z0 + 1.42), cor2, "#cbd5e1", 1.0, 0.90, 0.0)
            add_parte(*p_loc(-hw, -hd, hw, -hd + 0.04, z0 + 1.42, z0 + h), cor1, "#3f2e21", 1.0, 0.65, 0.02)

        elif forma == "berco":
            add_parte(*p_loc(-hw, -hd, hw, hd, z0 + 0.30, z0 + 0.46), cor2, "#cbd5e1", 1.0, 0.90, 0.0)
            for px_b in (-hw, hw - 0.04):
                add_parte(*p_loc(px_b, -hd, px_b + 0.04, hd, z0, z0 + h), cor1, "#94a3b8", 1.0, 0.55, 0.02)
            for py_b in (-hd, hd - 0.04):
                add_parte(*p_loc(-hw, py_b, hw, py_b + 0.04, z0, z0 + h), cor1, "#94a3b8", 1.0, 0.55, 0.02)

        elif forma == "sofa_reto":
            br, enc = min(0.16, w * 0.10), min(0.22, d * 0.25)
            add_parte(*p_loc(-hw, -hd, hw, hd, z0 + 0.08, z0 + 0.44), cor1, "#475569", 1.0, 0.88, 0.0)
            add_parte(*p_loc(-hw, -hd, -hw + br, hd, z0 + 0.44, z0 + 0.64), cor1, "#475569", 1.0, 0.88, 0.0)
            add_parte(*p_loc(hw - br, -hd, hw, hd, z0 + 0.44, z0 + 0.64), cor1, "#475569", 1.0, 0.88, 0.0)
            add_parte(*p_loc(-hw + br, hd - enc, hw - br, hd, z0 + 0.44, z0 + h), cor2, "#475569", 1.0, 0.90, 0.0)

        elif forma == "sofa_l":
            br, enc = 0.16, 0.22
            prof_c, larg_ch = min(0.95, d * 0.56), min(1.05, w * 0.38)
            y_fc, x_chl = hd - prof_c, hw - larg_ch
            add_parte(*p_loc(-hw, y_fc, hw, hd, z0 + 0.08, z0 + 0.44), cor1, "#475569", 1.0, 0.88, 0.0)
            add_parte(*p_loc(x_chl, -hd, hw, y_fc, z0 + 0.08, z0 + 0.44), cor1, "#475569", 1.0, 0.88, 0.0)
            add_parte(*p_loc(-hw, y_fc, -hw + br, hd, z0 + 0.44, z0 + 0.64), cor1, "#475569", 1.0, 0.88, 0.0)
            add_parte(*p_loc(hw - br, -hd, hw, hd, z0 + 0.44, z0 + 0.64), cor1, "#475569", 1.0, 0.88, 0.0)
            add_parte(*p_loc(-hw + br, hd - enc, hw - br, hd, z0 + 0.44, z0 + h), cor2, "#475569", 1.0, 0.90, 0.0)

        elif forma == "poltrona":
            br, enc = min(0.13, w * 0.16), min(0.18, d * 0.24)
            add_parte(*p_loc(-hw, -hd, hw, hd, z0 + 0.12, z0 + 0.44), cor1, "#475569", 1.0, 0.82, 0.0)
            add_parte(*p_loc(-hw, -hd, -hw + br, hd, z0 + 0.44, z0 + 0.62), cor1, "#475569", 1.0, 0.82, 0.0)
            add_parte(*p_loc(hw - br, -hd, hw, hd, z0 + 0.44, z0 + 0.62), cor1, "#475569", 1.0, 0.82, 0.0)
            add_parte(*p_loc(-hw + br, hd - enc, hw - br, hd, z0 + 0.44, z0 + h), cor1, "#475569", 1.0, 0.82, 0.0)

        elif forma == "poltrona_balanco":
            # Trilhos inferiores de balanço em madeira + pernas + assento estofado + encosto alto
            for sx_b in (-hw, hw - 0.05):
                add_parte(*p_loc(sx_b, -hd, sx_b + 0.05, hd, z0, z0 + 0.06), cor3, "#3f2e21", 1.0, 0.60, 0.02)
                add_parte(*p_loc(sx_b, -hd * 0.6, sx_b + 0.05, -hd * 0.5, z0 + 0.06, z0 + 0.60), cor2, "#3f2e21", 1.0, 0.60, 0.02)
                add_parte(*p_loc(sx_b, hd * 0.45, sx_b + 0.05, hd * 0.55, z0 + 0.06, z0 + 0.60), cor2, "#3f2e21", 1.0, 0.60, 0.02)
                add_parte(*p_loc(sx_b, -hd * 0.62, sx_b + 0.06, hd * 0.58, z0 + 0.58, z0 + 0.64), cor2, "#3f2e21", 1.0, 0.60, 0.02)
            add_parte(*p_loc(-hw + 0.05, -hd * 0.65, hw - 0.05, hd * 0.55, z0 + 0.34, z0 + 0.46), cor1, "#475569", 1.0, 0.86, 0.0)
            add_parte(*p_loc(-hw + 0.05, hd * 0.35, hw - 0.05, hd * 0.60, z0 + 0.46, z0 + h), cor1, "#475569", 1.0, 0.86, 0.0)

        elif forma == "poltrona_mole":
            # Estrutura robusta em madeira maciça torneada + almofadão de couro volumoso
            for sx_m in (-hw, hw - 0.12):
                add_parte(*p_loc(sx_m, -hd + 0.06, sx_m + 0.12, hd - 0.06, z0 + 0.46, z0 + 0.58), cor2, "#3f2e21", 1.0, 0.62, 0.02)
                add_parte(*p_loc(sx_m + 0.02, -hd + 0.10, sx_m + 0.10, -hd + 0.20, z0, z0 + 0.46), cor2, "#3f2e21", 1.0, 0.62, 0.02)
                add_parte(*p_loc(sx_m + 0.02, hd - 0.20, sx_m + 0.10, hd - 0.10, z0, z0 + 0.46), cor2, "#3f2e21", 1.0, 0.62, 0.02)
            add_parte(*p_loc(-hw + 0.10, -hd, hw - 0.10, hd - 0.12, z0 + 0.26, z0 + 0.48), cor1, "#5c3d24", 1.0, 0.55, 0.05)
            add_parte(*p_loc(-hw + 0.10, hd - 0.34, hw - 0.10, hd, z0 + 0.44, z0 + h), cor1, "#5c3d24", 1.0, 0.55, 0.05)

        elif forma == "poltrona_eames":
            # Base giratória cromada + concha jacarandá + assento/encosto couro + Puff otomana na frente
            add_parte(*c_loc(0.0, 0.42 * hd, 0.30, 0.05, z0, z0 + 0.30, lados=8), cor3, "#334155", 1.0, 0.25, 0.65)
            add_parte(*p_loc(-hw, -0.02 * hd, hw, hd, z0 + 0.28, z0 + 0.36), cor2, "#3f2e21", 1.0, 0.45, 0.05)
            add_parte(*p_loc(-hw + 0.04, 0.0, hw - 0.04, hd - 0.06, z0 + 0.36, z0 + 0.48), cor1, "#0f172a", 1.0, 0.45, 0.08)
            add_parte(*p_loc(-hw + 0.02, hd - 0.26, hw - 0.02, hd, z0 + 0.44, z0 + h), cor2, "#3f2e21", 1.0, 0.45, 0.05)
            add_parte(*p_loc(-hw + 0.06, hd - 0.32, hw - 0.06, hd - 0.05, z0 + 0.46, z0 + h - 0.02), cor1, "#0f172a", 1.0, 0.45, 0.08)
            # Puff otomana (-Y)
            add_parte(*c_loc(0.0, -0.66 * hd, 0.24, 0.05, z0, z0 + 0.28, lados=8), cor3, "#334155", 1.0, 0.25, 0.65)
            add_parte(*p_loc(-hw * 0.78, -hd, hw * 0.78, -0.32 * hd, z0 + 0.28, z0 + 0.34), cor2, "#3f2e21", 1.0, 0.45, 0.05)
            add_parte(*p_loc(-hw * 0.75, -hd + 0.02, hw * 0.75, -0.34 * hd, z0 + 0.34, z0 + 0.45), cor1, "#0f172a", 1.0, 0.45, 0.08)

        elif forma == "poltrona_barcelona":
            # Estrutura cromada fina + almofadas capitonê em couro (sem braços)
            for sx_b in (-hw + 0.03, hw - 0.06):
                add_parte(*p_loc(sx_b, -hd + 0.04, sx_b + 0.03, hd - 0.04, z0, z0 + 0.38), cor2, "#475569", 1.0, 0.20, 0.80)
            add_parte(*p_loc(-hw, -hd, hw, hd - 0.14, z0 + 0.36, z0 + 0.46), cor1, "#0f172a", 1.0, 0.42, 0.08)
            add_parte(*p_loc(-hw, hd - 0.18, hw, hd, z0 + 0.42, z0 + h), cor1, "#0f172a", 1.0, 0.42, 0.08)

        elif forma == "poltrona_egg":
            # Pedestal estrela + base cônica + concha envolvente alta
            r = 0.5 * min(w, d)
            add_parte(*c_loc(0.0, 0.0, r * 0.65, 0.05, z0, z0 + 0.08, lados=8), cor2, "#475569", 1.0, 0.22, 0.75)
            add_parte(*c_loc(0.0, 0.0, 0.045, 0.045, z0 + 0.08, z0 + 0.36, lados=8), cor2, "#475569", 1.0, 0.22, 0.75)
            add_parte(*c_loc(0.0, 0.0, r * 0.82, r * 0.94, z0 + 0.34, z0 + 0.54, lados=12), cor1, "#334155", 1.0, 0.80, 0.02)
            add_parte(*p_loc(-hw * 0.90, hd * 0.18, hw * 0.90, hd * 0.88, z0 + 0.50, z0 + h), cor1, "#334155", 1.0, 0.80, 0.02)

        elif forma == "poltrona_paulistano":
            # Estrutura minimalista aço carbono + capa de couro tensionada
            for sx_p in (-hw, hw - 0.025):
                add_parte(*p_loc(sx_p, -hd, sx_p + 0.025, hd, z0, z0 + 0.03), cor2, "#0f172a", 1.0, 0.30, 0.65)
                add_parte(*p_loc(sx_p, -hd, sx_p + 0.025, -hd + 0.025, z0, z0 + 0.42), cor2, "#0f172a", 1.0, 0.30, 0.65)
                add_parte(*p_loc(sx_p, hd - 0.025, sx_p + 0.025, hd, z0, z0 + h), cor2, "#0f172a", 1.0, 0.30, 0.65)
            add_parte(*p_loc(-hw + 0.03, -hd + 0.04, hw - 0.03, hd - 0.10, z0 + 0.36, z0 + 0.43), cor1, "#5c3d24", 1.0, 0.55, 0.04)
            add_parte(*p_loc(-hw + 0.03, hd - 0.14, hw - 0.03, hd - 0.02, z0 + 0.42, z0 + h), cor1, "#5c3d24", 1.0, 0.55, 0.04)

        elif forma == "poltrona_costela":
            # Ripas de madeira curvadas + almofadão macio
            add_parte(*p_loc(-hw + 0.08, -hd + 0.10, hw - 0.08, hd - 0.10, z0, z0 + 0.04), cor3, "#0f172a", 1.0, 0.30, 0.60)
            for k in range(5):
                ly = -hd + 0.10 + k * ((d - 0.20) / 4.0)
                add_parte(*p_loc(-hw, ly - 0.04, hw, ly + 0.04, z0 + 0.28 + k * 0.04, z0 + 0.33 + k * 0.04), cor2, "#3f2e21", 1.0, 0.58, 0.02)
            add_parte(*p_loc(-hw + 0.05, -hd + 0.04, hw - 0.05, hd - 0.12, z0 + 0.34, z0 + 0.48), cor1, "#64748b", 1.0, 0.85, 0.0)
            add_parte(*p_loc(-hw + 0.05, hd - 0.24, hw - 0.05, hd, z0 + 0.48, z0 + h), cor1, "#64748b", 1.0, 0.85, 0.0)

        elif forma in ("chaise_jardim", "espreguicadeira"):
            # Base ripada/alumínio + colchonete + encosto inclinado escalonado (+Y)
            add_parte(*p_loc(-hw, -hd, hw, hd, z0 + 0.26, z0 + 0.34), cor2, "#475569", 1.0, 0.55, 0.15)
            for px_e in (-hw + 0.04, hw - 0.09):
                for py_e in (-hd + 0.08, hd - 0.14):
                    add_parte(*p_loc(px_e, py_e, px_e + 0.05, py_e + 0.05, z0, z0 + 0.26), cor2, "#334155", 1.0, 0.45, 0.25)
            add_parte(*p_loc(-hw + 0.03, -hd + 0.02, hw - 0.03, hd * 0.35, z0 + 0.34, z0 + 0.42), cor1, "#94a3b8", 1.0, 0.88, 0.0)
            # Encosto inclinado em 3 degraus suaves
            add_parte(*p_loc(-hw + 0.03, hd * 0.34, hw - 0.03, hd * 0.62, z0 + 0.38, z0 + 0.56), cor1, "#94a3b8", 1.0, 0.88, 0.0)
            add_parte(*p_loc(-hw + 0.03, hd * 0.60, hw - 0.03, hd * 0.86, z0 + 0.52, z0 + h - 0.04), cor1, "#94a3b8", 1.0, 0.88, 0.0)
            add_parte(*p_loc(-hw + 0.08, hd * 0.72, hw - 0.08, hd * 0.94, z0 + h - 0.06, z0 + h + 0.05), cor3, "#cbd5e1", 1.0, 0.90, 0.0)

        elif forma == "ombrelone":
            r = 0.5 * min(w, d)
            add_parte(*c_loc(0.0, 0.0, 0.28, 0.24, z0, z0 + 0.09, lados=10), cor3, "#1e293b", 1.0, 0.70, 0.15)
            add_parte(*c_loc(0.0, 0.0, 0.03, 0.03, z0 + 0.09, z0 + h - 0.25, lados=8), cor2, "#3f2e21", 1.0, 0.55, 0.10)
            add_parte(*c_loc(0.0, 0.0, r, 0.08, z0 + h - 0.35, z0 + h, lados=8), cor1, "#78716c", 1.0, 0.88, 0.0)

        elif forma == "spa_externo":
            add_parte(*p_loc(-hw, -hd, hw, hd, z0, z0 + h - 0.06), cor1, "#5c3d24", 1.0, 0.68, 0.02)
            add_parte(*p_loc(-hw - 0.02, -hd - 0.02, hw + 0.02, hd + 0.02, z0 + h - 0.06, z0 + h), cor3, "#94a3b8", 1.0, 0.35, 0.05)
            add_parte(*p_loc(-hw + 0.16, -hd + 0.16, hw - 0.16, hd - 0.16, z0 + h - 0.12, z0 + h - 0.02), cor2, "#0284c7", 0.72, 0.12, 0.10)

        elif forma == "mesa_centro_red":
            r = 0.5 * min(w, d)
            add_parte(*c_loc(0.0, 0.0, r, r, z0 + h - 0.04, z0 + h, lados=16), cor1, "#5c3d24", 1.0, 0.55, 0.05)
            add_parte(*c_loc(0.0, 0.0, r * 0.42, r * 0.22, z0, z0 + h - 0.04, lados=12), cor2, "#0f172a", 1.0, 0.40, 0.35)

        elif forma == "aparador":
            add_parte(*p_loc(-hw, -hd, hw, hd, z0 + h - 0.04, z0 + h), cor1, "#5c3d24", 1.0, 0.58, 0.04)
            add_parte(*p_loc(-hw + 0.03, -hd + 0.02, hw - 0.03, hd - 0.02, z0 + 0.18, z0 + h - 0.04), cor1, "#5c3d24", 1.0, 0.62, 0.02)
            for px_a in (-hw + 0.06, hw - 0.10):
                for py_a in (-hd + 0.05, hd - 0.09):
                    add_parte(*p_loc(px_a, py_a, px_a + 0.04, py_a + 0.04, z0, z0 + 0.18), cor2, "#0f172a", 1.0, 0.35, 0.45)

        elif forma == "lareira_eco":
            # Base / queimador inox + vidro protetor translúcido + chamas estilizadas quentes!
            add_parte(*p_loc(-hw, -hd, hw, hd, z0, z0 + h * 0.58), cor1, "#334155", 1.0, 0.30, 0.45)
            add_parte(*p_loc(-hw * 0.72, -hd * 0.30, hw * 0.72, hd * 0.30, z0 + h * 0.58, z0 + h * 0.66), cor3, "#0f172a", 1.0, 0.25, 0.65)
            # Vidros laterais temperados
            add_parte(*p_loc(-hw * 0.92, -hd * 0.88, hw * 0.92, -hd * 0.82, z0 + h * 0.55, z0 + h), "#e0f2fe", "#94a3b8", 0.30, 0.10, 0.10)
            add_parte(*p_loc(-hw * 0.92, hd * 0.82, hw * 0.92, hd * 0.88, z0 + h * 0.55, z0 + h), "#e0f2fe", "#94a3b8", 0.30, 0.10, 0.10)
            # Chamas laranja / douradas
            n_ch = max(2, int(round(w / 0.24)))
            for k in range(n_ch):
                fx = -hw * 0.58 + (k + 0.5) * ((w * 0.58) / n_ch)
                add_parte(*c_loc(fx, 0.0, 0.045, 0.008, z0 + h * 0.64, z0 + h * 1.05, lados=6), cor2, "", 0.90, 0.20, 0.0)

        elif forma in ("lareira_chamine", "churrasqueira"):
            add_parte(*p_loc(-hw, -hd, hw, hd, z0, z0 + 0.82), cor1, "#0f172a", 1.0, 0.65, 0.15)
            add_parte(*p_loc(-hw, -hd, -hw + 0.12, hd, z0 + 0.82, z0 + 1.48), cor1, "#0f172a", 1.0, 0.65, 0.15)
            add_parte(*p_loc(hw - 0.12, -hd, hw, hd, z0 + 0.82, z0 + 1.48), cor1, "#0f172a", 1.0, 0.65, 0.15)
            add_parte(*p_loc(-hw, hd - 0.14, hw, hd, z0 + 0.82, z0 + 1.48), cor1, "#0f172a", 1.0, 0.65, 0.15)
            # Coifa + duto chaminé até o teto
            add_parte(*p_loc(-hw, -hd, hw, hd, z0 + 1.48, z0 + 1.85), cor1, "#0f172a", 1.0, 0.55, 0.25)
            add_parte(*p_loc(-hw * 0.36, -hd * 0.36, hw * 0.36, hd * 0.36, z0 + 1.85, z0 + h), cor3 if forma == "lareira_chamine" else cor2, "#1e293b", 1.0, 0.45, 0.35)
            # Brasa / chama no interior
            add_parte(*c_loc(0.0, 0.0, hw * 0.35, hw * 0.08, z0 + 0.82, z0 + 1.12, lados=6), "#f97316", "", 0.88, 0.20, 0.0)

        elif forma == "fogo_chao":
            r = 0.5 * min(w, d)
            add_parte(*c_loc(0.0, 0.0, r * 0.82, r, z0, z0 + h, lados=14), cor1, "#334155", 1.0, 0.78, 0.05)
            add_parte(*c_loc(0.0, 0.0, r * 0.55, r * 0.55, z0 + h * 0.70, z0 + h * 0.92, lados=10), cor3, "#0f172a", 1.0, 0.85, 0.0)
            add_parte(*c_loc(0.0, 0.0, r * 0.32, 0.04, z0 + h * 0.88, z0 + h + 0.38, lados=7), cor2, "", 0.88, 0.20, 0.0)

        elif forma == "mesa_ret":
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

        elif forma == "cadeira_escritorio":
            r = 0.5 * min(w, d)
            add_parte(*c_loc(0.0, 0.0, r * 0.85, 0.04, z0, z0 + 0.12, lados=6), cor3, "#334155", 1.0, 0.30, 0.60)
            add_parte(*c_loc(0.0, 0.0, 0.035, 0.035, z0 + 0.12, z0 + 0.44, lados=8), cor1, "#0f172a", 1.0, 0.35, 0.55)
            add_parte(*p_loc(-hw * 0.72, -hd * 0.68, hw * 0.72, hd * 0.68, z0 + 0.44, z0 + 0.52), cor1, "#334155", 1.0, 0.75, 0.05)
            add_parte(*p_loc(-hw * 0.68, hd * 0.52, hw * 0.68, hd * 0.70, z0 + 0.52, z0 + h), cor2, "#334155", 1.0, 0.78, 0.05)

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
            add_parte(*p_loc(-hw, -hd + 0.05, hw, hd, z0, z0 + h), cor1, "#475569", 1.0, 0.28, 0.45)
            if forma == "geladeira_side":
                add_parte(*p_loc(-hw, -hd, -0.006, -hd + 0.05, z0 + 0.04, z0 + h - 0.01), cor1, "#334155", 1.0, 0.25, 0.50)
                add_parte(*p_loc(0.006, -hd, hw, -hd + 0.05, z0 + 0.04, z0 + h - 0.01), cor1, "#334155", 1.0, 0.25, 0.50)
                add_parte(*p_loc(-0.04, -hd - 0.025, -0.02, -hd, z0 + 0.85, z0 + 1.45), cor3, "#0f172a", 1.0, 0.30, 0.60)
                add_parte(*p_loc(0.02, -hd - 0.025, 0.04, -hd, z0 + 0.85, z0 + 1.45), cor3, "#0f172a", 1.0, 0.30, 0.60)
            else:
                add_parte(*p_loc(-hw, -hd, hw, -hd + 0.05, z0 + 0.04, z0 + h * 0.64), cor1, "#334155", 1.0, 0.25, 0.50)
                add_parte(*p_loc(-hw, -hd, hw, -hd + 0.05, z0 + h * 0.66, z0 + h), cor1, "#334155", 1.0, 0.25, 0.50)
                add_parte(*p_loc(-hw + 0.05, -hd - 0.025, -hw + 0.075, -hd, z0 + h * 0.45, z0 + h * 0.82), cor3, "#0f172a", 1.0, 0.30, 0.60)

        elif forma == "fogao":
            add_parte(*p_loc(-hw, -hd, hw, hd, z0, z0 + h - 0.03), cor1, "#334155", 1.0, 0.35, 0.35)
            add_parte(*p_loc(-hw + 0.04, -hd - 0.01, hw - 0.04, -hd, z0 + 0.14, z0 + h - 0.18), cor2, "#0f172a", 1.0, 0.18, 0.40)
            add_parte(*p_loc(-hw, -hd, hw, hd, z0 + h - 0.03, z0 + h), cor2, "#0f172a", 1.0, 0.22, 0.30)

        elif forma == "lavadora":
            add_parte(*p_loc(-hw, -hd, hw, hd, z0, z0 + h), cor1, "#94a3b8", 1.0, 0.35, 0.15)
            add_parte(*p_loc(-hw * 0.55, -hd - 0.02, hw * 0.55, -hd, z0 + 0.22, z0 + 0.62), cor2, "#0f172a", 1.0, 0.15, 0.40)

        elif forma == "banheira":
            add_parte(*p_loc(-hw, -hd, hw, hd, z0, z0 + h), cor1, "#94a3b8", 1.0, 0.20, 0.08)
            add_parte(*p_loc(-hw + 0.08, -hd + 0.08, hw - 0.08, hd - 0.08, z0 + h - 0.04, z0 + h + 0.005), cor2, "#38bdf8", 0.65, 0.10, 0.10)

        elif forma == "planta_red":
            r = 0.5 * min(w, d)
            h_vaso = min(0.42, h * 0.36)
            add_parte(*c_loc(0.0, 0.0, r * 0.44, r * 0.58, z0, z0 + h_vaso, lados=12), cor2, "#475569", 1.0, 0.72, 0.02)
            add_parte(*c_loc(0.0, 0.0, r * 0.10, r * 0.07, z0 + h_vaso, z0 + h * 0.68, lados=8), "#6b4423", "#3f2e21", 1.0, 0.85, 0.0)
            add_parte(*c_loc(0.0, 0.0, r * 0.92, r * 0.55, z0 + h * 0.46, z0 + h * 0.78, lados=10), cor1, cor3, 1.0, 0.85, 0.0)
            add_parte(*c_loc(0.0, 0.0, r * 0.68, r * 0.18, z0 + h * 0.72, z0 + h, lados=10), cor3, cor1, 1.0, 0.85, 0.0)

        elif forma == "arbusto_red":
            r = 0.5 * min(w, d)
            add_parte(*c_loc(0.0, 0.0, r * 0.75, r, z0, z0 + h * 0.52, lados=12), cor1, cor2, 1.0, 0.90, 0.0)
            add_parte(*c_loc(0.0, 0.0, r * 0.96, r * 0.42, z0 + h * 0.48, z0 + h, lados=12), cor2, cor1, 1.0, 0.90, 0.0)

        elif forma == "arbusto_linear":
            add_parte(*p_loc(-hw, -hd, hw, hd, z0, z0 + h * 0.88), cor1, cor2, 1.0, 0.92, 0.0)
            n_top = max(2, int(round(w / 0.55)))
            r_t = min(hd * 0.96, (w / n_top) * 0.52)
            for k in range(n_top):
                lx = -hw + (k + 0.5) * (w / n_top)
                add_parte(*c_loc(lx, 0.0, r_t, r_t * 0.55, z0 + h * 0.76, z0 + h, lados=8), cor2, cor1, 1.0, 0.92, 0.0)

        elif forma == "arvore_grande":
            r = 0.5 * min(w, d)
            # Tronco robusto + copa volumosa em 3 camadas orgânicas
            add_parte(*c_loc(0.0, 0.0, max(0.14, r * 0.11), max(0.08, r * 0.07), z0, z0 + h * 0.46, lados=10), cor2, "#3f2e21", 1.0, 0.88, 0.0)
            add_parte(*c_loc(0.0, 0.0, r * 0.62, r * 1.00, z0 + h * 0.38, z0 + h * 0.62, lados=12), cor3, cor1, 1.0, 0.88, 0.0)
            add_parte(*c_loc(0.0, 0.0, r * 0.98, r * 0.72, z0 + h * 0.60, z0 + h * 0.84, lados=12), cor1, cor3, 1.0, 0.88, 0.0)
            add_parte(*c_loc(0.0, 0.0, r * 0.70, r * 0.22, z0 + h * 0.82, z0 + h, lados=10), cor1, cor3, 1.0, 0.88, 0.0)

        elif forma == "palmeira_alta":
            r = 0.5 * min(w, d)
            add_parte(*c_loc(0.0, 0.0, 0.18, 0.10, z0, z0 + h * 0.80, lados=10), cor2, "#5c3d24", 1.0, 0.86, 0.0)
            add_parte(*c_loc(0.0, 0.0, 0.12, 0.14, z0 + h * 0.76, z0 + h * 0.86, lados=8), cor3, cor1, 1.0, 0.82, 0.0)
            # Coroa de folhas em 8 frondes radiantes
            for k in range(8):
                a = 2.0 * math.pi * k / 8.0
                fx, fy = r * 0.52 * math.cos(a), r * 0.52 * math.sin(a)
                add_parte(*c_loc(fx, fy, r * 0.42, r * 0.12, z0 + h * 0.78, z0 + h, lados=6), cor1, cor3, 1.0, 0.86, 0.0)

        elif forma == "jardineira":
            h_vaso = min(0.45, h * 0.48)
            add_parte(*p_loc(-hw, -hd, hw, hd, z0, z0 + h_vaso), cor2, "#334155", 1.0, 0.78, 0.02)
            n_pl = max(2, int(round(w / 0.38)))
            r_p = min(hd * 0.85, (w / n_pl) * 0.46)
            for k in range(n_pl):
                lx = -hw + (k + 0.5) * (w / n_pl)
                add_parte(*c_loc(lx, 0.0, r_p, r_p * 0.35, z0 + h_vaso, z0 + h, lados=8), cor1, cor3, 1.0, 0.85, 0.0)

        elif forma in ("carro", "carro_suv"):
            r_w = 0.33 if forma == "carro" else 0.38
            h_cap = h * (0.52 if forma == "carro" else 0.56)
            # 4 rodas pretas
            for rx_w in (-hw * 0.86, hw * 0.86):
                for ry_w in (-hd * 0.62, hd * 0.62):
                    add_parte(*r_loc(rx_w, ry_w, r_w, 0.22, z0 + r_w, lados=10), "#18181b", "#09090b", 1.0, 0.85, 0.05)
            # Carroceria inferior + cabine + vidros translúcidos
            add_parte(*p_loc(-hw * 0.92, -hd, hw * 0.92, hd, z0 + 0.24, z0 + h_cap), cor1, "#334155", 1.0, 0.26, 0.45)
            y_cab_f = -hd * (0.36 if forma == "carro" else 0.30)
            y_cab_t = hd * (0.52 if forma == "carro" else 0.78)
            add_parte(*p_loc(-hw * 0.78, y_cab_f, hw * 0.78, y_cab_t, z0 + h_cap, z0 + h - 0.08), cor3, "#0f172a", 0.42, 0.12, 0.25)
            add_parte(*p_loc(-hw * 0.76, y_cab_f + 0.06, hw * 0.76, y_cab_t - 0.06, z0 + h - 0.08, z0 + h), cor1, "#334155", 1.0, 0.26, 0.45)
            # Faróis dianteiros (-Y) e lanternas traseiras (+Y)
            add_parte(*p_loc(-hw * 0.84, -hd - 0.02, -hw * 0.50, -hd, z0 + h_cap * 0.65, z0 + h_cap * 0.88), "#fef08a", "", 0.95, 0.15, 0.10)
            add_parte(*p_loc(hw * 0.50, -hd - 0.02, hw * 0.84, -hd, z0 + h_cap * 0.65, z0 + h_cap * 0.88), "#fef08a", "", 0.95, 0.15, 0.10)
            add_parte(*p_loc(-hw * 0.84, hd, -hw * 0.50, hd + 0.02, z0 + h_cap * 0.65, z0 + h_cap * 0.88), "#ef4444", "", 0.95, 0.15, 0.10)
            add_parte(*p_loc(hw * 0.50, hd, hw * 0.84, hd + 0.02, z0 + h_cap * 0.65, z0 + h_cap * 0.88), "#ef4444", "", 0.95, 0.15, 0.10)

        elif forma in ("moto", "bicicleta"):
            r_w = 0.32 if forma == "moto" else 0.35
            lp_w = 0.14 if forma == "moto" else 0.05
            add_parte(*r_loc(0.0, -hd + r_w, r_w, lp_w, z0 + r_w, lados=12), cor2, "#09090b", 1.0, 0.82, 0.05)
            add_parte(*r_loc(0.0, hd - r_w, r_w, lp_w, z0 + r_w, lados=12), cor2, "#09090b", 1.0, 0.82, 0.05)
            if forma == "moto":
                add_parte(*p_loc(-0.18, -hd * 0.45, 0.18, hd * 0.50, z0 + 0.34, z0 + 0.82), cor1, "#1e293b", 1.0, 0.30, 0.40)
                add_parte(*p_loc(-0.16, -0.05, 0.16, hd * 0.55, z0 + 0.78, z0 + 0.90), cor2, "#0f172a", 1.0, 0.75, 0.05)
                add_parte(*p_loc(-hw, -hd * 0.52, hw, -hd * 0.44, z0 + h - 0.14, z0 + h - 0.08), cor3, "#334155", 1.0, 0.25, 0.70)
            else:
                add_parte(*p_loc(-0.03, -hd * 0.50, 0.03, hd * 0.45, z0 + 0.46, z0 + 0.84), cor1, "#1e293b", 1.0, 0.35, 0.45)
                add_parte(*p_loc(-0.08, 0.05, 0.08, 0.28, z0 + 0.88, z0 + 0.94), cor2, "#0f172a", 1.0, 0.75, 0.05)
                add_parte(*p_loc(-hw, -hd * 0.50, hw, -hd * 0.44, z0 + h - 0.08, z0 + h - 0.03), cor3, "#334155", 1.0, 0.25, 0.70)

        elif forma in ("pessoa_pe", "casal_pe"):
            xs_p = [0.0] if forma == "pessoa_pe" else [-hw * 0.48, hw * 0.48]
            for idx_p, ox in enumerate(xs_p):
                hp = h * (0.94 if idx_p == 1 else 1.0)
                cor_blusa = cor1 if idx_p == 0 else cor3
                # Pernas
                add_parte(*c_loc(ox - 0.09, 0.0, 0.065, 0.075, z0, z0 + hp * 0.48, lados=8), "#1e293b", "#0f172a", 1.0, 0.85, 0.0)
                add_parte(*c_loc(ox + 0.09, 0.0, 0.065, 0.075, z0, z0 + hp * 0.48, lados=8), "#1e293b", "#0f172a", 1.0, 0.85, 0.0)
                # Tronco + braços
                add_parte(*p_loc(ox - 0.18, -0.10, ox + 0.18, 0.10, z0 + hp * 0.48, z0 + hp * 0.82), cor_blusa, "#334155", 1.0, 0.85, 0.0)
                add_parte(*c_loc(ox - 0.21, 0.0, 0.045, 0.05, z0 + hp * 0.46, z0 + hp * 0.80, lados=6), cor_blusa, "", 1.0, 0.85, 0.0)
                add_parte(*c_loc(ox + 0.21, 0.0, 0.045, 0.05, z0 + hp * 0.46, z0 + hp * 0.80, lados=6), cor_blusa, "", 1.0, 0.85, 0.0)
                # Cabeça
                add_parte(*c_loc(ox, 0.0, 0.095, 0.088, z0 + hp * 0.84, z0 + hp, lados=10), cor2, "#9a6b47", 1.0, 0.80, 0.0)

        elif forma == "pessoa_sentada":
            add_parte(*p_loc(-0.16, -hd, 0.16, -hd + 0.14, z0, z0 + 0.46), cor3, "#0f172a", 1.0, 0.85, 0.0)
            add_parte(*p_loc(-0.18, -hd, 0.18, hd * 0.45, z0 + 0.42, z0 + 0.56), cor3, "#0f172a", 1.0, 0.85, 0.0)
            add_parte(*p_loc(-0.18, hd * 0.15, 0.18, hd * 0.65, z0 + 0.56, z0 + h * 0.80), cor1, "#334155", 1.0, 0.85, 0.0)
            add_parte(*c_loc(0.0, hd * 0.35, 0.095, 0.088, z0 + h * 0.82, z0 + h, lados=10), cor2, "#9a6b47", 1.0, 0.80, 0.0)

        elif forma in ("cachorro", "gato"):
            h_perna = h * 0.44
            # 4 patinhas
            for sx_d in (-hw * 0.52, hw * 0.52):
                for sy_d in (-hd * 0.38, hd * 0.42):
                    add_parte(*c_loc(sx_d, sy_d, hw * 0.16, hw * 0.14, z0, z0 + h_perna, lados=6), cor1, "#64748b", 1.0, 0.85, 0.0)
            # Tronco
            add_parte(*p_loc(-hw * 0.65, -hd * 0.46, hw * 0.65, hd * 0.54, z0 + h_perna, z0 + h * 0.74), cor1, "#64748b", 1.0, 0.88, 0.0)
            # Pescoço + cabeça + focinho (-Y) + orelhas
            add_parte(*p_loc(-hw * 0.46, -hd * 0.86, hw * 0.46, -hd * 0.38, z0 + h * 0.64, z0 + h * 0.94), cor1, "#475569", 1.0, 0.85, 0.0)
            add_parte(*p_loc(-hw * 0.26, -hd, hw * 0.26, -hd * 0.82, z0 + h * 0.66, z0 + h * 0.80), cor2, "#334155", 1.0, 0.85, 0.0)
            # Orelhas pontudas
            add_parte(*p_loc(-hw * 0.42, -hd * 0.62, -hw * 0.16, -hd * 0.48, z0 + h * 0.92, z0 + h * 1.08), cor1, "#475569", 1.0, 0.85, 0.0)
            add_parte(*p_loc(hw * 0.16, -hd * 0.62, hw * 0.42, -hd * 0.48, z0 + h * 0.92, z0 + h * 1.08), cor1, "#475569", 1.0, 0.85, 0.0)
            # Cauda (+Y)
            add_parte(*p_loc(-hw * 0.14, hd * 0.52, hw * 0.14, hd, z0 + h * 0.58, z0 + h * 0.72), cor2, "#64748b", 1.0, 0.88, 0.0)

        elif forma in ("esq_porta_abrir", "esq_porta_2f", "esq_porta_pivot", "esq_correr", "esq_basculante", "esq_fixa", "esq_portao"):
            # Batente / Marco perimetral completo
            m_f = min(0.055, w * 0.07)
            add_parte(*p_loc(-hw, -hd, -hw + m_f, hd, z0, z0 + h), cor1, "#0f172a", 1.0, 0.45, 0.30)
            add_parte(*p_loc(hw - m_f, -hd, hw, hd, z0, z0 + h), cor1, "#0f172a", 1.0, 0.45, 0.30)
            add_parte(*p_loc(-hw, -hd, hw, hd, z0 + h - m_f, z0 + h), cor1, "#0f172a", 1.0, 0.45, 0.30)

            # Alizares (Guarnições) Interno (-hd) e Externo (+hd) em 3D!
            eh_jan_h = ("Janela" in o["modelo"]) or (o["z_base"] > 0.12)
            for al_w, al_e, y_a0, y_a1 in (
                (float(o.get("alizar_int_larg", 0.0)), float(o.get("alizar_int_esp", 0.0)), -hd - float(o.get("alizar_int_esp", 0.0)), -hd),
                (float(o.get("alizar_ext_larg", 0.0)), float(o.get("alizar_ext_esp", 0.0)), hd, hd + float(o.get("alizar_ext_esp", 0.0))),
            ):
                if al_w > 0.002 and al_e > 0.001:
                    ov = min(0.015, al_w * 0.4)
                    z_bot_a = (z0 - al_w) if eh_jan_h else z0
                    # Montante esquerdo e direito
                    add_parte(*p_loc(-hw - al_w, y_a0, -hw + ov, y_a1, z_bot_a, z0 + h + al_w), cor1, "#0f172a", 1.0, 0.48, 0.22)
                    add_parte(*p_loc(hw - ov, y_a0, hw + al_w, y_a1, z_bot_a, z0 + h + al_w), cor1, "#0f172a", 1.0, 0.48, 0.22)
                    # Cabeceira superior
                    add_parte(*p_loc(-hw + ov, y_a0, hw - ov, y_a1, z0 + h - ov, z0 + h + al_w), cor1, "#0f172a", 1.0, 0.48, 0.22)
                    # Guarnição inferior em janelas
                    if eh_jan_h:
                        add_parte(*p_loc(-hw + ov, y_a0, hw - ov, y_a1, z0 - al_w, z0 + ov), cor1, "#0f172a", 1.0, 0.48, 0.22)
            if forma in ("esq_correr", "esq_basculante", "esq_fixa"):
                # Soleira/trilho inferior + vidro translúcido + montantes verticais!
                add_parte(*p_loc(-hw, -hd, hw, hd, z0, z0 + m_f), cor1, "#0f172a", 1.0, 0.45, 0.30)
                nf = max(2, min(6, o["qtd_lugares"] or 2)) if forma == "esq_correr" else 1
                fw = (w - 2 * m_f) / nf
                for k in range(nf):
                    xk0 = -hw + m_f + k * fw
                    xk1 = xk0 + fw
                    yk = (-0.015, 0.015) if (k % 2 == 0) else (0.015, 0.045)
                    # Vidro translúcido para manter visão livre no Passeio 3D!
                    add_parte(*p_loc(xk0 + 0.02, yk[0], xk1 - 0.02, yk[1], z0 + m_f, z0 + h - m_f), cor2, "#38bdf8", 0.28, 0.10, 0.15)
                    if k > 0:
                        add_parte(*p_loc(xk0 - 0.018, -0.025, xk0 + 0.018, 0.045, z0 + m_f, z0 + h - m_f), cor1, "#0f172a", 1.0, 0.40, 0.35)
            elif forma == "esq_portao":
                add_parte(*p_loc(-hw + m_f, -0.03, hw - m_f, 0.03, z0 + 0.02, z0 + h - m_f), cor1, "#0f172a", 1.0, 0.45, 0.40)
            else:
                # Folha de porta em madeira / alumínio (fechada em 3D, semi-aberta se pivotante)
                add_parte(*p_loc(-hw + m_f, -0.022, hw - m_f, 0.022, z0 + 0.005, z0 + h - m_f), cor1, "#3f2e21", 0.92, 0.58, 0.05)
                # Maçaneta / puxador
                add_parte(*p_loc(hw - 0.14, -0.055, hw - 0.09, 0.055, z0 + 0.95, z0 + 1.15), cor3, "#0f172a", 1.0, 0.25, 0.70)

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
            add_parte(*p_loc(-hw, -hd, hw, hd, z0, z0 + h), cor1, "#334155", 1.0, 0.65, 0.08)

        pontos_marc.append({
            "id": o["id"],
            "x": cx,
            "y": cy,
            "z": round(z0 + h + 0.06, 4),
            "info": (
                f"<b>🛋️ {o['id']} — {o['nome']}</b> ({o['categoria']})<br>"
                f"Dim: {w:.2f} × {d:.2f} × {h:.2f}m | Base Z: {o['z_base']:+.2f}m | Rot: {ang:.0f}°<br>"
                f"Ambiente: {o['ambiente'] or '(Externo / Geral)'}"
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

_CATS_FACHADA_EXTERNA = {"Jardim & Paisagismo", "Veículos", "Pessoas & Animais", "Esquadrias (Portas & Janelas)", "Lareiras & Fogo"}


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
    Projeta volumes e detalhes vetoriais dos blocos de humanização em vistas internas, cortes e fachadas
    (em fachadas exibe árvores, arbustos, carros, motos, bicicletas, pessoas, animais, área externa e esquadrias).
    """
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

    def _emit_line_local(cx, cy, ang, pts_3d_loc: list[tuple[float, float, float]], sx=1.0, sy=1.0):
        uvzs = []
        for lx, ly, lz in pts_3d_loc:
            gx, gy = _tf_pt(cx, cy, ang, lx, ly, sx=sx, sy=sy)
            u, v = proj_fn(gx, gy)
            uvzs.append((u, v, float(lz)))
        vs = [p[1] for p in uvzs]
        if max(vs) < 0.005 or min(vs) > profundidade:
            return
        pts_2d = [(max(0.0, min(L_plano, p[0])), p[2]) for p in uvzs]
        if len(pts_2d) >= 2:
            itens.append({
                "kind": "linha_movel",
                "v": max(0.005, min(vs)),
                "seg": {"camada": "humanizacao", "pts": pts_2d},
                "chave_oculta": "humanizacao",
            })

    for o in objs:
        if eh_vista_interna and amb_alvo and o["ambiente"] and o["ambiente"] != amb_alvo:
            continue
        if eh_fachada and (o["ambiente"] and o["categoria"] not in _CATS_FACHADA_EXTERNA):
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

        def line_m(pts3):
            _emit_line_local(cx, cy, ang, pts3, sx=sx_m, sy=sy_m)

        if forma == "cama":
            emit_m(-hw, -hd, hw, hd - 0.08, z0, z0 + 0.54)
            emit_m(-hw - 0.04, hd - 0.10, hw + 0.04, hd, z0, z0 + h)
            emit_m(-hw + 0.08, hd - 0.46, hw - 0.08, hd - 0.14, z0 + 0.54, z0 + 0.68, opaco=False)
        elif forma == "sofa_l":
            enc = 0.22
            prof_c, larg_ch = min(0.95, d * 0.56), min(1.05, w * 0.38)
            y_fc, x_chl = hd - prof_c, hw - larg_ch
            emit_m(-hw, y_fc, hw, hd, z0 + 0.08, z0 + 0.44)
            emit_m(x_chl, -hd, hw, y_fc, z0 + 0.08, z0 + 0.44)
            emit_m(-hw, hd - enc, hw, hd, z0 + 0.44, z0 + h)
        elif forma in ("sofa_reto", "poltrona", "poltrona_mole", "poltrona_barcelona", "poltrona_paulistano", "poltrona_costela"):
            enc = min(0.22, d * 0.25)
            emit_m(-hw, -hd, hw, hd, z0 + 0.10, z0 + 0.44)
            emit_m(-hw, hd - enc, hw, hd, z0 + 0.44, z0 + h)
        elif forma == "poltrona_balanco":
            emit_m(-hw, -hd * 0.65, hw, hd * 0.55, z0 + 0.34, z0 + 0.46)
            emit_m(-hw, hd * 0.35, hw, hd * 0.60, z0 + 0.46, z0 + h)
            line_m([(0.0, -hd, z0 + 0.14), (0.0, -hd * 0.4, z0 + 0.02), (0.0, hd * 0.4, z0 + 0.02), (0.0, hd, z0 + 0.14)])
        elif forma == "poltrona_eames":
            emit_m(-hw, -0.02 * hd, hw, hd, z0 + 0.28, z0 + 0.48)
            emit_m(-hw, hd - 0.28, hw, hd, z0 + 0.46, z0 + h)
            emit_m(-hw * 0.78, -hd, hw * 0.78, -0.32 * hd, z0 + 0.28, z0 + 0.45)
        elif forma == "poltrona_egg":
            r = 0.5 * min(w, d)
            emit_m(-0.05, -0.05, 0.05, 0.05, z0, z0 + 0.36, opaco=False)
            emit_m(-r * 0.90, -r * 0.85, r * 0.90, r * 0.85, z0 + 0.34, z0 + 0.56)
            emit_m(-r * 0.90, 0.0, r * 0.90, r * 0.88, z0 + 0.54, z0 + h)
        elif forma in ("chaise_jardim", "espreguicadeira"):
            emit_m(-hw, -hd, hw, hd * 0.35, z0 + 0.26, z0 + 0.42)
            emit_m(-hw, hd * 0.35, hw, hd, z0 + 0.36, z0 + h)
        elif forma == "ombrelone":
            r = 0.5 * min(w, d)
            emit_m(-0.04, -0.04, 0.04, 0.04, z0, z0 + h - 0.32, opaco=False)
            emit_m(-r, -r, r, r, z0 + h - 0.35, z0 + h, opaco=False)
        elif forma == "lareira_eco":
            emit_m(-hw, -hd, hw, hd, z0, z0 + h * 0.60)
            emit_m(-hw * 0.9, -hd * 0.85, hw * 0.9, hd * 0.85, z0 + h * 0.60, z0 + h, opaco=False)
            line_m([(-hw * 0.35, 0.0, z0 + h * 0.62), (0.0, 0.0, z0 + h * 1.05), (hw * 0.35, 0.0, z0 + h * 0.62)])
        elif forma in ("lareira_chamine", "churrasqueira"):
            emit_m(-hw, -hd, hw, hd, z0, z0 + 0.82)
            emit_m(-hw, -hd, hw, hd, z0 + 1.48, z0 + 1.85)
            emit_m(-hw * 0.36, -hd * 0.36, hw * 0.36, hd * 0.36, z0 + 1.85, z0 + h)
        elif forma == "fogo_chao":
            r = 0.5 * min(w, d)
            emit_m(-r, -r, r, r, z0, z0 + h)
            line_m([(-r * 0.28, 0.0, z0 + h), (0.0, 0.0, z0 + h + 0.38), (r * 0.28, 0.0, z0 + h)])
        elif forma in ("carro", "carro_suv"):
            h_cap = h * (0.52 if forma == "carro" else 0.56)
            emit_m(-hw * 0.92, -hd, hw * 0.92, hd, z0 + 0.24, z0 + h_cap)
            emit_m(-hw * 0.78, -hd * 0.36, hw * 0.78, hd * 0.60, z0 + h_cap, z0 + h)
            emit_m(-hw * 0.90, -hd * 0.78, hw * 0.90, -hd * 0.44, z0, z0 + 0.66, opaco=False)
            emit_m(-hw * 0.90, hd * 0.44, hw * 0.90, hd * 0.78, z0, z0 + 0.66, opaco=False)
        elif forma in ("moto", "bicicleta"):
            r_w = 0.32 if forma == "moto" else 0.35
            emit_m(-0.14, -hd, 0.14, -hd + 2 * r_w, z0, z0 + 2 * r_w, opaco=False)
            emit_m(-0.14, hd - 2 * r_w, 0.14, hd, z0, z0 + 2 * r_w, opaco=False)
            emit_m(-0.16, -hd * 0.45, 0.16, hd * 0.45, z0 + 0.36, z0 + 0.88, opaco=False)
            line_m([(0.0, -hd + r_w, z0 + r_w), (0.0, -hd * 0.48, z0 + h), (0.0, 0.15, z0 + 0.90), (0.0, hd - r_w, z0 + r_w)])
        elif forma in ("pessoa_pe", "casal_pe"):
            xs_p = [0.0] if forma == "pessoa_pe" else [-hw * 0.48, hw * 0.48]
            for ox in xs_p:
                emit_m(ox - 0.18, -0.10, ox + 0.18, 0.10, z0 + h * 0.46, z0 + h * 0.82, opaco=False)
                emit_m(ox - 0.10, -0.10, ox + 0.10, 0.10, z0 + h * 0.84, z0 + h, opaco=False)
                line_m([(ox - 0.09, 0.0, z0), (ox - 0.08, 0.0, z0 + h * 0.46), (ox + 0.08, 0.0, z0 + h * 0.46), (ox + 0.09, 0.0, z0)])
        elif forma == "pessoa_sentada":
            emit_m(-0.18, -hd, 0.18, hd * 0.65, z0 + 0.42, z0 + h * 0.82, opaco=False)
            emit_m(-0.10, hd * 0.22, 0.10, hd * 0.48, z0 + h * 0.82, z0 + h, opaco=False)
            line_m([(0.0, -hd, z0), (0.0, -hd, z0 + 0.46)])
        elif forma in ("cachorro", "gato"):
            emit_m(-hw * 0.65, -hd * 0.46, hw * 0.65, hd * 0.54, z0 + h * 0.42, z0 + h * 0.74, opaco=False)
            emit_m(-hw * 0.46, -hd, hw * 0.46, -hd * 0.40, z0 + h * 0.64, z0 + h, opaco=False)
            line_m([(0.0, -hd * 0.36, z0), (0.0, -hd * 0.36, z0 + h * 0.44)])
            line_m([(0.0, hd * 0.42, z0), (0.0, hd * 0.42, z0 + h * 0.44)])
        elif forma == "arvore_grande":
            r = 0.5 * min(w, d)
            emit_m(-r * 0.10, -r * 0.10, r * 0.10, r * 0.10, z0, z0 + h * 0.46, opaco=False)
            emit_m(-r, -r, r, r, z0 + h * 0.40, z0 + h, opaco=False)
        elif forma == "palmeira_alta":
            r = 0.5 * min(w, d)
            emit_m(-0.16, -0.16, 0.16, 0.16, z0, z0 + h * 0.82, opaco=False)
            emit_m(-r, -r, r, r, z0 + h * 0.76, z0 + h, opaco=False)
        elif forma == "planta_red":
            r = 0.5 * min(w, d)
            hv = min(0.42, h * 0.36)
            emit_m(-r * 0.55, -r * 0.55, r * 0.55, r * 0.55, z0, z0 + hv)
            emit_m(-r * 0.90, -r * 0.90, r * 0.90, r * 0.90, z0 + hv, z0 + h, opaco=False)
        elif forma in ("esq_porta_abrir", "esq_porta_2f", "esq_porta_pivot", "esq_correr", "esq_basculante", "esq_fixa", "esq_portao"):
            # Se já veio importada de `dados['esquadrias']`, o motor de vistas já desenha a esquadria original (com seus alizares) sem duplicar!
            if o.get("origem_esq_id"):
                continue
            al_v = float(o.get("alizar_ext_larg", 0.0)) if eh_fachada else float(o.get("alizar_int_larg", 0.0))
            eh_jan_v = ("Janela" in o["modelo"]) or (o["z_base"] > 0.12)
            if al_v > 0.002:
                z_ba = (z0 - al_v) if eh_jan_v else z0
                emit_m(-hw - al_v, -hd, hw + al_v, hd, z_ba, z0 + h + al_v, opaco=False)
            emit_m(-hw, -hd, hw, hd, z0, z0 + h, opaco=False)
            if forma == "esq_correr":
                nf = max(2, min(6, o["qtd_lugares"] or 2))
                for k in range(1, nf):
                    xk = -hw + k * (w / nf)
                    line_m([(xk, 0.0, z0), (xk, 0.0, z0 + h)])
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
        else:
            emit_m(-hw, -hd, hw, hd, z0, z0 + h)

    return itens


# ==============================================================================
# 4. EXPORTAÇÃO DXF DA PLANTA BAIXA HUMANIZADA 2D
# ==============================================================================

def exportar_planta_humanizada_dxf(dados: dict) -> bytes:
    import ezdxf
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    for ly, cor in (
        ("ARQ_PAREDES", 7),
        ("ARQ_ESQUADRIAS", 4),
        ("ARQ_AMBIENTES", 2),
        ("ARQ_MOVEIS", 3),
        ("ARQ_HUMANIZACAO", 140),
        ("ARQ_HUM_PLANTAS", 92),
        ("ARQ_HUM_VEICULOS", 1),
        ("ARQ_HUM_PESSOAS", 6),
        ("ARQ_HUM_ELETROS", 8),
        ("ARQ_HUM_ESQUADRIAS", 4),
        ("ARQ_HUM_TEXTOS", 9),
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
        if "Paisag" in cat or "Planta" in cat:
            ly = "ARQ_HUM_PLANTAS"
        elif "Veíc" in cat:
            ly = "ARQ_HUM_VEICULOS"
        elif "Pessoas" in cat:
            ly = "ARQ_HUM_PESSOAS"
        elif "Esquadr" in cat:
            ly = "ARQ_HUM_ESQUADRIAS"
        elif "Eletros" in cat:
            ly = "ARQ_HUM_ELETROS"
        else:
            ly = "ARQ_HUMANIZACAO"
        geom = gerar_geometria_planta_2d_objeto(o)
        for p1, p2 in geom["linhas"]:
            msp.add_line(p1, p2, dxfattribs={"layer": ly})
        for ccx, ccy, cr in geom["circulos"]:
            msp.add_circle((ccx, ccy), cr, dxfattribs={"layer": ly})
        msp.add_text(
            o["id"],
            dxfattribs={"layer": "ARQ_HUM_TEXTOS", "height": 0.08, "insert": (o["cx"], o["cy"])},
        )

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")


# ==============================================================================
# 5. PROCESSAMENTO DOS COMANDOS DA PLANTA 2D INTERATIVA (CLIQUE / ARRASTAR / GIRAR / ESPELHAR)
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
            alizar_int_larg=cmd.get("alizar_int_larg"),
            alizar_int_esp=cmd.get("alizar_int_esp"),
            alizar_ext_larg=cmd.get("alizar_ext_larg"),
            alizar_ext_esp=cmd.get("alizar_ext_esp"),
        )
        lista.append(novo)
        return True, f"🛋️ {novo['id']} ({novo['nome']}) posicionado em {amb or 'área externa'}!", raw_json

    if acao == "UPDATE_HUM":
        hid = str(cmd.get("id") or "").upper()
        alvo = next((x for x in lista if str(x.get("id", "")).upper() == hid), None)
        if alvo is None:
            return False, "", raw_json
        for campo in ("modelo", "nome", "cor", "ativo", "espelhar_x", "espelhar_y"):
            if campo in cmd and cmd[campo] is not None:
                alvo[campo] = cmd[campo]
        for campo in ("cx", "cy", "largura", "profundidade", "altura", "z_base", "rotacao_graus", "alizar_int_larg", "alizar_int_esp", "alizar_ext_larg", "alizar_ext_esp"):
            if campo in cmd and cmd[campo] is not None:
                alvo[campo] = float(cmd[campo])
        if "qtd_lugares" in cmd and cmd["qtd_lugares"] is not None:
            alvo["qtd_lugares"] = int(cmd["qtd_lugares"])
        amb_det = _detectar_ambiente_ponto(dados, alvo["cx"], alvo["cy"])
        if amb_det:
            alvo["ambiente"] = amb_det
        normalizar_objeto_humanizacao(alvo)
        # Se for esquadria vinculada ao projeto, propaga as dimensões de alizar para dados['esquadrias']!
        if alvo.get("origem_esq_id"):
            oeid = str(alvo["origem_esq_id"]).upper()
            for esq_p in dados.get("esquadrias", []):
                if str(esq_p.get("id", "")).upper() == oeid:
                    for ck in ("alizar_int_larg", "alizar_int_esp", "alizar_ext_larg", "alizar_ext_esp"):
                        esq_p[ck] = alvo[ck]
                    break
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
        copia["origem_esq_id"] = ""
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
            for campo in ("cx", "cy", "largura", "profundidade", "altura", "z_base", "rotacao_graus", "alizar_int_larg", "alizar_int_esp", "alizar_ext_larg", "alizar_ext_esp"):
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
