"""
Motor Vetorizado de Mapa de Calor Luminotécnico (ABNT NBR ISO/CIE 8995-1)
e Conforto Térmico / Climatização Bioclimática (ABNT NBR 15220 / NBR 16401 / ASHRAE 55).

Executa 100% em NumPy vetorizado (~50–150 ms por planta completa), sem pesar nas demais abas.
"""

import hashlib
import json
import math
import numpy as np
import plotly.graph_objects as go
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

from catalogos import catalogo_bioclimatico as cbio
try:
    from motores import motor_integracao_ambientes as mint
except Exception:
    mint = None


def normalizar_cfg_bioclimatico(cfg_global: dict) -> dict:
    bio = cfg_global.setdefault("bioclimatico", {})
    for k, v in cbio.CFG_BIOCLIMATICO_PADRAO.items():
        bio.setdefault(k, v)
    bio.setdefault("integrar_abertos_auto", True)
    return bio


def assinatura_mapa_calor(dados: dict, bio: dict, modo_extra: str = "") -> str:
    """Gera hash leve para cache em `st.session_state`, evitando recálculos em reruns sem alteração."""
    resumo = {
        "amb": [(a.get("nome"), a.get("bounds"), a.get("nivel_piso"), a.get("altura_gesso"), a.get("tem_gesso")) for a in dados.get("ambientes", [])],
        "int_fis": [(g.get("id"), g.get("nome"), g.get("ambientes"), g.get("ativo"), g.get("ignorar_divisoria")) for g in (dados.get("integracoes_fisicas") or []) if isinstance(g, dict)],
        "esq": [(e.get("id"), e.get("ativa"), e.get("tipo"), e.get("p1_vao"), e.get("p2_vao"), e.get("altura"), e.get("peitoril")) for e in dados.get("esquadrias", [])],
        "ilu": [(i.get("id"), i.get("ativo"), i.get("ligada", True), i.get("trilho_id", ""), i.get("cx"), i.get("cy"), i.get("altura_z"), i.get("fluxo_lm"), i.get("potencia_w"), i.get("qtd_no_ponto"), i.get("linear"), i.get("comprimento_m"), i.get("rotacao_graus"), i.get("modelo")) for i in dados.get("iluminacao", [])],
        "ges": [(g.get("id"), g.get("ativo"), g.get("tem_led_indireto"), g.get("cx"), g.get("cy"), g.get("altura_z"), g.get("comprimento_m")) for g in dados.get("gesso_complexo", [])],
        "hvc": [(h.get("id"), h.get("ativo"), h.get("tipo"), h.get("cx"), h.get("cy"), h.get("rotacao_graus"), h.get("btu"), h.get("ambiente")) for h in dados.get("hvac", [])],
        "hum_l": [(o.get("id"), o.get("ativo"), o.get("modelo"), o.get("cx"), o.get("cy"), o.get("z_base")) for o in dados.get("humanizacao", []) if "Luminária" in str(o.get("modelo", "")) or "Fogão" in str(o.get("modelo", "")) or "Geladeira" in str(o.get("modelo", ""))],
        "n_par": len(dados.get("paredes", [])),
        "bio": bio,
        "modo": modo_extra,
    }
    return hashlib.md5(json.dumps(resumo, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]


# ==============================================================================
# 1. ASTRONOMIA SOLAR, IRRADIÂNCIA (ASHRAE) E TEMPERATURA HORÁRIA
# ==============================================================================

def _azimute_para_vetor_dxf(az_deg_norte_real: float, norte_graus: float) -> tuple[float, float]:
    """
    Converte um azimute geográfico (0°=Norte, 90°=Leste, 180°=Sul, 270°=Oeste)
    em vetor unitário `(vx, vy)` no sistema da planta DXF, onde `norte_graus` é o ângulo
    do Norte Real no sentido horário a partir do eixo +Y do DXF (0° = Norte para cima).
    """
    ang_dxf = math.radians(float(az_deg_norte_real) + float(norte_graus))
    return (math.sin(ang_dxf), math.cos(ang_dxf))


def calcular_posicao_solar(
    lat: float,
    lon: float,
    fuso: float,
    dia_ano: int,
    hora_local: float,
    norte_graus: float = 0.0,
    condicao_ceu: str = "Céu Claro (Sol Pleno)",
) -> dict:
    """Algoritmo astronômico solar (Duffie-Beckman / NOAA) + irradiância ASHRAE clear-sky."""
    ceu_spec = cbio.CONDICOES_CEU.get(condicao_ceu, cbio.CONDICOES_CEU["Céu Claro (Sol Pleno)"])
    kt_dir = float(ceu_spec["kt_dir"])
    kt_dif = float(ceu_spec["kt_dif"])

    B = math.radians((360.0 / 365.0) * (int(dia_ano) - 81))
    eot_min = 9.87 * math.sin(2 * B) - 7.53 * math.cos(B) - 1.5 * math.sin(B)
    meridiano_fuso = 15.0 * float(fuso)
    hora_solar = float(hora_local) + (4.0 * (float(lon) - meridiano_fuso) + eot_min) / 60.0
    ang_horario = math.radians(15.0 * (hora_solar - 12.0))

    decl = math.radians(23.45 * math.sin(math.radians((360.0 / 365.0) * (284 + int(dia_ano)))))
    phi = math.radians(float(lat))

    sin_alt = math.sin(phi) * math.sin(decl) + math.cos(phi) * math.cos(decl) * math.cos(ang_horario)
    sin_alt = max(-1.0, min(1.0, sin_alt))
    alt_rad = math.asin(sin_alt)
    alt_deg = math.degrees(alt_rad)

    cos_alt = max(1e-5, math.cos(alt_rad))
    cos_az = (math.sin(decl) - math.sin(phi) * sin_alt) / (max(1e-5, math.cos(phi)) * cos_alt)
    cos_az = max(-1.0, min(1.0, cos_az))
    az_deg = math.degrees(math.acos(cos_az))
    if ang_horario > 0:
        az_deg = (360.0 - az_deg) % 360.0

    # Vetor apontando PARA o sol em coordenadas da planta DXF
    sx_dxf, sy_dxf = _azimute_para_vetor_dxf(az_deg, norte_graus)
    sz_dxf = math.sin(alt_rad)

    if alt_deg <= 0.5 or (kt_dir == 0.0 and kt_dif == 0.0):
        i_dn = 0.0
        i_dif = 0.0
        i_glob_h = 0.0
        lux_ext_dif = 0.0
        lux_ext_dir = 0.0
    else:
        # Modelo ASHRAE simplificado de céu limpo (variação sazonal A, B, C)
        ang_saz = 2.0 * math.pi * (int(dia_ano) - 1) / 365.0
        A = 1160.0 + 75.0 * math.cos(ang_saz)
        B_at = 0.174 + 0.035 * math.cos(ang_saz - 2.6)
        C_dif = 0.095 + 0.04 * math.cos(ang_saz - 2.6)
        i_dn_clear = A * math.exp(-B_at / max(0.06, sin_alt))
        i_dn = max(0.0, i_dn_clear * kt_dir)
        i_dif = max(0.0, C_dif * i_dn_clear * kt_dif)
        i_glob_h = i_dn * sin_alt + i_dif
        # Eficácia luminosa solar típica: ~105 lm/W (direta) e ~120 lm/W (difusa celeste)
        lux_ext_dir = i_dn * sin_alt * 105.0
        lux_ext_dif = i_dif * 120.0

    return {
        "altitude_deg": round(alt_deg, 2),
        "azimute_deg": round(az_deg, 1),
        "sx_dxf": round(sx_dxf, 4),
        "sy_dxf": round(sy_dxf, 4),
        "sz_dxf": round(sz_dxf, 4),
        "i_dn": round(i_dn, 1),
        "i_dif": round(i_dif, 1),
        "i_glob_h": round(i_glob_h, 1),
        "lux_ext_dir": round(lux_ext_dir, 0),
        "lux_ext_dif": round(lux_ext_dif, 0),
        "eh_dia": alt_deg > 0.5 and (kt_dir > 0.0 or kt_dif > 0.0),
    }


def estimar_temperatura_horaria(bio: dict, hora: float) -> float:
    """Curva senoidal diurna realista entre Tmin (05:00) e Tmax (15:00) para a cidade e estação escolhidas."""
    cid = cbio.CIDADES_BRASIL_CLIMA.get(bio.get("cidade", ""), cbio.CIDADES_BRASIL_CLIMA["Personalizado (Lat/Lon Manual)"])
    _, _, _, est = cbio.DATAS_PRESET_SOL.get(bio.get("data_preset", ""), (12, 21, 355, "verao"))
    if est == "inverno":
        tmax, tmin = cid["t_inverno_max"], cid["t_inverno_min"]
    elif est == "equinocio":
        tmax = 0.5 * (cid["t_verao_max"] + cid["t_inverno_max"])
        tmin = 0.5 * (cid["t_verao_min"] + cid["t_inverno_min"])
    else:
        tmax, tmin = cid["t_verao_max"], cid["t_verao_min"]

    if not bio.get("temp_auto_cidade", True):
        # Usa temperatura informada pelo usuário como referência às 14:30 e mantém amplitude térmica
        amp = max(4.0, tmax - tmin)
        t_ref = float(bio.get("temp_ext_c", tmax))
        tmax = t_ref + 0.08 * amp
        tmin = t_ref - 0.92 * amp

    # Pico de temperatura por volta das 15:00, mínima por volta das 05:00
    fase = (float(hora) - 15.0) * math.pi / 12.0
    t_h = 0.5 * (tmax + tmin) + 0.5 * (tmax - tmin) * math.cos(fase)
    return round(float(t_h), 2)


# ==============================================================================
# 2. MALHA 2D VETORIZADA DE AMBIENTES + OCLUSÃO REAL POR PAREDES
# ==============================================================================

def _ponto_em_poligono_vetorizado(px: np.ndarray, py: np.ndarray, poly_pts: list) -> np.ndarray:
    """Ray-casting vetorizado em NumPy (100x mais rápido que loop Shapely ponto a ponto)."""
    pts = np.asarray(poly_pts, dtype=np.float64)
    if len(pts) < 3:
        return np.zeros(px.shape, dtype=bool)
    x1 = pts[:-1, 0]
    y1 = pts[:-1, 1]
    x2 = pts[1:, 0]
    y2 = pts[1:, 1]
    inside = np.zeros(px.shape, dtype=bool)
    for i in range(len(x1)):
        cond_y = (y1[i] > py) != (y2[i] > py)
        denom = (y2[i] - y1[i])
        if abs(denom) < 1e-12:
            continue
        x_int = x1[i] + (py - y1[i]) * (x2[i] - x1[i]) / denom
        inside ^= cond_y & (px < x_int)
    return inside


def _extrair_paredes_opacas_sem_vaos(dados: dict, ignorar_div_pares: set | None = None) -> np.ndarray:
    """
    Retorna array `(M, 4)` com segmentos `[x1, y1, x2, y2]` das paredes sólidas,
    recortando aberturas de portas/janelas ativas e, quando solicitado pelo usuário em uma
    integração manual (`ignorar_divisoria=True`), muretas/divisórias entre os ambientes unidos.
    """
    esqs_polys = []
    for e in dados.get("esquadrias", []):
        if not e.get("ativa", True):
            continue
        p1, p2 = e.get("p1_vao"), e.get("p2_vao")
        if p1 and p2:
            esqs_polys.append(LineString([p1, p2]).buffer(0.18))

    if ignorar_div_pares:
        amb_polys_map = {}
        for a in dados.get("ambientes") or []:
            pts_a = a.get("poligono") or []
            if len(pts_a) >= 3:
                try:
                    pa = Polygon(pts_a).buffer(0)
                    if not pa.is_empty:
                        amb_polys_map[str(a["nome"])] = pa
                except Exception:
                    pass
        for nm1, nm2 in ignorar_div_pares:
            p1a, p2a = amb_polys_map.get(nm1), amb_polys_map.get(nm2)
            if p1a is not None and p2a is not None:
                try:
                    inter = p1a.buffer(0.22).intersection(p2a.buffer(0.22))
                    if not inter.is_empty:
                        esqs_polys.append(inter.buffer(0.06))
                except Exception:
                    pass

    uniao_vaos = unary_union(esqs_polys) if esqs_polys else None

    segs = []
    for w in dados.get("paredes", []):
        p1 = (float(w["x1"]), float(w["y1"]))
        p2 = (float(w["x2"]), float(w["y2"]))
        ls = LineString([p1, p2])
        if ls.length < 0.08:
            continue
        if uniao_vaos is not None:
            try:
                diff = ls.difference(uniao_vaos)
                if diff.is_empty:
                    continue
                if diff.geom_type == "LineString":
                    if diff.length >= 0.10:
                        c = list(diff.coords)
                        segs.append([c[0][0], c[0][1], c[-1][0], c[-1][1]])
                elif diff.geom_type in ("MultiLineString", "GeometryCollection"):
                    for g in diff.geoms:
                        if g.geom_type == "LineString" and g.length >= 0.10:
                            c = list(g.coords)
                            segs.append([c[0][0], c[0][1], c[-1][0], c[-1][1]])
                continue
            except Exception:
                pass
        segs.append([p1[0], p1[1], p2[0], p2[1]])

    return np.asarray(segs, dtype=np.float64) if segs else np.zeros((0, 4), dtype=np.float64)


def _mascara_visibilidade_paredes(sx: float, sy: float, gx: np.ndarray, gy: np.ndarray, paredes_arr: np.ndarray, eps: float = 0.06) -> np.ndarray:
    """
    Retorna máscara booleana `vis[k]` (True = linha de visada livre entre `(sx, sy)` e `(gx[k], gy[k])`).
    100% vetorizada em NumPy: avalia ~4.000 pontos contra ~80 paredes em ~2 ms!
    """
    n_pts = gx.shape[0]
    if paredes_arr.shape[0] == 0 or n_pts == 0:
        return np.ones(n_pts, dtype=bool)

    dx = gx - sx  # (N,)
    dy = gy - sy  # (N,)
    vis = np.ones(n_pts, dtype=bool)

    for i in range(paredes_arr.shape[0]):
        wx1, wy1, wx2, wy2 = paredes_arr[i]
        # Rejeição rápida por distância / bounding box da parede
        wminx = min(wx1, wx2) - 0.02
        wmaxx = max(wx1, wx2) + 0.02
        wminy = min(wy1, wy2) - 0.02
        wmaxy = max(wy1, wy2) + 0.02

        cand = vis & (np.maximum(sx, gx) >= wminx) & (np.minimum(sx, gx) <= wmaxx) & (np.maximum(sy, gy) >= wminy) & (np.minimum(sy, gy) <= wmaxy)
        if not np.any(cand):
            continue

        wx = wx2 - wx1
        wy = wy2 - wy1
        dxc = dx[cand]
        dyc = dy[cand]
        denom = dxc * wy - dyc * wx
        ok_d = np.abs(denom) > 1e-9
        if not np.any(ok_d):
            continue

        qpx = wx1 - sx
        qpy = wy1 - sy
        t = np.zeros_like(denom)
        u = np.zeros_like(denom)
        t[ok_d] = (qpx * wy - qpy * wx) / denom[ok_d]
        u[ok_d] = (qpx * dyc[ok_d] - qpy * dxc[ok_d]) / denom[ok_d]

        # Bloqueia apenas se a parede cruzar estritamente entre a fonte e o ponto
        hit = ok_d & (t > 0.02) & (t < 0.995) & (u >= -0.005) & (u <= 1.005)
        if np.any(hit):
            idx_cand = np.flatnonzero(cand)
            vis[idx_cand[hit]] = False
            if not np.any(vis):
                break
    return vis


def preparar_malha_ambientes(dados: dict, resolucao_m: float = 0.18, usar_deteccao_auto: bool = True) -> dict:
    """Constrói grade 2D regular cobrindo todos os ambientes ativos com índice de ambiente por célula."""
    ambs = dados.get("ambientes") or []
    if not ambs:
        b = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]
        ambs = [{
            "id": "AMB_01", "nome": "Ambiente Geral", "area": max(1.0, (b[2] - b[0]) * (b[3] - b[1])),
            "cx": 0.5 * (b[0] + b[2]), "cy": 0.5 * (b[1] + b[3]),
            "bounds": list(b), "poligono": [(b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3]), (b[0], b[1])],
            "nivel_piso": 0.0, "altura_gesso": 2.70, "tem_gesso": True,
        }]

    xs_all, ys_all = [], []
    for a in ambs:
        ab = a.get("bounds")
        if ab and len(ab) == 4:
            xs_all.extend([float(ab[0]), float(ab[2])])
            ys_all.extend([float(ab[1]), float(ab[3])])
    if not xs_all:
        b = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]
        xmin, ymin, xmax, ymax = float(b[0]), float(b[1]), float(b[2]), float(b[3])
    else:
        xmin, xmax = min(xs_all) - 0.15, max(xs_all) + 0.15
        ymin, ymax = min(ys_all) - 0.15, max(ys_all) + 0.15

    dx_tot = max(1.0, xmax - xmin)
    dy_tot = max(1.0, ymax - ymin)
    res = max(0.08, min(0.50, float(resolucao_m)))
    # Auto-cap de segurança para plantas gigantes (> 500 m²) não passarem de ~7.500 células
    if (dx_tot / res) * (dy_tot / res) > 7500:
        res = math.sqrt((dx_tot * dy_tot) / 7500.0)

    nx = max(16, int(math.ceil(dx_tot / res)))
    ny = max(16, int(math.ceil(dy_tot / res)))
    xs = np.linspace(xmin + 0.5 * res, xmax - 0.5 * res, nx)
    ys = np.linspace(ymin + 0.5 * res, ymax - 0.5 * res, ny)
    XX, YY = np.meshgrid(xs, ys)  # shape (ny, nx)

    room_idx = np.full((ny, nx), -1, dtype=np.int32)
    for idx_a, a in enumerate(ambs):
        poly = a.get("poligono")
        if not poly or len(poly) < 4:
            ab = a.get("bounds") or [xmin, ymin, xmax, ymax]
            poly = [(ab[0], ab[1]), (ab[2], ab[1]), (ab[2], ab[3]), (ab[0], ab[3]), (ab[0], ab[1])]
        mask_a = _ponto_em_poligono_vetorizado(XX, YY, poly)
        room_idx[mask_a] = idx_a

    # União de todos os ambientes para identificar fachadas externas com precisão!
    polys_sh = []
    for a in ambs:
        poly = a.get("poligono")
        if poly and len(poly) >= 4:
            try:
                p = Polygon(poly).buffer(0)
                if not p.is_empty and p.area > 0.1:
                    polys_sh.append(p)
            except Exception:
                pass
    envelope_sh = unary_union(polys_sh).buffer(0.22) if polys_sh else None

    if mint is not None:
        info_zonas = mint.resolver_zonas_integradas(dados, usar_deteccao_auto=bool(usar_deteccao_auto))
    else:
        info_zonas = {
            "zonas": [{"id": f"Z{i+1:02d}", "nome": a["nome"], "ambientes": [a["nome"]], "integrada": False, "origem": "isolado"} for i, a in enumerate(ambs)],
            "mapa_amb_para_zona": {},
            "pares_abertos_auto": [],
            "ignorar_div_pares": set(),
        }
        for z_o in info_zonas["zonas"]:
            info_zonas["mapa_amb_para_zona"][z_o["nome"]] = z_o

    zonas = info_zonas["zonas"]
    mapa_z_idx = {z["id"]: iz for iz, z in enumerate(zonas)}
    amb_to_z_idx = np.zeros(len(ambs), dtype=np.int32)
    for ia, a in enumerate(ambs):
        zo = info_zonas["mapa_amb_para_zona"].get(a["nome"])
        amb_to_z_idx[ia] = mapa_z_idx.get(zo["id"], 0) if zo else 0

    zone_idx = np.full((ny, nx), -1, dtype=np.int32)
    valid_m = room_idx >= 0
    zone_idx[valid_m] = amb_to_z_idx[room_idx[valid_m]]

    paredes_arr = _extrair_paredes_opacas_sem_vaos(dados, ignorar_div_pares=info_zonas.get("ignorar_div_pares"))

    # Pré-calcula máscaras de permeabilidade de ar entre células vizinhas (MESMA zona física e SEM parede sólida cruzando!)
    def _arestas_livres(ax0, ay0, ax1, ay1, mask_par):
        ok = mask_par.copy()
        if paredes_arr.shape[0] == 0 or not np.any(ok):
            return ok
        idx_y, idx_x = np.nonzero(ok)
        p0x, p0y = ax0[idx_y, idx_x], ay0[idx_y, idx_x]
        p1x, p1y = ax1[idx_y, idx_x], ay1[idx_y, idx_x]
        dx = p1x - p0x
        dy = p1y - p0y
        livre = np.ones(idx_y.shape[0], dtype=bool)
        for iw in range(paredes_arr.shape[0]):
            wx1, wy1, wx2, wy2 = paredes_arr[iw]
            wminx, wmaxx = min(wx1, wx2) - 0.02, max(wx1, wx2) + 0.02
            wminy, wmaxy = min(wy1, wy2) - 0.02, max(wy1, wy2) + 0.02
            cand = livre & (np.maximum(p0x, p1x) >= wminx) & (np.minimum(p0x, p1x) <= wmaxx) & (np.maximum(p0y, p1y) >= wminy) & (np.minimum(p0y, p1y) <= wmaxy)
            if not np.any(cand):
                continue
            wx, wy = wx2 - wx1, wy2 - wy1
            dxc, dyc = dx[cand], dy[cand]
            denom = dxc * wy - dyc * wx
            ok_d = np.abs(denom) > 1e-9
            if not np.any(ok_d):
                continue
            qpx = wx1 - p0x[cand]
            qpy = wy1 - p0y[cand]
            t = np.zeros_like(denom)
            u = np.zeros_like(denom)
            t[ok_d] = (qpx[ok_d] * wy - qpy[ok_d] * wx) / denom[ok_d]
            u[ok_d] = (qpx[ok_d] * dyc[ok_d] - qpy[ok_d] * dxc[ok_d]) / denom[ok_d]
            hit = ok_d & (t >= 0.0) & (t <= 1.0) & (u >= -0.01) & (u <= 1.01)
            if np.any(hit):
                livre[np.flatnonzero(cand)[hit]] = False
        ok[idx_y, idx_x] = livre
        return ok

    same_z_h = (zone_idx[:, :-1] >= 0) & (zone_idx[:, :-1] == zone_idx[:, 1:])
    same_z_v = (zone_idx[:-1, :] >= 0) & (zone_idx[:-1, :] == zone_idx[1:, :])
    pass_h = _arestas_livres(XX[:, :-1], YY[:, :-1], XX[:, 1:], YY[:, 1:], same_z_h)
    pass_v = _arestas_livres(XX[:-1, :], YY[:-1, :], XX[1:, :], YY[1:, :], same_z_v)

    return {
        "ambs": ambs,
        "xs": xs,
        "ys": ys,
        "XX": XX,
        "YY": YY,
        "room_idx": room_idx,
        "zone_idx": zone_idx,
        "amb_to_z_idx": amb_to_z_idx,
        "zonas": zonas,
        "info_zonas": info_zonas,
        "pass_h": pass_h,
        "pass_v": pass_v,
        "res": round(res, 3),
        "bounds": [xmin, ymin, xmax, ymax],
        "envelope_sh": envelope_sh,
        "paredes_arr": paredes_arr,
    }


def _difundir_campo_por_zona(grid: np.ndarray, pass_h: np.ndarray, pass_v: np.ndarray, n_iter: int = 34, alpha: float = 0.21) -> np.ndarray:
    """
    Difusão convectiva 2D isotrópica vetorizada em NumPy respeitando estritamente as paredes sólidas:
    calor e ar frio fluem livremente entre células vizinhas da MESMA zona física (pass_h / pass_v)
    e nunca vazam através de paredes ou para zonas isoladas.
    """
    T = grid.copy()
    valid = ~np.isnan(T)
    if not np.any(valid):
        return T
    T_safe = np.where(valid, T, 0.0)
    ph = pass_h.astype(np.float64)
    pv = pass_v.astype(np.float64)
    for _ in range(max(1, int(n_iter))):
        flux_h = (T_safe[:, 1:] - T_safe[:, :-1]) * ph
        flux_v = (T_safe[1:, :] - T_safe[:-1, :]) * pv
        delta = np.zeros_like(T_safe)
        delta[:, :-1] += flux_h
        delta[:, 1:] -= flux_h
        delta[:-1, :] += flux_v
        delta[1:, :] -= flux_v
        T_safe = T_safe + alpha * delta
    out = np.full_like(T, np.nan)
    out[valid] = T_safe[valid]
    return out


def _alvo_lux_ambiente(nome_amb: str) -> tuple[float, float, float, str]:
    nu = str(nome_amb or "").upper()
    for chaves, em, emin, u0, cat in cbio.ALVOS_LUX_NBR8995:
        if any(k in nu for k in chaves):
            return float(em), float(emin), float(u0), cat
    return 150.0, 100.0, 0.40, "Uso Residencial Geral"


def _expoente_feixe_luminaria(modelo: str) -> float:
    m = str(modelo or "").upper()
    if any(k in m for k in ("SPOT", "DICRO", "PAR20", "PAR30", "AR70", "AR111", "TRILHO")):
        return 3.4  # Feixe direcional focado (~48–55°)
    if any(k in m for k in ("REFLET", "HOLOF", "QUINTAL")):
        return 2.1  # Refletor externo assimétrico (~80–90°)
    if any(k in m for k in ("PENDENT", "LUSTRE", "ABAJUR")):
        return 1.6
    if "VENTIL" in m:
        return 1.15  # Bojo difuso sob pás do ventilador
    if any(k in m for k in ("PERFIL", "FITA", "LED", "SANCA")):
        return 1.2
    return 1.0  # Plafon / Painel difuso Lambertiano


def _fluxo_e_potencia_realistas(il: dict) -> tuple[float, float, str]:
    """
    Calcula (fluxo_unitario_lm, potencia_unitaria_w, tipo_fotometrico) coerentes com a potência real (W):
    - Ventilador de teto: preserva o fluxo real do bojo LED (sem somar a potência do motor na luz).
    - Demais luminárias LED: se a potência (W) foi editada e o fluxo ficou incoerente (fora de 45–155 lm/W),
      recalcula o fluxo automaticamente pela eficiência luminosa real da tecnologia (~82–92 lm/W).
    """
    mod_u = str(il.get("modelo") or "").upper()
    pot_u = max(0.0, float(il.get("potencia_w", 9.0) or 0.0))
    flx_raw = max(0.0, float(il.get("fluxo_lm", 0.0) or 0.0))

    if str(il.get("subtipo") or "") == "trilho_magnetico" or (
        "TRILHO" in mod_u
        and any(k in mod_u for k in ("MAGN", "ELETR", "SEM EMISS", "48V"))
        and not any(k in mod_u for k in ("SPOT", "PENDENT", "MODULO", "P/ TRILHO", "PARA TRILHO"))
    ):
        return 0.0, 0.0, "trilho_magnetico"
    if "EXAUST" in mod_u:
        return float(flx_raw), float(pot_u), "exaustor"
    if "VENTIL" in mod_u:
        flx_ok = flx_raw if flx_raw >= 200.0 else 2100.0
        return flx_ok, pot_u, "ventilador"

    if any(k in mod_u for k in ("REFLET", "HOLOF", "QUINTAL")):
        efic, tipo_f = 92.0, "refletor"
    elif any(k in mod_u for k in ("SPOT", "DICRO", "MR16", "PAR20", "AR70")):
        efic, tipo_f = 82.0, "spot"
    elif any(k in mod_u for k in ("PERFIL", "FITA", "LED")):
        dir_em = str(il.get("direcao_emissao") or "").lower()
        efic = 55.0 if dir_em == "cima" else (76.0 if dir_em == "360" else 88.0)
        tipo_f = "linear"
    else:
        efic, tipo_f = 90.0, "difusa"

    if pot_u > 0.1 and (flx_raw <= 1.0 or (flx_raw / pot_u) < 45.0 or (flx_raw / pot_u) > 155.0):
        flx_ok = pot_u * efic
    else:
        flx_ok = flx_raw

    return float(flx_ok), float(pot_u), tipo_f


# ==============================================================================
# 3. MOTOR 1: MAPA DE CALOR LUMINOTÉCNICO (LUX — ABNT NBR ISO/CIE 8995-1)
# ==============================================================================

def calcular_mapa_iluminacao(
    dados: dict,
    cfg_global: dict,
    malha: dict,
    bio: dict,
    modo_luz: str = "Artificial + Natural",
) -> dict:
    XX, YY = malha["XX"], malha["YY"]
    room_idx = malha["room_idx"]
    ambs = malha["ambs"]
    paredes_arr = malha["paredes_arr"]

    mask_valid = room_idx >= 0
    gx = XX[mask_valid]
    gy = YY[mask_valid]
    gr = room_idx[mask_valid]
    n_valid = gx.shape[0]

    z_piso_pad = float(cfg_global.get("nivel_piso_base", 0.0))
    z_trab_rel = float(bio.get("plano_trabalho_m", 0.75))
    mf = float(bio.get("fator_manutencao", 0.80))
    rho_t = float(bio.get("refl_teto", 0.80))
    rho_w = float(bio.get("refl_parede", 0.60))
    rho_p = float(bio.get("refl_piso", 0.25))

    lux_art_pts = np.zeros(n_valid, dtype=np.float64)
    lux_nat_pts = np.zeros(n_valid, dtype=np.float64)

    # Mapa de z do plano de trabalho por ponto válido
    z_piso_ambs = np.array([float(a.get("nivel_piso", z_piso_pad)) for a in ambs], dtype=np.float64)
    z_teto_ambs = np.array([
        float(a.get("nivel_piso", z_piso_pad)) + float(a.get("altura_gesso", 2.70) if a.get("tem_gesso", True) else float(cfg_global.get("nivel_laje_sup", 2.90)) - float(a.get("nivel_piso", z_piso_pad)))
        for a in ambs
    ], dtype=np.float64)
    gz_trab = z_piso_ambs[gr] + z_trab_rel

    usar_art = "Artificial" in modo_luz
    usar_nat = "Natural" in modo_luz

    fluxo_por_amb = np.zeros(len(ambs), dtype=np.float64)
    pot_por_amb = np.zeros(len(ambs), dtype=np.float64)
    qtd_lum_amb = np.zeros(len(ambs), dtype=np.int32)
    fontes_plot = []
    fontes_off_plot = []

    def _somar_fonte_pontual(fx: float, fy: float, fz: float, fluxo_lm: float, exp_n: float, amb_idx_f: int | None):
        if fluxo_lm <= 1.0:
            return
        dz = np.maximum(0.25, fz - gz_trab)
        dx = gx - fx
        dy = gy - fy
        r2 = dx * dx + dy * dy + dz * dz
        r = np.sqrt(r2)
        cos_th = np.clip(dz / r, 0.0, 1.0)
        # Lei fotométrica com conservação exata de fluxo: I(theta) = ((n+1)/(2*pi)) * Phi * cos^n(theta)
        e_dir = ((exp_n + 1.0) / (2.0 * math.pi)) * fluxo_lm * mf * (np.power(cos_th, exp_n + 1.0) / r2)
        # Oclusão por paredes sólidas (sem atravessar paredes fechadas!)
        vis = _mascara_visibilidade_paredes(fx, fy, gx, gy, paredes_arr)
        lux_art_pts[vis] += e_dir[vis]
        if amb_idx_f is not None and 0 <= amb_idx_f < len(ambs):
            fluxo_por_amb[amb_idx_f] += fluxo_lm

    def _achar_amb_idx(px: float, py: float, nome_hint: str = "") -> int | None:
        if nome_hint:
            for idx_a, a in enumerate(ambs):
                if str(a.get("nome", "")) == str(nome_hint):
                    return idx_a
        pt = Point(px, py)
        for idx_a, a in enumerate(ambs):
            poly = a.get("poligono")
            if poly and len(poly) >= 4:
                try:
                    if Polygon(poly).buffer(0.15).contains(pt):
                        return idx_a
                except Exception:
                    pass
        return None

    # A) Iluminação Artificial: Luminárias + Perfis LED + Sancas + Abajures da Humanização
    if usar_art:
        def _somar_fonte_direcional(fx: float, fy: float, fz: float, fluxo_lm: float, exp_n: float, rot_deg: float, amb_idx_f: int | None):
            if fluxo_lm <= 1.0:
                return
            dz = np.maximum(0.25, fz - gz_trab)
            dx = gx - fx
            dy = gy - fy
            r2 = dx * dx + dy * dy + dz * dz
            r = np.sqrt(r2)
            ar = math.radians(rot_deg)
            ax, ay, az = math.cos(ar) * 0.766, math.sin(ar) * 0.766, -0.643
            dot_beam = np.clip((dx * ax + dy * ay + (-dz) * az) / r, 0.0, 1.0)
            cos_inc = np.clip(dz / r, 0.0, 1.0)
            e_dir = ((exp_n + 1.0) / (2.0 * math.pi)) * fluxo_lm * mf * (np.power(dot_beam, exp_n) * cos_inc / r2)
            vis = _mascara_visibilidade_paredes(fx, fy, gx, gy, paredes_arr)
            lux_art_pts[vis] += e_dir[vis]
            if amb_idx_f is not None and 0 <= amb_idx_f < len(ambs):
                fluxo_por_amb[amb_idx_f] += fluxo_lm

        trilhos_ligados = {
            str(x.get("id") or ""): bool(x.get("ligada", True))
            for x in (dados.get("iluminacao") or [])
            if isinstance(x, dict) and x.get("ativo", True) and _fluxo_e_potencia_realistas(x)[2] == "trilho_magnetico"
        }
        fontes_off_plot = []
        for il in dados.get("iluminacao", []):
            if not il.get("ativo", True):
                continue
            tr_pai_id = str(il.get("trilho_id") or "").strip()
            esta_ligada = bool(il.get("ligada", True)) and (trilhos_ligados.get(tr_pai_id, True) if tr_pai_id else True)
            if not esta_ligada:
                if _fluxo_e_potencia_realistas(il)[2] != "trilho_magnetico":
                    fontes_off_plot.append({
                        "x": float(il.get("cx", 0.0)),
                        "y": float(il.get("cy", 0.0)),
                        "lbl": f"{il.get('id', 'IL')} (DESLIGADA" + (f" • Trilho {tr_pai_id}" if tr_pai_id else "") + ")",
                    })
                continue
            ix, iy = float(il.get("cx", 0.0)), float(il.get("cy", 0.0))
            iz = float(il.get("altura_z", 2.70))
            qtd = max(1, int(il.get("qtd_no_ponto", 1) or 1))
            eh_lin = bool(il.get("linear", False))
            comp = max(0.3, float(il.get("comprimento_m", 1.5) or 1.5)) if eh_lin else 0.0
            flx_unit, pot_unit, tipo_fot = _fluxo_e_potencia_realistas(il)
            if tipo_fot == "trilho_magnetico":
                continue  # Trilho magnético eletrificado não emite luz nem consome potência própria
            exp_n = _expoente_feixe_luminaria(il.get("modelo", ""))
            a_idx = _achar_amb_idx(ix, iy, il.get("ambiente", ""))

            if eh_lin:
                pts_path = il.get("pontos_path") or []
                segs_lin = []
                if isinstance(pts_path, list) and len(pts_path) >= 2:
                    n_p = len(pts_path)
                    n_s = n_p if (bool(il.get("fechado", False)) and n_p >= 3) else (n_p - 1)
                    for ks in range(n_s):
                        pa, pb = pts_path[ks], pts_path[(ks + 1) % n_p]
                        ls = math.hypot(float(pb[0]) - float(pa[0]), float(pb[1]) - float(pa[1]))
                        if ls > 0.04:
                            segs_lin.append(((float(pa[0]), float(pa[1])), (float(pb[0]), float(pb[1])), ls))
                if segs_lin:
                    comp_real = sum(s[2] for s in segs_lin)
                    flx_tot = flx_unit * comp_real
                    pot_tot = pot_unit * comp_real
                    for (x1s, y1s), (x2s, y2s), ls in segs_lin:
                        flx_seg = flx_tot * (ls / max(1e-5, comp_real))
                        n_sub = max(2, min(8, int(round(ls / 0.45))))
                        for k in range(n_sub):
                            t = (k + 0.5) / n_sub
                            _somar_fonte_pontual(x1s + (x2s - x1s) * t, y1s + (y2s - y1s) * t, iz, flx_seg / n_sub, exp_n, a_idx)
                else:
                    flx_tot = flx_unit * comp
                    pot_tot = pot_unit * comp
                    n_sub = max(3, min(8, int(round(comp / 0.45))))
                    ang_r = math.radians(float(il.get("rotacao_graus", 0.0)))
                    for k in range(n_sub):
                        off = (-0.5 + (k + 0.5) / n_sub) * comp
                        _somar_fonte_pontual(ix + off * math.cos(ang_r), iy + off * math.sin(ang_r), iz, flx_tot / n_sub, exp_n, a_idx)
            elif tipo_fot == "refletor":
                flx_tot = flx_unit * qtd
                pot_tot = pot_unit * qtd
                _somar_fonte_direcional(ix, iy, iz, flx_tot, exp_n, float(il.get("rotacao_graus", 0.0)), a_idx)
            else:
                flx_tot = flx_unit * qtd
                pot_tot = pot_unit * qtd
                _somar_fonte_pontual(ix, iy, iz, flx_tot, exp_n, a_idx)

            if a_idx is not None:
                pot_por_amb[a_idx] += pot_tot
                qtd_lum_amb[a_idx] += qtd
            fontes_plot.append({"x": ix, "y": iy, "lbl": f"{il.get('id','IL')} • {pot_tot:.0f}W ({flx_tot:.0f} lm)"})

        # Sancas com LED indireto (pula se já sincronizada como luminária real em dados["iluminacao"]!)
        origens_gesso_sync = {str(il.get("origem_gesso_id")) for il in dados.get("iluminacao", []) if il.get("ativo", True) and il.get("origem_gesso_id")}
        for gs in dados.get("gesso_complexo", []):
            if not gs.get("ativo", True) or not gs.get("tem_led_indireto", False):
                continue
            if str(gs.get("id") or "") in origens_gesso_sync:
                continue
            gx_l, gy_l = float(gs.get("cx", 0.0)), float(gs.get("cy", 0.0))
            gz_l = float(gs.get("altura_z", 2.65))
            comp_g = max(1.0, float(gs.get("comprimento_m", 3.0) or 3.0))
            flx_g = comp_g * 900.0 * 0.55  # Luz indireta (55% rendimento líquido após rebater na sanca)
            a_idx = _achar_amb_idx(gx_l, gy_l, gs.get("ambiente", ""))
            _somar_fonte_pontual(gx_l, gy_l, gz_l, flx_g, 0.8, a_idx)
            if a_idx is not None:
                pot_por_amb[a_idx] += comp_g * 12.0
                qtd_lum_amb[a_idx] += 1
            fontes_plot.append({"x": gx_l, "y": gy_l, "lbl": f"LED {gs.get('id','GS')} ({flx_g:.0f} lm)"})

        # Abajures / Luminárias de piso da Humanização
        for ho in dados.get("humanizacao", []):
            if not ho.get("ativo", True) or "Luminária" not in str(ho.get("modelo", "")):
                continue
            hx, hy = float(ho.get("cx", 0.0)), float(ho.get("cy", 0.0))
            hz = float(ho.get("z_base", 0.0)) + float(ho.get("altura", 1.60)) - 0.15
            a_idx = _achar_amb_idx(hx, hy, ho.get("ambiente", ""))
            _somar_fonte_pontual(hx, hy, hz, 650.0, 1.3, a_idx)
            if a_idx is not None:
                pot_por_amb[a_idx] += 9.0
                qtd_lum_amb[a_idx] += 1
            fontes_plot.append({"x": hx, "y": hy, "lbl": f"{ho.get('id','ABJ')} (650 lm)"})

        # Componente difusa de inter-reflexão interna calculada por ZONA FISICAMENTE INTEGRADA
        # (sem paredes fechando a divisa, a luz refletida no teto/paredes se distribui continuamente pela zona!)
        zonas_l = malha.get("zonas") or []
        amb_to_z_l = malha.get("amb_to_z_idx")
        gz_pts = malha["zone_idx"][mask_valid] if "zone_idx" in malha else gr
        if zonas_l and amb_to_z_l is not None:
            for iz in range(len(zonas_l)):
                membros_idx = [ia for ia in range(len(ambs)) if int(amb_to_z_l[ia]) == iz]
                if not membros_idx:
                    continue
                flx_z = float(sum(fluxo_por_amb[ia] for ia in membros_idx))
                if flx_z <= 1.0:
                    continue
                area_z = max(1.0, sum(max(1.0, float(ambs[ia].get("area", 10.0))) for ia in membros_idx))
                perim_z = 4.0 * math.sqrt(area_z)
                h_cav_z = sum(
                    max(1.5, float(z_teto_ambs[ia] - z_piso_ambs[ia]) - z_trab_rel) * max(1.0, float(ambs[ia].get("area", 10.0)))
                    for ia in membros_idx
                ) / area_z
                area_sup_z = 2.0 * area_z + perim_z * h_cav_z
                rho_med_z = (rho_t * area_z + rho_p * area_z + rho_w * perim_z * h_cav_z) / max(1.0, area_sup_z)
                e_refl_z = (flx_z * mf / area_z) * (rho_med_z / max(0.20, 1.0 - rho_med_z)) * 0.42
                lux_art_pts[gz_pts == iz] += e_refl_z
        else:
            for idx_a, a in enumerate(ambs):
                if fluxo_por_amb[idx_a] <= 1.0:
                    continue
                area_a = max(1.0, float(a.get("area", 10.0)))
                perim_a = 4.0 * math.sqrt(area_a)
                h_cav = max(1.5, float(z_teto_ambs[idx_a] - z_piso_ambs[idx_a]) - z_trab_rel)
                area_sup = 2.0 * area_a + perim_a * h_cav
                rho_med = (rho_t * area_a + rho_p * area_a + rho_w * perim_a * h_cav) / max(1.0, area_sup)
                e_refl = (fluxo_por_amb[idx_a] * mf / area_a) * (rho_med / max(0.20, 1.0 - rho_med)) * 0.42
                lux_art_pts[gr == idx_a] += e_refl

    # B) Iluminação Natural (Luz do Dia pelas Janelas e Portas de Vidro)
    _, _, dia_ano, _ = cbio.DATAS_PRESET_SOL.get(bio.get("data_preset", ""), (12, 21, 355, "verao"))
    sol = calcular_posicao_solar(
        lat=float(bio["lat"]), lon=float(bio["lon"]), fuso=float(bio["fuso"]),
        dia_ano=dia_ano, hora_local=float(bio["hora"]),
        norte_graus=float(bio["norte_graus"]), condicao_ceu=str(bio["ceu"]),
    )

    if usar_nat and sol["eh_dia"] and n_valid > 0:
        vid = cbio.VIDROS_ESQUADRIAS.get(bio.get("vidro_tipo", ""), next(iter(cbio.VIDROS_ESQUADRIAS.values())))
        tv = float(vid["tv"])
        somb = float(cbio.SOMBREAMENTO_ABERTURAS.get(bio.get("sombreamento", ""), 0.72))
        env_sh = malha["envelope_sh"]

        for esq in dados.get("esquadrias", []):
            if not esq.get("ativa", True):
                continue
            eh_porta = esq.get("tipo") == "Porta"
            mat_u = str(esq.get("material") or "").upper()
            tip_u = str(esq.get("tipologia") or "").upper()
            if eh_porta and not any(k in (mat_u + " " + tip_u) for k in ("VIDRO", "CORRER", "ALUM", "PANOR")):
                continue
            p1, p2 = esq.get("p1_vao"), esq.get("p2_vao")
            if not p1 or not p2:
                continue
            wx = 0.5 * (float(p1[0]) + float(p2[0]))
            wy = 0.5 * (float(p1[1]) + float(p2[1]))
            L_v = math.hypot(float(p2[0]) - float(p1[0]), float(p2[1]) - float(p1[1]))
            alt_v = max(0.3, float(esq.get("altura", 1.20)))
            peit_v = float(esq.get("peitoril", 1.00)) if not eh_porta else 0.0
            a_vidro = L_v * alt_v * 0.82  # 82% área líquida de vidro descontando perfis

            # Vetor normal da janela apontando para o EXTERIOR
            ux, uy = (float(p2[0]) - float(p1[0])) / max(1e-4, L_v), (float(p2[1]) - float(p1[1])) / max(1e-4, L_v)
            n1x, n1y = -uy, ux
            n2x, n2y = uy, -ux
            eh_ext = True
            nx_ext, ny_ext = n1x, n1y
            if env_sh is not None:
                c1 = env_sh.contains(Point(wx + n1x * 0.40, wy + n1y * 0.40))
                c2 = env_sh.contains(Point(wx + n2x * 0.40, wy + n2y * 0.40))
                if c1 and c2:
                    eh_ext = False  # Abertura interna entre dois cômodos
                elif not c1:
                    nx_ext, ny_ext = n1x, n1y
                else:
                    nx_ext, ny_ext = n2x, n2y
            if not eh_ext:
                continue

            # Distância do plano de trabalho até a janela + alinhamento com o lado interno (-nx_ext, -ny_ext)
            dxw = gx - wx
            dyw = gy - wy
            dist_w = np.sqrt(dxw * dxw + dyw * dyw + 0.35)
            # Projeção para dentro da casa
            prof_in = -(dxw * nx_ext + dyw * ny_ext)
            frente_in = prof_in > -0.10

            # Componente difusa celeste decaindo com a profundidade do cômodo (Daylight Factor)
            e_win_dif = sol["lux_ext_dif"] * 0.50 * tv * somb * min(1.0, a_vidro / 2.2)
            contrib_dif = e_win_dif * np.exp(-dist_w / 2.35) * np.where(frente_in, 1.0, 0.0)

            # Componente solar direta (se o sol estiver incidindo nesta fachada!)
            cos_inc = max(0.0, nx_ext * sol["sx_dxf"] + ny_ext * sol["sy_dxf"])
            contrib_dir = np.zeros(n_valid, dtype=np.float64)
            if cos_inc > 0.05 and sol["lux_ext_dir"] > 100.0:
                h_topo_w = max(0.4, peit_v + alt_v - z_trab_rel)
                prof_sol = min(4.8, h_topo_w / max(0.18, math.tan(math.radians(max(8.0, sol["altitude_deg"])))))
                # Mancha de sol entrando na direção oposta ao vetor solar (-sx, -sy)
                s_in_x, s_in_y = -sol["sx_dxf"], -sol["sy_dxf"]
                along = dxw * s_in_x + dyw * s_in_y
                perp = np.abs(dxw * (-s_in_y) + dyw * s_in_x)
                em_feixe = frente_in & (along >= -0.10) & (along <= prof_sol) & (perp <= L_v * 0.60 + 0.25)
                # Cap suave p/ não saturar visualmente a escala do mapa de lux interno (reflete ofuscamento > 2500 lx)
                e_sol_in = min(3000.0, sol["lux_ext_dir"] * cos_inc * tv * somb * 0.35)
                contrib_dir[em_feixe] = e_sol_in * np.clip(1.0 - 0.35 * (along[em_feixe] / max(0.5, prof_sol)), 0.3, 1.0)

            tot_w = contrib_dif + contrib_dir
            ativos_w = tot_w > 2.0
            if np.any(ativos_w):
                vis_w = _mascara_visibilidade_paredes(wx - nx_ext * 0.16, wy - ny_ext * 0.16, gx[ativos_w], gy[ativos_w], paredes_arr)
                idx_at = np.flatnonzero(ativos_w)
                lux_nat_pts[idx_at[vis_w]] += tot_w[idx_at[vis_w]]

    lux_tot_pts = lux_art_pts + lux_nat_pts
    grid_lux = np.full(XX.shape, np.nan, dtype=np.float64)
    grid_lux[mask_valid] = lux_tot_pts
    if "pass_h" in malha and "pass_v" in malha:
        # Difusão fotométrica sutil (inter-reflexão secundária através de vãos abertos, sem atravessar paredes)
        grid_lux = _difundir_campo_por_zona(grid_lux, malha["pass_h"], malha["pass_v"], n_iter=4, alpha=0.14)
        lux_tot_pts = grid_lux[mask_valid]

    # Tabela diagnóstica por ambiente (NBR ISO/CIE 8995-1)
    tabela_ambs = []
    for idx_a, a in enumerate(ambs):
        vals = lux_tot_pts[gr == idx_a]
        alvo_em, alvo_min, alvo_u0, cat_norma = _alvo_lux_ambiente(a["nome"])
        area_a = float(a.get("area", 0.0))
        if vals.size == 0:
            em_v = emin_v = emax_v = u0_v = 0.0
        else:
            em_v = float(np.mean(vals))
            emin_v = float(np.percentile(vals, 5))  # P5 evita 1 pixel sob parede distorcer Emin
            emax_v = float(np.percentile(vals, 98))
            u0_v = (emin_v / em_v) if em_v > 1.0 else 0.0

        pot_a = float(pot_por_amb[idx_a])
        w_m2 = pot_a / max(0.5, area_a)

        if em_v < alvo_min * 0.85:
            status = "🔴 Sub-iluminado"
            falta_lm = max(0.0, (alvo_em - em_v) * area_a / max(0.35, mf * 0.65))
            rec = f"Adicionar ~{falta_lm:.0f} lm (~{max(1, round(falta_lm / 700))} spot/plafon)"
        elif em_v > alvo_em * 2.4 and (not usar_nat or not sol["eh_dia"]):
            status = "🔵 Super-iluminado"
            rec = "Considere dimerizar ou reduzir potência p/ economia"
        elif u0_v < alvo_u0 * 0.80:
            status = "🟠 Baixa Uniformidade"
            rec = "Há cantos escuros: redistribua pontos ou abra ângulo do facho"
        else:
            status = "🟢 Adequado (NBR 8995)"
            rec = "Dentro da faixa normativa e boa uniformidade"

        z_obj_l = (malha.get("info_zonas", {}).get("mapa_amb_para_zona") or {}).get(a["nome"])
        zona_lbl_l = z_obj_l["nome"] if (z_obj_l and z_obj_l.get("integrada")) else "Isolado"
        tabela_ambs.append({
            "Ambiente": a["nome"],
            "Zona Física": zona_lbl_l,
            "Área (m²)": round(area_a, 2),
            "Alvo NBR (lx)": int(alvo_em),
            "Média (lx)": round(em_v, 1),
            "Mín P5 (lx)": round(emin_v, 1),
            "Máx (lx)": round(emax_v, 1),
            "Uniform. U0": round(u0_v, 2),
            "Pontos Luz": int(qtd_lum_amb[idx_a]),
            "Pot. (W)": round(pot_a, 1),
            "W/m²": round(w_m2, 2),
            "Status": status,
            "Recomendação": rec,
        })

    return {
        "grid_lux": grid_lux,
        "sol": sol,
        "tabela": tabela_ambs,
        "fontes_plot": fontes_plot,
        "fontes_off_plot": fontes_off_plot,
        "media_geral_lx": round(float(np.mean(lux_tot_pts)), 1) if n_valid else 0.0,
        "min_geral_lx": round(float(np.percentile(lux_tot_pts, 5)), 1) if n_valid else 0.0,
        "max_geral_lx": round(float(np.percentile(lux_tot_pts, 98)), 1) if n_valid else 0.0,
        "pot_total_w": round(float(np.sum(pot_por_amb)), 1),
    }


# ==============================================================================
# 4. MOTOR 2: MAPA DE CALOR TÉRMICO & CLIMATIZAÇÃO (ABNT NBR 15220 / 16401)
# ==============================================================================

def _irradiancia_fachada(nx_ext: float, ny_ext: float, sol: dict) -> float:
    """Irradiância solar total (W/m²) incidente em superfície vertical com normal externa `(nx_ext, ny_ext)`."""
    if not sol["eh_dia"]:
        return 0.0
    cos_inc = max(0.0, nx_ext * sol["sx_dxf"] + ny_ext * sol["sy_dxf"])
    i_dir_v = sol["i_dn"] * cos_inc
    i_dif_v = 0.50 * sol["i_dif"] + 0.10 * sol["i_glob_h"]  # Céu (0.5) + reflexão do solo (albedo 0.2 * 0.5)
    return i_dir_v + i_dif_v


def calcular_mapa_termico_climatizacao(
    dados: dict,
    cfg_global: dict,
    malha: dict,
    bio: dict,
    modo_ac: str = "Com Ar-Condicionado",
    hora_override: float | None = None,
    gerar_grid: bool = True,
) -> dict:
    XX, YY = malha["XX"], malha["YY"]
    room_idx = malha["room_idx"]
    ambs = malha["ambs"]
    env_sh = malha["envelope_sh"]
    paredes_arr = malha["paredes_arr"]

    _, _, dia_ano, _ = cbio.DATAS_PRESET_SOL.get(bio.get("data_preset", ""), (12, 21, 355, "verao"))
    hora_use = float(bio["hora"] if hora_override is None else hora_override)
    sol = calcular_posicao_solar(
        lat=float(bio["lat"]), lon=float(bio["lon"]), fuso=float(bio["fuso"]),
        dia_ano=dia_ano, hora_local=hora_use,
        norte_graus=float(bio["norte_graus"]), condicao_ceu=str(bio["ceu"]),
    )
    t_ext = estimar_temperatura_horaria(bio, hora_use)
    ur = float(bio.get("umidade_pct", 75))

    # Vetor de onde o vento SOPRA (azimute geográfico -> vetor DXF da origem do vento)
    az_vento = cbio.DIRECOES_VENTO_AZIMUTE.get(bio.get("vento_dir", "NE"), 45.0)
    vx_v, vy_v = _azimute_para_vetor_dxf(az_vento, float(bio["norte_graus"]))
    vel_vento = float(bio.get("vento_vel_ms", 3.0))

    # Propriedades térmicas da envoltória (ABNT NBR 15220)
    u_par = float(cbio.ENVOLTORIA_PAREDES.get(bio.get("parede_tipo", ""), {"u": 2.35})["u"])
    alpha_par = float(cbio.CORES_ABSORTANCIA_EXTERNA.get(bio.get("cor_externa", ""), 0.30))
    cob_spec = cbio.ENVOLTORIA_COBERTURAS.get(bio.get("cobertura_tipo", ""), {"u": 1.40, "alpha": 0.65})
    u_cob, alpha_cob = float(cob_spec["u"]), float(cob_spec["alpha"])
    vid_spec = cbio.VIDROS_ESQUADRIAS.get(bio.get("vidro_tipo", ""), {"fs": 0.84, "u": 5.7})
    fs_vid, u_vid = float(vid_spec["fs"]), float(vid_spec["u"])
    somb = float(cbio.SOMBREAMENTO_ABERTURAS.get(bio.get("sombreamento", ""), 0.72))
    t_setpoint = float(bio.get("temp_setpoint_ac", 23.0))
    janelas_abertas = bool(bio.get("janelas_abertas_passivo", True))
    usar_ac = "Com Ar" in modo_ac

    z_laje = float(cfg_global.get("nivel_laje_sup", 2.90))
    z_piso_pad = float(cfg_global.get("nivel_piso_base", 0.0))

    # Agrupa evaporadoras AC por ambiente + lista p/ jatos de ar frio
    ac_por_amb = {a["nome"]: 0.0 for a in ambs}
    splits_ativos = []
    for eq in dados.get("hvac", []):
        if not eq.get("ativo", True) or str(eq.get("tipo", "evaporadora")) == "condensadora":
            continue
        btu_eq = float(eq.get("btu", 12000) or 12000)
        amb_eq = str(eq.get("ambiente") or "")
        if amb_eq in ac_por_amb:
            ac_por_amb[amb_eq] += btu_eq
        else:
            # Tenta achar ambiente pelo ponto (cx, cy)
            pt_e = Point(float(eq.get("cx", 0.0)), float(eq.get("cy", 0.0)))
            for a in ambs:
                poly = a.get("poligono")
                if poly and len(poly) >= 4:
                    try:
                        if Polygon(poly).buffer(0.25).contains(pt_e):
                            ac_por_amb[a["nome"]] += btu_eq
                            amb_eq = a["nome"]
                            break
                    except Exception:
                        pass
        splits_ativos.append({
            "id": str(eq.get("id", "AC")),
            "x": float(eq.get("cx", 0.0)),
            "y": float(eq.get("cy", 0.0)),
            "rot": float(eq.get("rotacao_graus", 0.0)),
            "btu": btu_eq,
            "ambiente": amb_eq,
        })

    # Iluminação & cargas internas (eletros da humanização) por ambiente
    w_luz_amb = {a["nome"]: 0.0 for a in ambs}
    for il in dados.get("iluminacao", []):
        if il.get("ativo", True) and il.get("ambiente") in w_luz_amb:
            p = float(il.get("potencia_w", 9.0) or 9.0) * max(1, int(il.get("qtd_no_ponto", 1) or 1))
            if il.get("linear"):
                p *= max(0.5, float(il.get("comprimento_m", 1.5) or 1.5))
            w_luz_amb[il["ambiente"]] += p

    w_equip_amb = {a["nome"]: 0.0 for a in ambs}
    for ho in dados.get("humanizacao", []):
        if not ho.get("ativo", True) or ho.get("ambiente") not in w_equip_amb:
            continue
        m_u = str(ho.get("modelo", "")).upper()
        if "FOGÃO" in m_u or "CHURRAS" in m_u:
            w_equip_amb[ho["ambiente"]] += 450.0
        elif "GELADEIRA" in m_u:
            w_equip_amb[ho["ambiente"]] += 140.0
        elif "TV" in m_u:
            w_equip_amb[ho["ambiente"]] += 110.0

    # Análise detalhada por ambiente (fachadas expostas, janelas ao sol, ventilação, BTU/h e Teq)
    hot_spots_vidro = []   # (wx, wy, nx_ext, ny_ext, delta_t_local, prof_sol, L_v)
    hot_spots_parede = []  # (mx, my, nx_ext, ny_ext, delta_t_local, L_p)
    res_ambs = []

    for idx_a, a in enumerate(ambs):
        nome_a = a["nome"]
        area_a = max(1.0, float(a.get("area", 10.0)))
        h_pd = float(a.get("altura_gesso", 2.70) if a.get("tem_gesso", True) else max(2.4, z_laje - float(a.get("nivel_piso", z_piso_pad))))
        poly_pts = a.get("poligono")
        if not poly_pts or len(poly_pts) < 4:
            ab = a.get("bounds") or [0, 0, 4, 3]
            poly_pts = [(ab[0], ab[1]), (ab[2], ab[1]), (ab[2], ab[3]), (ab[0], ab[3]), (ab[0], ab[1])]
        poly_a = Polygon(poly_pts).buffer(0)

        # 1) Ganho por Paredes Externas (Temperatura Sol-Ar = Text + alpha * I / 25)
        q_paredes_w = 0.0
        area_par_ext = 0.0
        for k in range(len(poly_pts) - 1):
            p1, p2 = poly_pts[k], poly_pts[k + 1]
            Lp = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
            if Lp < 0.15:
                continue
            mx, my = 0.5 * (p1[0] + p2[0]), 0.5 * (p1[1] + p2[1])
            ux, uy = (p2[0] - p1[0]) / Lp, (p2[1] - p1[1]) / Lp
            n1x, n1y = -uy, ux
            # Decide qual normal aponta para fora do polígono do ambiente
            if poly_a.contains(Point(mx + n1x * 0.15, my + n1y * 0.15)):
                nx_e, ny_e = -n1x, -n1y
            else:
                nx_e, ny_e = n1x, n1y
            # É fachada externa se ponto a 0.45m fora do ambiente estiver fora do envelope da edificação!
            eh_fach_ext = True if env_sh is None else (not env_sh.contains(Point(mx + nx_e * 0.45, my + ny_e * 0.45)))
            if not eh_fach_ext:
                continue
            i_f = _irradiancia_fachada(nx_e, ny_e, sol)
            t_sol_ar = t_ext + (alpha_par * i_f) / 25.0
            a_seg = Lp * h_pd
            area_par_ext += a_seg
            q_seg = u_par * a_seg * max(0.0, t_sol_ar - t_setpoint)
            q_paredes_w += q_seg
            if i_f > 220.0:
                hot_spots_parede.append((mx, my, nx_e, ny_e, min(2.4, (alpha_par * i_f) / 140.0), Lp))

        # 2) Ganho Solar + Condução por Janelas e Portas de Vidro + Ventilação Natural (Barlavento/Sotavento)
        q_vidros_w = 0.0
        area_vidro_ext = 0.0
        tem_barlavento = False
        tem_sotavento = False
        n_abert_ext = 0

        for esq in dados.get("esquadrias", []):
            if not esq.get("ativa", True):
                continue
            p1, p2 = esq.get("p1_vao"), esq.get("p2_vao")
            if not p1 or not p2:
                continue
            wx, wy = 0.5 * (float(p1[0]) + float(p2[0])), 0.5 * (float(p1[1]) + float(p2[1]))
            pertence = (str(esq.get("ambiente") or "") == nome_a) or (poly_a.buffer(0.28).contains(Point(wx, wy)))
            if not pertence:
                continue
            Lv = math.hypot(float(p2[0]) - float(p1[0]), float(p2[1]) - float(p1[1]))
            alt_v = max(0.3, float(esq.get("altura", 1.20)))
            ux, uy = (float(p2[0]) - float(p1[0])) / max(1e-4, Lv), (float(p2[1]) - float(p1[1])) / max(1e-4, Lv)
            n1x, n1y = -uy, ux
            if poly_a.contains(Point(wx + n1x * 0.22, wy + n1y * 0.22)):
                nx_e, ny_e = -n1x, -n1y
            else:
                nx_e, ny_e = n1x, n1y
            eh_ext = True if env_sh is None else (not env_sh.contains(Point(wx + nx_e * 0.45, wy + ny_e * 0.45)))
            if not eh_ext:
                continue

            n_abert_ext += 1
            dot_v = nx_e * vx_v + vy_v * ny_e
            if dot_v > 0.35:
                tem_barlavento = True
            elif dot_v < -0.25:
                tem_sotavento = True

            eh_porta = esq.get("tipo") == "Porta"
            mat_u = str(esq.get("material") or "").upper()
            tip_u = str(esq.get("tipologia") or "").upper()
            eh_vidro = (not eh_porta) or any(k in (mat_u + " " + tip_u) for k in ("VIDRO", "CORRER", "ALUM", "PANOR"))
            if eh_vidro:
                a_v = Lv * alt_v * 0.85
                area_vidro_ext += a_v
                i_f = _irradiancia_fachada(nx_e, ny_e, sol)
                q_sol_v = a_v * fs_vid * somb * i_f
                q_cond_v = u_vid * a_v * max(0.0, t_ext - t_setpoint)
                q_vidros_w += q_sol_v + q_cond_v
                if i_f > 180.0:
                    cos_i = max(0.0, nx_e * sol["sx_dxf"] + ny_e * sol["sy_dxf"])
                    prof_s = min(3.8, (alt_v + 0.6) / max(0.22, math.tan(math.radians(max(10.0, sol["altitude_deg"]))))) if cos_i > 0.08 else 1.2
                    dt_v = min(4.8, (fs_vid * somb * i_f) / 115.0)
                    hot_spots_vidro.append((wx, wy, nx_e, ny_e, dt_v, prof_s, Lv))

        # 3) Ganho pela Cobertura / Telhado (com atenuação se houver forro de gesso)
        fator_gesso = 0.82 if a.get("tem_gesso", True) else 1.00
        t_sol_cob = t_ext + (alpha_cob * sol["i_glob_h"]) / 22.0
        q_cob_w = u_cob * fator_gesso * area_a * max(0.0, t_sol_cob - t_setpoint)

        # 4) Cargas Internas (Ocupantes + Iluminação + Eletros)
        nu = nome_a.upper()
        n_pess = 4 if any(k in nu for k in ("SALA", "LIVING", "GOURM", "JANTAR")) else (2 if any(k in nu for k in ("QUART", "SUIT", "COZINH")) else 1)
        q_int_w = n_pess * 130.0 + w_luz_amb.get(nome_a, 0.0) * 0.85 + w_equip_amb.get(nome_a, 0.0) + (200.0 if "COZINH" in nu else 0.0)

        # 5) Renovação de Ar / Infiltração (0,7 ren/h em ambiente climatizado)
        vol_a = area_a * h_pd
        q_inf_w = 0.34 * 0.7 * vol_a * max(0.0, t_ext - t_setpoint)

        q_total_w = q_paredes_w + q_vidros_w + q_cob_w + q_int_w + q_inf_w
        btu_req = max(1500.0, q_total_w * 3.412)
        btu_inst = float(ac_por_amb.get(nome_a, 0.0))

        # Guarda métricas físicas brutas deste ambiente para consolidação por Zona Fisicamente Integrada!
        q_solar_tot = q_vidros_w + 0.55 * q_paredes_w + 0.65 * q_cob_w + q_int_w
        res_ambs.append({
            "idx": idx_a,
            "Ambiente": nome_a,
            "area_a": area_a,
            "vol_a": vol_a,
            "area_par_ext": area_par_ext,
            "area_vidro_ext": area_vidro_ext,
            "q_paredes_w": q_paredes_w,
            "q_vidros_w": q_vidros_w,
            "q_cob_w": q_cob_w,
            "q_int_w": q_int_w,
            "q_inf_w": q_inf_w,
            "q_total_w": q_total_w,
            "q_solar_tot": q_solar_tot,
            "btu_req": btu_req,
            "btu_inst": btu_inst,
            "tem_barlavento": tem_barlavento,
            "tem_sotavento": tem_sotavento,
            "n_abert_ext": n_abert_ext,
        })

    # ==========================================================================
    # 6) BALANÇO TÉRMICO, VENTILAÇÃO CRUZADA E CLIMATIZAÇÃO POR ZONA INTEGRADA
    #    (Sem parede/esquadria fechando a divisa, o ar, o calor e o AC são compartilhados!)
    # ==========================================================================
    zonas_t = malha.get("zonas") or []
    amb_to_z_t = malha.get("amb_to_z_idx")
    if not zonas_t or amb_to_z_t is None:
        zonas_t = [{"id": f"Z{i+1:02d}", "nome": r["Ambiente"], "ambientes": [r["Ambiente"]], "integrada": False, "origem": "isolado"} for i, r in enumerate(res_ambs)]
        amb_to_z_t = np.arange(len(res_ambs), dtype=np.int32)

    zona_stats: dict[int, dict] = {}
    for iz, z_obj in enumerate(zonas_t):
        membros = [r for r in res_ambs if int(amb_to_z_t[r["idx"]]) == iz]
        if not membros:
            continue
        eh_int = bool(z_obj.get("integrada")) and len(membros) >= 2
        area_z = max(1.0, sum(m["area_a"] for m in membros))
        vol_z = max(2.5, sum(m["vol_a"] for m in membros))
        apar_z = sum(m["area_par_ext"] for m in membros)
        avid_z = sum(m["area_vidro_ext"] for m in membros)
        q_sol_z = sum(m["q_solar_tot"] for m in membros)
        q_tot_z = sum(m["q_total_w"] for m in membros)
        btu_req_z = max(1500.0, q_tot_z * 3.412)
        btu_inst_z = sum(m["btu_inst"] for m in membros)
        barl_z = any(m["tem_barlavento"] for m in membros)
        sot_z = any(m["tem_sotavento"] for m in membros)
        nab_z = sum(m["n_abert_ext"] for m in membros)

        if barl_z and sot_z:
            vent_z = "💨 Cruzada (Zona Integrada)" if eh_int else "💨 Cruzada (Ótima)"
            alivio_z = min(2.4, 0.55 * vel_vento) if janelas_abertas else 0.0
            ren_z = 5.5 if janelas_abertas else 0.8
        elif barl_z or nab_z >= 2:
            vent_z = "🌬️ Unilateral (Zona Integrada)" if eh_int else "🌬️ Unilateral / Média"
            alivio_z = min(1.4, 0.32 * vel_vento) if janelas_abertas else 0.0
            ren_z = 3.0 if janelas_abertas else 0.8
        elif nab_z == 1:
            vent_z = "🌫️ Sotavento (Zona Integrada)" if eh_int else "🌫️ Sotavento / Baixa"
            alivio_z = min(0.6, 0.15 * vel_vento) if janelas_abertas else 0.0
            ren_z = 1.6 if janelas_abertas else 0.7
        else:
            vent_z = "🧱 Interno (Sem Janela Ext.)"
            alivio_z = 0.0
            ren_z = 0.6

        ua_z = max(18.0, 0.34 * ren_z * vol_z + u_par * max(4.0, apar_z) + u_vid * avid_z + 0.5 * u_cob * area_z)
        dt_est_z = min(6.5, (q_sol_z / ua_z) * 0.42)
        t_pass_z = t_ext + dt_est_z - alivio_z

        if usar_ac and btu_inst_z > 0:
            razao_ac_z = btu_inst_z / max(1.0, btu_req_z)
            if razao_ac_z >= 1.0:
                t_ac_z = t_setpoint
            else:
                t_ac_z = t_setpoint + (1.0 - razao_ac_z) * max(1.0, t_pass_z - t_setpoint)
        else:
            razao_ac_z = 0.0
            t_ac_z = t_pass_z

        zona_stats[iz] = {
            "zona_obj": z_obj,
            "integrada": eh_int,
            "area_z": area_z,
            "vol_z": vol_z,
            "btu_req_z": btu_req_z,
            "btu_inst_z": btu_inst_z,
            "razao_ac_z": razao_ac_z,
            "vent_z": vent_z,
            "alivio_z": alivio_z,
            "ren_z": ren_z,
            "t_pass_z": t_pass_z,
            "t_ac_z": t_ac_z,
        }

    # Calcula temperatura inicial por ambiente (local suavemente acoplada ao equilíbrio da Zona Integrada)
    for r in res_ambs:
        iz = int(amb_to_z_t[r["idx"]])
        zs = zona_stats[iz]
        eh_int = zs["integrada"]
        # Tendência local do ambiente (ex.: cozinha com fogão/sol fica levemente mais quente que estar sombreado)
        ua_loc = max(18.0, 0.34 * zs["ren_z"] * r["vol_a"] + u_par * max(4.0, r["area_par_ext"]) + u_vid * r["area_vidro_ext"] + 0.5 * u_cob * r["area_a"])
        dt_loc = min(6.5, (r["q_solar_tot"] / ua_loc) * 0.42)
        t_pass_loc = t_ext + dt_loc - zs["alivio_z"]

        if eh_int:
            t_pass_seed = 0.32 * t_pass_loc + 0.68 * zs["t_pass_z"]
            if usar_ac and zs["btu_inst_z"] > 0:
                # Ambiente que possui o Split instalado começa um pouco mais frio; os conectados compartilham o ar resfriado!
                bonus_loc = -1.6 if r["btu_inst"] > 0 else 0.7
                t_ac_seed = max(t_setpoint - 0.5, min(t_pass_seed, zs["t_ac_z"] + (bonus_loc if zs["razao_ac_z"] < 1.05 else bonus_loc * 0.35)))
            else:
                t_ac_seed = t_pass_seed
        else:
            t_pass_seed = zs["t_pass_z"]
            t_ac_seed = zs["t_ac_z"]

        r["zona_idx"] = iz
        r["zona_nome"] = zs["zona_obj"]["nome"] if eh_int else "Isolado"
        r["integrada"] = eh_int
        r["t_pass_seed"] = t_pass_seed
        r["t_ac_seed"] = t_ac_seed
        r["T. Passiva (°C)"] = round(t_pass_seed, 1)
        r["T. c/ AC (°C)"] = round(t_ac_seed, 1)
        r["Ventilação"] = zs["vent_z"]

    # Construção do Campo Espacial 2D de Temperatura (°C) com manchas solares + jatos de ar frio + difusão convectiva intra-zona!
    grid_temp = None
    if gerar_grid:
        mask_valid = room_idx >= 0
        gx = XX[mask_valid]
        gy = YY[mask_valid]
        gr = room_idx[mask_valid]
        gz = malha["zone_idx"][mask_valid] if "zone_idx" in malha else gr

        t_base_arr = np.array([r["t_ac_seed"] if usar_ac else r["t_pass_seed"] for r in res_ambs], dtype=np.float64)
        temp_pts = t_base_arr[gr].copy()

        # 1) Manchas quentes junto a janelas ensolaradas (atravessam vãos abertos!)
        for wx, wy, nx_e, ny_e, dt_v, prof_s, Lv in hot_spots_vidro:
            dxw = gx - wx
            dyw = gy - wy
            dist_w = np.sqrt(dxw * dxw + dyw * dyw)
            cand = dist_w < (prof_s + Lv * 0.5 + 0.6)
            if not np.any(cand):
                continue
            fator_ac_loc = 0.55 if usar_ac else 1.0
            vis_v = _mascara_visibilidade_paredes(wx - nx_e * 0.16, wy - ny_e * 0.16, gx[cand], gy[cand], paredes_arr)
            idx_c = np.flatnonzero(cand)
            dt_add = dt_v * fator_ac_loc * np.exp(-dist_w[idx_c[vis_v]] / max(0.8, prof_s * 0.55))
            temp_pts[idx_c[vis_v]] += dt_add

        # 2) Aquecimento sutil junto a paredes externas muito insoladas (Oeste/Norte)
        for mx, my, nx_e, ny_e, dt_p, Lp in hot_spots_parede:
            dist_p = np.hypot(gx - mx, gy - my)
            cand = dist_p < (Lp * 0.65 + 1.2)
            if not np.any(cand):
                continue
            fator_ac_p = 0.45 if usar_ac else 1.0
            vis_p = _mascara_visibilidade_paredes(mx - nx_e * 0.16, my - ny_e * 0.16, gx[cand], gy[cand], paredes_arr)
            idx_c = np.flatnonzero(cand)
            temp_pts[idx_c[vis_p]] += dt_p * fator_ac_p * np.exp(-dist_p[idx_c[vis_p]] / 1.1)

        # 3) Jato direcional de ar frio de cada evaporadora Split (alcança ambientes conectados sem parede!)
        if usar_ac and splits_ativos:
            for sp in splits_ativos:
                sx, sy = sp["x"], sp["y"]
                ang_r = math.radians(sp["rot"])
                jx, jy = math.sin(ang_r), -math.cos(ang_r)
                alcance = 4.6 + min(4.2, (sp["btu"] / 9000.0) * 1.25)
                dxs = gx - sx
                dys = gy - sy
                dist_s = np.sqrt(dxs * dxs + dys * dys + 0.04)
                cand = dist_s < (alcance + 2.2)
                if not np.any(cand):
                    continue
                vis_s = _mascara_visibilidade_paredes(sx, sy, gx[cand], gy[cand], paredes_arr)
                idx_c = np.flatnonzero(cand)[vis_s]
                if idx_c.size == 0:
                    continue
                along = (gx[idx_c] - sx) * jx + (gy[idx_c] - sy) * jy
                perp = np.abs((gx[idx_c] - sx) * (-jy) + (gy[idx_c] - sy) * jx)
                fator_dir = np.where(along >= -0.3, np.exp(-(perp ** 2) / (2.0 * (1.0 + 0.38 * np.maximum(0.0, along)) ** 2)), 0.38)
                fator_dist = np.exp(-np.maximum(0.0, dist_s[idx_c] - 0.6) / (alcance * 0.58))
                # Pluma de resfriamento mais pronunciada quando o Split combate uma zona aberta mais quente
                dt_frio = (3.4 if np.mean(temp_pts[idx_c]) > t_setpoint + 2.0 else 2.4) * fator_dir * fator_dist
                temp_pts[idx_c] = np.maximum(t_setpoint - 1.5, temp_pts[idx_c] - dt_frio)

        grid_temp = np.full(XX.shape, np.nan, dtype=np.float64)
        grid_temp[mask_valid] = np.clip(temp_pts, 16.0, 44.0)

        # 4) Difusão convectiva 2D intra-zona (suaviza transições entre ambientes abertos e contorna paredes parciais!)
        if "pass_h" in malha and "pass_v" in malha:
            grid_temp = _difundir_campo_por_zona(grid_temp, malha["pass_h"], malha["pass_v"], n_iter=32, alpha=0.20)
            grid_temp = np.clip(grid_temp, 16.0, 44.0)

        # Atualiza T. média espacial real e Mín / Máx (°C) por ambiente
        for r_item in res_ambs:
            vals_a = grid_temp[room_idx == r_item["idx"]]
            vals_a = vals_a[~np.isnan(vals_a)]
            if vals_a.size > 0:
                t_med_sp = round(float(np.mean(vals_a)), 1)
                if usar_ac:
                    r_item["T. c/ AC (°C)"] = t_med_sp
                else:
                    r_item["T. Passiva (°C)"] = t_med_sp
                r_item["Mín / Máx (°C)"] = f"{float(np.min(vals_a)):.1f} / {float(np.max(vals_a)):.1f}"
            else:
                r_item["Mín / Máx (°C)"] = "-"

    # Monta tabela final por ambiente com diagnóstico fiel à zona física!
    tabela_limpa = []
    for r in res_ambs:
        zs = zona_stats[r["zona_idx"]]
        eh_int = r["integrada"]
        t_eval = r["T. c/ AC (°C)"] if usar_ac else r["T. Passiva (°C)"]
        if t_eval <= 25.0:
            st_term = "🟢 Confortável"
        elif t_eval <= 27.5:
            st_term = "🟡 Levemente Quente"
        elif t_eval <= 30.5:
            st_term = "🟠 Quente (Desconforto)"
        else:
            st_term = "🔴 Crítico / Muito Quente"

        btu_req_ref = zs["btu_req_z"] if eh_int else r["btu_req"]
        btu_inst_ref = zs["btu_inst_z"] if eh_int else r["btu_inst"]
        if usar_ac and btu_inst_ref <= 0 and r["T. Passiva (°C)"] > 26.5:
            btu_sug = max(9000, int(math.ceil(btu_req_ref / 3000.0) * 3000))
            rec_t = (
                f"Zona integrada sem AC ({btu_req_ref:.0f} BTU/h total): instalar ~{btu_sug:,} BTU/h".replace(",", ".")
                if eh_int
                else f"Sem AC: instale Split ~{btu_sug:,} BTU/h ou brise externo".replace(",", ".")
            )
        elif usar_ac and btu_inst_ref > 0 and btu_inst_ref < btu_req_ref * 0.92:
            btu_sug = max(9000, int(math.ceil(btu_req_ref / 3000.0) * 3000))
            rec_t = (
                f"Zona integrada subdimensionada ({btu_inst_ref:.0f} < {btu_req_ref:.0f} BTU/h — ar frio escapa): sugerido {btu_sug:,} BTU/h total".replace(",", ".")
                if eh_int
                else f"AC subdimensionado ({btu_inst_ref:.0f} < {btu_req_ref:.0f} BTU/h): sugerido {btu_sug:,} BTU/h".replace(",", ".")
            )
        elif r["q_vidros_w"] > r["q_total_w"] * 0.42:
            rec_t = "Alto ganho solar pelos vidros: use brise, beiral ou vidro de controle solar"
        elif r["q_cob_w"] > r["q_total_w"] * 0.40:
            rec_t = "Alto ganho pela cobertura: melhore isolamento térmico ou telha clara/sanduíche"
        else:
            rec_t = "Climatização compartilhada equilibrada na zona integrada" if (eh_int and usar_ac and btu_inst_ref > 0) else "Desempenho térmico equilibrado"

        row_out = {
            "Ambiente": r["Ambiente"],
            "Zona Física": r["zona_nome"],
            "Área (m²)": round(r["area_a"], 2),
            "T. Passiva (°C)": r["T. Passiva (°C)"],
            "T. c/ AC (°C)": r["T. c/ AC (°C)"],
            "Carga Térm. (BTU/h)": int(round(r["btu_req"])),
            "AC Instalado (BTU/h)": int(round(r["btu_inst"])),
            "Ganho Vidros (W)": int(round(r["q_vidros_w"])),
            "Ganho Cobert. (W)": int(round(r["q_cob_w"])),
            "Ventilação": r["Ventilação"],
            "Status": st_term,
            "Recomendação": rec_t,
        }
        if "Mín / Máx (°C)" in r:
            row_out["Mín / Máx (°C)"] = r["Mín / Máx (°C)"]
        tabela_limpa.append(row_out)

    # Resumo consolidado das Zonas Fisicamente Integradas (2+ ambientes)
    resumo_zonas = []
    for iz, zs in zona_stats.items():
        if not zs["integrada"]:
            continue
        z_obj = zs["zona_obj"]
        vals_z = grid_temp[malha["zone_idx"] == iz] if (grid_temp is not None and "zone_idx" in malha) else np.array([])
        vals_z = vals_z[~np.isnan(vals_z)]
        t_z_med = round(float(np.mean(vals_z)), 1) if vals_z.size else round(zs["t_ac_z"] if usar_ac else zs["t_pass_z"], 1)
        btu_sug_z = max(9000, int(math.ceil(zs["btu_req_z"] / 3000.0) * 3000))
        if usar_ac and zs["btu_inst_z"] >= zs["btu_req_z"] * 0.92:
            diag_z = "🟢 Capacidade AC adequada para toda a zona aberta"
        elif usar_ac and zs["btu_inst_z"] > 0:
            diag_z = f"🟠 Subdimensionado: faltam ~{int(round(zs['btu_req_z'] - zs['btu_inst_z'])):,} BTU/h (total rec.: {btu_sug_z:,} BTU/h)".replace(",", ".")
        else:
            diag_z = f"🔴 Zona aberta sem AC (total rec.: {btu_sug_z:,} BTU/h)".replace(",", ".")
        resumo_zonas.append({
            "Zona Integrada": z_obj["nome"],
            "Ambientes Conectados": " + ".join(z_obj["ambientes"]),
            "Área Total (m²)": round(zs["area_z"], 2),
            "T. Média Zona (°C)": t_z_med,
            "Carga Total (BTU/h)": int(round(zs["btu_req_z"])),
            "AC Total Zona (BTU/h)": int(round(zs["btu_inst_z"])),
            "Ventilação": zs["vent_z"],
            "Diagnóstico da Zona": diag_z,
        })

    t_vals_valid = grid_temp[~np.isnan(grid_temp)] if grid_temp is not None else np.array([t_ext])

    return {
        "grid_temp": grid_temp,
        "sol": sol,
        "t_ext": t_ext,
        "ur": ur,
        "vento_vec": (vx_v, vy_v),
        "vel_vento": vel_vento,
        "splits_plot": splits_ativos,
        "tabela": tabela_limpa,
        "resumo_zonas": resumo_zonas,
        "temp_media_c": round(float(np.mean(t_vals_valid)), 1) if t_vals_valid.size else t_ext,
        "temp_max_c": round(float(np.max(t_vals_valid)), 1) if t_vals_valid.size else t_ext,
        "btu_req_total": int(sum(r["Carga Térm. (BTU/h)"] for r in tabela_limpa)),
        "btu_inst_total": int(sum(r["AC Instalado (BTU/h)"] for r in tabela_limpa)),
    }


def calcular_perfil_diario_termico(dados: dict, cfg_global: dict, malha: dict, bio: dict) -> dict:
    """Calcula a curva horária (06:00 às 22:00) de temperatura passiva por ambiente + irradiância nas 4 fachadas."""
    horas = list(range(6, 23))
    t_ext_h = []
    por_amb = {a["nome"]: [] for a in malha["ambs"]}
    rad_fach = {"Norte": [], "Leste": [], "Sul": [], "Oeste": []}

    _, _, dia_ano, _ = cbio.DATAS_PRESET_SOL.get(bio.get("data_preset", ""), (12, 21, 355, "verao"))
    n_deg = float(bio["norte_graus"])
    vecs_card = {
        "Norte": _azimute_para_vetor_dxf(0.0, n_deg),
        "Leste": _azimute_para_vetor_dxf(90.0, n_deg),
        "Sul": _azimute_para_vetor_dxf(180.0, n_deg),
        "Oeste": _azimute_para_vetor_dxf(270.0, n_deg),
    }

    for h in horas:
        res_h = calcular_mapa_termico_climatizacao(dados, cfg_global, malha, bio, modo_ac="Passivo (Sem AC)", hora_override=float(h), gerar_grid=False)
        t_ext_h.append(res_h["t_ext"])
        for row in res_h["tabela"]:
            if row["Ambiente"] in por_amb:
                por_amb[row["Ambiente"]].append(row["T. Passiva (°C)"])
        sol_h = res_h["sol"]
        for card, (nx_c, ny_c) in vecs_card.items():
            rad_fach[card].append(round(_irradiancia_fachada(nx_c, ny_c, sol_h), 1))

    return {"horas": horas, "t_ext": t_ext_h, "por_amb": por_amb, "rad_fach": rad_fach}


# ==============================================================================
# 5. VISUALIZAÇÕES PLOTLY (MAPAS DE CALOR + ROSA DOS VENTOS + SOL + VENTO)
# ==============================================================================

def _adicionar_camada_arquitetura_e_bussola(
    fig: go.Figure,
    dados: dict,
    malha: dict,
    bio: dict,
    sol: dict,
    mostrar_vento: bool = False,
):
    # Paredes nítidas sobre o mapa de calor
    wx, wy = [], []
    for w in dados.get("paredes", []):
        wx.extend([float(w["x1"]), float(w["x2"]), None])
        wy.extend([float(w["y1"]), float(w["y2"]), None])
    if wx:
        fig.add_trace(go.Scatter(x=wx, y=wy, mode="lines", line=dict(color="#f8fafc", width=2.4), name="Paredes", hoverinfo="skip"))

    # Portas & Janelas
    for tipo_e, cor_e in (("Porta", "#fb923c"), ("Janela", "#38bdf8")):
        ex, ey = [], []
        for e in dados.get("esquadrias", []):
            if e.get("ativa", True) and e.get("tipo") == tipo_e and e.get("p1_vao") and e.get("p2_vao"):
                ex.extend([e["p1_vao"][0], e["p2_vao"][0], None])
                ey.extend([e["p1_vao"][1], e["p2_vao"][1], None])
        if ex:
            fig.add_trace(go.Scatter(x=ex, y=ey, mode="lines", line=dict(color=cor_e, width=3.4), name=tipo_e + "s", hoverinfo="skip"))

    # Rosa dos Ventos (Norte Real) + Seta do Sol + Seta do Vento no canto superior direito da planta
    xmin, ymin, xmax, ymax = malha["bounds"]
    span = max(2.0, max(xmax - xmin, ymax - ymin))
    r_b = max(0.55, span * 0.065)
    bx = xmax + r_b * 1.45
    by = ymax - r_b * 0.6

    nx_n, ny_n = _azimute_para_vetor_dxf(0.0, float(bio["norte_graus"]))
    fig.add_trace(go.Scatter(
        x=[bx, bx + nx_n * r_b], y=[by, by + ny_n * r_b],
        mode="lines+markers+text",
        line=dict(color="#fde047", width=3.0),
        marker=dict(size=[4, 10], color="#fde047"),
        text=["", "<b>N</b>"], textposition="top center",
        textfont=dict(color="#fde047", size=12),
        name="Norte Real", hoverinfo="skip",
    ))

    if sol.get("eh_dia"):
        sx, sy = sol["sx_dxf"], sol["sy_dxf"]
        by_s = by - r_b * 2.5
        fig.add_trace(go.Scatter(
            x=[bx + sx * r_b * 1.15, bx], y=[by_s + sy * r_b * 1.15, by_s],
            mode="lines+markers+text",
            line=dict(color="#fb923c", width=3.2),
            marker=dict(size=[13, 6], color=["#fde047", "#f97316"]),
            text=[f"☀️ {sol['altitude_deg']:.0f}°", ""], textposition="top center",
            textfont=dict(color="#fdba74", size=10.5),
            name=f"Sol (Az {sol['azimute_deg']:.0f}° / Alt {sol['altitude_deg']:.0f}°)", hoverinfo="skip",
        ))

    if mostrar_vento:
        az_v = cbio.DIRECOES_VENTO_AZIMUTE.get(bio.get("vento_dir", "NE"), 45.0)
        vx, vy = _azimute_para_vetor_dxf(az_v, float(bio["norte_graus"]))
        by_v = by - r_b * 4.8
        fig.add_trace(go.Scatter(
            x=[bx + vx * r_b * 1.1, bx - vx * r_b * 0.3], y=[by_v + vy * r_b * 1.1, by_v - vy * r_b * 0.3],
            mode="lines+markers+text",
            line=dict(color="#38bdf8", width=2.8, dash="dot"),
            marker=dict(size=[5, 10], color="#38bdf8"),
            text=[f"💨 {bio.get('vento_dir','NE')}", ""], textposition="top center",
            textfont=dict(color="#7dd3fc", size=10.5),
            name=f"Vento {bio.get('vento_dir','NE')} ({bio.get('vento_vel_ms',3.0):.1f} m/s)", hoverinfo="skip",
        ))


def criar_figura_mapa_calor_lux(dados: dict, malha: dict, bio: dict, res_lux: dict, modo_luz: str) -> go.Figure:
    fig = go.Figure()
    z_grid = res_lux["grid_lux"]
    zmax_auto = max(500.0, min(1500.0, float(np.nanpercentile(z_grid, 98)) * 1.08)) if np.any(~np.isnan(z_grid)) else 600.0

    # Escala fotométrica intuitiva (Azul escuro=Escuro -> Ciano -> Verde=Conforto -> Amarelo -> Branco=Muito Claro)
    escala_lux = [
        [0.00, "#0b1120"],
        [0.12, "#1e3a8a"],
        [0.28, "#0284c7"],
        [0.48, "#10b981"],
        [0.72, "#facc15"],
        [0.90, "#f97316"],
        [1.00, "#fffbeb"],
    ]

    fig.add_trace(go.Heatmap(
        x=malha["xs"], y=malha["ys"], z=z_grid,
        colorscale=escala_lux, zmin=0.0, zmax=zmax_auto, zsmooth="best",
        colorbar=dict(title=dict(text="Iluminância<br>(Lux)", font=dict(color="#f8fafc")), tickfont=dict(color="#e2e8f0")),
        hovertemplate="X: %{x:.2f}m | Y: %{y:.2f}m<br><b>%{z:.0f} lux</b><extra></extra>",
    ))

    _adicionar_camada_arquitetura_e_bussola(fig, dados, malha, bio, res_lux["sol"], mostrar_vento=False)

    # Traçado discreto dos Trilhos Magnéticos (sem emissão própria)
    tx_tr, ty_tr = [], []
    for _il_tr in (dados.get("iluminacao") or []):
        if not _il_tr.get("ativo", True):
            continue
        _flx_t, _pot_t, _tp_t = _fluxo_e_potencia_realistas(_il_tr)
        if _tp_t != "trilho_magnetico":
            continue
        _pts_t = _il_tr.get("pontos_path") or []
        if len(_pts_t) >= 2:
            for _pt in _pts_t:
                tx_tr.append(float(_pt[0])); ty_tr.append(float(_pt[1]))
            if _il_tr.get("fechado") and len(_pts_t) >= 3:
                tx_tr.append(float(_pts_t[0][0])); ty_tr.append(float(_pts_t[0][1]))
            tx_tr.append(None); ty_tr.append(None)
    if tx_tr:
        fig.add_trace(go.Scatter(
            x=tx_tr, y=ty_tr, mode="lines",
            line=dict(color="#94a3b8", width=3.5),
            name="Trilhos Magnéticos (s/ emissão)", hoverinfo="skip",
        ))

    # Marcadores das luminárias ligadas e desligadas
    fps = res_lux.get("fontes_plot") or []
    if fps:
        fig.add_trace(go.Scatter(
            x=[p["x"] for p in fps], y=[p["y"] for p in fps],
            mode="markers",
            marker=dict(size=8, color="#fef08a", symbol="star", line=dict(color="#0f172a", width=1.2)),
            hovertext=[p["lbl"] for p in fps], hoverinfo="text",
            name="Luminárias Ligadas",
        ))
    fps_off = res_lux.get("fontes_off_plot") or []
    if fps_off:
        fig.add_trace(go.Scatter(
            x=[p["x"] for p in fps_off], y=[p["y"] for p in fps_off],
            mode="markers",
            marker=dict(size=7, color="#475569", symbol="circle-open", line=dict(color="#94a3b8", width=1.6)),
            hovertext=[p["lbl"] for p in fps_off], hoverinfo="text",
            name="Luminárias Desligadas (OFF)",
        ))

    # Rótulos dos ambientes com média de Lux
    mapa_t = {r["Ambiente"]: r for r in res_lux["tabela"]}
    fig.add_trace(go.Scatter(
        x=[a["cx"] for a in malha["ambs"]],
        y=[a["cy"] for a in malha["ambs"]],
        mode="text",
        text=[f"<b>{a['nome']}</b><br>{mapa_t[a['nome']]['Média (lx)']:.0f} lx" for a in malha["ambs"] if a["nome"] in mapa_t],
        textfont=dict(color="#ffffff", size=10.5),
        showlegend=False, hoverinfo="skip",
    ))

    fig.update_layout(
        title=dict(text=f"<b>💡 Mapa de Calor Luminotécnico — {modo_luz} (Plano {bio['plano_trabalho_m']:.2f}m)</b>", x=0.5, y=0.98, yanchor="top", font=dict(color="#f8fafc", size=14)),
        plot_bgcolor="#0b1220", paper_bgcolor="#0f172a", font=dict(color="#f8fafc"),
        xaxis=dict(scaleanchor="y", scaleratio=1, gridcolor="#1e293b", title="X (m)"),
        yaxis=dict(gridcolor="#1e293b", title="Y (m)"),
        margin=dict(l=15, r=15, t=78, b=15),
        height=590,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, x=0, font=dict(size=10.5)),
    )
    return fig


def criar_figura_mapa_calor_termico(dados: dict, malha: dict, bio: dict, res_term: dict, modo_ac: str) -> go.Figure:
    fig = go.Figure()
    z_grid = res_term["grid_temp"]

    # Escala térmica intuitiva (18°C Azul Frio -> 23°C Verde Conforto -> 27°C Amarelo -> 32°C Laranja -> 38°C Vermelho)
    escala_temp = [
        [0.00, "#1d4ed8"],
        [0.22, "#0ea5e9"],
        [0.36, "#10b981"],
        [0.52, "#facc15"],
        [0.74, "#f97316"],
        [1.00, "#dc2626"],
    ]

    fig.add_trace(go.Heatmap(
        x=malha["xs"], y=malha["ys"], z=z_grid,
        colorscale=escala_temp, zmin=18.0, zmax=38.0, zsmooth="best",
        colorbar=dict(title=dict(text="Temp. Operat.<br>(°C)", font=dict(color="#f8fafc")), tickfont=dict(color="#e2e8f0")),
        hovertemplate="X: %{x:.2f}m | Y: %{y:.2f}m<br><b>%{z:.1f} °C</b><extra></extra>",
    ))

    _adicionar_camada_arquitetura_e_bussola(fig, dados, malha, bio, res_term["sol"], mostrar_vento=True)

    # Evaporadoras Split + setas de direção do jato frio
    splits = res_term.get("splits_plot") or []
    if splits:
        fig.add_trace(go.Scatter(
            x=[s["x"] for s in splits], y=[s["y"] for s in splits],
            mode="markers",
            marker=dict(size=10, color="#22d3ee", symbol="diamond", line=dict(color="#0f172a", width=1.4)),
            hovertext=[f"❄️ {s['id']} ({s['btu']:.0f} BTU/h — {s['ambiente']})" for s in splits],
            hoverinfo="text",
            name="Evaporadoras AC",
        ))
        jx_l, jy_l = [], []
        for s in splits:
            ar = math.radians(s["rot"])
            jx, jy = math.sin(ar), -math.cos(ar)
            jx_l.extend([s["x"], s["x"] + jx * 1.35, None])
            jy_l.extend([s["y"], s["y"] + jy * 1.35, None])
        fig.add_trace(go.Scatter(x=jx_l, y=jy_l, mode="lines", line=dict(color="#67e8f9", width=2.4, dash="dash"), name="Jato de Ar AC", hoverinfo="skip"))

    # Rótulos dos ambientes com temperatura média
    col_t = "T. c/ AC (°C)" if "Com Ar" in modo_ac else "T. Passiva (°C)"
    mapa_t = {r["Ambiente"]: r for r in res_term["tabela"]}
    fig.add_trace(go.Scatter(
        x=[a["cx"] for a in malha["ambs"]],
        y=[a["cy"] for a in malha["ambs"]],
        mode="text",
        text=[f"<b>{a['nome']}</b><br>{mapa_t[a['nome']][col_t]:.1f}°C" for a in malha["ambs"] if a["nome"] in mapa_t],
        textfont=dict(color="#ffffff", size=10.5),
        showlegend=False, hoverinfo="skip",
    ))

    fig.update_layout(
        title=dict(text=f"<b>🌡️ Mapa de Calor Térmico — {modo_ac} (T. Ext: {res_term['t_ext']:.1f}°C | {bio['hora']:.1f}h)</b>", x=0.5, y=0.98, yanchor="top", font=dict(color="#f8fafc", size=14)),
        plot_bgcolor="#0b1220", paper_bgcolor="#0f172a", font=dict(color="#f8fafc"),
        xaxis=dict(scaleanchor="y", scaleratio=1, gridcolor="#1e293b", title="X (m)"),
        yaxis=dict(gridcolor="#1e293b", title="Y (m)"),
        margin=dict(l=15, r=15, t=78, b=15),
        height=590,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, x=0, font=dict(size=10.5)),
    )
    return fig


def criar_figura_curva_diaria(perfil: dict, ambientes_sel: list[str] | None = None) -> tuple[go.Figure, go.Figure]:
    horas = [f"{h:02d}:00" for h in perfil["horas"]]
    fig_t = go.Figure()
    # Faixa de conforto térmico (22 a 26 °C — NBR 16401)
    fig_t.add_hrect(y0=22.0, y1=26.0, fillcolor="rgba(16, 185, 129, 0.16)", line_width=0, annotation_text="Faixa Conforto (22–26°C)", annotation_position="top left", annotation_font_color="#34d399")
    fig_t.add_trace(go.Scatter(x=horas, y=perfil["t_ext"], mode="lines+markers", line=dict(color="#94a3b8", width=2.2, dash="dash"), name="Temp. Externa (°C)"))

    nomes = ambientes_sel or list(perfil["por_amb"].keys())[:6]
    cores = ["#f97316", "#38bdf8", "#a855f7", "#ef4444", "#eab308", "#22c55e", "#ec4899", "#14b8a6"]
    for idx, nm in enumerate(nomes):
        if nm in perfil["por_amb"]:
            fig_t.add_trace(go.Scatter(x=horas, y=perfil["por_amb"][nm], mode="lines+markers", line=dict(color=cores[idx % len(cores)], width=2.4), name=nm))

    fig_t.update_layout(
        title=dict(text="<b>📈 Temperatura Operativa Passiva (Sem AC) ao Longo do Dia</b>", x=0.5, font=dict(color="#f8fafc")),
        plot_bgcolor="#0b1220", paper_bgcolor="#0f172a", font=dict(color="#f8fafc"),
        xaxis=dict(title="Hora Local", gridcolor="#1e293b"),
        yaxis=dict(title="Temperatura (°C)", gridcolor="#1e293b"),
        height=390, margin=dict(l=20, r=20, t=42, b=20),
        legend=dict(orientation="h", yanchor="bottom", y=1.01, x=0),
    )

    fig_r = go.Figure()
    cores_c = {"Norte": "#facc15", "Leste": "#38bdf8", "Sul": "#94a3b8", "Oeste": "#ef4444"}
    for card, vals in perfil["rad_fach"].items():
        fig_r.add_trace(go.Scatter(x=horas, y=vals, mode="lines+markers", line=dict(color=cores_c[card], width=2.6), name=f"Fachada {card}"))
    fig_r.update_layout(
        title=dict(text="<b>☀️ Irradiância Solar Incidente por Orientação de Fachada (W/m²)</b>", x=0.5, font=dict(color="#f8fafc")),
        plot_bgcolor="#0b1220", paper_bgcolor="#0f172a", font=dict(color="#f8fafc"),
        xaxis=dict(title="Hora Local", gridcolor="#1e293b"),
        yaxis=dict(title="Irradiância (W/m²)", gridcolor="#1e293b"),
        height=340, margin=dict(l=20, r=20, t=42, b=20),
        legend=dict(orientation="h", yanchor="bottom", y=1.01, x=0),
    )
    return fig_t, fig_r
