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
    "Sanca Aberta (Luz Indireta)",
    "Sanca Fechada (Rebaixo / Moldura)",
    "Tabica Metálica / Dilatação",
    "Cortineiro Iluminado (Recuo p/ Cortina)",
    "Ilha / Placa Flutuante (LED Perimetral)",
    "Rasgo / Canaleta de Luz Embutida",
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
        if "INVERT" in tu or "RASGO LAT" in tu:
            tipo_raw = OPCOES_TIPO_GESSO[0]
        elif "ABERT" in tu:
            tipo_raw = OPCOES_TIPO_GESSO[1]
        elif "FECHAD" in tu or "MOLDUR" in tu:
            tipo_raw = OPCOES_TIPO_GESSO[2]
        elif "TABIC" in tu:
            tipo_raw = OPCOES_TIPO_GESSO[3]
        elif "CORTIN" in tu:
            tipo_raw = OPCOES_TIPO_GESSO[4]
        elif "ILHA" in tu or "FLUTU" in tu:
            tipo_raw = OPCOES_TIPO_GESSO[5]
        elif "RASGO" in tu or "CANALET" in tu:
            tipo_raw = OPCOES_TIPO_GESSO[6]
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

    gs["altura_abertura_luz"] = round(_safe_float(gs.get("altura_abertura_luz"), 0.08, 0.01, 0.60), 3)
    gs["altura_testeira"] = round(_safe_float(gs.get("altura_testeira"), 0.05, 0.01, 0.50), 3)
    gs["largura_rasgo_luz"] = round(_safe_float(gs.get("largura_rasgo_luz"), 0.12 if "Tabica" not in tipo_raw else 0.03, 0.015, 1.50), 4)
    gs["largura_aba_led"] = round(_safe_float(gs.get("largura_aba_led"), 0.07, 0.015, 0.50), 4)

    led_def = any(k in tipo_raw for k in ("Luz Indireta", "Iluminado", "LED", "Canaleta"))
    gs["tem_led_indireto"] = _safe_bool(gs.get("tem_led_indireto", led_def), led_def)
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

        for idx_p, ring in enumerate(g2["poligonos_gesso"]):
            fig.add_trace(go.Scatter(
                x=[p[0] for p in ring],
                y=[p[1] for p in ring],
                mode="lines",
                fill="toself",
                fillcolor=fill_c,
                line=dict(color=line_c, width=2.4 if dest else 1.5),
                name=f"{gs['id']} — {gs['tipo_gesso'][:24]}",
                showlegend=(idx_p == 0),
            ))

        for idx_r, ring_r in enumerate(g2["poligonos_rasgo"]):
            fig.add_trace(go.Scatter(
                x=[p[0] for p in ring_r],
                y=[p[1] for p in ring_r],
                mode="lines",
                fill="toself",
                fillcolor="rgba(239,68,68,0.24)",
                line=dict(color="#ef4444", width=1.6),
                name=f"Rasgo {gs['id']}",
                showlegend=(idx_r == 0 and dest),
            ))

        if gs["tem_led_indireto"] and g2["led_segmentos"]:
            lx, ly = [], []
            for p1, p2 in g2["led_segmentos"]:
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
        legend=dict(orientation="h", yanchor="bottom", y=-0.22, x=0.0, font=dict(size=10)),
        margin=dict(l=42, r=18, t=42, b=52),
        height=430,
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
    amb = _obter_ambiente_por_nome(dados, ambiente_nome)
    ax0, ay0, ax1, ay1, _ = _bounds_do_ambiente(dados, ambiente_nome)
    z_piso = _safe_float(amb.get("nivel_piso") if amb else cfg_global.get("nivel_piso_base"), 0.0)
    z_laje = _safe_float(gs_alvo.get("altura_laje") if gs_alvo else cfg_global.get("nivel_laje_sup"), 2.90)
    esp_laje = _safe_float(cfg_global.get("espessura_laje_sup"), 0.12, 0.06, 0.40)

    if gs_alvo is not None:
        gs = normalizar_gesso_complexo(dict(gs_alvo), dados=dados, cfg_global=cfg_global)
    else:
        gs = normalizar_gesso_complexo({"ambiente": ambiente_nome}, dados=dados, cfg_global=cfg_global)

    z_forro = gs["altura_forro_principal"]
    z_inf = gs["altura_z"]
    esp = gs["espessura_placa"]
    h_abert = gs["altura_abertura_luz"]
    h_test = gs["altura_testeira"]
    larg_s = gs["largura_sanca"]
    larg_r = gs["largura_rasgo_luz"]
    aba_led = gs["largura_aba_led"]
    tipo = gs["tipo_gesso"]
    tem_led = gs["tem_led_indireto"]

    bg = "#0b1220" if fundo_escuro else "#ffffff"
    cor_txt = "#f8fafc" if fundo_escuro else "#0f172a"
    cor_grid = "#1e293b" if fundo_escuro else "#e2e8f0"
    fill_par = "rgba(100,116,139,0.55)" if fundo_escuro else "rgba(148,163,184,0.45)"
    fill_laje = "rgba(71,85,105,0.70)" if fundo_escuro else "rgba(100,116,139,0.40)"
    fill_gesso = "rgba(224,242,254,0.88)" if fundo_escuro else "rgba(186,230,253,0.92)"
    line_gesso = "#38bdf8" if fundo_escuro else "#0284c7"

    fig = go.Figure()

    if "Ampliação" in str(modo_zoom) or "1:5" in str(modo_zoom):
        off_ex = gs["offset_norte"] if gs["lado_norte"] else (gs["offset_leste"] if gs["lado_leste"] else (gs["offset_sul"] if gs["lado_sul"] else gs["offset_oeste"]))
        if gs["modo_geometria"] == OPCOES_MODO_GEOMETRIA_GESSO[2]:
            off_ex = gs["offset_poligono_m"]
        x_par_esq = -0.15
        x_par_face = 0.0
        x_fim_det = max(0.85, off_ex + max(larg_s, larg_r) + 0.45)
        z_bot_view = min(z_inf, z_forro) - 0.25
        z_top_view = z_laje + esp_laje + 0.08

        _retangulo_plotly(fig, x_par_esq, z_bot_view, x_par_face, z_laje + esp_laje, fill_par, "#94a3b8", 2.0, "Alvenaria / Parede", True)
        _retangulo_plotly(fig, x_par_esq, z_laje, x_fim_det, z_laje + esp_laje, fill_laje, "#cbd5e1", 2.0, "Laje Superior", True)

        x_tir = min(x_fim_det - 0.12, off_ex + larg_s + 0.22)
        fig.add_trace(go.Scatter(
            x=[x_tir, x_tir], y=[z_forro + esp, z_laje], mode="lines",
            line=dict(color="#64748b", width=1.4, dash="dot"), name="Tirante / Perfil F530",
        ))

        if "Invertida" in tipo or "Cortineiro" in tipo or "Tabica" in tipo:
            if off_ex > 0.008:
                _retangulo_plotly(fig, 0.0, z_forro, off_ex, z_forro + esp, fill_gesso, line_gesso, 2.0, "Forro Principal (Colado Parede)", True)
                z_sub = min(z_laje, z_forro + h_abert + h_test)
                _retangulo_plotly(fig, off_ex - esp, z_forro, off_ex, z_sub, fill_gesso, line_gesso, 1.8)

            x_rasgo_0 = off_ex
            x_rasgo_1 = off_ex + larg_r
            z_topo_rasgo = min(z_laje, max(z_inf, z_forro) + h_abert)
            _retangulo_plotly(fig, x_rasgo_1, z_inf, x_fim_det, z_inf + esp, fill_gesso, line_gesso, 2.2, "Forro / Rebaixo de Gesso", True)
            _retangulo_plotly(fig, x_rasgo_1, z_inf + esp, x_rasgo_1 + esp, min(z_laje, z_inf + esp + h_test), fill_gesso, line_gesso, 2.0)
            if abs(z_forro - z_inf) > 0.008 and larg_s > larg_r + 0.02:
                x_deg = off_ex + larg_s
                _retangulo_plotly(fig, x_deg, z_inf + esp, x_deg + esp, z_forro + esp, fill_gesso, line_gesso, 1.8)
                _retangulo_plotly(fig, x_deg, z_forro, x_fim_det, z_forro + esp, fill_gesso, line_gesso, 2.0)

            if tem_led:
                x_led = x_rasgo_1 - min(0.025, larg_r * 0.25)
                z_led = z_inf + esp + min(0.025, h_test * 0.5)
                fig.add_trace(go.Scatter(
                    x=[x_rasgo_0 + 0.01, x_led, x_rasgo_0 + 0.01],
                    y=[z_topo_rasgo, z_led, z_inf - 0.06],
                    mode="lines", fill="toself", fillcolor="rgba(250,204,21,0.16)",
                    line=dict(color="rgba(250,204,21,0.0)"), showlegend=False, hoverinfo="skip",
                ))
                _retangulo_plotly(fig, x_led - 0.012, z_led - 0.010, x_led + 0.012, z_led + 0.010, "#facc15", "#eab308", 2.0, f"Fita LED ({gs['potencia_led_w_m']:.0f}W/m • {gs['temp_cor_led'].split(' ')[0]})", True)

            if off_ex > 0.008:
                _cota_horizontal_plotly(fig, 0.0, off_ex, z_forro - 0.06, f"Offset {off_ex*100:.1f} cm", "#34d399", -0.025)
            _cota_horizontal_plotly(fig, x_rasgo_0, x_rasgo_1, z_inf - 0.09, f"Rasgo {larg_r*100:.1f} cm", "#f43f5e", -0.025)
            _cota_vertical_plotly(fig, x_rasgo_1 + 0.06, z_inf, z_inf + esp + h_test, f"Testeira {h_test*100:.1f} cm", "#fb923c", 0.025)
            _cota_vertical_plotly(fig, x_fim_det + 0.04, z_inf, z_laje, f"Laje-Sanca {(z_laje - z_inf)*100:.1f} cm", "#38bdf8", 0.025)

        elif "Aberta" in tipo:
            x_s0 = off_ex
            x_s1 = off_ex + larg_s
            _retangulo_plotly(fig, x_s0, z_inf, x_s1, z_inf + esp, fill_gesso, line_gesso, 2.2, "Sanca Aberta (Base)", True)
            _retangulo_plotly(fig, x_s1 - esp, z_inf + esp, x_s1, min(z_forro - 0.01, z_inf + esp + h_test), fill_gesso, line_gesso, 2.0)
            _retangulo_plotly(fig, 0.0, z_forro, x_fim_det, z_forro + esp, fill_gesso, line_gesso, 2.0, "Forro Principal", True)
            if tem_led:
                x_led = x_s1 - esp - min(0.025, aba_led * 0.4)
                z_led = z_inf + esp + 0.012
                fig.add_trace(go.Scatter(
                    x=[x_led, x_s1 + 0.28, x_s1 - 0.02],
                    y=[z_led, z_forro, z_forro],
                    mode="lines", fill="toself", fillcolor="rgba(250,204,21,0.18)",
                    line=dict(color="rgba(250,204,21,0.0)"), showlegend=False, hoverinfo="skip",
                ))
                _retangulo_plotly(fig, x_led - 0.012, z_led - 0.010, x_led + 0.012, z_led + 0.010, "#facc15", "#eab308", 2.0, f"Fita LED ({gs['potencia_led_w_m']:.0f}W/m)", True)

            if off_ex > 0.008:
                _cota_horizontal_plotly(fig, 0.0, x_s0, z_inf - 0.06, f"Offset {off_ex*100:.1f} cm", "#34d399", -0.025)
            _cota_horizontal_plotly(fig, x_s0, x_s1, z_inf - 0.11, f"Larg. Sanca {larg_s*100:.1f} cm", "#38bdf8", -0.025)
            _cota_vertical_plotly(fig, x_s1 + 0.05, z_inf + esp + h_test, z_forro, f"Abertura {max(0.0, z_forro - (z_inf + esp + h_test))*100:.1f} cm", "#fde047", 0.025)
            _cota_vertical_plotly(fig, x_s1 + 0.22, z_inf, z_forro, f"Rebaixo {(z_forro - z_inf)*100:.1f} cm", "#fb923c", 0.025)

        elif "Ilha" in tipo or "Flutuante" in tipo:
            x_i0 = max(0.18, off_ex)
            x_i1 = x_fim_det - 0.08
            _retangulo_plotly(fig, 0.0, z_forro, x_fim_det, z_forro + esp, fill_gesso, line_gesso, 2.0, "Forro Principal", True)
            _retangulo_plotly(fig, x_i0, z_inf, x_i1, z_inf + max(esp, 0.04), fill_gesso, line_gesso, 2.2, "Ilha Flutuante", True)
            _retangulo_plotly(fig, x_i0 + aba_led, z_inf + max(esp, 0.04), x_i1, z_forro, "rgba(148,163,184,0.30)", "#94a3b8", 1.4, "Recuo / Estrutura Ilha", True)
            if tem_led:
                x_led = x_i0 + aba_led * 0.5
                z_led = z_inf + max(esp, 0.04) + 0.012
                _retangulo_plotly(fig, x_led - 0.012, z_led - 0.010, x_led + 0.012, z_led + 0.010, "#facc15", "#eab308", 2.0, "Fita LED Perimetral", True)
            _cota_horizontal_plotly(fig, 0.0, x_i0, z_inf - 0.08, f"Afast. Parede {x_i0*100:.1f} cm", "#34d399", -0.025)
            _cota_vertical_plotly(fig, x_i0 - 0.06, z_inf, z_forro, f"Rebaixo {(z_forro - z_inf)*100:.1f} cm", "#fb923c", -0.025)

        else:
            x_s0 = off_ex
            x_s1 = off_ex + larg_s
            if "Canaleta" in tipo or "Rasgo" in tipo:
                _retangulo_plotly(fig, 0.0, z_forro, x_s0, z_forro + esp, fill_gesso, line_gesso, 2.0, "Forro Principal", True)
                _retangulo_plotly(fig, x_s1, z_forro, x_fim_det, z_forro + esp, fill_gesso, line_gesso, 2.0)
                z_teto_c = min(z_laje, z_forro + h_abert)
                _retangulo_plotly(fig, x_s0 - esp, z_forro, x_s0, z_teto_c, fill_gesso, line_gesso, 1.8)
                _retangulo_plotly(fig, x_s1, z_forro, x_s1 + esp, z_teto_c, fill_gesso, line_gesso, 1.8)
                _retangulo_plotly(fig, x_s0 - esp, z_teto_c, x_s1 + esp, z_teto_c + esp, fill_gesso, line_gesso, 1.8, "Fundo Canaleta", True)
                if tem_led:
                    _retangulo_plotly(fig, 0.5*(x_s0+x_s1)-0.015, z_teto_c - 0.015, 0.5*(x_s0+x_s1)+0.015, z_teto_c, "#facc15", "#eab308", 2.0, "LED Embutido", True)
                _cota_horizontal_plotly(fig, x_s0, x_s1, z_forro - 0.08, f"Larg. Rasgo {larg_s*100:.1f} cm", "#f43f5e", -0.025)
                _cota_vertical_plotly(fig, x_s1 + 0.06, z_forro, z_teto_c, f"Prof. {h_abert*100:.1f} cm", "#fde047", 0.025)
            else:
                _retangulo_plotly(fig, x_s0, z_inf, x_s1, z_forro + esp, fill_gesso, line_gesso, 2.2, "Sanca Fechada / Rebaixo", True)
                _retangulo_plotly(fig, x_s1, z_forro, x_fim_det, z_forro + esp, fill_gesso, line_gesso, 2.0, "Forro Principal", True)
                _cota_horizontal_plotly(fig, x_s0, x_s1, z_inf - 0.08, f"Larg. {larg_s*100:.1f} cm", "#38bdf8", -0.025)
                _cota_vertical_plotly(fig, x_s1 + 0.06, z_inf, z_forro, f"Rebaixo {(z_forro - z_inf)*100:.1f} cm", "#fb923c", 0.025)

        for z_ref, lbl_z, col_z in (
            (z_laje, f"Laje +{z_laje:.2f}m", "#cbd5e1"),
            (z_forro, f"Forro +{z_forro:.2f}m (chapa {esp*100:.1f}cm)", "#38bdf8"),
            (z_inf, f"Sanca/Rebaixo +{z_inf:.2f}m", "#facc15"),
        ):
            fig.add_hline(y=z_ref, line_dash="dot", line_color=col_z, line_width=0.9, opacity=0.55)
            fig.add_annotation(
                x=x_par_esq + 0.01, y=z_ref + 0.012,
                text=f"<b>{lbl_z}</b>", showarrow=False, xanchor="left",
                font=dict(color=col_z, size=9.5),
            )

        fig.update_layout(
            title=dict(text=f"🔍 Detalhamento Construtivo 1:5 — {gs['id']} ({tipo})", font=dict(size=13, color=cor_txt)),
            paper_bgcolor=bg, plot_bgcolor=bg, font=dict(color=cor_txt),
            xaxis=dict(title="Corte Horizontal (m)", range=[x_par_esq - 0.06, x_fim_det + 0.34], gridcolor=cor_grid, zeroline=False, scaleanchor="y", scaleratio=1),
            yaxis=dict(title="Cota Z (m)", range=[z_bot_view, z_top_view], gridcolor=cor_grid, zeroline=False),
            legend=dict(orientation="h", yanchor="bottom", y=-0.22, x=0.0, font=dict(size=10)),
            margin=dict(l=46, r=18, t=42, b=52),
            height=430,
        )
        return fig

    eh_horiz = "Horizontal" in str(eixo_corte)
    u_min, u_max = (ax0, ax1) if eh_horiz else (ay0, ay1)
    pc = _safe_float(pos_corte, 0.5 * ((ay0 + ay1) if eh_horiz else (ax0 + ax1)))
    esp_par = 0.15

    _retangulo_plotly(fig, u_min - esp_par, z_piso - 0.12, u_max + esp_par, z_piso, fill_laje, "#94a3b8", 1.8, "Piso / Laje Base", True)
    _retangulo_plotly(fig, u_min - esp_par, z_laje, u_max + esp_par, z_laje + esp_laje, fill_laje, "#cbd5e1", 2.0, "Laje Superior", True)
    _retangulo_plotly(fig, u_min - esp_par, z_piso, u_min, z_laje, fill_par, "#94a3b8", 1.8, "Paredes", True)
    _retangulo_plotly(fig, u_max, z_piso, u_max + esp_par, z_laje, fill_par, "#94a3b8", 1.8)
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
            _retangulo_plotly(fig, ua, z_gi, ub, min(z_laje, gn["altura_forro_principal"] + gn["altura_abertura_luz"]), "rgba(239,68,68,0.22)", "#ef4444", 1.4)
            if gn["tem_led_indireto"]:
                _retangulo_plotly(fig, 0.5*(ua+ub)-0.015, z_gi + 0.02, 0.5*(ua+ub)+0.015, z_gi + 0.045, "#facc15", "#eab308", 1.8)

    _cota_vertical_plotly(fig, u_max + esp_par + 0.12, z_piso, z_forro, f"PD Forro {z_forro - z_piso:.2f}m", "#38bdf8", 0.04)
    if abs(z_forro - z_inf) > 0.008:
        _cota_vertical_plotly(fig, u_min - esp_par - 0.14, z_piso, z_inf, f"PD Sanca {z_inf - z_piso:.2f}m", "#facc15", -0.04)
    _cota_vertical_plotly(fig, u_max + esp_par + 0.12, z_forro, z_laje, f"Entref. {(z_laje - z_forro)*100:.0f}cm", "#94a3b8", 0.04)

    eixo_lbl = "Eixo X (m)" if eh_horiz else "Eixo Y (m)"
    fig.update_layout(
        title=dict(text=f"✂️ Corte Completo A-A' — {ambiente_nome or 'Ambiente'} ({'Y' if eh_horiz else 'X'}={pc:.2f}m)", font=dict(size=13, color=cor_txt)),
        paper_bgcolor=bg, plot_bgcolor=bg, font=dict(color=cor_txt),
        xaxis=dict(title=eixo_lbl, range=[u_min - 0.70, u_max + 0.75], gridcolor=cor_grid, zeroline=False, scaleanchor="y", scaleratio=1),
        yaxis=dict(title="Cota Z (m)", range=[z_piso - 0.25, z_laje + esp_laje + 0.25], gridcolor=cor_grid, zeroline=False),
        legend=dict(orientation="h", yanchor="bottom", y=-0.22, x=0.0, font=dict(size=10)),
        margin=dict(l=46, r=18, t=42, b=52),
        height=430,
    )
    return fig


def exportar_detalhamento_gesso_dxf(
    dados: dict,
    cfg_global: dict,
    ambiente_nome: str,
    gs_alvo: dict,
) -> bytes:
    """Exporta a planta do forro do ambiente e o detalhamento construtivo 1:5 em DXF para AutoCAD."""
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

    ox = ax1 + 1.20
    oy = ay0
    z_forro = gs["altura_forro_principal"]
    z_inf = gs["altura_z"]
    z_laje = gs["altura_laje"]
    esp = gs["espessura_placa"]
    larg_s = gs["largura_sanca"]
    larg_r = gs["largura_rasgo_luz"]
    h_test = gs["altura_testeira"]
    off_ex = gs["offset_norte"] if gs["lado_norte"] else gs["offset_leste"]
    w_det = max(0.90, off_ex + max(larg_s, larg_r) + 0.45)

    msp.add_lwpolyline([(ox - 0.15, oy + z_inf - 0.30), (ox, oy + z_inf - 0.30), (ox, oy + z_laje + 0.12), (ox - 0.15, oy + z_laje + 0.12), (ox - 0.15, oy + z_inf - 0.30)], dxfattribs={"layer": "ARQ_PAREDES"})
    msp.add_lwpolyline([(ox - 0.15, oy + z_laje), (ox + w_det, oy + z_laje), (ox + w_det, oy + z_laje + 0.12), (ox - 0.15, oy + z_laje + 0.12), (ox - 0.15, oy + z_laje)], dxfattribs={"layer": "ARQ_PAREDES"})
    msp.add_lwpolyline([(ox + off_ex + larg_r, oy + z_inf), (ox + w_det, oy + z_inf), (ox + w_det, oy + z_inf + esp), (ox + off_ex + larg_r, oy + z_inf + esp), (ox + off_ex + larg_r, oy + z_inf)], dxfattribs={"layer": "ARQ_GESSO_SANCA"})
    msp.add_lwpolyline([(ox + off_ex + larg_r, oy + z_inf + esp), (ox + off_ex + larg_r + esp, oy + z_inf + esp), (ox + off_ex + larg_r + esp, oy + z_inf + esp + h_test), (ox + off_ex + larg_r, oy + z_inf + esp + h_test), (ox + off_ex + larg_r, oy + z_inf + esp)], dxfattribs={"layer": "ARQ_GESSO_SANCA"})
    if off_ex > 0.008:
        msp.add_lwpolyline([(ox, oy + z_forro), (ox + off_ex, oy + z_forro), (ox + off_ex, oy + z_forro + esp), (ox, oy + z_forro + esp), (ox, oy + z_forro)], dxfattribs={"layer": "ARQ_GESSO_FORRO"})

    for idx_t, txt_d in enumerate([
        f"DETALHE CORTE - {gs['id']} ({ambiente_nome})",
        f"Laje: +{z_laje:.2f}m | Forro: +{z_forro:.2f}m | Sanca/Rebaixo: +{z_inf:.2f}m | Chapa: {esp*100:.1f}cm",
        f"Larg. Sanca: {larg_s*100:.1f}cm | Rasgo: {larg_r*100:.1f}cm | Testeira: {h_test*100:.1f}cm | Offset: {off_ex*100:.1f}cm",
        f"LED Indireto: {'Sim (' + str(g2['comprimento_led_m']) + 'm)' if gs['tem_led_indireto'] else 'Nao'}",
    ]):
        msp.add_text(txt_d, dxfattribs={"layer": "ARQ_GESSO_TEXTOS", "height": 0.06, "insert": (ox, oy + z_laje + 0.30 - idx_t * 0.09)})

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
    if sub_ex in ("ventilador_teto", "refletor_quintal", "pendente", "arandela", "linear", "plafon", "spot"):
        return sub_ex
    mu = _norm_txt(il.get("modelo", ""))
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
