"""
Motor de Projeto Legal, Quadro de Áreas (ABNT NBR 12721) e Validador de Código de Obras:
- Cálculo automático multi-pavimentos de Taxa de Ocupação (TO), Coeficiente de Aproveitamento (CA)
  e Taxa de Permeabilidade (TP);
- Validação de Iluminação Natural (1/6 permanência prolongada, 1/8 transitória) e Ventilação Natural
  considerando o fator real de abertura de cada esquadria (correr 50%, abrir/maxim-ar 100%);
- Exportação de Quadro de Áreas & Índices em DXF (prancha Prefeitura) e Relatório Legal em PDF (White-Label).
"""

import io
import math
from datetime import datetime
from shapely.geometry import Point, Polygon

from core import escritorio_config as ecfg


CFG_LEGAL_PADRAO = {
    "area_terreno_m2": 360.0,
    "testada_m": 12.0,
    "profundidade_m": 30.0,
    "zoneamento": "ZR-2 (Residencial Unifamiliar)",
    "to_max_pct": 60.0,
    "ca_max": 1.20,
    "tp_min_pct": 20.0,
    "area_permeavel_m2": 95.0,
    "afast_frontal_min_m": 3.00,
    "afast_frontal_proj_m": 3.50,
    "afast_lat_min_m": 1.50,
    "afast_lat_proj_m": 1.50,
    "afast_fundos_min_m": 3.00,
    "afast_fundos_proj_m": 4.00,
    "fator_ilum_prolongada": 6.0,   # 1/6 da área de piso
    "fator_ilum_transitoria": 8.0,  # 1/8 da área de piso
    "fator_vent_rel_ilum": 0.50,    # Ventilação mínima = 50% da iluminação exigida
    "fator_alvenaria_bruta": 1.12,  # +12% sobre área útil para área construída bruta (paredes)
}


def normalizar_cfg_legal(cfg_global: dict) -> dict:
    leg = cfg_global.setdefault("projeto_legal", {})
    for k, v in CFG_LEGAL_PADRAO.items():
        leg.setdefault(k, v)
    return leg


def _classificar_permanencia(nome_amb: str) -> str:
    nu = str(nome_amb or "").upper()
    if any(k in nu for k in ("BANH", "LAVAB", "WC", "CIRCUL", "CORRED", "HALL", "DESPENS", "LAVAND", "SERVIC", "GARAG", "CLOSET", "DEPOS", "VARAND", "SACAD")):
        return "Transitória"
    return "Prolongada"


def _fator_abertura_ventilacao(esq: dict) -> float:
    tip = str(esq.get("tipologia") or "").upper()
    if "FIX" in tip or "PELE" in tip:
        return 0.0
    if "CORRER" in tip:
        return 0.50
    if "3 FOLHA" in tip:
        return 0.66
    if "BASCUL" in tip or "MAXIM" in tip:
        return 0.85
    return 1.00


def analisar_projeto_legal(dados: dict, cfg_global: dict) -> dict:
    leg = normalizar_cfg_legal(cfg_global)
    a_ter = max(1.0, float(leg["area_terreno_m2"]))
    f_bruta = max(1.0, float(leg.get("fator_alvenaria_bruta", 1.12)))

    pavs = [p for p in (dados.get("pavimentos") or []) if p.get("ativo", True)]
    if not pavs:
        pavs = [{"id": "PAV_01", "nome": "1º Pavimento (Térreo)", "ordem": 1, "ambientes": dados.get("ambientes", []), "esquadrias": dados.get("esquadrias", []), "lajes_piso": dados.get("lajes_piso", [])}]

    quadro_pavs = []
    area_util_total = 0.0
    area_constr_total = 0.0
    area_projecao = 0.0

    for idx_p, pav in enumerate(sorted(pavs, key=lambda x: int(x.get("ordem", 1)))):
        ambs_p = pav.get("ambientes") or []
        a_util_p = sum(float(a.get("area", 0.0)) for a in ambs_p)
        ljs_p = [lj for lj in (pav.get("lajes_piso") or []) if lj.get("ativo", True)]
        if ljs_p:
            a_bruta_p = sum(float(lj.get("area", 0.0)) for lj in ljs_p)
        else:
            a_bruta_p = a_util_p * f_bruta
        if idx_p == 0:
            area_projecao = a_bruta_p
        else:
            area_projecao = max(area_projecao, a_bruta_p)
        area_util_total += a_util_p
        area_constr_total += a_bruta_p
        quadro_pavs.append({
            "Pavimento": str(pav.get("nome") or pav.get("id")),
            "Ambientes": len(ambs_p),
            "Área Útil (m²)": round(a_util_p, 2),
            "Área Construída Est. (m²)": round(a_bruta_p, 2),
        })

    # Índices Urbanísticos
    to_proj = (area_projecao / a_ter) * 100.0
    ca_proj = area_constr_total / a_ter
    a_perm = max(0.0, float(leg["area_permeavel_m2"]))
    tp_proj = (a_perm / a_ter) * 100.0

    ok_to = to_proj <= float(leg["to_max_pct"]) + 1e-4
    ok_ca = ca_proj <= float(leg["ca_max"]) + 1e-4
    ok_tp = tp_proj >= float(leg["tp_min_pct"]) - 1e-4
    ok_af_f = float(leg["afast_frontal_proj_m"]) >= float(leg["afast_frontal_min_m"]) - 1e-4
    ok_af_l = float(leg["afast_lat_proj_m"]) >= float(leg["afast_lat_min_m"]) - 1e-4
    ok_af_fd = float(leg["afast_fundos_proj_m"]) >= float(leg["afast_fundos_min_m"]) - 1e-4

    indices = [
        {"Parâmetro Urbanístico": "Taxa de Ocupação (TO)", "Exigido": f"<= {leg['to_max_pct']:.1f}%", "Projetado": f"{to_proj:.2f}% ({area_projecao:.2f} m²)", "Status": "🟢 Conforme" if ok_to else "🔴 Excede TO"},
        {"Parâmetro Urbanístico": "Coeficiente de Aproveitamento (CA)", "Exigido": f"<= {leg['ca_max']:.2f}", "Projetado": f"{ca_proj:.3f} ({area_constr_total:.2f} m²)", "Status": "🟢 Conforme" if ok_ca else "🔴 Excede CA"},
        {"Parâmetro Urbanístico": "Taxa de Permeabilidade (TP)", "Exigido": f">= {leg['tp_min_pct']:.1f}%", "Projetado": f"{tp_proj:.2f}% ({a_perm:.2f} m²)", "Status": "🟢 Conforme" if ok_tp else "🔴 Abaixo do Mínimo"},
        {"Parâmetro Urbanístico": "Afastamento Frontal", "Exigido": f">= {leg['afast_frontal_min_m']:.2f} m", "Projetado": f"{leg['afast_frontal_proj_m']:.2f} m", "Status": "🟢 Conforme" if ok_af_f else "🔴 Irregular"},
        {"Parâmetro Urbanístico": "Afastamento Lateral", "Exigido": f">= {leg['afast_lat_min_m']:.2f} m", "Projetado": f"{leg['afast_lat_proj_m']:.2f} m", "Status": "🟢 Conforme" if ok_af_l else "🔴 Irregular"},
        {"Parâmetro Urbanístico": "Afastamento de Fundos", "Exigido": f">= {leg['afast_fundos_min_m']:.2f} m", "Projetado": f"{leg['afast_fundos_proj_m']:.2f} m", "Status": "🟢 Conforme" if ok_af_fd else "🔴 Irregular"},
    ]

    # Validação de Iluminação e Ventilação Naturais por Ambiente (pavimento ativo)
    f_prol = max(2.0, float(leg.get("fator_ilum_prolongada", 6.0)))
    f_tran = max(2.0, float(leg.get("fator_ilum_transitoria", 8.0)))
    f_vent = max(0.2, float(leg.get("fator_vent_rel_ilum", 0.50)))

    val_ambs = []
    for a in dados.get("ambientes", []):
        nome_a = a["nome"]
        area_a = max(0.1, float(a.get("area", 0.0)))
        perm = str(a.get("permanencia_legal") or _classificar_permanencia(nome_a))
        poly = a.get("poligono")
        poly_a = Polygon(poly).buffer(0.28) if (poly and len(poly) >= 4) else None

        a_ilum_real = 0.0
        a_vent_real = 0.0
        esqs_nomes = []
        for e in dados.get("esquadrias", []):
            if not e.get("ativa", True):
                continue
            eh_porta = e.get("tipo") == "Porta"
            mat_u = str(e.get("material") or "").upper()
            tip_u = str(e.get("tipologia") or "").upper()
            if eh_porta and not any(k in (mat_u + " " + tip_u) for k in ("VIDRO", "CORRER", "ALUM", "PANOR")):
                continue
            pertence = (str(e.get("ambiente") or "") == nome_a)
            if (not pertence) and poly_a is not None:
                p1, p2 = e.get("p1_vao"), e.get("p2_vao")
                if p1 and p2:
                    mx, my = 0.5 * (p1[0] + p2[0]), 0.5 * (p1[1] + p2[1])
                    pertence = poly_a.contains(Point(mx, my))
            if not pertence:
                continue
            a_vao = float(e.get("largura", 1.0)) * float(e.get("altura", 1.2))
            a_ilum_real += a_vao
            a_vent_real += a_vao * _fator_abertura_ventilacao(e)
            esqs_nomes.append(str(e.get("id", "")))

        fator_i = f_prol if perm == "Prolongada" else f_tran
        ilum_min = area_a / fator_i
        vent_min = ilum_min * f_vent

        eh_dispensavel = any(k in nome_a.upper() for k in ("CIRCUL", "CORRED", "HALL", "CLOSET", "DESPENS", "LAVAB"))
        if a_ilum_real >= ilum_min - 0.01 and a_vent_real >= vent_min - 0.01:
            st_iv = "🟢 Aprovado"
        elif eh_dispensavel and a_ilum_real == 0:
            st_iv = "🔵 Ventilação Mecânica / Duto"
        elif a_ilum_real >= ilum_min - 0.01 and a_vent_real < vent_min - 0.01:
            st_iv = "🟠 Ventilação Insuficiente"
        else:
            st_iv = "🔴 Vão Abaixo do Mínimo"

        val_ambs.append({
            "Ambiente": nome_a,
            "Permanência": perm,
            "Área Piso (m²)": round(area_a, 2),
            "Esquadrias": ", ".join(esqs_nomes) if esqs_nomes else "-",
            "Ilum. Mín (m²)": round(ilum_min, 2),
            "Ilum. Proj (m²)": round(a_ilum_real, 2),
            "Vent. Mín (m²)": round(vent_min, 2),
            "Vent. Proj (m²)": round(a_vent_real, 2),
            "Status Código Obras": st_iv,
        })

    return {
        "area_terreno_m2": round(a_ter, 2),
        "area_util_total_m2": round(area_util_total, 2),
        "area_construida_total_m2": round(area_constr_total, 2),
        "area_projecao_m2": round(area_projecao, 2),
        "to_proj_pct": round(to_proj, 2),
        "ca_proj": round(ca_proj, 3),
        "tp_proj_pct": round(tp_proj, 2),
        "todos_indices_ok": ok_to and ok_ca and ok_tp and ok_af_f and ok_af_l and ok_af_fd,
        "quadro_pavs": quadro_pavs,
        "indices": indices,
        "validacao_ambientes": val_ambs,
    }


def exportar_quadro_legal_dxf(res_legal: dict, cfg_global: dict) -> bytes:
    """Exporta Quadro de Áreas e Validação de Iluminação/Ventilação em DXF pronto p/ prancha de Prefeitura."""
    import ezdxf
    esc = ecfg.normalizar_cfg_escritorio(cfg_global)
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    for ly, cor in (("ARQ_LEGAL_BORDAS", 7), ("ARQ_LEGAL_TITULO", 2), ("ARQ_LEGAL_TEXTO", 7)):
        if ly not in doc.layers:
            doc.layers.add(ly, color=cor)

    y = 0.0
    msp.add_text(f"QUADRO DE AREAS E INDICES URBANISTICOS - {esc['obra']}", dxfattribs={"layer": "ARQ_LEGAL_TITULO", "height": 0.22, "insert": (0.0, y)})
    y -= 0.45
    msp.add_text(f"Terreno: {res_legal['area_terreno_m2']:.2f} m2 | Area Construida: {res_legal['area_construida_total_m2']:.2f} m2 | TO: {res_legal['to_proj_pct']:.2f}% | CA: {res_legal['ca_proj']:.3f} | TP: {res_legal['tp_proj_pct']:.2f}%", dxfattribs={"layer": "ARQ_LEGAL_TEXTO", "height": 0.14, "insert": (0.0, y)})
    y -= 0.55

    # Tabela por ambiente
    msp.add_text("AMBIENTE | PERMANENCIA | AREA (m2) | ILUM. MIN/PROJ (m2) | VENT. MIN/PROJ (m2) | STATUS", dxfattribs={"layer": "ARQ_LEGAL_TITULO", "height": 0.13, "insert": (0.0, y)})
    y -= 0.35
    for row in res_legal["validacao_ambientes"]:
        st_clean = str(row["Status Código Obras"]).split(" ", 1)[-1]
        linha = f"{row['Ambiente'][:22]:22s} | {row['Permanência'][:10]:10s} | {row['Área Piso (m²)']:6.2f} | {row['Ilum. Mín (m²)']:4.2f} / {row['Ilum. Proj (m²)']:4.2f} | {row['Vent. Mín (m²)']:4.2f} / {row['Vent. Proj (m²)']:4.2f} | {st_clean}"
        msp.add_text(linha, dxfattribs={"layer": "ARQ_LEGAL_TEXTO", "height": 0.12, "insert": (0.0, y)})
        y -= 0.28

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")


def exportar_relatorio_legal_pdf(res_legal: dict, cfg_global: dict) -> bytes:
    """Gera Relatório de Projeto Legal & Quadro de Áreas em PDF A4 com identidade White-Label."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    esc = ecfg.normalizar_cfg_escritorio(cfg_global)
    r, g, b = ecfg.hex_para_rgb_norm(esc["cor_primaria"])
    cor_prim = colors.Color(r, g, b)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=1.6 * cm, rightMargin=1.6 * cm, topMargin=1.8 * cm, bottomMargin=1.6 * cm)
    styles = getSampleStyleSheet()
    st_tit = ParagraphStyle("TitLegal", parent=styles["Heading1"], fontSize=14, textColor=cor_prim, spaceAfter=4)
    st_sub = ParagraphStyle("SubLegal", parent=styles["Heading2"], fontSize=11, textColor=cor_prim, spaceBefore=10, spaceAfter=4)
    st_body = ParagraphStyle("BodyLegal", parent=styles["Normal"], fontSize=8.5, leading=11)

    elems = []
    logo_b = ecfg.obter_logo_bytes(esc)
    if logo_b:
        try:
            img = Image(io.BytesIO(logo_b), width=2.8 * cm, height=1.2 * cm, kind="proportional")
            hdr = Table([[img, Paragraph(f"<b>{esc['nome_escritorio']}</b><br/>{esc['obra']} — Cliente: {esc['cliente']}<br/>{esc['responsavel']} ({esc['registro_cau']}) | Rev: {esc['revisao_atual']} | {datetime.now().strftime('%d/%m/%Y')}", st_body)]], colWidths=[3.2 * cm, 14.5 * cm])
            hdr.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("BOTTOMPADDING", (0, 0), (-1, -1), 6), ("LINEBELOW", (0, 0), (-1, -1), 1.0, cor_prim)]))
            elems.append(hdr)
        except Exception:
            elems.append(Paragraph(f"<b>{esc['nome_escritorio']}</b> — {esc['obra']} ({esc['revisao_atual']})", st_tit))
    else:
        elems.append(Paragraph(f"<b>{esc['nome_escritorio']}</b> — {esc['obra']} ({esc['revisao_atual']})", st_tit))

    elems.append(Spacer(1, 0.3 * cm))
    elems.append(Paragraph("RELATÓRIO DE PROJETO LEGAL, QUADRO DE ÁREAS E CÓDIGO DE OBRAS", st_tit))
    elems.append(Paragraph(f"Endereço da Obra: {esc['endereco_obra']} | Terreno: {res_legal['area_terreno_m2']:.2f} m² | Área Construída Total: {res_legal['area_construida_total_m2']:.2f} m²", st_body))

    elems.append(Paragraph("1. Índices Urbanísticos e Afastamentos", st_sub))
    t1_data = [["Parâmetro Urbanístico", "Limite Legal", "Projetado", "Situação"]] + [
        [r_i["Parâmetro Urbanístico"], r_i["Exigido"], r_i["Projetado"], str(r_i["Status"]).split(" ", 1)[-1]] for r_i in res_legal["indices"]
    ]
    t1 = Table(t1_data, colWidths=[6.2 * cm, 3.2 * cm, 5.2 * cm, 3.1 * cm])
    t1.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), cor_prim), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.lightgrey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.Color(0.96, 0.97, 0.99)]),
    ]))
    elems.append(t1)

    elems.append(Paragraph("2. Quadro de Áreas por Pavimento (NBR 12721)", st_sub))
    t2_data = [["Pavimento", "Qtd. Amb.", "Área Útil (m²)", "Área Construída Est. (m²)"]] + [
        [p["Pavimento"], str(p["Ambientes"]), f"{p['Área Útil (m²)']:.2f}", f"{p['Área Construída Est. (m²)']:.2f}"] for p in res_legal["quadro_pavs"]
    ]
    t2 = Table(t2_data, colWidths=[7.5 * cm, 2.6 * cm, 3.8 * cm, 3.8 * cm])
    t2.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), cor_prim), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.lightgrey),
    ]))
    elems.append(t2)

    elems.append(Paragraph("3. Verificação de Iluminação e Ventilação Naturais por Ambiente", st_sub))
    t3_data = [["Ambiente", "Permanência", "Área (m²)", "Ilum. Mín/Proj", "Vent. Mín/Proj", "Situação"]] + [
        [r_a["Ambiente"], r_a["Permanência"], f"{r_a['Área Piso (m²)']:.2f}", f"{r_a['Ilum. Mín (m²)']:.2f} / {r_a['Ilum. Proj (m²)']:.2f}", f"{r_a['Vent. Mín (m²)']:.2f} / {r_a['Vent. Proj (m²)']:.2f}", str(r_a["Status Código Obras"]).split(" ", 1)[-1]]
        for r_a in res_legal["validacao_ambientes"]
    ]
    t3 = Table(t3_data, colWidths=[4.2 * cm, 2.3 * cm, 2.0 * cm, 3.0 * cm, 3.0 * cm, 3.2 * cm])
    t3.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), cor_prim), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 7.5),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.lightgrey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.Color(0.96, 0.97, 0.99)]),
    ]))
    elems.append(t3)

    doc.build(elems)
    return buf.getvalue()
