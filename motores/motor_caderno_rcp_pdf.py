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


ESCALAS_PADRAO_RCP = ["Auto (Melhor Ajuste)", "1:25", "1:50", "1:75", "1:100", "1:125", "1:150", "1:200"]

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
    """Retorna o denominador da escala (ex.: 50 para 1:50) garantindo encaixe com folga."""
    if escala_pref and ":" in str(escala_pref):
        try:
            den = int(str(escala_pref).split(":")[1].strip())
            if den >= 10:
                return den
        except Exception:
            pass

    larg_mm = max(1000.0, float(larg_m) * 1000.0)
    alt_mm = max(1000.0, float(alt_m) * 1000.0)
    den_min = max(larg_mm / max(20.0, area_w_mm * 0.90), alt_mm / max(20.0, area_h_mm * 0.90))
    for cand in (20, 25, 50, 75, 100, 125, 150, 200, 250, 300, 500):
        if cand >= den_min:
            return cand
    return max(50, int(math.ceil(den_min / 50.0) * 50))


def _desenhar_moldura_e_carimbo_a3(
    c,
    cfg_global: dict,
    titulo_prancha: str,
    codigo_prancha: str,
    escala_txt: str,
    subtitulo: str = "",
) -> tuple[float, float, float, float, float, float]:
    """
    Desenha moldura ABNT A3 Paisagem (420x297mm) e carimbo técnico White-Label no canto inferior direito.
    Retorna `(x_util_0, y_util_0, x_util_1, y_util_1, x_carimbo_0, y_carimbo_top)` em pontos ReportLab.
    """
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A3, landscape
    from reportlab.lib.units import mm
    from reportlab.lib.utils import ImageReader

    W, H = landscape(A3)  # 420mm x 297mm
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
    area_w_mm = 268.0
    area_h_mm = 250.0
    den = _escolher_escala_abnt(larg_m, alt_m, area_w_mm, area_h_mm, escala_pref)
    escala_txt = f"1:{den}"

    x0, y0, x1, y1, cx0, cy_top = _desenhar_moldura_e_carimbo_a3(
        c, cfg_global,
        titulo_prancha="PLANTA BAIXA REFLETIDA DE TETO (RCP)",
        codigo_prancha=codigo_prancha,
        escala_txt=escala_txt,
        subtitulo="Forro, Luminárias & Comandos",
    )

    # Área do desenho (esquerda) e faixa lateral da Legenda (direita acima do carimbo)
    draw_x0 = x0 + 5 * mm
    draw_y0 = y0 + 16 * mm
    draw_x1 = cx0 - 5 * mm
    draw_y1 = y1 - 10 * mm

    pt_por_m = (1000.0 / float(den)) * mm
    des_w_pt = larg_m * pt_por_m
    des_h_pt = alt_m * pt_por_m
    off_x = draw_x0 + 0.5 * ((draw_x1 - draw_x0) - des_w_pt) - xmin * pt_por_m
    off_y = draw_y0 + 0.5 * ((draw_y1 - draw_y0) - des_h_pt) - ymin * pt_por_m

    def tx(xm):
        return off_x + float(xm) * pt_por_m

    def ty(ym):
        return off_y + float(ym) * pt_por_m

    # Cabeçalho discreto da vista
    c.saveState()
    c.setFillColor(colors.HexColor("#0f172a"))
    c.setFont("Helvetica-Bold", 10.5)
    c.drawString(draw_x0, y1 - 6.5 * mm, f"PLANTA BAIXA REFLETIDA DE TETO (RCP) — ILUMINAÇÃO, GESSO & INTERRUPTORES   [ESC. {escala_txt}]")
    c.restoreState()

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

    # 2. Destaque do Forro de Gesso & Sancas / LEDs Indiretos
    for a in dados.get("ambientes", []):
        pts_a = a.get("poligono") or []
        if a.get("tem_gesso", True) and len(pts_a) >= 4:
            c.setStrokeColor(colors.HexColor("#0284c7"))
            c.setFillColor(colors.Color(0.88, 0.96, 1.0, alpha=0.28))
            c.setLineWidth(0.55)
            c.setDash(4.0, 2.2)
            pa_p = c.beginPath()
            pa_p.moveTo(tx(pts_a[0][0]), ty(pts_a[0][1]))
            for pt in pts_a[1:]:
                pa_p.lineTo(tx(pt[0]), ty(pt[1]))
            pa_p.close()
            c.drawPath(pa_p, stroke=1, fill=1)
            c.setDash()

        c.setFillColor(colors.HexColor("#475569"))
        c.setFont("Helvetica-Bold", 6.5)
        c.drawCentredString(tx(a["cx"]), ty(a["cy"]) + 2.0, str(a["nome"])[:24])
        c.setFillColor(colors.HexColor("#0284c7"))
        c.setFont("Helvetica", 5.5)
        f_txt = f"F={float(a.get('altura_gesso', 2.70)):.2f}m" if a.get("tem_gesso", True) else "Sem Forro"
        c.drawCentredString(tx(a["cx"]), ty(a["cy"]) - 4.5, f_txt)

    try:
        from motores import motor_gesso_iluminacao as _mgl_pdf
    except Exception:
        _mgl_pdf = None
    for gs in dados.get("gesso_complexo", []):
        if not gs.get("ativo", True):
            continue
        des_pdf = False
        if _mgl_pdf is not None and hasattr(_mgl_pdf, "obter_geometria_2d_gesso"):
            try:
                g2p = _mgl_pdf.obter_geometria_2d_gesso(gs, dados)
                c.setStrokeColor(colors.HexColor("#0284c7"))
                c.setLineWidth(1.0)
                for ring in g2p.get("poligonos_gesso") or []:
                    if len(ring) >= 3:
                        p_pdf = c.beginPath()
                        p_pdf.moveTo(tx(ring[0][0]), ty(ring[0][1]))
                        for pt in ring[1:]:
                            p_pdf.lineTo(tx(pt[0]), ty(pt[1]))
                        p_pdf.close()
                        c.drawPath(p_pdf, stroke=1, fill=0)
                        des_pdf = True
                if gs.get("tem_led_indireto", False):
                    c.setStrokeColor(colors.HexColor("#d97706"))
                    c.setLineWidth(0.9)
                    c.setDash(3.0, 1.8)
                    for p1, p2 in g2p.get("led_segmentos") or []:
                        c.line(tx(p1[0]), ty(p1[1]), tx(p2[0]), ty(p2[1]))
                    c.setDash()
            except Exception:
                des_pdf = False
        if not des_pdf:
            gx = tx(float(gs.get("cx", 0)) - float(gs.get("largura", 2.0)) * 0.5)
            gy = ty(float(gs.get("cy", 0)) - float(gs.get("comprimento", gs.get("profundidade", 2.0))) * 0.5)
            gw = float(gs.get("largura", 2.0)) * pt_por_m
            gh = float(gs.get("comprimento", gs.get("profundidade", 2.0))) * pt_por_m
            c.setStrokeColor(colors.HexColor("#0284c7"))
            c.setLineWidth(1.0)
            c.rect(gx, gy, gw, gh, fill=0, stroke=1)
            if gs.get("tem_led_indireto", False):
                c.setStrokeColor(colors.HexColor("#d97706"))
                c.setLineWidth(0.9)
                c.setDash(3.0, 1.8)
                c.rect(gx + 1.8, gy + 1.8, max(2.0, gw - 3.6), max(2.0, gh - 3.6), fill=0, stroke=1)
                c.setDash()

    # 3. Traçados de Comando (Curvas Bézier Tracejadas: Simples / Série / 3-Way / 4-Way)
    int_map = {it["id"]: it for it in interruptores}
    ilum_ativas = [il for il in dados.get("iluminacao", []) if il.get("ativo", True)]
    ilum_map = {il["id"]: il for il in ilum_ativas}

    if mostrar_cmd:
        for il in ilum_ativas:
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

    # 4. Pontos de Iluminação em Destaque Vetorial (respeitando perfis LED em L, U, Retangular ou inclinados!)
    for il in ilum_ativas:
        x_p, y_p = tx(il["cx"]), ty(il["cy"])
        sub = il.get("subtipo") or mrcp.classificar_subtipo_luminaria(il.get("modelo", ""), bool(il.get("linear", False)))
        if sub == "linear" and il.get("pontos_path") and len(il["pontos_path"]) >= 2:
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
        tecla_s = f" [{il['tecla_comando']}]" if str(il.get("tecla_comando") or "").strip() else ""
        c.setFillColor(colors.HexColor("#0f172a"))
        c.setFont("Helvetica-Bold", 5.6)
        c.drawString(x_p + 5.5, y_p + 1.2, f"{il['id']}{tecla_s}")

    # 5. Todos os Interruptores da Planta (Destaque Vermelho Técnico)
    for it in interruptores:
        ix, iy = tx(it["x"]), ty(it["y"])
        c.saveState()
        c.setFillColor(colors.HexColor("#fee2e2"))
        c.setStrokeColor(colors.HexColor("#dc2626"))
        c.setLineWidth(1.0)
        c.circle(ix, iy, 3.8, fill=1, stroke=1)
        c.line(ix - 1.8, iy + 1.8, ix + 5.2, iy + 5.2)
        c.setFillColor(colors.HexColor("#b91c1c"))
        c.setFont("Helvetica-Bold", 5.6)
        c.drawString(ix + 5.2, iy + 3.0, f"{it['id']} ({it['n_teclas']}T)")
        c.restoreState()

    c.restoreState()  # fim do clip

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

    # Símbolo de Norte
    nx_c = draw_x1 - 10 * mm
    ny_c = by_s + 3.5 * mm
    c.setStrokeColor(colors.HexColor("#0f172a"))
    c.setLineWidth(0.75)
    c.circle(nx_c, ny_c, 4.5 * mm, fill=0, stroke=1)
    p_n = c.beginPath()
    p_n.moveTo(nx_c, ny_c + 4.3 * mm)
    p_n.lineTo(nx_c - 2.2 * mm, ny_c - 2.8 * mm)
    p_n.lineTo(nx_c, ny_c - 1.2 * mm)
    p_n.lineTo(nx_c + 2.2 * mm, ny_c - 2.8 * mm)
    p_n.close()
    c.setFillColor(colors.HexColor("#0f172a"))
    c.drawPath(p_n, fill=1, stroke=0)
    c.setFont("Helvetica-Bold", 6.5)
    c.drawCentredString(nx_c, ny_c + 5.2 * mm, "N")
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
        ("ventilador_teto", "Ventilador de Teto c/ Luminária LED"),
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

    # Linha Forro de Gesso
    c.setStrokeColor(colors.HexColor("#0284c7"))
    c.setLineWidth(0.9)
    c.setDash(4.0, 2.0)
    c.line(lx0 + 4.5 * mm, y_cur, lx0 + 13.5 * mm, y_cur)
    c.setDash()
    c.setFillColor(colors.HexColor("#0f172a"))
    c.drawString(lx0 + 17 * mm, y_cur - 2.0, "Limite de Forro de Gesso / Sanca (cota F)")
    y_cur -= 7.0 * mm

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

    st_hdr = ParagraphStyle("rcp_th", fontName="Helvetica-Bold", fontSize=6.8, leading=8.2, textColor=colors.white)
    st_cell = ParagraphStyle("rcp_td", fontName="Helvetica", fontSize=6.4, leading=7.8, textColor=colors.HexColor("#0f172a"))
    st_bold = ParagraphStyle("rcp_tdb", fontName="Helvetica-Bold", fontSize=6.5, leading=7.8, textColor=colors.HexColor("#0f172a"))

    def _p(txt, style=st_cell):
        s = str(txt or "-").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        return Paragraph(s, style)

    # Quebra em blocos de até 24 linhas por página A3 para manter leitura limpa acima do carimbo
    linhas_por_pag = 22
    blocos_cmd = [tab_lig[i:i + linhas_por_pag] for i in range(0, max(1, len(tab_lig)), linhas_por_pag)] if tab_lig else [[]]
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
            subtitulo="Simples / Série / Three-Way / Four-Way",
        )
        folhas_desenhadas += 1

        marg_x = x0 + 6 * mm
        larg_util = (x1 - x0) - 12 * mm
        y_cursor = y1 - 8 * mm

        # Título da Seção 1
        c.setFillColor(colors.HexColor("#0f172a"))
        c.setFont("Helvetica-Bold", 10.5)
        suf_pag = f" (Parte {idx_b + 1}/{len(blocos_cmd)})" if len(blocos_cmd) > 1 else ""
        c.drawString(marg_x, y_cursor, f"1. QUADRO DE COMANDOS E LIGAÇÕES DE ILUMINAÇÃO — NBR 5410{suf_pag}")
        y_cursor -= 5 * mm

        # Tabela de Comandos
        col_w = [
            larg_util * 0.08,  # Tecla
            larg_util * 0.17,  # Tipo
            larg_util * 0.10,  # Quadro/Circ
            larg_util * 0.12,  # Interruptores
            larg_util * 0.17,  # Luminárias
            larg_util * 0.07,  # Potência
            larg_util * 0.19,  # Fiação
            larg_util * 0.10,  # Conferência
        ]
        rows_tbl = [[
            _p("Tecla", st_hdr),
            _p("Tipo de Ligação", st_hdr),
            _p("Quadro / Circ.", st_hdr),
            _p("Interruptores", st_hdr),
            _p("Luminárias Comandadas", st_hdr),
            _p("Pot. (W)", st_hdr),
            _p("Fiação NBR 5410", st_hdr),
            _p("Status", st_hdr),
        ]]
        if bloco:
            for r in bloco:
                conf_limpa = str(r.get("Conferência", "")).replace("🟢 ", "OK: ").replace("⚠️ ", "ATENÇÃO: ").replace("🟠 ", "PEND.: ")
                rows_tbl.append([
                    _p(r.get("Tecla / Grupo", "-"), st_bold),
                    _p(r.get("Tipo de Ligação", "-")),
                    _p(r.get("Quadro / Circ.", "-"), st_bold),
                    _p(r.get("Interruptores", "-"), st_bold),
                    _p(r.get("Luminárias", "-")),
                    _p(f"{float(r.get('Pot. Grupo (W)', 0.0)):.1f} W"),
                    _p(r.get("Fiação NBR 5410", "-")),
                    _p(conf_limpa),
                ])
        else:
            rows_tbl.append([_p("-"), _p("Nenhuma luminária/ligação cadastrada."), _p("-"), _p("-"), _p("-"), _p("0 W"), _p("-"), _p("-")])

        tbl = Table(rows_tbl, colWidths=col_w, repeatRows=1)
        tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), cor_pri),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cbd5e1")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        tw, th = tbl.wrapOn(c, larg_util, y_cursor - (cy_top + 10 * mm))
        tbl.drawOn(c, marg_x, y_cursor - th)
        y_cursor = y_cursor - th - 6 * mm

        # Quadro de Notas Técnicas NBR 5410 no rodapé esquerdo (ao lado do carimbo)
        nota_w = (cx0 - marg_x) - 6 * mm
        nota_h = min(54 * mm, max(30 * mm, (cy_top - y0)))
        c.saveState()
        c.setFillColor(colors.HexColor("#f8fafc"))
        c.setStrokeColor(colors.HexColor("#94a3b8"))
        c.setLineWidth(0.6)
        c.rect(marg_x, y0 + 2 * mm, nota_w, nota_h - 2 * mm, fill=1, stroke=1)
        c.setFillColor(cor_pri)
        c.setFont("Helvetica-Bold", 7.2)
        c.drawString(marg_x + 3 * mm, y0 + nota_h - 5.5 * mm, "NOTAS TÉCNICAS EXECUTIVAS — ILUMINAÇÃO & COMANDOS (ABNT NBR 5410)")
        c.setFillColor(colors.HexColor("#1e293b"))
        c.setFont("Helvetica", 6.5)
        notas = [
            "1. Condutores mínimos para circuitos de iluminação: 1,5 mm² em cobre com isolação PVC 750V (70°C), proteção por disjuntor curva B/C (10A ou 16A).",
            "2. Padronização de cores dos condutores: Neutro = Azul Claro | Proteção (PE) = Verde ou Verde/Amarelo | Fase = Preto/Vermelho/Cinza | Retorno = Amarelo/Branco.",
            "3. Ligação Simples: fase chega ao interruptor e 1 retorno segue até a luminária. Ligação em Série/Grupo: o mesmo retorno deriva em paralelo entre todas as luminárias do grupo.",
            "4. Ligação Three-Way (2 interruptores): utilizar 2 interruptores paralelos interligados por 2 retornos paralelos; fase no comum do 1º e retorno à luminária no comum do 2º.",
            "5. Ligação Four-Way (3 ou mais interruptores): intercalar interruptor(es) intermediário(s) entre os 2 paralelos das extremidades com pares de retornos de 1,5 mm².",
            "6. Ventiladores de teto c/ luminária devem possuir caixa octogonal reforçada fixada na laje (não apenas no gesso) e retorno dedicado para motor + retorno separado para LED.",
            "7. Refletores externos/quintal devem ter grau de proteção mínimo IP66, emendas estanque com fita autofusão e alimentação protegida por IDR 30mA.",
        ]
        yn = y0 + nota_h - 10.5 * mm
        for nt in notas:
            if yn > y0 + 4 * mm:
                c.drawString(marg_x + 3 * mm, yn, nt[:158])
                yn -= 5.4 * mm
        c.restoreState()

        # Se houver espaço livre acima das notas na última folha de comandos e poucas luminárias, exibe resumo de especificação
        espaco_disp = y_cursor - (y0 + nota_h + 6 * mm)
        if idx_b == len(blocos_cmd) - 1 and ilums and espaco_disp > 45 * mm:
            c.setFillColor(colors.HexColor("#0f172a"))
            c.setFont("Helvetica-Bold", 8.5)
            c.drawString(marg_x, y_cursor, f"2. RELAÇÃO DE PONTOS DE ILUMINAÇÃO ({len(ilums)} pontos ativos)")
            y_cursor -= 4.5 * mm

            max_lin_esp = max(3, int(espaco_disp / (5.2 * mm)) - 2)
            col_w2 = [larg_util * p for p in (0.06, 0.14, 0.25, 0.09, 0.06, 0.07, 0.07, 0.11, 0.15)]
            rows2 = [[
                _p("ID", st_hdr), _p("Ambiente", st_hdr), _p("Modelo / Luminária", st_hdr),
                _p("Circ.", st_hdr), _p("Tecla", st_hdr), _p("Pot.", st_hdr),
                _p("Fluxo", st_hdr), _p("Temp. Cor", st_hdr), _p("Obs. / Apoio", st_hdr),
            ]]
            for il in ilums[:max_lin_esp]:
                eh_lin = bool(il.get("linear", False))
                fator = float(il.get("comprimento_m", 1.5)) if eh_lin else float(il.get("qtd_no_ponto", 1))
                rows2.append([
                    _p(il["id"], st_bold),
                    _p(il.get("ambiente") or "-"),
                    _p(il.get("modelo") or "-"),
                    _p(f"{il.get('quadro_id','QDG')}/{il.get('circuito','IL01')}"),
                    _p(il.get("tecla_comando") or "-"),
                    _p(f"{float(il.get('potencia_w', 7.0)) * fator:.0f}W"),
                    _p(f"{float(il.get('fluxo_lm', 560.0)) * fator:.0f}lm"),
                    _p(str(il.get("temp_cor") or "").split("(")[0].strip()),
                    _p(il.get("obs") or "-"),
                ])
            if len(ilums) > max_lin_esp:
                rows2.append([_p("..."), _p(f"+{len(ilums) - max_lin_esp} ponto(s) no projeto"), _p("Ver tabela completa na aba RCP"), _p(""), _p(""), _p(""), _p(""), _p(""), _p("")])

            t2 = Table(rows2, colWidths=col_w2, repeatRows=1)
            t2.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#334155")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cbd5e1")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 3),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3),
                ("TOPPADDING", (0, 0), (-1, -1), 2.2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2.2),
            ]))
            tw2, th2 = t2.wrapOn(c, larg_util, espaco_disp)
            t2.drawOn(c, marg_x, y_cursor - th2)

    return folhas_desenhadas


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
    if not inc_planta and not inc_quadro:
        inc_planta = True

    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf, pagesize=landscape(A3))
    c.setTitle("Planta Refletida de Teto (RCP) e Quadro de Comandos")
    c.setAuthor(str(ecfg.normalizar_cfg_escritorio(cfg_global).get("nome_escritorio") or "Gerador BIM"))

    primeira = True
    if inc_planta:
        desenhar_prancha_rcp_no_canvas(c, dados, cfg_global, opcoes_rcp_pdf=opt, codigo_prancha="EL-RCP-01")
        primeira = False

    if inc_quadro:
        if not primeira:
            c.showPage()
        desenhar_prancha_quadro_comandos_no_canvas(c, dados, cfg_global, codigo_base="EL-RCP-02")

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


def _renderizar_painel_rcp_caderno(st_mod, dados: dict, cfg_global: dict) -> dict:
    """Painel de configuração e download avulso das pranchas A3 RCP dentro da aba Caderno Executivo PDF (A3)."""
    mrcp.normalizar_campos_rcp_iluminacao(dados)
    opt = cfg_global.setdefault("estado_ui", {}).setdefault("caderno_rcp", {})
    opt.setdefault("incluir_planta_rcp", True)
    opt.setdefault("incluir_quadro_comandos", True)
    opt.setdefault("escala", "Auto (Melhor Ajuste)")
    opt.setdefault("mostrar_mobiliario_cinza", True)
    opt.setdefault("mostrar_comandos", True)

    n_ilum = sum(1 for x in dados.get("iluminacao", []) if x.get("ativo", True))
    n_int = len(mrcp.obter_interruptores_planta(dados))
    n_grp = len(mrcp.resumir_ligacoes_rcp(dados))

    with st_mod.expander(
        f"🌟 Pranchas A3: Planta Baixa Refletida de Teto (RCP) & Quadro de Comandos ({n_ilum} lum. • {n_int} int. • {n_grp} comandos)",
        expanded=True,
    ):
        c1, c2, c3, c4, c5 = st_mod.columns([1.2, 1.3, 1.0, 0.9, 0.9])
        opt["incluir_planta_rcp"] = c1.checkbox(
            "Incluir Planta RCP (EL-RCP-01)",
            value=bool(opt["incluir_planta_rcp"]),
            key="cad_rcp_inc_planta",
        )
        opt["incluir_quadro_comandos"] = c2.checkbox(
            "Incluir Quadro Comandos (EL-RCP-02)",
            value=bool(opt["incluir_quadro_comandos"]),
            key="cad_rcp_inc_quadro",
        )
        idx_e = ESCALAS_PADRAO_RCP.index(opt["escala"]) if opt["escala"] in ESCALAS_PADRAO_RCP else 0
        opt["escala"] = c3.selectbox("Escala Prancha RCP", ESCALAS_PADRAO_RCP, index=idx_e, key="cad_rcp_escala")
        opt["mostrar_mobiliario_cinza"] = c4.checkbox("Móveis Cinza", value=bool(opt["mostrar_mobiliario_cinza"]), key="cad_rcp_mob")
        opt["mostrar_comandos"] = c5.checkbox("Linhas Comando", value=bool(opt["mostrar_comandos"]), key="cad_rcp_cmd")

        cb1, cb2 = st_mod.columns([1.5, 1.0])
        ativo_algum = bool(opt["incluir_planta_rcp"] or opt["incluir_quadro_comandos"])
        if ativo_algum:
            cb1.success(
                "✅ Integração ativa: ao gerar o **Caderno Executivo PDF (A3)** abaixo, as pranchas **EL-RCP-01 (Planta Refletida de Teto)** "
                "e/ou **EL-RCP-02 (Quadro de Comandos)** serão anexadas automaticamente ao PDF final!"
            )
            pdf_avulso = gerar_pdf_a3_rcp_e_comandos(dados, cfg_global, opcoes_rcp_pdf=opt)
            cb2.download_button(
                "⬇️ Baixar Só Pranchas RCP + Comandos (A3 PDF)",
                data=pdf_avulso,
                file_name="PRANCHAS_A3_RCP_E_COMANDOS.pdf",
                mime="application/pdf",
                use_container_width=True,
                key="dl_caderno_rcp_avulso_a3",
            )
        else:
            cb1.info("Marque uma ou ambas as caixas acima para incluir as pranchas de RCP e Comandos no Caderno Executivo A3.")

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
    Renderiza o painel de integração da RCP + Quadro de Comandos e executa a aba original
    `aba_caderno_executivo.renderizar_aba_caderno_executivo`, injetando automaticamente
    as pranchas A3 da RCP & Comandos em qualquer PDF gerado pelo Caderno Executivo!
    Funciona tanto com `pypdf`/`PyPDF2` (mesclagem de bytes no `download_button`) quanto
    em fallback puro via hook de `reportlab.pdfgen.canvas.Canvas.save`.
    """
    opt = _renderizar_painel_rcp_caderno(st_mod, dados, cfg_global)
    deve_anexar = bool(opt.get("incluir_planta_rcp") or opt.get("incluir_quadro_comandos"))

    if not deve_anexar:
        return ui_caderno_mod.renderizar_aba_caderno_executivo(
            dados, cfg_global, telhado_info, cortes_personalizados, limpar_cache_fn
        )

    # Verifica se pypdf/PyPDF2 está disponível
    tem_pypdf = False
    try:
        import pypdf  # noqa: F401
        tem_pypdf = True
    except Exception:
        try:
            import PyPDF2  # noqa: F401
            tem_pypdf = True
        except Exception:
            tem_pypdf = False

    # Flag de controle p/ evitar dupla inserção
    estado_hook = {"anexado_via_canvas": False, "pdf_rcp_cache": None}

    def _obter_pdf_rcp() -> bytes:
        if estado_hook["pdf_rcp_cache"] is None:
            estado_hook["pdf_rcp_cache"] = gerar_pdf_a3_rcp_e_comandos(dados, cfg_global, opcoes_rcp_pdf=opt)
        return estado_hook["pdf_rcp_cache"]

    # Hook 1 (Fallback sem pypdf): anexa diretamente no ReportLab Canvas A3 antes de salvar
    orig_rl_save = None
    rl_canvas_cls = None
    if not tem_pypdf:
        try:
            from reportlab.pdfgen.canvas import Canvas as _RLCanvas
            rl_canvas_cls = _RLCanvas
            orig_rl_save = _RLCanvas.save

            def _patched_rl_save(self_c, *a, **kw):
                try:
                    pw, ph = getattr(self_c, "_pagesize", (0, 0))
                    # Aplica em canvases A3 paisagem (~1190 x 841 pt) que ainda não foram anexados
                    if pw > 1000 and ph > 700 and not getattr(self_c, "_gv_rcp_appended", False):
                        setattr(self_c, "_gv_rcp_appended", True)
                        if opt.get("incluir_planta_rcp"):
                            self_c.showPage()
                            desenhar_prancha_rcp_no_canvas(self_c, dados, cfg_global, opcoes_rcp_pdf=opt, codigo_prancha="EL-RCP-01")
                        if opt.get("incluir_quadro_comandos"):
                            self_c.showPage()
                            desenhar_prancha_quadro_comandos_no_canvas(self_c, dados, cfg_global, codigo_base="EL-RCP-02")
                        estado_hook["anexado_via_canvas"] = True
                except Exception:
                    pass
                return orig_rl_save(self_c, *a, **kw)

            _RLCanvas.save = _patched_rl_save
        except Exception:
            rl_canvas_cls = None

    # Hook 2 (Principal via pypdf): intercepta `st.download_button` quando emitir PDF do caderno
    orig_dl_btn = st_mod.download_button

    def _patched_download_button(label, data=None, file_name=None, mime=None, *args, **kwargs):
        dados_out = data
        label_out = label
        if tem_pypdf and not estado_hook["anexado_via_canvas"]:
            eh_pdf_mime = (mime == "application/pdf") or (isinstance(file_name, str) and file_name.lower().endswith(".pdf"))
            raw_b = data.getvalue() if hasattr(data, "getvalue") else data
            if eh_pdf_mime and isinstance(raw_b, (bytes, bytearray)) and bytes(raw_b[:4]) == b"%PDF":
                merged, ok_m = mesclar_pdfs_bytes(bytes(raw_b), _obter_pdf_rcp())
                if ok_m:
                    dados_out = merged
                    if isinstance(label_out, str) and "RCP" not in label_out:
                        label_out = f"{label_out} (+ RCP & Comandos)"
        return orig_dl_btn(label_out, data=dados_out, file_name=file_name, mime=mime, *args, **kwargs)

    st_mod.download_button = _patched_download_button
    try:
        return ui_caderno_mod.renderizar_aba_caderno_executivo(
            dados, cfg_global, telhado_info, cortes_personalizados, limpar_cache_fn
        )
    finally:
        st_mod.download_button = orig_dl_btn
        if rl_canvas_cls is not None and orig_rl_save is not None:
            rl_canvas_cls.save = orig_rl_save
