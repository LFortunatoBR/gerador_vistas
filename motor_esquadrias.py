import base64
import html
import re

# ==============================================================================
# CATÁLOGO DE ESQUADRIAS (PORTAS E JANELAS)
# ==============================================================================

OPCOES_TIPOLOGIA_PORTA = [
    "Abrir (1 Folha)",
    "Abrir Dupla (2 Folhas)",
    "Pivotante (1 Folha)",
    "Correr (1 Folha)",
    "Correr (2 Folhas)",
    "Correr (3 Folhas)",
    "Correr (4 Folhas)",
    "Camarão / Articulada",
]

OPCOES_TIPOLOGIA_JANELA = [
    "Abrir (1 Folha)",
    "Abrir (2 Folhas)",
    "Correr (1 Folha)",
    "Correr (2 Folhas)",
    "Correr (3 Folhas)",
    "Correr (4 Folhas)",
    "Basculante (1 Módulo)",
    "Basculante (2 Módulos)",
    "Maxim-Ar (1 Folha)",
    "Guilhotina (2 Folhas)",
    "Mista (2 Abrir Madeira + 2 Guilhotina)",
    "Fixa / Pano de Vidro",
    "Pano de Vidro c/ Montantes",
]

OPCOES_TIPOLOGIA_TODAS = list(dict.fromkeys(OPCOES_TIPOLOGIA_PORTA + OPCOES_TIPOLOGIA_JANELA))

OPCOES_MATERIAL_PORTA = [
    "Madeira Lisa",
    "Madeira c/ Veneziana",
    "Madeira + Vidro",
    "Vidro Temperado",
    "Alumínio + Vidro",
    "Alumínio c/ Veneziana",
    "Ferro / Aço + Vidro",
    "PVC",
]

OPCOES_MATERIAL_JANELA = [
    "Alumínio + Vidro",
    "Alumínio c/ Veneziana",
    "Vidro Temperado",
    "Madeira c/ Veneziana",
    "Madeira + Vidro",
    "Madeira Lisa",
    "Ferro / Aço + Vidro",
    "PVC",
]

OPCOES_MATERIAL_TODAS = list(dict.fromkeys(OPCOES_MATERIAL_PORTA + OPCOES_MATERIAL_JANELA))

OPCOES_SENTIDO_ABERTURA = [
    "Direita",
    "Esquerda",
    "Simétrico / Central",
]

_MARCO_PORTA = 0.045
_MARCO_JANELA = 0.035
_QUADRO_FOLHA_PORTA = 0.075
_QUADRO_FOLHA_JANELA = 0.045


def opcoes_tipologia_por_tipo(tipo: str) -> list[str]:
    return OPCOES_TIPOLOGIA_PORTA if str(tipo) == "Porta" else OPCOES_TIPOLOGIA_JANELA


def opcoes_material_por_tipo(tipo: str) -> list[str]:
    return OPCOES_MATERIAL_PORTA if str(tipo) == "Porta" else OPCOES_MATERIAL_JANELA


def _padrao_tipologia(esq: dict) -> str:
    eh_porta = str(esq.get("tipo", "Porta")) == "Porta"
    larg = float(esq.get("largura", 0.80 if eh_porta else 1.20))
    nome_b = str(esq.get("nome_bloco", "")).upper()
    if eh_porta:
        if "PIVOT" in nome_b:
            return "Pivotante (1 Folha)"
        if "CORR" in nome_b:
            return "Correr (4 Folhas)" if larg >= 2.8 else ("Correr (2 Folhas)" if larg >= 1.4 else "Correr (1 Folha)")
        if "DUPL" in nome_b or larg >= 1.50:
            return "Abrir Dupla (2 Folhas)"
        return "Abrir (1 Folha)"
    if any(k in nome_b for k in ("BASC", "BANH", "WC", "ALTA")):
        return "Basculante (1 Módulo)"
    if "GUILH" in nome_b:
        return "Guilhotina (2 Folhas)"
    if "FIX" in nome_b or "PANO" in nome_b:
        return "Fixa / Pano de Vidro"
    if larg >= 2.60:
        return "Correr (4 Folhas)"
    if larg >= 0.90:
        return "Correr (2 Folhas)"
    return "Maxim-Ar (1 Folha)"


def _padrao_material(esq: dict) -> str:
    eh_porta = str(esq.get("tipo", "Porta")) == "Porta"
    tip = str(esq.get("tipologia", ""))
    nome_b = str(esq.get("nome_bloco", "")).upper()
    if "Madeira" in tip:
        return "Madeira c/ Veneziana"
    if "Pano de Vidro" in tip or "VIDR" in nome_b:
        return "Vidro Temperado"
    if "VENEZ" in nome_b:
        return "Madeira c/ Veneziana" if eh_porta else "Alumínio c/ Veneziana"
    return "Madeira Lisa" if eh_porta else "Alumínio + Vidro"


def normalizar_esquadria_campos(esq: dict) -> dict:
    """Garante os novos campos tipológicos sem alterar nenhum campo existente."""
    eh_porta = str(esq.get("tipo", "Porta")) == "Porta"
    if not esq.get("tipologia"):
        esq["tipologia"] = _padrao_tipologia(esq)
    if not esq.get("material"):
        esq["material"] = _padrao_material(esq)
    if esq.get("sentido_abertura") not in OPCOES_SENTIDO_ABERTURA:
        esq["sentido_abertura"] = "Direita"
    esq["bandeira_fixa"] = bool(esq.get("bandeira_fixa", False))
    alt_b = float(esq.get("altura_bandeira", 0.35 if esq["bandeira_fixa"] else 0.0))
    if esq["bandeira_fixa"] and alt_b < 0.08:
        alt_b = 0.35
    esq["altura_bandeira"] = round(max(0.0, min(1.20, alt_b)), 3)
    if esq.get("obs_manual") is None:
        esq["obs_manual"] = ""
    if eh_porta:
        esq.setdefault("soleira", 0.02)
    else:
        esq.setdefault("peitoril", 1.00)
    return esq


def gerar_descricao_executiva(esq: dict) -> str:
    """Texto técnico para preencher automaticamente a coluna MATERIAL / OBS. das tabelas."""
    e = normalizar_esquadria_campos(dict(esq))
    partes = [f"{e['tipologia']} - {e['material']}"]
    if e.get("bandeira_fixa") and float(e.get("altura_bandeira", 0.0)) >= 0.08:
        partes.append(f"c/ band. {e['altura_bandeira']:.2f}m")
    obs_m = str(e.get("obs_manual", "")).strip()
    if obs_m:
        partes.append(obs_m)
    return " | ".join(partes)


def _chave_ordenacao_id(codigo: str) -> tuple[str, int, str]:
    m = re.match(r"^([A-Za-z]+)(\d+)$", str(codigo or "").strip())
    if m:
        return (m.group(1).upper(), int(m.group(2)), str(codigo))
    return (str(codigo).upper(), 999999, str(codigo))


# ==============================================================================
# GERADOR VETORIAL PARAMÉTRICO (FONTE ÚNICA: VISTAS, SVG E DXF 1:1)
# ==============================================================================

def _ret(x0: float, y0: float, x1: float, y1: float, cat: str, tracejado: bool = False) -> dict:
    return {"cat": cat, "pts": [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)], "tracejado": tracejado}


def _lin(p0: tuple[float, float], p1: tuple[float, float], cat: str, tracejado: bool = False) -> dict:
    return {"cat": cat, "pts": [p0, p1], "tracejado": tracejado}


def _seta_horizontal(xc: float, yc: float, comp: float, sentido: int, cat: str = "seta") -> list[dict]:
    meio = 0.5 * comp
    x_ini, x_fim = xc - sentido * meio, xc + sentido * meio
    cab = min(0.055, comp * 0.34)
    alt = cab * 0.55
    return [
        _lin((x_ini, yc), (x_fim, yc), cat),
        _lin((x_fim - sentido * cab, yc + alt), (x_fim, yc), cat),
        _lin((x_fim - sentido * cab, yc - alt), (x_fim, yc), cat),
    ]


def _seta_vertical(xc: float, yc: float, comp: float, sentido: int, cat: str = "seta") -> list[dict]:
    meio = 0.5 * comp
    y_ini, y_fim = yc - sentido * meio, yc + sentido * meio
    cab = min(0.055, comp * 0.34)
    larg = cab * 0.55
    return [
        _lin((xc, y_ini), (xc, y_fim), cat),
        _lin((xc - larg, y_fim - sentido * cab), (xc, y_fim), cat),
        _lin((xc + larg, y_fim - sentido * cab), (xc, y_fim), cat),
    ]


def _tracos_vidro(x0: float, y0: float, x1: float, y1: float) -> list[dict]:
    w, h = x1 - x0, y1 - y0
    if w < 0.08 or h < 0.08:
        return []
    cx, cy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
    d = min(w, h) * 0.28
    off = d * 0.28
    return [
        _lin((cx - d, cy - d * 0.65), (cx + d * 0.55, cy + d * 0.90), "vidro"),
        _lin((cx - d + off, cy - d * 0.90), (cx + d * 0.55 + off, cy + d * 0.65), "vidro"),
    ]


def _hachura_veneziana(x0: float, y0: float, x1: float, y1: float, passo: float = 0.048) -> list[dict]:
    segs = []
    if (x1 - x0) < 0.04 or (y1 - y0) < 0.06:
        return segs
    y = y0 + passo * 0.7
    while y < y1 - passo * 0.4:
        segs.append(_lin((x0, y), (x1, y), "veneziana"))
        y += passo
    return segs


def _preencher_painel_folha(
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    material: str,
    eh_porta: bool,
    forcar_vidro: bool = False,
    forcar_veneziana: bool = False,
    divisor_montantes: bool = False,
) -> list[dict]:
    segs = [_ret(x0, y0, x1, y1, "folha")]
    w, h = x1 - x0, y1 - y0
    if w < 0.08 or h < 0.08:
        return segs

    m_low = (material or "").lower()
    b_l = _QUADRO_FOLHA_PORTA if eh_porta else _QUADRO_FOLHA_JANELA
    b_b = b_l if not eh_porta else (0.14 if h >= 1.50 else b_l)
    b_t = b_l
    if w < b_l * 2.6:
        b_l = max(0.020, w * 0.14)
    if h < (b_b + b_t) * 1.35:
        b_b = b_t = max(0.020, h * 0.14)

    ix0, ix1 = x0 + b_l, x1 - b_l
    iy0, iy1 = y0 + b_b, y1 - b_t

    if forcar_veneziana:
        segs.append(_ret(ix0, iy0, ix1, iy1, "folha"))
        segs.extend(_hachura_veneziana(ix0 + 0.005, iy0 + 0.005, ix1 - 0.005, iy1 - 0.005, passo=0.045))
        return segs

    if forcar_vidro or ("vidro temperado" in m_low):
        if not forcar_vidro and "temperado" in m_low:
            segs.extend(_tracos_vidro(x0, y0, x1, y1))
        else:
            segs.append(_ret(ix0, iy0, ix1, iy1, "folha"))
            segs.extend(_tracos_vidro(ix0, iy0, ix1, iy1))
        if divisor_montantes:
            n_col = max(2, int(round((ix1 - ix0) / 0.55)))
            n_lin = max(2, int(round((iy1 - iy0) / 0.55)))
            for k in range(1, n_col):
                xk = ix0 + (ix1 - ix0) * (k / n_col)
                segs.append(_lin((xk, iy0), (xk, iy1), "folha"))
            for r in range(1, n_lin):
                yr = iy0 + (iy1 - iy0) * (r / n_lin)
                segs.append(_lin((ix0, yr), (ix1, yr), "folha"))
        return segs

    if "veneziana" in m_low:
        if eh_porta:
            ym = y0 + h * 0.44
            segs.append(_ret(ix0, iy0, ix1, ym - 0.025, "folha"))
            segs.append(_ret(ix0, ym + 0.025, ix1, iy1, "folha"))
            segs.extend(_hachura_veneziana(ix0 + 0.005, ym + 0.030, ix1 - 0.005, iy1 - 0.005, passo=0.048))
        else:
            segs.append(_ret(ix0, iy0, ix1, iy1, "folha"))
            segs.extend(_hachura_veneziana(ix0 + 0.005, iy0 + 0.005, ix1 - 0.005, iy1 - 0.005, passo=0.042))
        return segs

    if "vidro" in m_low:
        segs.append(_ret(ix0, iy0, ix1, iy1, "folha"))
        if eh_porta and h >= 1.50 and "madeira" in m_low:
            ym = y0 + h * 0.34
            segs.append(_ret(ix0, iy0, ix1, ym - 0.025, "folha"))
            segs.append(_ret(ix0, ym + 0.025, ix1, iy1, "folha"))
            segs.extend(_tracos_vidro(ix0, ym + 0.025, ix1, iy1))
        else:
            segs.extend(_tracos_vidro(ix0, iy0, ix1, iy1))
            if "ferro" in m_low or "aço" in m_low or "aco" in m_low:
                ym = 0.5 * (iy0 + iy1)
                segs.append(_lin((ix0, ym), (ix1, ym), "folha"))
                if (ix1 - ix0) >= 0.45:
                    xm = 0.5 * (ix0 + ix1)
                    segs.append(_lin((xm, iy0), (xm, iy1), "folha"))
        return segs

    if eh_porta and h >= 1.50:
        segs.append(_ret(x0 + 0.025, y0 + 0.025, x1 - 0.025, y1 - 0.025, "vidro"))
    elif not eh_porta:
        segs.append(_ret(ix0, iy0, ix1, iy1, "folha"))
    return segs


def _desenhar_macaneta_ou_puxador(x: float, y: float, lado_esq: bool, eh_porta: bool, tubular: bool) -> list[dict]:
    if eh_porta:
        if tubular:
            return [_ret(x - 0.012, y - 0.24, x + 0.012, y + 0.24, "ferragem")]
        dx = 0.085 if lado_esq else -0.085
        return [_ret(x - 0.018, y - 0.045, x + 0.018, y + 0.045, "ferragem"), _lin((x, y + 0.01), (x + dx, y + 0.01), "ferragem")]
    return [_ret(x - 0.010, y - 0.032, x + 0.010, y + 0.032, "ferragem")]


def _linhas_giro_folha(x0: float, y0: float, x1: float, y1: float, dobradica_na_esquerda: bool) -> list[dict]:
    ym = 0.5 * (y0 + y1)
    if dobradica_na_esquerda:
        return [_lin((x0, y0), (x1, ym), "movimento", True), _lin((x0, y1), (x1, ym), "movimento", True)]
    return [_lin((x1, y0), (x0, ym), "movimento", True), _lin((x1, y1), (x0, ym), "movimento", True)]


def gerar_geometria_esquadria_2d(esq: dict) -> dict:
    """
    Gera a geometria vetorial paramétrica em coordenadas locais:
    x em [0, largura], y em [0, altura] (topo da soleira = 0 p/ portas; peitoril = 0 p/ janelas).
    """
    e = normalizar_esquadria_campos(dict(esq))
    eh_porta = str(e.get("tipo", "Porta")) == "Porta"
    W = max(0.30, float(e.get("largura", 0.80 if eh_porta else 1.20)))
    H = max(0.30, float(e.get("altura", 2.10 if eh_porta else 1.20)))
    sol = float(e.get("soleira", 0.02)) if eh_porta else 0.0
    tip, mat, sentido = str(e["tipologia"]), str(e["material"]), str(e["sentido_abertura"])
    dobr_esq = sentido != "Esquerda"
    bandeira = bool(e["bandeira_fixa"]) and float(e["altura_bandeira"]) >= 0.08 and H >= 0.85
    h_band = min(H * 0.40, float(e["altura_bandeira"])) if bandeira else 0.0

    eh_temperado = "temperado" in mat.lower()
    m = (0.012 if eh_temperado else _MARCO_PORTA) if eh_porta else (0.015 if eh_temperado else _MARCO_JANELA)
    y_bot = 0.008 if eh_porta else m
    y_top_total = H - m
    x_l, x_r = m, W - m
    segs: list[dict] = []

    if eh_porta:
        if sol > 0.002:
            segs.append(_ret(0.0, -sol, W, 0.0, "piso"))
        segs.append(_lin((-0.14, 0.0), (W + 0.14, 0.0), "piso"))
    segs.append(_ret(0.0, 0.0, W, H, "marco"))

    if bandeira:
        y_div_b = y_top_total - h_band
        segs.append(_ret(x_l, y_div_b, x_r, y_top_total, "folha"))
        segs.extend(_tracos_vidro(x_l + 0.02, y_div_b + 0.02, x_r - 0.02, y_top_total - 0.02))
        y_top = y_div_b - m * 0.65
        segs.append(_ret(x_l, y_top, x_r, y_div_b, "marco"))
    else:
        y_top = y_top_total

    segs.append(_ret(x_l, y_bot, x_r, y_top, "marco"))
    wi, hi = max(0.10, x_r - x_l), max(0.10, y_top - y_bot)
    folhas_w: list[float] = []

    if tip == "Abrir (1 Folha)":
        folhas_w = [wi]
        segs.extend(_preencher_painel_folha(x_l, y_bot, x_r, y_top, mat, eh_porta))
        segs.extend(_linhas_giro_folha(x_l, y_bot, x_r, y_top, dobr_esq))
        xm_h = (x_r - 0.075) if dobr_esq else (x_l + 0.075)
        ym_h = (y_bot + 1.00) if (eh_porta and hi >= 1.50) else (y_bot + 0.45 * hi)
        segs.extend(_desenhar_macaneta_ou_puxador(xm_h, ym_h, not dobr_esq, eh_porta, eh_temperado))

    elif tip in ("Abrir Dupla (2 Folhas)", "Abrir (2 Folhas)"):
        wf = wi / 2.0
        folhas_w = [wf, wf]
        segs.extend(_preencher_painel_folha(x_l, y_bot, x_l + wf, y_top, mat, eh_porta))
        segs.extend(_linhas_giro_folha(x_l, y_bot, x_l + wf, y_top, True))
        segs.extend(_preencher_painel_folha(x_l + wf, y_bot, x_r, y_top, mat, eh_porta))
        segs.extend(_linhas_giro_folha(x_l + wf, y_bot, x_r, y_top, False))
        ym_h = (y_bot + 1.00) if (eh_porta and hi >= 1.50) else (y_bot + 0.45 * hi)
        segs.extend(_desenhar_macaneta_ou_puxador(x_l + wf - 0.06, ym_h, False, eh_porta, eh_temperado))
        segs.extend(_desenhar_macaneta_ou_puxador(x_l + wf + 0.06, ym_h, True, eh_porta, eh_temperado))

    elif tip == "Pivotante (1 Folha)":
        folhas_w = [wi]
        segs.extend(_preencher_painel_folha(x_l, y_bot, x_r, y_top, mat, eh_porta=True))
        px = (x_l + wi * 0.22) if dobr_esq else (x_r - wi * 0.22)
        ym = 0.5 * (y_bot + y_top)
        segs.append(_lin((px, y_bot), (px, y_top), "movimento", True))
        x_borda = x_r if dobr_esq else x_l
        segs.extend([_lin((px, y_bot), (x_borda, ym), "movimento", True), _lin((px, y_top), (x_borda, ym), "movimento", True)])
        segs.extend(_desenhar_macaneta_ou_puxador((x_r - 0.09) if dobr_esq else (x_l + 0.09), y_bot + 1.05, not dobr_esq, True, True))

    elif tip == "Correr (1 Folha)":
        folhas_w = [wi]
        segs.extend(_preencher_painel_folha(x_l, y_bot, x_r, y_top, mat, eh_porta))
        ym = y_bot + 0.50 * hi
        segs.extend(_seta_horizontal(0.5 * (x_l + x_r), ym, min(0.45, wi * 0.52), 1 if dobr_esq else -1))
        xm_h = (x_l + 0.07) if dobr_esq else (x_r - 0.07)
        segs.extend(_desenhar_macaneta_ou_puxador(xm_h, (y_bot + 1.00 if eh_porta and hi >= 1.50 else ym), dobr_esq, eh_porta, True))

    elif tip in ("Correr (2 Folhas)", "Correr (3 Folhas)", "Correr (4 Folhas)"):
        n_f = 2 if "2" in tip else (3 if "3" in tip else 4)
        wf = wi / float(n_f)
        folhas_w = [wf] * n_f
        ym = y_bot + 0.50 * hi
        for k in range(n_f):
            fx0 = x_l + k * wf
            fx1 = fx0 + wf
            segs.extend(_preencher_painel_folha(fx0, y_bot, fx1, y_top, mat, eh_porta))
            comp_s = min(0.32, wf * 0.48)
            if n_f == 2:
                segs.extend(_seta_horizontal(0.5 * (fx0 + fx1), ym, comp_s, (1 if k == 0 else -1) * (1 if dobr_esq else -1)))
            elif n_f == 3:
                if k == 0:
                    segs.extend(_seta_horizontal(0.5 * (fx0 + fx1), ym, comp_s, 1))
                elif k == 2:
                    segs.extend(_seta_horizontal(0.5 * (fx0 + fx1), ym, comp_s, -1))
                else:
                    segs.extend(_seta_horizontal(0.5 * (fx0 + fx1), ym + 0.04, comp_s * 0.85, 1))
                    segs.extend(_seta_horizontal(0.5 * (fx0 + fx1), ym - 0.04, comp_s * 0.85, -1))
            else:
                if k == 1:
                    segs.extend(_seta_horizontal(0.5 * (fx0 + fx1), ym, comp_s, -1))
                elif k == 2:
                    segs.extend(_seta_horizontal(0.5 * (fx0 + fx1), ym, comp_s, 1))
        if eh_porta:
            ym_h = y_bot + min(1.00, hi * 0.5)
            segs.extend(_desenhar_macaneta_ou_puxador(x_l + wf * 0.85 if n_f == 2 else x_l + wi * 0.5 - 0.05, ym_h, False, True, True))

    elif tip == "Camarão / Articulada":
        n_f = 4 if wi >= 1.60 else 2
        wf = wi / float(n_f)
        folhas_w = [wf] * n_f
        ym = 0.5 * (y_bot + y_top)
        for k in range(n_f):
            fx0 = x_l + k * wf
            fx1 = fx0 + wf
            segs.extend(_preencher_painel_folha(fx0, y_bot, fx1, y_top, mat, eh_porta))
            xa, xb = (fx0, fx1) if k % 2 == 0 else (fx1, fx0)
            segs.extend([_lin((xa, y_bot), (xb, ym), "movimento", True), _lin((xa, y_top), (xb, ym), "movimento", True)])

    elif tip in ("Basculante (1 Módulo)", "Basculante (2 Módulos)"):
        n_m = 2 if "2" in tip else 1
        wm = wi / float(n_m)
        folhas_w = [wm] * n_m
        ym = 0.5 * (y_bot + y_top)
        for k in range(n_m):
            mx0 = x_l + k * wm
            mx1 = mx0 + wm
            xm = 0.5 * (mx0 + mx1)
            segs.extend(_preencher_painel_folha(mx0, y_bot, mx1, y_top, mat, False, forcar_vidro=True))
            segs.extend([
                _lin((mx0, ym), (mx1, ym), "movimento", True),
                _lin((mx0, y_bot), (xm, y_top), "movimento", True),
                _lin((mx1, y_bot), (xm, y_top), "movimento", True),
            ])

    elif tip == "Maxim-Ar (1 Folha)":
        folhas_w = [wi]
        xm = 0.5 * (x_l + x_r)
        segs.extend(_preencher_painel_folha(x_l, y_bot, x_r, y_top, mat, False, forcar_vidro=True))
        segs.extend([_lin((x_l, y_bot), (xm, y_top), "movimento", True), _lin((x_r, y_bot), (xm, y_top), "movimento", True)])
        segs.extend(_desenhar_macaneta_ou_puxador(xm, y_bot + 0.04, True, False, False))

    elif tip == "Guilhotina (2 Folhas)":
        hf = hi / 2.0
        folhas_w = [wi]
        segs.extend(_preencher_painel_folha(x_l, y_bot, x_r, y_bot + hf, mat, False, forcar_vidro=True))
        segs.extend(_seta_vertical(0.5 * (x_l + x_r), y_bot + 0.5 * hf, min(0.28, hf * 0.55), 1))
        segs.extend(_preencher_painel_folha(x_l, y_bot + hf, x_r, y_top, mat, False, forcar_vidro=True))
        segs.extend(_seta_vertical(0.5 * (x_l + x_r), y_bot + 1.5 * hf, min(0.28, hf * 0.55), -1))

    elif tip == "Mista (2 Abrir Madeira + 2 Guilhotina)":
        wf, hf = wi / 2.0, hi / 2.0
        folhas_w = [wf, wf]
        segs.extend(_preencher_painel_folha(x_l, y_bot, x_l + wf, y_top, "Madeira c/ Veneziana", False, forcar_veneziana=True))
        segs.extend(_preencher_painel_folha(x_l + wf, y_bot, x_r, y_top, "Madeira c/ Veneziana", False, forcar_veneziana=True))
        segs.extend(_linhas_giro_folha(x_l, y_bot, x_l + wf, y_top, True))
        segs.extend(_linhas_giro_folha(x_l + wf, y_bot, x_r, y_top, False))
        # Caixilho e setas verticais das 2 folhas internas em guilhotina de vidro
        segs.append(_ret(x_l + 0.04, y_bot + hf - 0.015, x_r - 0.04, y_bot + hf + 0.015, "folha"))
        xc = 0.5 * (x_l + x_r)
        segs.extend(_seta_vertical(xc, y_bot + 0.5 * hf, min(0.26, hf * 0.52), 1))
        segs.extend(_seta_vertical(xc, y_bot + 1.5 * hf, min(0.26, hf * 0.52), -1))
        segs.extend(_tracos_vidro(x_l + wf * 0.25, y_bot + hf * 0.2, x_r - wf * 0.25, y_bot + hf * 0.85))
        segs.extend(_tracos_vidro(x_l + wf * 0.25, y_bot + hf * 1.15, x_r - wf * 0.25, y_top - hf * 0.12))

    elif tip == "Pano de Vidro c/ Montantes":
        folhas_w = [wi]
        segs.extend(_preencher_painel_folha(x_l, y_bot, x_r, y_top, "Vidro Temperado", False, forcar_vidro=True, divisor_montantes=True))

    else:  # Fixa / Pano de Vidro
        folhas_w = [wi]
        segs.extend(_preencher_painel_folha(x_l, y_bot, x_r, y_top, "Vidro Temperado", False, forcar_vidro=True))

    return {
        "id": str(e.get("id", "E01")),
        "tipo": "Porta" if eh_porta else "Janela",
        "tipologia": tip,
        "material": mat,
        "sentido_abertura": sentido,
        "bandeira_fixa": bandeira,
        "altura_bandeira": round(h_band, 3),
        "largura": W,
        "altura": H,
        "peitoril": 0.0 if eh_porta else float(e.get("peitoril", 1.00)),
        "soleira": sol,
        "folhas_w": [round(fw, 3) for fw in folhas_w],
        "segmentos": segs,
    }


# ==============================================================================
# ADAPTADOR 1: VISTAS INTERNAS, CORTES E FACHADAS (motor_vistas_cortes.py)
# ==============================================================================

def gerar_segmentos_vista_esquadria(
    e_min: float,
    e_max: float,
    z_ref: float,
    z_inf: float,
    z_sup: float,
    esq: dict,
    camada: str = "esquadrias_vista",
) -> list[dict]:
    """Converte a geometria paramétrica da esquadria para segmentos no plano (u, z) das vistas."""
    W, H = e_max - e_min, z_sup - z_inf
    if W < 0.12 or H < 0.12:
        return []
    copia = dict(esq)
    copia["largura"], copia["altura"] = W, H
    geom = gerar_geometria_esquadria_2d(copia)
    return [
        {"camada": camada, "pts": [(e_min + p[0], z_inf + p[1]) for p in seg["pts"]]}
        for seg in geom["segmentos"]
        if seg["cat"] != "piso"
    ]


# ==============================================================================
# ADAPTADOR 2: PRÉVIA TÉCNICA EM SVG (ABA PORTAS & JANELAS NO STREAMLIT)
# ==============================================================================

def gerar_svg_esquadria(
    esq: dict,
    cod_label: str = "",
    qtd: int = 1,
    largura_px: int = 310,
    altura_px: int = 270,
    tema_escuro: bool = True,
) -> str:
    """Gera miniatura técnica SVG autocontida com cotas e simbologia NBR 6492."""
    geom = gerar_geometria_esquadria_2d(esq)
    W, H, sol, peit = geom["largura"], geom["altura"], geom["soleira"], geom["peitoril"]
    eh_porta = geom["tipo"] == "Porta"
    cod = cod_label or geom["id"]

    bg = "#0f172a" if tema_escuro else "#ffffff"
    borda = "#334155" if tema_escuro else "#cbd5e1"
    cores = {
        "marco": "#f8fafc" if tema_escuro else "#0f172a",
        "folha": "#38bdf8" if tema_escuro else "#0369a1",
        "veneziana": "#fbbf24" if tema_escuro else "#b45309",
        "vidro": "#7dd3fc" if tema_escuro else "#0284c7",
        "movimento": "#fb923c" if tema_escuro else "#ea580c",
        "seta": "#4ade80" if tema_escuro else "#15803d",
        "ferragem": "#f43f5e" if tema_escuro else "#be123c",
        "piso": "#94a3b8" if tema_escuro else "#475569",
    }
    cor_cota = "#94a3b8" if tema_escuro else "#334155"
    cor_txt = "#e2e8f0" if tema_escuro else "#0f172a"
    cor_sub = "#94a3b8" if tema_escuro else "#475569"

    pad_top, pad_bot, pad_esq, pad_dir = 42, 42, 24, 54
    area_w, area_h = largura_px - pad_esq - pad_dir, altura_px - pad_top - pad_bot
    y_min_m = -sol if eh_porta else 0.0
    esc = min(area_w / max(W, 0.25), area_h / max(H - y_min_m, 0.25))
    ox = pad_esq + 0.5 * (area_w - W * esc)
    oy_base = pad_top + area_h - (0.0 - y_min_m) * esc

    tx = lambda xm: ox + xm * esc
    ty = lambda ym: oy_base - ym * esc

    elems = [
        f'<rect x="1" y="1" width="{largura_px - 2}" height="{altura_px - 2}" rx="8" fill="{bg}" stroke="{borda}" stroke-width="1.2"/>',
        f'<text x="12" y="19" font-family="sans-serif" font-size="12" font-weight="bold" fill="{cor_txt}">{html.escape(cod)}'
        + (f" ({qtd}x)" if qtd > 1 else "")
        + "</text>",
        f'<text x="12" y="33" font-family="sans-serif" font-size="9.5" fill="{cor_sub}">{html.escape(geom["tipologia"])} • {html.escape(geom["material"])}</text>',
    ]

    for seg in geom["segmentos"]:
        cat = seg["cat"]
        cor = cores.get(cat, cor_txt)
        sw = 2.0 if cat == "marco" else (1.4 if cat in ("folha", "piso", "ferragem") else (1.1 if cat == "seta" else 0.9))
        dash = ' stroke-dasharray="4,3"' if seg.get("tracejado") else ""
        pts_str = " ".join(f"{tx(p[0]):.1f},{ty(p[1]):.1f}" for p in seg["pts"])
        elems.append(f'<polyline points="{pts_str}" fill="none" stroke="{cor}" stroke-width="{sw:.1f}" stroke-linejoin="round"{dash}/>')

    y_cw = ty(y_min_m) + 18
    elems.append(f'<line x1="{tx(0):.1f}" y1="{y_cw:.1f}" x2="{tx(W):.1f}" y2="{y_cw:.1f}" stroke="{cor_cota}" stroke-width="0.9"/>')
    elems.append(f'<line x1="{tx(0):.1f}" y1="{y_cw - 4:.1f}" x2="{tx(0):.1f}" y2="{y_cw + 4:.1f}" stroke="{cor_cota}" stroke-width="0.9"/>')
    elems.append(f'<line x1="{tx(W):.1f}" y1="{y_cw - 4:.1f}" x2="{tx(W):.1f}" y2="{y_cw + 4:.1f}" stroke="{cor_cota}" stroke-width="0.9"/>')
    elems.append(f'<text x="{tx(W * 0.5):.1f}" y="{y_cw + 12:.1f}" text-anchor="middle" font-family="sans-serif" font-size="9.5" fill="{cor_txt}">{W:.2f} m</text>')

    x_ch = tx(W) + 16
    elems.append(f'<line x1="{x_ch:.1f}" y1="{ty(0):.1f}" x2="{x_ch:.1f}" y2="{ty(H):.1f}" stroke="{cor_cota}" stroke-width="0.9"/>')
    elems.append(f'<line x1="{x_ch - 4:.1f}" y1="{ty(0):.1f}" x2="{x_ch + 4:.1f}" y2="{ty(0):.1f}" stroke="{cor_cota}" stroke-width="0.9"/>')
    elems.append(f'<line x1="{x_ch - 4:.1f}" y1="{ty(H):.1f}" x2="{x_ch + 4:.1f}" y2="{ty(H):.1f}" stroke="{cor_cota}" stroke-width="0.9"/>')
    elems.append(f'<text x="{x_ch + 6:.1f}" y="{ty(H * 0.5) + 3:.1f}" font-family="sans-serif" font-size="9.5" fill="{cor_txt}">{H:.2f}m</text>')

    if not eh_porta:
        elems.append(f'<text x="{tx(W) + 12:.1f}" y="{ty(0) + 12:.1f}" font-family="sans-serif" font-size="8.5" fill="{cor_sub}">P={peit:.2f}m</text>')

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{largura_px}" height="{altura_px}" '
        f'viewBox="0 0 {largura_px} {altura_px}">' + "".join(elems) + "</svg>"
    )


def svg_para_data_uri(svg: str) -> str:
    b64 = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return f"data:image/svg+xml;base64,{b64}"


# ==============================================================================
# ADAPTADOR 3: ELEVAÇÕES DETALHADAS VETORIAIS EM DXF (ESCALA 1:1 COM COTAS)
# ==============================================================================

def _garantir_layers_detalhe_dxf(doc) -> None:
    if "DASHED" not in doc.linetypes:
        try:
            doc.linetypes.add("DASHED", pattern=[0.20, 0.12, -0.08], description="Tracejado _ _ _")
        except Exception:
            pass
    lt_dash = "DASHED" if "DASHED" in doc.linetypes else "CONTINUOUS"

    for nome, cor, lw, lt in [
        ("ARQ_ESQ_DET_MARCO", 7, 30, "CONTINUOUS"),
        ("ARQ_ESQ_DET_FOLHA", 4, 18, "CONTINUOUS"),
        ("ARQ_ESQ_DET_VENEZIANA", 40, 9, "CONTINUOUS"),
        ("ARQ_ESQ_DET_VIDRO", 151, 9, "CONTINUOUS"),
        ("ARQ_ESQ_DET_MOVIMENTO", 30, 13, lt_dash),
        ("ARQ_ESQ_DET_SETA", 3, 15, "CONTINUOUS"),
        ("ARQ_ESQ_DET_FERRAGEM", 1, 18, "CONTINUOUS"),
        ("ARQ_ESQ_DET_PISO", 8, 25, "CONTINUOUS"),
        ("ARQ_ESQ_DET_COTAS", 1, 13, "CONTINUOUS"),
        ("ARQ_ESQ_DET_TEXTO", 2, 18, "CONTINUOUS"),
        ("ARQ_ESQ_DET_QUADRO", 8, 13, "CONTINUOUS"),
    ]:
        if nome not in doc.layers:
            doc.layers.add(nome, color=cor, lineweight=lw, linetype=lt)


def _cota_h_vet_dxf(msp, xa: float, xb: float, yc: float, y_ref: float, texto: str, layer: str, h_txt: float):
    if abs(xb - xa) < 0.02:
        return
    tk = h_txt * 0.45
    msp.add_line((xa, yc), (xb, yc), dxfattribs={"layer": layer})
    msp.add_line((xa, y_ref), (xa, yc + (-tk if yc < y_ref else tk) * 0.6), dxfattribs={"layer": layer})
    msp.add_line((xb, y_ref), (xb, yc + (-tk if yc < y_ref else tk) * 0.6), dxfattribs={"layer": layer})
    msp.add_line((xa - tk * 0.6, yc - tk * 0.6), (xa + tk * 0.6, yc + tk * 0.6), dxfattribs={"layer": layer})
    msp.add_line((xb - tk * 0.6, yc - tk * 0.6), (xb + tk * 0.6, yc + tk * 0.6), dxfattribs={"layer": layer})
    msp.add_text(texto, dxfattribs={"layer": layer, "height": h_txt}).set_placement((0.5 * (xa + xb) - len(texto) * h_txt * 0.28, yc + h_txt * 0.35))


def _cota_v_vet_dxf(msp, ya: float, yb: float, xc: float, x_ref: float, texto: str, layer: str, h_txt: float):
    if abs(yb - ya) < 0.02:
        return
    tk = h_txt * 0.45
    msp.add_line((xc, ya), (xc, yb), dxfattribs={"layer": layer})
    msp.add_line((x_ref, ya), (xc + (tk if xc > x_ref else -tk) * 0.6, ya), dxfattribs={"layer": layer})
    msp.add_line((x_ref, yb), (xc + (tk if xc > x_ref else -tk) * 0.6, yb), dxfattribs={"layer": layer})
    msp.add_line((xc - tk * 0.6, ya - tk * 0.6), (xc + tk * 0.6, ya + tk * 0.6), dxfattribs={"layer": layer})
    msp.add_line((xc - tk * 0.6, yb - tk * 0.6), (xc + tk * 0.6, yb + tk * 0.6), dxfattribs={"layer": layer})
    msp.add_text(texto, dxfattribs={"layer": layer, "height": h_txt, "rotation": 90}).set_placement((xc - h_txt * 0.35, 0.5 * (ya + yb) - len(texto) * h_txt * 0.28))


def desenhar_prancha_detalhes_esquadrias_dxf(
    doc,
    msp,
    esquadrias: list[dict],
    x0: float = 0.0,
    y0: float = 0.0,
    titulo_prancha: str = "DETALHAMENTO DE ESQUADRIAS",
    agrupar_iguais: bool = False,
    colunas: int = 3,
    escala: float = 1.0,
) -> tuple[float, float]:
    """
    Desenha elevações vetoriais cotadas em escala real 1:1 (x escala) para todas as esquadrias
    fornecidas, autocontidas no DXF (sem vínculo com imagens externas).
    Retorna (largura_total, altura_total) da prancha gerada.
    """
    if not esquadrias:
        return 0.0, 0.0

    _garantir_layers_detalhe_dxf(doc)
    tem_dashed = "DASHED" in doc.linetypes
    s = max(0.20, float(escala))

    itens = []
    if agrupar_iguais:
        grupos: dict[tuple, list[dict]] = {}
        for e in esquadrias:
            en = normalizar_esquadria_campos(dict(e))
            ch = (
                en["tipo"],
                round(float(en.get("largura", 0.0)), 2),
                round(float(en.get("altura", 0.0)), 2),
                0.0 if en["tipo"] == "Porta" else round(float(en.get("peitoril", 0.0)), 2),
                en["tipologia"],
                en["material"],
                en["bandeira_fixa"],
                round(float(en["altura_bandeira"]), 2),
            )
            grupos.setdefault(ch, []).append(en)
        for lst in sorted(grupos.values(), key=lambda g: _chave_ordenacao_id(g[0].get("id", ""))):
            itens.append((", ".join(str(x.get("id", "")) for x in lst), len(lst), lst[0]))
    else:
        for en in sorted([normalizar_esquadria_campos(dict(e)) for e in esquadrias], key=lambda x: _chave_ordenacao_id(x.get("id", ""))):
            itens.append((str(en.get("id", "")), 1, en))

    mapa_layer = {
        "marco": "ARQ_ESQ_DET_MARCO",
        "folha": "ARQ_ESQ_DET_FOLHA",
        "veneziana": "ARQ_ESQ_DET_VENEZIANA",
        "vidro": "ARQ_ESQ_DET_VIDRO",
        "movimento": "ARQ_ESQ_DET_MOVIMENTO",
        "seta": "ARQ_ESQ_DET_SETA",
        "ferragem": "ARQ_ESQ_DET_FERRAGEM",
        "piso": "ARQ_ESQ_DET_PISO",
    }

    max_w = max(float(it[2].get("largura", 1.0)) for it in itens)
    max_h = max(float(it[2].get("altura", 2.1)) for it in itens)
    cel_w = (max_w + 1.45) * s
    cel_h = (max_h + 1.65) * s
    n_cols = max(1, min(colunas, len(itens)))
    n_lin = (len(itens) + n_cols - 1) // n_cols
    larg_tot = n_cols * cel_w
    h_tit = 0.55 * s
    alt_tot = h_tit + n_lin * cel_h

    msp.add_lwpolyline([(x0, y0), (x0 + larg_tot, y0), (x0 + larg_tot, y0 - alt_tot), (x0, y0 - alt_tot)], close=True, dxfattribs={"layer": "ARQ_ESQ_DET_QUADRO"})
    msp.add_line((x0, y0 - h_tit), (x0 + larg_tot, y0 - h_tit), dxfattribs={"layer": "ARQ_ESQ_DET_QUADRO"})
    msp.add_text(titulo_prancha, dxfattribs={"layer": "ARQ_ESQ_DET_TEXTO", "height": 0.17 * s}).set_placement((x0 + 0.25 * s, y0 - 0.36 * s))

    h_txt = 0.072 * s
    for idx, (cod_lbl, qtd, esq) in enumerate(itens):
        col, lin = idx % n_cols, idx // n_cols
        cx0, cy_top = x0 + col * cel_w, y0 - h_tit - lin * cel_h
        cy_bot = cy_top - cel_h
        msp.add_lwpolyline([(cx0, cy_top), (cx0 + cel_w, cy_top), (cx0 + cel_w, cy_bot), (cx0, cy_bot)], close=True, dxfattribs={"layer": "ARQ_ESQ_DET_QUADRO"})

        geom = gerar_geometria_esquadria_2d(esq)
        W_s, H_s = geom["largura"] * s, geom["altura"] * s
        ox = cx0 + 0.5 * (cel_w - W_s) - 0.16 * s
        oy = cy_bot + 0.66 * s

        for seg in geom["segmentos"]:
            pts = [(ox + p[0] * s, oy + p[1] * s) for p in seg["pts"]]
            if len(pts) < 2:
                continue
            attribs = {"layer": mapa_layer.get(seg["cat"], "ARQ_ESQ_DET_FOLHA")}
            if seg.get("tracejado") and tem_dashed:
                attribs["linetype"] = "DASHED"
            msp.add_lwpolyline(pts, dxfattribs=attribs)

        _cota_h_vet_dxf(msp, ox, ox + W_s, oy - 0.24 * s, oy, f"{geom['largura']:.2f}", "ARQ_ESQ_DET_COTAS", h_txt)
        if len(geom["folhas_w"]) >= 2:
            m_lat = (_MARCO_PORTA if geom["tipo"] == "Porta" else _MARCO_JANELA) * s
            x_cur = ox + m_lat
            for fw in geom["folhas_w"]:
                fw_s = fw * s
                _cota_h_vet_dxf(msp, x_cur, x_cur + fw_s, oy + H_s + 0.16 * s, oy + H_s, f"{fw:.2f}", "ARQ_ESQ_DET_COTAS", h_txt * 0.85)
                x_cur += fw_s

        _cota_v_vet_dxf(msp, oy, oy + H_s, ox + W_s + 0.24 * s, ox + W_s, f"{geom['altura']:.2f}", "ARQ_ESQ_DET_COTAS", h_txt)
        if geom["tipo"] == "Janela":
            msp.add_text(f"Peit. {geom['peitoril']:.2f}m", dxfattribs={"layer": "ARQ_ESQ_DET_TEXTO", "height": 0.068 * s}).set_placement((ox, oy - 0.45 * s))
        if geom["bandeira_fixa"] and geom["altura_bandeira"] >= 0.08:
            hb_s = geom["altura_bandeira"] * s
            _cota_v_vet_dxf(msp, oy + H_s - hb_s, oy + H_s, ox - 0.20 * s, ox, f"{geom['altura_bandeira']:.2f}", "ARQ_ESQ_DET_COTAS", h_txt * 0.85)

        tit_cel = f"{cod_lbl}" + (f" ({qtd} un.)" if qtd > 1 else "")
        sub_cel = f"{geom['tipologia']} - {geom['material']}"
        msp.add_text(tit_cel, dxfattribs={"layer": "ARQ_ESQ_DET_TEXTO", "height": 0.11 * s}).set_placement((cx0 + 0.12 * s, cy_top - 0.22 * s))
        msp.add_text(sub_cel, dxfattribs={"layer": "ARQ_ESQ_DET_TEXTO", "height": 0.068 * s}).set_placement((cx0 + 0.12 * s, cy_top - 0.36 * s))

    return larg_tot, alt_tot