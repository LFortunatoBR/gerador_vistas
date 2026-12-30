"""
Motor Paramétrico de Gesso Complexo, Sancas, Rasgos, Ilhas, Detalhamento em Corte e Iluminação.
- Totalmente blindado contra NaN / None / geometrias degeneradas (evita travamentos do app).
- Suporta:
  1) Por Paredes do Ambiente (1, 2 em L, 2 opostas, 3 em U ou 4 paredes) com offsets iguais ou
     diferentes por parede e larguras editáveis;
  2) Por Coordenadas Exatas (X, Y) sem precisar colar nas paredes;
  3) Polígono Real do Ambiente (4, 5, 6+ paredes) com offset uniforme ou por aresta;
  4) Traçado Livre por Vértices (X, Y);
- Gera malhas 3D de vértices mínimos, planta 2D do forro, Corte / Detalhamento Técnico do Gesso
  (completo ou ampliação 1:5) com todas as alturas/larguras editáveis e exportação DXF.
"""

import io
import math
import re
import unicodedata
from typing import Any

try:
    import ezdxf
except Exception:
    ezdxf = None

import plotly.graph_objects as go
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union


OPCOES_TIPO_GESSO = [
    "Sanca Invertida / Rasgo Lateral (Luz Indireta)",
    "Nicho Iluminado Lateral (Det. 7 — Berço Fechado + Tubular/LED)",
    "Rasgo Central Duplo c/ Berços Laterais (Det. 9 — 2 Luminárias)",
    "Moldura Suspensa Dupla / Calha em T (Det. 1 — Hall + Pendente)",
    "Recorte / Elevação no Gesso p/ Pendente (Det. 1 — Nicho Elevado)",
    "Chapas Inclinadas em Escamas c/ Plafon (Det. 8 — Recorte)",
    "Sanca Aberta (Luz Indireta)",
    "Sanca Fechada (Rebaixo / Moldura)",
    "Tabica Metálica / Dilatação",
    "Cortineiro Iluminado (Recuo p/ Cortina)",
    "Ilha / Placa Flutuante (LED Perimetral)",
    "Rasgo / Canaleta de Luz Embutida",
]

OPCOES_TIPO_LUMINARIA_GESSO = [
    "Fita LED",
    "Tubular de LED / Fluorescente",
    "Luminária Pendente",
    "Painel Luminoso Embutido (Plafon)",
    "Spot Embutido",
    "Nenhuma",
]

OPCOES_LAJE_GESSO = [
    "Seguir Projeto",
    "Sim (Com Laje Superior)",
    "Não (Sem Laje Superior)",
]

OPCOES_DIRECAO_FITA_LED = [
    "Para Cima (Indireta / Teto)",
    "Para Baixo (Direta / Parede)",
]

OPCOES_MODO_GEOMETRIA_GESSO = [
    "Por Paredes do Ambiente (Offsets Individuais)",
    "Por Coordenadas Exatas (X, Y)",
    "Polígono Real do Ambiente (4+ Paredes)",
    "Traçado Livre (Vértices X, Y)",
]

OPCOES_TEMP_COR_GESSO = [
    "2700K (Extra Quente)",
    "3000K (Branco Quente)",
    "4000K (Branco Neutro)",
    "5000K (Branco Neutro)",
    "6000K (Branco Frio)",
]


# ==============================================================================
# UTILITÁRIOS SEGUROS (BLINDAGEM CONTRA NaN / None / STRINGS COM VÍRGULA)
# ==============================================================================

def _safe_float(val: Any, default: float, vmin: float | None = None, vmax: float | None = None) -> float:
    if val is None:
        out = float(default)
    else:
        try:
            if isinstance(val, str):
                s = val.strip().replace(",", ".")
                out = float(s) if s else float(default)
            else:
                out = float(val)
            if not math.isfinite(out):
                out = float(default)
        except Exception:
            out = float(default)
    if vmin is not None and out < vmin:
        out = float(vmin)
    if vmax is not None and out > vmax:
        out = float(vmax)
    return out


def _safe_int(val: Any, default: int, vmin: int | None = None, vmax: int | None = None) -> int:
    fv = _safe_float(val, float(default))
    iv = int(round(fv))
    if vmin is not None and iv < vmin:
        iv = int(vmin)
    if vmax is not None and iv > vmax:
        iv = int(vmax)
    return iv


def _safe_bool(val: Any, default: bool = False) -> bool:
    if val is None:
        return bool(default)
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        if isinstance(val, float) and not math.isfinite(val):
            return bool(default)
        return bool(val)
    s = str(val).strip().lower()
    if s in ("true", "1", "sim", "yes", "s", "on"):
        return True
    if s in ("false", "0", "nao", "não", "no", "n", "off", "", "nan", "none"):
        return False
    return bool(default)


def _norm_txt(txt: Any) -> str:
    n = unicodedata.normalize("NFKD", str(txt or "")).encode("ASCII", "ignore").decode("ASCII")
    return n.upper().strip()


def _iterar_poligonos_sh(geom):
    if geom is None or geom.is_empty:
        return
    if geom.geom_type == "Polygon":
        if geom.area > 1e-5:
            yield geom
    elif geom.geom_type in ("MultiPolygon", "GeometryCollection"):
        for g in geom.geoms:
            yield from _iterar_poligonos_sh(g)


def _obter_ambiente_por_nome(dados: dict, nome: str) -> dict | None:
    alvo = str(nome or "").strip()
    if not alvo:
        return None
    for a in dados.get("ambientes", []) or []:
        if str(a.get("nome") or "").strip() == alvo:
            return a
    alvo_u = _norm_txt(alvo)
    for a in dados.get("ambientes", []) or []:
        if _norm_txt(a.get("nome", "")) == alvo_u:
            return a
    return None


def _bounds_do_ambiente(dados: dict, ambiente_nome: str) -> tuple[float, float, float, float, list[tuple[float, float]]]:
    amb = _obter_ambiente_por_nome(dados, ambiente_nome)
    if amb:
        poly = amb.get("poligono") or []
        pts = [(float(p[0]), float(p[1])) for p in poly if isinstance(p, (list, tuple)) and len(p) >= 2]
        if len(pts) >= 3:
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            return min(xs), min(ys), max(xs), max(ys), pts
        b = amb.get("bounds")
        if isinstance(b, (list, tuple)) and len(b) == 4:
            x0, y0, x1, y1 = [_safe_float(v, 0.0) for v in b]
            return x0, y0, x1, y1, [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
    bg = dados.get("bounds_gerais") or [0.0, 0.0, 6.0, 4.0]
    x0, y0, x1, y1 = [_safe_float(v, d) for v, d in zip(bg, (0.0, 0.0, 6.0, 4.0))]
    return x0, y0, x1, y1, [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]


def _extrair_arestas_poligono_ambiente(pts_poly: list[tuple[float, float]]) -> list[dict]:
    """Converte o polígono real de um ambiente (4, 5, 6+ paredes) em lista ordenada de arestas com normal interna."""
    if not pts_poly or len(pts_poly) < 3:
        return []
    pts = list(pts_poly)
    if math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) > 1e-4:
        pts.append(pts[0])

    try:
        poly_sh = Polygon(pts)
        if not poly_sh.is_valid:
            poly_sh = poly_sh.buffer(0)
            if poly_sh.geom_type == "MultiPolygon":
                poly_sh = max(poly_sh.geoms, key=lambda g: g.area)
        coords = list(poly_sh.exterior.coords)
    except Exception:
        coords = pts

    area2 = 0.0
    for i in range(len(coords) - 1):
        area2 += coords[i][0] * coords[i + 1][1] - coords[i + 1][0] * coords[i][1]
    if area2 < 0:
        coords = list(reversed(coords))

    arestas = []
    for i in range(len(coords) - 1):
        p1, p2 = coords[i], coords[i + 1]
        dx, dy = p2[0] - p1[0], p2[1] - p1[1]
        L = math.hypot(dx, dy)
        if L < 0.08:
            continue
        ux, uy = dx / L, dy / L
        nx, ny = -uy, ux
        if abs(ny) >= abs(nx):
            orient = "Norte (+Y)" if ny < 0 else "Sul (-Y)"
        else:
            orient = "Leste (+X)" if nx < 0 else "Oeste (-X)"
        arestas.append({
            "idx": len(arestas) + 1,
            "nome": f"Parede {len(arestas) + 1} ({orient})",
            "p1": [round(float(p1[0]), 4), round(float(p1[1]), 4)],
            "p2": [round(float(p2[0]), 4), round(float(p2[1]), 4)],
            "comprimento": round(L, 3),
            "ux": ux,
            "uy": uy,
            "nx": nx,
            "ny": ny,
        })
    return arestas


# ==============================================================================
# NORMALIZAÇÃO DE ILUMINAÇÃO E GESSO COMPLEXO (COMPATÍVEL COM PROJETOS ANTIGOS)
# ==============================================================================

def normalizar_ponto_iluminacao(il: dict, idx: int = 1, *args, **kwargs) -> dict:
    """Garante todos os campos válidos em um ponto de iluminação (zero NaN/None)."""
    if not isinstance(il, dict):
        return {}
    if not isinstance(idx, int):
        idx = _safe_int(kwargs.get("idx", 1), 1, 1)
    il["id"] = str(il.get("id") or f"IL{idx:02d}").strip() or f"IL{idx:02d}"
    il["ativo"] = _safe_bool(il.get("ativo", True), True)
    il["modelo"] = str(il.get("modelo") or "Spot Embutido DICROICA 7W").strip() or "Spot Embutido DICROICA 7W"
    il["ambiente"] = str(il.get("ambiente") or "").strip()
    il["quadro_id"] = str(il.get("quadro_id") or "QDG").strip() or "QDG"
    il["circuito"] = str(il.get("circuito") or "IL01").strip().upper() or "IL01"
    il["cx"] = round(_safe_float(il.get("cx"), 2.0), 4)
    il["cy"] = round(_safe_float(il.get("cy"), 2.0), 4)
    il["altura_z"] = round(_safe_float(il.get("altura_z"), 2.70, 0.20, 30.0), 2)
    il["rotacao_graus"] = round(_safe_float(il.get("rotacao_graus"), 0.0) % 360.0, 1)
    il["linear"] = _safe_bool(il.get("linear", False), False)
    il["comprimento_m"] = round(_safe_float(il.get("comprimento_m"), 1.50, 0.15, 40.0), 2)
    il["qtd_no_ponto"] = _safe_int(il.get("qtd_no_ponto"), 1, 1, 30)
    il["potencia_w"] = round(_safe_float(il.get("potencia_w"), 7.0, 0.0, 5000.0), 1)
    il["fluxo_lm"] = round(_safe_float(il.get("fluxo_lm"), 560.0, 0.0, 200000.0), 0)
    il["temp_cor"] = str(il.get("temp_cor") or "3000K (Branco Quente)").strip()
    il["tensao"] = str(il.get("tensao") or "Bivolt").strip()
    il["obs"] = str(il.get("obs") or "").strip()
    return il


def normalizar_gesso_complexo(gs: dict, dados: dict | None = None, cfg_global: dict | None = None, idx: int = 1, *args, **kwargs) -> dict:
    """
    Normaliza e blinda todos os parâmetros de uma peça de Gesso Complexo (sanca, rasgo,
    cortineiro, tabica ou ilha), garantindo compatibilidade retroativa com projetos salvos.
    """
    if not isinstance(gs, dict):
        return {}
    if isinstance(dados, int):
        idx = dados
        dados = None
    elif dados is not None and not isinstance(dados, dict):
        dados = None
    if cfg_global is not None and not isinstance(cfg_global, dict):
        cfg_global = None
    cfg_g = cfg_global or {}
    z_piso_cfg = _safe_float(cfg_g.get("nivel_piso_base"), 0.0)
    z_laje_cfg = _safe_float(cfg_g.get("nivel_laje_sup"), 2.90, 1.80, 30.0)

    gs["id"] = str(gs.get("id") or f"GS{idx:02d}").strip() or f"GS{idx:02d}"
    gs["ativo"] = _safe_bool(gs.get("ativo", True), True)
    gs["nome"] = str(gs.get("nome") or f"Gesso {gs['id']}").strip() or gs["id"]
    gs["ambiente"] = str(gs.get("ambiente") or "").strip()

    amb = _obter_ambiente_por_nome(dados or {}, gs["ambiente"]) if dados else None
    z_piso_amb = _safe_float(amb.get("nivel_piso") if amb else z_piso_cfg, z_piso_cfg)
    alt_forro_amb = z_piso_amb + _safe_float(amb.get("altura_gesso") if amb else 2.65, 2.65, 1.80, 15.0)
    if alt_forro_amb >= z_laje_cfg - 0.04:
        alt_forro_amb = max(z_piso_amb + 2.00, z_laje_cfg - 0.15)

    tipo_raw = str(gs.get("tipo_gesso") or OPCOES_TIPO_GESSO[0]).strip()
    if tipo_raw not in OPCOES_TIPO_GESSO:
        tu = _norm_txt(tipo_raw)
        if "NICHO ILUM" in tu or "DET. 7" in tu or "BERCO FECH" in tu:
            tipo_raw = OPCOES_TIPO_GESSO[1]
        elif "DUPLO" in tu or "DET. 9" in tu or "BERCOS LAT" in tu:
            tipo_raw = OPCOES_TIPO_GESSO[2]
        elif "SUSPENS" in tu or "CALHA EM T" in tu or "HALL" in tu:
            tipo_raw = OPCOES_TIPO_GESSO[3]
        elif "ELEVAC" in tu or "NICHO ELEV" in tu or "P/ PENDENTE" in tu:
            tipo_raw = OPCOES_TIPO_GESSO[4]
        elif "ESCAM" in tu or "INCLINAD" in tu or "DET. 8" in tu:
            tipo_raw = OPCOES_TIPO_GESSO[5]
        elif "INVERT" in tu or "RASGO LAT" in tu:
            tipo_raw = OPCOES_TIPO_GESSO[0]
        elif "ABERT" in tu:
            tipo_raw = OPCOES_TIPO_GESSO[6]
        elif "FECHAD" in tu or "MOLDUR" in tu:
            tipo_raw = OPCOES_TIPO_GESSO[7]
        elif "TABIC" in tu:
            tipo_raw = OPCOES_TIPO_GESSO[8]
        elif "CORTIN" in tu:
            tipo_raw = OPCOES_TIPO_GESSO[9]
        elif "ILHA" in tu or "FLUTU" in tu:
            tipo_raw = OPCOES_TIPO_GESSO[10]
        elif "RASGO" in tu or "CANALET" in tu:
            tipo_raw = OPCOES_TIPO_GESSO[11]
        else:
            tipo_raw = OPCOES_TIPO_GESSO[0]
    gs["tipo_gesso"] = tipo_raw

    modo_raw = str(gs.get("modo_geometria") or "").strip()
    if modo_raw not in OPCOES_MODO_GEOMETRIA_GESSO:
        if isinstance(gs.get("pontos_poligono"), list) and len(gs.get("pontos_poligono") or []) >= 2:
            modo_raw = OPCOES_MODO_GEOMETRIA_GESSO[3]
        elif gs.get("x_inicio") is not None and gs.get("x_fim") is not None and _safe_bool(gs.get("usar_xy_exato"), False):
            modo_raw = OPCOES_MODO_GEOMETRIA_GESSO[1]
        else:
            modo_raw = OPCOES_MODO_GEOMETRIA_GESSO[0]
    gs["modo_geometria"] = modo_raw

    ax0, ay0, ax1, ay1, _ = _bounds_do_ambiente(dados or {}, gs["ambiente"])
    dx_a = max(0.40, ax1 - ax0)
    dy_a = max(0.40, ay1 - ay0)

    gs["lado_norte"] = _safe_bool(gs.get("lado_norte", True), True)
    gs["lado_sul"] = _safe_bool(gs.get("lado_sul", True), True)
    gs["lado_leste"] = _safe_bool(gs.get("lado_leste", True), True)
    gs["lado_oeste"] = _safe_bool(gs.get("lado_oeste", True), True)

    off_pad = _safe_float(gs.get("offset_geral"), 0.0, 0.0, 5.0)
    gs["offset_norte"] = round(_safe_float(gs.get("offset_norte"), off_pad, 0.0, 8.0), 4)
    gs["offset_sul"] = round(_safe_float(gs.get("offset_sul"), off_pad, 0.0, 8.0), 4)
    gs["offset_leste"] = round(_safe_float(gs.get("offset_leste"), off_pad, 0.0, 8.0), 4)
    gs["offset_oeste"] = round(_safe_float(gs.get("offset_oeste"), off_pad, 0.0, 8.0), 4)

    larg_s_def = 0.03 if "Tabica" in tipo_raw else (0.18 if "Cortineiro" in tipo_raw else (0.12 if "Rasgo / Canaleta" in tipo_raw else 0.25))
    gs["largura_sanca"] = round(_safe_float(gs.get("largura_sanca"), larg_s_def, 0.015, 3.00), 4)
    gs["usar_larguras_individuais"] = _safe_bool(gs.get("usar_larguras_individuais", False), False)
    gs["largura_norte"] = round(_safe_float(gs.get("largura_norte"), gs["largura_sanca"], 0.015, 3.00), 4)
    gs["largura_sul"] = round(_safe_float(gs.get("largura_sul"), gs["largura_sanca"], 0.015, 3.00), 4)
    gs["largura_leste"] = round(_safe_float(gs.get("largura_leste"), gs["largura_sanca"], 0.015, 3.00), 4)
    gs["largura_oeste"] = round(_safe_float(gs.get("largura_oeste"), gs["largura_sanca"], 0.015, 3.00), 4)

    cx_old = _safe_float(gs.get("cx"), 0.5 * (ax0 + ax1))
    cy_old = _safe_float(gs.get("cy"), 0.5 * (ay0 + ay1))
    lx_old = _safe_float(gs.get("largura"), max(0.50, dx_a - 0.40), 0.15, 30.0)
    ly_old = _safe_float(gs.get("comprimento", gs.get("profundidade")), max(0.50, dy_a - 0.40), 0.15, 30.0)
    xi_def = round(cx_old - lx_old * 0.5, 4) if "cx" in gs else round(ax0 + min(0.25, dx_a * 0.15), 4)
    xf_def = round(cx_old + lx_old * 0.5, 4) if "cx" in gs else round(ax1 - min(0.25, dx_a * 0.15), 4)
    yi_def = round(cy_old - ly_old * 0.5, 4) if "cy" in gs else round(ay0 + min(0.25, dy_a * 0.15), 4)
    yf_def = round(cy_old + ly_old * 0.5, 4) if "cy" in gs else round(ay1 - min(0.25, dy_a * 0.15), 4)

    x_ini = round(_safe_float(gs.get("x_inicio"), xi_def), 4)
    x_fim = round(_safe_float(gs.get("x_fim"), xf_def), 4)
    y_ini = round(_safe_float(gs.get("y_inicio"), yi_def), 4)
    y_fim = round(_safe_float(gs.get("y_fim"), yf_def), 4)
    if x_fim < x_ini + 0.05:
        x_fim = round(x_ini + 0.50, 4)
    if y_fim < y_ini + 0.05:
        y_fim = round(y_ini + 0.50, 4)
    gs["x_inicio"] = x_ini
    gs["x_fim"] = x_fim
    gs["y_inicio"] = y_ini
    gs["y_fim"] = y_fim

    if not isinstance(gs.get("arestas_config"), list):
        gs["arestas_config"] = []
    gs["offset_poligono_m"] = round(_safe_float(gs.get("offset_poligono_m"), 0.0, 0.0, 4.0), 4)
    pts_pol_ok = []
    for p in (gs.get("pontos_poligono") or []):
        if isinstance(p, (list, tuple)) and len(p) >= 2:
            px = _safe_float(p[0], 0.0)
            py = _safe_float(p[1], 0.0)
            if not pts_pol_ok or math.hypot(px - pts_pol_ok[-1][0], py - pts_pol_ok[-1][1]) > 1e-4:
                pts_pol_ok.append([round(px, 4), round(py, 4)])
    gs["pontos_poligono"] = pts_pol_ok
    gs["fechado_poligono"] = _safe_bool(gs.get("fechado_poligono", False), False)

    gs["altura_laje"] = round(_safe_float(gs.get("altura_laje"), z_laje_cfg, z_piso_amb + 1.80, 30.0), 3)
    gs["altura_forro_principal"] = round(_safe_float(gs.get("altura_forro_principal"), alt_forro_amb, z_piso_amb + 1.50, gs["altura_laje"] - 0.02), 3)
    gs["espessura_placa"] = round(_safe_float(gs.get("espessura_placa"), 0.015, 0.008, 0.080), 4)

    if "altura_z" in gs and gs.get("altura_z") is not None:
        az = _safe_float(gs.get("altura_z"), gs["altura_forro_principal"] - 0.12, z_piso_amb + 1.20, gs["altura_laje"] - 0.02)
    else:
        reb_ini = _safe_float(gs.get("rebaixo_m"), 0.12, 0.0, 1.50)
        az = max(z_piso_amb + 1.20, gs["altura_forro_principal"] - reb_ini)
    gs["altura_z"] = round(az, 3)
    gs["rebaixo_m"] = round(max(0.0, gs["altura_forro_principal"] - gs["altura_z"]), 3)

    gs["altura_abertura_luz"] = round(_safe_float(gs.get("altura_abertura_luz"), 0.08, 0.01, 0.80), 3)
    gs["altura_testeira"] = round(_safe_float(gs.get("altura_testeira"), 0.05, 0.005, 0.60), 3)
    gs["altura_testeira_dir"] = round(_safe_float(gs.get("altura_testeira_dir"), gs["altura_testeira"], 0.005, 0.60), 3)
    gs["largura_rasgo_luz"] = round(_safe_float(gs.get("largura_rasgo_luz"), 0.12 if "Tabica" not in tipo_raw else 0.03, 0.015, 2.50), 4)
    gs["largura_aba_led"] = round(_safe_float(gs.get("largura_aba_led"), 0.07, 0.015, 0.80), 4)

    # Controle explícito de Laje Superior & Forro Técnico Superior (Passagem de Instalações)
    laje_modo = str(gs.get("tem_laje_sup_modo") or OPCOES_LAJE_GESSO[0]).strip()
    if laje_modo not in OPCOES_LAJE_GESSO:
        laje_modo = OPCOES_LAJE_GESSO[0]
    gs["tem_laje_sup_modo"] = laje_modo

    forro_tec_def = any(k in tipo_raw for k in ("Det. 7", "Det. 9", "Det. 1", "Det. 8", "Suspensa", "Elevação", "Escamas"))
    gs["tem_forro_tecnico"] = _safe_bool(gs.get("tem_forro_tecnico", forro_tec_def), forro_tec_def)
    ft_pad = min(gs["altura_laje"] - 0.08, max(gs["altura_forro_principal"], gs["altura_z"]) + gs["altura_testeira"] + gs["altura_abertura_luz"] + gs["espessura_placa"])
    if ft_pad <= max(gs["altura_forro_principal"], gs["altura_z"]) + 0.03:
        ft_pad = max(gs["altura_forro_principal"], gs["altura_z"]) + 0.18
    gs["altura_forro_tecnico"] = round(_safe_float(gs.get("altura_forro_tecnico"), ft_pad, gs["altura_z"] + 0.04, 30.0), 3)

    # Parâmetros específicos dos perfis CAD (Det. 7, Det. 9, Det. 1 Moldura Dupla, Det. 1 Elevação, Det. 8 Escamas)
    gs["fechar_nicho_interno"] = _safe_bool(gs.get("fechar_nicho_interno", "Det. 7" in tipo_raw), "Det. 7" in tipo_raw)
    gs["largura_nicho_led"] = round(_safe_float(gs.get("largura_nicho_led"), 0.11, 0.03, 1.00), 4)
    gs["largura_berco_esq"] = round(_safe_float(gs.get("largura_berco_esq"), 0.10, 0.02, 1.00), 4)
    gs["largura_berco_dir"] = round(_safe_float(gs.get("largura_berco_dir"), 0.14, 0.02, 1.00), 4)
    gs["qtd_molduras"] = _safe_int(gs.get("qtd_molduras"), 2, 1, 6)
    gs["vao_entre_molduras"] = round(_safe_float(gs.get("vao_entre_molduras"), 0.60, 0.05, 3.00), 4)
    gs["tem_haste_central"] = _safe_bool(gs.get("tem_haste_central", True), True)
    gs["rebaixo_lateral_ativo"] = _safe_bool(gs.get("rebaixo_lateral_ativo", True), True)
    gs["desnivel_rebaixo_lateral"] = round(_safe_float(gs.get("desnivel_rebaixo_lateral"), 0.05, 0.0, 0.60), 3)
    gs["vao_moldura_rebaixo"] = round(_safe_float(gs.get("vao_moldura_rebaixo"), 0.20, 0.04, 2.00), 4)
    gs["altura_elevacao_m"] = round(_safe_float(gs.get("altura_elevacao_m"), 0.05, 0.01, 0.60), 3)
    gs["qtd_escamas"] = _safe_int(gs.get("qtd_escamas"), 3, 2, 8)
    gs["largura_escama"] = round(_safe_float(gs.get("largura_escama"), 0.50, 0.15, 2.00), 4)
    gs["altura_recorte_escamas"] = round(_safe_float(gs.get("altura_recorte_escamas"), 0.20, 0.06, 0.80), 3)
    gs["degrau_base_escama"] = round(_safe_float(gs.get("degrau_base_escama"), 0.07, 0.01, 0.40), 3)
    gs["escama_plafon_idx"] = _safe_int(gs.get("escama_plafon_idx"), 2, 0, gs["qtd_escamas"])
    gs["largura_plafon_cm"] = round(_safe_float(gs.get("largura_plafon_cm"), 28.0, 6.0, 120.0), 1)

    # Luminária interna no detalhe — TOTALMENTE AJUSTÁVEL EM POSIÇÃO (ΔX, ΔZ), TIPO E TAMANHO!
    if "Det. 7" in tipo_raw or "Det. 9" in tipo_raw:
        tl_def = "Tubular de LED / Fluorescente"
    elif "Elevação" in tipo_raw:
        tl_def = "Luminária Pendente"
    elif "Escamas" in tipo_raw:
        tl_def = "Painel Luminoso Embutido (Plafon)"
    else:
        tl_def = "Fita LED"
    tl_cur = str(gs.get("tipo_luminaria_interna") or tl_def).strip()
    if tl_cur not in OPCOES_TIPO_LUMINARIA_GESSO:
        tl_cur = tl_def
    gs["tipo_luminaria_interna"] = tl_cur
    gs["desloc_lum_x_cm"] = round(_safe_float(gs.get("desloc_lum_x_cm"), 0.0, -60.0, 60.0), 1)
    gs["pos_lum_z_cm"] = round(_safe_float(gs.get("pos_lum_z_cm"), 3.0, 0.0, 60.0), 1)
    gs["desloc_lum2_x_cm"] = round(_safe_float(gs.get("desloc_lum2_x_cm"), 0.0, -60.0, 60.0), 1)
    gs["pos_lum2_z_cm"] = round(_safe_float(gs.get("pos_lum2_z_cm"), gs["pos_lum_z_cm"], 0.0, 60.0), 1)
    gs["diam_lum_cm"] = round(_safe_float(gs.get("diam_lum_cm"), 3.2 if "Tubular" in tl_cur else 2.2, 0.8, 60.0), 1)
    dir_led_def = OPCOES_DIRECAO_FITA_LED[0]
    dir_led_cur = str(gs.get("direcao_fita_led") or dir_led_def).strip()
    if dir_led_cur not in OPCOES_DIRECAO_FITA_LED:
        dir_led_cur = OPCOES_DIRECAO_FITA_LED[1] if "BAIXO" in _norm_txt(dir_led_cur) else OPCOES_DIRECAO_FITA_LED[0]
    gs["direcao_fita_led"] = dir_led_cur
    gs["tem_pendente_central"] = _safe_bool(gs.get("tem_pendente_central", "Elevação" in tipo_raw), "Elevação" in tipo_raw)
    gs["altura_cabo_pendente_m"] = round(_safe_float(gs.get("altura_cabo_pendente_m"), 0.40, 0.05, 3.00), 2)
    gs["diam_pendente_m"] = round(_safe_float(gs.get("diam_pendente_m"), 0.28, 0.06, 1.20), 2)
    gs["desloc_pendente_x_cm"] = round(_safe_float(gs.get("desloc_pendente_x_cm"), 0.0, -80.0, 80.0), 1)

    # Peças e luminárias extras livres no detalhe (Modo CAD Avançado)
    if not isinstance(gs.get("chapas_extras_corte"), list):
        gs["chapas_extras_corte"] = []
    if not isinstance(gs.get("luminarias_extras_corte"), list):
        gs["luminarias_extras_corte"] = []

    led_def = any(k in tipo_raw for k in ("Luz Indireta", "Iluminado", "LED", "Canaleta", "Det. 7", "Det. 9", "Det. 1", "Det. 8", "Suspensa"))
    gs["tem_led_indireto"] = _safe_bool(gs.get("tem_led_indireto", led_def), led_def) and (tl_cur != "Nenhuma")
    gs["potencia_led_w_m"] = round(_safe_float(gs.get("potencia_led_w_m"), 12.0, 1.0, 60.0), 1)
    gs["temp_cor_led"] = str(gs.get("temp_cor_led") or "3000K (Branco Quente)").strip()
    gs["quadro_id"] = str(gs.get("quadro_id") or "QDG").strip() or "QDG"
    gs["circuito"] = str(gs.get("circuito") or "IL01").strip().upper() or "IL01"
    gs["obs"] = str(gs.get("obs") or "").strip()

    geom2d = obter_geometria_2d_gesso(gs, dados or {})
    b2 = geom2d["bounds"]
    gs["cx"] = round(0.5 * (b2[0] + b2[2]), 4)
    gs["cy"] = round(0.5 * (b2[1] + b2[3]), 4)
    gs["largura"] = round(max(0.05, b2[2] - b2[0]), 4)
    gs["comprimento"] = round(max(0.05, b2[3] - b2[1]), 4)
    gs["profundidade"] = gs["comprimento"]
    gs["comprimento_m"] = round(max(0.10, geom2d["comprimento_led_m"]), 2)
    return gs


# ==============================================================================
# MOTOR GEOMÉTRICO 2D DO GESSO COMPLEXO (L, U, 4 PAREDES, 4+ PAREDES, EIXOS X/Y)
# ==============================================================================

def _faixa_retangular_valida(x0: float, y0: float, x1: float, y1: float):
    xa, xb = min(x0, x1), max(x0, x1)
    ya, yb = min(y0, y1), max(y0, y1)
    if (xb - xa) < 0.01 or (yb - ya) < 0.01:
        return None
    return box(xa, ya, xb, yb)


def _faixa_ao_longo_aresta(p1: tuple[float, float], p2: tuple[float, float], nx: float, ny: float, off: float, larg: float):
    x1a, y1a = p1[0] + nx * off, p1[1] + ny * off
    x2a, y2a = p2[0] + nx * off, p2[1] + ny * off
    x2b, y2b = p2[0] + nx * (off + larg), p2[1] + ny * (off + larg)
    x1b, y1b = p1[0] + nx * (off + larg), p1[1] + ny * (off + larg)
    try:
        poly = Polygon([(x1a, y1a), (x2a, y2a), (x2b, y2b), (x1b, y1b)])
        if not poly.is_valid:
            poly = poly.buffer(0)
        return poly if (not poly.is_empty and poly.area > 1e-4) else None
    except Exception:
        return None


def obter_geometria_2d_gesso(gs: dict, dados: dict | None = None) -> dict:
    """Calcula a geometria 2D exata da peça de gesso complexo, rasgos e segmentos LED."""
    dados_r = dados or {}
    tipo = str(gs.get("tipo_gesso") or OPCOES_TIPO_GESSO[0])
    modo = str(gs.get("modo_geometria") or OPCOES_MODO_GEOMETRIA_GESSO[0])
    eh_ilha = ("Ilha" in tipo) or ("Flutuante" in tipo)
    eh_rasgo_puro = ("Invertida" in tipo) or ("Cortineiro" in tipo) or ("Tabica" in tipo) or ("Canaleta" in tipo)

    ax0, ay0, ax1, ay1, pts_amb = _bounds_do_ambiente(dados_r, gs.get("ambiente", ""))
    poly_amb = None
    try:
        if len(pts_amb) >= 3:
            poly_amb = Polygon(pts_amb)
            if not poly_amb.is_valid:
                poly_amb = poly_amb.buffer(0)
    except Exception:
        poly_amb = None

    larg_g = _safe_float(gs.get("largura_sanca"), 0.25, 0.015, 3.0)
    larg_rasgo = _safe_float(gs.get("largura_rasgo_luz"), 0.12, 0.015, 1.5)
    usar_li = _safe_bool(gs.get("usar_larguras_individuais"), False)
    w_n = _safe_float(gs.get("largura_norte"), larg_g, 0.015, 3.0) if usar_li else larg_g
    w_s = _safe_float(gs.get("largura_sul"), larg_g, 0.015, 3.0) if usar_li else larg_g
    w_l = _safe_float(gs.get("largura_leste"), larg_g, 0.015, 3.0) if usar_li else larg_g
    w_o = _safe_float(gs.get("largura_oeste"), larg_g, 0.015, 3.0) if usar_li else larg_g

    sh_gesso = []
    sh_rasgo = []
    led_segs: list[tuple[tuple[float, float], tuple[float, float]]] = []
    quadro_ref = [ax0, ay0, ax1, ay1]

    if modo in (OPCOES_MODO_GEOMETRIA_GESSO[0], OPCOES_MODO_GEOMETRIA_GESSO[1]):
        if modo == OPCOES_MODO_GEOMETRIA_GESSO[1]:
            rx0 = _safe_float(gs.get("x_inicio"), ax0 + 0.20)
            rx1 = _safe_float(gs.get("x_fim"), ax1 - 0.20)
            ry0 = _safe_float(gs.get("y_inicio"), ay0 + 0.20)
            ry1 = _safe_float(gs.get("y_fim"), ay1 - 0.20)
            if rx1 < rx0 + 0.05:
                rx1 = rx0 + 0.40
            if ry1 < ry0 + 0.05:
                ry1 = ry0 + 0.40
        else:
            off_n = _safe_float(gs.get("offset_norte"), 0.0, 0.0, 8.0)
            off_s = _safe_float(gs.get("offset_sul"), 0.0, 0.0, 8.0)
            off_l = _safe_float(gs.get("offset_leste"), 0.0, 0.0, 8.0)
            off_o = _safe_float(gs.get("offset_oeste"), 0.0, 0.0, 8.0)
            rx0 = ax0 + off_o
            rx1 = ax1 - off_l
            ry0 = ay0 + off_s
            ry1 = ay1 - off_n
            if rx1 <= rx0 + 0.06:
                xm = 0.5 * (ax0 + ax1)
                rx0, rx1 = xm - 0.15, xm + 0.15
            if ry1 <= ry0 + 0.06:
                ym = 0.5 * (ay0 + ay1)
                ry0, ry1 = ym - 0.15, ym + 0.15

        quadro_ref = [round(rx0, 4), round(ry0, 4), round(rx1, 4), round(ry1, 4)]

        if eh_ilha:
            b_ilha = _faixa_retangular_valida(rx0, ry0, rx1, ry1)
            if b_ilha is not None:
                sh_gesso.append(b_ilha)
                ins = min(0.04, 0.15 * min(rx1 - rx0, ry1 - ry0))
                led_segs.extend([
                    ((rx0 + ins, ry0 + ins), (rx1 - ins, ry0 + ins)),
                    ((rx1 - ins, ry0 + ins), (rx1 - ins, ry1 - ins)),
                    ((rx1 - ins, ry1 - ins), (rx0 + ins, ry1 - ins)),
                    ((rx0 + ins, ry1 - ins), (rx0 + ins, ry0 + ins)),
                ])
        else:
            ln = _safe_bool(gs.get("lado_norte", True), True)
            ls = _safe_bool(gs.get("lado_sul", True), True)
            ll = _safe_bool(gs.get("lado_leste", True), True)
            lo = _safe_bool(gs.get("lado_oeste", True), True)
            if not any((ln, ls, ll, lo)):
                ln = True

            w_eff_n = min(w_n, max(0.02, (ry1 - ry0) * 0.48))
            w_eff_s = min(w_s, max(0.02, (ry1 - ry0) * 0.48))
            w_eff_l = min(w_l, max(0.02, (rx1 - rx0) * 0.48))
            w_eff_o = min(w_o, max(0.02, (rx1 - rx0) * 0.48))

            rn_eff = min(larg_rasgo, w_eff_n)
            rs_eff = min(larg_rasgo, w_eff_s)
            rl_eff = min(larg_rasgo, w_eff_l)
            ro_eff = min(larg_rasgo, w_eff_o)

            if ln:
                f = _faixa_retangular_valida(rx0, ry1 - w_eff_n, rx1, ry1)
                if f:
                    sh_gesso.append(f)
                if eh_rasgo_puro:
                    fr = _faixa_retangular_valida(rx0, ry1 - rn_eff, rx1, ry1)
                    if fr:
                        sh_rasgo.append(fr)
                    y_led = ry1 - rn_eff * 0.5
                    x_a = rx0 + (ro_eff * 0.5 if lo else 0.0)
                    x_b = rx1 - (rl_eff * 0.5 if ll else 0.0)
                    led_segs.append(((x_a, y_led), (x_b, y_led)))
                else:
                    y_led = ry1 - w_eff_n + 0.03
                    x_a = rx0 + (w_eff_o - 0.03 if lo else 0.0)
                    x_b = rx1 - (w_eff_l - 0.03 if ll else 0.0)
                    led_segs.append(((x_a, y_led), (x_b, y_led)))

            if ls:
                f = _faixa_retangular_valida(rx0, ry0, rx1, ry0 + w_eff_s)
                if f:
                    sh_gesso.append(f)
                if eh_rasgo_puro:
                    fr = _faixa_retangular_valida(rx0, ry0, rx1, ry0 + rs_eff)
                    if fr:
                        sh_rasgo.append(fr)
                    y_led = ry0 + rs_eff * 0.5
                    x_a = rx0 + (ro_eff * 0.5 if lo else 0.0)
                    x_b = rx1 - (rl_eff * 0.5 if ll else 0.0)
                    led_segs.append(((x_a, y_led), (x_b, y_led)))
                else:
                    y_led = ry0 + w_eff_s - 0.03
                    x_a = rx0 + (w_eff_o - 0.03 if lo else 0.0)
                    x_b = rx1 - (w_eff_l - 0.03 if ll else 0.0)
                    led_segs.append(((x_a, y_led), (x_b, y_led)))

            if ll:
                f = _faixa_retangular_valida(rx1 - w_eff_l, ry0, rx1, ry1)
                if f:
                    sh_gesso.append(f)
                if eh_rasgo_puro:
                    fr = _faixa_retangular_valida(rx1 - rl_eff, ry0, rx1, ry1)
                    if fr:
                        sh_rasgo.append(fr)
                    x_led = rx1 - rl_eff * 0.5
                    y_a = ry0 + (rs_eff * 0.5 if ls else 0.0)
                    y_b = ry1 - (rn_eff * 0.5 if ln else 0.0)
                    led_segs.append(((x_led, y_a), (x_led, y_b)))
                else:
                    x_led = rx1 - w_eff_l + 0.03
                    y_a = ry0 + (w_eff_s - 0.03 if ls else 0.0)
                    y_b = ry1 - (w_eff_n - 0.03 if ln else 0.0)
                    led_segs.append(((x_led, y_a), (x_led, y_b)))

            if lo:
                f = _faixa_retangular_valida(rx0, ry0, rx0 + w_eff_o, ry1)
                if f:
                    sh_gesso.append(f)
                if eh_rasgo_puro:
                    fr = _faixa_retangular_valida(rx0, ry0, rx0 + ro_eff, ry1)
                    if fr:
                        sh_rasgo.append(fr)
                    x_led = rx0 + ro_eff * 0.5
                    y_a = ry0 + (rs_eff * 0.5 if ls else 0.0)
                    y_b = ry1 - (rn_eff * 0.5 if ln else 0.0)
                    led_segs.append(((x_led, y_a), (x_led, y_b)))
                else:
                    x_led = rx0 + w_eff_o - 0.03
                    y_a = ry0 + (w_eff_s - 0.03 if ls else 0.0)
                    y_b = ry1 - (w_eff_n - 0.03 if ln else 0.0)
                    led_segs.append(((x_led, y_a), (x_led, y_b)))

    elif modo == OPCOES_MODO_GEOMETRIA_GESSO[2]:
        arestas_amb = _extrair_arestas_poligono_ambiente(pts_amb)
        cfg_arestas = gs.get("arestas_config") or []
        off_poly = _safe_float(gs.get("offset_poligono_m"), 0.0, 0.0, 4.0)

        if eh_ilha and poly_amb is not None:
            ins_g = max(0.05, off_poly if off_poly > 0.02 else 0.30)
            try:
                p_in = poly_amb.buffer(-ins_g, join_style=2)
                for pg in _iterar_poligonos_sh(p_in):
                    sh_gesso.append(pg)
                    cs = list(pg.exterior.coords)
                    for k in range(len(cs) - 1):
                        led_segs.append(((cs[k][0], cs[k][1]), (cs[k + 1][0], cs[k + 1][1])))
            except Exception:
                pass
        elif arestas_amb:
            for idx_a, ar in enumerate(arestas_amb):
                cf = cfg_arestas[idx_a] if (idx_a < len(cfg_arestas) and isinstance(cfg_arestas[idx_a], dict)) else {}
                ativo_a = _safe_bool(cf.get("ativo", True), True)
                if not ativo_a:
                    continue
                off_a = _safe_float(cf.get("offset_m"), off_poly, 0.0, 5.0)
                larg_a = _safe_float(cf.get("largura_m"), larg_g, 0.015, 3.0)
                faixa = _faixa_ao_longo_aresta(ar["p1"], ar["p2"], ar["nx"], ar["ny"], off_a, larg_a)
                if faixa is not None:
                    if poly_amb is not None:
                        try:
                            faixa = faixa.intersection(poly_amb.buffer(0.005))
                        except Exception:
                            pass
                    for pg in _iterar_poligonos_sh(faixa):
                        sh_gesso.append(pg)
                if eh_rasgo_puro:
                    fr = _faixa_ao_longo_aresta(ar["p1"], ar["p2"], ar["nx"], ar["ny"], off_a, min(larg_rasgo, larg_a))
                    if fr is not None:
                        for pg in _iterar_poligonos_sh(fr):
                            sh_rasgo.append(pg)
                    d_led = off_a + min(larg_rasgo, larg_a) * 0.5
                else:
                    d_led = off_a + max(0.02, larg_a - 0.03)
                lp1 = (ar["p1"][0] + ar["nx"] * d_led, ar["p1"][1] + ar["ny"] * d_led)
                lp2 = (ar["p2"][0] + ar["nx"] * d_led, ar["p2"][1] + ar["ny"] * d_led)
                led_segs.append((lp1, lp2))

    else:
        pts_l = gs.get("pontos_poligono") or []
        fech_l = _safe_bool(gs.get("fechado_poligono"), False)
        if len(pts_l) < 2:
            pts_l = [
                [round(ax0 + 0.15, 4), round(ay1 - 0.15, 4)],
                [round(ax1 - 0.15, 4), round(ay1 - 0.15, 4)],
                [round(ax1 - 0.15, 4), round(ay0 + 0.15, 4)],
            ]
        if eh_ilha and len(pts_l) >= 3:
            try:
                pg = Polygon(pts_l)
                if not pg.is_valid:
                    pg = pg.buffer(0)
                for p_ok in _iterar_poligonos_sh(pg):
                    sh_gesso.append(p_ok)
                for k in range(len(pts_l)):
                    a, b = pts_l[k], pts_l[(k + 1) % len(pts_l)]
                    led_segs.append(((float(a[0]), float(a[1])), (float(b[0]), float(b[1]))))
            except Exception:
                pass
        else:
            seq_pts = [(float(p[0]), float(p[1])) for p in pts_l]
            if fech_l and len(seq_pts) >= 3:
                seq_pts.append(seq_pts[0])
            for k in range(len(seq_pts) - 1):
                if math.hypot(seq_pts[k + 1][0] - seq_pts[k][0], seq_pts[k + 1][1] - seq_pts[k][1]) > 1e-3:
                    led_segs.append((seq_pts[k], seq_pts[k + 1]))
            try:
                ls_geom = LineString(seq_pts)
                buf_g = ls_geom.buffer(larg_g * 0.5, cap_style=2, join_style=2)
                for pg in _iterar_poligonos_sh(buf_g):
                    sh_gesso.append(pg)
                if eh_rasgo_puro:
                    buf_r = ls_geom.buffer(min(larg_rasgo, larg_g) * 0.5, cap_style=2, join_style=2)
                    for pg in _iterar_poligonos_sh(buf_r):
                        sh_rasgo.append(pg)
            except Exception:
                pass

    poligonos_gesso = []
    poligonos_rasgo = []
    area_tot = 0.0
    if sh_gesso:
        try:
            uniao = unary_union(sh_gesso)
            for pg in _iterar_poligonos_sh(uniao):
                poligonos_gesso.append([(round(float(x), 4), round(float(y), 4)) for x, y in pg.exterior.coords])
                area_tot += float(pg.area)
        except Exception:
            for pg in sh_gesso:
                poligonos_gesso.append([(round(float(x), 4), round(float(y), 4)) for x, y in pg.exterior.coords])
                area_tot += float(pg.area)

    if sh_rasgo:
        try:
            uniao_r = unary_union(sh_rasgo)
            for pg in _iterar_poligonos_sh(uniao_r):
                poligonos_rasgo.append([(round(float(x), 4), round(float(y), 4)) for x, y in pg.exterior.coords])
        except Exception:
            for pg in sh_rasgo:
                poligonos_rasgo.append([(round(float(x), 4), round(float(y), 4)) for x, y in pg.exterior.coords])

    led_clean = []
    comp_led = 0.0
    for p1, p2 in led_segs:
        L = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        if L > 0.02:
            led_clean.append(((round(float(p1[0]), 4), round(float(p1[1]), 4)), (round(float(p2[0]), 4), round(float(p2[1]), 4))))
            comp_led += L

    all_x, all_y = [], []
    for pl in poligonos_gesso:
        for px, py in pl:
            all_x.append(px)
            all_y.append(py)
    if all_x and all_y:
        bounds_out = [round(min(all_x), 4), round(min(all_y), 4), round(max(all_x), 4), round(max(all_y), 4)]
    else:
        bounds_out = [round(ax0, 4), round(ay0, 4), round(ax1, 4), round(ay1, 4)]

    return {
        "poligonos_gesso": poligonos_gesso,
        "poligonos_rasgo": poligonos_rasgo,
        "led_segmentos": led_clean,
        "comprimento_led_m": round(comp_led, 3),
        "area_gesso_m2": round(area_tot, 3),
        "bounds": bounds_out,
        "quadro_ref": quadro_ref,
        "amb_bounds": [round(ax0, 4), round(ay0, 4), round(ax1, 4), round(ay1, 4)],
        "amb_poly": pts_amb,
    }



# ==============================================================================
# LINHAS TÉCNICAS DE PLANTA BAIXA / RCP FIÉIS AO DETALHAMENTO CONSTRUTIVO DO GESSO
# (Linha cheia forte = corte/mudança de altura visível | Linhas tracejadas finas = projeções ocultas)
# ==============================================================================

def _ret_arestas(x0: float, y0: float, x1: float, y1: float) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    if x1 <= x0 + 0.005 or y1 <= y0 + 0.005:
        return []
    a, b, c, d = (round(x0, 4), round(y0, 4)), (round(x1, 4), round(y0, 4)), (round(x1, 4), round(y1, 4)), (round(x0, 4), round(y1, 4))
    return [(a, b), (b, c), (c, d), (d, a)]


def _poly_para_arestas(geom) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    out = []
    for pg in _iterar_poligonos_sh(geom):
        try:
            pg = pg.simplify(1e-4, preserve_topology=True)
        except Exception:
            pass
        coords = list(pg.exterior.coords)
        for k in range(len(coords) - 1):
            p1, p2 = coords[k], coords[k + 1]
            if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) > 0.005:
                out.append(((round(float(p1[0]), 4), round(float(p1[1]), 4)), (round(float(p2[0]), 4), round(float(p2[1]), 4))))
        for intr in pg.interiors:
            ci = list(intr.coords)
            for k in range(len(ci) - 1):
                p1, p2 = ci[k], ci[k + 1]
                if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) > 0.005:
                    out.append(((round(float(p1[0]), 4), round(float(p1[1]), 4)), (round(float(p2[0]), 4), round(float(p2[1]), 4))))
    return out


def _dedup_segmentos_2d(segs: list[tuple[tuple[float, float], tuple[float, float]]]) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    vistos = set()
    out = []
    for p1, p2 in segs:
        if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) < 0.005:
            continue
        k1 = (round(p1[0], 3), round(p1[1], 3))
        k2 = (round(p2[0], 3), round(p2[1], 3))
        chave = (k1, k2) if k1 <= k2 else (k2, k1)
        if chave not in vistos:
            vistos.add(chave)
            out.append(((round(p1[0], 4), round(p1[1], 4)), (round(p2[0], 4), round(p2[1], 4))))
    return out


def _segmentos_paralelos_retangulo_lados(
    rx0: float, ry0: float, rx1: float, ry1: float,
    ln: bool, ls: bool, ll: bool, lo: bool,
    dist_m: float,
    eh_ilha: bool = False,
) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """
    Gera segmentos contínuos com cantos em esquadria (miter perfeitamente unido em L, U ou 4 lados)
    a uma distância `dist_m` para dentro do retângulo `(rx0, ry0, rx1, ry1)`.
    """
    d = max(0.0, float(dist_m))
    if eh_ilha:
        x0, x1 = rx0 + d, rx1 - d
        y0, y1 = ry0 + d, ry1 - d
        if x1 <= x0 + 0.02 or y1 <= y0 + 0.02:
            return []
        return _ret_arestas(x0, y0, x1, y1)

    segs = []
    xa = rx0 + (d if lo else 0.0)
    xb = rx1 - (d if ll else 0.0)
    ya = ry0 + (d if ls else 0.0)
    yb = ry1 - (d if ln else 0.0)

    if ln and yb > ry0 + 0.008 and xb > xa + 0.008:
        segs.append(((round(xa, 4), round(yb, 4)), (round(xb, 4), round(yb, 4))))
    if ls and ya < ry1 - 0.008 and xb > xa + 0.008:
        segs.append(((round(xa, 4), round(ya, 4)), (round(xb, 4), round(ya, 4))))
    if ll and xb > rx0 + 0.008 and yb > ya + 0.008:
        segs.append(((round(xb, 4), round(ya, 4)), (round(xb, 4), round(yb, 4))))
    if lo and xa < rx1 - 0.008 and yb > ya + 0.008:
        segs.append(((round(xa, 4), round(ya, 4)), (round(xa, 4), round(yb, 4))))
    return segs


def _perfil_offsets_planta_gesso(gs: dict) -> tuple[list[float], list[float]]:
    """Compatibilidade: retorna `(offsets_visiveis_m, offsets_ocultos_m)` para a peça."""
    tipo = str(gs.get("tipo_gesso") or OPCOES_TIPO_GESSO[0])
    esp = _safe_float(gs.get("espessura_placa"), 0.015, 0.008, 0.08)
    larg_s = _safe_float(gs.get("largura_sanca"), 0.25, 0.015, 3.0)
    larg_r = _safe_float(gs.get("largura_rasgo_luz"), 0.12, 0.015, 2.5)
    aba_led = _safe_float(gs.get("largura_aba_led"), 0.07, 0.015, 0.8)
    larg_n = _safe_float(gs.get("largura_nicho_led"), 0.11, 0.03, 1.0)
    fechar_n = _safe_bool(gs.get("fechar_nicho_interno", "Det. 7" in tipo), "Det. 7" in tipo)

    if "Det. 7" in tipo or ("Invertida" in tipo and fechar_n):
        return [larg_r], [larg_r + esp, larg_r + esp + larg_n, larg_r + esp + larg_n + esp]
    if "Det. 9" in tipo or "Berços Laterais" in tipo:
        b_e = _safe_float(gs.get("largura_berco_esq"), 0.10, 0.02, 1.0)
        b_d = _safe_float(gs.get("largura_berco_dir"), 0.14, 0.02, 1.0)
        d_r0 = b_e + esp
        d_r1 = d_r0 + esp + larg_r
        d_b1 = d_r1 + esp + b_d
        return [d_r0 + esp, d_r1], [0.0, d_r0, d_r1 + esp, d_b1, d_b1 + esp]
    if "Det. 1 — Hall" in tipo or "Moldura Suspensa" in tipo:
        qtd_m = _safe_int(gs.get("qtd_molduras"), 2, 1, 6)
        w_m = max(0.12, larg_s)
        vao_m = _safe_float(gs.get("vao_entre_molduras"), 0.30, 0.05, 3.0)
        vis, ocu = [], []
        for im in range(qtd_m):
            x0, x1 = im * (w_m + vao_m), im * (w_m + vao_m) + w_m
            vis.extend([x0, x1]); ocu.extend([x0 + esp, x1 - esp])
            if _safe_bool(gs.get("tem_haste_central", True), True):
                xm = 0.5 * (x0 + x1)
                ocu.extend([xm - esp * 0.5, xm + esp * 0.5])
        return vis, ocu
    if "Elevação" in tipo:
        return [0.0, larg_r], [esp, max(esp, larg_r - esp)]
    if "Escamas" in tipo or "Inclinadas" in tipo:
        n_e = _safe_int(gs.get("qtd_escamas"), 3, 2, 8)
        w_e = _safe_float(gs.get("largura_escama"), 0.50, 0.15, 2.0)
        return [i * w_e for i in range(n_e + 1)], [i * w_e - 0.08 for i in range(1, n_e)]
    if "Invertida" in tipo or "Cortineiro" in tipo or "Tabica" in tipo:
        return [larg_r], [larg_r + esp]
    if "Aberta" in tipo:
        return [larg_s], [max(0.01, larg_s - esp), max(0.01, larg_s - esp - aba_led)]
    if "Ilha" in tipo or "Flutuante" in tipo:
        return [0.0], [aba_led]
    if "Canaleta" in tipo or "Rasgo" in tipo:
        return [0.0, larg_s], [larg_s + esp]
    return [larg_s], [max(0.01, larg_s - esp)]


def obter_linhas_tecnicas_planta_gesso(gs: dict, dados: dict | None = None) -> dict:
    """
    Motor de representação gráfica ABNT NBR 6492 para Planta Refletida de Teto (RCP),
    fiel ao detalhamento construtivo 1:5 de TODOS os perfis de gesso:
      - `linhas_gesso_baixo` (PENA MAIS GROSSA, linha cheia): perímetro completo e todas as
        linhas de mudança de altura do **plano de gesso mais baixo** (menor cota Z = mais próximo
        do observador olhando para cima).
        Ex. Banheiro em L (Det. 7, Norte + Leste com recuo 15 cm, Sul e Oeste colados):
        linhas mais grossas a 15 cm da parede Norte, 15 cm da parede Leste, colado na parede Sul
        e colado na parede Oeste!
      - `linhas_gesso_medio` (PENA MÉDIA, linha cheia): planos de gesso intermediários (quando há 3 níveis).
      - `linhas_gesso_alto`  (PENA MAIS FINA, linha cheia): contornos visíveis do **gesso mais alto**
        (ex.: Forro Técnico visto pela abertura de 15 cm, ou forro principal mais alto).
      - `linhas_projecao`    (PENA BEM FINA TRACEJADA): todas as projeções ocultas acima do forro
        mais baixo (faces internas de testeiras, divisórias de nicho, abas de berço LED e hastes).
      - `led_segmentos`: eixo exato da luminária dentro do nicho/berço/calha.
    """
    dados_r = dados or {}
    gs_n = normalizar_gesso_complexo(dict(gs), dados=dados_r)
    tipo = gs_n["tipo_gesso"]
    modo = gs_n["modo_geometria"]
    eh_ilha = ("Ilha" in tipo) or ("Flutuante" in tipo)
    esp = gs_n["espessura_placa"]
    larg_s = gs_n["largura_sanca"]
    larg_r = gs_n["largura_rasgo_luz"]
    aba_led = gs_n["largura_aba_led"]
    larg_n = gs_n["largura_nicho_led"]
    fechar_n = gs_n["fechar_nicho_interno"] or ("Det. 7" in tipo)
    z_forro = gs_n["altura_forro_principal"]
    z_inf = gs_n["altura_z"]

    ax0, ay0, ax1, ay1, pts_amb = _bounds_do_ambiente(dados_r, gs_n["ambiente"])
    poly_amb = None
    try:
        if len(pts_amb) >= 3:
            poly_amb = Polygon(pts_amb)
            if not poly_amb.is_valid:
                poly_amb = poly_amb.buffer(0)
    except Exception:
        poly_amb = None
    if poly_amb is None or poly_amb.is_empty:
        poly_amb = box(ax0, ay0, ax1, ay1)

    g2 = obter_geometria_2d_gesso(gs_n, dados_r)
    rx0, ry0, rx1, ry1 = g2["quadro_ref"]

    linhas_baixo: list[tuple[tuple[float, float], tuple[float, float]]] = []
    linhas_medio: list[tuple[tuple[float, float], tuple[float, float]]] = []
    linhas_alto: list[tuple[tuple[float, float], tuple[float, float]]] = []
    linhas_proj: list[tuple[tuple[float, float], tuple[float, float]]] = []
    poligonos_baixo: list[list[tuple[float, float]]] = []
    led_segs_out = list(g2["led_segmentos"])

    ln, ls, ll, lo = gs_n["lado_norte"], gs_n["lado_sul"], gs_n["lado_leste"], gs_n["lado_oeste"]
    if not eh_ilha and not any((ln, ls, ll, lo)):
        ln = True

    off_n = gs_n["offset_norte"] if modo == OPCOES_MODO_GEOMETRIA_GESSO[0] else 0.0
    off_s = gs_n["offset_sul"] if modo == OPCOES_MODO_GEOMETRIA_GESSO[0] else 0.0
    off_l = gs_n["offset_leste"] if modo == OPCOES_MODO_GEOMETRIA_GESSO[0] else 0.0
    off_o = gs_n["offset_oeste"] if modo == OPCOES_MODO_GEOMETRIA_GESSO[0] else 0.0

    # ==========================================================================
    # A) MODO POLÍGONO REAL DO AMBIENTE (4, 5, 6+ PAREDES) — GEOMETRIA EXATA SHAPELY
    # ==========================================================================
    if modo == OPCOES_MODO_GEOMETRIA_GESSO[2]:
        arestas_amb = _extrair_arestas_poligono_ambiente(pts_amb)
        cfg_arestas = gs_n.get("arestas_config") or []
        off_poly = gs_n["offset_poligono_m"]

        if eh_ilha:
            sh_ilha = unary_union([Polygon(r) for r in g2["poligonos_gesso"] if len(r) >= 3]) if g2["poligonos_gesso"] else None
            if sh_ilha is not None and not sh_ilha.is_empty:
                linhas_baixo.extend(_poly_para_arestas(sh_ilha))
                poligonos_baixo = [list(pg.exterior.coords) for pg in _iterar_poligonos_sh(sh_ilha)]
                try:
                    p_in_led = sh_ilha.buffer(-aba_led, join_style=2)
                    linhas_proj.extend(_poly_para_arestas(p_in_led))
                except Exception:
                    pass
            linhas_alto.extend(_poly_para_arestas(poly_amb))
        elif "Aberta" in tipo or "Fechada" in tipo or "Moldura" in tipo:
            sh_sanca = unary_union([Polygon(r) for r in g2["poligonos_gesso"] if len(r) >= 3]) if g2["poligonos_gesso"] else None
            if sh_sanca is not None and not sh_sanca.is_empty:
                linhas_baixo.extend(_poly_para_arestas(sh_sanca))
                poligonos_baixo = [list(pg.exterior.coords) for pg in _iterar_poligonos_sh(sh_sanca)]
                sh_alto = poly_amb.difference(sh_sanca)
                linhas_alto.extend(_poly_para_arestas(sh_alto))
            else:
                linhas_baixo.extend(_poly_para_arestas(poly_amb))
            _, d_ocu = _perfil_offsets_planta_gesso(gs_n)
            for idx_a, ar in enumerate(arestas_amb):
                cf = cfg_arestas[idx_a] if (idx_a < len(cfg_arestas) and isinstance(cfg_arestas[idx_a], dict)) else {}
                if not _safe_bool(cf.get("ativo", True), True):
                    continue
                off_a = _safe_float(cf.get("offset_m"), off_poly, 0.0, 5.0)
                for do in d_ocu:
                    dt = off_a + do
                    linhas_proj.append(((ar["p1"][0] + ar["nx"] * dt, ar["p1"][1] + ar["ny"] * dt), (ar["p2"][0] + ar["nx"] * dt, ar["p2"][1] + ar["ny"] * dt)))
        else:
            # Det. 7 / Invertida / Cortineiro / Tabica: subtrai os rasgos do polígono real do ambiente!
            faixas_rasgo = []
            for idx_a, ar in enumerate(arestas_amb):
                cf = cfg_arestas[idx_a] if (idx_a < len(cfg_arestas) and isinstance(cfg_arestas[idx_a], dict)) else {}
                if not _safe_bool(cf.get("ativo", True), True):
                    continue
                off_a = _safe_float(cf.get("offset_m"), off_poly, 0.0, 5.0)
                fr = _faixa_ao_longo_aresta(ar["p1"], ar["p2"], ar["nx"], ar["ny"], off_a, larg_r)
                if fr is not None:
                    faixas_rasgo.append(fr)
            if faixas_rasgo:
                sh_rasgos = unary_union(faixas_rasgo).intersection(poly_amb)
                sh_baixo = poly_amb.difference(sh_rasgos)
                linhas_baixo.extend(_poly_para_arestas(sh_baixo))
                poligonos_baixo = [list(pg.exterior.coords) for pg in _iterar_poligonos_sh(sh_baixo)]
                linhas_alto.extend(_poly_para_arestas(sh_rasgos))
            else:
                linhas_baixo.extend(_poly_para_arestas(poly_amb))
            _, d_ocu = _perfil_offsets_planta_gesso(gs_n)
            for idx_a, ar in enumerate(arestas_amb):
                cf = cfg_arestas[idx_a] if (idx_a < len(cfg_arestas) and isinstance(cfg_arestas[idx_a], dict)) else {}
                if not _safe_bool(cf.get("ativo", True), True):
                    continue
                off_a = _safe_float(cf.get("offset_m"), off_poly, 0.0, 5.0)
                for do in d_ocu:
                    dt = off_a + do
                    linhas_proj.append(((ar["p1"][0] + ar["nx"] * dt, ar["p1"][1] + ar["ny"] * dt), (ar["p2"][0] + ar["nx"] * dt, ar["p2"][1] + ar["ny"] * dt)))

    # ==========================================================================
    # B) MODOS POR PAREDES (OFFSETS INDIVIDUAIS) E COORDENADAS EXATAS (X, Y)
    # ==========================================================================
    elif modo in (OPCOES_MODO_GEOMETRIA_GESSO[0], OPCOES_MODO_GEOMETRIA_GESSO[1]):
        # 1. DET. 7 (NICHO LATERAL) / SANCA INVERTIDA / CORTINEIRO / TABICA
        if "Det. 7" in tipo or "Invertida" in tipo or "Cortineiro" in tipo or "Tabica" in tipo:
            # Limites exatos da placa principal do gesso (recuada `larg_r` nos lados ativos, COLADA na parede nos inativos!)
            dn_r = (off_n + larg_r) if ln else 0.0
            ds_r = (off_s + larg_r) if ls else 0.0
            dl_r = (off_l + larg_r) if ll else 0.0
            do_r = (off_o + larg_r) if lo else 0.0

            x_b0 = (rx0 + larg_r if lo else rx0) if modo == OPCOES_MODO_GEOMETRIA_GESSO[1] else (ax0 + do_r)
            x_b1 = (rx1 - larg_r if ll else rx1) if modo == OPCOES_MODO_GEOMETRIA_GESSO[1] else (ax1 - dl_r)
            y_b0 = (ry0 + larg_r if ls else ry0) if modo == OPCOES_MODO_GEOMETRIA_GESSO[1] else (ay0 + ds_r)
            y_b1 = (ry1 - larg_r if ln else ry1) if modo == OPCOES_MODO_GEOMETRIA_GESSO[1] else (ay1 - dn_r)

            tem_degrau = (abs(z_forro - z_inf) > 0.008) and (larg_s > larg_r + 0.02)
            sh_rasgos_l = []
            if ln:
                sh_rasgos_l.append(box(ax0 if modo == OPCOES_MODO_GEOMETRIA_GESSO[0] else rx0, y_b1, ax1 if modo == OPCOES_MODO_GEOMETRIA_GESSO[0] else rx1, y_b1 + larg_r))
            if ls:
                sh_rasgos_l.append(box(ax0 if modo == OPCOES_MODO_GEOMETRIA_GESSO[0] else rx0, y_b0 - larg_r, ax1 if modo == OPCOES_MODO_GEOMETRIA_GESSO[0] else rx1, y_b0))
            if ll:
                sh_rasgos_l.append(box(x_b1, ay0 if modo == OPCOES_MODO_GEOMETRIA_GESSO[0] else ry0, x_b1 + larg_r, ay1 if modo == OPCOES_MODO_GEOMETRIA_GESSO[0] else ry1))
            if lo:
                sh_rasgos_l.append(box(x_b0 - larg_r, ay0 if modo == OPCOES_MODO_GEOMETRIA_GESSO[0] else ry0, x_b0, ay1 if modo == OPCOES_MODO_GEOMETRIA_GESSO[0] else ry1))

            sh_placa_in = box(x_b0, y_b0, x_b1, y_b1) if (x_b1 > x_b0 + 0.02 and y_b1 > y_b0 + 0.02) else None
            if sh_placa_in is not None:
                if tem_degrau:
                    # 3 níveis: faixa rebaixada (mais baixa = GROSSA), forro central (MÉDIA), fundo rasgo (FINA)!
                    w_reb = max(0.02, larg_s - larg_r)
                    x_c0 = x_b0 + (w_reb if lo else 0.0)
                    x_c1 = x_b1 - (w_reb if ll else 0.0)
                    y_c0 = y_b0 + (w_reb if ls else 0.0)
                    y_c1 = y_b1 - (w_reb if ln else 0.0)
                    sh_centro = box(x_c0, y_c0, x_c1, y_c1) if (x_c1 > x_c0 + 0.02 and y_c1 > y_c0 + 0.02) else None
                    sh_faixa_baixa = sh_placa_in.difference(sh_centro) if sh_centro is not None else sh_placa_in
                    linhas_baixo.extend(_poly_para_arestas(sh_faixa_baixa))
                    poligonos_baixo = [list(pg.exterior.coords) for pg in _iterar_poligonos_sh(sh_faixa_baixa)]
                    if sh_centro is not None:
                        linhas_medio.extend(_poly_para_arestas(sh_centro))
                else:
                    # 2 níveis (ex.: Det. 7 em L): TODO o contorno da placa mais baixa (+2.50m) em PENA GROSSA!
                    # Norte a 15cm, Leste a 15cm, Sul colado na parede, Oeste colado na parede!
                    linhas_baixo.extend(_ret_arestas(x_b0, y_b0, x_b1, y_b1))
                    poligonos_baixo = [[(x_b0, y_b0), (x_b1, y_b0), (x_b1, y_b1), (x_b0, y_b1), (x_b0, y_b0)]]

            # Faixas coladas nas paredes quando offset > 0 (mesma altura do forro principal)
            if modo == OPCOES_MODO_GEOMETRIA_GESSO[0]:
                dest_off = linhas_medio if tem_degrau else linhas_baixo
                if ln and off_n > 0.008:
                    dest_off.extend(_ret_arestas(ax0, ay1 - off_n, ax1, ay1))
                    linhas_proj.extend(_segmentos_paralelos_retangulo_lados(ax0, ay0, ax1, ay1, True, False, False, False, max(0.005, off_n - esp)))
                if ls and off_s > 0.008:
                    dest_off.extend(_ret_arestas(ax0, ay0, ax1, ay0 + off_s))
                    linhas_proj.extend(_segmentos_paralelos_retangulo_lados(ax0, ay0, ax1, ay1, False, True, False, False, max(0.005, off_s - esp)))
                if ll and off_l > 0.008:
                    dest_off.extend(_ret_arestas(ax1 - off_l, ay0, ax1, ay1))
                    linhas_proj.extend(_segmentos_paralelos_retangulo_lados(ax0, ay0, ax1, ay1, False, False, True, False, max(0.005, off_l - esp)))
                if lo and off_o > 0.008:
                    dest_off.extend(_ret_arestas(ax0, ay0, ax0 + off_o, ay1))
                    linhas_proj.extend(_segmentos_paralelos_retangulo_lados(ax0, ay0, ax1, ay1, False, False, False, True, max(0.005, off_o - esp)))

            # Gesso MAIS ALTO (Forro Técnico / Fundo do Rasgo) -> PENA MAIS FINA (cheia)!
            if sh_rasgos_l:
                sh_r_un = unary_union(sh_rasgos_l).intersection(box(ax0, ay0, ax1, ay1))
                linhas_alto.extend(_poly_para_arestas(sh_r_un))

            # Projeções ocultas (TRACEJADO BEM FINO): face interna da testeira (+esp) e divisória do nicho (Det. 7)!
            _, d_ocu = _perfil_offsets_planta_gesso(gs_n)
            if tem_degrau:
                d_ocu = list(d_ocu) + [larg_s + esp]
            for do in d_ocu:
                linhas_proj.extend(_segmentos_paralelos_retangulo_lados(rx0, ry0, rx1, ry1, ln, ls, ll, lo, do, eh_ilha=False))

            # Eixo exato da luminária dentro do nicho fechado (Det. 7) — centrado em 15 + 1.5 + 5.5 = 22.0 cm!
            if fechar_n:
                d_led = max(0.02, larg_r + esp + larg_n * 0.5 + (gs_n["desloc_lum_x_cm"] / 100.0))
                led_segs_out = _segmentos_paralelos_retangulo_lados(rx0, ry0, rx1, ry1, ln, ls, ll, lo, d_led, eh_ilha=False)

        # 2. SANCA ABERTA / SANCA FECHADA (Sanca é MAIS BAIXA = GROSSA; forro central é MAIS ALTO = FINA!)
        elif "Aberta" in tipo or "Fechada" in tipo or "Moldura" in tipo:
            sh_sancas = []
            if ln: sh_sancas.append(box(rx0, ry1 - larg_s, rx1, ry1))
            if ls: sh_sancas.append(box(rx0, ry0, rx1, ry0 + larg_s))
            if ll: sh_sancas.append(box(rx1 - larg_s, ry0, rx1, ry1))
            if lo: sh_sancas.append(box(rx0, ry0, rx0 + larg_s, ry1))
            if sh_sancas:
                sh_sb = unary_union(sh_sancas)
                linhas_baixo.extend(_poly_para_arestas(sh_sb))
                poligonos_baixo = [list(pg.exterior.coords) for pg in _iterar_poligonos_sh(sh_sb)]
                sh_alto = box(ax0, ay0, ax1, ay1).difference(sh_sb)
                linhas_alto.extend(_poly_para_arestas(sh_alto))
            _, d_ocu = _perfil_offsets_planta_gesso(gs_n)
            for do in d_ocu:
                linhas_proj.extend(_segmentos_paralelos_retangulo_lados(rx0, ry0, rx1, ry1, ln, ls, ll, lo, do, eh_ilha=False))

        # 3. ILHA FLUTUANTE (Ilha é MAIS BAIXA = GROSSA; forro principal nas paredes é MAIS ALTO = FINA!)
        elif eh_ilha:
            linhas_baixo.extend(_ret_arestas(rx0, ry0, rx1, ry1))
            poligonos_baixo = [[(rx0, ry0), (rx1, ry0), (rx1, ry1), (rx0, ry1), (rx0, ry0)]]
            linhas_alto.extend(_ret_arestas(ax0, ay0, ax1, ay1))
            linhas_proj.extend(_segmentos_paralelos_retangulo_lados(rx0, ry0, rx1, ry1, True, True, True, True, aba_led, eh_ilha=True))

        # 4. DET. 9 — RASGO CENTRAL DUPLO C/ BERÇOS LATERAIS
        elif "Det. 9" in tipo or "Berços Laterais" in tipo:
            b_e = gs_n["largura_berco_esq"]
            b_d = gs_n["largura_berco_dir"]
            d_r0 = b_e + esp
            d_r1 = d_r0 + esp + larg_r
            d_b1 = d_r1 + esp + b_d
            # Forro padrão (mais baixo) = paredes do ambiente + as 2 bordas do rasgo central!
            linhas_baixo.extend(_ret_arestas(ax0, ay0, ax1, ay1))
            for dv in (d_r0 + esp, d_r1):
                linhas_baixo.extend(_segmentos_paralelos_retangulo_lados(rx0, ry0, rx1, ry1, ln, ls, ll, lo, dv, eh_ilha=False))
            # Projeções ocultas dos 2 berços e testeiras
            for do in (0.0, d_r0, d_r1 + esp, d_b1, d_b1 + esp):
                linhas_proj.extend(_segmentos_paralelos_retangulo_lados(rx0, ry0, rx1, ry1, ln, ls, ll, lo, do, eh_ilha=False))
            # Luminárias nos 2 berços
            led_segs_out = (
                _segmentos_paralelos_retangulo_lados(rx0, ry0, rx1, ry1, ln, ls, ll, lo, max(0.02, esp + b_e * 0.5))
                + _segmentos_paralelos_retangulo_lados(rx0, ry0, rx1, ry1, ln, ls, ll, lo, max(0.02, d_r1 + esp + b_d * 0.5))
            )

        # 5. DET. 1 — MOLDURA SUSPENSA DUPLA / CALHA EM T (HALL + PENDENTE)
        elif "Det. 1 — Hall" in tipo or "Moldura Suspensa" in tipo:
            qtd_m = gs_n["qtd_molduras"]
            w_m = max(0.12, larg_s)
            vao_m = gs_n["vao_entre_molduras"]
            # Forro Técnico (mais alto) nas paredes do ambiente
            linhas_alto.extend(_ret_arestas(ax0, ay0, ax1, ay1))
            # Cada moldura suspensa é o gesso MAIS BAIXO (pena mais grossa!)
            for im in range(qtd_m):
                d0 = im * (w_m + vao_m)
                d1 = d0 + w_m
                linhas_baixo.extend(_segmentos_paralelos_retangulo_lados(rx0, ry0, rx1, ry1, ln, ls, ll, lo, d0, eh_ilha=False))
                linhas_baixo.extend(_segmentos_paralelos_retangulo_lados(rx0, ry0, rx1, ry1, ln, ls, ll, lo, d1, eh_ilha=False))
                linhas_proj.extend(_segmentos_paralelos_retangulo_lados(rx0, ry0, rx1, ry1, ln, ls, ll, lo, d0 + esp, eh_ilha=False))
                linhas_proj.extend(_segmentos_paralelos_retangulo_lados(rx0, ry0, rx1, ry1, ln, ls, ll, lo, max(0.01, d1 - esp), eh_ilha=False))
                if gs_n["tem_haste_central"]:
                    dm = 0.5 * (d0 + d1)
                    linhas_proj.extend(_segmentos_paralelos_retangulo_lados(rx0, ry0, rx1, ry1, ln, ls, ll, lo, max(0.01, dm - esp * 0.5), eh_ilha=False))
                    linhas_proj.extend(_segmentos_paralelos_retangulo_lados(rx0, ry0, rx1, ry1, ln, ls, ll, lo, dm + esp * 0.5, eh_ilha=False))
            # Rebaixo lateral do apartamento (intermediário se desnível > 0, senão mais baixo)
            if gs_n["rebaixo_lateral_ativo"]:
                d_reb = qtd_m * w_m + max(0, qtd_m - 1) * vao_m + gs_n["vao_moldura_rebaixo"]
                alvo_reb = linhas_medio if gs_n["desnivel_rebaixo_lateral"] > 0.005 else linhas_baixo
                alvo_reb.extend(_segmentos_paralelos_retangulo_lados(rx0, ry0, rx1, ry1, ln, ls, ll, lo, d_reb, eh_ilha=False))
                linhas_proj.extend(_segmentos_paralelos_retangulo_lados(rx0, ry0, rx1, ry1, ln, ls, ll, lo, d_reb + esp, eh_ilha=False))

        # 6. DET. 1 — RECORTE / ELEVAÇÃO P/ PENDENTE (+5cm)
        elif "Elevação" in tipo:
            # Forro atual (mais baixo) = paredes do ambiente + contorno do recorte
            linhas_baixo.extend(_ret_arestas(ax0, ay0, ax1, ay1))
            linhas_baixo.extend(_ret_arestas(rx0, ry0, rx1, ry1))
            # Chapa elevada (+5cm, mais alta) = linha interna fina
            linhas_alto.extend(_ret_arestas(rx0 + esp, ry0 + esp, rx1 - esp, ry1 - esp))
            # Caixão estrutural oculto acima do forro
            linhas_proj.extend(_ret_arestas(max(ax0, rx0 - esp), max(ay0, ry0 - esp), min(ax1, rx1 + esp), min(ay1, ry1 + esp)))

        # 7. DET. 8 — CHAPAS INCLINADAS EM ESCAMAS C/ PLAFON
        elif "Escamas" in tipo or "Inclinadas" in tipo:
            n_e = gs_n["qtd_escamas"]
            w_e = gs_n["largura_escama"]
            linhas_baixo.extend(_ret_arestas(ax0, ay0, ax1, ay1))
            linhas_baixo.extend(_ret_arestas(rx0, ry0, rx1, ry1))
            # Linhas de transição de cada escama ao longo do maior eixo do recorte
            horiz = (rx1 - rx0) >= (ry1 - ry0)
            for ie in range(1, n_e):
                if horiz:
                    xe = rx0 + (ie / n_e) * (rx1 - rx0)
                    linhas_baixo.append(((round(xe, 4), round(ry0, 4)), (round(xe, 4), round(ry1, 4))))
                    linhas_proj.append(((round(max(rx0, xe - 0.08), 4), round(ry0, 4)), (round(max(rx0, xe - 0.08), 4), round(ry1, 4))))
                else:
                    ye = ry0 + (ie / n_e) * (ry1 - ry0)
                    linhas_baixo.append(((round(rx0, 4), round(ye, 4)), (round(rx1, 4), round(ye, 4))))
                    linhas_proj.append(((round(rx0, 4), round(max(ry0, ye - 0.08), 4)), (round(rx1, 4), round(max(ry0, ye - 0.08), 4))))

        # 8. RASGO / CANALETA EMBUTIDA
        else:
            linhas_baixo.extend(_ret_arestas(ax0, ay0, ax1, ay1))
            for dv in (0.0, larg_s):
                linhas_baixo.extend(_segmentos_paralelos_retangulo_lados(rx0, ry0, rx1, ry1, ln, ls, ll, lo, dv, eh_ilha=False))
            linhas_proj.extend(_segmentos_paralelos_retangulo_lados(rx0, ry0, rx1, ry1, ln, ls, ll, lo, larg_s + esp, eh_ilha=False))

    # ==========================================================================
    # C) MODO TRAÇADO LIVRE (VÉRTICES X, Y)
    # ==========================================================================
    else:
        linhas_alto.extend(_poly_para_arestas(poly_amb))
        for ring in g2["poligonos_gesso"]:
            for k in range(len(ring) - 1):
                linhas_baixo.append((ring[k], ring[k + 1]))
        for ring_r in g2["poligonos_rasgo"]:
            for k in range(len(ring_r) - 1):
                linhas_proj.append((ring_r[k], ring_r[k + 1]))

    # Remove da camada fina (`linhas_alto`) ou média (`linhas_medio`) qualquer aresta que já esteja
    # em `linhas_baixo`, garantindo que a PENA GROSSA do gesso mais baixo SEMPRE prevaleça!
    lb_clean = _dedup_segmentos_2d(linhas_baixo)
    set_baixo = {
        ((round(p1[0], 3), round(p1[1], 3)), (round(p2[0], 3), round(p2[1], 3)))
        if (round(p1[0], 3), round(p1[1], 3)) <= (round(p2[0], 3), round(p2[1], 3))
        else ((round(p2[0], 3), round(p2[1], 3)), (round(p1[0], 3), round(p1[1], 3)))
        for p1, p2 in lb_clean
    }

    def _filtrar_contra(segs_in, set_proib):
        res = []
        for p1, p2 in _dedup_segmentos_2d(segs_in):
            k1, k2 = (round(p1[0], 3), round(p1[1], 3)), (round(p2[0], 3), round(p2[1], 3))
            ch = (k1, k2) if k1 <= k2 else (k2, k1)
            if ch not in set_proib:
                res.append((p1, p2))
        return res

    lm_clean = _filtrar_contra(linhas_medio, set_baixo)
    set_bm = set_baixo | {
        ((round(p1[0], 3), round(p1[1], 3)), (round(p2[0], 3), round(p2[1], 3)))
        if (round(p1[0], 3), round(p1[1], 3)) <= (round(p2[0], 3), round(p2[1], 3))
        else ((round(p2[0], 3), round(p2[1], 3)), (round(p1[0], 3), round(p1[1], 3)))
        for p1, p2 in lm_clean
    }
    la_clean = _filtrar_contra(linhas_alto, set_bm)
    lp_clean = _filtrar_contra(linhas_proj, set_bm)

    return {
        "linhas_gesso_baixo": lb_clean,
        "linhas_gesso_medio": lm_clean,
        "linhas_gesso_alto": la_clean,
        "linhas_projecao": lp_clean,
        "poligonos_baixo": poligonos_baixo,
        "linhas_corte": lb_clean + lm_clean,
        "led_segmentos": led_segs_out,
    }


def _segmentos_para_polilinha(segs: list[tuple[tuple[float, float], tuple[float, float]]]) -> tuple[list[list[float]], bool]:
    """Converte segmentos contíguos (ex.: L, U ou Retângulo) em `pontos_path` ordenados para luminária linear."""
    if not segs:
        return [], False
    if len(segs) == 1:
        return [[segs[0][0][0], segs[0][0][1]], [segs[0][1][0], segs[0][1][1]]], False

    usados = [False] * len(segs)
    chain = [segs[0][0], segs[0][1]]
    usados[0] = True
    mudou = True
    while mudou:
        mudou = False
        for i, (pa, pb) in enumerate(segs):
            if usados[i]:
                continue
            if math.hypot(pa[0] - chain[-1][0], pa[1] - chain[-1][1]) < 0.03:
                chain.append(pb); usados[i] = True; mudou = True
            elif math.hypot(pb[0] - chain[-1][0], pb[1] - chain[-1][1]) < 0.03:
                chain.append(pa); usados[i] = True; mudou = True
            elif math.hypot(pb[0] - chain[0][0], pb[1] - chain[0][1]) < 0.03:
                chain.insert(0, pa); usados[i] = True; mudou = True
            elif math.hypot(pa[0] - chain[0][0], pa[1] - chain[0][1]) < 0.03:
                chain.insert(0, pb); usados[i] = True; mudou = True

    fechado = len(chain) >= 4 and math.hypot(chain[0][0] - chain[-1][0], chain[0][1] - chain[-1][1]) < 0.03
    if fechado:
        chain = chain[:-1]
    return [[round(float(p[0]), 4), round(float(p[1]), 4)] for p in chain], fechado


def sincronizar_luminarias_gesso_no_projeto(dados: dict, cfg_global: dict | None = None) -> list[str]:
    """
    Garante que toda luminária configurada dentro de uma peça de Gesso Complexo (Fita LED,
    Tubular de LED 360°, Pendente, Plafon ou Spot) exista automaticamente em `dados["iluminacao"]`
    com `origem_gesso_id = gs["id"]`, preservando tecla, interruptores e tipo de ligação definidos na RCP!
    Assim ela aparece em TODOS os aspectos do projeto: RCP 2D, Interruptores, NBR 5410, Vistas 2D,
    Maquete 3D, Passeio 3D, Mapa de Calor Lux, DXF e Caderno Executivo PDF (A3).
    """
    if not isinstance(dados, dict):
        return []
    dados.setdefault("iluminacao", [])
    ilums = dados["iluminacao"]
    gessos = dados.get("gesso_complexo") or []

    # Mapa de luminárias já sincronizadas por `origem_gesso_id`
    por_origem = {str(il.get("origem_gesso_id")): il for il in ilums if isinstance(il, dict) and il.get("origem_gesso_id")}
    origens_ativas = set()
    ids_sincronizados = []

    for idx_g, gs_raw in enumerate(gessos, start=1):
        if not isinstance(gs_raw, dict):
            continue
        gs = normalizar_gesso_complexo(gs_raw, dados=dados, cfg_global=cfg_global, idx=idx_g)
        gid = gs["id"]
        tp_lum = gs["tipo_luminaria_interna"]
        if (not gs["ativo"]) or (not gs["tem_led_indireto"]) or tp_lum == "Nenhuma":
            continue

        origens_ativas.add(gid)
        lt = obter_linhas_tecnicas_planta_gesso(gs, dados)
        led_segs = lt["led_segmentos"]
        eh_lin = tp_lum in ("Fita LED", "Tubular de LED / Fluorescente")
        pts_path, fech_p = _segmentos_para_polilinha(led_segs) if eh_lin else ([], False)

        comp_tot = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in led_segs) if led_segs else float(gs.get("comprimento_m", 1.5))
        comp_tot = round(max(0.20, comp_tot), 2)

        if pts_path:
            cx_l = round(sum(p[0] for p in pts_path) / len(pts_path), 4)
            cy_l = round(sum(p[1] for p in pts_path) / len(pts_path), 4)
        else:
            cx_l, cy_l = float(gs["cx"]), float(gs["cy"])

        if tp_lum == "Tubular de LED / Fluorescente":
            mod_l = f"Tubular de LED 360° (Gesso {gid}) {gs['potencia_led_w_m']:.0f}W/m"
            sub_l = "linear"
            pot_l = float(gs["potencia_led_w_m"])
            flx_l = round(pot_l * 95.0, 0)
            z_l = round(gs["altura_z"] + gs["espessura_placa"] + (gs["pos_lum_z_cm"] / 100.0), 3)
        elif tp_lum == "Luminária Pendente":
            mod_l = "Pendente Decorativo 12W"
            sub_l = "pendente"
            pot_l = 12.0
            flx_l = 1050.0
            z_l = round(max(1.20, gs["altura_z"] - gs["altura_cabo_pendente_m"]), 3)
        elif tp_lum == "Painel Luminoso Embutido (Plafon)":
            mod_l = "Plafon LED Embutir 18W (22x22)"
            sub_l = "plafon"
            pot_l = 18.0
            flx_l = 1530.0
            z_l = round(gs["altura_z"] + 0.08, 3)
        elif tp_lum == "Spot Embutido":
            mod_l = "Spot Embutido DICROICA 7W"
            sub_l = "spot"
            pot_l = 7.0
            flx_l = 560.0
            z_l = round(gs["altura_z"], 3)
        else:  # Fita LED (Para Cima / Para Baixo)
            dir_curta = "↑ Cima" if "Cima" in gs["direcao_fita_led"] else "↓ Baixo"
            mod_l = f"Fita LED 24V {gs['potencia_led_w_m']:.1f}W/m (Gesso {gid} • {dir_curta})"
            sub_l = "linear"
            pot_l = float(gs["potencia_led_w_m"])
            flx_l = round(pot_l * 90.0, 0)
            z_l = round(gs["altura_z"] + gs["espessura_placa"] + (gs["pos_lum_z_cm"] / 100.0), 3)

        il_ex = por_origem.get(gid)
        if il_ex is None:
            novo_id = proximo_id_iluminacao(dados)
            il_ex = {
                "id": novo_id,
                "origem_gesso_id": gid,
                "tecla_comando": "",
                "tipo_ligacao": "Simples (1 Interruptor)",
                "interruptores_ids": [],
                "serie_anterior_id": "",
                "qtd_no_ponto": 1,
                "rotacao_graus": 0.0,
            }
            ilums.append(il_ex)
            por_origem[gid] = il_ex

        il_ex.update({
            "ativo": True,
            "origem_gesso_id": gid,
            "modelo": mod_l,
            "subtipo": sub_l,
            "linear": eh_lin,
            "cx": cx_l,
            "cy": cy_l,
            "altura_z": z_l,
            "comprimento_m": comp_tot,
            "pontos_path": pts_path if eh_lin else [],
            "fechado": fech_p if eh_lin else False,
            "potencia_w": pot_l,
            "fluxo_lm": flx_l,
            "temp_cor": gs["temp_cor_led"],
            "tensao": "24V" if tp_lum == "Fita LED" else "Bivolt",
            "quadro_id": gs["quadro_id"],
            "circuito": gs["circuito"],
            "ambiente": gs["ambiente"],
            "direcao_emissao": "360" if tp_lum == "Tubular de LED / Fluorescente" else ("baixo" if "Baixo" in gs["direcao_fita_led"] else "cima"),
            "obs": f"Luminária sincronizada do Gesso {gid} ({gs['tipo_gesso'][:32]})",
        })
        normalizar_ponto_iluminacao(il_ex)
        gs["luminaria_rcp_id"] = il_ex["id"]
        ids_sincronizados.append(il_ex["id"])

    # Remove luminárias órfãs de peças de gesso apagadas/desativadas
    dados["iluminacao"] = [
        il for il in ilums
        if not (isinstance(il, dict) and il.get("origem_gesso_id") and str(il["origem_gesso_id"]) not in origens_ativas)
    ]
    return ids_sincronizados


# ==============================================================================
# GERADOR DE MALHAS 3D (GESSO COMPLEXO + LED INDIRETO + LUMINÁRIAS)
# ==============================================================================

def _prisma_quad_3d(p1, p2, p3, p4, z0: float, z1: float):
    if z1 <= z0 + 1e-4:
        return [], []
    verts = [
        (float(p1[0]), float(p1[1]), float(z0)),
        (float(p2[0]), float(p2[1]), float(z0)),
        (float(p3[0]), float(p3[1]), float(z0)),
        (float(p4[0]), float(p4[1]), float(z0)),
        (float(p1[0]), float(p1[1]), float(z1)),
        (float(p2[0]), float(p2[1]), float(z1)),
        (float(p3[0]), float(p3[1]), float(z1)),
        (float(p4[0]), float(p4[1]), float(z1)),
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


def _prisma_rot_z(cx: float, cy: float, lx: float, ly: float, z0: float, z1: float, rot_deg: float = 0.0):
    if lx < 1e-3 or ly < 1e-3 or z1 <= z0 + 1e-4:
        return [], []
    rad = math.radians(rot_deg)
    c, s = math.cos(rad), math.sin(rad)
    hx, hy = lx * 0.5, ly * 0.5
    pts = [
        (cx + ux * c - uy * s, cy + ux * s + uy * c)
        for ux, uy in ((-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy))
    ]
    return _prisma_quad_3d(pts[0], pts[1], pts[2], pts[3], z0, z1)


def _extrudar_poligono_3d(pts_ring: list[tuple[float, float]], z0: float, z1: float):
    if z1 <= z0 + 1e-4 or len(pts_ring) < 3:
        return [], []
    pts = list(pts_ring)
    if len(pts) >= 4 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 1e-5:
        pts = pts[:-1]
    n = len(pts)
    if n < 3:
        return [], []
    try:
        pg = Polygon(pts)
        if not pg.is_valid:
            pg = pg.buffer(0)
        if pg.geom_type == "Polygon" and pg.area > 1e-5:
            rp = pg.representative_point()
            cx, cy = float(rp.x), float(rp.y)
        else:
            cx = sum(p[0] for p in pts) / n
            cy = sum(p[1] for p in pts) / n
    except Exception:
        cx = sum(p[0] for p in pts) / n
        cy = sum(p[1] for p in pts) / n

    verts = [(float(p[0]), float(p[1]), float(z0)) for p in pts]
    verts += [(float(p[0]), float(p[1]), float(z1)) for p in pts]
    icb, ict = 2 * n, 2 * n + 1
    verts.append((cx, cy, float(z0)))
    verts.append((cx, cy, float(z1)))
    quads = []
    for i in range(n):
        j = (i + 1) % n
        quads.append((i, j, n + j, n + i))
        quads.append((ict, n + i, n + j, n + j))
        quads.append((icb, j, i, i))
    return verts, quads


def gerar_malhas_3d_gesso_luz(dados: dict, cfg_global: dict) -> dict:
    """Gera malhas 3D de Gesso Complexo, Fitas LED Indiretas e Luminárias com isolamento de erros."""
    malhas_gesso = []
    malhas_led = []
    malhas_ilum = []
    pontos_ilum = []

    for idx_g, gs_raw in enumerate(dados.get("gesso_complexo", []) or [], start=1):
        try:
            if not isinstance(gs_raw, dict) or not _safe_bool(gs_raw.get("ativo", True), True):
                continue
            gs = normalizar_gesso_complexo(gs_raw, dados=dados, cfg_global=cfg_global, idx=idx_g)
            g2 = obter_geometria_2d_gesso(gs, dados)
            z_inf = gs["altura_z"]
            z_forro = gs["altura_forro_principal"]
            esp = gs["espessura_placa"]
            h_test = gs["altura_testeira"]
            h_abert = gs["altura_abertura_luz"]
            tipo = gs["tipo_gesso"]

            if "Fechada" in tipo or "Moldura" in tipo:
                z_top_g = max(z_inf + esp, z_forro)
            elif "Ilha" in tipo or "Flutuante" in tipo:
                z_top_g = z_inf + max(esp, 0.04)
            else:
                z_top_g = max(z_inf + esp, min(z_forro, z_inf + h_test))

            for ring in g2["poligonos_gesso"]:
                v, q = _extrudar_poligono_3d(ring, z_inf, z_top_g)
                if v and q:
                    malhas_gesso.append((v, q))

            if gs["tem_led_indireto"]:
                z_led = z_inf + min(0.03, h_test * 0.5) if ("Aberta" in tipo or "Ilha" in tipo) else (z_forro + min(0.04, h_abert * 0.5))
                for p1, p2 in g2["led_segmentos"]:
                    L = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
                    if L < 0.03:
                        continue
                    ang = math.degrees(math.atan2(p2[1] - p1[1], p2[0] - p1[0]))
                    vl, ql = _prisma_rot_z(0.5 * (p1[0] + p2[0]), 0.5 * (p1[1] + p2[1]), L, 0.025, z_led - 0.01, z_led + 0.01, ang)
                    if vl:
                        malhas_led.append((vl, ql))
        except Exception:
            continue

    for idx_i, il_raw in enumerate(dados.get("iluminacao", []) or [], start=1):
        try:
            if not isinstance(il_raw, dict) or not _safe_bool(il_raw.get("ativo", True), True):
                continue
            il = normalizar_ponto_iluminacao(il_raw, idx=idx_i)
            cx, cy, z = il["cx"], il["cy"], il["altura_z"]
            rot = il["rotacao_graus"]
            mod_u = _norm_txt(il["modelo"])

            if il["linear"]:
                comp = max(0.20, il["comprimento_m"])
                v, q = _prisma_rot_z(cx, cy, comp, 0.045, z - 0.025, z + 0.010, rot)
            elif "PLAFON" in mod_u or "PAINEL" in mod_u:
                v, q = _prisma_rot_z(cx, cy, 0.32, 0.32, z - 0.035, z + 0.005, rot)
            elif "PENDENT" in mod_u or "LUSTRE" in mod_u:
                v, q = _prisma_rot_z(cx, cy, 0.24, 0.24, z - 0.35, z - 0.12, rot)
            elif "ARAND" in mod_u:
                v, q = _prisma_rot_z(cx, cy, 0.14, 0.09, z - 0.10, z + 0.10, rot)
            else:
                v, q = _prisma_rot_z(cx, cy, 0.11, 0.11, z - 0.025, z + 0.010, rot)

            if v and q:
                malhas_ilum.append((v, q))

            pot_tot = il["potencia_w"] * (il["comprimento_m"] if il["linear"] else il["qtd_no_ponto"])
            pontos_ilum.append({
                "id": il["id"],
                "x": cx,
                "y": cy,
                "z": round(z, 3),
                "info": (
                    f"<b>💡 {il['id']} — {il['modelo']}</b><br>"
                    f"Quadro/Circ.: {il['quadro_id']}/{il['circuito']} | Pot.: {pot_tot:.1f}W ({il['temp_cor']})<br>"
                    f"Ambiente: {il['ambiente'] or 'Geral'} | Alt. Z: {z:.2f}m"
                ),
            })
        except Exception:
            continue

    return {
        "malhas": {
            "gesso_complexo": malhas_gesso,
            "led_indireto": malhas_led,
            "iluminacao": malhas_ilum,
        },
        "pontos_iluminacao": pontos_ilum,
    }


# ==============================================================================
# PLANTA 2D DO FORRO DO AMBIENTE + LINHA DE CORTE A-A' (PLOTLY)
# ==============================================================================

def criar_figura_planta_gesso_ambiente(
    dados: dict,
    cfg_global: dict,
    ambiente_nome: str,
    gs_destaque_id: str = "",
    eixo_corte: str = "Horizontal (Eixo X)",
    pos_corte: float | None = None,
    fundo_escuro: bool = True,
) -> go.Figure:
    ax0, ay0, ax1, ay1, pts_amb = _bounds_do_ambiente(dados, ambiente_nome)
    bg = "#0b1220" if fundo_escuro else "#ffffff"
    cor_par = "#e2e8f0" if fundo_escuro else "#1e293b"
    cor_txt = "#f8fafc" if fundo_escuro else "#0f172a"
    cor_grid = "#1e293b" if fundo_escuro else "#e2e8f0"

    fig = go.Figure()

    if pts_amb:
        p_ring = list(pts_amb)
        if p_ring[0] != p_ring[-1]:
            p_ring.append(p_ring[0])
        fig.add_trace(go.Scatter(
            x=[p[0] for p in p_ring],
            y=[p[1] for p in p_ring],
            mode="lines",
            fill="toself",
            fillcolor="rgba(30,41,59,0.35)" if fundo_escuro else "rgba(226,232,240,0.45)",
            line=dict(color=cor_par, width=3.0),
            name=f"Paredes: {ambiente_nome}",
            hoverinfo="skip",
        ))

    gessos_amb = [
        g for g in (dados.get("gesso_complexo") or [])
        if isinstance(g, dict) and _safe_bool(g.get("ativo", True), True)
        and (not ambiente_nome or str(g.get("ambiente") or "").strip() == ambiente_nome)
    ]
    for gs_raw in gessos_amb:
        gs = normalizar_gesso_complexo(gs_raw, dados=dados, cfg_global=cfg_global)
        g2 = obter_geometria_2d_gesso(gs, dados)
        dest = (gs["id"] == gs_destaque_id)
        fill_c = "rgba(56,189,248,0.32)" if dest else "rgba(148,163,184,0.22)"
        line_c = "#38bdf8" if dest else "#64748b"

        lt_g = obter_linhas_tecnicas_planta_gesso(gs, dados)
        # 1) Gesso Mais Alto (pena mais fina, linha cheia)
        if lt_g["linhas_gesso_alto"]:
            ax_h, ay_h = [], []
            for p1, p2 in lt_g["linhas_gesso_alto"]:
                ax_h.extend([p1[0], p2[0], None]); ay_h.extend([p1[1], p2[1], None])
            fig.add_trace(go.Scatter(
                x=ax_h, y=ay_h, mode="lines",
                line=dict(color="#7dd3fc" if fundo_escuro else "#64748b", width=1.1),
                name=f"{gs['id']} Gesso Mais Alto (Pena Fina)",
            ))
        # 2) Gesso Intermediário (pena média, linha cheia)
        if lt_g["linhas_gesso_medio"]:
            mx_h, my_h = [], []
            for p1, p2 in lt_g["linhas_gesso_medio"]:
                mx_h.extend([p1[0], p2[0], None]); my_h.extend([p1[1], p2[1], None])
            fig.add_trace(go.Scatter(
                x=mx_h, y=my_h, mode="lines",
                line=dict(color="#0ea5e9" if fundo_escuro else "#0369a1", width=2.0),
                name=f"{gs['id']} Gesso Intermediário (Pena Média)",
            ))
        # 3) Projeções ocultas do gesso (linha tracejada bem fina)
        if lt_g["linhas_projecao"]:
            px_o, py_o = [], []
            for p1, p2 in lt_g["linhas_projecao"]:
                px_o.extend([p1[0], p2[0], None]); py_o.extend([p1[1], p2[1], None])
            fig.add_trace(go.Scatter(
                x=px_o, y=py_o, mode="lines",
                line=dict(color="#f87171" if fundo_escuro else "#dc2626", width=1.0, dash="dash"),
                name=f"{gs['id']} Projeções Ocultas (Tracej. Fina)",
            ))
        # 4) Gesso Mais Baixo (PENA MAIS GROSSA / FORTE, linha cheia — no topo!)
        if lt_g["linhas_gesso_baixo"]:
            cx_v, cy_v = [], []
            for p1, p2 in lt_g["linhas_gesso_baixo"]:
                cx_v.extend([p1[0], p2[0], None]); cy_v.extend([p1[1], p2[1], None])
            fig.add_trace(go.Scatter(
                x=cx_v, y=cy_v, mode="lines",
                line=dict(color="#38bdf8" if fundo_escuro else "#1e3a8a", width=3.4 if dest else 2.4),
                name=f"{gs['id']} Gesso Mais Baixo (Pena Grossa)",
            ))

        if gs["tem_led_indireto"] and lt_g["led_segmentos"]:
            lx, ly = [], []
            for p1, p2 in lt_g["led_segmentos"]:
                lx.extend([p1[0], p2[0], None])
                ly.extend([p1[1], p2[1], None])
            fig.add_trace(go.Scatter(
                x=lx, y=ly, mode="lines",
                line=dict(color="#facc15", width=2.6, dash="dash"),
                name=f"Fita LED {gs['id']} ({g2['comprimento_led_m']:.2f}m)",
            ))

        if dest and gs["modo_geometria"] == OPCOES_MODO_GEOMETRIA_GESSO[0]:
            qr = g2["quadro_ref"]
            xm, ym = 0.5 * (ax0 + ax1), 0.5 * (ay0 + ay1)
            for lbl_o, x_a, y_a, x_b, y_b, val_o in (
                (f"Off N={gs['offset_norte']*100:.0f}cm", xm, ay1, xm, qr[3], gs["offset_norte"]),
                (f"Off S={gs['offset_sul']*100:.0f}cm", xm, ay0, xm, qr[1], gs["offset_sul"]),
                (f"Off L={gs['offset_leste']*100:.0f}cm", ax1, ym, qr[2], ym, gs["offset_leste"]),
                (f"Off O={gs['offset_oeste']*100:.0f}cm", ax0, ym, qr[0], ym, gs["offset_oeste"]),
            ):
                if val_o >= 0.01:
                    fig.add_trace(go.Scatter(
                        x=[x_a, x_b], y=[y_a, y_b], mode="lines+text",
                        line=dict(color="#34d399", width=1.6, dash="dot"),
                        text=["", lbl_o], textposition="middle center",
                        textfont=dict(color="#34d399", size=10),
                        showlegend=False, hoverinfo="skip",
                    ))

    marg = max(0.22, 0.09 * max(ax1 - ax0, ay1 - ay0))
    eh_horiz = "Horizontal" in str(eixo_corte)
    if eh_horiz:
        yc = _safe_float(pos_corte, 0.5 * (ay0 + ay1), ay0, ay1)
        fig.add_trace(go.Scatter(
            x=[ax0 - marg, ax1 + marg], y=[yc, yc], mode="lines+markers+text",
            line=dict(color="#f43f5e", width=2.5, dash="dashdot"),
            marker=dict(size=8, color="#f43f5e", symbol="triangle-up"),
            text=["A", "A'"], textposition="top center",
            textfont=dict(color="#f43f5e", size=12),
            name=f"Corte A-A' (Y={yc:.2f}m)",
        ))
    else:
        xc = _safe_float(pos_corte, 0.5 * (ax0 + ax1), ax0, ax1)
        fig.add_trace(go.Scatter(
            x=[xc, xc], y=[ay0 - marg, ay1 + marg], mode="lines+markers+text",
            line=dict(color="#f43f5e", width=2.5, dash="dashdot"),
            marker=dict(size=8, color="#f43f5e", symbol="triangle-right"),
            text=["A", "A'"], textposition="middle right",
            textfont=dict(color="#f43f5e", size=12),
            name=f"Corte A-A' (X={xc:.2f}m)",
        ))

    fig.update_layout(
        title=dict(text=f"Planta do Forro — {ambiente_nome or 'Geral'} (X: [{ax0:.2f}, {ax1:.2f}] • Y: [{ay0:.2f}, {ay1:.2f}])", font=dict(size=13, color=cor_txt)),
        paper_bgcolor=bg,
        plot_bgcolor=bg,
        font=dict(color=cor_txt),
        xaxis=dict(title="Eixo X (m)", gridcolor=cor_grid, zeroline=False, scaleanchor="y", scaleratio=1),
        yaxis=dict(title="Eixo Y (m)", gridcolor=cor_grid, zeroline=False),
        legend=dict(orientation="h", yanchor="top", y=-0.18, x=0.0, font=dict(size=9.5)),
        margin=dict(l=42, r=18, t=42, b=76),
        height=460,
    )
    return fig


# ==============================================================================
# CORTE / DETALHAMENTO TÉCNICO DO GESSO (COMPLETO OU AMPLIAÇÃO 1:5)
# ==============================================================================

def _coletar_intervalos_corte_1d(poligonos_2d: list, eixo_horiz: bool, pos_corte: float, u_min: float, u_max: float) -> list[tuple[float, float]]:
    if not poligonos_2d:
        return []
    linha = LineString([(u_min - 5.0, pos_corte), (u_max + 5.0, pos_corte)]) if eixo_horiz else LineString([(pos_corte, u_min - 5.0), (pos_corte, u_max + 5.0)])
    segs_raw = []
    for ring in poligonos_2d:
        try:
            pg = Polygon(ring)
            if not pg.is_valid:
                pg = pg.buffer(0)
            inter = pg.intersection(linha)
            if inter.is_empty:
                continue
            geoms = [inter] if inter.geom_type == "LineString" else (list(inter.geoms) if hasattr(inter, "geoms") else [])
            for g in geoms:
                if g.geom_type == "LineString" and g.length > 0.005:
                    coords = list(g.coords)
                    us = [c[0] if eixo_horiz else c[1] for c in coords]
                    a, b = max(u_min, min(us)), min(u_max, max(us))
                    if b - a > 0.005:
                        segs_raw.append((a, b))
        except Exception:
            continue
    if not segs_raw:
        return []
    segs_raw.sort()
    merged = [segs_raw[0]]
    for a, b in segs_raw[1:]:
        if a <= merged[-1][1] + 0.005:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return merged


def _retangulo_plotly(fig: go.Figure, x0: float, y0: float, x1: float, y1: float, fill: str, line_c: str, lw: float = 1.6, nome: str = "", show_leg: bool = False):
    fig.add_trace(go.Scatter(
        x=[x0, x1, x1, x0, x0],
        y=[y0, y0, y1, y1, y0],
        mode="lines",
        fill="toself",
        fillcolor=fill,
        line=dict(color=line_c, width=lw),
        name=nome,
        showlegend=show_leg,
        hoverinfo="name" if nome else "skip",
    ))


def _cota_vertical_plotly(fig: go.Figure, x_cota: float, z0: float, z1: float, texto: str, cor: str = "#38bdf8", x_text_off: float = 0.05):
    if abs(z1 - z0) < 0.003:
        return
    za, zb = min(z0, z1), max(z0, z1)
    fig.add_trace(go.Scatter(
        x=[x_cota, x_cota, None, x_cota - 0.025, x_cota + 0.025, None, x_cota - 0.025, x_cota + 0.025],
        y=[za, zb, None, za, za, None, zb, zb],
        mode="lines",
        line=dict(color=cor, width=1.4),
        showlegend=False,
        hoverinfo="skip",
    ))
    fig.add_annotation(
        x=x_cota + x_text_off,
        y=0.5 * (za + zb),
        text=f"<b>{texto}</b>",
        showarrow=False,
        xanchor="left" if x_text_off >= 0 else "right",
        font=dict(color=cor, size=10.5),
    )


def _cota_horizontal_plotly(fig: go.Figure, u0: float, u1: float, z_cota: float, texto: str, cor: str = "#34d399", y_text_off: float = 0.03):
    if abs(u1 - u0) < 0.005:
        return
    ua, ub = min(u0, u1), max(u0, u1)
    fig.add_trace(go.Scatter(
        x=[ua, ub, None, ua, ua, None, ub, ub],
        y=[z_cota, z_cota, None, z_cota - 0.015, z_cota + 0.015, None, z_cota - 0.015, z_cota + 0.015],
        mode="lines",
        line=dict(color=cor, width=1.4),
        showlegend=False,
        hoverinfo="skip",
    ))
    fig.add_annotation(
        x=0.5 * (ua + ub),
        y=z_cota + y_text_off,
        text=f"<b>{texto}</b>",
        showarrow=False,
        font=dict(color=cor, size=10.5),
    )


def resolver_tem_laje_superior(gs: dict | None, cfg_global: dict | None) -> bool:
    """Resolve se a Laje Superior existe e deve aparecer no detalhamento (respeita projeto e override da peça)."""
    modo_l = str((gs or {}).get("tem_laje_sup_modo") or OPCOES_LAJE_GESSO[0]).strip()
    if modo_l == OPCOES_LAJE_GESSO[1]:
        return True
    if modo_l == OPCOES_LAJE_GESSO[2]:
        return False
    return _safe_bool((cfg_global or {}).get("tem_laje_sup", True), True)


def _chapa_inclinada_poly(x1: float, z1: float, x2: float, z2: float, esp: float) -> list[tuple[float, float]]:
    """Retorna o polígono fechado de uma chapa de gesso (horizontal, vertical ou inclinada) com espessura `esp`."""
    dx, dz = x2 - x1, z2 - z1
    L = math.hypot(dx, dz)
    if L < 1e-4:
        return []
    nx, nz = -dz / L * esp, dx / L * esp
    if nz < 0:
        nx, nz = -nx, -nz
    return [(x1, z1), (x2, z2), (x2 + nx, z2 + nz), (x1 + nx, z1 + nz), (x1, z1)]


def _rect_poly(x0: float, z0: float, x1: float, z1: float) -> list[tuple[float, float]]:
    xa, xb = min(x0, x1), max(x0, x1)
    za, zb = min(z0, z1), max(z0, z1)
    if xb - xa < 1e-4 or zb - za < 1e-4:
        return []
    return [(xa, za), (xb, za), (xb, zb), (xa, zb), (xa, za)]


def construir_secao_detalhe_gesso(gs_in: dict, cfg_global: dict | None = None) -> dict:
    """
    Motor geométrico unificado do Corte / Detalhamento Construtivo do Gesso (1:5 / 1:10).
    Usado simultaneamente pelo gráfico Plotly na aba, pela exportação AutoCAD DXF e pelo Caderno A3 PDF!
    Suporta todos os perfis CAD enviados (Det. 7 Nicho Lateral, Det. 9 Rasgo Duplo, Det. 1 Moldura Dupla / Hall,
    Det. 1 Recorte/Elevação p/ Pendente, Det. 8 Chapas Inclinadas em Escamas, Sancas, Tabica, Cortineiro, Ilha),
    com posicionamento editável das luminárias (ΔX, ΔZ) e ocultação real da Laje Superior quando `tem_laje_sup=False`.
    """
    cfg_g = cfg_global or {}
    gs = normalizar_gesso_complexo(dict(gs_in or {}), cfg_global=cfg_g)
    tem_laje = resolver_tem_laje_superior(gs, cfg_g)

    z_laje = gs["altura_laje"]
    esp_laje = _safe_float(cfg_g.get("espessura_laje_sup"), 0.12, 0.06, 0.40)
    z_forro = gs["altura_forro_principal"]
    z_inf = gs["altura_z"]
    esp = gs["espessura_placa"]
    h_abert = gs["altura_abertura_luz"]
    h_test = gs["altura_testeira"]
    h_test_dir = gs["altura_testeira_dir"]
    larg_s = gs["largura_sanca"]
    larg_r = gs["largura_rasgo_luz"]
    aba_led = gs["largura_aba_led"]
    tipo = gs["tipo_gesso"]
    tem_led = gs["tem_led_indireto"]
    tipo_lum = gs["tipo_luminaria_interna"]
    dx_lum = gs["desloc_lum_x_cm"] / 100.0
    dz_lum = gs["pos_lum_z_cm"] / 100.0
    dx_lum2 = gs["desloc_lum2_x_cm"] / 100.0
    dz_lum2 = gs["pos_lum2_z_cm"] / 100.0
    r_lum = max(0.008, (gs["diam_lum_cm"] / 100.0) * 0.5)
    tem_forro_tec = gs["tem_forro_tecnico"]
    z_forro_tec = gs["altura_forro_tecnico"]
    if tem_laje:
        z_forro_tec = min(z_forro_tec, z_laje - esp - 0.03)
    z_teto_topo = z_laje if tem_laje else max(z_forro_tec + 0.14, max(z_forro, z_inf) + h_test + h_abert + 0.18)

    off_ex = gs["offset_norte"] if gs["lado_norte"] else (
        gs["offset_leste"] if gs["lado_leste"] else (
            gs["offset_sul"] if gs["lado_sul"] else gs["offset_oeste"]
        )
    )
    if gs["modo_geometria"] == OPCOES_MODO_GEOMETRIA_GESSO[2]:
        off_ex = gs["offset_poligono_m"]
    off_ex = max(0.0, min(1.50, off_ex))

    paredes: list[tuple[float, float, float, float]] = []
    chapas: list[dict] = []       # {"pts": [...], "grupo": "gesso"|"forro_tec"|"estrutura"}
    luminarias: list[dict] = []   # {"tipo", "x", "z", "raio", "larg", "alt", "z_topo", "ang_deg", "label", "facho"}
    tirantes: list[tuple[tuple[float, float], tuple[float, float]]] = []
    cotas_h: list[tuple[float, float, float, str, str]] = []
    cotas_v: list[tuple[float, float, float, str, str, str]] = []
    niveis: list[tuple[float, str, str]] = []

    def _add_chapa(x0, z0, x1, z1, grupo="gesso"):
        pl = _rect_poly(x0, z0, x1, z1)
        if pl:
            chapas.append({"pts": pl, "grupo": grupo})

    dir_led_baixo = "Baixo" in str(gs.get("direcao_fita_led") or "")

    def _add_lum_item(x_c: float, z_c: float, z_topo_ref: float, label: str = "", facho=None, tp_ov: str | None = None, larg_ov: float | None = None, ang_deg: float = 0.0):
        tp = tp_ov or tipo_lum
        if tp == "Nenhuma" or (not tem_led and tp_ov is None):
            return
        if tp == "Luminária Pendente":
            cabo_l = gs["altura_cabo_pendente_m"]
            z_cup = z_topo_ref - cabo_l
            luminarias.append({
                "tipo": "pendente", "x": x_c, "z": z_cup, "z_topo": z_topo_ref,
                "larg": gs["diam_pendente_m"], "alt": max(0.10, gs["diam_pendente_m"] * 0.65),
                "raio": r_lum, "ang_deg": 0.0, "label": label or "Luminária Pendente", "facho": None, "facho_360": False,
            })
        elif tp == "Painel Luminoso Embutido (Plafon)":
            luminarias.append({
                "tipo": "plafon", "x": x_c, "z": z_c, "z_topo": z_topo_ref,
                "larg": larg_ov if larg_ov is not None else (gs["largura_plafon_cm"] / 100.0),
                "alt": max(0.025, esp * 1.8), "raio": r_lum, "ang_deg": ang_deg,
                "label": label or "Painel Luminoso (Plafon)", "facho": None, "facho_360": False,
            })
        elif tp == "Spot Embutido":
            f_sp = [(x_c, z_c), (x_c - 0.12, z_c - 0.20), (x_c + 0.12, z_c - 0.20)]
            luminarias.append({
                "tipo": "spot", "x": x_c, "z": z_c, "z_topo": z_topo_ref,
                "larg": max(0.07, r_lum * 3.0), "alt": 0.03, "raio": r_lum, "ang_deg": ang_deg,
                "label": label or "Spot Embutido", "facho": f_sp, "facho_360": False,
            })
        elif tp == "Tubular de LED / Fluorescente":
            # Emissão radial 360° em torno do tubo LED!
            r_glow = max(0.075, min(0.16, r_lum * 5.2))
            luminarias.append({
                "tipo": "tubular", "x": x_c, "z": z_c, "z_topo": z_topo_ref,
                "larg": r_lum * 2.0, "alt": r_lum * 2.0, "raio": r_lum, "raio_360": r_glow, "ang_deg": 0.0,
                "label": label or "Tubular de LED (360°)", "facho": None, "facho_360": True,
            })
        else:
            # Fita LED: cone direcional estritamente PARA CIMA ou PARA BAIXO!
            h_cone = max(0.10, min(0.20, abs(z_topo_ref - z_c) if not dir_led_baixo else 0.16))
            w_cone = h_cone * 0.78
            if dir_led_baixo:
                f_dir = [(x_c - 0.012, z_c), (x_c + 0.012, z_c), (x_c + w_cone, z_c - h_cone), (x_c - w_cone, z_c - h_cone)]
                lbl_d = label or f"Fita LED ↓ Baixo ({gs['potencia_led_w_m']:.0f}W/m)"
            else:
                z_top_c = min(z_topo_ref, z_c + h_cone) if z_topo_ref > z_c + 0.03 else (z_c + h_cone)
                f_dir = [(x_c - 0.012, z_c), (x_c + 0.012, z_c), (x_c + w_cone, z_top_c), (x_c - w_cone, z_top_c)]
                lbl_d = label or f"Fita LED ↑ Cima ({gs['potencia_led_w_m']:.0f}W/m)"
            luminarias.append({
                "tipo": "fita_led", "x": x_c, "z": z_c, "z_topo": z_topo_ref,
                "larg": max(0.022, r_lum * 2.0), "alt": max(0.014, r_lum * 1.2), "raio": r_lum, "ang_deg": 0.0,
                "direcao": "baixo" if dir_led_baixo else "cima",
                "label": lbl_d, "facho": f_dir, "facho_360": False,
            })

    x_par_esq = -0.15
    x_fim = 0.90
    tem_parede_esq = True

    # ==========================================================================
    # PERFIL 1: NICHO ILUMINADO LATERAL (DETALHE 7 — image_1e483d.png)
    # ==========================================================================
    if "Det. 7" in tipo or ("Invertida" in tipo and gs["fechar_nicho_interno"]):
        larg_n = gs["largura_nicho_led"]
        x_rasgo_0 = off_ex
        x_rasgo_1 = off_ex + larg_r
        x_div = x_rasgo_1 + esp + larg_n
        x_fim = max(0.85, x_div + 0.35)
        z_tec = max(z_inf + esp + h_test + h_abert, z_forro_tec if tem_forro_tec else (z_inf + esp + h_test + h_abert))
        if tem_laje:
            z_tec = min(z_tec, z_laje - esp - 0.02)

        # Forro Técnico Superior (Passagem de Instalações)
        if tem_forro_tec:
            _add_chapa(0.0, z_tec, x_fim, z_tec + esp, "forro_tec")
            niveis.append((z_tec, f"Forro Técnico +{z_tec:.2f}m", "#67e8f9"))
        # Trecho colado na parede se offset > 0
        if off_ex > 0.008:
            _add_chapa(0.0, z_forro, off_ex, z_forro + esp, "gesso")
            _add_chapa(off_ex - esp, z_forro, off_ex, z_tec, "gesso")
        # Rebaixo gesso padrão + Testeira + Divisória vertical de fechamento do nicho!
        _add_chapa(x_rasgo_1, z_inf, x_fim, z_inf + esp, "gesso")
        _add_chapa(x_rasgo_1, z_inf + esp, x_rasgo_1 + esp, min(z_tec, z_inf + esp + h_test), "gesso")
        _add_chapa(x_div, z_inf + esp, x_div + esp, z_tec, "gesso")

        # Luminária (Tubular LED / Fita LED) dentro do berço fechado — ajustável em ΔX e ΔZ!
        xl_base = 0.5 * (x_rasgo_1 + esp + x_div)
        zl_base = z_inf + esp + dz_lum
        xl_ef = max(x_rasgo_0 + 0.015, min(x_div - 0.01, xl_base + dx_lum))
        zl_ef = max(z_inf + esp + 0.008, min(z_tec - 0.01, zl_base))
        facho = [(x_rasgo_0 + 0.01, z_tec), (xl_ef, zl_ef), (x_rasgo_0 + 0.01, z_inf - 0.05)]
        _add_lum_item(xl_ef, zl_ef, z_tec, facho=facho)

        if off_ex > 0.008:
            cotas_h.append((0.0, off_ex, z_inf - 0.055, f"Off {off_ex*100:.1f}cm", "#34d399"))
        cotas_h.append((x_rasgo_0, x_rasgo_1, z_inf - 0.095, f"Recuo {larg_r*100:.1f}cm", "#f43f5e"))
        cotas_h.append((x_rasgo_1 + esp, x_div, z_tec - 0.035, f"Nicho {larg_n*100:.1f}cm", "#38bdf8"))
        cotas_v.append((x_rasgo_1 - 0.04, z_inf, z_inf + esp + h_test, f"Test. {h_test*100:.1f}cm", "#fb923c", "esq"))
        cotas_v.append((x_rasgo_1 - 0.04, z_inf + esp + h_test, z_tec, f"Abert. {max(0.0, z_tec - (z_inf + esp + h_test))*100:.1f}cm", "#fde047", "esq"))

    # ==========================================================================
    # PERFIL 2: RASGO CENTRAL DUPLO C/ BERÇOS LATERAIS (DETALHE 9 — image_1e487d.png)
    # ==========================================================================
    elif "Det. 9" in tipo or "Berços Laterais" in tipo:
        b_esq = gs["largura_berco_esq"]
        b_dir = gs["largura_berco_dir"]
        x_b0 = max(0.28, off_ex + 0.25)
        x_r0 = x_b0 + esp + b_esq
        x_r1 = x_r0 + esp + larg_r
        x_b1 = x_r1 + esp + b_dir
        x_fim = x_b1 + esp + 0.35
        h_caixa = max(h_test + h_abert, h_test_dir + h_abert, 0.12)
        z_topo_cx = z_inf + esp + h_caixa
        if tem_laje:
            z_topo_cx = min(z_topo_cx, z_laje - esp - 0.02)

        # Forro esquerdo e direito (Rebaixo Teto Padrão)
        _add_chapa(0.0, z_inf, x_r0 + esp, z_inf + esp, "gesso")
        _add_chapa(x_r1, z_inf, x_fim, z_inf + esp, "gesso")
        # Caixa elevada sobre o rasgo + 2 berços laterais
        _add_chapa(x_b0, z_inf + esp, x_b0 + esp, z_topo_cx, "gesso")
        _add_chapa(x_b1, z_inf + esp, x_b1 + esp, z_topo_cx, "gesso")
        _add_chapa(x_b0, z_topo_cx, x_b1 + esp, z_topo_cx + esp, "gesso")
        # Duas testeiras internas (esquerda e direita)
        _add_chapa(x_r0, z_inf + esp, x_r0 + esp, min(z_topo_cx - 0.01, z_inf + esp + h_test), "gesso")
        _add_chapa(x_r1, z_inf + esp, x_r1 + esp, min(z_topo_cx - 0.01, z_inf + esp + h_test_dir), "gesso")

        # Luminária 1 (Berço Esquerdo) e Luminária 2 (Berço Direito) — ambas ajustáveis!
        xl1 = max(x_b0 + esp + 0.01, min(x_r1 - 0.01, 0.5 * (x_b0 + esp + x_r0) + dx_lum))
        zl1 = max(z_inf + esp + 0.008, min(z_topo_cx - 0.01, z_inf + esp + dz_lum))
        xl2 = max(x_r0 + esp + 0.01, min(x_b1 - 0.01, 0.5 * (x_r1 + esp + x_b1) + dx_lum2))
        zl2 = max(z_inf + esp + 0.008, min(z_topo_cx - 0.01, z_inf + esp + dz_lum2))
        _add_lum_item(xl1, zl1, z_topo_cx, label=f"{tipo_lum} (Esq.)")
        _add_lum_item(xl2, zl2, z_topo_cx, label=f"{tipo_lum} (Dir.)")

        cotas_h.append((x_b0 + esp, x_r0, z_inf - 0.08, f"Berço E {b_esq*100:.0f}cm", "#34d399"))
        cotas_h.append((x_r0 + esp, x_r1, z_inf - 0.08, f"Rasgo {larg_r*100:.0f}cm", "#f43f5e"))
        cotas_h.append((x_r1 + esp, x_b1, z_inf - 0.08, f"Berço D {b_dir*100:.0f}cm", "#34d399"))
        cotas_v.append((0.5 * (x_r0 + x_r1), z_inf + esp, z_inf + esp + h_test, f"Test. {h_test*100:.1f}cm", "#fb923c", "dir"))
        cotas_v.append((x_b1 + esp + 0.04, z_inf + esp, z_topo_cx, f"Prof. {h_caixa*100:.1f}cm", "#38bdf8", "dir"))

    # ==========================================================================
    # PERFIL 3: MOLDURA SUSPENSA DUPLA / CALHA EM T (DET. 1 — image_1e9ab7 & 1e9a35)
    # ==========================================================================
    elif "Det. 1 — Hall" in tipo or "Moldura Suspensa" in tipo:
        qtd_m = gs["qtd_molduras"]
        w_m = max(0.12, larg_s)
        vao_m = gs["vao_entre_molduras"]
        vao_lat = gs["vao_moldura_rebaixo"]
        x_cur = max(0.12, off_ex)
        z_tec = max(z_inf + esp + h_test + h_abert, z_forro_tec if tem_forro_tec else (z_inf + esp + h_test + h_abert))
        if tem_laje:
            z_tec = min(z_tec, z_laje - esp - 0.02)

        x_m_fim = x_cur + qtd_m * w_m + max(0, qtd_m - 1) * vao_m
        x_reb_ini = x_m_fim + vao_lat
        x_fim = x_reb_ini + (0.35 if gs["rebaixo_lateral_ativo"] else 0.12)

        # Forro Técnico Superior (Passagem de Instalações)
        x_tec_ini = x_cur + w_m * 0.5 if off_ex > 0.05 else 0.0
        _add_chapa(x_tec_ini, z_tec, x_fim, z_tec + esp, "forro_tec")
        niveis.append((z_tec, f"Forro Técnico +{z_tec:.2f}m", "#67e8f9"))

        if off_ex > 0.01:
            cotas_h.append((0.0, x_cur, z_inf - 0.08, f"Vão {x_cur*100:.0f}cm", "#34d399"))

        for im in range(qtd_m):
            xm0 = x_cur + im * (w_m + vao_m)
            xm1 = xm0 + w_m
            xm_mid = 0.5 * (xm0 + xm1)
            # Base horizontal + duas abas laterais verticais
            _add_chapa(xm0, z_inf, xm1, z_inf + esp, "gesso")
            _add_chapa(xm0, z_inf + esp, xm0 + esp, min(z_tec - 0.01, z_inf + esp + h_test), "gesso")
            _add_chapa(xm1 - esp, z_inf + esp, xm1, min(z_tec - 0.01, z_inf + esp + h_test), "gesso")
            # Haste vertical central de sustentação até o forro técnico
            if gs["tem_haste_central"]:
                _add_chapa(xm_mid - esp * 0.5, z_inf + esp, xm_mid + esp * 0.5, z_tec, "gesso")
                # Duas fitas/tubulares de LED (uma em cada calha da moldura)
                x_l1 = max(xm0 + esp + 0.008, min(xm_mid - esp * 0.5 - 0.008, 0.5 * (xm0 + esp + xm_mid - esp * 0.5) + dx_lum))
                x_l2 = max(xm_mid + esp * 0.5 + 0.008, min(xm1 - esp - 0.008, 0.5 * (xm_mid + esp * 0.5 + xm1 - esp) + dx_lum2))
                z_l1 = max(z_inf + esp + 0.008, min(z_tec - 0.01, z_inf + esp + dz_lum))
                z_l2 = max(z_inf + esp + 0.008, min(z_tec - 0.01, z_inf + esp + dz_lum2))
                _add_lum_item(x_l1, z_l1, z_tec, label=f"LED M{im+1}-E")
                _add_lum_item(x_l2, z_l2, z_tec, label=f"LED M{im+1}-D")
            else:
                x_lc = max(xm0 + esp + 0.01, min(xm1 - esp - 0.01, xm_mid + dx_lum))
                z_lc = max(z_inf + esp + 0.008, min(z_tec - 0.01, z_inf + esp + dz_lum))
                _add_lum_item(x_lc, z_lc, z_tec, label=f"LED M{im+1}")

            cotas_h.append((xm0, xm1, z_inf - 0.08, f"Mold. {w_m*100:.0f}cm", "#38bdf8"))
            if im < qtd_m - 1:
                cotas_h.append((xm1, xm1 + vao_m, z_inf - 0.08, f"Vão {vao_m*100:.0f}cm", "#f43f5e"))
                if im == 0 and gs["tem_pendente_central"]:
                    xp_c = xm1 + vao_m * 0.5 + (gs["desloc_pendente_x_cm"] / 100.0)
                    _add_lum_item(xp_c, z_tec - gs["altura_cabo_pendente_m"], z_tec, label="Luminária Pendente", tp_ov="Luminária Pendente")

        # Rebaixo lateral do ambiente (ex: +5cm ou +10cm acima da moldura)
        if gs["rebaixo_lateral_ativo"]:
            z_reb = min(z_tec - esp - 0.02, z_inf + gs["desnivel_rebaixo_lateral"])
            _add_chapa(x_reb_ini, z_reb, x_fim, z_reb + esp, "gesso")
            _add_chapa(x_reb_ini, z_reb + esp, x_reb_ini + esp, min(z_tec, z_reb + esp + h_test), "gesso")
            cotas_h.append((x_m_fim, x_reb_ini, z_inf - 0.08, f"{vao_lat*100:.0f}cm", "#34d399"))
            if abs(z_reb - z_inf) >= 0.01:
                niveis.append((z_reb, f"Rebaixo Apto +{z_reb:.2f}m", "#a78bfa"))

        cotas_v.append((x_m_fim + 0.03, z_inf, z_inf + esp + h_test, f"Aba {h_test*100:.0f}cm", "#fb923c", "dir"))
        cotas_v.append((x_m_fim + 0.03, z_inf + esp + h_test, z_tec, f"Vão {max(0.0, z_tec - (z_inf + esp + h_test))*100:.0f}cm", "#fde047", "dir"))

    # ==========================================================================
    # PERFIL 4: RECORTE / ELEVAÇÃO NO GESSO P/ PENDENTE (DET. 1 — image_1e9a79.png)
    # ==========================================================================
    elif "Elevação" in tipo or "Pendente" in tipo:
        tem_parede_esq = False
        w_nicho = max(0.15, larg_r)
        h_elev = gs["altura_elevacao_m"]
        x_n0 = 0.35
        x_n1 = x_n0 + w_nicho
        x_fim = x_n1 + 0.35
        z_elev = z_inf + h_elev
        z_tec = max(z_elev + esp + 0.14, z_forro_tec if tem_forro_tec else (z_elev + esp + 0.14))
        if tem_laje:
            z_tec = min(z_tec, z_laje - esp - 0.02)

        # Caixões esquerdo e direito (Rebaixo Pé-Direito Atual)
        _add_chapa(0.0, z_inf, x_n0, z_inf + esp, "gesso")
        _add_chapa(x_n1, z_inf, x_fim, z_inf + esp, "gesso")
        _add_chapa(x_n0 - esp, z_inf + esp, x_n0, z_tec, "gesso")
        _add_chapa(x_n1, z_inf + esp, x_n1 + esp, z_tec, "gesso")
        if tem_forro_tec:
            _add_chapa(0.0, z_tec, x_n0, z_tec + esp, "forro_tec")
            _add_chapa(x_n1, z_tec, x_fim, z_tec + esp, "forro_tec")
        # Chapa elevada central (+5cm em relação ao pé-direito atual)
        _add_chapa(x_n0, z_elev, x_n1, z_elev + esp, "gesso")
        niveis.append((z_elev, f"Elevação +{z_elev:.2f}m (+{h_elev*100:.0f}cm)", "#67e8f9"))

        # Luminária Pendente (ou tipo escolhido) fixada no centro da chapa elevada — ajustável!
        xp = max(x_n0 + 0.03, min(x_n1 - 0.03, 0.5 * (x_n0 + x_n1) + dx_lum))
        _add_lum_item(xp, z_elev, z_elev, label="Luminária Pendente", tp_ov=tipo_lum if tipo_lum != "Nenhuma" else "Nenhuma")

        cotas_h.append((x_n0, x_n1, z_inf - 0.09, f"Recorte {w_nicho*100:.0f}cm", "#f43f5e"))
        cotas_v.append((0.5 * (x_n0 + x_n1) + 0.08, z_inf, z_elev, f"Elev. {h_elev*100:.0f}cm", "#fb923c", "dir"))

    # ==========================================================================
    # PERFIL 5: CHAPAS INCLINADAS EM ESCAMAS C/ PLAFON (DET. 8 — image_1e485e.png)
    # ==========================================================================
    elif "Escamas" in tipo or "Inclinadas" in tipo:
        tem_parede_esq = False
        n_esc = gs["qtd_escamas"]
        w_esc = gs["largura_escama"]
        h_rec = gs["altura_recorte_escamas"]
        deg_b = gs["degrau_base_escama"]
        x_ini = 0.25
        x_fim = x_ini + n_esc * w_esc + 0.25
        z_tec = z_inf + esp + h_rec
        if tem_laje:
            z_tec = min(z_tec, z_laje - esp - 0.02)

        # Rebaixo existente à esquerda e à direita + tampa superior
        _add_chapa(0.0, z_inf, x_ini, z_inf + esp, "gesso")
        _add_chapa(x_ini - esp, z_inf + esp, x_ini, min(z_tec - 0.01, z_inf + esp + h_test), "gesso")
        _add_chapa(x_ini + n_esc * w_esc, z_inf, x_fim, z_inf + esp, "gesso")
        _add_chapa(x_ini - 0.10, z_tec, x_fim, z_tec + esp, "forro_tec")
        _add_chapa(x_ini - 0.10, z_inf + esp, x_ini - 0.10 + esp, z_tec, "gesso")
        _add_chapa(x_ini + n_esc * w_esc, z_inf + esp, x_ini + n_esc * w_esc + esp, z_tec, "gesso")

        # Chapas inclinadas em escama (da esquerda-topo para direita-baixo)
        for ie in range(n_esc):
            xe0 = x_ini + ie * w_esc - (0.08 if ie == 0 else 0.08)
            xe1 = x_ini + (ie + 1) * w_esc
            ze_top = z_tec - 0.03
            ze_bot = z_inf + esp + deg_b
            pl_inc = _chapa_inclinada_poly(xe0, ze_top, xe1, ze_bot, esp)
            if pl_inc:
                chapas.append({"pts": pl_inc, "grupo": "gesso"})
            # Montante vertical de sustentação na transição da escama
            if ie > 0:
                x_mont = x_ini + ie * w_esc - 0.08
                _add_chapa(x_mont, ze_bot, x_mont + esp, z_tec, "gesso")
            # Aba de arremate na extremidade inferior da escama (exceto última encostada na borda)
            if ie < n_esc - 1:
                _add_chapa(xe1 - esp, ze_bot, xe1, min(z_tec - 0.01, ze_bot + h_test), "gesso")

            # Painel Luminoso Embutido (Plafon) inclinado na escama escolhida!
            if (ie + 1) == gs["escama_plafon_idx"] and tem_led and tipo_lum != "Nenhuma":
                t_pos = max(0.20, min(0.80, 0.50 + (dx_lum / max(0.20, w_esc))))
                xp_pl = xe0 + t_pos * (xe1 - xe0)
                zp_pl = ze_top + t_pos * (ze_bot - ze_top) + (dz_lum - 0.03)
                ang_inc = math.degrees(math.atan2(ze_bot - ze_top, xe1 - xe0))
                _add_lum_item(xp_pl, zp_pl, z_tec, label="Painel Luminoso (Plafon)", tp_ov=tipo_lum, ang_deg=ang_inc)

            cotas_h.append((x_ini + ie * w_esc, x_ini + (ie + 1) * w_esc, z_inf - 0.09, f"{w_esc*100:.0f}cm", "#38bdf8"))

        cotas_v.append((x_ini - 0.04, z_inf + esp, z_tec, f"Rec. {h_rec*100:.0f}cm", "#fb923c", "esq"))
        cotas_v.append((x_ini + n_esc * w_esc + 0.04, z_inf + esp, z_inf + esp + deg_b, f"{deg_b*100:.0f}cm", "#fde047", "dir"))

    # ==========================================================================
    # PERFIL 6: SANCA INVERTIDA / CORTINEIRO / TABICA (CLÁSSICO COM LUMINÁRIA AJUSTÁVEL)
    # ==========================================================================
    elif "Invertida" in tipo or "Cortineiro" in tipo or "Tabica" in tipo:
        x_rasgo_0 = off_ex
        x_rasgo_1 = off_ex + larg_r
        x_fim = max(0.85, off_ex + max(larg_s, larg_r) + 0.42)
        z_topo_r = min(z_teto_topo, max(z_inf, z_forro) + h_abert + h_test)
        if tem_forro_tec:
            _add_chapa(0.0, z_forro_tec, x_fim, z_forro_tec + esp, "forro_tec")
            niveis.append((z_forro_tec, f"Forro Técnico +{z_forro_tec:.2f}m", "#67e8f9"))

        if off_ex > 0.008:
            _add_chapa(0.0, z_forro, off_ex, z_forro + esp, "gesso")
            _add_chapa(off_ex - esp, z_forro, off_ex, min(z_teto_topo, z_forro + h_abert + h_test), "gesso")

        _add_chapa(x_rasgo_1, z_inf, x_fim, z_inf + esp, "gesso")
        _add_chapa(x_rasgo_1, z_inf + esp, x_rasgo_1 + esp, min(z_teto_topo, z_inf + esp + h_test), "gesso")
        if abs(z_forro - z_inf) > 0.008 and larg_s > larg_r + 0.02:
            x_deg = off_ex + larg_s
            _add_chapa(x_deg, z_inf + esp, x_deg + esp, z_forro + esp, "gesso")
            _add_chapa(x_deg, z_forro, x_fim, z_forro + esp, "gesso")

        xl_ef = max(x_rasgo_0 + 0.012, min(x_fim - 0.05, (x_rasgo_1 - min(0.025, larg_r * 0.25)) + dx_lum))
        zl_ef = max(z_inf + esp + 0.008, min(z_teto_topo - 0.015, z_inf + esp + dz_lum))
        facho = [(x_rasgo_0 + 0.01, z_topo_r), (xl_ef, zl_ef), (x_rasgo_0 + 0.01, z_inf - 0.05)]
        _add_lum_item(xl_ef, zl_ef, z_forro_tec if tem_forro_tec else z_teto_topo, facho=facho)

        if off_ex > 0.008:
            cotas_h.append((0.0, off_ex, z_inf - 0.055, f"Off {off_ex*100:.1f}cm", "#34d399"))
        cotas_h.append((x_rasgo_0, x_rasgo_1, z_inf - 0.105, f"Rasgo {larg_r*100:.1f}cm", "#f43f5e"))
        cotas_v.append((x_rasgo_1 + 0.05, z_inf, z_inf + esp + h_test, f"Test. {h_test*100:.1f}cm", "#fb923c", "dir"))

    # ==========================================================================
    # PERFIL 7: SANCA ABERTA (LUZ INDIRETA VOLTADA AO CENTRO)
    # ==========================================================================
    elif "Aberta" in tipo:
        xs0, xs1 = off_ex, off_ex + larg_s
        x_fim = max(0.88, xs1 + 0.42)
        _add_chapa(xs0, z_inf, xs1, z_inf + esp, "gesso")
        _add_chapa(xs1 - esp, z_inf + esp, xs1, min(z_forro - 0.01, z_inf + esp + h_test), "gesso")
        _add_chapa(0.0, z_forro, x_fim, z_forro + esp, "gesso")

        xl_ef = max(xs0 + 0.015, min(xs1 - esp - 0.01, (xs1 - esp - min(0.025, aba_led * 0.4)) + dx_lum))
        zl_ef = max(z_inf + esp + 0.008, min(z_forro - 0.01, z_inf + esp + dz_lum))
        facho = [(xl_ef, zl_ef), (xs1 + 0.25, z_forro), (xs1 - 0.02, z_forro)]
        _add_lum_item(xl_ef, zl_ef, z_forro, facho=facho)

        if off_ex > 0.008:
            cotas_h.append((0.0, xs0, z_inf - 0.055, f"Off {off_ex*100:.1f}cm", "#34d399"))
        cotas_h.append((xs0, xs1, z_inf - 0.105, f"Sanca {larg_s*100:.1f}cm", "#38bdf8"))
        cotas_v.append((xs1 + 0.04, z_inf + esp + h_test, z_forro, f"Abert. {max(0.0, z_forro - (z_inf + esp + h_test))*100:.1f}cm", "#fde047", "dir"))
        cotas_v.append((xs1 + 0.20, z_inf, z_forro, f"Reb. {(z_forro - z_inf)*100:.1f}cm", "#fb923c", "dir"))

    # ==========================================================================
    # PERFIL 8: ILHA FLUTUANTE
    # ==========================================================================
    elif "Ilha" in tipo or "Flutuante" in tipo:
        xi0 = max(0.18, off_ex)
        x_fim = max(0.90, xi0 + larg_s + 0.35)
        xi1 = x_fim - 0.06
        _add_chapa(0.0, z_forro, x_fim, z_forro + esp, "gesso")
        _add_chapa(xi0, z_inf, xi1, z_inf + max(esp, 0.035), "gesso")
        _add_chapa(xi0 + aba_led, z_inf + max(esp, 0.035), xi1, z_forro, "estrutura")
        xl_ef = max(0.02, min(xi0 + aba_led - 0.01, xi0 + aba_led * 0.5 + dx_lum))
        zl_ef = max(z_inf + max(esp, 0.035) + 0.008, min(z_forro - 0.01, z_inf + max(esp, 0.035) + dz_lum))
        _add_lum_item(xl_ef, zl_ef, z_forro)
        cotas_h.append((0.0, xi0, z_inf - 0.08, f"Afast. {xi0*100:.1f}cm", "#34d399"))
        cotas_v.append((xi0 - 0.04, z_inf, z_forro, f"Reb. {(z_forro - z_inf)*100:.1f}cm", "#fb923c", "esq"))

    # ==========================================================================
    # PERFIL 9: SANCA FECHADA OU RASGO/CANALETA EMBUTIDA
    # ==========================================================================
    else:
        xs0, xs1 = off_ex, off_ex + larg_s
        x_fim = max(0.85, xs1 + 0.38)
        if "Canaleta" in tipo or "Rasgo" in tipo:
            _add_chapa(0.0, z_forro, xs0, z_forro + esp, "gesso")
            _add_chapa(xs1, z_forro, x_fim, z_forro + esp, "gesso")
            z_tc = min(z_teto_topo - esp, z_forro + h_abert)
            _add_chapa(xs0 - esp, z_forro, xs0, z_tc, "gesso")
            _add_chapa(xs1, z_forro, xs1 + esp, z_tc, "gesso")
            _add_chapa(xs0 - esp, z_tc, xs1 + esp, z_tc + esp, "gesso")
            xl_ef = max(xs0 + 0.01, min(xs1 - 0.01, 0.5 * (xs0 + xs1) + dx_lum))
            zl_ef = max(z_forro + 0.01, min(z_tc - 0.008, z_forro + dz_lum))
            _add_lum_item(xl_ef, zl_ef, z_tc)
            cotas_h.append((xs0, xs1, z_forro - 0.08, f"Rasgo {larg_s*100:.1f}cm", "#f43f5e"))
            cotas_v.append((xs1 + 0.05, z_forro, z_tc, f"Prof. {h_abert*100:.1f}cm", "#fde047", "dir"))
        else:
            _add_chapa(xs0, z_inf, xs1, z_forro + esp, "gesso")
            _add_chapa(xs1, z_forro, x_fim, z_forro + esp, "gesso")
            cotas_h.append((xs0, xs1, z_inf - 0.08, f"Larg. {larg_s*100:.1f}cm", "#38bdf8"))
            cotas_v.append((xs1 + 0.05, z_inf, z_forro, f"Reb. {(z_forro - z_inf)*100:.1f}cm", "#fb923c", "dir"))

    # Peças de gesso extras (Modo Livre CAD)
    for ce in gs.get("chapas_extras_corte") or []:
        if not isinstance(ce, dict):
            continue
        cx1 = _safe_float(ce.get("x1"), 0.0)
        cz1 = _safe_float(ce.get("z1"), z_inf)
        cx2 = _safe_float(ce.get("x2"), cx1 + 0.20)
        cz2 = _safe_float(ce.get("z2"), cz1)
        cesp = _safe_float(ce.get("esp_cm"), esp * 100.0, 0.5, 15.0) / 100.0
        pl_e = _chapa_inclinada_poly(cx1, cz1, cx2, cz2, cesp)
        if pl_e:
            chapas.append({"pts": pl_e, "grupo": "gesso"})
            x_fim = max(x_fim, max(cx1, cx2) + 0.15)

    # Luminárias extras livres no corte
    for le in gs.get("luminarias_extras_corte") or []:
        if not isinstance(le, dict):
            continue
        lx = _safe_float(le.get("x"), 0.25)
        lz = _safe_float(le.get("z"), z_inf + 0.04)
        ltp = str(le.get("tipo") or "Fita LED")
        llarg = _safe_float(le.get("larg_cm"), 4.0, 1.0, 100.0) / 100.0
        _add_lum_item(lx, lz, z_forro_tec if tem_forro_tec else z_teto_topo, label=ltp, tp_ov=ltp, larg_ov=llarg)
        x_fim = max(x_fim, lx + 0.15)

    # Calcula limites verticais reais considerando pendentes!
    z_min_lums = min([l["z"] - l["alt"] for l in luminarias], default=min(z_inf, z_forro))
    z_bot_view = min(z_inf, z_forro, z_min_lums) - 0.18
    z_top_view = (z_laje + esp_laje + 0.07) if tem_laje else (max(z_teto_topo, max([p[1] for ch in chapas for p in ch["pts"]], default=z_forro)) + 0.12)

    if tem_parede_esq:
        paredes.append((x_par_esq, z_bot_view, 0.0, (z_laje + esp_laje) if tem_laje else z_top_view))

    laje_rect = (x_par_esq if tem_parede_esq else 0.0, z_laje, x_fim, z_laje + esp_laje) if tem_laje else None

    # Tirante F530 apenas quando existe teto/laje acima
    x_tir = min(x_fim - 0.12, max(0.30, x_fim * 0.72))
    z_tir_base = max(z_inf, z_forro) + esp
    z_tir_top = z_laje if tem_laje else z_top_view - 0.02
    if z_tir_top > z_tir_base + 0.04:
        tirantes.append(((x_tir, z_tir_base), (x_tir, z_tir_top)))

    if tem_laje:
        niveis.append((z_laje, f"Laje +{z_laje:.2f}m", "#cbd5e1"))
        cotas_v.append((x_fim + 0.04, z_inf, z_laje, f"Laje-Sanca {(z_laje - z_inf)*100:.1f}cm", "#38bdf8", "dir"))
    else:
        niveis.append((z_top_view - 0.03, "Sem Laje Superior (Cobertura / Telhado)", "#94a3b8"))

    # Deduplica níveis Z próximos para NUNCA sobrepor texto!
    if abs(z_forro - z_inf) < 0.01:
        niveis.append((z_inf, f"Forro / Sanca +{z_inf:.2f}m (ch. {esp*100:.1f}cm)", "#facc15"))
    else:
        niveis.append((z_forro, f"Forro +{z_forro:.2f}m (ch. {esp*100:.1f}cm)", "#38bdf8"))
        niveis.append((z_inf, f"Sanca +{z_inf:.2f}m", "#facc15"))

    niveis_dedup = []
    for zv, lb, co in sorted(niveis, key=lambda t: t[0], reverse=True):
        if not any(abs(zv - zn) < 0.025 for zn, _, _ in niveis_dedup):
            niveis_dedup.append((zv, lb, co))

    return {
        "gs": gs,
        "tem_laje": tem_laje,
        "paredes": paredes,
        "laje": laje_rect,
        "chapas": chapas,
        "luminarias": luminarias,
        "tirantes": tirantes,
        "cotas_h": cotas_h,
        "cotas_v": cotas_v,
        "niveis": niveis_dedup,
        "x_min": (x_par_esq if tem_parede_esq else -0.05),
        "x_max": x_fim,
        "z_min": z_bot_view,
        "z_max": z_top_view,
    }


def criar_figura_corte_detalhamento_gesso(
    dados: dict,
    cfg_global: dict,
    ambiente_nome: str,
    gs_alvo: dict | None = None,
    eixo_corte: str = "Horizontal (Eixo X)",
    pos_corte: float | None = None,
    modo_zoom: str = "Ampliação 1:5 (Detalhe da Sanca)",
    fundo_escuro: bool = True,
) -> go.Figure:
    """
    Gera o Corte / Detalhamento Técnico do Gesso para o ambiente selecionado:
    - Respeita `tem_laje_sup` (quando sem laje superior, NÃO desenha laje nem cotas de laje!);
    - Renderiza todos os perfis CAD (Det. 7, Det. 9, Det. 1 Moldura Dupla, Det. 1 Elevação, Det. 8 Escamas, etc.)
      e luminárias ajustáveis (Fita LED, Tubular, Pendente, Plafon inclinado, Spot).
    """
    amb = _obter_ambiente_por_nome(dados, ambiente_nome)
    ax0, ay0, ax1, ay1, _ = _bounds_do_ambiente(dados, ambiente_nome)
    z_piso = _safe_float(amb.get("nivel_piso") if amb else cfg_global.get("nivel_piso_base"), 0.0)
    esp_laje = _safe_float(cfg_global.get("espessura_laje_sup"), 0.12, 0.06, 0.40)

    gs = normalizar_gesso_complexo(dict(gs_alvo) if gs_alvo is not None else {"ambiente": ambiente_nome}, dados=dados, cfg_global=cfg_global)
    tem_laje = resolver_tem_laje_superior(gs, cfg_global)
    z_laje = gs["altura_laje"]
    z_forro = gs["altura_forro_principal"]
    z_inf = gs["altura_z"]
    esp = gs["espessura_placa"]

    bg = "#0b1220" if fundo_escuro else "#ffffff"
    cor_txt = "#f8fafc" if fundo_escuro else "#0f172a"
    cor_grid = "#1e293b" if fundo_escuro else "#e2e8f0"
    fill_par = "rgba(100,116,139,0.55)" if fundo_escuro else "rgba(148,163,184,0.45)"
    fill_laje = "rgba(71,85,105,0.70)" if fundo_escuro else "rgba(100,116,139,0.40)"
    fill_gesso = "rgba(224,242,254,0.88)" if fundo_escuro else "rgba(186,230,253,0.92)"
    fill_tec = "rgba(103,232,249,0.45)" if fundo_escuro else "rgba(125,211,252,0.55)"
    line_gesso = "#38bdf8" if fundo_escuro else "#0284c7"

    fig = go.Figure()

    if "Ampliação" in str(modo_zoom) or "1:5" in str(modo_zoom):
        sec = construir_secao_detalhe_gesso(gs, cfg_global)

        for idx_p, (px0, pz0, px1, pz1) in enumerate(sec["paredes"]):
            _retangulo_plotly(fig, px0, pz0, px1, pz1, fill_par, "#94a3b8", 2.0, "Alvenaria / Parede", idx_p == 0)

        if sec["laje"] is not None:
            lx0, lz0, lx1, lz1 = sec["laje"]
            _retangulo_plotly(fig, lx0, lz0, lx1, lz1, fill_laje, "#cbd5e1", 2.0, "Laje Superior", True)

        for idx_t, (p1, p2) in enumerate(sec["tirantes"]):
            fig.add_trace(go.Scatter(
                x=[p1[0], p2[0]], y=[p1[1], p2[1]], mode="lines",
                line=dict(color="#64748b", width=1.4, dash="dot"),
                name="Tirante / Perfil F530", showlegend=(idx_t == 0),
            ))

        mostrou_g, mostrou_ft = False, False
        for ch in sec["chapas"]:
            pts = ch["pts"]
            grp = ch.get("grupo", "gesso")
            if grp == "forro_tec":
                fc, lc, nm, sl = fill_tec, "#06b6d4", "Forro Técnico (Instalações)", not mostrou_ft
                mostrou_ft = True
            elif grp == "estrutura":
                fc, lc, nm, sl = "rgba(148,163,184,0.35)", "#94a3b8", "Estrutura / Recuo", False
            else:
                fc, lc, nm, sl = fill_gesso, line_gesso, "Gesso / Sanca / Moldura", not mostrou_g
                mostrou_g = True
            fig.add_trace(go.Scatter(
                x=[p[0] for p in pts], y=[p[1] for p in pts],
                mode="lines", fill="toself", fillcolor=fc,
                line=dict(color=lc, width=1.9),
                name=nm, showlegend=sl, hoverinfo="name",
            ))

        mostrou_lum = False
        for lum in sec["luminarias"]:
            tp = lum["tipo"]
            lx, lz = lum["x"], lum["z"]
            if lum.get("facho_360"):
                rg = float(lum.get("raio_360", 0.09))
                ths_g = [2.0 * math.pi * k / 28.0 for k in range(29)]
                fig.add_trace(go.Scatter(
                    x=[lx + rg * math.cos(t) for t in ths_g], y=[lz + rg * math.sin(t) for t in ths_g],
                    mode="lines", fill="toself", fillcolor="rgba(250,204,21,0.18)",
                    line=dict(color="rgba(250,204,21,0.45)", width=1.0, dash="dot"), showlegend=False, hoverinfo="skip",
                ))
            elif lum.get("facho"):
                fp = lum["facho"]
                fig.add_trace(go.Scatter(
                    x=[p[0] for p in fp] + [fp[0][0]], y=[p[1] for p in fp] + [fp[0][1]],
                    mode="lines", fill="toself", fillcolor="rgba(250,204,21,0.18)",
                    line=dict(color="rgba(250,204,21,0.35)", width=0.8), showlegend=False, hoverinfo="skip",
                ))
            if tp == "tubular":
                r = lum["raio"]
                ths = [2.0 * math.pi * k / 20.0 for k in range(21)]
                fig.add_trace(go.Scatter(
                    x=[lx + r * math.cos(t) for t in ths], y=[lz + r * math.sin(t) for t in ths],
                    mode="lines", fill="toself", fillcolor="rgba(250,204,21,0.85)",
                    line=dict(color="#eab308", width=2.0), name=lum["label"], showlegend=not mostrou_lum,
                ))
                mostrou_lum = True
            elif tp == "pendente":
                hw = lum["larg"] * 0.5
                hh = lum["alt"]
                fig.add_trace(go.Scatter(
                    x=[lx, lx], y=[lz + hh, lum["z_topo"]], mode="lines",
                    line=dict(color="#38bdf8", width=2.0), showlegend=False,
                ))
                fig.add_trace(go.Scatter(
                    x=[lx, lx - hw, lx + hw, lx], y=[lz + hh, lz, lz, lz + hh],
                    mode="lines", fill="toself", fillcolor="rgba(59,130,246,0.35)",
                    line=dict(color="#3b82f6", width=2.2), name=lum["label"], showlegend=not mostrou_lum,
                ))
                fig.add_trace(go.Scatter(
                    x=[lx - hw, lx + hw], y=[lz - 0.01, lz - 0.01], mode="lines",
                    line=dict(color="#facc15", width=3.0), showlegend=False,
                ))
                mostrou_lum = True
            elif tp == "plafon":
                rad = math.radians(lum.get("ang_deg", 0.0))
                hw, hh = lum["larg"] * 0.5, lum["alt"] * 0.5
                ca, sa = math.cos(rad), math.sin(rad)
                pts_r = [(lx + ux * ca - uz * sa, lz + ux * sa + uz * ca) for ux, uz in ((-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh), (-hw, -hh))]
                fig.add_trace(go.Scatter(
                    x=[p[0] for p in pts_r], y=[p[1] for p in pts_r],
                    mode="lines", fill="toself", fillcolor="rgba(250,204,21,0.75)",
                    line=dict(color="#eab308", width=2.0), name=lum["label"], showlegend=not mostrou_lum,
                ))
                mostrou_lum = True
            else:
                hw, hh = lum["larg"] * 0.5, lum["alt"] * 0.5
                _retangulo_plotly(fig, lx - hw, lz - hh, lx + hw, lz + hh, "#facc15", "#eab308", 2.0, lum["label"], not mostrou_lum)
                mostrou_lum = True

        for u0, u1, zc, txt_c, cor_c in sec["cotas_h"]:
            _cota_horizontal_plotly(fig, u0, u1, zc, txt_c, cor_c, -0.025)
        for xc, z0c, z1c, txt_c, cor_c, lado_c in sec["cotas_v"]:
            _cota_vertical_plotly(fig, xc, z0c, z1c, txt_c, cor_c, 0.022 if lado_c == "dir" else -0.022)

        for zv, lbl_z, col_z in sec["niveis"]:
            fig.add_hline(y=zv, line_dash="dot", line_color=col_z, line_width=0.9, opacity=0.45)
            fig.add_annotation(
                x=sec["x_max"] + 0.02, y=zv,
                text=f"<b>{lbl_z}</b>", showarrow=False, xanchor="left",
                font=dict(color=col_z, size=9.0),
            )

        fig.update_layout(
            title=dict(text=f"🔍 Detalhe 1:5 — {gs['id']} ({gs['tipo_gesso'][:38]})", font=dict(size=12.0, color=cor_txt)),
            paper_bgcolor=bg, plot_bgcolor=bg, font=dict(color=cor_txt),
            xaxis=dict(title="Corte Horizontal (m)", range=[sec["x_min"] - 0.14, sec["x_max"] + 0.36], gridcolor=cor_grid, zeroline=False, scaleanchor="y", scaleratio=1),
            yaxis=dict(title="Cota Z (m)", range=[sec["z_min"], sec["z_max"]], gridcolor=cor_grid, zeroline=False),
            legend=dict(orientation="h", yanchor="top", y=-0.18, x=0.0, font=dict(size=9.5)),
            margin=dict(l=46, r=18, t=42, b=76),
            height=460,
        )
        return fig

    # ==========================================================================
    # MODO B: CORTE COMPLETO DO AMBIENTE (PAREDE A PAREDE — RESPEITA `tem_laje_sup`!)
    # ==========================================================================
    eh_horiz = "Horizontal" in str(eixo_corte)
    u_min, u_max = (ax0, ax1) if eh_horiz else (ay0, ay1)
    pc = _safe_float(pos_corte, 0.5 * ((ay0 + ay1) if eh_horiz else (ax0 + ax1)))
    esp_par = 0.15
    z_top_par = z_laje if tem_laje else max(z_laje, z_forro + 0.35)

    _retangulo_plotly(fig, u_min - esp_par, z_piso - 0.12, u_max + esp_par, z_piso, fill_laje, "#94a3b8", 1.8, "Piso / Laje Base", True)
    if tem_laje:
        _retangulo_plotly(fig, u_min - esp_par, z_laje, u_max + esp_par, z_laje + esp_laje, fill_laje, "#cbd5e1", 2.0, "Laje Superior", True)
    _retangulo_plotly(fig, u_min - esp_par, z_piso, u_min, z_top_par, fill_par, "#94a3b8", 1.8, "Paredes", True)
    _retangulo_plotly(fig, u_max, z_piso, u_max + esp_par, z_top_par, fill_par, "#94a3b8", 1.8)
    _retangulo_plotly(fig, u_min, z_forro, u_max, z_forro + esp, "rgba(186,230,253,0.40)", "#0284c7", 1.5, f"Forro Principal (+{z_forro:.2f}m)", True)

    gessos_amb = [
        g for g in (dados.get("gesso_complexo") or [])
        if isinstance(g, dict) and _safe_bool(g.get("ativo", True), True)
        and (not ambiente_nome or str(g.get("ambiente") or "").strip() == ambiente_nome)
    ]
    if gs_alvo is not None and not any(g.get("id") == gs_alvo.get("id") for g in gessos_amb):
        gessos_amb.append(gs_alvo)

    for g_it in gessos_amb:
        gn = normalizar_gesso_complexo(dict(g_it), dados=dados, cfg_global=cfg_global)
        g2 = obter_geometria_2d_gesso(gn, dados)
        ivs = _coletar_intervalos_corte_1d(g2["poligonos_gesso"], eh_horiz, pc, u_min, u_max)
        ivs_r = _coletar_intervalos_corte_1d(g2["poligonos_rasgo"], eh_horiz, pc, u_min, u_max)
        eh_sel = (gs_alvo is not None and gn["id"] == gs_alvo.get("id"))
        z_gi = gn["altura_z"]
        z_gt = max(z_gi + gn["espessura_placa"], min(gn["altura_forro_principal"], z_gi + gn["altura_testeira"])) if "Fechada" not in gn["tipo_gesso"] else gn["altura_forro_principal"]

        for idx_iv, (ua, ub) in enumerate(ivs):
            _retangulo_plotly(fig, ua, z_gi, ub, z_gt, fill_gesso if eh_sel else "rgba(148,163,184,0.45)", line_gesso if eh_sel else "#64748b", 2.0, f"{gn['id']} (+{z_gi:.2f}m)", idx_iv == 0)
            if eh_sel:
                _cota_horizontal_plotly(fig, ua, ub, z_gi - 0.14, f"{(ub - ua)*100:.0f}cm", "#38bdf8", -0.06)

        for ua, ub in ivs_r:
            _retangulo_plotly(fig, ua, z_gi, ub, min(z_top_par, gn["altura_forro_principal"] + gn["altura_abertura_luz"]), "rgba(239,68,68,0.22)", "#ef4444", 1.4)
            if gn["tem_led_indireto"]:
                _retangulo_plotly(fig, 0.5 * (ua + ub) - 0.015, z_gi + 0.02, 0.5 * (ua + ub) + 0.015, z_gi + 0.045, "#facc15", "#eab308", 1.8)

    _cota_vertical_plotly(fig, u_max + esp_par + 0.12, z_piso, z_forro, f"PD Forro {z_forro - z_piso:.2f}m", "#38bdf8", 0.04)
    if abs(z_forro - z_inf) > 0.008:
        _cota_vertical_plotly(fig, u_min - esp_par - 0.14, z_piso, z_inf, f"PD Sanca {z_inf - z_piso:.2f}m", "#facc15", -0.04)
    if tem_laje:
        _cota_vertical_plotly(fig, u_max + esp_par + 0.12, z_forro, z_laje, f"Entref. {(z_laje - z_forro)*100:.0f}cm", "#94a3b8", 0.04)

    eixo_lbl = "Eixo X (m)" if eh_horiz else "Eixo Y (m)"
    fig.update_layout(
        title=dict(text=f"✂️ Corte Completo A-A' — {ambiente_nome or 'Ambiente'} ({'Y' if eh_horiz else 'X'}={pc:.2f}m)", font=dict(size=12.5, color=cor_txt)),
        paper_bgcolor=bg, plot_bgcolor=bg, font=dict(color=cor_txt),
        xaxis=dict(title=eixo_lbl, range=[u_min - 0.70, u_max + 0.75], gridcolor=cor_grid, zeroline=False, scaleanchor="y", scaleratio=1),
        yaxis=dict(title="Cota Z (m)", range=[z_piso - 0.25, (z_laje + esp_laje if tem_laje else z_top_par) + 0.25], gridcolor=cor_grid, zeroline=False),
        legend=dict(orientation="h", yanchor="top", y=-0.18, x=0.0, font=dict(size=9.5)),
        margin=dict(l=46, r=18, t=42, b=76),
        height=460,
    )
    return fig


def exportar_detalhamento_gesso_dxf(
    dados: dict,
    cfg_global: dict,
    ambiente_nome: str,
    gs_alvo: dict,
) -> bytes:
    """Exporta a planta do forro e o corte construtivo exato (usando `construir_secao_detalhe_gesso`) em DXF."""
    if ezdxf is None:
        return b""
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    for ly, cor in (
        ("ARQ_PAREDES", 7),
        ("ARQ_GESSO_FORRO", 4),
        ("ARQ_GESSO_SANCA", 140),
        ("ARQ_GESSO_RASGO", 1),
        ("ARQ_GESSO_LED", 2),
        ("ARQ_GESSO_COTAS", 3),
        ("ARQ_GESSO_TEXTOS", 7),
    ):
        if ly not in doc.layers:
            doc.layers.add(ly, color=cor)

    gs = normalizar_gesso_complexo(dict(gs_alvo), dados=dados, cfg_global=cfg_global)
    g2 = obter_geometria_2d_gesso(gs, dados)
    ax0, ay0, ax1, ay1, pts_amb = _bounds_do_ambiente(dados, ambiente_nome)

    if pts_amb and len(pts_amb) >= 3:
        p_ring = list(pts_amb)
        if p_ring[0] != p_ring[-1]:
            p_ring.append(p_ring[0])
        msp.add_lwpolyline(p_ring, dxfattribs={"layer": "ARQ_PAREDES"})
    for ring in g2["poligonos_gesso"]:
        msp.add_lwpolyline(ring, dxfattribs={"layer": "ARQ_GESSO_SANCA"})
    for ring in g2["poligonos_rasgo"]:
        msp.add_lwpolyline(ring, dxfattribs={"layer": "ARQ_GESSO_RASGO"})
    if gs["tem_led_indireto"]:
        for p1, p2 in g2["led_segmentos"]:
            msp.add_line(p1, p2, dxfattribs={"layer": "ARQ_GESSO_LED"})

    msp.add_text(
        f"PLANTA FORRO - {ambiente_nome} ({gs['id']}: {gs['tipo_gesso']})",
        dxfattribs={"layer": "ARQ_GESSO_TEXTOS", "height": 0.12, "insert": (ax0, ay1 + 0.25)},
    )

    sec = construir_secao_detalhe_gesso(gs, cfg_global)
    ox = ax1 + 1.25 - sec["x_min"]
    oy = ay0 - sec["z_min"]

    for px0, pz0, px1, pz1 in sec["paredes"]:
        msp.add_lwpolyline([(ox+px0, oy+pz0), (ox+px1, oy+pz0), (ox+px1, oy+pz1), (ox+px0, oy+pz1), (ox+px0, oy+pz0)], dxfattribs={"layer": "ARQ_PAREDES"})
    if sec["laje"] is not None:
        lx0, lz0, lx1, lz1 = sec["laje"]
        msp.add_lwpolyline([(ox+lx0, oy+lz0), (ox+lx1, oy+lz0), (ox+lx1, oy+lz1), (ox+lx0, oy+lz1), (ox+lx0, oy+lz0)], dxfattribs={"layer": "ARQ_PAREDES"})
    for ch in sec["chapas"]:
        ly_c = "ARQ_GESSO_FORRO" if ch.get("grupo") == "forro_tec" else "ARQ_GESSO_SANCA"
        msp.add_lwpolyline([(ox + p[0], oy + p[1]) for p in ch["pts"]], dxfattribs={"layer": ly_c})
    for lum in sec["luminarias"]:
        lx, lz = ox + lum["x"], oy + lum["z"]
        if lum["tipo"] == "tubular":
            msp.add_circle((lx, lz), radius=lum["raio"], dxfattribs={"layer": "ARQ_GESSO_LED"})
        elif lum["tipo"] == "pendente":
            hw, hh = lum["larg"] * 0.5, lum["alt"]
            msp.add_line((lx, lz + hh), (lx, oy + lum["z_topo"]), dxfattribs={"layer": "ARQ_GESSO_LED"})
            msp.add_lwpolyline([(lx, lz + hh), (lx - hw, lz), (lx + hw, lz), (lx, lz + hh)], dxfattribs={"layer": "ARQ_GESSO_LED"})
        else:
            hw, hh = lum["larg"] * 0.5, lum["alt"] * 0.5
            msp.add_lwpolyline([(lx - hw, lz - hh), (lx + hw, lz - hh), (lx + hw, lz + hh), (lx - hw, lz + hh), (lx - hw, lz - hh)], dxfattribs={"layer": "ARQ_GESSO_LED"})

    laje_txt = f"Laje: +{gs['altura_laje']:.2f}m" if sec["tem_laje"] else "Sem Laje Superior"
    for idx_t, txt_d in enumerate([
        f"DETALHE CORTE - {gs['id']} ({ambiente_nome}) - {gs['tipo_gesso']}",
        f"{laje_txt} | Forro: +{gs['altura_forro_principal']:.2f}m | Sanca/Rebaixo: +{gs['altura_z']:.2f}m | Chapa: {gs['espessura_placa']*100:.1f}cm",
        f"Luminaria: {gs['tipo_luminaria_interna']} (dX={gs['desloc_lum_x_cm']:+.1f}cm, dZ={gs['pos_lum_z_cm']:.1f}cm)",
    ]):
        msp.add_text(txt_d, dxfattribs={"layer": "ARQ_GESSO_TEXTOS", "height": 0.055, "insert": (ax1 + 1.25, oy + sec["z_max"] + 0.28 - idx_t * 0.08)})

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")


def calcular_quantitativo_gesso_led(dados: dict, cfg_global: dict) -> list[dict]:
    linhas = []
    for idx_g, gs_raw in enumerate(dados.get("gesso_complexo", []) or [], start=1):
        if not isinstance(gs_raw, dict) or not _safe_bool(gs_raw.get("ativo", True), True):
            continue
        gs = normalizar_gesso_complexo(gs_raw, dados=dados, cfg_global=cfg_global, idx=idx_g)
        g2 = obter_geometria_2d_gesso(gs, dados)
        comp_led = g2["comprimento_led_m"] if gs["tem_led_indireto"] else 0.0
        pot_led = round(comp_led * gs["potencia_led_w_m"], 1)
        linhas.append({
            "ID": gs["id"],
            "Ambiente": gs["ambiente"] or "Geral",
            "Tipo de Gesso": gs["tipo_gesso"],
            "Modo": gs["modo_geometria"].split("(")[0].strip(),
            "Forro (m)": f"+{gs['altura_forro_principal']:.2f}",
            "Rebaixo/Sanca (m)": f"+{gs['altura_z']:.2f}",
            "ΔZ (cm)": round(gs["rebaixo_m"] * 100.0, 1),
            "Área Gesso (m²)": round(g2["area_gesso_m2"], 2),
            "Fita LED (m)": round(comp_led, 2),
            "Pot. LED (W)": pot_led,
            "Quadro / Circ.": f"{gs['quadro_id']}/{gs['circuito']}",
        })
    return linhas




# ==============================================================================
# CORTE COMPLETO & PROJEÇÃO 2D DE GESSO COMPLEXO, LUMINÁRIAS E VENTILADOR DE TETO
# PARA VISTAS INTERNAS DE AMBIENTES, CORTES GERAIS E FACHADAS (motor_vistas_cortes)
# ==============================================================================

def classificar_subtipo_ilum_vista(il: dict) -> str:
    """Classifica o subtipo visual de uma luminária para representação fiel em vista/corte 2D."""
    sub_ex = str(il.get("subtipo") or "").strip().lower()
    if sub_ex in ("exaustor_banheiro", "ventilador_teto", "refletor_quintal", "pendente", "arandela", "linear", "plafon", "spot"):
        return sub_ex
    mu = _norm_txt(il.get("modelo", ""))
    if "EXAUST" in mu:
        return "exaustor_banheiro"
    if "VENTILAD" in mu:
        return "ventilador_teto"
    if "REFLET" in mu or "PROJETOR" in mu or "HOLOFOT" in mu:
        return "refletor_quintal"
    if "PENDENT" in mu or "LUSTRE" in mu:
        return "pendente"
    if "ARAND" in mu or "BALIZ" in mu:
        return "arandela"
    if _safe_bool(il.get("linear", False), False) or any(k in mu for k in ("PERFIL", "FITA", "TRILHO", "LINEAR")):
        return "linear"
    if "PLAFON" in mu or "PAINEL" in mu or "TARTARUGA" in mu:
        return "plafon"
    return "spot"


def _subtrair_intervalos_1d(u0: float, u1: float, recortes: list[tuple[float, float]]) -> list[tuple[float, float]]:
    if u1 <= u0 + 1e-4:
        return []
    atual = [(u0, u1)]
    for ra, rb in sorted(recortes):
        if rb <= ra + 1e-4:
            continue
        prox = []
        for a, b in atual:
            if rb <= a + 1e-4 or ra >= b - 1e-4:
                prox.append((a, b))
            else:
                if ra > a + 0.005:
                    prox.append((a, ra))
                if rb < b - 0.005:
                    prox.append((rb, b))
        atual = prox
    return atual


def _intersecao_poligonos_com_plano_corte(
    poligonos: list,
    x1: float,
    y1: float,
    tx: float,
    ty: float,
    L_plano: float,
) -> list[tuple[float, float]]:
    """Intersecciona polígonos 2D com a linha de corte `(x1, y1) -> (x1 + L*tx, y1 + L*ty)` e retorna intervalos `(ua, ub)`."""
    if not poligonos or L_plano < 1e-4:
        return []
    linha = LineString([(x1 - 0.05 * tx, y1 - 0.05 * ty), (x1 + (L_plano + 0.05) * tx, y1 + (L_plano + 0.05) * ty)])
    segs_raw = []
    for ring in poligonos:
        try:
            pg = Polygon(ring)
            if not pg.is_valid:
                pg = pg.buffer(0)
            inter = pg.intersection(linha)
            if inter.is_empty:
                continue
            geoms = [inter] if inter.geom_type == "LineString" else (list(inter.geoms) if hasattr(inter, "geoms") else [])
            for g in geoms:
                if g.geom_type == "LineString" and g.length > 0.004:
                    us = [(c[0] - x1) * tx + (c[1] - y1) * ty for c in g.coords]
                    ua, ub = max(0.0, min(us)), min(L_plano, max(us))
                    if ub - ua > 0.004:
                        segs_raw.append((ua, ub))
        except Exception:
            continue
    if not segs_raw:
        return []
    segs_raw.sort()
    merged = [segs_raw[0]]
    for a, b in segs_raw[1:]:
        if a <= merged[-1][1] + 0.005:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return merged


def fatiar_gesso_em_corte_2d(
    dados: dict,
    cfg_global: dict,
    x1: float,
    y1: float,
    tx: float,
    ty: float,
    L_plano: float,
    eh_vista_interna: bool = False,
    eh_fachada: bool = False,
    amb_alvo: str | None = None,
) -> dict:
    """
    Executa o corte completo de todas as peças de Gesso Complexo interceptadas pelo plano v=0
    (tanto em Vistas de Ambiente quanto em Cortes Gerais):
    - Gera segmentos construtivos (chapa inferior, testeira vertical, fechamento de rasgo/corte e fita LED cortada);
    - Gera hachuras de gesso em corte;
    - Retorna `recortes_forro` para abrir o rasgo real no forro plano `gesso_corte`;
    - Retorna `cotas_gesso` para cotar automaticamente o nível de rebaixo/sanca.
    """
    res = {
        "segmentos_corte": [],
        "hachuras_corte": [],
        "recortes_forro": [],  # lista de (amb_nome, ua, ub)
        "cotas_gesso": [],     # lista de (u_cota, u_ref, z0, z1, rotulo)
        "textos_corte": [],
    }
    if eh_fachada or L_plano < 0.05:
        return res

    z_laje_sup = _safe_float((cfg_global or {}).get("nivel_laje_sup"), 2.90)

    for idx_g, gs_raw in enumerate(dados.get("gesso_complexo", []) or [], start=1):
        try:
            if not isinstance(gs_raw, dict) or not _safe_bool(gs_raw.get("ativo", True), True):
                continue
            gs = normalizar_gesso_complexo(dict(gs_raw), dados=dados, cfg_global=cfg_global, idx=idx_g)
            amb_g = str(gs.get("ambiente") or "").strip()
            if eh_vista_interna and amb_alvo and amb_g and _norm_txt(amb_g) != _norm_txt(amb_alvo):
                continue

            g2 = obter_geometria_2d_gesso(gs, dados)
            ivs_g = _intersecao_poligonos_com_plano_corte(g2["poligonos_gesso"], x1, y1, tx, ty, L_plano)
            ivs_r = _intersecao_poligonos_com_plano_corte(g2["poligonos_rasgo"], x1, y1, tx, ty, L_plano)
            if not ivs_g and not ivs_r:
                continue

            tipo = gs["tipo_gesso"]
            z_forro = gs["altura_forro_principal"]
            z_inf = gs["altura_z"]
            z_laje = min(z_laje_sup, gs["altura_laje"])
            esp = gs["espessura_placa"]
            h_test = gs["altura_testeira"]
            h_abert = gs["altura_abertura_luz"]
            eh_rasgo = any(k in tipo for k in ("Invertida", "Cortineiro", "Tabica", "Canaleta", "Rasgo"))
            eh_fechada = ("Fechada" in tipo) or ("Moldura" in tipo)
            eh_ilha = ("Ilha" in tipo) or ("Flutuante" in tipo)

            def _add_rect_c(ua: float, za: float, ub: float, zb: float, cam: str = "gesso_complexo", com_hach: bool = True):
                if ub - ua < 0.004 or zb - za < 0.004:
                    return
                pts = [(ua, za), (ub, za), (ub, zb), (ua, zb), (ua, za)]
                res["segmentos_corte"].append({"camada": cam, "pts": pts})
                if com_hach:
                    res["hachuras_corte"].append({"material": "gesso", "pts": pts})

            # 1) Regiões de Rasgo / Sanca Invertida / Cortineiro / Tabica: abrem o forro plano + desenham a caixa do rasgo!
            for ua_r, ub_r in ivs_r:
                res["recortes_forro"].append((amb_g, ua_r, ub_r))
                z_topo_r = min(z_laje, max(z_forro, z_inf) + h_abert)
                # Laterais verticais do rasgo subindo até o fundo da abertura / laje
                _add_rect_c(max(0.0, ua_r - esp), min(z_forro, z_inf), ua_r, z_topo_r, "gesso_complexo", True)
                _add_rect_c(ub_r, min(z_forro, z_inf), min(L_plano, ub_r + esp), z_topo_r, "gesso_complexo", True)
                # Fundo superior da canaleta/rasgo (quando abaixo da laje)
                if z_topo_r < z_laje - 0.005:
                    _add_rect_c(max(0.0, ua_r - esp), z_topo_r, min(L_plano, ub_r + esp), min(z_laje, z_topo_r + esp), "gesso_complexo", True)
                # Testeira frontal interna de luz indireta
                if h_test > 0.01 and not ("Tabica" in tipo):
                    z_tst_top = min(z_topo_r - 0.01, z_inf + esp + h_test)
                    if z_tst_top > z_inf + esp + 0.005:
                        _add_rect_c(ub_r, z_inf + esp, min(L_plano, ub_r + esp), z_tst_top, "gesso_complexo", True)
                if gs["tem_led_indireto"]:
                    u_led = ub_r - min(0.025, 0.30 * (ub_r - ua_r))
                    z_led = z_inf + esp + min(0.025, h_test * 0.5)
                    _add_rect_c(u_led - 0.012, z_led - 0.010, u_led + 0.012, z_led + 0.010, "led_indireto", False)

            # 2) Peças sólidas de sanca / rebaixo / ilha cortadas
            for ua, ub in ivs_g:
                if eh_fechada:
                    z_top_b = max(z_inf + esp, z_forro + esp)
                    _add_rect_c(ua, z_inf, ub, z_top_b, "gesso_complexo", True)
                elif eh_ilha:
                    esp_i = max(esp, 0.035)
                    _add_rect_c(ua, z_inf, ub, z_inf + esp_i, "gesso_complexo", True)
                    rec_i = min(gs["largura_aba_led"], 0.25 * (ub - ua))
                    if z_forro > z_inf + esp_i + 0.01 and (ub - ua) > 2 * rec_i + 0.04:
                        _add_rect_c(ua + rec_i, z_inf + esp_i, ub - rec_i, z_forro, "gesso_complexo", False)
                    if gs["tem_led_indireto"]:
                        z_led = z_inf + esp_i + 0.012
                        _add_rect_c(ua + 0.015, z_led - 0.010, ua + 0.035, z_led + 0.010, "led_indireto", False)
                        _add_rect_c(ub - 0.035, z_led - 0.010, ub - 0.015, z_led + 0.010, "led_indireto", False)
                elif "Aberta" in tipo:
                    # Base horizontal da sanca aberta + testeira voltada ao centro
                    _add_rect_c(ua, z_inf, ub, z_inf + esp, "gesso_complexo", True)
                    z_tst = min(z_forro - 0.01, z_inf + esp + h_test)
                    # Descobre qual borda (ua ou ub) está mais próxima do centro do ambiente para colocar a testeira
                    u_centro_amb = 0.5 * L_plano
                    if abs(ub - u_centro_amb) <= abs(ua - u_centro_amb):
                        _add_rect_c(max(ua, ub - esp), z_inf + esp, ub, z_tst, "gesso_complexo", True)
                        _add_rect_c(ua, z_inf + esp, min(ub, ua + esp), z_forro, "gesso_complexo", True)
                        u_led = max(ua + 0.02, ub - esp - 0.025)
                    else:
                        _add_rect_c(ua, z_inf + esp, min(ub, ua + esp), z_tst, "gesso_complexo", True)
                        _add_rect_c(max(ua, ub - esp), z_inf + esp, ub, z_forro, "gesso_complexo", True)
                        u_led = min(ub - 0.02, ua + esp + 0.025)
                    if gs["tem_led_indireto"]:
                        _add_rect_c(u_led - 0.012, z_inf + esp + 0.002, u_led + 0.012, z_inf + esp + 0.022, "led_indireto", False)
                else:
                    # Sanca Invertida / Rebaixo com rasgo já aberto acima
                    if abs(z_forro - z_inf) > 0.008:
                        sub_ivs = _subtrair_intervalos_1d(ua, ub, ivs_r)
                        for sa, sb in sub_ivs:
                            _add_rect_c(sa, z_inf, sb, z_inf + esp, "gesso_complexo", True)
                            if z_forro > z_inf + esp + 0.005:
                                _add_rect_c(max(sa, sb - esp), z_inf + esp, sb, z_forro + esp, "gesso_complexo", True)

                # Cota vertical do rebaixo da sanca quando houver desnível relevante
                if abs(z_forro - z_inf) >= 0.02:
                    u_c = ub + 0.08 if ub + 0.15 < L_plano else max(0.08, ua - 0.08)
                    res["cotas_gesso"].append((u_c, ub if u_c > ub else ua, min(z_inf, z_forro), max(z_inf, z_forro), gs["id"]))
        except Exception:
            continue

    return res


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
    """
    Projeta em elevação/vista 2D (respeitando profundidade e oclusão de paredes em `motor_vistas_cortes.py`):
    1) Todas as peças de Gesso Complexo (sancas abertas/invertidas, rasgos, cortineiros, tabicas, ilhas e fitas LED);
    2) Todas as luminárias (Spots, Plafons, Painéis, Pendentes, Arandelas, Refletores, Perfis LED lineares via `pontos_path`);
    3) Ventiladores de Teto completos (canopla no teto, haste vertical, motor, pás horizontais e luminária inferior).
    """
    itens: list[dict] = []
    if L_plano < 0.05:
        return itens

    z_piso_base = _safe_float((cfg_global or {}).get("nivel_piso_base"), 0.0)
    z_laje_sup = _safe_float((cfg_global or {}).get("nivel_laje_sup"), 2.90)
    amb_por_nome = {str(a.get("nome") or ""): a for a in (dados.get("ambientes") or []) if isinstance(a, dict)}

    def _recortar_seg_v(u1, v1, u2, v2, v_min: float, v_max: float):
        if (v1 < v_min and v2 < v_min) or (v1 > v_max and v2 > v_max):
            return None
        t0, t1 = 0.0, 1.0
        dv = v2 - v1
        if abs(dv) > 1e-8:
            for lim, eh_min in ((v_min, True), (v_max, False)):
                tc = (lim - v1) / dv
                if eh_min:
                    if dv > 0:
                        t0 = max(t0, tc)
                    else:
                        t1 = min(t1, tc)
                else:
                    if dv > 0:
                        t1 = min(t1, tc)
                    else:
                        t0 = max(t0, tc)
            if t1 < t0:
                return None
        return u1 + t0 * (u2 - u1), v1 + t0 * (v2 - v1), u1 + t1 * (u2 - u1), v1 + t1 * (v2 - v1)

    def _add_linha_v(v_val: float, pts_2d: list[tuple[float, float]], camada: str, chave_oc: str = "objetos", tracejado: bool = False):
        if len(pts_2d) < 2:
            return
        seg_d = {"camada": camada, "pts": pts_2d}
        if tracejado:
            seg_d["tracejado"] = True
        itens.append({"kind": "linha_movel", "v": max(0.003, float(v_val)), "chave_oculta": chave_oc, "seg": seg_d})

    def _add_box_v(v_val: float, ua: float, za: float, ub: float, zb: float, camada: str, chave_oc: str = "objetos", opaco: bool = False):
        xa, xb = max(0.0, min(ua, ub)), min(L_plano, max(ua, ub))
        ya, yb = min(za, zb), max(za, zb)
        if (xb - xa) < 0.005 or (yb - ya) < 0.005:
            return
        itens.append({
            "kind": "objeto",
            "v": max(0.003, float(v_val)),
            "poly": box(xa, ya, xb, yb),
            "camada": camada,
            "chave_oculta": chave_oc,
            "opaco": opaco,
        })

    # ==========================================================================
    # 1. GESSO COMPLEXO EM VISTA (SANCAS, REBAIXOS, RASGOS E FITAS LED AO FUNDO)
    # ==========================================================================
    if not eh_fachada:
        for idx_g, gs_raw in enumerate(dados.get("gesso_complexo", []) or [], start=1):
            try:
                if not isinstance(gs_raw, dict) or not _safe_bool(gs_raw.get("ativo", True), True):
                    continue
                gs = normalizar_gesso_complexo(dict(gs_raw), dados=dados, cfg_global=cfg_global, idx=idx_g)
                amb_g = str(gs.get("ambiente") or "").strip()
                if eh_vista_interna and amb_alvo and amb_g and _norm_txt(amb_g) != _norm_txt(amb_alvo):
                    continue

                g2 = obter_geometria_2d_gesso(gs, dados)
                z_inf = gs["altura_z"]
                z_forro = gs["altura_forro_principal"]
                esp = gs["espessura_placa"]
                h_test = gs["altura_testeira"]
                tipo = gs["tipo_gesso"]

                if "Fechada" in tipo or "Moldura" in tipo:
                    z_top_v = max(z_inf + esp, z_forro)
                elif "Ilha" in tipo or "Flutuante" in tipo:
                    z_top_v = z_inf + max(esp, 0.04)
                else:
                    z_top_v = max(z_inf + esp, min(z_forro, z_inf + h_test))

                # Projeta cada faixa/polígono de gesso que esteja à frente do plano (v > 0.02)
                for ring in g2["poligonos_gesso"]:
                    uvs = [proj_fn(px, py) for px, py in ring]
                    us, vs = [p[0] for p in uvs], [p[1] for p in uvs]
                    if max(vs) < 0.02 or min(vs) > profundidade:
                        continue
                    ua, ub = max(0.0, min(us)), min(L_plano, max(us))
                    if ub - ua < 0.02:
                        continue
                    v_f = max(0.01, min(v for v in vs if v >= 0.0) if any(v >= 0.0 for v in vs) else 0.01)
                    # Corpo em elevação da sanca/rebaixo (opaco se desce abaixo do forro!)
                    eh_opaco = (z_top_v - z_inf) >= 0.03
                    _add_box_v(v_f, ua, z_inf, ub, z_top_v, "gesso_complexo", chave_oc="gesso", opaco=eh_opaco)
                    # Linha da borda inferior da chapa
                    if z_top_v > z_inf + esp + 0.01:
                        _add_linha_v(v_f - 0.002, [(ua, z_inf + esp), (ub, z_inf + esp)], "gesso_complexo", chave_oc="gesso")

                # Projeta segmentos de Fita LED Indireta visíveis
                if gs["tem_led_indireto"]:
                    z_led = (
                        z_inf + min(0.03, h_test * 0.5)
                        if ("Aberta" in tipo or "Ilha" in tipo)
                        else (z_forro + min(0.035, gs["altura_abertura_luz"] * 0.45))
                    )
                    for p1, p2 in g2["led_segmentos"]:
                        u1, v1 = proj_fn(p1[0], p1[1])
                        u2, v2 = proj_fn(p2[0], p2[1])
                        rec = _recortar_seg_v(u1, v1, u2, v2, 0.01, profundidade)
                        if rec is None:
                            continue
                        ru1, rv1, ru2, rv2 = rec
                        ua, ub = max(0.0, min(ru1, ru2)), min(L_plano, max(ru1, ru2))
                        if ub - ua >= 0.02:
                            _add_linha_v(max(0.008, min(rv1, rv2)), [(ua, z_led), (ub, z_led)], "led_indireto", chave_oc="gesso", tracejado=True)
            except Exception:
                continue

    # ==========================================================================
    # 2. ILUMINAÇÕES (SPOTS, PLAFONS, PENDENTES, ARANDELAS, PERFIS LED) E VENTILADOR DE TETO
    # ==========================================================================
    for idx_i, il_raw in enumerate(dados.get("iluminacao", []) or [], start=1):
        try:
            if not isinstance(il_raw, dict) or not _safe_bool(il_raw.get("ativo", True), True):
                continue
            il = normalizar_ponto_iluminacao(dict(il_raw), idx=idx_i)
            sub = classificar_subtipo_ilum_vista(il)
            amb_il = str(il.get("ambiente") or "").strip()

            # Em fachadas externas, mostra arandelas e refletores (ou luminárias externas sem ambiente interno)
            if eh_fachada and sub not in ("arandela", "refletor_quintal") and amb_il:
                continue
            if eh_vista_interna and amb_alvo and amb_il and _norm_txt(amb_il) != _norm_txt(amb_alvo):
                continue

            amb_obj = amb_por_nome.get(amb_il) or (amb_por_nome.get(amb_alvo) if amb_alvo else None)
            if amb_obj:
                z_p_a = _safe_float(amb_obj.get("nivel_piso"), z_piso_base)
                z_teto_ref = z_p_a + _safe_float(amb_obj.get("altura_gesso"), 2.70) if _safe_bool(amb_obj.get("tem_gesso", True), True) else z_laje_sup
            else:
                z_teto_ref = z_laje_sup

            z_lum = float(il["altura_z"])
            rot_deg = float(il["rotacao_graus"])

            # ------------------------------------------------------------------
            # 2A. PERFIS / FITAS LED LINEARES (com suporte completo a pontos_path L/U/Ret.)
            # ------------------------------------------------------------------
            if sub == "linear":
                pts_p = il_raw.get("pontos_path")
                segs_lin = []
                if isinstance(pts_p, list) and len(pts_p) >= 2:
                    seq = [(float(p[0]), float(p[1])) for p in pts_p if isinstance(p, (list, tuple)) and len(p) >= 2]
                    if _safe_bool(il_raw.get("fechado", False), False) and len(seq) >= 3:
                        seq.append(seq[0])
                    for k in range(len(seq) - 1):
                        segs_lin.append((seq[k], seq[k + 1]))
                else:
                    hl = max(0.15, float(il["comprimento_m"]) * 0.5)
                    rad = math.radians(rot_deg)
                    segs_lin.append((
                        (il["cx"] - hl * math.cos(rad), il["cy"] - hl * math.sin(rad)),
                        (il["cx"] + hl * math.cos(rad), il["cy"] + hl * math.sin(rad)),
                    ))

                v_tol_neg = -0.10 if eh_vista_interna else -0.04
                for p1, p2 in segs_lin:
                    u1, v1 = proj_fn(p1[0], p1[1])
                    u2, v2 = proj_fn(p2[0], p2[1])
                    # Se cruza o plano de corte v=0 perpendicularmente, desenha seção transversal do perfil LED
                    if (v1 <= 0.04 and v2 >= -0.04) or (v2 <= 0.04 and v1 >= -0.04):
                        if abs(v2 - v1) > 0.06:
                            tc = (0.0 - v1) / (v2 - v1)
                            if -0.02 <= tc <= 1.02:
                                uc = u1 + tc * (u2 - u1)
                                if 0.0 <= uc <= L_plano:
                                    _add_box_v(0.004, uc - 0.022, z_lum - 0.025, uc + 0.022, z_lum + 0.005, "led_indireto", chave_oc="objetos", opaco=False)
                    rec = _recortar_seg_v(u1, v1, u2, v2, v_tol_neg, profundidade)
                    if rec is None:
                        continue
                    ru1, rv1, ru2, rv2 = rec
                    ua, ub = max(0.0, min(ru1, ru2)), min(L_plano, max(ru1, ru2))
                    if ub - ua >= 0.02:
                        vf = max(0.005, min(rv1, rv2))
                        _add_box_v(vf, ua, z_lum - 0.022, ub, z_lum + 0.004, "led_indireto", chave_oc="objetos", opaco=False)
                continue

            # ------------------------------------------------------------------
            # 2B. LUMINÁRIAS PONTUAIS & VENTILADOR DE TETO
            # ------------------------------------------------------------------
            ui, vi = proj_fn(il["cx"], il["cy"])
            if ui < -0.55 or ui > L_plano + 0.55:
                continue

            # Tolerância negativa crucial: ventiladores/plafons no centro do cômodo têm v ≈ 0!
            if eh_vista_interna:
                v_min_ok = -0.55 if sub in ("ventilador_teto", "pendente") else -0.15
            elif eh_fachada:
                v_min_ok = -0.05
            else:
                v_min_ok = -0.35 if sub in ("ventilador_teto", "pendente") else -0.10

            if vi < v_min_ok or vi > profundidade:
                continue

            v_eff = max(0.004, vi)

            if sub == "ventilador_teto":
                # Se altura_z foi deixada colada no teto, rebaixa o motor 32cm abaixo do forro para haste + pás reais
                z_topo_f = max(z_teto_ref, z_lum)
                z_motor = (z_topo_f - 0.32) if (z_topo_f - z_lum) < 0.16 else z_lum
                z_motor = max(z_piso_base + 1.90, z_motor)
                # Canopla no teto/forro
                _add_box_v(v_eff, ui - 0.07, z_topo_f - 0.035, ui + 0.07, z_topo_f, "iluminacao", chave_oc="objetos", opaco=False)
                # Haste vertical central
                _add_box_v(v_eff, ui - 0.014, z_motor + 0.045, ui + 0.014, z_topo_f - 0.035, "iluminacao", chave_oc="objetos", opaco=False)
                # Corpo do motor central
                _add_box_v(v_eff, ui - 0.11, z_motor - 0.040, ui + 0.11, z_motor + 0.045, "iluminacao", chave_oc="objetos", opaco=False)
                # Pás horizontais (projeção ortogonal de 3 pás de 0,52m conforme rotação)
                r_pa = 0.52
                spans_u = []
                for ang_pa in (0.0, 120.0, 240.0):
                    proj_u = r_pa * math.cos(math.radians(rot_deg + ang_pa))
                    spans_u.append(proj_u)
                    if abs(proj_u) >= 0.08:
                        pa_a, pa_b = min(ui, ui + proj_u), max(ui, ui + proj_u)
                        _add_box_v(v_eff, pa_a, z_motor - 0.010, pa_b, z_motor + 0.012, "iluminacao", chave_oc="objetos", opaco=False)
                # Garante envergadura visível mínima de pás em qualquer ângulo
                if max(abs(x) for x in spans_u) < 0.35:
                    _add_box_v(v_eff, ui - 0.48, z_motor - 0.010, ui + 0.48, z_motor + 0.012, "iluminacao", chave_oc="objetos", opaco=False)
                # Bojo / Luminária LED inferior
                _add_box_v(v_eff, ui - 0.10, z_motor - 0.100, ui + 0.10, z_motor - 0.040, "led_indireto", chave_oc="objetos", opaco=False)
                # Rótulo discreto sujeito à oclusão
                itens.append({
                    "kind": "texto_vista",
                    "v": v_eff,
                    "u": ui,
                    "z": z_motor - 0.16,
                    "texto": f"{il['id']} VENT.",
                    "h": 0.055,
                    "camada": "textos",
                })

            elif sub == "pendente":
                z_topo_p = max(z_teto_ref, z_lum)
                z_cup = (z_topo_p - 0.48) if (z_topo_p - z_lum) < 0.16 else z_lum
                z_cup = max(z_piso_base + 1.20, z_cup)
                # Canopla no teto
                _add_box_v(v_eff, ui - 0.055, z_topo_p - 0.025, ui + 0.055, z_topo_p, "iluminacao", chave_oc="objetos", opaco=False)
                # Cabo / haste vertical
                _add_linha_v(v_eff, [(ui, z_cup + 0.16), (ui, z_topo_p - 0.025)], "iluminacao", chave_oc="objetos")
                # Cúpula do pendente (trapézio)
                pts_cup = [
                    (ui - 0.06, z_cup + 0.16),
                    (ui + 0.06, z_cup + 0.16),
                    (ui + 0.14, z_cup),
                    (ui - 0.14, z_cup),
                    (ui - 0.06, z_cup + 0.16),
                ]
                _add_linha_v(v_eff, pts_cup, "iluminacao", chave_oc="objetos")
                # Base iluminada LED
                _add_linha_v(v_eff, [(ui - 0.12, z_cup - 0.006), (ui + 0.12, z_cup - 0.006)], "led_indireto", chave_oc="objetos")
                itens.append({
                    "kind": "texto_vista",
                    "v": v_eff,
                    "u": ui,
                    "z": z_cup - 0.07,
                    "texto": il["id"],
                    "h": 0.05,
                    "camada": "textos",
                })

            elif sub == "plafon":
                _add_box_v(v_eff, ui - 0.18, z_lum - 0.045, ui + 0.18, z_lum, "iluminacao", chave_oc="objetos", opaco=False)
                _add_linha_v(v_eff, [(ui - 0.16, z_lum - 0.048), (ui + 0.16, z_lum - 0.048)], "led_indireto", chave_oc="objetos")
                itens.append({
                    "kind": "texto_vista",
                    "v": v_eff,
                    "u": ui,
                    "z": z_lum - 0.10,
                    "texto": il["id"],
                    "h": 0.05,
                    "camada": "textos",
                })

            elif sub == "arandela":
                _add_box_v(v_eff, ui - 0.06, z_lum - 0.11, ui + 0.06, z_lum + 0.11, "iluminacao", chave_oc="objetos", opaco=False)
                # Facho superior e inferior em LED
                _add_linha_v(v_eff, [(ui - 0.04, z_lum + 0.11), (ui - 0.10, z_lum + 0.24)], "led_indireto", chave_oc="objetos", tracejado=True)
                _add_linha_v(v_eff, [(ui + 0.04, z_lum + 0.11), (ui + 0.10, z_lum + 0.24)], "led_indireto", chave_oc="objetos", tracejado=True)
                _add_linha_v(v_eff, [(ui - 0.04, z_lum - 0.11), (ui - 0.10, z_lum - 0.24)], "led_indireto", chave_oc="objetos", tracejado=True)
                _add_linha_v(v_eff, [(ui + 0.04, z_lum - 0.11), (ui + 0.10, z_lum - 0.24)], "led_indireto", chave_oc="objetos", tracejado=True)
                itens.append({
                    "kind": "texto_vista",
                    "v": v_eff,
                    "u": ui + 0.09,
                    "z": z_lum,
                    "texto": il["id"],
                    "h": 0.05,
                    "camada": "textos",
                })

            elif sub == "exaustor_banheiro":
                # Grelha de exaustor no forro/parede (16x4cm no teto ou 16x16cm na parede) + aletas + rótulo EXAUST.
                eh_no_teto = abs(z_teto_ref - z_lum) <= 0.18
                if eh_no_teto:
                    _add_box_v(v_eff, ui - 0.085, z_lum - 0.030, ui + 0.085, z_lum, "hvac", chave_oc="objetos", opaco=False)
                    _add_linha_v(v_eff, [(ui - 0.065, z_lum - 0.015), (ui + 0.065, z_lum - 0.015)], "hvac", chave_oc="objetos")
                    z_lbl_ex = z_lum - 0.09
                else:
                    _add_box_v(v_eff, ui - 0.085, z_lum - 0.085, ui + 0.085, z_lum + 0.085, "hvac", chave_oc="objetos", opaco=False)
                    for dz_g in (-0.045, 0.0, 0.045):
                        _add_linha_v(v_eff, [(ui - 0.070, z_lum + dz_g), (ui + 0.070, z_lum + dz_g)], "hvac", chave_oc="objetos")
                    z_lbl_ex = z_lum - 0.14
                itens.append({
                    "kind": "texto_vista",
                    "v": v_eff,
                    "u": ui,
                    "z": z_lbl_ex,
                    "texto": f"{il['id']} EXAUST.",
                    "h": 0.05,
                    "camada": "textos",
                })

            elif sub == "refletor_quintal":
                _add_box_v(v_eff, ui - 0.12, z_lum - 0.075, ui + 0.12, z_lum + 0.075, "iluminacao", chave_oc="objetos", opaco=False)
                _add_linha_v(v_eff, [(ui - 0.09, z_lum - 0.075), (ui - 0.22, z_lum - 0.30)], "led_indireto", chave_oc="objetos", tracejado=True)
                _add_linha_v(v_eff, [(ui + 0.09, z_lum - 0.075), (ui + 0.22, z_lum - 0.30)], "led_indireto", chave_oc="objetos", tracejado=True)
                itens.append({
                    "kind": "texto_vista",
                    "v": v_eff,
                    "u": ui,
                    "z": z_lum + 0.11,
                    "texto": f"{il['id']} REF.",
                    "h": 0.05,
                    "camada": "textos",
                })

            else:  # spot / dicroica
                _add_box_v(v_eff, ui - 0.055, z_lum - 0.025, ui + 0.055, z_lum, "iluminacao", chave_oc="objetos", opaco=False)
                _add_linha_v(v_eff, [(ui - 0.035, z_lum - 0.028), (ui + 0.035, z_lum - 0.028)], "led_indireto", chave_oc="objetos")
        except Exception:
            continue

    return itens


# ==============================================================================
# CAMADA DE COMPATIBILIDADE RETROATIVA (motor_planta_infra_2d / abas legadas)
# ==============================================================================

def _carregar_catalogo_luminarias_compat() -> dict:
    try:
        from catalogos import catalogo_infra as cinfra
        cat = getattr(cinfra, "CATALOGO_LUMINARIAS", None)
        if isinstance(cat, dict) and cat:
            return dict(cat)
    except Exception:
        pass
    return {
        "Spot Embutido DICROICA 7W": {"potencia_w": 7.0, "fluxo_lm": 560.0, "temp_cor": "3000K (Branco Quente)", "tensao": "Bivolt", "linear": False},
        "Plafon LED Sobrepor 24W": {"potencia_w": 24.0, "fluxo_lm": 2100.0, "temp_cor": "4000K (Branco Neutro)", "tensao": "Bivolt", "linear": False},
        "Painel LED Embutir 36W": {"potencia_w": 36.0, "fluxo_lm": 3000.0, "temp_cor": "4000K (Branco Neutro)", "tensao": "Bivolt", "linear": False},
        "Pendente Decorativo LED 15W": {"potencia_w": 15.0, "fluxo_lm": 1200.0, "temp_cor": "3000K (Branco Quente)", "tensao": "Bivolt", "linear": False},
        "Arandela Parede LED 8W": {"potencia_w": 8.0, "fluxo_lm": 640.0, "temp_cor": "3000K (Branco Quente)", "tensao": "Bivolt", "linear": False},
        "Perfil LED Embutido 24V 18W/m": {"potencia_w": 18.0, "fluxo_lm": 1600.0, "temp_cor": "3000K (Branco Quente)", "tensao": "24V", "linear": True},
    }


CATALOGO_LUMINARIAS = _carregar_catalogo_luminarias_compat()
OPCOES_LUMINARIAS = list(CATALOGO_LUMINARIAS.keys())
OPCOES_TEMPERATURA_COR = list(OPCOES_TEMP_COR_GESSO)
TIPOS_GESSO = list(OPCOES_TIPO_GESSO)


def proximo_id_iluminacao(dados_ou_lista=None) -> str:
    lista = dados_ou_lista.get("iluminacao", []) if isinstance(dados_ou_lista, dict) else (dados_ou_lista or [])
    nums = []
    for item in lista:
        if isinstance(item, dict):
            m = re.match(r"^IL(\d+)$", str(item.get("id", "")), flags=re.I)
            if m:
                nums.append(int(m.group(1)))
    return f"IL{max(nums + [0]) + 1:02d}"


def proximo_id_gesso(dados_ou_lista=None) -> str:
    lista = dados_ou_lista.get("gesso_complexo", []) if isinstance(dados_ou_lista, dict) else (dados_ou_lista or [])
    nums = []
    for item in lista:
        if isinstance(item, dict):
            m = re.match(r"^GS(\d+)$", str(item.get("id", "")), flags=re.I)
            if m:
                nums.append(int(m.group(1)))
    return f"GS{max(nums + [0]) + 1:02d}"


def criar_ponto_iluminacao(*args, **kwargs) -> dict:
    """Cria e normaliza um ponto de iluminação aceitando assinaturas posicionais ou nomeadas."""
    dados_ref = kwargs.get("dados") if isinstance(kwargs.get("dados"), dict) else None
    cat = _carregar_catalogo_luminarias_compat()

    item: dict[str, Any] = {}
    if args and isinstance(args[0], dict):
        item.update(args[0])
    else:
        # Assinaturas comuns legadas: (modelo, cx, cy, ...) ou (idx, modelo, cx, cy, ...)
        pos = list(args)
        if pos and isinstance(pos[0], int):
            item["id"] = f"IL{pos.pop(0):02d}"
        if pos and isinstance(pos[0], str):
            item["modelo"] = pos.pop(0)
        if len(pos) >= 2 and isinstance(pos[0], (int, float)) and isinstance(pos[1], (int, float)):
            item["cx"] = float(pos.pop(0))
            item["cy"] = float(pos.pop(0))
        if pos and isinstance(pos[0], (int, float)):
            item["altura_z"] = float(pos.pop(0))
        if pos and isinstance(pos[0], str):
            item["ambiente"] = pos.pop(0)

    for k, v in kwargs.items():
        if k not in ("dados", "cfg", "cfg_global"):
            item[k] = v

    if not item.get("id"):
        if dados_ref is not None:
            item["id"] = proximo_id_iluminacao(dados_ref)
        elif "idx" in kwargs:
            item["id"] = f"IL{_safe_int(kwargs['idx'], 1, 1):02d}"
        else:
            item["id"] = "IL01"

    mod = str(item.get("modelo") or "Spot Embutido DICROICA 7W").strip() or "Spot Embutido DICROICA 7W"
    spec = cat.get(mod, {})
    item.setdefault("modelo", mod)
    item.setdefault("potencia_w", spec.get("potencia_w", 7.0))
    item.setdefault("fluxo_lm", spec.get("fluxo_lm", 560.0))
    item.setdefault("temp_cor", spec.get("temp_cor", "3000K (Branco Quente)"))
    item.setdefault("tensao", spec.get("tensao", "Bivolt"))
    item.setdefault("linear", spec.get("linear", False))
    item.setdefault("quadro_id", "QDG")
    item.setdefault("circuito", "IL01")
    return normalizar_ponto_iluminacao(item, idx=_safe_int(kwargs.get("idx", 1), 1, 1))


def criar_elemento_gesso(*args, **kwargs) -> dict:
    """Cria e normaliza uma peça de gesso complexo aceitando assinaturas posicionais ou nomeadas."""
    dados_ref = kwargs.get("dados") if isinstance(kwargs.get("dados"), dict) else None
    cfg_ref = kwargs.get("cfg_global") or kwargs.get("cfg")
    if not isinstance(cfg_ref, dict):
        cfg_ref = {}

    item: dict[str, Any] = {}
    if args and isinstance(args[0], dict):
        item.update(args[0])
    else:
        pos = list(args)
        if pos and isinstance(pos[0], int):
            item["id"] = f"GS{pos.pop(0):02d}"
        if pos and isinstance(pos[0], str):
            s0 = pos.pop(0)
            if any(k in _norm_txt(s0) for k in ("SANCA", "TABIC", "CORTIN", "ILHA", "RASGO", "FORRO")):
                item["tipo_gesso"] = s0
            else:
                item["ambiente"] = s0
        if pos and isinstance(pos[0], str):
            if "tipo_gesso" not in item:
                item["tipo_gesso"] = pos.pop(0)
            elif "ambiente" not in item:
                item["ambiente"] = pos.pop(0)
        if len(pos) >= 2 and isinstance(pos[0], (int, float)) and isinstance(pos[1], (int, float)):
            item["cx"] = float(pos.pop(0))
            item["cy"] = float(pos.pop(0))

    for k, v in kwargs.items():
        if k not in ("dados", "cfg", "cfg_global"):
            item[k] = v

    if not item.get("id"):
        if dados_ref is not None:
            item["id"] = proximo_id_gesso(dados_ref)
        elif "idx" in kwargs:
            item["id"] = f"GS{_safe_int(kwargs['idx'], 1, 1):02d}"
        else:
            item["id"] = "GS01"

    return normalizar_gesso_complexo(item, dados=dados_ref, cfg_global=cfg_ref, idx=_safe_int(kwargs.get("idx", 1), 1, 1))


def gerar_grade_spots(
    dados: dict,
    ambiente_nome: str = "",
    nx: int = 2,
    ny: int = 2,
    modelo: str = "Spot Embutido DICROICA 7W",
    margem_m: float = 0.45,
    quadro_id: str = "QDG",
    circuito: str = "IL01",
    *args,
    **kwargs,
) -> list[dict]:
    """Gera uma grade uniforme de spots/luminárias dentro do ambiente selecionado."""
    ax0, ay0, ax1, ay1, _ = _bounds_do_ambiente(dados or {}, ambiente_nome)
    amb = _obter_ambiente_por_nome(dados or {}, ambiente_nome)
    z_inst = _safe_float((amb.get("nivel_piso", 0.0) + amb.get("altura_gesso", 2.70)) if amb else 2.70, 2.70)
    nx_ok = max(1, min(12, _safe_int(nx, 2)))
    ny_ok = max(1, min(12, _safe_int(ny, 2)))
    mg = max(0.10, min(0.45 * min(ax1 - ax0, ay1 - ay0), _safe_float(margem_m, 0.45)))

    xs = [0.5 * (ax0 + ax1)] if nx_ok == 1 else [ax0 + mg + i * ((ax1 - ax0 - 2 * mg) / (nx_ok - 1)) for i in range(nx_ok)]
    ys = [0.5 * (ay0 + ay1)] if ny_ok == 1 else [ay0 + mg + j * ((ay1 - ay0 - 2 * mg) / (ny_ok - 1)) for j in range(ny_ok)]

    novos = []
    base_num = int(re.sub(r"\D", "", proximo_id_iluminacao(dados)) or "1")
    for x in xs:
        for y in ys:
            novos.append(criar_ponto_iluminacao(
                id=f"IL{base_num:02d}",
                modelo=modelo,
                cx=round(x, 4),
                cy=round(y, 4),
                altura_z=round(z_inst, 2),
                ambiente=ambiente_nome,
                quadro_id=quadro_id,
                circuito=circuito,
            ))
            base_num += 1
    return novos


def analisar_iluminacao_nbr(dados: dict, cfg_global: dict | None = None, *args, **kwargs) -> list[dict]:
    """Calcula estimativa de iluminância média (lux) por ambiente conforme NBR ISO/CIE 8995-1."""
    metas_lux = {
        "COZINH": 300, "ESCRIT": 500, "HOME": 500, "ESTUD": 500,
        "BANH": 200, "LAVAB": 200, "AREA DE SERV": 200, "LAVAND": 200,
        "SALA": 150, "ESTAR": 150, "JANTAR": 150, "QUART": 150, "SUIT": 150,
        "CORRED": 100, "CIRCUL": 100, "HALL": 100, "GARAG": 100, "VARAND": 100,
    }
    resultados = []
    ilums = [normalizar_ponto_iluminacao(dict(x)) for x in (dados.get("iluminacao") or []) if isinstance(x, dict) and _safe_bool(x.get("ativo", True), True)]
    gessos = [normalizar_gesso_complexo(dict(g), dados=dados, cfg_global=cfg_global) for g in (dados.get("gesso_complexo") or []) if isinstance(g, dict) and _safe_bool(g.get("ativo", True), True)]

    for amb in dados.get("ambientes", []) or []:
        nome = str(amb.get("nome") or "Ambiente")
        area = max(0.5, _safe_float(amb.get("area"), 10.0))
        nu = _norm_txt(nome)
        meta = next((v for k, v in metas_lux.items() if k in nu), 150)

        flx_tot = 0.0
        pot_tot = 0.0
        qtd_pts = 0
        for il in ilums:
            if _norm_txt(il.get("ambiente", "")) == nu:
                mult = il["comprimento_m"] if il["linear"] else float(il["qtd_no_ponto"])
                flx_tot += il["fluxo_lm"] * mult
                pot_tot += il["potencia_w"] * mult
                qtd_pts += 1
        for gs in gessos:
            if gs["tem_led_indireto"] and _norm_txt(gs.get("ambiente", "")) == nu:
                flx_tot += gs["comprimento_m"] * 900.0 * 0.55
                pot_tot += gs["comprimento_m"] * gs["potencia_led_w_m"]

        # Método dos lúmens simplificado (Fu=0.65, Fm=0.80 -> rendimento líquido ~0.52)
        lux_est = round((flx_tot * 0.52) / area, 1)
        status = "🟢 Adequado" if lux_est >= meta * 0.90 else ("🟠 Baixo" if lux_est > 0 else "⚪ Sem pontos")
        resultados.append({
            "Ambiente": nome,
            "Área (m²)": round(area, 2),
            "Pontos": qtd_pts,
            "Potência (W)": round(pot_tot, 1),
            "Fluxo Total (lm)": round(flx_tot, 0),
            "Iluminância Est. (lux)": lux_est,
            "Meta NBR 8995 (lux)": meta,
            "Status": status,
        })
    return resultados


# Aliases explícitos comuns usados em módulos legados (incluindo motor_planta_infra_2d)
normalizar_gesso = normalizar_gesso_complexo
normalizar_gesso_dict = normalizar_gesso_complexo
normalizar_elemento_gesso = normalizar_gesso_complexo
normalizar_peca_gesso = normalizar_gesso_complexo
normalizar_sanca = normalizar_gesso_complexo
normalizar_iluminacao = normalizar_ponto_iluminacao
normalizar_iluminacao_dict = normalizar_ponto_iluminacao
normalizar_luminaria = normalizar_ponto_iluminacao
criar_gesso_complexo = criar_elemento_gesso
criar_gesso_padrao = criar_elemento_gesso
criar_gesso = criar_elemento_gesso
criar_sanca = criar_elemento_gesso
criar_sanca_padrao = criar_elemento_gesso
criar_iluminacao_padrao = criar_ponto_iluminacao
criar_luminaria = criar_ponto_iluminacao
criar_luminaria_padrao = criar_ponto_iluminacao
gerar_grade_iluminacao = gerar_grade_spots
gerar_malhas_3d_gesso_iluminacao = gerar_malhas_3d_gesso_luz
analisar_iluminacao_nbr8995 = analisar_iluminacao_nbr
calcular_lux_ambientes = analisar_iluminacao_nbr
calcular_iluminacao_ambientes = analisar_iluminacao_nbr
calcular_quantitativo_gesso = calcular_quantitativo_gesso_led


def __getattr__(name: str):
    """
    PEP 562: resolve automaticamente qualquer nome legado importado por módulos antigos
    (ex.: `motor_planta_infra_2d.py`), evitando `ImportError` durante o carregamento do app.
    """
    if name.startswith("__") and name.endswith("__"):
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

    nu = name.upper()
    # Constantes / catálogos em CAIXA ALTA
    if name.isupper():
        if "TEMP" in nu or "COR" in nu:
            return OPCOES_TEMP_COR_GESSO
        if "LUMIN" in nu or "ILUM" in nu:
            return CATALOGO_LUMINARIAS if ("CATALOGO" in nu or "SPEC" in nu or "MAP" in nu) else OPCOES_LUMINARIAS
        if "GESSO" in nu or "SANCA" in nu:
            return OPCOES_TIPO_GESSO
        return []

    nl = name.lower()
    if "normaliz" in nl:
        return normalizar_gesso_complexo if ("gesso" in nl or "sanca" in nl) else normalizar_ponto_iluminacao
    if any(k in nl for k in ("criar", "novo", "nova", "default", "padrao")):
        if "id" in nl:
            return proximo_id_gesso if ("gesso" in nl or "sanca" in nl) else proximo_id_iluminacao
        return criar_elemento_gesso if ("gesso" in nl or "sanca" in nl) else criar_ponto_iluminacao
    if "prox" in nl and "id" in nl:
        return proximo_id_gesso if ("gesso" in nl or "sanca" in nl) else proximo_id_iluminacao
    if "grade" in nl or "distribu" in nl:
        return gerar_grade_spots
    if "malha" in nl or "3d" in nl:
        return gerar_malhas_3d_gesso_luz
    if "lux" in nl or "nbr" in nl or "analis" in nl:
        return analisar_iluminacao_nbr
    if "quant" in nl or "resum" in nl:
        return calcular_quantitativo_gesso_led
    if "geometria" in nl or "poligono" in nl:
        return obter_geometria_2d_gesso

    def _compat_fallback(*args, **kwargs):
        if args and isinstance(args[0], dict):
            return args[0]
        return {}

    _compat_fallback.__name__ = name
    return _compat_fallback
