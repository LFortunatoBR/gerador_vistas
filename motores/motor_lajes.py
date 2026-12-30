"""
Motor Paramétrico de Lajes (Laje de Piso e Laje Superior) por Layers do DXF.

Responsabilidades:
- Sugestão automática de layers de Laje de Piso e Laje Superior
- Extração de polígonos fechados reais do DXF (LWPOLYLINE, POLYLINE, INSERT e loops de LINE)
- Controle de ativação/exclusão (ex.: casa térrea sem laje superior) e restrição estrita às layers
- Extrusão 3D com suporte a formas em L, U, polígonos côncavos e vãos/furos internos
- Recorte exato das lajes em cortes, vistas internas e fachadas 2D (dimensão real)
"""

import io
import math
import unicodedata
from shapely.geometry import LineString, Polygon, box
from shapely.ops import polygonize, triangulate, unary_union


def _norm_txt(s: str) -> str:
    n = unicodedata.normalize("NFKD", str(s or "")).encode("ASCII", "ignore").decode("ASCII")
    return n.upper().strip()


def sugerir_layers_laje(layers_disp: list[str], tipo: str = "piso") -> list[str]:
    """Sugere layers do DXF compatíveis com Laje de Piso (`tipo='piso'`) ou Laje Superior (`tipo='sup'`)."""
    excluir = ("COTA", "TEXT", "DIM", "HACH", "HIDR", "ESG", "ELET", "PORT", "JAN", "MOV")
    out = []
    for ly in layers_disp or []:
        ln = _norm_txt(ly)
        if any(ex in ln for ex in excluir):
            continue
        if tipo == "piso":
            if (
                ("LAJE" in ln and any(k in ln for k in ("PISO", "INF", "TERR", "BASE", "RADIER")))
                or "RADIER" in ln
                or "CONTRAPISO" in ln
                or "LAJE_PISO" in ln
            ):
                out.append(ly)
        else:
            if (
                ("LAJE" in ln and any(k in ln for k in ("SUP", "COBERT", "TETO", "FORRO", "2", "ACIMA")))
                or "LAJE_SUP" in ln
            ):
                out.append(ly)
    return out


def _pts_entidade_dxf(ent, escala: float):
    """Extrai (lista_pts_2d, eh_fechada) de uma entidade LWPOLYLINE, POLYLINE ou LINE."""
    tipo = ent.dxftype()
    if tipo == "LINE":
        p1 = ent.dxf.start
        p2 = ent.dxf.end
        return [(float(p1.x) * escala, float(p1.y) * escala), (float(p2.x) * escala, float(p2.y) * escala)], False

    if tipo == "LWPOLYLINE":
        pts = []
        try:
            import ezdxf.path as ezpath
            path = ezpath.make_path(ent)
            pts = [(float(p.x) * escala, float(p.y) * escala) for p in path.flattening(0.05)]
        except Exception:
            pts = [(float(p[0]) * escala, float(p[1]) * escala) for p in ent.get_points("xy")]
        fechada = bool(ent.closed) or (len(pts) >= 3 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 0.03)
        return pts, fechada

    if tipo == "POLYLINE":
        pts = [(float(v.dxf.location.x) * escala, float(v.dxf.location.y) * escala) for v in ent.vertices]
        fechada = bool(ent.is_closed) or (len(pts) >= 3 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 0.03)
        return pts, fechada

    return [], False


def _iterar_poligonos_sh(geom):
    if geom is None or geom.is_empty:
        return
    if geom.geom_type == "Polygon":
        yield geom
    elif geom.geom_type in ("MultiPolygon", "GeometryCollection"):
        for g in geom.geoms:
            yield from _iterar_poligonos_sh(g)


def _limpar_coords_anel(coords) -> list[tuple[float, float]]:
    pts = [(round(float(x), 4), round(float(y), 4)) for x, y in coords]
    out = []
    for p in pts:
        if not out or math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) > 1e-4:
            out.append(p)
    if len(out) >= 3 and math.hypot(out[0][0] - out[-1][0], out[0][1] - out[-1][1]) > 1e-4:
        out.append(out[0])
    return out


_CODIGOS_BINARIOS_DXF = frozenset({310, 311, 312, 313, 314, 315, 316, 317, 318, 319, 1004})
_SECOES_IGNORAR_DXF = frozenset({"THUMBNAILIMAGE", "ACDSDATA"})


def _decodificar_dxf_texto(dxf_bytes: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return dxf_bytes.decode(enc)
        except Exception:
            continue
    return dxf_bytes.decode("latin-1", errors="replace")


def _sanitizar_dxf_ascii(dxf_bytes: bytes) -> str:
    """
    Remove seções binárias desnecessárias (THUMBNAILIMAGE, ACDSDATA) e neutraliza tags
    binárias corrompidas (códigos 310..319 e 1004) que causam `Invalid binary data` no ezdxf.
    """
    texto = _decodificar_dxf_texto(dxf_bytes).replace("\r\n", "\n").replace("\r", "\n")
    linhas = texto.split("\n")
    n = len(linhas)
    out: list[str] = []
    i = 0
    pulando_secao = False

    while i + 1 < n:
        cod_str = linhas[i].strip()
        val_str = linhas[i + 1]
        i += 2

        try:
            cod = int(cod_str)
        except ValueError:
            if not pulando_secao:
                out.append(cod_str)
                out.append(val_str)
            continue

        val_up = val_str.strip().upper()
        if pulando_secao:
            if cod == 0 and val_up == "ENDSEC":
                pulando_secao = False
            continue

        if cod == 0 and val_up == "SECTION" and (i + 1 < n):
            prox_cod = linhas[i].strip()
            prox_val = linhas[i + 1].strip().upper()
            if prox_cod == "2" and prox_val in _SECOES_IGNORAR_DXF:
                pulando_secao = True
                i += 2
                continue

        if cod in _CODIGOS_BINARIOS_DXF:
            v_hex = val_str.strip()
            if not v_hex or (len(v_hex) % 2 != 0) or any(ch not in "0123456789abcdefABCDEF" for ch in v_hex):
                val_str = ""

        out.append(cod_str)
        out.append(val_str)

    return "\n".join(out) + "\n"


def _ler_dxf_resiliente(dxf_bytes: bytes):
    """
    Abre bytes de um arquivo DXF de forma resiliente (tolerando dados binários/proxy corrompidos):
    1) `ezdxf.recover.read(BytesIO)` (leitor tolerante oficial)
    2) `ezdxf.read(StringIO)` padrão
    3) Sanitização de chunks binários (310..319 / 1004 / THUMBNAILIMAGE / ACDSDATA) + recover/read
    """
    if not dxf_bytes:
        return None
    import ezdxf

    # 1. Tenta ezdxf.recover.read diretamente nos bytes
    try:
        from ezdxf import recover as _ez_recover
        doc, _ = _ez_recover.read(io.BytesIO(dxf_bytes))
        if doc is not None:
            return doc
    except Exception:
        pass

    # 2. Tenta leitura padrão ASCII
    try:
        texto_raw = _decodificar_dxf_texto(dxf_bytes)
        return ezdxf.read(io.StringIO(texto_raw))
    except Exception:
        pass

    # 3. Sanitiza chunks binários / THUMBNAILIMAGE / ACDSDATA e re-tenta
    try:
        texto_limpo = _sanitizar_dxf_ascii(dxf_bytes)
        try:
            from ezdxf import recover as _ez_recover
            doc, _ = _ez_recover.read(io.BytesIO(texto_limpo.encode("utf-8", errors="ignore")))
            if doc is not None:
                return doc
        except Exception:
            pass
        return ezdxf.read(io.StringIO(texto_limpo))
    except Exception:
        return None


def _extrair_entidades_laje_fallback_ascii(dxf_bytes: bytes, alvo_norm: set[str], escala: float):
    """Fallback em Python puro caso um DXF muito corrompido falhe no ezdxf."""
    texto = _decodificar_dxf_texto(dxf_bytes).replace("\r\n", "\n").replace("\r", "\n")
    linhas = texto.split("\n")
    n = len(linhas)
    i = 0
    em_entities = False
    ent_tipo = None
    ent_layer = ""
    pts_lw: list[tuple[float, float]] = []
    cur_x = None
    flag_70 = 0
    ln_x1 = ln_y1 = ln_x2 = ln_y2 = None

    polys_fb: list[tuple[Polygon, str]] = []
    segs_fb: list[LineString] = []

    def _flush():
        if not ent_tipo or _norm_txt(ent_layer) not in alvo_norm:
            return
        if ent_tipo == "LWPOLYLINE" and len(pts_lw) >= 2:
            fech = bool(flag_70 & 1) or (len(pts_lw) >= 3 and math.hypot(pts_lw[0][0] - pts_lw[-1][0], pts_lw[0][1] - pts_lw[-1][1]) < 0.03)
            if fech and len(pts_lw) >= 3:
                try:
                    p = Polygon(pts_lw).buffer(0)
                    for sp in _iterar_poligonos_sh(p):
                        if sp.area >= 0.05:
                            polys_fb.append((sp, ent_layer))
                except Exception:
                    pass
            else:
                for k in range(len(pts_lw) - 1):
                    if math.hypot(pts_lw[k + 1][0] - pts_lw[k][0], pts_lw[k + 1][1] - pts_lw[k][1]) >= 0.01:
                        segs_fb.append(LineString([pts_lw[k], pts_lw[k + 1]]))
        elif ent_tipo == "LINE" and None not in (ln_x1, ln_y1, ln_x2, ln_y2):
            p1, p2 = (ln_x1 * escala, ln_y1 * escala), (ln_x2 * escala, ln_y2 * escala)
            if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) >= 0.01:
                segs_fb.append(LineString([p1, p2]))

    while i + 1 < n:
        c_s = linhas[i].strip()
        v_s = linhas[i + 1].strip()
        i += 2
        if not em_entities:
            if c_s == "2" and v_s.upper() == "ENTITIES":
                em_entities = True
            continue
        if c_s == "0":
            _flush()
            if v_s.upper() == "ENDSEC":
                break
            ent_tipo = v_s.upper()
            ent_layer = ""
            pts_lw = []
            cur_x = None
            flag_70 = 0
            ln_x1 = ln_y1 = ln_x2 = ln_y2 = None
        elif c_s == "8":
            ent_layer = v_s
        elif ent_tipo == "LWPOLYLINE":
            if c_s == "70":
                try:
                    flag_70 = int(v_s)
                except ValueError:
                    pass
            elif c_s == "10":
                try:
                    cur_x = float(v_s) * escala
                except ValueError:
                    cur_x = None
            elif c_s == "20" and cur_x is not None:
                try:
                    pts_lw.append((cur_x, float(v_s) * escala))
                except ValueError:
                    pass
                cur_x = None
        elif ent_tipo == "LINE":
            try:
                if c_s == "10": ln_x1 = float(v_s)
                elif c_s == "20": ln_y1 = float(v_s)
                elif c_s == "11": ln_x2 = float(v_s)
                elif c_s == "21": ln_y2 = float(v_s)
            except ValueError:
                pass
    _flush()
    return polys_fb, segs_fb


def extrair_poligonos_laje_dxf(
    dxf_bytes: bytes,
    layers_alvo: list[str],
    escala: float = 1.0,
    prefixo_id: str = "LP",
    doc_precarregado=None,
) -> list[dict]:
    """
    Lê todas as polilinhas fechadas (e contornos fechados formados por LINEs) nas layers especificadas
    do DXF e retorna a lista normalizada de lajes com suas dimensões reais.
    """
    if (not dxf_bytes and doc_precarregado is None) or not layers_alvo:
        return []

    alvo_norm = {_norm_txt(ly) for ly in layers_alvo if ly}
    if not alvo_norm:
        return []

    doc = doc_precarregado if doc_precarregado is not None else _ler_dxf_resiliente(dxf_bytes)
    polys_brutos: list[tuple[Polygon, str]] = []
    segs_abertos: list[LineString] = []
    layer_abertos = layers_alvo[0]

    if doc is None:
        polys_brutos, segs_abertos = _extrair_entidades_laje_fallback_ascii(dxf_bytes, alvo_norm, escala)
        msp = []
    else:
        msp = doc.modelspace()



    def _coletar_entidade(ent, layer_herdado: str | None = None):
        nonlocal layer_abertos
        tipo = ent.dxftype()
        if tipo == "INSERT":
            ly_ins = str(ent.dxf.layer)
            try:
                for ve in ent.virtual_entities():
                    _coletar_entidade(ve, layer_herdado=ly_ins)
            except Exception:
                pass
            return

        ly = str(getattr(ent.dxf, "layer", "") or "")
        if ly == "0" and layer_herdado:
            ly = layer_herdado
        if _norm_txt(ly) not in alvo_norm:
            return

        pts, fechada = _pts_entidade_dxf(ent, escala)
        if len(pts) < 2:
            return
        if fechada and len(pts) >= 3:
            try:
                p = Polygon(pts).buffer(0)
                for sp in _iterar_poligonos_sh(p):
                    if sp.area >= 0.05:
                        polys_brutos.append((sp, ly))
            except Exception:
                pass
        else:
            layer_abertos = ly
            for i in range(len(pts) - 1):
                if math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) >= 0.01:
                    segs_abertos.append(LineString([pts[i], pts[i + 1]]))

    for ent in msp:
        _coletar_entidade(ent)

    if segs_abertos:
        try:
            rede = unary_union(segs_abertos)
            for p_pol in polygonize(rede):
                p_ok = p_pol.buffer(0)
                for sp in _iterar_poligonos_sh(p_ok):
                    if sp.area >= 0.05:
                        polys_brutos.append((sp, layer_abertos))
        except Exception:
            pass

    if not polys_brutos:
        return []

    # Agrupa/une polígonos sobrepostos preservando furos internos reais (ex.: pátios ou vazios)
    layer_ref = polys_brutos[0][1]
    try:
        unidos = unary_union([p for p, _ in polys_brutos]).buffer(0)
    except Exception:
        unidos = polys_brutos[0][0]

    resultado = []
    polys_finais = sorted(list(_iterar_poligonos_sh(unidos)), key=lambda p: -p.area)
    for idx, poly in enumerate(polys_finais, start=1):
        if poly.area < 0.05:
            continue
        ext = _limpar_coords_anel(poly.exterior.coords)
        if len(ext) < 4:
            continue
        furos = []
        for interior in poly.interiors:
            ci = _limpar_coords_anel(interior.coords)
            if len(ci) >= 4:
                furos.append(ci)
        bx0, by0, bx1, by1 = poly.bounds
        resultado.append(
            {
                "id": f"{prefixo_id}{idx:02d}",
                "ativo": True,
                "layer": layer_ref,
                "area": round(float(poly.area), 2),
                "bounds": [round(float(bx0), 4), round(float(by0), 4), round(float(bx1), 4), round(float(by1), 4)],
                "poligono": ext,
                "furos": furos,
            }
        )
    return resultado


def extrair_lajes_do_dxf(
    dxf_bytes: bytes,
    layers_piso: list[str],
    layers_sup: list[str],
    escala: float = 1.0,
) -> tuple[list[dict], list[dict]]:
    """Extrai simultaneamente as lajes de piso e lajes superiores lendo o DXF apenas uma vez."""
    if not dxf_bytes or (not layers_piso and not layers_sup):
        return [], []
    doc = _ler_dxf_resiliente(dxf_bytes)
    lp = extrair_poligonos_laje_dxf(dxf_bytes, layers_piso, escala=escala, prefixo_id="LP", doc_precarregado=doc) if layers_piso else []
    ls = extrair_poligonos_laje_dxf(dxf_bytes, layers_sup, escala=escala, prefixo_id="LS", doc_precarregado=doc) if layers_sup else []
    return lp, ls


def _laje_dict_para_polygon(laje: dict) -> Polygon | None:
    pts = laje.get("poligono") or []
    if len(pts) < 3:
        b = laje.get("bounds")
        if b and len(b) == 4:
            return box(float(b[0]), float(b[1]), float(b[2]), float(b[3]))
        return None
    furos = [f for f in (laje.get("furos") or []) if len(f) >= 3]
    try:
        poly = Polygon(pts, holes=furos).buffer(0)
        return poly if (not poly.is_empty and poly.area >= 0.01) else None
    except Exception:
        try:
            poly = Polygon(pts).buffer(0)
            return poly if (not poly.is_empty and poly.area >= 0.01) else None
        except Exception:
            return None




def aplicar_recortes_laje(lajes_lista: list[dict], recortes_polys: list) -> list[dict]:
    """
    Subtrai polígonos de recorte (ex.: vãos de escadas e rampas entre pavimentos)
    das lajes ativas, preservando furos internos (`furos`) e recalculando a área real.
    Funciona tanto em lajes extraídas de layers DXF quanto na laje de fallback geral.
    """
    if not lajes_lista or not recortes_polys:
        return lajes_lista

    rec_validos = []
    for rp in recortes_polys:
        if rp is None:
            continue
        try:
            pg = rp if hasattr(rp, "geom_type") else Polygon(rp)
            pg = pg.buffer(0)
            if not pg.is_empty and pg.area >= 0.05:
                rec_validos.append(pg)
        except Exception:
            continue

    if not rec_validos:
        return lajes_lista

    try:
        uniao_rec = unary_union(rec_validos).buffer(0)
    except Exception:
        return lajes_lista

    saida: list[dict] = []
    for lj in lajes_lista:
        if not lj.get("ativo", True):
            continue
        poly = _laje_dict_para_polygon(lj)
        if poly is None:
            saida.append(lj)
            continue
        try:
            if not poly.intersects(uniao_rec):
                saida.append(lj)
                continue
            diff = poly.difference(uniao_rec).buffer(0)
        except Exception:
            saida.append(lj)
            continue

        for idx_p, sp in enumerate(_iterar_poligonos_sh(diff), start=1):
            if sp.area < 0.04:
                continue
            ext = _limpar_coords_anel(sp.exterior.coords)
            if len(ext) < 4:
                continue
            furos = []
            for intr in sp.interiors:
                ci = _limpar_coords_anel(intr.coords)
                if len(ci) >= 4:
                    furos.append(ci)
            bx0, by0, bx1, by1 = sp.bounds
            novo_lj = dict(lj)
            if idx_p > 1:
                novo_lj["id"] = f"{lj.get('id', 'LS')}_{idx_p}"
            novo_lj["area"] = round(float(sp.area), 2)
            novo_lj["bounds"] = [round(float(bx0), 4), round(float(by0), 4), round(float(bx1), 4), round(float(by1), 4)]
            novo_lj["poligono"] = ext
            novo_lj["furos"] = furos
            # Uma vez recortada, deixa de ser fallback genérico para que os cortes 2D mostrem o vão real!
            novo_lj["eh_fallback"] = False
            novo_lj["recortada_por_vao"] = True
            saida.append(novo_lj)

    return saida


def obter_poligonos_laje_ativos(dados: dict, cfg_global: dict, tipo: str = "piso") -> list[dict]:
    """
    Retorna a lista de polígonos de laje a desenhar no 3D/2D/IFC:
    - Se `tem_laje_piso` / `tem_laje_sup` for False -> retorna [] (laje excluída).
    - Se houver polígonos extraídos das layers mapeadas -> usa SOMENTE eles (dimensão real).
    - Se uma layer foi mapeada ou `restringir_lajes_a_layers=True`, nunca gera retângulo genérico.
    - Caso contrário (projeto legado sem layer de laje mapeada) -> fallback para `bounds_gerais`.
    """
    eh_piso = tipo == "piso"
    chave_flag = "tem_laje_piso" if eh_piso else "tem_laje_sup"
    chave_lista = "lajes_piso" if eh_piso else "lajes_sup"
    chave_layer = "laje_piso" if eh_piso else "laje_sup"

    if not bool(cfg_global.get(chave_flag, True)):
        return []

    cadastradas = [lj for lj in dados.get(chave_lista, []) if lj.get("ativo", True)]
    if cadastradas:
        res_lajes = cadastradas
    else:
        mapa_ly = (cfg_global.get("entrada_dxf") or {}).get("mapa_layers") or {}
        layer_mapeada = bool(mapa_ly.get(chave_layer))
        restringir = bool(cfg_global.get("restringir_lajes_a_layers", False))
        if layer_mapeada or restringir:
            return []

        b = dados.get("bounds_gerais")
        if not b or len(b) != 4:
            return []
        bx0, by0, bx1, by1 = float(b[0]) - 0.15, float(b[1]) - 0.15, float(b[2]) + 0.15, float(b[3]) + 0.15
        res_lajes = [
            {
                "id": "LP_GERAL" if eh_piso else "LS_GERAL",
                "ativo": True,
                "layer": "(Perímetro Geral)",
                "area": round(max(0.0, (bx1 - bx0) * (by1 - by0)), 2),
                "bounds": [round(bx0, 4), round(by0, 4), round(bx1, 4), round(by1, 4)],
                "poligono": [(bx0, by0), (bx1, by0), (bx1, by1), (bx0, by1), (bx0, by0)],
                "furos": [],
                "eh_fallback": True,
            }
        ]

    # Aplica automaticamente recortes na Laje Superior gerados por Escadas (incl. Marinheiro/Espiral) e Rampas
    if not eh_piso and (dados.get("escadas") or dados.get("rampas")):
        try:
            from motores import motor_elementos_especiais as _mesp_rec
            if hasattr(_mesp_rec, "obter_poligonos_recorte_laje_superior"):
                recs = _mesp_rec.obter_poligonos_recorte_laje_superior(dados, cfg_global)
                if recs:
                    res_lajes = aplicar_recortes_laje(res_lajes, [r["polygon"] for r in recs if r.get("polygon") is not None])
        except Exception:
            pass

    return res_lajes


# ==============================================================================
# EXTRUSÃO 3D SEGURA PARA POLÍGONOS REAIS (RETÂNGULOS, L, U E COM FUROS)
# ==============================================================================

def _extrusao_poligono_3d(poly: Polygon, z0: float, z1: float):
    """
    Extruda um polígono arbitrário (inclusive côncavo em L/U ou com furos internos) em prismas 3D válidos.
    Retângulos simples (4 vértices sem furos) geram apenas 8 vértices / 6 quads (vértices mínimos).
    """
    if poly is None or poly.is_empty or z1 <= z0 + 1e-4:
        return [], []

    ext = list(poly.exterior.coords)
    if len(ext) >= 4 and math.hypot(ext[0][0] - ext[-1][0], ext[0][1] - ext[-1][1]) < 1e-5:
        ext = ext[:-1]

    # Caso rápido ótimo: quadrilátero simples convexo sem furos -> 8 vértices, 6 quads
    if len(ext) == 4 and not poly.interiors and poly.equals_exact(poly.convex_hull, 1e-3):
        verts = [(float(p[0]), float(p[1]), float(z0)) for p in ext]
        verts += [(float(p[0]), float(p[1]), float(z1)) for p in ext]
        quads = [
            (0, 3, 2, 1),
            (4, 5, 6, 7),
            (0, 1, 5, 4),
            (2, 3, 7, 6),
            (1, 2, 6, 5),
            (3, 0, 4, 7),
        ]
        return verts, quads

    verts: list[tuple[float, float, float]] = []
    quads: list[tuple[int, int, int, int]] = []

    # 1. Faces laterais externas + internas (furos)
    aneis = [list(poly.exterior.coords)] + [list(h.coords) for h in poly.interiors]
    for anel in aneis:
        pts_a = anel[:-1] if (len(anel) >= 4 and math.hypot(anel[0][0] - anel[-1][0], anel[0][1] - anel[-1][1]) < 1e-5) else anel
        n = len(pts_a)
        if n < 3:
            continue
        off = len(verts)
        for x, y in pts_a:
            verts.append((float(x), float(y), float(z0)))
        for x, y in pts_a:
            verts.append((float(x), float(y), float(z1)))
        for i in range(n):
            j = (i + 1) % n
            quads.append((off + i, off + j, off + n + j, off + n + i))

    # 2. Tampas inferior e superior por triangulação recortada estritamente dentro do polígono
    try:
        tris_raw = triangulate(poly)
    except Exception:
        tris_raw = []

    for tri in tris_raw:
        if tri.area < 1e-5:
            continue
        try:
            inter = tri.intersection(poly)
        except Exception:
            continue
        for sp in _iterar_poligonos_sh(inter):
            if sp.area < 1e-5:
                continue
            cs = list(sp.exterior.coords)
            if len(cs) >= 4 and math.hypot(cs[0][0] - cs[-1][0], cs[0][1] - cs[-1][1]) < 1e-5:
                cs = cs[:-1]
            if len(cs) == 3:
                off = len(verts)
                for x, y in cs:
                    verts.append((float(x), float(y), float(z1)))
                quads.append((off, off + 1, off + 2, off + 2))
                off_b = len(verts)
                for x, y in cs:
                    verts.append((float(x), float(y), float(z0)))
                quads.append((off_b, off_b + 2, off_b + 1, off_b + 1))
            elif len(cs) >= 4:
                # Sub-polígono convexo (interseção de triângulo com polígono) -> fan do vértice 0
                off = len(verts)
                for x, y in cs:
                    verts.append((float(x), float(y), float(z1)))
                for k in range(1, len(cs) - 1):
                    quads.append((off, off + k, off + k + 1, off + k + 1))
                off_b = len(verts)
                for x, y in cs:
                    verts.append((float(x), float(y), float(z0)))
                for k in range(1, len(cs) - 1):
                    quads.append((off_b, off_b + k + 1, off_b + k, off_b + k))

    return verts, quads


def gerar_malhas_3d_laje(lajes_lista: list[dict], z0: float, z1: float) -> list[tuple]:
    """Converte todos os polígonos ativos de uma laje em prismas 3D `(verts, quads)`."""
    out = []
    if z1 <= z0 + 1e-4:
        return out
    for lj in lajes_lista or []:
        if not lj.get("ativo", True):
            continue
        poly = _laje_dict_para_polygon(lj)
        if poly is None:
            continue
        for sp in _iterar_poligonos_sh(poly):
            v, q = _extrusao_poligono_3d(sp, z0, z1)
            if v and q:
                out.append((v, q))
    return out


# ==============================================================================
# PROJEÇÃO / RECORTE REAL DA LAJE EM CORTES, VISTAS INTERNAS E FACHADAS 2D
# ==============================================================================

def _unir_intervalos(intervalos: list[tuple[float, float]], tol: float = 0.015) -> list[tuple[float, float]]:
    if not intervalos:
        return []
    ord_i = sorted((min(a, b), max(a, b)) for a, b in intervalos if abs(b - a) >= 0.02)
    if not ord_i:
        return []
    res = [ord_i[0]]
    for a, b in ord_i[1:]:
        pa, pb = res[-1]
        if a <= pb + tol:
            res[-1] = (pa, max(pb, b))
        else:
            res.append((a, b))
    return res


def calcular_trechos_laje_no_plano(
    lajes_lista: list[dict],
    x1: float,
    y1: float,
    tx: float,
    ty: float,
    nx: float,
    ny: float,
    L_plano: float,
    profundidade: float,
    eh_fachada: bool = False,
    eh_vista_interna: bool = False,
    u_edif_min: float = 0.0,
    u_edif_max: float | None = None,
) -> list[tuple[float, float]]:
    """
    Calcula os trechos reais `[(ua, ub), ...]` ao longo do eixo horizontal `u` do corte/vista/fachada
    onde a laje realmente existe.
    - Para corte (`not eh_fachada and not eh_vista_interna`): interseciona exatamente a linha de corte v = 0
      com o polígono real da laje (mostrando vãos/pátios/recuos exatamente como no projeto).
    - Para vistas internas e fachadas: projeta a parte do polígono dentro de `0 <= v <= profundidade`.
    """
    if not lajes_lista:
        return []

    u_lim_max = L_plano if u_edif_max is None else float(u_edif_max)
    # Fallback de retângulo genérico mantém o comportamento anterior alinhado a [u_edif_min, u_lim_max]
    if len(lajes_lista) == 1 and lajes_lista[0].get("eh_fallback"):
        return [(u_edif_min, u_lim_max)] if (u_lim_max - u_edif_min) >= 0.02 else []

    def _proj_u(px, py):
        return (px - x1) * tx + (py - y1) * ty

    intervalos: list[tuple[float, float]] = []

    if (not eh_fachada) and (not eh_vista_interna):
        # Corte ortogonal na linha v = 0
        linha_corte = LineString([(x1, y1), (x1 + L_plano * tx, y1 + L_plano * ty)])
        for lj in lajes_lista:
            poly = _laje_dict_para_polygon(lj)
            if poly is None:
                continue
            try:
                inter = poly.intersection(linha_corte)
            except Exception:
                continue
            if inter.is_empty:
                continue
            geoms = [inter] if inter.geom_type == "LineString" else list(getattr(inter, "geoms", []))
            for g in geoms:
                if g.geom_type == "LineString" and g.length >= 0.02:
                    us = [_proj_u(c[0], c[1]) for c in g.coords]
                    ua, ub = max(0.0, min(us)), min(L_plano, max(us))
                    if ub - ua >= 0.02:
                        intervalos.append((ua, ub))
    else:
        # Faixa de visão [0, L_plano] x [0, profundidade]
        c0 = (x1, y1)
        c1 = (x1 + L_plano * tx, y1 + L_plano * ty)
        c2 = (c1[0] + profundidade * nx, c1[1] + profundidade * ny)
        c3 = (c0[0] + profundidade * nx, c0[1] + profundidade * ny)
        faixa_vis = Polygon([c0, c1, c2, c3]).buffer(0)

        for lj in lajes_lista:
            poly = _laje_dict_para_polygon(lj)
            if poly is None:
                continue
            try:
                inter = poly.intersection(faixa_vis)
            except Exception:
                continue
            for sp in _iterar_poligonos_sh(inter):
                if sp.area < 0.01:
                    continue
                us = [_proj_u(c[0], c[1]) for c in sp.exterior.coords]
                ua, ub = max(0.0, min(us)), min(L_plano, max(us))
                if ub - ua >= 0.02:
                    intervalos.append((ua, ub))

    return _unir_intervalos(intervalos)
