"""
Motor de Memorial Descritivo Executivo e Lista de Compras Consolidada por Fornecedor (PDF A4 & XLSX).
Reutiliza 100% dos dados cadastrados em todas as abas do projeto e aplica a Identidade White-Label do escritório.
"""

import io
from datetime import datetime

from core import escritorio_config as ecfg
from motores import motor_elementos_especiais as mesp


def consolidar_memorial_e_compras(dados: dict, cfg_global: dict) -> dict:
    """Extrai memorial ambiente por ambiente e lista completa de compras agrupada por fornecedor/disciplina."""
    esc = ecfg.normalizar_cfg_escritorio(cfg_global)
    ambs = dados.get("ambientes", [])
    revs_map = {str(r.get("ambiente_nome", "")): r for r in dados.get("revestimentos_ambientes", [])}

    # 1. Memorial por Ambiente
    memorial_ambs = []
    for a in ambs:
        nm = a["nome"]
        rv = revs_map.get(nm, {})
        esqs_a = [e for e in dados.get("esquadrias", []) if e.get("ativa", True) and e.get("ambiente") == nm]
        movs_a = [m for m in dados.get("moveis", []) if m.get("ativo", True) and m.get("ambiente") == nm]
        mrms_a = [m for m in dados.get("marmoraria", []) if m.get("ativo", True) and m.get("ambiente") == nm]
        ilus_a = [i for i in dados.get("iluminacao", []) if i.get("ativo", True) and i.get("ambiente") == nm]
        hvcs_a = [h for h in dados.get("hvac", []) if h.get("ativo", True) and h.get("ambiente") == nm]
        hids_a = [p for p in dados.get("hidro_pontos", []) if p.get("ativo", True) and p.get("ambiente") == nm]
        hums_a = [o for o in dados.get("humanizacao", []) if o.get("ativo", True) and o.get("ambiente") == nm and not o.get("origem_esq_id")]

        piso_txt = str(rv.get("piso_nome") or rv.get("revestimento_piso") or "Porcelanato retificado padrão do projeto")
        par_txt = str(rv.get("parede_nome") or rv.get("pintura_parede") or "Massa corrida PVA + Tinta acrílica fosca 2 demãos")
        teto_txt = f"Forro de gesso acartonado h={float(a.get('altura_gesso', 2.70)):.2f}m (e=1,5cm)" if a.get("tem_gesso", True) else "Laje aparente / sem forro de gesso"

        memorial_ambs.append({
            "Ambiente": nm,
            "Área (m²)": round(float(a.get("area", 0.0)), 2),
            "Nível Piso (m)": round(float(a.get("nivel_piso", 0.0)), 2),
            "Piso": piso_txt,
            "Paredes": par_txt,
            "Teto / Forro": teto_txt,
            "Esquadrias": ", ".join(f"{e['id']} ({e['tipo']} {float(e['largura']):.2f}x{float(e['altura']):.2f}m)" for e in esqs_a) or "-",
            "Iluminação": ", ".join(f"{i.get('qtd_no_ponto',1)}x {i.get('modelo','')}" for i in ilus_a) or "-",
            "Climatização": ", ".join(f"{h.get('btu',12000)} BTU ({h.get('modelo','')})" for h in hvcs_a) or "-",
            "Marcenaria / Pedras": ", ".join([m.get("nome", m["id"]) for m in movs_a] + [f"{mr.get('nome','')} ({mr.get('pedra','')})" for mr in mrms_a]) or "-",
            "Louças / Metais": ", ".join(p.get("peca", "") for p in hids_a) or "-",
            "Humanização": f"{len(hums_a)} item(ns)" if hums_a else "-",
        })

    # 2. Lista de Compras Consolidada por Fornecedor / Disciplina
    compras: list[dict] = []

    def add_item(forn: str, item: str, espec: str, unid: str, qtd: float, lead_dias: int, custo_unit: float = 0.0, amb: str = "Geral"):
        if qtd <= 0:
            return
        compras.append({
            "Fornecedor / Disciplina": forn,
            "Item / Produto": item,
            "Especificação Técnica": espec,
            "Ambiente": amb or "Geral",
            "Unid.": unid,
            "Qtd.": round(float(qtd), 2),
            "Prazo Compra (dias)": int(lead_dias),
            "Custo Unit. Est. (R$)": round(float(custo_unit), 2),
            "Subtotal Est. (R$)": round(float(qtd) * float(custo_unit), 2),
            "Status": "A Cotar",
        })

    # Esquadrias & Vidraçaria (agrupadas por tipo/dimensão/material)
    esq_grp = {}
    for e in dados.get("esquadrias", []):
        if not e.get("ativa", True):
            continue
        k = (e.get("tipo", "Porta"), round(float(e.get("largura", 0.8)), 2), round(float(e.get("altura", 2.1)), 2), str(e.get("tipologia") or ""), str(e.get("material") or ""))
        esq_grp.setdefault(k, []).append(e)
    for (tp, l, h, tip, mat), lst in esq_grp.items():
        c_u = (1450.0 if tp == "Porta" else 1180.0) * max(0.8, l * h / 1.8)
        e0 = lst[0]
        al_str = f"Alizar Int {float(e0.get('alizar_int_larg',0.07))*100:.0f}cm / Ext {float(e0.get('alizar_ext_larg',0.07))*100:.0f}cm"
        add_item("Esquadrias & Vidraçaria", f"{tp} {l:.2f}x{h:.2f}m", f"{tip or 'Padrão'} • {mat or 'Padrão'} • {al_str}", "un", len(lst), 35, c_u, ", ".join(dict.fromkeys(str(x.get("ambiente") or "-") for x in lst))[:40])

    # Marcenaria
    for m in dados.get("moveis", []):
        if not m.get("ativo", True):
            continue
        area_f = max(0.5, float(m.get("largura", 1.2)) * float(m.get("altura", 0.9)))
        add_item("Marcenaria Sob Medida", str(m.get("nome") or m["id"]), f"{m.get('categoria','')} • {m.get('material_caixa','MDF')} • {float(m.get('largura',1.2)):.2f}x{float(m.get('profundidade',0.6)):.2f}x{float(m.get('altura',0.9)):.2f}m", "m² frente", area_f, 45, 1650.0, str(m.get("ambiente") or ""))

    # Marmoraria
    for mr in dados.get("marmoraria", []):
        if not mr.get("ativo", True):
            continue
        comp_m = float(mr.get("comprimento", 1.5))
        prof_m = float(mr.get("profundidade", 0.6))
        a_ped = comp_m * prof_m + comp_m * (float(mr.get("alt_saia", 0.0)) + float(mr.get("alt_frontao", 0.0)))
        add_item("Marmoraria & Pedras", str(mr.get("nome") or mr["id"]), f"{mr.get('pedra','Granito')} • Borda {mr.get('borda','')} • Cuba: {mr.get('tipo_cuba','Sem')}", "m²", max(0.2, a_ped), 25, 1380.0, str(mr.get("ambiente") or ""))

    # Iluminação & Gesso
    il_grp = {}
    for il in dados.get("iluminacao", []):
        if not il.get("ativo", True):
            continue
        eh_lin = bool(il.get("linear", False))
        k = (str(il.get("modelo") or "Luminária LED"), str(il.get("temp_cor") or "3000K"), "m" if eh_lin else "un")
        q = float(il.get("comprimento_m", 1.5)) if eh_lin else float(il.get("qtd_no_ponto", 1))
        il_grp[k] = il_grp.get(k, 0.0) + q
    for (mod, tc, un), q in il_grp.items():
        add_item("Iluminação & LED", mod, f"Temperatura {tc} • Driver/Fonte inclusa", un, q, 12, 95.0 if un == "un" else 135.0, "Projeto Geral")

    area_gesso = sum(float(a.get("area", 0.0)) for a in ambs if a.get("tem_gesso", True))
    if area_gesso > 0.5:
        add_item("Gesso & Drywall", "Forro de Gesso Acartonado (1,5cm)", "Tabica metálica perimetral + tratamento de juntas", "m²", area_gesso * 1.05, 10, 92.0, "Ambientes c/ Forro")

    # Climatização / HVAC
    hv_grp = {}
    for eq in dados.get("hvac", []):
        if not eq.get("ativo", True) or str(eq.get("tipo", "")) == "condensadora":
            continue
        k = (str(eq.get("modelo") or "Split Inverter"), int(eq.get("btu", 12000) or 12000))
        hv_grp[k] = hv_grp.get(k, 0) + 1
    for (mod, btu), q in hv_grp.items():
        c_ac = 2400.0 if btu <= 9000 else (2900.0 if btu <= 12000 else (4300.0 if btu <= 18000 else 5800.0))
        add_item("Climatização / HVAC", f"{mod} ({btu} BTU/h)", "Conjunto Evap.+Cond. + linha frigorígena cobre + dreno", "cj", q, 15, c_ac, "Ambientes Climatizados")

    # Elétrica (Quadros + Pontos)
    n_el = sum(1 for el in dados.get("eletrica", []) if el.get("ativa", True))
    if n_el > 0:
        add_item("Material Elétrico (NBR 5410)", "Conjuntos Caixas 4x2/4x4 + Módulos + Espelhos", "Tomadas 10A/20A, interruptores, suportes e acabamentos", "pt", n_el, 7, 85.0, "Projeto Geral")
    n_qd = sum(1 for q in dados.get("quadros_eletricos", []) if q.get("ativo", True))
    if n_qd > 0:
        add_item("Material Elétrico (NBR 5410)", "Quadros de Distribuição (QDG/QDS) + DPS/IDR/Disjuntores", "Montagem completa conforme diagrama unifilar NBR 5410", "cj", n_qd, 10, 1450.0, "Infraestrutura")

    # Hidrossanitária (Louças & Metais)
    hid_grp = {}
    for hp in dados.get("hidro_pontos", []):
        if not hp.get("ativo", True):
            continue
        pc = str(hp.get("peca") or "Ponto Sanitário")
        hid_grp[pc] = hid_grp.get(pc, 0) + 1
    for pc, q in hid_grp.items():
        add_item("Louças, Metais & Hidráulica", pc, "Peça sanitária / metal + engate flexível + sifão/acabamento", "un", q, 15, 520.0, "Áreas Molhadas")

    # Escadas, Rampas e Piscinas
    for e_s in dados.get("escadas", []):
        if e_s.get("ativo", True):
            me = mesp.calcular_metricas_escada(e_s)
            add_item("Obras Civis & Especiais", f"Escada {e_s.get('nome','')} ({e_s.get('tipo','')})", f"{me['num_degraus']} degraus • {e_s.get('material','')} • Larg {me['largura_m']:.2f}m", "vb", 1, 30, 14500.0, str(e_s.get("ambiente") or "Circulação"))
    for p_s in dados.get("piscinas", []):
        if p_s.get("ativo", True):
            mp = mesp.calcular_metricas_piscina(p_s)
            add_item("Piscina & Lazer", f"Piscina {p_s.get('nome','')} ({p_s['comprimento_m']:.1f}x{p_s['largura_m']:.1f}m)", f"Vol {mp['volume_litros']:,} L • Revest {mp['area_revestimento_m2']} m² • Filtro {mp['vazao_filtro_m3h']} m³/h".replace(",", "."), "vb", 1, 40, mp["volume_m3"] * 2200.0, "Área Externa")

    # Mobiliário solto & Paisagismo (Humanização excluindo esquadrias importadas)
    hum_grp = {}
    for ho in dados.get("humanizacao", []):
        if not ho.get("ativo", True) or ho.get("origem_esq_id") or "Esquadr" in str(ho.get("categoria", "")):
            continue
        k = (str(ho.get("categoria") or "Decoração"), str(ho.get("modelo") or ho.get("nome")), str(ho.get("cor") or ""))
        hum_grp[k] = hum_grp.get(k, 0) + 1
    for (cat_h, mod_h, cor_h), q in hum_grp.items():
        forn_h = "Paisagismo & Jardim" if "Paisag" in cat_h else "Mobiliário Solto & Decor"
        add_item(forn_h, mod_h, f"Acabamento/Cor: {cor_h}", "un", q, 25, 0.0, "Humanização")

    # Resumo por Fornecedor
    resumo_forn = {}
    for it in compras:
        fn = it["Fornecedor / Disciplina"]
        r_f = resumo_forn.setdefault(fn, {"Fornecedor / Disciplina": fn, "Qtd. Itens": 0, "Prazo Máx. (dias)": 0, "Total Estimado (R$)": 0.0})
        r_f["Qtd. Itens"] += 1
        r_f["Prazo Máx. (dias)"] = max(r_f["Prazo Máx. (dias)"], int(it["Prazo Compra (dias)"]))
        r_f["Total Estimado (R$)"] = round(r_f["Total Estimado (R$)"] + float(it["Subtotal Est. (R$)"]), 2)

    return {
        "escritorio": esc,
        "memorial_ambientes": memorial_ambs,
        "compras": compras,
        "resumo_fornecedores": list(resumo_forn.values()),
        "total_estimado_rs": round(sum(c["Subtotal Est. (R$)"] for c in compras), 2),
        "area_total_m2": round(sum(float(a.get("area", 0.0)) for a in ambs), 2),
    }


def gerar_memorial_descritivo_pdf(pacote: dict, obs_gerais: str = "") -> bytes:
    """Gera PDF A4 profissional do Memorial Descritivo & Caderno de Especificações (White-Label)."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    esc = pacote["escritorio"]
    r, g, b = ecfg.hex_para_rgb_norm(esc["cor_primaria"])
    cor_p = colors.Color(r, g, b)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=1.5 * cm, rightMargin=1.5 * cm, topMargin=1.6 * cm, bottomMargin=1.6 * cm)
    styles = getSampleStyleSheet()
    s_tit = ParagraphStyle("MTit", parent=styles["Heading1"], fontSize=14, textColor=cor_p, spaceAfter=4)
    s_sub = ParagraphStyle("MSub", parent=styles["Heading2"], fontSize=11, textColor=cor_p, spaceBefore=10, spaceAfter=4)
    s_txt = ParagraphStyle("MTxt", parent=styles["Normal"], fontSize=8.0, leading=10.5)
    s_cel = ParagraphStyle("MCel", parent=styles["Normal"], fontSize=7.2, leading=9.2)

    elems = []
    logo_b = ecfg.obter_logo_bytes(esc)
    hdr_txt = (
        f"<b>{esc['nome_escritorio']}</b><br/>"
        f"<b>Obra:</b> {esc['obra']} &nbsp;|&nbsp; <b>Cliente:</b> {esc['cliente']}<br/>"
        f"<b>RT:</b> {esc['responsavel']} ({esc['registro_cau']}) &nbsp;|&nbsp; "
        f"<b>Fase:</b> {esc['fase_projeto']} &nbsp;|&nbsp; <b>Rev.:</b> {esc['revisao_atual']} &nbsp;|&nbsp; {datetime.now().strftime('%d/%m/%Y')}"
    )
    if logo_b:
        try:
            img = Image(io.BytesIO(logo_b), width=2.8 * cm, height=1.2 * cm, kind="proportional")
            ht = Table([[img, Paragraph(hdr_txt, s_txt)]], colWidths=[3.1 * cm, 14.9 * cm])
        except Exception:
            ht = Table([[Paragraph(hdr_txt, s_txt)]], colWidths=[18.0 * cm])
    else:
        ht = Table([[Paragraph(hdr_txt, s_txt)]], colWidths=[18.0 * cm])
    ht.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LINEBELOW", (0, 0), (-1, -1), 1.2, cor_p), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    elems.append(ht)
    elems.append(Spacer(1, 0.35 * cm))

    elems.append(Paragraph("MEMORIAL DESCRITIVO DE ARQUITETURA & CADERNO DE ESPECIFICAÇÕES", s_tit))
    elems.append(Paragraph(
        f"<b>Endereço:</b> {esc['endereco_obra']} &nbsp;|&nbsp; <b>Área Útil Total:</b> {pacote['area_total_m2']:.2f} m² &nbsp;|&nbsp; "
        f"<b>Contato:</b> {esc['telefone']} / {esc['email']}", s_txt
    ))
    if obs_gerais.strip():
        elems.append(Spacer(1, 0.2 * cm))
        elems.append(Paragraph(f"<b>Premissas e Notas Gerais:</b> {obs_gerais.strip()}", s_txt))

    elems.append(Paragraph("1. Especificações Técnicas Ambiente por Ambiente", s_sub))
    rows_m = [[Paragraph("<b>Ambiente / Área</b>", s_cel), Paragraph("<b>Piso / Paredes / Teto</b>", s_cel), Paragraph("<b>Esquadrias, Iluminação & AC</b>", s_cel), Paragraph("<b>Marcenaria, Pedras & Louças</b>", s_cel)]]
    for row in pacote["memorial_ambientes"]:
        c1 = f"<b>{row['Ambiente']}</b><br/>Área: {row['Área (m²)']:.2f} m²<br/>Nível: {row['Nível Piso (m)']:+.2f} m"
        c2 = f"<b>Piso:</b> {row['Piso']}<br/><b>Paredes:</b> {row['Paredes']}<br/><b>Teto:</b> {row['Teto / Forro']}"
        c3 = f"<b>Esq.:</b> {row['Esquadrias']}<br/><b>Luz:</b> {row['Iluminação']}<br/><b>AC:</b> {row['Climatização']}"
        c4 = f"<b>Marc./Pedra:</b> {row['Marcenaria / Pedras']}<br/><b>Louças:</b> {row['Louças / Metais']}"
        rows_m.append([Paragraph(c1, s_cel), Paragraph(c2, s_cel), Paragraph(c3, s_cel), Paragraph(c4, s_cel)])

    tm = Table(rows_m, colWidths=[3.0 * cm, 5.0 * cm, 5.0 * cm, 5.0 * cm], repeatRows=1)
    tm.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), cor_p), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("GRID", (0, 0), (-1, -1), 0.35, colors.lightgrey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.Color(0.96, 0.97, 0.99)]),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    elems.append(tm)

    elems.append(PageBreak())
    elems.append(Paragraph("2. Lista de Compras Consolidada por Fornecedor / Disciplina", s_sub))
    rows_c = [[Paragraph("<b>Fornecedor</b>", s_cel), Paragraph("<b>Item / Especificação</b>", s_cel), Paragraph("<b>Qtd.</b>", s_cel), Paragraph("<b>Prazo</b>", s_cel), Paragraph("<b>Subtotal Est.</b>", s_cel)]]
    for it in pacote["compras"]:
        sub_s = f"R$ {it['Subtotal Est. (R$)']:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") if it["Subtotal Est. (R$)"] > 0 else "A cotar"
        rows_c.append([
            Paragraph(f"<b>{it['Fornecedor / Disciplina']}</b>", s_cel),
            Paragraph(f"<b>{it['Item / Produto']}</b><br/>{it['Especificação Técnica']} <i>({it['Ambiente']})</i>", s_cel),
            Paragraph(f"{it['Qtd.']:.2f} {it['Unid.']}", s_cel),
            Paragraph(f"{it['Prazo Compra (dias)']}d", s_cel),
            Paragraph(sub_s, s_cel),
        ])
    tc = Table(rows_c, colWidths=[3.6 * cm, 9.0 * cm, 1.9 * cm, 1.3 * cm, 2.2 * cm], repeatRows=1)
    tc.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), cor_p), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("GRID", (0, 0), (-1, -1), 0.35, colors.lightgrey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.Color(0.96, 0.97, 0.99)]),
    ]))
    elems.append(tc)

    def _rodape(canvas_obj, doc_obj):
        canvas_obj.saveState()
        canvas_obj.setFont("Helvetica", 7.5)
        canvas_obj.setFillColor(colors.grey)
        canvas_obj.drawString(1.5 * cm, 0.9 * cm, f"{esc['nome_escritorio']} • {esc['obra']} ({esc['revisao_atual']})")
        canvas_obj.drawRightString(A4[0] - 1.5 * cm, 0.9 * cm, f"Página {doc_obj.page}")
        canvas_obj.restoreState()

    doc.build(elems, onFirstPage=_rodape, onLaterPages=_rodape)
    return buf.getvalue()


def gerar_lista_compras_xlsx(pacote: dict) -> bytes:
    """Gera planilha Excel (.xlsx) estilizada com fórmulas dinâmicas (Resumo, Lista de Compras, Memorial)."""
    import openpyxl
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    esc = pacote["escritorio"]
    hex_hdr = str(esc.get("cor_primaria", "#1e3a5f")).lstrip("#").upper()
    if len(hex_hdr) != 6:
        hex_hdr = "1E3A5F"

    wb = openpyxl.Workbook()
    fill_hdr = PatternFill("solid", fgColor=hex_hdr)
    fill_zebra = PatternFill("solid", fgColor="F1F5F9")
    fill_tot = PatternFill("solid", fgColor="DBEAFE")
    f_hdr = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    f_tit = Font(name="Calibri", size=14, bold=True, color=hex_hdr)
    f_bold = Font(name="Calibri", size=10, bold=True, color="0F172A")
    f_norm = Font(name="Calibri", size=10, color="1E293B")
    thin = Side(style="thin", color="CBD5E1")
    bdr = Border(left=thin, right=thin, top=thin, bottom=thin)

    def estilizar_tabela(ws, row_hdr: int, last_row: int, n_cols: int):
        ws.freeze_panes = f"A{row_hdr + 1}"
        ws.auto_filter.ref = f"A{row_hdr}:{get_column_letter(n_cols)}{last_row}"
        for c in range(1, n_cols + 1):
            cell = ws.cell(row=row_hdr, column=c)
            cell.fill = fill_hdr; cell.font = f_hdr
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = bdr
        for r in range(row_hdr + 1, last_row + 1):
            for c in range(1, n_cols + 1):
                cell = ws.cell(row=r, column=c)
                cell.font = f_norm
                cell.border = bdr
                cell.alignment = Alignment(vertical="center", wrap_text=True)
                if (r - row_hdr) % 2 == 0:
                    cell.fill = fill_zebra

    # Aba 1: Lista de Compras Consolidada (com fórmulas dinâmicas =F*H e SUM)
    ws_c = wb.active
    ws_c.title = "Lista_de_Compras"
    ws_c["A1"] = f"{esc['nome_escritorio']} — LISTA DE COMPRAS ({esc['obra']} | {esc['revisao_atual']})"
    ws_c["A1"].font = f_tit
    ws_c["A2"] = f"Cliente: {esc['cliente']} | RT: {esc['responsavel']} ({esc['registro_cau']}) | Emitido em {datetime.now().strftime('%d/%m/%Y')}"
    ws_c["A2"].font = Font(name="Calibri", size=9.5, italic=True, color="475569")

    cols_c = ["Fornecedor / Disciplina", "Item / Produto", "Especificação Técnica", "Ambiente", "Unid.", "Qtd.", "Prazo (dias)", "Custo Unit. (R$)", "Subtotal (R$)", "Status"]
    for idx, cname in enumerate(cols_c, start=1):
        ws_c.cell(row=4, column=idx, value=cname)

    r_cur = 5
    for it in pacote["compras"]:
        ws_c.cell(row=r_cur, column=1, value=it["Fornecedor / Disciplina"])
        ws_c.cell(row=r_cur, column=2, value=it["Item / Produto"])
        ws_c.cell(row=r_cur, column=3, value=it["Especificação Técnica"])
        ws_c.cell(row=r_cur, column=4, value=it["Ambiente"])
        ws_c.cell(row=r_cur, column=5, value=it["Unid."])
        ws_c.cell(row=r_cur, column=6, value=float(it["Qtd."])).number_format = "#,##0.00"
        ws_c.cell(row=r_cur, column=7, value=int(it["Prazo Compra (dias)"]))
        ws_c.cell(row=r_cur, column=8, value=float(it["Custo Unit. Est. (R$)"])).number_format = "R$ #,##0.00"
        ws_c.cell(row=r_cur, column=9, value=f"=F{r_cur}*H{r_cur}").number_format = "R$ #,##0.00"
        ws_c.cell(row=r_cur, column=10, value=it["Status"])
        r_cur += 1

    last_data_c = max(5, r_cur - 1)
    estilizar_tabela(ws_c, 4, last_data_c, len(cols_c))
    ws_c.cell(row=r_cur, column=8, value="TOTAL ESTIMADO:").font = f_bold
    tot_cell = ws_c.cell(row=r_cur, column=9, value=f"=SUM(I5:I{last_data_c})")
    tot_cell.font = f_bold; tot_cell.fill = fill_tot; tot_cell.number_format = "R$ #,##0.00"; tot_cell.border = bdr
    for col_i, w_c in enumerate((26, 28, 42, 20, 8, 10, 12, 16, 17, 13), start=1):
        ws_c.column_dimensions[get_column_letter(col_i)].width = w_c

    # Aba 2: Resumo por Fornecedor (com SUMIF dinâmico!)
    ws_r = wb.create_sheet("Resumo_Fornecedores")
    ws_r["A1"] = "RESUMO POR FORNECEDOR / DISCIPLINA"
    ws_r["A1"].font = f_tit
    for idx, cname in enumerate(["Fornecedor / Disciplina", "Qtd. Itens", "Prazo Máx. (dias)", "Total Estimado (R$)"], start=1):
        ws_r.cell(row=3, column=idx, value=cname)
    rr = 4
    for rf in pacote["resumo_fornecedores"]:
        ws_r.cell(row=rr, column=1, value=rf["Fornecedor / Disciplina"])
        ws_r.cell(row=rr, column=2, value=f'=COUNTIF(Lista_de_Compras!$A$5:$A${last_data_c}, A{rr})')
        ws_r.cell(row=rr, column=3, value=int(rf["Prazo Máx. (dias)"]))
        c_sum = ws_r.cell(row=rr, column=4, value=f'=SUMIF(Lista_de_Compras!$A$5:$A${last_data_c}, A{rr}, Lista_de_Compras!$I$5:$I${last_data_c})')
        c_sum.number_format = "R$ #,##0.00"
        rr += 1
    estilizar_tabela(ws_r, 3, max(4, rr - 1), 4)
    ws_r.cell(row=rr, column=3, value="TOTAL:").font = f_bold
    tc_r = ws_r.cell(row=rr, column=4, value=f"=SUM(D4:D{max(4, rr - 1)})")
    tc_r.font = f_bold; tc_r.fill = fill_tot; tc_r.number_format = "R$ #,##0.00"; tc_r.border = bdr
    for col_i, w_c in enumerate((30, 14, 18, 20), start=1):
        ws_r.column_dimensions[get_column_letter(col_i)].width = w_c

    # Aba 3: Memorial por Ambiente
    ws_m = wb.create_sheet("Memorial_Ambientes")
    ws_m["A1"] = "MEMORIAL DESCRITIVO POR AMBIENTE"
    ws_m["A1"].font = f_tit
    cols_m = ["Ambiente", "Área (m²)", "Nível Piso (m)", "Piso", "Paredes", "Teto / Forro", "Esquadrias", "Iluminação", "Climatização", "Marcenaria / Pedras", "Louças / Metais"]
    for idx, cname in enumerate(cols_m, start=1):
        ws_m.cell(row=3, column=idx, value=cname)
    rm = 4
    for ma in pacote["memorial_ambientes"]:
        for idx, cname in enumerate(cols_m, start=1):
            ws_m.cell(row=rm, column=idx, value=ma.get(cname, ""))
        rm += 1
    estilizar_tabela(ws_m, 3, max(4, rm - 1), len(cols_m))
    for col_i, w_c in enumerate((22, 11, 13, 24, 24, 24, 28, 26, 22, 28, 24), start=1):
        ws_m.column_dimensions[get_column_letter(col_i)].width = w_c

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
