import io
import math
import re
import ezdxf
import plotly.graph_objects as go
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from motor_dxf import (
    calcular_analise_telhado,
    consultar_cota_telhado_no_ponto,
    dist_2d,
    normalizar_telhado_dict,
    normalizar_texto,
    preparar_superficies_telhados,
    recortar_segmento_vertical_por_telhados,
)

try:
    import motor_esquadrias as mesq
except Exception:
    mesq = None

try:
    import motor_moveis as mmov
except Exception:
    mmov = None

try:
    from motores import motor_gesso_iluminacao as mgl
except Exception:
    mgl = None

try:
    from motores import motor_infra_hvac as mhvac
except Exception:
    mhvac = None

try:
    from motores import motor_lajes as mlaj
except Exception:
    mlaj = None

try:
    from motores import motor_paginacao_revestimentos as mpag
except Exception:
    mpag = None

try:
    from motores import motor_hidraulica as mhidro
except Exception:
    mhidro = None

try:
    from motores import motor_humanizacao as mhum
except Exception:
    mhum = None

try:
    from motores import motor_elementos_especiais as mesp
except Exception:
    mesp = None


# ==============================================================================
# CONFIGURAÇÕES DE LAYERS, CORES E OPÇÕES DE SAÍDA (2D PLOTLY & DXF)
# ==============================================================================

LAYERS_PADRAO_SAIDA = {
    "paredes_corte": ("ARQ_PAREDES_CORTE", 7),
    "paredes_vista": ("ARQ_PAREDES_VISTA", 8),
    "esquadrias_corte": ("ARQ_ESQUADRIAS_CORTE", 4),
    "esquadrias_vista": ("ARQ_ESQUADRIAS_VISTA", 4),
    "vergas_corte": ("ARQ_VERGAS_CORTE", 8),
    "gesso_corte": ("ARQ_GESSO_CORTE", 6),
    "pilares_corte": ("ARQ_PILARES_CORTE", 7),
    "vigas_corte": ("ARQ_VIGAS_CORTE", 7),
    "lajes_corte": ("ARQ_LAJES_CORTE", 7),
    "telhado": ("ARQ_TELHADO", 14),
    "eletrica": ("ARQ_ELETRICA", 1),
    "cotas": ("ARQ_COTAS_VERTICAIS", 1),
    "hachura_alvenaria": ("ARQ_HACH_ALVENARIA", 252),
    "hachura_concreto": ("ARQ_HACH_CONCRETO", 251),
    "hachura_gesso": ("ARQ_HACH_GESSO", 141),
    "simbolos": ("ARQ_SIMBOLOS_VISTA", 3),
    "textos": ("ARQ_TEXTOS_VISTA", 2),
    "moveis": ("ARQ_MOVEIS_VISTA", 3),
    "moveis_internos": ("ARQ_MOVEIS_INTERNOS", 30),
    "humanizacao": ("ARQ_HUMANIZACAO_VISTA", 140),
    "bancadas": ("ARQ_BANCADAS_VISTA", 8),
    "objetos": ("ARQ_OBJETOS_VISTA", 9),
    "gesso_complexo": ("ARQ_GESSO_COMPLEXO", 140),
    "led_indireto": ("ARQ_LED_INDIRETO", 2),
    "iluminacao": ("ARQ_ILUMINACAO", 50),
    "hvac": ("ARQ_HVAC_VISTA", 4),
    "paginacao": ("ARQ_PAGINACAO_REVESTIMENTO", 9),
    "hidro_af": ("ARQ_HIDRO_AF", 5),
    "hidro_aq": ("ARQ_HIDRO_AQ", 1),
    "hidro_esg": ("ARQ_HIDRO_ESG", 32),
    "hidro_ap": ("ARQ_HIDRO_AP", 3),
    "hidro_perigo_furo": ("ARQ_HIDRO_PERIGO_FURO_10CM", 1),
    "hachura_perigo_furo": ("ARQ_HACH_PERIGO_FURO_10CM", 13),
}

CORES_PLOTLY_CAMADA = {
    "paredes_corte": "#ffffff",
    "paredes_vista": "#90a4ae",
    "esquadrias_corte": "#4fc3f7",
    "esquadrias_vista": "#29b6f6",
    "vergas_corte": "#b0bec5",
    "gesso_corte": "#ce93d8",
    "pilares_corte": "#ffffff",
    "vigas_corte": "#ffcc80",
    "lajes_corte": "#ffffff",
    "telhado": "#ef9a9a",
    "eletrica": "#ff5252",
    "cotas": "#ef5350",
    "simbolos": "#00e676",
    "textos": "#fff59d",
    "moveis": "#80cbc4",
    "moveis_internos": "#ffb74d",
    "humanizacao": "#c084fc",
    "bancadas": "#b0bec5",
    "objetos": "#a5d6a7",
    "gesso_complexo": "#81d4fa",
    "led_indireto": "#facc15",
    "iluminacao": "#fef08a",
    "hvac": "#22d3ee",
    "paginacao": "#38bdf8",
    "hidro_af": "#3b82f6",
    "hidro_aq": "#ef4444",
    "hidro_esg": "#d97706",
    "hidro_ap": "#14b8a6",
    "hidro_perigo_furo": "#f87171",
}

OPCOES_DXF_PADRAO = {
    "incluir_hachuras": True,
    "incluir_cotas": True,
    "cotar_eletrica": True,
    "cotar_hidraulica": True,
    "incluir_faixa_perigo_hidro": True,
    "raio_perigo_furo_m": 0.10,
    "ocultar_linhas_ocultas": True,
    "incluir_paginacao_revestimentos": False,
    "layers_ocultas_tracejadas": [],
    "padrao_alvenaria": "ANSI31",
    "escala_alvenaria": 0.25,
    "padrao_concreto": "AR-CONC",
    "escala_concreto": 0.02,
    "padrao_gesso": "SOLID",
    "escala_gesso": 0.10,
    "padrao_perigo_furo": "ANSI31",
    "escala_perigo_furo": 0.18,
    "modo_cota_dxf": "Cota Nativa AutoCAD (DIMENSION)",
}

OPCOES_LAYERS_OCULTAS_TRACEJADAS = {
    "paredes_vista": "Paredes atrás",
    "esquadrias_vista": "Portas / Janelas / Vidros atrás",
    "pilares": "Pilares atrás",
    "vigas": "Vigas atrás",
    "eletrica": "Caixas Elétricas atrás",
    "gesso": "Forros de Gesso / Sancas atrás",
    "telhado": "Telhados atrás",
    "moveis": "Móveis / Bancadas atrás",
    "moveis_internos": "Modulação Interna de Móveis (portas fechadas)",
    "humanizacao": "Blocos de Humanização atrás (Camas, Sofás, Mesas, Plantas)",
    "objetos": "Iluminação / AC / Objetos atrás",
    "hidraulica": "Tubulações / Faixa ±10cm Hidráulica atrás",
}


# ==============================================================================
# UTILITÁRIOS DE GEOMETRIA, OCLUSÃO E TRACEJADO SELETIVO
# ==============================================================================

def _chave_ordenacao_id(codigo: str) -> tuple[str, int, str]:
    m = re.match(r"^([A-Za-z]+)(\d+)$", str(codigo or "").strip())
    if m:
        return (m.group(1).upper(), int(m.group(2)), str(codigo))
    return (str(codigo).upper(), 999999, str(codigo))


def _extrair_poligonos_sh(geom):
    if geom is None or geom.is_empty:
        return
    if geom.geom_type == "Polygon":
        yield geom
    elif geom.geom_type in ("MultiPolygon", "GeometryCollection"):
        for g in geom.geoms:
            yield from _extrair_poligonos_sh(g)


def _extrair_linhas_sh(geom):
    if geom is None or geom.is_empty:
        return
    if geom.geom_type == "LineString":
        yield geom
    elif geom.geom_type in ("MultiLineString", "GeometryCollection"):
        for g in geom.geoms:
            yield from _extrair_linhas_sh(g)


def _poligonos_para_segmentos(geom, camada: str) -> list[dict]:
    segs = []
    for poly in _extrair_poligonos_sh(geom):
        if poly.area < 0.002:
            continue
        ext = list(poly.exterior.coords)
        if len(ext) >= 4:
            segs.append({"camada": camada, "pts": ext})
        for interior in poly.interiors:
            ci = list(interior.coords)
            if len(ci) >= 4:
                segs.append({"camada": camada, "pts": ci})
    return segs


def _retangulo_linhas(u0: float, z0: float, u1: float, z1: float, camada: str) -> list[dict]:
    if abs(u1 - u0) < 1e-4 or abs(z1 - z0) < 1e-4:
        return []
    ua, ub = min(u0, u1), max(u0, u1)
    za, zb = min(z0, z1), max(z0, z1)
    return [{"camada": camada, "pts": [(ua, za), (ub, za), (ub, zb), (ua, zb), (ua, za)]}]


def _retangulo_hachura(u0: float, z0: float, u1: float, z1: float, mat: str) -> dict | None:
    ua, ub = min(u0, u1), max(u0, u1)
    za, zb = min(z0, z1), max(z0, z1)
    if (ub - ua) < 0.004 or (zb - za) < 0.004:
        return None
    return {"material": mat, "pts": [(ua, za), (ub, za), (ub, zb), (ua, zb), (ua, za)]}


def _trapezio_linhas_e_hachura(
    ua: float, ub: float, z_bot: float, z_top_a: float, z_top_b: float, camada: str, mat: str
) -> tuple[list[dict], dict | None]:
    if (ub - ua) < 0.004 or max(z_top_a, z_top_b) <= z_bot + 0.004:
        return [], None
    za = max(z_bot + 0.002, float(z_top_a))
    zb = max(z_bot + 0.002, float(z_top_b))
    pts = [(ua, z_bot), (ub, z_bot), (ub, zb), (ua, za), (ua, z_bot)]
    return [{"camada": camada, "pts": pts}], {"material": mat, "pts": pts}


def _subtrair_intervalos_z(z0: float, z1: float, recortes: list[tuple[float, float]]) -> list[tuple[float, float]]:
    if z1 <= z0 + 1e-4:
        return []
    atual = [(z0, z1)]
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


def _recortar_segmento_profundidade(u1, v1, u2, v2, v_min: float, v_max: float):
    if (v1 < v_min and v2 < v_min) or (v1 > v_max and v2 > v_max):
        return None
    t0, t1 = 0.0, 1.0
    dv = v2 - v1
    if abs(dv) > 1e-8:
        for lim, eh_min in ((v_min, True), (v_max, False)):
            t_c = (lim - v1) / dv
            if eh_min:
                if dv > 0:
                    t0 = max(t0, t_c)
                else:
                    t1 = min(t1, t_c)
            else:
                if dv > 0:
                    t1 = min(t1, t_c)
                else:
                    t0 = max(t0, t_c)
        if t1 < t0:
            return None
    ru1, rv1 = u1 + t0 * (u2 - u1), v1 + t0 * (v2 - v1)
    ru2, rv2 = u1 + t1 * (u2 - u1), v1 + t1 * (v2 - v1)
    return ru1, rv1, ru2, rv2


def _recortar_segmento_profundidade_com_z(u1, v1, z1, u2, v2, z2, v_min: float, v_max: float):
    if (v1 < v_min and v2 < v_min) or (v1 > v_max and v2 > v_max):
        return None
    t0, t1 = 0.0, 1.0
    dv = v2 - v1
    if abs(dv) > 1e-8:
        for lim, eh_min in ((v_min, True), (v_max, False)):
            t_c = (lim - v1) / dv
            if eh_min:
                if dv > 0:
                    t0 = max(t0, t_c)
                else:
                    t1 = min(t1, t_c)
            else:
                if dv > 0:
                    t1 = min(t1, t_c)
                else:
                    t0 = max(t0, t_c)
        if t1 < t0:
            return None
    return (
        u1 + t0 * (u2 - u1),
        v1 + t0 * (v2 - v1),
        z1 + t0 * (z2 - z1),
        u1 + t1 * (u2 - u1),
        v1 + t1 * (v2 - v1),
        z1 + t1 * (z2 - z1),
    )


def _emitir_poligono_com_oclusao(
    geom,
    occ_ativo,
    camada_vis: str,
    chave_oculta: str,
    camadas_tracejadas: set[str],
    segmentos: list[dict],
    ocultar_ocultas: bool = True,
):
    """Emite a parte visível (linha sólida) e, se a layer estiver marcada, a parte oculta (tracejada)."""
    if geom is None or geom.is_empty:
        return geom
    if not ocultar_ocultas or occ_ativo is None or occ_ativo.is_empty:
        segmentos.extend(_poligonos_para_segmentos(geom, camada_vis))
        return geom

    vis = geom.difference(occ_ativo)
    if not vis.is_empty:
        segmentos.extend(_poligonos_para_segmentos(vis, camada_vis))

    if chave_oculta in camadas_tracejadas:
        hid = geom.intersection(occ_ativo)
        if not hid.is_empty:
            for seg in _poligonos_para_segmentos(hid, camada_vis):
                seg["tracejado"] = True
                segmentos.append(seg)
    return vis


def _emitir_segmentos_com_oclusao(
    segs_list: list[dict],
    occ_ativo,
    chave_oculta: str,
    camadas_tracejadas: set[str],
    segmentos: list[dict],
    ocultar_ocultas: bool = True,
    forcar_tracejado: bool = False,
):
    """Recorta segmentos contra o oclusor: sólido no visível e tracejado apenas nas layers escolhidas."""
    if not ocultar_ocultas or occ_ativo is None or occ_ativo.is_empty:
        for seg in segs_list:
            item_s = dict(seg)
            if forcar_tracejado:
                item_s["tracejado"] = True
            segmentos.append(item_s)
        return

    try:
        occ_clip = occ_ativo.buffer(0.004)
    except Exception:
        occ_clip = occ_ativo

    mostrar_oculto = chave_oculta in camadas_tracejadas
    for seg in segs_list:
        pts = seg.get("pts", [])
        if len(pts) < 2:
            continue
        cam = seg["camada"]
        try:
            ls_orig = LineString(pts)
            vis = ls_orig.difference(occ_clip)
            for ls in _extrair_linhas_sh(vis):
                if ls.length >= 0.015:
                    item_s = {"camada": cam, "pts": list(ls.coords)}
                    if forcar_tracejado or seg.get("tracejado"):
                        item_s["tracejado"] = True
                    segmentos.append(item_s)
            if mostrar_oculto:
                hid = ls_orig.intersection(occ_clip)
                for ls in _extrair_linhas_sh(hid):
                    if ls.length >= 0.015:
                        segmentos.append({"camada": cam, "pts": list(ls.coords), "tracejado": True})
        except Exception:
            segmentos.append(dict(seg))


def _label_colide(
    u_novo: float,
    z_novo: float,
    texto_novo: str,
    labels_usados: list[tuple[float, float, float]],
    h_txt: float = 0.09,
) -> bool:
    meia_w = max(0.35, 0.5 * len(texto_novo) * h_txt * 0.62)
    for uc, zc, mw_ex in labels_usados:
        if abs(z_novo - zc) < (h_txt * 1.55) and abs(u_novo - uc) < (meia_w + mw_ex):
            return True
    return False


# ==============================================================================
# DESENHO DETALHADO 2D DE ESQUADRIAS, ELÉTRICA E TELHADOS
# ==============================================================================

def _desenhar_esquadria_vista_segs(
    e_min: float,
    e_max: float,
    z_ref: float,
    z_inf: float,
    z_sup: float,
    eh_porta: bool,
    sol: float,
    esq: dict | None = None,
    eh_fachada: bool = False,
) -> list[dict]:
    """Gera segmentos 2D da elevação da porta/janela (incluindo alizar interno ou externo + meia-esquadria 45°)."""
    segs = []
    if eh_porta and sol > 0.002 and z_inf > z_ref + 0.001:
        segs.extend(_retangulo_linhas(e_min, z_ref, e_max, z_inf, "esquadrias_vista"))

    # Alizar (Guarnição) visível nesta face: externo em fachadas, interno em vistas internas/cortes
    if esq is not None:
        al_pad = 0.07 if eh_porta else 0.05
        al_w = max(0.0, float(esq.get("alizar_ext_larg", al_pad) if eh_fachada else esq.get("alizar_int_larg", al_pad)))
        if al_w > 0.002:
            if eh_porta:
                segs.append({
                    "camada": "esquadrias_vista",
                    "pts": [(e_min - al_w, z_inf), (e_min - al_w, z_sup + al_w), (e_max + al_w, z_sup + al_w), (e_max + al_w, z_inf)],
                })
                segs.append({"camada": "esquadrias_vista", "pts": [(e_min, z_sup), (e_min - al_w, z_sup + al_w)]})
                segs.append({"camada": "esquadrias_vista", "pts": [(e_max, z_sup), (e_max + al_w, z_sup + al_w)]})
            else:
                segs.extend(_retangulo_linhas(e_min - al_w, z_inf - al_w, e_max + al_w, z_sup + al_w, "esquadrias_vista"))
                segs.append({"camada": "esquadrias_vista", "pts": [(e_min, z_sup), (e_min - al_w, z_sup + al_w)]})
                segs.append({"camada": "esquadrias_vista", "pts": [(e_max, z_sup), (e_max + al_w, z_sup + al_w)]})
                segs.append({"camada": "esquadrias_vista", "pts": [(e_min, z_inf), (e_min - al_w, z_inf - al_w)]})
                segs.append({"camada": "esquadrias_vista", "pts": [(e_max, z_inf), (e_max + al_w, z_inf - al_w)]})

    if mesq is not None and esq is not None:
        for fn_name in ("gerar_segmentos_esquadria_vista", "desenhar_esquadria_vista_segs", "gerar_segmentos_elevacao_esquadria"):
            fn = getattr(mesq, fn_name, None)
            if callable(fn):
                try:
                    res = fn(e_min, e_max, z_inf, z_sup, esq)
                    if res:
                        segs.extend(res)
                        return segs
                except TypeError:
                    try:
                        res = fn(esq, e_min, z_inf, e_max - e_min, z_sup - z_inf)
                        if res:
                            segs.extend(res)
                            return segs
                    except Exception:
                        pass
                except Exception:
                    pass

    # Fallback vetorial técnico limpo (marco + folhas + sentido de abertura + bandeira)
    w = e_max - e_min
    h = z_sup - z_inf
    if w < 0.08 or h < 0.08:
        return segs

    segs.extend(_retangulo_linhas(e_min, z_inf, e_max, z_sup, "esquadrias_vista"))
    m = min(0.04, w * 0.08, h * 0.08)
    ua, ub = e_min + m, e_max - m
    za, zb = z_inf + m, z_sup - m

    # Bandeira fixa superior (se marcada)
    if esq and bool(esq.get("bandeira_fixa", False)):
        hb = min(h * 0.45, max(0.15, float(esq.get("altura_bandeira", 0.35))))
        z_band = z_sup - hb
        if z_band > za + 0.15:
            segs.append({"camada": "esquadrias_vista", "pts": [(ua, z_band), (ub, z_band)]})
            zb = z_band - 0.015

    segs.extend(_retangulo_linhas(ua, za, ub, zb, "esquadrias_vista"))
    tip = normalizar_texto((esq or {}).get("tipologia", ""))
    um = 0.5 * (ua + ub)
    zm = 0.5 * (za + zb)

    if eh_porta:
        if "CORRER" in tip:
            segs.append({"camada": "esquadrias_vista", "pts": [(um, za), (um, zb)]})
            segs.append({"camada": "esquadrias_vista", "pts": [(ua + 0.12, zm), (um - 0.12, zm)]})
            segs.append({"camada": "esquadrias_vista", "pts": [(um + 0.12, zm), (ub - 0.12, zm)]})
        elif "2 FOLHAS" in tip:
            segs.append({"camada": "esquadrias_vista", "pts": [(um, za), (um, zb)]})
            segs.append({"camada": "esquadrias_vista", "pts": [(ua, za), (um, zm), (ua, zb)], "tracejado": True})
            segs.append({"camada": "esquadrias_vista", "pts": [(ub, za), (um, zm), (ub, zb)], "tracejado": True})
        else:
            esq_dob = normalizar_texto((esq or {}).get("sentido_abertura", "DIREITA")) != "ESQUERDA"
            xd, xf = (ua, ub) if esq_dob else (ub, ua)
            segs.append({"camada": "esquadrias_vista", "pts": [(xd, za), (xf, zm), (xd, zb)], "tracejado": True})
            xp = (ub - 0.07) if esq_dob else (ua + 0.07)
            segs.append({"camada": "esquadrias_vista", "pts": [(xp, za + 0.98), (xp, za + 1.08)]})
    else:
        if "BASCUL" in tip or "MAXIM" in tip:
            segs.append({"camada": "esquadrias_vista", "pts": [(ua, za), (um, zb), (ub, za)], "tracejado": True})
        elif "FIX" in tip:
            segs.append({"camada": "esquadrias_vista", "pts": [(um - 0.08, zm - 0.08), (um + 0.08, zm + 0.08)]})
            segs.append({"camada": "esquadrias_vista", "pts": [(um - 0.04, zm - 0.10), (um + 0.10, zm + 0.04)]})
        else:
            n_folhas = 4 if "4 FOLHAS" in tip else (3 if "3 FOLHAS" in tip else 2)
            wf = (ub - ua) / float(n_folhas)
            for k in range(1, n_folhas):
                uk = ua + k * wf
                segs.append({"camada": "esquadrias_vista", "pts": [(uk, za), (uk, zb)]})
            for k in range(n_folhas):
                cxk = ua + (k + 0.5) * wf
                segs.append({"camada": "esquadrias_vista", "pts": [(cxk - 0.07, zm - 0.07), (cxk + 0.07, zm + 0.07)]})
                segs.append({"camada": "esquadrias_vista", "pts": [(cxk - 0.03, zm - 0.09), (cxk + 0.09, zm + 0.03)]})
    return segs


def _desenhar_caixa_eletrica_2d(ue: float, zc: float, caixa: str, funcao: str, altura_m: float):
    eh_4x4 = str(caixa) == "4x4"
    larg = 0.12 if eh_4x4 else 0.075
    alt = 0.12
    hw, hh = larg / 2.0, alt / 2.0
    segs = _retangulo_linhas(ue - hw, zc - hh, ue + hw, zc + hh, "eletrica")
    # Espelho interno
    segs.extend(_retangulo_linhas(ue - hw * 0.72, zc - hh * 0.72, ue + hw * 0.72, zc + hh * 0.72, "eletrica"))
    fu = normalizar_texto(funcao)
    if "CEGA" not in fu:
        if eh_4x4:
            segs.append({"camada": "eletrica", "pts": [(ue, zc - hh * 0.65), (ue, zc + hh * 0.65)]})
        if "TRIPL" in fu or "3 " in fu or "4 " in fu or "5 " in fu or "6 " in fu or ("1 INTERRUPT" in fu and "2 TOMAD" in fu):
            segs.append({"camada": "eletrica", "pts": [(ue - hw * 0.45, zc - 0.018), (ue + hw * 0.45, zc - 0.018)]})
            segs.append({"camada": "eletrica", "pts": [(ue - hw * 0.45, zc + 0.018), (ue + hw * 0.45, zc + 0.018)]})
        elif "DUPL" in fu or "2 TOMAD" in fu or ("INTERRUPT" in fu and "TOMAD" in fu):
            segs.append({"camada": "eletrica", "pts": [(ue - hw * 0.45, zc), (ue + hw * 0.45, zc)]})
    txts = [
        {
            "camada": "textos",
            "u": ue,
            "z": zc + hh + 0.04,
            "texto": f"{caixa} h={altura_m:.2f}",
            "h": 0.055,
        }
    ]
    return segs, txts


def calcular_metricas_telhado(tel: dict, z_topo_laje: float) -> dict:
    t = normalizar_telhado_dict(dict(tel), z_topo_laje=z_topo_laje)
    an = calcular_analise_telhado(t, z_topo_laje=z_topo_laje)
    return {
        "tel": t,
        "num_aguas_norm": t.get("num_aguas", "2 Águas"),
        "analise": an,
    }


def _coletar_telhados_ativos(dados: dict, cfg_global: dict, telhado_info) -> list[dict]:
    ativos = [t for t in dados.get("telhados", []) if t.get("ativo", True) and t.get("num_aguas") != "Sem Telhado"]
    if ativos:
        return ativos
    tcfg = cfg_global.get("telhado", {})
    tg = str(tcfg.get("tipo_geometria", "Sem Telhado"))
    if tg != "Sem Telhado" and dados.get("bounds_gerais"):
        bx0, by0, bx1, by1 = dados["bounds_gerais"]
        z_topo = float(cfg_global.get("nivel_laje_sup", 2.90)) + float(cfg_global.get("espessura_laje_sup", 0.12))
        num_a = "1 Água" if "1" in tg else ("4 Águas" if "4" in tg else "2 Águas")
        dir_q = tcfg.get("direcao_queda", "Leste / Oeste (Cumeeira Y)" if "Y" in tg else "Norte / Sul (Cumeeira X)")
        return [
            {
                "id": "TEL_GLOBAL",
                "nome": "Telhado Geral",
                "ativo": True,
                "poligono": [(bx0, by0), (bx1, by0), (bx1, by1), (bx0, by1), (bx0, by0)],
                "bounds": [bx0, by0, bx1, by1],
                "tipo_telha": tcfg.get("tipo_telha", "Telha Colonial"),
                "num_aguas": num_a,
                "direcao_queda": dir_q,
                "modo_altura": tcfg.get("modo_altura", "Por Inclinação (%)"),
                "inclinacao_pct": float(tcfg.get("inclinacao_pct", 30.0)),
                "altura_cumeeira": float(tcfg.get("altura_cumeeira", 1.20)),
                "beiral": float(tcfg.get("beiral", 0.0)),
                "z_base": z_topo,
            }
        ]
    return []


def _desenhar_telhado_em_vista_2d(
    tel: dict,
    z_topo_laje: float,
    proj_fn,
    tx: float,
    ty: float,
    nx: float,
    ny: float,
    L_plano: float,
    profundidade: float,
    modo_corte: bool = False,
):
    met = calcular_metricas_telhado(tel, z_topo_laje)
    if met["num_aguas_norm"] == "Sem Telhado" or not met["analise"]["aguas"]:
        return [], z_topo_laje, z_topo_laje

    t = met["tel"]
    an = met["analise"]
    bx0, by0, bx1, by1 = an["bounds_ef"]
    z_base = float(an["z_base"])
    z_cum = float(an["z_cumeeira"])
    rx, ry = float(an["rx"]), float(an["ry"])

    uvs = [proj_fn(px, py) for px, py in [(bx0, by0), (bx1, by0), (bx1, by1), (bx0, by1)]]
    us, vs = [p[0] for p in uvs], [p[1] for p in uvs]
    if max(vs) < -0.10 or min(vs) > profundidade:
        return [], z_base, z_cum

    ua, ub = max(0.0, min(us)), min(L_plano, max(us))
    if ub - ua < 0.08:
        return [], z_base, z_cum

    u_cum, _ = proj_fn(rx, ry)
    u_cum = max(ua, min(ub, u_cum))

    modo_pontas = t.get("modo_altura") == "Por Cumeeira e Pontas (Z)"
    zp_n = float(t.get("z_ponta_norte", z_base)) if modo_pontas else z_base
    zp_s = float(t.get("z_ponta_sul", z_base)) if modo_pontas else z_base
    zp_l = float(t.get("z_ponta_leste", z_base)) if modo_pontas else z_base
    zp_o = float(t.get("z_ponta_oeste", z_base)) if modo_pontas else z_base

    # Determina as pontas esquerda/direita na direção da linha do plano (tx, ty)
    olhando_eixo_x = abs(tx) >= abs(ty)
    if olhando_eixo_x:
        z_esq = zp_o if tx > 0 else zp_l
        z_dir = zp_l if tx > 0 else zp_o
    else:
        z_esq = zp_s if ty > 0 else zp_n
        z_dir = zp_n if ty > 0 else zp_s

    num_ag = t["num_aguas"]
    dir_u = normalizar_texto(t.get("direcao_queda", "Norte / Sul (Cumeeira X)"))
    segs = []
    esp_t = 0.08

    if num_ag == "1 Água":
        # Verifica se a queda corre ao longo da tela (u) ou de frente para a tela (v)
        queda_em_x = ("LESTE" in dir_u) or ("OESTE" in dir_u)
        perfil_inclinado = (queda_em_x and olhando_eixo_x) or ((not queda_em_x) and (not olhando_eixo_x))
        if perfil_inclinado:
            cai_dir = (
                ("LESTE" in dir_u and tx > 0)
                or ("OESTE" in dir_u and tx < 0)
                or ("NORTE" in dir_u and ty > 0)
                or ("SUL" in dir_u and ty < 0)
            )
            za_p, zb_p = (z_cum, z_dir) if cai_dir else (z_esq, z_cum)
            segs.append({"camada": "telhado", "pts": [(ua, za_p), (ub, zb_p), (ub, zb_p + esp_t), (ua, za_p + esp_t), (ua, za_p)]})
        else:
            z_b_vis = min(z_esq, z_dir)
            segs.extend(_retangulo_linhas(ua, z_b_vis, ub, z_cum + esp_t, "telhado"))
            # Linhas horizontais de telha em vista
            n_lin = max(2, min(8, int((z_cum - z_b_vis) / 0.28)))
            for k in range(1, n_lin):
                zk = z_b_vis + k * ((z_cum - z_b_vis) / n_lin)
                segs.append({"camada": "telhado", "pts": [(ua, zk), (ub, zk)]})

    elif num_ag == "2 Águas":
        cumeeira_em_y = ("LESTE" in dir_u) or ("OESTE" in dir_u) or ("CUMEEIRA Y" in dir_u)
        perfil_tri = (cumeeira_em_y and olhando_eixo_x) or ((not cumeeira_em_y) and (not olhando_eixo_x))
        if perfil_tri:
            segs.append({"camada": "telhado", "pts": [(ua, z_esq), (u_cum, z_cum), (ub, z_dir)]})
            segs.append({"camada": "telhado", "pts": [(ua, z_esq + esp_t), (u_cum, z_cum + esp_t), (ub, z_dir + esp_t)]})
            segs.append({"camada": "telhado", "pts": [(ua, z_esq), (ua, z_esq + esp_t)]})
            segs.append({"camada": "telhado", "pts": [(ub, z_dir), (ub, z_dir + esp_t)]})
            if modo_corte:
                segs.append({"camada": "telhado", "pts": [(ua, min(z_esq, z_dir)), (ub, min(z_esq, z_dir))]})
        else:
            z_b_vis = min(z_esq, z_dir)
            segs.extend(_retangulo_linhas(ua, z_b_vis, ub, z_cum + esp_t, "telhado"))
            n_lin = max(2, min(8, int((z_cum - z_b_vis) / 0.28)))
            for k in range(1, n_lin):
                zk = z_b_vis + k * ((z_cum - z_b_vis) / n_lin)
                segs.append({"camada": "telhado", "pts": [(ua, zk), (ub, zk)]})
    else:  # 4 Águas
        comp_c = float(t.get("comp_cumeeira", 0.0))
        half_c = min(0.40 * (ub - ua), 0.5 * comp_c)
        uc1, uc2 = max(ua + 0.05, u_cum - half_c), min(ub - 0.05, u_cum + half_c)
        segs.append({"camada": "telhado", "pts": [(ua, z_esq), (uc1, z_cum), (uc2, z_cum), (ub, z_dir), (ua, z_esq)]})
        segs.append({"camada": "telhado", "pts": [(ua, z_esq + esp_t), (uc1, z_cum + esp_t), (uc2, z_cum + esp_t), (ub, z_dir + esp_t)]})

    return segs, min(z_base, z_esq, z_dir), z_cum + esp_t


# ==============================================================================
# MOTOR PRINCIPAL: CORTES, VISTAS INTERNAS E FACHADAS COM OCLUSÃO ORTOGONAL
# ==============================================================================


# ==============================================================================
# HIDRÁULICA EM VISTAS 2D: TUBULAÇÕES, FAIXA DE PERIGO DE FURO (±10 CM) E COTAS
# ==============================================================================

def _extrair_trechos_hidro_2d_do_plano(
    dados: dict,
    cfg_global: dict,
    itens_hidro_raw: list[dict],
    proj_fn,
    L_plano: float,
    profundidade: float,
    z_piso_base: float,
    z_laje_sup: float,
    amb_por_nome: dict,
    eh_vista_interna: bool = False,
    eh_fachada: bool = False,
    amb_alvo: str | None = None,
) -> tuple[list[dict], list[dict], list[dict]]:
    """
    Coleta todas as tubulações hidráulicas projetadas no plano da vista (AF, AQ, ESG, AP)
    e todos os pontos/conexões hidráulicas visíveis no alcance da vista.
    Retorna `(itens_tubos_extra, segmentos_eixo_para_faixa, conexoes_hidro_vista)`.
    """
    itens_tubos_extra: list[dict] = []
    eixos_tubos: list[dict] = []  # {"v": float, "p1": (u1,z1), "p2": (u2,z2), "camada": str}
    conexoes: list[dict] = []     # {"v": float, "u": float, "z": float, "z_ref": float, "id": str, "peca": str, "conexao": str, "sistemas_txt": str, "camada": str}

    if eh_fachada:
        return itens_tubos_extra, eixos_tubos, conexoes

    # 1) Aproveita quaisquer segmentos de tubulação já projetados por `mhidro.projetar_hidro_para_vista_2d`
    for it in itens_hidro_raw or []:
        if not isinstance(it, dict):
            continue
        if it.get("kind") == "linha_movel":
            seg = it.get("seg") or {}
            cam = str(seg.get("camada") or "")
            pts = seg.get("pts") or []
            if cam.startswith("hidro_") and len(pts) >= 2:
                v_it = float(it.get("v", 0.05))
                for k in range(len(pts) - 1):
                    pa, pb = (float(pts[k][0]), float(pts[k][1])), (float(pts[k + 1][0]), float(pts[k + 1][1]))
                    if math.hypot(pb[0] - pa[0], pb[1] - pa[1]) >= 0.03:
                        eixos_tubos.append({"v": v_it, "p1": pa, "p2": pb, "camada": cam})

    # 2) Se `mhidro.gerar_malhas_3d_hidraulica` existir e `itens_hidro_raw` ainda não trouxe rotas 3D,
    #    projeta diretamente os trechos 3D de `tubulacoes_3d` (AF, AQ, ESG, AP) na vista!
    if not eixos_tubos and mhidro is not None and hasattr(mhidro, "gerar_malhas_3d_hidraulica"):
        try:
            h3 = mhidro.gerar_malhas_3d_hidraulica(dados, cfg_global) or {}
            t3 = h3.get("tubulacoes_3d") or {}
            mapa_sis = (("af", "hidro_af", "AF", 25), ("aq", "hidro_aq", "AQ", 22), ("esg", "hidro_esg", "ESG", 50), ("ap", "hidro_ap", "AP", 75))
            for ch_s, cam_s, tag_s, dn_pad in mapa_sis:
                for rota in t3.get(ch_s) or []:
                    pts_r = rota.get("pts") or []
                    dn_r = int(rota.get("dn_mm") or rota.get("dn") or dn_pad)
                    for k in range(len(pts_r) - 1):
                        p1, p2 = pts_r[k], pts_r[k + 1]
                        u1, v1 = proj_fn(float(p1[0]), float(p1[1]))
                        u2, v2 = proj_fn(float(p2[0]), float(p2[1]))
                        rec = _recortar_segmento_profundidade_com_z(u1, v1, float(p1[2]), u2, v2, float(p2[2]), -0.02, profundidade)
                        if rec is None:
                            continue
                        ru1, rv1, rz1, ru2, rv2, rz2 = rec
                        if max(ru1, ru2) < -0.05 or min(ru1, ru2) > L_plano + 0.05:
                            continue
                        # Recorta no intervalo u ∈ [0, L_plano]
                        ua1 = max(0.0, min(L_plano, ru1))
                        ua2 = max(0.0, min(L_plano, ru2))
                        if math.hypot(ua2 - ua1, rz2 - rz1) < 0.03:
                            continue
                        v_eff = max(0.004, min(rv1, rv2) - 0.01)
                        eixos_tubos.append({"v": v_eff, "p1": (ua1, rz1), "p2": (ua2, rz2), "camada": cam_s, "tag": f"{tag_s} Ø{dn_r}"})
                        itens_tubos_extra.append({
                            "kind": "linha_movel",
                            "v": v_eff,
                            "chave_oculta": "hidraulica",
                            "seg": {"camada": cam_s, "pts": [(ua1, rz1), (ua2, rz2)]},
                        })
        except Exception:
            pass

    # 3) Coleta pontos hidráulicos (e nós de coluna/registro) dentro do alcance da vista para conexões + cotas
    #    E, caso não haja nenhum segmento de tubulação vindo do motor 3D, gera prumadas verticais construtivas!
    precisa_prumada_fallback = len(eixos_tubos) == 0

    for hp in dados.get("hidro_pontos") or []:
        if not isinstance(hp, dict) or not hp.get("ativo", True):
            continue
        amb_hp = str(hp.get("ambiente") or "").strip()
        if eh_vista_interna and amb_alvo and amb_hp and normalizar_texto(amb_hp) != normalizar_texto(amb_alvo):
            continue
        uh, vh = proj_fn(float(hp.get("cx", 0.0)), float(hp.get("cy", 0.0)))
        if not (-0.02 <= uh <= L_plano + 0.02 and -0.04 <= vh <= profundidade):
            continue

        uh_c = max(0.0, min(L_plano, uh))
        amb_obj = amb_por_nome.get(amb_hp) or (amb_por_nome.get(amb_alvo) if amb_alvo else {}) or {}
        z_ref = float(amb_obj.get("nivel_piso", z_piso_base))
        alt_h = float(hp.get("altura_m", 0.60))
        zh = z_ref + alt_h
        z_forro = z_ref + float(amb_obj.get("altura_gesso", 2.65)) if amb_obj.get("tem_gesso", True) else z_laje_sup
        v_eff = max(0.003, vh - 0.02)

        usa_af = bool(hp.get("usa_af", True))
        usa_aq = bool(hp.get("usa_aq", False))
        usa_esg = bool(hp.get("usa_esg", True))
        usa_ap = bool(hp.get("usa_ap", False))

        sis_list = []
        if usa_af:
            sis_list.append(f"AF Ø{int(hp.get('dn_af_manual_mm') or 25)}")
        if usa_aq:
            sis_list.append(f"AQ Ø{int(hp.get('dn_aq_manual_mm') or 22)}")
        if usa_esg:
            sis_list.append(f"ESG Ø{int(hp.get('dn_esg_manual_mm') or 50)}")
        if usa_ap:
            sis_list.append("AP Ø75")

        cam_p = "hidro_aq" if usa_aq else ("hidro_af" if usa_af else ("hidro_esg" if usa_esg else "hidro_ap"))
        con_txt = str(
            (hp.get("tipo_conexao_af") if usa_af else "")
            or (hp.get("tipo_conexao_aq") if usa_aq else "")
            or (hp.get("tipo_conexao_esg") if usa_esg else "")
            or "Joelho 90°"
        ).strip()

        conexoes.append({
            "v": v_eff,
            "u": uh_c,
            "z": zh,
            "z_ref": z_ref,
            "altura_m": alt_h,
            "id": str(hp.get("id") or "HP"),
            "peca": str(hp.get("peca") or "Ponto Hidro").strip(),
            "conexao": con_txt,
            "sistemas_txt": "/".join(sis_list),
            "camada": cam_p,
        })

        if precisa_prumada_fallback:
            z_topo_prum = min(z_laje_sup, max(z_forro, zh + 0.35))
            if usa_af and z_topo_prum > zh + 0.05:
                eixos_tubos.append({"v": v_eff, "p1": (uh_c, z_topo_prum), "p2": (uh_c, zh), "camada": "hidro_af"})
                itens_tubos_extra.append({"kind": "linha_movel", "v": v_eff, "chave_oculta": "hidraulica", "seg": {"camada": "hidro_af", "pts": [(uh_c, z_topo_prum), (uh_c, zh)]}})
            if usa_aq and z_topo_prum > zh + 0.05:
                uaq = min(L_plano, uh_c + 0.07)
                eixos_tubos.append({"v": v_eff, "p1": (uaq, z_topo_prum), "p2": (uaq, zh), "camada": "hidro_aq"})
                itens_tubos_extra.append({"kind": "linha_movel", "v": v_eff, "chave_oculta": "hidraulica", "seg": {"camada": "hidro_aq", "pts": [(uaq, z_topo_prum), (uaq, zh)]}})
            if usa_esg and zh > z_ref + 0.03:
                eixos_tubos.append({"v": v_eff, "p1": (uh_c, zh), "p2": (uh_c, z_ref), "camada": "hidro_esg"})
                itens_tubos_extra.append({"kind": "linha_movel", "v": v_eff, "chave_oculta": "hidraulica", "seg": {"camada": "hidro_esg", "pts": [(uh_c, zh), (uh_c, z_ref)]}})

    # Nós hidráulicos relevantes (registros / colunas / joelhos) visíveis na vista
    for hn in dados.get("hidro_nos") or []:
        if not isinstance(hn, dict) or not hn.get("ativo", True):
            continue
        amb_hn = str(hn.get("ambiente") or "").strip()
        if eh_vista_interna and amb_alvo and amb_hn and normalizar_texto(amb_hn) != normalizar_texto(amb_alvo):
            continue
        un, vn = proj_fn(float(hn.get("cx", 0.0)), float(hn.get("cy", 0.0)))
        if not (0.0 <= un <= L_plano and -0.04 <= vn <= profundidade):
            continue
        amb_obj = amb_por_nome.get(amb_hn) or (amb_por_nome.get(amb_alvo) if amb_alvo else {}) or {}
        z_ref = float(amb_obj.get("nivel_piso", z_piso_base))
        zn = float(hn.get("z_inst", z_ref + 1.10))
        if zn < z_ref - 0.15 or zn > z_laje_sup + 0.20:
            continue
        sis_n = str(hn.get("sistema") or "AF").upper()
        cam_n = "hidro_aq" if sis_n == "AQ" else ("hidro_esg" if sis_n == "ESG" else ("hidro_ap" if sis_n == "AP" else "hidro_af"))
        dn_n = int(hn.get("dn_manual_mm") or (25 if sis_n in ("AF", "AQ") else 50))
        conexoes.append({
            "v": max(0.003, vn - 0.02),
            "u": un,
            "z": zn,
            "z_ref": z_ref,
            "altura_m": max(0.0, zn - z_ref),
            "id": str(hn.get("id") or "HN"),
            "peca": str(hn.get("nome") or hn.get("tipo") or "Nó Hidro").strip(),
            "conexao": str(hn.get("tipo_conexao") or "Tê / Joelho").strip(),
            "sistemas_txt": f"{sis_n} Ø{dn_n}",
            "camada": cam_n,
            "eh_no": True,
        })

    return itens_tubos_extra, eixos_tubos, conexoes


def gerar_vista_ou_corte(
    dados: dict,
    cfg_global: dict,
    telhado_info,
    plano: dict,
    opcoes_dxf: dict | None = None,
) -> dict:
    opc = {**OPCOES_DXF_PADRAO, **(opcoes_dxf or cfg_global.get("opcoes_dxf", {}))}
    incluir_hachuras = bool(opc.get("incluir_hachuras", True))
    incluir_cotas = bool(opc.get("incluir_cotas", True))
    cotar_eletrica = bool(opc.get("cotar_eletrica", True))
    cotar_hidraulica = bool(opc.get("cotar_hidraulica", True))
    incluir_faixa_perigo_hidro = bool(opc.get("incluir_faixa_perigo_hidro", True))
    raio_perigo_furo_m = max(0.02, min(0.50, float(opc.get("raio_perigo_furo_m", 0.10) or 0.10)))
    ocultar_ocultas = bool(opc.get("ocultar_linhas_ocultas", True))
    camadas_tracejadas = set(opc.get("layers_ocultas_tracejadas") or [])

    x1, y1, x2, y2 = plano["x1"], plano["y1"], plano["x2"], plano["y2"]
    dx, dy = x2 - x1, y2 - y1
    L_plano = math.hypot(dx, dy)
    if L_plano < 1e-4:
        return {
            "nome": plano.get("nome", "Vista"),
            "tipo": plano.get("tipo", "corte"),
            "u_max": 1.0,
            "z_max": 3.2,
            "segmentos": [],
            "hachuras": [],
            "cotas_verticais": [],
            "cotas_horizontais": [],
            "textos": [],
        }

    tx, ty = dx / L_plano, dy / L_plano
    nx, ny = plano["nx"], plano["ny"]
    # Orientação não-espelhada do observador (mão direita = +u): tx*ny - ty*nx deve ser > 0.
    if (tx * ny - ty * nx) < 0:
        x1, y1, x2, y2 = x2, y2, x1, y1
        tx, ty = -tx, -ty

    profundidade = float(plano.get("profundidade", 6.0))
    eh_vista_interna = plano.get("tipo") == "vista_ambiente"
    eh_fachada = plano.get("tipo") == "fachada"
    eh_corte = plano.get("tipo") == "corte"
    amb_alvo = plano.get("ambiente_alvo")

    def proj(px, py):
        rx, ry = px - x1, py - y1
        return rx * tx + ry * ty, rx * nx + ry * ny

    z_piso_base = float(cfg_global.get("nivel_piso_base", 0.0))
    tem_laje_piso = bool(cfg_global.get("tem_laje_piso", True))
    esp_piso = float(cfg_global.get("espessura_laje_piso", 0.12))
    z_laje_sup = float(cfg_global.get("nivel_laje_sup", 2.90))
    tem_laje_sup = bool(cfg_global.get("tem_laje_sup", True))
    esp_laje_sup = float(cfg_global.get("espessura_laje_sup", 0.12))
    z_topo_laje = z_laje_sup + (esp_laje_sup if tem_laje_sup else 0.0)
    amb_por_nome = {a["nome"]: a for a in dados.get("ambientes", [])}
    superficies_tel = preparar_superficies_telhados(dados, cfg_global, z_topo_laje=z_topo_laje)

    segmentos = []
    hachuras = []
    cotas_verticais = []
    cotas_horizontais = []
    textos = []
    labels_amb_usados = []
    itens_vista = []
    trechos_ambientes = []

    def add_hachura(u0, z0, u1, z1, mat: str):
        if incluir_hachuras:
            h = _retangulo_hachura(u0, z0, u1, z1, mat)
            if h:
                hachuras.append(h)

    def add_cota_v(u_cota: float, u_ref: float, z0: float, z1: float, rotulo: str = ""):
        if incluir_cotas and (z1 - z0) >= 0.015:
            cotas_verticais.append(
                {
                    "u": round(u_cota, 4),
                    "u_ref": round(u_ref, 4),
                    "z0": round(z0, 4),
                    "z1": round(z1, 4),
                    "rotulo": rotulo,
                }
            )

    def add_cota_h(u0: float, u1: float, z_cota: float, z_ref: float, rotulo: str = ""):
        ua_h, ub_h = min(float(u0), float(u1)), max(float(u0), float(u1))
        if incluir_cotas and (ub_h - ua_h) >= 0.02:
            cotas_horizontais.append(
                {
                    "u0": round(ua_h, 4),
                    "u1": round(ub_h, 4),
                    "z": round(float(z_cota), 4),
                    "z_ref": round(float(z_ref), 4),
                    "rotulo": rotulo,
                }
            )

    # 0b. Corte completo do Gesso Complexo (sancas, rasgos, cortineiros, tabicas, ilhas) no plano v=0
    corte_gesso_res = {"segmentos_corte": [], "hachuras_corte": [], "recortes_forro": [], "cotas_gesso": [], "textos_corte": []}
    if mgl is not None and (not eh_fachada) and dados.get("gesso_complexo") and hasattr(mgl, "fatiar_gesso_em_corte_2d"):
        try:
            corte_gesso_res = mgl.fatiar_gesso_em_corte_2d(
                dados,
                cfg_global,
                x1=x1, y1=y1, tx=tx, ty=ty, L_plano=L_plano,
                eh_vista_interna=eh_vista_interna,
                eh_fachada=eh_fachada,
                amb_alvo=amb_alvo,
            )
            segmentos.extend(corte_gesso_res.get("segmentos_corte") or [])
            if incluir_hachuras:
                hachuras.extend(corte_gesso_res.get("hachuras_corte") or [])
            textos.extend(corte_gesso_res.get("textos_corte") or [])
        except Exception:
            corte_gesso_res = {"segmentos_corte": [], "hachuras_corte": [], "recortes_forro": [], "cotas_gesso": [], "textos_corte": []}

    # 1. Forro de gesso (1,5 cm) e rótulos de ambientes (cortados vs atrás sujeitos a oclusão)
    for amb in dados.get("ambientes", []):
        if eh_vista_interna and amb_alvo and amb["nome"] != amb_alvo:
            continue
        if eh_fachada:
            continue
        bx0, by0, bx1, by1 = amb["bounds"]
        uvs = [proj(px, py) for px, py in [(bx0, by0), (bx1, by0), (bx1, by1), (bx0, by1)]]
        us, vs = [p[0] for p in uvs], [p[1] for p in uvs]
        if max(vs) < -0.05 or min(vs) > profundidade:
            continue
        ua, ub = max(0.0, min(us)), min(L_plano, max(us))
        if ub - ua < 0.1:
            continue

        z_p = float(amb["nivel_piso"])
        tem_gesso = bool(amb.get("tem_gesso", True))
        z_g0 = z_p + float(amb["altura_gesso"]) if tem_gesso else z_laje_sup
        esp_g = float(amb["espessura_gesso"]) if tem_gesso else 0.0
        z_g1 = z_g0 + esp_g
        esta_cortado = (min(vs) <= 0.05 and max(vs) >= -0.05) or (eh_vista_interna and amb["nome"] == amb_alvo)

        if esta_cortado:
            if abs(z_p - z_piso_base) > 0.002:
                segmentos.append({"camada": "lajes_corte", "pts": [(ua, z_p), (ub, z_p)]})
            if tem_gesso:
                rec_g_amb = [
                    (ra, rb)
                    for (an_r, ra, rb) in (corte_gesso_res.get("recortes_forro") or [])
                    if (not an_r) or (normalizar_texto(an_r) == normalizar_texto(amb["nome"]))
                ]
                trechos_forro_u = _subtrair_intervalos_z(ua, ub, rec_g_amb) if rec_g_amb else [(ua, ub)]
                for fa, fb in trechos_forro_u:
                    segmentos.extend(_retangulo_linhas(fa, z_g0, fb, z_g1, "gesso_corte"))
                    add_hachura(fa, z_g0, fb, z_g1, "gesso")
                rot_amb = f"{amb['nome']} (PD={amb['altura_gesso']:.2f}m)"
            else:
                pd_laje = max(0.10, z_laje_sup - z_p)
                rot_amb = f"{amb['nome']} (PD={pd_laje:.2f}m - sem gesso)"
            trechos_ambientes.append((ua, ub, z_p, z_g0, z_g1, tem_gesso, amb["nome"]))
            u_lbl_a, z_lbl_a = 0.5 * (ua + ub), z_g0 - 0.14
            textos.append({"camada": "textos", "u": u_lbl_a, "z": z_lbl_a, "texto": rot_amb, "h": 0.09})
            labels_amb_usados.append((u_lbl_a, z_lbl_a, max(0.35, 0.5 * len(rot_amb) * 0.09 * 0.62)))
        else:
            itens_vista.append(
                {
                    "kind": "forro_vista",
                    "v": max(0.06, min(vs)),
                    "poly": box(ua, z_g0, ub, max(z_g0 + 0.015, z_g1)),
                    "amb": amb,
                    "ua": ua,
                    "ub": ub,
                    "z_p": z_p,
                    "z_g0": z_g0,
                    "z_g1": z_g1,
                    "tem_gesso": tem_gesso,
                }
            )

    # 2. Esquadrias em corte (v = 0) e em vista (0.005 <= v <= profundidade)
    esquadrias_cortadas = []
    for esq in dados.get("esquadrias", []):
        if not esq.get("ativa", True):
            continue
        p1, p2 = esq["p1_vao"], esq["p2_vao"]
        u1, v1 = proj(p1[0], p1[1])
        u2, v2 = proj(p2[0], p2[1])
        if max(u1, u2) < -0.25 or min(u1, u2) > L_plano + 0.25:
            continue

        amb = amb_por_nome.get(esq.get("ambiente", ""), {})
        z_ref = float(amb.get("nivel_piso", z_piso_base))
        eh_porta = esq["tipo"] == "Porta"
        sol = float(esq.get("soleira", 0.02)) if eh_porta else 0.0
        peit = float(esq.get("peitoril", 0.0))
        alt = float(esq.get("altura", 2.10 if eh_porta else 1.20))
        alt_vg = float(esq.get("alt_verga", 0.10))
        esp_w = float(esq.get("espessura", 0.15))

        z_inf = z_ref + (sol if eh_porta else peit)
        z_teto_e1 = consultar_cota_telhado_no_ponto(p1[0], p1[1], superficies_tel)
        z_teto_e2 = consultar_cota_telhado_no_ponto(p2[0], p2[1], superficies_tel)
        z_teto_em = consultar_cota_telhado_no_ponto(0.5 * (p1[0] + p2[0]), 0.5 * (p1[1] + p2[1]), superficies_tel)
        zs_tel_e = [zv for zv in (z_teto_e1, z_teto_e2, z_teto_em) if zv is not None]
        z_topo_esq_lim = min(z_laje_sup, min(zs_tel_e)) if zs_tel_e else z_laje_sup
        z_sup = min(z_topo_esq_lim, z_inf + alt)

        cruza = (v1 <= 0.08 and v2 >= -0.08) or (v2 <= 0.08 and v1 >= -0.08)
        if not eh_fachada and cruza and abs(v2 - v1) > 0.10 and z_sup > z_inf + 0.02:
            t_int = (0.0 - v1) / (v2 - v1)
            if -0.05 <= t_int <= 1.05:
                uc = u1 + t_int * (u2 - u1)
                if -0.05 <= uc <= L_plano + 0.05:
                    hw = esp_w / 2.0
                    z_tvg = min(z_topo_esq_lim, z_sup + alt_vg) if (z_sup < z_topo_esq_lim - 0.01 and alt_vg > 0.005) else z_sup
                    z_bcv = max(z_piso_base, z_inf - alt_vg) if (not eh_porta and peit >= 0.15 and alt_vg > 0.005) else z_inf

                    segmentos.extend(_retangulo_linhas(uc - hw, z_inf, uc + hw, z_sup, "esquadrias_corte"))
                    segmentos.append({"camada": "esquadrias_corte", "pts": [(uc, z_inf), (uc, z_sup)]})
                    # Perfil cortado dos alizares interno e externo nas duas faces da parede
                    al_p_c = 0.07 if eh_porta else 0.05
                    ai_lc = max(0.0, float(esq.get("alizar_int_larg", al_p_c)))
                    ai_ec = max(0.0, float(esq.get("alizar_int_esp", 0.015)))
                    ae_lc = max(0.0, float(esq.get("alizar_ext_larg", al_p_c)))
                    ae_ec = max(0.0, float(esq.get("alizar_ext_esp", 0.015)))
                    if ai_lc > 0.002 and ai_ec > 0.001:
                        segmentos.extend(_retangulo_linhas(uc - hw - ai_ec, z_sup - 0.01, uc - hw, min(z_topo_esq_lim, z_sup + ai_lc), "esquadrias_corte"))
                        if not eh_porta:
                            segmentos.extend(_retangulo_linhas(uc - hw - ai_ec, max(z_piso_base, z_inf - ai_lc), uc - hw, z_inf + 0.01, "esquadrias_corte"))
                    if ae_lc > 0.002 and ae_ec > 0.001:
                        segmentos.extend(_retangulo_linhas(uc + hw, z_sup - 0.01, uc + hw + ae_ec, min(z_topo_esq_lim, z_sup + ae_lc), "esquadrias_corte"))
                        if not eh_porta:
                            segmentos.extend(_retangulo_linhas(uc + hw, max(z_piso_base, z_inf - ae_lc), uc + hw + ae_ec, z_inf + 0.01, "esquadrias_corte"))
                    if z_tvg > z_sup + 0.005:
                        segmentos.extend(_retangulo_linhas(uc - hw, z_sup, uc + hw, z_tvg, "vergas_corte"))
                        add_hachura(uc - hw, z_sup, uc + hw, z_tvg, "concreto")
                    if z_bcv < z_inf - 0.005:
                        segmentos.extend(_retangulo_linhas(uc - hw, z_bcv, uc + hw, z_inf, "vergas_corte"))
                        add_hachura(uc - hw, z_bcv, uc + hw, z_inf, "concreto")

                    esquadrias_cortadas.append((uc, hw, z_bcv, z_tvg))

        z_te1 = min(z_laje_sup, z_teto_e1) if z_teto_e1 is not None else z_laje_sup
        z_te2 = min(z_laje_sup, z_teto_e2) if z_teto_e2 is not None else z_laje_sup
        rec_e = _recortar_segmento_profundidade_com_z(u1, v1, z_te1, u2, v2, z_te2, 0.005, profundidade)
        if rec_e is not None and z_sup > z_inf + 0.02:
            ru1, rv1, rz1, ru2, rv2, rz2 = rec_e
            if abs(ru2 - ru1) > 0.10:
                if ru1 <= ru2:
                    ua_r, za_r, ub_r, zb_r = ru1, rz1, ru2, rz2
                else:
                    ua_r, za_r, ub_r, zb_r = ru2, rz2, ru1, rz1
                e_min, e_max = max(0.0, ua_r), min(L_plano, ub_r)
                if e_max - e_min >= 0.08:
                    du_r = max(1e-6, ub_r - ua_r)
                    z_top_a = za_r + (zb_r - za_r) * ((e_min - ua_r) / du_r)
                    z_top_b = za_r + (zb_r - za_r) * ((e_max - ua_r) / du_r)
                    v_front = max(0.005, 0.5 * (rv1 + rv2) - esp_w / 2.0)
                    z_bot_col = min(z_piso_base, z_ref)
                    poly_col_e = Polygon(
                        [(e_min, z_bot_col), (e_max, z_bot_col), (e_max, max(z_bot_col + 0.01, z_top_b)), (e_min, max(z_bot_col + 0.01, z_top_a))]
                    ).buffer(0)
                    itens_vista.append(
                        {
                            "kind": "esquadria",
                            "v": v_front,
                            "poly": poly_col_e,
                            "poly_ab": box(e_min, z_inf, e_max, z_sup),
                            "data": (e_min, e_max, z_ref, z_inf, z_sup, eh_porta, sol, alt, esq),
                        }
                    )

    # 3. Paredes em corte (v = 0) e em vista (com corte automático pelos telhados)
    cortes_u = []
    for w in dados.get("paredes", []):
        u1, v1 = proj(w["x1"], w["y1"])
        u2, v2 = proj(w["x2"], w["y2"])
        if max(u1, u2) < -0.25 or min(u1, u2) > L_plano + 0.25:
            continue

        if not eh_fachada and ((v1 <= 0.05 and v2 >= -0.05) or (v2 <= 0.05 and v1 >= -0.05)):
            if abs(v2 - v1) > 0.05:
                t_int = (0.0 - v1) / (v2 - v1)
                if -0.02 <= t_int <= 1.02:
                    uc = u1 + t_int * (u2 - u1)
                    if -0.05 <= uc <= L_plano + 0.05:
                        cortes_u.append(uc)

        trechos_w = recortar_segmento_vertical_por_telhados(
            (w["x1"], w["y1"]), (w["x2"], w["y2"]), z_piso_base, z_laje_sup, superficies_tel
        )
        for sa, sb, zb_w, zta_w, ztb_w in trechos_w:
            su1, sv1 = proj(sa[0], sa[1])
            su2, sv2 = proj(sb[0], sb[1])
            rec_w = _recortar_segmento_profundidade_com_z(su1, sv1, zta_w, su2, sv2, ztb_w, 0.005, profundidade)
            if rec_w is not None:
                ru1, rv1, rz1, ru2, rv2, rz2 = rec_w
                if abs(ru2 - ru1) > 0.03:
                    if ru1 <= ru2:
                        ua_r, za_r, ub_r, zb_r = ru1, rz1, ru2, rz2
                    else:
                        ua_r, za_r, ub_r, zb_r = ru2, rz2, ru1, rz1
                    ua, ub = max(0.0, ua_r), min(L_plano, ub_r)
                    if ub > ua + 0.02:
                        du_r = max(1e-6, ub_r - ua_r)
                        za_c = za_r + (zb_r - za_r) * ((ua - ua_r) / du_r)
                        zb_c = za_r + (zb_r - za_r) * ((ub - ua_r) / du_r)
                        if max(za_c, zb_c) > zb_w + 0.005:
                            poly_w = Polygon(
                                [(ua, zb_w), (ub, zb_w), (ub, max(zb_w + 0.002, zb_c)), (ua, max(zb_w + 0.002, za_c))]
                            ).buffer(0)
                            if not poly_w.is_empty and poly_w.area >= 0.002:
                                itens_vista.append(
                                    {
                                        "kind": "parede",
                                        "v": 0.5 * (rv1 + rv2),
                                        "poly": poly_w,
                                    }
                                )

    def _z_topo_no_corte(u_val: float) -> float:
        if not superficies_tel:
            return z_laje_sup
        xw, yw = x1 + u_val * tx, y1 + u_val * ty
        zt = consultar_cota_telhado_no_ponto(xw, yw, superficies_tel)
        return min(z_laje_sup, zt) if zt is not None else z_laje_sup

    cortes_u.sort()
    i = 0
    while i < len(cortes_u):
        if i + 1 < len(cortes_u) and 0.05 <= (cortes_u[i + 1] - cortes_u[i]) <= 0.36:
            ua_c, ub_c = cortes_u[i], cortes_u[i + 1]
            um_c = 0.5 * (ua_c + ub_c)
            z_ta_c = _z_topo_no_corte(ua_c)
            z_tb_c = _z_topo_no_corte(ub_c)
            z_t_max = max(z_ta_c, z_tb_c)
            if z_t_max > z_piso_base + 0.01:
                recortes_locais = [
                    (z_bcv, z_tvg)
                    for (uc_e, hw_e, z_bcv, z_tvg) in esquadrias_cortadas
                    if abs(uc_e - um_c) <= (hw_e + 0.16)
                ]
                trechos_alv = _subtrair_intervalos_z(z_piso_base, z_t_max, recortes_locais)
                for za, zb in trechos_alv:
                    za_top = min(zb, z_ta_c)
                    zb_top = min(zb, z_tb_c)
                    if max(za_top, zb_top) <= za + 0.005:
                        continue
                    segs_t, h_t = _trapezio_linhas_e_hachura(ua_c, ub_c, za, za_top, zb_top, "paredes_corte", "alvenaria")
                    segmentos.extend(segs_t)
                    if incluir_hachuras and h_t:
                        hachuras.append(h_t)
            i += 2
        else:
            z_tl = _z_topo_no_corte(cortes_u[i])
            if z_tl > z_piso_base + 0.01:
                segmentos.append({"camada": "paredes_corte", "pts": [(cortes_u[i], z_piso_base), (cortes_u[i], z_tl)]})
            i += 1

    # 4. Pilares em corte ou em vista (com corte automático pelos telhados)
    for pil in dados.get("pilares", []):
        up, vp = proj(pil["cx"], pil["cy"])
        if -0.2 <= up <= L_plano + 0.2 and -0.25 <= vp <= profundidade:
            em_corte = (not eh_fachada) and (abs(vp) <= max(pil["bx"], pil["by"]) * 0.7)
            larg_p = pil["bx"] if abs(tx) >= abs(ty) else pil["by"]
            prof_p = pil["by"] if abs(tx) >= abs(ty) else pil["bx"]
            p_esq = (pil["cx"] - 0.5 * larg_p * tx, pil["cy"] - 0.5 * larg_p * ty)
            p_dir = (pil["cx"] + 0.5 * larg_p * tx, pil["cy"] + 0.5 * larg_p * ty)
            zt_e = consultar_cota_telhado_no_ponto(p_esq[0], p_esq[1], superficies_tel)
            zt_d = consultar_cota_telhado_no_ponto(p_dir[0], p_dir[1], superficies_tel)
            zt_c = consultar_cota_telhado_no_ponto(pil["cx"], pil["cy"], superficies_tel)
            z_top_e = min(z_laje_sup, zt_e) if zt_e is not None else (min(z_laje_sup, zt_c) if zt_c is not None else z_laje_sup)
            z_top_d = min(z_laje_sup, zt_d) if zt_d is not None else (min(z_laje_sup, zt_c) if zt_c is not None else z_laje_sup)

            if max(z_top_e, z_top_d) <= z_piso_base + 0.01:
                continue

            if em_corte:
                segs_p, h_p = _trapezio_linhas_e_hachura(
                    up - larg_p / 2.0, up + larg_p / 2.0, z_piso_base, z_top_e, z_top_d, "pilares_corte", "concreto"
                )
                segmentos.extend(segs_p)
                if incluir_hachuras and h_p:
                    hachuras.append(h_p)
            elif vp > 0.005:
                pa, pb = max(0.0, up - larg_p / 2.0), min(L_plano, up + larg_p / 2.0)
                if pb > pa + 0.02:
                    poly_p = Polygon(
                        [(pa, z_piso_base), (pb, z_piso_base), (pb, max(z_piso_base + 0.005, z_top_d)), (pa, max(z_piso_base + 0.005, z_top_e))]
                    ).buffer(0)
                    if not poly_p.is_empty and poly_p.area >= 0.002:
                        itens_vista.append(
                            {
                                "kind": "pilar",
                                "v": max(0.005, vp - prof_p / 2.0),
                                "poly": poly_p,
                            }
                        )

    # 5. Vigas em corte ou em vista
    for vg in dados.get("vigas", []):
        u1, v1 = proj(vg["x1"], vg["y1"])
        u2, v2 = proj(vg["x2"], vg["y2"])
        z0_v = z_piso_base + float(vg["altura_fundo_piso"])
        z1_v = z0_v + float(vg["altura"])

        cruza = (v1 <= 0.08 and v2 >= -0.08) or (v2 <= 0.08 and v1 >= -0.08)
        if not eh_fachada and cruza and abs(v2 - v1) > 0.15:
            t_int = (0.0 - v1) / (v2 - v1)
            if -0.05 <= t_int <= 1.05:
                uc = u1 + t_int * (u2 - u1)
                if 0.0 <= uc <= L_plano:
                    hw_v = vg["largura"] / 2.0
                    segmentos.extend(_retangulo_linhas(uc - hw_v, z0_v, uc + hw_v, z1_v, "vigas_corte"))
                    add_hachura(uc - hw_v, z0_v, uc + hw_v, z1_v, "concreto")
        elif not eh_fachada:
            rec_v = _recortar_segmento_profundidade(u1, v1, u2, v2, 0.005, profundidade)
            if rec_v is not None:
                ru1, rv1, ru2, rv2 = rec_v
                if abs(ru2 - ru1) > 0.10:
                    ua, ub = max(0.0, min(ru1, ru2)), min(L_plano, max(ru1, ru2))
                    if ub > ua + 0.04:
                        itens_vista.append(
                            {
                                "kind": "viga",
                                "v": max(0.005, 0.5 * (rv1 + rv2) - vg["largura"] / 2.0),
                                "poly": box(ua, z0_v, ub, z1_v),
                            }
                        )

    # 6. Pontos elétricos (caixas 4x2 / 4x4) — offset curto (-0.02m) p/ esconder pontos da face traseira
    for el in dados.get("eletrica", []):
        if not el.get("ativa", True) or eh_fachada:
            continue
        if eh_vista_interna and amb_alvo and el.get("ambiente") and el["ambiente"] != amb_alvo:
            continue
        ue, ve = proj(el["x"], el["y"])
        if 0.0 <= ue <= L_plano and 0.0 <= ve <= profundidade:
            amb = amb_por_nome.get(el.get("ambiente", ""), {})
            z_ref = float(amb.get("nivel_piso", z_piso_base))
            zc = z_ref + float(el.get("altura_m", 0.30))
            larg_el = 0.12 if el.get("caixa") == "4x4" else 0.075
            alt_el = 0.12
            itens_vista.append(
                {
                    "kind": "eletrica",
                    "v": max(0.002, ve - 0.02),
                    "ue": ue,
                    "zc": zc,
                    "z_ref": z_ref,
                    "el": el,
                    "poly_el": box(ue - larg_el / 2.0, zc - alt_el / 2.0, ue + larg_el / 2.0, zc + alt_el / 2.0),
                }
            )

    # 6b. Móveis paramétricos (motor_moveis.py) + Gesso Complexo/LED/Iluminação + HVAC + objetos genéricos
    if mmov is not None and dados.get("moveis"):
        itens_mov, segs_corte_mov = mmov.projetar_moveis_para_vista_2d(
            dados.get("moveis", []),
            proj_fn=proj,
            L_plano=L_plano,
            profundidade=profundidade,
            eh_vista_interna=eh_vista_interna,
            eh_fachada=eh_fachada,
            amb_alvo=amb_alvo,
        )
        itens_vista.extend(itens_mov)
        segmentos.extend(segs_corte_mov)

    if mgl is not None and (dados.get("gesso_complexo") or dados.get("iluminacao")):
        try:
            itens_gl = mgl.projetar_gesso_luz_para_vista_2d(
                dados,
                cfg_global,
                proj_fn=proj,
                L_plano=L_plano,
                profundidade=profundidade,
                eh_vista_interna=eh_vista_interna,
                eh_fachada=eh_fachada,
                amb_alvo=amb_alvo,
            )
            if isinstance(itens_gl, list):
                itens_vista.extend(itens_gl)
        except Exception:
            pass

    if mhvac is not None and dados.get("hvac"):
        itens_vista.extend(
            mhvac.projetar_hvac_para_vista_2d(
                dados.get("hvac", []),
                proj_fn=proj,
                L_plano=L_plano,
                profundidade=profundidade,
                eh_vista_interna=eh_vista_interna,
                eh_fachada=eh_fachada,
                amb_alvo=amb_alvo,
            )
        )

    if bool(opc.get("incluir_paginacao_revestimentos", False)) and eh_vista_interna and amb_alvo and mpag is not None:
        try:
            itens_pag, txts_pag = mpag.projetar_paginacao_para_vista_2d(
                dados,
                cfg_global,
                amb_alvo=amb_alvo,
                proj_fn=proj,
                tx_plano=tx,
                ty_plano=ty,
                nx_plano=nx,
                ny_plano=ny,
                L_plano=L_plano,
                profundidade=profundidade,
            )
            itens_vista.extend(itens_pag)
            textos.extend(txts_pag)
        except Exception:
            pass

    if mesp is not None and (dados.get("escadas") or dados.get("rampas")):
        try:
            itens_vista.extend(mesp.projetar_elementos_especiais_vista_2d(dados, proj_fn=proj, L_plano=L_plano, profundidade=profundidade))
        except Exception:
            pass

    if mhum is not None and dados.get("humanizacao"):
        try:
            itens_vista.extend(
                mhum.projetar_humanizacao_para_vista_2d(
                    dados,
                    cfg_global,
                    proj_fn=proj,
                    L_plano=L_plano,
                    profundidade=profundidade,
                    eh_vista_interna=eh_vista_interna,
                    eh_fachada=eh_fachada,
                    amb_alvo=amb_alvo,
                )
            )
        except Exception:
            pass

    itens_hidro_raw = []
    if mhidro is not None and (dados.get("hidro_pontos") or dados.get("hidro_nos")):
        try:
            res_mh = mhidro.projetar_hidro_para_vista_2d(
                dados,
                cfg_global,
                proj_fn=proj,
                L_plano=L_plano,
                profundidade=profundidade,
                eh_vista_interna=eh_vista_interna,
                eh_fachada=eh_fachada,
                amb_alvo=amb_alvo,
            )
            if isinstance(res_mh, list):
                itens_hidro_raw.extend(res_mh)
                itens_vista.extend(res_mh)
        except Exception:
            pass

    if (not eh_fachada) and (dados.get("hidro_pontos") or dados.get("hidro_nos") or itens_hidro_raw):
        try:
            itens_tub_ex, eixos_hidro_faixa, conexoes_hidro_vista = _extrair_trechos_hidro_2d_do_plano(
                dados,
                cfg_global,
                itens_hidro_raw=itens_hidro_raw,
                proj_fn=proj,
                L_plano=L_plano,
                profundidade=profundidade,
                z_piso_base=z_piso_base,
                z_laje_sup=z_laje_sup,
                amb_por_nome=amb_por_nome,
                eh_vista_interna=eh_vista_interna,
                eh_fachada=eh_fachada,
                amb_alvo=amb_alvo,
            )
            itens_vista.extend(itens_tub_ex)
            if incluir_faixa_perigo_hidro:
                for ef in eixos_hidro_faixa:
                    itens_vista.append({"kind": "hidro_eixo_faixa", **ef})
            for cx_h in conexoes_hidro_vista:
                itens_vista.append({"kind": "hidro_conexao", **cx_h})
        except Exception:
            pass

    for obj in dados.get("objetos_vista", []):
        if eh_fachada and not bool(obj.get("visivel_fachada", False)):
            continue
        if eh_vista_interna and amb_alvo and obj.get("ambiente") and obj["ambiente"] != amb_alvo:
            continue
        pts_o = obj.get("poligono")
        if pts_o and len(pts_o) >= 3:
            uvs_o = [proj(p[0], p[1]) for p in pts_o]
        else:
            ox1, oy1 = float(obj.get("x1", 0.0)), float(obj.get("y1", 0.0))
            ox2, oy2 = float(obj.get("x2", 0.0)), float(obj.get("y2", 0.0))
            uvs_o = [proj(ox1, oy1), proj(ox2, oy1), proj(ox2, oy2), proj(ox1, oy2)]
        us_o, vs_o = [p[0] for p in uvs_o], [p[1] for p in uvs_o]
        if max(vs_o) < 0.005 or min(vs_o) > profundidade:
            continue
        ua_o, ub_o = max(0.0, min(us_o)), min(L_plano, max(us_o))
        z0_o, z1_o = float(obj.get("z0", z_piso_base)), float(obj.get("z1", z_piso_base + 0.90))
        if (ub_o - ua_o) < 0.01 or (z1_o - z0_o) < 0.01:
            continue
        cam_o = str(obj.get("camada", "objetos"))
        chave_oc = cam_o if cam_o in OPCOES_LAYERS_OCULTAS_TRACEJADAS else "objetos"
        itens_vista.append(
            {
                "kind": "objeto",
                "v": max(0.005, min(vs_o)),
                "poly": box(ua_o, z0_o, ub_o, z1_o),
                "camada": cam_o,
                "chave_oculta": chave_oc,
                "opaco": bool(obj.get("opaco", chave_oc != "moveis_internos")),
                "obj": obj,
            }
        )

    # 6c. Telhados (em cortes e fachadas): cortados em v=0 desenham direto; atrás entram na fila de oclusão
    z_cumeeira_max = z_topo_laje
    z_base_tel_min = z_topo_laje
    telhados_em_corte_segs = []
    if not eh_vista_interna:
        telhados_ativos = _coletar_telhados_ativos(dados, cfg_global, telhado_info)
        for tel in telhados_ativos:
            met_t = calcular_metricas_telhado(tel, z_topo_laje)
            if met_t["num_aguas_norm"] == "Sem Telhado" or not met_t["analise"]["aguas"]:
                continue
            uvs_t = [proj(px, py) for px, py in list(met_t["analise"]["poly_ef"].exterior.coords)]
            vs_t = [p[1] for p in uvs_t]
            segs_t, z_bt, z_ct = _desenhar_telhado_em_vista_2d(
                tel,
                z_topo_laje=z_topo_laje,
                proj_fn=proj,
                tx=tx,
                ty=ty,
                nx=nx,
                ny=ny,
                L_plano=L_plano,
                profundidade=profundidade,
                modo_corte=eh_corte,
            )
            if not segs_t:
                continue
            z_cumeeira_max = max(z_cumeeira_max, z_ct)
            z_base_tel_min = min(z_base_tel_min, z_bt)
            v_min_t = min(vs_t)
            if eh_corte and v_min_t <= 0.05 and max(vs_t) >= -0.05:
                telhados_em_corte_segs.extend(segs_t)
            else:
                itens_vista.append(
                    {
                        "kind": "telhado_vista",
                        "v": max(0.06, v_min_t),
                        "segs": segs_t,
                    }
                )

    # 7. MOTOR DE REMOÇÃO ORTOGONAL DE LINHAS OCULTAS (PROFUNDIDADE + TRACEJADO SELETIVO)
    itens_vista.sort(key=lambda it: it["v"])

    planos_prof = []
    tol_plano_v = 0.025  # 2,5 cm: separa com precisão até paredes finas de 10 cm e portas de armários
    for it in itens_vista:
        if not planos_prof or (it["v"] - planos_prof[-1][0]["v"]) > tol_plano_v:
            planos_prof.append([it])
        else:
            planos_prof[-1].append(it)

    occluder = None
    esquadrias_em_vista = []
    pos_cotas_usadas = []
    u_vis_lista = []
    faixas_perigo_polys = []
    conexoes_hidro_visiveis = []

    for grupo in planos_prof:
        occ_ativo = occluder if ocultar_ocultas else None

        polys_par = [it["poly"] for it in grupo if it["kind"] in ("parede", "esquadria")]
        if polys_par:
            if ocultar_ocultas:
                try:
                    uniao_plano = unary_union(polys_par).buffer(0.015, join_style=2, mitre_limit=2.0).buffer(
                        -0.015, join_style=2, mitre_limit=2.0
                    )
                except Exception:
                    uniao_plano = unary_union(polys_par)
                vis_par = _emitir_poligono_com_oclusao(
                    uniao_plano, occ_ativo, "paredes_vista", "paredes_vista", camadas_tracejadas, segmentos, True
                )
                if vis_par is not None:
                    for p_vis in _extrair_poligonos_sh(vis_par):
                        if p_vis.area >= 0.015:
                            b0, _, b2, _ = p_vis.bounds
                            u_vis_lista.extend([b0, b2])
            else:
                for it in grupo:
                    if it["kind"] == "parede":
                        segmentos.extend(_poligonos_para_segmentos(it["poly"], "paredes_vista"))
                        b0, _, b2, _ = it["poly"].bounds
                        u_vis_lista.extend([b0, b2])

        for it in grupo:
            if it["kind"] != "pilar":
                continue
            _emitir_poligono_com_oclusao(
                it["poly"], occ_ativo, "paredes_vista", "pilares", camadas_tracejadas, segmentos, ocultar_ocultas
            )

        for it in grupo:
            if it["kind"] != "viga":
                continue
            _emitir_poligono_com_oclusao(
                it["poly"], occ_ativo, "vigas_corte", "vigas", camadas_tracejadas, segmentos, ocultar_ocultas
            )

        for it in grupo:
            if it["kind"] != "objeto":
                continue
            cam_o = it["camada"] if it["camada"] in CORES_PLOTLY_CAMADA else "paredes_vista"
            _emitir_poligono_com_oclusao(
                it["poly"], occ_ativo, cam_o, it["chave_oculta"], camadas_tracejadas, segmentos, ocultar_ocultas
            )

        for it in grupo:
            if it["kind"] != "linha_movel":
                continue
            _emitir_segmentos_com_oclusao(
                [it["seg"]], occ_ativo, it.get("chave_oculta", "moveis"), camadas_tracejadas, segmentos, ocultar_ocultas
            )

        for it in grupo:
            if it["kind"] != "texto_vista":
                continue
            ut_v, zt_v = float(it["u"]), float(it["z"])
            if (not ocultar_ocultas) or occ_ativo is None or (not occ_ativo.contains(Point(ut_v, zt_v))):
                textos.append({
                    "camada": it.get("camada", "textos"),
                    "u": ut_v,
                    "z": zt_v,
                    "texto": str(it.get("texto") or ""),
                    "h": float(it.get("h", 0.055)),
                })

        for it in grupo:
            if it["kind"] != "esquadria":
                continue
            e_min, e_max, z_ref, z_inf, z_sup, eh_porta, sol, alt, esq = it["data"]
            poly_ab = it["poly_ab"]
            vis_ab = poly_ab.difference(occ_ativo) if (ocultar_ocultas and occ_ativo is not None) else poly_ab
            frac_vis = vis_ab.area / max(poly_ab.area, 1e-6)
            segs_esq = _desenhar_esquadria_vista_segs(e_min, e_max, z_ref, z_inf, z_sup, eh_porta, sol, esq=esq, eh_fachada=eh_fachada)

            if ocultar_ocultas and frac_vis < 0.15:
                if "esquadrias_vista" in camadas_tracejadas:
                    _emitir_segmentos_com_oclusao(
                        segs_esq, occ_ativo, "esquadrias_vista", camadas_tracejadas, segmentos, True
                    )
                continue

            _emitir_segmentos_com_oclusao(
                segs_esq, occ_ativo, "esquadrias_vista", camadas_tracejadas, segmentos, ocultar_ocultas
            )
            u_vis_lista.extend([e_min, e_max])

            if (not ocultar_ocultas) or frac_vis >= 0.30:
                u_lbl = 0.5 * (vis_ab.bounds[0] + vis_ab.bounds[2]) if not vis_ab.is_empty else 0.5 * (e_min + e_max)
                z_lbl = z_sup + 0.06
                if (not ocultar_ocultas) or occ_ativo is None or not occ_ativo.contains(Point(u_lbl, z_lbl)):
                    textos.append(
                        {
                            "camada": "textos",
                            "u": u_lbl,
                            "z": z_lbl,
                            "texto": f"{esq['id']} ({esq['largura']:.2f}x{alt:.2f})",
                            "h": 0.065,
                        }
                    )
                    esquadrias_em_vista.append((e_min, e_max, z_ref, z_inf, z_sup, eh_porta, esq))

        for it in grupo:
            if it["kind"] != "forro_vista":
                continue
            vis_f = _emitir_poligono_com_oclusao(
                it["poly"], occ_ativo, "gesso_corte", "gesso", camadas_tracejadas, segmentos, ocultar_ocultas
            )
            if vis_f is not None and not vis_f.is_empty:
                ps_f = list(_extrair_poligonos_sh(vis_f))
                if ps_f:
                    maior_f = max(ps_f, key=lambda p: p.bounds[2] - p.bounds[0])
                    larg_vis = maior_f.bounds[2] - maior_f.bounds[0]
                    if larg_vis >= 0.80:
                        amb_f = it["amb"]
                        u_lbl_f = 0.5 * (maior_f.bounds[0] + maior_f.bounds[2])
                        z_lbl_f = it["z_g0"] - 0.14
                        rot_f = (
                            f"{amb_f['nome']} (PD={amb_f['altura_gesso']:.2f}m)"
                            if it["tem_gesso"]
                            else f"{amb_f['nome']} (PD={max(0.10, z_laje_sup - it['z_p']):.2f}m - sem gesso)"
                        )
                        if (not ocultar_ocultas) or occ_ativo is None or not occ_ativo.contains(Point(u_lbl_f, z_lbl_f)):
                            if _label_colide(u_lbl_f, z_lbl_f, rot_f, labels_amb_usados):
                                z_lbl_f -= 0.22
                            if not _label_colide(u_lbl_f, z_lbl_f, rot_f, labels_amb_usados):
                                textos.append({"camada": "textos", "u": u_lbl_f, "z": z_lbl_f, "texto": rot_f, "h": 0.085})
                                labels_amb_usados.append((u_lbl_f, z_lbl_f, max(0.35, 0.5 * len(rot_f) * 0.085 * 0.62)))
                                trechos_ambientes.append(
                                    (maior_f.bounds[0], maior_f.bounds[2], it["z_p"], it["z_g0"], it["z_g1"], it["tem_gesso"], amb_f["nome"])
                                )

        for it in grupo:
            if it["kind"] != "telhado_vista":
                continue
            _emitir_segmentos_com_oclusao(
                it["segs"], occ_ativo, "telhado", camadas_tracejadas, segmentos, ocultar_ocultas
            )

        for it in grupo:
            if it["kind"] != "eletrica":
                continue
            ue, zc, z_ref, el, p_el = it["ue"], it["zc"], it["z_ref"], it["el"], it["poly_el"]
            vis_el = p_el.difference(occ_ativo) if (ocultar_ocultas and occ_ativo is not None) else p_el
            frac_el = vis_el.area / max(p_el.area, 1e-6)
            eh_vis_el = (not ocultar_ocultas) or (frac_el >= 0.50)

            segs_el, txts_el = _desenhar_caixa_eletrica_2d(
                ue, zc, el.get("caixa", "4x2"), el.get("funcao", "Tomada Simples"), float(el.get("altura_m", 0.30))
            )
            if eh_vis_el:
                segmentos.extend(segs_el)
                textos.extend(txts_el)
                if cotar_eletrica and eh_vista_interna:
                    u_cota_el = ue + 0.14
                    if all(abs(u_cota_el - u_ex) > 0.22 for u_ex in pos_cotas_usadas):
                        add_cota_v(u_cota_el, ue, z_ref, zc, "")
                        pos_cotas_usadas.append(u_cota_el)
            elif "eletrica" in camadas_tracejadas:
                for seg_e in segs_el:
                    seg_e["tracejado"] = True
                    segmentos.append(seg_e)

        for it in grupo:
            if it["kind"] != "hidro_eixo_faixa":
                continue
            try:
                ls_f = LineString([it["p1"], it["p2"]])
                if ls_f.length < 0.02:
                    continue
                if ocultar_ocultas and occ_ativo is not None and not occ_ativo.is_empty:
                    ls_vis = ls_f.difference(occ_ativo.buffer(0.004))
                    for l_sub in _extrair_linhas_sh(ls_vis):
                        if l_sub.length >= 0.02:
                            buf_p = l_sub.buffer(raio_perigo_furo_m, cap_style=2, join_style=2)
                            buf_p = buf_p.difference(occ_ativo)
                            if not buf_p.is_empty and buf_p.area > 0.001:
                                faixas_perigo_polys.append(buf_p)
                else:
                    buf_p = ls_f.buffer(raio_perigo_furo_m, cap_style=2, join_style=2)
                    if not buf_p.is_empty and buf_p.area > 0.001:
                        faixas_perigo_polys.append(buf_p)
            except Exception:
                pass

        for it in grupo:
            if it["kind"] != "hidro_conexao":
                continue
            uh, zh = float(it["u"]), float(it["z"])
            p_chk = Point(uh, zh)
            eh_vis_hc = (not ocultar_ocultas) or occ_ativo is None or (not occ_ativo.contains(p_chk))
            if not eh_vis_hc:
                continue
            # Símbolo vetorial da conexão hidráulica (quadro/octógono + cruz no eixo exato)
            r_c = 0.032
            cam_hc = it.get("camada", "hidro_af")
            pts_oct = [
                (uh + r_c * math.cos(math.radians(a_d)), zh + r_c * math.sin(math.radians(a_d)))
                for a_d in (0, 45, 90, 135, 180, 225, 270, 315, 0)
            ]
            segmentos.append({"camada": cam_hc, "pts": pts_oct})
            segmentos.append({"camada": cam_hc, "pts": [(uh - r_c * 1.35, zh), (uh + r_c * 1.35, zh)]})
            segmentos.append({"camada": cam_hc, "pts": [(uh, zh - r_c * 1.35), (uh, zh + r_c * 1.35)]})
            lbl_con = f"{it['id']} ({it['conexao'][:16]}) {it['sistemas_txt']} h={it['altura_m']:.2f}m".strip()
            textos.append({
                "camada": "textos",
                "u": uh + 0.06,
                "z": zh + 0.045,
                "texto": lbl_con,
                "h": 0.052,
            })
            conexoes_hidro_visiveis.append(it)

        if ocultar_ocultas:
            opacos_plano = [
                it["poly"]
                for it in grupo
                if (
                    it["kind"] in ("parede", "esquadria", "pilar", "viga")
                    or (it["kind"] == "objeto" and it.get("opaco", True))
                    or (it["kind"] == "forro_vista" and it.get("tem_gesso", True))
                )
                and it.get("poly") is not None
                and not it["poly"].is_empty
            ]
            if opacos_plano:
                try:
                    bloco_op = unary_union(opacos_plano)
                    occluder = bloco_op if occluder is None else unary_union([occluder, bloco_op])
                except Exception:
                    pass

    if telhados_em_corte_segs:
        segmentos.extend(telhados_em_corte_segs)

    # 7b. Unifica e emite a Faixa Hachurada de Perigo de Furo (±10 cm do eixo das tubulações hidráulicas)
    if incluir_faixa_perigo_hidro and faixas_perigo_polys:
        try:
            clip_vista = box(0.0, z_piso_base - esp_piso, L_plano, z_topo_laje)
            uniao_perigo = unary_union(faixas_perigo_polys).intersection(clip_vista)
            desenhou_perigo = False
            for pg_pf in _extrair_poligonos_sh(uniao_perigo):
                if pg_pf.area < 0.002:
                    continue
                ext_pts = list(pg_pf.exterior.coords)
                if len(ext_pts) >= 4:
                    segmentos.append({"camada": "hidro_perigo_furo", "pts": ext_pts, "tracejado": True})
                    if incluir_hachuras:
                        hachuras.append({"material": "perigo_furo", "pts": ext_pts})
                    desenhou_perigo = True
                for intr in pg_pf.interiors:
                    ci = list(intr.coords)
                    if len(ci) >= 4:
                        segmentos.append({"camada": "hidro_perigo_furo", "pts": ci, "tracejado": True})
            if desenhou_perigo:
                textos.append({
                    "camada": "textos",
                    "u": 0.5 * L_plano,
                    "z": z_piso_base - esp_piso - 0.52,
                    "texto": f"ATENCAO: HACHURA = AREA DE PERIGO DE FURO (+/-{raio_perigo_furo_m*100:.0f} cm DO EIXO DA TUBULACAO)",
                    "h": 0.062,
                })
        except Exception:
            pass

    # 8. Lajes inferior e superior (opcionais e recortadas pelas dimensões reais das layers)
    if eh_fachada and u_vis_lista:
        u_edif_min, u_edif_max = min(u_vis_lista), max(u_vis_lista)
    else:
        u_edif_min, u_edif_max = 0.0, L_plano

    if mlaj is not None:
        lajes_piso_at = mlaj.obter_poligonos_laje_ativos(dados, cfg_global, tipo="piso")
        lajes_sup_at = mlaj.obter_poligonos_laje_ativos(dados, cfg_global, tipo="sup")
        trechos_lp = mlaj.calcular_trechos_laje_no_plano(
            lajes_piso_at, x1, y1, tx, ty, nx, ny, L_plano, profundidade,
            eh_fachada=eh_fachada, eh_vista_interna=eh_vista_interna,
            u_edif_min=u_edif_min, u_edif_max=u_edif_max,
        )
        trechos_ls = mlaj.calcular_trechos_laje_no_plano(
            lajes_sup_at, x1, y1, tx, ty, nx, ny, L_plano, profundidade,
            eh_fachada=eh_fachada, eh_vista_interna=eh_vista_interna,
            u_edif_min=u_edif_min, u_edif_max=u_edif_max,
        )
    else:
        trechos_lp = [(u_edif_min, u_edif_max)] if tem_laje_piso else []
        trechos_ls = [(u_edif_min, u_edif_max)] if tem_laje_sup else []

    desenhou_lp = False
    for ua_l, ub_l in trechos_lp:
        segmentos.extend(_retangulo_linhas(ua_l, z_piso_base - esp_piso, ub_l, z_piso_base, "lajes_corte"))
        if not eh_fachada:
            add_hachura(ua_l, z_piso_base - esp_piso, ub_l, z_piso_base, "concreto")
        desenhou_lp = True

    desenhou_ls = False
    for ua_l, ub_l in trechos_ls:
        segmentos.extend(_retangulo_linhas(ua_l, z_laje_sup, ub_l, z_laje_sup + esp_laje_sup, "lajes_corte"))
        if not eh_fachada:
            add_hachura(ua_l, z_laje_sup, ub_l, z_laje_sup + esp_laje_sup, "concreto")
        desenhou_ls = True

    if eh_fachada:
        segmentos.append({"camada": "simbolos", "pts": [(u_edif_min - 0.50, z_piso_base), (u_edif_max + 0.50, z_piso_base)]})

    # 9. Cotas verticais automáticas (apenas para elementos, lajes e ambientes realmente existentes)
    for e_min, e_max, z_ref, z_inf, z_sup, eh_porta, esq in sorted(esquadrias_em_vista, key=lambda x: x[0]):
        u_mid = 0.5 * (e_min + e_max)
        z_teto_ref = z_laje_sup
        for ua_g, ub_g, _, z_teto_a, _, _, _ in trechos_ambientes:
            if ua_g - 0.15 <= u_mid <= ub_g + 0.15:
                z_teto_ref = z_teto_a
                break

        u_cota = e_max + 0.12 if (e_max + 0.25) <= u_edif_max else (e_min - 0.12 if e_min >= u_edif_min + 0.25 else e_min + 0.16)
        u_ref = e_max if u_cota >= e_max else e_min
        if any(abs(u_cota - u_ex) < 0.28 for u_ex in pos_cotas_usadas):
            u_cota = e_min + 0.14
            u_ref = e_min
        if any(abs(u_cota - u_ex) < 0.24 for u_ex in pos_cotas_usadas):
            continue
        pos_cotas_usadas.append(u_cota)

        if not eh_porta:
            if z_inf - z_ref >= 0.05:
                add_cota_v(u_cota, u_ref, z_ref, z_inf, "PEIT")
            add_cota_v(u_cota, u_ref, z_inf, z_sup, esq["id"])
        else:
            add_cota_v(u_cota, u_ref, z_inf, z_sup, esq["id"])

        if z_teto_ref - z_sup >= 0.08:
            add_cota_v(u_cota, u_ref, z_sup, z_teto_ref, "")

    u_cad1 = u_edif_max + 0.38
    u_cad2 = u_edif_max + 0.78

    if trechos_ambientes:
        _, _, z_p_ref, z_teto_ref, z_g1_ref, tem_g_ref, _ = trechos_ambientes[0]
        if (not eh_fachada) and desenhou_lp:
            add_cota_v(u_cad1, u_edif_max, z_piso_base - esp_piso, z_piso_base, "")
        add_cota_v(u_cad1, u_edif_max, z_p_ref, z_teto_ref, "PD")
        if tem_g_ref and desenhou_ls and (z_laje_sup - z_g1_ref) >= 0.04:
            add_cota_v(u_cad1, u_edif_max, z_g1_ref, z_laje_sup, "")
        if (not eh_fachada) and desenhou_ls:
            add_cota_v(u_cad1, u_edif_max, z_laje_sup, z_laje_sup + esp_laje_sup, "")
        if tem_g_ref and desenhou_ls:
            add_cota_v(u_cad2, u_edif_max, z_piso_base, z_laje_sup, "P-LAJE")
    else:
        if (not eh_fachada) and desenhou_lp:
            add_cota_v(u_cad1, u_edif_max, z_piso_base - esp_piso, z_piso_base, "")
        add_cota_v(u_cad1, u_edif_max, z_piso_base, z_laje_sup, "PD")
        if (not eh_fachada) and desenhou_ls:
            add_cota_v(u_cad1, u_edif_max, z_laje_sup, z_laje_sup + esp_laje_sup, "")

    if not eh_vista_interna and (z_cumeeira_max - z_base_tel_min) >= 0.05:
        add_cota_v(u_cad1, u_edif_max, z_base_tel_min, z_cumeeira_max, "CUM")
        add_cota_v(u_cad2, u_edif_max, z_piso_base, z_cumeeira_max, "TOTAL")

    if len(trechos_ambientes) > 1:
        for ua_g, ub_g, z_p, z_teto_a, _, _, _ in trechos_ambientes:
            u_pd_int = ua_g + 0.20
            if (ub_g - ua_g) >= 0.90 and all(abs(u_pd_int - u_ex) > 0.28 for u_ex in pos_cotas_usadas):
                add_cota_v(u_pd_int, u_pd_int, z_p, z_teto_a, "PD")
                pos_cotas_usadas.append(u_pd_int)

    # 9b. Cotas verticais dos rebaixos/sancas de Gesso Complexo em corte
    for (u_cg, u_ref_g, z0_g, z1_g, rot_g) in (corte_gesso_res.get("cotas_gesso") or []):
        if all(abs(u_cg - u_ex) > 0.22 for u_ex in pos_cotas_usadas):
            add_cota_v(u_cg, u_ref_g, z0_g, z1_g, rot_g)
            pos_cotas_usadas.append(u_cg)

    # 9c. Cotas verticais (altura h do piso) e horizontais (distância desde a quina) das conexões hidráulicas
    if cotar_hidraulica and conexoes_hidro_visiveis:
        u_origem_h = trechos_ambientes[0][0] if trechos_ambientes else u_edif_min
        u_fim_h = trechos_ambientes[0][1] if trechos_ambientes else u_edif_max
        con_ord = sorted(conexoes_hidro_visiveis, key=lambda x: (round(float(x["u"]), 2), float(x["z"])))
        us_hid_cotados = []
        for idx_ch, ch_it in enumerate(con_ord):
            uh_i = float(ch_it["u"])
            zh_i = float(ch_it["z"])
            z_ref_i = float(ch_it["z_ref"])
            # Cota vertical da conexão (altura do piso acabado)
            if zh_i - z_ref_i >= 0.05:
                u_cv = uh_i - 0.14 if uh_i >= u_origem_h + 0.24 else uh_i + 0.14
                if any(abs(u_cv - u_ex) < 0.16 for u_ex in pos_cotas_usadas):
                    u_cv = uh_i + 0.16 if u_cv < uh_i else uh_i - 0.16
                if all(abs(u_cv - u_ex) >= 0.13 for u_ex in pos_cotas_usadas):
                    add_cota_v(u_cv, uh_i, z_ref_i, zh_i, f"{ch_it['id']}")
                    pos_cotas_usadas.append(u_cv)
            if all(abs(uh_i - u_prev) >= 0.04 for u_prev in us_hid_cotados):
                us_hid_cotados.append(uh_i)

        # Cadeia de cotas horizontais abaixo da linha do piso (quina esquerda -> conexões -> quina direita)
        if us_hid_cotados:
            z_linha_ch = z_piso_base - esp_piso - 0.22
            pts_cad_h = [u_origem_h] + [u for u in us_hid_cotados if u_origem_h + 0.03 < u < u_fim_h - 0.03] + [u_fim_h]
            for k_h in range(len(pts_cad_h) - 1):
                if pts_cad_h[k_h + 1] - pts_cad_h[k_h] >= 0.04:
                    add_cota_h(pts_cad_h[k_h], pts_cad_h[k_h + 1], z_linha_ch, z_piso_base, "")

    # 10. Cotas de nível à esquerda (só mostra LAJE superior se ela existir!)
    niveis_esq = [(z_piso_base, f"N.P. {z_piso_base:+.2f}")]
    if desenhou_ls:
        niveis_esq.append((z_laje_sup, f"LAJE {z_laje_sup:+.2f}"))
    for z_val, rot in niveis_esq:
        segmentos.append({"camada": "simbolos", "pts": [(u_edif_min - 0.45, z_val), (u_edif_min - 0.05, z_val)]})
        textos.append({"camada": "textos", "u": u_edif_min - 0.50, "z": z_val + 0.04, "texto": rot, "h": 0.08})

    return {
        "nome": plano.get("nome", "VISTA 1"),
        "tipo": plano.get("tipo", "corte"),
        "u_max": max(L_plano, u_edif_max) + 1.0,
        "z_max": max(z_topo_laje, z_cumeeira_max + 0.3),
        "segmentos": segmentos,
        "hachuras": hachuras,
        "cotas_verticais": cotas_verticais,
        "cotas_horizontais": cotas_horizontais,
        "textos": textos,
    }


# ==============================================================================
# GERADORES DE PLANOS: VISTAS INTERNAS (4 POR AMBIENTE) E FACHADAS EXTERNAS
# ==============================================================================

def gerar_planos_ambientes_lote(
    dados: dict,
    prefixo: str = "VISTA",
    num_inicial: int = 1,
    sequencial_global: bool = False,
) -> list[dict]:
    planos = []
    cnt = int(num_inicial)
    for amb in dados.get("ambientes", []):
        bx0, by0, bx1, by1 = amb["bounds"]
        cx, cy = float(amb["cx"]), float(amb["cy"])
        lx = max(0.6, bx1 - bx0)
        ly = max(0.6, by1 - by0)
        if not sequencial_global:
            cnt = int(num_inicial)
        defs = [
            ("Norte", bx0, cy, bx1, cy, 0.0, 1.0, (by1 - cy) + 0.35),
            ("Leste", cx, by1, cx, by0, 1.0, 0.0, (bx1 - cx) + 0.35),
            ("Sul", bx1, cy, bx0, cy, 0.0, -1.0, (cy - by0) + 0.35),
            ("Oeste", cx, by0, cx, by1, -1.0, 0.0, (cx - bx0) + 0.35),
        ]
        for direcao, x1, y1, x2, y2, nx, ny, prof in defs:
            planos.append(
                {
                    "nome": f"{amb['nome']} — {prefixo} {cnt} ({direcao})",
                    "tipo": "vista_ambiente",
                    "ambiente_alvo": amb["nome"],
                    "numero": cnt,
                    "x1": x1,
                    "y1": y1,
                    "x2": x2,
                    "y2": y2,
                    "nx": nx,
                    "ny": ny,
                    "profundidade": max(0.8, prof),
                }
            )
            cnt += 1
    return planos


def gerar_planos_fachadas(dados: dict) -> list[dict]:
    bx0, by0, bx1, by1 = dados.get("bounds_gerais", [0.0, 0.0, 8.0, 6.0])
    pad = 0.80
    dx = max(2.0, bx1 - bx0)
    dy = max(2.0, by1 - by0)
    return [
        {
            "nome": "FACHADA SUL (FRONTAL)",
            "tipo": "fachada",
            "x1": bx0 - pad, "y1": by0 - pad, "x2": bx1 + pad, "y2": by0 - pad,
            "nx": 0.0, "ny": 1.0, "profundidade": dy + 2.5,
        },
        {
            "nome": "FACHADA NORTE (POSTERIOR)",
            "tipo": "fachada",
            "x1": bx1 + pad, "y1": by1 + pad, "x2": bx0 - pad, "y2": by1 + pad,
            "nx": 0.0, "ny": -1.0, "profundidade": dy + 2.5,
        },
        {
            "nome": "FACHADA LESTE (DIREITA)",
            "tipo": "fachada",
            "x1": bx1 + pad, "y1": by0 - pad, "x2": bx1 + pad, "y2": by1 + pad,
            "nx": -1.0, "ny": 0.0, "profundidade": dx + 2.5,
        },
        {
            "nome": "FACHADA OESTE (ESQUERDA)",
            "tipo": "fachada",
            "x1": bx0 - pad, "y1": by1 + pad, "x2": bx0 - pad, "y2": by0 - pad,
            "nx": 1.0, "ny": 0.0, "profundidade": dx + 2.5,
        },
    ]


# ==============================================================================
# GRÁFICOS PLOTLY 2D (PLANTA, AMBIENTES, TELHADOS E VISTAS/CORTES)
# ==============================================================================

def criar_figura_planta_2d_plotly(
    dados: dict,
    plano_ativo: dict | None = None,
    prefixo_vista: str = "VISTA",
    num_inicial: int = 1,
    sequencial_global: bool = False,
) -> go.Figure:
    fig = go.Figure()

    wx, wy = [], []
    for w in dados.get("paredes", []):
        wx.extend([w["x1"], w["x2"], None])
        wy.extend([w["y1"], w["y2"], None])
    if wx:
        fig.add_trace(go.Scatter(x=wx, y=wy, mode="lines", line=dict(color="#eceff1", width=2.0), name="Paredes"))

    for tipo_e, cor_e, nome_e in [("Porta", "#fb923c", "Portas"), ("Janela", "#38bdf8", "Janelas")]:
        ex, ey, etx, ety, elbl = [], [], [], [], []
        for e in dados.get("esquadrias", []):
            if not e.get("ativa", True) or e.get("tipo") != tipo_e:
                continue
            p1, p2 = e["p1_vao"], e["p2_vao"]
            ex.extend([p1[0], p2[0], None])
            ey.extend([p1[1], p2[1], None])
            etx.append(e["cx"]); ety.append(e["cy"]); elbl.append(e["id"])
        if ex:
            fig.add_trace(go.Scatter(x=ex, y=ey, mode="lines", line=dict(color=cor_e, width=3.5), name=nome_e))
            fig.add_trace(go.Scatter(x=etx, y=ety, mode="text", text=elbl, textfont=dict(color=cor_e, size=9), showlegend=False))

    for ch_lj, cor_lj, nome_lj in [
        ("lajes_piso", "#94a3b8", "Laje de Piso (Layer)"),
        ("lajes_sup", "#38bdf8", "Laje Superior (Layer)"),
    ]:
        ljs_p = [lj for lj in dados.get(ch_lj, []) if lj.get("ativo", True) and len(lj.get("poligono", [])) >= 4]
        if ljs_p:
            lx_p, ly_p = [], []
            for lj in ljs_p:
                lx_p.extend([pt[0] for pt in lj["poligono"]] + [None])
                ly_p.extend([pt[1] for pt in lj["poligono"]] + [None])
            fig.add_trace(
                go.Scatter(
                    x=lx_p, y=ly_p, mode="lines",
                    line=dict(color=cor_lj, width=1.6, dash="dot"),
                    name=nome_lj, hoverinfo="skip",
                )
            )

    pils = dados.get("pilares", [])
    if pils:
        fig.add_trace(
            go.Scatter(
                x=[p["cx"] for p in pils],
                y=[p["cy"] for p in pils],
                mode="markers",
                marker=dict(size=9, color="#ffb74d", symbol="square-open", line=dict(width=2)),
                name="Pilares",
            )
        )

    el_ativos = [e for e in dados.get("eletrica", []) if e.get("ativa", True)]
    if el_ativos:
        fig.add_trace(
            go.Scatter(
                x=[e["x"] for e in el_ativos],
                y=[e["y"] for e in el_ativos],
                mode="markers",
                marker=dict(size=7, color="#ff1744"),
                text=[f"{e['id']} ({e.get('caixa','4x2')} {e.get('funcao','')} h={float(e.get('altura_m',0.3)):.2f}m)" for e in el_ativos],
                hoverinfo="text",
                name="Elétrica (4x2/4x4)",
            )
        )

    if mmov is not None:
        movs_ativos = [mmov.normalizar_movel_dict(dict(m), idx=i) for i, m in enumerate(dados.get("moveis", []), start=1) if m.get("ativo", True)]
        if movs_ativos:
            mx_p, my_p, fx_p, fy_p = [], [], [], []
            lm_x, lm_y, lm_txt, lm_hov = [], [], [], []
            for m in movs_ativos:
                poly_m, (pf0, pf1) = mmov.poligono_planta_movel(m)
                mx_p.extend([pt[0] for pt in poly_m] + [None])
                my_p.extend([pt[1] for pt in poly_m] + [None])
                fx_p.extend([pf0[0], pf1[0], None])
                fy_p.extend([pf0[1], pf1[1], None])
                lm_x.append(m["cx"]); lm_y.append(m["cy"]); lm_txt.append(m["id"])
                lm_hov.append(f"{m['id']} - {m['nome']} ({m['largura']:.2f}x{m['profundidade']:.2f}x{m['altura']:.2f}m)")
            fig.add_trace(
                go.Scatter(
                    x=mx_p, y=my_p, mode="lines", fill="toself",
                    fillcolor="rgba(16, 185, 129, 0.22)", line=dict(color="#10b981", width=1.8),
                    name="Móveis / Marcenaria", hoverinfo="skip",
                )
            )
            fig.add_trace(go.Scatter(x=fx_p, y=fy_p, mode="lines", line=dict(color="#fde047", width=2.0), showlegend=False, hoverinfo="skip"))
            fig.add_trace(go.Scatter(x=lm_x, y=lm_y, mode="text", text=lm_txt, hovertext=lm_hov, hoverinfo="text", textfont=dict(color="#6ee7b7", size=9.5), showlegend=False))

    if mhum is not None and dados.get("humanizacao"):
        hums_at = [mhum.normalizar_objeto_humanizacao(dict(o), idx=i) for i, o in enumerate(dados.get("humanizacao", []), start=1) if o.get("ativo", True)]
        if hums_at:
            hx_l, hy_l = [], []
            for ho in hums_at:
                g2 = mhum.gerar_geometria_planta_2d_objeto(ho)
                for p1, p2 in g2["linhas"]:
                    hx_l.extend([p1[0], p2[0], None])
                    hy_l.extend([p1[1], p2[1], None])
                for ccx, ccy, cr in g2["circulos"]:
                    for k_c in range(17):
                        ang_c = 2.0 * math.pi * k_c / 16.0
                        hx_l.append(ccx + cr * math.cos(ang_c))
                        hy_l.append(ccy + cr * math.sin(ang_c))
                    hx_l.append(None); hy_l.append(None)
            if hx_l:
                fig.add_trace(
                    go.Scatter(
                        x=hx_l, y=hy_l, mode="lines",
                        line=dict(color="#c084fc", width=1.4),
                        name="Humanização (Blocos 2D)", hoverinfo="skip",
                    )
                )

    # Gesso Complexo na planta 2D (sancas, rasgos e LED indireto)
    if mgl is not None and dados.get("gesso_complexo"):
        gx_p, gy_p, glx, gly = [], [], [], []
        for gs_p in dados.get("gesso_complexo", []):
            if not isinstance(gs_p, dict) or not gs_p.get("ativo", True):
                continue
            try:
                g2p = mgl.obter_geometria_2d_gesso(gs_p, dados)
                for ring in g2p.get("poligonos_gesso") or []:
                    gx_p.extend([pt[0] for pt in ring] + [None])
                    gy_p.extend([pt[1] for pt in ring] + [None])
                if gs_p.get("tem_led_indireto"):
                    for s1, s2 in g2p.get("led_segmentos") or []:
                        glx.extend([s1[0], s2[0], None])
                        gly.extend([s1[1], s2[1], None])
            except Exception:
                continue
        if gx_p:
            fig.add_trace(go.Scatter(x=gx_p, y=gy_p, mode="lines", line=dict(color="#38bdf8", width=1.6), name="Gesso Complexo / Sancas", hoverinfo="skip"))
        if glx:
            fig.add_trace(go.Scatter(x=glx, y=gly, mode="lines", line=dict(color="#facc15", width=1.6, dash="dash"), name="LED Sanca", hoverinfo="skip"))

    # Iluminação e HVAC na planta 2D (quando cadastrados)
    il_ativos = [x for x in dados.get("iluminacao", []) if x.get("ativo", True)]
    if il_ativos:
        fig.add_trace(
            go.Scatter(
                x=[x["cx"] for x in il_ativos],
                y=[x["cy"] for x in il_ativos],
                mode="markers",
                marker=dict(size=6, color="#facc15", symbol="circle-open", line=dict(width=1.8)),
                text=[f"{x['id']} ({x.get('modelo','')})" for x in il_ativos],
                hoverinfo="text",
                name="Iluminação",
            )
        )

    hv_ativos = [x for x in dados.get("hvac", []) if x.get("ativo", True)]
    if hv_ativos:
        fig.add_trace(
            go.Scatter(
                x=[x["cx"] for x in hv_ativos],
                y=[x["cy"] for x in hv_ativos],
                mode="markers",
                marker=dict(size=9, color="#22d3ee", symbol="diamond"),
                text=[f"{x['id']} ({x.get('modelo','')})" for x in hv_ativos],
                hoverinfo="text",
                name="Ar-Condicionado",
            )
        )

    sx, sy, tx_l, ty_l, t_labels = [], [], [], [], []
    cnt = int(num_inicial)
    for amb in dados.get("ambientes", []):
        cx, cy = amb["cx"], amb["cy"]
        r = 0.25
        if not sequencial_global:
            cnt = int(num_inicial)
        sx.extend([cx + r, cx + r + 0.14, cx + r, cx + r, None])
        sy.extend([cy - 0.09, cy, cy + 0.09, cy - 0.09, None])
        sx.extend([cx - 0.09, cx, cx + 0.09, cx - 0.09, None])
        sy.extend([cy - r, cy - r - 0.14, cy - r, cy - r, None])
        sx.extend([cx - r, cx - r - 0.14, cx - r, cx - r, None])
        sy.extend([cy - 0.09, cy, cy + 0.09, cy - 0.09, None])
        sx.extend([cx - 0.09, cx, cx + 0.09, cx - 0.09, None])
        sy.extend([cy + r, cy + r + 0.14, cy + r, cy + r, None])
        tx_l.append(cx); ty_l.append(cy)
        t_labels.append(f"<b>{amb['nome']}</b><br>{amb['area']:.2f}m² | {prefixo_vista} {cnt}..{cnt + 3}")
        cnt += 4

    fig.add_trace(go.Scatter(x=sx, y=sy, mode="lines", line=dict(color="#00e676", width=1.5), name="Símbolo de Vistas"))
    fig.add_trace(go.Scatter(x=tx_l, y=ty_l, mode="text", text=t_labels, textfont=dict(color="#90caf9", size=10), showlegend=False))

    if plano_ativo:
        x1, y1, x2, y2 = plano_ativo["x1"], plano_ativo["y1"], plano_ativo["x2"], plano_ativo["y2"]
        xm, ym = 0.5 * (x1 + x2), 0.5 * (y1 + y2)
        nx, ny = plano_ativo["nx"], plano_ativo["ny"]
        fig.add_trace(
            go.Scatter(
                x=[x1, x2], y=[y1, y2], mode="lines+markers",
                line=dict(color="#00e676", width=3.5, dash="dashdot"),
                marker=dict(size=9, color="#00e676"),
                name=f"Corte/Vista: {plano_ativo['nome']}",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=[xm, xm + nx * 0.9], y=[ym, ym + ny * 0.9], mode="lines+markers",
                line=dict(color="#ffea00", width=3),
                marker=dict(size=[4, 11], symbol=["circle", "triangle-up"], color="#ffea00"),
                name="Sentido da Visão",
            )
        )

    fig.update_layout(
        plot_bgcolor="#2e3b46",
        paper_bgcolor="#1e272e",
        font=dict(color="#eceff1"),
        xaxis=dict(scaleanchor="y", scaleratio=1, gridcolor="#3e4e5c", title="X (m)"),
        yaxis=dict(gridcolor="#3e4e5c", title="Y (m)"),
        margin=dict(l=10, r=10, t=30, b=10),
        height=540,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, x=0),
    )
    return fig


def criar_figura_ambientes_2d_plotly(
    dados: dict,
    ambientes_destaque: list[str] | None = None,
    linha_divisoria: tuple[tuple[float, float], tuple[float, float]] | None = None,
) -> go.Figure:
    fig = go.Figure()
    dest = set(ambientes_destaque or [])
    for amb in dados.get("ambientes", []):
        poly = amb.get("poligono", [])
        if len(poly) >= 4:
            eh_d = amb["nome"] in dest
            fig.add_trace(
                go.Scatter(
                    x=[p[0] for p in poly],
                    y=[p[1] for p in poly],
                    mode="lines",
                    fill="toself",
                    fillcolor="rgba(56, 189, 248, 0.38)" if eh_d else "rgba(148, 163, 184, 0.14)",
                    line=dict(color="#38bdf8" if eh_d else "#64748b", width=2.4 if eh_d else 1.2),
                    name=amb["nome"],
                    showlegend=False,
                )
            )
        fig.add_trace(
            go.Scatter(
                x=[amb["cx"]], y=[amb["cy"]], mode="text",
                text=[f"<b>{amb['nome']}</b><br>{amb['area']:.2f} m²"],
                textfont=dict(color="#fde047" if amb["nome"] in dest else "#e2e8f0", size=10),
                showlegend=False,
            )
        )

    wx, wy = [], []
    for w in dados.get("paredes", []):
        wx.extend([w["x1"], w["x2"], None])
        wy.extend([w["y1"], w["y2"], None])
    if wx:
        fig.add_trace(go.Scatter(x=wx, y=wy, mode="lines", line=dict(color="#ffffff", width=1.8), name="Paredes", showlegend=False))

    if linha_divisoria:
        p1, p2 = linha_divisoria
        fig.add_trace(
            go.Scatter(
                x=[p1[0], p2[0]], y=[p1[1], p2[1]], mode="lines+markers",
                line=dict(color="#f43f5e", width=3.5, dash="dash"),
                marker=dict(size=9, color="#f43f5e"),
                name="Linha Divisória",
            )
        )

    fig.update_layout(
        plot_bgcolor="#1e293b",
        paper_bgcolor="#0f172a",
        font=dict(color="#f8fafc"),
        xaxis=dict(scaleanchor="y", scaleratio=1, gridcolor="#334155", title="X (m)"),
        yaxis=dict(gridcolor="#334155", title="Y (m)"),
        margin=dict(l=10, r=10, t=20, b=10),
        height=440,
    )
    return fig


def criar_figura_telhados_2d_plotly(dados: dict, cfg_global: dict | None = None) -> go.Figure:
    fig = go.Figure()
    z_topo = float((cfg_global or {}).get("nivel_laje_sup", 2.90)) + float((cfg_global or {}).get("espessura_laje_sup", 0.12))

    wx, wy = [], []
    for w in dados.get("paredes", []):
        wx.extend([w["x1"], w["x2"], None])
        wy.extend([w["y1"], w["y2"], None])
    if wx:
        fig.add_trace(go.Scatter(x=wx, y=wy, mode="lines", line=dict(color="rgba(226,232,240,0.45)", width=1.2), name="Paredes"))

    cores = ["#f97316", "#38bdf8", "#a855f7", "#22c55e", "#eab308", "#ec4899"]
    for idx, tel in enumerate(dados.get("telhados", [])):
        cor = cores[idx % len(cores)]
        an = calcular_analise_telhado(tel, z_topo_laje=z_topo)
        poly_ef = an.get("poly_ef")
        pts = list(poly_ef.exterior.coords) if (poly_ef is not None and not poly_ef.is_empty) else tel.get("poligono", [])
        if pts:
            fig.add_trace(
                go.Scatter(
                    x=[p[0] for p in pts], y=[p[1] for p in pts],
                    mode="lines", fill="toself",
                    fillcolor="rgba(249,115,22,0.16)" if tel.get("ativo", True) else "rgba(100,116,139,0.08)",
                    line=dict(color=cor, width=2.2 if tel.get("ativo", True) else 1.0, dash="solid" if tel.get("ativo", True) else "dot"),
                    name=f"{tel['id']} ({tel.get('nome','')})",
                )
            )
            rx, ry = float(an["rx"]), float(an["ry"])
            bx0, by0, bx1, by1 = an["bounds_ef"]
            dir_u = normalizar_texto(tel.get("direcao_queda", "Norte / Sul (Cumeeira X)"))
            if tel.get("num_aguas") == "2 Águas":
                if "LESTE" in dir_u or "OESTE" in dir_u or "CUMEEIRA Y" in dir_u:
                    fig.add_trace(go.Scatter(x=[rx, rx], y=[by0, by1], mode="lines", line=dict(color="#fde047", width=2.5, dash="dash"), showlegend=False))
                else:
                    fig.add_trace(go.Scatter(x=[bx0, bx1], y=[ry, ry], mode="lines", line=dict(color="#fde047", width=2.5, dash="dash"), showlegend=False))
            fig.add_trace(
                go.Scatter(
                    x=[rx], y=[ry], mode="markers+text",
                    marker=dict(size=7, color="#fde047"),
                    text=[f"<b>{tel['id']}</b><br>Z={an['z_cumeeira']:.2f}m"],
                    textposition="top center",
                    textfont=dict(color="#fef08a", size=9.5),
                    showlegend=False,
                )
            )

    fig.update_layout(
        plot_bgcolor="#1e293b",
        paper_bgcolor="#0f172a",
        font=dict(color="#f8fafc"),
        xaxis=dict(scaleanchor="y", scaleratio=1, gridcolor="#334155", title="X (m)"),
        yaxis=dict(gridcolor="#334155", title="Y (m)"),
        margin=dict(l=10, r=10, t=25, b=10),
        height=430,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, x=0),
    )
    return fig


def criar_figura_vista_2d_plotly(vista: dict, fundo_escuro: bool = True) -> go.Figure:
    fig = go.Figure()

    # 1. Hachuras em corte
    cores_h = {
        "gesso": ("rgba(206, 147, 216, 0.35)", "Hachura Gesso (1,5cm)"),
        "alvenaria": ("rgba(120, 144, 156, 0.30)", "Hachura Alvenaria"),
        "concreto": ("rgba(141, 110, 99, 0.35)", "Hachura Concreto"),
        "perigo_furo": ("rgba(248, 113, 113, 0.22)", "⚠️ Perigo de Furo (±10 cm)"),
    }
    por_mat = {}
    for h in vista.get("hachuras", []):
        por_mat.setdefault(h["material"], ([], []))
        hx, hz = por_mat[h["material"]]
        for u, z in h["pts"]:
            hx.append(u); hz.append(z)
        hx.append(None); hz.append(None)

    for mat, (hx, hz) in por_mat.items():
        cor_f, nome_f = cores_h.get(mat, ("rgba(150,150,150,0.25)", f"Hachura {mat}"))
        fig.add_trace(go.Scatter(x=hx, y=hz, mode="lines", fill="toself", fillcolor=cor_f, line=dict(width=0), name=nome_f, hoverinfo="skip"))

    # 2. Segmentos sólidos e tracejados (camadas ocultas selecionadas pelo usuário)
    por_camada_sol = {}
    por_camada_dash = {}
    for seg in vista.get("segmentos", []):
        cam = seg["camada"]
        alvo = por_camada_dash if seg.get("tracejado") else por_camada_sol
        alvo.setdefault(cam, ([], []))
        xs, ys = alvo[cam]
        for u, z in seg["pts"]:
            xs.append(u); ys.append(z)
        xs.append(None); ys.append(None)

    for cam, (xs, ys) in por_camada_sol.items():
        cor = CORES_PLOTLY_CAMADA.get(cam, "#ffffff")
        if not fundo_escuro and cor == "#ffffff":
            cor = "#111111"
        esp = 2.6 if "corte" in cam else 1.5
        fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", line=dict(color=cor, width=esp), name=cam.upper()))

    for cam, (xs, ys) in por_camada_dash.items():
        cor = CORES_PLOTLY_CAMADA.get(cam, "#cbd5e1")
        if not fundo_escuro and cor == "#ffffff":
            cor = "#333333"
        fig.add_trace(
            go.Scatter(
                x=xs, y=ys, mode="lines",
                line=dict(color=cor, width=1.1, dash="dash"),
                name=f"{cam.upper()} (OCULTO)",
            )
        )

    # 3. Cotas verticais
    cx, cz, tx_c, tz_c, tlbl_c = [], [], [], [], []
    for c in vista.get("cotas_verticais", []):
        u, u_ref, z0, z1 = c["u"], c["u_ref"], c["z0"], c["z1"]
        cx.extend([u, u, None, u_ref, u + 0.05, None, u_ref, u + 0.05, None, u - 0.04, u + 0.04, None, u - 0.04, u + 0.04, None])
        cz.extend([z0, z1, None, z0, z0, None, z1, z1, None, z0 - 0.04, z0 + 0.04, None, z1 - 0.04, z1 + 0.04, None])
        rot = c.get("rotulo", "")
        val_txt = f"{rot} {z1 - z0:.2f}".strip()
        tx_c.append(u + 0.06); tz_c.append(0.5 * (z0 + z1)); tlbl_c.append(val_txt)

    if cx:
        fig.add_trace(go.Scatter(x=cx, y=cz, mode="lines", line=dict(color="#ef5350", width=1.1), name="COTAS VERTICAIS"))
        fig.add_trace(go.Scatter(x=tx_c, y=tz_c, mode="text", text=tlbl_c, textposition="middle right", textfont=dict(color="#ef5350", size=9.5), showlegend=False))

    # 3b. Cotas horizontais (distâncias das conexões hidráulicas)
    chx, chz, th_x, th_z, th_lbl = [], [], [], [], []
    for ch in vista.get("cotas_horizontais", []):
        u0, u1, zc, z_ref = ch["u0"], ch["u1"], ch["z"], ch["z_ref"]
        chx.extend([u0, u1, None, u0, u0, None, u1, u1, None, u0 - 0.035, u0 + 0.035, None, u1 - 0.035, u1 + 0.035, None])
        chz.extend([zc, zc, None, z_ref, zc - 0.05, None, z_ref, zc - 0.05, None, zc - 0.035, zc + 0.035, None, zc - 0.035, zc + 0.035, None])
        rot = ch.get("rotulo", "")
        val_txt = f"{rot} {u1 - u0:.2f}".strip()
        th_x.append(0.5 * (u0 + u1)); th_z.append(zc - 0.075); th_lbl.append(val_txt)

    if chx:
        fig.add_trace(go.Scatter(x=chx, y=chz, mode="lines", line=dict(color="#2dd4bf", width=1.1), name="COTAS HORIZONTAIS (HIDRO)"))
        fig.add_trace(go.Scatter(x=th_x, y=th_z, mode="text", text=th_lbl, textposition="bottom center", textfont=dict(color="#2dd4bf", size=9.5), showlegend=False))

    # 4. Textos de ambientes, esquadrias e níveis
    txts = vista.get("textos", [])
    if txts:
        cor_t = "#fff59d" if fundo_escuro else "#1e293b"
        fig.add_trace(
            go.Scatter(
                x=[t["u"] for t in txts],
                y=[t["z"] for t in txts],
                mode="text",
                text=[t["texto"] for t in txts],
                textfont=dict(color=cor_t, size=10),
                showlegend=False,
            )
        )

    fig.update_layout(
        title=dict(text=f"<b>{vista.get('nome', 'VISTA')}</b>", x=0.5, font=dict(color="#f8fafc" if fundo_escuro else "#0f172a")),
        plot_bgcolor="#24303c" if fundo_escuro else "#ffffff",
        paper_bgcolor="#1a222b" if fundo_escuro else "#f8fafc",
        font=dict(color="#eceff1" if fundo_escuro else "#0f172a"),
        xaxis=dict(scaleanchor="y", scaleratio=1, gridcolor="#334155" if fundo_escuro else "#e2e8f0", title="Extensão (m)"),
        yaxis=dict(gridcolor="#334155" if fundo_escuro else "#e2e8f0", title="Cota Z (m)"),
        margin=dict(l=20, r=20, t=42, b=20),
        height=540,
    )
    return fig


# ==============================================================================
# EXPORTAÇÃO DE VISTAS / CORTES / FACHADAS EM DXF 1:1 (C/ TRACEJADO & HACHURAS)
# ==============================================================================

def _configurar_dimstyle_arquitetura(doc):
    if "ARQ_BIM_VISTAS" not in doc.dimstyles:
        try:
            doc.dimstyles.new(
                "ARQ_BIM_VISTAS",
                dxfattribs={
                    "dimtxt": 0.08,
                    "dimasz": 0.05,
                    "dimexo": 0.04,
                    "dimexe": 0.05,
                    "dimgap": 0.03,
                    "dimdec": 2,
                    "dimclrd": 1,
                    "dimclre": 1,
                    "dimclrt": 1,
                },
            )
        except Exception:
            pass


def exportar_vistas_dxf(
    vistas: list[dict],
    layers_saida: dict | None = None,
    dados_planta: dict | None = None,
    incluir_planta_chave: bool = False,
    prefixo_vista: str = "VISTA",
    num_inicial: int = 1,
    sequencial_global: bool = False,
    colunas_grade: int = 4,
    opcoes_dxf: dict | None = None,
) -> bytes:
    opc = {**OPCOES_DXF_PADRAO, **(opcoes_dxf or {})}
    ls_map = {k: v[0] for k, v in LAYERS_PADRAO_SAIDA.items()}
    if layers_saida:
        ls_map.update(layers_saida)

    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    _configurar_dimstyle_arquitetura(doc)

    if "DASHED" not in doc.linetypes:
        try:
            doc.linetypes.add("DASHED", pattern=[0.20, 0.12, -0.08], description="Tracejado _ _ _")
        except Exception:
            pass
    tem_dashed = "DASHED" in doc.linetypes

    for chave, (_, cor_pad) in LAYERS_PADRAO_SAIDA.items():
        nome_ly = ls_map.get(chave, LAYERS_PADRAO_SAIDA[chave][0])
        if nome_ly not in doc.layers:
            lw = 30 if "corte" in chave else (13 if "hachura" in chave else 18)
            doc.layers.add(nome_ly, color=cor_pad, lineweight=lw)

    # Planta-chave opcional acima da grade de vistas
    y_ini_vistas = 0.0
    if incluir_planta_chave and dados_planta:
        bx0, by0, bx1, by1 = dados_planta.get("bounds_gerais", [0.0, 0.0, 8.0, 6.0])
        off_x, off_y = -bx0, -by0 + 2.5
        ly_par = ls_map["paredes_corte"]
        ly_simb = ls_map["simbolos"]
        ly_txt = ls_map["textos"]
        for w in dados_planta.get("paredes", []):
            msp.add_line((w["x1"] + off_x, w["y1"] + off_y), (w["x2"] + off_x, w["y2"] + off_y), dxfattribs={"layer": ly_par})
        cnt = int(num_inicial)
        for amb in dados_planta.get("ambientes", []):
            cx, cy = float(amb["cx"]) + off_x, float(amb["cy"]) + off_y
            if not sequencial_global:
                cnt = int(num_inicial)
            msp.add_circle((cx, cy), radius=0.22, dxfattribs={"layer": ly_simb})
            msp.add_text(
                f"{amb['nome']} ({prefixo_vista} {cnt}..{cnt + 3})",
                dxfattribs={"layer": ly_txt, "height": 0.12},
            ).set_placement((cx - 0.45, cy + 0.30))
            cnt += 4
        y_ini_vistas = -2.0

    if not vistas:
        stream = io.StringIO()
        doc.write(stream)
        return stream.getvalue().encode("utf-8")

    n_cols = max(1, int(colunas_grade))
    max_u = max(float(v.get("u_max", 5.0)) for v in vistas) + 2.2
    max_z = max(float(v.get("z_max", 3.5)) for v in vistas) + 2.2

    usar_dim_nativa = "Nativa" in str(opc.get("modo_cota_dxf", ""))

    for idx, vista in enumerate(vistas):
        col = idx % n_cols
        lin = idx // n_cols
        ox = col * max_u
        oy = y_ini_vistas - (lin + 1) * max_z

        # Título da vista
        msp.add_text(
            str(vista.get("nome", f"VISTA {idx + 1}")),
            dxfattribs={"layer": ls_map["textos"], "height": 0.16},
        ).set_placement((ox, oy - 0.55))

        # Hachuras
        if opc.get("incluir_hachuras", True):
            for h in vista.get("hachuras", []):
                mat = h.get("material", "alvenaria")
                ly_h = ls_map.get(f"hachura_{mat}", ls_map["hachura_alvenaria"])
                pad = str(opc.get(f"padrao_{mat}", "ANSI31"))
                esc_h = float(opc.get(f"escala_{mat}", 0.25))
                pts_h = [(ox + u, oy + z) for u, z in h["pts"]]
                try:
                    hatch = msp.add_hatch(dxfattribs={"layer": ly_h})
                    if pad.upper() == "SOLID":
                        hatch.set_solid_fill()
                    else:
                        hatch.set_pattern_fill(pad, scale=max(0.005, esc_h))
                    hatch.paths.add_polyline_path(pts_h, is_closed=True)
                except Exception:
                    pass

        # Segmentos (sólidos e tracejados)
        for seg in vista.get("segmentos", []):
            cam = seg["camada"]
            layer_dxf = ls_map.get(cam, ls_map["paredes_vista"])
            pts = [(ox + u, oy + z) for u, z in seg["pts"]]
            if len(pts) >= 2:
                attribs_seg = {"layer": layer_dxf}
                if seg.get("tracejado") and tem_dashed:
                    attribs_seg["linetype"] = "DASHED"
                msp.add_lwpolyline(pts, dxfattribs=attribs_seg)

        # Cotas verticais
        if opc.get("incluir_cotas", True):
            ly_cota = ls_map["cotas"]
            for c in vista.get("cotas_verticais", []):
                u = ox + float(c["u"])
                u_ref = ox + float(c["u_ref"])
                z0 = oy + float(c["z0"])
                z1 = oy + float(c["z1"])
                rot = str(c.get("rotulo", "")).strip()
                if usar_dim_nativa:
                    try:
                        dim = msp.add_linear_dim(
                            base=(u, 0.5 * (z0 + z1)),
                            p1=(u_ref, z0),
                            p2=(u_ref, z1),
                            angle=90,
                            dimstyle="ARQ_BIM_VISTAS",
                            dxfattribs={"layer": ly_cota},
                        )
                        if rot:
                            dim.dim.dxf.text = f"{rot} <>"
                        dim.render()
                        continue
                    except Exception:
                        pass
                msp.add_line((u, z0), (u, z1), dxfattribs={"layer": ly_cota})
                msp.add_line((u_ref, z0), (u + 0.05, z0), dxfattribs={"layer": ly_cota})
                msp.add_line((u_ref, z1), (u + 0.05, z1), dxfattribs={"layer": ly_cota})
                msp.add_line((u - 0.04, z0 - 0.04), (u + 0.04, z0 + 0.04), dxfattribs={"layer": ly_cota})
                msp.add_line((u - 0.04, z1 - 0.04), (u + 0.04, z1 + 0.04), dxfattribs={"layer": ly_cota})
                txt_v = f"{rot} {z1 - z0:.2f}".strip()
                msp.add_text(txt_v, dxfattribs={"layer": ly_cota, "height": 0.075, "rotation": 90}).set_placement((u - 0.03, 0.5 * (z0 + z1) - 0.12))

            # Cotas horizontais (distâncias das conexões hidráulicas)
            for ch in vista.get("cotas_horizontais", []):
                u0 = ox + float(ch["u0"])
                u1 = ox + float(ch["u1"])
                zc = oy + float(ch["z"])
                z_ref = oy + float(ch["z_ref"])
                rot = str(ch.get("rotulo", "")).strip()
                if usar_dim_nativa:
                    try:
                        dim_h = msp.add_linear_dim(
                            base=(0.5 * (u0 + u1), zc),
                            p1=(u0, z_ref),
                            p2=(u1, z_ref),
                            angle=0,
                            dimstyle="ARQ_BIM_VISTAS",
                            dxfattribs={"layer": ly_cota},
                        )
                        if rot:
                            dim_h.dim.dxf.text = f"{rot} <>"
                        dim_h.render()
                        continue
                    except Exception:
                        pass
                msp.add_line((u0, zc), (u1, zc), dxfattribs={"layer": ly_cota})
                msp.add_line((u0, z_ref), (u0, zc - 0.05), dxfattribs={"layer": ly_cota})
                msp.add_line((u1, z_ref), (u1, zc - 0.05), dxfattribs={"layer": ly_cota})
                msp.add_line((u0 - 0.04, zc - 0.04), (u0 + 0.04, zc + 0.04), dxfattribs={"layer": ly_cota})
                msp.add_line((u1 - 0.04, zc - 0.04), (u1 + 0.04, zc + 0.04), dxfattribs={"layer": ly_cota})
                txt_h = f"{rot} {u1 - u0:.2f}".strip()
                msp.add_text(txt_h, dxfattribs={"layer": ly_cota, "height": 0.075}).set_placement((0.5 * (u0 + u1) - 0.12, zc + 0.03))

        # Textos
        ly_txt = ls_map["textos"]
        for t in vista.get("textos", []):
            msp.add_text(
                str(t["texto"]),
                dxfattribs={"layer": ly_txt, "height": float(t.get("h", 0.08))},
            ).set_placement((ox + float(t["u"]), oy + float(t["z"])))

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")


# ==============================================================================
# QUADROS EXECUTIVOS DE ESQUADRIAS (PORTAS & JANELAS) + PRANCHA COTADA DXF 1:1
# ==============================================================================

def _obs_esquadria_texto(e: dict) -> str:
    if mesq is not None:
        for fn_name in ("gerar_descricao_esquadria", "montar_obs_esquadria"):
            fn = getattr(mesq, fn_name, None)
            if callable(fn):
                try:
                    s = fn(e)
                    if s:
                        return str(s)
                except Exception:
                    pass
    partes = []
    if e.get("tipologia"):
        partes.append(str(e["tipologia"]))
    if e.get("material"):
        partes.append(str(e["material"]))
    if e.get("bandeira_fixa"):
        partes.append(f"Bandeira {float(e.get('altura_bandeira', 0.35)):.2f}m")
    if e.get("obs_manual"):
        partes.append(str(e["obs_manual"]))
    return " - ".join(partes) if partes else "-"


def montar_dados_quadro_esquadrias(
    esquadrias: list[dict],
    tipo_quadro: str = "Porta",
    agrupar_iguais: bool = False,
    incluir_obs: bool = True,
) -> tuple[list[str], list[list[str]], int]:
    """
    Padrão Projeto Executivo:
      - Portas: Código, Ambiente, Largura, Altura (sem soleira, peitoril, vergas, Layer CAD ou X/Y)
      - Janelas: Código, Ambiente, Largura, Altura, Peitoril (sem soleira, vergas, Layer CAD ou X/Y)
    """
    eh_porta = tipo_quadro == "Porta"
    filtradas = [
        e for e in (esquadrias or [])
        if e.get("ativa", True) and e.get("tipo") == tipo_quadro
    ]
    filtradas.sort(key=lambda x: _chave_ordenacao_id(x.get("id", "")))

    cols = ["CÓDIGO", "AMBIENTE"]
    if agrupar_iguais:
        cols.append("QTD.")
    cols.extend(["LARGURA (m)", "ALTURA (m)"])
    if not eh_porta:
        cols.append("PEITORIL (m)")
    if incluir_obs:
        cols.append("MATERIAL / OBS.")

    linhas = []
    if not agrupar_iguais:
        for e in filtradas:
            row = [
                str(e.get("id", "")),
                str(e.get("ambiente") or "-"),
                f"{float(e.get('largura', 0.0)):.2f}",
                f"{float(e.get('altura', 0.0)):.2f}",
            ]
            if not eh_porta:
                row.append(f"{float(e.get('peitoril', 0.0)):.2f}")
            if incluir_obs:
                row.append(_obs_esquadria_texto(e))
            linhas.append(row)
    else:
        grupos: dict[tuple, list[dict]] = {}
        for e in filtradas:
            obs_e = _obs_esquadria_texto(e) if incluir_obs else ""
            ch = (
                round(float(e.get("largura", 0.0)), 2),
                round(float(e.get("altura", 0.0)), 2),
                0.0 if eh_porta else round(float(e.get("peitoril", 0.0)), 2),
                obs_e,
            )
            grupos.setdefault(ch, []).append(e)
        for lst in sorted(grupos.values(), key=lambda g: _chave_ordenacao_id(g[0].get("id", ""))):
            e0 = lst[0]
            cods = ", ".join(str(x.get("id", "")) for x in lst)
            ambs = ", ".join(dict.fromkeys(str(x.get("ambiente") or "-") for x in lst))
            row = [
                cods,
                ambs,
                str(len(lst)),
                f"{float(e0.get('largura', 0.0)):.2f}",
                f"{float(e0.get('altura', 0.0)):.2f}",
            ]
            if not eh_porta:
                row.append(f"{float(e0.get('peitoril', 0.0)):.2f}")
            if incluir_obs:
                row.append(_obs_esquadria_texto(e0))
            linhas.append(row)

    return cols, linhas, len(filtradas)


def _desenhar_quadro_dxf(
    msp,
    x0: float,
    y0: float,
    titulo: str,
    colunas: list[str],
    linhas: list[list[str]],
    rodape: str,
    escala: float = 1.0,
    incluir_fundo: bool = True,
) -> float:
    s = max(0.20, float(escala))
    h_tit = 0.50 * s
    h_cab = 0.40 * s
    h_lin = 0.34 * s
    h_rod = 0.38 * s

    larguras = []
    for c_i, col in enumerate(colunas):
        max_chars = max([len(col)] + [len(str(r[c_i])) for r in linhas]) if linhas else len(col)
        if "OBS" in col.upper():
            w_c = max(3.6, min(7.5, max_chars * 0.11 + 0.6)) * s
        elif "AMBIENTE" in col.upper():
            w_c = max(2.2, min(4.5, max_chars * 0.12 + 0.5)) * s
        elif "CÓDIGO" in col.upper():
            w_c = max(1.3, min(3.4, max_chars * 0.12 + 0.4)) * s
        else:
            w_c = max(1.35, max_chars * 0.11 + 0.35) * s
        larguras.append(w_c)

    larg_tot = sum(larguras)
    y_cur = y0

    # Título
    if incluir_fundo:
        try:
            ht = msp.add_hatch(dxfattribs={"layer": "ARQ_TABELA_FUNDO"})
            ht.set_solid_fill()
            ht.paths.add_polyline_path([(x0, y_cur), (x0 + larg_tot, y_cur), (x0 + larg_tot, y_cur - h_tit), (x0, y_cur - h_tit)], is_closed=True)
        except Exception:
            pass
    msp.add_lwpolyline([(x0, y_cur), (x0 + larg_tot, y_cur), (x0 + larg_tot, y_cur - h_tit), (x0, y_cur - h_tit)], close=True, dxfattribs={"layer": "ARQ_TABELA_BORDAS"})
    msp.add_text(titulo, dxfattribs={"layer": "ARQ_TABELA_TITULO", "height": 0.18 * s}).set_placement((x0 + 0.18 * s, y_cur - 0.34 * s))
    y_cur -= h_tit

    # Cabeçalho
    if incluir_fundo:
        try:
            hc = msp.add_hatch(dxfattribs={"layer": "ARQ_TABELA_FUNDO"})
            hc.set_solid_fill()
            hc.paths.add_polyline_path([(x0, y_cur), (x0 + larg_tot, y_cur), (x0 + larg_tot, y_cur - h_cab), (x0, y_cur - h_cab)], is_closed=True)
        except Exception:
            pass
    msp.add_lwpolyline([(x0, y_cur), (x0 + larg_tot, y_cur), (x0 + larg_tot, y_cur - h_cab), (x0, y_cur - h_cab)], close=True, dxfattribs={"layer": "ARQ_TABELA_BORDAS"})
    xc = x0
    for w_c, col in zip(larguras, colunas):
        msp.add_text(col, dxfattribs={"layer": "ARQ_TABELA_TITULO", "height": 0.12 * s}).set_placement((xc + 0.10 * s, y_cur - 0.26 * s))
        xc += w_c
    y_cur -= h_cab

    # Linhas de dados
    y_topo_dados = y_cur
    for row in linhas:
        xc = x0
        for w_c, val in zip(larguras, row):
            msp.add_text(str(val), dxfattribs={"layer": "ARQ_TABELA_TEXTO", "height": 0.11 * s}).set_placement((xc + 0.10 * s, y_cur - 0.23 * s))
            xc += w_c
        y_cur -= h_lin
        msp.add_line((x0, y_cur), (x0 + larg_tot, y_cur), dxfattribs={"layer": "ARQ_TABELA_LINHAS"})

    # Linhas verticais das colunas
    xc = x0
    for w_c in larguras[:-1]:
        xc += w_c
        msp.add_line((xc, y_topo_dados + h_cab), (xc, y_cur), dxfattribs={"layer": "ARQ_TABELA_LINHAS"})

    # Contorno externo do corpo + rodapé
    msp.add_lwpolyline([(x0, y_topo_dados), (x0 + larg_tot, y_topo_dados), (x0 + larg_tot, y_cur), (x0, y_cur)], close=True, dxfattribs={"layer": "ARQ_TABELA_BORDAS"})
    msp.add_lwpolyline([(x0, y_cur), (x0 + larg_tot, y_cur), (x0 + larg_tot, y_cur - h_rod), (x0, y_cur - h_rod)], close=True, dxfattribs={"layer": "ARQ_TABELA_BORDAS"})
    msp.add_text(rodape, dxfattribs={"layer": "ARQ_TABELA_TITULO", "height": 0.12 * s}).set_placement((x0 + 0.15 * s, y_cur - 0.25 * s))

    return larg_tot


def exportar_quadro_esquadrias_dxf(
    esquadrias: list[dict],
    tipo_quadro: str = "ambos",
    agrupar_iguais: bool = False,
    incluir_obs: bool = True,
    escala_tabela: float = 1.0,
    incluir_fundo: bool = True,
    incluir_detalhes: bool = True,
    colunas_detalhes: int = 3,
    escala_detalhes: float = 1.0,
) -> bytes:
    """
    Gera arquivo DXF com o Quadro de Portas, Quadro de Janelas ou ambos lado a lado,
    e opcionalmente a prancha de elevações vetoriais cotadas em escala 1:1 (via motor_esquadrias.py).
    """
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    for layer, cor, lw in [
        ("ARQ_TABELA_BORDAS", 7, 35),
        ("ARQ_TABELA_LINHAS", 8, 13),
        ("ARQ_TABELA_TITULO", 2, 25),
        ("ARQ_TABELA_TEXTO", 7, 18),
        ("ARQ_TABELA_FUNDO", 253, 9),
    ]:
        if layer not in doc.layers:
            doc.layers.add(layer, color=cor, lineweight=lw)

    x_cursor = 0.0
    gap = 1.50 * max(0.20, float(escala_tabela))
    esqs_detalhe = []

    if tipo_quadro in ("Porta", "ambos"):
        cols_p, rows_p, tot_p = montar_dados_quadro_esquadrias(
            esquadrias, "Porta", agrupar_iguais=agrupar_iguais, incluir_obs=incluir_obs
        )
        larg_p = _desenhar_quadro_dxf(
            msp,
            x_cursor,
            0.0,
            "QUADRO DE PORTAS",
            cols_p,
            rows_p,
            f"TOTAL DE PORTAS: {tot_p} un.",
            escala=escala_tabela,
            incluir_fundo=incluir_fundo,
        )
        x_cursor += larg_p + gap
        esqs_detalhe.extend([e for e in esquadrias if e.get("ativa", True) and e.get("tipo") == "Porta"])

    if tipo_quadro in ("Janela", "ambos"):
        cols_j, rows_j, tot_j = montar_dados_quadro_esquadrias(
            esquadrias, "Janela", agrupar_iguais=agrupar_iguais, incluir_obs=incluir_obs
        )
        larg_j = _desenhar_quadro_dxf(
            msp,
            x_cursor,
            0.0,
            "QUADRO DE JANELAS",
            cols_j,
            rows_j,
            f"TOTAL DE JANELAS: {tot_j} un.",
            escala=escala_tabela,
            incluir_fundo=incluir_fundo,
        )
        x_cursor += larg_j + gap
        esqs_detalhe.extend([e for e in esquadrias if e.get("ativa", True) and e.get("tipo") == "Janela"])

    if incluir_detalhes and esqs_detalhe and mesq is not None:
        fn_det = getattr(mesq, "desenhar_prancha_detalhes_esquadrias_dxf", None)
        if callable(fn_det):
            titulo_det = (
                "DETALHAMENTO DE PORTAS"
                if tipo_quadro == "Porta"
                else ("DETALHAMENTO DE JANELAS" if tipo_quadro == "Janela" else "DETALHAMENTO DE ESQUADRIAS (PORTAS E JANELAS)")
            )
            fn_det(
                doc,
                msp,
                esqs_detalhe,
                x0=x_cursor,
                y0=0.0,
                titulo_prancha=titulo_det,
                agrupar_iguais=agrupar_iguais,
                colunas=max(1, int(colunas_detalhes)),
                escala=float(escala_detalhes),
            )

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")
