"""
Motor de Pranchas A3 Executivas (PDF Vetorial ABNT) para:
  - Folha EL-RCP-01: Planta Baixa Refletida de Teto (RCP) em escala arquitetônica real,
    com paredes/mobiliário em cinza fraco, destaque para gesso/sancas, luminárias (incluindo
    Ventilador de Teto e Refletores), todos os interruptores e ligações curvas (Simples, Série,
    Three-Way e Four-Way), legenda gráfica vetorial e carimbo White-Label;
  - Folha EL-RCP-02(+): Quadro de Comandos & Ligações de Iluminação + Especificação de Luminárias
    + Notas Técnicas NBR 5410.
  - Integração transparente com o Caderno Executivo PDF (A3) existente via mesclagem `pypdf`/`PyPDF2`
    e fallback nativo via ReportLab `Canvas.save` (zero perda das pranchas já existentes).
"""

from datetime import datetime
import io
import math
from typing import Any

from core import escritorio_config as ecfg
from motores import motor_planta_refletida_teto as mrcp


ESCALAS_PADRAO_RCP = [
    "Auto (Melhor Escala ABNT)",
    "1:20", "1:25", "1:50", "1:75", "1:100", "1:125", "1:150", "1:200", "1:250",
]
ESCALAS_DETALHE_AMB = ["1:25", "1:20", "1:50", "Auto (Melhor Escala ABNT)"]

_CORES_TECLA_HEX_PDF = [
    "#b45309",  # a - âmbar escuro (alta leitura em papel branco)
    "#0369a1",  # b - azul técnico
    "#be185d",  # c - magenta escuro
    "#047857",  # d - verde esmeralda
    "#c2410c",  # e - laranja queimado
    "#6d28d9",  # f - roxo técnico
    "#0e7490",  # g - ciano escuro
    "#4d7c0f",  # h - verde oliva
    "#b91c1c",  # i - carmesim
    "#1d4ed8",  # j - azul royal
]


def _cor_tecla_pdf(tecla: str) -> str:
    if not tecla:
        return "#be185d"
    ch = str(tecla).strip().lower()[0]
    return _CORES_TECLA_HEX_PDF[abs(ord(ch) - 97) % len(_CORES_TECLA_HEX_PDF)]


def _hex_to_rl_color(hex_str: str):
    from reportlab.lib import colors
    try:
        return colors.HexColor(hex_str)
    except Exception:
        return colors.HexColor("#1e3a5f")


def _escolher_escala_abnt(larg_m: float, alt_m: float, area_w_mm: float, area_h_mm: float, escala_pref: str) -> int:
    """Retorna o denominador da escala ABNT NBR 6492 (ex.: 25, 50, 75, 100, 125) maximizando o aproveitamento sem sobras."""
    if escala_pref and ":" in str(escala_pref):
        try:
            den = int(str(escala_pref).split(":")[1].strip())
            if den >= 5:
                return den
        except Exception:
            pass

    larg_mm = max(500.0, float(larg_m) * 1000.0)
    alt_mm = max(500.0, float(alt_m) * 1000.0)
    den_min = max(larg_mm / max(20.0, area_w_mm * 0.95), alt_mm / max(20.0, area_h_mm * 0.95))
    for cand in (10, 20, 25, 50, 75, 100, 125, 150, 200, 250, 300, 500):
        if cand >= den_min:
            return cand
    return max(50, int(math.ceil(den_min / 50.0) * 50))


def _otimizar_escala_e_rotacao_abnt(
    larg_m: float,
    alt_m: float,
    area_w_mm: float,
    area_h_mm: float,
    escala_pref: str,
    permitir_rot90: bool = True,
) -> tuple[int, bool]:
    """Escolhe a melhor escala ABNT e verifica se rotacionar em 90° elimina sobras de espaço na folha A3."""
    den_0 = _escolher_escala_abnt(larg_m, alt_m, area_w_mm, area_h_mm, escala_pref)
    if (not permitir_rot90) or (escala_pref and ":" in str(escala_pref)):
        return den_0, False
    den_90 = _escolher_escala_abnt(alt_m, larg_m, area_w_mm, area_h_mm, escala_pref)
    if den_90 < den_0:
        return den_90, True
    return den_0, False


def _resolver_folha_rcp_dinamica(
    w_m: float,
    h_m: float,
    escala_pref: str,
    cfg_global: dict,
    permitir_rot90: bool = True,
    margem_dir_mm: float = 113.0,
    margem_vert_mm: float = 34.0,
) -> tuple[str, int, bool]:
    """Resolve `(formato_folha, escala_den, rot90)` respeitando `modo_ajuste_folha` (A3 ➔ A2 ➔ A1 ➔ A0)."""
    try:
        from catalogos import catalogo_caderno_a3 as _ca3
        bloco = _ca3.garantir_cfg_caderno_a3(cfg_global or {})
        sel = bloco["selecao"]
        fmt_base = str(sel.get("formato_folha_base", "A3")).upper()
        modo = str(sel.get("modo_ajuste_folha", _ca3.MODOS_AJUSTE_FOLHA[0]))
        fit = _ca3.resolver_folha_e_escala_abnt(
            w_m, h_m,
            escala_pref=escala_pref,
            modo_ajuste=modo,
            formato_base=fmt_base,
            com_legenda=True,
            reserva_rodape_mm=max(12.0, margem_vert_mm - 20.0),
            permitir_rot90=permitir_rot90,
            folga_m=1.2,
        )
        return str(fit["formato"]), int(fit["escala_den"]), bool(fit["rot90"])
    except Exception:
        den, r90 = _otimizar_escala_e_rotacao_abnt(w_m, h_m, 420.0 - 35.0 - margem_dir_mm, 297.0 - 20.0 - margem_vert_mm, escala_pref, permitir_rot90=permitir_rot90)
        return "A3", den, r90


def _desenhar_moldura_e_carimbo_a3(
    c,
    cfg_global: dict,
    titulo_prancha: str,
    codigo_prancha: str,
    escala_txt: str,
    subtitulo: str = "",
    formato_folha: str = "A3",
) -> tuple[float, float, float, float, float, float]:
    """
    Desenha moldura ABNT (A3, A2, A1 ou A0 Paisagem) e carimbo técnico White-Label no canto inferior direito.
    Retorna `(x_util_0, y_util_0, x_util_1, y_util_1, x_carimbo_0, y_carimbo_top)` em pontos ReportLab.
    """
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A3, landscape
    from reportlab.lib.units import mm
    from reportlab.lib.utils import ImageReader

    _dims_abnt = {"A3": (420.0, 297.0), "A2": (594.0, 420.0), "A1": (841.0, 594.0), "A0": (1189.0, 841.0)}
    cod_fmt = str(formato_folha or "A3").strip().upper()
    if cod_fmt in _dims_abnt:
        W, H = _dims_abnt[cod_fmt][0] * mm, _dims_abnt[cod_fmt][1] * mm
    else:
        cod_fmt = "A3"
        W, H = landscape(A3)
    c.setPageSize((W, H))
    esc = ecfg.normalizar_cfg_escritorio(cfg_global)
    cor_pri = _hex_to_rl_color(esc.get("cor_primaria", "#1e3a5f"))
    cor_dest = _hex_to_rl_color(esc.get("cor_destaque", "#0284c7"))

    ml, mr, mt, mb = 25 * mm, 10 * mm, 10 * mm, 10 * mm
    x0, y0 = ml, mb
    x1, y1 = W - mr, H - mt

    # Fundo branco limpo e moldura ABNT
    c.saveState()
    c.setFillColor(colors.white)
    c.rect(0, 0, W, H, fill=1, stroke=0)

    c.setStrokeColor(colors.HexColor("#0f172a"))
    c.setLineWidth(1.5)
    c.rect(x0, y0, x1 - x0, y1 - y0, fill=0, stroke=1)
    c.setLineWidth(0.4)
    c.setStrokeColor(colors.HexColor("#94a3b8"))
    c.rect(x0 - 2.2 * mm, y0 - 2.2 * mm, (x1 - x0) + 4.4 * mm, (y1 - y0) + 4.4 * mm, fill=0, stroke=1)

    # Carimbo técnico ABNT (105 mm largura × 56 mm altura no canto inferior direito)
    car_w = 105 * mm
    car_h = 56 * mm
    cx0 = x1 - car_w
    cy0 = y0
    cy_top = cy0 + car_h

    # Cabeçalho colorido do carimbo
    hdr_h = 14 * mm
    c.setFillColor(cor_pri)
    c.rect(cx0, cy_top - hdr_h, car_w, hdr_h, fill=1, stroke=0)
    c.setFillColor(cor_dest)
    c.rect(cx0, cy_top - hdr_h, 2.5 * mm, hdr_h, fill=1, stroke=0)

    # Logo opcional no cabeçalho do carimbo
    logo_bytes = ecfg.obter_logo_bytes(esc)
    txt_x = cx0 + 4.5 * mm
    if logo_bytes:
        try:
            img_r = ImageReader(io.BytesIO(logo_bytes))
            c.setFillColor(colors.white)
            c.roundRect(cx0 + 4.0 * mm, cy_top - hdr_h + 2.0 * mm, 16 * mm, hdr_h - 4.0 * mm, 1.5, fill=1, stroke=0)
            c.drawImage(img_r, cx0 + 4.5 * mm, cy_top - hdr_h + 2.3 * mm, width=15 * mm, height=hdr_h - 4.6 * mm, preserveAspectRatio=True, anchor="c", mask="auto")
            txt_x = cx0 + 21.5 * mm
        except Exception:
            pass

    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 8.5)
    c.drawString(txt_x, cy_top - 5.5 * mm, str(esc.get("nome_escritorio") or "Escritório de Arquitetura")[:42])
    c.setFont("Helvetica", 6.5)
    c.drawString(txt_x, cy_top - 9.2 * mm, f"{esc.get('responsavel', '')} • {esc.get('registro_cau', '')}"[:54])
    c.drawString(txt_x, cy_top - 12.2 * mm, f"{esc.get('telefone', '')}  |  {esc.get('email', '')}"[:54])

    # Grade interna do carimbo
    c.setStrokeColor(colors.HexColor("#334155"))
    c.setLineWidth(0.9)
    c.rect(cx0, cy0, car_w, car_h, fill=0, stroke=1)
    c.setLineWidth(0.45)

    y_r1 = cy_top - hdr_h - 11 * mm
    y_r2 = y_r1 - 11 * mm
    y_r3 = y_r2 - 10 * mm
    for yr in (cy_top - hdr_h, y_r1, y_r2, y_r3):
        c.line(cx0, yr, x1, yr)

    # Divisórias verticais nas linhas inferiores
    x_m1 = cx0 + 52 * mm
    x_m2 = cx0 + 78 * mm
    c.line(x_m1, y_r2, x_m1, y_r1)
    c.line(x_m1, cy0, x_m1, y_r3)
    c.line(x_m2, cy0, x_m2, y_r3)

    def _campo(lx, ly_top, rotulo, valor, bold=False, fs=7.5):
        c.setFillColor(colors.HexColor("#64748b"))
        c.setFont("Helvetica-Bold", 5.2)
        c.drawString(lx + 1.8 * mm, ly_top - 3.0 * mm, rotulo.upper())
        c.setFillColor(colors.HexColor("#0f172a"))
        c.setFont("Helvetica-Bold" if bold else "Helvetica", fs)
        c.drawString(lx + 1.8 * mm, ly_top - 7.6 * mm, str(valor or "-")[:62])

    _campo(cx0, cy_top - hdr_h, "Prancha / Conteúdo", titulo_prancha, bold=True, fs=7.8)
    _campo(cx0, y_r1, "Projeto / Obra", esc.get("obra", "Projeto Executivo"), bold=True, fs=7.0)
    _campo(x_m1, y_r1, "Cliente", esc.get("cliente", ""), bold=False, fs=7.0)
    _campo(cx0, y_r2, "Endereço / Localização", f"{esc.get('endereco_obra', '')}  {('• ' + subtitulo) if subtitulo else ''}", bold=False, fs=6.6)
    _campo(cx0, y_r3, "Fase / Data", f"{esc.get('fase_projeto', 'Executivo')} • {datetime.now().strftime('%d/%m/%Y')}", bold=False, fs=6.6)
    _campo(x_m1, y_r3, "Escala / Rev.", f"{escala_txt}  |  {esc.get('revisao_atual', 'R00')}", bold=True, fs=7.0)

    # Box destaque do código da prancha
    c.setFillColor(colors.HexColor("#f1f5f9"))
    c.rect(x_m2, cy0, x1 - x_m2, y_r3 - cy0, fill=1, stroke=1)
    c.setFillColor(colors.HexColor("#64748b"))
    c.setFont("Helvetica-Bold", 5.2)
    c.drawCentredString(0.5 * (x_m2 + x1), y_r3 - 3.0 * mm, "PRANCHA")
    c.setFillColor(cor_pri)
    c.setFont("Helvetica-Bold", 10.5)
    c.drawCentredString(0.5 * (x_m2 + x1), cy0 + 2.4 * mm, codigo_prancha)

    c.restoreState()
    return x0, y0, x1, y1, cx0, cy_top



def _desenhar_linhas_gesso_hierarquia_pdf(c, lt: dict, px_fn, py_fn) -> bool:
    """
    Desenha o gesso em planta refletida de teto obedecendo rigorosamente à hierarquia de penas ABNT:
      1) Gesso Mais Alto (`linhas_gesso_alto`): linha cheia FINA (0.50 pt, cinza-azulado);
      2) Gesso Intermediário (`linhas_gesso_medio`): linha cheia MÉDIA (1.05 pt, azul técnico);
      3) Projeções Ocultas (`linhas_projecao`): linha TRACEJADA BEM FINA (0.42 pt, vermelho técnico);
      4) Gesso Mais Baixo (`linhas_gesso_baixo`): linha cheia GROSSA/FORTE (1.75 pt, azul escuro) por cima!
    """
    from reportlab.lib import colors
    desenhou = False
    c.saveState()
    c.setStrokeColor(colors.HexColor("#64748b"))
    c.setLineWidth(0.50)
    for p1, p2 in lt.get("linhas_gesso_alto") or []:
        c.line(px_fn(p1[0]), py_fn(p1[1]), px_fn(p2[0]), py_fn(p2[1]))
        desenhou = True
    c.setStrokeColor(colors.HexColor("#0369a1"))
    c.setLineWidth(1.05)
    for p1, p2 in lt.get("linhas_gesso_medio") or []:
        c.line(px_fn(p1[0]), py_fn(p1[1]), px_fn(p2[0]), py_fn(p2[1]))
        desenhou = True
    c.setStrokeColor(colors.HexColor("#dc2626"))
    c.setLineWidth(0.42)
    c.setDash(2.4, 1.6)
    for p1, p2 in lt.get("linhas_projecao") or []:
        c.line(px_fn(p1[0]), py_fn(p1[1]), px_fn(p2[0]), py_fn(p2[1]))
        desenhou = True
    c.setDash()
    c.setStrokeColor(colors.HexColor("#1e3a8a"))
    c.setLineWidth(1.75)
    c.setLineCap(1)
    for p1, p2 in lt.get("linhas_gesso_baixo") or []:
        c.line(px_fn(p1[0]), py_fn(p1[1]), px_fn(p2[0]), py_fn(p2[1]))
        desenhou = True
    c.restoreState()
    return desenhou


def _desenhar_simbolo_luminaria_pdf(c, sub: str, x: float, y: float, rot_deg: float, comp_pt: float = 14.0, cor_borda=None):
    from reportlab.lib import colors
    cor_b = cor_borda or colors.HexColor("#b45309")
    cor_fill = colors.HexColor("#fef08a")

    c.saveState()
    c.translate(x, y)
    c.rotate(float(rot_deg or 0.0))

    if sub == "ventilador_teto":
        c.setStrokeColor(colors.HexColor("#0284c7"))
        c.setFillColor(colors.HexColor("#e0f2fe"))
        c.setLineWidth(0.75)
        for a_d in (0, 120, 240):
            c.saveState()
            c.rotate(a_d)
            c.roundRect(-1.8, 2.5, 3.6, 10.5, 1.2, fill=1, stroke=1)
            c.restoreState()
        c.setStrokeColor(cor_b)
        c.setFillColor(cor_fill)
        c.setLineWidth(1.0)
        c.circle(0, 0, 4.2, fill=1, stroke=1)
    elif sub == "exaustor_banheiro":
        s_ex = 5.0
        c.setStrokeColor(colors.HexColor("#0e7490"))
        c.setFillColor(colors.HexColor("#cffafe"))
        c.setLineWidth(0.95)
        c.rect(-s_ex, -s_ex, 2 * s_ex, 2 * s_ex, fill=1, stroke=1)
        c.circle(0, 0, 3.4, fill=0, stroke=1)
        c.setLineWidth(0.75)
        for a_d in (45, 135, 225, 315):
            rad_e = math.radians(a_d)
            c.line(0, 0, 3.3 * math.cos(rad_e), 3.3 * math.sin(rad_e))
    elif sub == "refletor_quintal":
        # Cone de iluminação
        c.setStrokeColor(colors.HexColor("#d97706"))
        c.setLineWidth(0.6)
        c.setDash(2, 1.5)
        c.line(0, 0, 13.0, -5.5)
        c.line(0, 0, 13.0, 5.5)
        c.line(13.0, -5.5, 13.0, 5.5)
        c.setDash()
        c.setFillColor(colors.HexColor("#f59e0b"))
        c.setStrokeColor(colors.HexColor("#78350f"))
        c.setLineWidth(0.9)
        c.rect(-3.8, -2.8, 7.6, 5.6, fill=1, stroke=1)
    elif sub == "trilho_magnetico":
        hl = max(6.0, comp_pt * 0.5)
        c.setStrokeColor(colors.HexColor("#1e293b"))
        c.setLineWidth(3.0)
        c.line(-hl, 0, hl, 0)
        c.setStrokeColor(colors.HexColor("#94a3b8"))
        c.setLineWidth(0.9)
        c.setDash(2.2, 1.4)
        c.line(-hl, 0, hl, 0)
        c.setDash()
    elif sub == "linear":
        hl = max(6.0, comp_pt * 0.5)
        c.setStrokeColor(colors.HexColor("#d97706"))
        c.setLineWidth(2.4)
        c.line(-hl, 0, hl, 0)
        c.setStrokeColor(colors.HexColor("#fef08a"))
        c.setLineWidth(0.9)
        c.line(-hl, 0, hl, 0)
    elif sub == "plafon":
        s = 5.2
        c.setStrokeColor(cor_b)
        c.setFillColor(cor_fill)
        c.setLineWidth(1.0)
        c.rect(-s, -s, 2 * s, 2 * s, fill=1, stroke=1)
        c.setFillColor(cor_b)
        c.circle(0, 0, 1.7, fill=1, stroke=0)
    elif sub == "pendente":
        c.setStrokeColor(cor_b)
        c.setFillColor(cor_fill)
        c.setLineWidth(1.0)
        c.circle(0, 0, 4.8, fill=1, stroke=1)
        c.circle(0, 0, 2.2, fill=0, stroke=1)
    elif sub == "arandela":
        c.setStrokeColor(cor_b)
        c.setFillColor(cor_fill)
        c.setLineWidth(0.9)
        c.wedge(-4.5, -4.5, 4.5, 4.5, -90, 180, fill=1, stroke=1)
    else:  # spot
        r = 4.2
        c.setStrokeColor(cor_b)
        c.setFillColor(cor_fill)
        c.setLineWidth(0.95)
        c.circle(0, 0, r, fill=1, stroke=1)
        c.setLineWidth(0.6)
        c.line(-r, 0, r, 0)
        c.line(0, -r, 0, r)

    c.restoreState()




# ==============================================================================
# GERENCIADOR DE ANTI-SOBREPOSIÇÃO (PONTOS PDF), PERTENCIMENTO ESTRITO A AMBIENTE
# E CADEIAS DE COTAS LIMPAS (ZERO TEXTOS EMPILHADOS / ZERO VAZAMENTO DE PAREDES)
# ==============================================================================

class _ColisorPtPDF:
    """Controla caixas ocupadas em pontos ReportLab `(x0, y0, x1, y1)` e aloca posições livres."""

    def __init__(self, limites_pt: tuple[float, float, float, float] | None = None):
        self.caixas: list[tuple[float, float, float, float]] = []
        self.limites = limites_pt

    def registrar(self, x0: float, y0: float, x1: float, y1: float) -> None:
        self.caixas.append((min(float(x0), float(x1)), min(float(y0), float(y1)), max(float(x0), float(x1)), max(float(y0), float(y1))))

    def registrar_centro(self, cx: float, cy: float, w: float, h: float) -> None:
        self.registrar(cx - 0.5 * w, cy - 0.5 * h, cx + 0.5 * w, cy + 0.5 * h)

    def _dentro(self, x0: float, y0: float, x1: float, y1: float) -> bool:
        if self.limites is None:
            return True
        lx0, ly0, lx1, ly1 = self.limites
        return (x0 >= lx0) and (x1 <= lx1) and (y0 >= ly0) and (y1 <= ly1)

    def livre(self, x0: float, y0: float, x1: float, y1: float, pad: float = 1.4, checar_lim: bool = True) -> bool:
        if checar_lim and not self._dentro(x0, y0, x1, y1):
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
        pad: float = 1.4,
        passo: float = 5.5,
        max_aneis: int = 20,
        prefer_offsets: list[tuple[float, float]] | None = None,
    ) -> tuple[float, float, bool]:
        hw, hh = 0.5 * w, 0.5 * h
        if prefer_offsets:
            for ox, oy in prefer_offsets:
                tx, ty = cx + ox, cy + oy
                if self.livre(tx - hw, ty - hh, tx + hw, ty + hh, pad=pad):
                    self.registrar(tx - hw, ty - hh, tx + hw, ty + hh)
                    return tx, ty, (math.hypot(tx - cx, ty - cy) > max(7.0, 0.55 * min(w, h)))

        if self.livre(cx - hw, cy - hh, cx + hw, cy + hh, pad=pad):
            self.registrar(cx - hw, cy - hh, cx + hw, cy + hh)
            return cx, cy, False

        angulos = [k * (2.0 * math.pi / 16.0) for k in range(16)]
        for anel in range(1, max_aneis + 1):
            r = anel * passo
            for ang in angulos:
                tx = cx + r * math.cos(ang)
                ty = cy + r * math.sin(ang)
                if self.livre(tx - hw, ty - hh, tx + hw, ty + hh, pad=pad):
                    self.registrar(tx - hw, ty - hh, tx + hw, ty + hh)
                    return tx, ty, (math.hypot(tx - cx, ty - cy) > 6.5)

        # Fallback dentro dos limites
        tx, ty = cx, cy
        if self.limites is not None:
            lx0, ly0, lx1, ly1 = self.limites
            tx = max(lx0 + hw, min(lx1 - hw, tx))
            ty = max(ly0 + hh, min(ly1 - hh, ty))
        self.registrar(tx - hw, ty - hh, tx + hw, ty + hh)
        return tx, ty, (math.hypot(tx - cx, ty - cy) > 6.5)


def _desenhar_label_pt_livre(
    c,
    colisor: _ColisorPtPDF,
    ax: float,
    ay: float,
    linhas: list[tuple[str, str, float, str]],
    prefer_offsets: list[tuple[float, float]] | None = None,
    cor_leader: str = "#64748b",
    pad_box: float = 1.6,
) -> tuple[float, float]:
    """
    Desenha um bloco de 1 ou 2 linhas de texto (cada item = `(texto, fonte, size_pt, cor_hex)`)
    em posição 100% livre de colisões com halo branco opaco e linha de chamada fina se deslocado.
    """
    from reportlab.lib import colors
    from reportlab.pdfbase import pdfmetrics

    linhas_ok = [(str(t), f, float(sz), col) for t, f, sz, col in linhas if str(t or "").strip()]
    if not linhas_ok:
        return ax, ay

    w_max = max(pdfmetrics.stringWidth(t, f, sz) for t, f, sz, _ in linhas_ok) + 3.2
    alt_l = [sz + 1.6 for _, _, sz, _ in linhas_ok]
    h_tot = sum(alt_l) + 1.6

    prefs = prefer_offsets if prefer_offsets is not None else [
        (0.5 * w_max + 5.5, 2.5),
        (-0.5 * w_max - 5.5, 2.5),
        (0.5 * w_max + 5.5, -3.5),
        (-0.5 * w_max - 5.5, -3.5),
        (0.0, 0.5 * h_tot + 5.5),
        (0.0, -0.5 * h_tot - 5.5),
    ]
    tx, ty, desl = colisor.alocar(ax, ay, w_max, h_tot, pad=pad_box, passo=5.0, max_aneis=22, prefer_offsets=prefs)

    c.saveState()
    if desl and math.hypot(tx - ax, ty - ay) > 6.5:
        c.setStrokeColor(colors.HexColor(cor_leader))
        c.setLineWidth(0.38)
        c.setDash()
        c.line(ax, ay, tx, ty)
        c.setFillColor(colors.HexColor(cor_leader))
        c.circle(ax, ay, 1.1, fill=1, stroke=0)

    # Halo branco opaco (limpa linhas de fundo sob o texto)
    c.setFillColor(colors.white)
    c.rect(tx - 0.5 * w_max - 0.8, ty - 0.5 * h_tot - 0.6, w_max + 1.6, h_tot + 1.2, fill=1, stroke=0)

    y_cur = ty + 0.5 * h_tot - 1.0
    for (txt, fnt, sz, cor_h), hl in zip(linhas_ok, alt_l):
        y_cur -= sz
        c.setFont(fnt, sz)
        c.setFillColor(colors.HexColor(cor_h))
        c.drawCentredString(tx, y_cur, txt)
        y_cur -= (hl - sz)
    c.restoreState()
    return tx, ty


def _pertence_ao_ambiente_estrito(
    item: dict,
    amb: dict,
    x_key: str = "cx",
    y_key: str = "cy",
    tol_sem_amb: float = 0.10,
) -> bool:
    """
    Evita vazamento de tomadas/hidráulica/luminárias de ambientes vizinhos através de paredes de 15 cm:
      - Se o item já possui `ambiente` preenchido, pertence ESTRITAMENTE a esse ambiente!
      - Somente se `ambiente` estiver vazio/nulo usa proximidade geométrica curta (`tol_sem_amb = 10 cm`).
    """
    if not isinstance(item, dict):
        return False
    amb_nome = str(amb.get("nome") or "").strip()
    amb_item = str(item.get("ambiente") or "").strip()
    if amb_item and amb_item.upper() not in ("_NONE_", "NONE", "GERAL", "SEM AMBIENTE"):
        return amb_item == amb_nome
    px_v = float(item.get(x_key, item.get("x", 0.0)))
    py_v = float(item.get(y_key, item.get("y", 0.0)))
    return _ponto_no_ambiente(px_v, py_v, amb, tol=tol_sem_amb)


def _desenhar_cadeia_cotas_h_pt(
    c,
    coords_m: list[float],
    x_min_m: float,
    x_max_m: float,
    px_fn,
    y_pt: float,
    cor,
    txt_off_y: float = 2.5,
    min_gap_m: float = 0.06,
    min_gap_pt: float = 13.0,
) -> None:
    """Desenha cadeia horizontal de cotas limpa, mesclando pontos muito próximos e alternando alturas em trechos curtos."""
    brutos = sorted(x for x in coords_m if (x_min_m + min_gap_m) < x < (x_max_m - min_gap_m))
    filtrados = [x_min_m]
    for xv in brutos:
        if (xv - filtrados[-1]) >= min_gap_m and abs(px_fn(xv) - px_fn(filtrados[-1])) >= min_gap_pt:
            filtrados.append(xv)
    if (x_max_m - filtrados[-1]) < min_gap_m and len(filtrados) > 1:
        filtrados[-1] = x_max_m
    elif abs(x_max_m - filtrados[-1]) >= 0.02:
        filtrados.append(x_max_m)

    for k in range(len(filtrados) - 1):
        xa, xb = px_fn(filtrados[k]), px_fn(filtrados[k + 1])
        dist_m = filtrados[k + 1] - filtrados[k]
        if dist_m < 0.03 or abs(xb - xa) < 3.0:
            continue
        off_cur = txt_off_y if (abs(xb - xa) >= 22.0 or (k % 2 == 0)) else (-txt_off_y - 5.2)
        _cota_h_pdf(c, xa, xb, y_pt, f"{dist_m:.2f}", cor, off_cur)


def _desenhar_cadeia_cotas_v_pt(
    c,
    coords_m: list[float],
    y_min_m: float,
    y_max_m: float,
    py_fn,
    x_pt: float,
    cor,
    lado: str = "esq",
    min_gap_m: float = 0.06,
    min_gap_pt: float = 11.0,
) -> None:
    """Desenha cadeia vertical de cotas limpa, evitando empilhamento de números em trechos curtos."""
    brutos = sorted(y for y in coords_m if (y_min_m + min_gap_m) < y < (y_max_m - min_gap_m))
    filtrados = [y_min_m]
    for yv in brutos:
        if (yv - filtrados[-1]) >= min_gap_m and abs(py_fn(yv) - py_fn(filtrados[-1])) >= min_gap_pt:
            filtrados.append(yv)
    if (y_max_m - filtrados[-1]) < min_gap_m and len(filtrados) > 1:
        filtrados[-1] = y_max_m
    elif abs(y_max_m - filtrados[-1]) >= 0.02:
        filtrados.append(y_max_m)

    for k in range(len(filtrados) - 1):
        ya, yb = py_fn(filtrados[k]), py_fn(filtrados[k + 1])
        dist_m = filtrados[k + 1] - filtrados[k]
        if dist_m < 0.03 or abs(yb - ya) < 3.0:
            continue
        _cota_v_pdf(c, x_pt, ya, yb, f"{dist_m:.2f}", cor, lado=lado)





def _calcular_cota_teto_ambiente_rcp(amb: dict, cfg_global: dict) -> tuple[float, str]:
    """
    Retorna `(z_teto_m, tipo_teto)` para qualquer ambiente:
      - `tem_gesso=True`  -> cota real do forro de gesso (`nivel_piso + altura_gesso`)
      - `tem_gesso=False` -> cota da laje superior (`nivel_laje_sup`) ou teto/cobertura aparente.
    """
    z_piso = float(amb.get("nivel_piso", cfg_global.get("nivel_piso_base", 0.0)) or 0.0)
    if amb.get("tem_gesso", True):
        return round(z_piso + float(amb.get("altura_gesso", 2.70) or 2.70), 3), "forro"
    z_laje = float(cfg_global.get("nivel_laje_sup", 2.90) or 2.90)
    tipo_t = "laje" if cfg_global.get("tem_laje_sup", True) else "teto"
    return round(max(z_piso + 2.20, z_laje), 3), tipo_t


def _classificar_tier_altura_rcp(z_val: float, z_min: float, z_max: float) -> str:
    """
    Classifica uma cota de teto/forro/gesso na convenção RCP (olhando de baixo para cima):
      - `baixo` (mais próximo do observador) -> linha cheia GROSSA/FORTE
      - `medio` (nível intermediário)        -> linha cheia MÉDIA
      - `alto`  (mais distante/laje)         -> linha cheia FINA
    """
    span = float(z_max) - float(z_min)
    if span < 0.04:
        return "medio"
    frac = (float(z_val) - float(z_min)) / span
    if frac <= 0.34:
        return "baixo"
    if frac <= 0.72:
        return "medio"
    return "alto"


def _estilo_tier_rcp_pdf(tier: str) -> tuple[str, float, tuple[float, float, float, float]]:
    """Retorna `(cor_stroke_hex, line_width_pt, fill_rgba_suave)` — SEMPRE LINHA CHEIA p/ tetos visíveis."""
    if tier == "baixo":
        return "#1e3a8a", 1.55, (0.84, 0.92, 0.99, 0.24)
    if tier == "medio":
        return "#0369a1", 1.05, (0.90, 0.97, 1.00, 0.18)
    return "#475569", 0.65, (0.95, 0.97, 0.99, 0.12)


def _desenhar_tetos_e_gessos_rcp_pdf(
    c,
    dados: dict,
    cfg_global: dict,
    tx_fn,
    ty_fn,
    pt_por_m: float,
    amb_unico: dict | None = None,
) -> None:
    """
    Renderiza TODOS os tetos, lajes, forros de gesso, variações de altura e peças de gesso
    seguindo rigorosamente os critérios gráficos unificados de Planta Refletida de Teto (RCP):
      1. Todo teto/forro/laje visível usa LINHA CONTÍNUA (CHEIA) — nunca tracejada;
      2. Espessura proporcional à altura (mais baixo = cheia grossa, intermediário = cheia média, mais alto = cheia fina);
      3. Toda variação de altura entre tetos vizinhos ou rebaixos aparece em LINHA CHEIA destacando o degrau;
      4. Detalhes de gesso (`gesso_complexo`) usam a mesma hierarquia contínua + LINHA TRACEJADA FINA
         exclusivamente para gessos ocultos, berços, vigas ou lajes escondidos ACIMA do forro.
    """
    from reportlab.lib import colors

    ambs_todos = [a for a in (dados.get("ambientes") or []) if isinstance(a, dict)]
    gessos_at = [g for g in (dados.get("gesso_complexo") or []) if isinstance(g, dict) and g.get("ativo", True)]

    # Coleta todas as cotas de teto do projeto para calibrar a hierarquia global de espessuras
    cotas_z: list[float] = []
    for a in ambs_todos:
        zt, _ = _calcular_cota_teto_ambiente_rcp(a, cfg_global)
        cotas_z.append(zt)
    for gs in gessos_at:
        if gs.get("altura_z") is not None:
            cotas_z.append(float(gs["altura_z"]))
        if gs.get("altura_forro_principal") is not None:
            cotas_z.append(float(gs["altura_forro_principal"]))
    if cfg_global.get("tem_laje_sup", True):
        cotas_z.append(float(cfg_global.get("nivel_laje_sup", 2.90) or 2.90))

    z_min_g = min(cotas_z) if cotas_z else 2.40
    z_max_g = max(cotas_z) if cotas_z else 3.00

    ambs_desenhar = [amb_unico] if amb_unico is not None else ambs_todos

    # 1. Laje superior / Vigas ocultas ACIMA do forro -> LINHA TRACEJADA FINA (projeção oculta)
    z_laje_sup = float(cfg_global.get("nivel_laje_sup", 2.90) or 2.90)
    if cfg_global.get("tem_laje_sup", True):
        for lj in dados.get("lajes_sup") or []:
            if not isinstance(lj, dict) or not lj.get("ativo", True):
                continue
            pts_l = lj.get("poligono") or []
            if len(pts_l) < 3:
                continue
            c.saveState()
            c.setStrokeColor(colors.HexColor("#475569"))
            c.setLineWidth(0.65)
            c.setDash()  # Contorno visível da laje superior em linha cheia fina
            pl = c.beginPath()
            pl.moveTo(tx_fn(pts_l[0][0]), ty_fn(pts_l[0][1]))
            for pt in pts_l[1:]:
                pl.lineTo(tx_fn(pt[0]), ty_fn(pt[1]))
            pl.close()
            c.drawPath(pl, stroke=1, fill=0)
            c.restoreState()

    # Vigas estruturais acima de forros de gesso aparecem como projeção tracejada fina (detalhe acima do forro)
    if dados.get("vigas"):
        c.saveState()
        for vig in dados.get("vigas") or []:
            if not isinstance(vig, dict):
                continue
            x1, y1, x2, y2 = float(vig.get("x1", 0)), float(vig.get("y1", 0)), float(vig.get("x2", 0)), float(vig.get("y2", 0))
            if amb_unico is not None and not (_ponto_no_ambiente(x1, y1, amb_unico, tol=0.30) or _ponto_no_ambiente(x2, y2, amb_unico, tol=0.30)):
                continue
            z_fundo_v = float(vig.get("altura_fundo_piso", z_laje_sup - float(vig.get("altura", 0.40))) or (z_laje_sup - 0.40))
            # Verifica se está escondida acima de algum forro de gesso mais baixo
            mvx, mvy = 0.5 * (x1 + x2), 0.5 * (y1 + y2)
            ocult_forro = any(
                a.get("tem_gesso", True) and _ponto_no_ambiente(mvx, mvy, a, tol=0.10)
                and _calcular_cota_teto_ambiente_rcp(a, cfg_global)[0] < z_fundo_v - 0.01
                for a in ambs_desenhar
            )
            if ocult_forro:
                c.setStrokeColor(colors.HexColor("#dc2626"))
                c.setLineWidth(0.45)
                c.setDash(2.6, 1.8)
            else:
                tier_v = _classificar_tier_altura_rcp(z_fundo_v, z_min_g, z_max_g)
                cor_v, lw_v, _ = _estilo_tier_rcp_pdf(tier_v)
                c.setStrokeColor(colors.HexColor(cor_v))
                c.setLineWidth(lw_v)
                c.setDash()
            c.line(tx_fn(x1), ty_fn(y1), tx_fn(x2), ty_fn(y2))
        c.setDash()
        c.restoreState()

    # 2. TODOS os tetos / forros / lajes unidos quando fisicamente integrados com a MESMA cota/tipo
    #    (ordenados do MAIS ALTO para o MAIS BAIXO -> linha cheia mais forte prevalece nos degraus de altura!)
    itens_tetos_pdf = []
    for a in ambs_desenhar:
        pts_a = a.get("poligono") or []
        if len(pts_a) < 3:
            bx0, by0, bx1, by1, pts_a = _bounds_amb_seguro(a)
        if len(pts_a) < 3:
            continue
        z_teto, tipo_t = _calcular_cota_teto_ambiente_rcp(a, cfg_global)
        tier = _classificar_tier_altura_rcp(z_teto, z_min_g, z_max_g)
        itens_tetos_pdf.append({
            "nome": str(a.get("nome") or ""),
            "cx": float(a.get("cx", 0.0)), "cy": float(a.get("cy", 0.0)),
            "poligono": [[float(pt[0]), float(pt[1])] for pt in pts_a],
            "z_teto": z_teto, "tipo_teto": tipo_t, "tier": tier, "rotulo_z": "",
        })

    usar_auto_p = bool((cfg_global.get("bioclimatico") or {}).get("integrar_abertos_auto", True))
    if amb_unico is None and len(itens_tetos_pdf) >= 2:
        try:
            from motores import motor_integracao_ambientes as _mint_pdf
            contornos_pdf, _ = _mint_pdf.unir_poligonos_teto_por_integracao(itens_tetos_pdf, dados, usar_deteccao_auto=usar_auto_p, tol_z_m=0.02)
        except Exception:
            contornos_pdf = sorted(itens_tetos_pdf, key=lambda x: -x["z_teto"])
    else:
        contornos_pdf = sorted(itens_tetos_pdf, key=lambda x: -x["z_teto"])

    for cp in contornos_pdf:
        pts_ext = cp.get("poligono") or []
        if len(pts_ext) < 3:
            continue
        cor_hex, lw_pt, fill_rgba = _estilo_tier_rcp_pdf(cp.get("tier", "medio"))
        c.saveState()
        c.setDash()  # SEMPRE LINHA CHEIA CONTÍNUA!
        c.setStrokeColor(colors.HexColor(cor_hex))
        c.setLineWidth(lw_pt)
        c.setLineJoin(1)
        if cp.get("tipo_teto") == "forro":
            c.setFillColor(colors.Color(*fill_rgba))
        else:
            c.setFillColor(colors.Color(0.96, 0.97, 0.99, alpha=0.10))
        pa_p = c.beginPath()
        pa_p.moveTo(tx_fn(pts_ext[0][0]), ty_fn(pts_ext[0][1]))
        for pt in pts_ext[1:]:
            pa_p.lineTo(tx_fn(pt[0]), ty_fn(pt[1]))
        pa_p.close()
        for furo in (cp.get("furos") or []):
            if len(furo) >= 3:
                pa_p.moveTo(tx_fn(furo[0][0]), ty_fn(furo[0][1]))
                for pt in furo[1:]:
                    pa_p.lineTo(tx_fn(pt[0]), ty_fn(pt[1]))
                pa_p.close()
        c.drawPath(pa_p, stroke=1, fill=1, fillMode=0)
        c.restoreState()

    # 3. Peças de Gesso Complexo (sancas, nichos, rasgos, molduras):
    #    - Superfícies visíveis = LINHA CHEIA por altura (`linhas_gesso_alto/medio/baixo`)
    #    - Gessos escondidos / berços / detalhes acima do forro = LINHA TRACEJADA FINA (`linhas_projecao`)
    try:
        from motores import motor_gesso_iluminacao as _mgl_pdf
    except Exception:
        _mgl_pdf = None

    amb_alvo_nm = str(amb_unico.get("nome") or "").strip() if amb_unico is not None else ""
    for gs in gessos_at:
        if amb_alvo_nm and str(gs.get("ambiente") or "").strip() != amb_alvo_nm:
            continue
        des_pdf = False
        if _mgl_pdf is not None and hasattr(_mgl_pdf, "obter_linhas_tecnicas_planta_gesso"):
            try:
                lt_p = _mgl_pdf.obter_linhas_tecnicas_planta_gesso(gs, dados)
                des_pdf = _desenhar_linhas_gesso_hierarquia_pdf(c, lt_p, tx_fn, ty_fn)
            except Exception:
                des_pdf = False
        if not des_pdf:
            z_gs = float(gs.get("altura_z", 2.50) or 2.50)
            tier_gs = _classificar_tier_altura_rcp(z_gs, z_min_g, z_max_g)
            cor_gs, lw_gs, _ = _estilo_tier_rcp_pdf(tier_gs)
            gx = tx_fn(float(gs.get("cx", 0)) - float(gs.get("largura", 2.0)) * 0.5)
            gy = ty_fn(float(gs.get("cy", 0)) - float(gs.get("comprimento", gs.get("profundidade", 2.0))) * 0.5)
            gw = float(gs.get("largura", 2.0)) * pt_por_m
            gh = float(gs.get("comprimento", gs.get("profundidade", 2.0))) * pt_por_m
            c.saveState()
            c.setDash()
            c.setStrokeColor(colors.HexColor(cor_gs))
            c.setLineWidth(lw_gs)
            c.rect(gx, gy, gw, gh, fill=0, stroke=1)
            if gs.get("tem_led_indireto", False):
                # Projeção oculta do berço/fita LED acima do gesso -> tracejada fina!
                c.setStrokeColor(colors.HexColor("#dc2626"))
                c.setLineWidth(0.45)
                c.setDash(2.4, 1.6)
                c.rect(gx + 1.8, gy + 1.8, max(2.0, gw - 3.6), max(2.0, gh - 3.6), fill=0, stroke=1)
                c.setDash()
            c.restoreState()



def desenhar_prancha_rcp_no_canvas(
    c,
    dados: dict,
    cfg_global: dict,
    opcoes_rcp_pdf: dict | None = None,
    codigo_prancha: str = "EL-RCP-01",
) -> None:
    """Desenha a Prancha A3 vetorial da Planta Baixa Refletida de Teto (RCP) no canvas ReportLab atual."""
    from reportlab.lib import colors
    from reportlab.lib.units import mm

    mrcp.normalizar_campos_rcp_iluminacao(dados)
    opt = opcoes_rcp_pdf or {}
    mostrar_mob = bool(opt.get("mostrar_mobiliario_cinza", True))
    mostrar_cmd = bool(opt.get("mostrar_comandos", True))
    escala_pref = str(opt.get("escala", "Auto (Melhor Ajuste)"))

    # Limites reais da planta (paredes + luminárias + interruptores)
    xs_all, ys_all = [], []
    for w in dados.get("paredes", []):
        xs_all.extend([float(w["x1"]), float(w["x2"])])
        ys_all.extend([float(w["y1"]), float(w["y2"])])
    for il in dados.get("iluminacao", []):
        if il.get("ativo", True):
            xs_all.append(float(il.get("cx", 0.0)))
            ys_all.append(float(il.get("cy", 0.0)))
    interruptores = mrcp.obter_interruptores_planta(dados)
    for it in interruptores:
        xs_all.append(float(it["x"]))
        ys_all.append(float(it["y"]))

    if not xs_all:
        b = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]
        xmin, ymin, xmax, ymax = float(b[0]), float(b[1]), float(b[2]), float(b[3])
    else:
        xmin, xmax = min(xs_all), max(xs_all)
        ymin, ymax = min(ys_all), max(ys_all)

    larg_m = max(1.0, xmax - xmin)
    alt_m = max(1.0, ymax - ymin)

    # Espaço disponível para o desenho à esquerda da faixa lateral (105 mm do carimbo/legenda)
    # 420 - 25 - 10 - 105 - 8 = 272 mm largura; 297 - 20 - 14 = 263 mm altura
    rot_auto = bool(opt.get("auto_rotacionar_planta_geral", True))
    fmt_rcp, den, rot90 = _resolver_folha_rcp_dinamica(larg_m, alt_m, escala_pref, cfg_global, permitir_rot90=rot_auto)
    escala_txt = f"1:{den}"

    x0, y0, x1, y1, cx0, cy_top = _desenhar_moldura_e_carimbo_a3(
        c, cfg_global,
        titulo_prancha="PLANTA BAIXA REFLETIDA DE TETO (RCP)",
        codigo_prancha=codigo_prancha,
        escala_txt=escala_txt,
        subtitulo=f"{fmt_rcp} • Forro, Luminárias & Comandos" + (" (Rot. 90°)" if rot90 else ""),
        formato_folha=fmt_rcp,
    )

    draw_x0 = x0 + 4 * mm
    draw_y0 = y0 + 10 * mm
    draw_x1 = cx0 - 4 * mm
    draw_y1 = y1 - 9 * mm

    pt_por_m = (1000.0 / float(den)) * mm
    rot90_ctx = bool(rot90)
    if rot90_ctx:
        cx_world, cy_world = 0.5 * (xmin + xmax), 0.5 * (ymin + ymax)
        cx_paper, cy_paper = 0.5 * (draw_x0 + draw_x1), 0.5 * (draw_y0 + draw_y1)
        off_x = -cx_world * pt_por_m
        off_y = -cy_world * pt_por_m
    else:
        des_w_pt = larg_m * pt_por_m
        des_h_pt = alt_m * pt_por_m
        off_x = draw_x0 + 0.5 * ((draw_x1 - draw_x0) - des_w_pt) - xmin * pt_por_m
        off_y = draw_y0 + 0.5 * ((draw_y1 - draw_y0) - des_h_pt) - ymin * pt_por_m

    def tx(xm):
        return off_x + float(xm) * pt_por_m

    def ty(ym):
        return off_y + float(ym) * pt_por_m

    c.saveState()
    c.setFillColor(colors.HexColor("#0f172a"))
    c.setFont("Helvetica-Bold", 10.5)
    suf_rot = "  •  ROT. 90° (MELHOR APROVEITAMENTO A3)" if rot90_ctx else ""
    c.drawString(draw_x0, y1 - 6.5 * mm, f"PLANTA BAIXA REFLETIDA DE TETO (RCP) — ILUMINAÇÃO, GESSO & INTERRUPTORES   [ESC. {escala_txt}]{suf_rot}")
    c.restoreState()

    if rot90_ctx:
        c.saveState()
        c.translate(cx_paper, cy_paper)
        c.rotate(90)

    # Recorte de segurança da área de desenho
    c.saveState()
    clip = c.beginPath()
    clip.rect(draw_x0 - 2 * mm, draw_y0 - 2 * mm, (draw_x1 - draw_x0) + 4 * mm, (draw_y1 - draw_y0) + 4 * mm)
    c.clipPath(clip, stroke=0, fill=0)

    # 1. Base Arquitetônica em Linhas Cinza Fracas (Paredes, Esquadrias, Mobiliário)
    if mostrar_mob:
        c.setStrokeColor(colors.HexColor("#cbd5e1"))
        c.setLineWidth(0.35)
        for m in list(dados.get("moveis", [])) + list(dados.get("humanizacao", [])):
            if not m.get("ativo", True):
                continue
            cx_m, cy_m = float(m.get("cx", 0)), float(m.get("cy", 0))
            lw = float(m.get("largura", 0.6)) * 0.5
            lp = float(m.get("profundidade", 0.6)) * 0.5
            rad = math.radians(float(m.get("rotacao_graus", 0.0)))
            cr, sr = math.cos(rad), math.sin(rad)
            pts_m = [(tx(cx_m + ux * cr - uy * sr), ty(cy_m + ux * sr + uy * cr)) for ux, uy in ((-lw, -lp), (lw, -lp), (lw, lp), (-lw, lp))]
            pth = c.beginPath()
            pth.moveTo(pts_m[0][0], pts_m[0][1])
            for pm in pts_m[1:]:
                pth.lineTo(pm[0], pm[1])
            pth.close()
            c.drawPath(pth, stroke=1, fill=0)

    c.setStrokeColor(colors.HexColor("#94a3b8"))
    c.setLineWidth(0.65)
    for w in dados.get("paredes", []):
        c.line(tx(w["x1"]), ty(w["y1"]), tx(w["x2"]), ty(w["y2"]))

    c.setStrokeColor(colors.HexColor("#94a3b8"))
    c.setLineWidth(0.9)
    c.setDash(2.5, 2.0)
    for e in dados.get("esquadrias", []):
        if not e.get("ativa", True):
            continue
        p1, p2 = e.get("p1_vao"), e.get("p2_vao")
        if p1 and p2:
            c.line(tx(p1[0]), ty(p1[1]), tx(p2[0]), ty(p2[1]))
    c.setDash()

    # 2. Tetos, Lajes, Forros de Gesso, Variações de Altura (Linhas Cheias) e Gessos Ocultos (Tracejadas)
    _desenhar_tetos_e_gessos_rcp_pdf(c, dados, cfg_global, tx, ty, pt_por_m, amb_unico=None)

    # 3. Traçados de Comando (Curvas Bézier Tracejadas: Simples / Série / 3-Way / 4-Way)
    int_map = {it["id"]: it for it in interruptores}
    ilum_ativas = [il for il in dados.get("iluminacao", []) if il.get("ativo", True)]
    ilum_map = {il["id"]: il for il in ilum_ativas}

    if mostrar_cmd:
        for il in ilum_ativas:
            tr_pai_pdf = ilum_map.get(str(il.get("trilho_id") or "")) if not mrcp.eh_trilho_magnetico(il) else None
            if tr_pai_pdf is not None and (tr_pai_pdf.get("interruptores_ids") or []):
                continue  # Retorno já chega diretamente ao Trilho Magnético Eletrificado
            cor_c = _hex_to_rl_color(_cor_tecla_pdf(il.get("tecla_comando", "")))
            tl = str(il.get("tipo_ligacao") or "")
            tag = "3W" if "Three-Way" in tl else ("4W" if "Four-Way" in tl else ("SÉRIE" if "Série" in tl else ""))
            x2, y2 = tx(il["cx"]), ty(il["cy"])

            def _desenhar_curva(xa, ya, xb, yb, lbl_tag=""):
                mx, my = 0.5 * (xa + xb), 0.5 * (ya + yb)
                dx, dy = xb - xa, yb - ya
                L = math.hypot(dx, dy) or 1.0
                off = min(22.0, L * 0.18)
                qx, qy = mx - (dy / L) * off, my + (dx / L) * off
                # Converte Bézier quadrática (xa,ya)-(qx,qy)-(xb,yb) p/ cúbica ReportLab
                c1x = xa + (2.0 / 3.0) * (qx - xa)
                c1y = ya + (2.0 / 3.0) * (qy - ya)
                c2x = xb + (2.0 / 3.0) * (qx - xb)
                c2y = yb + (2.0 / 3.0) * (qy - yb)
                c.saveState()
                c.setStrokeColor(cor_c)
                c.setLineWidth(0.9)
                c.setDash(3.5, 2.0)
                c.bezier(xa, ya, c1x, c1y, c2x, c2y, xb, yb)
                c.setDash()
                if lbl_tag:
                    bx_m = 0.25 * xa + 0.5 * qx + 0.25 * xb
                    by_m = 0.25 * ya + 0.5 * qy + 0.25 * yb
                    c.setFillColor(colors.white)
                    c.rect(bx_m - 6.5, by_m - 2.5, 13.0, 6.2, fill=1, stroke=0)
                    c.setFillColor(cor_c)
                    c.setFont("Helvetica-Bold", 5.2)
                    c.drawCentredString(bx_m, by_m - 1.2, lbl_tag)
                c.restoreState()

            ant_id = str(il.get("serie_anterior_id") or "")
            if ant_id and ant_id in ilum_map:
                ant = ilum_map[ant_id]
                _desenhar_curva(tx(ant["cx"]), ty(ant["cy"]), x2, y2, "SÉRIE" if tag == "SÉRIE" else "")
            else:
                for iid_int in (il.get("interruptores_ids") or []):
                    it_obj = int_map.get(iid_int)
                    if it_obj:
                        _desenhar_curva(tx(it_obj["x"]), ty(it_obj["y"]), x2, y2, tag)

    # 4. Símbolos de Luminárias & Interruptores primeiro; TODOS os textos passam por `_ColisorPtPDF`!
    if rot90_ctx:
        lim_rcp = (-0.5 * (draw_y1 - draw_y0) + 6, -0.5 * (draw_x1 - draw_x0) + 6, 0.5 * (draw_y1 - draw_y0) - 6, 0.5 * (draw_x1 - draw_x0) - 6)
    else:
        lim_rcp = (draw_x0 + 3, draw_y0 + 10, draw_x1 - 3, draw_y1 - 4)
    col_rcp = _ColisorPtPDF(limites_pt=lim_rcp)

    pend_lum_rcp = []
    for il in ilum_ativas:
        x_p, y_p = tx(il["cx"]), ty(il["cy"])
        sub = il.get("subtipo") or mrcp.classificar_subtipo_luminaria(il.get("modelo", ""), bool(il.get("linear", False)))
        if sub == "trilho_magnetico":
            segs_tr = mrcp.obter_segmentos_perfil_led(il)
            c.saveState()
            c.setLineCap(0)
            c.setLineJoin(0)
            for (sx1, sy1), (sx2, sy2) in segs_tr:
                c.setStrokeColor(colors.HexColor("#1e293b"))
                c.setLineWidth(3.0)
                c.line(tx(sx1), ty(sy1), tx(sx2), ty(sy2))
                c.setStrokeColor(colors.HexColor("#cbd5e1"))
                c.setLineWidth(0.9)
                c.setDash(2.4, 1.6)
                c.line(tx(sx1), ty(sy1), tx(sx2), ty(sy2))
                c.setDash()
            c.restoreState()
        elif sub == "linear" and il.get("pontos_path") and len(il["pontos_path"]) >= 2:
            segs_l = mrcp.obter_segmentos_perfil_led(il)
            c.saveState()
            c.setLineCap(1)
            c.setLineJoin(1)
            for (sx1, sy1), (sx2, sy2) in segs_l:
                c.setStrokeColor(colors.HexColor("#d97706"))
                c.setLineWidth(2.6)
                c.line(tx(sx1), ty(sy1), tx(sx2), ty(sy2))
                c.setStrokeColor(colors.HexColor("#fef08a"))
                c.setLineWidth(1.0)
                c.line(tx(sx1), ty(sy1), tx(sx2), ty(sy2))
            c.restoreState()
        else:
            comp_pt = float(il.get("comprimento_m", 1.5)) * pt_por_m
            _desenhar_simbolo_luminaria_pdf(c, sub, x_p, y_p, float(il.get("rotacao_graus", 0.0)), comp_pt=comp_pt)
            col_rcp.registrar_centro(x_p, y_p, 8.0, 8.0)
        tecla_s = f" [{il['tecla_comando']}]" if str(il.get("tecla_comando") or "").strip() else ""
        pend_lum_rcp.append((x_p, y_p, f"{il['id']}{tecla_s}"))

    # 5. Todos os Interruptores da Planta (Destaque Vermelho Técnico)
    pend_int_rcp = []
    for it in interruptores:
        ix, iy = tx(it["x"]), ty(it["y"])
        c.saveState()
        c.setFillColor(colors.HexColor("#fee2e2"))
        c.setStrokeColor(colors.HexColor("#dc2626"))
        c.setLineWidth(1.0)
        c.circle(ix, iy, 3.8, fill=1, stroke=1)
        c.line(ix - 1.8, iy + 1.8, ix + 4.8, iy + 4.8)
        c.restoreState()
        col_rcp.registrar_centro(ix, iy, 9.0, 9.0)
        pend_int_rcp.append((ix, iy, f"{it['id']} ({it['n_teclas']}T)"))

    # 5B. Rótulos de Ambientes + Interruptores + Luminárias SEM NENHUMA SOBREPOSIÇÃO!
    for a in sorted(dados.get("ambientes", []), key=lambda x: float(x.get("area", 99.0))):
        z_t_a, tp_t_a = _calcular_cota_teto_ambiente_rcp(a, cfg_global)
        f_txt = f"Forro +{z_t_a:.2f}m" if tp_t_a == "forro" else (f"Laje +{z_t_a:.2f}m" if tp_t_a == "laje" else f"Teto +{z_t_a:.2f}m")
        _desenhar_label_pt_livre(
            c, col_rcp, tx(a["cx"]), ty(a["cy"]),
            [(str(a["nome"])[:22], "Helvetica-Bold", 5.8, "#334155"), (f_txt, "Helvetica", 4.8, "#0284c7")],
            prefer_offsets=[(0.0, 0.0), (0.0, 9.0), (0.0, -9.0), (14.0, 0.0), (-14.0, 0.0)],
            cor_leader="#94a3b8", pad_box=1.2,
        )
    for ix, iy, lbl_it in pend_int_rcp:
        _desenhar_label_pt_livre(
            c, col_rcp, ix, iy, [(lbl_it, "Helvetica-Bold", 5.2, "#b91c1c")],
            cor_leader="#dc2626", pad_box=1.2,
        )
    for x_p, y_p, lbl_il in pend_lum_rcp:
        _desenhar_label_pt_livre(
            c, col_rcp, x_p, y_p, [(lbl_il, "Helvetica-Bold", 4.9, "#0f172a")],
            cor_leader="#64748b", pad_box=1.0,
        )

    c.restoreState()  # fim do clip

    if rot90_ctx:
        c.restoreState()

    # 6. Escala Gráfica + Símbolo de Norte no rodapé esquerdo da área de desenho
    c.saveState()
    bx_s = draw_x0
    by_s = y0 + 5.5 * mm
    bar_m = 2.0 if den <= 75 else (5.0 if den <= 150 else 10.0)
    bar_pt = bar_m * pt_por_m
    seg_pt = bar_pt / 4.0
    for k in range(4):
        c.setFillColor(colors.HexColor("#0f172a") if k % 2 == 0 else colors.white)
        c.setStrokeColor(colors.HexColor("#0f172a"))
        c.setLineWidth(0.5)
        c.rect(bx_s + k * seg_pt, by_s, seg_pt, 2.2 * mm, fill=1, stroke=1)
    c.setFillColor(colors.HexColor("#0f172a"))
    c.setFont("Helvetica-Bold", 6.0)
    c.drawString(bx_s, by_s + 3.0 * mm, f"ESCALA GRÁFICA {escala_txt} (m)")
    c.setFont("Helvetica", 5.5)
    c.drawString(bx_s, by_s - 2.6 * mm, "0")
    c.drawCentredString(bx_s + bar_pt * 0.5, by_s - 2.6 * mm, f"{bar_m * 0.5:g}m")
    c.drawRightString(bx_s + bar_pt, by_s - 2.6 * mm, f"{bar_m:g}m")

    # Símbolo de Norte NO ALTO AO LADO DA CONSTRUÇÃO (sempre visível e fiel à rotação 90°)
    if rot90_ctx:
        b_min_x = cx_paper - 0.5 * alt_m * pt_por_m
        b_max_x = cx_paper + 0.5 * alt_m * pt_por_m
        b_max_y = cy_paper + 0.5 * larg_m * pt_por_m
    else:
        b_min_x = tx(xmin)
        b_max_x = tx(xmax)
        b_max_y = ty(ymax)
    r_n = 5.4 * mm
    if (b_max_x + 14.0 * mm) <= (draw_x1 - r_n):
        nx_c = min(draw_x1 - r_n - 2.0 * mm, b_max_x + 12.0 * mm)
    elif (b_min_x - 14.0 * mm) >= (draw_x0 + r_n):
        nx_c = max(draw_x0 + r_n + 2.0 * mm, b_min_x - 12.0 * mm)
    else:
        nx_c = draw_x1 - r_n - 3.0 * mm
    ny_c = min(draw_y1 - r_n - 5.0 * mm, max(draw_y0 + 25.0 * mm, b_max_y - 4.0 * mm))

    c.saveState()
    c.translate(nx_c, ny_c)
    if rot90_ctx:
        c.rotate(90)
    c.setFillColor(colors.white)
    c.circle(0, 0, r_n + 1.0 * mm, fill=1, stroke=0)
    c.setStrokeColor(colors.HexColor("#0f172a"))
    c.setLineWidth(0.85)
    c.circle(0, 0, r_n, fill=0, stroke=1)
    p_n = c.beginPath()
    p_n.moveTo(0, r_n * 0.92)
    p_n.lineTo(-r_n * 0.44, -r_n * 0.55)
    p_n.lineTo(0, -r_n * 0.22)
    p_n.lineTo(r_n * 0.44, -r_n * 0.55)
    p_n.close()
    c.setFillColor(colors.HexColor("#0f172a"))
    c.drawPath(p_n, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.rect(-3.2 * mm, r_n + 0.6 * mm, 6.4 * mm, 3.6 * mm, fill=1, stroke=0)
    c.setFillColor(colors.HexColor("#0f172a"))
    c.setFont("Helvetica-Bold", 7.0)
    c.drawCentredString(0, r_n + 1.4 * mm, "N")
    c.restoreState()
    c.restoreState()

    # 7. Faixa Lateral Direita (Acima do Carimbo): Legenda Gráfica Vetorial + Resumo de Luminárias
    lx0 = cx0
    ly_bot = cy_top + 4 * mm
    ly_top = y1 - 3 * mm
    lw_box = x1 - lx0

    c.saveState()
    c.setStrokeColor(colors.HexColor("#94a3b8"))
    c.setLineWidth(0.6)
    c.rect(lx0, ly_bot, lw_box, ly_top - ly_bot, fill=0, stroke=1)

    c.setFillColor(colors.HexColor("#1e293b"))
    c.rect(lx0, ly_top - 7 * mm, lw_box, 7 * mm, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 7.2)
    c.drawString(lx0 + 3 * mm, ly_top - 4.7 * mm, "LEGENDA GRÁFICA — PLANTA REFLETIDA DE TETO")

    y_cur = ly_top - 12.5 * mm
    itens_leg = [
        ("spot", "Spot Embutido / Dicroica"),
        ("plafon", "Plafon / Painel LED Sobrepor ou Embutir"),
        ("linear", "Perfil / Fita LED Linear"),
        ("trilho_magnetico", "Trilho Magnético Eletrificado (sem emissão)"),
        ("ventilador_teto", "Ventilador de Teto c/ Luminária LED"),
        ("exaustor_banheiro", "Exaustor de Banheiro (Forro / Parede)"),
        ("refletor_quintal", "Refletor LED Externo / Quintal IP66"),
        ("pendente", "Pendente / Lustre Decorativo"),
        ("arandela", "Arandela / Balizador de Parede"),
    ]
    for sub_k, desc_k in itens_leg:
        _desenhar_simbolo_luminaria_pdf(c, sub_k, lx0 + 9 * mm, y_cur, 0.0, comp_pt=12.0)
        c.setFillColor(colors.HexColor("#0f172a"))
        c.setFont("Helvetica", 6.8)
        c.drawString(lx0 + 17 * mm, y_cur - 2.0, desc_k)
        y_cur -= 7.2 * mm

    # Símbolo Interruptor
    c.setFillColor(colors.HexColor("#fee2e2"))
    c.setStrokeColor(colors.HexColor("#dc2626"))
    c.setLineWidth(0.95)
    c.circle(lx0 + 9 * mm, y_cur, 3.6, fill=1, stroke=1)
    c.line(lx0 + 9 * mm - 1.5, y_cur + 1.5, lx0 + 9 * mm + 4.8, y_cur + 4.8)
    c.setFillColor(colors.HexColor("#0f172a"))
    c.setFont("Helvetica", 6.8)
    c.drawString(lx0 + 17 * mm, y_cur - 2.0, "Interruptor (nº de teclas + ID)")
    y_cur -= 7.0 * mm

    # Hierarquia RCP de Tetos, Forros & Gessos (Linhas Cheias por Altura + Tracejada p/ Ocultos Acima do Forro)
    for cor_lg, lw_lg, dash_lg, desc_lg in (
        ("#1e3a8a", 1.55, None, "Teto / Forro / Gesso mais baixo (cheia forte)"),
        ("#0369a1", 1.05, None, "Forro intermediário / variação de altura (média)"),
        ("#475569", 0.65, None, "Teto / Laje / Forro mais alto (cheia fina)"),
        ("#dc2626", 0.50, (2.4, 1.6), "Gesso oculto / detalhe acima do forro (tracej.)"),
    ):
        c.setStrokeColor(colors.HexColor(cor_lg))
        c.setLineWidth(lw_lg)
        if dash_lg:
            c.setDash(*dash_lg)
        else:
            c.setDash()
        c.line(lx0 + 4.5 * mm, y_cur, lx0 + 13.5 * mm, y_cur)
        c.setDash()
        c.setFillColor(colors.HexColor("#0f172a"))
        c.setFont("Helvetica", 6.3)
        c.drawString(lx0 + 17 * mm, y_cur - 2.0, desc_lg)
        y_cur -= 5.8 * mm

    # Linha Traçado de Comando
    c.setStrokeColor(colors.HexColor("#be185d"))
    c.setLineWidth(1.0)
    c.setDash(3.5, 1.8)
    c.line(lx0 + 4.5 * mm, y_cur, lx0 + 13.5 * mm, y_cur)
    c.setDash()
    c.setFillColor(colors.HexColor("#0f172a"))
    c.drawString(lx0 + 17 * mm, y_cur - 2.0, "Retorno de Comando (Simples / Série / 3W / 4W)")
    y_cur -= 9.0 * mm

    # Resumo Quantitativo por Modelo de Luminária
    c.setFillColor(colors.HexColor("#f1f5f9"))
    c.rect(lx0, y_cur - 4.0 * mm, lw_box, 6.2 * mm, fill=1, stroke=0)
    c.setFillColor(colors.HexColor("#0f172a"))
    c.setFont("Helvetica-Bold", 6.8)
    c.drawString(lx0 + 3 * mm, y_cur - 2.0 * mm, "RESUMO QUANTITATIVO DE LUMINÁRIAS")
    y_cur -= 8.0 * mm

    por_mod: dict[str, dict] = {}
    tot_w = 0.0
    tot_lm = 0.0
    for il in ilum_ativas:
        mod = str(il.get("modelo") or "Luminária")
        eh_lin = bool(il.get("linear", False))
        fator = float(il.get("comprimento_m", 1.5)) if eh_lin else float(il.get("qtd_no_ponto", 1))
        pw = float(il.get("potencia_w", 7.0)) * fator
        flx = float(il.get("fluxo_lm", 560.0)) * fator
        tot_w += pw
        tot_lm += flx
        g = por_mod.setdefault(mod, {"qtd": 0.0, "un": "m" if eh_lin else "un", "w": 0.0})
        g["qtd"] += fator
        g["w"] += pw

    c.setFont("Helvetica", 6.3)
    for mod_k, info_m in sorted(por_mod.items(), key=lambda kv: -kv[1]["w"]):
        if y_cur < ly_bot + 16 * mm:
            c.drawString(lx0 + 3 * mm, y_cur, "... (ver lista completa na prancha seguinte)")
            y_cur -= 5.0 * mm
            break
        q_str = f"{info_m['qtd']:.1f}m" if info_m["un"] == "m" else f"{int(round(info_m['qtd']))}x"
        c.setFillColor(colors.HexColor("#0f172a"))
        c.drawString(lx0 + 3 * mm, y_cur, f"• {q_str} {mod_k[:36]}")
        c.drawRightString(x1 - 3 * mm, y_cur, f"{info_m['w']:.0f}W")
        y_cur -= 4.8 * mm

    # Totais do Projeto de Iluminação
    c.setStrokeColor(colors.HexColor("#cbd5e1"))
    c.line(lx0 + 3 * mm, ly_bot + 11.5 * mm, x1 - 3 * mm, ly_bot + 11.5 * mm)
    c.setFont("Helvetica-Bold", 6.8)
    c.setFillColor(colors.HexColor("#0f172a"))
    c.drawString(lx0 + 3 * mm, ly_bot + 7.2 * mm, f"Pontos: {len(ilum_ativas)}  |  Interruptores: {len(interruptores)}")
    c.drawString(lx0 + 3 * mm, ly_bot + 3.0 * mm, f"Potência Total: {tot_w:.0f} W  |  Fluxo: {tot_lm:,.0f} lm".replace(",", "."))
    c.restoreState()


def desenhar_prancha_quadro_comandos_no_canvas(
    c,
    dados: dict,
    cfg_global: dict,
    codigo_base: str = "EL-RCP-02",
) -> int:
    """
    Desenha a(s) Prancha(s) A3 do Quadro de Comandos & Ligações de Iluminação + Especificação de Luminárias.
    Paginação dinâmica pela altura real das linhas (zero invasão do carimbo/notas) e Notas NBR 5410
    com quebra automática de texto (`Paragraph`) para que nenhuma palavra seja cortada.
    Retorna a quantidade de folhas A3 adicionadas.
    """
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, Table, TableStyle

    mrcp.normalizar_campos_rcp_iluminacao(dados)
    esc = ecfg.normalizar_cfg_escritorio(cfg_global)
    cor_pri = _hex_to_rl_color(esc.get("cor_primaria", "#1e3a5f"))

    tab_lig = mrcp.resumir_ligacoes_rcp(dados)
    ilums = [il for il in dados.get("iluminacao", []) if il.get("ativo", True)]

    st_hdr = ParagraphStyle("rcp_th", fontName="Helvetica-Bold", fontSize=6.5, leading=7.8, textColor=colors.white)
    st_cell = ParagraphStyle("rcp_td", fontName="Helvetica", fontSize=6.1, leading=7.4, textColor=colors.HexColor("#0f172a"))
    st_bold = ParagraphStyle("rcp_tdb", fontName="Helvetica-Bold", fontSize=6.2, leading=7.4, textColor=colors.HexColor("#0f172a"))
    st_ok = ParagraphStyle("rcp_ok", fontName="Helvetica-Bold", fontSize=6.0, leading=7.2, textColor=colors.HexColor("#15803d"))
    st_pend = ParagraphStyle("rcp_pend", fontName="Helvetica-Bold", fontSize=5.9, leading=7.1, textColor=colors.HexColor("#b45309"))
    st_att = ParagraphStyle("rcp_att", fontName="Helvetica-Bold", fontSize=5.9, leading=7.1, textColor=colors.HexColor("#b91c1c"))

    def _limpar_txt_cel(val) -> str:
        s = str(val if val is not None else "").strip()
        if not s or s.upper() in ("_NONE_", "NONE", "N/A", "NULL"):
            return "—"
        while "//" in s:
            s = s.replace("//", "/")
        return s

    def _p(txt, style=st_cell):
        s = _limpar_txt_cel(txt).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        return Paragraph(s, style)

    def _fmt_status(raw_st: str) -> Paragraph:
        s = str(raw_st or "").replace("🟢", "").replace("⚠️", "").replace("🟠", "").strip()
        su = s.upper()
        if "SEM INTERRUPTOR" in su or "PEND" in su:
            return _p("PEND.: Sem interruptor", st_pend)
        if "ATEN" in su or "ERRO" in su or "FALT" in su:
            return _p(f"ATENÇÃO: {s[:28]}", st_att)
        if not s or su == "OK" or su.startswith("OK"):
            det = s.replace("OK:", "").replace("OK", "").strip(" ()-")
            return _p(f"OK ({det})" if det else "OK", st_ok)
        return _p(s[:32], st_cell)

    # Dimensões úteis padrão A3 Paisagem (420x297mm -> margens 25/10/10/10 -> x0..x1 = 385mm, y0..y1 = 277mm)
    # Pré-calcula largura útil idêntica à usada no desenho para paginar com precisão real!
    larg_util_ref = (420.0 - 25.0 - 10.0 - 12.0) * mm
    col_w = [
        larg_util_ref * 0.08,  # Tecla
        larg_util_ref * 0.16,  # Tipo de Ligação
        larg_util_ref * 0.09,  # Quadro/Circ
        larg_util_ref * 0.11,  # Interruptores
        larg_util_ref * 0.18,  # Luminárias
        larg_util_ref * 0.07,  # Potência
        larg_util_ref * 0.21,  # Fiação NBR 5410
        larg_util_ref * 0.10,  # Status
    ]

    hdr_row = [
        _p("Tecla", st_hdr),
        _p("Tipo de Ligação", st_hdr),
        _p("Quadro / Circ.", st_hdr),
        _p("Interruptores", st_hdr),
        _p("Luminárias Comandadas", st_hdr),
        _p("Pot. (W)", st_hdr),
        _p("Fiação NBR 5410", st_hdr),
        _p("Status", st_hdr),
    ]

    def _montar_row_cmd(r: dict) -> list:
        return [
            _p(r.get("Tecla / Grupo", "—"), st_bold),
            _p(r.get("Tipo de Ligação", "—")),
            _p(r.get("Quadro / Circ.", "—"), st_bold),
            _p(r.get("Interruptores", "—"), st_bold),
            _p(r.get("Luminárias", "—")),
            _p(f"{float(r.get('Pot. Grupo (W)', 0.0)):.1f} W"),
            _p(r.get("Fiação NBR 5410", "—")),
            _fmt_status(str(r.get("Conferência", ""))),
        ]

    style_cmd = TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), cor_pri),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cbd5e1")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 3.5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3.5),
        ("TOPPADDING", (0, 0), (-1, -1), 2.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
    ])

    # Paginação dinâmica medindo a altura real acumulada contra o espaço livre acima das Notas/Carimbo (~200 mm)
    max_h_cmd = 196.0 * mm
    blocos_cmd: list[list[dict]] = []
    if not tab_lig:
        blocos_cmd = [[]]
    else:
        bloco_cur: list[dict] = []
        rows_cur: list[list] = [hdr_row]
        for r in tab_lig:
            row_r = _montar_row_cmd(r)
            t_test = Table(rows_cur + [row_r], colWidths=col_w, repeatRows=1)
            t_test.setStyle(style_cmd)
            _, th_t = t_test.wrap(larg_util_ref, 300 * mm)
            if bloco_cur and th_t > max_h_cmd:
                blocos_cmd.append(bloco_cur)
                bloco_cur = [r]
                rows_cur = [hdr_row, row_r]
            else:
                bloco_cur.append(r)
                rows_cur.append(row_r)
        if bloco_cur:
            blocos_cmd.append(bloco_cur)

    notas_nbr = [
        "1. Condutores mínimos para circuitos de iluminação: 1,5 mm² em cobre com isolação PVC 750V (70°C), proteção por disjuntor curva B/C (10A ou 16A).",
        "2. Padronização de cores: Neutro = Azul Claro | Proteção (PE) = Verde ou Verde/Amarelo | Fase = Preto/Vermelho/Cinza | Retorno = Amarelo/Branco.",
        "3. Ligação Simples: fase chega ao interruptor e 1 retorno segue à luminária. Série/Grupo: o mesmo retorno deriva em paralelo entre todas as luminárias do grupo.",
        "4. Three-Way (2 interruptores): 2 interruptores paralelos interligados por 2 retornos paralelos; fase no comum do 1º e retorno à luminária no comum do 2º.",
        "5. Four-Way (3+ interruptores): intercalar interruptor(es) intermediário(s) entre os 2 paralelos das extremidades com pares de retornos de 1,5 mm².",
        "6. Ventiladores de teto c/ luminária: caixa octogonal reforçada fixada na laje (não apenas no gesso), com retorno dedicado para motor e retorno separado para LED.",
        "7. Refletores externos/quintal: grau de proteção mínimo IP66, emendas estanques com fita autofusão e alimentação protegida por IDR 30mA.",
    ]

    def _desenhar_notas_nbr_quebradas(x_box: float, y_box: float, w_box: float, h_box: float):
        c.saveState()
        c.setFillColor(colors.HexColor("#f8fafc"))
        c.setStrokeColor(colors.HexColor("#94a3b8"))
        c.setLineWidth(0.6)
        c.rect(x_box, y_box, w_box, h_box, fill=1, stroke=1)
        c.setFillColor(cor_pri)
        c.setFont("Helvetica-Bold", 6.8)
        c.drawString(x_box + 2.8 * mm, y_box + h_box - 4.8 * mm, "NOTAS TÉCNICAS EXECUTIVAS — ILUMINAÇÃO & COMANDOS (ABNT NBR 5410)")

        w_txt = max(40.0, w_box - 5.6 * mm)
        h_disp = max(12.0, h_box - 7.5 * mm)
        # Escolhe automaticamente a maior fonte que faz TODAS as 7 notas caberem inteiras sem cortar!
        for fsz in (5.9, 5.5, 5.1, 4.7):
            st_n = ParagraphStyle(f"rcp_n_{fsz}", fontName="Helvetica", fontSize=fsz, leading=fsz + 1.25, textColor=colors.HexColor("#1e293b"))
            ps = [Paragraph(nt.replace("&", "&amp;"), st_n) for nt in notas_nbr]
            hs = [p.wrap(w_txt, h_disp)[1] for p in ps]
            if sum(hs) + len(ps) * 1.1 <= h_disp or fsz == 4.7:
                yn = y_box + h_box - 7.0 * mm
                for p, hp in zip(ps, hs):
                    if yn - hp < y_box + 1.5 * mm:
                        break
                    p.drawOn(c, x_box + 2.8 * mm, yn - hp)
                    yn -= (hp + 1.1)
                break
        c.restoreState()

    folhas_desenhadas = 0
    for idx_b, bloco in enumerate(blocos_cmd):
        if folhas_desenhadas > 0:
            c.showPage()
        cod_folha = codigo_base if len(blocos_cmd) == 1 else f"{codigo_base}{chr(65 + idx_b)}"
        x0, y0, x1, y1, cx0, cy_top = _desenhar_moldura_e_carimbo_a3(
            c, cfg_global,
            titulo_prancha="QUADRO DE COMANDOS & LIGAÇÕES DE ILUMINAÇÃO",
            codigo_prancha=cod_folha,
            escala_txt="S/ ESC.",
            subtitulo="Simples / Série / 3-Way / 4-Way",
        )
        folhas_desenhadas += 1

        marg_x = x0 + 6 * mm
        larg_util = (x1 - x0) - 12 * mm
        y_cursor = y1 - 8 * mm

        # Quadro de Notas Técnicas no rodapé esquerdo (ao lado do carimbo)
        nota_w = (cx0 - marg_x) - 5 * mm
        nota_h = max(36 * mm, cy_top - (y0 + 2 * mm))
        y_notas_topo = y0 + 2 * mm + nota_h
        _desenhar_notas_nbr_quebradas(marg_x, y0 + 2 * mm, nota_w, nota_h)

        # Título da Seção 1
        c.setFillColor(colors.HexColor("#0f172a"))
        c.setFont("Helvetica-Bold", 10.0)
        suf_pag = f" (Parte {idx_b + 1}/{len(blocos_cmd)})" if len(blocos_cmd) > 1 else ""
        c.drawString(marg_x, y_cursor, f"1. QUADRO DE COMANDOS E LIGAÇÕES DE ILUMINAÇÃO — NBR 5410{suf_pag}")
        y_cursor -= 4.8 * mm

        # Tabela de Comandos (altura já garantida abaixo do teto e acima das Notas/Carimbo!)
        col_w_real = [larg_util * p for p in (0.08, 0.16, 0.09, 0.11, 0.18, 0.07, 0.21, 0.10)]
        rows_tbl = [hdr_row]
        if bloco:
            for r in bloco:
                rows_tbl.append(_montar_row_cmd(r))
        else:
            rows_tbl.append([_p("—"), _p("Nenhuma luminária/ligação cadastrada."), _p("—"), _p("—"), _p("—"), _p("0 W"), _p("—"), _p("—")])

        tbl = Table(rows_tbl, colWidths=col_w_real, repeatRows=1)
        tbl.setStyle(style_cmd)
        y_floor = max(y_notas_topo, cy_top) + 4.5 * mm
        tw, th = tbl.wrapOn(c, larg_util, max(20 * mm, y_cursor - y_floor))
        tbl.drawOn(c, marg_x, y_cursor - th)
        y_cursor = y_cursor - th - 5.5 * mm

        # Seção 2: Relação de Pontos de Iluminação medida linha a linha para NUNCA encostar nas Notas/Carimbo!
        espaco_disp = y_cursor - y_floor
        if idx_b == len(blocos_cmd) - 1 and ilums and espaco_disp > 28 * mm:
            c.setFillColor(colors.HexColor("#0f172a"))
            c.setFont("Helvetica-Bold", 8.4)
            c.drawString(marg_x, y_cursor, f"2. RELAÇÃO DE PONTOS DE ILUMINAÇÃO ({len(ilums)} pontos ativos)")
            y_cursor -= 4.2 * mm
            espaco_tbl2 = y_cursor - y_floor

            col_w2 = [larg_util * p for p in (0.06, 0.13, 0.25, 0.10, 0.06, 0.07, 0.07, 0.10, 0.16)]
            hdr2 = [
                _p("ID", st_hdr), _p("Ambiente", st_hdr), _p("Modelo / Luminária", st_hdr),
                _p("Qdr / Circ.", st_hdr), _p("Tecla", st_hdr), _p("Pot.", st_hdr),
                _p("Fluxo", st_hdr), _p("Temp. Cor", st_hdr), _p("Obs. / Apoio", st_hdr),
            ]
            st_t2 = TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#334155")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cbd5e1")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 3),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3),
                ("TOPPADDING", (0, 0), (-1, -1), 2.0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2.0),
            ])

            rows2 = [hdr2]
            qtd_incl = 0
            for il in ilums:
                eh_lin = bool(il.get("linear", False))
                fator = float(il.get("comprimento_m", 1.5)) if eh_lin else float(il.get("qtd_no_ponto", 1))
                row_i = [
                    _p(il["id"], st_bold),
                    _p(il.get("ambiente")),
                    _p(il.get("modelo")),
                    _p(f"{il.get('quadro_id','QDG')}/{il.get('circuito','IL01')}"),
                    _p(il.get("tecla_comando")),
                    _p(f"{float(il.get('potencia_w', 7.0)) * fator:.0f}W"),
                    _p(f"{float(il.get('fluxo_lm', 560.0)) * fator:.0f}lm"),
                    _p(str(il.get("temp_cor") or "").split("(")[0].strip()),
                    _p(il.get("obs")),
                ]
                # Reserva espaço para a eventual linha "... +N ponto(s)" se ainda restarem luminárias
                rest = len(ilums) - (qtd_incl + 1)
                extra_row = [[_p("..."), _p(f"+{rest} ponto(s)"), _p("Ver listagem completa na aba RCP"), _p(""), _p(""), _p(""), _p(""), _p(""), _p("")]] if rest > 0 else []
                t_chk = Table(rows2 + [row_i] + extra_row, colWidths=col_w2, repeatRows=1)
                t_chk.setStyle(st_t2)
                _, th_c = t_chk.wrap(larg_util, 300 * mm)
                if th_c <= espaco_tbl2:
                    rows2.append(row_i)
                    qtd_incl += 1
                else:
                    break

            if qtd_incl < len(ilums):
                rows2.append([_p("..."), _p(f"+{len(ilums) - qtd_incl} ponto(s)"), _p("Ver listagem completa na aba RCP"), _p(""), _p(""), _p(""), _p(""), _p(""), _p("")])

            if len(rows2) > 1:
                t2 = Table(rows2, colWidths=col_w2, repeatRows=1)
                t2.setStyle(st_t2)
                _, th2 = t2.wrapOn(c, larg_util, espaco_tbl2)
                t2.drawOn(c, marg_x, y_cursor - th2)

    return folhas_desenhadas


# ==============================================================================
# FOLHA ARQ-GES-01+: PRANCHA A3 DE DETALHAMENTO DE GESSO COMPLEXO (PLANTA + CORTE 1:5)
# ==============================================================================

def _cota_h_pdf(c, x1: float, x2: float, y: float, texto: str, cor=None, txt_off_y: float = 3.2):
    from reportlab.lib import colors
    from reportlab.pdfbase import pdfmetrics
    if abs(x2 - x1) < 1.5:
        return
    col = cor or colors.HexColor("#0f766e")
    xa, xb = min(x1, x2), max(x1, x2)
    s = str(texto)
    f_sz = 5.4 if (xb - xa) < 18.0 else 6.2
    tw = pdfmetrics.stringWidth(s, "Helvetica-Bold", f_sz)
    mx = 0.5 * (xa + xb)
    ty = y + txt_off_y
    c.saveState()
    c.setStrokeColor(col)
    c.setLineWidth(0.65)
    c.line(xa, y, xb, y)
    # Ticks ABNT 45 graus
    t = 2.6
    c.line(xa - t, y - t, xa + t, y + t)
    c.line(xb - t, y - t, xb + t, y + t)
    # Halo branco opaco sob o texto da cota para garantir 100% de leitura
    c.setFillColor(colors.white)
    c.rect(mx - 0.5 * tw - 1.5, ty - 1.2, tw + 3.0, f_sz + 1.8, fill=1, stroke=0)
    c.setFillColor(col)
    c.setFont("Helvetica-Bold", f_sz)
    c.drawCentredString(mx, ty, s)
    c.restoreState()


def _cota_v_pdf(c, x: float, y1: float, y2: float, texto: str, cor=None, lado: str = "dir"):
    from reportlab.lib import colors
    from reportlab.pdfbase import pdfmetrics
    if abs(y2 - y1) < 1.5:
        return
    col = cor or colors.HexColor("#0369a1")
    ya, yb = min(y1, y2), max(y1, y2)
    s = str(texto)
    f_sz = 5.2 if (yb - ya) < 14.0 else 6.0
    tw = pdfmetrics.stringWidth(s, "Helvetica-Bold", f_sz)
    ym = 0.5 * (ya + yb) - 2.0
    c.saveState()
    c.setStrokeColor(col)
    c.setLineWidth(0.65)
    c.line(x, ya, x, yb)
    t = 2.6
    c.line(x - t, ya - t, x + t, ya + t)
    c.line(x - t, yb - t, x + t, yb + t)
    c.setFillColor(colors.white)
    if lado == "esq":
        c.rect(x - 3.5 - tw - 1.5, ym - 1.2, tw + 3.0, f_sz + 1.8, fill=1, stroke=0)
        c.setFillColor(col)
        c.setFont("Helvetica-Bold", f_sz)
        c.drawRightString(x - 3.5, ym, s)
    else:
        c.rect(x + 2.0, ym - 1.2, tw + 3.0, f_sz + 1.8, fill=1, stroke=0)
        c.setFillColor(col)
        c.setFont("Helvetica-Bold", f_sz)
        c.drawString(x + 3.5, ym, s)
    c.restoreState()


def _desenhar_hatch_diagonal_pdf(c, x: float, y: float, w: float, h: float, step: float = 5.5, cor=None):
    from reportlab.lib import colors
    if w <= 1.0 or h <= 1.0:
        return
    c.saveState()
    p_clip = c.beginPath()
    p_clip.rect(x, y, w, h)
    c.clipPath(p_clip, stroke=0, fill=0)
    c.setStrokeColor(cor or colors.HexColor("#94a3b8"))
    c.setLineWidth(0.35)
    diag = w + h
    pos = -h
    while pos < diag:
        c.line(x + pos, y, x + pos + h, y + h)
        pos += step
    c.restoreState()


def _calcular_escala_corte_gesso_pdf(
    gs: dict,
    cfg_global: dict,
    bw: float,
    bh: float,
) -> tuple[str, int, float, dict]:
    """Pré-calcula a escala exata do Corte Construtivo do Gesso para sincronizar Cabeçalho e Carimbo."""
    from reportlab.lib.units import mm
    from motores import motor_gesso_iluminacao as mgl

    sec = mgl.construir_secao_detalhe_gesso(gs, cfg_global)
    x_min, x_max = float(sec["x_min"]), float(sec["x_max"])
    z_min, z_max = float(sec["z_min"]), float(sec["z_max"])
    span_x = max(0.50, (x_max - x_min) + 0.24)
    span_z = max(0.45, z_max - z_min)

    pad_l, pad_r, pad_b, pad_t = 22 * mm, 30 * mm, 16 * mm, 16 * mm
    avail_w = max(40.0, bw - pad_l - pad_r)
    avail_h = max(40.0, bh - pad_b - pad_t)

    escala_c = 25
    for cand in (5, 10, 15, 20, 25):
        pt_m_cand = (1000.0 / cand) * mm
        if span_x * pt_m_cand <= avail_w and span_z * pt_m_cand <= avail_h:
            escala_c = cand
            break

    pt_m = min((1000.0 / escala_c) * mm, avail_w / max(0.3, span_x), avail_h / max(0.3, span_z))
    esc_real = max(5, int(round((1000.0 * mm) / max(1e-3, pt_m))))
    esc_txt = f"1:{escala_c}" if abs(esc_real - escala_c) <= 1 else f"1:{esc_real}"
    return esc_txt, escala_c, pt_m, sec


def _desenhar_corte_gesso_ampliado_pdf(
    c,
    gs: dict,
    cfg_global: dict,
    bx0: float,
    by0: float,
    bw: float,
    bh: float,
) -> str:
    """
    Desenha o Detalhe Construtivo Ampliado vetorial diretamente a partir de
    `mgl.construir_secao_detalhe_gesso(gs, cfg_global)` com:
      - Clipping estrito dentro da caixa do corte;
      - Mesclagem automática de níveis na mesma cota (ex.: `Forro / Sanca +2.50m`);
      - Anti-colisão (`_ColisorPtPDF`) + halo branco opaco + leader fino em TODAS as cotas
        horizontais, verticais e rótulos de nível (zero textos sobrepostos ou cortados!).
    """
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics

    esc_txt, _, pt_m, sec = _calcular_escala_corte_gesso_pdf(gs, cfg_global, bw, bh)
    gs_n = sec["gs"]
    tipo = str(gs_n.get("tipo_gesso") or "")

    x_min = float(sec["x_min"])
    x_max = float(sec["x_max"])
    z_min = float(sec["z_min"])
    z_max = float(sec["z_max"])
    span_x = max(0.50, x_max - x_min)
    span_z = max(0.45, z_max - z_min)

    pad_l, pad_r, pad_b, pad_t = 22 * mm, 30 * mm, 16 * mm, 16 * mm
    avail_w = max(40.0, bw - pad_l - pad_r)
    avail_h = max(40.0, bh - pad_b - pad_t)

    ox = bx0 + pad_l + (avail_w - span_x * pt_m) * 0.42
    oy = by0 + pad_b + (avail_h - span_z * pt_m) * 0.46

    def tx(xm: float) -> float:
        return ox + (float(xm) - x_min) * pt_m

    def tz(zm: float) -> float:
        return oy + (float(zm) - z_min) * pt_m

    c.saveState()
    c.setFillColor(colors.HexColor("#f8fafc"))
    c.setStrokeColor(colors.HexColor("#cbd5e1"))
    c.setLineWidth(0.7)
    c.rect(bx0, by0, bw, bh, fill=1, stroke=1)

    c.setFillColor(colors.HexColor("#1e3a5f"))
    c.rect(bx0, by0 + bh - 7.5 * mm, bw, 7.5 * mm, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 7.4)
    # Ajusta título à largura disponível para nunca truncar no meio de uma palavra
    tit_base = f"CORTE CONSTRUTIVO — {gs_n['id']}: {tipo}"
    max_tit_w = bw - 26 * mm
    while len(tit_base) > 18 and pdfmetrics.stringWidth(tit_base, "Helvetica-Bold", 7.4) > max_tit_w:
        tit_base = tit_base.rsplit(" ", 1)[0].rstrip(" —-:,(") + "…"
    c.drawString(bx0 + 3 * mm, by0 + bh - 5.1 * mm, tit_base)
    c.setFont("Helvetica-Bold", 7.0)
    c.drawRightString(bx0 + bw - 3 * mm, by0 + bh - 5.1 * mm, f"ESC. {esc_txt}")

    # Clip estrito abaixo da barra de título
    clip_g = c.beginPath()
    clip_g.rect(bx0 + 1.0 * mm, by0 + 1.0 * mm, bw - 2.0 * mm, bh - 8.8 * mm)
    c.clipPath(clip_g, stroke=0, fill=0)

    # 1. Paredes com hachura diagonal
    for px0, pz0, px1, pz1 in sec["paredes"]:
        wp, hp = (px1 - px0) * pt_m, (pz1 - pz0) * pt_m
        c.setFillColor(colors.HexColor("#e2e8f0"))
        c.setStrokeColor(colors.HexColor("#334155"))
        c.setLineWidth(0.9)
        c.rect(tx(px0), tz(pz0), wp, hp, fill=1, stroke=1)
        _desenhar_hatch_diagonal_pdf(c, tx(px0), tz(pz0), wp, hp, step=5.0, cor=colors.HexColor("#94a3b8"))

    # 2. Laje Superior (SOMENTE se `sec["laje"]` existir)
    if sec["laje"] is not None:
        lx0, lz0, lx1, lz1 = sec["laje"]
        wl, hl = (lx1 - lx0) * pt_m, (lz1 - lz0) * pt_m
        c.setFillColor(colors.HexColor("#cbd5e1"))
        c.setStrokeColor(colors.HexColor("#334155"))
        c.setLineWidth(0.9)
        c.rect(tx(lx0), tz(lz0), wl, hl, fill=1, stroke=1)
        _desenhar_hatch_diagonal_pdf(c, tx(lx0), tz(lz0), wl, hl, step=6.5, cor=colors.HexColor("#64748b"))

    # 3. Tirantes F530
    c.setStrokeColor(colors.HexColor("#64748b"))
    c.setLineWidth(0.55)
    c.setDash(2.2, 1.8)
    for p1, p2 in sec["tirantes"]:
        c.line(tx(p1[0]), tz(p1[1]), tx(p2[0]), tz(p2[1]))
    c.setDash()

    # 4. Chapas de Gesso (horizontais, verticais ou inclinadas)
    for ch in sec["chapas"]:
        pts = ch["pts"]
        if len(pts) < 3:
            continue
        grp = ch.get("grupo", "gesso")
        if grp == "forro_tec":
            c.setFillColor(colors.HexColor("#cffafe"))
            c.setStrokeColor(colors.HexColor("#0891b2"))
        elif grp == "estrutura":
            c.setFillColor(colors.HexColor("#e2e8f0"))
            c.setStrokeColor(colors.HexColor("#64748b"))
        else:
            c.setFillColor(colors.HexColor("#bae6fd"))
            c.setStrokeColor(colors.HexColor("#0284c7"))
        c.setLineWidth(0.85)
        p_ch = c.beginPath()
        p_ch.moveTo(tx(pts[0][0]), tz(pts[0][1]))
        for pt in pts[1:]:
            p_ch.lineTo(tx(pt[0]), tz(pt[1]))
        p_ch.close()
        c.drawPath(p_ch, fill=1, stroke=1)

    # 5. Luminárias internas (Tubular, Fita LED, Pendente, Plafon inclinado, Spot)
    for lum in sec["luminarias"]:
        if lum.get("facho_360"):
            c.saveState()
            c.setFillColor(colors.Color(0.98, 0.80, 0.08, alpha=0.22))
            c.setStrokeColor(colors.HexColor("#eab308"))
            c.setLineWidth(0.45)
            c.setDash(1.6, 1.4)
            c.circle(tx(lum["x"]), tz(lum["z"]), max(8.0, float(lum.get("raio_360", 0.09)) * pt_m), fill=1, stroke=1)
            c.setDash()
            c.restoreState()
        elif lum.get("facho") and len(lum["facho"]) >= 3:
            c.saveState()
            c.setFillColor(colors.Color(0.98, 0.80, 0.08, alpha=0.22))
            pf = c.beginPath()
            pf.moveTo(tx(lum["facho"][0][0]), tz(lum["facho"][0][1]))
            for px_f, pz_f in lum["facho"][1:]:
                pf.lineTo(tx(px_f), tz(pz_f))
            pf.close()
            c.drawPath(pf, fill=1, stroke=0)
            c.restoreState()

        tp = lum["tipo"]
        lx, lz = tx(lum["x"]), tz(lum["z"])
        if tp == "tubular":
            c.setFillColor(colors.HexColor("#facc15"))
            c.setStrokeColor(colors.HexColor("#b45309"))
            c.setLineWidth(0.8)
            c.circle(lx, lz, max(2.2, lum["raio"] * pt_m), fill=1, stroke=1)
        elif tp == "pendente":
            hw = lum["larg"] * 0.5 * pt_m
            hh = lum["alt"] * pt_m
            c.setStrokeColor(colors.HexColor("#0284c7"))
            c.setLineWidth(0.9)
            c.line(lx, lz + hh, lx, tz(lum["z_topo"]))
            c.setFillColor(colors.HexColor("#dbeafe"))
            c.setStrokeColor(colors.HexColor("#1d4ed8"))
            pp = c.beginPath()
            pp.moveTo(lx, lz + hh); pp.lineTo(lx - hw, lz); pp.lineTo(lx + hw, lz); pp.close()
            c.drawPath(pp, fill=1, stroke=1)
            c.setStrokeColor(colors.HexColor("#d97706"))
            c.setLineWidth(1.4)
            c.line(lx - hw, lz - 1.5, lx + hw, lz - 1.5)
        elif tp == "plafon":
            c.saveState()
            c.translate(lx, lz)
            c.rotate(float(lum.get("ang_deg", 0.0)))
            pw, ph = max(6.0, lum["larg"] * pt_m), max(2.5, lum["alt"] * pt_m)
            c.setFillColor(colors.HexColor("#fde047"))
            c.setStrokeColor(colors.HexColor("#b45309"))
            c.setLineWidth(0.8)
            c.rect(-pw * 0.5, -ph * 0.5, pw, ph, fill=1, stroke=1)
            c.restoreState()
        else:
            pw, ph = max(4.0, lum["larg"] * pt_m), max(2.8, lum["alt"] * pt_m)
            c.setFillColor(colors.HexColor("#facc15"))
            c.setStrokeColor(colors.HexColor("#b45309"))
            c.setLineWidth(0.8)
            c.rect(lx - pw * 0.5, lz - ph * 0.5, pw, ph, fill=1, stroke=1)

    # 6. Gerenciador anti-colisão para TODAS as cotas horizontais, verticais e níveis!
    col_c = _ColisorPtPDF(limites_pt=(bx0 + 2.5 * mm, by0 + 2.5 * mm, bx0 + bw - 2.5 * mm, by0 + bh - 9.5 * mm))

    # 6A. Linhas tracejadas de nível + mesclagem de níveis com mesma altura Z (evita "Forro +2.50m" sobre "Sanca +2.50m"!)
    niveis_agrup: list[dict] = []
    for zv, lbl_z, cor_hex in sorted(sec["niveis"], key=lambda it: -float(it[0])):
        zv_f = float(zv)
        lbl_s = str(lbl_z or "").strip()
        cor_limpa = "#334155" if cor_hex == "#cbd5e1" else ("#b45309" if cor_hex == "#facc15" else ("#0e7490" if cor_hex == "#67e8f9" else cor_hex))
        agrupou = False
        for g_n in niveis_agrup:
            if abs(g_n["z"] - zv_f) <= 0.008:
                if lbl_s and lbl_s not in g_n["labels"]:
                    g_n["labels"].append(lbl_s)
                agrupou = True
                break
        if not agrupou:
            niveis_agrup.append({"z": zv_f, "labels": [lbl_s] if lbl_s else [], "cor": cor_limpa})

    x_dir_ref = min(bx0 + bw - 4.0 * mm, tx(x_max) + 4.0 * mm)
    for g_n in niveis_agrup:
        zv_f = g_n["z"]
        col_z = _hex_to_rl_color(g_n["cor"])
        c.saveState()
        c.setStrokeColor(col_z)
        c.setLineWidth(0.38)
        c.setDash(2.0, 2.0)
        c.line(tx(x_min), tz(zv_f), tx(x_max), tz(zv_f))
        c.setDash()
        c.restoreState()

        # Mescla textos na mesma cota de forma elegante (ex: "Forro / Sanca +2.50m")
        lbls_n = g_n["labels"]
        if len(lbls_n) >= 2:
            nomes_curtos = [s.split("+")[0].split("(")[0].strip() for s in lbls_n]
            lbl_final = f"{' / '.join(dict.fromkeys(nomes_curtos))} +{zv_f:.2f}m"
        elif lbls_n:
            lbl_final = lbls_n[0]
        else:
            lbl_final = f"Z=+{zv_f:.2f}m"

        # Posiciona rótulo de nível na faixa direita (fora da hachura da parede!) com anti-colisão
        w_lv = pdfmetrics.stringWidth(lbl_final, "Helvetica-Bold", 5.3) + 4.0
        ax_lv = min(bx0 + bw - 0.5 * w_lv - 3.0 * mm, max(tx(x_max) + 0.5 * w_lv + 2.0, bx0 + 0.5 * w_lv + 3.0 * mm))
        _desenhar_label_pt_livre(
            c, col_c, ax_lv, tz(zv_f),
            [(lbl_final, "Helvetica-Bold", 5.3, g_n["cor"])],
            prefer_offsets=[(0.0, 0.0), (0.0, 7.5), (0.0, -7.5), (-24.0, 6.0), (-24.0, -6.0)],
            cor_leader=g_n["cor"], pad_box=1.4,
        )

    # 6B. Cotas Horizontais (linhas + ticks exatos, texto posicionado via `_ColisorPtPDF` com halo!)
    for u0, u1, zc, txt_c, cor_hex in sec["cotas_h"]:
        xa, xb = min(tx(u0), tx(u1)), max(tx(u0), tx(u1))
        yc = tz(zc)
        if abs(xb - xa) < 1.5:
            continue
        col_h = _hex_to_rl_color(cor_hex)
        c.saveState()
        c.setStrokeColor(col_h)
        c.setLineWidth(0.65)
        c.line(xa, yc, xb, yc)
        t_k = 2.4
        c.line(xa - t_k, yc - t_k, xa + t_k, yc + t_k)
        c.line(xb - t_k, yc - t_k, xb + t_k, yc + t_k)
        c.restoreState()

        mx_c = 0.5 * (xa + xb)
        _desenhar_label_pt_livre(
            c, col_c, mx_c, yc,
            [(str(txt_c), "Helvetica-Bold", 5.6, cor_hex)],
            prefer_offsets=[(0.0, -7.0), (0.0, 7.0), (0.0, -14.0), (16.0, -8.0), (-16.0, -8.0)],
            cor_leader=cor_hex, pad_box=1.3,
        )

    # 6C. Cotas Verticais (linhas + ticks exatos, texto posicionado via `_ColisorPtPDF` com halo e leader!)
    for xc, z0c, z1c, txt_c, cor_hex, lado_c in sec["cotas_v"]:
        xv = tx(xc)
        ya, yb = min(tz(z0c), tz(z1c)), max(tz(z0c), tz(z1c))
        if abs(yb - ya) < 1.5:
            continue
        col_v = _hex_to_rl_color(cor_hex)
        c.saveState()
        c.setStrokeColor(col_v)
        c.setLineWidth(0.65)
        c.line(xv, ya, xv, yb)
        t_k = 2.4
        c.line(xv - t_k, ya - t_k, xv + t_k, ya + t_k)
        c.line(xv - t_k, yb - t_k, xv + t_k, yb + t_k)
        c.restoreState()

        ym_v = 0.5 * (ya + yb)
        w_tv = pdfmetrics.stringWidth(str(txt_c), "Helvetica-Bold", 5.5) + 4.0
        sgn_l = -1.0 if lado_c == "esq" else 1.0
        dx_p = sgn_l * (0.5 * w_tv + 4.5)
        _desenhar_label_pt_livre(
            c, col_c, xv, ym_v,
            [(str(txt_c), "Helvetica-Bold", 5.5, cor_hex)],
            prefer_offsets=[(dx_p, 0.0), (dx_p, 8.0), (dx_p, -8.0), (-dx_p, 0.0), (dx_p, 16.0), (dx_p, -16.0)],
            cor_leader=cor_hex, pad_box=1.3,
        )

    c.restoreState()
    return esc_txt


def desenhar_pranchas_gesso_no_canvas(
    c,
    dados: dict,
    cfg_global: dict,
    ambiente_filtro: str | list[str] | None = None,
    codigo_prefixo: str = "ARQ-GES",
    ja_tem_pagina_anterior: bool = False,
    escala_pref: str = "Auto (Melhor Escala ABNT)",
) -> int:
    """
    Desenha 1 prancha A3 Paisagem ABNT por ambiente com Gesso Complexo ativo:
      - Esquerda: Planta do Forro do Ambiente em escala arquitetônica real (com clip estrito e anti-colisão);
      - Superior Direita: Corte Construtivo Ampliado (escala exata sincronizada com o carimbo);
      - Inferior Direita: Quadro Técnico de Especificação + Notas NBR 15758 quebradas em Paragraph (zero corte!).
    Retorna a quantidade de folhas A3 geradas.
    """
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, Table, TableStyle

    try:
        from motores import motor_gesso_iluminacao as mgl
    except Exception:
        return 0

    gessos_ativos = []
    for idx_g, gs_raw in enumerate(dados.get("gesso_complexo") or [], start=1):
        if isinstance(gs_raw, dict) and mgl._safe_bool(gs_raw.get("ativo", True), True):
            gs_n = mgl.normalizar_gesso_complexo(dict(gs_raw), dados=dados, cfg_global=cfg_global, idx=idx_g)
            if ambiente_filtro is not None:
                if isinstance(ambiente_filtro, (list, tuple, set)):
                    if len(ambiente_filtro) == 0:
                        continue
                    f_set = {str(x).strip() for x in ambiente_filtro}
                else:
                    f_set = {str(ambiente_filtro).strip()} if str(ambiente_filtro).strip() else set()
                if f_set and str(gs_n.get("ambiente") or "").strip() not in f_set:
                    continue
            gessos_ativos.append(gs_n)

    if not gessos_ativos:
        return 0

    grupos_amb: dict[str, list[dict]] = {}
    for gs in gessos_ativos:
        amb_k = str(gs.get("ambiente") or "Geral").strip() or "Geral"
        grupos_amb.setdefault(amb_k, []).append(gs)

    st_th = ParagraphStyle("g_th", fontName="Helvetica-Bold", fontSize=6.1, leading=7.3, textColor=colors.white)
    st_td = ParagraphStyle("g_td", fontName="Helvetica", fontSize=5.8, leading=7.0, textColor=colors.HexColor("#0f172a"))
    st_tdb = ParagraphStyle("g_tdb", fontName="Helvetica-Bold", fontSize=5.9, leading=7.0, textColor=colors.HexColor("#0f172a"))

    folhas_geradas = 0
    for idx_amb, (amb_nome, lista_gs) in enumerate(grupos_amb.items(), start=1):
        if ja_tem_pagina_anterior or folhas_geradas > 0:
            c.showPage()

        cod_prancha = f"{codigo_prefixo}-{idx_amb:02d}"
        ax0, ay0, ax1, ay1, pts_amb = mgl._bounds_do_ambiente(dados, amb_nome)
        larg_m = max(0.8, ax1 - ax0)
        alt_m = max(0.8, ay1 - ay0)

        esc_pl = _escolher_escala_abnt(larg_m + 0.4, alt_m + 0.4, 178.0, 222.0, escala_pref)
        if esc_pl < 20 and (not escala_pref or ":" not in str(escala_pref)):
            esc_pl = 20

        # Pré-calcula a escala real do Corte Construtivo para casar 100% com o carimbo!
        pad = 4.5 * mm
        larg_folha_util = (420.0 - 25.0 - 10.0) * mm
        pl_w_est = larg_folha_util * 0.49
        rt_w_est = larg_folha_util - pl_w_est - 3.0 * pad
        det_h = 130 * mm
        esc_det_txt, _, _, _ = _calcular_escala_corte_gesso_pdf(lista_gs[0], cfg_global, rt_w_est, det_h)

        # Moldura e Carimbo A3 (com a escala REAL do Corte!)
        x0, y0, x1, y1, cx0, cy_top = _desenhar_moldura_e_carimbo_a3(
            c,
            cfg_global,
            titulo_prancha=f"DETALHAMENTO DE GESSO — {amb_nome.upper()}",
            codigo_prancha=cod_prancha,
            escala_txt=f"PL 1:{esc_pl} | DET {esc_det_txt}",
            subtitulo=f"Planta do Forro + Corte Construtivo ({len(lista_gs)} peça(s))",
        )

        pl_x0 = x0 + pad
        pl_y0 = y0 + pad
        pl_w = (x1 - x0) * 0.49
        pl_h = (y1 - y0) - 2 * pad

        rt_x0 = pl_x0 + pl_w + 4.5 * mm
        rt_w = (x1 - pad) - rt_x0
        det_y0 = (y1 - pad) - det_h

        # ======================================================================
        # PAINEL ESQUERDO: PLANTA DO FORRO DO AMBIENTE (CLIP ESTRITO + ANTI-COLISÃO)
        # ======================================================================
        c.saveState()
        c.setFillColor(colors.white)
        c.setStrokeColor(colors.HexColor("#cbd5e1"))
        c.setLineWidth(0.7)
        c.rect(pl_x0, pl_y0, pl_w, pl_h, fill=1, stroke=1)

        c.setFillColor(colors.HexColor("#0f172a"))
        c.rect(pl_x0, pl_y0 + pl_h - 7.5 * mm, pl_w, 7.5 * mm, fill=1, stroke=0)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 7.8)
        c.drawString(pl_x0 + 3 * mm, pl_y0 + pl_h - 5.1 * mm, f"PLANTA DO FORRO — {amb_nome.upper()}")
        c.setFont("Helvetica-Bold", 7.0)
        c.drawRightString(pl_x0 + pl_w - 3 * mm, pl_y0 + pl_h - 5.1 * mm, f"ESCALA 1:{esc_pl}")

        # Clip estrito da área de desenho da planta do forro
        c.saveState()
        clip_pl = c.beginPath()
        clip_pl.rect(pl_x0 + 1.0 * mm, pl_y0 + 8.5 * mm, pl_w - 2.0 * mm, pl_h - 16.5 * mm)
        c.clipPath(clip_pl, stroke=0, fill=0)

        pt_por_m = (1000.0 / float(esc_pl)) * mm
        max_pt_x = (pl_w - 30 * mm) / max(0.5, larg_m)
        max_pt_y = (pl_h - 38 * mm) / max(0.5, alt_m)
        if pt_por_m > min(max_pt_x, max_pt_y):
            pt_por_m = min(max_pt_x, max_pt_y)

        cx_box = pl_x0 + pl_w * 0.50
        cy_box = pl_y0 + (pl_h - 12 * mm) * 0.50
        mid_x, mid_y = 0.5 * (ax0 + ax1), 0.5 * (ay0 + ay1)

        def px(xm: float) -> float:
            return cx_box + (float(xm) - mid_x) * pt_por_m

        def py(ym: float) -> float:
            return cy_box + (float(ym) - mid_y) * pt_por_m

        if pts_amb and len(pts_amb) >= 3:
            p_ring = list(pts_amb)
            if p_ring[0] != p_ring[-1]:
                p_ring.append(p_ring[0])
            c.setFillColor(colors.HexColor("#f8fafc"))
            c.setStrokeColor(colors.HexColor("#1e293b"))
            c.setLineWidth(1.6)
            path_a = c.beginPath()
            path_a.moveTo(px(p_ring[0][0]), py(p_ring[0][1]))
            for pt in p_ring[1:]:
                path_a.lineTo(px(pt[0]), py(pt[1]))
            path_a.close()
            c.drawPath(path_a, fill=1, stroke=1)

        col_gp = _ColisorPtPDF(limites_pt=(pl_x0 + 3 * mm, pl_y0 + 10 * mm, pl_x0 + pl_w - 3 * mm, pl_y0 + pl_h - 9 * mm))

        for gs in lista_gs:
            lt_g = mgl.obter_linhas_tecnicas_planta_gesso(gs, dados)
            _desenhar_linhas_gesso_hierarquia_pdf(c, lt_g, px, py)
            if gs.get("tem_led_indireto") and lt_g.get("led_segmentos"):
                c.setStrokeColor(colors.HexColor("#d97706"))
                c.setLineWidth(1.1)
                c.setDash(3.0, 1.8)
                for s1, s2 in lt_g["led_segmentos"]:
                    c.line(px(s1[0]), py(s1[1]), px(s2[0]), py(s2[1]))
                c.setDash()

        # Linha do Corte A-A' horizontal no meio do ambiente + reserva no colisor
        c.setStrokeColor(colors.HexColor("#e11d48"))
        c.setLineWidth(1.0)
        c.setDash([5.0, 2.5, 1.2, 2.5], 0)
        c.line(px(ax0) - 9 * mm, py(mid_y), px(ax1) + 9 * mm, py(mid_y))
        c.setDash()
        c.setFillColor(colors.HexColor("#e11d48"))
        c.setFont("Helvetica-Bold", 7.5)
        c.drawRightString(px(ax0) - 10 * mm, py(mid_y) - 2.5, "A")
        c.drawString(px(ax1) + 10 * mm, py(mid_y) - 2.5, "A'")
        col_gp.registrar(px(ax0) - 14 * mm, py(mid_y) - 4.0, px(ax1) + 14 * mm, py(mid_y) + 4.0)

        # Rótulos das peças de gesso posicionados fora da linha de corte A-A' (com halo branco!)
        for gs in lista_gs:
            _desenhar_label_pt_livre(
                c, col_gp, px(gs["cx"]), py(gs["cy"]),
                [(f"{gs['id']} (Z=+{gs['altura_z']:.2f}m)", "Helvetica-Bold", 6.2, "#0369a1")],
                prefer_offsets=[(0.0, 12.0), (0.0, -12.0), (14.0, 12.0), (-14.0, -12.0)],
                cor_leader="#0369a1", pad_box=1.5,
            )

        # Cotas gerais do ambiente
        _cota_h_pdf(c, px(ax0), px(ax1), py(ay1) + 7 * mm, f"Larg. X = {larg_m:.2f} m", colors.HexColor("#0f172a"), 3.0)
        _cota_v_pdf(c, px(ax0) - 7 * mm, py(ay0), py(ay1), f"{alt_m:.2f} m", colors.HexColor("#0f172a"), lado="esq")
        c.restoreState()  # fim do clip da planta

        # Legenda compacta na base do painel esquerdo
        leg_y = pl_y0 + 3.2 * mm
        c.setFont("Helvetica", 6.0)
        c.setFillColor(colors.HexColor("#bae6fd")); c.setStrokeColor(colors.HexColor("#0284c7")); c.rect(pl_x0 + 4 * mm, leg_y, 5 * mm, 2.8 * mm, fill=1, stroke=1)
        c.setFillColor(colors.HexColor("#0f172a")); c.drawString(pl_x0 + 10.2 * mm, leg_y + 0.5 * mm, "Sanca / Rebaixo Gesso")
        c.setFillColor(colors.HexColor("#fecaca")); c.setStrokeColor(colors.HexColor("#dc2626")); c.rect(pl_x0 + 43 * mm, leg_y, 5 * mm, 2.8 * mm, fill=1, stroke=1)
        c.setFillColor(colors.HexColor("#0f172a")); c.drawString(pl_x0 + 49.2 * mm, leg_y + 0.5 * mm, "Rasgo / Recuo")
        c.setStrokeColor(colors.HexColor("#d97706")); c.setLineWidth(1.3); c.setDash(3.0, 1.5); c.line(pl_x0 + 74 * mm, leg_y + 1.4 * mm, pl_x0 + 81 * mm, leg_y + 1.4 * mm); c.setDash()
        c.drawString(pl_x0 + 82.5 * mm, leg_y + 0.5 * mm, "Fita LED Indireta")
        c.setStrokeColor(colors.HexColor("#e11d48")); c.setLineWidth(1.0); c.setDash(4.0, 2.0); c.line(pl_x0 + 111 * mm, leg_y + 1.4 * mm, pl_x0 + 118 * mm, leg_y + 1.4 * mm); c.setDash()
        c.drawString(pl_x0 + 119.5 * mm, leg_y + 0.5 * mm, "Corte A-A'")
        c.restoreState()

        # ======================================================================
        # PAINEL SUPERIOR DIREITO: CORTE CONSTRUTIVO AMPLIADO (ESCALA EXATA!)
        # ======================================================================
        _desenhar_corte_gesso_ampliado_pdf(c, lista_gs[0], cfg_global, rt_x0, det_y0, rt_w, det_h)

        # ======================================================================
        # PAINEL INFERIOR DIREITO: QUADRO DE ESPECIFICAÇÃO + NOTAS QUEBRADAS
        # ======================================================================
        tab_y_top = det_y0 - 3.5 * mm
        tab_y_min = cy_top + 3.5 * mm
        tab_avail_h = max(35 * mm, tab_y_top - tab_y_min)

        rows_t = [[
            Paragraph("ID", st_th),
            Paragraph("Tipo de Gesso / Modo", st_th),
            Paragraph("Forro / Sanca", st_th),
            Paragraph("Larg / Rasgo / Test.", st_th),
            Paragraph("Área", st_th),
            Paragraph("Fita LED / Circ.", st_th),
        ]]
        for gs in lista_gs[:8]:
            g2 = mgl.obter_geometria_2d_gesso(gs, dados)
            led_txt = (
                f"{g2['comprimento_led_m']:.2f}m ({gs['potencia_led_w_m']:.0f}W/m • {gs['temp_cor_led'].split(' ')[0]}) • {gs['quadro_id']}/{gs['circuito']}"
                if gs.get("tem_led_indireto")
                else "Sem LED"
            )
            tipo_limpo = str(gs["tipo_gesso"]).split("(")[0].strip()
            modo_limpo = str(gs["modo_geometria"]).split("(")[0].strip()
            rows_t.append([
                Paragraph(gs["id"], st_tdb),
                Paragraph(f"<b>{tipo_limpo}</b><br/><font color='#475569'>{modo_limpo}</font>", st_td),
                Paragraph(f"Forro +{gs['altura_forro_principal']:.2f}m<br/>Sanca +{gs['altura_z']:.2f}m (Δ{gs['rebaixo_m']*100:.0f}cm)", st_td),
                Paragraph(f"L:{gs['largura_sanca']*100:.0f} | R:{gs['largura_rasgo_luz']*100:.0f} | T:{gs['altura_testeira']*100:.0f}cm<br/>Chapa {gs['espessura_placa']*100:.1f}cm", st_td),
                Paragraph(f"{g2['area_gesso_m2']:.2f} m²", st_tdb),
                Paragraph(led_txt, st_td),
            ])

        cw_t = [13 * mm, 47 * mm, 34 * mm, 36 * mm, 16 * mm, rt_w - 146 * mm]
        tbl_g = Table(rows_t, colWidths=cw_t, repeatRows=1)
        tbl_g.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e3a5f")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 3),
            ("RIGHTPADDING", (0, 0), (-1, -1), 3),
            ("TOPPADDING", (0, 0), (-1, -1), 2.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
        ]))
        _, th_g = tbl_g.wrap(rt_w, tab_avail_h)
        y_draw_tab = max(tab_y_min, tab_y_top - th_g)
        tbl_g.drawOn(c, rt_x0, y_draw_tab)

        # Caixa de Notas Executivas de Gesso à esquerda do carimbo com quebra automática (Paragraph — zero corte!)
        notas_w = (cx0 - 4.0 * mm) - rt_x0
        notas_h = cy_top - (y0 + pad)
        if notas_w >= 45 * mm and notas_h >= 20 * mm:
            c.saveState()
            c.setFillColor(colors.HexColor("#f8fafc"))
            c.setStrokeColor(colors.HexColor("#cbd5e1"))
            c.setLineWidth(0.6)
            c.rect(rt_x0, y0 + pad, notas_w, notas_h, fill=1, stroke=1)
            c.setFillColor(colors.HexColor("#1e3a5f"))
            c.setFont("Helvetica-Bold", 6.3)
            c.drawString(rt_x0 + 2.5 * mm, cy_top - 4.5 * mm, "NOTAS EXECUTIVAS DE GESSO (ABNT NBR 15758):")

            notas_lin = [
                "1. Utilizar chapas RU (Verde) em banheiros/áreas úmidas e ST em áreas secas.",
                "2. Estrutura em perfis metálicos F530 com tirantes rígidos a cada ≤ 1,20 m.",
                "3. Conferir medidas no local antes da execução de rasgos, cortineiros e ilhas.",
                "4. Prever fonte/driver 24V em alçapão técnico ou ponto de fácil acesso.",
                "5. Tratar juntas com fita microperfurada e massa própria antes da pintura.",
            ]
            w_ng = max(30.0, notas_w - 5.0 * mm)
            h_ng = max(12.0, notas_h - 7.5 * mm)
            for fsz_g in (5.5, 5.1, 4.7):
                st_ng = ParagraphStyle(f"gn_{fsz_g}", fontName="Helvetica", fontSize=fsz_g, leading=fsz_g + 1.15, textColor=colors.HexColor("#334155"))
                ps_g = [Paragraph(nl, st_ng) for nl in notas_lin]
                hs_g = [p.wrap(w_ng, h_ng)[1] for p in ps_g]
                if sum(hs_g) + len(ps_g) * 1.0 <= h_ng or fsz_g == 4.7:
                    yn = cy_top - 6.8 * mm
                    for p, hp in zip(ps_g, hs_g):
                        if yn - hp < y0 + pad + 1.2 * mm:
                            break
                        p.drawOn(c, rt_x0 + 2.5 * mm, yn - hp)
                        yn -= (hp + 1.0)
                    break
            c.restoreState()

        folhas_geradas += 1

    return folhas_geradas


def gerar_pdf_a3_detalhamento_gesso(
    dados: dict,
    cfg_global: dict,
    ambiente_filtro: str | None = None,
) -> bytes:
    """Gera PDF A3 (Paisagem ABNT) contendo as pranchas de Planta do Forro + Corte 1:5 do Gesso Complexo."""
    from reportlab.lib.pagesizes import A3, landscape
    from reportlab.pdfgen import canvas as rl_canvas

    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf, pagesize=landscape(A3))
    c.setTitle(f"Detalhamento de Gesso Complexo — {ambiente_filtro or 'Todos os Ambientes'}")
    c.setAuthor(str(ecfg.normalizar_cfg_escritorio(cfg_global).get("nome_escritorio") or "Gerador BIM"))
    n_f = desenhar_pranchas_gesso_no_canvas(
        c, dados, cfg_global, ambiente_filtro=ambiente_filtro, codigo_prefixo="ARQ-GES", ja_tem_pagina_anterior=False
    )
    if n_f == 0:
        _desenhar_moldura_e_carimbo_a3(
            c, cfg_global,
            titulo_prancha="DETALHAMENTO DE GESSO COMPLEXO",
            codigo_prancha="ARQ-GES-01",
            escala_txt="S/E",
            subtitulo="Nenhuma peça ativa cadastrada",
        )
    c.save()
    return buf.getvalue()




# ==============================================================================
# UTILITÁRIOS COMPARTILHADOS PARA PRANCHAS DE DETALHAMENTO POR AMBIENTE (1:25)
# ==============================================================================

def _filtrar_ambientes_detalhamento(dados: dict, ambientes_filtro=None) -> list[dict]:
    ambs = [a for a in (dados.get("ambientes") or []) if isinstance(a, dict) and a.get("nome")]
    if ambientes_filtro is None:
        return ambs
    if isinstance(ambientes_filtro, (list, tuple, set)):
        if len(ambientes_filtro) == 0:
            return []
        f_set = {str(x).strip() for x in ambientes_filtro}
    else:
        s_f = str(ambientes_filtro).strip()
        if not s_f:
            return ambs
        f_set = {s_f}
    return [a for a in ambs if str(a.get("nome") or "").strip() in f_set]


def _bounds_amb_seguro(amb: dict) -> tuple[float, float, float, float, list[tuple[float, float]]]:
    poly = amb.get("poligono") or []
    pts = [(float(p[0]), float(p[1])) for p in poly if isinstance(p, (list, tuple)) and len(p) >= 2]
    if len(pts) >= 3:
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        return min(xs), min(ys), max(xs), max(ys), pts
    b = amb.get("bounds") or [0.0, 0.0, 3.0, 3.0]
    x0, y0, x1, y1 = float(b[0]), float(b[1]), float(b[2]), float(b[3])
    return x0, y0, x1, y1, [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]


def _ponto_no_ambiente(x: float, y: float, amb: dict, tol: float = 0.28) -> bool:
    ax0, ay0, ax1, ay1, _ = _bounds_amb_seguro(amb)
    return (ax0 - tol) <= float(x) <= (ax1 + tol) and (ay0 - tol) <= float(y) <= (ay1 + tol)


def _desenhar_mobiliario_leve_ambiente_pdf(c, dados: dict, amb: dict, px_fn, py_fn, lw_pt: float = 0.28, cor_hex: str = "#cbd5e1"):
    from reportlab.lib import colors
    c.saveState()
    c.setStrokeColor(colors.HexColor(cor_hex))
    c.setLineWidth(lw_pt)
    for lista_k in ("moveis", "humanizacao"):
        for mv in dados.get(lista_k) or []:
            if not isinstance(mv, dict) or not mv.get("ativo", True):
                continue
            mx, my = float(mv.get("cx", 0.0)), float(mv.get("cy", 0.0))
            if not _ponto_no_ambiente(mx, my, amb, tol=0.30):
                continue
            lx, ly = float(mv.get("largura", 0.6)) * 0.5, float(mv.get("profundidade", 0.55)) * 0.5
            rot = math.radians(float(mv.get("rotacao_graus", 0.0)))
            cr, sr = math.cos(rot), math.sin(rot)
            pts = [(mx + ux * cr - uy * sr, my + ux * sr + uy * cr) for ux, uy in ((-lx, -ly), (lx, -ly), (lx, ly), (-lx, ly))]
            p = c.beginPath()
            p.moveTo(px_fn(pts[0][0]), py_fn(pts[0][1]))
            for pt in pts[1:]:
                p.lineTo(px_fn(pt[0]), py_fn(pt[1]))
            p.close()
            c.drawPath(p, fill=0, stroke=1)
    c.restoreState()


def _desenhar_paredes_e_esquadrias_ambiente_pdf(
    c, dados: dict, amb: dict, px_fn, py_fn,
    lw_par: float = 1.45, cor_par: str = "#0f172a",
    lw_esq: float = 0.95, cor_esq: str = "#1e293b",
):
    from reportlab.lib import colors
    ax0, ay0, ax1, ay1, pts_amb = _bounds_amb_seguro(amb)
    c.saveState()
    if len(pts_amb) >= 3:
        pr = list(pts_amb)
        if pr[0] != pr[-1]:
            pr.append(pr[0])
        c.setFillColor(colors.HexColor("#ffffff"))
        c.setStrokeColor(colors.HexColor(cor_par))
        c.setLineWidth(lw_par)
        pa = c.beginPath()
        pa.moveTo(px_fn(pr[0][0]), py_fn(pr[0][1]))
        for pt in pr[1:]:
            pa.lineTo(px_fn(pt[0]), py_fn(pt[1]))
        pa.close()
        c.drawPath(pa, fill=1, stroke=1)

    c.setStrokeColor(colors.HexColor(cor_par))
    c.setLineWidth(lw_par)
    tol_w = 0.45
    for w in dados.get("paredes") or []:
        x1, y1, x2, y2 = float(w["x1"]), float(w["y1"]), float(w["x2"]), float(w["y2"])
        if max(x1, x2) < ax0 - tol_w or min(x1, x2) > ax1 + tol_w or max(y1, y2) < ay0 - tol_w or min(y1, y2) > ay1 + tol_w:
            continue
        c.line(px_fn(x1), py_fn(y1), px_fn(x2), py_fn(y2))

    for esq in dados.get("esquadrias") or []:
        if not esq.get("ativa", True):
            continue
        p1, p2 = esq.get("p1_vao"), esq.get("p2_vao")
        if not (p1 and p2):
            continue
        mx, my = 0.5 * (float(p1[0]) + float(p2[0])), 0.5 * (float(p1[1]) + float(p2[1]))
        if not _ponto_no_ambiente(mx, my, amb, tol=0.35):
            continue
        eh_p = str(esq.get("tipo") or "") == "Porta"
        c.setStrokeColor(colors.HexColor("#b45309" if eh_p else "#0369a1"))
        c.setLineWidth(lw_esq * 1.15)
        c.line(px_fn(p1[0]), py_fn(p1[1]), px_fn(p2[0]), py_fn(p2[1]))
        if eh_p:
            dx_e, dy_e = float(p2[0]) - float(p1[0]), float(p2[1]) - float(p1[1])
            L_e = math.hypot(dx_e, dy_e)
            if L_e > 0.25:
                nx_e, ny_e = -dy_e / L_e, dx_e / L_e
                cx_a, cy_a = 0.5 * (ax0 + ax1), 0.5 * (ay0 + ay1)
                if (cx_a - float(p1[0])) * nx_e + (cy_a - float(p1[1])) * ny_e < 0:
                    nx_e, ny_e = -nx_e, -ny_e
                c.setLineWidth(lw_esq * 0.75)
                c.line(px_fn(p1[0]), py_fn(p1[1]), px_fn(float(p1[0]) + nx_e * L_e), py_fn(float(p1[1]) + ny_e * L_e))
                c.setDash(2.0, 1.5)
                c.line(px_fn(float(p1[0]) + nx_e * L_e), py_fn(float(p1[1]) + ny_e * L_e), px_fn(p2[0]), py_fn(p2[1]))
                c.setDash()
        c.setFillColor(colors.HexColor(cor_esq))
        c.setFont("Helvetica-Bold", 5.8)
        c.drawCentredString(px_fn(mx), py_fn(my) + 2.5, str(esq.get("id") or ""))
    c.restoreState()


def _desenhar_quadros_ambiente_pdf(c, dados: dict, amb: dict, px_fn, py_fn):
    from reportlab.lib import colors
    c.saveState()
    for q in dados.get("quadros_eletricos") or []:
        if not isinstance(q, dict) or not q.get("ativo", True):
            continue
        qx, qy = float(q.get("cx", 0.0)), float(q.get("cy", 0.0))
        if not _ponto_no_ambiente(qx, qy, amb, tol=0.35):
            continue
        rot_q_pdf = float(q.get("rotacao_graus", 0.0)) % 360.0
        qpx, qpy = px_fn(qx), py_fn(qy)
        c.saveState()
        c.translate(qpx, qpy)
        c.rotate(rot_q_pdf)
        c.setFillColor(colors.HexColor("#dbeafe"))
        c.setStrokeColor(colors.HexColor("#1d4ed8"))
        c.setLineWidth(1.3)
        c.rect(-6.0, -3.5, 12.0, 7.0, fill=1, stroke=1)
        p_t = c.beginPath()
        p_t.moveTo(-6.0, -3.5)
        p_t.lineTo(6.0, -3.5)
        p_t.lineTo(6.0, 3.5)
        p_t.close()
        c.setFillColor(colors.HexColor("#1d4ed8"))
        c.drawPath(p_t, fill=1, stroke=0)
        # Borda frontal reforçada voltada para o ambiente (+Y local)
        c.setStrokeColor(colors.HexColor("#0f172a"))
        c.setLineWidth(1.8)
        c.line(-6.0, 3.5, 6.0, 3.5)
        c.restoreState()
        c.setFillColor(colors.HexColor("#1d4ed8"))
        c.setFont("Helvetica-Bold", 6.2)
        c.drawString(qpx + 7.5, qpy - 2.0, str(q.get("id") or "QDG"))
    c.restoreState()


_CORES_SISTEMA_HIDRO = {
    "AF": ("#2563eb", "Água Fria (AF)"),
    "AQ": ("#dc2626", "Água Quente (AQ)"),
    "ESG": ("#92400e", "Esgoto (ESG)"),
    "AP": ("#0d9488", "Águas Pluviais (AP)"),
}


def _obter_tubulacoes_3d_hidro_unico(dados: dict, cfg_global: dict) -> dict:
    """Calcula `tubulacoes_3d` da hidráulica UMA única vez para ser compartilhada entre todos os ambientes."""
    if not (dados.get("hidro_pontos") or dados.get("hidro_nos")):
        return {}
    try:
        from motores import motor_hidraulica as _mhid
        if hasattr(_mhid, "gerar_malhas_3d_hidraulica"):
            h3 = _mhid.gerar_malhas_3d_hidraulica(dados, cfg_global) or {}
            return h3.get("tubulacoes_3d") or {}
    except Exception:
        pass
    return {}


def _coletar_tubos_hidro_ambiente(
    dados: dict,
    cfg_global: dict,
    amb: dict,
    tubulacoes_3d_cache: dict | None = None,
) -> tuple[list[dict], list[dict], list[dict]]:
    amb_nome = str(amb.get("nome") or "").strip()
    z_piso = float(amb.get("nivel_piso", cfg_global.get("nivel_piso_base", 0.0)))
    z_forro = z_piso + float(amb.get("altura_gesso", 2.60)) if amb.get("tem_gesso", True) else float(cfg_global.get("nivel_laje_sup", 2.90))

    pts_amb = [
        hp for hp in (dados.get("hidro_pontos") or [])
        if isinstance(hp, dict) and hp.get("ativo", True)
        and _pertence_ao_ambiente_estrito(hp, amb, "cx", "cy", tol_sem_amb=0.10)
    ]
    nos_amb = [
        hn for hn in (dados.get("hidro_nos") or [])
        if isinstance(hn, dict) and hn.get("ativo", True)
        and _pertence_ao_ambiente_estrito(hn, amb, "cx", "cy", tol_sem_amb=0.14)
    ]

    segs_3d: list[dict] = []
    t3 = tubulacoes_3d_cache if tubulacoes_3d_cache is not None else _obter_tubulacoes_3d_hidro_unico(dados, cfg_global)
    if t3:
        for ch_s, sis_u in (("af", "AF"), ("aq", "AQ"), ("esg", "ESG"), ("ap", "AP")):
            for rota in t3.get(ch_s) or []:
                pts_r = rota.get("pts") or []
                dn_r = int(rota.get("dn_mm") or rota.get("dn") or (25 if sis_u in ("AF", "AQ") else 50))
                for k in range(len(pts_r) - 1):
                    p1, p2 = pts_r[k], pts_r[k + 1]
                    if _ponto_no_ambiente(p1[0], p1[1], amb, tol=0.16) or _ponto_no_ambiente(p2[0], p2[1], amb, tol=0.16):
                        segs_3d.append({"sistema": sis_u, "p1": (float(p1[0]), float(p1[1]), float(p1[2])), "p2": (float(p2[0]), float(p2[1]), float(p2[2])), "dn": dn_r})

    if not segs_3d and pts_amb:
        z_bar_af = min(z_forro + 0.08, z_piso + 2.70)
        for hp in pts_amb:
            hx, hy = float(hp.get("cx", 0.0)), float(hp.get("cy", 0.0))
            zh = z_piso + float(hp.get("altura_m", 0.60))
            if hp.get("usa_af", True):
                segs_3d.append({"sistema": "AF", "p1": (hx, hy, z_bar_af), "p2": (hx, hy, zh), "dn": int(hp.get("dn_af_manual_mm") or 25)})
            if hp.get("usa_aq", False):
                segs_3d.append({"sistema": "AQ", "p1": (hx + 0.08, hy, z_bar_af), "p2": (hx + 0.08, hy, zh), "dn": int(hp.get("dn_aq_manual_mm") or 22)})
            if hp.get("usa_esg", True):
                segs_3d.append({"sistema": "ESG", "p1": (hx, hy, zh), "p2": (hx, hy, z_piso - 0.12), "dn": int(hp.get("dn_esg_manual_mm") or 50)})

    return pts_amb, nos_amb, segs_3d


def _desenhar_faixa_perigo_furo_pdf(c, x1: float, y1: float, x2: float, y2: float, raio_pt: float):
    """Desenha a Faixa de Perigo de Furo (±10 cm de cada lado do eixo) com hachura leve diagonal."""
    from reportlab.lib import colors
    dx, dy = x2 - x1, y2 - y1
    L = math.hypot(dx, dy)
    if L < 1.5:
        return
    nx, ny = -dy / L * raio_pt, dx / L * raio_pt
    pts = [(x1 - nx, y1 - ny), (x2 - nx, y2 - ny), (x2 + nx, y2 + ny), (x1 + nx, y1 + ny)]

    c.saveState()
    p = c.beginPath()
    p.moveTo(pts[0][0], pts[0][1])
    for pt in pts[1:]:
        p.lineTo(pt[0], pt[1])
    p.close()

    c.setFillColor(colors.Color(0.99, 0.65, 0.65, alpha=0.18))
    c.drawPath(p, fill=1, stroke=0)

    c.saveState()
    c.clipPath(p, stroke=0, fill=0)
    xs_b = [pt[0] for pt in pts]
    ys_b = [pt[1] for pt in pts]
    bx0, bx1, by0, by1 = min(xs_b), max(xs_b), min(ys_b), max(ys_b)
    c.setStrokeColor(colors.Color(0.86, 0.15, 0.15, alpha=0.32))
    c.setLineWidth(0.32)
    step = 4.5
    pos = -(by1 - by0)
    while pos < (bx1 - bx0) + (by1 - by0):
        c.line(bx0 + pos, by0, bx0 + pos + (by1 - by0), by1)
        pos += step
    c.restoreState()

    c.setStrokeColor(colors.Color(0.86, 0.15, 0.15, alpha=0.55))
    c.setLineWidth(0.38)
    c.setDash(2.2, 1.8)
    c.drawPath(p, fill=0, stroke=1)
    c.setDash()
    c.restoreState()


def desenhar_pranchas_hidro_ambientes_no_canvas(
    c,
    dados: dict,
    cfg_global: dict,
    ambientes_filtro=None,
    escala_pref: str = "1:25",
    codigo_prefixo: str = "HID-DET",
    ja_tem_pagina_anterior: bool = False,
) -> int:
    """Pranchas A3 de Hidráulica por Ambiente em 1:25: Planta + Vistas das Paredes c/ Faixa ±10cm de Perigo de Furo."""
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, Table, TableStyle

    ambs = _filtrar_ambientes_detalhamento(dados, ambientes_filtro)
    st_th = ParagraphStyle("h_th", fontName="Helvetica-Bold", fontSize=5.8, leading=7.0, textColor=colors.white)
    st_td = ParagraphStyle("h_td", fontName="Helvetica", fontSize=5.6, leading=6.8, textColor=colors.HexColor("#0f172a"))
    st_tdb = ParagraphStyle("h_tdb", fontName="Helvetica-Bold", fontSize=5.6, leading=6.8, textColor=colors.HexColor("#0f172a"))

    t3_unico = _obter_tubulacoes_3d_hidro_unico(dados, cfg_global) if ambs else {}
    folhas = 0
    for amb in ambs:
        pts_amb, nos_amb, segs_3d = _coletar_tubos_hidro_ambiente(dados, cfg_global, amb, tubulacoes_3d_cache=t3_unico)
        if not pts_amb and not nos_amb and not segs_3d and ambientes_filtro is None:
            continue
        if ja_tem_pagina_anterior or folhas > 0:
            c.showPage()

        amb_nome = str(amb.get("nome") or "Ambiente")
        ax0, ay0, ax1, ay1, _ = _bounds_amb_seguro(amb)
        larg_m = max(0.8, ax1 - ax0)
        alt_m = max(0.8, ay1 - ay0)
        z_piso = float(amb.get("nivel_piso", cfg_global.get("nivel_piso_base", 0.0)))
        pd_m = float(amb.get("altura_gesso", 2.60)) if amb.get("tem_gesso", True) else max(2.20, float(cfg_global.get("nivel_laje_sup", 2.90)) - z_piso)
        z_teto = z_piso + pd_m

        den = _escolher_escala_abnt(larg_m + 0.4, alt_m + 0.4, 150.0, 210.0, escala_pref or "1:25")
        escala_txt = f"1:{den}"
        cod_prancha = f"{codigo_prefixo}-{folhas + 1:02d}"

        x0, y0, x1, y1, cx0, cy_top = _desenhar_moldura_e_carimbo_a3(
            c, cfg_global,
            titulo_prancha=f"DETALHAMENTO HIDROSSANITÁRIO — {amb_nome.upper()}",
            codigo_prancha=cod_prancha,
            escala_txt=escala_txt,
            subtitulo="Planta + Vistas c/ Faixa de Perigo de Furo (±10cm)",
        )

        pad = 4.0 * mm
        pt_m_nom = (1000.0 / float(den)) * mm

        pl_x0, pl_y0 = x0 + pad, y0 + pad
        pl_w, pl_h = (x1 - x0) * 0.36, (y1 - y0) - 2 * pad

        c.saveState()
        c.setFillColor(colors.white)
        c.setStrokeColor(colors.HexColor("#cbd5e1"))
        c.setLineWidth(0.7)
        c.rect(pl_x0, pl_y0, pl_w, pl_h, fill=1, stroke=1)
        c.setFillColor(colors.HexColor("#0c4a6e"))
        c.rect(pl_x0, pl_y0 + pl_h - 7.0 * mm, pl_w, 7.0 * mm, fill=1, stroke=0)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 7.4)
        c.drawString(pl_x0 + 2.5 * mm, pl_y0 + pl_h - 4.8 * mm, f"PLANTA HIDRÁULICA — {amb_nome.upper()}")
        c.drawRightString(pl_x0 + pl_w - 2.5 * mm, pl_y0 + pl_h - 4.8 * mm, f"ESC. {escala_txt}")

        pt_m_pl = min(pt_m_nom, (pl_w - 22 * mm) / max(0.6, larg_m), (pl_h - 32 * mm) / max(0.6, alt_m))
        cx_pl, cy_pl = pl_x0 + pl_w * 0.50, pl_y0 + (pl_h - 14 * mm) * 0.50
        mid_x, mid_y = 0.5 * (ax0 + ax1), 0.5 * (ay0 + ay1)

        def px(xm: float) -> float:
            return cx_pl + (float(xm) - mid_x) * pt_m_pl

        def py(ym: float) -> float:
            return cy_pl + (float(ym) - mid_y) * pt_m_pl

        # Recorte ESTRITO dentro do quadro da planta (impede paredes e tubos de invadirem o resto da folha!)
        c.saveState()
        clip_hp = c.beginPath()
        clip_hp.rect(pl_x0 + 1.0 * mm, pl_y0 + 9.0 * mm, pl_w - 2.0 * mm, pl_h - 16.5 * mm)
        c.clipPath(clip_hp, stroke=0, fill=0)

        _desenhar_mobiliario_leve_ambiente_pdf(c, dados, amb, px, py, lw_pt=0.25, cor_hex="#cbd5e1")
        _desenhar_paredes_e_esquadrias_ambiente_pdf(c, dados, amb, px, py, lw_par=1.35, lw_esq=0.85)

        for sg in segs_3d:
            cor_s = _CORES_SISTEMA_HIDRO.get(sg["sistema"], ("#2563eb", ""))[0]
            p1, p2 = sg["p1"], sg["p2"]
            if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) > 0.02:
                c.setStrokeColor(colors.HexColor(cor_s))
                c.setLineWidth(1.3)
                c.line(px(p1[0]), py(p1[1]), px(p2[0]), py(p2[1]))

        col_hp = _ColisorPtPDF(limites_pt=(pl_x0 + 2.5 * mm, pl_y0 + 10.5 * mm, pl_x0 + pl_w - 2.5 * mm, pl_y0 + pl_h - 9.0 * mm))
        # Cotas externas da planta + indicações das vistas (com halo branco e registradas no colisor!)
        _cota_h_pdf(c, px(ax0), px(ax1), py(ay1) + 8.5 * mm, f"{larg_m:.2f} m", colors.HexColor("#0f172a"), 2.6)
        _cota_v_pdf(c, px(ax0) - 9.5 * mm, py(ay0), py(ay1), f"{alt_m:.2f} m", colors.HexColor("#0f172a"), lado="esq")
        col_hp.registrar(px(ax0) - 16 * mm, py(ay0) - 3 * mm, px(ax0) - 5 * mm, py(ay1) + 3 * mm)
        col_hp.registrar(px(ax0) - 2 * mm, py(ay1) + 6 * mm, px(ax1) + 2 * mm, py(ay1) + 14 * mm)

        for v_lbl, vx_a, vy_a in (
            ("VISTA NORTE (+Y)", px(mid_x), py(ay1) + 3.2 * mm),
            ("VISTA SUL (-Y)", px(mid_x), py(ay0) - 5.2 * mm),
            ("LESTE", px(ax1) + 6.5 * mm, py(mid_y)),
            ("OESTE", px(ax0) - 5.5 * mm, py(mid_y)),
        ):
            _desenhar_label_pt_livre(c, col_hp, vx_a, vy_a, [(v_lbl, "Helvetica-Bold", 5.6, "#0369a1")], prefer_offsets=[(0.0, 0.0), (0.0, 4.0), (0.0, -4.0)], pad_box=1.2)

        for hp in pts_amb:
            hx, hy = float(hp.get("cx", 0.0)), float(hp.get("cy", 0.0))
            cor_p = "#dc2626" if hp.get("usa_aq") else ("#2563eb" if hp.get("usa_af", True) else "#92400e")
            c.setFillColor(colors.HexColor(cor_p))
            c.setStrokeColor(colors.HexColor("#0f172a"))
            c.setLineWidth(0.7)
            c.circle(px(hx), py(hy), 3.0, fill=1, stroke=1)
            col_hp.registrar_centro(px(hx), py(hy), 7.0, 7.0)

        for hn in nos_amb:
            nx_h, ny_h = float(hn.get("cx", 0.0)), float(hn.get("cy", 0.0))
            cor_n = _CORES_SISTEMA_HIDRO.get(str(hn.get("sistema") or "AF").upper(), ("#0284c7", ""))[0]
            c.setFillColor(colors.white)
            c.setStrokeColor(colors.HexColor(cor_n))
            c.setLineWidth(1.0)
            c.rect(px(nx_h) - 3.0, py(ny_h) - 3.0, 6.0, 6.0, fill=1, stroke=1)
            col_hp.registrar_centro(px(nx_h), py(ny_h), 7.5, 7.5)

        for hp in pts_amb:
            hx, hy = float(hp.get("cx", 0.0)), float(hp.get("cy", 0.0))
            cor_p = "#dc2626" if hp.get("usa_aq") else ("#2563eb" if hp.get("usa_af", True) else "#92400e")
            _desenhar_label_pt_livre(
                c, col_hp, px(hx), py(hy),
                [(f"{hp.get('id')} (h={float(hp.get('altura_m', 0.6)):.2f})", "Helvetica-Bold", 5.2, cor_p)],
                cor_leader=cor_p, pad_box=1.2,
            )

        for hn in nos_amb:
            nx_h, ny_h = float(hn.get("cx", 0.0)), float(hn.get("cy", 0.0))
            cor_n = _CORES_SISTEMA_HIDRO.get(str(hn.get("sistema") or "AF").upper(), ("#0284c7", ""))[0]
            _desenhar_label_pt_livre(
                c, col_hp, px(nx_h), py(ny_h),
                [(str(hn.get("id") or "HN"), "Helvetica-Bold", 5.0, cor_n)],
                cor_leader=cor_n, pad_box=1.2,
            )
        c.restoreState()  # fim do clip da planta hidráulica

        ly_l = pl_y0 + 3.0 * mm
        _desenhar_faixa_perigo_furo_pdf(c, pl_x0 + 4 * mm, ly_l + 1.8 * mm, pl_x0 + 13 * mm, ly_l + 1.8 * mm, 2.2 * mm)
        c.setFillColor(colors.HexColor("#991b1b"))
        c.setFont("Helvetica-Bold", 5.6)
        c.drawString(pl_x0 + 15 * mm, ly_l + 0.8 * mm, "ÁREA DE PERIGO DE FURO (±10 cm do eixo da tubulação)")
        c.restoreState()

        # Vistas das paredes com tubulações (Escala 1:25) + Faixa ±10cm + Cadeia Limpa de Cotas!
        rt_x0 = pl_x0 + pl_w + 3.5 * mm
        rt_w = (x1 - pad) - rt_x0
        vis_y0 = cy_top + 40 * mm
        vis_h = (y1 - pad) - vis_y0

        paredes_defs = [
            ("VISTA PAREDE NORTE (+Y)", larg_m, lambda x, y: (x - ax0, ay1 - y)),
            ("VISTA PAREDE LESTE (+X)", alt_m, lambda x, y: (ay1 - y, ax1 - x)),
            ("VISTA PAREDE SUL (-Y)", larg_m, lambda x, y: (ax1 - x, y - ay0)),
            ("VISTA PAREDE OESTE (-X)", alt_m, lambda x, y: (y - ay0, x - ax0)),
        ]
        # Cada ponto hidráulico entra na parede MAIS PRÓXIMA (evita duplicar o mesmo ponto de canto em 2 paredes!)
        pts_por_parede: dict[int, list[tuple[float, dict]]] = {0: [], 1: [], 2: [], 3: []}
        for hp in pts_amb:
            hx_i, hy_i = float(hp.get("cx", 0)), float(hp.get("cy", 0))
            melhor_pi = None
            melhor_d = 1e9
            melhor_u = 0.0
            for pi_idx, (_, L_p, fn_uv) in enumerate(paredes_defs):
                up, dist_p = fn_uv(hx_i, hy_i)
                if -0.06 <= up <= L_p + 0.06 and -0.10 <= dist_p <= 0.35:
                    if abs(dist_p) < melhor_d:
                        melhor_d = abs(dist_p)
                        melhor_pi = pi_idx
                        melhor_u = max(0.0, min(L_p, up))
            if melhor_pi is not None:
                pts_por_parede[melhor_pi].append((melhor_u, hp))

        paredes_ativas = []
        for pi_idx, (tit_p, L_p, fn_uv) in enumerate(paredes_defs):
            pts_p = pts_por_parede[pi_idx]
            segs_p = []
            for sg in segs_3d:
                u1, d1 = fn_uv(sg["p1"][0], sg["p1"][1])
                u2, d2 = fn_uv(sg["p2"][0], sg["p2"][1])
                if max(d1, d2) <= 0.32 and min(d1, d2) >= -0.12 and max(u1, u2) >= -0.04 and min(u1, u2) <= L_p + 0.04:
                    segs_p.append((max(0.0, min(L_p, u1)), sg["p1"][2], max(0.0, min(L_p, u2)), sg["p2"][2], sg))
            if pts_p or segs_p:
                paredes_ativas.append((tit_p, L_p, pts_p, segs_p))
        if not paredes_ativas:
            paredes_ativas = [(paredes_defs[0][0], paredes_defs[0][1], [], [])]

        n_v = min(4, len(paredes_ativas))
        n_cols_v = 1 if n_v == 1 else 2
        n_rows_v = 1 if n_v <= 2 else 2
        gap_v = 3.0 * mm
        cell_w = (rt_w - (n_cols_v - 1) * gap_v) / n_cols_v
        cell_h = (vis_h - (n_rows_v - 1) * gap_v) / n_rows_v

        for iv, (tit_p, L_p, pts_p, segs_p) in enumerate(paredes_ativas[:4]):
            col_i, row_i = iv % n_cols_v, iv // n_cols_v
            vx0 = rt_x0 + col_i * (cell_w + gap_v)
            vy0 = vis_y0 + (n_rows_v - 1 - row_i) * (cell_h + gap_v)

            c.saveState()
            c.setFillColor(colors.HexColor("#f8fafc"))
            c.setStrokeColor(colors.HexColor("#cbd5e1"))
            c.setLineWidth(0.65)
            c.rect(vx0, vy0, cell_w, cell_h, fill=1, stroke=1)
            c.setFillColor(colors.HexColor("#1e3a5f"))
            c.rect(vx0, vy0 + cell_h - 6.0 * mm, cell_w, 6.0 * mm, fill=1, stroke=0)
            c.setFillColor(colors.white)
            c.setFont("Helvetica-Bold", 6.4)
            c.drawString(vx0 + 2.2 * mm, vy0 + cell_h - 4.2 * mm, f"{tit_p}  •  HACHURA = PERIGO FURO ±10cm")
            c.drawRightString(vx0 + cell_w - 2.2 * mm, vy0 + cell_h - 4.2 * mm, f"ESC. {escala_txt}")

            # Clip estrito dentro da célula da vista
            clip_v = c.beginPath()
            clip_v.rect(vx0 + 0.8 * mm, vy0 + 0.8 * mm, cell_w - 1.6 * mm, cell_h - 7.0 * mm)
            c.clipPath(clip_v, stroke=0, fill=0)

            pt_m_v = min(pt_m_nom, (cell_w - 28 * mm) / max(0.6, L_p), (cell_h - 26 * mm) / max(1.5, pd_m + 0.25))
            ox_v = vx0 + 0.5 * (cell_w - L_p * pt_m_v)
            oy_v = vy0 + 12.0 * mm

            def ux(u_m: float) -> float:
                return ox_v + float(u_m) * pt_m_v

            def uz(z_m: float) -> float:
                return oy_v + (float(z_m) - z_piso) * pt_m_v

            c.setFillColor(colors.white)
            c.setStrokeColor(colors.HexColor("#334155"))
            c.setLineWidth(1.0)
            c.rect(ux(0.0), uz(z_piso), L_p * pt_m_v, pd_m * pt_m_v, fill=1, stroke=1)

            raio_10cm_pt = 0.10 * pt_m_v
            for u1, z1, u2, z2, _ in segs_p:
                z1c = max(z_piso - 0.10, min(z_teto + 0.15, z1))
                z2c = max(z_piso - 0.10, min(z_teto + 0.15, z2))
                _desenhar_faixa_perigo_furo_pdf(c, ux(u1), uz(z1c), ux(u2), uz(z2c), raio_10cm_pt)

            for u1, z1, u2, z2, sg in segs_p:
                cor_s = _CORES_SISTEMA_HIDRO.get(sg["sistema"], ("#2563eb", ""))[0]
                z1c = max(z_piso - 0.10, min(z_teto + 0.15, z1))
                z2c = max(z_piso - 0.10, min(z_teto + 0.15, z2))
                c.setStrokeColor(colors.HexColor(cor_s))
                c.setLineWidth(1.55)
                c.line(ux(u1), uz(z1c), ux(u2), uz(z2c))

            col_v = _ColisorPtPDF(limites_pt=(vx0 + 2.0 * mm, vy0 + 11.5 * mm, vx0 + cell_w - 2.0 * mm, vy0 + cell_h - 7.5 * mm))
            # Cota de Pé-Direito na borda direita (registrada no colisor)
            _cota_v_pdf(c, ux(L_p) + 4.0 * mm, uz(z_piso), uz(z_teto), f"PD {pd_m:.2f}m", colors.HexColor("#334155"))
            col_v.registrar(ux(L_p) + 2.0 * mm, uz(z_piso), ux(L_p) + 18.0 * mm, uz(z_teto))

            pts_ord = sorted(pts_p, key=lambda t: (round(t[0], 2), float(t[1].get("altura_m", 0.60))))
            # 1. Desenha todos os símbolos de ponto primeiro e registra no colisor
            for up, hp in pts_ord:
                zh = z_piso + float(hp.get("altura_m", 0.60))
                cor_p = "#dc2626" if hp.get("usa_aq") else ("#2563eb" if hp.get("usa_af", True) else "#92400e")
                c.setFillColor(colors.white)
                c.setStrokeColor(colors.HexColor(cor_p))
                c.setLineWidth(1.1)
                c.circle(ux(up), uz(zh), 2.6, fill=1, stroke=1)
                c.setFillColor(colors.HexColor(cor_p))
                c.circle(ux(up), uz(zh), 1.0, fill=1, stroke=0)
                col_v.registrar_centro(ux(up), uz(zh), 6.5, 6.5)

            # 2. Cadeia Horizontal LIMPA (1 linha encadeada + 1 linha total abaixo — ZERO sobreposição!)
            if pts_ord:
                _desenhar_cadeia_cotas_h_pt(
                    c, [u for u, _ in pts_ord], 0.0, L_p, ux, uz(z_piso) - 4.5 * mm,
                    colors.HexColor("#0f766e"), txt_off_y=1.6, min_gap_m=0.06, min_gap_pt=14.0,
                )
            _cota_h_pdf(c, ux(0.0), ux(L_p), uz(z_piso) - 9.8 * mm, f"{L_p:.2f} m", colors.HexColor("#334155"), 1.6)

            # 3. Cotas Verticais de Altura DEDUPLICADAS (somente 1 cota por coluna X e altura distinta!)
            h_cotadas: list[tuple[float, float]] = []
            for up, hp in pts_ord:
                hm = float(hp.get("altura_m", 0.60))
                if hm < 0.05:
                    continue
                if any(abs(up - pu) < 0.14 and abs(hm - ph) < 0.05 for pu, ph in h_cotadas):
                    continue
                x_c_pt = ux(up) - 3.6 * mm
                # Desloca lateralmente se já houver outra cota vertical próxima na mesma faixa X
                for pu, ph in h_cotadas:
                    if abs(ux(pu) - ux(up)) < 12.0:
                        x_c_pt -= 7.5
                if x_c_pt > vx0 + 4.0 * mm:
                    _cota_v_pdf(c, x_c_pt, uz(z_piso), uz(z_piso + hm), f"{hm:.2f}", colors.HexColor("#0369a1"), lado="esq")
                    col_v.registrar(x_c_pt - 14.0, uz(z_piso), x_c_pt + 2.0, uz(z_piso + hm))
                h_cotadas.append((up, hm))

            # 4. Etiquetas compactas (`HD03 • h=0.60m`) com anti-colisão total + leader fino!
            for up, hp in pts_ord:
                zh = z_piso + float(hp.get("altura_m", 0.60))
                hm = float(hp.get("altura_m", 0.60))
                cor_p = "#dc2626" if hp.get("usa_aq") else ("#2563eb" if hp.get("usa_af", True) else "#92400e")
                _desenhar_label_pt_livre(
                    c, col_v, ux(up), uz(zh),
                    [(f"{hp.get('id')} h={hm:.2f}m", "Helvetica-Bold", 5.0, cor_p)],
                    prefer_offsets=[(0.0, 9.0), (18.0, 6.0), (-18.0, 6.0), (0.0, 17.0), (22.0, 14.0), (-22.0, 14.0)],
                    cor_leader=cor_p, pad_box=1.2,
                )
            c.restoreState()

        # Tabela de Pontos & Conexões acima do carimbo
        rows_h = [[Paragraph("ID", st_th), Paragraph("Peça / Ponto", st_th), Paragraph("Sistemas / DN", st_th), Paragraph("Altura (m)", st_th), Paragraph("Conexões / Segurança", st_th)]]
        for hp in pts_amb[:7]:
            sis_l = []
            if hp.get("usa_af", True): sis_l.append(f"AF Ø{int(hp.get('dn_af_manual_mm') or 25)}")
            if hp.get("usa_aq", False): sis_l.append(f"AQ Ø{int(hp.get('dn_aq_manual_mm') or 22)}")
            if hp.get("usa_esg", True): sis_l.append(f"ESG Ø{int(hp.get('dn_esg_manual_mm') or 50)}")
            if hp.get("usa_ap", False): sis_l.append("AP Ø75")
            rows_h.append([
                Paragraph(str(hp.get("id") or ""), st_tdb),
                Paragraph(str(hp.get("peca") or "-")[:26], st_td),
                Paragraph(" • ".join(sis_l), st_td),
                Paragraph(f"{float(hp.get('altura_m', 0.60)):.2f} m", st_tdb),
                Paragraph(f"{str(hp.get('tipo_conexao_af') or 'Joelho 90°')[:24]} | Faixa ±10cm", st_td),
            ])
        if len(rows_h) == 1:
            rows_h.append([Paragraph("-", st_td), Paragraph("Sem pontos hidráulicos", st_td), Paragraph("-", st_td), Paragraph("-", st_td), Paragraph("Faixa ±10cm ativa", st_td)])

        cw_h = [16 * mm, 42 * mm, 44 * mm, 20 * mm, rt_w - 122 * mm]
        tbl_h = Table(rows_h, colWidths=cw_h, repeatRows=1)
        tbl_h.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0c4a6e")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cbd5e1")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 2.5), ("RIGHTPADDING", (0, 0), (-1, -1), 2.5),
            ("TOPPADDING", (0, 0), (-1, -1), 2.0), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.0),
        ]))
        _, th_h = tbl_h.wrap(rt_w, 36 * mm)
        tbl_h.drawOn(c, rt_x0, max(cy_top + 2 * mm, vis_y0 - 2.5 * mm - th_h))

        notas_w = (cx0 - 3.5 * mm) - rt_x0
        if notas_w >= 45 * mm:
            c.saveState()
            c.setFillColor(colors.HexColor("#fef2f2"))
            c.setStrokeColor(colors.HexColor("#dc2626"))
            c.setLineWidth(0.75)
            c.rect(rt_x0, y0 + pad, notas_w, cy_top - (y0 + pad), fill=1, stroke=1)
            c.setFillColor(colors.HexColor("#991b1b"))
            c.setFont("Helvetica-Bold", 6.4)
            c.drawString(rt_x0 + 2.5 * mm, cy_top - 4.5 * mm, "ATENÇÃO — ÁREA DE PERIGO DE PERFURAÇÃO (±10 cm):")
            c.setFillColor(colors.HexColor("#334155"))
            c.setFont("Helvetica", 5.5)
            for idx_n, nl in enumerate([
                "1. A hachura vermelha leve indica 10 cm para cada lado do eixo de TODA tubulação.",
                "2. PROIBIDO furar paredes dentro da faixa hachurada (instalação de móveis/acessórios).",
                "3. Conferir alturas (h) a partir do piso acabado antes do chumbamento das conexões.",
                "4. Testar estanqueidade sob pressão (NBR 5626 / NBR 8160) antes de fechar os rasgos.",
            ]):
                c.drawString(rt_x0 + 2.5 * mm, cy_top - (9.0 + idx_n * 3.8) * mm, nl[:74])
            c.restoreState()

        folhas += 1
    return folhas


def desenhar_pranchas_eletrica_ambientes_no_canvas(
    c,
    dados: dict,
    cfg_global: dict,
    ambientes_filtro=None,
    escala_pref: str = "1:25",
    codigo_prefixo: str = "ELE-DET",
    ja_tem_pagina_anterior: bool = False,
) -> int:
    """Pranchas A3 de Elétrica por Ambiente em 1:25 (SOMENTE Planta Baixa — sem vistas de paredes)."""
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, Table, TableStyle

    ambs = _filtrar_ambientes_detalhamento(dados, ambientes_filtro)
    st_th = ParagraphStyle("e_th", fontName="Helvetica-Bold", fontSize=5.8, leading=7.0, textColor=colors.white)
    st_td = ParagraphStyle("e_td", fontName="Helvetica", fontSize=5.5, leading=6.7, textColor=colors.HexColor("#0f172a"))
    st_tdb = ParagraphStyle("e_tdb", fontName="Helvetica-Bold", fontSize=5.5, leading=6.7, textColor=colors.HexColor("#0f172a"))

    folhas = 0
    for amb in ambs:
        amb_nome = str(amb.get("nome") or "Ambiente")
        pts_el = [
            el for el in (dados.get("eletrica") or [])
            if isinstance(el, dict) and el.get("ativa", True)
            and _pertence_ao_ambiente_estrito(el, amb, "x", "y", tol_sem_amb=0.10)
        ]
        if not pts_el and ambientes_filtro is None:
            continue
        if ja_tem_pagina_anterior or folhas > 0:
            c.showPage()

        ax0, ay0, ax1, ay1, _ = _bounds_amb_seguro(amb)
        larg_m, alt_m = max(0.8, ax1 - ax0), max(0.8, ay1 - ay0)
        fmt_el, den, _ = _resolver_folha_rcp_dinamica(larg_m + 0.4, alt_m + 0.4, escala_pref or "1:25", cfg_global, permitir_rot90=False)
        escala_txt = f"1:{den}"
        cod_prancha = f"{codigo_prefixo}-{folhas + 1:02d}"

        x0, y0, x1, y1, cx0, cy_top = _desenhar_moldura_e_carimbo_a3(
            c, cfg_global,
            titulo_prancha=f"DETALHAMENTO ELÉTRICO — {amb_nome.upper()}",
            codigo_prancha=cod_prancha,
            escala_txt=escala_txt,
            subtitulo=f"{fmt_el} • Tomadas, Interruptores & Cotas (NBR 5410)",
            formato_folha=fmt_el,
        )

        pad = 4.0 * mm
        pl_x0, pl_y0 = x0 + pad, y0 + pad
        pl_w, pl_h = (cx0 - 4.0 * mm) - pl_x0, (y1 - pad) - pl_y0

        c.saveState()
        c.setFillColor(colors.white)
        c.setStrokeColor(colors.HexColor("#cbd5e1"))
        c.setLineWidth(0.7)
        c.rect(pl_x0, pl_y0, pl_w, pl_h, fill=1, stroke=1)
        c.setFillColor(colors.HexColor("#991b1b"))
        c.rect(pl_x0, pl_y0 + pl_h - 7.5 * mm, pl_w, 7.5 * mm, fill=1, stroke=0)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 8.0)
        c.drawString(pl_x0 + 3 * mm, pl_y0 + pl_h - 5.1 * mm, f"PLANTA BAIXA ELÉTRICA — {amb_nome.upper()} (TOMADAS, INTERRUPTORES, QUADROS & COTAS)")
        c.drawRightString(pl_x0 + pl_w - 3 * mm, pl_y0 + pl_h - 5.1 * mm, f"ESC. {escala_txt}")

        # Recorte ESTRITO abaixo da barra de título (impede paredes de atravessarem o cabeçalho/rodapé!)
        clip_el = c.beginPath()
        clip_el.rect(pl_x0 + 1.0 * mm, pl_y0 + 1.0 * mm, pl_w - 2.0 * mm, pl_h - 9.0 * mm)
        c.clipPath(clip_el, stroke=0, fill=0)

        pt_m = min((1000.0 / float(den)) * mm, (pl_w - 42 * mm) / max(0.6, larg_m), (pl_h - 46 * mm) / max(0.6, alt_m))
        cx_box, cy_box = pl_x0 + pl_w * 0.50, pl_y0 + (pl_h - 12 * mm) * 0.50
        mid_x, mid_y = 0.5 * (ax0 + ax1), 0.5 * (ay0 + ay1)

        def px(xm: float) -> float:
            return cx_box + (float(xm) - mid_x) * pt_m

        def py(ym: float) -> float:
            return cy_box + (float(ym) - mid_y) * pt_m

        _desenhar_mobiliario_leve_ambiente_pdf(c, dados, amb, px, py, lw_pt=0.25, cor_hex="#d1d5db")
        _desenhar_paredes_e_esquadrias_ambiente_pdf(c, dados, amb, px, py, lw_par=1.50, cor_par="#0f172a", lw_esq=1.00, cor_esq="#1e293b")
        _desenhar_quadros_ambiente_pdf(c, dados, amb, px, py)

        col_el = _ColisorPtPDF(limites_pt=(pl_x0 + 3.0 * mm, pl_y0 + 3.0 * mm, pl_x0 + pl_w - 3.0 * mm, pl_y0 + pl_h - 10.5 * mm))

        xs_cota_el, ys_cota_el = [], []
        pend_el_lbls = []
        for el in pts_el:
            ex, ey = float(el.get("x", 0.0)), float(el.get("y", 0.0))
            alt_m_e = float(el.get("altura_m", 0.30))
            func = str(el.get("funcao") or "Tomada")
            fu = func.upper()
            circ_e = str(el.get("circuito") or "").strip()
            qdr_e = str(el.get("quadro_id") or "").strip()
            eh_int = "INTERR" in fu
            eh_tom = "TOMAD" in fu or (not eh_int)

            xs_cota_el.append(ex)
            ys_cota_el.append(ey)

            c.setStrokeColor(colors.HexColor("#dc2626"))
            c.setLineWidth(1.25)
            if eh_int and not eh_tom:
                c.setFillColor(colors.HexColor("#fee2e2"))
                c.circle(px(ex), py(ey), 4.0, fill=1, stroke=1)
                c.line(px(ex) - 1.5, py(ey) + 1.5, px(ex) + 5.0, py(ey) + 5.0)
            else:
                p_tm = c.beginPath()
                p_tm.moveTo(px(ex), py(ey) + 4.5); p_tm.lineTo(px(ex) - 4.0, py(ey) - 3.4); p_tm.lineTo(px(ex) + 4.0, py(ey) - 3.4); p_tm.close()
                c.setFillColor(colors.HexColor("#dc2626") if alt_m_e > 1.50 else (colors.HexColor("#fca5a5") if alt_m_e > 0.50 else colors.white))
                c.drawPath(p_tm, fill=1, stroke=1)
                if eh_int:
                    c.setFillColor(colors.HexColor("#fee2e2"))
                    c.circle(px(ex) + 4.6, py(ey), 2.6, fill=1, stroke=1)
            col_el.registrar_centro(px(ex), py(ey), 9.0, 9.0)
            pend_el_lbls.append((ex, ey, f"{el.get('id')} [{circ_e or '-'}] h={alt_m_e:.2f}m", f"{el.get('caixa','4x2')} • {func[:20]}" + (f" ({qdr_e})" if qdr_e and "Sem" not in qdr_e else "")))

        # Cadeias de cotas limpas (registradas no colisor para os rótulos nunca cobrirem as cotas!)
        y_cota_el_1 = py(ay1) + 7.0 * mm
        y_cota_el_2 = py(ay1) + 13.5 * mm
        x_cota_el_1 = px(ax0) - 6.5 * mm
        x_cota_el_2 = px(ax0) - 14.5 * mm
        _desenhar_cadeia_cotas_h_pt(c, xs_cota_el, ax0, ax1, px, y_cota_el_1, colors.HexColor("#dc2626"), txt_off_y=2.2)
        _cota_h_pdf(c, px(ax0), px(ax1), y_cota_el_2, f"TOTAL X = {larg_m:.2f} m", colors.HexColor("#0f172a"), 2.6)
        _desenhar_cadeia_cotas_v_pt(c, ys_cota_el, ay0, ay1, py, x_cota_el_1, colors.HexColor("#dc2626"), lado="esq")
        _cota_v_pdf(c, x_cota_el_2, py(ay0), py(ay1), f"{alt_m:.2f} m", colors.HexColor("#0f172a"), lado="esq")
        col_el.registrar(px(ax0) - 2 * mm, y_cota_el_1 - 3 * mm, px(ax1) + 2 * mm, y_cota_el_2 + 6 * mm)
        col_el.registrar(x_cota_el_2 - 14 * mm, py(ay0) - 2 * mm, x_cota_el_1 + 2 * mm, py(ay1) + 2 * mm)

        # Posiciona TODOS os rótulos elétricos com anti-colisão (puxando para dentro do ambiente!)
        for ex, ey, l1_e, l2_e in pend_el_lbls:
            # Vetor em direção ao interior do ambiente para preferir espaço interno limpo
            vx_in, vy_in = (mid_x - ex), (mid_y - ey)
            vl_in = max(0.05, math.hypot(vx_in, vy_in))
            ux_in, uy_in = vx_in / vl_in, vy_in / vl_in
            prefs_e = [
                (ux_in * 24.0, uy_in * 14.0),
                (ux_in * 34.0, uy_in * 8.0),
                (26.0, 8.0), (-26.0, 8.0), (26.0, -8.0), (-26.0, -8.0),
                (0.0, -14.0), (0.0, 14.0),
            ]
            _desenhar_label_pt_livre(
                c, col_el, px(ex), py(ey),
                [(l1_e, "Helvetica-Bold", 5.4, "#991b1b"), (l2_e, "Helvetica", 4.6, "#334155")],
                prefer_offsets=prefs_e, cor_leader="#dc2626", pad_box=1.4,
            )
        c.restoreState()

        lx0, lw_box, ly_top, ly_bot = cx0, x1 - cx0, y1 - pad, cy_top + 3.0 * mm
        rows_e = [[Paragraph("ID", st_th), Paragraph("Cx / Função", st_th), Paragraph("Alt.", st_th), Paragraph("Qdr/Circ", st_th), Paragraph("Carga", st_th)]]
        for el in pts_el[:18]:
            rows_e.append([
                Paragraph(str(el.get("id") or ""), st_tdb),
                Paragraph(f"{el.get('caixa','4x2')} • {str(el.get('funcao',''))[:20]}", st_td),
                Paragraph(f"{float(el.get('altura_m', 0.3)):.2f}m", st_tdb),
                Paragraph(f"{str(el.get('quadro_id','QDG'))[:6]}/{str(el.get('circuito','-'))[:5]}", st_td),
                Paragraph(f"{float(el.get('potencia_w', 0)):.0f}W", st_td),
            ])
        cw_e = [13 * mm, 38 * mm, 14 * mm, 22 * mm, lw_box - 87 * mm]
        tbl_e = Table(rows_e, colWidths=cw_e, repeatRows=1)
        tbl_e.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#991b1b")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cbd5e1")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 2.2), ("RIGHTPADDING", (0, 0), (-1, -1), 2.2),
            ("TOPPADDING", (0, 0), (-1, -1), 2.0), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.0),
        ]))
        _, th_e = tbl_e.wrap(lw_box, ly_top - ly_bot)
        tbl_e.drawOn(c, lx0, max(ly_bot, ly_top - th_e))

        folhas += 1
    return folhas


def desenhar_pranchas_iluminacao_ambientes_no_canvas(
    c,
    dados: dict,
    cfg_global: dict,
    ambientes_filtro=None,
    escala_pref: str = "1:25",
    codigo_prefixo: str = "ILU-DET",
    ja_tem_pagina_anterior: bool = False,
) -> int:
    """Pranchas A3 de Iluminação / RCP por Ambiente em 1:25 (SOMENTE Planta Refletida de Teto)."""
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, Table, TableStyle

    mrcp.normalizar_campos_rcp_iluminacao(dados)
    try:
        from motores import motor_gesso_iluminacao as _mgl_il
    except Exception:
        _mgl_il = None

    ambs = _filtrar_ambientes_detalhamento(dados, ambientes_filtro)
    interruptores_all = mrcp.obter_interruptores_planta(dados)
    int_map = {it["id"]: it for it in interruptores_all}

    st_th = ParagraphStyle("i_th", fontName="Helvetica-Bold", fontSize=5.8, leading=7.0, textColor=colors.white)
    st_td = ParagraphStyle("i_td", fontName="Helvetica", fontSize=5.5, leading=6.7, textColor=colors.HexColor("#0f172a"))
    st_tdb = ParagraphStyle("i_tdb", fontName="Helvetica-Bold", fontSize=5.5, leading=6.7, textColor=colors.HexColor("#0f172a"))

    folhas = 0
    for amb in ambs:
        amb_nome = str(amb.get("nome") or "Ambiente")
        ilums_amb = [
            il for il in (dados.get("iluminacao") or [])
            if isinstance(il, dict) and il.get("ativo", True)
            and _pertence_ao_ambiente_estrito(il, amb, "cx", "cy", tol_sem_amb=0.10)
        ]
        gessos_amb = [
            gs for gs in (dados.get("gesso_complexo") or [])
            if isinstance(gs, dict) and gs.get("ativo", True) and str(gs.get("ambiente") or "").strip() == amb_nome
        ]
        if not ilums_amb and not gessos_amb and ambientes_filtro is None:
            continue
        if ja_tem_pagina_anterior or folhas > 0:
            c.showPage()

        ax0, ay0, ax1, ay1, _ = _bounds_amb_seguro(amb)
        larg_m, alt_m = max(0.8, ax1 - ax0), max(0.8, ay1 - ay0)
        fmt_il, den, _ = _resolver_folha_rcp_dinamica(larg_m + 0.4, alt_m + 0.4, escala_pref or "1:25", cfg_global, permitir_rot90=False)
        escala_txt = f"1:{den}"
        cod_prancha = f"{codigo_prefixo}-{folhas + 1:02d}"

        x0, y0, x1, y1, cx0, cy_top = _desenhar_moldura_e_carimbo_a3(
            c, cfg_global,
            titulo_prancha=f"DETALHAMENTO DE ILUMINAÇÃO (RCP) — {amb_nome.upper()}",
            codigo_prancha=cod_prancha,
            escala_txt=escala_txt,
            subtitulo=f"{fmt_il} • Planta Refletida de Teto, Gesso & Comandos",
            formato_folha=fmt_il,
        )

        pad = 4.0 * mm
        pl_x0, pl_y0 = x0 + pad, y0 + pad
        pl_w, pl_h = (cx0 - 4.0 * mm) - pl_x0, (y1 - pad) - pl_y0

        c.saveState()
        c.setFillColor(colors.white)
        c.setStrokeColor(colors.HexColor("#cbd5e1"))
        c.setLineWidth(0.7)
        c.rect(pl_x0, pl_y0, pl_w, pl_h, fill=1, stroke=1)
        c.setFillColor(colors.HexColor("#1e3a5f"))
        c.rect(pl_x0, pl_y0 + pl_h - 7.5 * mm, pl_w, 7.5 * mm, fill=1, stroke=0)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 8.0)
        c.drawString(pl_x0 + 3 * mm, pl_y0 + pl_h - 5.1 * mm, f"PLANTA REFLETIDA DE TETO (ILUMINAÇÃO & GESSO) — {amb_nome.upper()}")
        c.drawRightString(pl_x0 + pl_w - 3 * mm, pl_y0 + pl_h - 5.1 * mm, f"ESC. {escala_txt}")

        # Recorte ESTRITO dentro do quadro (impede paredes, perfis LED e comandos de vazar para fora!)
        clip_il = c.beginPath()
        clip_il.rect(pl_x0 + 1.0 * mm, pl_y0 + 1.0 * mm, pl_w - 2.0 * mm, pl_h - 9.0 * mm)
        c.clipPath(clip_il, stroke=0, fill=0)

        pt_m = min((1000.0 / float(den)) * mm, (pl_w - 42 * mm) / max(0.6, larg_m), (pl_h - 46 * mm) / max(0.6, alt_m))
        cx_box, cy_box = pl_x0 + pl_w * 0.50, pl_y0 + (pl_h - 12 * mm) * 0.50
        mid_x, mid_y = 0.5 * (ax0 + ax1), 0.5 * (ay0 + ay1)

        def px(xm: float) -> float:
            return cx_box + (float(xm) - mid_x) * pt_m

        def py(ym: float) -> float:
            return cy_box + (float(ym) - mid_y) * pt_m

        _desenhar_mobiliario_leve_ambiente_pdf(c, dados, amb, px, py, lw_pt=0.22, cor_hex="#e2e8f0")
        c.saveState()
        c.setStrokeColor(colors.HexColor("#cbd5e1"))
        c.setLineWidth(0.28)
        for el in dados.get("eletrica") or []:
            if not isinstance(el, dict) or not el.get("ativa", True) or "INTERR" in str(el.get("funcao", "")).upper():
                continue
            if _pertence_ao_ambiente_estrito(el, amb, "x", "y", tol_sem_amb=0.10):
                c.circle(px(float(el.get("x", 0.0))), py(float(el.get("y", 0.0))), 2.0, fill=0, stroke=1)
        c.restoreState()

        _desenhar_paredes_e_esquadrias_ambiente_pdf(c, dados, amb, px, py, lw_par=1.50, cor_par="#0f172a", lw_esq=1.00, cor_esq="#1e293b")
        _desenhar_quadros_ambiente_pdf(c, dados, amb, px, py)

        # Desenha teto/forro/laje do ambiente + gesso complexo + projeções ocultas acima do forro com o MESMO padrão RCP!
        _desenhar_tetos_e_gessos_rcp_pdf(c, dados, cfg_global, px, py, pt_m, amb_unico=amb)

        col_il = _ColisorPtPDF(limites_pt=(pl_x0 + 3.0 * mm, pl_y0 + 3.0 * mm, pl_x0 + pl_w - 3.0 * mm, pl_y0 + pl_h - 10.5 * mm))

        il_map_a = {il["id"]: il for il in ilums_amb}
        ints_locais_ids = set()
        for il in ilums_amb:
            tr_pai_amb = il_map_a.get(str(il.get("trilho_id") or "")) if not mrcp.eh_trilho_magnetico(il) else None
            if tr_pai_amb is not None and (tr_pai_amb.get("interruptores_ids") or []):
                continue  # Retorno já chega diretamente ao Trilho Magnético Eletrificado
            cor_c = _hex_to_rl_color(_cor_tecla_pdf(il.get("tecla_comando", "")))
            tecla_s = str(il.get("tecla_comando") or "").strip()
            ant_id = str(il.get("serie_anterior_id") or "").strip()

            def _curva_cmd(xa, ya, xb, yb, tag_txt=""):
                x1p, y1p, x2p, y2p = px(xa), py(ya), px(xb), py(yb)
                dx_c, dy_c = x2p - x1p, y2p - y1p
                L_c = math.hypot(dx_c, dy_c)
                if L_c < 3.0:
                    return
                off_c = min(20.0, max(5.0, L_c * 0.18))
                mx_c, my_c = 0.5 * (x1p + x2p) - (dy_c / L_c) * off_c, 0.5 * (y1p + y2p) + (dx_c / L_c) * off_c
                c.saveState()
                c.setStrokeColor(cor_c)
                c.setLineWidth(0.85)
                c.setDash(3.0, 1.8)
                bp = c.beginPath()
                bp.moveTo(x1p, y1p); bp.curveTo(mx_c, my_c, mx_c, my_c, x2p, y2p)
                c.drawPath(bp, stroke=1, fill=0)
                c.setDash()
                if tag_txt:
                    c.setFillColor(colors.white)
                    c.rect(mx_c - 6.0, my_c - 2.0, 12.0, 6.5, fill=1, stroke=0)
                    c.setFillColor(cor_c)
                    c.setFont("Helvetica-Bold", 5.5)
                    c.drawCentredString(mx_c, my_c - 0.6, tag_txt)
                c.restoreState()

            if ant_id and ant_id in il_map_a:
                ant = il_map_a[ant_id]
                _curva_cmd(ant["cx"], ant["cy"], il["cx"], il["cy"], tecla_s)
            else:
                for iid in il.get("interruptores_ids") or []:
                    it = int_map.get(iid)
                    if not it:
                        continue
                    # Só traça linha longa se o interruptor estiver dentro/junto do ambiente!
                    # Interruptores em outro cômodo viram indicação limpa (evita linhas cortando a folha inteira!)
                    if _ponto_no_ambiente(float(it["x"]), float(it["y"]), amb, tol=0.45):
                        ints_locais_ids.add(iid)
                        _curva_cmd(it["x"], it["y"], il["cx"], il["cy"], tecla_s)

        xs_lum, ys_lum = [], []
        pend_ilu_lbls = []
        for il in ilums_amb:
            sub = il.get("subtipo") or mrcp.classificar_subtipo_luminaria(il.get("modelo", ""), bool(il.get("linear", False)))
            lx_i, ly_i = float(il.get("cx", 0.0)), float(il.get("cy", 0.0))
            pts_p = il.get("pontos_path") or []
            if sub == "trilho_magnetico" and len(pts_p) >= 2:
                c.saveState()
                c.setStrokeColor(colors.HexColor("#1e293b"))
                c.setLineWidth(3.0)
                pl_t = c.beginPath()
                pl_t.moveTo(px(pts_p[0][0]), py(pts_p[0][1]))
                for pt in pts_p[1:]:
                    pl_t.lineTo(px(pt[0]), py(pt[1]))
                if il.get("fechado") and len(pts_p) >= 3:
                    pl_t.close()
                c.drawPath(pl_t, stroke=1, fill=0)
                c.setStrokeColor(colors.HexColor("#cbd5e1"))
                c.setLineWidth(0.9)
                c.setDash(2.4, 1.6)
                c.drawPath(pl_t, stroke=1, fill=0)
                c.setDash()
                c.restoreState()
            elif sub == "linear" and len(pts_p) >= 2:
                c.saveState()
                c.setStrokeColor(colors.HexColor("#d97706"))
                c.setLineWidth(2.4)
                pl_l = c.beginPath()
                pl_l.moveTo(px(pts_p[0][0]), py(pts_p[0][1]))
                for pt in pts_p[1:]:
                    pl_l.lineTo(px(pt[0]), py(pt[1]))
                if il.get("fechado") and len(pts_p) >= 3:
                    pl_l.close()
                c.drawPath(pl_l, stroke=1, fill=0)
                c.restoreState()
            else:
                _desenhar_simbolo_luminaria_pdf(c, sub, px(lx_i), py(ly_i), float(il.get("rotacao_graus", 0.0)), comp_pt=max(10.0, float(il.get("comprimento_m", 1.2)) * pt_m))
                col_il.registrar_centro(px(lx_i), py(ly_i), 10.0, 10.0)
                xs_lum.append(lx_i)
                ys_lum.append(ly_i)
            t_tag = f" [{il.get('tecla_comando')}]" if il.get("tecla_comando") else ""
            # Indica interruptor remoto de forma compacta se não estiver dentro do cômodo
            rem_ints = [iid for iid in (il.get("interruptores_ids") or []) if iid not in ints_locais_ids]
            rem_suf = f" ➔{','.join(rem_ints[:2])}" if rem_ints else ""
            pend_ilu_lbls.append((lx_i, ly_i, f"{il['id']}{t_tag} ({il.get('circuito','IL01')}){rem_suf}"))

        pend_int_det = []
        for it in interruptores_all:
            if (it["id"] in ints_locais_ids) or _pertence_ao_ambiente_estrito(it, amb, "x", "y", tol_sem_amb=0.14):
                c.saveState()
                c.setFillColor(colors.HexColor("#fee2e2"))
                c.setStrokeColor(colors.HexColor("#dc2626"))
                c.setLineWidth(1.2)
                c.circle(px(it["x"]), py(it["y"]), 4.0, fill=1, stroke=1)
                c.line(px(it["x"]) - 1.5, py(it["y"]) + 1.5, px(it["x"]) + 5.0, py(it["y"]) + 5.0)
                c.restoreState()
                col_il.registrar_centro(px(it["x"]), py(it["y"]), 9.5, 9.5)
                pend_int_det.append((float(it["x"]), float(it["y"]), f"{it['id']} ({it.get('n_teclas',1)}T • h={float(it.get('altura_m',1.1)):.2f}m)"))

        # Cadeias de cotas azuis limpas + reserva no colisor (etiquetas nunca batem nas cotas!)
        y_cota_il_1 = py(ay1) + 7.0 * mm
        y_cota_il_2 = py(ay1) + 13.5 * mm
        x_cota_il_1 = px(ax0) - 6.5 * mm
        x_cota_il_2 = px(ax0) - 14.5 * mm
        _desenhar_cadeia_cotas_h_pt(c, xs_lum, ax0, ax1, px, y_cota_il_1, colors.HexColor("#1d4ed8"), txt_off_y=2.2)
        _cota_h_pdf(c, px(ax0), px(ax1), y_cota_il_2, f"TOTAL X = {larg_m:.2f} m", colors.HexColor("#0f172a"), 2.6)
        _desenhar_cadeia_cotas_v_pt(c, ys_lum, ay0, ay1, py, x_cota_il_1, colors.HexColor("#1d4ed8"), lado="esq")
        _cota_v_pdf(c, x_cota_il_2, py(ay0), py(ay1), f"{alt_m:.2f} m", colors.HexColor("#0f172a"), lado="esq")
        col_il.registrar(px(ax0) - 2 * mm, y_cota_il_1 - 3 * mm, px(ax1) + 2 * mm, y_cota_il_2 + 6 * mm)
        col_il.registrar(x_cota_il_2 - 14 * mm, py(ay0) - 2 * mm, x_cota_il_1 + 2 * mm, py(ay1) + 2 * mm)

        # Título do ambiente no centro (deslocado automaticamente se houver luminária central!)
        pd_t = f"PD Forro: {float(amb.get('altura_gesso', 2.65)):.2f}m" if amb.get("tem_gesso", True) else "Sem Forro"
        _desenhar_label_pt_livre(
            c, col_il, px(mid_x), py(mid_y),
            [(amb_nome.upper(), "Helvetica-Bold", 6.8, "#1e3a8a"), (f"{float(amb.get('area', larg_m * alt_m)):.2f} m² • {pd_t}", "Helvetica", 5.5, "#1e3a8a")],
            prefer_offsets=[(0.0, 0.0), (0.0, 14.0), (0.0, -14.0), (20.0, 0.0), (-20.0, 0.0), (0.0, 24.0), (0.0, -24.0)],
            cor_leader="#93c5fd", pad_box=1.8,
        )

        for ix_d, iy_d, lbl_id_d in pend_int_det:
            _desenhar_label_pt_livre(
                c, col_il, px(ix_d), py(iy_d),
                [(lbl_id_d, "Helvetica-Bold", 5.4, "#b91c1c")],
                cor_leader="#dc2626", pad_box=1.4,
            )

        for lx_i, ly_i, lbl_il_d in pend_ilu_lbls:
            vx_in, vy_in = (mid_x - lx_i), (mid_y - ly_i)
            vl_in = max(0.05, math.hypot(vx_in, vy_in))
            ux_in, uy_in = vx_in / vl_in, vy_in / vl_in
            prefs_il = [
                (ux_in * 20.0, uy_in * 10.0),
                (20.0, 6.0), (-20.0, 6.0), (20.0, -6.0), (-20.0, -6.0),
                (0.0, 11.0), (0.0, -11.0),
            ]
            _desenhar_label_pt_livre(
                c, col_il, px(lx_i), py(ly_i),
                [(lbl_il_d, "Helvetica-Bold", 5.3, "#0f172a")],
                prefer_offsets=prefs_il, cor_leader="#64748b", pad_box=1.3,
            )
        c.restoreState()

        lx0, lw_box, ly_top, ly_bot = cx0, x1 - cx0, y1 - pad, cy_top + 3.0 * mm
        rows_i = [[Paragraph("ID", st_th), Paragraph("Modelo / Tipo", st_th), Paragraph("Pot/Cor", st_th), Paragraph("Tecla/Int.", st_th), Paragraph("Qdr/Circ", st_th)]]
        for il in ilums_amb[:16]:
            cor_k = str(il.get("temp_cor") or "").split(" ")[0]
            ints_s = ",".join(il.get("interruptores_ids") or []) or "-"
            rows_i.append([
                Paragraph(str(il.get("id") or ""), st_tdb),
                Paragraph(str(il.get("modelo") or "")[:24], st_td),
                Paragraph(f"{float(il.get('potencia_w',0)):.0f}W {cor_k}", st_td),
                Paragraph(f"[{il.get('tecla_comando') or '-'}] {ints_s[:10]}", st_tdb),
                Paragraph(f"{str(il.get('quadro_id','QDG'))[:5]}/{str(il.get('circuito','IL01'))[:5]}", st_td),
            ])
        cw_i = [12 * mm, 36 * mm, 18 * mm, 21 * mm, lw_box - 87 * mm]
        tbl_i = Table(rows_i, colWidths=cw_i, repeatRows=1)
        tbl_i.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e3a5f")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cbd5e1")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 2.0), ("RIGHTPADDING", (0, 0), (-1, -1), 2.0),
            ("TOPPADDING", (0, 0), (-1, -1), 2.0), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.0),
        ]))
        _, th_i = tbl_i.wrap(lw_box, ly_top - ly_bot)
        tbl_i.drawOn(c, lx0, max(ly_bot, ly_top - th_i))

        folhas += 1
    return folhas


def gerar_pdf_a3_detalhamento_hidraulica(dados: dict, cfg_global: dict, ambientes_filtro=None, escala_pref: str = "1:25") -> bytes:
    from reportlab.lib.pagesizes import A3, landscape
    from reportlab.pdfgen import canvas as rl_canvas
    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf, pagesize=landscape(A3))
    c.setTitle("Detalhamento Hidrossanitário por Ambiente (1:25)")
    n = desenhar_pranchas_hidro_ambientes_no_canvas(c, dados, cfg_global, ambientes_filtro=ambientes_filtro, escala_pref=escala_pref)
    if n == 0:
        _desenhar_moldura_e_carimbo_a3(c, cfg_global, "DETALHAMENTO HIDROSSANITÁRIO", "HID-DET-01", escala_pref or "1:25", "Sem pontos hidráulicos")
    c.save()
    return buf.getvalue()


def gerar_pdf_a3_detalhamento_eletrica_iluminacao(
    dados: dict, cfg_global: dict, ambientes_filtro=None,
    incluir_eletrica: bool = True, incluir_iluminacao: bool = True,
    escala_eletrica: str = "1:25", escala_iluminacao: str = "1:25",
) -> bytes:
    from reportlab.lib.pagesizes import A3, landscape
    from reportlab.pdfgen import canvas as rl_canvas
    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf, pagesize=landscape(A3))
    c.setTitle("Detalhamento Elétrico e Iluminação por Ambiente (1:25)")
    prim = True
    if incluir_eletrica:
        n_e = desenhar_pranchas_eletrica_ambientes_no_canvas(c, dados, cfg_global, ambientes_filtro=ambientes_filtro, escala_pref=escala_eletrica, ja_tem_pagina_anterior=False)
        if n_e > 0:
            prim = False
    if incluir_iluminacao:
        n_i = desenhar_pranchas_iluminacao_ambientes_no_canvas(c, dados, cfg_global, ambientes_filtro=ambientes_filtro, escala_pref=escala_iluminacao, ja_tem_pagina_anterior=(not prim))
        if n_i > 0:
            prim = False
    if prim:
        _desenhar_moldura_e_carimbo_a3(c, cfg_global, "DETALHAMENTO ELÉTRICO / ILUMINAÇÃO", "ELE-DET-01", "1:25", "Sem pontos cadastrados")
    c.save()
    return buf.getvalue()




# ==============================================================================
# PRANCHAS A3 EXECUTIVAS DE ESCADAS (`ARQ-ESC-01..N`) E RAMPAS (`ARQ-RMP-01..N`)
# Vista de Topo (Planta ABNT) + Corte Longitudinal (Alt. Livre + Recorte Laje) + Elevação Lateral
# ==============================================================================

def desenhar_pranchas_escadas_rampas_no_canvas(
    c,
    dados: dict,
    cfg_global: dict,
    filtro_id: str | None = None,
    escala_pref: str = "1:25",
    ja_tem_pagina_anterior: bool = False,
) -> int:
    """
    Gera 1 prancha A3 Paisagem ABNT para cada Escada e cada Rampa ativa no projeto:
      - Topo Esquerda: Vista de Topo / Planta (linha SOBE, numeração de degraus, contorno tracejado do recorte da laje, cotas);
      - Topo Direita: Corte Longitudinal (altura livre >= 2,10 m, recorte real na laje superior, Blondel / inclinação %, sustentação);
      - Base Esquerda: Elevação Lateral (corrimãos, guarda-corpos, espelhos / vazados);
      - Base Direita (ao lado do carimbo): Quadro Técnico de Especificação + Quantitativos IFC4 + Notas NBR 9077 / NBR 9050.
    """
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, Table, TableStyle

    try:
        from motores import motor_elementos_especiais as mesp
    except Exception:
        return 0

    itens_gerar = []
    for idx_e, er in enumerate(dados.get("escadas") or [], start=1):
        if isinstance(er, dict) and er.get("ativo", True):
            en = mesp.normalizar_escada(dict(er), idx=idx_e)
            if filtro_id and en["id"] != filtro_id:
                continue
            itens_gerar.append(("escada", en))
    for idx_r, rr in enumerate(dados.get("rampas") or [], start=1):
        if isinstance(rr, dict) and rr.get("ativo", True):
            rn = mesp.normalizar_rampa(dict(rr), idx=idx_r)
            if filtro_id and rn["id"] != filtro_id:
                continue
            itens_gerar.append(("rampa", rn))

    if not itens_gerar:
        return 0

    st_th = ParagraphStyle("es_th", fontName="Helvetica-Bold", fontSize=5.8, leading=7.0, textColor=colors.white)
    st_td = ParagraphStyle("es_td", fontName="Helvetica", fontSize=5.6, leading=6.8, textColor=colors.HexColor("#0f172a"))
    st_tdb = ParagraphStyle("es_tdb", fontName="Helvetica-Bold", fontSize=5.6, leading=6.8, textColor=colors.HexColor("#0f172a"))

    z_laje = float(cfg_global.get("nivel_laje_sup", 2.90))
    esp_laje = float(cfg_global.get("espessura_laje_sup", 0.12))
    tem_laje = bool(cfg_global.get("tem_laje_sup", True))

    folhas = 0
    cnt_esc, cnt_rmp = 0, 0

    for tipo_item, obj in itens_gerar:
        if ja_tem_pagina_anterior or folhas > 0:
            c.showPage()

        eh_rmp = (tipo_item == "rampa")
        if eh_rmp:
            cnt_rmp += 1
            cod_pr = f"ARQ-RMP-{cnt_rmp:02d}"
            met = mesp.calcular_metricas_rampa(obj)
            qto = mesp.calcular_quantitativos_rampa_ifc(obj, cfg_global)
            geom = mesp._geometria_completa_rampa_local(obj)
            rec = mesp.calcular_recorte_laje_rampa(obj, cfg_global)
            tit_pr = f"DETALHAMENTO DE RAMPA ACESSÍVEL — {obj['id']} ({obj['tipo'].upper()})"
            sub_pr = f"NBR 9050 • i={met['inclinacao_pct']}% • {obj['material']}"
        else:
            cnt_esc += 1
            cod_pr = f"ARQ-ESC-{cnt_esc:02d}"
            met = mesp.calcular_metricas_escada(obj)
            qto = mesp.calcular_quantitativos_escada_ifc(obj, cfg_global)
            geom = mesp._geometria_completa_escada_local(obj)
            rec = mesp.calcular_recorte_laje_escada(obj, cfg_global)
            tit_pr = f"DETALHAMENTO DE ESCADA — {obj['id']} ({obj['tipo'].upper()})"
            sub_pr = f"{met['num_degraus']} deg. • {obj['material']} • {obj['sistema_sustentacao'][:28]}"

        bx0, by0, bx1, by1 = geom["bounds_local"]
        span_x = max(0.8, bx1 - bx0)
        span_y = max(0.8, by1 - by0)
        z0_b = float(obj["z_base"])
        z1_b = z0_b + float(obj["desnivel_m"])
        span_z = max(1.2, (z1_b + 1.15) - (z0_b - 0.25))

        den = _escolher_escala_abnt(max(span_x, span_y) + 0.6, max(span_y, span_z) + 0.6, 170.0, 118.0, escala_pref or "1:25")
        escala_txt = f"1:{den}"

        x0, y0, x1, y1, cx0, cy_top = _desenhar_moldura_e_carimbo_a3(
            c, cfg_global, titulo_prancha=tit_pr, codigo_prancha=cod_pr, escala_txt=escala_txt, subtitulo=sub_pr
        )

        pad = 4.0 * mm
        w_tot = (x1 - x0) - 2 * pad
        h_tot = (y1 - y0) - 2 * pad
        w_esq = w_tot * 0.49
        w_dir = w_tot - w_esq - 4.0 * mm
        x_dir = x0 + pad + w_esq + 4.0 * mm

        h_top = h_tot * 0.54
        y_top = (y1 - pad) - h_top
        h_bot_esq = y_top - (y0 + pad) - 3.5 * mm

        def _desenhar_box_janela(jx, jy, jw, jh, titulo_j):
            c.saveState()
            c.setFillColor(colors.white)
            c.setStrokeColor(colors.HexColor("#cbd5e1"))
            c.setLineWidth(0.7)
            c.rect(jx, jy, jw, jh, fill=1, stroke=1)
            c.setFillColor(colors.HexColor("#1e3a5f"))
            c.rect(jx, jy + jh - 6.5 * mm, jw, 6.5 * mm, fill=1, stroke=0)
            c.setFillColor(colors.white)
            c.setFont("Helvetica-Bold", 7.2)
            c.drawString(jx + 2.5 * mm, jy + jh - 4.5 * mm, titulo_j)
            c.drawRightString(jx + jw - 2.5 * mm, jy + jh - 4.5 * mm, f"ESC. {escala_txt}")
            c.restoreState()

        # ======================================================================
        # 1. TOPO ESQUERDA: VISTA DE TOPO / PLANTA ABNT (SOBE + NUMERAÇÃO + RECORTE LAJE)
        # ======================================================================
        _desenhar_box_janela(x0 + pad, y_top, w_esq, h_top, f"1. VISTA DE TOPO / PLANTA — {obj['id']} (ABNT NBR 6492)")
        pt_m_pl = min((1000.0 / float(den)) * mm, (w_esq - 24 * mm) / max(0.5, span_x), (h_top - 26 * mm) / max(0.5, span_y))
        ox_p = (x0 + pad) + 0.5 * (w_esq - span_x * pt_m_pl) - bx0 * pt_m_pl
        oy_p = y_top + 0.5 * ((h_top - 7 * mm) - span_y * pt_m_pl) - by0 * pt_m_pl
        px = lambda xm: ox_p + float(xm) * pt_m_pl
        py = lambda ym: oy_p + float(ym) * pt_m_pl

        c.saveState()
        if not eh_rmp:
            for d in geom["degraus"]:
                c.setFillColor(colors.HexColor("#fef3c7"))
                c.setStrokeColor(colors.HexColor("#b45309"))
                c.setLineWidth(0.85)
                if d["tipo"] == "box":
                    dx0, dy0, dx1, dy1, _, _ = d["box"]
                    c.rect(px(dx0), py(dy0), (dx1 - dx0) * pt_m_pl, (dy1 - dy0) * pt_m_pl, fill=1, stroke=1)
                else:
                    pg = c.beginPath()
                    pg.moveTo(px(d["pts4"][0][0]), py(d["pts4"][0][1]))
                    for pt4 in d["pts4"][1:]:
                        pg.lineTo(px(pt4[0]), py(pt4[1]))
                    pg.close()
                    c.drawPath(pg, fill=1, stroke=1)
                c.setFillColor(colors.HexColor("#78350f"))
                c.setFont("Helvetica-Bold", 5.2)
                c.drawCentredString(px(d["centro"][0]), py(d["centro"][1]) - 1.8, str(d["idx"]))
            for dx0, dy0, dx1, dy1, _, _ in geom["patamares"]:
                c.setFillColor(colors.HexColor("#e0f2fe"))
                c.setStrokeColor(colors.HexColor("#0284c7"))
                c.setLineWidth(1.0)
                c.rect(px(dx0), py(dy0), (dx1 - dx0) * pt_m_pl, (dy1 - dy0) * pt_m_pl, fill=1, stroke=1)
                c.setFillColor(colors.HexColor("#0369a1"))
                c.setFont("Helvetica-Bold", 5.8)
                c.drawCentredString(px(0.5 * (dx0 + dx1)), py(0.5 * (dy0 + dy1)), "PATAMAR")
        else:
            for lx0, ly0, lx1, ly1, *_ in geom["lances"]:
                c.setFillColor(colors.HexColor("#f3e8ff"))
                c.setStrokeColor(colors.HexColor("#7e22ce"))
                c.setLineWidth(1.0)
                c.rect(px(lx0), py(ly0), (lx1 - lx0) * pt_m_pl, (ly1 - ly0) * pt_m_pl, fill=1, stroke=1)
            for dx0, dy0, dx1, dy1, _, _ in geom["patamares"]:
                c.setFillColor(colors.HexColor("#e0f2fe"))
                c.setStrokeColor(colors.HexColor("#0284c7"))
                c.rect(px(dx0), py(dy0), (dx1 - dx0) * pt_m_pl, (dy1 - dy0) * pt_m_pl, fill=1, stroke=1)

        # Linha de passo + seta SOBE
        lp = geom.get("linha_passo") or []
        if len(lp) >= 2:
            c.setStrokeColor(colors.HexColor("#15803d"))
            c.setLineWidth(1.1)
            for k in range(len(lp) - 1):
                c.line(px(lp[k][0]), py(lp[k][1]), px(lp[k + 1][0]), py(lp[k + 1][1]))
            c.setFillColor(colors.HexColor("#15803d"))
            c.circle(px(lp[0][0]), py(lp[0][1]), 2.5, fill=1, stroke=0)
            c.setFont("Helvetica-Bold", 5.6)
            c.drawString(px(lp[-1][0]) + 2.5, py(lp[-1][1]), "SOBE ▲")

        # Contorno tracejado do Recorte na Laje Superior!
        if rec and rec.get("bounds_local"):
            rx0, ry0, rx1, ry1 = rec["bounds_local"]
            c.setStrokeColor(colors.HexColor("#dc2626"))
            c.setLineWidth(1.0)
            c.setDash(3.5, 2.0)
            c.rect(px(rx0), py(ry0), (rx1 - rx0) * pt_m_pl, (ry1 - ry0) * pt_m_pl, fill=0, stroke=1)
            c.setDash()
            c.setFillColor(colors.HexColor("#dc2626"))
            c.setFont("Helvetica-Bold", 5.4)
            c.drawString(px(rx0), py(ry1) + 2.0, f"RECORTE LAJE SUP.: {rec['largura_m']:.2f}x{rec['comprimento_m']:.2f}m ({rec['area_m2']:.2f}m²)")

        _cota_h_pdf(c, px(bx0), px(bx1), py(by0) - 5.5 * mm, f"Larg. X = {span_x:.2f} m", colors.HexColor("#0f172a"), -6.5)
        _cota_v_pdf(c, px(bx0) - 5.5 * mm, py(by0), py(by1), f"{span_y:.2f} m", colors.HexColor("#0f172a"), lado="esq")
        c.restoreState()

        # ======================================================================
        # 2. TOPO DIREITA: CORTE LONGITUDINAL (ALTURA LIVRE + LAJE RECORTADA)
        # ======================================================================
        _desenhar_box_janela(x_dir, y_top, w_dir, h_top, f"2. CORTE LONGITUDINAL — {obj['id']} (ALTURA LIVRE & RECORTE LAJE)")
        pt_m_ct = min((1000.0 / float(den)) * mm, (w_dir - 28 * mm) / max(0.8, span_y + 0.8), (h_top - 26 * mm) / max(1.2, span_z))
        ox_c = x_dir + 0.5 * (w_dir - span_y * pt_m_ct) - by0 * pt_m_ct
        oy_c = y_top + 9.0 * mm - (z0_b - 0.15) * pt_m_ct
        cy_c = lambda ym: ox_c + float(ym) * pt_m_ct
        cz_c = lambda zm: oy_c + float(zm) * pt_m_ct

        c.saveState()
        # Piso inferior + Laje Superior recortada
        c.setFillColor(colors.HexColor("#cbd5e1"))
        c.setStrokeColor(colors.HexColor("#334155"))
        c.setLineWidth(0.85)
        c.rect(cy_c(by0 - 0.35), cz_c(z0_b - 0.12), (span_y + 0.70) * pt_m_ct, 0.12 * pt_m_ct, fill=1, stroke=1)
        if tem_laje:
            ry0_r = rec["bounds_local"][1] if (rec and rec.get("bounds_local")) else by0
            ry1_r = rec["bounds_local"][3] if (rec and rec.get("bounds_local")) else by1
            if ry0_r > by0 - 0.30:
                c.rect(cy_c(by0 - 0.35), cz_c(z_laje), (ry0_r - (by0 - 0.35)) * pt_m_ct, esp_laje * pt_m_ct, fill=1, stroke=1)
            c.rect(cy_c(ry1_r), cz_c(z_laje), ((by1 + 0.45) - ry1_r) * pt_m_ct, esp_laje * pt_m_ct, fill=1, stroke=1)

        # Degraus / Rampa + Corrimãos no corte longitudinal
        if not eh_rmp:
            c.setFillColor(colors.HexColor("#fde68a"))
            c.setStrokeColor(colors.HexColor("#92400e"))
            c.setLineWidth(0.8)
            for d in geom["degraus"]:
                if d["tipo"] == "box":
                    _, dy0, _, dy1, dz0, dz1 = d["box"]
                else:
                    ys4 = [pt[1] for pt in d["pts4"]]; dy0, dy1, dz0, dz1 = min(ys4), max(ys4), d["z0"], d["z1"]
                c.rect(cy_c(dy0), cz_c(dz0), max(1.5, (dy1 - dy0) * pt_m_ct), max(1.5, (dz1 - dz0) * pt_m_ct), fill=1, stroke=1)
            for _, dy0, _, dy1, dz0, dz1 in geom["patamares"]:
                c.setFillColor(colors.HexColor("#bae6fd"))
                c.setStrokeColor(colors.HexColor("#0369a1"))
                c.rect(cy_c(dy0), cz_c(dz0), (dy1 - dy0) * pt_m_ct, (dz1 - dz0) * pt_m_ct, fill=1, stroke=1)
        else:
            c.setFillColor(colors.HexColor("#e9d5ff"))
            c.setStrokeColor(colors.HexColor("#6b21a8"))
            for _, ly0, _, ly1, z0a, z1a, z0b, z1b, _ in geom["lances"]:
                pr_l = c.beginPath()
                pr_l.moveTo(cy_c(ly0), cz_c(z0a)); pr_l.lineTo(cy_c(ly1), cz_c(z0b)); pr_l.lineTo(cy_c(ly1), cz_c(z1b)); pr_l.lineTo(cy_c(ly0), cz_c(z1a)); pr_l.close()
                c.drawPath(pr_l, fill=1, stroke=1)

        c.setStrokeColor(colors.HexColor("#15803d"))
        c.setLineWidth(1.0)
        for cr in geom["corrimao"]:
            if cr["kind"] == "barra":
                c.line(cy_c(cr["p_a"][1]), cz_c(cr["p_a"][2]), cy_c(cr["p_b"][1]), cz_c(cr["p_b"][2]))

        _cota_v_pdf(c, cy_c(by1 + 0.35) + 4 * mm, cz_c(z0_b), cz_c(z1_b), f"Desn. {obj['desnivel_m']:.2f}m", colors.HexColor("#0369a1"))
        if tem_laje:
            _cota_v_pdf(c, cy_c(by0 - 0.25) - 3 * mm, cz_c(z0_b), cz_c(z_laje), f"H livre >= {obj['altura_livre_min_m']:.2f}m", colors.HexColor("#dc2626"), lado="esq")
        c.restoreState()

        # ======================================================================
        # 3. BASE ESQUERDA: ELEVAÇÃO LATERAL / FRONTAL (CORRIMÃOS & ESPELHOS)
        # ======================================================================
        _desenhar_box_janela(x0 + pad, y0 + pad, w_esq, h_bot_esq, f"3. ELEVAÇÃO FRONTAL / LATERAL — {obj['id']} ({obj['lado_corrimao']})")
        pt_m_el = min((1000.0 / float(den)) * mm, (w_esq - 26 * mm) / max(0.8, span_x), (h_bot_esq - 24 * mm) / max(1.2, span_z))
        ox_e = (x0 + pad) + 0.5 * (w_esq - span_x * pt_m_el) - bx0 * pt_m_el
        oy_e = (y0 + pad) + 8.0 * mm - (z0_b - 0.10) * pt_m_el
        ex_fn = lambda xm: ox_e + float(xm) * pt_m_el
        ez_fn = lambda zm: oy_e + float(zm) * pt_m_el

        c.saveState()
        if not eh_rmp:
            c.setFillColor(colors.HexColor("#fef3c7"))
            c.setStrokeColor(colors.HexColor("#b45309"))
            c.setLineWidth(0.7)
            for d in geom["degraus"]:
                if d["tipo"] == "box":
                    dx0, _, dx1, _, dz0, dz1 = d["box"]
                else:
                    xs4 = [pt[0] for pt in d["pts4"]]; dx0, dx1, dz0, dz1 = min(xs4), max(xs4), d["z0"], d["z1"]
                c.rect(ex_fn(dx0), ez_fn(dz0), max(1.5, (dx1 - dx0) * pt_m_el), max(1.5, (dz1 - dz0) * pt_m_el), fill=1, stroke=1)
        else:
            c.setFillColor(colors.HexColor("#f3e8ff"))
            c.setStrokeColor(colors.HexColor("#7e22ce"))
            for lx0, _, lx1, _, z0a, z1a, z0b, z1b, _ in geom["lances"]:
                c.rect(ex_fn(lx0), ez_fn(min(z0a, z0b)), (lx1 - lx0) * pt_m_el, max(2.0, (max(z1a, z1b) - min(z0a, z0b)) * pt_m_el), fill=1, stroke=1)

        c.setStrokeColor(colors.HexColor("#15803d"))
        c.setLineWidth(0.95)
        for cr in geom["corrimao"]:
            if cr["kind"] == "barra":
                c.line(ex_fn(cr["p_a"][0]), ez_fn(cr["p_a"][2]), ex_fn(cr["p_b"][0]), ez_fn(cr["p_b"][2]))
            elif cr["kind"] == "box":
                cx0b, _, cx1b, _, cz0b, cz1b = cr["box"]
                xm_b = 0.5 * (cx0b + cx1b)
                c.line(ex_fn(xm_b), ez_fn(cz0b), ex_fn(xm_b), ez_fn(cz1b))

        _cota_h_pdf(c, ex_fn(bx0), ex_fn(bx1), ez_fn(z0_b) - 4.5 * mm, f"Largura = {span_x:.2f} m", colors.HexColor("#0f172a"), -6.0)
        _cota_v_pdf(c, ex_fn(bx1) + 4.5 * mm, ez_fn(z0_b), ez_fn(z1_b), f"H = {obj['desnivel_m']:.2f} m", colors.HexColor("#0369a1"))
        c.restoreState()

        # ======================================================================
        # 4. BASE DIREITA (ACIMA DO CARIMBO): QUADRO TÉCNICO & QUANTITATIVOS IFC4
        # ======================================================================
        rows_q = [[Paragraph("Parâmetro / Quantitativo IFC4", st_th), Paragraph("Especificação / Valor", st_th)]]
        if not eh_rmp:
            pares = [
                ("Formato / Norma", f"{obj['tipo']} • {met['status']}"),
                ("Degraus / Blondel", f"{met['num_degraus']} deg. • e={met['espelho_m']*100:.2f}cm • p={met['piso_m']*100:.1f}cm • 2e+p={met['blondel_m']:.3f}m"),
                ("Espelho / Degrau", f"{'Fechada (Com Espelho)' if obj['com_espelho'] else 'Vazada (Sem Espelho)'} • Esp. {obj['espessura_degrau_m']*100:.1f} cm"),
                ("Material / Sustentação", f"{obj['material']} — {obj['sistema_sustentacao']}"),
                ("Corrimão / Guarda-Corpo", f"{obj['lado_corrimao']} • {obj['tipo_guarda_corpo']} (H={obj['altura_guarda_corpo_m']:.2f}m)"),
                ("Recorte Laje Superior", f"{rec['largura_m']:.2f} × {rec['comprimento_m']:.2f} m ({rec['area_m2']:.2f} m²) — {rec['modo']}" if rec else "Sem recorte na laje"),
                ("Quantitativos IFC4", f"Vol.: {qto['volume_material_m3']:.2f} m³ | Aço: {qto['peso_aco_kg']:.0f} kg | Pisos+Esp.: {qto['area_revestimento_total_m2']:.2f} m² | Corrimão: {qto['comp_corrimao_m']:.2f} m"),
            ]
        else:
            pares = [
                ("Formato / Norma", f"{obj['tipo']} • {met['status']}"),
                ("Inclinação / Comprimento", f"i = {met['inclinacao_pct']:.2f}% ({met['inclinacao_graus']:.1f}°) • Comp. Total: {met['comp_total_m']:.2f} m • {met['n_patamares']} patamar(es)"),
                ("Material / Sustentação", f"{obj['material']} — {obj['sistema_sustentacao']}"),
                ("Acessibilidade NBR 9050", f"Corrimão: {obj['lado_corrimao']} ({'Duplo 0,70/0,92m' if obj['corrimao_duplo_nbr9050'] else 'Simples'}) • Guia Balizamento 5cm: {'Sim' if obj['tem_guia_balizamento'] else 'Não'}"),
                ("Recorte Laje Superior", f"{rec['largura_m']:.2f} × {rec['comprimento_m']:.2f} m ({rec['area_m2']:.2f} m²)" if rec else "Sem recorte na laje"),
                ("Quantitativos IFC4", f"Área Piso: {qto['area_piso_total_m2']:.2f} m² | Vol.: {qto['volume_material_m3']:.2f} m³ | Aço: {qto['peso_aco_kg']:.0f} kg | Corrimão: {qto['comp_corrimao_m']:.2f} m"),
            ]
        for k_p, v_p in pares:
            rows_q.append([Paragraph(k_p, st_tdb), Paragraph(v_p, st_td)])

        tbl_q = Table(rows_q, colWidths=[44 * mm, w_dir - 44 * mm], repeatRows=1)
        tbl_q.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e3a5f")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cbd5e1")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 2.5), ("RIGHTPADDING", (0, 0), (-1, -1), 2.5),
            ("TOPPADDING", (0, 0), (-1, -1), 1.8), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.8),
        ]))
        avail_q = max(35 * mm, (y_top - 3.0 * mm) - (cy_top + 2.5 * mm))
        _, th_q = tbl_q.wrap(w_dir, avail_q)
        tbl_q.drawOn(c, x_dir, max(cy_top + 2.5 * mm, y_top - 3.0 * mm - th_q))

        folhas += 1

    return folhas


def gerar_pdf_a3_escadas_rampas(dados: dict, cfg_global: dict, filtro_id: str | None = None, escala_pref: str = "1:25") -> bytes:
    from reportlab.lib.pagesizes import A3, landscape
    from reportlab.pdfgen import canvas as rl_canvas
    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf, pagesize=landscape(A3))
    c.setTitle(f"Detalhamento Executivo de Escadas e Rampas — {filtro_id or 'Projeto'}")
    n = desenhar_pranchas_escadas_rampas_no_canvas(c, dados, cfg_global, filtro_id=filtro_id, escala_pref=escala_pref, ja_tem_pagina_anterior=False)
    if n == 0:
        _desenhar_moldura_e_carimbo_a3(c, cfg_global, "DETALHAMENTO DE ESCADAS / RAMPAS", "ARQ-ESC-01", "1:25", "Nenhuma escada ou rampa ativa")
    c.save()
    return buf.getvalue()




# ==============================================================================
# PRANCHAS A3 CONDICIONAIS: FUNDAÇÃO & ESTRUTURA (`EST-01`, `EST-02`)
# E TERRAPLANAGEM (`TER-01`) — GERADAS SE E SOMENTE SE A ETAPA EXISTIR NO PROJETO
# ==============================================================================

def desenhar_pranchas_estrutura_no_canvas(
    c,
    dados: dict,
    cfg_global: dict,
    escala_pref: str = "Auto (Melhor Escala ABNT)",
    ja_tem_pagina_anterior: bool = False,
) -> int:
    """
    Gera 2 pranchas A3 Paisagem ABNT SE E SOMENTE SE a etapa Fundação & Estrutura existir no projeto:
      - EST-01: Planta de Fôrma, Locação de Fundações, Vigas (status), Pilares e Áreas de Influência;
      - EST-02: Memória de Verificação (Panos de Laje, Vigas, Pilares, Fundações & Checklist ABNT).
    """
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, Table, TableStyle

    try:
        from motores import motor_estrutura_fundacao as mest
    except Exception:
        return 0

    if not mest.etapa_estrutura_existe(dados, cfg_global):
        return 0

    res = mest.executar_analise_estrutural_completa(dados, cfg_global)
    b = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]
    xmin, ymin, xmax, ymax = float(b[0]), float(b[1]), float(b[2]), float(b[3])
    larg_m = max(2.0, xmax - xmin + 1.2)
    alt_m = max(2.0, ymax - ymin + 1.2)

    den, rot90 = _otimizar_escala_e_rotacao_abnt(larg_m, alt_m, 268.0, 250.0, escala_pref, permitir_rot90=True)
    escala_txt = f"1:{den}"

    # -------------------- FOLHA EST-01: PLANTA DE FÔRMA & FUNDAÇÕES --------------------
    if ja_tem_pagina_anterior:
        c.showPage()
    x0, y0, x1, y1, cx0, cy_top = _desenhar_moldura_e_carimbo_a3(
        c, cfg_global,
        titulo_prancha="PLANTA DE FÔRMA, FUNDAÇÕES & ÁREAS DE INFLUÊNCIA",
        codigo_prancha="EST-01",
        escala_txt=escala_txt,
        subtitulo=f"Lajes: {res['materiais']['lajes']} • Vigas: {res['materiais']['vigas']} • Pilares: {res['materiais']['pilares']}",
    )

    pad = 4.0 * mm
    draw_x0, draw_y0, draw_x1, draw_y1 = x0 + pad, y0 + 10 * mm, cx0 - pad, y1 - 9 * mm
    pt_m = (1000.0 / float(den)) * mm

    c.saveState()
    c.setFillColor(colors.HexColor("#0f172a"))
    c.setFont("Helvetica-Bold", 9.8)
    c.drawString(draw_x0, y1 - 6.5 * mm, f"EST-01 — PLANTA DE FÔRMA, FUNDAÇÕES ({res['fundacao_eleita'].upper()}) & ÁREAS DE INFLUÊNCIA   [ESC. {escala_txt}]")
    c.restoreState()

    c.saveState()
    if rot90:
        cx_w, cy_w = 0.5 * (xmin + xmax), 0.5 * (ymin + ymax)
        c.translate(0.5 * (draw_x0 + draw_x1), 0.5 * (draw_y0 + draw_y1))
        c.rotate(90)
        px = lambda xm: (float(xm) - cx_w) * pt_m
        py = lambda ym: (float(ym) - cy_w) * pt_m
    else:
        off_x = draw_x0 + 0.5 * ((draw_x1 - draw_x0) - (xmax - xmin) * pt_m) - xmin * pt_m
        off_y = draw_y0 + 0.5 * ((draw_y1 - draw_y0) - (ymax - ymin) * pt_m) - ymin * pt_m
        px = lambda xm: off_x + float(xm) * pt_m
        py = lambda ym: off_y + float(ym) * pt_m

    # 1. Paredes de referência (cinza leve)
    c.setStrokeColor(colors.HexColor("#cbd5e1"))
    c.setLineWidth(0.55)
    for w in dados.get("paredes") or []:
        c.line(px(w["x1"]), py(w["y1"]), px(w["x2"]), py(w["y2"]))

    # 2. Áreas de influência (tracejado azul-claro)
    c.setStrokeColor(colors.HexColor("#38bdf8"))
    c.setLineWidth(0.45)
    c.setDash(2.5, 2.0)
    for info in (res.get("areas_inf") or {}).values():
        bx0_i, by0_i, bx1_i, by1_i = info["bbox"]
        c.rect(px(bx0_i), py(by0_i), (bx1_i - bx0_i) * pt_m, (by1_i - by0_i) * pt_m, fill=0, stroke=1)
    c.setDash()

    # 3. Vigas (verde=aprovada, vermelho=revisar)
    st_v = {r["Viga"]: r for r in res.get("vigas", [])}
    for vg in res.get("vigas_raw") or []:
        rv = st_v.get(vg["id"], {"ok": True, "Seção": ""})
        c.setStrokeColor(colors.HexColor("#15803d") if rv.get("ok", True) else colors.HexColor("#dc2626"))
        c.setLineWidth(1.6)
        c.line(px(vg["x1"]), py(vg["y1"]), px(vg["x2"]), py(vg["y2"]))
        c.setFillColor(colors.HexColor("#15803d") if rv.get("ok", True) else colors.HexColor("#dc2626"))
        c.setFont("Helvetica-Bold", 5.5)
        c.drawCentredString(px(0.5 * (vg["x1"] + vg["x2"])), py(0.5 * (vg["y1"] + vg["y2"])) + 2.5, f"{vg['id']} ({rv.get('Seção','')})")

    # 4. Fundações (Sapatas/Blocos + Estacas) e Pilares
    st_p = {r["Pilar"]: r for r in res.get("pilares", [])}
    for f_it in res.get("fundacoes") or []:
        g = f_it.get("_geo") or {}
        cx_p, cy_p = float(g.get("cx", 0)), float(g.get("cy", 0))
        bx_p, by_p = float(g.get("bx", 0.15)), float(g.get("by", 0.25))
        lado = float(g.get("lado_m", 0.80))
        c.setFillColor(colors.Color(0.85, 0.75, 0.98, alpha=0.28))
        c.setStrokeColor(colors.HexColor("#7e22ce"))
        c.setLineWidth(0.9)
        c.rect(px(cx_p - lado * 0.5), py(cy_p - lado * 0.5), lado * pt_m, lado * pt_m, fill=1, stroke=1)
        if not g.get("eh_sapata", True) and int(g.get("n_estacas", 0)) >= 1:
            n_e = int(g["n_estacas"])
            r_e = max(1.8, float(g.get("diam_est_cm", 30)) / 200.0 * pt_m)
            c.setStrokeColor(colors.HexColor("#b91c1c"))
            c.setLineWidth(0.75)
            if n_e == 1:
                c.circle(px(cx_p), py(cy_p), r_e, fill=0, stroke=1)
            else:
                for ke in range(n_e):
                    ang = 2.0 * math.pi * ke / n_e
                    c.circle(px(cx_p + lado * 0.22 * math.cos(ang)), py(cy_p + lado * 0.22 * math.sin(ang)), r_e, fill=0, stroke=1)
        ok_p = st_p.get(f_it["Pilar"], {"ok": True}).get("ok", True)
        c.setFillColor(colors.HexColor("#1d4ed8") if ok_p else colors.HexColor("#dc2626"))
        c.setStrokeColor(colors.HexColor("#0f172a"))
        c.rect(px(cx_p - bx_p * 0.5), py(cy_p - by_p * 0.5), max(3.5, bx_p * pt_m), max(3.5, by_p * pt_m), fill=1, stroke=1)
        c.setFont("Helvetica-Bold", 5.4)
        c.drawString(px(cx_p + lado * 0.5) + 2.0, py(cy_p) + 1.5, f"{f_it['Pilar']} ({f_it['Carga Nk (kN)']:.0f}kN)")
    c.restoreState()

    # Faixa lateral direita acima do carimbo: Resumo Geotécnico, Vento e Legenda
    lx0, lw = cx0, x1 - cx0
    ly_t = y1 - pad
    c.saveState()
    c.setFillColor(colors.HexColor("#0f172a"))
    c.rect(lx0, ly_t - 6.5 * mm, lw, 6.5 * mm, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 6.8)
    c.drawString(lx0 + 2.5 * mm, ly_t - 4.4 * mm, "PARÂMETROS GEOTÉCNICOS, VENTO & MATERIAIS")
    c.setFillColor(colors.HexColor("#0f172a"))
    c.setFont("Helvetica", 6.2)
    y_cur = ly_t - 11.0 * mm
    for lin_r in [
        f"• Solo: {res['est']['solo'][:38]}",
        f"• SPT Adotado: {res['spt_ef']} | σ_adm = {res['sigma_adm_kpa']:.0f} kPa",
        f"• Fundação Eleita: {res['fundacao_eleita']}",
        f"• Concreto Fundações: {res['vol_conc_fundacoes_m3']:.1f} m³" + (f" ({res['comp_estacas_tot_m']:.0f}m est.)" if res["comp_estacas_tot_m"] > 0 else ""),
        f"• Pavimentos: {res['n_pav']} | Carga Total: {res['carga_total_obra_kn']:.0f} kN",
        f"• Pórtico DSM: γz X/Y = {res['portico']['gamma_z_x']:.2f}/{res['portico']['gamma_z_y']:.2f} | Drift={res['portico']['drift_x_mm']}/{res['portico']['drift_y_mm']}mm",
        f"• Vento (NBR 6123): Vk={res['vento']['vk_ms']}m/s | F={res['vento']['f_vento_max_kn']:.0f}kN | Suc.Telh={res['vento']['telhado_succao_kn_m2']}kN/m²",
        f"• CAA: {res['est']['caa'][:36]}",
        f"• Lajes: {res['materiais']['lajes']} ({res['est']['laje_sistema'][:26]})",
        f"• Vigas: {res['materiais']['vigas']} | Pilares: {res['materiais']['pilares']}",
        "• Legenda: Verde=Aprovado | Vermelho=Revisar | Roxo=Sapata/Bloco",
        "• AVISO: Pré-dimensionamento BIM. Exige SPT + ART/RRT.",
    ]:
        c.drawString(lx0 + 2.5 * mm, y_cur, lin_r)
        y_cur -= 5.0 * mm
    c.restoreState()

    # -------------------- FOLHA EST-02: MEMÓRIA DE VERIFICAÇÃO & CHECKLIST --------------------
    c.showPage()
    x0, y0, x1, y1, cx0, cy_top = _desenhar_moldura_e_carimbo_a3(
        c, cfg_global,
        titulo_prancha="MEMÓRIA DE VERIFICAÇÃO ESTRUTURAL & CHECKLIST ABNT",
        codigo_prancha="EST-02",
        escala_txt="S/ESC",
        subtitulo="NBR 6118 • NBR 6120 • NBR 6122 • NBR 6123 • NBR 8800 • NBR 7190",
    )

    st_th = ParagraphStyle("es2_th", fontName="Helvetica-Bold", fontSize=5.8, leading=7.0, textColor=colors.white)
    st_td = ParagraphStyle("es2_td", fontName="Helvetica", fontSize=5.4, leading=6.5, textColor=colors.HexColor("#0f172a"))
    st_tdb = ParagraphStyle("es2_tdb", fontName="Helvetica-Bold", fontSize=5.4, leading=6.5, textColor=colors.HexColor("#0f172a"))

    def _draw_tbl(rows_d, col_ws, bx, top_y, hdr_hex="#1e3a5f", max_h=80 * mm):
        t = Table(rows_d, colWidths=col_ws, repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(hdr_hex)),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cbd5e1")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 2.2), ("RIGHTPADDING", (0, 0), (-1, -1), 2.2),
            ("TOPPADDING", (0, 0), (-1, -1), 1.8), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.8),
        ]))
        _, th = t.wrap(sum(col_ws), max_h)
        t.drawOn(c, bx, top_y - th)
        return top_y - th - 4.0 * mm

    w_col_esq = (x1 - x0 - 3 * pad) * 0.56
    w_col_dir = (x1 - x0 - 3 * pad) - w_col_esq
    y_e = y1 - pad - 4 * mm
    y_d = y1 - pad - 4 * mm

    # Esquerda: Vigas + Pilares
    rows_v = [[Paragraph(h, st_th) for h in ("Viga", "Seção", "Vão", "Msd", "Flexão", "Cisalh.", "Barriga", "Especificação", "Status")]]
    for rv in res["vigas"][:16]:
        rows_v.append([
            Paragraph(rv["Viga"], st_tdb), Paragraph(rv["Seção"], st_td), Paragraph(f"{rv['Vão L (m)']:.2f}m", st_td),
            Paragraph(f"{rv['Msd (kN·m)']:.1f}", st_td), Paragraph(rv["Flexão (ELU)"].replace("🟢 ", "").replace("🔴 ", "!"), st_td),
            Paragraph(rv["Cisalh. (ELU)"].replace("🟢 ", "").replace("🔴 ", "!"), st_td), Paragraph(rv["Barriga / Flecha"].replace("🟢 ", "").replace("🔴 ", "!"), st_td),
            Paragraph(rv["Especificação / Armadura"][:24], st_td), Paragraph("OK" if rv["ok"] else "REVISAR", st_tdb),
        ])
    y_e = _draw_tbl(rows_v, [16*mm, 20*mm, 15*mm, 15*mm, 16*mm, 16*mm, 28*mm, w_col_esq - 144*mm, 18*mm], x0 + pad, y_e, "#1e3a5f", 115 * mm)

    rows_p = [[Paragraph(h, st_th) for h in ("Pilar", "Seção", "Nk", "Mxd/Myd", "Biax.", "Fundação (SPT / Sapata)", "Status")]]
    f_map = {f["Pilar"]: f["Dimensionamento Preliminar"] for f in res["fundacoes"]}
    for rp in res["pilares"][:16]:
        biax_s = str(rp.get("Interação Biaxial", rp.get("Taxa Uso", "-"))).replace("🟢 ", "").replace("🔴 ", "!")
        rows_p.append([
            Paragraph(rp["Pilar"], st_tdb), Paragraph(rp["Seção"], st_td),
            Paragraph(f"{rp['Nk (kN)']:.0f}kN", st_td), Paragraph(str(rp.get("Mxd/Myd (kN·m)", "-")), st_td),
            Paragraph(biax_s, st_tdb), Paragraph(str(f_map.get(rp["Pilar"], "-"))[:38], st_td),
            Paragraph("OK" if rp["ok"] else "REVISAR", st_tdb),
        ])
    _draw_tbl(rows_p, [15*mm, 19*mm, 16*mm, 22*mm, 13*mm, w_col_esq - 103*mm, 18*mm], x0 + pad, y_e, "#0c4a6e", 115 * mm)

    # Direita: Panos de Laje + Checklist Normativo (acima do carimbo)
    rows_l = [[Paragraph(h, st_th) for h in ("Pano Laje", "Lx×Ly", "h", "Flecha/Lim", "Status")]]
    for rl in res["panos_laje"][:10]:
        rows_l.append([
            Paragraph(rl["Pano"][:26], st_tdb), Paragraph(f"{rl['Lx (m)']:.2f}×{rl['Ly (m)']:.2f}", st_td),
            Paragraph(f"{rl['h (cm)']:.0f}cm", st_td), Paragraph(f"{rl['Flecha (mm)']:.1f}/{rl['Lim L/250 (mm)']:.1f}mm", st_td),
            Paragraph("OK" if rl["ok"] else "REVISAR", st_tdb),
        ])
    y_d = _draw_tbl(rows_l, [48*mm, 24*mm, 14*mm, 28*mm, w_col_dir - 114*mm], x0 + pad + w_col_esq + pad, y_d, "#0f766e", 85 * mm)

    rows_ck = [[Paragraph(h, st_th) for h in ("Item Checklist Normativo", "Status", "Ação Recomendada")]]
    for ck in res["checklist"]:
        st_clean = ck["Status"].replace("🟢 ", "OK: ").replace("🔴 ", "REPROV: ").replace("🟡 ", "ATENÇÃO: ")
        rows_ck.append([Paragraph(ck["Item"], st_tdb), Paragraph(st_clean[:26], st_td), Paragraph(ck["Ação Recomendada"][:46], st_td)])
    _draw_tbl(rows_ck, [48*mm, 34*mm, w_col_dir - 82*mm], x0 + pad + w_col_esq + pad, y_d, "#7c2d12", max(50 * mm, y_d - cy_top - 4 * mm))

    return 2


def gerar_pdf_a3_estrutura_fundacao(dados: dict, cfg_global: dict, escala_pref: str = "Auto (Melhor Escala ABNT)") -> bytes:
    from reportlab.lib.pagesizes import A3, landscape
    from reportlab.pdfgen import canvas as rl_canvas
    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf, pagesize=landscape(A3))
    c.setTitle("Fundação & Estrutura — Pranchas A3 Executivas (EST-01 / EST-02)")
    n = desenhar_pranchas_estrutura_no_canvas(c, dados, cfg_global, escala_pref=escala_pref, ja_tem_pagina_anterior=False)
    if n == 0:
        _desenhar_moldura_e_carimbo_a3(c, cfg_global, "FUNDAÇÃO & ESTRUTURA", "EST-01", "S/ESC", "Etapa não ativada neste projeto")
    c.save()
    return buf.getvalue()


def desenhar_prancha_terraplanagem_no_canvas(
    c,
    dados: dict,
    cfg_global: dict,
    escala_pref: str = "Auto (Melhor Escala ABNT)",
    ja_tem_pagina_anterior: bool = False,
) -> int:
    """
    Gera a prancha A3 `TER-01` (Planta de Corte/Aterro + Perfil Longitudinal + Balanço de Massas)
    SE E SOMENTE SE a etapa de Terraplanagem existir no projeto!
    """
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, Table, TableStyle

    try:
        from motores import motor_terraplanagem as mter
        from motores import motor_elementos_especiais as mesp
    except Exception:
        return 0

    if not mter.etapa_terraplanagem_existe(dados, cfg_global):
        return 0

    tp = mter.garantir_cfg_terraplanagem(cfg_global)
    bal = mter.calcular_balanco_terraplanagem(dados, cfg_global)

    if ja_tem_pagina_anterior:
        c.showPage()

    # Bounds da planta de terraplanagem
    xs_all, ys_all = [], []
    for w in dados.get("paredes") or []:
        xs_all.extend([float(w["x1"]), float(w["x2"])]); ys_all.extend([float(w["y1"]), float(w["y2"])])
    for t_r in dados.get("terreno_platos") or []:
        if t_r.get("ativo", True):
            t = mesp.normalizar_plato_terreno(dict(t_r))
            xs_all.extend([t["cx"] - t["largura_m"]*0.5, t["cx"] + t["largura_m"]*0.5])
            ys_all.extend([t["cy"] - t["comprimento_m"]*0.5, t["cy"] + t["comprimento_m"]*0.5])
    if not xs_all:
        xs_all, ys_all = [0.0, float(tp["malha_larg_x_m"])], [0.0, float(tp["malha_comp_y_m"])]
    xmin, xmax, ymin, ymax = min(xs_all), max(xs_all), min(ys_all), max(ys_all)
    den = _escolher_escala_abnt(max(2.0, xmax - xmin + 1.0), max(2.0, ymax - ymin + 1.0), 175.0, 220.0, escala_pref)
    escala_txt = f"1:{den}"

    x0, y0, x1, y1, cx0, cy_top = _desenhar_moldura_e_carimbo_a3(
        c, cfg_global,
        titulo_prancha="PLANTA DE TERRAPLANAGEM, PERFIL & BALANÇO DE MASSAS",
        codigo_prancha="TER-01",
        escala_txt=escala_txt,
        subtitulo=f"Corte {bal['corte_banco_m3']:.1f}m³ × Aterro {bal['aterro_compactado_m3']:.1f}m³",
    )

    pad = 4.0 * mm
    w_esq = (x1 - x0 - 3 * pad) * 0.48
    w_dir = (x1 - x0 - 3 * pad) - w_esq
    x_dir = x0 + pad + w_esq + pad

    # 1. ESQUERDA: PLANTA DE CORTE & ATERRO
    pl_x0, pl_y0, pl_h = x0 + pad, y0 + pad, (y1 - y0) - 2 * pad
    c.saveState()
    c.setFillColor(colors.white)
    c.setStrokeColor(colors.HexColor("#cbd5e1"))
    c.rect(pl_x0, pl_y0, w_esq, pl_h, fill=1, stroke=1)
    c.setFillColor(colors.HexColor("#3f6212"))
    c.rect(pl_x0, pl_y0 + pl_h - 7.0 * mm, w_esq, 7.0 * mm, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 7.6)
    c.drawString(pl_x0 + 2.5 * mm, pl_y0 + pl_h - 4.8 * mm, "PLANTA DE TERRAPLANAGEM — ZONAS DE CORTE (VERM.) × ATERRO (AZUL)")
    c.drawRightString(pl_x0 + w_esq - 2.5 * mm, pl_y0 + pl_h - 4.8 * mm, f"ESC. {escala_txt}")

    pt_m = min((1000.0 / float(den)) * mm, (w_esq - 18 * mm) / max(1.0, xmax - xmin), (pl_h - 24 * mm) / max(1.0, ymax - ymin))
    ox_p = pl_x0 + 0.5 * (w_esq - (xmax - xmin) * pt_m) - xmin * pt_m
    oy_p = pl_y0 + 0.5 * ((pl_h - 10 * mm) - (ymax - ymin) * pt_m) - ymin * pt_m
    px = lambda xm: ox_p + float(xm) * pt_m
    py = lambda ym: oy_p + float(ym) * pt_m

    for i, t_r in enumerate(dados.get("terreno_platos") or [], start=1):
        t = mesp.normalizar_plato_terreno(dict(t_r), idx=i)
        if not t["ativo"]:
            continue
        hw, hl = t["largura_m"] * 0.5, t["comprimento_m"] * 0.5
        pts = [mesp._tf_pt(t["cx"], t["cy"], t["rotacao_graus"], a, b) for a, b in ((-hw, -hl), (hw, -hl), (hw, hl), (-hw, hl))]
        dz = t["z_natural"] - t["z_projeto"]
        eh_c = dz > 0
        c.setFillColor(colors.Color(0.94, 0.27, 0.27, alpha=0.22) if eh_c else colors.Color(0.23, 0.51, 0.96, alpha=0.22))
        c.setStrokeColor(colors.HexColor("#dc2626") if eh_c else colors.HexColor("#2563eb"))
        c.setLineWidth(1.0)
        p_pl = c.beginPath()
        p_pl.moveTo(px(pts[0][0]), py(pts[0][1]))
        for pt in pts[1:]:
            p_pl.lineTo(px(pt[0]), py(pt[1]))
        p_pl.close()
        c.drawPath(p_pl, fill=1, stroke=1)
        c.setFillColor(colors.HexColor("#7f1d1d") if eh_c else colors.HexColor("#1e3a8a"))
        c.setFont("Helvetica-Bold", 6.0)
        c.drawCentredString(px(t["cx"]), py(t["cy"]), f"{t['id']} ({'CORTE' if eh_c else 'ATERRO'} {abs(dz):.2f}m)")

    c.setStrokeColor(colors.HexColor("#334155"))
    c.setLineWidth(0.7)
    for w in dados.get("paredes") or []:
        c.line(px(w["x1"]), py(w["y1"]), px(w["x2"]), py(w["y2"]))
    c.restoreState()

    # 2. DIREITA SUPERIOR: PERFIL LONGITUDINAL DO TERRENO
    pf_h = 82 * mm
    pf_y0 = (y1 - pad) - pf_h
    c.saveState()
    c.setFillColor(colors.HexColor("#f8fafc"))
    c.setStrokeColor(colors.HexColor("#cbd5e1"))
    c.rect(x_dir, pf_y0, w_dir, pf_h, fill=1, stroke=1)
    c.setFillColor(colors.HexColor("#1e3a5f"))
    c.rect(x_dir, pf_y0 + pf_h - 6.5 * mm, w_dir, 6.5 * mm, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 7.2)
    c.drawString(x_dir + 2.5 * mm, pf_y0 + pf_h - 4.5 * mm, "PERFIL LONGITUDINAL — TERRENO NATURAL × COTA DE PROJETO")

    mr = bal["malha"]
    ys_p = mr["ys"]
    mid_c = mr["dz_grid"].shape[1] // 2
    z_proj = float(tp.get("malha_cota_projeto_m", 0.0))
    z_nats = [float(mr["dz_grid"][j, mid_c] + z_proj) for j in range(len(ys_p))]
    z_lo = min(min(z_nats), z_proj) - 0.35
    z_hi = max(max(z_nats), z_proj) + 0.35
    ux = lambda yv: x_dir + 12 * mm + ((float(yv) - float(ys_p[0])) / max(0.5, float(ys_p[-1]) - float(ys_p[0]))) * (w_dir - 22 * mm)
    uz = lambda zv: pf_y0 + 10 * mm + ((float(zv) - z_lo) / max(0.4, z_hi - z_lo)) * (pf_h - 24 * mm)

    c.setStrokeColor(colors.HexColor("#0284c7"))
    c.setLineWidth(1.1)
    c.setDash(3.0, 2.0)
    c.line(ux(ys_p[0]), uz(z_proj), ux(ys_p[-1]), uz(z_proj))
    c.setDash()
    c.setStrokeColor(colors.HexColor("#d97706"))
    c.setLineWidth(1.5)
    for k in range(len(ys_p) - 1):
        c.line(ux(ys_p[k]), uz(z_nats[k]), ux(ys_p[k + 1]), uz(z_nats[k + 1]))
    c.setFillColor(colors.HexColor("#0f172a"))
    c.setFont("Helvetica-Bold", 6.0)
    c.drawString(x_dir + 12 * mm, uz(z_proj) + 2.5, f"Platô Projeto Z = {z_proj:+.2f} m")
    c.restoreState()

    # 3. DIREITA INFERIOR (ACIMA DO CARIMBO): QUADRO DE BALANÇO DE MASSAS & VEREDICTO
    st_th = ParagraphStyle("t_th", fontName="Helvetica-Bold", fontSize=6.0, leading=7.2, textColor=colors.white)
    st_td = ParagraphStyle("t_td", fontName="Helvetica", fontSize=5.8, leading=7.0, textColor=colors.HexColor("#0f172a"))
    st_tdb = ParagraphStyle("t_tdb", fontName="Helvetica-Bold", fontSize=5.8, leading=7.0, textColor=colors.HexColor("#0f172a"))

    rows_t = [[Paragraph(h, st_th) for h in ("Serviço / Balanço de Massas", "Volume (m³)", "Logística / Obs.", "Subtotal (R$)")]]
    for serv, vol_s, obs_s, rs_s in [
        ("Escavação / Corte no Banco", f"{bal['corte_banco_m3']:.2f}", f"Empolamento +{tp['empolamento_pct']:.0f}%", f"R$ {bal['custo_corte_rs']:,.2f}"),
        ("Aterro Compactado", f"{bal['aterro_compactado_m3']:.2f}", f"Compactação -{tp['compactacao_pct']:.0f}%", f"R$ {bal['custo_compactacao_rs']:,.2f}"),
        ("Compensação Interna (Reaproveit.)", f"{bal['reaproveitamento_m3']:.2f}", "Terra reaproveitada na obra", "Incluso"),
        ("Bota-Fora Empolado (Excesso)", f"{bal['bota_fora_empolado_m3']:.2f}", f"{bal['caminhoes_bota_fora']} viagens ({tp['capacidade_caminhao_m3']:.0f}m³)", f"R$ {bal['custo_bota_fora_rs']:,.2f}"),
        ("Compra de Aterro Solto (Déficit)", f"{bal['compra_aterro_solto_m3']:.2f}", f"{bal['caminhoes_compra']} viagens ({tp['capacidade_caminhao_m3']:.0f}m³)", f"R$ {bal['custo_compra_aterro_rs']:,.2f}"),
        ("TOTAL ESTIMADO TERRAPLANAGEM", f"Saldo {bal['saldo_geometrico_m3']:+.1f}", bal["veredicto"][:38], f"R$ {bal['custo_total_rs']:,.2f}"),
    ]:
        rows_t.append([Paragraph(serv, st_tdb if "TOTAL" in serv else st_td), Paragraph(vol_s, st_tdb), Paragraph(obs_s, st_td), Paragraph(rs_s.replace(",", "X").replace(".", ",").replace("X", "."), st_tdb)])

    tbl_t = Table(rows_t, colWidths=[62 * mm, 24 * mm, w_dir - 114 * mm, 28 * mm], repeatRows=1)
    tbl_t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#3f6212")),
        ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#ecfccb")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, colors.HexColor("#f8fafc")]),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cbd5e1")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 2.5), ("RIGHTPADDING", (0, 0), (-1, -1), 2.5),
        ("TOPPADDING", (0, 0), (-1, -1), 2.2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.2),
    ]))
    _, th_t = tbl_t.wrap(w_dir, max(45 * mm, pf_y0 - cy_top - 5 * mm))
    tbl_t.drawOn(c, x_dir, max(cy_top + 3 * mm, pf_y0 - 3.5 * mm - th_t))
    return 1


def gerar_pdf_a3_terraplanagem(dados: dict, cfg_global: dict, escala_pref: str = "Auto (Melhor Escala ABNT)") -> bytes:
    from reportlab.lib.pagesizes import A3, landscape
    from reportlab.pdfgen import canvas as rl_canvas
    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf, pagesize=landscape(A3))
    c.setTitle("Terraplanagem — Prancha A3 Executiva (TER-01)")
    n = desenhar_prancha_terraplanagem_no_canvas(c, dados, cfg_global, escala_pref=escala_pref, ja_tem_pagina_anterior=False)
    if n == 0:
        _desenhar_moldura_e_carimbo_a3(c, cfg_global, "TERRAPLANAGEM", "TER-01", "S/ESC", "Etapa não ativada neste projeto")
    c.save()
    return buf.getvalue()




# ==============================================================================
# MATRIZ DE ESCOPO PRÉVIO DO CADERNO EXECUTIVO (PROJETOS × AMBIENTES)
# Permite escolher exatamente quais ambientes entram em cada disciplina (ex.: só
# áreas molhadas na Hidráulica, ambientes específicos nas Vistas, Gesso, Elétrica e Luz)
# ==============================================================================

def _norm_nome_amb_cad(s: str) -> str:
    import unicodedata as _ud
    n = _ud.normalize("NFKD", str(s or "")).encode("ASCII", "ignore").decode("ASCII")
    return " ".join(n.upper().split())


def _eh_area_molhada_nome(nome: str) -> bool:
    u = _norm_nome_amb_cad(nome)
    return any(k in u for k in ("BANHEIR", "BWC", "LAVAB", "COZINH", "GOURMET", "SERVIC", "LAVAND", "CHURRAS", "PISCIN", "SAUNA", "COPA", "VESTIAR", "WC"))


def diagnosticar_disciplinas_por_ambiente(dados: dict, cfg_global: dict | None = None) -> list[dict]:
    """
    Analisa rapidamente cada ambiente do projeto (sem reconstruir malhas 3D) e conta
    quantos elementos ativos existem por disciplina (Hidráulica, Elétrica, Iluminação, Gesso e Móveis).
    """
    ambs = [a for a in (dados.get("ambientes") or []) if isinstance(a, dict) and str(a.get("nome") or "").strip()]
    hidro_pts_at = [hp for hp in (dados.get("hidro_pontos") or []) if isinstance(hp, dict) and hp.get("ativo", True)]
    hidro_nos_at = [hn for hn in (dados.get("hidro_nos") or []) if isinstance(hn, dict) and hn.get("ativo", True)]
    res = []
    vistos: set[str] = set()

    for amb in ambs:
        nome = str(amb["nome"]).strip()
        if nome in vistos:
            continue
        vistos.add(nome)
        area = round(float(amb.get("area", 0.0) or 0.0), 1)

        ax0, ay0, ax1, ay1, _ = _bounds_amb_seguro(amb)
        def _in_box(px_v: float, py_v: float, tol: float) -> bool:
            return (ax0 - tol) <= px_v <= (ax1 + tol) and (ay0 - tol) <= py_v <= (ay1 + tol)

        # Contagem estrita por ambiente (evita vazamento através de paredes compartilhadas de 15cm!)
        n_hidro = sum(1 for hp in hidro_pts_at if _pertence_ao_ambiente_estrito(hp, amb, "cx", "cy", tol_sem_amb=0.10)) + sum(
            1 for hn in hidro_nos_at if _pertence_ao_ambiente_estrito(hn, amb, "cx", "cy", tol_sem_amb=0.14)
        )
        tem_hidro = n_hidro > 0

        n_ele = sum(
            1 for el in (dados.get("eletrica") or [])
            if isinstance(el, dict) and el.get("ativa", True) and _pertence_ao_ambiente_estrito(el, amb, "x", "y", tol_sem_amb=0.10)
        ) + sum(
            1 for q in (dados.get("quadros_eletricos") or [])
            if isinstance(q, dict) and q.get("ativo", True) and _pertence_ao_ambiente_estrito(q, amb, "cx", "cy", tol_sem_amb=0.14)
        )

        n_gesso = sum(
            1 for gs in (dados.get("gesso_complexo") or [])
            if isinstance(gs, dict) and gs.get("ativo", True) and str(gs.get("ambiente") or "").strip() == nome
        )

        n_ilu = sum(
            1 for il in (dados.get("iluminacao") or [])
            if isinstance(il, dict) and il.get("ativo", True) and _pertence_ao_ambiente_estrito(il, amb, "cx", "cy", tol_sem_amb=0.10)
        )

        # Marcenaria / Marmoraria (informativo)
        n_mov = sum(
            1 for mv in (dados.get("moveis") or [])
            if isinstance(mv, dict) and mv.get("ativo", True) and str(mv.get("ambiente") or "").strip() == nome
        ) + sum(
            1 for mr in (dados.get("marmoraria") or [])
            if isinstance(mr, dict) and mr.get("ativo", True) and str(mr.get("ambiente") or "").strip() == nome
        )

        tags = []
        if tem_hidro:
            tags.append(f"💧 {max(1, n_hidro)}")
        if n_ele > 0:
            tags.append(f"⚡ {n_ele}")
        if n_ilu > 0:
            tags.append(f"💡 {n_ilu}")
        if n_gesso > 0:
            tags.append(f"⬜ {n_gesso}")
        if n_mov > 0:
            tags.append(f"🪑 {n_mov}")

        res.append({
            "nome": nome,
            "area_m2": area,
            "n_hidro": n_hidro,
            "tem_hidro": tem_hidro,
            "n_ele": n_ele,
            "n_ilu": n_ilu,
            "n_gesso": n_gesso,
            "n_mov": n_mov,
            "eh_area_molhada": _eh_area_molhada_nome(nome),
            "resumo_itens": " • ".join(tags) if tags else "Sem instalações",
        })
    return res


def garantir_matriz_ambientes_caderno(
    dados: dict,
    cfg_global: dict,
    forcar_auto: bool = False,
) -> tuple[dict[str, dict[str, bool]], list[dict]]:
    """
    Garante e sincroniza a matriz persistente `cfg['estado_ui']['caderno_rcp']['matriz_ambientes']`
    com pré-seleção inteligente por disciplina:
      - `vistas`: True para todos os ambientes (ajustável);
      - `hidraulica`: True SOMENTE nos ambientes que possuem pontos/nós/tubos hidráulicos;
      - `eletrica`: True SOMENTE nos ambientes que possuem pontos elétricos ou quadros;
      - `iluminacao`: True SOMENTE nos ambientes que possuem luminárias ou gesso complexo;
      - `gesso`: True SOMENTE nos ambientes que possuem gesso complexo ativo.
    """
    opt = cfg_global.setdefault("estado_ui", {}).setdefault("caderno_rcp", {})
    diag = diagnosticar_disciplinas_por_ambiente(dados, cfg_global)
    matriz = opt.get("matriz_ambientes")
    if not isinstance(matriz, dict) or forcar_auto:
        matriz = {}

    nomes_validos = {d["nome"] for d in diag}
    # Remove ambientes que não existem mais no projeto
    for k_old in list(matriz.keys()):
        if k_old not in nomes_validos:
            matriz.pop(k_old, None)

    for d in diag:
        nm = d["nome"]
        if nm not in matriz or not isinstance(matriz[nm], dict):
            matriz[nm] = {
                "vistas": True,
                "hidraulica": bool(d["tem_hidro"]),
                "eletrica": bool(d["n_ele"] > 0),
                "iluminacao": bool(d["n_ilu"] > 0 or d["n_gesso"] > 0),
                "gesso": bool(d["n_gesso"] > 0),
            }
        else:
            row = matriz[nm]
            row.setdefault("vistas", True)
            row.setdefault("hidraulica", bool(d["tem_hidro"]))
            row.setdefault("eletrica", bool(d["n_ele"] > 0))
            row.setdefault("iluminacao", bool(d["n_ilu"] > 0 or d["n_gesso"] > 0))
            row.setdefault("gesso", bool(d["n_gesso"] > 0))

    opt["matriz_ambientes"] = matriz
    return matriz, diag


def obter_filtros_ambientes_por_disciplina(
    dados: dict,
    cfg_global: dict,
    opcoes_rcp_pdf: dict | None = None,
) -> dict[str, list[str] | None]:
    """
    Retorna o filtro de ambientes específico por disciplina para a geração do Caderno A3:
      `{"vistas": [...], "hidraulica": [...], "eletrica": [...], "iluminacao": [...], "gesso": [...]}`.
    Se `matriz_ambientes` estiver presente em `opcoes_rcp_pdf` ou `cfg_global`, usa as marcações
    individuais da matriz; caso contrário, cai no fallback legado `ambientes_detalhamento`.
    """
    opt = opcoes_rcp_pdf if isinstance(opcoes_rcp_pdf, dict) else (cfg_global.get("estado_ui", {}).get("caderno_rcp") or {})
    matriz = opt.get("matriz_ambientes")
    if not isinstance(matriz, dict):
        matriz = (cfg_global.get("estado_ui", {}).get("caderno_rcp") or {}).get("matriz_ambientes")

    if isinstance(matriz, dict) and len(matriz) > 0:
        ambs_ord = [str(a["nome"]).strip() for a in (dados.get("ambientes") or []) if isinstance(a, dict) and a.get("nome")]
        out = {}
        for disc in ("vistas", "hidraulica", "eletrica", "iluminacao", "gesso"):
            out[disc] = [nm for nm in ambs_ord if isinstance(matriz.get(nm), dict) and bool(matriz[nm].get(disc, False))]
        return out

    # Fallback legado (chamadas diretas antigas passando apenas `ambientes_detalhamento`)
    leg = opt.get("ambientes_detalhamento")
    val_leg = list(leg) if isinstance(leg, (list, tuple, set)) and len(leg) > 0 else None
    return {
        "vistas": val_leg,
        "hidraulica": val_leg,
        "eletrica": val_leg,
        "iluminacao": val_leg,
        "gesso": val_leg,
    }


def filtrar_pranchas_caderno_por_ambientes(
    pranchas: list[dict],
    dados: dict,
    cfg_global: dict,
) -> tuple[list[dict], list[str] | None]:
    """
    Filtra as pranchas planejadas do Caderno Executivo (`VIS-XX: Detalhamento por Ambiente`)
    de acordo com os ambientes marcados na coluna `Vistas (VIS)` da Matriz de Escopo,
    mantendo intactas todas as pranchas gerais (`CAPA`, `ARQ-01`, `HID-01`, `ELE-01`, etc.).
    Retorna `(pranchas_filtradas, nomes_ambs_vistas_ativos)`.
    """
    filtros = obter_filtros_ambientes_por_disciplina(dados, cfg_global)
    ambs_vis = filtros.get("vistas")
    if ambs_vis is None:
        return list(pranchas), None

    set_vis_norm = {_norm_nome_amb_cad(x) for x in ambs_vis}
    todos_ambs = sorted(
        [str(a["nome"]).strip() for a in (dados.get("ambientes") or []) if isinstance(a, dict) and a.get("nome")],
        key=lambda s: -len(s),
    )

    filtradas = []
    for p in pranchas:
        cod_u = str(p.get("codigo") or "").strip().upper()
        tit_u = _norm_nome_amb_cad(p.get("titulo") or "")
        eh_vis = cod_u.startswith("VIS") or ("VISTAS INTERNAS" in tit_u)
        if not eh_vis:
            filtradas.append(p)
            continue

        # Identifica qual ambiente esta prancha VIS-XX representa
        amb_p = str(p.get("ambiente") or p.get("ambiente_alvo") or p.get("nome_ambiente") or "").strip()
        if not amb_p:
            for nm_cand in todos_ambs:
                if _norm_nome_amb_cad(nm_cand) in tit_u:
                    amb_p = nm_cand
                    break
        if amb_p:
            if _norm_nome_amb_cad(amb_p) in set_vis_norm:
                filtradas.append(p)
        elif len(set_vis_norm) > 0:
            filtradas.append(p)

    return filtradas, ambs_vis



def gerar_pdf_a3_rcp_e_comandos(
    dados: dict,
    cfg_global: dict,
    opcoes_rcp_pdf: dict | None = None,
) -> bytes:
    """Gera o PDF A3 (Paisagem ABNT) com a Planta Refletida de Teto (RCP) e/ou Quadro de Comandos."""
    from reportlab.lib.pagesizes import A3, landscape
    from reportlab.pdfgen import canvas as rl_canvas

    opt = opcoes_rcp_pdf or {}
    inc_planta = bool(opt.get("incluir_planta_rcp", True))
    inc_quadro = bool(opt.get("incluir_quadro_comandos", True))
    tem_gesso_ativo = any(isinstance(g, dict) and g.get("ativo", True) for g in (dados.get("gesso_complexo") or []))
    inc_gesso = bool(opt.get("incluir_gesso_detalhe", tem_gesso_ativo)) and tem_gesso_ativo
    inc_hidro_det = bool(opt.get("incluir_hidro_detalhe_amb", False))
    inc_ele_det = bool(opt.get("incluir_eletrica_detalhe_amb", False))
    inc_ilu_det = bool(opt.get("incluir_iluminacao_detalhe_amb", False))
    tem_esc_rmp = any(isinstance(x, dict) and x.get("ativo", True) for x in ((dados.get("escadas") or []) + (dados.get("rampas") or [])))
    inc_esc_rmp = bool(opt.get("incluir_escadas_rampas_detalhe", tem_esc_rmp)) and tem_esc_rmp

    try:
        from motores import motor_estrutura_fundacao as _mest_chk
        tem_est_etapa = _mest_chk.etapa_estrutura_existe(dados, cfg_global)
    except Exception:
        tem_est_etapa = False
    try:
        from motores import motor_terraplanagem as _mter_chk
        tem_ter_etapa = _mter_chk.etapa_terraplanagem_existe(dados, cfg_global)
    except Exception:
        tem_ter_etapa = False

    inc_est = bool(opt.get("incluir_estrutura_fundacao", tem_est_etapa)) and tem_est_etapa
    inc_ter = bool(opt.get("incluir_terraplanagem", tem_ter_etapa)) and tem_ter_etapa

    filtros_disc = obter_filtros_ambientes_por_disciplina(dados, cfg_global, opt)
    ambs_ges = filtros_disc["gesso"]
    ambs_hid = filtros_disc["hidraulica"]
    ambs_ele = filtros_disc["eletrica"]
    ambs_ilu = filtros_disc["iluminacao"]

    if isinstance(ambs_ges, list) and len(ambs_ges) == 0:
        inc_gesso = False
    if isinstance(ambs_hid, list) and len(ambs_hid) == 0:
        inc_hidro_det = False
    if isinstance(ambs_ele, list) and len(ambs_ele) == 0:
        inc_ele_det = False
    if isinstance(ambs_ilu, list) and len(ambs_ilu) == 0:
        inc_ilu_det = False

    if not any((inc_planta, inc_quadro, inc_gesso, inc_hidro_det, inc_ele_det, inc_ilu_det, inc_esc_rmp, inc_est, inc_ter)):
        inc_planta = True

    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf, pagesize=landscape(A3))
    c.setTitle("Pranchas Executivas A3 — RCP, Gesso, Hidráulica, Elétrica e Iluminação")
    c.setAuthor(str(ecfg.normalizar_cfg_escritorio(cfg_global).get("nome_escritorio") or "Gerador BIM"))

    primeira = True
    if inc_planta:
        desenhar_prancha_rcp_no_canvas(c, dados, cfg_global, opcoes_rcp_pdf=opt, codigo_prancha="EL-RCP-01")
        primeira = False

    if inc_quadro:
        if not primeira:
            c.showPage()
        desenhar_prancha_quadro_comandos_no_canvas(c, dados, cfg_global, codigo_base="EL-RCP-02")
        primeira = False

    if inc_gesso:
        n_ges = desenhar_pranchas_gesso_no_canvas(
            c, dados, cfg_global, ambiente_filtro=ambs_ges, codigo_prefixo="ARQ-GES",
            ja_tem_pagina_anterior=(not primeira), escala_pref=str(opt.get("escala_gesso", "Auto (Melhor Escala ABNT)")),
        )
        if n_ges > 0:
            primeira = False

    if inc_hidro_det:
        n_hd = desenhar_pranchas_hidro_ambientes_no_canvas(
            c, dados, cfg_global, ambientes_filtro=ambs_hid,
            escala_pref=str(opt.get("escala_hidro", "1:25")),
            codigo_prefixo="HID-DET", ja_tem_pagina_anterior=(not primeira),
        )
        if n_hd > 0:
            primeira = False

    if inc_ele_det:
        n_ed = desenhar_pranchas_eletrica_ambientes_no_canvas(
            c, dados, cfg_global, ambientes_filtro=ambs_ele,
            escala_pref=str(opt.get("escala_eletrica", "1:25")),
            codigo_prefixo="ELE-DET", ja_tem_pagina_anterior=(not primeira),
        )
        if n_ed > 0:
            primeira = False

    if inc_ilu_det:
        n_id = desenhar_pranchas_iluminacao_ambientes_no_canvas(
            c, dados, cfg_global, ambientes_filtro=ambs_ilu,
            escala_pref=str(opt.get("escala_iluminacao", "1:25")),
            codigo_prefixo="ILU-DET", ja_tem_pagina_anterior=(not primeira),
        )
        if n_id > 0:
            primeira = False

    if inc_esc_rmp:
        n_er = desenhar_pranchas_escadas_rampas_no_canvas(
            c, dados, cfg_global, escala_pref=str(opt.get("escala_escadas", "1:25")),
            ja_tem_pagina_anterior=(not primeira),
        )
        if n_er > 0:
            primeira = False

    if inc_est:
        n_es = desenhar_pranchas_estrutura_no_canvas(
            c, dados, cfg_global, escala_pref=str(opt.get("escala_estrutura", "Auto (Melhor Escala ABNT)")),
            ja_tem_pagina_anterior=(not primeira),
        )
        if n_es > 0:
            primeira = False

    if inc_ter:
        n_tr = desenhar_prancha_terraplanagem_no_canvas(
            c, dados, cfg_global, escala_pref=str(opt.get("escala_terraplanagem", "Auto (Melhor Escala ABNT)")),
            ja_tem_pagina_anterior=(not primeira),
        )
        if n_tr > 0:
            primeira = False

    c.save()
    return buf.getvalue()


def mesclar_pdfs_bytes(pdf_base: bytes, pdf_anexo: bytes) -> tuple[bytes, bool]:
    """Mescla dois PDFs em memória usando pypdf (ou PyPDF2). Retorna `(bytes_finais, mesclou_ok)`."""
    if not pdf_base or not pdf_anexo:
        return pdf_base or pdf_anexo, False

    WriterCls = None
    ReaderCls = None
    try:
        from pypdf import PdfReader, PdfWriter
        ReaderCls, WriterCls = PdfReader, PdfWriter
    except Exception:
        try:
            from PyPDF2 import PdfReader, PdfWriter
            ReaderCls, WriterCls = PdfReader, PdfWriter
        except Exception:
            pass

    if ReaderCls is None or WriterCls is None:
        return pdf_base, False

    try:
        writer = WriterCls()
        for blob in (pdf_base, pdf_anexo):
            reader = ReaderCls(io.BytesIO(blob))
            for pg in reader.pages:
                writer.add_page(pg)
        out = io.BytesIO()
        writer.write(out)
        return out.getvalue(), True
    except Exception:
        return pdf_base, False


def _assinatura_opcoes_caderno_rcp(opt: dict) -> str:
    """Gera hash curto das opções + matriz de ambientes para invalidar cache de PDF avulso quando o usuário mudar algo."""
    import hashlib
    import json
    try:
        raw = json.dumps(opt or {}, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
        return hashlib.md5(raw).hexdigest()[:12]
    except Exception:
        return "default"


def tem_pranchas_extras_selecionadas(dados: dict, cfg_global: dict, opcoes_rcp_pdf: dict | None = None) -> tuple[bool, int]:
    """
    Verifica sem gerar PDF se há alguma prancha extra selecionada para anexar ao Caderno Executivo A3,
    retornando `(tem_extras, qtd_estimada_folhas)`.
    """
    opt = opcoes_rcp_pdf if isinstance(opcoes_rcp_pdf, dict) else (cfg_global.get("estado_ui", {}).get("caderno_rcp") or {})
    filtros_disc = obter_filtros_ambientes_por_disciplina(dados, cfg_global, opt)

    tem_ges_at = any(isinstance(g, dict) and g.get("ativo", True) for g in (dados.get("gesso_complexo") or []))
    n_esc_rmp = sum(1 for x in ((dados.get("escadas") or []) + (dados.get("rampas") or [])) if isinstance(x, dict) and x.get("ativo", True))
    try:
        from motores import motor_estrutura_fundacao as _mest_dv
        tem_est_dv = _mest_dv.etapa_estrutura_existe(dados, cfg_global)
    except Exception:
        tem_est_dv = False
    try:
        from motores import motor_terraplanagem as _mter_dv
        tem_ter_dv = _mter_dv.etapa_terraplanagem_existe(dados, cfg_global)
    except Exception:
        tem_ter_dv = False

    n_folhas = 0
    if opt.get("incluir_planta_rcp", True):
        n_folhas += 1
    if opt.get("incluir_quadro_comandos", True):
        n_folhas += 1
    if opt.get("incluir_gesso_detalhe", False) and tem_ges_at:
        ambs_g = filtros_disc["gesso"]
        if ambs_g is None or len(ambs_g) > 0:
            n_folhas += len(ambs_g) if isinstance(ambs_g, list) else 1
    if opt.get("incluir_hidro_detalhe_amb", False):
        ambs_h = filtros_disc["hidraulica"]
        if ambs_h is None or len(ambs_h) > 0:
            n_folhas += len(ambs_h) if isinstance(ambs_h, list) else 1
    if opt.get("incluir_eletrica_detalhe_amb", False):
        ambs_e = filtros_disc["eletrica"]
        if ambs_e is None or len(ambs_e) > 0:
            n_folhas += len(ambs_e) if isinstance(ambs_e, list) else 1
    if opt.get("incluir_iluminacao_detalhe_amb", False):
        ambs_i = filtros_disc["iluminacao"]
        if ambs_i is None or len(ambs_i) > 0:
            n_folhas += len(ambs_i) if isinstance(ambs_i, list) else 1
    if opt.get("incluir_escadas_rampas_detalhe", False) and n_esc_rmp > 0:
        n_folhas += n_esc_rmp
    if opt.get("incluir_estrutura_fundacao", True) and tem_est_dv:
        n_folhas += 2
    if opt.get("incluir_terraplanagem", True) and tem_ter_dv:
        n_folhas += 1

    return (n_folhas > 0), n_folhas


def anexar_pranchas_selecionadas_ao_pdf(
    pdf_base: bytes,
    dados: dict,
    cfg_global: dict,
    opcoes_rcp_pdf: dict | None = None,
) -> tuple[bytes, int]:
    """
    Gera as pranchas extras selecionadas (RCP, Comandos, Gesso, Hidráulica 1:25, Elétrica 1:25,
    Iluminação 1:25, Escadas/Rampas, Estrutura e Terraplanagem) SOB DEMANDA e mescla ao PDF base
    sem nenhum monkey-patch global. Retorna `(pdf_final_bytes, qtd_paginas_anexadas)`.
    """
    if not pdf_base:
        return pdf_base, 0
    opt = opcoes_rcp_pdf if isinstance(opcoes_rcp_pdf, dict) else (cfg_global.get("estado_ui", {}).get("caderno_rcp") or {})
    tem_ex, _ = tem_pranchas_extras_selecionadas(dados, cfg_global, opt)
    if not tem_ex:
        return pdf_base, 0

    try:
        pdf_anexo = gerar_pdf_a3_rcp_e_comandos(dados, cfg_global, opcoes_rcp_pdf=opt)
        if not pdf_anexo:
            return pdf_base, 0
        merged, ok_m = mesclar_pdfs_bytes(pdf_base, pdf_anexo)
        if ok_m:
            n_pg_anexo = 0
            try:
                from pypdf import PdfReader as _PR
                n_pg_anexo = len(_PR(io.BytesIO(pdf_anexo)).pages)
            except Exception:
                try:
                    from PyPDF2 import PdfReader as _PR2
                    n_pg_anexo = len(_PR2(io.BytesIO(pdf_anexo)).pages)
                except Exception:
                    n_pg_anexo = 1
            return merged, n_pg_anexo
    except Exception:
        pass
    return pdf_base, 0




def listar_pranchas_extras_previa(
    dados: dict,
    cfg_global: dict,
    opcoes_rcp_pdf: dict | None = None,
) -> list[dict]:
    """
    Lista todas as pranchas extras atualmente selecionadas na Matriz/Painel
    (operação 100% em memória, sem gerar nenhum PDF) para alimentar a Pré-visualização Rápida.
    """
    opt = opcoes_rcp_pdf if isinstance(opcoes_rcp_pdf, dict) else (cfg_global.get("estado_ui", {}).get("caderno_rcp") or {})
    filtros = obter_filtros_ambientes_por_disciplina(dados, cfg_global, opt)
    itens: list[dict] = []

    if opt.get("incluir_planta_rcp", True):
        itens.append({"id": "rcp", "tipo": "rcp", "label": "EL-RCP-01 — Planta Geral RCP (Teto & Comandos)", "filtro": None, "arq": "EL_RCP_01_Planta_Geral.pdf"})
    if opt.get("incluir_quadro_comandos", True):
        itens.append({"id": "quadro", "tipo": "quadro", "label": "EL-RCP-02 — Quadro de Comandos & Teclas", "filtro": None, "arq": "EL_RCP_02_Quadro_Comandos.pdf"})

    # Gesso Complexo
    gessos_at = [g for g in (dados.get("gesso_complexo") or []) if isinstance(g, dict) and g.get("ativo", True)]
    if opt.get("incluir_gesso_detalhe", False) and gessos_at:
        ambs_g_f = filtros.get("gesso")
        ambs_g_reais = list(dict.fromkeys(str(g.get("ambiente") or "Geral").strip() for g in gessos_at))
        if isinstance(ambs_g_f, list):
            ambs_g_reais = [a for a in ambs_g_reais if a in set(ambs_g_f)]
        for i_g, nm_g in enumerate(ambs_g_reais, start=1):
            itens.append({"id": f"ges_{i_g}", "tipo": "gesso", "label": f"ARQ-GES-{i_g:02d} — Gesso: {nm_g}", "filtro": [nm_g], "arq": f"ARQ_GES_{i_g:02d}_{nm_g.replace(' ', '_')}.pdf"})

    # Hidráulica 1:25 por ambiente
    if opt.get("incluir_hidro_detalhe_amb", False):
        ambs_h = filtros.get("hidraulica")
        lista_h = list(ambs_h) if isinstance(ambs_h, list) else [str(a["nome"]).strip() for a in (dados.get("ambientes") or []) if isinstance(a, dict) and a.get("nome")]
        for i_h, nm_h in enumerate(lista_h, start=1):
            itens.append({"id": f"hid_{i_h}", "tipo": "hidro", "label": f"HID-DET-{i_h:02d} — Hidráulica 1:25: {nm_h}", "filtro": [nm_h], "arq": f"HID_DET_{i_h:02d}_{nm_h.replace(' ', '_')}.pdf"})

    # Elétrica 1:25 por ambiente
    if opt.get("incluir_eletrica_detalhe_amb", False):
        ambs_e = filtros.get("eletrica")
        lista_e = list(ambs_e) if isinstance(ambs_e, list) else [str(a["nome"]).strip() for a in (dados.get("ambientes") or []) if isinstance(a, dict) and a.get("nome")]
        for i_e, nm_e in enumerate(lista_e, start=1):
            itens.append({"id": f"ele_{i_e}", "tipo": "eletrica", "label": f"ELE-DET-{i_e:02d} — Elétrica 1:25: {nm_e}", "filtro": [nm_e], "arq": f"ELE_DET_{i_e:02d}_{nm_e.replace(' ', '_')}.pdf"})

    # Iluminação 1:25 por ambiente
    if opt.get("incluir_iluminacao_detalhe_amb", False):
        ambs_i = filtros.get("iluminacao")
        lista_i = list(ambs_i) if isinstance(ambs_i, list) else [str(a["nome"]).strip() for a in (dados.get("ambientes") or []) if isinstance(a, dict) and a.get("nome")]
        for i_i, nm_i in enumerate(lista_i, start=1):
            itens.append({"id": f"ilu_{i_i}", "tipo": "iluminacao", "label": f"ILU-DET-{i_i:02d} — Iluminação 1:25: {nm_i}", "filtro": [nm_i], "arq": f"ILU_DET_{i_i:02d}_{nm_i.replace(' ', '_')}.pdf"})

    # Escadas & Rampas
    if opt.get("incluir_escadas_rampas_detalhe", False):
        for idx_e, er in enumerate(dados.get("escadas") or [], start=1):
            if isinstance(er, dict) and er.get("ativo", True):
                eid = str(er.get("id") or f"ESC{idx_e:02d}")
                itens.append({"id": f"er_{eid}", "tipo": "escada_rampa", "label": f"ARQ-ESC — {eid} ({er.get('nome', eid)})", "filtro": eid, "arq": f"ARQ_ESC_{eid}.pdf"})
        for idx_r, rr in enumerate(dados.get("rampas") or [], start=1):
            if isinstance(rr, dict) and rr.get("ativo", True):
                rid = str(rr.get("id") or f"RMP{idx_r:02d}")
                itens.append({"id": f"er_{rid}", "tipo": "escada_rampa", "label": f"ARQ-RMP — {rid} ({rr.get('nome', rid)})", "filtro": rid, "arq": f"ARQ_RMP_{rid}.pdf"})

    # Estrutura & Terraplanagem (condicionais)
    try:
        from motores import motor_estrutura_fundacao as _mest_pv
        if opt.get("incluir_estrutura_fundacao", True) and _mest_pv.etapa_estrutura_existe(dados, cfg_global):
            itens.append({"id": "est", "tipo": "estrutura", "label": "EST-01/02 — Fundação & Estrutura (Fôrma + Memória)", "filtro": None, "arq": "EST_01_02_Fundacao_Estrutura.pdf"})
    except Exception:
        pass
    try:
        from motores import motor_terraplanagem as _mter_pv
        if opt.get("incluir_terraplanagem", True) and _mter_pv.etapa_terraplanagem_existe(dados, cfg_global):
            itens.append({"id": "ter", "tipo": "terraplanagem", "label": "TER-01 — Terraplanagem (Corte/Aterro + Perfil)", "filtro": None, "arq": "TER_01_Terraplanagem.pdf"})
    except Exception:
        pass

    return itens


def gerar_pdf_a3_prancha_extra_unica(
    dados: dict,
    cfg_global: dict,
    item_previa: dict,
    opcoes_rcp_pdf: dict | None = None,
) -> bytes:
    """Gera SOMENTE a prancha extra escolhida para pré-visualização rápida (1 folha isolada — ultra leve!)."""
    opt = opcoes_rcp_pdf if isinstance(opcoes_rcp_pdf, dict) else (cfg_global.get("estado_ui", {}).get("caderno_rcp") or {})
    tp = str(item_previa.get("tipo") or "")
    flt = item_previa.get("filtro")

    if tp == "rcp":
        return gerar_pdf_a3_rcp_e_comandos(dados, cfg_global, opcoes_rcp_pdf={
            **opt, "incluir_planta_rcp": True, "incluir_quadro_comandos": False, "incluir_gesso_detalhe": False,
            "incluir_hidro_detalhe_amb": False, "incluir_eletrica_detalhe_amb": False, "incluir_iluminacao_detalhe_amb": False,
            "incluir_escadas_rampas_detalhe": False, "incluir_estrutura_fundacao": False, "incluir_terraplanagem": False,
        })
    if tp == "quadro":
        return gerar_pdf_a3_rcp_e_comandos(dados, cfg_global, opcoes_rcp_pdf={
            **opt, "incluir_planta_rcp": False, "incluir_quadro_comandos": True, "incluir_gesso_detalhe": False,
            "incluir_hidro_detalhe_amb": False, "incluir_eletrica_detalhe_amb": False, "incluir_iluminacao_detalhe_amb": False,
            "incluir_escadas_rampas_detalhe": False, "incluir_estrutura_fundacao": False, "incluir_terraplanagem": False,
        })
    if tp == "gesso":
        return gerar_pdf_a3_detalhamento_gesso(dados, cfg_global, ambiente_filtro=flt)
    if tp == "hidro":
        return gerar_pdf_a3_detalhamento_hidraulica(dados, cfg_global, ambientes_filtro=flt, escala_pref=str(opt.get("escala_hidro", "1:25")))
    if tp == "eletrica":
        return gerar_pdf_a3_detalhamento_eletrica_iluminacao(
            dados, cfg_global, ambientes_filtro=flt, incluir_eletrica=True, incluir_iluminacao=False,
            escala_eletrica=str(opt.get("escala_eletrica", "1:25")),
        )
    if tp == "iluminacao":
        return gerar_pdf_a3_detalhamento_eletrica_iluminacao(
            dados, cfg_global, ambientes_filtro=flt, incluir_eletrica=False, incluir_iluminacao=True,
            escala_iluminacao=str(opt.get("escala_iluminacao", "1:25")),
        )
    if tp == "escada_rampa":
        return gerar_pdf_a3_escadas_rampas(dados, cfg_global, filtro_id=str(flt) if flt else None, escala_pref=str(opt.get("escala_escadas", "1:25")))
    if tp == "estrutura":
        return gerar_pdf_a3_estrutura_fundacao(dados, cfg_global, escala_pref=str(opt.get("escala_estrutura", "Auto (Melhor Escala ABNT)")))
    if tp == "terraplanagem":
        return gerar_pdf_a3_terraplanagem(dados, cfg_global, escala_pref=str(opt.get("escala_terraplanagem", "Auto (Melhor Escala ABNT)")))
    return b""


def rasterizar_pagina_pdf_png(pdf_bytes: bytes, page_index: int = 0, scale: float = 1.25) -> tuple[bytes | None, int, str]:
    """
    Rasteriza APENAS 1 página do PDF em PNG (memória mínima) usando `pypdfium2`
    e fecha o documento nativo imediatamente no bloco `finally`.
    Retorna `(png_bytes_ou_None, total_paginas, mensagem_erro)`.
    """
    if not pdf_bytes:
        return None, 0, "PDF vazio"
    pdf_doc = None
    try:
        import pypdfium2 as pdfium
        pdf_doc = pdfium.PdfDocument(pdf_bytes)
        n_pg = len(pdf_doc)
        if n_pg <= 0:
            return None, 0, "PDF sem páginas"
        idx_ok = max(0, min(n_pg - 1, int(page_index)))
        pil_img = pdf_doc[idx_ok].render(scale=max(0.7, min(1.8, float(scale)))).to_pil()
        out_img = io.BytesIO()
        pil_img.save(out_img, format="PNG", optimize=True)
        return out_img.getvalue(), n_pg, ""
    except ImportError:
        n_pg_fb = 0
        try:
            from pypdf import PdfReader as _PR
            n_pg_fb = len(_PR(io.BytesIO(pdf_bytes)).pages)
        except Exception:
            pass
        return None, n_pg_fb, "pypdfium2 não instalado no servidor (o download do PDF funciona normalmente)."
    except Exception as exc:
        return None, 0, f"Erro ao renderizar prévia: {exc}"
    finally:
        if pdf_doc is not None:
            try:
                pdf_doc.close()
            except Exception:
                pass



def _renderizar_painel_rcp_caderno(st_mod, dados: dict, cfg_global: dict) -> dict:
    """
    Painel 100% leve e instantâneo de Ajuste Prévio do Caderno Executivo A3:
      - ZERO geração automática de PDF ao marcar/desmarcar checkboxes ou editar a matriz!
      - Geração dos PDFs avulsos somente sob demanda ao clicar no botão de geração.
    """
    import pandas as pd

    mrcp.normalizar_campos_rcp_iluminacao(dados)
    opt = cfg_global.setdefault("estado_ui", {}).setdefault("caderno_rcp", {})

    gessos_at = [g for g in (dados.get("gesso_complexo") or []) if isinstance(g, dict) and g.get("ativo", True)]
    n_gesso_p = len(gessos_at)
    n_gesso_ambs = len({str(g.get("ambiente") or "Geral") for g in gessos_at})
    n_hidro_p = sum(1 for x in (dados.get("hidro_pontos") or []) if isinstance(x, dict) and x.get("ativo", True))
    n_ele_p = sum(1 for x in (dados.get("eletrica") or []) if isinstance(x, dict) and x.get("ativa", True))
    n_ilum = sum(1 for x in (dados.get("iluminacao") or []) if isinstance(x, dict) and x.get("ativo", True))
    n_esc_rmp = sum(1 for x in ((dados.get("escadas") or []) + (dados.get("rampas") or [])) if isinstance(x, dict) and x.get("ativo", True))

    opt.setdefault("incluir_planta_rcp", True)
    opt.setdefault("incluir_quadro_comandos", True)
    opt.setdefault("incluir_gesso_detalhe", n_gesso_p > 0)
    opt.setdefault("incluir_hidro_detalhe_amb", n_hidro_p > 0)
    opt.setdefault("incluir_eletrica_detalhe_amb", n_ele_p > 0)
    opt.setdefault("incluir_iluminacao_detalhe_amb", n_ilum > 0)
    opt.setdefault("incluir_escadas_rampas_detalhe", n_esc_rmp > 0)
    opt.setdefault("escala_escadas", "1:25")
    opt.setdefault("escala", "Auto (Melhor Escala ABNT)")
    opt.setdefault("escala_gesso", "Auto (Melhor Escala ABNT)")
    opt.setdefault("escala_hidro", "1:25")
    opt.setdefault("escala_eletrica", "1:25")
    opt.setdefault("escala_iluminacao", "1:25")
    opt.setdefault("auto_rotacionar_planta_geral", True)
    opt.setdefault("mostrar_mobiliario_cinza", True)
    opt.setdefault("mostrar_comandos", True)
    opt.setdefault("ambientes_detalhamento", [])

    matriz, diag_ambs = garantir_matriz_ambientes_caderno(dados, cfg_global, forcar_auto=False)
    ver_mat = int(st_mod.session_state.get("cad_matriz_amb_ver", 0))

    with st_mod.expander(
        f"🎛️ Ajuste Prévio do Caderno Executivo PDF: Projetos & Matriz de Ambientes ({len(diag_ambs)} amb. • {n_hidro_p} hidro • {n_ele_p} elét. • {n_ilum} lum.)",
        expanded=True,
    ):
        st_mod.markdown("**1️⃣ Projetos & Disciplinas Extras Anexadas ao Caderno Executivo A3:**")
        r1a, r1b, r1c, r1d, r1e, r1f = st_mod.columns(6)
        opt["incluir_planta_rcp"] = r1a.checkbox("Planta Geral RCP (EL-RCP-01)", value=bool(opt["incluir_planta_rcp"]), key="cad_rcp_inc_planta")
        opt["incluir_quadro_comandos"] = r1b.checkbox("Quadro Comandos (EL-RCP-02)", value=bool(opt["incluir_quadro_comandos"]), key="cad_rcp_inc_quadro")
        opt["incluir_gesso_detalhe"] = r1c.checkbox(f"Detalhe Gesso ({n_gesso_ambs} amb.)", value=bool(opt["incluir_gesso_detalhe"]), disabled=(n_gesso_p == 0), key="cad_rcp_inc_gesso")
        opt["incluir_hidro_detalhe_amb"] = r1d.checkbox("Hidráulica p/ Amb. (HID-DET 1:25)", value=bool(opt["incluir_hidro_detalhe_amb"]), help="Planta + Vistas das paredes com tubulações, conexões, cotas e faixa de perigo de furo ±10cm", key="cad_rcp_inc_hidro_det")
        opt["incluir_eletrica_detalhe_amb"] = r1e.checkbox("Elétrica p/ Amb. (ELE-DET 1:25)", value=bool(opt["incluir_eletrica_detalhe_amb"]), help="Somente Planta Baixa 1:25 com tomadas, interruptores, quadros, alturas e cotas em pena forte", key="cad_rcp_inc_ele_det")
        opt["incluir_iluminacao_detalhe_amb"] = r1f.checkbox("Iluminação p/ Amb. (ILU-DET 1:25)", value=bool(opt["incluir_iluminacao_detalhe_amb"]), help="Somente Planta Refletida 1:25 com gesso, luminárias, interruptores, circuitos e cotas em pena forte", key="cad_rcp_inc_ilu_det")

        if n_esc_rmp > 0:
            opt["incluir_escadas_rampas_detalhe"] = st_mod.checkbox(
                f"🪜♿ Incluir Pranchas Executivas de Escadas & Rampas (ARQ-ESC/RMP — {n_esc_rmp} folha(s) 1:25 c/ Topo + Corte + Elevação)",
                value=bool(opt["incluir_escadas_rampas_detalhe"]),
                key="cad_rcp_inc_esc_rmp",
            )
        try:
            from motores import motor_estrutura_fundacao as _mest_ui
            _tem_est_ui = _mest_ui.etapa_estrutura_existe(dados, cfg_global)
        except Exception:
            _tem_est_ui = False
        try:
            from motores import motor_terraplanagem as _mter_ui
            _tem_ter_ui = _mter_ui.etapa_terraplanagem_existe(dados, cfg_global)
        except Exception:
            _tem_ter_ui = False

        if _tem_est_ui or _tem_ter_ui:
            c_et_a, c_et_b = st_mod.columns(2)
            if _tem_est_ui:
                opt["incluir_estrutura_fundacao"] = c_et_a.checkbox(
                    "🏗️ Incluir Pranchas Fundação & Estrutura (EST-01 Fôrma/Fundações + EST-02 Memória & Checklist)",
                    value=bool(opt.get("incluir_estrutura_fundacao", True)),
                    key="cad_rcp_inc_est",
                )
            if _tem_ter_ui:
                opt["incluir_terraplanagem"] = c_et_b.checkbox(
                    "🚜 Incluir Prancha Terraplanagem (TER-01 Planta Corte/Aterro + Perfil + Balanço de Massas)",
                    value=bool(opt.get("incluir_terraplanagem", True)),
                    key="cad_rcp_inc_ter",
                )

        # ======================================================================
        # 2️⃣ MATRIZ INTERATIVA: QUAIS AMBIENTES ENTRAM EM CADA PROJETO NO PDF
        # ======================================================================
        st_mod.markdown("**2️⃣ Ajuste Prévio — Quais Ambientes Entrarão em Cada Projeto do Caderno PDF:**")
        st_mod.caption(
            "Marque ou desmarque livremente cada ambiente por disciplina (o PDF só será gerado quando você clicar nos botões de geração — sem travamentos!)."
        )

        if diag_ambs:
            qb1, qb2, qb3, qb4 = st_mod.columns(4)
            if qb1.button("✨ Auto-Detectar (Só c/ Elementos)", use_container_width=True, key="btn_cad_mat_auto"):
                garantir_matriz_ambientes_caderno(dados, cfg_global, forcar_auto=True)
                st_mod.session_state["cad_matriz_amb_ver"] = ver_mat + 1
                st_mod.rerun()
            if qb2.button("💧 Hidráulica: Só Áreas Molhadas", use_container_width=True, key="btn_cad_mat_molh"):
                for d in diag_ambs:
                    matriz[d["nome"]]["hidraulica"] = bool(d["tem_hidro"] or d["eh_area_molhada"])
                st_mod.session_state["cad_matriz_amb_ver"] = ver_mat + 1
                st_mod.rerun()
            if qb3.button("☑️ Marcar Todos os Ambientes", use_container_width=True, key="btn_cad_mat_all"):
                for d in diag_ambs:
                    for k_c in ("vistas", "hidraulica", "eletrica", "iluminacao", "gesso"):
                        matriz[d["nome"]][k_c] = True
                st_mod.session_state["cad_matriz_amb_ver"] = ver_mat + 1
                st_mod.rerun()
            if qb4.button("⬜ Desmarcar Todos", use_container_width=True, key="btn_cad_mat_none"):
                for d in diag_ambs:
                    for k_c in ("vistas", "hidraulica", "eletrica", "iluminacao", "gesso"):
                        matriz[d["nome"]][k_c] = False
                st_mod.session_state["cad_matriz_amb_ver"] = ver_mat + 1
                st_mod.rerun()

            df_mat = pd.DataFrame([
                {
                    "Ambiente": d["nome"],
                    "Área (m²)": d["area_m2"],
                    "Elementos no Ambiente": d["resumo_itens"],
                    "vistas": bool(matriz[d["nome"]].get("vistas", True)),
                    "hidraulica": bool(matriz[d["nome"]].get("hidraulica", False)),
                    "eletrica": bool(matriz[d["nome"]].get("eletrica", False)),
                    "iluminacao": bool(matriz[d["nome"]].get("iluminacao", False)),
                    "gesso": bool(matriz[d["nome"]].get("gesso", False)),
                }
                for d in diag_ambs
            ])
            ed_mat = st_mod.data_editor(
                df_mat,
                use_container_width=True,
                hide_index=True,
                key=f"ed_cad_matriz_amb_v{ver_mat}",
                column_config={
                    "Ambiente": st_mod.column_config.TextColumn("Ambiente", disabled=True),
                    "Área (m²)": st_mod.column_config.NumberColumn("Área (m²)", disabled=True, format="%.1f"),
                    "Elementos no Ambiente": st_mod.column_config.TextColumn("Detectado no Projeto", disabled=True),
                    "vistas": st_mod.column_config.CheckboxColumn("📐 Vistas (VIS)"),
                    "hidraulica": st_mod.column_config.CheckboxColumn("💧 Hidráulica (1:25)"),
                    "eletrica": st_mod.column_config.CheckboxColumn("⚡ Elétrica (1:25)"),
                    "iluminacao": st_mod.column_config.CheckboxColumn("💡 Iluminação (1:25)"),
                    "gesso": st_mod.column_config.CheckboxColumn("⬜ Gesso (ARQ-GES)"),
                },
            )
            if ed_mat is not None and not ed_mat.empty:
                for _, row_m in ed_mat.iterrows():
                    nm_r = str(row_m.get("Ambiente") or "").strip()
                    if not nm_r:
                        continue
                    matriz[nm_r] = {
                        "vistas": bool(row_m["vistas"]) if pd.notna(row_m.get("vistas")) else False,
                        "hidraulica": bool(row_m["hidraulica"]) if pd.notna(row_m.get("hidraulica")) else False,
                        "eletrica": bool(row_m["eletrica"]) if pd.notna(row_m.get("eletrica")) else False,
                        "iluminacao": bool(row_m["iluminacao"]) if pd.notna(row_m.get("iluminacao")) else False,
                        "gesso": bool(row_m["gesso"]) if pd.notna(row_m.get("gesso")) else False,
                    }
                opt["matriz_ambientes"] = matriz

        filtros_cur = obter_filtros_ambientes_por_disciplina(dados, cfg_global, opt)
        n_v_sel = len(filtros_cur["vistas"] or [])
        n_h_sel = len(filtros_cur["hidraulica"] or [])
        n_e_sel = len(filtros_cur["eletrica"] or [])
        n_i_sel = len(filtros_cur["iluminacao"] or [])
        n_g_sel = len(filtros_cur["gesso"] or [])
        st_mod.caption(
            f"📊 **Escopo ativo p/ o PDF:** "
            f"Vistas `VIS`: **{n_v_sel}** amb. • "
            f"Hidráulica `HID-DET`: **{n_h_sel}** amb. • "
            f"Elétrica `ELE-DET`: **{n_e_sel}** amb. • "
            f"Iluminação `ILU-DET`: **{n_i_sel}** amb. • "
            f"Gesso `ARQ-GES`: **{n_g_sel}** amb."
        )

        # ======================================================================
        # 3️⃣ ESCALAS ABNT POR DISCIPLINA & GERAÇÃO SOB DEMANDA (ZERO TRAVAMENTO!)
        # ======================================================================
        st_mod.markdown("**3️⃣ Escalas ABNT por Tipo de Projeto & Geração Avulsa (Sob Demanda):**")
        s1, s2, s3, s4, s5 = st_mod.columns(5)
        idx_e0 = ESCALAS_PADRAO_RCP.index(opt["escala"]) if opt["escala"] in ESCALAS_PADRAO_RCP else 0
        opt["escala"] = s1.selectbox("Escala Planta Geral RCP:", ESCALAS_PADRAO_RCP, index=idx_e0, key="cad_rcp_escala")
        idx_eg = ESCALAS_DETALHE_AMB.index(opt["escala_gesso"]) if opt["escala_gesso"] in ESCALAS_DETALHE_AMB else 3
        opt["escala_gesso"] = s2.selectbox("Escala Detalhe Gesso:", ESCALAS_DETALHE_AMB, index=idx_eg, key="cad_esc_gesso")
        idx_eh = ESCALAS_DETALHE_AMB.index(opt["escala_hidro"]) if opt["escala_hidro"] in ESCALAS_DETALHE_AMB else 0
        opt["escala_hidro"] = s3.selectbox("Escala Det. Hidráulica:", ESCALAS_DETALHE_AMB, index=idx_eh, key="cad_esc_hidro")
        idx_ee = ESCALAS_DETALHE_AMB.index(opt["escala_eletrica"]) if opt["escala_eletrica"] in ESCALAS_DETALHE_AMB else 0
        opt["escala_eletrica"] = s4.selectbox("Escala Det. Elétrica:", ESCALAS_DETALHE_AMB, index=idx_ee, key="cad_esc_eletrica")
        idx_ei = ESCALAS_DETALHE_AMB.index(opt["escala_iluminacao"]) if opt["escala_iluminacao"] in ESCALAS_DETALHE_AMB else 0
        opt["escala_iluminacao"] = s5.selectbox("Escala Det. Iluminação:", ESCALAS_DETALHE_AMB, index=idx_ei, key="cad_esc_iluminacao")

        f2, f3, f4 = st_mod.columns(3)
        opt["auto_rotacionar_planta_geral"] = f2.checkbox("Auto-Rot. 90° (s/ sobras)", value=bool(opt["auto_rotacionar_planta_geral"]), key="cad_rcp_rot90")
        opt["mostrar_mobiliario_cinza"] = f3.checkbox("Móveis Cinza", value=bool(opt["mostrar_mobiliario_cinza"]), key="cad_rcp_mob")
        opt["mostrar_comandos"] = f4.checkbox("Linhas de Comandos", value=bool(opt["mostrar_comandos"]), key="cad_rcp_cmd")

        inc_ges_ef = bool(opt.get("incluir_gesso_detalhe") and n_gesso_p > 0 and n_g_sel > 0)
        inc_hid_ef = bool(opt.get("incluir_hidro_detalhe_amb") and n_h_sel > 0)
        inc_ele_ef = bool(opt.get("incluir_eletrica_detalhe_amb") and n_e_sel > 0)
        inc_ilu_ef = bool(opt.get("incluir_iluminacao_detalhe_amb") and n_i_sel > 0)
        tem_ex_at, n_est_ex = tem_pranchas_extras_selecionadas(dados, cfg_global, opt)

        if tem_ex_at:
            sig_atual = _assinatura_opcoes_caderno_rcp(opt)
            b1, b2, b3, b4 = st_mod.columns([1.3, 0.9, 0.9, 0.9])
            if b1.button(f"⚙️ Gerar Pacote Extra A3 (~{n_est_ex} fls)", type="primary", use_container_width=True, key="btn_gen_rcp_pacote_a3"):
                with st_mod.spinner("Gerando pacote A3 selecionado..."):
                    pdf_b = gerar_pdf_a3_rcp_e_comandos(dados, cfg_global, opcoes_rcp_pdf=opt)
                st_mod.session_state["caderno_rcp_avulso_cache"] = {
                    "bytes": pdf_b, "nome": "PRANCHAS_A3_DETALHAMENTOS_SELECIONADOS.pdf",
                    "titulo": "Pacote Selecionado (A3 PDF)", "sig": sig_atual,
                }
            if inc_ges_ef and b2.button(f"⚙️ Só Gesso ({n_g_sel})", use_container_width=True, key="btn_gen_so_gesso_a3"):
                with st_mod.spinner("Gerando pranchas de Gesso..."):
                    pdf_b = gerar_pdf_a3_detalhamento_gesso(dados, cfg_global, ambiente_filtro=filtros_cur["gesso"])
                st_mod.session_state["caderno_rcp_avulso_cache"] = {
                    "bytes": pdf_b, "nome": "PRANCHAS_A3_DETALHAMENTO_GESSO.pdf",
                    "titulo": f"Detalhamento Gesso ({n_g_sel} amb.)", "sig": sig_atual,
                }
            if inc_hid_ef and b3.button(f"⚙️ Só Hidráulica ({n_h_sel})", use_container_width=True, key="btn_gen_so_hidro_125"):
                with st_mod.spinner("Gerando pranchas de Hidráulica 1:25..."):
                    pdf_b = gerar_pdf_a3_detalhamento_hidraulica(dados, cfg_global, ambientes_filtro=filtros_cur["hidraulica"], escala_pref=opt["escala_hidro"])
                st_mod.session_state["caderno_rcp_avulso_cache"] = {
                    "bytes": pdf_b, "nome": "PRANCHAS_A3_HIDRAULICA_1_25.pdf",
                    "titulo": f"Hidráulica 1:25 ({n_h_sel} amb.)", "sig": sig_atual,
                }
            if (inc_ele_ef or inc_ilu_ef) and b4.button(f"⚙️ Só Elét.+Ilum. ({n_e_sel}/{n_i_sel})", use_container_width=True, key="btn_gen_so_ele_ilu_125"):
                with st_mod.spinner("Gerando pranchas de Elétrica & Iluminação 1:25..."):
                    opt_ei = {
                        **opt,
                        "incluir_planta_rcp": False, "incluir_quadro_comandos": False, "incluir_gesso_detalhe": False,
                        "incluir_hidro_detalhe_amb": False, "incluir_escadas_rampas_detalhe": False,
                        "incluir_estrutura_fundacao": False, "incluir_terraplanagem": False,
                        "incluir_eletrica_detalhe_amb": inc_ele_ef, "incluir_iluminacao_detalhe_amb": inc_ilu_ef,
                    }
                    pdf_b = gerar_pdf_a3_rcp_e_comandos(dados, cfg_global, opcoes_rcp_pdf=opt_ei)
                st_mod.session_state["caderno_rcp_avulso_cache"] = {
                    "bytes": pdf_b, "nome": "PRANCHAS_A3_ELETRICA_E_ILUMINACAO_1_25.pdf",
                    "titulo": f"Elétrica & Iluminação 1:25 ({n_e_sel}/{n_i_sel})", "sig": sig_atual,
                }

            # Pré-visualização rápida de 1 prancha isolada (gera somente 1 folha sob demanda!)
            itens_prev = listar_pranchas_extras_previa(dados, cfg_global, opt)
            if itens_prev:
                st_mod.markdown("**👁️ Pré-visualização Rápida (1 Prancha Isolada — Antes de Baixar o Pacote):**")
                pv1, pv2, pv3 = st_mod.columns([2.2, 1.0, 0.55])
                lbls_pv = [it["label"] for it in itens_prev]
                idx_pv_sel = pv1.selectbox(
                    "Escolha a prancha extra p/ conferir:",
                    range(len(itens_prev)),
                    format_func=lambda k: lbls_pv[k],
                    label_visibility="collapsed",
                    key="sel_previa_prancha_extra_a3",
                )
                if pv2.button("👁️ Pré-visualizar Prancha", use_container_width=True, key="btn_prev_1_prancha_extra"):
                    it_sel = itens_prev[idx_pv_sel]
                    with st_mod.spinner(f"Renderizando prévia rápida: {it_sel['label']}..."):
                        b_one = gerar_pdf_a3_prancha_extra_unica(dados, cfg_global, it_sel, opt)
                    st_mod.session_state["caderno_rcp_previa_unica"] = {
                        "bytes": b_one, "label": it_sel["label"], "arq": it_sel["arq"], "sig": sig_atual,
                    }
                if st_mod.session_state.get("caderno_rcp_previa_unica") and pv3.button("✖ Fechar", use_container_width=True, key="btn_close_prev_1_extra"):
                    st_mod.session_state["caderno_rcp_previa_unica"] = None
                    st_mod.rerun()

                prev_u = st_mod.session_state.get("caderno_rcp_previa_unica")
                if isinstance(prev_u, dict) and prev_u.get("bytes"):
                    pg_u = 0
                    png_u, n_pg_u, err_u = rasterizar_pagina_pdf_png(prev_u["bytes"], page_index=0, scale=1.25)
                    if n_pg_u > 1:
                        pg_u = st_mod.slider("Folha da prévia:", 1, n_pg_u, 1, key="sld_prev_unica_extra") - 1
                        if pg_u > 0:
                            png_u, n_pg_u, err_u = rasterizar_pagina_pdf_png(prev_u["bytes"], page_index=pg_u, scale=1.25)
                    if png_u:
                        st_mod.image(
                            png_u,
                            caption=f"👁️ Prévia A3 — {prev_u['label']} (Folha {pg_u + 1}/{n_pg_u} • {len(prev_u['bytes']) / 1024:.1f} KB)",
                            use_container_width=True,
                        )
                    elif err_u:
                        st_mod.caption(f"ℹ️ {err_u}")
                    st_mod.download_button(
                        f"⬇️ Baixar Só Esta Prancha ({prev_u['arq']})",
                        data=prev_u["bytes"],
                        file_name=prev_u["arq"],
                        mime="application/pdf",
                        use_container_width=True,
                        key="dl_prev_unica_extra_pdf",
                    )

            cache_av = st_mod.session_state.get("caderno_rcp_avulso_cache")
            if isinstance(cache_av, dict) and cache_av.get("bytes"):
                aviso_desat = " ⚠️ *(opções alteradas — clique em Gerar novamente p/ atualizar)*" if cache_av.get("sig") != sig_atual else ""
                cd_a, cd_b = st_mod.columns([2.2, 1.0])
                cd_a.download_button(
                    f"⬇️ Baixar {cache_av['titulo']} ({len(cache_av['bytes']) / 1024:.1f} KB)",
                    data=cache_av["bytes"],
                    file_name=cache_av["nome"],
                    mime="application/pdf",
                    type="primary",
                    use_container_width=True,
                    key="dl_caderno_rcp_avulso_ready",
                )
                ver_pac = cd_b.toggle("👁️ Folhear Pacote", value=False, key="tog_prev_pacote_extra")
                if aviso_desat:
                    st_mod.caption(aviso_desat)
                if ver_pac:
                    png_p0, n_pg_p, err_p = rasterizar_pagina_pdf_png(cache_av["bytes"], page_index=0, scale=1.2)
                    if n_pg_p >= 1:
                        pg_sel_p = st_mod.slider("Folha do pacote gerado:", 1, n_pg_p, 1, key="sld_prev_pacote_extra") - 1 if n_pg_p > 1 else 0
                        png_p = png_p0 if pg_sel_p == 0 else rasterizar_pagina_pdf_png(cache_av["bytes"], page_index=pg_sel_p, scale=1.2)[0]
                        if png_p:
                            st_mod.image(
                                png_p,
                                caption=f"👁️ {cache_av['titulo']} — Folha {pg_sel_p + 1}/{n_pg_p}",
                                use_container_width=True,
                            )
                        elif err_p:
                            st_mod.caption(f"ℹ️ {err_p}")
                    elif err_p:
                        st_mod.caption(f"ℹ️ {err_p}")
        else:
            st_mod.info("Marque ao menos uma prancha e um ambiente acima para anexar pranchas extras ao Caderno Executivo PDF (A3).")

    return opt


def renderizar_aba_caderno_com_rcp(
    st_mod,
    ui_caderno_mod,
    dados: dict,
    cfg_global: dict,
    telhado_info: dict,
    cortes_personalizados: list,
    limpar_cache_fn=None,
) -> Any:
    """
    Renderiza o painel leve de Ajuste Prévio (Projetos × Ambientes) e delega diretamente
    para `aba_caderno_executivo.renderizar_aba_caderno_executivo`, que anexa as pranchas
    extras selecionadas SOMENTE no clique de geração — sem monkey-patching global!
    """
    _renderizar_painel_rcp_caderno(st_mod, dados, cfg_global)
    return ui_caderno_mod.renderizar_aba_caderno_executivo(
        dados, cfg_global, telhado_info, cortes_personalizados, limpar_cache_fn
    )
