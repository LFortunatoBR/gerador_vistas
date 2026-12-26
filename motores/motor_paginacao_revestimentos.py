"""
Motor de Paginação Real de Revestimentos (Pisos + Múltiplas Zonas por Parede),
Rejunte, Argamassa Colante, Pintura, Adaptador de Vistas 2D e Exportação DXF 1:1.

Melhorias integradas a partir de `motor_geometria.py` e `orcamento_revestimentos.py`:
- Suporte a MÚLTIPLAS ZONAS independentes na mesma parede (ex.: Box com Porcelanato A,
  Faixa da Bancada com Metrô White B e restante automático em Pintura)
- Subtração geométrica exata de Portas/Janelas e entre zonas (zero dupla contagem)
- Passo real de assentamento `dim + junta_mm` + amarração/deslocamento (`0%`, `25%`, `33%`, `50%`)
- Motor otimizado via rotação inversa + `shapely.prepared.prep` (rápido mesmo em 10x20 cm)
- Mapa de calor técnico: Verde (inteira >=98%), Vermelho (>50% ou corte em 'L'), Amarelo (<=50% reaprov.)
- Adaptador opcional para projetar a paginação direto nas Vistas Internas (`motor_vistas_cortes.py`)
- Exportação DXF 1:1 dedicada com Planta Geral de Pisos Paginados + Vistas de Paredes + Tabelas CAD
"""

import io
import math
import ezdxf
import plotly.graph_objects as go
from shapely.affinity import rotate
from shapely.geometry import LineString, MultiLineString, Polygon, box
from shapely.ops import unary_union
from shapely.prepared import prep

from catalogos.catalogo_materiais_obra import (
    OPCOES_TIPO_REJUNTE,
    TIPOS_REJUNTE,
    buscar_preco_material,
    garantir_catalogos_obra_no_cfg,
    sugerir_preparador_pintura,
)
from motor_dxf import consultar_cota_telhado_no_ponto, dist_2d, normalizar_texto, preparar_superficies_telhados

OPCOES_ORIGEM_PAGINACAO = [
    "Inferior Esquerdo",
    "Inferior Direito",
    "Superior Esquerdo",
    "Superior Direito",
    "Centro",
    "Alinhado ao Teto/Forro",
    "Alinhado à Porta Principal",
    "Manual (X/U, Y/Z)",
]

OPCOES_AMARRACAO_PCT = [0, 25, 33, 50]

OPCOES_ARGAMASSA_COLANTE = [
    "Argamassa AC I",
    "Argamassa AC II",
    "Argamassa AC III Branca",
]


def _iterar_poligonos(geom):
    if geom is None or geom.is_empty:
        return
    if geom.geom_type == "Polygon":
        yield geom
    elif geom.geom_type in ("MultiPolygon", "GeometryCollection"):
        for g in geom.geoms:
            yield from _iterar_poligonos(g)


def _iterar_linhas(geom):
    if geom is None or geom.is_empty:
        return
    if geom.geom_type == "LineString":
        yield geom
    elif geom.geom_type in ("MultiLineString", "GeometryCollection"):
        for g in geom.geoms:
            yield from _iterar_linhas(g)


def _orientacao_cardeal_normal(nx: float, ny: float) -> str:
    if abs(ny) >= abs(nx):
        return "Norte" if ny > 0 else "Sul"
    return "Leste" if nx > 0 else "Oeste"


def _simplificar_arestas_colineares(pts: list[tuple[float, float]]) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """Extrai arestas do contorno de um ambiente em CCW fundindo trechos colineares."""
    if not pts or len(pts) < 3:
        return []
    ring = [(float(p[0]), float(p[1])) for p in pts]
    if len(ring) >= 4 and dist_2d(ring[0], ring[-1]) < 1e-4:
        ring = ring[:-1]
    if len(ring) < 3:
        return []

    area2 = 0.0
    n = len(ring)
    for i in range(n):
        x1, y1 = ring[i]
        x2, y2 = ring[(i + 1) % n]
        area2 += x1 * y2 - x2 * y1
    if area2 < 0:
        ring.reverse()

    segs = [(ring[i], ring[(i + 1) % n]) for i in range(n) if dist_2d(ring[i], ring[(i + 1) % n]) >= 0.05]
    if not segs:
        return []

    fundidos = [segs[0]]
    for p1, p2 in segs[1:]:
        a1, a2 = fundidos[-1]
        vx1, vy1 = a2[0] - a1[0], a2[1] - a1[1]
        vx2, vy2 = p2[0] - p1[0], p2[1] - p1[1]
        l1, l2 = math.hypot(vx1, vy1), math.hypot(vx2, vy2)
        if l1 > 1e-4 and l2 > 1e-4 and dist_2d(a2, p1) < 0.03 and (vx1 * vx2 + vy1 * vy2) / (l1 * l2) > 0.995:
            fundidos[-1] = (a1, p2)
            continue
        fundidos.append((p1, p2))

    if len(fundidos) >= 2:
        a1, a2 = fundidos[-1]
        b1, b2 = fundidos[0]
        vx1, vy1 = a2[0] - a1[0], a2[1] - a1[1]
        vx2, vy2 = b2[0] - b1[0], b2[1] - b1[1]
        l1, l2 = math.hypot(vx1, vy1), math.hypot(vx2, vy2)
        if l1 > 1e-4 and l2 > 1e-4 and dist_2d(a2, b1) < 0.03 and (vx1 * vx2 + vy1 * vy2) / (l1 * l2) > 0.995:
            fundidos[0] = (a1, b2)
            fundidos.pop()

    return [s for s in fundidos if dist_2d(s[0], s[1]) >= 0.15]


# ==============================================================================
# EXTRAÇÃO DE SUPERFÍCIES (PISO + PAREDES REAIS COM PORTAS/JANELAS) POR AMBIENTE
# ==============================================================================

def extrair_superficies_ambiente(dados: dict, cfg_global: dict, amb: dict) -> dict:
    """
    Constrói para um ambiente:
    - Polígono real do piso (`poly_piso`) + ponto da porta principal (para âncora 'Alinhado à Porta')
    - Paredes internas (`paredes`) com geometria não-espelhada olhando de dentro para a parede,
      altura real (forro/laje/telhado), retângulos das esquadrias (`aberturas`) e `poly_liquido`.
    """
    z_piso_base = float(cfg_global.get("nivel_piso_base", 0.0))
    z_laje_sup = float(cfg_global.get("nivel_laje_sup", 2.90))
    tem_ls = bool(cfg_global.get("tem_laje_sup", True))
    esp_ls = float(cfg_global.get("espessura_laje_sup", 0.12))
    z_topo_laje = z_laje_sup + (esp_ls if tem_ls else 0.0)
    superficies_tel = preparar_superficies_telhados(dados, cfg_global, z_topo_laje=z_topo_laje)

    z_piso = float(amb.get("nivel_piso", z_piso_base))
    tem_gesso = bool(amb.get("tem_gesso", True))
    h_teto = float(amb.get("altura_gesso", 2.70)) if tem_gesso else max(0.50, z_laje_sup - z_piso)

    poly_pts = amb.get("poligono")
    if poly_pts and len(poly_pts) >= 4:
        try:
            poly_piso = Polygon(poly_pts).buffer(0)
        except Exception:
            bx0, by0, bx1, by1 = amb["bounds"]
            poly_piso = box(bx0, by0, bx1, by1)
            poly_pts = [(bx0, by0), (bx1, by0), (bx1, by1), (bx0, by1), (bx0, by0)]
    else:
        bx0, by0, bx1, by1 = amb["bounds"]
        poly_piso = box(bx0, by0, bx1, by1)
        poly_pts = [(bx0, by0), (bx1, by0), (bx1, by1), (bx0, by1), (bx0, by0)]

    arestas = _simplificar_arestas_colineares(poly_pts)
    esqs_ativas = [e for e in dados.get("esquadrias", []) if e.get("ativa", True)]

    # Localiza porta principal do ambiente (para ponto de partida 'Alinhado à Porta Principal')
    porta_ref_xy = None
    for e in esqs_ativas:
        if e.get("tipo") == "Porta" and e.get("ambiente") == amb["nome"]:
            porta_ref_xy = (float(e.get("cx", amb["cx"])), float(e.get("cy", amb["cy"])))
            break

    paredes_out = []
    for idx, (p1, p2) in enumerate(arestas, start=1):
        L = dist_2d(p1, p2)
        if L < 0.15:
            continue
        # Olhando de DENTRO para fora sem espelhar: pa = p2 -> pb = p1, normal para fora = (-ty, tx)
        pa, pb = p2, p1
        tx, ty = (pb[0] - pa[0]) / L, (pb[1] - pa[1]) / L
        nx, ny = -ty, tx
        cardeal = _orientacao_cardeal_normal(nx, ny)
        wid = f"P{idx}"
        wnome = f"Parede {idx} ({cardeal} • {L:.2f}m)"

        zt_a = consultar_cota_telhado_no_ponto(pa[0], pa[1], superficies_tel)
        zt_b = consultar_cota_telhado_no_ponto(pb[0], pb[1], superficies_tel)
        h_a = min(h_teto, max(0.30, zt_a - z_piso)) if zt_a is not None else h_teto
        h_b = min(h_teto, max(0.30, zt_b - z_piso)) if zt_b is not None else h_teto
        h_max = max(h_a, h_b)

        poly_bruto = Polygon([(0.0, 0.0), (L, 0.0), (L, h_b), (0.0, h_a)]).buffer(0)

        aberturas = []
        polys_ab = []
        porta_u_ref = None
        for esq in esqs_ativas:
            ep1 = tuple(esq.get("p1_vao", [esq["cx"] - 0.4, esq["cy"]]))
            ep2 = tuple(esq.get("p2_vao", [esq["cx"] + 0.4, esq["cy"]]))
            le = dist_2d(ep1, ep2)
            if le < 0.08:
                continue
            ex_dir, ey_dir = (ep2[0] - ep1[0]) / le, (ep2[1] - ep1[1]) / le
            if abs(ex_dir * tx + ey_dir * ty) < 0.85:
                continue
            ecx, ecy = 0.5 * (ep1[0] + ep2[0]), 0.5 * (ep1[1] + ep2[1])
            dist_perp = abs((ecx - pa[0]) * nx + (ecy - pa[1]) * ny)
            if dist_perp > 0.35:
                continue
            u1 = (ep1[0] - pa[0]) * tx + (ep1[1] - pa[1]) * ty
            u2 = (ep2[0] - pa[0]) * tx + (ep2[1] - pa[1]) * ty
            ua, ub = max(0.0, min(u1, u2)), min(L, max(u1, u2))
            if (ub - ua) < 0.12:
                continue

            eh_p = esq.get("tipo") == "Porta"
            z0_e = float(esq.get("soleira", 0.02)) if eh_p else float(esq.get("peitoril", 1.00))
            alt_e = float(esq.get("altura", 2.10 if eh_p else 1.20))
            z1_e = min(h_max, z0_e + alt_e)
            if z1_e <= z0_e + 0.05:
                continue

            if eh_p and porta_u_ref is None:
                porta_u_ref = ua
            p_ab = box(ua, z0_e, ub, z1_e)
            polys_ab.append(p_ab)
            aberturas.append(
                {
                    "id": esq["id"],
                    "tipo": esq["tipo"],
                    "u0": round(ua, 4),
                    "u1": round(ub, 4),
                    "z0": round(z0_e, 4),
                    "z1": round(z1_e, 4),
                    "area": round((ub - ua) * (z1_e - z0_e), 3),
                }
            )

        poly_ab_uniao = unary_union(polys_ab) if polys_ab else Polygon()
        poly_liquido = poly_bruto.difference(poly_ab_uniao).buffer(0)

        paredes_out.append(
            {
                "id": wid,
                "nome": wnome,
                "cardeal": cardeal,
                "pa": pa,
                "pb": pb,
                "tx": tx,
                "ty": ty,
                "nx": nx,
                "ny": ny,
                "z_piso": z_piso,
                "comprimento": round(L, 4),
                "altura_a": round(h_a, 4),
                "altura_b": round(h_b, 4),
                "altura_max": round(h_max, 4),
                "porta_u_ref": porta_u_ref,
                "poly_bruto": poly_bruto,
                "poly_aberturas": poly_ab_uniao,
                "poly_liquido": poly_liquido,
                "aberturas": aberturas,
                "area_bruta": round(float(poly_bruto.area), 3),
                "area_aberturas": round(float(poly_bruto.area - poly_liquido.area), 3),
                "area_liquida": round(float(poly_liquido.area), 3),
            }
        )

    return {
        "ambiente_id": amb["id"],
        "ambiente_nome": amb["nome"],
        "z_piso": z_piso,
        "altura_teto": round(h_teto, 3),
        "tem_gesso": tem_gesso,
        "poly_piso": poly_piso,
        "porta_ref_xy": porta_ref_xy,
        "area_piso": round(float(poly_piso.area), 3),
        "paredes": paredes_out,
    }


# ==============================================================================
# CONFIGURAÇÃO MULTI-ZONA POR PAREDE E POR PISO (PERSISTENTE NO PROJETO)
# ==============================================================================

def _eh_area_molhada_nome(nome_amb: str) -> bool:
    nu = normalizar_texto(nome_amb)
    return any(k in nu for k in ("BANH", "LAVAB", "WC", "COZINH", "GOURMET", "LAVAND", "SERVIC"))


def criar_zona_parede(
    idx: int = 1,
    nome: str = "Zona 1 (Parede Completa)",
    revestimento: str = "Cetim Bianco Line Ret",
    u_ini: float = 0.0,
    u_fim: float = 3.0,
    z_ini: float = 0.0,
    z_fim: float = 2.70,
    origem_modo: str = "Inferior Esquerdo",
    amarracao_pct: int = 0,
    junta_mm: float = 2.0,
    espessura_mm: float = 9.0,
    tipo_rejunte: str | None = None,
    argamassa: str = "Argamassa AC II",
    margem_perda_pct: int = 10,
) -> dict:
    return {
        "id": f"Z{idx}",
        "ativo": True,
        "nome": str(nome or f"Zona {idx}").strip(),
        "revestimento": str(revestimento),
        "u_ini": round(max(0.0, float(u_ini)), 3),
        "u_fim": round(max(0.05, float(u_fim)), 3),
        "z_ini": round(max(0.0, float(z_ini)), 3),
        "z_fim": round(max(0.05, float(z_fim)), 3),
        "origem_modo": str(origem_modo or "Inferior Esquerdo"),
        "origem_x": 0.0,
        "origem_y": 0.0,
        "offset_x": 0.0,
        "offset_y": 0.0,
        "angulo": 0.0,
        "amarracao_pct": int(amarracao_pct or 0),
        "junta_mm": round(float(junta_mm), 1),
        "espessura_mm": round(float(espessura_mm), 1),
        "tipo_rejunte": str(tipo_rejunte or OPCOES_TIPO_REJUNTE[0]),
        "argamassa": str(argamassa or "Argamassa AC II"),
        "margem_perda_pct": int(margem_perda_pct or 10),
    }


def _normalizar_zona_parede(z: dict, pw: dict, rev_padrao: str, idx: int = 1) -> dict:
    L = float(pw["comprimento"])
    H = float(pw["altura_max"])
    z["id"] = str(z.get("id") or f"Z{idx}")
    z["ativo"] = bool(z.get("ativo", True))
    z["nome"] = str(z.get("nome") or f"Zona {idx}").strip()[:40]
    z["revestimento"] = str(z.get("revestimento") or rev_padrao)
    ui = max(0.0, min(L - 0.05, float(z.get("u_ini", 0.0))))
    uf = max(ui + 0.05, min(L, float(z.get("u_fim", L))))
    zi = max(0.0, min(H - 0.05, float(z.get("z_ini", 0.0))))
    zf = max(zi + 0.05, min(H, float(z.get("z_fim", H))))
    z["u_ini"] = round(ui, 3)
    z["u_fim"] = round(uf, 3)
    z["z_ini"] = round(zi, 3)
    z["z_fim"] = round(zf, 3)
    z["origem_modo"] = str(z.get("origem_modo") or "Inferior Esquerdo")
    if z["origem_modo"] not in OPCOES_ORIGEM_PAGINACAO:
        z["origem_modo"] = "Inferior Esquerdo"
    z["origem_x"] = round(float(z.get("origem_x", ui)), 3)
    z["origem_y"] = round(float(z.get("origem_y", zi)), 3)
    z["offset_x"] = round(float(z.get("offset_x", 0.0)), 3)
    z["offset_y"] = round(float(z.get("offset_y", 0.0)), 3)
    z["angulo"] = round(float(z.get("angulo", 0.0)), 1)
    am = int(z.get("amarracao_pct", 0) or 0)
    z["amarracao_pct"] = am if am in OPCOES_AMARRACAO_PCT else 0
    z["junta_mm"] = round(max(0.5, min(15.0, float(z.get("junta_mm", 2.0)))), 1)
    z["espessura_mm"] = round(max(3.0, min(30.0, float(z.get("espessura_mm", 9.0)))), 1)
    z["tipo_rejunte"] = str(z.get("tipo_rejunte") or OPCOES_TIPO_REJUNTE[0])
    if z["tipo_rejunte"] not in TIPOS_REJUNTE:
        z["tipo_rejunte"] = OPCOES_TIPO_REJUNTE[0]
    z["argamassa"] = str(z.get("argamassa") or "Argamassa AC II")
    z["margem_perda_pct"] = int(z.get("margem_perda_pct", 10) or 10)
    return z


def garantir_config_revestimentos_projeto(dados: dict, cfg_global: dict) -> list[dict]:
    """
    Garante uma entrada em `dados['revestimentos_ambientes']` para cada ambiente,
    onde cada parede possui `zonas: list[dict]` (0 = Pintura Total; 1+ = múltiplas zonas revestidas
    com o restante da parede indo automaticamente para Pintura).
    """
    bloco_mat = garantir_catalogos_obra_no_cfg(cfg_global)
    bib_rev = bloco_mat["biblioteca_revestimentos"]
    rev_padrao = bib_rev[0]["nome"] if bib_rev else "Portinari Mediterrâneo"
    rev_par_padrao = bib_rev[2]["nome"] if len(bib_rev) > 2 else rev_padrao

    dados.setdefault("revestimentos_ambientes", [])
    mapa_ex = {str(r.get("ambiente_id") or r.get("ambiente_nome")): r for r in dados["revestimentos_ambientes"]}
    mapa_nome = {str(r.get("ambiente_nome") or ""): r for r in dados["revestimentos_ambientes"]}

    nova_lista = []
    for amb in dados.get("ambientes", []):
        sup = extrair_superficies_ambiente(dados, cfg_global, amb)
        cfg_a = mapa_ex.get(amb["id"]) or mapa_nome.get(amb["nome"])
        molh = _eh_area_molhada_nome(amb["nome"])

        if cfg_a is None:
            cfg_a = {
                "ambiente_id": amb["id"],
                "ambiente_nome": amb["nome"],
                "piso": {
                    "ativo": True,
                    "revestimento": rev_padrao,
                    "origem_modo": "Inferior Esquerdo",
                    "origem_x": 0.0,
                    "origem_y": 0.0,
                    "offset_x": 0.0,
                    "offset_y": 0.0,
                    "angulo": 0.0,
                    "amarracao_pct": 0,
                    "junta_mm": 2.0,
                    "espessura_mm": 10.0,
                    "tipo_rejunte": OPCOES_TIPO_REJUNTE[1] if molh else OPCOES_TIPO_REJUNTE[0],
                    "argamassa": "Argamassa AC III Branca",
                    "margem_perda_pct": 10,
                },
                "paredes": {},
            }
        else:
            cfg_a["ambiente_id"] = amb["id"]
            cfg_a["ambiente_nome"] = amb["nome"]
            p_cfg = cfg_a.setdefault("piso", {})
            p_cfg.setdefault("ativo", True)
            p_cfg.setdefault("revestimento", rev_padrao)
            p_cfg.setdefault("origem_modo", "Inferior Esquerdo")
            p_cfg.setdefault("origem_x", 0.0)
            p_cfg.setdefault("origem_y", 0.0)
            p_cfg.setdefault("offset_x", 0.0)
            p_cfg.setdefault("offset_y", 0.0)
            p_cfg.setdefault("angulo", 0.0)
            p_cfg.setdefault("amarracao_pct", 0)
            p_cfg.setdefault("junta_mm", 2.0)
            p_cfg.setdefault("espessura_mm", 10.0)
            p_cfg.setdefault("tipo_rejunte", OPCOES_TIPO_REJUNTE[0])
            p_cfg.setdefault("argamassa", "Argamassa AC III Branca")
            p_cfg.setdefault("margem_perda_pct", 10)
            cfg_a.setdefault("paredes", {})

        paredes_cfg = cfg_a["paredes"]
        for pw in sup["paredes"]:
            wid = pw["id"]
            if wid not in paredes_cfg:
                zonas_ini = []
                if molh:
                    zonas_ini.append(
                        criar_zona_parede(
                            idx=1,
                            nome="Parede Completa",
                            revestimento=rev_par_padrao,
                            u_ini=0.0,
                            u_fim=pw["comprimento"],
                            z_ini=0.0,
                            z_fim=pw["altura_max"],
                            tipo_rejunte=OPCOES_TIPO_REJUNTE[1],
                        )
                    )
                paredes_cfg[wid] = {"zonas": zonas_ini}
            else:
                wc = paredes_cfg[wid]
                if "zonas" not in wc:
                    # Migra formato antigo de zona única automaticamente
                    modo_old = str(wc.get("modo") or "Pintura Total")
                    zonas_mig = []
                    if modo_old != "Pintura Total":
                        zi = float(wc.get("z_rev_ini", 0.0)) if modo_old.startswith("Misto") else 0.0
                        zf = float(wc.get("z_rev_fim", pw["altura_max"])) if modo_old.startswith("Misto") else pw["altura_max"]
                        zonas_mig.append(
                            criar_zona_parede(
                                idx=1,
                                nome="Zona 1",
                                revestimento=wc.get("revestimento", rev_par_padrao),
                                u_ini=0.0,
                                u_fim=pw["comprimento"],
                                z_ini=zi,
                                z_fim=zf,
                                origem_modo=wc.get("origem_modo", "Inferior Esquerdo"),
                                junta_mm=float(wc.get("junta_mm", 2.0)),
                                espessura_mm=float(wc.get("espessura_mm", 9.0)),
                                tipo_rejunte=wc.get("tipo_rejunte", OPCOES_TIPO_REJUNTE[0]),
                                argamassa=wc.get("argamassa", "Argamassa AC II"),
                                margem_perda_pct=int(wc.get("margem_perda_pct", 10)),
                            )
                        )
                    wc["zonas"] = zonas_mig
                wc["zonas"] = [
                    _normalizar_zona_parede(z, pw, rev_par_padrao, idx=zi_i)
                    for zi_i, z in enumerate(wc.get("zonas", []), start=1)
                ]

        nova_lista.append(cfg_a)

    dados["revestimentos_ambientes"] = nova_lista
    return nova_lista


# ==============================================================================
# MOTOR DE PAGINAÇÃO REAL (OTIMIZADO COM ROTAÇÃO INVERSA + JUNTA + AMARRAÇÃO)
# ==============================================================================

def resolver_ponto_origem_paginacao(
    poly: Polygon,
    origem_modo: str = "Inferior Esquerdo",
    origem_x_manual: float = 0.0,
    origem_y_manual: float = 0.0,
    offset_x: float = 0.0,
    offset_y: float = 0.0,
    ancora_porta: tuple[float, float] | None = None,
) -> tuple[float, float]:
    """Resolve as coordenadas reais `(ox, oy)` de partida da paginação."""
    if poly is None or poly.is_empty:
        return round(float(origem_x_manual) + float(offset_x), 4), round(float(origem_y_manual) + float(offset_y), 4)
    minx, miny, maxx, maxy = poly.bounds
    modo = str(origem_modo or "Inferior Esquerdo")
    if modo == "Inferior Direito":
        ox, oy = maxx, miny
    elif modo == "Superior Esquerdo" or modo == "Alinhado ao Teto/Forro":
        ox, oy = minx, maxy
    elif modo == "Superior Direito":
        ox, oy = maxx, maxy
    elif modo == "Centro":
        ox, oy = 0.5 * (minx + maxx), 0.5 * (miny + maxy)
    elif modo == "Alinhado à Porta Principal" and ancora_porta is not None:
        ox, oy = float(ancora_porta[0]), float(ancora_porta[1])
    elif modo.startswith("Manual"):
        ox, oy = float(origem_x_manual), float(origem_y_manual)
    else:
        ox, oy = minx, miny
    return round(ox + float(offset_x), 4), round(oy + float(offset_y), 4)


def calcular_paginacao_real(
    poligono_alvo: Polygon,
    dim_x_revest: float,
    dim_y_revest: float,
    origem_x: float = 0.0,
    origem_y: float = 0.0,
    angulo: float = 0.0,
    junta_mm: float = 2.0,
    amarracao_pct: int = 0,
) -> tuple:
    """
    Simulação geométrica real de assentamento de revestimentos (rápida e exata):
    - Rotaciona o polígono alvo por `-angulo` em torno de `(origem_x, origem_y)` para varrer
      somente a caixa envolvente exata no espaço local da peça
    - Considera junta real (`passo = dim + junta_m`) e amarração (`0%`, `25%`, `33%`, `50%`)
    - Classifica cada peça:
      * 🟩 Verde (`inteiras`): aproveitamento >= 98% -> 1 peça física
      * 🟥 Vermelho (`maior_50`): recorte > 50% OU corte em 'L' (>52% larg E >52% alt) -> 1 peça física
      * 🟨 Amarelo (`menor_50`): recorte <= 50% reaproveitável -> `ceil(menor_50 / 2)` peças físicas
    """
    vazio_stats = {
        "inteiras": 0,
        "recortes_total": 0,
        "maior_50": 0,
        "menor_50": 0,
        "cortes_em_L": 0,
        "total_pecas_estimadas": 0,
        "area_util_m2": 0.0,
        "indice_recorte_pct": 0.0,
    }
    if poligono_alvo is None or poligono_alvo.is_empty or poligono_alvo.area < 1e-4:
        return MultiLineString(), vazio_stats, {"verde": [], "vermelho": [], "amarelo": []}

    dx = max(0.05, float(dim_x_revest))
    dy = max(0.05, float(dim_y_revest))
    junta_m = max(0.0, min(0.02, float(junta_mm) / 1000.0))
    passo_x = dx + junta_m
    passo_y = dy + junta_m
    amar_frac = max(0.0, min(0.5, float(amarracao_pct or 0) / 100.0))
    area_peca_teorica = dx * dy

    # Transforma o polígono alvo para o espaço local (alinhado aos eixos da peça)
    eh_rot = abs(float(angulo)) > 1e-4
    poly_loc = rotate(poligono_alvo, -float(angulo), origin=(origem_x, origem_y)) if eh_rot else poligono_alvo
    lminx, lminy, lmaxx, lmaxy = poly_loc.bounds

    j_min = int(math.floor((lminy - origem_y) / passo_y)) - 1
    j_max = int(math.ceil((lmaxy - origem_y) / passo_y)) + 1
    i_min = int(math.floor((lminx - origem_x) / passo_x)) - 2
    i_max = int(math.ceil((lmaxx - origem_x) / passo_x)) + 2

    n_cel = (i_max - i_min + 1) * (j_max - j_min + 1)
    if n_cel > 5000:
        # Fallback analítico seguro para mosaicos muito pequenos em superfícies enormes
        area_u = float(poligono_alvo.area)
        perim = float(poligono_alvo.length)
        p_borda = int(math.ceil(perim / (0.5 * (passo_x + passo_y))))
        p_teor = area_u / area_peca_teorica
        inteiras = max(0, int(math.floor(p_teor - 0.5 * p_borda)))
        maior_50 = int(math.ceil(p_borda * 0.55))
        menor_50 = int(math.ceil(p_borda * 0.45))
        tot_p = inteiras + maior_50 + int(math.ceil(menor_50 / 2.0))
        return MultiLineString(), {
            "inteiras": inteiras,
            "recortes_total": maior_50 + menor_50,
            "maior_50": maior_50,
            "menor_50": menor_50,
            "cortes_em_L": 0,
            "total_pecas_estimadas": tot_p,
            "area_util_m2": round(area_u, 3),
            "indice_recorte_pct": round(((maior_50 + menor_50) / max(1, inteiras + maior_50 + menor_50)) * 100.0, 1),
        }, {"verde": [poligono_alvo], "vermelho": [], "amarelo": []}

    prep_loc = prep(poly_loc)
    inteiras = 0
    maior_50 = 0
    menor_50 = 0
    cortes_l = 0
    polys_loc_cor = {"verde": [], "vermelho": [], "amarelo": []}
    linhas_loc = []

    # Linhas horizontais de fiada
    for j in range(j_min, j_max + 2):
        yj = origem_y + j * passo_y
        linhas_loc.append(LineString([(lminx - passo_x, yj), (lmaxx + passo_x, yj)]))

    for j in range(j_min, j_max + 1):
        y1 = origem_y + j * passo_y
        y2 = y1 + dy
        # Deslocamento de amarração por fiada (ex.: 50% = tijolinho, 33% = 1/3, 25% = 1/4)
        if amar_frac > 1e-4:
            shift_x = ((j * amar_frac) % 1.0) * passo_x
        else:
            shift_x = 0.0

        for i in range(i_min, i_max + 1):
            x1 = origem_x + i * passo_x - shift_x
            x2 = x1 + dx
            if x2 < lminx - 1e-4 or x1 > lmaxx + 1e-4:
                continue
            peca_loc = box(x1, y1, x2, y2)
            if not prep_loc.intersects(peca_loc):
                continue

            # Junta vertical desta fiada (respeita amarração!)
            linhas_loc.append(LineString([(x1, y1), (x1, y1 + passo_y)]))
            linhas_loc.append(LineString([(x2, y1), (x2, y1 + passo_y)]))

            if prep_loc.contains(peca_loc):
                inteiras += 1
                polys_loc_cor["verde"].append(peca_loc)
                continue

            inter = peca_loc.intersection(poly_loc)
            if inter.is_empty or inter.area <= 0.0002:
                continue
            ratio = inter.area / area_peca_teorica
            if ratio >= 0.98:
                inteiras += 1
                polys_loc_cor["verde"].append(inter)
            else:
                ib0, ib1, ib2, ib3 = inter.bounds
                eh_corte_l = ((ib2 - ib0) / dx > 0.52) and ((ib3 - ib1) / dy > 0.52)
                if ratio > 0.50 or eh_corte_l:
                    maior_50 += 1
                    if eh_corte_l and ratio <= 0.50:
                        cortes_l += 1
                    polys_loc_cor["vermelho"].append(inter)
                else:
                    menor_50 += 1
                    polys_loc_cor["amarelo"].append(inter)

    # Retorna geometrias ao sistema de coordenadas original da superfície
    if eh_rot:
        poligonos_coloridos = {
            cor: [rotate(g, float(angulo), origin=(origem_x, origem_y)) for g in lista]
            for cor, lista in polys_loc_cor.items()
        }
        grid_loc = MultiLineString(linhas_loc).intersection(poly_loc)
        hatch_recortado = rotate(grid_loc, float(angulo), origin=(origem_x, origem_y)) if not grid_loc.is_empty else MultiLineString()
    else:
        poligonos_coloridos = polys_loc_cor
        hatch_recortado = MultiLineString(linhas_loc).intersection(poly_loc) if linhas_loc else MultiLineString()

    total_pecas_estimadas = inteiras + maior_50 + int(math.ceil(menor_50 / 2.0))
    total_cel = inteiras + maior_50 + menor_50
    stats = {
        "inteiras": inteiras,
        "recortes_total": maior_50 + menor_50,
        "maior_50": maior_50,
        "menor_50": menor_50,
        "cortes_em_L": cortes_l,
        "total_pecas_estimadas": total_pecas_estimadas,
        "area_util_m2": round(float(poligono_alvo.area), 3),
        "indice_recorte_pct": round(((maior_50 + menor_50) / max(1, total_cel)) * 100.0, 1),
    }
    return hatch_recortado, stats, poligonos_coloridos


def calcular_rejunte_kg(
    larg_m: float,
    alt_m: float,
    espessura_mm: float,
    junta_mm: float,
    tipo_rejunte: str,
    area_m2: float,
    perda_pct: float = 10.0,
) -> tuple[float, float]:
    """Fórmula técnica: `((C_mm + L_mm) * e_mm * j_mm * d) / (C_mm * L_mm) * area * (1 + perda)`."""
    c_mm = max(10.0, float(larg_m) * 1000.0)
    l_mm = max(10.0, float(alt_m) * 1000.0)
    e_mm = max(2.0, float(espessura_mm))
    j_mm = max(0.5, float(junta_mm))
    d = float(TIPOS_REJUNTE.get(tipo_rejunte, TIPOS_REJUNTE[OPCOES_TIPO_REJUNTE[0]])["coef"])
    consumo_m2 = ((c_mm + l_mm) * e_mm * j_mm * d) / (c_mm * l_mm)
    total_kg = consumo_m2 * max(0.0, float(area_m2)) * (1.0 + float(perda_pct) / 100.0)
    return round(consumo_m2, 4), round(total_kg, 2)


def calcular_argamassa_colante_kg(larg_m: float, alt_m: float, area_m2: float, perda_pct: float = 10.0) -> tuple[float, float, str]:
    maior_lado = max(float(larg_m), float(alt_m))
    if maior_lado >= 0.30:
        kg_m2 = 8.0
        metodo = "Dupla colagem (peça ≥ 30cm)"
    else:
        kg_m2 = 4.5
        metodo = "Colagem simples"
    total_kg = max(0.0, float(area_m2)) * kg_m2 * (1.0 + float(perda_pct) / 100.0)
    return kg_m2, round(total_kg, 2), metodo


def _combinar_latas_tinta(litros: float) -> tuple[int, int, int, str]:
    """Calcula combinação econômica de latas 18L + galões 3,6L + quartos 0,9L."""
    if litros <= 0.05:
        return 0, 0, 0, "0 L"
    l18 = int(math.floor(litros / 18.0))
    rem = litros - l18 * 18.0
    g36 = int(math.floor(rem / 3.6))
    rem2 = rem - g36 * 3.6
    q09 = int(math.ceil(rem2 / 0.9)) if rem2 > 0.05 else 0
    if q09 >= 4:
        g36 += 1
        q09 = 0
    if g36 >= 4:
        l18 += 1
        g36 = 0
        q09 = 0
    partes = []
    if l18:
        partes.append(f"{l18}×18L")
    if g36:
        partes.append(f"{g36}×3,6L")
    if q09:
        partes.append(f"{q09}×0,9L")
    return l18, g36, q09, " + ".join(partes) or "1×0,9L"


# ==============================================================================
# CONSOLIDAÇÃO GERAL: PISOS + MÚLTIPLAS ZONAS POR PAREDE + PINTURA
# ==============================================================================

def _obter_revest_por_nome(cfg_global: dict, nome: str) -> dict:
    bib = garantir_catalogos_obra_no_cfg(cfg_global)["biblioteca_revestimentos"]
    for item in bib:
        if item["nome"] == nome:
            return item
    return bib[0]


def calcular_todos_revestimentos_e_pintura(dados: dict, cfg_global: dict) -> dict:
    """
    Executa a paginação real de todos os pisos e de TODAS as zonas cadastradas em cada parede,
    garantindo:
    - Subtração exata de Portas e Janelas
    - Subtração exata entre zonas sobrepostas (sem dupla contagem)
    - Área restante de cada parede enviada automaticamente para o Sistema de Pintura
    """
    bloco_mat = garantir_catalogos_obra_no_cfg(cfg_global)
    cfg_revs = garantir_config_revestimentos_projeto(dados, cfg_global)
    mapa_amb = {a["id"]: a for a in dados.get("ambientes", [])}

    detalhes_superficies = []
    por_revestimento: dict[str, dict] = {}
    por_rejunte: dict[str, dict] = {}
    por_argamassa: dict[str, dict] = {}

    area_pintura_paredes = 0.0
    area_pintura_tetos = 0.0
    detalhes_pintura = []

    def _acumular_materiais(rev, stats, margem_pct, rej_tipo, rej_kg, arg_tipo, arg_kg, arg_met):
        ag_r = por_revestimento.setdefault(
            rev["nome"],
            {"rev": rev, "area_m2": 0.0, "pecas_base": 0, "margem_max": 10, "inteiras": 0, "maior_50": 0, "menor_50": 0},
        )
        ag_r["area_m2"] += stats["area_util_m2"]
        ag_r["pecas_base"] += stats["total_pecas_estimadas"]
        ag_r["margem_max"] = max(ag_r["margem_max"], margem_pct)
        ag_r["inteiras"] += stats["inteiras"]
        ag_r["maior_50"] += stats["maior_50"]
        ag_r["menor_50"] += stats["menor_50"]

        por_rejunte.setdefault(rej_tipo, {"area_m2": 0.0, "kg": 0.0})
        por_rejunte[rej_tipo]["area_m2"] += stats["area_util_m2"]
        por_rejunte[rej_tipo]["kg"] += rej_kg

        por_argamassa.setdefault(arg_tipo, {"area_m2": 0.0, "kg": 0.0, "metodo": arg_met})
        por_argamassa[arg_tipo]["area_m2"] += stats["area_util_m2"]
        por_argamassa[arg_tipo]["kg"] += arg_kg

    for cfg_a in cfg_revs:
        amb = mapa_amb.get(cfg_a["ambiente_id"])
        if not amb:
            continue
        sup = extrair_superficies_ambiente(dados, cfg_global, amb)
        anome = amb["nome"]
        area_pintura_tetos += sup["area_piso"]

        # 1. PISO DO AMBIENTE
        p_cfg = cfg_a["piso"]
        if p_cfg.get("ativo", True) and sup["area_piso"] > 0.01:
            rev = _obter_revest_por_nome(cfg_global, p_cfg["revestimento"])
            ox, oy = resolver_ponto_origem_paginacao(
                sup["poly_piso"],
                p_cfg["origem_modo"],
                p_cfg.get("origem_x", 0.0),
                p_cfg.get("origem_y", 0.0),
                p_cfg.get("offset_x", 0.0),
                p_cfg.get("offset_y", 0.0),
                ancora_porta=sup.get("porta_ref_xy"),
            )
            hatch, stats, polys_cor = calcular_paginacao_real(
                sup["poly_piso"],
                rev["largura"],
                rev["altura"],
                origem_x=ox,
                origem_y=oy,
                angulo=float(p_cfg.get("angulo", 0.0)),
                junta_mm=float(p_cfg.get("junta_mm", rev.get("junta_mm", 2.0))),
                amarracao_pct=int(p_cfg.get("amarracao_pct", rev.get("amarracao_pct", 0))),
            )
            margem_pct = int(p_cfg.get("margem_perda_pct", 10))
            pecas_c_margem = int(math.ceil(stats["total_pecas_estimadas"] * (1.0 + margem_pct / 100.0)))
            un_cx = max(1, int(rev.get("unid_caixa", 1)))
            caixas = int(math.ceil(pecas_c_margem / un_cx)) if pecas_c_margem > 0 else 0
            rt = p_cfg.get("tipo_rejunte", OPCOES_TIPO_REJUNTE[0])
            at = p_cfg.get("argamassa", rev.get("argamassa_rec", "Argamassa AC III Branca"))
            _, rej_kg = calcular_rejunte_kg(
                rev["largura"], rev["altura"],
                float(p_cfg.get("espessura_mm", rev.get("espessura_mm", 10.0))),
                float(p_cfg.get("junta_mm", rev.get("junta_mm", 2.0))),
                rt, stats["area_util_m2"],
            )
            _, arg_kg, arg_met = calcular_argamassa_colante_kg(rev["largura"], rev["altura"], stats["area_util_m2"])
            _acumular_materiais(rev, stats, margem_pct, rt, rej_kg, at, arg_kg, arg_met)

            zona_piso = {
                "id": "PISO",
                "nome": "Piso Completo",
                "revestimento": rev["nome"],
                "dim_peca": f"{rev['largura']:.2f}x{rev['altura']:.2f}m",
                "area_m2": stats["area_util_m2"],
                "inteiras": stats["inteiras"],
                "maior_50": stats["maior_50"],
                "menor_50": stats["menor_50"],
                "pecas_base": stats["total_pecas_estimadas"],
                "margem_pct": margem_pct,
                "caixas": caixas,
                "rejunte_tipo": rt,
                "rejunte_kg": rej_kg,
                "argamassa_tipo": at,
                "argamassa_kg": arg_kg,
                "origem_xy": (ox, oy),
                "geom_poly": sup["poly_piso"],
                "geom_hatch": hatch,
                "geom_polys_cor": polys_cor,
            }
            detalhes_superficies.append(
                {
                    "ambiente": anome,
                    "superficie": "Piso",
                    "tipo_sup": "piso",
                    "modo": "Piso Paginado",
                    "revestimento": rev["nome"],
                    "dim_peca": f"{rev['largura']:.2f}x{rev['altura']:.2f}m",
                    "area_bruta_m2": sup["area_piso"],
                    "area_vaos_m2": 0.0,
                    "area_revest_m2": stats["area_util_m2"],
                    "area_pintura_m2": 0.0,
                    "inteiras": stats["inteiras"],
                    "recortes_maior_50": stats["maior_50"],
                    "recortes_menor_50": stats["menor_50"],
                    "pecas_base": stats["total_pecas_estimadas"],
                    "margem_pct": margem_pct,
                    "caixas_sup": caixas,
                    "rejunte_kg": rej_kg,
                    "argamassa_kg": arg_kg,
                    "zonas_calc": [zona_piso],
                    "geom_poly": sup["poly_piso"],
                    "geom_bruto": sup["poly_piso"],
                    "geom_pintura": Polygon(),
                    "geom_aberturas": [],
                }
            )

        # 2. PAREDES DO AMBIENTE (SUPORTA 0, 1 OU MÚLTIPLAS ZONAS NA MESMA PAREDE!)
        for pw in sup["paredes"]:
            w_cfg = cfg_a["paredes"].get(pw["id"], {"zonas": []})
            zonas_ativas = [z for z in w_cfg.get("zonas", []) if z.get("ativo", True)]
            poly_liq = pw["poly_liquido"]

            ocupado_rev = Polygon()
            zonas_calc = []
            tot_area_rev = 0.0
            tot_int = tot_m50 = tot_n50 = tot_pecas = tot_cx = 0
            tot_rej = tot_arg = 0.0

            for z_cfg in zonas_ativas:
                ret_z = box(float(z_cfg["u_ini"]), float(z_cfg["z_ini"]), float(z_cfg["u_fim"]), float(z_cfg["z_fim"]))
                poly_z = ret_z.intersection(poly_liq)
                if not ocupado_rev.is_empty:
                    poly_z = poly_z.difference(ocupado_rev)
                poly_z = poly_z.buffer(0)
                if poly_z.is_empty or poly_z.area < 0.005:
                    continue

                ocupado_rev = poly_z if ocupado_rev.is_empty else unary_union([ocupado_rev, poly_z])
                rev = _obter_revest_por_nome(cfg_global, z_cfg["revestimento"])
                anc_p = (float(pw["porta_u_ref"]), 0.0) if pw.get("porta_u_ref") is not None else None
                ox, oy = resolver_ponto_origem_paginacao(
                    poly_z,
                    z_cfg.get("origem_modo", "Inferior Esquerdo"),
                    z_cfg.get("origem_x", z_cfg["u_ini"]),
                    z_cfg.get("origem_y", z_cfg["z_ini"]),
                    z_cfg.get("offset_x", 0.0),
                    z_cfg.get("offset_y", 0.0),
                    ancora_porta=anc_p,
                )
                hatch_z, stats_z, polys_cor_z = calcular_paginacao_real(
                    poly_z,
                    rev["largura"],
                    rev["altura"],
                    origem_x=ox,
                    origem_y=oy,
                    angulo=float(z_cfg.get("angulo", 0.0)),
                    junta_mm=float(z_cfg.get("junta_mm", rev.get("junta_mm", 2.0))),
                    amarracao_pct=int(z_cfg.get("amarracao_pct", rev.get("amarracao_pct", 0))),
                )
                marg_z = int(z_cfg.get("margem_perda_pct", 10))
                pecas_cm = int(math.ceil(stats_z["total_pecas_estimadas"] * (1.0 + marg_z / 100.0)))
                un_cx = max(1, int(rev.get("unid_caixa", 1)))
                cx_z = int(math.ceil(pecas_cm / un_cx)) if pecas_cm > 0 else 0
                rt_z = z_cfg.get("tipo_rejunte", OPCOES_TIPO_REJUNTE[0])
                at_z = z_cfg.get("argamassa", rev.get("argamassa_rec", "Argamassa AC II"))
                _, rej_z = calcular_rejunte_kg(
                    rev["largura"], rev["altura"],
                    float(z_cfg.get("espessura_mm", rev.get("espessura_mm", 9.0))),
                    float(z_cfg.get("junta_mm", rev.get("junta_mm", 2.0))),
                    rt_z, stats_z["area_util_m2"],
                )
                _, arg_z, arg_met_z = calcular_argamassa_colante_kg(rev["largura"], rev["altura"], stats_z["area_util_m2"])
                _acumular_materiais(rev, stats_z, marg_z, rt_z, rej_z, at_z, arg_z, arg_met_z)

                zonas_calc.append(
                    {
                        "id": z_cfg["id"],
                        "nome": z_cfg["nome"],
                        "revestimento": rev["nome"],
                        "dim_peca": f"{rev['largura']:.2f}x{rev['altura']:.2f}m",
                        "area_m2": stats_z["area_util_m2"],
                        "inteiras": stats_z["inteiras"],
                        "maior_50": stats_z["maior_50"],
                        "menor_50": stats_z["menor_50"],
                        "pecas_base": stats_z["total_pecas_estimadas"],
                        "margem_pct": marg_z,
                        "caixas": cx_z,
                        "rejunte_tipo": rt_z,
                        "rejunte_kg": rej_z,
                        "argamassa_tipo": at_z,
                        "argamassa_kg": arg_z,
                        "origem_xy": (ox, oy),
                        "geom_poly": poly_z,
                        "geom_hatch": hatch_z,
                        "geom_polys_cor": polys_cor_z,
                    }
                )
                tot_area_rev += stats_z["area_util_m2"]
                tot_int += stats_z["inteiras"]
                tot_m50 += stats_z["maior_50"]
                tot_n50 += stats_z["menor_50"]
                tot_pecas += stats_z["total_pecas_estimadas"]
                tot_cx += cx_z
                tot_rej += rej_z
                tot_arg += arg_z

            # Área restante (que NÃO levou revestimento nem é porta/janela) -> PINTURA!
            poly_pint = poly_liq.difference(ocupado_rev).buffer(0) if not ocupado_rev.is_empty else poly_liq
            a_pint = round(float(poly_pint.area), 3) if not poly_pint.is_empty else 0.0
            if a_pint > 0.01:
                area_pintura_paredes += a_pint
                detalhes_pintura.append(
                    {
                        "ambiente": anome,
                        "superficie": pw["nome"],
                        "area_bruta_m2": pw["area_bruta"],
                        "area_vaos_m2": pw["area_aberturas"],
                        "area_revest_descontada_m2": round(tot_area_rev, 3),
                        "area_pintura_liquida_m2": a_pint,
                    }
                )

            if not zonas_calc:
                modo_lbl = "Pintura Total"
                revs_lbl = "-"
            elif a_pint <= 0.02:
                modo_lbl = f"Revestimento ({len(zonas_calc)} zona{'s' if len(zonas_calc) > 1 else ''})"
                revs_lbl = " + ".join(dict.fromkeys(z["revestimento"] for z in zonas_calc))
            else:
                modo_lbl = f"Misto ({len(zonas_calc)} zona{'s' if len(zonas_calc) > 1 else ''} + Pintura)"
                revs_lbl = " + ".join(dict.fromkeys(z["revestimento"] for z in zonas_calc))

            detalhes_superficies.append(
                {
                    "ambiente": anome,
                    "superficie": pw["nome"],
                    "tipo_sup": "parede",
                    "parede_id": pw["id"],
                    "pw_info": pw,
                    "modo": modo_lbl,
                    "revestimento": revs_lbl,
                    "dim_peca": zonas_calc[0]["dim_peca"] if len(zonas_calc) == 1 else ("Múltiplos" if len(zonas_calc) > 1 else "-"),
                    "area_bruta_m2": pw["area_bruta"],
                    "area_vaos_m2": pw["area_aberturas"],
                    "area_revest_m2": round(tot_area_rev, 3),
                    "area_pintura_m2": a_pint,
                    "inteiras": tot_int,
                    "recortes_maior_50": tot_m50,
                    "recortes_menor_50": tot_n50,
                    "pecas_base": tot_pecas,
                    "margem_pct": max((z["margem_pct"] for z in zonas_calc), default=0),
                    "caixas_sup": tot_cx,
                    "rejunte_kg": round(tot_rej, 2),
                    "argamassa_kg": round(tot_arg, 2),
                    "zonas_calc": zonas_calc,
                    "geom_poly": ocupado_rev,
                    "geom_bruto": pw["poly_bruto"],
                    "geom_pintura": poly_pint,
                    "geom_aberturas": pw["aberturas"],
                }
            )

    # 3. Consolida itens de Revestimentos, Rejunte e Argamassa Colante
    insumos_acabamentos = []
    resumo_revestimentos = []
    for rnome, ag in por_revestimento.items():
        rev = ag["rev"]
        marg = ag["margem_max"]
        pecas_c_marg = int(math.ceil(ag["pecas_base"] * (1.0 + marg / 100.0)))
        un_cx = max(1, int(rev.get("unid_caixa", 1)))
        caixas_tot = int(math.ceil(pecas_c_marg / un_cx)) if pecas_c_marg > 0 else 0
        m2_comprado = round(caixas_tot * float(rev.get("m2_caixa", 1.0)), 2)
        pu = float(rev.get("preco", 0.0))
        sub = round(caixas_tot * pu, 2)
        resumo_revestimentos.append(
            {
                "revestimento": rnome,
                "marca": rev.get("marca", ""),
                "dimensoes": f"{rev['largura']:.2f}x{rev['altura']:.2f}m",
                "area_util_m2": round(ag["area_m2"], 2),
                "inteiras": ag["inteiras"],
                "recortes_maior_50": ag["maior_50"],
                "recortes_menor_50": ag["menor_50"],
                "pecas_base": ag["pecas_base"],
                "margem_pct": marg,
                "caixas_comprar": caixas_tot,
                "m2_comprado": m2_comprado,
                "preco_caixa": pu,
                "subtotal": sub,
            }
        )
        insumos_acabamentos.append(
            {
                "disciplina": "Revestimentos",
                "material": f"{rnome} ({rev.get('marca', '')})",
                "dimensao_emb": f"{rev['largura']:.2f}x{rev['altura']:.2f}m ({rev['m2_caixa']:.2f} m²/cx)",
                "unidade": "cx",
                "qtd_base": round(ag["area_m2"], 2),
                "qtd_comprar": caixas_tot,
                "preco_unit": pu,
                "subtotal": sub,
                "obs": f"{ag['pecas_base']} pç base ({ag['inteiras']} int + {ag['maior_50']} >50%/L + {ag['menor_50']} ≤50%) +{marg}%",
            }
        )

    for rt, ag_j in por_rejunte.items():
        kg_comp = int(math.ceil(ag_j["kg"]))
        mat_j = f"Rejunte {rt}"
        pu_j = buscar_preco_material(cfg_global, mat_j, padrao=TIPOS_REJUNTE.get(rt, {}).get("preco_kg", 15.0))
        insumos_acabamentos.append(
            {
                "disciplina": "Rejunte",
                "material": mat_j,
                "dimensao_emb": "1 kg",
                "unidade": "kg",
                "qtd_base": round(ag_j["kg"], 2),
                "qtd_comprar": kg_comp,
                "preco_unit": round(pu_j, 2),
                "subtotal": round(kg_comp * pu_j, 2),
                "obs": f"Área revestida: {ag_j['area_m2']:.2f} m² (+10% perda)",
            }
        )

    for at, ag_a in por_argamassa.items():
        sacos_20 = int(math.ceil(ag_a["kg"] / 20.0))
        pu_a = buscar_preco_material(cfg_global, at, padrao=35.0)
        insumos_acabamentos.append(
            {
                "disciplina": "Argamassa Colante",
                "material": at,
                "dimensao_emb": "20 kg",
                "unidade": "sc",
                "qtd_base": round(ag_a["kg"] / 20.0, 2),
                "qtd_comprar": sacos_20,
                "preco_unit": round(pu_a, 2),
                "subtotal": round(sacos_20 * pu_a, 2),
                "obs": f"{ag_a['kg']:.1f} kg • {ag_a['metodo']} ({ag_a['area_m2']:.2f} m²)",
            }
        )

    # 4. Sistema de Pintura Consolidado (com combinação econômica de latas 18L / 3,6L / 0,9L)
    p_pint = bloco_mat["parametros_pintura"]
    incluir_tetos = bool(p_pint.get("incluir_tetos_pintura", True))
    area_pintura_total = round(area_pintura_paredes + (area_pintura_tetos if incluir_tetos else 0.0), 2)

    insumos_pintura = []
    resumo_pintura = {
        "area_paredes_m2": round(area_pintura_paredes, 2),
        "area_tetos_m2": round(area_pintura_tetos if incluir_tetos else 0.0, 2),
        "area_total_m2": area_pintura_total,
        "litros_prep": 0.0,
        "kg_massa": 0.0,
        "litros_tinta": 0.0,
        "latas_18l_tinta": 0,
        "galoes_36l_tinta": 0,
        "quartos_09l_tinta": 0,
        "embalagens_tinta_str": "0 L",
        "custo_pintura": 0.0,
    }

    if area_pintura_total > 0.05:
        prod_prep = str(p_pint.get("produto_prep") or sugerir_preparador_pintura(p_pint.get("superficie", "Reboco novo")))
        if prod_prep != "Nenhum":
            r_p = max(1.0, float(p_pint.get("prep_rend_m2_l", 10.0)))
            d_p = max(1, int(p_pint.get("prep_demaos", 1)))
            per_p = max(0.0, float(p_pint.get("prep_perda_pct", 10.0)))
            lit_p = (area_pintura_total * d_p * (1.0 + per_p / 100.0)) / r_p
            _, _, _, emb_p_str = _combinar_latas_tinta(lit_p)
            latas_p = int(math.ceil(lit_p / 18.0))
            pu_p = buscar_preco_material(cfg_global, prod_prep, padrao=210.0)
            resumo_pintura["litros_prep"] = round(lit_p, 1)
            insumos_pintura.append(
                {
                    "disciplina": "Pintura",
                    "material": prod_prep,
                    "dimensao_emb": "18 L",
                    "unidade": "lata",
                    "qtd_base": round(lit_p, 1),
                    "qtd_comprar": latas_p,
                    "preco_unit": round(pu_p, 2),
                    "subtotal": round(latas_p * pu_p, 2),
                    "obs": f"{lit_p:.1f} L ({emb_p_str}) • {area_pintura_total:.1f} m² ({d_p} demão, {r_p:.0f} m²/L +{per_p:.0f}%)",
                }
            )

        if bool(p_pint.get("usar_massa", True)):
            c_m = max(0.1, float(p_pint.get("massa_kg_m2", 1.0)))
            per_m = max(0.0, float(p_pint.get("massa_perda_pct", 10.0)))
            kg_m = area_pintura_total * c_m * (1.0 + per_m / 100.0)
            barricas = int(math.ceil(kg_m / 25.0))
            pu_m = buscar_preco_material(cfg_global, "Massa Corrida / Acrílica", padrao=95.0)
            resumo_pintura["kg_massa"] = round(kg_m, 1)
            insumos_pintura.append(
                {
                    "disciplina": "Pintura",
                    "material": "Massa Corrida / Acrílica",
                    "dimensao_emb": "25 kg",
                    "unidade": "barrica",
                    "qtd_base": round(kg_m, 1),
                    "qtd_comprar": barricas,
                    "preco_unit": round(pu_m, 2),
                    "subtotal": round(barricas * pu_m, 2),
                    "obs": f"{kg_m:.1f} kg ({c_m:.2f} kg/m² +{per_m:.0f}%)",
                }
            )

        tinta_nome = str(p_pint.get("tinta_material") or "Tinta Acrílica Premium")
        r_t = max(1.0, float(p_pint.get("tinta_rend_m2_l", 12.0)))
        d_t = max(1, int(p_pint.get("tinta_demaos", 2)))
        per_t = max(0.0, float(p_pint.get("tinta_perda_pct", 10.0)))
        lit_t = (area_pintura_total * d_t * (1.0 + per_t / 100.0)) / r_t
        l18, g36, q09, emb_t_str = _combinar_latas_tinta(lit_t)
        pu_lata18 = buscar_preco_material(cfg_global, tinta_nome, padrao=450.0)
        # Custo proporcional realista para galão 3,6L (~25% lata 18L) e quarto 0,9L (~8% lata 18L)
        custo_tinta_comb = round(l18 * pu_lata18 + g36 * (pu_lata18 * 0.26) + q09 * (pu_lata18 * 0.09), 2)
        qtd_lata_equiv = round(l18 + g36 * 0.2 + q09 * 0.05, 2)
        resumo_pintura["litros_tinta"] = round(lit_t, 1)
        resumo_pintura["latas_18l_tinta"] = l18
        resumo_pintura["galoes_36l_tinta"] = g36
        resumo_pintura["quartos_09l_tinta"] = q09
        resumo_pintura["embalagens_tinta_str"] = emb_t_str
        insumos_pintura.append(
            {
                "disciplina": "Pintura",
                "material": tinta_nome,
                "dimensao_emb": emb_t_str,
                "unidade": "cj",
                "qtd_base": round(lit_t, 1),
                "qtd_comprar": 1,
                "preco_unit": custo_tinta_comb,
                "subtotal": custo_tinta_comb,
                "obs": f"{lit_t:.1f} L → {emb_t_str} ({d_t} demãos • {r_t:.0f} m²/L +{per_t:.0f}% • ref. R$ {pu_lata18:.0f}/18L)",
            }
        )

    resumo_pintura["custo_pintura"] = round(sum(x["subtotal"] for x in insumos_pintura), 2)

    return {
        "detalhes_superficies": detalhes_superficies,
        "resumo_revestimentos": resumo_revestimentos,
        "detalhes_pintura": detalhes_pintura,
        "resumo_pintura": resumo_pintura,
        "insumos_acabamentos": insumos_acabamentos,
        "insumos_pintura": insumos_pintura,
        "custo_acabamentos": round(sum(x["subtotal"] for x in insumos_acabamentos), 2),
        "custo_pintura": resumo_pintura["custo_pintura"],
    }


# ==============================================================================
# ADAPTADOR PARA VISTAS INTERNAS EM motor_vistas_cortes.py (OPCIONAL / LIGÁVEL)
# ==============================================================================

def projetar_paginacao_para_vista_2d(
    dados: dict,
    cfg_global: dict,
    amb_alvo: str | None,
    proj_fn,
    tx_plano: float,
    ty_plano: float,
    nx_plano: float,
    ny_plano: float,
    L_plano: float,
    profundidade: float,
) -> tuple[list[dict], list[dict]]:
    """
    Projeta as juntas reais e contornos das zonas de revestimento das paredes do ambiente
    diretamente no plano de vista 2D (`motor_vistas_cortes.py`), respeitando a profundidade `v`
    para oclusão correta atrás de móveis/bancadas!
    Retorna `(itens_vista_pag, textos_pag)`.
    """
    if not amb_alvo or not dados.get("revestimentos_ambientes"):
        return [], []

    amb = next((a for a in dados.get("ambientes", []) if a["nome"] == amb_alvo), None)
    if not amb:
        return [], []

    cfg_amb = next((c for c in dados["revestimentos_ambientes"] if c.get("ambiente_id") == amb["id"] or c.get("ambiente_nome") == amb_alvo), None)
    if not cfg_amb:
        return [], []

    sup = extrair_superficies_ambiente(dados, cfg_global, amb)
    z_piso = float(sup["z_piso"])
    itens_out = []
    textos_out = []

    for pw in sup["paredes"]:
        w_cfg = cfg_amb.get("paredes", {}).get(pw["id"], {})
        zonas_at = [z for z in w_cfg.get("zonas", []) if z.get("ativo", True)]
        if not zonas_at:
            continue

        # A parede está voltada para a direção de visão do observador? (nx_parede · nx_plano > 0.85)
        if (pw["nx"] * nx_plano + pw["ny"] * ny_plano) < 0.85:
            continue

        u_pa, v_pa = proj_fn(pw["pa"][0], pw["pa"][1])
        u_pb, v_pb = proj_fn(pw["pb"][0], pw["pb"][1])
        v_med = 0.5 * (v_pa + v_pb)
        if v_med < 0.005 or v_med > profundidade + 0.15:
            continue

        L_w = float(pw["comprimento"])
        if L_w < 0.10:
            continue

        def _u_local_para_vista(u_loc: float) -> float:
            frac = u_loc / L_w
            return u_pa + frac * (u_pb - u_pa)

        poly_liq = pw["poly_liquido"]
        ocupado = Polygon()

        for z_cfg in zonas_at:
            ret_z = box(float(z_cfg["u_ini"]), float(z_cfg["z_ini"]), float(z_cfg["u_fim"]), float(z_cfg["z_fim"]))
            poly_z = ret_z.intersection(poly_liq)
            if not ocupado.is_empty:
                poly_z = poly_z.difference(ocupado)
            poly_z = poly_z.buffer(0)
            if poly_z.is_empty or poly_z.area < 0.005:
                continue
            ocupado = poly_z if ocupado.is_empty else unary_union([ocupado, poly_z])

            rev = _obter_revest_por_nome(cfg_global, z_cfg["revestimento"])
            anc_p = (float(pw["porta_u_ref"]), 0.0) if pw.get("porta_u_ref") is not None else None
            ox, oy = resolver_ponto_origem_paginacao(
                poly_z,
                z_cfg.get("origem_modo", "Inferior Esquerdo"),
                z_cfg.get("origem_x", z_cfg["u_ini"]),
                z_cfg.get("origem_y", z_cfg["z_ini"]),
                z_cfg.get("offset_x", 0.0),
                z_cfg.get("offset_y", 0.0),
                ancora_porta=anc_p,
            )
            hatch_z, stats_z, _ = calcular_paginacao_real(
                poly_z,
                rev["largura"],
                rev["altura"],
                origem_x=ox,
                origem_y=oy,
                angulo=float(z_cfg.get("angulo", 0.0)),
                junta_mm=float(z_cfg.get("junta_mm", rev.get("junta_mm", 2.0))),
                amarracao_pct=int(z_cfg.get("amarracao_pct", rev.get("amarracao_pct", 0))),
            )

            # Levemente na frente da parede (v_med - 0.015), mas atrás de móveis/bancadas na frente dela!
            v_pag = max(0.003, v_med - 0.015)

            # Contorno da zona
            for p_z in _iterar_poligonos(poly_z):
                pts_v = [(_u_local_para_vista(pt[0]), z_piso + pt[1]) for pt in p_z.exterior.coords]
                if len(pts_v) >= 2:
                    itens_out.append(
                        {
                            "kind": "linha_movel",
                            "v": v_pag,
                            "seg": {"camada": "paginacao", "pts": pts_v},
                            "chave_oculta": "paginacao",
                        }
                    )

            # Linhas reais da paginação
            for ls in _iterar_linhas(hatch_z):
                pts_v = [(_u_local_para_vista(pt[0]), z_piso + pt[1]) for pt in ls.coords]
                if len(pts_v) >= 2:
                    itens_out.append(
                        {
                            "kind": "linha_movel",
                            "v": v_pag,
                            "seg": {"camada": "paginacao", "pts": pts_v},
                            "chave_oculta": "paginacao",
                        }
                    )

            # Rótulo discreto no centro da zona
            rp = poly_z.representative_point()
            textos_out.append(
                {
                    "camada": "textos",
                    "u": _u_local_para_vista(rp.x),
                    "z": z_piso + rp.y,
                    "texto": f"{z_cfg['nome']}: {rev['nome']} ({stats_z['area_util_m2']:.1f}m²)",
                    "h": 0.06,
                }
            )

    return itens_out, textos_out


# ==============================================================================
# GRÁFICO INTERATIVO PLOTLY (MAPA DE CALOR MULTI-ZONA + PINTURA + ABERTURAS)
# ==============================================================================

def criar_figura_paginacao_plotly(detalhe_sup: dict) -> go.Figure:
    """Renderiza mapa de calor de um piso ou parede (todas as zonas + área de pintura + aberturas + partidas)."""
    fig = go.Figure()

    # 1. Área de Pintura (o que sobrou fora das zonas de revestimento)
    poly_pint = detalhe_sup.get("geom_pintura")
    if poly_pint is not None and not poly_pint.is_empty:
        px, py = [], []
        for p in _iterar_poligonos(poly_pint):
            c = list(p.exterior.coords)
            px.extend([pt[0] for pt in c] + [None])
            py.extend([pt[1] for pt in c] + [None])
        if px:
            fig.add_trace(
                go.Scatter(
                    x=px, y=py, mode="lines", fill="toself",
                    fillcolor="rgba(167, 139, 250, 0.24)",
                    line=dict(color="#a78bfa", width=1.6, dash="dot"),
                    name=f"🎨 Pintura ({detalhe_sup['area_pintura_m2']:.2f} m²)",
                )
            )

    # 2. Mapa de calor consolidado de todas as zonas da superfície
    estilo_cor = {
        "verde": ("rgba(34, 197, 94, 0.45)", "#16a34a", f"🟩 Inteiras ({detalhe_sup['inteiras']})"),
        "vermelho": ("rgba(239, 68, 68, 0.48)", "#dc2626", f"🟥 Recortes >50% / L ({detalhe_sup['recortes_maior_50']})"),
        "amarelo": ("rgba(250, 204, 21, 0.48)", "#ca8a04", f"🟨 Recortes ≤50% Reaprov. ({detalhe_sup['recortes_menor_50']})"),
    }
    zonas_calc = detalhe_sup.get("zonas_calc") or []

    for ch, (fc, lc, nome_leg) in estilo_cor.items():
        xs, ys = [], []
        for zc in zonas_calc:
            for g in (zc.get("geom_polys_cor") or {}).get(ch) or []:
                for p in _iterar_poligonos(g):
                    c = list(p.exterior.coords)
                    xs.extend([pt[0] for pt in c] + [None])
                    ys.extend([pt[1] for pt in c] + [None])
        if xs:
            fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", fill="toself", fillcolor=fc, line=dict(color=lc, width=0.75), name=nome_leg))

    # 3. Juntas + bordas destacadas de cada zona + estrelas de partida
    gx, gy = [], []
    zx_b, zy_b = [], []
    px_o, py_o, pt_o = [], [], []
    for zc in zonas_calc:
        for ls in _iterar_linhas(zc.get("geom_hatch")):
            c = list(ls.coords)
            gx.extend([pt[0] for pt in c] + [None])
            gy.extend([pt[1] for pt in c] + [None])
        for p in _iterar_poligonos(zc.get("geom_poly")):
            c = list(p.exterior.coords)
            zx_b.extend([pt[0] for pt in c] + [None])
            zy_b.extend([pt[1] for pt in c] + [None])
        ox, oy = zc.get("origem_xy", (0.0, 0.0))
        px_o.append(ox)
        py_o.append(oy)
        pt_o.append(f"★ {zc['id']} ({zc['revestimento'][:14]})")

    if gx:
        fig.add_trace(go.Scatter(x=gx, y=gy, mode="lines", line=dict(color="#94a3b8", width=0.95), name="Juntas", hoverinfo="skip"))
    if zx_b and len(zonas_calc) > 1:
        fig.add_trace(go.Scatter(x=zx_b, y=zy_b, mode="lines", line=dict(color="#38bdf8", width=2.2), name="Divisória de Zonas"))

    # 4. Contorno externo da parede ou piso
    poly_cont = detalhe_sup.get("geom_bruto") if detalhe_sup.get("tipo_sup") == "parede" else detalhe_sup.get("geom_poly")
    if poly_cont is not None and not poly_cont.is_empty:
        bx, by = [], []
        for p in _iterar_poligonos(poly_cont):
            c = list(p.exterior.coords)
            bx.extend([pt[0] for pt in c] + [None])
            by.extend([pt[1] for pt in c] + [None])
        if bx:
            fig.add_trace(go.Scatter(x=bx, y=by, mode="lines", line=dict(color="#f8fafc", width=2.4), name="Contorno"))

    # 5. Aberturas descontadas (Portas / Janelas)
    aberturas = detalhe_sup.get("geom_aberturas") or []
    if aberturas:
        ax, ay, tx_a, ty_a, tlbl_a = [], [], [], [], []
        for ab in aberturas:
            u0, u1, z0, z1 = ab["u0"], ab["u1"], ab["z0"], ab["z1"]
            ax.extend([u0, u1, u1, u0, u0, None])
            ay.extend([z0, z0, z1, z1, z0, None])
            tx_a.append(0.5 * (u0 + u1))
            ty_a.append(0.5 * (z0 + z1))
            tlbl_a.append(f"<b>{ab['id']}</b><br>({ab['area']:.2f}m²)")
        fig.add_trace(
            go.Scatter(
                x=ax, y=ay, mode="lines", fill="toself",
                fillcolor="rgba(56, 189, 248, 0.22)",
                line=dict(color="#38bdf8", width=2.2, dash="dash"),
                name="Vãos Descontados",
            )
        )
        fig.add_trace(go.Scatter(x=tx_a, y=ty_a, mode="text", text=tlbl_a, textfont=dict(color="#7dd3fc", size=10), showlegend=False))

    # 6. Pontos de partida de cada zona
    if px_o:
        fig.add_trace(
            go.Scatter(
                x=px_o, y=py_o, mode="markers+text",
                marker=dict(size=12, color="#fde047", symbol="star", line=dict(color="#0f172a", width=1.4)),
                text=pt_o, textposition="top center",
                textfont=dict(color="#fde047", size=9.5),
                name="Partida(s)",
            )
        )

    eh_par = detalhe_sup.get("tipo_sup") == "parede"
    tit = f"{detalhe_sup['ambiente']} — {detalhe_sup['superficie']} ({detalhe_sup['modo']})"
    fig.update_layout(
        title=dict(text=f"<b>{tit}</b>", font=dict(color="#f8fafc", size=13)),
        plot_bgcolor="#1e293b",
        paper_bgcolor="#0f172a",
        font=dict(color="#e2e8f0"),
        xaxis=dict(scaleanchor="y", scaleratio=1, gridcolor="#334155", title="Extensão U (m)" if eh_par else "X (m)"),
        yaxis=dict(gridcolor="#334155", title="Altura Z (m)" if eh_par else "Y (m)"),
        margin=dict(l=15, r=15, t=42, b=15),
        height=450,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, x=0),
    )
    return fig


# ==============================================================================
# EXPORTAÇÃO DXF 1:1 (PLANTA DE PISOS + VISTAS MULTI-ZONA + TABELAS CAD)
# ==============================================================================

def _desenhar_tabela_dxf(msp, x0: float, y0: float, titulo: str, colunas: list[str], linhas: list[list[str]], larguras: list[float]) -> float:
    h_tit, h_cab, h_lin = 0.45, 0.36, 0.30
    ltot = sum(larguras)
    y = y0
    msp.add_lwpolyline([(x0, y), (x0 + ltot, y), (x0 + ltot, y - h_tit), (x0, y - h_tit)], close=True, dxfattribs={"layer": "PAG_TABELA_BORDA"})
    msp.add_text(titulo, dxfattribs={"layer": "PAG_TEXTOS", "height": 0.16}).set_placement((x0 + 0.12, y - 0.30))
    y -= h_tit

    msp.add_lwpolyline([(x0, y), (x0 + ltot, y), (x0 + ltot, y - h_cab), (x0, y - h_cab)], close=True, dxfattribs={"layer": "PAG_TABELA_BORDA"})
    xc = x0
    for wc, col in zip(larguras, colunas):
        msp.add_text(col, dxfattribs={"layer": "PAG_TEXTOS", "height": 0.10}).set_placement((xc + 0.08, y - 0.24))
        xc += wc
    y -= h_cab

    y_topo = y
    for r in linhas:
        xc = x0
        for wc, val in zip(larguras, r):
            msp.add_text(str(val)[:48], dxfattribs={"layer": "PAG_TEXTOS", "height": 0.09}).set_placement((xc + 0.08, y - 0.21))
            xc += wc
        y -= h_lin
        msp.add_line((x0, y), (x0 + ltot, y), dxfattribs={"layer": "PAG_TABELA_LINHA"})

    xc = x0
    for wc in larguras[:-1]:
        xc += wc
        msp.add_line((xc, y_topo + h_cab), (xc, y), dxfattribs={"layer": "PAG_TABELA_LINHA"})
    msp.add_lwpolyline([(x0, y_topo), (x0 + ltot, y_topo), (x0 + ltot, y), (x0, y)], close=True, dxfattribs={"layer": "PAG_TABELA_BORDA"})
    return y - 0.80


def exportar_paginacao_e_orcamento_dxf(
    res_pag: dict,
    res_ifc: dict | None = None,
    ambiente_filtro: str | None = None,
    dados_planta: dict | None = None,
) -> bytes:
    """
    Exporta DXF 1:1 completo contendo:
    1) Planta Geral de Paginação de Pisos (em coordenadas reais quando `ambiente_filtro` é None)
    2) Vistas / Elevações Paginadas por Ambiente (com todas as zonas de revestimento, partidas, vãos e pintura)
    3) Tabelas CAD de Quantitativos de Revestimentos, Pintura e Orçamento Consolidado
    """
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    if "DASHED" not in doc.linetypes:
        try:
            doc.linetypes.add("DASHED", pattern=[0.20, 0.12, -0.08], description="Tracejado")
        except Exception:
            pass
    lt_dash = "DASHED" if "DASHED" in doc.linetypes else "CONTINUOUS"

    for ly, cor, lw, lt in [
        ("PAG_PAREDES_PLANTA", 7, 30, "CONTINUOUS"),
        ("PAG_CONTORNO", 7, 30, "CONTINUOUS"),
        ("PAG_ZONA_BORDA", 4, 22, "CONTINUOUS"),
        ("PAG_JUNTAS", 8, 13, "CONTINUOUS"),
        ("PAG_ABERTURAS", 4, 20, lt_dash),
        ("PAG_PINTURA", 6, 15, lt_dash),
        ("PAG_PARTIDA", 2, 25, "CONTINUOUS"),
        ("PAG_TEXTOS", 2, 18, "CONTINUOUS"),
        ("PAG_TABELA_BORDA", 7, 30, "CONTINUOUS"),
        ("PAG_TABELA_LINHA", 8, 13, "CONTINUOUS"),
    ]:
        if ly not in doc.layers:
            doc.layers.add(ly, color=cor, lineweight=lw, linetype=lt)

    sups = [
        s for s in res_pag.get("detalhes_superficies", [])
        if (not ambiente_filtro) or (s["ambiente"] == ambiente_filtro)
    ]

    y_cur = 0.0

    # 1. Planta Geral de Paginação de Pisos (quando exportando todos os ambientes e dados_planta disponível)
    pisos_sups = [s for s in sups if s.get("tipo_sup") == "piso"]
    if (not ambiente_filtro) and pisos_sups:
        bx0_g = min(s["geom_poly"].bounds[0] for s in pisos_sups if s.get("geom_poly") and not s["geom_poly"].is_empty)
        by0_g = min(s["geom_poly"].bounds[1] for s in pisos_sups if s.get("geom_poly") and not s["geom_poly"].is_empty)
        by1_g = max(s["geom_poly"].bounds[3] for s in pisos_sups if s.get("geom_poly") and not s["geom_poly"].is_empty)
        ox_pl, oy_pl = -bx0_g, -by0_g + 2.0
        msp.add_text("PLANTA GERAL DE PAGINACAO DE PISOS (ESCALA 1:1)", dxfattribs={"layer": "PAG_TEXTOS", "height": 0.26}).set_placement((0.0, (by1_g - by0_g) + 2.5))
        if dados_planta:
            for w in dados_planta.get("paredes", []):
                msp.add_line((w["x1"] + ox_pl, w["y1"] + oy_pl), (w["x2"] + ox_pl, w["y2"] + oy_pl), dxfattribs={"layer": "PAG_PAREDES_PLANTA"})
        for ps in pisos_sups:
            for zc in ps.get("zonas_calc", []):
                for ls in _iterar_linhas(zc.get("geom_hatch")):
                    pts = [(pt[0] + ox_pl, pt[1] + oy_pl) for pt in ls.coords]
                    if len(pts) >= 2:
                        msp.add_lwpolyline(pts, dxfattribs={"layer": "PAG_JUNTAS"})
                ox, oy = zc.get("origem_xy", (0.0, 0.0))
                px_o, py_o = ox + ox_pl, oy + oy_pl
                msp.add_circle((px_o, py_o), radius=0.09, dxfattribs={"layer": "PAG_PARTIDA"})
                msp.add_line((px_o - 0.14, py_o), (px_o + 0.14, py_o), dxfattribs={"layer": "PAG_PARTIDA"})
                msp.add_line((px_o, py_o - 0.14), (px_o, py_o + 0.14), dxfattribs={"layer": "PAG_PARTIDA"})
            rp = ps["geom_poly"].representative_point()
            msp.add_text(f"{ps['ambiente']} ({ps['revestimento']})", dxfattribs={"layer": "PAG_TEXTOS", "height": 0.11}).set_placement((rp.x + ox_pl - 0.4, rp.y + oy_pl))
        y_cur = -1.2

    # 2. Pranchas por Ambiente (Piso isolado + Vistas de todas as paredes)
    por_amb: dict[str, list[dict]] = {}
    for s in sups:
        por_amb.setdefault(s["ambiente"], []).append(s)

    for anome, lista_s in por_amb.items():
        msp.add_text(f"AMBIENTE: {anome.upper()}", dxfattribs={"layer": "PAG_TEXTOS", "height": 0.22}).set_placement((0.0, y_cur + 0.35))
        x_cur = 0.0
        max_h_linha = 3.2

        for s in lista_s:
            poly_ref = s.get("geom_bruto") if s.get("tipo_sup") == "parede" else s.get("geom_poly")
            if poly_ref is None or poly_ref.is_empty:
                continue
            b0, b1, b2, b3 = poly_ref.bounds
            w_s, h_s = max(0.5, b2 - b0), max(0.5, b3 - b1)
            max_h_linha = max(max_h_linha, h_s + 1.5)
            dx_off, dy_off = x_cur - b0, y_cur - h_s - b1

            for p in _iterar_poligonos(poly_ref):
                pts = [(pt[0] + dx_off, pt[1] + dy_off) for pt in p.exterior.coords]
                msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "PAG_CONTORNO"})

            for zc in s.get("zonas_calc", []):
                for p in _iterar_poligonos(zc.get("geom_poly")):
                    pts = [(pt[0] + dx_off, pt[1] + dy_off) for pt in p.exterior.coords]
                    msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "PAG_ZONA_BORDA"})
                for ls in _iterar_linhas(zc.get("geom_hatch")):
                    pts = [(pt[0] + dx_off, pt[1] + dy_off) for pt in ls.coords]
                    if len(pts) >= 2:
                        msp.add_lwpolyline(pts, dxfattribs={"layer": "PAG_JUNTAS"})
                ox, oy = zc.get("origem_xy", (b0, b1))
                px_o, py_o = ox + dx_off, oy + dy_off
                msp.add_circle((px_o, py_o), radius=0.07, dxfattribs={"layer": "PAG_PARTIDA"})
                msp.add_line((px_o - 0.12, py_o), (px_o + 0.12, py_o), dxfattribs={"layer": "PAG_PARTIDA"})
                msp.add_line((px_o, py_o - 0.12), (px_o, py_o + 0.12), dxfattribs={"layer": "PAG_PARTIDA"})

            poly_pint = s.get("geom_pintura")
            if poly_pint is not None and not poly_pint.is_empty:
                for p in _iterar_poligonos(poly_pint):
                    pts = [(pt[0] + dx_off, pt[1] + dy_off) for pt in p.exterior.coords]
                    msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "PAG_PINTURA"})
                    try:
                        ht = msp.add_hatch(dxfattribs={"layer": "PAG_PINTURA"})
                        ht.set_pattern_fill("ANSI31", scale=0.35)
                        ht.paths.add_polyline_path(pts, is_closed=True)
                    except Exception:
                        pass

            for ab in s.get("geom_aberturas") or []:
                u0, u1, z0, z1 = ab["u0"] + dx_off, ab["u1"] + dx_off, ab["z0"] + dy_off, ab["z1"] + dy_off
                msp.add_lwpolyline([(u0, z0), (u1, z0), (u1, z1), (u0, z1)], close=True, dxfattribs={"layer": "PAG_ABERTURAS"})
                msp.add_line((u0, z0), (u1, z1), dxfattribs={"layer": "PAG_ABERTURAS"})
                msp.add_text(f"{ab['id']}", dxfattribs={"layer": "PAG_TEXTOS", "height": 0.10}).set_placement((0.5 * (u0 + u1) - 0.12, 0.5 * (z0 + z1)))

            y_txt = y_cur - h_s - 0.28
            msp.add_text(f"{s['superficie']} ({s['modo']})", dxfattribs={"layer": "PAG_TEXTOS", "height": 0.11}).set_placement((x_cur, y_txt))
            if s["area_revest_m2"] > 0.01:
                info_r = f"Rev: {s['revestimento']} | Area={s['area_revest_m2']:.2f}m2 | {s['pecas_base']}pc ({s['caixas_sup']}cx) | Rej={s['rejunte_kg']:.1f}kg"
                msp.add_text(info_r, dxfattribs={"layer": "PAG_TEXTOS", "height": 0.08}).set_placement((x_cur, y_txt - 0.18))
            if s["area_pintura_m2"] > 0.01:
                msp.add_text(f"Pintura liquida: {s['area_pintura_m2']:.2f} m2", dxfattribs={"layer": "PAG_TEXTOS", "height": 0.08}).set_placement((x_cur, y_txt - 0.34))

            x_cur += w_s + 1.40

        y_cur -= max_h_linha + 0.90

    # 3. Tabelas CAD de Quantitativos & Orçamento
    y_tab = y_cur - 0.40
    if res_pag.get("resumo_revestimentos"):
        linhas_r = [
            [
                r["revestimento"],
                r["dimensoes"],
                f"{r['area_util_m2']:.2f} m2",
                f"{r['inteiras']}/{r['recortes_maior_50']}/{r['recortes_menor_50']}",
                f"{r['caixas_comprar']} cx ({r['m2_comprado']:.2f}m2)",
                f"R$ {r['subtotal']:.2f}",
            ]
            for r in res_pag["resumo_revestimentos"]
        ]
        y_tab = _desenhar_tabela_dxf(
            msp, 0.0, y_tab,
            "QUANTITATIVO DE REVESTIMENTOS PAGINADOS (INTEIRAS / >50% / <=50%)",
            ["REVESTIMENTO", "DIM.", "AREA UTIL", "INT / >50 / <=50", "CAIXAS (+PERDA)", "SUBTOTAL"],
            linhas_r,
            [4.5, 1.8, 1.8, 2.5, 2.8, 2.2],
        )

    todos_itens_orc = []
    if res_ifc and res_ifc.get("insumos_bruta"):
        todos_itens_orc.extend(res_ifc["insumos_bruta"])
    todos_itens_orc.extend(res_pag.get("insumos_acabamentos", []))
    todos_itens_orc.extend(res_pag.get("insumos_pintura", []))

    if todos_itens_orc:
        linhas_t = [
            [
                x["disciplina"],
                x["material"],
                x["dimensao_emb"],
                f"{x['qtd_comprar']} {x['unidade']}",
                f"R$ {x['preco_unit']:.2f}",
                f"R$ {x['subtotal']:.2f}",
            ]
            for x in todos_itens_orc
        ]
        tot_g = sum(float(x["subtotal"]) for x in todos_itens_orc)
        linhas_t.append(["", "", "", "", "TOTAL ESTIMADO:", f"R$ {tot_g:.2f}"])
        _desenhar_tabela_dxf(
            msp, 0.0, y_tab,
            "ORCAMENTO ESTIMADO DE MATERIAIS DE OBRA (BIM IFC4 + PAGINACAO + PINTURA)",
            ["DISCIPLINA", "MATERIAL", "DIMENSAO / EMB.", "QTD. COMPRA", "PRECO UNIT.", "SUBTOTAL"],
            linhas_t,
            [2.6, 5.2, 2.8, 1.9, 1.9, 2.2],
        )

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")
