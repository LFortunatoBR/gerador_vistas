"""
Motor Vetorial de Geração do Caderno de Projetos Executivos em PDF A3 (ABNT NBR 16752 / NBR 6492).

Calibrado no padrão gráfico profissional dos cadernos executivos de arquitetura:
- Pranchas 100% vetoriais A3 Paisagem (420 x 297 mm) via ReportLab
- Tipografia Arial em todos os textos (busca automática por arial.ttf / Liberation Sans métrica Arial / upload TTF)
- Penas rigorosamente em milímetros segundo ABNT NBR 6492 / NBR 16861 (Colorido Técnico ou Monocromático CTB)
- Carimbo profissional em 2 estilos (Executivo Limpo Branco padrão escritório + Moderno cabeçalho escuro)
- Títulos de desenhos com círculo numerado ① + linha horizontal + ESCALA 1:XX
- Cotas em vermelho técnico (0,13 mm) com tick arquitetônico 45°
- Símbolos técnicos autênticos: Ponto de Partida de Paginação (● → ↓), Rosa de Vistas (VISTA 1..4),
  Caimento de Telhado (▽ CAIM. %), Hachura de Solo em Cortes/Fachadas, Simbologia Elétrica NBR 5444
  com eletrodutos em curvas suaves Bézier e Luminárias em amarelo técnico
- Pranchas de Detalhamento por Ambiente (Planta Baixa Ampliada + Vistas 1..4 na mesma folha) e
  Chamadas de Detalhamento Livre (DET. 01, DET. 02...) com recorte vetorial `clipPath()` em escala 1:25/1:20/1:10
"""

import base64
import io
import math
import os
import tempfile
import plotly.graph_objects as go
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as rl_canvas

from catalogos import catalogo_caderno_a3 as ca3
from motor_dxf import calcular_analise_telhado, normalizar_telhado_dict, normalizar_texto

try:
    import motor_vistas_cortes as mvc
except Exception:
    mvc = None

try:
    import motor_moveis as mmov
except Exception:
    mmov = None

try:
    from motores import motor_marmoraria as mmarm
except Exception:
    mmarm = None

try:
    from motores import motor_gesso_iluminacao as mgl
except Exception:
    mgl = None

try:
    from motores import motor_eletrica_nbr5410 as mel
except Exception:
    mel = None

try:
    from motores import motor_hidraulica as mhidro
except Exception:
    mhidro = None

try:
    from motores import motor_paginacao_revestimentos as mpag
except Exception:
    mpag = None

try:
    from motores import motor_quantitativos_ifc as mqifc
except Exception:
    mqifc = None

try:
    from motores import motor_diagramacao_2d as mdiag
except Exception:
    mdiag = None


# ==============================================================================
# GERENCIADOR DE FONTES ARIAL (COM FALLBACK MÉTRICO LIBERATION / UTF-8 DEJAVU)
# ==============================================================================

_FONTES_CACHE = None


def _buscar_ttf(candidatos: list[str]) -> str | None:
    for p in candidatos:
        if p and os.path.isfile(p):
            return p
    return None


def registrar_fontes_arial(cfg_global: dict | None = None) -> tuple[str, str, str]:
    """
    Registra e retorna `(fonte_regular, fonte_bold, descricao_fonte)`.
    Prioridade:
      1. TTF Arial enviado pelo usuário na aba
      2. Arial nativo (`fonts/arial.ttf`, `C:\\Windows\\Fonts\\arial.ttf`, msttcorefonts)
      3. Liberation Sans (100% metricamente equivalente à Arial no Linux/Streamlit Cloud)
      4. DejaVu Sans (UTF-8 completo PT-BR: ç, ã, õ, ², °, Ø)
      5. Helvetica (fallback padrão PDF)
    """
    global _FONTES_CACHE
    bloco = ca3.garantir_cfg_caderno_a3(cfg_global or {})

    b64_reg = str(bloco.get("fonte_arial_b64") or "").strip()
    b64_bld = str(bloco.get("fonte_arial_bold_b64") or "").strip()
    if b64_reg:
        try:
            tmp_dir = os.path.join(tempfile.gettempdir(), "gv_fonts_arial")
            os.makedirs(tmp_dir, exist_ok=True)
            p_reg = os.path.join(tmp_dir, "ArialCustom.ttf")
            with open(p_reg, "wb") as f:
                f.write(base64.b64decode(b64_reg))
            pdfmetrics.registerFont(TTFont("Arial", p_reg))
            if b64_bld:
                p_bld = os.path.join(tmp_dir, "ArialCustomBold.ttf")
                with open(p_bld, "wb") as f:
                    f.write(base64.b64decode(b64_bld))
                pdfmetrics.registerFont(TTFont("Arial-Bold", p_bld))
            else:
                pdfmetrics.registerFont(TTFont("Arial-Bold", p_reg))
            return "Arial", "Arial-Bold", "Arial TrueType (Carregada pelo usuário)"
        except Exception:
            pass

    if _FONTES_CACHE is not None:
        return _FONTES_CACHE

    reg_arial = _buscar_ttf([
        "fonts/arial.ttf", "fonts/Arial.ttf", "assets/fonts/arial.ttf",
        "C:\\Windows\\Fonts\\arial.ttf",
        "/usr/share/fonts/truetype/msttcorefonts/Arial.ttf",
        "/usr/share/fonts/truetype/msttcorefonts/arial.ttf",
    ])
    bld_arial = _buscar_ttf([
        "fonts/arialbd.ttf", "fonts/Arial-Bold.ttf", "assets/fonts/arialbd.ttf",
        "C:\\Windows\\Fonts\\arialbd.ttf",
        "/usr/share/fonts/truetype/msttcorefonts/Arial_Bold.ttf",
        "/usr/share/fonts/truetype/msttcorefonts/arialbd.ttf",
    ])
    if reg_arial:
        try:
            pdfmetrics.registerFont(TTFont("Arial", reg_arial))
            pdfmetrics.registerFont(TTFont("Arial-Bold", bld_arial or reg_arial))
            _FONTES_CACHE = ("Arial", "Arial-Bold", f"Arial TrueType Nativa ({os.path.basename(reg_arial)})")
            return _FONTES_CACHE
        except Exception:
            pass

    reg_lib = _buscar_ttf([
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
    ])
    bld_lib = _buscar_ttf([
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
    ])
    if reg_lib:
        try:
            pdfmetrics.registerFont(TTFont("Arial", reg_lib))
            pdfmetrics.registerFont(TTFont("Arial-Bold", bld_lib or reg_lib))
            _FONTES_CACHE = ("Arial", "Arial-Bold", "Arial (via Liberation Sans — métrica oficial Arial)")
            return _FONTES_CACHE
        except Exception:
            pass

    reg_dj = _buscar_ttf([
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    ])
    bld_dj = _buscar_ttf([
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
    ])
    if reg_dj:
        try:
            pdfmetrics.registerFont(TTFont("Arial", reg_dj))
            pdfmetrics.registerFont(TTFont("Arial-Bold", bld_dj or reg_dj))
            _FONTES_CACHE = ("Arial", "Arial-Bold", "Sans-Serif UTF-8 (DejaVu Sans — opcionalmente envie arial.ttf na aba)")
            return _FONTES_CACHE
        except Exception:
            pass

    _FONTES_CACHE = ("Helvetica", "Helvetica-Bold", "Helvetica (Fallback padrão PDF)")
    return _FONTES_CACHE


# ==============================================================================
# CONTEXTO VETORIAL DE PRANCHA A3 + ESCALAS + SÍMBOLOS ARQUITETÔNICOS
# ==============================================================================

class _ContextoPranchaA3:
    def __init__(self, c: rl_canvas.Canvas, cfg_global: dict):
        self.c = c
        self.cfg_global = cfg_global
        self.bloco = ca3.garantir_cfg_caderno_a3(cfg_global)
        self.car = self.bloco["carimbo"]
        self.penas_mm = self.bloco["penas_mm"]
        self.eh_mono = "Monocromático" in str(self.car.get("modo_plotagem", ""))
        self.eh_carimbo_moderno = "Moderno" in str(self.car.get("estilo_carimbo", ""))
        self.tip_pt = ca3.resolver_tipografia_pt(cfg_global)
        self.f_reg, self.f_bld, self.fonte_desc = registrar_fontes_arial(cfg_global)

        self.logo_reader = None
        if self.car.get("logo_b64"):
            try:
                self.logo_reader = ImageReader(io.BytesIO(base64.b64decode(self.car["logo_b64"])))
            except Exception:
                self.logo_reader = None

    def set_pena(self, chave: str, tracejado_override: bool = False):
        spec = ca3.PENAS_ABNT_PADRAO.get(chave, ca3.PENAS_ABNT_PADRAO["paredes_vista"])
        w_mm = float(self.penas_mm.get(chave, spec["mm"]))
        rgb = spec["mono"] if self.eh_mono else spec["cor"]
        self.c.setLineWidth(max(0.08, w_mm) * mm)
        self.c.setStrokeColorRGB(*rgb)
        dash = spec["dash"]
        if tracejado_override and not dash:
            dash = [2.2, 1.4]
        if dash:
            self.c.setDash([d * mm for d in dash], 0)
        else:
            self.c.setDash([], 0)

    def reset_dash(self):
        self.c.setDash([], 0)

    def set_fill(self, r: float, g: float, b: float):
        if self.eh_mono:
            lum = 0.299 * r + 0.587 * g + 0.114 * b
            self.c.setFillColorRGB(lum, lum, lum)
        else:
            self.c.setFillColorRGB(r, g, b)

    def txt(self, x_mm: float, y_mm: float, texto: str, size_pt: float = 7.5, bold: bool = False, align: str = "left", cor=(0.05, 0.05, 0.06), max_w_mm: float | None = None):
        s = str(texto or "")
        fonte = self.f_bld if bold else self.f_reg
        self.c.setFont(fonte, size_pt)
        self.set_fill(*cor)
        if max_w_mm is not None and s:
            max_pt = max_w_mm * mm
            while len(s) > 3 and pdfmetrics.stringWidth(s, fonte, size_pt) > max_pt:
                s = s[:-2] + "…"
        if align == "center":
            self.c.drawCentredString(x_mm * mm, y_mm * mm, s)
        elif align == "right":
            self.c.drawRightString(x_mm * mm, y_mm * mm, s)
        else:
            self.c.drawString(x_mm * mm, y_mm * mm, s)


def _escolher_escala_abnt(w_m: float, h_m: float, vp_w_mm: float, vp_h_mm: float, escala_pref: str = "Auto (Melhor Escala ABNT)") -> int:
    s = str(escala_pref or "")
    if ":" in s:
        try:
            den = int(s.split(":")[1].strip())
            if den >= 5:
                return den
        except Exception:
            pass
    w_req = max(0.5, float(w_m))
    h_req = max(0.5, float(h_m))
    escala_min = max((w_req * 1000.0) / max(18.0, vp_w_mm * 0.90), (h_req * 1000.0) / max(18.0, vp_h_mm * 0.86))
    for esc in ca3.ESCALAS_PADRAO_NUM:
        if esc >= escala_min:
            return esc
    return int(math.ceil(escala_min / 25.0) * 25)


def _criar_transformacao_vp(
    x0_m: float, y0_m: float, x1_m: float, y1_m: float,
    vp_x_mm: float, vp_y_mm: float, vp_w_mm: float, vp_h_mm: float,
    escala_den: int, rot90: bool = False,
):
    fator_mm_m = 1000.0 / float(max(1, escala_den))
    cx_m = 0.5 * (x0_m + x1_m)
    cy_m = 0.5 * (y0_m + y1_m)
    cx_vp = vp_x_mm + 0.5 * vp_w_mm
    cy_vp = vp_y_mm + 0.5 * vp_h_mm

    if rot90:
        def to_mm(xm: float, ym: float) -> tuple[float, float]:
            return cx_vp - (float(ym) - cy_m) * fator_mm_m, cy_vp + (float(xm) - cx_m) * fator_mm_m
    else:
        def to_mm(xm: float, ym: float) -> tuple[float, float]:
            return cx_vp + (float(xm) - cx_m) * fator_mm_m, cy_vp + (float(ym) - cy_m) * fator_mm_m

    return to_mm, fator_mm_m


def _desenhar_titulo_desenho_arquitetura(ctx: _ContextoPranchaA3, x_mm: float, y_mm: float, numero: int, titulo: str, escala_str: str, larg_linha_mm: float = 58.0):
    """
    Título arquitetônico clássico exatamente no padrão dos cadernos executivos:
      (1) PLANTA BAIXA - COZINHA
          __________________________
          ESCALA 1:25
    """
    c = ctx.c
    r = 2.9
    cx = x_mm + r
    cy = y_mm + 3.2
    ctx.set_pena("borda_tabela")
    ctx.set_fill(1.0, 1.0, 1.0)
    c.circle(cx * mm, cy * mm, r * mm, stroke=1, fill=1)
    ctx.txt(cx, cy - 1.1, str(numero), size_pt=6.4, bold=True, align="center")

    x_t = cx + r + 2.0
    ctx.txt(x_t, cy + 0.7, str(titulo).upper(), size_pt=6.8, bold=True, max_w_mm=max(30.0, larg_linha_mm))
    c.setLineWidth(0.22 * mm)
    c.setStrokeColorRGB(0.08, 0.08, 0.08)
    c.line((cx + r) * mm, (cy - 0.5) * mm, (x_t + larg_linha_mm) * mm, (cy - 0.5) * mm)
    ctx.txt(x_t, cy - 3.3, f"ESCALA {escala_str}", size_pt=5.5, bold=True, cor=(0.20, 0.22, 0.26))


def _desenhar_ponto_partida_paginacao(ctx: _ContextoPranchaA3, px_mm: float, py_mm: float, dir_x: float = 1.0, dir_y: float = -1.0, rotulo: str = ""):
    """Símbolo autêntico de paginação: bolinha preta cheia ● com 2 setas ortogonais (→ ↓) + nome da peça."""
    c = ctx.c
    c.saveState()
    ctx.set_pena("simbolos")
    ctx.set_fill(0.05, 0.05, 0.05)
    c.circle(px_mm * mm, py_mm * mm, 1.15 * mm, stroke=1, fill=1)
    L = 4.5
    # Seta horizontal
    hx = px_mm + dir_x * L
    c.line(px_mm * mm, py_mm * mm, hx * mm, py_mm * mm)
    p1 = c.beginPath()
    p1.moveTo(hx * mm, py_mm * mm)
    p1.lineTo((hx - dir_x * 1.5) * mm, (py_mm + 0.8) * mm)
    p1.lineTo((hx - dir_x * 1.5) * mm, (py_mm - 0.8) * mm)
    p1.close()
    c.drawPath(p1, stroke=1, fill=0)
    # Seta vertical
    vy = py_mm + dir_y * L
    c.line(px_mm * mm, py_mm * mm, px_mm * mm, vy * mm)
    p2 = c.beginPath()
    p2.moveTo(px_mm * mm, vy * mm)
    p2.lineTo((px_mm - 0.8) * mm, (vy - dir_y * 1.5) * mm)
    p2.lineTo((px_mm + 0.8) * mm, (vy - dir_y * 1.5) * mm)
    p2.close()
    c.drawPath(p2, stroke=1, fill=0)
    c.restoreState()
    if rotulo:
        ctx.txt(px_mm + (2.5 if dir_x > 0 else -2.5), py_mm + (2.2 if dir_y < 0 else -3.8), rotulo[:26].upper(), size_pt=4.4, bold=True, align="left" if dir_x > 0 else "right")


def _desenhar_rosa_vistas_internas(ctx: _ContextoPranchaA3, cx_mm: float, cy_mm: float, num_ini: int = 1, raio_mm: float = 3.2):
    """Rosa-dos-ventos de vistas internas com 4 triângulos (VISTA 1..4) igual aos cadernos executivos."""
    c = ctx.c
    ctx.set_pena("simbolos")
    c.setLineWidth(0.16 * mm)
    t = 1.45
    # Norte (1), Leste (2), Sul (3), Oeste (4)
    tris = [
        ([(cx_mm, cy_mm + raio_mm + t), (cx_mm - t * 0.8, cy_mm + raio_mm - 0.3), (cx_mm + t * 0.8, cy_mm + raio_mm - 0.3)], cx_mm, cy_mm + raio_mm - 1.5, f"V{num_ini}"),
        ([(cx_mm + raio_mm + t, cy_mm), (cx_mm + raio_mm - 0.3, cy_mm - t * 0.8), (cx_mm + raio_mm - 0.3, cy_mm + t * 0.8)], cx_mm + raio_mm - 1.8, cy_mm - 0.7, f"V{num_ini+1}"),
        ([(cx_mm, cy_mm - raio_mm - t), (cx_mm - t * 0.8, cy_mm - raio_mm + 0.3), (cx_mm + t * 0.8, cy_mm - raio_mm + 0.3)], cx_mm, cy_mm - raio_mm + 0.6, f"V{num_ini+2}"),
        ([(cx_mm - raio_mm - t, cy_mm), (cx_mm - raio_mm + 0.3, cy_mm - t * 0.8), (cx_mm - raio_mm + 0.3, cy_mm + t * 0.8)], cx_mm - raio_mm + 1.8, cy_mm - 0.7, f"V{num_ini+3}"),
    ]
    for pts, tx, ty, lbl in tris:
        p = c.beginPath()
        p.moveTo(pts[0][0] * mm, pts[0][1] * mm)
        p.lineTo(pts[1][0] * mm, pts[1][1] * mm)
        p.lineTo(pts[2][0] * mm, pts[2][1] * mm)
        p.close()
        ctx.set_fill(1.0, 1.0, 1.0)
        c.drawPath(p, stroke=1, fill=1)
        ctx.txt(tx, ty, lbl, size_pt=3.6, bold=True, align="center")


def _desenhar_hachura_solo(ctx: _ContextoPranchaA3, x0_mm: float, x1_mm: float, y_terra_mm: float, h_faixa_mm: float = 4.2):
    """Linha de terra grossa (0,50 mm) + faixa de hachura de solo natural abaixo do piso térreo."""
    c = ctx.c
    xa, xb = min(x0_mm, x1_mm), max(x0_mm, x1_mm)
    if xb - xa < 4.0:
        return
    c.saveState()
    clip = c.beginPath()
    clip.rect(xa * mm, (y_terra_mm - h_faixa_mm) * mm, (xb - xa) * mm, h_faixa_mm * mm)
    c.clipPath(clip, stroke=0, fill=0)
    ctx.set_pena("hachura")
    step = 4.5
    x = xa
    idx = 0
    while x < xb + step:
        if idx % 2 == 0:
            for k in (0.0, 1.2, 2.4):
                c.line((x + k) * mm, (y_terra_mm - h_faixa_mm) * mm, (x + k + h_faixa_mm * 0.65) * mm, y_terra_mm * mm)
        else:
            for k in (0.0, 1.2, 2.4):
                c.line((x + k) * mm, y_terra_mm * mm, (x + k + h_faixa_mm * 0.65) * mm, (y_terra_mm - h_faixa_mm) * mm)
        x += step
        idx += 1
    c.restoreState()
    ctx.set_pena("borda_carimbo")
    c.line(xa * mm, y_terra_mm * mm, xb * mm, y_terra_mm * mm)


def _desenhar_simbolo_legenda(ctx: _ContextoPranchaA3, tipo_it: str, pena_it: str, lx: float, y: float):
    """Desenha ícones vetoriais normativos (NBR 5444 elétrica, paginação, cortes, hidráulica) na coluna de legenda."""
    c = ctx.c
    yc = y + 1.2
    if tipo_it == "linha":
        ctx.set_pena(pena_it)
        c.line((lx + 2.5) * mm, yc * mm, (lx + 12.5) * mm, yc * mm)
        ctx.reset_dash()
    elif tipo_it == "cota":
        ctx.set_pena("cotas")
        c.line((lx + 2.5) * mm, yc * mm, (lx + 12.5) * mm, yc * mm)
        for px in (lx + 4.0, lx + 11.0):
            c.line((px - 0.8) * mm, (yc - 0.8) * mm, (px + 0.8) * mm, (yc + 0.8) * mm)
    elif tipo_it == "hachura":
        _desenhar_amostra_hachura(ctx, lx + 2.5, y - 0.8, 10.0, 4.0, pena_it)
    elif tipo_it == "simb_pag":
        _desenhar_ponto_partida_paginacao(ctx, lx + 5.2, yc + 1.0, dir_x=1.0, dir_y=-1.0)
    elif tipo_it == "simb_vista":
        _desenhar_rosa_vistas_internas(ctx, lx + 7.5, yc, num_ini=1, raio_mm=1.6)
    elif tipo_it == "tri_caim":
        ctx.set_pena("telhado")
        p = c.beginPath()
        p.moveTo((lx + 7.5) * mm, (yc + 2.0) * mm)
        p.lineTo((lx + 4.8) * mm, (yc - 1.5) * mm)
        p.lineTo((lx + 10.2) * mm, (yc - 1.5) * mm)
        p.close()
        c.drawPath(p, stroke=1, fill=0)
    elif tipo_it == "ele_qdg":
        ctx.set_pena("eletrica_alim")
        ctx.set_fill(1.0, 1.0, 1.0)
        c.rect((lx + 4.5) * mm, (yc - 1.5) * mm, 6.0 * mm, 3.0 * mm, stroke=1, fill=1)
        p = c.beginPath()
        p.moveTo((lx + 4.5) * mm, (yc - 1.5) * mm)
        p.lineTo((lx + 10.5) * mm, (yc + 1.5) * mm)
        p.lineTo((lx + 10.5) * mm, (yc - 1.5) * mm)
        p.close()
        ctx.set_fill(0.10, 0.10, 0.10)
        c.drawPath(p, stroke=1, fill=1)
    elif tipo_it in ("ele_int1", "ele_int2"):
        ctx.set_pena("simbolos")
        c.line((lx + 3.0) * mm, yc * mm, (lx + 6.2) * mm, yc * mm)
        c.circle((lx + 7.8) * mm, yc * mm, 1.5 * mm, stroke=1, fill=0)
        if tipo_it == "ele_int2":
            c.line((lx + 6.3) * mm, yc * mm, (lx + 9.3) * mm, yc * mm)
    elif tipo_it in ("ele_tb", "ele_tm", "ele_ta"):
        ctx.set_pena("simbolos")
        c.line((lx + 3.0) * mm, yc * mm, (lx + 6.5) * mm, yc * mm)
        p = c.beginPath()
        p.moveTo((lx + 6.5) * mm, (yc + 1.4) * mm)
        p.lineTo((lx + 6.5) * mm, (yc - 1.4) * mm)
        p.lineTo((lx + 10.2) * mm, yc * mm)
        p.close()
        if tipo_it == "ele_ta":
            ctx.set_fill(0.08, 0.08, 0.08)
            c.drawPath(p, stroke=1, fill=1)
        elif tipo_it == "ele_tm":
            c.drawPath(p, stroke=1, fill=0)
            pm = c.beginPath()
            pm.moveTo((lx + 6.5) * mm, (yc + 1.4) * mm)
            pm.lineTo((lx + 6.5) * mm, yc * mm)
            pm.lineTo((lx + 10.2) * mm, yc * mm)
            pm.close()
            ctx.set_fill(0.08, 0.08, 0.08)
            c.drawPath(pm, stroke=1, fill=1)
        else:
            c.drawPath(p, stroke=1, fill=0)
    elif tipo_it == "lum_spot":
        ctx.set_pena("iluminacao")
        ctx.set_fill(0.98, 0.90, 0.20)
        c.rect((lx + 5.8) * mm, (yc - 1.6) * mm, 3.4 * mm, 3.2 * mm, stroke=1, fill=1)
    elif tipo_it == "lum_perfil":
        ctx.set_pena("iluminacao")
        ctx.set_fill(0.98, 0.90, 0.20)
        c.rect((lx + 3.0) * mm, (yc - 0.8) * mm, 9.0 * mm, 1.6 * mm, stroke=1, fill=1)
    elif tipo_it == "hid_cx":
        ctx.set_pena(pena_it)
        ctx.set_fill(0.94, 0.96, 0.99)
        c.rect((lx + 5.6) * mm, (yc - 1.6) * mm, 3.8 * mm, 3.2 * mm, stroke=1, fill=1)


# ==============================================================================
# MOLDURA A3 ABNT NBR 16752, DOBRAMENTO, CARIMBO PROFISSIONAL E LEGENDA LATERAL
# ==============================================================================



# ==============================================================================
# GERENCIADOR DE ANTI-SOBREPOSIÇÃO (SÍMBOLOS, COTAS, RÓTULOS E NORTE GRÁFICO)
# Garante que nenhum texto, bolha, rosa de vistas ou cota fique por cima de outro
# ==============================================================================

class _GerenciadorColisaoPDF:
    """Controla caixas ocupadas em mm na prancha A3 e encontra posições livres com busca em espiral."""

    def __init__(self, limites_mm: tuple[float, float, float, float] | None = None):
        self.caixas: list[tuple[float, float, float, float]] = []
        # (x_min, y_min, x_max, y_max) em mm
        self.limites = limites_mm

    def registrar(self, x0: float, y0: float, x1: float, y1: float) -> None:
        xa, xb = min(float(x0), float(x1)), max(float(x0), float(x1))
        ya, yb = min(float(y0), float(y1)), max(float(y0), float(y1))
        self.caixas.append((xa, ya, xb, yb))

    def registrar_centro(self, cx: float, cy: float, w: float, h: float) -> None:
        self.registrar(cx - 0.5 * w, cy - 0.5 * h, cx + 0.5 * w, cy + 0.5 * h)

    def _dentro_limites(self, x0: float, y0: float, x1: float, y1: float) -> bool:
        if self.limites is None:
            return True
        lx0, ly0, lx1, ly1 = self.limites
        return (x0 >= lx0) and (x1 <= lx1) and (y0 >= ly0) and (y1 <= ly1)

    def livre(self, x0: float, y0: float, x1: float, y1: float, pad: float = 0.45, checar_limites: bool = True) -> bool:
        if checar_limites and not self._dentro_limites(x0, y0, x1, y1):
            return False
        xa, ya, xb, yb = x0 - pad, y0 - pad, x1 + pad, y1 + pad
        for cx0, cy0, cx1, cy1 in self.caixas:
            if xa < cx1 and xb > cx0 and ya < cy1 and yb > cy0:
                return False
        return True

    def alocar(
        self,
        cx: float,
        cy: float,
        w: float,
        h: float,
        pad: float = 0.45,
        passo: float = 1.6,
        max_aneis: int = 24,
        prefer_offsets: list[tuple[float, float]] | None = None,
        limites_locais: tuple[float, float, float, float] | None = None,
    ) -> tuple[float, float, bool]:
        """
        Retorna `(nx, ny, deslocou)` para um elemento de largura `w` e altura `h` (em mm)
        ancorado em `(cx, cy)`, garantindo 0 sobreposição com todas as caixas já registradas.
        """
        hw, hh = 0.5 * w, 0.5 * h
        lim_orig = self.limites
        if limites_locais is not None:
            self.limites = limites_locais

        try:
            # 1) Testa offsets preferenciais primeiro (ex.: dentro do cômodo ou dos 2 lados da parede)
            if prefer_offsets:
                for ox, oy in prefer_offsets:
                    tx, ty = cx + ox, cy + oy
                    if self.livre(tx - hw, ty - hh, tx + hw, ty + hh, pad=pad):
                        self.registrar(tx - hw, ty - hh, tx + hw, ty + hh)
                        desl = math.hypot(tx - cx, ty - cy) > max(2.2, 0.45 * min(w, h))
                        return tx, ty, desl

            # 2) Testa a própria âncora (cx, cy)
            if self.livre(cx - hw, cy - hh, cx + hw, cy + hh, pad=pad):
                self.registrar(cx - hw, cy - hh, cx + hw, cy + hh)
                return cx, cy, False

            # 3) Busca em espiral (16 direções por anel)
            angulos = [k * (2.0 * math.pi / 16.0) for k in range(16)]
            for anel in range(1, max_aneis + 1):
                r = anel * passo
                for ang in angulos:
                    tx = cx + r * math.cos(ang)
                    ty = cy + r * math.sin(ang)
                    if self.livre(tx - hw, ty - hh, tx + hw, ty + hh, pad=pad):
                        self.registrar(tx - hw, ty - hh, tx + hw, ty + hh)
                        desl = math.hypot(tx - cx, ty - cy) > max(2.0, 0.40 * min(w, h))
                        return tx, ty, desl

            # 4) Expansão extra fora dos limites locais (sempre dentro dos limites da folha)
            self.limites = lim_orig
            for anel in range(1, max_aneis + 16):
                r = anel * (passo * 1.45)
                for ang in angulos:
                    tx = cx + r * math.cos(ang)
                    ty = cy + r * math.sin(ang)
                    if self.livre(tx - hw, ty - hh, tx + hw, ty + hh, pad=pad * 0.7):
                        self.registrar(tx - hw, ty - hh, tx + hw, ty + hh)
                        return tx, ty, True

            # Fallback extremo (clamp nos limites da folha)
            tx, ty = cx, cy
            if lim_orig is not None:
                lx0, ly0, lx1, ly1 = lim_orig
                tx = max(lx0 + hw, min(lx1 - hw, tx))
                ty = max(ly0 + hh, min(ly1 - hh, ty))
            self.registrar(tx - hw, ty - hh, tx + hw, ty + hh)
            return tx, ty, (math.hypot(tx - cx, ty - cy) > 1.8)
        finally:
            self.limites = lim_orig


def _largura_texto_mm(ctx: _ContextoPranchaA3, texto: str, size_pt: float, bold: bool = False) -> float:
    fonte = ctx.f_bld if bold else ctx.f_reg
    return max(1.0, pdfmetrics.stringWidth(str(texto or ""), fonte, size_pt) / mm)


def _desenhar_halo_branco(ctx: _ContextoPranchaA3, cx_mm: float, cy_mm: float, w_mm: float, h_mm: float, pad_mm: float = 0.55):
    c = ctx.c
    c.saveState()
    c.setFillColorRGB(1.0, 1.0, 1.0)
    c.rect((cx_mm - 0.5 * w_mm - pad_mm) * mm, (cy_mm - 0.5 * h_mm - pad_mm) * mm, (w_mm + 2 * pad_mm) * mm, (h_mm + 2 * pad_mm) * mm, stroke=0, fill=1)
    c.restoreState()


def _desenhar_leader_fino(ctx: _ContextoPranchaA3, ax_mm: float, ay_mm: float, tx_mm: float, ty_mm: float, cor=(0.35, 0.38, 0.42)):
    """Desenha linha de chamada fina (leader) com ponto âncora quando um símbolo foi deslocado p/ evitar colisão."""
    dist = math.hypot(tx_mm - ax_mm, ty_mm - ay_mm)
    if dist < 1.8:
        return
    c = ctx.c
    c.saveState()
    c.setDash([], 0)
    c.setLineWidth(0.11 * mm)
    if ctx.eh_mono:
        c.setStrokeColorRGB(0.38, 0.38, 0.38)
        c.setFillColorRGB(0.30, 0.30, 0.30)
    else:
        c.setStrokeColorRGB(*cor)
        c.setFillColorRGB(*cor)
    c.line(ax_mm * mm, ay_mm * mm, tx_mm * mm, ty_mm * mm)
    c.circle(ax_mm * mm, ay_mm * mm, 0.45 * mm, stroke=0, fill=1)
    c.restoreState()


def _posicionar_e_desenhar_norte_ao_lado(
    ctx: _ContextoPranchaA3,
    b_x0_mm: float,
    b_y0_mm: float,
    b_x1_mm: float,
    b_y1_mm: float,
    vp_limites: tuple[float, float, float, float],
    colisor: _GerenciadorColisaoPDF,
    raio_mm: float = 6.2,
    rot90: bool = False,
) -> tuple[float, float]:
    """
    Posiciona o Símbolo de Norte NO ALTO AO LADO DA CONSTRUÇÃO (fora das Notas Técnicas e
    fora das paredes/cotas/bolhas de corte), preferindo o topo-direito adjacente à edificação.
    """
    vx0, vy0, vx1, vy1 = vp_limites
    w_n = raio_mm * 2.35
    h_n = raio_mm * 2.65  # inclui letra "N" acima do círculo

    # Candidatos em ordem de preferência: alto à direita da construção -> alto à esquerda -> cantos superiores
    cands = [
        (min(vx1 - w_n * 0.5 - 2.0, b_x1_mm + 17.0), min(vy1 - h_n * 0.5 - 1.5, b_y1_mm - 4.0)),
        (min(vx1 - w_n * 0.5 - 2.0, b_x1_mm + 24.0), min(vy1 - h_n * 0.5 - 1.5, b_y1_mm + 2.0)),
        (max(vx0 + w_n * 0.5 + 2.0, b_x0_mm - 18.0), min(vy1 - h_n * 0.5 - 1.5, b_y1_mm - 4.0)),
        (vx1 - w_n * 0.5 - 3.0, vy1 - h_n * 0.5 - 2.5),
        (vx0 + w_n * 0.5 + 3.0, vy1 - h_n * 0.5 - 2.5),
    ]
    # Filtra candidatos que invadem a construção (com margem 8 mm)
    prefs = []
    for cx_c, cy_c in cands:
        fora_obra = (cx_c - 0.5 * w_n >= b_x1_mm + 5.5) or (cx_c + 0.5 * w_n <= b_x0_mm - 5.5) or (cy_c - 0.5 * h_n >= b_y1_mm + 4.0)
        if fora_obra:
            prefs.append((cx_c - cands[0][0], cy_c - cands[0][1]))
    if not prefs:
        prefs = [(0.0, 0.0), (vx1 - w_n * 0.5 - 3.0 - cands[0][0], vy1 - h_n * 0.5 - 2.5 - cands[0][1])]

    nx, ny, _ = colisor.alocar(
        cands[0][0], cands[0][1], w_n, h_n,
        pad=1.2, passo=2.5, max_aneis=14, prefer_offsets=prefs,
    )
    _desenhar_halo_branco(ctx, nx, ny + 0.6, w_n, h_n, pad_mm=0.6)
    _desenhar_norte_grafico(ctx, nx, ny - 0.6, raio_mm=raio_mm, rot90=rot90)
    return nx, ny



def _desenhar_moldura_e_carimbo(
    ctx: _ContextoPranchaA3,
    cod_prancha: str,
    disciplina: str,
    titulo_prancha: str,
    escala_str: str,
    num_folha: int,
    total_folhas: int,
    pavimento_nome: str,
    chave_legenda: str | None = None,
    notas_extra: list[str] | None = None,
    mostrar_norte: bool = False,
    escala_grafica_den: int | None = None,
    mini_planta_dados: dict | None = None,
    amb_destaque_mini: str | None = None,
    formato_folha: str = "A3",
):
    c = ctx.c
    car = ctx.car
    dim_f = ca3.obter_dimensoes_folha_abnt(formato_folha, com_legenda=bool(chave_legenda))
    f_larg, f_alt = dim_f["larg_mm"], dim_f["alt_mm"]
    cod_fmt = dim_f["formato"]
    c.setPageSize((f_larg * mm, f_alt * mm))

    xL, xR = dim_f["xL"], dim_f["xR"]
    yB, yT = dim_f["yB"], dim_f["yT"]

    # 1. Borda externa do papel + Moldura normativa 0,70 mm
    ctx.set_pena("linha_tabela")
    c.rect(0, 0, f_larg * mm, f_alt * mm, stroke=1, fill=0)
    ctx.set_pena("borda_folha")
    c.rect(xL * mm, yB * mm, (xR - xL) * mm, (yT - yB) * mm, stroke=1, fill=0)

    # Marcas de dobramento ABNT NBR 16752 (A3 / A2 / A1 / A0 -> A4)
    if car.get("marcas_dobramento", True):
        ctx.set_pena("linha_tabela")
        for x_dob in dim_f["dobras_x"]:
            if 10.0 < x_dob < f_larg - 10.0:
                c.line(x_dob * mm, 0, x_dob * mm, 6.0 * mm)
                c.line(x_dob * mm, (f_alt - 6.0) * mm, x_dob * mm, f_alt * mm)
        for y_dob in dim_f["dobras_y"]:
            if 10.0 < y_dob < f_alt - 10.0:
                c.line(0, y_dob * mm, 6.0 * mm, y_dob * mm)
                c.line((f_larg - 6.0) * mm, y_dob * mm, f_larg * mm, y_dob * mm)

    # 2. CARIMBO PROFISSIONAL ABNT (178 x 48 mm no canto inferior direito: x=232..410, y=10..58)
    cx0, cy0 = xR - ca3.CARIMBO_LARG_MM, yB
    cw, ch = ca3.CARIMBO_LARG_MM, ca3.CARIMBO_ALT_MM

    ctx.set_fill(1.0, 1.0, 1.0)
    c.rect(cx0 * mm, cy0 * mm, cw * mm, ch * mm, stroke=0, fill=1)
    ctx.set_pena("borda_carimbo")
    c.rect(cx0 * mm, cy0 * mm, cw * mm, ch * mm, stroke=1, fill=0)

    y_h1 = cy0 + ch - 12.0  # faixa superior 12 mm
    y_r2 = cy0 + 24.0       # linha 2 (12 mm)
    y_r3 = cy0 + 12.0       # linha 3 (12 mm)
    x_pr = cx0 + cw - 34.0  # coluna direita p/ Nº PRANCHA (34 mm)

    if ctx.eh_carimbo_moderno:
        ctx.set_fill(0.10, 0.16, 0.26)
        c.rect(cx0 * mm, y_h1 * mm, cw * mm, 12.0 * mm, stroke=0, fill=1)
        cor_hdr_1, cor_hdr_2 = (1.0, 1.0, 1.0), (0.82, 0.90, 0.98)
    else:
        # Estilo Executivo Limpo Branco (fiel aos cadernos Natália & André e Gustavo & Júlia!)
        cor_hdr_1, cor_hdr_2 = (0.05, 0.05, 0.06), (0.28, 0.30, 0.34)

    x_txt_hdr = cx0 + 2.5
    if ctx.logo_reader is not None:
        try:
            c.drawImage(ctx.logo_reader, (cx0 + 2.0) * mm, (y_h1 + 1.0) * mm, width=21.0 * mm, height=10.0 * mm, preserveAspectRatio=True, mask="auto")
            x_txt_hdr = cx0 + 25.0
        except Exception:
            pass
    else:
        c.setStrokeColorRGB(*(cor_hdr_1 if not ctx.eh_carimbo_moderno else (0.35, 0.78, 0.98)))
        c.setLineWidth(0.35 * mm)
        c.rect((cx0 + 2.8) * mm, (y_h1 + 1.8) * mm, 8.2 * mm, 8.2 * mm, stroke=1, fill=0)
        c.line((cx0 + 2.8) * mm, (y_h1 + 1.8) * mm, (cx0 + 11.0) * mm, (y_h1 + 10.0) * mm)
        x_txt_hdr = cx0 + 13.5

    email_str = f"  •  {car['email']}" if str(car.get("email", "")).strip() else ""
    ctx.txt(x_txt_hdr, y_h1 + 7.2, str(car.get("escritorio", "ARQUITETURA & URBANISMO")).upper(), size_pt=7.8, bold=True, cor=cor_hdr_1, max_w_mm=cw - (x_txt_hdr - cx0) - 35)
    ctx.txt(x_txt_hdr, y_h1 + 2.6, f"ARQ. RESP.: {car.get('responsavel', '')}  •  {car.get('registro_cau', '')}{email_str}", size_pt=5.8, cor=cor_hdr_2, max_w_mm=cw - (x_txt_hdr - cx0) - 35)

    # Disciplina no topo direito do carimbo
    if ctx.eh_carimbo_moderno:
        ctx.set_fill(0.05, 0.45, 0.72)
        c.rect((x_pr + 1.5) * mm, (y_h1 + 2.0) * mm, 31.0 * mm, 8.0 * mm, stroke=0, fill=1)
        ctx.txt(x_pr + 17.0, y_h1 + 4.8, disciplina.upper()[:16], size_pt=6.4, bold=True, align="center", cor=(1.0, 1.0, 1.0))
    else:
        ctx.set_pena("borda_tabela")
        c.line(x_pr * mm, y_h1 * mm, x_pr * mm, (cy0 + ch) * mm)
        ctx.txt(x_pr + 17.0, y_h1 + 7.4, "DISCIPLINA", size_pt=4.8, bold=True, align="center", cor=(0.35, 0.38, 0.42))
        ctx.txt(x_pr + 17.0, y_h1 + 2.8, disciplina.upper()[:15], size_pt=6.8, bold=True, align="center")

    # Grade interna do carimbo
    ctx.set_pena("borda_tabela")
    c.line(cx0 * mm, y_h1 * mm, (cx0 + cw) * mm, y_h1 * mm)
    c.line(cx0 * mm, y_r2 * mm, (cx0 + cw) * mm, y_r2 * mm)
    c.line(cx0 * mm, y_r3 * mm, (cx0 + cw) * mm, y_r3 * mm)
    c.line(x_pr * mm, cy0 * mm, x_pr * mm, y_h1 * mm)

    x_mid2 = cx0 + 70.0
    ctx.set_pena("linha_tabela")
    c.line(x_mid2 * mm, y_r2 * mm, x_mid2 * mm, y_h1 * mm)
    for xv in (cx0 + 28.0, cx0 + 62.0, cx0 + 90.0):
        c.line(xv * mm, cy0 * mm, xv * mm, y_r3 * mm)

    # Linha 2: CLIENTES / PROJETO  |  LOCAL / OBRA / PAVIMENTO
    ctx.txt(cx0 + 2.0, y_h1 - 3.3, "CLIENTES / PROJETO:", size_pt=4.8, bold=True, cor=(0.35, 0.38, 0.44))
    ctx.txt(cx0 + 2.0, y_h1 - 6.8, str(car.get("cliente", "")).upper(), size_pt=6.6, bold=True, max_w_mm=66.0)
    ctx.txt(cx0 + 2.0, y_h1 - 10.2, str(car.get("projeto", "")), size_pt=5.6, max_w_mm=66.0)

    ctx.txt(x_mid2 + 2.0, y_h1 - 3.3, "ENDEREÇO / PAVIMENTO:", size_pt=4.8, bold=True, cor=(0.35, 0.38, 0.44))
    ctx.txt(x_mid2 + 2.0, y_h1 - 6.8, str(car.get("obra_endereco", "")), size_pt=6.2, bold=True, max_w_mm=70.0)
    ctx.txt(x_mid2 + 2.0, y_h1 - 10.2, f"Pavimento: {pavimento_nome}", size_pt=5.6, max_w_mm=70.0)

    # Linha 3: CONTEÚDO DA PRANCHA
    ctx.txt(cx0 + 2.0, y_r2 - 3.3, "CONTEÚDO DA PRANCHA:", size_pt=4.8, bold=True, cor=(0.35, 0.38, 0.44))
    ctx.txt(cx0 + 2.0, y_r2 - 8.8, titulo_prancha.upper(), size_pt=7.8, bold=True, max_w_mm=x_pr - cx0 - 4.0)

    # Linha 4: ESCALA | ETAPA | DATA / REV. | ARQUIVO
    ctx.txt(cx0 + 1.8, y_r3 - 3.2, "ESCALA:", size_pt=4.8, bold=True, cor=(0.35, 0.38, 0.44))
    ctx.txt(cx0 + 14.0, y_r3 - 8.6, escala_str, size_pt=7.4, bold=True, align="center", max_w_mm=25.0)

    ctx.txt(cx0 + 29.8, y_r3 - 3.2, "ETAPA:", size_pt=4.8, bold=True, cor=(0.35, 0.38, 0.44))
    ctx.txt(cx0 + 45.0, y_r3 - 8.6, str(car.get("fase", "PROJETO EXECUTIVO"))[:18], size_pt=6.0, bold=True, align="center", max_w_mm=32.0)

    ctx.txt(cx0 + 63.8, y_r3 - 3.2, "DATA / REV.:", size_pt=4.8, bold=True, cor=(0.35, 0.38, 0.44))
    ctx.txt(cx0 + 76.0, y_r3 - 8.6, f"{car.get('data', '')} ({car.get('revisao', 'R00')})", size_pt=5.8, bold=True, align="center", max_w_mm=26.0)

    ctx.txt(cx0 + 91.8, y_r3 - 3.2, "ARQUIVO:", size_pt=4.8, bold=True, cor=(0.35, 0.38, 0.44))
    ctx.txt(cx0 + 91.8, y_r3 - 8.6, str(car.get("arquivo_ref", "Projeto_Executivo.dwg")), size_pt=5.4, max_w_mm=x_pr - (cx0 + 93.0))

    # Coluna direita: CÓDIGO + Nº PRANCHA (01/XX) bem destacado igual aos cadernos reais!
    ctx.txt(x_pr + 17.0, y_h1 - 3.8, "CÓDIGO", size_pt=5.0, bold=True, align="center", cor=(0.35, 0.38, 0.44))
    ctx.txt(x_pr + 17.0, y_h1 - 10.2, cod_prancha, size_pt=10.5, bold=True, align="center")
    ctx.txt(x_pr + 17.0, y_r2 - 3.6, "Nº PRANCHA", size_pt=5.0, bold=True, align="center", cor=(0.35, 0.38, 0.44))
    ctx.txt(x_pr + 17.0, y_r2 - 10.2, f"{num_folha:02d}/{total_folhas:02d}", size_pt=11.0, bold=True, align="center")
    ctx.txt(x_pr + 17.0, y_r3 - 4.8, f"{cod_fmt} • ABNT NBR 16752", size_pt=5.0, bold=True, align="center", cor=(0.35, 0.38, 0.44))
    ctx.txt(x_pr + 17.0, y_r3 - 9.2, "UNID.: METROS (m)", size_pt=5.0, align="center", cor=(0.35, 0.38, 0.44))

    # 3. ESCALA GRÁFICA discreta à esquerda do carimbo
    if escala_grafica_den and escala_grafica_den > 0:
        _desenhar_escala_grafica(ctx, xL + 4.0, yB + 4.0, escala_grafica_den)

    # 4. COLUNA LATERAL DE LEGENDA TÉCNICA & NOTAS (acima do carimbo: x=324..410, y=58..287)
    if chave_legenda:
        lx0 = xR - ca3.LEGENDA_LARG_MM
        ly0 = cy0 + ch
        lw = ca3.LEGENDA_LARG_MM
        lh = yT - ly0

        ctx.set_fill(1.0, 1.0, 1.0)
        c.rect(lx0 * mm, ly0 * mm, lw * mm, lh * mm, stroke=0, fill=1)
        ctx.set_pena("borda_tabela")
        c.rect(lx0 * mm, ly0 * mm, lw * mm, lh * mm, stroke=1, fill=0)

        if ctx.eh_carimbo_moderno:
            ctx.set_fill(0.14, 0.21, 0.32)
            c.rect(lx0 * mm, (yT - 7.0) * mm, lw * mm, 7.0 * mm, stroke=0, fill=1)
            ctx.txt(lx0 + 3.0, yT - 4.9, "LEGENDA & CONVENÇÕES", size_pt=6.8, bold=True, cor=(1.0, 1.0, 1.0))
        else:
            c.line(lx0 * mm, (yT - 7.0) * mm, (lx0 + lw) * mm, (yT - 7.0) * mm)
            ctx.txt(lx0 + 3.0, yT - 4.9, "LEGENDA:", size_pt=7.0, bold=True)

        y_cur = yT - 12.2
        itens_leg = ca3.LEGENDAS_PRANCHA.get(chave_legenda, [])
        for tipo_it, pena_it, desc_it in itens_leg:
            if y_cur < ly0 + 52.0:
                break
            _desenhar_simbolo_legenda(ctx, tipo_it, pena_it, lx0, y_cur)
            ctx.txt(lx0 + 14.5, y_cur, desc_it, size_pt=5.8, max_w_mm=lw - 16.5)
            y_cur -= 6.0

        # Mini Planta-Chave (localização do ambiente/corte)
        if mini_planta_dados is not None and y_cur > ly0 + 50.0:
            y_cur -= 2.0
            ctx.set_pena("borda_tabela")
            c.line(lx0 * mm, y_cur * mm, (lx0 + lw) * mm, y_cur * mm)
            ctx.txt(lx0 + 3.0, y_cur - 4.2, "PLANTA-CHAVE DE LOCALIZAÇÃO", size_pt=6.0, bold=True)
            h_mini = min(44.0, max(28.0, y_cur - ly0 - 42.0))
            _desenhar_mini_planta_chave(ctx, mini_planta_dados, lx0 + 4.0, y_cur - 6.5 - h_mini, lw - 8.0, h_mini, amb_destaque=amb_destaque_mini)
            y_cur = y_cur - 8.5 - h_mini

        # Norte Gráfico movido para o alto ao lado da construção (dentro da área de desenho)
        # — mantém a caixa de NOTAS TÉCNICAS 100% limpa e sem sobreposição!

        # Notas Técnicas no rodapé da coluna lateral
        y_not_top = min(y_cur - 2.0, ly0 + 42.0)
        if y_not_top > ly0 + 14.0:
            ctx.set_pena("borda_tabela")
            c.line(lx0 * mm, y_not_top * mm, (lx0 + lw) * mm, y_not_top * mm)
            ctx.txt(lx0 + 3.0, y_not_top - 4.2, "NOTAS TÉCNICAS:", size_pt=6.0, bold=True)
            linhas_n = list(notas_extra or [])
            for ln in str(car.get("notas_gerais", "")).splitlines():
                if ln.strip():
                    linhas_n.append(ln.strip())
            yn = y_not_top - 8.4
            for ln in linhas_n:
                palavras = ln.split()
                atual = ""
                for pal in palavras:
                    cand = f"{atual} {pal}".strip()
                    if pdfmetrics.stringWidth(cand, ctx.f_reg, 5.4) > (lw - 6.0) * mm and atual:
                        if yn >= ly0 + 2.8:
                            ctx.txt(lx0 + 3.0, yn, atual, size_pt=5.4, cor=(0.20, 0.22, 0.26))
                            yn -= 3.5
                        atual = pal
                    else:
                        atual = cand
                if atual and yn >= ly0 + 2.8:
                    ctx.txt(lx0 + 3.0, yn, atual, size_pt=5.4, cor=(0.20, 0.22, 0.26))
                    yn -= 3.8

    ctx.reset_dash()


def _desenhar_amostra_hachura(ctx: _ContextoPranchaA3, x_mm: float, y_mm: float, w_mm: float, h_mm: float, mat: str):
    c = ctx.c
    c.saveState()
    if mat == "gesso":
        ctx.set_fill(0.88, 0.84, 0.94)
        c.rect(x_mm * mm, y_mm * mm, w_mm * mm, h_mm * mm, stroke=0, fill=1)
    elif mat == "concreto":
        ctx.set_fill(0.84, 0.85, 0.87)
        c.rect(x_mm * mm, y_mm * mm, w_mm * mm, h_mm * mm, stroke=0, fill=1)
        ctx.set_pena("hachura")
        for dx in (2.0, 5.0, 8.0):
            c.circle((x_mm + dx) * mm, (y_mm + 2.0) * mm, 0.35 * mm, stroke=1, fill=0)
    elif mat == "solo":
        p = c.beginPath()
        p.rect(x_mm * mm, y_mm * mm, w_mm * mm, h_mm * mm)
        c.clipPath(p, stroke=0, fill=0)
        ctx.set_pena("hachura")
        for dx in (0.5, 1.8, 3.1):
            c.line((x_mm + dx) * mm, y_mm * mm, (x_mm + dx + 2.5) * mm, (y_mm + h_mm) * mm)
        for dx in (5.0, 6.3, 7.6):
            c.line((x_mm + dx) * mm, (y_mm + h_mm) * mm, (x_mm + dx + 2.5) * mm, y_mm * mm)
    else:
        p = c.beginPath()
        p.rect(x_mm * mm, y_mm * mm, w_mm * mm, h_mm * mm)
        c.clipPath(p, stroke=0, fill=0)
        ctx.set_pena("hachura")
        t = -h_mm
        while t < w_mm + h_mm:
            c.line((x_mm + t) * mm, y_mm * mm, (x_mm + t + h_mm) * mm, (y_mm + h_mm) * mm)
            t += 1.9
    c.restoreState()
    ctx.set_pena("borda_tabela")
    c.rect(x_mm * mm, y_mm * mm, w_mm * mm, h_mm * mm, stroke=1, fill=0)


def _desenhar_norte_grafico(ctx: _ContextoPranchaA3, cx_mm: float, cy_mm: float, raio_mm: float = 7.2, rot90: bool = False):
    c = ctx.c
    c.saveState()
    c.translate(cx_mm * mm, cy_mm * mm)
    if rot90:
        c.rotate(90)
    ctx.set_pena("borda_carimbo")
    c.circle(0, 0, raio_mm * mm, stroke=1, fill=0)
    p = c.beginPath()
    p.moveTo(0, (raio_mm * 0.92) * mm)
    p.lineTo((-raio_mm * 0.42) * mm, (-raio_mm * 0.55) * mm)
    p.lineTo(0, (-raio_mm * 0.22) * mm)
    p.lineTo((raio_mm * 0.42) * mm, (-raio_mm * 0.55) * mm)
    p.close()
    ctx.set_fill(0.08, 0.08, 0.08)
    c.drawPath(p, stroke=1, fill=1)
    ctx.txt(0.0, raio_mm + 1.4, "N", size_pt=7.2, bold=True, align="center")
    c.restoreState()


def _desenhar_escala_grafica(ctx: _ContextoPranchaA3, x_mm: float, y_mm: float, escala_den: int):
    c = ctx.c
    passo_m = 0.5 if escala_den <= 25 else (1.0 if escala_den <= 75 else 2.0)
    fator = 1000.0 / float(escala_den)
    passo_mm = passo_m * fator
    n_seg = 4
    h_bar = 1.8

    ctx.txt(x_mm, y_mm + 4.4, f"ESCALA GRÁFICA 1:{escala_den} (m)", size_pt=5.4, bold=True)
    ctx.set_pena("borda_tabela")
    for i in range(n_seg):
        xs = x_mm + i * passo_mm
        ctx.set_fill(*(0.08, 0.08, 0.08) if i % 2 == 0 else (1.0, 1.0, 1.0))
        c.rect(xs * mm, y_mm * mm, passo_mm * mm, h_bar * mm, stroke=1, fill=1)
        ctx.txt(xs, y_mm - 2.5, f"{i * passo_m:g}", size_pt=5.0, align="center")
    ctx.txt(x_mm + n_seg * passo_mm, y_mm - 2.5, f"{n_seg * passo_m:g}m", size_pt=5.0, align="center")


def _desenhar_mini_planta_chave(ctx: _ContextoPranchaA3, dados: dict, x_mm: float, y_mm: float, w_mm: float, h_mm: float, amb_destaque: str | None = None):
    c = ctx.c
    b = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]
    bx0, by0, bx1, by1 = float(b[0]), float(b[1]), float(b[2]), float(b[3])
    esc = max((bx1 - bx0) * 1000.0 / max(10.0, w_mm * 0.90), (by1 - by0) * 1000.0 / max(10.0, h_mm * 0.90))
    to_mm, _ = _criar_transformacao_vp(bx0, by0, bx1, by1, x_mm, y_mm, w_mm, h_mm, max(50, int(math.ceil(esc))))

    if amb_destaque:
        amb_o = next((a for a in dados.get("ambientes", []) if a["nome"] == amb_destaque), None)
        if amb_o and len(amb_o.get("poligono", [])) >= 4:
            p = c.beginPath()
            pts = [to_mm(pt[0], pt[1]) for pt in amb_o["poligono"]]
            p.moveTo(pts[0][0] * mm, pts[0][1] * mm)
            for px, py in pts[1:]:
                p.lineTo(px * mm, py * mm)
            p.close()
            ctx.set_fill(0.84, 0.92, 0.99)
            c.drawPath(p, stroke=0, fill=1)
            mx, my = to_mm(float(amb_o["cx"]), float(amb_o["cy"]))
            ctx.txt(mx, my - 1.0, amb_destaque[:12], size_pt=4.6, bold=True, align="center")

    ctx.set_pena("paredes_vista")
    c.setLineWidth(0.14 * mm)
    for w in dados.get("paredes", []):
        p1 = to_mm(float(w["x1"]), float(w["y1"]))
        p2 = to_mm(float(w["x2"]), float(w["y2"]))
        c.line(p1[0] * mm, p1[1] * mm, p2[0] * mm, p2[1] * mm)


def _desenhar_tabela_pdf(
    ctx: _ContextoPranchaA3,
    x_mm: float,
    y_topo_mm: float,
    larg_total_mm: float,
    titulo: str,
    colunas: list[str],
    linhas: list[list[str]],
    pesos_cols: list[float] | None = None,
    y_min_mm: float = 14.0,
    font_pt: float = 6.0,
    h_lin_mm: float = 4.8,
) -> float:
    """Tabela técnica limpa em Arial com penas ABNT. Retorna y final (mm)."""
    c = ctx.c
    n_cols = max(1, len(colunas))
    pesos = pesos_cols if (pesos_cols and len(pesos_cols) == n_cols) else [1.0] * n_cols
    soma_p = sum(pesos)
    largs = [larg_total_mm * (p / soma_p) for p in pesos]

    y = y_topo_mm
    h_tit = 5.8
    h_cab = 5.2

    if ctx.eh_carimbo_moderno:
        ctx.set_fill(0.10, 0.16, 0.26)
        c.rect(x_mm * mm, (y - h_tit) * mm, larg_total_mm * mm, h_tit * mm, stroke=0, fill=1)
        ctx.txt(x_mm + 2.5, y - 4.1, titulo.upper(), size_pt=font_pt + 0.7, bold=True, cor=(1.0, 1.0, 1.0), max_w_mm=larg_total_mm - 5.0)
    else:
        ctx.set_fill(0.93, 0.94, 0.96)
        c.rect(x_mm * mm, (y - h_tit) * mm, larg_total_mm * mm, h_tit * mm, stroke=0, fill=1)
        ctx.txt(x_mm + 2.5, y - 4.1, titulo.upper(), size_pt=font_pt + 0.7, bold=True, max_w_mm=larg_total_mm - 5.0)
    y -= h_tit

    ctx.set_fill(0.97, 0.975, 0.985)
    c.rect(x_mm * mm, (y - h_cab) * mm, larg_total_mm * mm, h_cab * mm, stroke=0, fill=1)
    ctx.set_pena("borda_tabela")
    c.line(x_mm * mm, y * mm, (x_mm + larg_total_mm) * mm, y * mm)
    xc = x_mm
    for wc, col in zip(largs, colunas):
        ctx.txt(xc + 1.5, y - 3.6, str(col), size_pt=font_pt, bold=True, max_w_mm=wc - 2.5)
        xc += wc
    y -= h_cab
    c.line(x_mm * mm, y * mm, (x_mm + larg_total_mm) * mm, y * mm)

    y_ini_corpo = y
    for idx_r, row in enumerate(linhas):
        if y - h_lin_mm < y_min_mm:
            break
        eh_total = any(str(v).strip().upper().startswith("TOTAL") for v in row)
        if eh_total:
            ctx.set_fill(0.90, 0.94, 0.92)
            c.rect(x_mm * mm, (y - h_lin_mm) * mm, larg_total_mm * mm, h_lin_mm * mm, stroke=0, fill=1)
        elif idx_r % 2 == 1:
            ctx.set_fill(0.975, 0.98, 0.985)
            c.rect(x_mm * mm, (y - h_lin_mm) * mm, larg_total_mm * mm, h_lin_mm * mm, stroke=0, fill=1)

        xc = x_mm
        for wc, val in zip(largs, row):
            ctx.txt(xc + 1.5, y - h_lin_mm + 1.5, str(val), size_pt=font_pt, bold=eh_total, max_w_mm=wc - 2.5)
            xc += wc
        y -= h_lin_mm
        ctx.set_pena("linha_tabela")
        c.line(x_mm * mm, y * mm, (x_mm + larg_total_mm) * mm, y * mm)

    ctx.set_pena("linha_tabela")
    xc = x_mm
    for wc in largs[:-1]:
        xc += wc
        c.line(xc * mm, (y_ini_corpo + h_cab) * mm, xc * mm, y * mm)
    ctx.set_pena("borda_tabela")
    c.rect(x_mm * mm, y * mm, larg_total_mm * mm, (y_topo_mm - y) * mm, stroke=1, fill=0)
    return y - 4.0


# ==============================================================================
# CHAMADAS DE DETALHE (DET. 01, DET. 02...) + MOTOR DE PLANTA E VISTAS
# ==============================================================================

def sugerir_detalhes_automaticos(dados: dict, cfg_global: dict) -> str:
    """Sugere chamadas de detalhe ampliadas (1:25) automáticas para Banheiros, Cozinhas e Lavanderias."""
    dados.setdefault("detalhes_executivo", [])
    novos = []
    idx = 1
    for amb in dados.get("ambientes", []):
        nu = normalizar_texto(amb.get("nome", ""))
        if any(k in nu for k in ("BANH", "LAVAB", "WC", "COZINH", "GOURMET", "LAVAND")):
            bx0, by0, bx1, by1 = amb["bounds"]
            pad = 0.25
            novos.append(
                ca3.criar_chamada_detalhe(
                    idx=idx,
                    titulo=f"Detalhamento — {amb['nome']}",
                    origem="Planta Baixa",
                    ambiente_ref=amb["nome"],
                    x0=bx0 - pad,
                    y0=by0 - pad,
                    x1=bx1 + pad,
                    y1=by1 + pad,
                    escala="1:25",
                    formato_chamada="Retângulo Tracejado",
                    incluir_moveis=True,
                    incluir_marmoraria=True,
                    incluir_eletrica=True,
                    incluir_hidraulica=True,
                    incluir_paginacao=True,
                    notas=f"Conferir pontos elétricos/hidráulicos, paginação de piso e bancadas em {amb['nome']}.",
                )
            )
            idx += 1
    if not novos and dados.get("ambientes"):
        a0 = dados["ambientes"][0]
        bx0, by0, bx1, by1 = a0["bounds"]
        novos.append(
            ca3.criar_chamada_detalhe(
                idx=1,
                titulo=f"Detalhamento — {a0['nome']}",
                origem="Planta Baixa",
                ambiente_ref=a0["nome"],
                x0=bx0 - 0.25, y0=by0 - 0.25, x1=bx1 + 0.25, y1=by1 + 0.25,
                escala="1:25",
            )
        )
    dados["detalhes_executivo"] = novos
    return f"{len(novos)} chamada(s) de detalhamento criada(s) (escala 1:25)!"


def _desenhar_chamadas_detalhe_em_planta(
    ctx: _ContextoPranchaA3,
    detalhes: list[dict],
    to_mm,
    mapa_prancha_det: dict[str, str],
    colisor: _GerenciadorColisaoPDF | None = None,
    layout_manual: dict | None = None,
):
    c = ctx.c
    for det in detalhes:
        if not det.get("ativo", True) or det.get("origem") != "Planta Baixa":
            continue
        p0 = to_mm(float(det["x0"]), float(det["y0"]))
        p1 = to_mm(float(det["x1"]), float(det["y1"]))
        rx, ry = min(p0[0], p1[0]), min(p0[1], p1[1])
        rw, rh = abs(p1[0] - p0[0]), abs(p1[1] - p0[1])
        if rw < 2.0 or rh < 2.0:
            continue

        ctx.set_pena("chamada_detalhe")
        if det.get("formato_chamada") == "Círculo Tracejado":
            cx_c, cy_c = rx + 0.5 * rw, ry + 0.5 * rh
            rad = 0.5 * math.hypot(rw, rh)
            c.circle(cx_c * mm, cy_c * mm, rad * mm, stroke=1, fill=0)
            ax, ay = cx_c + rad * 0.72, cy_c + rad * 0.72
        else:
            c.roundRect(rx * mm, ry * mm, rw * mm, rh * mm, 1.2 * mm, stroke=1, fill=0)
            ax, ay = rx + rw, ry + rh

        ctx.reset_dash()
        r_bol = 4.5
        dm_man = (layout_manual or {}).get(f"DET:{det['id']}") if isinstance((layout_manual or {}).get(f"DET:{det['id']}"), dict) else {}
        if not bool(dm_man.get("visivel", True)):
            continue
        if "x" in dm_man and "y" in dm_man:
            bcx, bcy = to_mm(float(dm_man["x"]), float(dm_man["y"]))
            if colisor is not None:
                colisor.registrar_centro(bcx, bcy, r_bol * 2.1, r_bol * 2.1)
        elif colisor is not None:
            bcx, bcy, _ = colisor.alocar(
                ax + 11.0, ay + 5.0, r_bol * 2.1, r_bol * 2.1,
                pad=0.8, passo=2.2, max_aneis=22,
                prefer_offsets=[(0.0, 0.0), (5.0, 4.0), (-22.0, 4.0), (6.0, -10.0), (-22.0, -10.0)],
            )
        else:
            bcx, bcy = ax + 11.6, ay + 5.0
        ctx.set_pena("chamada_detalhe")
        ctx.reset_dash()
        c.line(ax * mm, ay * mm, bcx * mm, bcy * mm)
        ctx.set_fill(1.0, 1.0, 1.0)
        c.circle(bcx * mm, bcy * mm, r_bol * mm, stroke=1, fill=1)
        c.line((bcx - r_bol) * mm, bcy * mm, (bcx + r_bol) * mm, bcy * mm)
        pr_ref = mapa_prancha_det.get(det["id"], "DET-01")
        ctx.txt(bcx, bcy + 1.1, det["id"], size_pt=5.0, bold=True, align="center", cor=(0.78, 0.08, 0.18))
        ctx.txt(bcx, bcy - 2.7, pr_ref, size_pt=4.5, bold=True, align="center")


def _desenhar_curva_eletroduto(c, p1: tuple[float, float], p2: tuple[float, float], curvatura: float = 0.22):
    """Desenha arco suave Bézier típico de plantas elétricas arquitetônicas (em vez de linhas retas cruzadas)."""
    x1, y1 = p1
    x2, y2 = p2
    dx, dy = x2 - x1, y2 - y1
    L = math.hypot(dx, dy)
    if L < 1.5:
        c.line(x1 * mm, y1 * mm, x2 * mm, y2 * mm)
        return
    nx, ny = -dy / L, dx / L
    off = min(14.0, L * curvatura)
    cx = 0.5 * (x1 + x2) + nx * off
    cy = 0.5 * (y1 + y2) + ny * off
    c.bezier(x1 * mm, y1 * mm, cx * mm, cy * mm, cx * mm, cy * mm, x2 * mm, y2 * mm)




def _desenhar_seta_caimento_telhado(
    ctx: _ContextoPranchaA3,
    cx_mm: float,
    cy_mm: float,
    dx_dir: float,
    dy_dir: float,
    comp_mm: float,
    inc_pct: float,
    colisor: _GerenciadorColisaoPDF | None = None,
):
    """
    Desenha seta normativa de caimento de telhado apontando EXATAMENTE no sentido
    do escoamento da água (da cumeeira para o beiral) + rótulo `i = XX.X%` sem sobreposição.
    """
    c = ctx.c
    L = math.hypot(dx_dir, dy_dir)
    if L < 1e-6:
        return
    ux, uy = dx_dir / L, dy_dir / L
    nx, ny = -uy, ux
    h_len = max(3.5, min(11.0, comp_mm * 0.5))

    x0, y0 = cx_mm - ux * h_len, cy_mm - uy * h_len
    x1, y1 = cx_mm + ux * h_len, cy_mm + uy * h_len

    ctx.set_pena("telhado")
    ctx.reset_dash()
    c.setLineWidth(0.24 * mm)
    c.line(x0 * mm, y0 * mm, x1 * mm, y1 * mm)

    # Ponta da seta (triângulo cheio apontando exatamente para (x1, y1) = sentido da queda d'água)
    ah = 2.2
    aw = 1.15
    p = c.beginPath()
    p.moveTo(x1 * mm, y1 * mm)
    p.lineTo((x1 - ux * ah + nx * aw) * mm, (y1 - uy * ah + ny * aw) * mm)
    p.lineTo((x1 - ux * ah - nx * aw) * mm, (y1 - uy * ah - ny * aw) * mm)
    p.close()
    ctx.set_fill(0.12, 0.12, 0.12)
    c.drawPath(p, stroke=1, fill=1)

    lbl = f"i={inc_pct:.1f}%"
    w_l = _largura_texto_mm(ctx, lbl, 4.4, bold=True) + 0.9
    h_l = 2.3
    tx_pref = cx_mm + nx * (2.2 if abs(ux) > 0.5 else 0.0)
    ty_pref = cy_mm + (2.0 if abs(ux) > 0.5 else 0.0)
    if colisor is not None:
        lx, ly, _ = colisor.alocar(
            tx_pref, ty_pref, w_l, h_l, pad=0.35, passo=1.4, max_aneis=12,
            prefer_offsets=[(0.0, 0.0), (nx * 2.6, ny * 2.6), (-nx * 2.6, -ny * 2.6), (0.0, 2.5), (0.0, -2.5)],
        )
    else:
        lx, ly = tx_pref, ty_pref
    _desenhar_halo_branco(ctx, lx, ly, w_l, h_l, pad_mm=0.25)
    ctx.txt(lx, ly - 0.75, lbl, size_pt=4.4, bold=True, align="center")


def _calcular_aguas_desenho_cobertura(tel: dict, an: dict) -> tuple[list[tuple[tuple[float, float], tuple[float, float]]], list[tuple[float, float, float, float, float, float]]]:
    """
    Calcula:
      1) `linhas_cume_esp`: lista de segmentos `((x1, y1), (x2, y2))` de cumeeiras e espigões (em metros);
      2) `setas_aguas`: lista de `(mx, my, dx_dir, dy_dir, vao_m, inc_pct)` exatamente consistente
         com `motor_3d_ifc._gerar_geometria_um_telhado`!
    """
    bx0, by0, bx1, by1 = [float(v) for v in an["bounds_ef"]]
    rx, ry = float(an["rx"]), float(an["ry"])
    dx_tot = max(0.2, bx1 - bx0)
    dy_tot = max(0.2, by1 - by0)
    num_ag = str(tel.get("num_aguas") or "2 Águas")
    dir_u = normalizar_texto(tel.get("direcao_queda", "Norte / Sul (Cumeeira X)"))

    # Mapeia inclinação real por direção a partir de `an["aguas"]`
    inc_pad = float(an.get("inclinacao_efetiva_pct", tel.get("inclinacao_pct", 30.0)))
    inc_por_dir = {}
    for ag in an.get("aguas") or []:
        cod = normalizar_texto(ag.get("codigo") or ag.get("lado") or "")
        val = float(ag.get("inclinacao_pct", inc_pad))
        if cod.startswith("N"):
            inc_por_dir["N"] = val
        elif cod.startswith("S"):
            inc_por_dir["S"] = val
        elif cod.startswith("L") or cod.startswith("E"):
            inc_por_dir["L"] = val
        elif cod.startswith("O") or cod.startswith("W"):
            inc_por_dir["O"] = val

    linhas_ce: list[tuple[tuple[float, float], tuple[float, float]]] = []
    setas: list[tuple[float, float, float, float, float, float]] = []

    if num_ag == "1 Água":
        cx_m, cy_m = 0.5 * (bx0 + bx1), 0.5 * (by0 + by1)
        if "SUL" in dir_u:
            setas.append((cx_m, cy_m, 0.0, -1.0, dy_tot, inc_por_dir.get("S", inc_pad)))
        elif "LESTE" in dir_u:
            setas.append((cx_m, cy_m, 1.0, 0.0, dx_tot, inc_por_dir.get("L", inc_pad)))
        elif "OESTE" in dir_u:
            setas.append((cx_m, cy_m, -1.0, 0.0, dx_tot, inc_por_dir.get("O", inc_pad)))
        else:  # Norte (+Y)
            setas.append((cx_m, cy_m, 0.0, 1.0, dy_tot, inc_por_dir.get("N", inc_pad)))

    elif num_ag == "2 Águas":
        cumeeira_em_y = ("LESTE" in dir_u) or ("OESTE" in dir_u) or ("CUMEEIRA Y" in dir_u)
        if cumeeira_em_y:
            linhas_ce.append(((rx, by0), (rx, by1)))
            cy_m = 0.5 * (by0 + by1)
            setas.append((0.5 * (bx0 + rx), cy_m, -1.0, 0.0, max(0.3, rx - bx0), inc_por_dir.get("O", inc_pad)))
            setas.append((0.5 * (rx + bx1), cy_m, 1.0, 0.0, max(0.3, bx1 - rx), inc_por_dir.get("L", inc_pad)))
        else:
            linhas_ce.append(((bx0, ry), (bx1, ry)))
            cx_m = 0.5 * (bx0 + bx1)
            setas.append((cx_m, 0.5 * (by0 + ry), 0.0, -1.0, max(0.3, ry - by0), inc_por_dir.get("S", inc_pad)))
            setas.append((cx_m, 0.5 * (ry + by1), 0.0, 1.0, max(0.3, by1 - ry), inc_por_dir.get("N", inc_pad)))

    else:  # 4 Águas
        comp_c = float(tel.get("comp_cumeeira", 0.0))
        if comp_c <= 0.02 and not bool(tel.get("usar_cumeeira_xy", False)):
            comp_c = max(0.0, abs(dx_tot - dy_tot))
        eixo_x = dx_tot >= dy_tot
        half_c = min(0.45 * (dx_tot if eixo_x else dy_tot), 0.5 * comp_c)
        if eixo_x:
            c1 = (max(bx0 + 0.05, rx - half_c), ry)
            c2 = (min(bx1 - 0.05, rx + half_c), ry)
            linhas_ce.extend([(c1, c2), (c1, (bx0, by0)), (c1, (bx0, by1)), (c2, (bx1, by0)), (c2, (bx1, by1))])
            setas.append((0.5 * (bx0 + bx1), 0.5 * (by0 + ry), 0.0, -1.0, max(0.3, ry - by0), inc_por_dir.get("S", inc_pad)))
            setas.append((0.5 * (bx0 + bx1), 0.5 * (ry + by1), 0.0, 1.0, max(0.3, by1 - ry), inc_por_dir.get("N", inc_pad)))
            setas.append((0.5 * (bx0 + c1[0]), ry, -1.0, 0.0, max(0.3, c1[0] - bx0), inc_por_dir.get("O", inc_pad)))
            setas.append((0.5 * (c2[0] + bx1), ry, 1.0, 0.0, max(0.3, bx1 - c2[0]), inc_por_dir.get("L", inc_pad)))
        else:
            c1 = (rx, max(by0 + 0.05, ry - half_c))
            c2 = (rx, min(by1 - 0.05, ry + half_c))
            linhas_ce.extend([(c1, c2), (c1, (bx0, by0)), (c1, (bx1, by0)), (c2, (bx0, by1)), (c2, (bx1, by1))])
            setas.append((0.5 * (bx0 + rx), 0.5 * (by0 + by1), -1.0, 0.0, max(0.3, rx - bx0), inc_por_dir.get("O", inc_pad)))
            setas.append((0.5 * (rx + bx1), 0.5 * (by0 + by1), 1.0, 0.0, max(0.3, bx1 - rx), inc_por_dir.get("L", inc_pad)))
            setas.append((rx, 0.5 * (by0 + c1[1]), 0.0, -1.0, max(0.3, c1[1] - by0), inc_por_dir.get("S", inc_pad)))
            setas.append((rx, 0.5 * (c2[1] + by1), 0.0, 1.0, max(0.3, by1 - c2[1]), inc_por_dir.get("N", inc_pad)))

    return linhas_ce, setas



def _desenhar_planta_vetorial(
    ctx: _ContextoPranchaA3,
    dados: dict,
    cfg_global: dict,
    to_mm,
    fator_mm_m: float,
    modo: str = "arquitetura",
    analise_ele: dict | None = None,
    analise_hid: dict | None = None,
    res_pag: dict | None = None,
    mostrar_moveis: bool = True,
    mostrar_marmoraria: bool = True,
    mostrar_eletrica: bool = False,
    mostrar_hidraulica: bool = False,
    mostrar_paginacao_pisos: bool = False,
    mostrar_forro_luz: bool = False,
    mostrar_cobertura: bool = False,
    mostrar_simbolos_vistas: bool = False,
    mostrar_cotas_gerais: bool = True,
    mostrar_norte_ao_lado: bool = False,
    vp_limites_mm: tuple[float, float, float, float] | None = None,
    detalhes_chamada: list[dict] | None = None,
    mapa_prancha_det: dict[str, str] | None = None,
    cortes_linhas: list[dict] | None = None,
    layout_manual: dict | None = None,
    rot90_planta: bool = False,
):
    """
    Desenha a planta vetorial em escala com:
      1) Toda a geometria arquitetônica/MEP primeiro;
      2) Cotas externas garantidas com halo branco (nunca encobertas por cortes ou símbolos);
      3) Bolhas de corte estendidas para FORA das linhas de cota (zero sobreposição);
      4) Símbolo de Norte no alto ao lado da construção;
      5) Gerenciador de colisão (`_GerenciadorColisaoPDF`) para rótulos de ambientes,
         Rosas de Vistas (V1..V4), bolhas de portas/janelas, móveis, elétrica, luz,
         hidráulica e chamadas de detalhe — nenhum símbolo sobrepõe outro!
    """
    c = ctx.c
    lim_vp = vp_limites_mm or (27.0, 62.0, 322.0, 285.0)
    colisor = _GerenciadorColisaoPDF(limites_mm=lim_vp)

    b = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]
    bx0, by0, bx1, by1 = float(b[0]), float(b[1]), float(b[2]), float(b[3])
    p_bl = to_mm(bx0, by0)
    p_br = to_mm(bx1, by0)
    p_tl = to_mm(bx0, by1)
    p_tr = to_mm(bx1, by1)
    b_x0_mm = min(p_bl[0], p_tl[0])
    b_x1_mm = max(p_br[0], p_tr[0])
    b_y0_mm = min(p_bl[1], p_br[1])
    b_y1_mm = max(p_tl[1], p_tr[1])

    # Coleta rótulos para a Fase 2 (anti-colisão) após desenhar toda a geometria
    pend_pag: list[tuple[float, float, str]] = []
    pend_esq: list[tuple[float, float, float, float, str]] = []
    pend_mov: list[tuple[float, float, str, bool]] = []
    pend_ilu: list[tuple[str, float, float, str]] = []
    pend_hvac: list[tuple[str, float, float, str]] = []
    pend_qdr: list[tuple[str, float, float, str]] = []
    pend_ele: list[tuple[str, float, float, str]] = []
    pend_hid_n: list[tuple[str, float, float, str]] = []
    pend_hid_p: list[tuple[str, float, float, str]] = []
    pend_cob: list[tuple[float, float, str, str]] = []

    # ==========================================================================
    # FASE 1: GEOMETRIA VETORIAL PURA (SEM TEXTOS/BOLHAS AINDA)
    # ==========================================================================

    # 1. Paginação de Pisos (juntas 0.15 mm)
    if mostrar_paginacao_pisos and res_pag is not None:
        for sup in res_pag.get("detalhes_superficies", []):
            if sup.get("tipo_sup") != "piso":
                continue
            for zc in sup.get("zonas_calc", []):
                ctx.set_pena("paginacao")
                hatch = zc.get("geom_hatch")
                if hatch is not None and not hatch.is_empty:
                    geoms = [hatch] if hatch.geom_type == "LineString" else getattr(hatch, "geoms", [])
                    for ls in geoms:
                        pts = [to_mm(pt[0], pt[1]) for pt in ls.coords]
                        if len(pts) >= 2:
                            c.line(pts[0][0] * mm, pts[0][1] * mm, pts[-1][0] * mm, pts[-1][1] * mm)
                ox, oy = zc.get("origem_xy", (0.0, 0.0))
                px_o, py_o = to_mm(ox, oy)
                pend_pag.append((px_o, py_o, f"{zc['revestimento'][:18]} {zc['dim_peca']}"))

    # 2. Paredes (0.50 mm em arquitetura/paginação/detalhes; 0.18 mm atenuada em instalações/forro/cobertura)
    pena_par = "paredes_vista" if modo in ("eletrica", "hidraulica", "forro_luz", "cobertura") else "paredes_corte"
    ctx.set_pena(pena_par)
    for w in dados.get("paredes", []):
        p1 = to_mm(float(w["x1"]), float(w["y1"]))
        p2 = to_mm(float(w["x2"]), float(w["y2"]))
        c.line(p1[0] * mm, p1[1] * mm, p2[0] * mm, p2[1] * mm)

    # 3. Pilares preenchidos em preto técnico
    if dados.get("pilares"):
        ctx.set_pena("estrutura_corte")
        ctx.set_fill(0.08, 0.08, 0.08)
        for pil in dados.get("pilares", []):
            bx, by = float(pil.get("bx", 0.20)), float(pil.get("by", 0.20))
            p0 = to_mm(float(pil["cx"]) - bx / 2.0, float(pil["cy"]) - by / 2.0)
            p1 = to_mm(float(pil["cx"]) + bx / 2.0, float(pil["cy"]) + by / 2.0)
            c.rect(min(p0[0], p1[0]) * mm, min(p0[1], p1[1]) * mm, abs(p1[0] - p0[0]) * mm, abs(p1[1] - p0[1]) * mm, stroke=1, fill=1)

    # 4. Portas & Janelas (traço de vão; bolhas P1/J1 na Fase 2 com anti-colisão!)
    ctx.set_pena("esquadrias_corte")
    for e in dados.get("esquadrias", []):
        if not e.get("ativa", True):
            continue
        p1 = to_mm(float(e["p1_vao"][0]), float(e["p1_vao"][1]))
        p2 = to_mm(float(e["p2_vao"][0]), float(e["p2_vao"][1]))
        c.line(p1[0] * mm, p1[1] * mm, p2[0] * mm, p2[1] * mm)
        if modo in ("arquitetura", "detalhe"):
            pmx, pmy = 0.5 * (p1[0] + p2[0]), 0.5 * (p1[1] + p2[1])
            dx, dy = p2[0] - p1[0], p2[1] - p1[1]
            L = max(1e-4, math.hypot(dx, dy))
            nx_e, ny_e = -dy / L, dx / L
            pend_esq.append((pmx, pmy, nx_e, ny_e, str(e["id"])))

    # 5. Móveis / Marcenaria (geometria)
    if mostrar_moveis and mmov is not None and dados.get("moveis"):
        ctx.set_pena("moveis")
        for idx_m, m_in in enumerate(dados.get("moveis", []), start=1):
            if not m_in.get("ativo", True):
                continue
            m = mmov.normalizar_movel_dict(dict(m_in), idx=idx_m)
            poly_m, (pf0, pf1) = mmov.poligono_planta_movel(m)
            pts_mm = [to_mm(pt[0], pt[1]) for pt in poly_m]
            if len(pts_mm) >= 4:
                p = c.beginPath()
                p.moveTo(pts_mm[0][0] * mm, pts_mm[0][1] * mm)
                for px, py in pts_mm[1:]:
                    p.lineTo(px * mm, py * mm)
                p.close()
                ctx.set_fill(0.98, 0.98, 0.98)
                c.drawPath(p, stroke=1, fill=1)
                q0, q1 = to_mm(pf0[0], pf0[1]), to_mm(pf1[0], pf1[1])
                c.line(q0[0] * mm, q0[1] * mm, q1[0] * mm, q1[1] * mm)
                if modo in ("arquitetura", "marcenaria", "detalhe"):
                    mx, my = to_mm(float(m["cx"]), float(m["cy"]))
                    pend_mov.append((mx, my, str(m["nome"])[:16].upper(), False))

    # 6. Marmoraria (Bancadas / Pedras — geometria)
    if mostrar_marmoraria and dados.get("marmoraria"):
        ctx.set_pena("bancadas")
        for mr in dados.get("marmoraria", []):
            if not mr.get("ativo", True):
                continue
            L_mr = float(mr.get("comprimento", 1.2))
            P_mr = float(mr.get("profundidade", 0.6))
            cx, cy = float(mr.get("cx", 0.0)), float(mr.get("cy", 0.0))
            rad = math.radians(float(mr.get("rotacao_graus", 0.0)))
            cs, sn = math.cos(rad), math.sin(rad)
            cantos = [(-L_mr / 2, -P_mr / 2), (L_mr / 2, -P_mr / 2), (L_mr / 2, P_mr / 2), (-L_mr / 2, P_mr / 2)]
            pts_mm = [to_mm(cx + ux * cs - uy * sn, cy + ux * sn + uy * cs) for ux, uy in cantos]
            p = c.beginPath()
            p.moveTo(pts_mm[0][0] * mm, pts_mm[0][1] * mm)
            for px, py in pts_mm[1:]:
                p.lineTo(px * mm, py * mm)
            p.close()
            ctx.set_fill(0.95, 0.96, 0.97)
            c.drawPath(p, stroke=1, fill=1)
            mx, my = to_mm(cx, cy)
            pend_mov.append((mx, my, str(mr["nome"])[:16].upper(), True))

    # 7. Tetos, Lajes, Forros de Gesso (Linhas Cheias por Altura), Detalhes Ocultos (Tracejadas), Iluminação & HVAC
    if mostrar_forro_luz or mostrar_eletrica:
        if mostrar_forro_luz:
            z_laje_g = float(cfg_global.get("nivel_laje_sup", 2.90) or 2.90)
            ambs_fl = [a for a in dados.get("ambientes", []) if isinstance(a, dict)]
            gessos_fl = [g for g in (dados.get("gesso_complexo") or []) if isinstance(g, dict) and g.get("ativo", True)]

            def _z_teto_a3(a_obj: dict) -> float:
                zp = float(a_obj.get("nivel_piso", cfg_global.get("nivel_piso_base", 0.0)) or 0.0)
                if a_obj.get("tem_gesso", True):
                    return round(zp + float(a_obj.get("altura_gesso", 2.70) or 2.70), 3)
                return round(max(zp + 2.20, z_laje_g), 3)

            zs_fl = [_z_teto_a3(a) for a in ambs_fl]
            for gs in gessos_fl:
                if gs.get("altura_z") is not None:
                    zs_fl.append(float(gs["altura_z"]))
                if gs.get("altura_forro_principal") is not None:
                    zs_fl.append(float(gs["altura_forro_principal"]))
            if cfg_global.get("tem_laje_sup", True):
                zs_fl.append(z_laje_g)
            z_min_fl = min(zs_fl) if zs_fl else 2.40
            z_max_fl = max(zs_fl) if zs_fl else 3.00

            def _pena_teto_z(zv: float) -> str:
                sp = z_max_fl - z_min_fl
                if sp < 0.04:
                    return "gesso_medio"
                fr = (zv - z_min_fl) / sp
                return "gesso_corte" if fr <= 0.34 else ("gesso_medio" if fr <= 0.72 else "gesso_alto")

            # 7A. Contorno de Laje Superior (linha cheia fina)
            if cfg_global.get("tem_laje_sup", True):
                ctx.set_pena("gesso_alto")
                for lj in dados.get("lajes_sup") or []:
                    if isinstance(lj, dict) and lj.get("ativo", True) and len(lj.get("poligono") or []) >= 3:
                        pts_l = [to_mm(pt[0], pt[1]) for pt in lj["poligono"]]
                        pl = c.beginPath()
                        pl.moveTo(pts_l[0][0] * mm, pts_l[0][1] * mm)
                        for px, py in pts_l[1:]:
                            pl.lineTo(px * mm, py * mm)
                        pl.close()
                        c.drawPath(pl, stroke=1, fill=0)

            # 7B. Vigas ocultas acima do forro (linha tracejada fina) ou aparentes (linha cheia)
            for vig in dados.get("vigas") or []:
                if not isinstance(vig, dict):
                    continue
                vx1, vy1, vx2, vy2 = float(vig.get("x1", 0)), float(vig.get("y1", 0)), float(vig.get("x2", 0)), float(vig.get("y2", 0))
                z_fv = float(vig.get("altura_fundo_piso", z_laje_g - float(vig.get("altura", 0.40))) or (z_laje_g - 0.40))
                mxv, myv = 0.5 * (vx1 + vx2), 0.5 * (vy1 + vy2)
                eh_oculta = any(
                    a.get("tem_gesso", True) and a.get("bounds")
                    and float(a["bounds"][0]) <= mxv <= float(a["bounds"][2])
                    and float(a["bounds"][1]) <= myv <= float(a["bounds"][3])
                    and _z_teto_a3(a) < z_fv - 0.01
                    for a in ambs_fl
                )
                ctx.set_pena("gesso_oculto" if eh_oculta else _pena_teto_z(z_fv))
                p1v, p2v = to_mm(vx1, vy1), to_mm(vx2, vy2)
                c.line(p1v[0] * mm, p1v[1] * mm, p2v[0] * mm, p2v[1] * mm)
            ctx.reset_dash()

            # 7C. Todos os tetos/forros/lajes unidos quando fisicamente integrados na mesma cota (SEMPRE LINHA CHEIA)
            itens_t_a3 = []
            for amb in ambs_fl:
                pts_r = amb.get("poligono") or []
                if len(pts_r) < 3 and amb.get("bounds"):
                    ab = amb["bounds"]
                    pts_r = [(ab[0], ab[1]), (ab[2], ab[1]), (ab[2], ab[3]), (ab[0], ab[3]), (ab[0], ab[1])]
                if len(pts_r) >= 3:
                    zt_a = _z_teto_a3(amb)
                    tp_t = "forro" if amb.get("tem_gesso", True) else ("laje" if cfg_global.get("tem_laje_sup", True) else "teto")
                    itens_t_a3.append({
                        "nome": str(amb.get("nome") or ""),
                        "cx": float(amb.get("cx", 0.0)), "cy": float(amb.get("cy", 0.0)),
                        "poligono": [[float(pt[0]), float(pt[1])] for pt in pts_r],
                        "z_teto": zt_a, "tipo_teto": tp_t, "tier": _pena_teto_z(zt_a), "rotulo_z": "",
                    })
            usar_auto_a3 = bool((cfg_global.get("bioclimatico") or {}).get("integrar_abertos_auto", True))
            try:
                from motores import motor_integracao_ambientes as _mint_a3
                contornos_a3, _ = _mint_a3.unir_poligonos_teto_por_integracao(itens_t_a3, dados, usar_deteccao_auto=usar_auto_a3, tol_z_m=0.02)
            except Exception:
                contornos_a3 = sorted(itens_t_a3, key=lambda x: -x["z_teto"])
            for cp_a3 in contornos_a3:
                pts_r = cp_a3.get("poligono") or []
                if len(pts_r) >= 3:
                    ctx.set_pena(_pena_teto_z(float(cp_a3.get("z_teto", 2.70))))
                    ctx.reset_dash()
                    pts = [to_mm(pt[0], pt[1]) for pt in pts_r]
                    p = c.beginPath()
                    p.moveTo(pts[0][0] * mm, pts[0][1] * mm)
                    for px, py in pts[1:]:
                        p.lineTo(px * mm, py * mm)
                    p.close()
                    for furo in (cp_a3.get("furos") or []):
                        if len(furo) >= 3:
                            pf_mm = [to_mm(pt[0], pt[1]) for pt in furo]
                            p.moveTo(pf_mm[0][0] * mm, pf_mm[0][1] * mm)
                            for px, py in pf_mm[1:]:
                                p.lineTo(px * mm, py * mm)
                            p.close()
                    c.drawPath(p, stroke=1, fill=0)

            # 7D. Peças de Gesso Complexo (cheias por nível + tracejadas finas para gessos ocultos acima do forro)
            for gs in gessos_fl:
                des_lt = False
                if mgl is not None and hasattr(mgl, "obter_linhas_tecnicas_planta_gesso"):
                    try:
                        lt = mgl.obter_linhas_tecnicas_planta_gesso(gs, dados)
                        for ch_l, pk_l in (
                            ("linhas_gesso_alto", "gesso_alto"),
                            ("linhas_gesso_medio", "gesso_medio"),
                            ("linhas_projecao", "gesso_oculto"),
                            ("linhas_gesso_baixo", "gesso_corte"),
                        ):
                            ctx.set_pena(pk_l)
                            for s1, s2 in lt.get(ch_l) or []:
                                q1, q2 = to_mm(float(s1[0]), float(s1[1])), to_mm(float(s2[0]), float(s2[1]))
                                c.line(q1[0] * mm, q1[1] * mm, q2[0] * mm, q2[1] * mm)
                                des_lt = True
                        ctx.reset_dash()
                    except Exception:
                        des_lt = False
                if not des_lt:
                    z_gs = float(gs.get("altura_z", 2.50) or 2.50)
                    ctx.set_pena(_pena_teto_z(z_gs))
                    ctx.reset_dash()
                    gx0, gy0 = float(gs.get("cx", 0)) - 0.5 * float(gs.get("largura", 2.0)), float(gs.get("cy", 0)) - 0.5 * float(gs.get("comprimento", gs.get("profundidade", 2.0)))
                    gx1, gy1 = float(gs.get("cx", 0)) + 0.5 * float(gs.get("largura", 2.0)), float(gs.get("cy", 0)) + 0.5 * float(gs.get("comprimento", gs.get("profundidade", 2.0)))
                    q0, q1 = to_mm(gx0, gy0), to_mm(gx1, gy1)
                    c.rect(min(q0[0], q1[0]) * mm, min(q0[1], q1[1]) * mm, abs(q1[0] - q0[0]) * mm, abs(q1[1] - q0[1]) * mm, stroke=1, fill=0)

        ctx.set_pena("iluminacao")
        for il in dados.get("iluminacao", []):
            if not il.get("ativo", True):
                continue
            ix, iy = to_mm(float(il["cx"]), float(il["cy"]))
            ctx.set_fill(0.98, 0.91, 0.22)
            pts_path = il.get("pontos_path") or []
            eh_tr_a3 = str(il.get("subtipo") or "") == "trilho_magnetico" or ("TRILHO" in str(il.get("modelo") or "").upper() and "SEM EMISS" in str(il.get("modelo") or "").upper())
            if il.get("linear") and len(pts_path) >= 2:
                c.saveState()
                c.setLineWidth((0.68 if eh_tr_a3 else 0.55) * mm)
                if eh_tr_a3:
                    c.setStrokeColorRGB(0.18, 0.22, 0.28)
                else:
                    c.setStrokeColorRGB(0.85, 0.47, 0.02)
                pl_i = c.beginPath()
                p0i = to_mm(float(pts_path[0][0]), float(pts_path[0][1]))
                pl_i.moveTo(p0i[0] * mm, p0i[1] * mm)
                for pti in pts_path[1:]:
                    qti = to_mm(float(pti[0]), float(pti[1]))
                    pl_i.lineTo(qti[0] * mm, qti[1] * mm)
                if il.get("fechado") and len(pts_path) >= 3:
                    pl_i.close()
                c.drawPath(pl_i, stroke=1, fill=0)
                c.restoreState()
            elif il.get("linear"):
                L_lin = max(3.5, float(il.get("comprimento_m", 1.2)) * fator_mm_m)
                c.rect((ix - 0.5 * L_lin) * mm, (iy - 0.9) * mm, L_lin * mm, 1.8 * mm, stroke=1, fill=1)
            else:
                c.rect((ix - 1.6) * mm, (iy - 1.6) * mm, 3.2 * mm, 3.2 * mm, stroke=1, fill=1)
            pend_ilu.append((str(il["id"]), ix, iy, f"{il.get('modelo', il['id'])[:18]}"))

        if mostrar_forro_luz:
            ctx.set_pena("hvac")
            for hv in dados.get("hvac", []):
                if not hv.get("ativo", True):
                    continue
                hx, hy = to_mm(float(hv["cx"]), float(hv["cy"]))
                c.rect((hx - 2.8) * mm, (hy - 1.1) * mm, 5.6 * mm, 2.2 * mm, stroke=1, fill=0)
                pend_hvac.append((str(hv["id"]), hx, hy, f"AC {hv.get('btu', 12000)//1000}k BTU"))

    # 8. Instalações Elétricas (curvas Bézier + símbolos NBR 5444)
    if mostrar_eletrica:
        if analise_ele is not None:
            rotas_e = analise_ele.get("rotas_3d", {})
            ctx.set_pena("eletrica_alim")
            for r in rotas_e.get("alimentadores", []):
                pts = [to_mm(pt[0], pt[1]) for pt in r.get("pts", [])]
                if len(pts) >= 2:
                    _desenhar_curva_eletroduto(c, pts[0], pts[-1], curvatura=0.14)
            for r in rotas_e.get("circuitos", []):
                pts = [to_mm(pt[0], pt[1]) for pt in r.get("pts", [])]
                lbl_r = str(r.get("label", "")).upper()
                eh_il = "IL" in lbl_r
                ctx.set_pena("eletrica" if eh_il else "eletrica_tomadas")
                if len(pts) >= 2:
                    _desenhar_curva_eletroduto(c, pts[0], pts[-1], curvatura=0.22 if eh_il else -0.16)

        for qd in dados.get("quadros_eletricos", []):
            if not qd.get("ativo", True):
                continue
            qx, qy = to_mm(float(qd["cx"]), float(qd["cy"]))
            rot_q = float(qd.get("rotacao_graus", 0.0)) % 360.0
            c.saveState()
            c.translate(qx * mm, qy * mm)
            c.rotate(rot_q)
            ctx.set_pena("eletrica_alim")
            ctx.set_fill(1.0, 1.0, 1.0)
            c.rect(-2.6 * mm, -1.4 * mm, 5.2 * mm, 2.8 * mm, stroke=1, fill=1)
            p = c.beginPath()
            p.moveTo(-2.6 * mm, -1.4 * mm)
            p.lineTo(2.6 * mm, 1.4 * mm)
            p.lineTo(2.6 * mm, -1.4 * mm)
            p.close()
            ctx.set_fill(0.10, 0.10, 0.10)
            c.drawPath(p, stroke=1, fill=1)
            c.restoreState()
            pend_qdr.append((str(qd["id"]), qx, qy, str(qd["id"])))

        for el in dados.get("eletrica", []):
            if not el.get("ativa", True):
                continue
            ex, ey = to_mm(float(el["x"]), float(el["y"]))
            fn_u = normalizar_texto(el.get("funcao", ""))
            alt_e = float(el.get("altura_m", 0.30))
            ctx.set_pena("simbolos")
            c.setLineWidth(0.18 * mm)
            if "INTERRUPT" in fn_u and "TOMAD" not in fn_u:
                ctx.set_fill(1.0, 1.0, 1.0)
                c.circle(ex * mm, ey * mm, 1.2 * mm, stroke=1, fill=1)
            else:
                p = c.beginPath()
                p.moveTo((ex - 1.1) * mm, (ey + 1.1) * mm)
                p.lineTo((ex - 1.1) * mm, (ey - 1.1) * mm)
                p.lineTo((ex + 1.6) * mm, ey * mm)
                p.close()
                if alt_e >= 1.80:
                    ctx.set_fill(0.08, 0.08, 0.08)
                    c.drawPath(p, stroke=1, fill=1)
                elif alt_e >= 0.80:
                    ctx.set_fill(0.55, 0.55, 0.55)
                    c.drawPath(p, stroke=1, fill=1)
                else:
                    ctx.set_fill(1.0, 1.0, 1.0)
                    c.drawPath(p, stroke=1, fill=1)
            pend_ele.append((str(el["id"]), ex, ey, f"{el.get('circuito', '')} H={alt_e:.2f}m".strip() or str(el["id"])))

    # 9. Instalações Hidrossanitárias (geometria)
    if mostrar_hidraulica:
        if analise_hid is not None:
            rotas_h = analise_hid.get("rotas_3d", {})
            for ch_h, pena_h in (("af", "hidro_af"), ("aq", "hidro_aq"), ("esg", "hidro_esg"), ("ap", "hidro_ap")):
                ctx.set_pena(pena_h)
                for r in rotas_h.get(ch_h, []):
                    pts = [to_mm(pt[0], pt[1]) for pt in r.get("pts", [])]
                    for i in range(len(pts) - 1):
                        c.line(pts[i][0] * mm, pts[i][1] * mm, pts[i + 1][0] * mm, pts[i + 1][1] * mm)
                ctx.reset_dash()

        for n in dados.get("hidro_nos", []):
            if not n.get("ativo", True):
                continue
            nx, ny = to_mm(float(n["cx"]), float(n["cy"]))
            pena_n = "hidro_af" if n.get("sistema") == "AF" else ("hidro_aq" if n.get("sistema") == "AQ" else ("hidro_ap" if n.get("sistema") == "AP" else "hidro_esg"))
            ctx.set_pena(pena_n)
            ctx.reset_dash()
            ctx.set_fill(1.0, 1.0, 1.0)
            c.rect((nx - 2.1) * mm, (ny - 2.1) * mm, 4.2 * mm, 4.2 * mm, stroke=1, fill=1)
            pend_hid_n.append((str(n["id"]), nx, ny, str(n["id"])))

        for p_h in dados.get("hidro_pontos", []):
            if not p_h.get("ativo", True):
                continue
            px, py = to_mm(float(p_h["cx"]), float(p_h["cy"]))
            ctx.set_pena("hidro_af")
            c.circle(px * mm, py * mm, 1.1 * mm, stroke=1, fill=0)
            pend_hid_p.append((str(p_h["id"]), px, py, f"{p_h['id']} H={float(p_h.get('altura_m', 0)):.2f}"))

    # 10. Cobertura / Telhados (Perímetro, Cumeeiras, Espigões e Setas Reais de Caimento por Água!)
    pend_cob_setas: list[tuple[float, float, float, float, float, float]] = []
    if mostrar_cobertura:
        z_topo = float(cfg_global.get("nivel_laje_sup", 2.90)) + (float(cfg_global.get("espessura_laje_sup", 0.12)) if cfg_global.get("tem_laje_sup", True) else 0.0)
        for tel in dados.get("telhados", []):
            if not tel.get("ativo", True) or tel.get("num_aguas") == "Sem Telhado":
                continue
            tel_n = normalizar_telhado_dict(dict(tel), z_topo_laje=z_topo)
            an = calcular_analise_telhado(tel_n, z_topo_laje=z_topo)
            poly_ef = an.get("poly_ef")
            pts_t = list(poly_ef.exterior.coords) if (poly_ef is not None and not poly_ef.is_empty) else tel_n.get("poligono", [])
            if len(pts_t) >= 4:
                ctx.set_pena("telhado")
                p = c.beginPath()
                pm = [to_mm(pt[0], pt[1]) for pt in pts_t]
                p.moveTo(pm[0][0] * mm, pm[0][1] * mm)
                for px, py in pm[1:]:
                    p.lineTo(px * mm, py * mm)
                p.close()
                c.drawPath(p, stroke=1, fill=0)

                linhas_ce, setas_ag = _calcular_aguas_desenho_cobertura(tel_n, an)
                ctx.set_pena("linha_corte")
                for pa_c, pb_c in linhas_ce:
                    a1, a2 = to_mm(pa_c[0], pa_c[1]), to_mm(pb_c[0], pb_c[1])
                    c.line(a1[0] * mm, a1[1] * mm, a2[0] * mm, a2[1] * mm)
                ctx.reset_dash()

                for smx, smy, sdx, sdy, svao, sinc in setas_ag:
                    scx, scy = to_mm(smx, smy)
                    comp_seta = max(4.5, min(14.0, svao * fator_mm_m * 0.45))
                    pend_cob_setas.append((scx, scy, sdx, sdy, comp_seta, sinc))

                rcx, rcy = to_mm(float(an["rx"]), float(an["ry"]))
                pend_cob.append((rcx, rcy, f"{tel_n['id']} • {tel_n['tipo_telha']}", f"{tel_n['num_aguas']} • Cum. Z=+{an['z_cumeeira']:.2f}m"))

    # ==========================================================================
    # FASE 2: COTAS EXTERNAS + CORTES + NORTE (RESPEITANDO DIAGRAMAÇÃO 2D & TIPOGRAFIA ABNT)
    # ==========================================================================
    lm = layout_manual if isinstance(layout_manual, dict) else {}
    tip_pt = getattr(ctx, "tip_pt", None) or ca3.resolver_tipografia_pt(cfg_global)
    pt_cota = float(tip_pt["cotas_pt"])
    pt_amb_base = float(tip_pt["ambientes_pt"])
    pt_sub_base = float(tip_pt["subtitulo_amb_pt"])
    pt_simb = float(tip_pt["simbolos_pt"])

    ch_man = lm.get("COTA_H") if isinstance(lm.get("COTA_H"), dict) else {}
    cv_man = lm.get("COTA_V") if isinstance(lm.get("COTA_V"), dict) else {}
    off_h_mm = float(ch_man.get("off_mm", 6.5))
    off_v_mm = float(cv_man.get("off_mm", 6.5))
    yc_h_cota = max(lim_vp[1] + 4.0, b_y0_mm - off_h_mm)
    xc_v_cota = max(lim_vp[0] + 4.5, b_x0_mm - off_v_mm)

    if mostrar_cotas_gerais and (b_x1_mm - b_x0_mm) >= 2.0 and (b_y1_mm - b_y0_mm) >= 2.0:
        span_h_real = (by1 - by0) if rot90_planta else (bx1 - bx0)
        span_v_real = (bx1 - bx0) if rot90_planta else (by1 - by0)
        if bool(ch_man.get("visivel", True)):
            ctx.set_pena("cotas")
            c.line(b_x0_mm * mm, yc_h_cota * mm, b_x1_mm * mm, yc_h_cota * mm)
            for px in (b_x0_mm, b_x1_mm):
                c.line(px * mm, (b_y0_mm - 1.0) * mm, px * mm, (yc_h_cota - 1.5) * mm)
                c.line((px - 0.9) * mm, (yc_h_cota - 0.9) * mm, (px + 0.9) * mm, (yc_h_cota + 0.9) * mm)
            txt_h = f"{span_h_real:.2f}"
            wh_t = _largura_texto_mm(ctx, txt_h, pt_cota, bold=True)
            hh_t = max(2.6, pt_cota * 0.44)
            mid_xh = 0.5 * (b_x0_mm + b_x1_mm)
            _desenhar_halo_branco(ctx, mid_xh, yc_h_cota + 0.5 * hh_t + 0.6, wh_t + 1.4, hh_t + 0.6, pad_mm=0.4)
            ctx.txt(mid_xh, yc_h_cota + 0.9, txt_h, size_pt=pt_cota, bold=True, align="center", cor=(0.78, 0.08, 0.08))
            colisor.registrar(b_x0_mm - 1.2, yc_h_cota - 1.8, b_x1_mm + 1.2, yc_h_cota + hh_t + 1.8)

        if bool(cv_man.get("visivel", True)):
            ctx.set_pena("cotas")
            c.line(xc_v_cota * mm, b_y0_mm * mm, xc_v_cota * mm, b_y1_mm * mm)
            for py in (b_y0_mm, b_y1_mm):
                c.line((b_x0_mm - 1.0) * mm, py * mm, (xc_v_cota - 1.5) * mm, py * mm)
                c.line((xc_v_cota - 0.9) * mm, (py - 0.9) * mm, (xc_v_cota + 0.9) * mm, (py + 0.9) * mm)
            txt_v = f"{span_v_real:.2f}"
            wv_t = _largura_texto_mm(ctx, txt_v, pt_cota, bold=True)
            hv_t = max(2.6, pt_cota * 0.44)
            mid_yv = 0.5 * (b_y0_mm + b_y1_mm)
            _desenhar_halo_branco(ctx, xc_v_cota - 0.5 * hv_t - 0.6, mid_yv, hv_t + 0.8, wv_t + 1.4, pad_mm=0.4)
            c.saveState()
            c.translate((xc_v_cota - 1.2) * mm, mid_yv * mm)
            c.rotate(90)
            ctx.txt(0.0, 0.0, txt_v, size_pt=pt_cota, bold=True, align="center", cor=(0.78, 0.08, 0.08))
            c.restoreState()
            colisor.registrar(xc_v_cota - hv_t - 2.0, b_y0_mm - 1.2, xc_v_cota + 1.6, b_y1_mm + 1.2)

    if cortes_linhas:
        r_ct = max(2.3, pt_simb * 0.42)
        for ic, ct in enumerate(cortes_linhas):
            cm1 = lm.get(f"CORTE:{ic}:P1") if isinstance(lm.get(f"CORTE:{ic}:P1"), dict) else {}
            cm2 = lm.get(f"CORTE:{ic}:P2") if isinstance(lm.get(f"CORTE:{ic}:P2"), dict) else {}
            if not bool(cm1.get("visivel", True)) and not bool(cm2.get("visivel", True)):
                continue
            p1 = to_mm(float(cm1["x"]), float(cm1["y"])) if ("x" in cm1 and "y" in cm1) else to_mm(float(ct["x1"]), float(ct["y1"]))
            p2 = to_mm(float(cm2["x"]), float(cm2["y"])) if ("x" in cm2 and "y" in cm2) else to_mm(float(ct["x2"]), float(ct["y2"]))
            tem_man_ct = ("x" in cm1 and "y" in cm1) or ("x" in cm2 and "y" in cm2)

            if tem_man_ct:
                p1_f, p2_f = p1, p2
            else:
                dx_c, dy_c = p2[0] - p1[0], p2[1] - p1[1]
                if abs(dx_c) >= abs(dy_c):
                    y_l = 0.5 * (p1[1] + p2[1])
                    x_esq = max(lim_vp[0] + r_ct + 1.0, min(p1[0], p2[0], xc_v_cota - 7.5))
                    x_dir = min(lim_vp[2] - r_ct - 1.0, max(p1[0], p2[0], b_x1_mm + 7.5))
                    p1_f, p2_f = (x_esq, y_l), (x_dir, y_l)
                else:
                    x_l = 0.5 * (p1[0] + p2[0])
                    y_inf = max(lim_vp[1] + r_ct + 1.0, min(p1[1], p2[1], yc_h_cota - 6.0))
                    y_sup = min(lim_vp[3] - r_ct - 1.0, max(p1[1], p2[1], b_y1_mm + 6.5))
                    p1_f, p2_f = (x_l, y_inf), (x_l, y_sup)

            ctx.set_pena("linha_corte")
            c.line(p1_f[0] * mm, p1_f[1] * mm, p2_f[0] * mm, p2_f[1] * mm)
            ctx.reset_dash()

            nome_ct = str(ct.get("nome", "AA")).strip()
            partes_ct = [t.strip() for t in nome_ct.replace("—", "-").split("-") if t.strip()]
            if len(partes_ct) >= 2 and len(partes_ct[-1]) <= 2 and len(partes_ct[-2].split()[-1]) <= 2:
                lbl1, lbl2 = partes_ct[-2].split()[-1][:2], partes_ct[-1][:2]
            else:
                suf = nome_ct.split()[-1][:2] if nome_ct.split() else "A"
                lbl1, lbl2 = suf, suf

            for (px, py), lb_c, eh_m in ((p1_f, lbl1, "x" in cm1), (p2_f, lbl2, "x" in cm2)):
                if eh_m:
                    bx_c, by_c = px, py
                    colisor.registrar_centro(bx_c, by_c, r_ct * 2.2, r_ct * 2.2)
                else:
                    bx_c, by_c, _ = colisor.alocar(px, py, r_ct * 2.2, r_ct * 2.2, pad=0.6, passo=1.5, max_aneis=8)
                ctx.set_pena("linha_corte")
                ctx.reset_dash()
                ctx.set_fill(0.08, 0.08, 0.08)
                c.circle(bx_c * mm, by_c * mm, r_ct * mm, stroke=1, fill=1)
                ctx.txt(bx_c, by_c - 0.9, lb_c, size_pt=max(4.8, pt_simb * 0.85), bold=True, align="center", cor=(1.0, 1.0, 1.0))

    if mostrar_norte_ao_lado:
        n_man = lm.get("NORTE") if isinstance(lm.get("NORTE"), dict) else {}
        if bool(n_man.get("visivel", True)):
            if "x" in n_man and "y" in n_man:
                nx_m, ny_m = to_mm(float(n_man["x"]), float(n_man["y"]))
                _desenhar_halo_branco(ctx, nx_m, ny_m + 0.6, 14.5, 16.5, pad_mm=0.6)
                _desenhar_norte_grafico(ctx, nx_m, ny_m - 0.6, raio_mm=6.2, rot90=rot90_planta)
                colisor.registrar_centro(nx_m, ny_m, 15.0, 17.0)
            else:
                _posicionar_e_desenhar_norte_ao_lado(ctx, b_x0_mm, b_y0_mm, b_x1_mm, b_y1_mm, lim_vp, colisor, raio_mm=6.2, rot90=rot90_planta)

    # ==========================================================================
    # FASE 3: SÍMBOLOS & RÓTULOS (DIAGRAMAÇÃO 2D MANUAL + ANTI-COLISÃO AUTOMÁTICA)
    # ==========================================================================
    sv = cfg_global.get("simbolo_vista", {"prefixo": "VISTA", "numero_inicial": 1, "sequencial_global": False})
    ambs_ord = sorted(
        list(enumerate(dados.get("ambientes", []))),
        key=lambda kv: (0 if isinstance(lm.get(f"AMB:{kv[1].get('nome','')}"), dict) and "x" in lm.get(f"AMB:{kv[1].get('nome','')}", {}) else 1, float(kv[1].get("area", 999.0))),
    )
    pos_amb_aloc: dict[str, tuple[float, float, float, float]] = {}

    for idx_orig, amb in ambs_ord:
        if modo == "cobertura":
            continue
        nm_amb = str(amb["nome"])
        am_man = lm.get(f"AMB:{nm_amb}") if isinstance(lm.get(f"AMB:{nm_amb}"), dict) else {}
        if not bool(am_man.get("visivel", True)):
            continue
        scl_m = max(0.65, min(1.80, float(am_man.get("escala_txt", 1.0) or 1.0)))
        ax, ay = to_mm(float(amb["cx"]), float(amb["cy"]))
        ab = amb.get("bounds") or [float(amb["cx"]) - 1.0, float(amb["cy"]) - 1.0, float(amb["cx"]) + 1.0, float(amb["cy"]) + 1.0]
        ap0, ap1 = to_mm(float(ab[0]), float(ab[1])), to_mm(float(ab[2]), float(ab[3]))
        rw_mm = abs(ap1[0] - ap0[0])
        rh_mm = abs(ap1[1] - ap0[1])
        eh_pequeno = (rw_mm < 22.0) or (rh_mm < 15.0)

        f_nm = (pt_amb_base * 0.84 if eh_pequeno else pt_amb_base) * scl_m
        f_sub = (pt_sub_base * 0.84 if eh_pequeno else pt_sub_base) * scl_m
        nome_u = nm_amb.upper()
        linhas_a = [nome_u]
        if modo in ("arquitetura", "detalhe"):
            pd_a = float(amb.get("altura_gesso", 2.70)) if amb.get("tem_gesso", True) else float(cfg_global.get("nivel_laje_sup", 2.90))
            if eh_pequeno:
                linhas_a.append(f"{float(amb.get('area', 0.0)):.2f}m² • PD:{pd_a:.2f}")
            else:
                linhas_a.append(f"A:{float(amb.get('area', 0.0)):.2f}m²")
                linhas_a.append(f"PD:{pd_a:.2f}m")
        elif modo == "forro_luz":
            if amb.get("tem_gesso", True):
                linhas_a.append(f"FORRO +{float(amb.get('altura_gesso', 2.7)):.2f}m")
            else:
                z_la = float(cfg_global.get("nivel_laje_sup", 2.90) or 2.90)
                lbl_s_t = "LAJE" if cfg_global.get("tem_laje_sup", True) else "TETO"
                linhas_a.append(f"{lbl_s_t} +{z_la:.2f}m")
        elif modo == "paginacao" and res_pag:
            ps = next((s for s in res_pag.get("detalhes_superficies", []) if s["ambiente"] == nm_amb and s["tipo_sup"] == "piso"), None)
            if ps:
                linhas_a.append(f"{ps['revestimento'][:16]} ({ps['caixas_sup']}cx)")

        w_lbl = max(_largura_texto_mm(ctx, ln, f_nm if i_l == 0 else f_sub, bold=(i_l == 0)) for i_l, ln in enumerate(linhas_a)) + 1.6
        sp_lin = max(2.0, f_nm * 0.44)
        h_lbl = len(linhas_a) * sp_lin + 1.0

        if "x" in am_man and "y" in am_man:
            lx, ly = to_mm(float(am_man["x"]), float(am_man["y"]))
            colisor.registrar_centro(lx, ly, w_lbl, h_lbl)
            desl = math.hypot(lx - ax, ly - ay) > max(rw_mm, rh_mm) * 0.55
        else:
            prefs_a = [(0.0, 1.5), (0.0, 0.0), (0.0, -1.8)]
            if eh_pequeno:
                dx_l, dx_r = abs(ax - b_x0_mm), abs(b_x1_mm - ax)
                if dx_l <= dx_r:
                    prefs_a.extend([(-(ax - b_x0_mm) - 0.5 * w_lbl - 4.0, 0.0), (0.0, 5.0), (0.0, -5.0)])
                else:
                    prefs_a.extend([((b_x1_mm - ax) + 0.5 * w_lbl + 4.0, 0.0), (0.0, 5.0), (0.0, -5.0)])
            lx, ly, desl = colisor.alocar(ax, ay, w_lbl, h_lbl, pad=0.55, passo=1.8, max_aneis=22, prefer_offsets=prefs_a)

        pos_amb_aloc[nm_amb] = (lx, ly, rw_mm, rh_mm)
        if desl:
            _desenhar_leader_fino(ctx, ax, ay, lx, ly)
        _desenhar_halo_branco(ctx, lx, ly, w_lbl, h_lbl, pad_mm=0.45)

        y_top_l = ly + 0.5 * h_lbl - sp_lin + 0.4
        for i_l, ln in enumerate(linhas_a):
            cor_l = (0.35, 0.16, 0.50) if (modo == "forro_luz" and i_l > 0) else (0.05, 0.05, 0.06)
            ctx.txt(lx, y_top_l - i_l * sp_lin, ln, size_pt=(f_nm if i_l == 0 else f_sub), bold=(i_l == 0), align="center", cor=cor_l)

    if mostrar_simbolos_vistas:
        cnt_base = int(sv.get("numero_inicial", 1))
        seq_glob = bool(sv.get("sequencial_global", False))
        for idx_a, amb in enumerate(dados.get("ambientes", [])):
            nm_amb = str(amb["nome"])
            rs_man = lm.get(f"ROSA:{nm_amb}") if isinstance(lm.get(f"ROSA:{nm_amb}"), dict) else {}
            if not bool(rs_man.get("visivel", True)):
                continue
            scl_r = max(0.65, min(1.80, float(rs_man.get("escala_txt", 1.0) or 1.0)))
            cnt_a = cnt_base + (idx_a * 4 if seq_glob else 0)
            ax, ay = to_mm(float(amb["cx"]), float(amb["cy"]))
            lx_a, ly_a, rw_mm, rh_mm = pos_amb_aloc.get(nm_amb, (ax, ay, 20.0, 20.0))
            raio_r = (1.8 if (rw_mm < 18.0 or rh_mm < 15.0) else 2.4) * scl_r
            diam_r = (raio_r + 1.5) * 2.0
            if "x" in rs_man and "y" in rs_man:
                rx_r, ry_r = to_mm(float(rs_man["x"]), float(rs_man["y"]))
                colisor.registrar_centro(rx_r, ry_r, diam_r, diam_r)
                desl_r = math.hypot(rx_r - ax, ry_r - ay) > max(rw_mm, rh_mm) * 0.65
            else:
                prefs_r = [(lx_a - ax, ly_a - ay - 6.8), (lx_a - ax, ly_a - ay + 6.8), (0.0, -5.5), (0.0, 5.5), (6.0, 0.0), (-6.0, 0.0)]
                rx_r, ry_r, desl_r = colisor.alocar(ax, ay, diam_r, diam_r, pad=0.5, passo=1.8, max_aneis=22, prefer_offsets=prefs_r)
            if desl_r and math.hypot(rx_r - ax, ry_r - ay) > max(rw_mm, rh_mm) * 0.55:
                _desenhar_leader_fino(ctx, ax, ay, rx_r, ry_r)
            _desenhar_halo_branco(ctx, rx_r, ry_r, diam_r * 0.85, diam_r * 0.85, pad_mm=0.25)
            _desenhar_rosa_vistas_internas(ctx, rx_r, ry_r, num_ini=cnt_a, raio_mm=raio_r)

    if pend_esq:
        r_eq_base = max(1.8, pt_simb * 0.36)
        for pmx, pmy, nx_e, ny_e, eid in pend_esq:
            eq_man = lm.get(f"ESQ:{eid}") if isinstance(lm.get(f"ESQ:{eid}"), dict) else {}
            if not bool(eq_man.get("visivel", True)):
                continue
            scl_e = max(0.65, min(1.80, float(eq_man.get("escala_txt", 1.0) or 1.0)))
            r_eq = r_eq_base * scl_e
            if "x" in eq_man and "y" in eq_man:
                ex_b, ey_b = to_mm(float(eq_man["x"]), float(eq_man["y"]))
                colisor.registrar_centro(ex_b, ey_b, r_eq * 2.1, r_eq * 2.1)
                desl_e = math.hypot(ex_b - pmx, ey_b - pmy) > r_eq * 2.2
            else:
                off_d = r_eq + 1.2
                prefs_e = [(nx_e * off_d, ny_e * off_d), (-nx_e * off_d, -ny_e * off_d), (0.0, off_d), (0.0, -off_d), (off_d, 0.0), (-off_d, 0.0)]
                ex_b, ey_b, desl_e = colisor.alocar(pmx, pmy, r_eq * 2.1, r_eq * 2.1, pad=0.4, passo=1.5, max_aneis=20, prefer_offsets=prefs_e)
            if desl_e:
                _desenhar_leader_fino(ctx, pmx, pmy, ex_b, ey_b)
            ctx.set_pena("simbolos")
            c.setLineWidth(0.14 * mm)
            ctx.set_fill(1.0, 1.0, 1.0)
            c.circle(ex_b * mm, ey_b * mm, r_eq * mm, stroke=1, fill=1)
            ctx.txt(ex_b, ey_b - 0.75, eid, size_pt=max(3.8, pt_simb * 0.76 * scl_e), bold=True, align="center")

    # 3D. Rótulos de Móveis / Marmoraria, Paginação, Iluminação, HVAC, Elétrica, Hidráulica e Cobertura
    for mx, my, nome_m, eh_bold in pend_mov:
        wm = _largura_texto_mm(ctx, nome_m, 4.0, bold=eh_bold) + 1.0
        tx, ty, desl = colisor.alocar(mx, my, wm, 2.2, pad=0.35, passo=1.4, max_aneis=12)
        if desl:
            _desenhar_leader_fino(ctx, mx, my, tx, ty)
        _desenhar_halo_branco(ctx, tx, ty, wm, 2.0, pad_mm=0.25)
        ctx.txt(tx, ty - 0.7, nome_m, size_pt=4.0, bold=eh_bold, align="center", cor=(0.18, 0.20, 0.24))

    for px_o, py_o, rot_p in pend_pag:
        _desenhar_ponto_partida_paginacao(ctx, px_o, py_o, dir_x=1.0, dir_y=1.0, rotulo="")
        wp = _largura_texto_mm(ctx, rot_p.upper(), 4.2, bold=True) + 1.0
        tx, ty, desl = colisor.alocar(px_o + 4.0, py_o + 3.0, wp, 2.4, pad=0.4, passo=1.6, max_aneis=14)
        if desl:
            _desenhar_leader_fino(ctx, px_o, py_o, tx, ty)
        _desenhar_halo_branco(ctx, tx, ty, wp, 2.2, pad_mm=0.3)
        ctx.txt(tx, ty - 0.7, rot_p.upper(), size_pt=4.2, bold=True, align="center")

    def _plotar_lista_mep_com_diagramacao(
        itens_mep: list[tuple[str, float, float, str]],
        prefixo: str,
        dx_def: float,
        dy_def: float,
        pt_base: float,
        bold: bool = True,
        cor_txt=(0.05, 0.05, 0.06),
        cor_ldr=(0.35, 0.38, 0.42),
    ):
        # Processa itens com posição manual primeiro para reservar seu espaço no colisor!
        ord_mep = sorted(
            itens_mep,
            key=lambda it: 0 if isinstance(lm.get(f"{prefixo}:{it[0]}"), dict) and "x" in lm.get(f"{prefixo}:{it[0]}", {}) else 1,
        )
        for elem_id, ax_m, ay_m, texto_m in ord_mep:
            man = lm.get(f"{prefixo}:{elem_id}") if isinstance(lm.get(f"{prefixo}:{elem_id}"), dict) else {}
            if not bool(man.get("visivel", True)):
                continue
            scl = max(0.65, min(1.80, float(man.get("escala_txt", 1.0) or 1.0)))
            fsz = max(3.6, pt_base * scl)
            wm_t = _largura_texto_mm(ctx, texto_m, fsz, bold=bold) + 1.0
            hm_t = max(2.0, fsz * 0.46 + 0.4)
            if "x" in man and "y" in man:
                tx, ty = to_mm(float(man["x"]), float(man["y"]))
                colisor.registrar_centro(tx, ty, wm_t, hm_t)
                desl = math.hypot(tx - ax_m, ty - ay_m) > 2.0
            else:
                tx, ty, desl = colisor.alocar(ax_m + dx_def, ay_m + dy_def, wm_t, hm_t, pad=0.35, passo=1.4, max_aneis=16)
                desl = desl or (math.hypot(tx - ax_m, ty - ay_m) > max(3.2, 0.45 * wm_t))
            if desl:
                _desenhar_leader_fino(ctx, ax_m, ay_m, tx, ty, cor=cor_ldr)
            _desenhar_halo_branco(ctx, tx, ty, wm_t, hm_t, pad_mm=0.25)
            ctx.txt(tx, ty - 0.30 * hm_t, texto_m, size_pt=fsz, bold=bold, align="center", cor=cor_txt)

    pt_mep_std = max(3.8, pt_simb * 0.80)
    _plotar_lista_mep_com_diagramacao(pend_qdr, "QDR", 0.0, 3.4, max(4.8, pt_simb * 0.96), bold=True, cor_txt=(0.75, 0.08, 0.08), cor_ldr=(0.75, 0.08, 0.08))
    _plotar_lista_mep_com_diagramacao(pend_hid_n, "HDN", 0.0, 3.6, max(4.4, pt_simb * 0.90), bold=True, cor_txt=(0.02, 0.38, 0.62), cor_ldr=(0.02, 0.38, 0.62))
    _plotar_lista_mep_com_diagramacao(pend_hvac, "HVAC", 0.0, 3.0, max(4.2, pt_simb * 0.85), bold=True, cor_txt=(0.04, 0.44, 0.54), cor_ldr=(0.04, 0.44, 0.54))
    _plotar_lista_mep_com_diagramacao(pend_ilu, "ILU", 0.0, -3.2, pt_mep_std, bold=False, cor_txt=(0.45, 0.30, 0.02), cor_ldr=(0.65, 0.48, 0.05))
    _plotar_lista_mep_com_diagramacao(pend_ele, "ELE", 3.8, 0.0, pt_mep_std, bold=True, cor_txt=(0.08, 0.08, 0.10), cor_ldr=(0.75, 0.25, 0.05))
    _plotar_lista_mep_com_diagramacao(pend_hid_p, "HDP", 3.6, 0.0, pt_mep_std, bold=False, cor_txt=(0.04, 0.28, 0.52), cor_ldr=(0.04, 0.38, 0.68))

    for scx, scy, sdx, sdy, comp_s, sinc in pend_cob_setas:
        _desenhar_seta_caimento_telhado(ctx, scx, scy, sdx, sdy, comp_s, sinc, colisor=colisor)

    for rcx, rcy, l1_c, l2_c in pend_cob:
        tid_c = l1_c.split("•")[0].strip()
        cb_man = lm.get(f"COB:{tid_c}") if isinstance(lm.get(f"COB:{tid_c}"), dict) else {}
        if not bool(cb_man.get("visivel", True)):
            continue
        scl_c = max(0.65, min(1.80, float(cb_man.get("escala_txt", 1.0) or 1.0)))
        f_c1, f_c2 = pt_amb_base * 0.85 * scl_c, pt_sub_base * 0.85 * scl_c
        wc = max(_largura_texto_mm(ctx, l1_c, f_c1, bold=True), _largura_texto_mm(ctx, l2_c, f_c2)) + 2.0
        hc = max(5.4, (f_c1 + f_c2) * 0.48 + 1.6)
        if "x" in cb_man and "y" in cb_man:
            tx, ty = to_mm(float(cb_man["x"]), float(cb_man["y"]))
            colisor.registrar_centro(tx, ty, wc, hc)
            desl_c = math.hypot(tx - rcx, ty - rcy) > 5.0
        else:
            dx_l, dx_r = abs(rcx - b_x0_mm), abs(b_x1_mm - rcx)
            prefs_c = [(0.0, 5.5), (0.0, -5.5), (-(rcx - b_x0_mm) - 0.5 * wc - 4.0, 0.0) if dx_l <= dx_r else ((b_x1_mm - rcx) + 0.5 * wc + 4.0, 0.0)]
            tx, ty, desl_c = colisor.alocar(rcx, rcy, wc, hc, pad=0.7, passo=2.0, max_aneis=22, prefer_offsets=prefs_c)
        if desl_c:
            _desenhar_leader_fino(ctx, rcx, rcy, tx, ty)
        _desenhar_halo_branco(ctx, tx, ty, wc, hc, pad_mm=0.45)
        ctx.txt(tx, ty + 0.6, l1_c, size_pt=f_c1, bold=True, align="center")
        ctx.txt(tx, ty - 0.35 * hc, l2_c, size_pt=f_c2, align="center", cor=(0.22, 0.24, 0.28))

    # 3E. Chamadas de Detalhe (DET. 01, DET. 02...)
    if detalhes_chamada:
        _desenhar_chamadas_detalhe_em_planta(ctx, detalhes_chamada, to_mm, mapa_prancha_det or {}, colisor=colisor, layout_manual=lm)

    ctx.reset_dash()


def _desenhar_vista_vetorial_em_box(
    ctx: _ContextoPranchaA3,
    vista: dict,
    vp_x: float,
    vp_y: float,
    vp_w: float,
    vp_h: float,
    numero_desenho: int = 1,
    escala_pref: str = "Auto (Melhor Escala ABNT)",
    desenhar_solo: bool = False,
) -> int:
    """Desenha Vista Interna, Corte ou Fachada em escala vetorial ABNT com título numerado ① e solo opcional."""
    c = ctx.c
    us_all, zs_all = [], []
    for seg in vista.get("segmentos", []):
        for u, z in seg.get("pts", []):
            us_all.append(float(u)); zs_all.append(float(z))
    if not us_all:
        ctx.txt(vp_x + 0.5 * vp_w, vp_y + 0.5 * vp_h, f"{vista.get('nome', 'Vista')} (sem elementos)", size_pt=6.8, align="center")
        return 50

    # Inclui todas as cotas verticais nos limites para que NENHUMA cota seja cortada fora da prancha!
    u_min_c, u_max_c = min(us_all), max(us_all)
    z_min_c, z_max_c = min(zs_all), max(zs_all)
    for ct in vista.get("cotas_verticais", []):
        u_min_c = min(u_min_c, float(ct["u"]), float(ct["u_ref"]))
        u_max_c = max(u_max_c, float(ct["u"]), float(ct["u_ref"]))
        z_min_c = min(z_min_c, float(ct["z0"]), float(ct["z1"]))
        z_max_c = max(z_max_c, float(ct["z0"]), float(ct["z1"]))
    u0, u1 = u_min_c - 0.50, u_max_c + 1.10
    z0, z1 = z_min_c - 0.25, z_max_c + 0.50
    esc_den = _escolher_escala_abnt(u1 - u0, z1 - z0, vp_w - 14.0, vp_h - 14.0, escala_pref=escala_pref)
    to_mm, _ = _criar_transformacao_vp(u0, z0, u1, z1, vp_x + 3.0, vp_y + 11.0, vp_w - 14.0, vp_h - 14.0, esc_den)

    # 1. Hachuras em corte (clipadas rigorosamente dentro de cada polígono)
    for h in vista.get("hachuras", []):
        pts_m = h.get("pts", [])
        if len(pts_m) < 4:
            continue
        pts_mm = [to_mm(u, z) for u, z in pts_m]
        mat = str(h.get("material", "alvenaria"))
        c.saveState()
        p = c.beginPath()
        p.moveTo(pts_mm[0][0] * mm, pts_mm[0][1] * mm)
        for px, py in pts_mm[1:]:
            p.lineTo(px * mm, py * mm)
        p.close()
        if mat == "gesso":
            ctx.set_fill(0.88, 0.84, 0.94)
            c.drawPath(p, stroke=0, fill=1)
        elif mat == "concreto":
            ctx.set_fill(0.84, 0.85, 0.87)
            c.drawPath(p, stroke=0, fill=1)
        else:
            ctx.set_fill(0.95, 0.95, 0.96)
            c.drawPath(p, stroke=0, fill=1)
            c.clipPath(p, stroke=0, fill=0)
            xs_h = [pt[0] for pt in pts_mm]
            ys_h = [pt[1] for pt in pts_mm]
            hx0, hx1, hy0, hy1 = min(xs_h), max(xs_h), min(ys_h), max(ys_h)
            dh = hy1 - hy0
            ctx.set_pena("hachura")
            t = -dh
            while t < (hx1 - hx0) + dh:
                c.line((hx0 + t) * mm, hy0 * mm, (hx0 + t + dh) * mm, hy1 * mm)
                t += 2.1
        c.restoreState()

    # 2. Segmentos com penas ABNT
    mapa_penas = {
        "paredes_corte": "paredes_corte",
        "paredes_vista": "paredes_vista",
        "esquadrias_corte": "esquadrias_corte",
        "esquadrias_vista": "esquadrias_vista",
        "vergas_corte": "estrutura_corte",
        "pilares_corte": "estrutura_corte",
        "vigas_corte": "estrutura_corte",
        "lajes_corte": "estrutura_corte",
        "gesso_corte": "gesso_corte",
        "gesso_complexo": "gesso_corte",
        "telhado": "telhado",
        "eletrica": "eletrica",
        "moveis": "moveis",
        "moveis_internos": "moveis_internos",
        "bancadas": "bancadas",
        "led_indireto": "iluminacao",
        "iluminacao": "iluminacao",
        "hvac": "hvac",
        "paginacao": "paginacao",
        "hidro_af": "hidro_af",
        "hidro_aq": "hidro_aq",
        "hidro_esg": "hidro_esg",
        "simbolos": "simbolos",
    }
    for seg in vista.get("segmentos", []):
        pts_m = seg.get("pts", [])
        if len(pts_m) < 2:
            continue
        pena_k = mapa_penas.get(seg.get("camada", "paredes_vista"), "paredes_vista")
        ctx.set_pena(pena_k, tracejado_override=bool(seg.get("tracejado", False)))
        pts_mm = [to_mm(u, z) for u, z in pts_m]
        p = c.beginPath()
        p.moveTo(pts_mm[0][0] * mm, pts_mm[0][1] * mm)
        for px, py in pts_mm[1:]:
            p.lineTo(px * mm, py * mm)
        c.drawPath(p, stroke=1, fill=0)
    ctx.reset_dash()

    # Faixa de hachura de solo natural abaixo do piso em Cortes e Fachadas (estilo Natália & André!)
    if desenhar_solo:
        p_sl0 = to_mm(min(us_all) - 0.25, min(zs_all))
        p_sl1 = to_mm(max(us_all) + 0.25, min(zs_all))
        _desenhar_hachura_solo(ctx, max(vp_x + 2.0, p_sl0[0]), min(vp_x + vp_w - 2.0, p_sl1[0]), p_sl0[1], h_faixa_mm=3.8)

    # 3. Cotas verticais vermelhas com tick 45°, halo branco e anti-colisão garantida!
    col_v = _GerenciadorColisaoPDF(limites_mm=(vp_x + 1.0, vp_y + 9.5, vp_x + vp_w - 1.0, vp_y + vp_h - 1.0))
    cotas_v = sorted(vista.get("cotas_verticais", []), key=lambda ct: (float(ct["u"]), float(ct["z0"]), float(ct["z1"])))
    for ct in cotas_v:
        p0 = to_mm(float(ct["u"]), float(ct["z0"]))
        p1 = to_mm(float(ct["u"]), float(ct["z1"]))
        pr0 = to_mm(float(ct["u_ref"]), float(ct["z0"]))
        pr1 = to_mm(float(ct["u_ref"]), float(ct["z1"]))
        ctx.set_pena("cotas")
        c.line(p0[0] * mm, p0[1] * mm, p1[0] * mm, p1[1] * mm)
        c.line(pr0[0] * mm, pr0[1] * mm, (p0[0] + 0.8) * mm, p0[1] * mm)
        c.line(pr1[0] * mm, pr1[1] * mm, (p1[0] + 0.8) * mm, p1[1] * mm)
        for px, py in (p0, p1):
            c.line((px - 0.7) * mm, (py - 0.7) * mm, (px + 0.7) * mm, (py + 0.7) * mm)
        rot = f"{ct.get('rotulo', '')} {float(ct['z1']) - float(ct['z0']):.2f}".strip()
        w_r = _largura_texto_mm(ctx, rot, 4.4) + 0.9
        ym_c = 0.5 * (p0[1] + p1[1])
        lx_r, ly_r, desl_r = col_v.alocar(
            p0[0] + 1.0 + 0.5 * w_r, ym_c, w_r, 2.2,
            pad=0.3, passo=1.4, max_aneis=14,
            prefer_offsets=[(0.0, 0.0), (0.0, 2.2), (0.0, -2.2), (w_r * 0.7, 0.0), (-w_r - 2.2, 0.0)],
        )
        if desl_r:
            _desenhar_leader_fino(ctx, p0[0], ym_c, lx_r, ly_r, cor=(0.80, 0.12, 0.12))
        _desenhar_halo_branco(ctx, lx_r, ly_r, w_r, 2.0, pad_mm=0.25)
        ctx.txt(lx_r, ly_r - 0.7, rot, size_pt=4.4, align="center", cor=(0.78, 0.08, 0.08))

    # 4. Textos com anti-colisão e halo branco (nunca somem nem se sobrepõem)
    for t in vista.get("textos", []):
        tx, ty = to_mm(float(t["u"]), float(t["z"]))
        s_t = str(t["texto"])
        w_t = _largura_texto_mm(ctx, s_t, 4.5) + 0.9
        if vp_x <= tx <= vp_x + vp_w and vp_y + 8.5 <= ty <= vp_y + vp_h:
            lx_t, ly_t, desl_t = col_v.alocar(tx, ty, w_t, 2.2, pad=0.35, passo=1.5, max_aneis=12)
            if desl_t:
                _desenhar_leader_fino(ctx, tx, ty, lx_t, ly_t)
            _desenhar_halo_branco(ctx, lx_t, ly_t, w_t, 2.0, pad_mm=0.25)
            ctx.txt(lx_t, ly_t - 0.7, s_t, size_pt=4.5, align="center")

    # 5. Título arquitetônico limpo numerado ① abaixo do desenho
    _desenhar_titulo_desenho_arquitetura(
        ctx, vp_x + 2.0, vp_y + 1.5, numero_desenho,
        str(vista.get("nome", "VISTA")), f"1:{esc_den}", larg_linha_mm=min(75.0, vp_w - 16.0),
    )
    return esc_den


# ==============================================================================
# PLANEJADOR DE ÍNDICE DE PRANCHAS + GERADOR COMPLETO DO CADERNO EXECUTIVO A3
# ==============================================================================

def _resolver_fit_prancha_planta(dados: dict, cfg_global: dict, escala_pref: str, reserva_rodape_mm: float = 14.0, folga_m: float = 2.6) -> dict:
    bloco = ca3.garantir_cfg_caderno_a3(cfg_global)
    sel = bloco["selecao"]
    b = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]
    w_m = max(1.0, float(b[2]) - float(b[0]))
    h_m = max(1.0, float(b[3]) - float(b[1]))
    return ca3.resolver_folha_e_escala_abnt(
        w_m, h_m,
        escala_pref=escala_pref,
        modo_ajuste=str(sel.get("modo_ajuste_folha", ca3.MODOS_AJUSTE_FOLHA[0])),
        formato_base=str(sel.get("formato_folha_base", "A3")),
        com_legenda=True,
        reserva_rodape_mm=reserva_rodape_mm,
        permitir_rot90=bool(sel.get("permitir_rotacao_90", True)),
        folga_m=folga_m,
    )


def planejar_pranchas_caderno(dados: dict, cfg_global: dict, cortes_salvos: list[dict] | None = None) -> list[dict]:
    bloco = ca3.garantir_cfg_caderno_a3(cfg_global)
    sel = bloco["selecao"]
    fmt_base = str(sel.get("formato_folha_base", "A3")).upper()
    esc_pl_pref = str(sel.get("escala_planta", "Auto (Melhor Escala ABNT)"))
    esc_vs_pref = str(sel.get("escala_vistas", "Auto (Melhor Escala ABNT)"))

    fit_pl = _resolver_fit_prancha_planta(dados, cfg_global, esc_pl_pref, reserva_rodape_mm=14.0, folga_m=2.6)
    fit_pag = _resolver_fit_prancha_planta(dados, cfg_global, esc_pl_pref, reserva_rodape_mm=46.0, folga_m=2.2)

    pranchas = []

    if sel.get("capa_indice", True):
        pranchas.append({"codigo": "CAPA", "disciplina": "ARQUITETURA", "titulo": "Capa Técnica, Quadro de Áreas e Índice de Pranchas", "tipo": "CAPA", "escala": "S/ ESCALA", "formato": fmt_base, "rot90": False, "alerta": ""})
    if sel.get("arq_planta", True):
        pranchas.append({"codigo": "ARQ-01", "disciplina": "ARQUITETURA", "titulo": "Planta Baixa Executiva — Layout, Cotas e Chamadas", "tipo": "ARQ_PLANTA", "escala": fit_pl["escala_str"], "escala_pref": esc_pl_pref, "formato": fit_pl["formato"], "rot90": fit_pl["rot90"], "alerta": fit_pl["alerta"], "fit": fit_pl})
    if sel.get("arq_cobertura", True) and dados.get("telhados"):
        pranchas.append({"codigo": "ARQ-02", "disciplina": "ARQUITETURA", "titulo": "Planta de Cobertura — Águas, Caimentos e Cumeeiras", "tipo": "ARQ_COBERTURA", "escala": fit_pl["escala_str"], "escala_pref": esc_pl_pref, "formato": fit_pl["formato"], "rot90": fit_pl["rot90"], "alerta": fit_pl["alerta"], "fit": fit_pl})
    if sel.get("arq_cortes", True):
        pranchas.append({"codigo": "ARQ-03", "disciplina": "ARQUITETURA", "titulo": "Cortes Executivos (Longitudinal e Transversal)", "tipo": "ARQ_CORTES", "escala": esc_vs_pref, "formato": fmt_base, "rot90": False, "alerta": ""})
    if sel.get("arq_fachadas", True):
        pranchas.append({"codigo": "ARQ-04", "disciplina": "ARQUITETURA", "titulo": "Fachadas Externas — Frontal (Sul) e Posterior (Norte)", "tipo": "ARQ_FACHADAS_1", "escala": esc_vs_pref, "formato": fmt_base, "rot90": False, "alerta": ""})
        pranchas.append({"codigo": "ARQ-05", "disciplina": "ARQUITETURA", "titulo": "Fachadas Externas — Laterais (Leste e Oeste)", "tipo": "ARQ_FACHADAS_2", "escala": esc_vs_pref, "formato": fmt_base, "rot90": False, "alerta": ""})

    if sel.get("arq_vistas_internas", True) and dados.get("ambientes"):
        max_a = int(sel.get("max_ambientes_vistas", 0) or 0)
        ambs_v = dados["ambientes"][:max_a] if max_a > 0 else dados["ambientes"]
        suf = " — Planta Baixa e Vistas 1 a 4" if sel.get("incluir_planta_na_prancha_vistas", True) else " — Vistas Internas 1 a 4"
        for i_a, amb in enumerate(ambs_v, start=1):
            pranchas.append({"codigo": f"VIS-{i_a:02d}", "disciplina": "DETALHAMENTO", "titulo": f"Detalhamento {amb['nome']}{suf}", "tipo": "ARQ_VISTA_AMB", "ambiente": amb["nome"], "escala": esc_vs_pref, "formato": fmt_base, "rot90": False, "alerta": ""})

    if sel.get("arq_esquadrias", True) and dados.get("esquadrias"):
        pranchas.append({"codigo": "ESQ-01", "disciplina": "ESQUADRIAS", "titulo": "Quadro de Esquadrias — Portas e Janelas", "tipo": "ARQ_ESQUADRIAS", "escala": "INDICADA", "formato": fmt_base, "rot90": False, "alerta": ""})

    if sel.get("pag_pisos", True) and dados.get("ambientes") and mpag is not None:
        pranchas.append({"codigo": "PAG-01", "disciplina": "REVESTIMENTOS", "titulo": "Paginação de Pisos — Planta Baixa Geral e Quantitativos", "tipo": "PAG_PISOS", "escala": fit_pag["escala_str"], "escala_pref": esc_pl_pref, "formato": fit_pag["formato"], "rot90": fit_pag["rot90"], "alerta": fit_pag["alerta"], "fit": fit_pag})

    if sel.get("pag_paredes", True) and dados.get("ambientes") and mpag is not None:
        pranchas.append({"codigo": "PAG-02", "disciplina": "REVESTIMENTOS", "titulo": "Paginação de Paredes (Zonas Revestidas) e Pintura", "tipo": "PAG_PAREDES", "escala": "INDICADA", "formato": fmt_base, "rot90": False, "alerta": ""})

    if sel.get("forro_luz", True) and dados.get("ambientes"):
        pranchas.append({"codigo": "ILU-01", "disciplina": "FORRO / LUZ", "titulo": "Planta de Forro de Gesso, Iluminação e Climatização", "tipo": "FORRO_LUZ", "escala": fit_pl["escala_str"], "escala_pref": esc_pl_pref, "formato": fit_pl["formato"], "rot90": fit_pl["rot90"], "alerta": fit_pl["alerta"], "fit": fit_pl})

    if sel.get("ele_planta", True) and (dados.get("eletrica") or dados.get("quadros_eletricos")) and mel is not None:
        pranchas.append({"codigo": "ELE-01", "disciplina": "ELÉTRICA", "titulo": "Instalações Elétricas / Iluminação e Tomadas (NBR 5410)", "tipo": "ELE_PLANTA", "escala": fit_pl["escala_str"], "escala_pref": esc_pl_pref, "formato": fit_pl["formato"], "rot90": fit_pl["rot90"], "alerta": fit_pl["alerta"], "fit": fit_pl})
    if sel.get("ele_quadros", True) and (dados.get("eletrica") or dados.get("quadros_eletricos")) and mel is not None:
        pranchas.append({"codigo": "ELE-02", "disciplina": "ELÉTRICA", "titulo": "Quadro de Cargas, Circuitos e Auditoria (NBR 5410)", "tipo": "ELE_QUADROS", "escala": "S/ ESCALA", "formato": fmt_base, "rot90": False, "alerta": ""})

    if sel.get("hid_planta", True) and (dados.get("hidro_pontos") or dados.get("hidro_nos")) and mhidro is not None:
        pranchas.append({"codigo": "HID-01", "disciplina": "HIDRÁULICA", "titulo": "Instalações Hidrossanitárias — AF / AQ / ESG / AP", "tipo": "HID_PLANTA", "escala": fit_pl["escala_str"], "escala_pref": esc_pl_pref, "formato": fit_pl["formato"], "rot90": fit_pl["rot90"], "alerta": fit_pl["alerta"], "fit": fit_pl})
    if sel.get("hid_memorial", True) and (dados.get("hidro_pontos") or dados.get("hidro_nos")) and mhidro is not None:
        pranchas.append({"codigo": "HID-02", "disciplina": "HIDRÁULICA", "titulo": "Dimensionamento AF/AQ/ESG/AP e Auditoria Normativa", "tipo": "HID_MEMORIAL", "escala": "S/ ESCALA", "formato": fmt_base, "rot90": False, "alerta": ""})

    if sel.get("marc_marm", True) and (dados.get("moveis") or dados.get("marmoraria")):
        pranchas.append({"codigo": "INT-01", "disciplina": "INTERIORES", "titulo": "Quadros Executivos de Marcenaria e Marmoraria", "tipo": "MARC_MARM", "escala": "S/ ESCALA", "formato": fmt_base, "rot90": False, "alerta": ""})

    det_ativos = [d for d in dados.get("detalhes_executivo", []) if d.get("ativo", True)]
    if sel.get("detalhes_ampliados", True) and det_ativos:
        for i_g in range(0, len(det_ativos), 2):
            par = det_ativos[i_g : i_g + 2]
            num_p = (i_g // 2) + 1
            nomes_p = " + ".join(f"{d['id']} ({d['titulo'][:22]})" for d in par)
            pranchas.append(
                {
                    "codigo": f"DET-{num_p:02d}",
                    "disciplina": "DETALHAMENTO",
                    "titulo": f"Detalhamento Executivo Ampliado — {nomes_p}",
                    "tipo": "DETALHE_PAR",
                    "detalhes": par,
                    "escala": par[0].get("escala", "1:25") if len(par) == 1 else "INDICADA",
                    "formato": fmt_base, "rot90": False, "alerta": "",
                }
            )

    if sel.get("orc_ifc4", True) and mqifc is not None:
        pranchas.append({"codigo": "ORC-01", "disciplina": "ORÇAMENTO BIM", "titulo": "Quantitativos IFC4 e Orçamento Consolidado de Materiais", "tipo": "ORC_IFC4", "escala": "S/ ESCALA", "formato": fmt_base, "rot90": False, "alerta": ""})

    return pranchas


def gerar_caderno_executivo_pdf_a3(
    dados: dict,
    cfg_global: dict,
    telhado_info: dict | None = None,
    cortes_salvos: list[dict] | None = None,
    codigos_filtro: list[str] | None = None,
) -> tuple[bytes, list[dict], str]:
    """
    Gera o PDF vetorial completo do Caderno de Projetos Executivos em A3 Paisagem (420 x 297 mm).
    Retorna `(pdf_bytes, lista_pranchas_geradas, descricao_fonte_arial)`.
    """
    bloco = ca3.garantir_cfg_caderno_a3(cfg_global)
    sel = bloco["selecao"]
    pranchas = planejar_pranchas_caderno(dados, cfg_global, cortes_salvos=cortes_salvos)
    if codigos_filtro:
        set_f = set(codigos_filtro)
        pranchas = [p for p in pranchas if p["codigo"] in set_f]
    if not pranchas:
        pranchas = [{"codigo": "CAPA", "disciplina": "ARQUITETURA", "titulo": "Capa Técnica", "tipo": "CAPA", "escala": "S/ ESCALA"}]

    mapa_prancha_det = {}
    for pr in pranchas:
        if pr["tipo"] == "DETALHE_PAR":
            for d in pr.get("detalhes", []):
                mapa_prancha_det[d["id"]] = pr["codigo"]

    analise_ele = mel.analisar_sistema_eletrico_nbr5410(dados, cfg_global) if (mel is not None and (dados.get("eletrica") or dados.get("quadros_eletricos"))) else None
    analise_hid = mhidro.analisar_sistema_hidrossanitario(dados, cfg_global) if (mhidro is not None and (dados.get("hidro_pontos") or dados.get("hidro_nos"))) else None
    res_pag = mpag.calcular_todos_revestimentos_e_pintura(dados, cfg_global) if (mpag is not None and dados.get("ambientes")) else None
    res_ifc = mqifc.calcular_quantitativos_ifc4_modelo(dados, cfg_global) if mqifc is not None else None

    pav_nome = "1º Pavimento (Térreo)"
    for pv in dados.get("pavimentos", []):
        if pv.get("id") == dados.get("pavimento_ativo_id"):
            pav_nome = str(pv.get("nome", pav_nome))
            break

    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf, pagesize=(ca3.A3_LARG_MM * mm, ca3.A3_ALT_MM * mm))
    c.setTitle(f"Caderno Executivo A3 - {bloco['carimbo'].get('projeto', 'Projeto BIM')}")
    c.setAuthor(str(bloco["carimbo"].get("responsavel", "Arquiteto")))
    ctx = _ContextoPranchaA3(c, cfg_global)

    total_folhas = len(pranchas)
    b = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]
    bx0, by0, bx1, by1 = float(b[0]), float(b[1]), float(b[2]), float(b[3])

    # Viewport limpo sem invadir carimbo (y=58) nem legenda lateral (x=324)
    VP_X, VP_Y = 28.0, 62.0
    VP_W, VP_H = 293.0, 221.0
    VP_FULL_W = 378.0

    cortes_efetivos = list(cortes_salvos or [])
    if not cortes_efetivos:
        cortes_efetivos = [
            {"nome": "CORTE LONGITUDINAL A - B", "tipo": "corte", "x1": bx0 - 0.6, "y1": 0.5 * (by0 + by1), "x2": bx1 + 0.6, "y2": 0.5 * (by0 + by1), "nx": 0.0, "ny": 1.0, "profundidade": max(4.0, by1 - by0)},
            {"nome": "CORTE TRANSVERSAL C - D", "tipo": "corte", "x1": 0.5 * (bx0 + bx1), "y1": by0 - 0.6, "x2": 0.5 * (bx0 + bx1), "y2": by1 + 0.6, "nx": 1.0, "ny": 0.0, "profundidade": max(4.0, bx1 - bx0)},
        ]

    def _obter_lm(cod_p: str) -> dict:
        if mdiag is not None:
            return mdiag.obter_layout_prancha(dados, cod_p)
        lay_raw = dados.get("layout_anotacoes_pdf")
        return lay_raw.get(cod_p, {}) if isinstance(lay_raw, dict) and isinstance(lay_raw.get(cod_p), dict) else {}

    for idx_f, pr in enumerate(pranchas, start=1):
        tipo = pr["tipo"]
        fmt_cur = str(pr.get("formato") or sel.get("formato_folha_base") or "A3").upper()
        fit_cur = pr.get("fit")

        # 1. CAPA TÉCNICA & ÍNDICE DE PRANCHAS
        if tipo == "CAPA":
            _desenhar_moldura_e_carimbo(ctx, pr["codigo"], pr["disciplina"], pr["titulo"], "S/ ESCALA", idx_f, total_folhas, pav_nome, chave_legenda=None)
            if ctx.eh_carimbo_moderno:
                ctx.set_fill(0.10, 0.16, 0.26)
                c.rect(30 * mm, 254 * mm, 375 * mm, 27 * mm, stroke=0, fill=1)
                ctx.txt(36, 271, "CADERNO DE PROJETOS EXECUTIVOS — ARQUITETURA & COMPLEMENTARES", size_pt=13.0, bold=True, cor=(1.0, 1.0, 1.0))
                ctx.txt(36, 261, f"{ctx.car.get('projeto', '')}  •  Cliente: {ctx.car.get('cliente', '')}  •  Local: {ctx.car.get('obra_endereco', '')}", size_pt=8.2, cor=(0.82, 0.90, 0.98))
            else:
                ctx.set_pena("borda_carimbo")
                c.rect(30 * mm, 254 * mm, 375 * mm, 27 * mm, stroke=1, fill=0)
                ctx.txt(36, 271, "CADERNO DE PROJETOS EXECUTIVOS — ARQUITETURA & COMPLEMENTARES", size_pt=13.0, bold=True)
                ctx.txt(36, 261, f"{ctx.car.get('projeto', '')}  •  Clientes: {ctx.car.get('cliente', '')}  •  {ctx.car.get('obra_endereco', '')}", size_pt=8.2, cor=(0.24, 0.26, 0.30))

            linhas_idx = [[f"{i:02d}/{total_folhas:02d}", p["codigo"], str(p.get("formato", "A3")), p["disciplina"], p["titulo"], p["escala"]] for i, p in enumerate(pranchas, start=1)]
            _desenhar_tabela_pdf(
                ctx, 30.0, 248.0, 218.0,
                "ÍNDICE GERAL DE PRANCHAS DO CADERNO EXECUTIVO",
                ["FL.", "CÓDIGO", "FOLHA", "DISCIPLINA", "CONTEÚDO DA PRANCHA", "ESCALA"],
                linhas_idx, pesos_cols=[0.52, 0.78, 0.55, 1.10, 2.85, 0.90], y_min_mm=62.0, font_pt=5.6, h_lin_mm=4.7,
            )

            ambs_rows = [[a["nome"], f"{float(a.get('area', 0.0)):.2f} m²", f"{float(a.get('nivel_piso', 0.0)):+.2f} m", f"{float(a.get('altura_gesso', 2.7)):.2f} m" if a.get("tem_gesso", True) else "Sem gesso"] for a in dados.get("ambientes", [])]
            area_tot = sum(float(a.get("area", 0.0)) for a in dados.get("ambientes", []))
            ambs_rows.append(["TOTAL ÁREA ÚTIL INTERNA", f"{area_tot:.2f} m²", "-", "-"])
            y_pos_r = _desenhar_tabela_pdf(
                ctx, 254.0, 248.0, 151.0,
                "QUADRO DE ÁREAS E PÉ-DIREITO DOS AMBIENTES",
                ["AMBIENTE", "ÁREA", "NÍVEL PISO", "FORRO GESSO"],
                ambs_rows, pesos_cols=[2.0, 0.95, 0.95, 1.1], y_min_mm=120.0, font_pt=5.8, h_lin_mm=4.6,
            )

            revs_rows = [[str(ctx.car.get("revisao", "R00")), str(ctx.car.get("data", "")), "Emissão Caderno Executivo Completo A3", str(ctx.car.get("responsavel", ""))]]
            _desenhar_tabela_pdf(
                ctx, 254.0, min(y_pos_r, 114.0), 151.0,
                "CONTROLE DE REVISÕES",
                ["REV.", "DATA", "DESCRIÇÃO", "RESP."],
                revs_rows, pesos_cols=[0.55, 0.95, 2.2, 1.2], y_min_mm=62.0, font_pt=5.6, h_lin_mm=5.0,
            )

            ctx.txt(30.0, 52.0, "PADRÃO GRÁFICO APLICADO (ABNT NBR 6492 / NBR 16861 / NBR 16752):", size_pt=6.4, bold=True)
            ctx.txt(30.0, 46.8, f"• Tipografia: {ctx.fonte_desc}  |  Formato A3 Paisagem (420 x 297 mm)", size_pt=5.8)
            ctx.txt(30.0, 42.0, "• Penas: Borda 0,70mm | Corte/Alvenaria/Estrutura 0,50mm | Corte AA/BB 0,35mm | Esquadrias/Instalações 0,25mm | Vistas 0,18mm | Cotas 0,13mm.", size_pt=5.6)

        # 2. ARQ-01: PLANTA BAIXA EXECUTIVA (FOLHA DINÂMICA A3–A0 + DIAGRAMAÇÃO 2D)
        elif tipo == "ARQ_PLANTA":
            ft = fit_cur or _resolver_fit_prancha_planta(dados, cfg_global, str(pr.get("escala_pref") or pr["escala"]), reserva_rodape_mm=14.0, folga_m=2.6)
            esc_den, rot90_p, fmt_p = ft["escala_den"], bool(ft["rot90"]), ft["formato"]
            pr["escala"], pr["formato"], pr["rot90"] = f"1:{esc_den}", fmt_p, rot90_p
            vx_p, vy_p, vw_p, vh_p = ft["vp_x"], ft["vp_y"], ft["vp_w"], ft["vp_h"]
            to_mm, fat = _criar_transformacao_vp(bx0, by0, bx1, by1, vx_p + 6.0, vy_p + 14.0, vw_p - 14.0, vh_p - 22.0, esc_den, rot90=rot90_p)
            _desenhar_moldura_e_carimbo(
                ctx, pr["codigo"], pr["disciplina"], pr["titulo"], f"1:{esc_den}", idx_f, total_folhas, pav_nome,
                chave_legenda="ARQ_PLANTA", mostrar_norte=True, escala_grafica_den=esc_den, formato_folha=fmt_p,
            )
            _desenhar_planta_vetorial(
                ctx, dados, cfg_global, to_mm, fat, modo="arquitetura",
                mostrar_moveis=True, mostrar_marmoraria=True, mostrar_simbolos_vistas=True, mostrar_cotas_gerais=True,
                mostrar_norte_ao_lado=True, vp_limites_mm=(vx_p, vy_p + 10.0, vx_p + vw_p, vy_p + vh_p),
                detalhes_chamada=dados.get("detalhes_executivo", []), mapa_prancha_det=mapa_prancha_det,
                cortes_linhas=cortes_efetivos[:2], layout_manual=_obter_lm(pr["codigo"]), rot90_planta=rot90_p,
            )
            suf_r = " (ROT. 90°)" if rot90_p else ""
            _desenhar_titulo_desenho_arquitetura(ctx, vx_p + 2.0, vy_p + 2.0, 1, f"PLANTA BAIXA EXECUTIVA — {pav_nome}{suf_r}", f"1:{esc_den}", larg_linha_mm=92.0)

        # 3. ARQ-02: PLANTA DE COBERTURA (FOLHA DINÂMICA A3–A0 + DIAGRAMAÇÃO 2D)
        elif tipo == "ARQ_COBERTURA":
            ft = fit_cur or _resolver_fit_prancha_planta(dados, cfg_global, str(pr.get("escala_pref") or pr["escala"]), reserva_rodape_mm=14.0, folga_m=2.6)
            esc_den, rot90_p, fmt_p = ft["escala_den"], bool(ft["rot90"]), ft["formato"]
            pr["escala"], pr["formato"], pr["rot90"] = f"1:{esc_den}", fmt_p, rot90_p
            vx_p, vy_p, vw_p, vh_p = ft["vp_x"], ft["vp_y"], ft["vp_w"], ft["vp_h"]
            to_mm, fat = _criar_transformacao_vp(bx0, by0, bx1, by1, vx_p + 6.0, vy_p + 14.0, vw_p - 14.0, vh_p - 22.0, esc_den, rot90=rot90_p)
            _desenhar_moldura_e_carimbo(
                ctx, pr["codigo"], pr["disciplina"], pr["titulo"], f"1:{esc_den}", idx_f, total_folhas, pav_nome,
                chave_legenda="ARQ_COBERTURA", mostrar_norte=True, escala_grafica_den=esc_den, formato_folha=fmt_p,
            )
            _desenhar_planta_vetorial(
                ctx, dados, cfg_global, to_mm, fat, modo="cobertura",
                mostrar_moveis=False, mostrar_marmoraria=False, mostrar_cobertura=True, mostrar_cotas_gerais=True,
                mostrar_norte_ao_lado=True, vp_limites_mm=(vx_p, vy_p + 10.0, vx_p + vw_p, vy_p + vh_p),
                layout_manual=_obter_lm(pr["codigo"]), rot90_planta=rot90_p,
            )
            _desenhar_titulo_desenho_arquitetura(ctx, vx_p + 2.0, vy_p + 2.0, 1, "PLANTA DE COBERTURA — ÁGUAS E CAIMENTOS", f"1:{esc_den}", larg_linha_mm=88.0)

        # 4. ARQ-03: CORTES EXECUTIVOS (2 POR PRANCHA COM HACHURA DE SOLO)
        elif tipo == "ARQ_CORTES" and mvc is not None:
            opc_v = dict(cfg_global.get("opcoes_dxf", {}))
            opc_v["incluir_hachuras"] = True
            opc_v["incluir_cotas"] = True
            vistas_c = [mvc.gerar_vista_ou_corte(dados, cfg_global, telhado_info or {}, p_c, opcoes_dxf=opc_v) for p_c in cortes_efetivos[:2]]
            escs = []
            h_slot = (VP_H - 4.0) / max(1, len(vistas_c))
            for i_v, vc in enumerate(vistas_c):
                y_slot = VP_Y + VP_H - (i_v + 1) * h_slot - (4.0 if i_v > 0 else 0.0)
                escs.append(_desenhar_vista_vetorial_em_box(ctx, vc, VP_X, y_slot, VP_W, h_slot - 2.0, numero_desenho=i_v + 1, escala_pref=pr["escala"], desenhar_solo=True))
            esc_lbl = f"1:{escs[0]}" if len(set(escs)) == 1 else "INDICADA"
            pr["escala"] = esc_lbl
            _desenhar_moldura_e_carimbo(
                ctx, pr["codigo"], pr["disciplina"], pr["titulo"], esc_lbl, idx_f, total_folhas, pav_nome,
                chave_legenda="ARQ_CORTES", escala_grafica_den=escs[0] if len(set(escs)) == 1 else None, mini_planta_dados=dados,
            )

        # 5. ARQ-04 / ARQ-05: FACHADAS EXTERNAS (COM HACHURA DE SOLO)
        elif tipo in ("ARQ_FACHADAS_1", "ARQ_FACHADAS_2") and mvc is not None:
            fachs = mvc.gerar_planos_fachadas(dados)
            par_f = fachs[0:2] if tipo == "ARQ_FACHADAS_1" else fachs[2:4]
            opc_v = dict(cfg_global.get("opcoes_dxf", {}))
            opc_v["incluir_cotas"] = True
            escs = []
            h_slot = (VP_H - 4.0) / max(1, len(par_f))
            for i_f, pf in enumerate(par_f):
                vf = mvc.gerar_vista_ou_corte(dados, cfg_global, telhado_info or {}, pf, opcoes_dxf=opc_v)
                y_slot = VP_Y + VP_H - (i_f + 1) * h_slot - (4.0 if i_f > 0 else 0.0)
                escs.append(_desenhar_vista_vetorial_em_box(ctx, vf, VP_X, y_slot, VP_W, h_slot - 2.0, numero_desenho=i_f + 1, escala_pref=pr["escala"], desenhar_solo=True))
            esc_lbl = f"1:{escs[0]}" if (escs and len(set(escs)) == 1) else "INDICADA"
            pr["escala"] = esc_lbl
            _desenhar_moldura_e_carimbo(
                ctx, pr["codigo"], pr["disciplina"], pr["titulo"], esc_lbl, idx_f, total_folhas, pav_nome,
                chave_legenda="ARQ_FACHADAS", escala_grafica_den=escs[0] if (escs and len(set(escs)) == 1) else None,
            )

        # 6. VIS-XX: DETALHAMENTO POR AMBIENTE (PLANTA AMPLIADA À ESQ. + VISTAS 1..4 À DIR., PADRÃO GUSTAVO & JÚLIA!)
        elif tipo == "ARQ_VISTA_AMB" and mvc is not None:
            amb_nm = pr["ambiente"]
            amb_obj = next((a for a in dados.get("ambientes", []) if a["nome"] == amb_nm), None)
            sv = cfg_global.get("simbolo_vista", {"prefixo": "VISTA", "numero_inicial": 1, "sequencial_global": False})
            planos_all = mvc.gerar_planos_ambientes_lote(dados, prefixo=sv["prefixo"], num_inicial=sv["numero_inicial"], sequencial_global=sv["sequencial_global"])
            planos_a = [p for p in planos_all if p["ambiente_alvo"] == amb_nm][:4]
            opc_v = dict(cfg_global.get("opcoes_dxf", {}))
            opc_v["incluir_paginacao_revestimentos"] = bool(sel.get("incluir_paginacao_nas_vistas", True))
            opc_v["incluir_cotas"] = True

            incluir_pl_esq = bool(sel.get("incluir_planta_na_prancha_vistas", True)) and (amb_obj is not None)
            escs = []
            if incluir_pl_esq:
                # Coluna esquerda (100 mm): Planta Baixa Ampliada do Ambiente (①)
                w_pl = 96.0
                ax0, ay0, ax1, ay1 = amb_obj["bounds"]
                det_tmp = ca3.criar_chamada_detalhe(
                    idx=1, titulo=f"Planta Baixa — {amb_nm}", ambiente_ref=amb_nm,
                    x0=ax0 - 0.25, y0=ay0 - 0.25, x1=ax1 + 0.25, y1=ay1 + 0.25,
                    escala=pr["escala"] if ":" in str(pr["escala"]) else "Auto (Melhor Escala ABNT)",
                    incluir_moveis=True, incluir_marmoraria=True, incluir_eletrica=True, incluir_hidraulica=True, incluir_paginacao=True,
                )
                esc_pl_a = _renderizar_box_detalhe_ampliado(
                    ctx, det_tmp, dados, cfg_global, analise_ele, analise_hid, res_pag,
                    VP_X, VP_Y, w_pl, VP_H, numero_desenho=1, mostrar_rosa_vistas=True,
                )
                escs.append(esc_pl_a)
                # Direita (2x2 vistas internas ②, ③, ④, ⑤)
                vx_base = VP_X + w_pl + 4.0
                vw_rest = VP_W - w_pl - 4.0
                w_cel = (vw_rest - 4.0) / 2.0
                h_cel = (VP_H - 4.0) / 2.0
                for idx_p, pa in enumerate(planos_a):
                    col, lin = idx_p % 2, idx_p // 2
                    vx = vx_base + col * (w_cel + 4.0)
                    vy = VP_Y + (1 - lin) * (h_cel + 4.0)
                    va = mvc.gerar_vista_ou_corte(dados, cfg_global, telhado_info or {}, pa, opcoes_dxf=opc_v)
                    escs.append(_desenhar_vista_vetorial_em_box(ctx, va, vx, vy, w_cel, h_cel, numero_desenho=idx_p + 2, escala_pref=pr["escala"]))
            else:
                w_cel = (VP_W - 4.0) / 2.0
                h_cel = (VP_H - 4.0) / 2.0
                for idx_p, pa in enumerate(planos_a):
                    col, lin = idx_p % 2, idx_p // 2
                    vx = VP_X + col * (w_cel + 4.0)
                    vy = VP_Y + (1 - lin) * (h_cel + 4.0)
                    va = mvc.gerar_vista_ou_corte(dados, cfg_global, telhado_info or {}, pa, opcoes_dxf=opc_v)
                    escs.append(_desenhar_vista_vetorial_em_box(ctx, va, vx, vy, w_cel, h_cel, numero_desenho=idx_p + 1, escala_pref=pr["escala"]))

            esc_lbl = f"1:{escs[0]}" if (escs and len(set(escs)) == 1) else "INDICADA"
            pr["escala"] = esc_lbl
            _desenhar_moldura_e_carimbo(
                ctx, pr["codigo"], pr["disciplina"], pr["titulo"], esc_lbl, idx_f, total_folhas, pav_nome,
                chave_legenda="ARQ_VISTAS", escala_grafica_den=escs[0] if (escs and len(set(escs)) == 1) else None,
                mini_planta_dados=dados, amb_destaque_mini=amb_nm,
            )

        # 7. ESQ-01: QUADRO DE ESQUADRIAS
        elif tipo == "ARQ_ESQUADRIAS" and mvc is not None:
            _desenhar_moldura_e_carimbo(ctx, pr["codigo"], pr["disciplina"], pr["titulo"], "INDICADA", idx_f, total_folhas, pav_nome, chave_legenda="ARQ_ESQUADRIAS")
            cols_p, rows_p, tot_p = mvc.montar_dados_quadro_esquadrias(dados.get("esquadrias", []), "Porta", agrupar_iguais=False, incluir_obs=True)
            rows_p.append(["TOTAL PORTAS", f"{tot_p} un.", "", "", ""][: len(cols_p)])
            y_nxt = _desenhar_tabela_pdf(ctx, VP_X, 283.0, VP_W, "QUADRO DE ESQUADRIAS — PORTAS", cols_p, rows_p, y_min_mm=158.0, font_pt=5.8, h_lin_mm=4.7)

            cols_j, rows_j, tot_j = mvc.montar_dados_quadro_esquadrias(dados.get("esquadrias", []), "Janela", agrupar_iguais=False, incluir_obs=True)
            rows_j.append(["TOTAL JANELAS", f"{tot_j} un.", "", "", "", ""][: len(cols_j)])
            _desenhar_tabela_pdf(ctx, VP_X, min(y_nxt - 2.0, 170.0), VP_W, "QUADRO DE ESQUADRIAS — JANELAS", cols_j, rows_j, y_min_mm=62.0, font_pt=5.8, h_lin_mm=4.7)

        # 8. PAG-01: PAGINAÇÃO DE PISOS (FOLHA DINÂMICA A3–A0 + DIAGRAMAÇÃO 2D)
        elif tipo == "PAG_PISOS" and res_pag is not None:
            ft = fit_cur or _resolver_fit_prancha_planta(dados, cfg_global, str(pr.get("escala_pref") or pr["escala"]), reserva_rodape_mm=46.0, folga_m=2.2)
            esc_den, rot90_p, fmt_p = ft["escala_den"], bool(ft["rot90"]), ft["formato"]
            pr["escala"], pr["formato"], pr["rot90"] = f"1:{esc_den}", fmt_p, rot90_p
            vx_p, vy_p, vw_p, vh_p = ft["vp_x"], ft["vp_y"], ft["vp_w"], ft["vp_h"]
            to_mm, fat = _criar_transformacao_vp(bx0, by0, bx1, by1, vx_p + 6.0, vy_p + 46.0, vw_p - 14.0, vh_p - 54.0, esc_den, rot90=rot90_p)
            _desenhar_moldura_e_carimbo(
                ctx, pr["codigo"], pr["disciplina"], pr["titulo"], f"1:{esc_den}", idx_f, total_folhas, pav_nome,
                chave_legenda="PAG_PISOS", mostrar_norte=True, escala_grafica_den=esc_den, formato_folha=fmt_p,
            )
            _desenhar_planta_vetorial(
                ctx, dados, cfg_global, to_mm, fat, modo="paginacao", res_pag=res_pag,
                mostrar_moveis=False, mostrar_marmoraria=False, mostrar_paginacao_pisos=True, mostrar_cotas_gerais=True,
                mostrar_norte_ao_lado=True, vp_limites_mm=(vx_p, vy_p + 44.0, vx_p + vw_p, vy_p + vh_p),
                layout_manual=_obter_lm(pr["codigo"]), rot90_planta=rot90_p,
            )
            linhas_rr = [
                [r["revestimento"], r["dimensoes"], f"{r['area_util_m2']:.2f} m²", f"{r['inteiras']}/{r['recortes_maior_50']}/{r['recortes_menor_50']}", f"{r['caixas_comprar']} cx ({r['m2_comprado']:.1f}m²)", f"R$ {r['subtotal']:.2f}"]
                for r in res_pag.get("resumo_revestimentos", [])
            ]
            if linhas_rr:
                _desenhar_tabela_pdf(
                    ctx, vx_p, vy_p + 42.0, vw_p,
                    "QUANTITATIVO DE REVESTIMENTOS PAGINADOS (INTEIRAS / >50% / <=50% + PERDA)",
                    ["REVESTIMENTO", "DIM.", "ÁREA ÚTIL", "INT/>50/<=50", "CAIXAS COMPRAR", "ESTIMATIVA"],
                    linhas_rr, pesos_cols=[2.5, 1.0, 1.0, 1.3, 1.5, 1.1], y_min_mm=vy_p, font_pt=5.5, h_lin_mm=4.3,
                )

        # 9. PAG-02: PAGINAÇÃO DE PAREDES & PINTURA
        elif tipo == "PAG_PAREDES" and res_pag is not None:
            _desenhar_moldura_e_carimbo(ctx, pr["codigo"], pr["disciplina"], pr["titulo"], "INDICADA", idx_f, total_folhas, pav_nome, chave_legenda="PAG_PAREDES")
            paredes_rev = [s for s in res_pag.get("detalhes_superficies", []) if s.get("tipo_sup") == "parede" and s.get("area_revest_m2", 0) > 0.01][:4]
            if paredes_rev:
                w_c = (VP_W - 4.0) / 2.0
                h_c = 78.0
                for idx_s, sup in enumerate(paredes_rev):
                    col, lin = idx_s % 2, idx_s // 2
                    vx = VP_X + col * (w_c + 4.0)
                    vy = 283.0 - (lin + 1) * h_c - lin * 3.0
                    _desenhar_parede_paginada_box(ctx, sup, vx, vy, w_c, h_c, numero_desenho=idx_s + 1)

            rp = res_pag.get("resumo_pintura", {})
            linhas_pt = [[x["material"], x["dimensao_emb"], f"{x['qtd_comprar']} {x['unidade']}", f"R$ {x['subtotal']:.2f}", x["obs"]] for x in res_pag.get("insumos_pintura", [])]
            if linhas_pt:
                _desenhar_tabela_pdf(
                    ctx, VP_X, 118.0, VP_W,
                    f"SISTEMA DE PINTURA CONSOLIDADO (PAREDES: {rp.get('area_paredes_m2', 0):.1f}m² + TETOS: {rp.get('area_tetos_m2', 0):.1f}m² = {rp.get('area_total_m2', 0):.1f}m²)",
                    ["INSUMO PINTURA", "EMBALAGEM", "QTD.", "SUBTOTAL", "MEMÓRIA / RENDIMENTO"],
                    linhas_pt, pesos_cols=[1.8, 1.0, 0.7, 1.0, 3.2], y_min_mm=62.0, font_pt=5.6, h_lin_mm=4.6,
                )

        # 10. ILU-01: FORRO DE GESSO, ILUMINAÇÃO & CLIMATIZAÇÃO (FOLHA DINÂMICA A3–A0)
        elif tipo == "FORRO_LUZ":
            ft = fit_cur or _resolver_fit_prancha_planta(dados, cfg_global, str(pr.get("escala_pref") or pr["escala"]), reserva_rodape_mm=14.0, folga_m=2.4)
            esc_den, rot90_p, fmt_p = ft["escala_den"], bool(ft["rot90"]), ft["formato"]
            pr["escala"], pr["formato"], pr["rot90"] = f"1:{esc_den}", fmt_p, rot90_p
            vx_p, vy_p, vw_p, vh_p = ft["vp_x"], ft["vp_y"], ft["vp_w"], ft["vp_h"]
            to_mm, fat = _criar_transformacao_vp(bx0, by0, bx1, by1, vx_p + 6.0, vy_p + 14.0, vw_p - 14.0, vh_p - 22.0, esc_den, rot90=rot90_p)
            _desenhar_moldura_e_carimbo(
                ctx, pr["codigo"], pr["disciplina"], pr["titulo"], f"1:{esc_den}", idx_f, total_folhas, pav_nome,
                chave_legenda="FORRO_LUZ", mostrar_norte=True, escala_grafica_den=esc_den, formato_folha=fmt_p,
            )
            _desenhar_planta_vetorial(
                ctx, dados, cfg_global, to_mm, fat, modo="forro_luz",
                mostrar_moveis=False, mostrar_marmoraria=False, mostrar_forro_luz=True, mostrar_cotas_gerais=True,
                mostrar_norte_ao_lado=True, vp_limites_mm=(vx_p, vy_p + 10.0, vx_p + vw_p, vy_p + vh_p),
                layout_manual=_obter_lm(pr["codigo"]), rot90_planta=rot90_p,
            )
            _desenhar_titulo_desenho_arquitetura(ctx, vx_p + 2.0, vy_p + 2.0, 1, "PLANTA DE FORRO, ILUMINAÇÃO E CLIMATIZAÇÃO", f"1:{esc_den}", larg_linha_mm=88.0)

        # 11. ELE-01 & ELE-02: ELÉTRICA NBR 5410 (FOLHA DINÂMICA A3–A0)
        elif tipo == "ELE_PLANTA" and analise_ele is not None:
            ft = fit_cur or _resolver_fit_prancha_planta(dados, cfg_global, str(pr.get("escala_pref") or pr["escala"]), reserva_rodape_mm=14.0, folga_m=2.4)
            esc_den, rot90_p, fmt_p = ft["escala_den"], bool(ft["rot90"]), ft["formato"]
            pr["escala"], pr["formato"], pr["rot90"] = f"1:{esc_den}", fmt_p, rot90_p
            vx_p, vy_p, vw_p, vh_p = ft["vp_x"], ft["vp_y"], ft["vp_w"], ft["vp_h"]
            to_mm, fat = _criar_transformacao_vp(bx0, by0, bx1, by1, vx_p + 6.0, vy_p + 14.0, vw_p - 14.0, vh_p - 22.0, esc_den, rot90=rot90_p)
            _desenhar_moldura_e_carimbo(
                ctx, pr["codigo"], pr["disciplina"], pr["titulo"], f"1:{esc_den}", idx_f, total_folhas, pav_nome,
                chave_legenda="ELE_PLANTA", mostrar_norte=True, escala_grafica_den=esc_den, formato_folha=fmt_p,
                notas_extra=[f"Sistema: {analise_ele['sistema']}", f"Disj. Entrada: {analise_ele['disjuntor_entrada_a']}A | Demanda: {analise_ele['potencia_demandada_w']:.0f}W"],
            )
            _desenhar_planta_vetorial(
                ctx, dados, cfg_global, to_mm, fat, modo="eletrica", analise_ele=analise_ele,
                mostrar_moveis=False, mostrar_marmoraria=False, mostrar_eletrica=True, mostrar_cotas_gerais=True,
                mostrar_norte_ao_lado=True, vp_limites_mm=(vx_p, vy_p + 10.0, vx_p + vw_p, vy_p + vh_p),
                layout_manual=_obter_lm(pr["codigo"]), rot90_planta=rot90_p,
            )
            _desenhar_titulo_desenho_arquitetura(ctx, vx_p + 2.0, vy_p + 2.0, 1, "PLANTA DE INSTALAÇÕES ELÉTRICAS E ILUMINAÇÃO", f"1:{esc_den}", larg_linha_mm=92.0)

        elif tipo == "ELE_QUADROS" and analise_ele is not None:
            _desenhar_moldura_e_carimbo(ctx, pr["codigo"], pr["disciplina"], pr["titulo"], "S/ ESCALA", idx_f, total_folhas, pav_nome, chave_legenda=None)
            linhas_c = [
                [str(c_i.get("quadro", "QDG")), str(c_i.get("circuito", "")), str(c_i.get("descricao", c_i.get("tipo", ""))), f"{c_i.get('tensao_v', 127)}V", f"{float(c_i.get('potencia_w', 0)):.0f}W", f"{float(c_i.get('ib_a', 0)):.1f}A", f"{c_i.get('secao_mm2', 2.5)} mm²", str(c_i.get("disjuntor", "")), str(c_i.get("status", ""))]
                for c_i in analise_ele.get("tabela_circuitos", [])
            ]
            y_nxt = _desenhar_tabela_pdf(
                ctx, 28.0, 283.0, VP_FULL_W,
                f"QUADRO DE CARGAS E DIMENSIONAMENTO DE CIRCUITOS (ABNT NBR 5410 — {analise_ele['sistema']})",
                ["QUADRO", "CIRC.", "DESCRIÇÃO / CARGA", "TENSÃO", "POTÊNCIA", "CORR. Ib", "CABO", "DISJUNTOR", "STATUS"],
                linhas_c, pesos_cols=[0.75, 0.70, 2.5, 0.70, 0.85, 0.80, 0.85, 1.0, 1.3], y_min_mm=115.0, font_pt=5.7, h_lin_mm=4.6,
            )
            linhas_chk = [[x.get("verificacao", ""), x.get("norma", ""), x.get("status", ""), x.get("detalhe", "")] for x in analise_ele.get("checagem_normas", [])]
            if linhas_chk:
                _desenhar_tabela_pdf(
                    ctx, 28.0, min(y_nxt, 126.0), VP_FULL_W,
                    "AUDITORIA NORMATIVA AUTOMATIZADA — ABNT NBR 5410",
                    ["CRITÉRIO", "ITEM NBR", "SITUAÇÃO", "DIAGNÓSTICO"],
                    linhas_chk, pesos_cols=[2.2, 1.1, 0.9, 3.8], y_min_mm=62.0, font_pt=5.5, h_lin_mm=4.5,
                )

        # 12. HID-01 & HID-02: HIDROSSANITÁRIO (FOLHA DINÂMICA A3–A0)
        elif tipo == "HID_PLANTA" and analise_hid is not None:
            ft = fit_cur or _resolver_fit_prancha_planta(dados, cfg_global, str(pr.get("escala_pref") or pr["escala"]), reserva_rodape_mm=14.0, folga_m=2.6)
            esc_den, rot90_p, fmt_p = ft["escala_den"], bool(ft["rot90"]), ft["formato"]
            pr["escala"], pr["formato"], pr["rot90"] = f"1:{esc_den}", fmt_p, rot90_p
            vx_p, vy_p, vw_p, vh_p = ft["vp_x"], ft["vp_y"], ft["vp_w"], ft["vp_h"]
            to_mm, fat = _criar_transformacao_vp(bx0, by0, bx1, by1, vx_p + 6.0, vy_p + 14.0, vw_p - 14.0, vh_p - 22.0, esc_den, rot90=rot90_p)
            rm_h = analise_hid["resumo"]
            _desenhar_moldura_e_carimbo(
                ctx, pr["codigo"], pr["disciplina"], pr["titulo"], f"1:{esc_den}", idx_f, total_folhas, pav_nome,
                chave_legenda="HID_PLANTA", mostrar_norte=True, escala_grafica_den=esc_den, formato_folha=fmt_p,
                notas_extra=[f"Reservatório Rec.: {rm_h['vol_reservatorio_rec_l']} L", f"Tubos Totais Est.: {rm_h['metros_tubos_total']:.1f} m"],
            )
            _desenhar_planta_vetorial(
                ctx, dados, cfg_global, to_mm, fat, modo="hidraulica", analise_hid=analise_hid,
                mostrar_moveis=False, mostrar_marmoraria=False, mostrar_hidraulica=True, mostrar_cotas_gerais=True,
                mostrar_norte_ao_lado=True, vp_limites_mm=(vx_p, vy_p + 10.0, vx_p + vw_p, vy_p + vh_p),
                layout_manual=_obter_lm(pr["codigo"]), rot90_planta=rot90_p,
            )
            _desenhar_titulo_desenho_arquitetura(ctx, vx_p + 2.0, vy_p + 2.0, 1, "PLANTA HIDROSSANITÁRIA — AF / AQ / ESG / AP", f"1:{esc_den}", larg_linha_mm=92.0)

        elif tipo == "HID_MEMORIAL" and analise_hid is not None:
            _desenhar_moldura_e_carimbo(ctx, pr["codigo"], pr["disciplina"], pr["titulo"], "S/ ESCALA", idx_f, total_folhas, pav_nome, chave_legenda=None)
            linhas_af = [[r["coluna_af"], r["ambientes"], str(r["qtd_pontos"]), str(r["soma_pesos"]), f"{r['vazao_l_s']:.2f} L/s", r["dn_mm"], f"{r['pressao_min_mca']:.2f} mca", r["status"]] for r in analise_hid.get("tabela_af", [])]
            y_h = _desenhar_tabela_pdf(
                ctx, 28.0, 283.0, 186.0, "DIMENSIONAMENTO ÁGUA FRIA (AF — NBR 5626)",
                ["COL.", "AMBIENTES", "PTS", "ΣP", "VAZÃO", "DN", "PRESSÃO", "STATUS"],
                linhas_af or [["-", "Sem colunas AF", "0", "0", "-", "-", "-", "-"]],
                pesos_cols=[0.7, 1.8, 0.5, 0.6, 0.85, 0.8, 0.9, 1.2], y_min_mm=175.0, font_pt=5.3, h_lin_mm=4.4,
            )
            linhas_esg = [[r["destino_caixa"], r["ambientes"], str(r["qtd_pontos"]), str(r["soma_uhc"]), r["dn_subcoletor_mm"], r["declividade_min_pct"], r["status"]] for r in analise_hid.get("tabela_esg", [])]
            _desenhar_tabela_pdf(
                ctx, 218.0, 283.0, 188.0, "DIMENSIONAMENTO ESGOTO SANITÁRIO (ESG — NBR 8160)",
                ["DESTINO", "AMBIENTES", "PTS", "UHC", "DN SUBCOL.", "DECLIV.", "STATUS"],
                linhas_esg or [["-", "Sem ramais ESG", "0", "0", "-", "-", "-"]],
                pesos_cols=[0.9, 2.0, 0.5, 0.6, 1.0, 0.8, 1.1], y_min_mm=175.0, font_pt=5.3, h_lin_mm=4.4,
            )
            linhas_chk_h = [[x["verificacao"], x["norma"], x["status"], x["detalhe"]] for x in analise_hid.get("checagem_normas", [])]
            _desenhar_tabela_pdf(
                ctx, 28.0, min(y_h, 165.0), VP_FULL_W, "AUDITORIA NORMATIVA HIDROSSANITÁRIA (NBR 5626 / NBR 8160 / NBR 10844)",
                ["CRITÉRIO VERIFICADO", "NORMA", "SITUAÇÃO", "DIAGNÓSTICO"],
                linhas_chk_h, pesos_cols=[2.2, 1.2, 0.9, 3.7], y_min_mm=62.0, font_pt=5.5, h_lin_mm=4.7,
            )

        # 13. INT-01: MARCENARIA & MARMORARIA (DESEMPACOTAMENTO SEGURO)
        elif tipo == "MARC_MARM":
            _desenhar_moldura_e_carimbo(ctx, pr["codigo"], pr["disciplina"], pr["titulo"], "S/ ESCALA", idx_f, total_folhas, pav_nome, chave_legenda=None)
            y_cur_i = 283.0
            if mmov is not None and dados.get("moveis"):
                res_mv = mmov.montar_dados_quadro_moveis(dados["moveis"])
                c_mv, r_mv = res_mv[0], res_mv[1]
                y_cur_i = _desenhar_tabela_pdf(ctx, 28.0, y_cur_i, VP_FULL_W, "QUADRO EXECUTIVO DE MARCENARIA & MÓVEIS", c_mv, r_mv, y_min_mm=158.0, font_pt=5.5, h_lin_mm=4.5)
            if mmarm is not None and dados.get("marmoraria"):
                res_mr = mmarm.montar_dados_quadro_marmoraria(dados["marmoraria"])
                c_mr, r_mr = res_mr[0], res_mr[1]
                _desenhar_tabela_pdf(ctx, 28.0, min(y_cur_i, 166.0), VP_FULL_W, "QUADRO EXECUTIVO DE MARMORARIA & PEDRAS", c_mr, r_mr, y_min_mm=62.0, font_pt=5.5, h_lin_mm=4.5)

        # 14. DET-XX: PRANCHAS DE DETALHAMENTO AMPLIADO (COM CLIPPING VETORIAL)
        elif tipo == "DETALHE_PAR":
            par_d = pr.get("detalhes", [])
            n_d = max(1, len(par_d))
            w_slot = (VP_W - (4.0 if n_d == 2 else 0.0)) / n_d
            escs_d = []
            notas_det = []
            for i_d, det in enumerate(par_d):
                dx_slot = VP_X + i_d * (w_slot + 4.0)
                esc_d = _renderizar_box_detalhe_ampliado(
                    ctx, det, dados, cfg_global, analise_ele, analise_hid, res_pag,
                    dx_slot, VP_Y, w_slot, VP_H, numero_desenho=i_d + 1,
                )
                escs_d.append(esc_d)
                if det.get("notas"):
                    notas_det.append(f"{det['id']}: {det['notas']}")

            esc_lbl = f"1:{escs_d[0]}" if len(set(escs_d)) == 1 else "INDICADA"
            pr["escala"] = esc_lbl
            _desenhar_moldura_e_carimbo(
                ctx, pr["codigo"], pr["disciplina"], pr["titulo"], esc_lbl, idx_f, total_folhas, pav_nome,
                chave_legenda="DETALHES", notas_extra=notas_det,
                escala_grafica_den=escs_d[0] if len(set(escs_d)) == 1 else None,
                mini_planta_dados=dados, amb_destaque_mini=par_d[0].get("ambiente_ref") if len(par_d) == 1 else None,
            )

        # 15. ORC-01: QUANTITATIVOS IFC4 & ORÇAMENTO CONSOLIDADO
        elif tipo == "ORC_IFC4" and res_ifc is not None:
            _desenhar_moldura_e_carimbo(ctx, pr["codigo"], pr["disciplina"], pr["titulo"], "S/ ESCALA", idx_f, total_folhas, pav_nome, chave_legenda=None)
            linhas_qto = [[e["entidade_ifc"], e["descricao"], str(e["qtd_elem"]), f"{e['area_bruta_m2']:.2f} m²", f"{e['area_liquida_m2']:.2f} m²", f"{e['volume_m3']:.2f} m³"] for e in res_ifc.get("entidades_ifc4", [])]
            y_o = _desenhar_tabela_pdf(
                ctx, 28.0, 283.0, VP_FULL_W, "QUADRO DE QUANTITATIVOS BIM / IFC4 (QTO DA MAQUETE 3D)",
                ["ENTIDADE IFC4", "DESCRIÇÃO", "QTD.", "ÁREA BRUTA", "ÁREA LÍQUIDA", "VOLUME"],
                linhas_qto, pesos_cols=[1.2, 2.8, 0.55, 1.0, 1.0, 0.95], y_min_mm=195.0, font_pt=5.5, h_lin_mm=4.3,
            )

            todos_ins = list(res_ifc.get("insumos_bruta", []))
            if res_pag:
                todos_ins.extend(res_pag.get("insumos_acabamentos", []))
                todos_ins.extend(res_pag.get("insumos_pintura", []))
            if analise_hid and cfg_global.get("hidraulica_nbr", {}).get("incluir_no_orcamento_global", True):
                todos_ins.extend(analise_hid.get("insumos_orcamento", []))

            tot_g = sum(float(x["subtotal"]) for x in todos_ins)
            area_p_tot = max(1.0, float(res_ifc["resumo"].get("area_piso_ambientes_m2", 1.0)))
            linhas_ins = [[x["disciplina"], x["material"], x["dimensao_emb"], f"{x['qtd_comprar']} {x['unidade']}", f"R$ {x['preco_unit']:.2f}", f"R$ {x['subtotal']:.2f}"] for x in todos_ins]
            linhas_ins.append(["", "TOTAL ESTIMADO DE MATERIAIS DE OBRA", f"R$ {tot_g / area_p_tot:,.2f} / m²", "", "TOTAL:", f"R$ {tot_g:,.2f}"])
            _desenhar_tabela_pdf(
                ctx, 28.0, min(y_o, 210.0), VP_FULL_W, "ORÇAMENTO ESTIMADO CONSOLIDADO DE MATERIAIS (OBRA BRUTA + REVESTIMENTOS + PINTURA + HIDRÁULICA)",
                ["DISCIPLINA", "MATERIAL", "DIMENSÃO / EMB.", "QTD. COMPRA", "PREÇO UNIT.", "SUBTOTAL"],
                linhas_ins, pesos_cols=[1.3, 2.8, 1.4, 0.9, 0.9, 1.0], y_min_mm=62.0, font_pt=5.3, h_lin_mm=4.2,
            )

        c.showPage()

    c.save()
    return buf.getvalue(), pranchas, ctx.fonte_desc


def _desenhar_parede_paginada_box(ctx: _ContextoPranchaA3, sup: dict, vx: float, vy: float, vw: float, vh: float, numero_desenho: int = 1):
    """Desenha parede paginada multi-zona com símbolo autêntico ● → ↓, vãos descontados e título ①."""
    c = ctx.c
    poly_b = sup.get("geom_bruto")
    if poly_b is None or poly_b.is_empty:
        return
    u0, z0, u1, z1 = poly_b.bounds
    esc_d = _escolher_escala_abnt((u1 - u0) + 0.3, (z1 - z0) + 0.3, vw - 6.0, vh - 16.0)
    to_mm, _ = _criar_transformacao_vp(u0, z0, u1, z1, vx + 3.0, vy + 12.5, vw - 6.0, vh - 16.0, esc_d)

    pp = sup.get("geom_pintura")
    if pp is not None and not pp.is_empty:
        ctx.set_pena("pag_pintura")
        geoms = [pp] if pp.geom_type == "Polygon" else getattr(pp, "geoms", [])
        for gp in geoms:
            if gp.geom_type != "Polygon":
                continue
            pts = [to_mm(pt[0], pt[1]) for pt in gp.exterior.coords]
            p = c.beginPath()
            p.moveTo(pts[0][0] * mm, pts[0][1] * mm)
            for px, py in pts[1:]:
                p.lineTo(px * mm, py * mm)
            p.close()
            ctx.set_fill(0.96, 0.95, 0.99)
            c.drawPath(p, stroke=1, fill=1)
        ctx.reset_dash()

    for zc in sup.get("zonas_calc", []):
        ctx.set_pena("paginacao")
        ht = zc.get("geom_hatch")
        if ht is not None and not ht.is_empty:
            geoms = [ht] if ht.geom_type == "LineString" else getattr(ht, "geoms", [])
            for ls in geoms:
                pts = [to_mm(pt[0], pt[1]) for pt in ls.coords]
                if len(pts) >= 2:
                    c.line(pts[0][0] * mm, pts[0][1] * mm, pts[-1][0] * mm, pts[-1][1] * mm)
        ctx.set_pena("pag_zona")
        pz = zc.get("geom_poly")
        if pz is not None and not pz.is_empty:
            geoms = [pz] if pz.geom_type == "Polygon" else getattr(pz, "geoms", [])
            for gp in geoms:
                if gp.geom_type != "Polygon":
                    continue
                pts = [to_mm(pt[0], pt[1]) for pt in gp.exterior.coords]
                p = c.beginPath()
                p.moveTo(pts[0][0] * mm, pts[0][1] * mm)
                for px, py in pts[1:]:
                    p.lineTo(px * mm, py * mm)
                p.close()
                c.drawPath(p, stroke=1, fill=0)
        ox, oy = zc.get("origem_xy", (u0, z0))
        po = to_mm(ox, oy)
        _desenhar_ponto_partida_paginacao(ctx, po[0], po[1], dir_x=1.0, dir_y=1.0, rotulo=f"{zc['revestimento'][:18]} {zc['dim_peca']}")

    ctx.set_pena("esquadrias_vista")
    for ab in sup.get("geom_aberturas") or []:
        p0, p1 = to_mm(ab["u0"], ab["z0"]), to_mm(ab["u1"], ab["z1"])
        ctx.set_fill(0.95, 0.98, 1.0)
        c.rect(p0[0] * mm, p0[1] * mm, (p1[0] - p0[0]) * mm, (p1[1] - p0[1]) * mm, stroke=1, fill=1)
        c.line(p0[0] * mm, p0[1] * mm, p1[0] * mm, p1[1] * mm)
        ctx.txt(0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1]) - 0.8, ab["id"], size_pt=4.5, bold=True, align="center")

    ctx.set_pena("paredes_corte")
    pts_b = [to_mm(pt[0], pt[1]) for pt in poly_b.exterior.coords]
    p = c.beginPath()
    p.moveTo(pts_b[0][0] * mm, pts_b[0][1] * mm)
    for px, py in pts_b[1:]:
        p.lineTo(px * mm, py * mm)
    p.close()
    c.drawPath(p, stroke=1, fill=0)

    _desenhar_titulo_desenho_arquitetura(ctx, vx + 2.0, vy + 3.5, numero_desenho, f"{sup['ambiente']} — {sup['superficie']}", f"1:{esc_d}", larg_linha_mm=vw - 16.0)
    ctx.txt(vx + 10.0, vy + 0.5, f"Rev: {sup['area_revest_m2']:.2f}m² ({sup['caixas_sup']} cx) | Pint: {sup['area_pintura_m2']:.2f}m² | Rej: {sup['rejunte_kg']:.1f}kg", size_pt=4.5, max_w_mm=vw - 12.0)


def _renderizar_box_detalhe_ampliado(
    ctx: _ContextoPranchaA3,
    det: dict,
    dados: dict,
    cfg_global: dict,
    analise_ele: dict | None,
    analise_hid: dict | None,
    res_pag: dict | None,
    vx: float,
    vy: float,
    vw: float,
    vh: float,
    numero_desenho: int = 1,
    mostrar_rosa_vistas: bool = False,
) -> int:
    """Recorta vetorialmente a região `[x0, y0, x1, y1]` em escala ampliada com `clipPath()`."""
    c = ctx.c
    x0, y0, x1, y1 = float(det["x0"]), float(det["y0"]), float(det["x1"]), float(det["y1"])
    esc_den = _escolher_escala_abnt(x1 - x0, y1 - y0, vw - 8.0, vh - 16.0, escala_pref=det.get("escala", "1:25"))
    to_mm, fat = _criar_transformacao_vp(x0, y0, x1, y1, vx + 4.0, vy + 12.0, vw - 8.0, vh - 16.0, esc_den)

    c.saveState()
    clip = c.beginPath()
    clip.rect((vx + 2.0) * mm, (vy + 11.0) * mm, (vw - 4.0) * mm, (vh - 13.0) * mm)
    c.clipPath(clip, stroke=0, fill=0)

    _desenhar_planta_vetorial(
        ctx, dados, cfg_global, to_mm, fat, modo="detalhe",
        analise_ele=analise_ele, analise_hid=analise_hid, res_pag=res_pag,
        mostrar_moveis=bool(det.get("incluir_moveis", True)),
        mostrar_marmoraria=bool(det.get("incluir_marmoraria", True)),
        mostrar_eletrica=bool(det.get("incluir_eletrica", True)),
        mostrar_hidraulica=bool(det.get("incluir_hidraulica", True)),
        mostrar_paginacao_pisos=bool(det.get("incluir_paginacao", True)),
        mostrar_simbolos_vistas=mostrar_rosa_vistas, mostrar_cotas_gerais=False,
        vp_limites_mm=(vx + 2.5, vy + 11.5, vx + vw - 2.5, vy + vh - 2.5),
    )
    c.restoreState()

    # Contorno tracejado sutil do recorte + título numerado ①
    ctx.set_pena("linha_tabela")
    c.rect((vx + 2.0) * mm, (vy + 11.0) * mm, (vw - 4.0) * mm, (vh - 13.0) * mm, stroke=1, fill=0)
    tit_full = f"{det['id']} — {det['titulo']}" if not det["titulo"].upper().startswith("PLANTA") else det["titulo"]
    _desenhar_titulo_desenho_arquitetura(ctx, vx + 2.0, vy + 2.0, numero_desenho, tit_full, f"1:{esc_den}", larg_linha_mm=vw - 16.0)
    return esc_den


# ==============================================================================
# PRÉVIA 2D PLOTLY DAS CHAMADAS DE DETALHE SOBRE A PLANTA BAIXA
# ==============================================================================

def criar_figura_chamadas_detalhe_2d(dados: dict) -> go.Figure:
    fig = go.Figure()
    wx, wy = [], []
    for w in dados.get("paredes", []):
        wx.extend([w["x1"], w["x2"], None])
        wy.extend([w["y1"], w["y2"], None])
    if wx:
        fig.add_trace(go.Scatter(x=wx, y=wy, mode="lines", line=dict(color="#e2e8f0", width=1.8), name="Paredes", hoverinfo="skip"))

    for amb in dados.get("ambientes", []):
        fig.add_trace(go.Scatter(x=[amb["cx"]], y=[amb["cy"]], mode="text", text=[amb["nome"]], textfont=dict(color="#94a3b8", size=9.5), showlegend=False, hoverinfo="skip"))

    for det in dados.get("detalhes_executivo", []):
        if not det.get("ativo", True):
            continue
        x0, y0, x1, y1 = float(det["x0"]), float(det["y0"]), float(det["x1"]), float(det["y1"])
        fig.add_trace(
            go.Scatter(
                x=[x0, x1, x1, x0, x0], y=[y0, y0, y1, y1, y0],
                mode="lines", fill="toself",
                fillcolor="rgba(244, 63, 94, 0.16)",
                line=dict(color="#f43f5e", width=2.4, dash="dash"),
                name=f"{det['id']} ({det['escala']}) — {det['titulo']}",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=[x1], y=[y1], mode="markers+text",
                marker=dict(size=10, color="#f43f5e"),
                text=[f"<b>{det['id']}</b> ({det['escala']})"],
                textposition="top right",
                textfont=dict(color="#fda4af", size=10),
                showlegend=False,
            )
        )

    fig.update_layout(
        plot_bgcolor="#1e293b", paper_bgcolor="#0f172a", font=dict(color="#f8fafc"),
        xaxis=dict(scaleanchor="y", scaleratio=1, gridcolor="#334155", title="X (m)"),
        yaxis=dict(gridcolor="#334155", title="Y (m)"),
        margin=dict(l=12, r=12, t=25, b=12), height=420,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, x=0),
    )
    return fig
