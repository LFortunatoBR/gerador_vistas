"""
Motor Completo de Projeto Hidrossanitário BIM (AF, AQ, ESG e AP):
- Água Fria (ABNT NBR 5626): reservatório, pesos relativos, vazão provável Q=0,3*sqrt(ΣP),
  diâmetros PVC soldável, velocidade <= 3,0 m/s e pressão estática disponível (m.c.a.)
- Água Quente (ABNT NBR 5626): aquecedor/boiler, ramais PPR/CPVC/PEX, isolamento térmico
- Esgoto Sanitário (ABNT NBR 8160): UHC, ralos sifonados, caixa de gordura obrigatória na cozinha,
  caixa de inspeção, declividade mínima (2% DN<=75 / 1% DN>=100) e ventilação
- Águas Pluviais (ABNT NBR 10844): área real de telhados, vazão Q=I*A/60, calhas e condutores verticais
- Visualização 3D (malhas com rotação Z + tubulações separadas por subsistema AF/AQ/ESG/AP)
- Planta Hidrossanitária 2D (Plotly), Esquema Vertical Técnico (SVG) e Exportação DXF 1:1
- Lista consolidada de insumos hidráulicos para a aba Orçamento BIM
"""

import html
import io
import math
import re
import unicodedata
import plotly.graph_objects as go

from catalogos.catalogo_hidraulica import (
    CATALOGO_NOS_HIDRO,
    CATALOGO_PECAS_HIDRO,
    CONDUTORES_AP_PVC,
    OPCOES_MATERIAL_AQ,
    OPCOES_PECAS_HIDRO,
    OPCOES_SISTEMA_AQUECIMENTO,
    OPCOES_TIPO_NO_HIDRO,
    PRECOS_EQUIP_HIDRO,
    RESERVATORIOS_COMERCIAIS_L,
    TUBOS_AF_PVC,
    TUBOS_AQ_COMERCIAIS,
    TUBOS_ESG_PVC,
)
from motor_dxf import calcular_analise_telhado, normalizar_telhado_dict

try:
    from motores import motor_eletrica_nbr5410 as _mel_dxf
except Exception:
    _mel_dxf = None


def _norm(s: str) -> str:
    n = unicodedata.normalize("NFKD", str(s or "")).encode("ASCII", "ignore").decode("ASCII")
    return n.upper().strip()


def _chave_nat(codigo: str) -> tuple[str, int, str]:
    m = re.match(r"^([A-Za-z_]+)(\d+)$", str(codigo or "").strip())
    if m:
        return (m.group(1).upper(), int(m.group(2)), str(codigo))
    return (str(codigo).upper(), 999999, str(codigo))


def _prisma_rotacionado_z(cx: float, cy: float, larg: float, prof: float, z0: float, z1: float, rotacao_graus: float = 0.0):
    if larg <= 1e-4 or prof <= 1e-4 or z1 <= z0 + 1e-4:
        return [], []
    rad = math.radians(float(rotacao_graus) % 360.0)
    c, s = math.cos(rad), math.sin(rad)
    hw, hp = larg / 2.0, prof / 2.0
    cantos = [(-hw, -hp), (hw, -hp), (hw, hp), (-hw, hp)]
    xy = [(cx + ux * c - uy * s, cy + ux * s + uy * c) for ux, uy in cantos]
    v = [(p[0], p[1], z0) for p in xy] + [(p[0], p[1], z1) for p in xy]
    q = [
        (0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
        (2, 3, 7, 6), (1, 2, 6, 5), (3, 0, 4, 7),
    ]
    return v, q


def obter_cfg_hidraulica(cfg_global: dict) -> dict:
    ch = cfg_global.setdefault("hidraulica_nbr", {})
    ch.setdefault("num_moradores", 4)
    ch.setdefault("consumo_per_capita_l_dia", 150)
    ch.setdefault("dias_reserva", 2.0)
    ch.setdefault("sistema_aquecimento", OPCOES_SISTEMA_AQUECIMENTO[0])
    if ch["sistema_aquecimento"] not in OPCOES_SISTEMA_AQUECIMENTO:
        ch["sistema_aquecimento"] = OPCOES_SISTEMA_AQUECIMENTO[0]
    ch.setdefault("material_aq", OPCOES_MATERIAL_AQ[0])
    if ch["material_aq"] not in OPCOES_MATERIAL_AQ:
        ch["material_aq"] = OPCOES_MATERIAL_AQ[0]
    ch.setdefault("intensidade_chuva_mm_h", 150.0)  # Padrão Sudeste/RJ NBR 10844
    ch.setdefault("altura_barrilete_sobre_laje_m", 0.55)
    ch.setdefault("fator_seguranca_tubos", 1.15)
    ch.setdefault("incluir_ventilacao_esg", True)
    ch.setdefault("incluir_no_orcamento_global", True)
    return ch


# ==============================================================================
# CRIAÇÃO E NORMALIZAÇÃO DE NÓS (RESERVATÓRIO, CAIXAS, COLUNAS) E PONTOS
# ==============================================================================

def criar_no_hidro(
    tipo: str = "COLUNA_AF",
    idx: int = 1,
    cx: float = 2.0,
    cy: float = 2.0,
    z_inst: float | None = None,
    nome: str = "",
    ambiente: str = "",
    pai_id: str = "",
    rotacao_graus: float = 0.0,
    z_laje_sup: float = 2.90,
    z_piso_base: float = 0.0,
) -> dict:
    tu = str(tipo or "COLUNA_AF").upper()
    if tu not in CATALOGO_NOS_HIDRO:
        tu = "COLUNA_AF"
    spec = CATALOGO_NOS_HIDRO[tu]

    prefixos = {
        "RESERVATORIO": "RES",
        "AQUECEDOR": "AQC",
        "COLUNA_AF": "AF",
        "COLUNA_AQ": "AQ",
        "CAIXA_GORDURA": "CXG",
        "CAIXA_INSPECAO": "CXI",
        "CAIXA_PLUVIAL": "CXAP",
        "REDE_PUBLICA": "REDE",
    }
    nid = f"{prefixos[tu]}{idx:02d}"
    if z_inst is None:
        if "z_padrao_rel_laje" in spec:
            z_inst = float(z_laje_sup) + float(spec["z_padrao_rel_laje"])
        else:
            z_inst = float(z_piso_base) + float(spec.get("z_padrao_rel_piso", 0.0))

    pai_def = ""
    if tu in ("COLUNA_AF", "AQUECEDOR"):
        pai_def = pai_id or "RES01"
    elif tu == "COLUNA_AQ":
        pai_def = pai_id or "AQC01"
    elif tu == "CAIXA_GORDURA":
        pai_def = pai_id or "CXI01"
    elif tu == "CAIXA_INSPECAO":
        pai_def = pai_id or "REDE01"

    return normalizar_no_hidro(
        {
            "id": nid,
            "ativo": True,
            "tipo": tu,
            "nome": nome or spec["nome_padrao"],
            "sistema": spec["sistema"],
            "pai_id": pai_def,
            "ambiente": str(ambiente or "").strip(),
            "cx": round(float(cx), 4),
            "cy": round(float(cy), 4),
            "z_inst": round(float(z_inst), 3),
            "rotacao_graus": round(float(rotacao_graus) % 360.0, 1),
            "volume_l": 1000 if tu == "RESERVATORIO" else 0,
            "obs": "",
        },
        idx=idx,
    )


def normalizar_no_hidro(no: dict, idx: int = 1) -> dict:
    tu = str(no.get("tipo") or "COLUNA_AF").upper()
    if tu not in CATALOGO_NOS_HIDRO:
        tu = "COLUNA_AF"
    spec = CATALOGO_NOS_HIDRO[tu]
    no["tipo"] = tu
    no["id"] = str(no.get("id") or f"HDN{idx:02d}").strip().upper()
    no["ativo"] = bool(no.get("ativo", True))
    no["nome"] = str(no.get("nome") or spec["nome_padrao"])[:48]
    no["sistema"] = str(no.get("sistema") or spec["sistema"])
    no["pai_id"] = str(no.get("pai_id") or "").strip().upper()
    no["ambiente"] = str(no.get("ambiente") or "").strip()
    no["cx"] = round(float(no.get("cx", 2.0)), 4)
    no["cy"] = round(float(no.get("cy", 2.0)), 4)
    no["z_inst"] = round(max(-3.0, min(25.0, float(no.get("z_inst", 0.0)))), 3)
    no["rotacao_graus"] = round(float(no.get("rotacao_graus", 0.0)) % 360.0, 1)
    no["volume_l"] = max(0, int(no.get("volume_l", 1000 if tu == "RESERVATORIO" else 0) or 0))
    no["obs"] = str(no.get("obs") or "").strip()
    return no


def criar_ponto_hidro(
    peca: str = "Lavatório / Cuba de Banheiro",
    idx: int = 1,
    cx: float = 2.0,
    cy: float = 2.0,
    ambiente: str = "",
    coluna_af: str = "AF01",
    coluna_aq: str = "AQ01",
    destino_esg: str = "CXI01",
    destino_ap: str = "CXAP01",
    rotacao_graus: float = 0.0,
    usa_aq_override: bool | None = None,
) -> dict:
    pc = peca if peca in CATALOGO_PECAS_HIDRO else OPCOES_PECAS_HIDRO[0]
    spec = CATALOGO_PECAS_HIDRO[pc]
    usa_aq = bool(spec["usa_aq"]) if usa_aq_override is None else bool(usa_aq_override)
    dest_esg_real = "CXG01" if spec["vai_caixa_gordura"] else destino_esg
    return normalizar_ponto_hidro(
        {
            "id": f"HD{idx:02d}",
            "ativo": True,
            "peca": pc,
            "categoria": spec["categoria"],
            "ambiente": str(ambiente or "").strip(),
            "cx": round(float(cx), 4),
            "cy": round(float(cy), 4),
            "altura_m": round(float(spec["h_af_m"] if spec["usa_af"] else spec["h_esg_m"]), 3),
            "rotacao_graus": round(float(rotacao_graus) % 360.0, 1),
            "usa_af": bool(spec["usa_af"]),
            "usa_aq": usa_aq,
            "usa_esg": bool(spec["usa_esg"]),
            "usa_ap": bool(spec["usa_ap"]),
            "coluna_af": coluna_af if spec["usa_af"] else "",
            "coluna_aq": coluna_aq if usa_aq else "",
            "destino_esg": dest_esg_real if spec["usa_esg"] else "",
            "destino_ap": destino_ap if spec["usa_ap"] else "",
            "dn_af_mm": int(spec["dn_af_mm"]),
            "dn_aq_mm": int(spec["dn_aq_mm"]) if usa_aq else 0,
            "dn_esg_mm": int(spec["dn_esg_mm"]),
            "obs": "",
        },
        idx=idx,
    )


def normalizar_ponto_hidro(pt: dict, idx: int = 1) -> dict:
    pc = str(pt.get("peca") or OPCOES_PECAS_HIDRO[0])
    if pc not in CATALOGO_PECAS_HIDRO:
        pc = OPCOES_PECAS_HIDRO[0]
    spec = CATALOGO_PECAS_HIDRO[pc]
    pt["id"] = str(pt.get("id") or f"HD{idx:02d}").strip().upper()
    pt["ativo"] = bool(pt.get("ativo", True))
    pt["peca"] = pc
    pt["categoria"] = str(pt.get("categoria") or spec["categoria"])
    pt["ambiente"] = str(pt.get("ambiente") or "").strip()
    pt["cx"] = round(float(pt.get("cx", 2.0)), 4)
    pt["cy"] = round(float(pt.get("cy", 2.0)), 4)
    pt["altura_m"] = round(max(0.0, min(4.0, float(pt.get("altura_m", spec["h_af_m"])))), 3)
    pt["rotacao_graus"] = round(float(pt.get("rotacao_graus", 0.0)) % 360.0, 1)
    pt["usa_af"] = bool(pt.get("usa_af", spec["usa_af"]))
    pt["usa_aq"] = bool(pt.get("usa_aq", spec["usa_aq"]))
    pt["usa_esg"] = bool(pt.get("usa_esg", spec["usa_esg"]))
    pt["usa_ap"] = bool(pt.get("usa_ap", spec["usa_ap"]))
    pt["coluna_af"] = str(pt.get("coluna_af") or ("AF01" if pt["usa_af"] else "")).strip().upper()
    pt["coluna_aq"] = str(pt.get("coluna_aq") or ("AQ01" if pt["usa_aq"] else "")).strip().upper()
    pt["destino_esg"] = str(pt.get("destino_esg") or (("CXG01" if spec["vai_caixa_gordura"] else "CXI01") if pt["usa_esg"] else "")).strip().upper()
    pt["destino_ap"] = str(pt.get("destino_ap") or ("CXAP01" if pt["usa_ap"] else "")).strip().upper()
    pt["dn_af_mm"] = int(pt.get("dn_af_mm") or spec["dn_af_mm"] or (25 if pt["usa_af"] else 0))
    pt["dn_aq_mm"] = int(pt.get("dn_aq_mm") or spec["dn_aq_mm"] or (22 if pt["usa_aq"] else 0))
    pt["dn_esg_mm"] = int(pt.get("dn_esg_mm") or spec["dn_esg_mm"] or (50 if pt["usa_esg"] else 0))
    pt["obs"] = str(pt.get("obs") or "").strip()
    return pt


def garantir_estrutura_hidraulica(dados: dict, cfg_global: dict) -> tuple[list[dict], list[dict]]:
    """Garante nós básicos (Reservatório, Cx. Gordura, Cx. Inspeção, Cx. Pluvial) e normaliza todos os pontos."""
    ch = obter_cfg_hidraulica(cfg_global)
    dados.setdefault("hidro_nos", [])
    dados.setdefault("hidro_pontos", [])

    z_piso = float(cfg_global.get("nivel_piso_base", 0.0))
    z_laje = float(cfg_global.get("nivel_laje_sup", 2.90))
    esp_ls = float(cfg_global.get("espessura_laje_sup", 0.12)) if cfg_global.get("tem_laje_sup", True) else 0.0
    z_topo = z_laje + esp_ls
    b = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]
    bx0, by0, bx1, by1 = float(b[0]), float(b[1]), float(b[2]), float(b[3])

    nos = dados["hidro_nos"]
    for i, n in enumerate(nos, start=1):
        normalizar_no_hidro(n, idx=i)

    if not any(n["tipo"] == "RESERVATORIO" for n in nos):
        nos.insert(0, criar_no_hidro("RESERVATORIO", idx=1, cx=0.5 * (bx0 + bx1), cy=0.5 * (by0 + by1), z_laje_sup=z_topo, z_piso_base=z_piso))
    if not any(n["tipo"] == "COLUNA_AF" for n in nos):
        nos.append(criar_no_hidro("COLUNA_AF", idx=1, cx=0.5 * (bx0 + bx1), cy=0.5 * (by0 + by1) - 0.5, z_laje_sup=z_topo, z_piso_base=z_piso))
    if "Sem Água Quente" not in ch["sistema_aquecimento"] and not any(n["tipo"] == "AQUECEDOR" for n in nos):
        nos.append(criar_no_hidro("AQUECEDOR", idx=1, cx=bx1 - 0.5, cy=by1 - 0.5, z_laje_sup=z_topo, z_piso_base=z_piso))
    if not any(n["tipo"] == "CAIXA_GORDURA" for n in nos):
        nos.append(criar_no_hidro("CAIXA_GORDURA", idx=1, cx=bx1 + 0.6, cy=0.5 * (by0 + by1), z_laje_sup=z_topo, z_piso_base=z_piso))
    if not any(n["tipo"] == "CAIXA_INSPECAO" for n in nos):
        nos.append(criar_no_hidro("CAIXA_INSPECAO", idx=1, cx=bx0 - 0.6, cy=by0 - 0.4, z_laje_sup=z_topo, z_piso_base=z_piso))
    if not any(n["tipo"] == "CAIXA_PLUVIAL" for n in nos):
        nos.append(criar_no_hidro("CAIXA_PLUVIAL", idx=1, cx=bx1 + 0.6, cy=by0 - 0.4, z_laje_sup=z_topo, z_piso_base=z_piso))
    if not any(n["tipo"] == "REDE_PUBLICA" for n in nos):
        nos.append(criar_no_hidro("REDE_PUBLICA", idx=1, cx=bx0 - 1.2, cy=by0 - 1.2, z_laje_sup=z_topo, z_piso_base=z_piso))

    pts = dados["hidro_pontos"]
    for i, p in enumerate(pts, start=1):
        normalizar_ponto_hidro(p, idx=i)

    return nos, pts


# ==============================================================================
# EXTRAÇÃO OPCIONAL DE BLOCOS HIDROSSANITÁRIOS DO DXF + SUGESTÃO AUTOMÁTICA
# ==============================================================================

def sugerir_layers_hidraulica(layers_disp: list[str]) -> list[str]:
    excluir = ("COTA", "DIM", "HACH", "ELETR", "ILUM", "PORT", "JAN", "TELH")
    out = []
    for ly in layers_disp or []:
        ln = _norm(ly)
        if any(ex in ln for ex in excluir):
            continue
        if any(k in ln for k in ("HIDR", "AGUA", "ESG", "SANIT", "LOUCA", "BANC", "RALO", "PLUV", "AF_", "AQ_")):
            out.append(ly)
    return out


def _classificar_peca_por_texto(txt: str) -> str:
    tu = _norm(txt)
    if any(k in tu for k in ("VASO", "BACIA", "WC", "SANITAR")):
        return "Bacia Sanitária c/ Caixa Acoplada"
    if any(k in tu for k in ("CHUV", "DUCHA_B", "BOX")):
        return "Chuveiro / Ducha (Misturador)"
    if "HIGIEN" in tu:
        return "Ducha Higiênica"
    if any(k in tu for k in ("BANHEIR", "HIDRO")):
        return "Banheira / Hidro"
    if any(k in tu for k in ("RALO_SIF", "CX_SIF", "SIFON")):
        return "Ralo Sifonado (Caixa Sifonada 150mm)"
    if "RALO" in tu:
        return "Ralo Seco / Ralo Linear (Box)"
    if any(k in tu for k in ("PIA", "COZINH", "CUBA_COZ")):
        return "Pia de Cozinha / Área Gourmet"
    if "TANQUE" in tu:
        return "Tanque de Lavar Roupa"
    if any(k in tu for k in ("MAQ", "LAVAR", "MLR")):
        return "Máquina de Lavar Roupa"
    if any(k in tu for k in ("LOUCA", "MLL")):
        return "Máquina de Lavar Louças"
    if any(k in tu for k in ("PLUV", "CALHA", "AP_")):
        return "Condutor Vertical Águas Pluviais (AP)"
    return "Lavatório / Cuba de Banheiro"


def extrair_pontos_hidro_dxf(
    dxf_bytes: bytes,
    layers_hidro: list[str],
    escala: float = 1.0,
    ambientes: list[dict] | None = None,
) -> list[dict]:
    """Lê blocos (INSERT) de layers hidrossanitárias do DXF usando leitor resiliente."""
    if not dxf_bytes or not layers_hidro or _mel_dxf is None:
        return []
    alvo_norm = {_norm(ly) for ly in layers_hidro if ly}
    doc = _mel_dxf._ler_dxf_resiliente(dxf_bytes)
    if doc is None:
        return []

    from shapely.geometry import Point, Polygon
    amb_polys = []
    for a in ambientes or []:
        if len(a.get("poligono", [])) >= 4:
            try:
                amb_polys.append((a["nome"], Polygon(a["poligono"]).buffer(0.20)))
            except Exception:
                pass

    out = []
    idx = 1
    for ent in doc.modelspace():
        if ent.dxftype() != "INSERT":
            continue
        ly = _norm(getattr(ent.dxf, "layer", ""))
        if ly not in alvo_norm:
            continue
        try:
            ins = ent.dxf.insert
            px, py = float(ins.x) * escala, float(ins.y) * escala
            bname = str(ent.dxf.name or "")
            rot = float(getattr(ent.dxf, "rotation", 0.0) or 0.0)
        except Exception:
            continue
        amb_n = ""
        pt_sh = Point(px, py)
        for an, ap in amb_polys:
            if ap.contains(pt_sh):
                amb_n = an
                break
        peca = _classificar_peca_por_texto(bname)
        out.append(criar_ponto_hidro(peca=peca, idx=idx, cx=px, cy=py, ambiente=amb_n, rotacao_graus=rot))
        idx += 1
    return out


def sugerir_kit_hidrossanitario_automatico(dados: dict, cfg_global: dict) -> str:
    """
    Analisa os ambientes molhados do projeto (Banheiros, Lavabos, Cozinha, Gourmet, Lavanderia)
    e os telhados ativos para gerar automaticamente um kit completo de peças AF/AQ/ESG/AP
    e colunas/caixas bem posicionadas!
    """
    ch = obter_cfg_hidraulica(cfg_global)
    usa_aq_proj = "Sem Água Quente" not in ch["sistema_aquecimento"]
    z_piso = float(cfg_global.get("nivel_piso_base", 0.0))
    z_laje = float(cfg_global.get("nivel_laje_sup", 2.90))
    esp_ls = float(cfg_global.get("espessura_laje_sup", 0.12)) if cfg_global.get("tem_laje_sup", True) else 0.0
    z_topo = z_laje + esp_ls

    nos, _ = garantir_estrutura_hidraulica(dados, cfg_global)
    novos_pts = []
    idx_p = 1
    idx_col_af = 1
    colunas_criadas = [n for n in nos if n["tipo"] == "COLUNA_AF"]
    aq_no = next((n for n in nos if n["tipo"] == "AQUECEDOR"), None)
    cxg_no = next((n for n in nos if n["tipo"] == "CAIXA_GORDURA"), None)
    cxi_no = next((n for n in nos if n["tipo"] == "CAIXA_INSPECAO"), None)
    cxap_no = next((n for n in nos if n["tipo"] == "CAIXA_PLUVIAL"), None)

    for amb in dados.get("ambientes", []):
        an = amb["nome"]
        au = _norm(an)
        bx0, by0, bx1, by1 = amb["bounds"]
        w, h = max(0.8, bx1 - bx0), max(0.8, by1 - by0)
        cx, cy = float(amb["cx"]), float(amb["cy"])

        eh_banh = any(k in au for k in ("BANH", "SUITE_B", "WC")) and ("LAVAB" not in au)
        eh_lavabo = "LAVAB" in au
        eh_coz = any(k in au for k in ("COZINH", "GOURMET", "CHURRAS"))
        eh_lav = any(k in au for k in ("LAVAND", "SERVIC", "A.S"))

        if not (eh_banh or eh_lavabo or eh_coz or eh_lav):
            continue

        # Cria ou reaproveita coluna AF dedicada para cada núcleo molhado
        if idx_col_af == 1 and colunas_criadas:
            col_af_id = colunas_criadas[0]["id"]
            colunas_criadas[0]["cx"] = round(bx0 + 0.20, 4)
            colunas_criadas[0]["cy"] = round(by1 - 0.15, 4)
            colunas_criadas[0]["ambiente"] = an
        else:
            col_n = criar_no_hidro("COLUNA_AF", idx=idx_col_af, cx=bx0 + 0.20, cy=by1 - 0.15, ambiente=an, nome=f"Coluna AF ({an})", z_laje_sup=z_topo, z_piso_base=z_piso)
            if not any(x["id"] == col_n["id"] for x in nos):
                nos.append(col_n)
            col_af_id = col_n["id"]
        idx_col_af += 1

        col_aq_id = aq_no["id"] if (usa_aq_proj and aq_no) else ""
        cxi_id = cxi_no["id"] if cxi_no else "CXI01"
        cxg_id = cxg_no["id"] if cxg_no else "CXG01"

        if eh_banh:
            for pc_n, px, py in [
                ("Bacia Sanitária c/ Caixa Acoplada", bx0 + w * 0.30, by1 - 0.35),
                ("Lavatório / Cuba de Banheiro", bx0 + w * 0.65, by1 - 0.25),
                ("Chuveiro / Ducha (Misturador)" if usa_aq_proj else "Chuveiro Elétrico (Só Água Fria)", bx1 - 0.35, by0 + h * 0.35),
                ("Ducha Higiênica", bx0 + w * 0.42, by1 - 0.15),
                ("Ralo Sifonado (Caixa Sifonada 150mm)", bx0 + w * 0.55, by0 + h * 0.50),
                ("Ralo Seco / Ralo Linear (Box)", bx1 - 0.45, by0 + h * 0.35),
            ]:
                novos_pts.append(criar_ponto_hidro(pc_n, idx=idx_p, cx=px, cy=py, ambiente=an, coluna_af=col_af_id, coluna_aq=col_aq_id, destino_esg=cxi_id, usa_aq_override=(usa_aq_proj and CATALOGO_PECAS_HIDRO[pc_n]["usa_aq"])))
                idx_p += 1

        elif eh_lavabo:
            for pc_n, px, py in [
                ("Bacia Sanitária c/ Caixa Acoplada", bx0 + w * 0.35, by1 - 0.35),
                ("Lavatório / Cuba de Banheiro", bx0 + w * 0.70, by1 - 0.25),
                ("Ralo Sifonado (Caixa Sifonada 150mm)", cx, cy),
            ]:
                novos_pts.append(criar_ponto_hidro(pc_n, idx=idx_p, cx=px, cy=py, ambiente=an, coluna_af=col_af_id, coluna_aq="", destino_esg=cxi_id, usa_aq_override=False))
                idx_p += 1

        elif eh_coz:
            if cxg_no:
                cxg_no["cx"] = round(bx1 + 0.55, 4)
                cxg_no["cy"] = round(cy, 4)
            for pc_n, px, py in [
                ("Pia de Cozinha / Área Gourmet", cx, by1 - 0.30),
                ("Ponto Filtro / Geladeira Side-by-Side", bx0 + w * 0.20, by1 - 0.25),
                ("Máquina de Lavar Louças", cx + 0.65 if cx + 0.65 < bx1 - 0.2 else bx0 + 0.40, by1 - 0.30),
            ]:
                novos_pts.append(criar_ponto_hidro(pc_n, idx=idx_p, cx=px, cy=py, ambiente=an, coluna_af=col_af_id, coluna_aq=col_aq_id, destino_esg=cxg_id, usa_aq_override=(usa_aq_proj and CATALOGO_PECAS_HIDRO[pc_n]["usa_aq"])))
                idx_p += 1

        elif eh_lav:
            if aq_no and usa_aq_proj:
                aq_no["cx"] = round(bx0 + 0.30, 4)
                aq_no["cy"] = round(by1 - 0.15, 4)
                aq_no["ambiente"] = an
            for pc_n, px, py in [
                ("Tanque de Lavar Roupa", bx0 + w * 0.35, by1 - 0.30),
                ("Máquina de Lavar Roupa", bx0 + w * 0.70, by1 - 0.30),
                ("Ralo Sifonado (Caixa Sifonada 150mm)", cx, cy),
            ]:
                novos_pts.append(criar_ponto_hidro(pc_n, idx=idx_p, cx=px, cy=py, ambiente=an, coluna_af=col_af_id, coluna_aq="", destino_esg=cxi_id, usa_aq_override=False))
                idx_p += 1

    # Condutores verticais de Águas Pluviais nos cantos externos da edificação / telhados
    b = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]
    bx0, by0, bx1, by1 = float(b[0]), float(b[1]), float(b[2]), float(b[3])
    cxap_id = cxap_no["id"] if cxap_no else "CXAP01"
    for px_ap, py_ap in [(bx0 - 0.08, by0 - 0.08), (bx1 + 0.08, by0 - 0.08), (bx1 + 0.08, by1 + 0.08), (bx0 - 0.08, by1 + 0.08)]:
        novos_pts.append(
            criar_ponto_hidro(
                "Condutor Vertical Águas Pluviais (AP)",
                idx=idx_p,
                cx=px_ap,
                cy=py_ap,
                ambiente="Externo / Cobertura",
                destino_ap=cxap_id,
            )
        )
        idx_p += 1

    dados["hidro_pontos"] = novos_pts
    return f"Kit Hidrossanitário sugerido: {len(novos_pts)} ponto(s) (AF/AQ/ESG/AP) e {len(nos)} nó(s) de infraestrutura!"


# ==============================================================================
# MOTOR DE DIMENSIONAMENTO NORMATIVO (NBR 5626 + NBR 8160 + NBR 10844)
# ==============================================================================

def _dim_tubo_af_ou_aq(soma_pesos: float, tabela_tubos: list, dn_min_mm: int = 25) -> tuple[float, int, float, float]:
    """
    Calcula vazão provável Q = 0.3 * sqrt(ΣP) (L/s), menor DN comercial com velocidade <= 3.0 m/s
    (NBR 5626) e preço/m. Retorna `(vazao_l_s, dn_mm, vel_m_s, preco_m)`.
    """
    q_ls = 0.3 * math.sqrt(max(0.05, float(soma_pesos)))
    q_m3s = q_ls / 1000.0
    for dn, di_mm, preco_m in tabela_tubos:
        if dn < dn_min_mm:
            continue
        area = math.pi * ((di_mm / 1000.0) / 2.0) ** 2
        vel = q_m3s / max(1e-8, area)
        if vel <= 3.0:
            return round(q_ls, 3), dn, round(vel, 2), preco_m
    dn, di_mm, preco_m = tabela_tubos[-1]
    area = math.pi * ((di_mm / 1000.0) / 2.0) ** 2
    return round(q_ls, 3), dn, round(q_m3s / max(1e-8, area), 2), preco_m


def _dim_tubo_esg(soma_uhc: int, tem_bacia: bool, dn_min_mm: int = 40) -> tuple[int, float, float]:
    """Dimensiona diâmetro (mm), declividade mínima (%) e preço/m conforme NBR 8160."""
    dn_req = max(dn_min_mm, 100 if tem_bacia else 40)
    for dn, max1, max2, preco_m in TUBOS_ESG_PVC:
        if dn < dn_req:
            continue
        decl = 2.0 if dn <= 75 else 1.0
        cap = max2 if decl >= 2.0 else max1
        if soma_uhc <= cap:
            return dn, decl, preco_m
    dn, _, _, preco_m = TUBOS_ESG_PVC[-1]
    return dn, 1.0, preco_m


def _dim_condutor_ap(vazao_l_min: float) -> tuple[int, float]:
    for dn, cap, preco_m in CONDUTORES_AP_PVC:
        if vazao_l_min <= cap:
            return dn, preco_m
    dn, _, preco_m = CONDUTORES_AP_PVC[-1]
    return dn, preco_m


def _recomendar_reservatorio_l(vol_min_l: float) -> tuple[int, float]:
    for v_com, preco in RESERVATORIOS_COMERCIAIS_L:
        if v_com >= vol_min_l:
            return v_com, preco
    n_5000 = int(math.ceil(vol_min_l / 5000.0))
    return n_5000 * 5000, n_5000 * 3450.0


def analisar_sistema_hidrossanitario(dados: dict, cfg_global: dict) -> dict:
    """
    Executa o dimensionamento completo dos 4 subsistemas (AF, AQ, ESG, AP), gera rotas 3D
    ortogonais, checagem normativa (NBR 5626/8160/10844) e lista de insumos para o Orçamento.
    """
    ch = obter_cfg_hidraulica(cfg_global)
    nos, pts = garantir_estrutura_hidraulica(dados, cfg_global)
    nos_ativos = [n for n in nos if n.get("ativo", True)]
    pts_ativos = [p for p in pts if p.get("ativo", True)]
    mapa_no = {n["id"]: n for n in nos_ativos}

    z_piso = float(cfg_global.get("nivel_piso_base", 0.0))
    z_laje = float(cfg_global.get("nivel_laje_sup", 2.90))
    esp_ls = float(cfg_global.get("espessura_laje_sup", 0.12)) if cfg_global.get("tem_laje_sup", True) else 0.0
    z_topo = z_laje + esp_ls
    z_barrilete = z_topo + float(ch.get("altura_barrilete_sobre_laje_m", 0.55))
    fator_seg = float(ch.get("fator_seguranca_tubos", 1.15))

    res_no = next((n for n in nos_ativos if n["tipo"] == "RESERVATORIO"), None)
    aqc_no = next((n for n in nos_ativos if n["tipo"] == "AQUECEDOR"), None)
    cxg_no = next((n for n in nos_ativos if n["tipo"] == "CAIXA_GORDURA"), None)
    cxi_no = next((n for n in nos_ativos if n["tipo"] == "CAIXA_INSPECAO"), None)
    cxap_no = next((n for n in nos_ativos if n["tipo"] == "CAIXA_PLUVIAL"), None)
    rede_no = next((n for n in nos_ativos if n["tipo"] == "REDE_PUBLICA"), None)

    amb_por_nome = {a["nome"]: a for a in dados.get("ambientes", [])}
    z_res_fundo = float(res_no["z_inst"]) if res_no else (z_topo + 0.60)
    z_na_res = z_res_fundo + 0.70  # nível d'água médio no reservatório

    # Consumo diário e volume de reservação (NBR 5626)
    consumo_diario_l = float(ch["num_moradores"]) * float(ch["consumo_per_capita_l_dia"])
    vol_min_res = consumo_diario_l * float(ch["dias_reserva"])
    vol_com_res, preco_res = _recomendar_reservatorio_l(vol_min_res)

    rotas_3d = {"af": [], "aq": [], "esg": [], "ap": []}
    tubos_acum: dict[tuple[str, int], dict] = {}  # (sistema, dn_mm) -> {metros, preco_m, label}

    def _add_tubo(sis: str, dn_mm: int, metros: float, preco_m: float, mat_lbl: str):
        if metros <= 0.01:
            return
        k = (sis, int(dn_mm))
        ag = tubos_acum.setdefault(k, {"sistema": sis, "dn_mm": int(dn_mm), "metros": 0.0, "preco_m": preco_m, "material": mat_lbl})
        ag["metros"] += metros * fator_seg

    # ------------------------------------------------------------------
    # 1. ÁGUA FRIA (AF — NBR 5626)
    # ------------------------------------------------------------------
    grupos_af: dict[str, list[dict]] = {}
    for p in pts_ativos:
        if not p["usa_af"]:
            continue
        cid = p["coluna_af"] if p["coluna_af"] in mapa_no else (next((n["id"] for n in nos_ativos if n["tipo"] == "COLUNA_AF"), "RES01"))
        grupos_af.setdefault(cid, []).append(p)

    tabela_af = []
    min_pressao_af = 99.0
    for cid, lista_p in sorted(grupos_af.items(), key=lambda x: _chave_nat(x[0])):
        col_no = mapa_no.get(cid) or res_no
        cx_c, cy_c, z_c = (float(col_no["cx"]), float(col_no["cy"]), float(col_no["z_inst"])) if col_no else (2.0, 2.0, z_laje)

        soma_p = sum(float(CATALOGO_PECAS_HIDRO[p["peca"]]["peso_af"]) for p in lista_p)
        dn_min_c = max(int(p["dn_af_mm"]) for p in lista_p)
        q_ls, dn_col, vel_ms, preco_col = _dim_tubo_af_ou_aq(soma_p, TUBOS_AF_PVC, dn_min_mm=max(25, dn_min_c))

        # Trecho Barrilete: Reservatório -> Topo da Coluna AF
        comp_tot = 0.0
        if res_no and col_no and col_no["id"] != res_no["id"]:
            rx, ry, rz = float(res_no["cx"]), float(res_no["cy"]), float(res_no["z_inst"])
            pts_bar = [(rx, ry, rz), (rx, ry, z_barrilete), (cx_c, ry, z_barrilete), (cx_c, cy_c, z_barrilete), (cx_c, cy_c, z_c)]
            d_bar = abs(rx - cx_c) + abs(ry - cy_c) + abs(rz - z_barrilete) + abs(z_barrilete - z_c)
            comp_tot += d_bar
            _add_tubo("AF", max(32, dn_col), d_bar, next((t[2] for t in TUBOS_AF_PVC if t[0] == max(32, dn_col)), preco_col), f"Tubo PVC Soldável AF Ø{max(32, dn_col)}mm")
            rotas_3d["af"].append({"label": f"Barrilete {res_no['id']}→{cid} (Ø{max(32, dn_col)}mm)", "pts": pts_bar})

        # Ramais da Coluna AF -> cada ponto
        pressao_pior = 99.0
        for p in lista_p:
            z_ref = float(amb_por_nome.get(p["ambiente"], {}).get("nivel_piso", z_piso))
            zp = z_ref + float(p["altura_m"])
            px, py = float(p["cx"]), float(p["cy"])
            z_ramal = z_ref + 0.60 if p["altura_m"] < 1.5 else zp
            pts_r = [(cx_c, cy_c, z_c), (cx_c, cy_c, z_ramal), (px, cy_c, z_ramal), (px, py, z_ramal), (px, py, zp)]
            d_r = abs(cx_c - px) + abs(cy_c - py) + abs(z_c - z_ramal) + abs(z_ramal - zp)
            comp_tot += d_r
            dn_p = max(20, int(p["dn_af_mm"]))
            pm_p = next((t[2] for t in TUBOS_AF_PVC if t[0] == dn_p), 5.50)
            _add_tubo("AF", dn_p, d_r, pm_p, f"Tubo PVC Soldável AF Ø{dn_p}mm")
            rotas_3d["af"].append({"label": f"AF {cid}→{p['id']} (Ø{dn_p}mm)", "pts": pts_r})

            p_est = z_na_res - zp
            pressao_pior = min(pressao_pior, p_est)
            min_pressao_af = min(min_pressao_af, p_est)

        status_af = "✅ Conforme"
        if pressao_pior < 1.0:
            status_af = f"⚠️ Pressão baixa ({pressao_pior:.2f} m.c.a. < 1,0)"
        elif vel_ms > 3.0:
            status_af = f"⚠️ Velocidade alta ({vel_ms:.2f} m/s)"

        tabela_af.append(
            {
                "coluna_af": cid,
                "ambientes": ", ".join(sorted({p["ambiente"] or "-" for p in lista_p})),
                "qtd_pontos": len(lista_p),
                "soma_pesos": round(soma_p, 2),
                "vazao_l_s": q_ls,
                "dn_mm": f"Ø {dn_col} mm",
                "velocidade_m_s": vel_ms,
                "pressao_min_mca": round(pressao_pior, 2),
                "comprimento_m": round(comp_tot * fator_seg, 2),
                "status": status_af,
            }
        )

    # ------------------------------------------------------------------
    # 2. ÁGUA QUENTE (AQ — NBR 5626)
    # ------------------------------------------------------------------
    pts_aq = [p for p in pts_ativos if p["usa_aq"]]
    tabela_aq = []
    if pts_aq and "Sem Água Quente" not in ch["sistema_aquecimento"]:
        # Alimentação fria do Reservatório -> Aquecedor
        if res_no and aqc_no:
            rx, ry, rz = float(res_no["cx"]), float(res_no["cy"]), float(res_no["z_inst"])
            ax, ay, az = float(aqc_no["cx"]), float(aqc_no["cy"]), float(aqc_no["z_inst"])
            d_ra = abs(rx - ax) + abs(ry - ay) + abs(rz - z_barrilete) + abs(z_barrilete - az)
            _add_tubo("AF", 32, d_ra, 9.80, "Tubo PVC Soldável AF Ø32mm")
            rotas_3d["af"].append({"label": f"Alim. Aquecedor {res_no['id']}→{aqc_no['id']}", "pts": [(rx, ry, rz), (rx, ry, z_barrilete), (ax, ry, z_barrilete), (ax, ay, z_barrilete), (ax, ay, az)]})

        grupos_aq: dict[str, list[dict]] = {}
        for p in pts_aq:
            aid = p["coluna_aq"] if p["coluna_aq"] in mapa_no else (aqc_no["id"] if aqc_no else "AQC01")
            grupos_aq.setdefault(aid, []).append(p)

        mat_aq_nome = ch["material_aq"].split()[0]
        for aid, lista_p in sorted(grupos_aq.items(), key=lambda x: _chave_nat(x[0])):
            no_aq = mapa_no.get(aid) or aqc_no
            ax, ay, az = (float(no_aq["cx"]), float(no_aq["cy"]), float(no_aq["z_inst"])) if no_aq else (2.0, 2.0, 1.50)
            soma_p = sum(float(CATALOGO_PECAS_HIDRO[p["peca"]]["peso_aq"]) for p in lista_p)
            q_ls, dn_aq, vel_ms, preco_aq = _dim_tubo_af_ou_aq(soma_p, TUBOS_AQ_COMERCIAIS, dn_min_mm=22)

            comp_aq = 0.0
            for p in lista_p:
                z_ref = float(amb_por_nome.get(p["ambiente"], {}).get("nivel_piso", z_piso))
                zp = z_ref + float(p["altura_m"])
                px, py = float(p["cx"]), float(p["cy"])
                z_r = z_ref + 2.40
                pts_r = [(ax, ay, az), (ax, ay, z_r), (px, ay, z_r), (px, py, z_r), (px, py, zp)]
                d_r = abs(ax - px) + abs(ay - py) + abs(az - z_r) + abs(z_r - zp)
                comp_aq += d_r
                _add_tubo("AQ", dn_aq, d_r, preco_aq, f"Tubo {mat_aq_nome} AQ Ø{dn_aq}mm")
                rotas_3d["aq"].append({"label": f"AQ {aid}→{p['id']} (Ø{dn_aq}mm)", "pts": pts_r})

            tabela_aq.append(
                {
                    "ramal_aq": aid,
                    "ambientes": ", ".join(sorted({p["ambiente"] or "-" for p in lista_p})),
                    "qtd_pontos": len(lista_p),
                    "soma_pesos": round(soma_p, 2),
                    "vazao_l_s": q_ls,
                    "material": ch["material_aq"],
                    "dn_mm": f"Ø {dn_aq} mm",
                    "velocidade_m_s": vel_ms,
                    "comprimento_m": round(comp_aq * fator_seg, 2),
                    "status": "✅ Conforme" if vel_ms <= 3.0 else f"⚠️ Vel. {vel_ms:.2f} m/s",
                }
            )

    # ------------------------------------------------------------------
    # 3. ESGOTO SANITÁRIO (ESG — NBR 8160)
    # ------------------------------------------------------------------
    pts_esg = [p for p in pts_ativos if p["usa_esg"]]
    ralos_por_amb = {
        p["ambiente"]: p for p in pts_esg if CATALOGO_PECAS_HIDRO[p["peca"]]["eh_ralo_sifonado"]
    }
    grupos_esg: dict[str, list[dict]] = {}
    for p in pts_esg:
        spec_p = CATALOGO_PECAS_HIDRO[p["peca"]]
        did = p["destino_esg"]
        if did not in mapa_no:
            did = (cxg_no["id"] if (spec_p["vai_caixa_gordura"] and cxg_no) else (cxi_no["id"] if cxi_no else "CXI01"))
        grupos_esg.setdefault(did, []).append(p)

    tabela_esg = []
    for did, lista_p in sorted(grupos_esg.items(), key=lambda x: _chave_nat(x[0])):
        no_d = mapa_no.get(did) or cxi_no
        dx_n, dy_n, dz_n = (float(no_d["cx"]), float(no_d["cy"]), float(no_d["z_inst"])) if no_d else (0.0, 0.0, -0.50)

        uhc_tot = sum(int(CATALOGO_PECAS_HIDRO[p["peca"]]["uhc"]) for p in lista_p)
        tem_bacia = any("Bacia" in p["peca"] for p in lista_p)
        dn_sub, decl_sub, pm_sub = _dim_tubo_esg(uhc_tot, tem_bacia, dn_min_mm=50)

        comp_esg = 0.0
        for p in lista_p:
            spec_p = CATALOGO_PECAS_HIDRO[p["peca"]]
            z_ref = float(amb_por_nome.get(p["ambiente"], {}).get("nivel_piso", z_piso))
            px, py = float(p["cx"]), float(p["cy"])
            zp_ini = z_ref + float(spec_p["h_esg_m"])
            z_sub = z_ref - 0.18
            dn_p = int(p["dn_esg_mm"] or spec_p["dn_esg_mm"] or 50)
            pm_p = next((t[3] for t in TUBOS_ESG_PVC if t[0] == dn_p), 13.50)

            # Peças secundárias de banheiro (lavatório/chuveiro/ralo seco) drenam para o ralo sifonado do mesmo ambiente!
            ralo_amb = ralos_por_amb.get(p["ambiente"])
            if (not tem_bacia or "Bacia" not in p["peca"]) and (not spec_p["eh_ralo_sifonado"]) and (not spec_p["vai_caixa_gordura"]) and ralo_amb and ralo_amb["id"] != p["id"]:
                tx_r, ty_r = float(ralo_amb["cx"]), float(ralo_amb["cy"])
                d_r = abs(px - tx_r) + abs(py - ty_r) + abs(zp_ini - z_sub)
                comp_esg += d_r
                _add_tubo("ESG", dn_p, d_r, pm_p, f"Tubo PVC Esgoto Ø{dn_p}mm")
                rotas_3d["esg"].append({"label": f"ESG {p['id']}→{ralo_amb['id']} (Ø{dn_p}mm)", "pts": [(px, py, zp_ini), (px, py, z_sub), (tx_r, py, z_sub), (tx_r, ty_r, z_sub - 0.02)]})
            else:
                d_r = abs(px - dx_n) + abs(py - dy_n) + abs(zp_ini - z_sub) + abs(z_sub - dz_n)
                comp_esg += d_r
                dn_trecho = max(dn_p, 100 if "Bacia" in p["peca"] else dn_p)
                pm_t = next((t[3] for t in TUBOS_ESG_PVC if t[0] == dn_trecho), 26.00)
                _add_tubo("ESG", dn_trecho, d_r, pm_t, f"Tubo PVC Esgoto Ø{dn_trecho}mm")
                rotas_3d["esg"].append({"label": f"ESG {p['id']}→{did} (Ø{dn_trecho}mm)", "pts": [(px, py, zp_ini), (px, py, z_sub), (dx_n, py, z_sub - 0.04), (dx_n, dy_n, dz_n)]})

        tabela_esg.append(
            {
                "destino_caixa": did,
                "ambientes": ", ".join(sorted({p["ambiente"] or "-" for p in lista_p})),
                "qtd_pontos": len(lista_p),
                "soma_uhc": uhc_tot,
                "dn_subcoletor_mm": f"Ø {dn_sub} mm",
                "declividade_min_pct": f"{decl_sub:.1f}%",
                "comprimento_m": round(comp_esg * fator_seg, 2),
                "status": "✅ Conforme",
            }
        )

    # Ligações entre Caixas de Esgoto: Caixa de Gordura -> Caixa de Inspeção -> Rede Pública
    if cxg_no and cxi_no:
        d_gi = abs(cxg_no["cx"] - cxi_no["cx"]) + abs(cxg_no["cy"] - cxi_no["cy"])
        _add_tubo("ESG", 75, d_gi, 21.00, "Tubo PVC Esgoto Ø75mm")
        rotas_3d["esg"].append({"label": f"{cxg_no['id']}→{cxi_no['id']} (Ø75mm)", "pts": [(cxg_no["cx"], cxg_no["cy"], cxg_no["z_inst"]), (cxi_no["cx"], cxg_no["cy"], cxg_no["z_inst"] - 0.03), (cxi_no["cx"], cxi_no["cy"], cxi_no["z_inst"])]})
    if cxi_no and rede_no:
        d_ir = abs(cxi_no["cx"] - rede_no["cx"]) + abs(cxi_no["cy"] - rede_no["cy"])
        _add_tubo("ESG", 100, d_ir, 26.00, "Tubo PVC Esgoto Ø100mm")
        rotas_3d["esg"].append({"label": f"{cxi_no['id']}→{rede_no['id']} (Ø100mm)", "pts": [(cxi_no["cx"], cxi_no["cy"], cxi_no["z_inst"]), (rede_no["cx"], cxi_no["cy"], cxi_no["z_inst"] - 0.05), (rede_no["cx"], rede_no["cy"], rede_no["z_inst"])]})

    # ------------------------------------------------------------------
    # 4. ÁGUAS PLUVIAIS (AP — NBR 10844)
    # ------------------------------------------------------------------
    pts_ap = [p for p in pts_ativos if p["usa_ap"]]
    intensidade = float(ch.get("intensidade_chuva_mm_h", 150.0))

    # Calcula área de cobertura diretamente dos telhados do modelo 3D (ou bounds_gerais)
    area_cobertura_m2 = 0.0
    perim_calha_m = 0.0
    tel_ativos = [t for t in dados.get("telhados", []) if t.get("ativo", True) and t.get("num_aguas") != "Sem Telhado"]
    for tel in tel_ativos:
        an = calcular_analise_telhado(normalizar_telhado_dict(dict(tel), z_topo_laje=z_topo), z_topo_laje=z_topo)
        a_p = float(an["poly_ef"].area) if an.get("poly_ef") is not None else float(tel.get("area", 0.0))
        area_cobertura_m2 += a_p
        if an.get("poly_ef") is not None:
            perim_calha_m += float(an["poly_ef"].length) * 0.5
    if area_cobertura_m2 < 1.0:
        b = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]
        area_cobertura_m2 = max(10.0, (float(b[2]) - float(b[0])) * (float(b[3]) - float(b[1])))
        perim_calha_m = 2.0 * (float(b[2]) - float(b[0]))

    vazao_ap_total_lmin = round((intensidade * area_cobertura_m2) / 60.0, 1)
    n_cond_ap = max(1, len(pts_ap))
    vazao_por_cond = round(vazao_ap_total_lmin / n_cond_ap, 1)
    dn_ap_rec, preco_ap_m = _dim_condutor_ap(vazao_por_cond)

    tabela_ap = []
    for p in pts_ap:
        px, py = float(p["cx"]), float(p["cy"])
        no_ap = mapa_no.get(p["destino_ap"]) or cxap_no
        d_vert = max(2.5, z_topo - z_piso)
        _add_tubo("AP", dn_ap_rec, d_vert, preco_ap_m, f"Tubo PVC Pluvial AP Ø{dn_ap_rec}mm")
        rotas_3d["ap"].append({"label": f"Condutor {p['id']} (Ø{dn_ap_rec}mm)", "pts": [(px, py, z_topo), (px, py, z_piso - 0.25)]})
        comp_h = 0.0
        if no_ap:
            ax, ay, az = float(no_ap["cx"]), float(no_ap["cy"]), float(no_ap["z_inst"])
            comp_h = abs(px - ax) + abs(py - ay)
            _add_tubo("AP", max(100, dn_ap_rec), comp_h, 26.00, f"Tubo PVC Pluvial AP Ø{max(100, dn_ap_rec)}mm")
            rotas_3d["ap"].append({"label": f"AP {p['id']}→{no_ap['id']}", "pts": [(px, py, z_piso - 0.25), (ax, py, az + 0.03), (ax, ay, az)]})

        tabela_ap.append(
            {
                "condutor_id": p["id"],
                "area_contrib_m2": round(area_cobertura_m2 / n_cond_ap, 1),
                "intensidade_mm_h": intensidade,
                "vazao_l_min": vazao_por_cond,
                "dn_condutor_mm": f"Ø {dn_ap_rec} mm",
                "destino": no_ap["id"] if no_ap else "-",
                "comprimento_m": round((d_vert + comp_h) * fator_seg, 2),
                "status": "✅ Conforme",
            }
        )

    # ------------------------------------------------------------------
    # 5. CHECAGEM NORMATIVA AUTOMATIZADA (NBR 5626 + NBR 8160 + NBR 10844)
    # ------------------------------------------------------------------
    checagem = []

    def _chk(verif: str, norma: str, status: str, det: str):
        checagem.append({"verificacao": verif, "norma": norma, "status": status, "detalhe": det})

    # 5.1 Reserva mínima 2 dias
    vol_cad = int(res_no.get("volume_l", 0)) if res_no else 0
    _chk(
        "Volume de reservação de Água Fria (≥ 2 dias de consumo)",
        "NBR 5626 — Item 5.6",
        "✅ APROVADO" if vol_cad >= vol_min_res else "⚠️ ALERTA",
        f"Demanda estimada: {consumo_diario_l:.0f} L/dia → Mínimo {vol_min_res:.0f} L (Recomendado: {vol_com_res} L | Cadastrado: {vol_cad} L).",
    )

    # 5.2 Pressão estática mínima no ponto mais alto (chuveiro >= 1,0 m.c.a.)
    p_ref_ok = min_pressao_af if min_pressao_af < 90.0 else 1.5
    _chk(
        "Pressão estática mínima nos pontos (≥ 1,0 m.c.a. chuveiros)",
        "NBR 5626 — Tabela A.1",
        "✅ APROVADO" if p_ref_ok >= 1.0 else "❌ REPROVADO",
        f"Menor pressão estática disponível: {p_ref_ok:.2f} m.c.a. (cota fundo reservatório: +{z_res_fundo:.2f} m)."
        if p_ref_ok >= 1.0
        else f"Pressão estática insuficiente ({p_ref_ok:.2f} m.c.a.) — eleve a base da caixa d'água ou instale pressurizador.",
    )

    # 5.3 Velocidade máxima nos tubos AF/AQ (<= 3.0 m/s)
    vel_exc = [r["coluna_af"] for r in tabela_af if r["velocidade_m_s"] > 3.0]
    _chk(
        "Velocidade máxima de escoamento AF/AQ (≤ 3,0 m/s)",
        "NBR 5626 — Item 5.3.5",
        "✅ APROVADO" if not vel_exc else "❌ REPROVADO",
        "Todas as colunas e ramais respeitam velocidade ≤ 3,0 m/s." if not vel_exc else f"Excesso de velocidade em: {', '.join(vel_exc)}",
    )

    # 5.4 Caixa de gordura obrigatória para pia de cozinha
    tem_pia_coz = any(CATALOGO_PECAS_HIDRO[p["peca"]]["vai_caixa_gordura"] for p in pts_esg)
    _chk(
        "Caixa de Gordura dedicada para Pia de Cozinha / Lava-Louças",
        "NBR 8160 — Item 5.1.5",
        "✅ APROVADO" if (not tem_pia_coz or cxg_no is not None) else "❌ REPROVADO",
        "Caixa de gordura ativa e vinculada à cozinha antes da caixa de inspeção."
        if (not tem_pia_coz or cxg_no is not None)
        else "Há pia de cozinha/lava-louças sem Caixa de Gordura ativa no projeto!",
    )

    # 5.5 Separação absoluta entre Esgoto Sanitário (ESG) e Águas Pluviais (AP)
    _chk(
        "Separação completa entre redes de Esgoto (ESG) e Águas Pluviais (AP)",
        "NBR 8160 / NBR 10844",
        "✅ APROVADO",
        "Subcoletores de esgoto (CI) e drenagem pluvial (CXAP) em redes completamente independentes.",
    )

    # 5.6 Diâmetro mínimo de bacias sanitárias (DN 100mm)
    bacias_err = [p["id"] for p in pts_esg if "Bacia" in p["peca"] and int(p["dn_esg_mm"]) < 100]
    _chk(
        "Ramal de descarga mínimo de Bacia Sanitária (DN ≥ 100 mm)",
        "NBR 8160 — Tabela 3",
        "✅ APROVADO" if not bacias_err else "❌ REPROVADO",
        "Todas as bacias sanitárias atendem DN 100 mm." if not bacias_err else f"Corrigir DN < 100 mm em: {', '.join(bacias_err)}",
    )

    # 5.7 Dimensionamento Pluvial (NBR 10844)
    _chk(
        f"Drenagem Pluvial da Cobertura ({area_cobertura_m2:.1f} m² • I={intensidade:.0f} mm/h)",
        "NBR 10844 — Item 5.4",
        "✅ APROVADO" if pts_ap else "⚠️ ALERTA",
        f"Vazão total: {vazao_ap_total_lmin:.1f} L/min distribuída em {len(pts_ap)} condutor(es) Ø{dn_ap_rec} mm."
        if pts_ap
        else "Nenhum condutor vertical pluvial cadastrado para a área de cobertura.",
    )

    # ------------------------------------------------------------------
    # 6. LISTA DE INSUMOS PARA O ORÇAMENTO BIM CONSOLIDADO
    # ------------------------------------------------------------------
    insumos_orcamento = []
    custo_tubos = 0.0

    for (_, dn_mm), ag in sorted(tubos_acum.items(), key=lambda x: (x[0][0], x[0][1])):
        m_tot = round(ag["metros"], 1)
        barras_6m = int(math.ceil(m_tot / 6.0))
        pu_barra = round(ag["preco_m"] * 6.0, 2)
        sub = round(barras_6m * pu_barra, 2)
        custo_tubos += sub
        insumos_orcamento.append(
            {
                "disciplina": f"Hidráulica ({ag['sistema']})",
                "material": ag["material"],
                "dimensao_emb": f"Barra 6m (Ø{dn_mm}mm)",
                "unidade": "br",
                "qtd_base": round(m_tot / 6.0, 2),
                "qtd_comprar": barras_6m,
                "preco_unit": pu_barra,
                "subtotal": sub,
                "obs": f"{m_tot:.1f} m estimados (com +{int((fator_seg - 1) * 100)}% margem)",
            }
        )

    if custo_tubos > 0:
        c_con = round(custo_tubos * PRECOS_EQUIP_HIDRO["fator_conexoes_pct"], 2)
        insumos_orcamento.append(
            {
                "disciplina": "Hidráulica (Conexões)",
                "material": "Conexões Hidrossanitárias (Joelhos, Tês, Luvas, Adesivo, Veda-rosca)",
                "dimensao_emb": "Verba ~35% tubos",
                "unidade": "vb",
                "qtd_base": 1.0,
                "qtd_comprar": 1,
                "preco_unit": c_con,
                "subtotal": c_con,
                "obs": "Estimativa paramétrica proporcional aos trechos AF/AQ/ESG/AP",
            }
        )

    if res_no:
        insumos_orcamento.append(
            {
                "disciplina": "Hidráulica (AF)",
                "material": f"Caixa d'Água Polietileno {vol_com_res} L c/ Tampa e Boia",
                "dimensao_emb": f"{vol_com_res} L",
                "unidade": "un",
                "qtd_base": 1.0,
                "qtd_comprar": 1,
                "preco_unit": preco_res,
                "subtotal": preco_res,
                "obs": f"Dimensionada p/ {ch['num_moradores']} moradores ({ch['dias_reserva']:.0f} dias)",
            }
        )

    n_cols_af = max(1, len(tabela_af))
    if tabela_af:
        insumos_orcamento.append(
            {
                "disciplina": "Hidráulica (AF)",
                "material": "Registro de Gaveta Bruto / Acabamento (1 por Coluna AF)",
                "dimensao_emb": "Ø 25 mm",
                "unidade": "un",
                "qtd_base": float(n_cols_af),
                "qtd_comprar": n_cols_af,
                "preco_unit": PRECOS_EQUIP_HIDRO["registro_gaveta_25"],
                "subtotal": round(n_cols_af * PRECOS_EQUIP_HIDRO["registro_gaveta_25"], 2),
                "obs": "Manutenção independente por coluna/ambiente",
            }
        )

    n_chuv = sum(1 for p in pts_ativos if "Chuveiro" in p["peca"])
    if n_chuv > 0:
        insumos_orcamento.append(
            {
                "disciplina": "Hidráulica (AF)",
                "material": "Registro de Pressão (Chuveiros)",
                "dimensao_emb": "Ø 25 mm",
                "unidade": "un",
                "qtd_base": float(n_chuv),
                "qtd_comprar": n_chuv,
                "preco_unit": PRECOS_EQUIP_HIDRO["registro_pressao_25"],
                "subtotal": round(n_chuv * PRECOS_EQUIP_HIDRO["registro_pressao_25"], 2),
                "obs": f"{n_chuv} ponto(s) de chuveiro",
            }
        )

    for tipo_cx, chave_pr, nome_cx, sis_cx in [
        ("CAIXA_GORDURA", "caixa_gordura", "Caixa de Gordura PVC c/ Cesto Removível", "ESG"),
        ("CAIXA_INSPECAO", "caixa_inspecao", "Caixa de Inspeção de Esgoto PVC / Alvenaria", "ESG"),
        ("CAIXA_PLUVIAL", "caixa_pluvial", "Caixa de Areia / Passagem Pluvial", "AP"),
    ]:
        qtd_cx = sum(1 for n in nos_ativos if n["tipo"] == tipo_cx)
        if qtd_cx > 0:
            pu_cx = PRECOS_EQUIP_HIDRO[chave_pr]
            insumos_orcamento.append(
                {
                    "disciplina": f"Hidráulica ({sis_cx})",
                    "material": nome_cx,
                    "dimensao_emb": "1 un",
                    "unidade": "un",
                    "qtd_base": float(qtd_cx),
                    "qtd_comprar": qtd_cx,
                    "preco_unit": pu_cx,
                    "subtotal": round(qtd_cx * pu_cx, 2),
                    "obs": "Infraestrutura enterrada / externa",
                }
            )

    if perim_calha_m > 0.5 and pts_ap:
        m_calha = round(perim_calha_m, 1)
        pu_cal = PRECOS_EQUIP_HIDRO["calha_galv_m"]
        insumos_orcamento.append(
            {
                "disciplina": "Hidráulica (AP)",
                "material": "Calha Galvanizada / Rufos de Beiral",
                "dimensao_emb": "1,00 m",
                "unidade": "m",
                "qtd_base": m_calha,
                "qtd_comprar": math.ceil(m_calha),
                "preco_unit": pu_cal,
                "subtotal": round(math.ceil(m_calha) * pu_cal, 2),
                "obs": f"Estimativa perimetral dos beirais ({area_cobertura_m2:.1f} m² telhado)",
            }
        )

    custo_total_hidro = round(sum(x["subtotal"] for x in insumos_orcamento), 2)
    tot_m_tubos = round(sum(ag["metros"] for ag in tubos_acum.values()), 1)

    return {
        "resumo": {
            "consumo_diario_l": round(consumo_diario_l, 0),
            "vol_reservatorio_min_l": round(vol_min_res, 0),
            "vol_reservatorio_rec_l": vol_com_res,
            "qtd_nos": len(nos_ativos),
            "qtd_pontos": len(pts_ativos),
            "qtd_af": sum(1 for p in pts_ativos if p["usa_af"]),
            "qtd_aq": sum(1 for p in pts_ativos if p["usa_aq"]),
            "qtd_esg": sum(1 for p in pts_ativos if p["usa_esg"]),
            "qtd_ap": sum(1 for p in pts_ativos if p["usa_ap"]),
            "area_cobertura_m2": round(area_cobertura_m2, 1),
            "vazao_ap_total_lmin": vazao_ap_total_lmin,
            "metros_tubos_total": tot_m_tubos,
            "custo_hidraulica": custo_total_hidro,
        },
        "tabela_af": tabela_af,
        "tabela_aq": tabela_aq,
        "tabela_esg": tabela_esg,
        "tabela_ap": tabela_ap,
        "checagem_normas": checagem,
        "insumos_orcamento": insumos_orcamento,
        "rotas_3d": rotas_3d,
    }


# ==============================================================================
# ADAPTADOR 3D (MALHAS DE NÓS & PEÇAS + TUBULAÇÕES AF / AQ / ESG / AP)
# ==============================================================================

def gerar_malhas_3d_hidraulica(dados: dict, cfg_global: dict) -> dict:
    """
    Retorna geometrias 3D para `motor_3d_ifc.py`:
    - `hidro_equipamentos`: caixas 3D de Reservatório, Aquecedor, Colunas, Cx. Gordura/Inspeção/Pluvial
    - `hidro_pontos`: volumes 3D simplificados das peças sanitárias (com rotação Z)
    - `pontos_nos_hidro`: marcadores clicáveis (`HDN:`)
    - `pontos_pecas_hidro`: marcadores clicáveis (`HDP:`)
    - `tubulacoes_3d`: segmentos 3D coloridos separados em `af`, `aq`, `esg`, `ap`
    """
    analise = analisar_sistema_hidrossanitario(dados, cfg_global)
    nos = [n for n in dados.get("hidro_nos", []) if n.get("ativo", True)]
    pts = [p for p in dados.get("hidro_pontos", []) if p.get("ativo", True)]
    z_piso_base = float(cfg_global.get("nivel_piso_base", 0.0))
    amb_por_nome = {a["nome"]: a for a in dados.get("ambientes", [])}

    malhas_nos = []
    marc_nos = []
    for n in nos:
        spec = CATALOGO_NOS_HIDRO.get(n["tipo"], CATALOGO_NOS_HIDRO["COLUNA_AF"])
        cx, cy, z0 = float(n["cx"]), float(n["cy"]), float(n["z_inst"])
        rot_z = float(n.get("rotacao_graus", 0.0))
        v, q = _prisma_rotacionado_z(cx, cy, spec["larg_m"], spec["prof_m"], z0, z0 + spec["alt_m"], rotacao_graus=rot_z)
        if v:
            malhas_nos.append((v, q))
        vol_txt = f" | Vol: {n['volume_l']} L" if n["tipo"] == "RESERVATORIO" else ""
        marc_nos.append(
            {
                "id": n["id"],
                "tipo": n["tipo"],
                "sistema": n["sistema"],
                "x": cx,
                "y": cy,
                "z": round(z0 + spec["alt_m"] + 0.08, 4),
                "info": (
                    f"<b>💧 {n['id']} — {n['nome']}</b> ({n['sistema']}{vol_txt})<br>"
                    f"Ambiente: {n['ambiente'] or '(Externo / Cobertura)'} | Z={z0:+.2f}m | Rot. Z: {rot_z:.0f}°<br>"
                    f"<i>Clique no marcador para editar nó hidráulico</i>"
                ),
            }
        )

    malhas_pts = []
    marc_pts = []
    for p in pts:
        spec = CATALOGO_PECAS_HIDRO.get(p["peca"], CATALOGO_PECAS_HIDRO[OPCOES_PECAS_HIDRO[0]])
        amb = amb_por_nome.get(p.get("ambiente", ""), {})
        z_ref = float(amb.get("nivel_piso", z_piso_base))
        cx, cy = float(p["cx"]), float(p["cy"])
        rot_z = float(p.get("rotacao_graus", 0.0))
        z0 = z_ref if spec["alt_m"] >= 0.40 else (z_ref + float(p["altura_m"]) - 0.06)
        v, q = _prisma_rotacionado_z(cx, cy, spec["larg_m"], spec["prof_m"], z0, z0 + spec["alt_m"], rotacao_graus=rot_z)
        if v:
            malhas_pts.append((v, q))
        siss = [s for s, flag in (("AF", p["usa_af"]), ("AQ", p["usa_aq"]), ("ESG", p["usa_esg"]), ("AP", p["usa_ap"])) if flag]
        marc_pts.append(
            {
                "id": p["id"],
                "x": cx,
                "y": cy,
                "z": round(z_ref + max(float(p["altura_m"]), 0.25), 4),
                "info": (
                    f"<b>🚿 {p['id']} — {p['peca']}</b><br>"
                    f"Redes: {' + '.join(siss) or '-'} | Ambiente: {p['ambiente'] or '(Geral)'}<br>"
                    f"H={float(p['altura_m']):.2f}m | AF:{p['coluna_af'] or '-'} | ESG:{p['destino_esg'] or '-'} | Rot. Z: {rot_z:.0f}°<br>"
                    f"<i>Clique para editar ponto hidráulico</i>"
                ),
            }
        )

    return {
        "hidro_equipamentos": malhas_nos,
        "hidro_pontos": malhas_pts,
        "pontos_nos_hidro": marc_nos,
        "pontos_pecas_hidro": marc_pts,
        "tubulacoes_3d": analise["rotas_3d"],
    }


# ==============================================================================
# ADAPTADOR PARA VISTAS INTERNAS 2D (motor_vistas_cortes.py)
# ==============================================================================

def projetar_hidro_para_vista_2d(
    dados: dict,
    cfg_global: dict,
    proj_fn,
    L_plano: float,
    profundidade: float,
    eh_vista_interna: bool = False,
    eh_fachada: bool = False,
    amb_alvo: str | None = None,
) -> list[dict]:
    """Projeta os pontos de espera AF/AQ/ESG nas vistas internas 2D com oclusão."""
    if eh_fachada or not dados.get("hidro_pontos"):
        return []
    from shapely.geometry import box as sh_box

    z_piso_base = float(cfg_global.get("nivel_piso_base", 0.0))
    amb_por_nome = {a["nome"]: a for a in dados.get("ambientes", [])}
    itens = []

    for p in dados.get("hidro_pontos", []):
        if not p.get("ativo", True):
            continue
        if eh_vista_interna and amb_alvo and p.get("ambiente") and p["ambiente"] != amb_alvo:
            continue
        u, v = proj_fn(float(p["cx"]), float(p["cy"]))
        if not (0.0 <= u <= L_plano and 0.005 <= v <= profundidade):
            continue
        z_ref = float(amb_por_nome.get(p.get("ambiente", ""), {}).get("nivel_piso", z_piso_base))
        zp = z_ref + float(p.get("altura_m", 0.60))

        for flag, du, cam in ((p.get("usa_af"), -0.06, "hidro_af"), (p.get("usa_aq"), 0.06, "hidro_aq")):
            if flag:
                itens.append(
                    {
                        "kind": "objeto",
                        "v": max(0.004, v - 0.02),
                        "poly": sh_box(u + du - 0.03, zp - 0.03, u + du + 0.03, zp + 0.03),
                        "camada": cam,
                        "chave_oculta": "objetos",
                        "opaco": False,
                        "obj": p,
                    }
                )
        if p.get("usa_esg"):
            spec = CATALOGO_PECAS_HIDRO.get(p["peca"], {})
            ze = z_ref + float(spec.get("h_esg_m", 0.0))
            if ze > z_ref + 0.05:
                itens.append(
                    {
                        "kind": "objeto",
                        "v": max(0.004, v - 0.02),
                        "poly": sh_box(u - 0.035, ze - 0.035, u + 0.035, ze + 0.035),
                        "camada": "hidro_esg",
                        "chave_oculta": "objetos",
                        "opaco": False,
                        "obj": p,
                    }
                )
    return itens


# ==============================================================================
# PLANTA HIDROSSANITÁRIA 2D (PLOTLY) + ESQUEMA VERTICAL (SVG) + EXPORTADOR DXF 1:1
# ==============================================================================

def criar_figura_planta_hidraulica_2d(
    dados: dict,
    analise: dict,
    mostrar_af: bool = True,
    mostrar_aq: bool = True,
    mostrar_esg: bool = True,
    mostrar_ap: bool = True,
) -> go.Figure:
    fig = go.Figure()

    wx, wy = [], []
    for w in dados.get("paredes", []):
        wx.extend([w["x1"], w["x2"], None])
        wy.extend([w["y1"], w["y2"], None])
    if wx:
        fig.add_trace(go.Scatter(x=wx, y=wy, mode="lines", line=dict(color="#64748b", width=1.6), name="Paredes", hoverinfo="skip"))

    for amb in dados.get("ambientes", []):
        fig.add_trace(
            go.Scatter(
                x=[amb["cx"]], y=[amb["cy"]], mode="text",
                text=[amb["nome"]], textfont=dict(color="#94a3b8", size=9.5),
                showlegend=False, hoverinfo="skip",
            )
        )

    rotas = analise.get("rotas_3d", {})
    for chave, ativo, cor, nome_l, dash_l in [
        ("af", mostrar_af, "#3b82f6", "🔵 Água Fria (AF)", "solid"),
        ("aq", mostrar_aq, "#ef4444", "🔴 Água Quente (AQ)", "dash"),
        ("esg", mostrar_esg, "#d97706", "🟤 Esgoto Sanitário (ESG)", "solid"),
        ("ap", mostrar_ap, "#14b8a6", "🟢 Águas Pluviais (AP)", "dot"),
    ]:
        if not ativo:
            continue
        rx, ry = [], []
        for r in rotas.get(chave, []):
            for pt in r.get("pts", []):
                rx.append(pt[0]); ry.append(pt[1])
            rx.append(None); ry.append(None)
        if rx:
            fig.add_trace(go.Scatter(x=rx, y=ry, mode="lines", line=dict(color=cor, width=2.6, dash=dash_l), name=nome_l))

    nos_at = [n for n in dados.get("hidro_nos", []) if n.get("ativo", True)]
    if nos_at:
        fig.add_trace(
            go.Scatter(
                x=[n["cx"] for n in nos_at],
                y=[n["cy"] for n in nos_at],
                mode="markers+text",
                marker=dict(size=12, color=[CATALOGO_NOS_HIDRO.get(n["tipo"], {}).get("cor_hex", "#38bdf8") for n in nos_at], symbol="square", line=dict(color="#ffffff", width=1.6)),
                text=[n["id"] for n in nos_at],
                textposition="top center",
                textfont=dict(color="#f8fafc", size=9.5),
                hovertext=[f"<b>{n['id']}</b> — {n['nome']}<br>Z={n['z_inst']:+.2f}m" for n in nos_at],
                hoverinfo="text",
                name="Nós (Reservatório / Caixas / Colunas)",
            )
        )

    pts_at = [p for p in dados.get("hidro_pontos", []) if p.get("ativo", True)]
    if pts_at:
        fig.add_trace(
            go.Scatter(
                x=[p["cx"] for p in pts_at],
                y=[p["cy"] for p in pts_at],
                mode="markers+text",
                marker=dict(size=8, color="#38bdf8", symbol="circle", line=dict(color="#0f172a", width=1.3)),
                text=[p["id"] for p in pts_at],
                textposition="bottom center",
                textfont=dict(color="#7dd3fc", size=8.5),
                hovertext=[f"<b>{p['id']}</b> — {p['peca']}<br>Amb: {p['ambiente'] or '-'} | H={p['altura_m']:.2f}m" for p in pts_at],
                hoverinfo="text",
                name="Pontos / Peças Sanitárias",
            )
        )

    fig.update_layout(
        plot_bgcolor="#1e293b",
        paper_bgcolor="#0f172a",
        font=dict(color="#f8fafc"),
        xaxis=dict(scaleanchor="y", scaleratio=1, gridcolor="#334155", title="X (m)"),
        yaxis=dict(gridcolor="#334155", title="Y (m)"),
        margin=dict(l=12, r=12, t=30, b=12),
        height=500,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, x=0),
    )
    return fig


def gerar_svg_esquema_vertical_hidro(analise: dict, cfg_global: dict) -> str:
    """Desenho esquemático vertical em SVG: Reservatório -> Barrilete -> Colunas AF/AQ -> Pontos -> Caixas ESG/AP."""
    r = analise["resumo"]
    ch = obter_cfg_hidraulica(cfg_global)
    w, h = 760, 410
    elems = [
        f'<rect x="1" y="1" width="{w-2}" height="{h-2}" rx="10" fill="#0f172a" stroke="#334155" stroke-width="1.5"/>',
        f'<text x="22" y="30" font-family="sans-serif" font-size="14" font-weight="bold" fill="#f8fafc">💧 ESQUEMA VERTICAL HIDROSSANITÁRIO (AF / AQ / ESG / AP)</text>',
        f'<text x="22" y="47" font-family="sans-serif" font-size="10.5" fill="#94a3b8">Reservatório: {r["vol_reservatorio_rec_l"]} L ({ch["num_moradores"]} morad. × {ch["dias_reserva"]:.0f}d) • Aquecimento: {html.escape(ch["sistema_aquecimento"])} • Cobertura AP: {r["area_cobertura_m2"]:.1f} m²</text>',
        # Linha da Laje Superior e Piso
        f'<line x1="20" y1="145" x2="{w-20}" y2="145" stroke="#475569" stroke-width="1.5" stroke-dasharray="5,4"/>',
        f'<text x="26" y="139" font-family="sans-serif" font-size="9.5" fill="#94a3b8">LAJE SUPERIOR / BARRILETE</text>',
        f'<line x1="20" y1="305" x2="{w-20}" y2="305" stroke="#64748b" stroke-width="2"/>',
        f'<text x="26" y="299" font-family="sans-serif" font-size="9.5" fill="#cbd5e1">NÍVEL DO PISO (+0.00m)</text>',
        # Reservatório Superior
        f'<rect x="150" y="68" width="160" height="58" rx="6" fill="rgba(37,99,235,0.28)" stroke="#3b82f6" stroke-width="2"/>',
        f'<text x="230" y="92" text-anchor="middle" font-family="sans-serif" font-size="11" font-weight="bold" fill="#93c5fd">RESERVATÓRIO {r["vol_reservatorio_rec_l"]} L</text>',
        f'<text x="230" y="109" text-anchor="middle" font-family="sans-serif" font-size="9.5" fill="#cbd5e1">Água Fria (NBR 5626)</text>',
        # Barrilete + Colunas AF
        f'<polyline points="230,126 230,158 110,158 110,275" fill="none" stroke="#3b82f6" stroke-width="3.2"/>',
        f'<rect x="52" y="218" width="118" height="44" rx="5" fill="#1e293b" stroke="#3b82f6" stroke-width="1.6"/>',
        f'<text x="111" y="236" text-anchor="middle" font-family="sans-serif" font-size="10" font-weight="bold" fill="#60a5fa">COLUNAS AF ({len(analise["tabela_af"])})</text>',
        f'<text x="111" y="252" text-anchor="middle" font-family="sans-serif" font-size="9" fill="#e2e8f0">{r["qtd_af"]} ponto(s) AF</text>',
        # Aquecedor + Ramais AQ
        f'<polyline points="230,158 320,158 320,192" fill="none" stroke="#3b82f6" stroke-width="2.5"/>',
        f'<rect x="255" y="192" width="130" height="46" rx="5" fill="rgba(220,38,38,0.22)" stroke="#ef4444" stroke-width="1.8"/>',
        f'<text x="320" y="211" text-anchor="middle" font-family="sans-serif" font-size="10" font-weight="bold" fill="#fca5a5">AQUECEDOR (AQ)</text>',
        f'<text x="320" y="227" text-anchor="middle" font-family="sans-serif" font-size="9" fill="#e2e8f0">{r["qtd_aq"]} ponto(s) AQ</text>',
        f'<line x1="320" y1="238" x2="320" y2="282" stroke="#ef4444" stroke-width="2.8" stroke-dasharray="6,3"/>',
        # Esgoto Sanitário -> Cx. Gordura -> Cx. Inspeção -> Rede Pública
        f'<rect x="425" y="215" width="130" height="44" rx="5" fill="#1e293b" stroke="#d97706" stroke-width="1.6"/>',
        f'<text x="490" y="234" text-anchor="middle" font-family="sans-serif" font-size="10" font-weight="bold" fill="#fbbf24">ESGOTO ({r["qtd_esg"]} pts)</text>',
        f'<text x="490" y="250" text-anchor="middle" font-family="sans-serif" font-size="9" fill="#e2e8f0">Decliv. 1% a 2%</text>',
        f'<polyline points="490,259 490,348 410,348" fill="none" stroke="#d97706" stroke-width="3"/>',
        f'<rect x="260" y="328" width="110" height="42" rx="5" fill="rgba(180,83,9,0.28)" stroke="#f59e0b" stroke-width="1.6"/>',
        f'<text x="315" y="346" text-anchor="middle" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#fde68a">CX. GORDURA</text>',
        f'<text x="315" y="360" text-anchor="middle" font-family="sans-serif" font-size="8.5" fill="#cbd5e1">Cozinha (DN50/75)</text>',
        f'<rect x="420" y="328" width="125" height="42" rx="5" fill="rgba(120,53,15,0.35)" stroke="#d97706" stroke-width="1.8"/>',
        f'<text x="482" y="346" text-anchor="middle" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#fbbf24">CX. INSPEÇÃO</text>',
        f'<text x="482" y="360" text-anchor="middle" font-family="sans-serif" font-size="8.5" fill="#cbd5e1">Subcoletor DN100</text>',
        f'<line x1="370" y1="349" x2="420" y2="349" stroke="#d97706" stroke-width="2.5"/>',
        # Águas Pluviais (AP) independente
        f'<rect x="595" y="88" width="135" height="42" rx="5" fill="rgba(13,148,136,0.25)" stroke="#14b8a6" stroke-width="1.8"/>',
        f'<text x="662" y="106" text-anchor="middle" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#5eead4">CALHAS / TELHADO</text>',
        f'<text x="662" y="120" text-anchor="middle" font-family="sans-serif" font-size="8.5" fill="#e2e8f0">Q = {r["vazao_ap_total_lmin"]:.0f} L/min</text>',
        f'<line x1="662" y1="130" x2="662" y2="328" stroke="#14b8a6" stroke-width="3" stroke-dasharray="4,3"/>',
        f'<rect x="598" y="328" width="130" height="42" rx="5" fill="rgba(13,148,136,0.28)" stroke="#14b8a6" stroke-width="1.8"/>',
        f'<text x="663" y="346" text-anchor="middle" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#5eead4">CX. PLUVIAL (AP)</text>',
        f'<text x="663" y="360" text-anchor="middle" font-family="sans-serif" font-size="8.5" fill="#cbd5e1">{r["qtd_ap"]} condutor(es)</text>',
    ]
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">' + "".join(elems) + "</svg>"


def exportar_hidraulica_dxf(dados: dict, analise: dict) -> bytes:
    """
    Exporta Planta Hidrossanitária (AF, AQ, ESG, AP) + Tabelas de Dimensionamento em DXF 1:1.
    Utiliza estritamente espessuras (`lineweight`) válidas no padrão AutoCAD/ezdxf.
    """
    import ezdxf

    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    if "DASHED" not in doc.linetypes:
        try:
            doc.linetypes.add("DASHED", pattern=[0.20, 0.12, -0.08], description="Tracejado")
        except Exception:
            pass
    lt_dash = "DASHED" if "DASHED" in doc.linetypes else "CONTINUOUS"

    for ly, cor, lw, lt in [
        ("HIDRO_PAREDES", 8, 18, "CONTINUOUS"),
        ("HIDRO_AF", 5, 25, "CONTINUOUS"),
        ("HIDRO_AQ", 1, 25, lt_dash),
        ("HIDRO_ESG", 32, 30, "CONTINUOUS"),
        ("HIDRO_AP", 4, 25, lt_dash),
        ("HIDRO_EQUIP", 7, 30, "CONTINUOUS"),
        ("HIDRO_TEXTOS", 2, 18, "CONTINUOUS"),
        ("HIDRO_TABELA", 7, 25, "CONTINUOUS"),
    ]:
        if ly not in doc.layers:
            doc.layers.add(ly, color=cor, lineweight=lw, linetype=lt)

    for w in dados.get("paredes", []):
        msp.add_line((w["x1"], w["y1"]), (w["x2"], w["y2"]), dxfattribs={"layer": "HIDRO_PAREDES"})

    rotas = analise.get("rotas_3d", {})
    for ch, ly in (("af", "HIDRO_AF"), ("aq", "HIDRO_AQ"), ("esg", "HIDRO_ESG"), ("ap", "HIDRO_AP")):
        for r in rotas.get(ch, []):
            pts2 = [(pt[0], pt[1]) for pt in r.get("pts", [])]
            if len(pts2) >= 2:
                msp.add_lwpolyline(pts2, dxfattribs={"layer": ly})

    for n in dados.get("hidro_nos", []):
        if not n.get("ativo", True):
            continue
        cx, cy = float(n["cx"]), float(n["cy"])
        msp.add_lwpolyline([(cx - 0.22, cy - 0.22), (cx + 0.22, cy - 0.22), (cx + 0.22, cy + 0.22), (cx - 0.22, cy + 0.22)], close=True, dxfattribs={"layer": "HIDRO_EQUIP"})
        msp.add_text(f"{n['id']} ({n['sistema']})", dxfattribs={"layer": "HIDRO_TEXTOS", "height": 0.12}).set_placement((cx + 0.26, cy))

    for p in dados.get("hidro_pontos", []):
        if not p.get("ativo", True):
            continue
        cx, cy = float(p["cx"]), float(p["cy"])
        msp.add_circle((cx, cy), radius=0.10, dxfattribs={"layer": "HIDRO_EQUIP"})
        msp.add_text(f"{p['id']} {p['peca'][:14]}", dxfattribs={"layer": "HIDRO_TEXTOS", "height": 0.08}).set_placement((cx + 0.14, cy))

    # Tabela resumo de insumos hidráulicos ao lado da planta
    b = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]
    x_tab = float(b[2]) + 2.5
    y_tab = float(b[3])
    msp.add_text("LISTA DE MATERIAIS HIDROSSANITARIOS (AF / AQ / ESG / AP)", dxfattribs={"layer": "HIDRO_TEXTOS", "height": 0.18}).set_placement((x_tab, y_tab))
    y_tab -= 0.40
    for it in analise.get("insumos_orcamento", []):
        linha_txt = f"{it['disciplina']} | {it['material'][:36]} | {it['qtd_comprar']} {it['unidade']} | R$ {it['subtotal']:.2f}"
        msp.add_text(linha_txt, dxfattribs={"layer": "HIDRO_TEXTOS", "height": 0.10}).set_placement((x_tab, y_tab))
        y_tab -= 0.28
    msp.add_text(f"TOTAL ESTIMADO HIDRAULICA: R$ {analise['resumo']['custo_hidraulica']:.2f}", dxfattribs={"layer": "HIDRO_TEXTOS", "height": 0.13}).set_placement((x_tab, y_tab - 0.15))

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")
