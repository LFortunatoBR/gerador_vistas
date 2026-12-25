"""
Motor Paramétrico de Marmoraria Executiva (Pedras Ornamentais: Granitos, Mármores, Quartzos e Porcelanatos).

Recursos integrados:
- Bancadas com ou sem Ilharga (Esquerda, Direita ou Ambas em Cascata/Pórtico), Saia e Frontões
- Recortes cotados de Cuba (embutir/apoio/esculpida) e Cooktop (2, 4 ou 5 bocas)
- Soleiras de Portas e Peitoris/Pingadeiras de Janelas (com importação automática 1-clique das Esquadrias!)
- Tentos de Box (bagetes), Sóculos de pedra/alvenaria e Nichos de Box embutidos
- Cálculo exato de área de chapa em m² (líquido + perda configurável %) agrupado por pedra
- Alinhamento de precisão em paredes e cantos de ambientes
- Malhas 3D + Projeção 2D com oclusão em Cortes, Vistas Internas e Fachadas
- Prévia Técnica em SVG com 3 vistas cotadas (Planta Superior + Vista Frontal + Corte Lateral)
- Quadro Executivo de Marmoraria + Prancha Executiva DXF 1:1 para o Marmorista
"""

import html
import io
import math
import re

from catalogos.catalogo_marmoraria import (
    DIMS_COOKTOP_PADRAO,
    DIMS_CUBA_PADRAO,
    OPCOES_ACABAMENTO_BORDA,
    OPCOES_ACABAMENTO_SUPERFICIE,
    OPCOES_ILHARGA,
    OPCOES_PEDRA_MARMORARIA,
    OPCOES_TIPO_COOKTOP,
    OPCOES_TIPO_CUBA,
    OPCOES_TIPO_PECA_MARMORARIA,
    PRESETS_MARMORARIA,
)


def _chave_ordenacao_id(codigo: str) -> tuple[str, int, str]:
    m = re.match(r"^([A-Za-z]+)(\d+)$", str(codigo or "").strip())
    if m:
        return (m.group(1).upper(), int(m.group(2)), str(codigo))
    return (str(codigo).upper(), 999999, str(codigo))


def _prox_num_peca(pecas: list[dict], pref: str = "MR") -> int:
    nums = []
    for p in pecas or []:
        m = re.match(rf"^{re.escape(pref)}(\d+)$", str(p.get("id", "")), flags=re.I)
        if m:
            nums.append(int(m.group(1)))
    return max(nums + [0]) + 1


# ==============================================================================
# CRIAÇÃO, NORMALIZAÇÃO E CÁLCULO DE ÁREA DE CHAPA (m²)
# ==============================================================================

def criar_peca_marmoraria(
    tipo_peca: str = "Bancada de Cozinha",
    idx: int = 1,
    cx: float = 2.0,
    cy: float = 2.0,
    ambiente: str = "",
    rotacao_graus: float = 0.0,
    z_piso_ambiente: float = 0.0,
    origem_ref: str = "",
) -> dict:
    tp = tipo_peca if tipo_peca in PRESETS_MARMORARIA else OPCOES_TIPO_PECA_MARMORARIA[0]
    pr = PRESETS_MARMORARIA[tp]
    cuba_w, cuba_p = DIMS_CUBA_PADRAO.get(pr["tipo_cuba"], (0.0, 0.0))
    cook_w, cook_p = DIMS_COOKTOP_PADRAO.get(pr["tipo_cooktop"], (0.0, 0.0))

    peca = {
        "id": f"MR{idx:02d}",
        "ativo": True,
        "nome": f"{tp.split('(')[0].split('/')[0].strip()} {idx:02d}",
        "tipo_peca": tp,
        "classe": pr["classe"],
        "ambiente": str(ambiente or "").strip(),
        "pedra": pr["pedra"],
        "acabamento_sup": pr["acabamento_sup"],
        "borda": pr["borda"],
        "cx": round(float(cx), 4),
        "cy": round(float(cy), 4),
        "rotacao_graus": round(float(rotacao_graus) % 360.0, 1),
        "z_piso_ref": round(float(z_piso_ambiente), 4),
        "z_topo": round(float(z_piso_ambiente) + float(pr["z_topo"]), 4),
        "comprimento": float(pr["comprimento"]),
        "profundidade": float(pr["profundidade"]),
        "espessura": float(pr["espessura"]),
        "alt_saia": float(pr["alt_saia"]),
        "alt_frontao": float(pr["alt_frontao"]),
        "frontao_esq": bool(pr["frontao_esq"]),
        "frontao_dir": bool(pr["frontao_dir"]),
        "ilharga": pr["ilharga"],
        "alt_ilharga": float(pr["alt_ilharga"]),
        "tipo_cuba": pr["tipo_cuba"],
        "pos_cuba_x": float(pr["pos_cuba_x"]),
        "larg_cuba": float(cuba_w),
        "prof_cuba": float(cuba_p),
        "tipo_cooktop": pr["tipo_cooktop"],
        "pos_cooktop_x": float(pr["pos_cooktop_x"]),
        "larg_cooktop": float(cook_w),
        "prof_cooktop": float(cook_p),
        "pingadeira": bool(pr["pingadeira"]),
        "orelha_m": float(pr["orelha_m"]),
        "origem_ref": str(origem_ref or "").strip(),
        "obs_manual": "",
    }
    return normalizar_peca_marmoraria(peca, idx=idx)


def normalizar_peca_marmoraria(peca: dict, idx: int = 1) -> dict:
    tp = str(peca.get("tipo_peca") or OPCOES_TIPO_PECA_MARMORARIA[0])
    if tp not in PRESETS_MARMORARIA:
        tp = OPCOES_TIPO_PECA_MARMORARIA[0]
    pr = PRESETS_MARMORARIA[tp]

    peca["id"] = str(peca.get("id") or f"MR{idx:02d}")
    peca["ativo"] = bool(peca.get("ativo", True))
    peca["tipo_peca"] = tp
    peca["classe"] = str(peca.get("classe") or pr["classe"])
    peca["nome"] = str(peca.get("nome") or f"{tp.split('/')[0].strip()} {idx:02d}")[:44]
    peca["ambiente"] = str(peca.get("ambiente") or "").strip()
    peca["pedra"] = str(peca.get("pedra") or pr["pedra"])
    peca["acabamento_sup"] = str(peca.get("acabamento_sup") or pr["acabamento_sup"])
    peca["borda"] = str(peca.get("borda") or pr["borda"])

    peca["cx"] = round(float(peca.get("cx", 2.0)), 4)
    peca["cy"] = round(float(peca.get("cy", 2.0)), 4)
    peca["rotacao_graus"] = round(float(peca.get("rotacao_graus", 0.0)) % 360.0, 1)
    peca["z_piso_ref"] = round(float(peca.get("z_piso_ref", 0.0)), 4)
    peca["z_topo"] = round(float(peca.get("z_topo", pr["z_topo"])), 4)

    peca["comprimento"] = round(max(0.15, min(12.0, float(peca.get("comprimento", pr["comprimento"])))), 4)
    peca["profundidade"] = round(max(0.03, min(3.0, float(peca.get("profundidade", pr["profundidade"])))), 4)
    peca["espessura"] = round(max(0.015, min(0.12, float(peca.get("espessura", pr["espessura"])))), 4)
    peca["alt_saia"] = round(max(0.0, min(1.0, float(peca.get("alt_saia", pr["alt_saia"])))), 4)
    peca["alt_frontao"] = round(max(0.0, min(0.80, float(peca.get("alt_frontao", pr["alt_frontao"])))), 4)
    peca["frontao_esq"] = bool(peca.get("frontao_esq", pr["frontao_esq"]))
    peca["frontao_dir"] = bool(peca.get("frontao_dir", pr["frontao_dir"]))

    ilh = str(peca.get("ilharga") or pr["ilharga"])
    if ilh not in OPCOES_ILHARGA:
        ilh = "Sem Ilharga"
    peca["ilharga"] = ilh
    alt_ilh_def = max(0.20, peca["z_topo"] - peca["z_piso_ref"]) if ilh != "Sem Ilharga" else 0.0
    peca["alt_ilharga"] = round(max(0.0, min(2.50, float(peca.get("alt_ilharga", alt_ilh_def)))), 4)
    if ilh != "Sem Ilharga" and peca["alt_ilharga"] < 0.15:
        peca["alt_ilharga"] = round(max(0.50, peca["z_topo"] - peca["z_piso_ref"]), 4)

    tc = str(peca.get("tipo_cuba") or pr["tipo_cuba"])
    if tc not in OPCOES_TIPO_CUBA:
        tc = "Sem Cuba"
    peca["tipo_cuba"] = tc
    cw_def, cp_def = DIMS_CUBA_PADRAO.get(tc, (0.0, 0.0))
    peca["larg_cuba"] = round(max(0.0, min(peca["comprimento"] - 0.06, float(peca.get("larg_cuba", cw_def)))), 4) if tc != "Sem Cuba" else 0.0
    peca["prof_cuba"] = round(max(0.0, min(peca["profundidade"] - 0.06, float(peca.get("prof_cuba", cp_def)))), 4) if tc != "Sem Cuba" else 0.0
    if tc != "Sem Cuba" and peca["larg_cuba"] < 0.05:
        peca["larg_cuba"], peca["prof_cuba"] = cw_def, cp_def
    peca["pos_cuba_x"] = round(max(0.05, min(peca["comprimento"] - 0.05, float(peca.get("pos_cuba_x", peca["comprimento"] * 0.5)))), 4)

    tk = str(peca.get("tipo_cooktop") or pr["tipo_cooktop"])
    if tk not in OPCOES_TIPO_COOKTOP:
        tk = "Sem Cooktop"
    peca["tipo_cooktop"] = tk
    kw_def, kp_def = DIMS_COOKTOP_PADRAO.get(tk, (0.0, 0.0))
    peca["larg_cooktop"] = round(max(0.0, min(peca["comprimento"] - 0.06, float(peca.get("larg_cooktop", kw_def)))), 4) if tk != "Sem Cooktop" else 0.0
    peca["prof_cooktop"] = round(max(0.0, min(peca["profundidade"] - 0.04, float(peca.get("prof_cooktop", kp_def)))), 4) if tk != "Sem Cooktop" else 0.0
    if tk != "Sem Cooktop" and peca["larg_cooktop"] < 0.05:
        peca["larg_cooktop"], peca["prof_cooktop"] = kw_def, kp_def
    peca["pos_cooktop_x"] = round(max(0.05, min(peca["comprimento"] - 0.05, float(peca.get("pos_cooktop_x", peca["comprimento"] * 0.72)))), 4)

    peca["pingadeira"] = bool(peca.get("pingadeira", pr["pingadeira"]))
    peca["orelha_m"] = round(max(0.0, min(0.15, float(peca.get("orelha_m", pr["orelha_m"])))), 4)
    peca["origem_ref"] = str(peca.get("origem_ref") or "").strip()
    peca["obs_manual"] = str(peca.get("obs_manual") or "").strip()
    return peca


def calcular_area_chapa_m2(peca: dict) -> float:
    """
    Calcula a área real de chapa de pedra consumida pela peça (m² líquido, sem perda):
    - Tampo / Base principal
    - Saia frontal + saias laterais (quando sem ilharga naquele lado)
    - Frontão traseiro + frontões laterais (se marcados)
    - Ilharga Esquerda / Direita / Ambas (altura x profundidade)
    - Acréscimo de cuba esculpida (rampa + paredes internas da cuba)
    - Para nicho: fundo + 4 abas internas + moldura frontal
    - Para sóculo: frente + 2 laterais + tampa superior opcional
    """
    p = normalizar_peca_marmoraria(dict(peca))
    L, P, E = p["comprimento"], p["profundidade"], p["espessura"]
    cl = p["classe"]

    if cl == "nicho":
        h_n = max(0.15, p["alt_saia"] or 0.35)
        area_fundo = L * h_n
        area_lados = 2.0 * (L * P + h_n * P)
        area_mold = 2.0 * ((L + 0.06) * 0.04 + h_n * 0.04)
        return round(area_fundo + area_lados + area_mold, 3)

    if cl == "soculo":
        h_s = max(0.05, p["alt_saia"] or 0.10)
        return round(L * h_s + 2.0 * (P * h_s) + L * 0.08, 3)

    if cl == "tento":
        return round(L * (P + 2.0 * E), 3)

    if cl in ("soleira", "peitoril"):
        return round(L * P, 3)

    # Bancadas e Ilhas
    area = L * P
    saia = p["alt_saia"]
    front = p["alt_frontao"]
    ilh = p["ilharga"]
    tem_ilh_e = ilh in ("Ilharga Esquerda", "Ambas (Cascata / Pórtico)")
    tem_ilh_d = ilh in ("Ilharga Direita", "Ambas (Cascata / Pórtico)")

    if saia > 0.005:
        area += L * saia
        if not tem_ilh_e:
            area += P * saia
        if not tem_ilh_d:
            area += P * saia

    if front > 0.005:
        area += L * front
        if p["frontao_esq"]:
            area += P * front
        if p["frontao_dir"]:
            area += P * front

    if tem_ilh_e:
        area += P * p["alt_ilharga"]
    if tem_ilh_d:
        area += P * p["alt_ilharga"]

    if p["tipo_cuba"] == "Cuba Esculpida na Própria Pedra":
        cw, cp = max(0.35, p["larg_cuba"]), max(0.28, p["prof_cuba"])
        area += cw * cp + 2.0 * (cw + cp) * 0.14

    return round(area, 3)


def gerar_descricao_peca_marmoraria(peca: dict) -> str:
    p = normalizar_peca_marmoraria(dict(peca))
    partes = [f"{p['pedra']} ({p['acabamento_sup']}) | Borda: {p['borda']} | Esp.: {int(round(p['espessura']*1000))}mm"]
    cl = p["classe"]

    if cl == "bancada":
        if p["alt_saia"] > 0.005:
            partes.append(f"Saia h={p['alt_saia']:.2f}m")
        if p["alt_frontao"] > 0.005:
            lados_f = ["Fundo"]
            if p["frontao_esq"]:
                lados_f.append("Esq.")
            if p["frontao_dir"]:
                lados_f.append("Dir.")
            partes.append(f"Frontão h={p['alt_frontao']:.2f}m ({'+'.join(lados_f)})")
        if p["ilharga"] != "Sem Ilharga":
            partes.append(f"{p['ilharga']} (h={p['alt_ilharga']:.2f}m em 45°)")
        if p["tipo_cuba"] != "Sem Cuba":
            partes.append(f"{p['tipo_cuba']} ({p['larg_cuba']:.2f}x{p['prof_cuba']:.2f}m @ x={p['pos_cuba_x']:.2f}m)")
        if p["tipo_cooktop"] != "Sem Cooktop":
            partes.append(f"{p['tipo_cooktop']} ({p['larg_cooktop']:.2f}x{p['prof_cooktop']:.2f}m @ x={p['pos_cooktop_x']:.2f}m)")
    elif cl == "peitoril":
        if p["pingadeira"]:
            partes.append("C/ friso pingadeira inferior")
        if p["orelha_m"] > 0.005:
            partes.append(f"Orelhas embutir +{p['orelha_m']*100:.0f}cm/lado")
    elif cl == "soculo":
        partes.append(f"Altura sóculo={p['alt_saia']:.2f}m")
    elif cl == "nicho":
        partes.append(f"Vão {p['comprimento']:.2f}x{p['alt_saia']:.2f}x{p['profundidade']:.2f}m")

    if p["origem_ref"]:
        partes.append(f"Ref.: {p['origem_ref']}")
    if p["obs_manual"]:
        partes.append(p["obs_manual"])
    return " | ".join(partes)


# ==============================================================================
# AUTO-IMPORTAÇÃO INTELIGENTE: SOLEIRAS (PORTAS), PEITORIS (JANELAS) E BANCADAS (MÓVEIS)
# ==============================================================================

def importar_soleiras_e_peitoris_das_esquadrias(
    dados: dict,
    cfg_global: dict,
    pedra_soleira: str = "Granito Preto São Gabriel",
    pedra_peitoril: str = "Granito Branco Itaúnas",
    incluir_soleiras: bool = True,
    incluir_peitoris: bool = True,
    orelha_peitoril_m: float = 0.03,
    projecao_peitoril_m: float = 0.04,
) -> tuple[int, int]:
    """
    Lê todas as Portas (soleiras) e Janelas (peitoris/pingadeiras) ativas do projeto
    e cria peças de marmoraria já posicionadas com exatidão no 3D e nos cortes,
    sem duplicar peças cuja `origem_ref` já foi importada.
    """
    dados.setdefault("marmoraria", [])
    refs_exist = {str(p.get("origem_ref") or "").strip() for p in dados["marmoraria"]}
    amb_por_nome = {a["nome"]: a for a in dados.get("ambientes", [])}
    z_piso_base = float(cfg_global.get("nivel_piso_base", 0.0))

    n_sol, n_peit = 0, 0
    for esq in dados.get("esquadrias", []):
        if not esq.get("ativa", True):
            continue
        eid = str(esq.get("id", ""))
        eh_porta = esq.get("tipo") == "Porta"
        if eh_porta and not incluir_soleiras:
            continue
        if (not eh_porta) and not incluir_peitoris:
            continue

        ref_tag = f"ESQ:{eid}"
        if ref_tag in refs_exist:
            continue

        p1 = esq.get("p1_vao", [0.0, 0.0])
        p2 = esq.get("p2_vao", [0.8, 0.0])
        dx, dy = float(p2[0]) - float(p1[0]), float(p2[1]) - float(p1[1])
        L_vao = math.hypot(dx, dy)
        if L_vao < 0.15:
            continue
        rot = round(math.degrees(math.atan2(dy, dx)) % 360.0, 1)
        cx, cy = 0.5 * (float(p1[0]) + float(p2[0])), 0.5 * (float(p1[1]) + float(p2[1]))
        esp_par = max(0.10, float(esq.get("espessura", 0.15)))
        amb_n = str(esq.get("ambiente") or "")
        z_piso = float(amb_por_nome.get(amb_n, {}).get("nivel_piso", z_piso_base))
        prox = _prox_num_peca(dados["marmoraria"])

        if eh_porta:
            sol_h = max(0.015, float(esq.get("soleira", 0.02)))
            peca = criar_peca_marmoraria(
                "Soleira de Porta",
                idx=prox,
                cx=cx,
                cy=cy,
                ambiente=amb_n,
                rotacao_graus=rot,
                z_piso_ambiente=z_piso,
                origem_ref=ref_tag,
            )
            peca["nome"] = f"Soleira {eid}"
            peca["pedra"] = pedra_soleira
            peca["comprimento"] = round(L_vao, 4)
            peca["profundidade"] = round(esp_par + 0.01, 4)
            peca["espessura"] = round(min(0.03, sol_h), 4)
            peca["z_topo"] = round(z_piso + sol_h, 4)
            dados["marmoraria"].append(normalizar_peca_marmoraria(peca, idx=prox))
            refs_exist.add(ref_tag)
            n_sol += 1
        else:
            peit_h = float(esq.get("peitoril", 1.00))
            if peit_h < 0.10:
                continue
            peca = criar_peca_marmoraria(
                "Peitoril / Pingadeira de Janela",
                idx=prox,
                cx=cx,
                cy=cy,
                ambiente=amb_n,
                rotacao_graus=rot,
                z_piso_ambiente=z_piso,
                origem_ref=ref_tag,
            )
            peca["nome"] = f"Peitoril {eid}"
            peca["pedra"] = pedra_peitoril
            peca["orelha_m"] = round(float(orelha_peitoril_m), 4)
            peca["comprimento"] = round(L_vao + 2.0 * float(orelha_peitoril_m), 4)
            peca["profundidade"] = round(esp_par + float(projecao_peitoril_m), 4)
            peca["espessura"] = 0.02
            peca["z_topo"] = round(z_piso + peit_h, 4)
            peca["pingadeira"] = True
            dados["marmoraria"].append(normalizar_peca_marmoraria(peca, idx=prox))
            refs_exist.add(ref_tag)
            n_peit += 1

    return n_sol, n_peit


def importar_bancadas_dos_moveis(dados: dict, cfg_global: dict) -> int:
    """
    Detecta móveis cadastrados na aba de Marcenaria que tenham tampo em pedra
    (Granito, Quartzo, Mármore ou Porcelanato) e gera as peças de marmoraria correspondentes.
    """
    dados.setdefault("marmoraria", [])
    refs_exist = {str(p.get("origem_ref") or "").strip() for p in dados["marmoraria"]}
    amb_por_nome = {a["nome"]: a for a in dados.get("ambientes", [])}
    z_piso_base = float(cfg_global.get("nivel_piso_base", 0.0))

    criadas = 0
    for m in dados.get("moveis", []):
        if not m.get("ativo", True):
            continue
        mt = str(m.get("material_tampo") or "Sem Tampo")
        if not any(k in mt.lower() for k in ("granito", "quartzo", "mármore", "marmore", "quartzito", "porcelanato")):
            continue
        ref_tag = f"MOV:{m['id']}"
        if ref_tag in refs_exist:
            continue

        amb_n = str(m.get("ambiente") or "")
        z_piso = float(amb_por_nome.get(amb_n, {}).get("nivel_piso", z_piso_base))
        eh_banh = any(k in (amb_n + " " + str(m.get("categoria", ""))).lower() for k in ("banh", "lavab", "wc"))
        tp = "Bancada de Banheiro / Lavabo" if eh_banh else "Bancada de Cozinha"
        prox = _prox_num_peca(dados["marmoraria"])
        peca = criar_peca_marmoraria(
            tp,
            idx=prox,
            cx=float(m["cx"]),
            cy=float(m["cy"]),
            ambiente=amb_n,
            rotacao_graus=float(m.get("rotacao_graus", 0.0)),
            z_piso_ambiente=z_piso,
            origem_ref=ref_tag,
        )
        peca["nome"] = f"Bancada {m['nome']}"[:42]
        peca["pedra"] = mt if mt in OPCOES_PEDRA_MARMORARIA else "Granito Preto São Gabriel"
        peca["comprimento"] = round(float(m["largura"]) + 0.02, 4)
        peca["profundidade"] = round(float(m["profundidade"]) + 0.02, 4)
        peca["z_topo"] = round(float(m["z_base"]) + float(m["altura"]), 4)
        peca["alt_saia"] = max(0.04, float(m.get("esp_tampo", 0.04)))
        dados["marmoraria"].append(normalizar_peca_marmoraria(peca, idx=prox))
        refs_exist.add(ref_tag)
        criadas += 1

    return criadas


# ==============================================================================
# TRANSFORMAÇÃO LOCAL -> MUNDO & ALINHAMENTO EM PAREDES / CANTOS
# ==============================================================================

def _eixos_peca(peca: dict):
    rad = math.radians(float(peca.get("rotacao_graus", 0.0)))
    c, s = math.cos(rad), math.sin(rad)
    return (c, s), (-s, c)


def _local_para_mundo(peca: dict, u_loc: float, d_loc: float, z_abs: float) -> tuple[float, float, float]:
    (ux, uy), (dx, dy) = _eixos_peca(peca)
    cx, cy = float(peca["cx"]), float(peca["cy"])
    return (cx + u_loc * ux + d_loc * dx, cy + u_loc * uy + d_loc * dy, float(z_abs))


def alinhar_peca_parede_ambiente(peca: dict, amb_obj: dict, parede: str, folga_m: float = 0.0) -> dict:
    bx0, by0, bx1, by1 = amb_obj["bounds"]
    p = float(peca["profundidade"])
    folga = max(0.0, float(folga_m))
    if "Norte" in parede:
        peca["rotacao_graus"] = 0.0
        peca["cy"] = round(by1 - p / 2.0 - folga, 4)
        peca["cx"] = round(0.5 * (bx0 + bx1), 4)
    elif "Sul" in parede:
        peca["rotacao_graus"] = 180.0
        peca["cy"] = round(by0 + p / 2.0 + folga, 4)
        peca["cx"] = round(0.5 * (bx0 + bx1), 4)
    elif "Leste" in parede:
        peca["rotacao_graus"] = 270.0
        peca["cx"] = round(bx1 - p / 2.0 - folga, 4)
        peca["cy"] = round(0.5 * (by0 + by1), 4)
    elif "Oeste" in parede:
        peca["rotacao_graus"] = 90.0
        peca["cx"] = round(bx0 + p / 2.0 + folga, 4)
        peca["cy"] = round(0.5 * (by0 + by1), 4)
    peca["ambiente"] = amb_obj["nome"]
    peca["z_piso_ref"] = round(float(amb_obj.get("nivel_piso", 0.0)), 4)
    return normalizar_peca_marmoraria(peca)


def alinhar_peca_canto_ambiente(peca: dict, amb_obj: dict, canto: str, folga_m: float = 0.0) -> dict:
    bx0, by0, bx1, by1 = amb_obj["bounds"]
    rad = math.radians(float(peca.get("rotacao_graus", 0.0)))
    c, s = abs(math.cos(rad)), abs(math.sin(rad))
    hx = 0.5 * (float(peca["comprimento"]) * c + float(peca["profundidade"]) * s)
    hy = 0.5 * (float(peca["comprimento"]) * s + float(peca["profundidade"]) * c)
    folga = max(0.0, float(folga_m))

    if "Noroeste" in canto:
        peca["cx"], peca["cy"] = round(bx0 + hx + folga, 4), round(by1 - hy - folga, 4)
    elif "Nordeste" in canto:
        peca["cx"], peca["cy"] = round(bx1 - hx - folga, 4), round(by1 - hy - folga, 4)
    elif "Sudoeste" in canto:
        peca["cx"], peca["cy"] = round(bx0 + hx + folga, 4), round(by0 + hy + folga, 4)
    elif "Sudeste" in canto:
        peca["cx"], peca["cy"] = round(bx1 - hx - folga, 4), round(by0 + hy + folga, 4)

    peca["ambiente"] = amb_obj["nome"]
    peca["z_piso_ref"] = round(float(amb_obj.get("nivel_piso", 0.0)), 4)
    return normalizar_peca_marmoraria(peca)


# ==============================================================================
# GERADOR PARAMÉTRICO DE PEÇAS LOCAIS (3D + 2D)
# ==============================================================================

def _box_abs(u0, u1, d0, d1, z0, z1, parte: str) -> dict | None:
    if (u1 - u0) < 0.004 or (d1 - d0) < 0.004 or (z1 - z0) < 0.004:
        return None
    return {
        "u0": float(u0), "u1": float(u1),
        "d0": float(d0), "d1": float(d1),
        "z0": float(z0), "z1": float(z1),
        "parte": parte,
    }


def gerar_pecas_locais_marmoraria(peca: dict) -> dict:
    """
    Constrói todos os blocos geométricos reais da peça de marmoraria:
    - Bancadas: tampo, saia frontal/lateral, frontão traseiro/laterais, ilharga esquerda/direita até o piso
    - Soleira / Peitoril / Tento: chapa na espessura exata
    - Sóculo: base completa até z_topo
    - Nicho: moldura 4 lados + fundo embutido
    """
    p = normalizar_peca_marmoraria(dict(peca))
    L, P, E = p["comprimento"], p["profundidade"], p["espessura"]
    hL, hP = L / 2.0, P / 2.0
    zt = p["z_topo"]
    cl = p["classe"]
    blocos: list[dict] = []

    def add_b(u0, u1, d0, d1, z0, z1, parte):
        b = _box_abs(u0, u1, d0, d1, z0, z1, parte)
        if b:
            blocos.append(b)

    if cl == "nicho":
        h_n = max(0.15, p["alt_saia"] or 0.35)
        zb = zt - h_n
        add_b(-hL, hL, -hP, hP, zb, zb + E, "base_nicho")
        add_b(-hL, hL, -hP, hP, zt - E, zt, "topo_nicho")
        add_b(-hL, -hL + E, -hP, hP, zb + E, zt - E, "lat_nicho")
        add_b(hL - E, hL, -hP, hP, zb + E, zt - E, "lat_nicho")
        add_b(-hL + E, hL - E, hP - E, hP, zb + E, zt - E, "fundo_nicho")
        return {"peca": p, "blocos": blocos}

    if cl == "soculo":
        h_s = max(0.04, p["alt_saia"] or 0.10)
        add_b(-hL, hL, -hP, hP, zt - h_s, zt, "soculo")
        return {"peca": p, "blocos": blocos}

    if cl in ("soleira", "peitoril", "tento"):
        add_b(-hL, hL, -hP, hP, zt - E, zt, cl)
        return {"peca": p, "blocos": blocos}

    # Bancadas e Ilhas
    # 1. Tampo horizontal
    add_b(-hL, hL, -hP, hP, zt - E, zt, "tampo")

    ilh = p["ilharga"]
    tem_ilh_e = ilh in ("Ilharga Esquerda", "Ambas (Cascata / Pórtico)")
    tem_ilh_d = ilh in ("Ilharga Direita", "Ambas (Cascata / Pórtico)")

    # 2. Saia frontal + saias laterais (onde não há ilharga)
    saia = p["alt_saia"]
    if saia > E + 0.004:
        z_s0 = zt - saia
        u_sa = -hL + (E if tem_ilh_e else 0.0)
        u_sb = hL - (E if tem_ilh_d else 0.0)
        add_b(u_sa, u_sb, -hP, -hP + E, z_s0, zt - E, "saia_frontal")
        if not tem_ilh_e:
            add_b(-hL, -hL + E, -hP + E, hP, z_s0, zt - E, "saia_esq")
        if not tem_ilh_d:
            add_b(hL - E, hL, -hP + E, hP, z_s0, zt - E, "saia_dir")

    # 3. Frontão traseiro + laterais
    front = p["alt_frontao"]
    if front > 0.005:
        add_b(-hL, hL, hP - E, hP, zt, zt + front, "frontao_fundo")
        if p["frontao_esq"]:
            add_b(-hL, -hL + E, -hP, hP - E, zt, zt + front, "frontao_esq")
        if p["frontao_dir"]:
            add_b(hL - E, hL, -hP, hP - E, zt, zt + front, "frontao_dir")

    # 4. Ilhargas verticais em 45° descendo até o piso
    if tem_ilh_e:
        add_b(-hL, -hL + E, -hP, hP, zt - p["alt_ilharga"], zt - E, "ilharga_esq")
    if tem_ilh_d:
        add_b(hL - E, hL, -hP, hP, zt - p["alt_ilharga"], zt - E, "ilharga_dir")

    return {"peca": p, "blocos": blocos}


# ==============================================================================
# ADAPTADOR 1: MALHAS 3D (`motor_3d_ifc.py`)
# ==============================================================================

def gerar_malhas_3d_marmoraria(pecas: list[dict]) -> dict:
    malhas_m = []
    pontos_m = []

    for idx, p_in in enumerate(pecas or [], start=1):
        p = normalizar_peca_marmoraria(dict(p_in), idx=idx)
        if not p["ativo"]:
            continue
        pac = gerar_pecas_locais_marmoraria(p)
        for b in pac["blocos"]:
            v = [
                _local_para_mundo(p, b["u0"], b["d0"], b["z0"]),
                _local_para_mundo(p, b["u1"], b["d0"], b["z0"]),
                _local_para_mundo(p, b["u1"], b["d1"], b["z0"]),
                _local_para_mundo(p, b["u0"], b["d1"], b["z0"]),
                _local_para_mundo(p, b["u0"], b["d0"], b["z1"]),
                _local_para_mundo(p, b["u1"], b["d0"], b["z1"]),
                _local_para_mundo(p, b["u1"], b["d1"], b["z1"]),
                _local_para_mundo(p, b["u0"], b["d1"], b["z1"]),
            ]
            q = [
                (0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
                (2, 3, 7, 6), (1, 2, 6, 5), (3, 0, 4, 7),
            ]
            malhas_m.append((v, q))

        area_m2 = calcular_area_chapa_m2(p)
        z_top_lbl = p["z_topo"] + p["alt_frontao"] + 0.05
        pontos_m.append(
            {
                "id": p["id"],
                "nome": p["nome"],
                "x": p["cx"],
                "y": p["cy"],
                "z": round(z_top_lbl, 4),
                "info": (
                    f"<b>🪨 {p['id']} — {p['nome']}</b><br>"
                    f"{p['tipo_peca']} • {p['pedra']} ({p['acabamento_sup']})<br>"
                    f"Dim: {p['comprimento']:.2f} × {p['profundidade']:.2f} m | Topo Z: {p['z_topo']:+.2f}m | {p['ilharga']}<br>"
                    f"Chapa líq.: {area_m2:.2f} m²"
                ),
            }
        )

    return {"malhas": malhas_m, "pontos_marmoraria": pontos_m}


# ==============================================================================
# ADAPTADOR 2: PROJEÇÃO 2D COM OCLUSÃO (`motor_vistas_cortes.py`)
# ==============================================================================

def projetar_marmoraria_para_vista_2d(
    pecas: list[dict],
    proj_fn,
    L_plano: float,
    profundidade: float,
    eh_vista_interna: bool = False,
    eh_fachada: bool = False,
    amb_alvo: str | None = None,
) -> tuple[list[dict], list[dict]]:
    from shapely.geometry import box as sh_box

    itens_vista: list[dict] = []
    segs_corte: list[dict] = []

    for idx, p_in in enumerate(pecas or [], start=1):
        p = normalizar_peca_marmoraria(dict(p_in), idx=idx)
        if not p["ativo"]:
            continue
        if eh_fachada and p["classe"] != "peitoril":
            continue
        if eh_vista_interna and amb_alvo and p["ambiente"] and p["ambiente"] != amb_alvo:
            continue

        pac = gerar_pecas_locais_marmoraria(p)
        for b in pac["blocos"]:
            cantos_xy = [
                _local_para_mundo(p, b["u0"], b["d0"], 0.0)[:2],
                _local_para_mundo(p, b["u1"], b["d0"], 0.0)[:2],
                _local_para_mundo(p, b["u1"], b["d1"], 0.0)[:2],
                _local_para_mundo(p, b["u0"], b["d1"], 0.0)[:2],
            ]
            uvs = [proj_fn(px, py) for px, py in cantos_xy]
            us, vs = [q[0] for q in uvs], [q[1] for q in uvs]
            if max(vs) < -0.02 or min(vs) > profundidade:
                continue
            ua, ub = max(0.0, min(us)), min(L_plano, max(us))
            za, zb = b["z0"], b["z1"]
            if (ub - ua) < 0.005 or (zb - za) < 0.005:
                continue

            if (not eh_fachada) and min(vs) <= 0.01 and max(vs) >= -0.01:
                segs_corte.append({"camada": "marmoraria", "pts": [(ua, za), (ub, za), (ub, zb), (ua, zb), (ua, za)]})
            else:
                itens_vista.append(
                    {
                        "kind": "objeto",
                        "v": max(0.003, min(vs)),
                        "poly": sh_box(ua, za, ub, zb),
                        "camada": "marmoraria",
                        "chave_oculta": "moveis",
                        "opaco": True,
                        "obj": p,
                    }
                )

    return itens_vista, segs_corte


# ==============================================================================
# ADAPTADOR 3: PRÉVIA TÉCNICA SVG (PLANTA + FRONTAL + CORTE LATERAL COTADOS)
# ==============================================================================

def gerar_svg_peca_marmoraria(
    peca: dict,
    largura_px: int = 560,
    altura_px: int = 330,
    tema_escuro: bool = True,
) -> str:
    """
    Desenha 3 vistas técnicas cotadas da peça de marmoraria em SVG:
    - Superior esquerda: PLANTA SUPERIOR (com frontões, recortes de cuba e cooktop cotados)
    - Inferior esquerda: VISTA FRONTAL (tampo, saia, frontão, ilhargas até o piso)
    - Direita: CORTE LATERAL (profundidade, saia, frontão, espessura da pedra, pingadeira)
    """
    p = normalizar_peca_marmoraria(dict(peca))
    L, P, E = p["comprimento"], p["profundidade"], p["espessura"]
    cl = p["classe"]
    area_m2 = calcular_area_chapa_m2(p)

    bg = "#0f172a" if tema_escuro else "#ffffff"
    borda = "#334155" if tema_escuro else "#cbd5e1"
    cor_pedra = "#e2e8f0" if tema_escuro else "#0f172a"
    fill_pedra = "rgba(148, 163, 184, 0.20)" if tema_escuro else "rgba(100, 116, 139, 0.14)"
    cor_rec = "#38bdf8"
    cor_cook = "#fb923c"
    cor_cota = "#f87171" if tema_escuro else "#dc2626"
    cor_sub = "#94a3b8" if tema_escuro else "#475569"

    tem_ilh_e = p["ilharga"] in ("Ilharga Esquerda", "Ambas (Cascata / Pórtico)")
    tem_ilh_d = p["ilharga"] in ("Ilharga Direita", "Ambas (Cascata / Pórtico)")

    # Altura visível da vista frontal (em metros)
    if cl == "nicho":
        H_vis = max(0.15, p["alt_saia"] or 0.35)
    elif cl == "soculo":
        H_vis = max(0.06, p["alt_saia"] or 0.10)
    elif cl in ("soleira", "peitoril", "tento"):
        H_vis = max(0.05, E * 2.0)
    else:
        h_abaixo = p["alt_ilharga"] if (tem_ilh_e or tem_ilh_d) else max(E, p["alt_saia"])
        H_vis = h_abaixo + p["alt_frontao"]

    pad_t, pad_b, pad_l, pad_r = 56, 34, 24, 58
    gap_x_m = max(0.22, L * 0.16)
    gap_y_m = max(0.24, P * 0.35)

    w_tot_m = L + gap_x_m + max(0.25, P)
    h_tot_m = max(0.18, P) + gap_y_m + max(0.25, H_vis)

    area_w = largura_px - pad_l - pad_r
    area_h = altura_px - pad_t - pad_b
    esc = min(area_w / w_tot_m, area_h / h_tot_m)

    ox_pl = pad_l + 0.5 * (area_w - w_tot_m * esc)
    oy_pl_top = pad_t
    oy_pl_bot = oy_pl_top + P * esc

    oy_fr_top = oy_pl_bot + gap_y_m * esc
    oy_fr_bot = oy_fr_top + H_vis * esc

    ox_lat = ox_pl + (L + gap_x_m) * esc

    sub1 = f"{p['ambiente'] or 'Geral'} • {p['pedra']} ({p['acabamento_sup']}) • Borda: {p['borda']} • Esp.: {int(round(E*1000))}mm"
    sub2 = f"Dim: {L:.2f} × {P:.2f} m | Topo Z: {p['z_topo']:+.2f}m | {p['ilharga']} | Chapa líq.: {area_m2:.2f} m²"

    elems = [
        f'<rect x="1" y="1" width="{largura_px - 2}" height="{altura_px - 2}" rx="8" fill="{bg}" stroke="{borda}" stroke-width="1.2"/>',
        f'<text x="12" y="18" font-family="sans-serif" font-size="11.5" font-weight="bold" fill="{cor_pedra}">🪨 {html.escape(p["id"])} — {html.escape(p["nome"])} ({html.escape(p["tipo_peca"])})</text>',
        f'<text x="12" y="32" font-family="sans-serif" font-size="8.6" fill="{cor_sub}">{html.escape(sub1[:96])}</text>',
        f'<text x="12" y="44" font-family="sans-serif" font-size="8.5" fill="{cor_rec}">{html.escape(sub2[:96])}</text>',
    ]

    # ---- 1) PLANTA SUPERIOR ----
    elems.append(f'<text x="{ox_pl:.1f}" y="{oy_pl_top - 4:.1f}" font-family="sans-serif" font-size="8" font-weight="bold" fill="{cor_sub}">PLANTA SUPERIOR</text>')
    elems.append(f'<rect x="{ox_pl:.1f}" y="{oy_pl_top:.1f}" width="{L * esc:.1f}" height="{max(5.0, P * esc):.1f}" fill="{fill_pedra}" stroke="{cor_pedra}" stroke-width="1.5"/>')

    # Frontões na planta (fundo = topo da planta)
    if cl == "bancada" and p["alt_frontao"] > 0.005:
        ef_px = max(2.2, E * esc)
        elems.append(f'<rect x="{ox_pl:.1f}" y="{oy_pl_top:.1f}" width="{L * esc:.1f}" height="{ef_px:.1f}" fill="{cor_rec}" opacity="0.65"/>')
        if p["frontao_esq"]:
            elems.append(f'<rect x="{ox_pl:.1f}" y="{oy_pl_top:.1f}" width="{ef_px:.1f}" height="{P * esc:.1f}" fill="{cor_rec}" opacity="0.65"/>')
        if p["frontao_dir"]:
            elems.append(f'<rect x="{ox_pl + L * esc - ef_px:.1f}" y="{oy_pl_top:.1f}" width="{ef_px:.1f}" height="{P * esc:.1f}" fill="{cor_rec}" opacity="0.65"/>')

    # Recorte de Cuba na planta
    if cl == "bancada" and p["tipo_cuba"] != "Sem Cuba" and p["larg_cuba"] > 0.04:
        cx_c = ox_pl + p["pos_cuba_x"] * esc
        cy_c = oy_pl_top + 0.54 * P * esc
        cw_px = p["larg_cuba"] * esc
        cp_px = p["prof_cuba"] * esc
        elems.append(f'<rect x="{cx_c - cw_px/2:.1f}" y="{cy_c - cp_px/2:.1f}" width="{cw_px:.1f}" height="{cp_px:.1f}" rx="3" fill="rgba(56,189,248,0.18)" stroke="{cor_rec}" stroke-width="1.4" stroke-dasharray="4,2"/>')
        elems.append(f'<circle cx="{cx_c:.1f}" cy="{cy_c:.1f}" r="2.2" fill="{cor_rec}"/>')
        elems.append(f'<text x="{cx_c:.1f}" y="{cy_c + cp_px/2 + 9:.1f}" text-anchor="middle" font-family="sans-serif" font-size="7.5" fill="{cor_rec}">CUBA {p["larg_cuba"]:.2f}x{p["prof_cuba"]:.2f} (@{p["pos_cuba_x"]:.2f}m)</text>')

    # Recorte de Cooktop na planta
    if cl == "bancada" and p["tipo_cooktop"] != "Sem Cooktop" and p["larg_cooktop"] > 0.04:
        cx_k = ox_pl + p["pos_cooktop_x"] * esc
        cy_k = oy_pl_top + 0.52 * P * esc
        kw_px = p["larg_cooktop"] * esc
        kp_px = p["prof_cooktop"] * esc
        elems.append(f'<rect x="{cx_k - kw_px/2:.1f}" y="{cy_k - kp_px/2:.1f}" width="{kw_px:.1f}" height="{kp_px:.1f}" rx="2" fill="rgba(251,146,60,0.16)" stroke="{cor_cook}" stroke-width="1.4" stroke-dasharray="4,2"/>')
        elems.append(f'<text x="{cx_k:.1f}" y="{cy_k + kp_px/2 + 9:.1f}" text-anchor="middle" font-family="sans-serif" font-size="7.5" fill="{cor_cook}">COOK {p["larg_cooktop"]:.2f}x{p["prof_cooktop"]:.2f} (@{p["pos_cooktop_x"]:.2f}m)</text>')

    # Orelhas de peitoril
    if cl == "peitoril" and p["orelha_m"] > 0.005:
        or_px = p["orelha_m"] * esc
        elems.append(f'<line x1="{ox_pl + or_px:.1f}" y1="{oy_pl_top:.1f}" x2="{ox_pl + or_px:.1f}" y2="{oy_pl_bot:.1f}" stroke="{cor_rec}" stroke-width="1" stroke-dasharray="3,2"/>')
        elems.append(f'<line x1="{ox_pl + L * esc - or_px:.1f}" y1="{oy_pl_top:.1f}" x2="{ox_pl + L * esc - or_px:.1f}" y2="{oy_pl_bot:.1f}" stroke="{cor_rec}" stroke-width="1" stroke-dasharray="3,2"/>')

    # Cota comprimento (abaixo da planta) e profundidade (à direita da planta)
    elems.append(f'<line x1="{ox_pl:.1f}" y1="{oy_pl_bot + 10:.1f}" x2="{ox_pl + L * esc:.1f}" y2="{oy_pl_bot + 10:.1f}" stroke="{cor_cota}" stroke-width="0.9"/>')
    elems.append(f'<text x="{ox_pl + 0.5 * L * esc:.1f}" y="{oy_pl_bot + 20:.1f}" text-anchor="middle" font-family="sans-serif" font-size="8.5" font-weight="bold" fill="{cor_cota}">L = {L:.2f} m</text>')
    elems.append(f'<line x1="{ox_pl + L * esc + 8:.1f}" y1="{oy_pl_top:.1f}" x2="{ox_pl + L * esc + 8:.1f}" y2="{oy_pl_bot:.1f}" stroke="{cor_cota}" stroke-width="0.9"/>')
    elems.append(f'<text x="{ox_pl + L * esc + 12:.1f}" y="{0.5 * (oy_pl_top + oy_pl_bot) + 3:.1f}" font-family="sans-serif" font-size="8" fill="{cor_cota}">P={P:.2f}m</text>')

    # ---- 2) VISTA FRONTAL + 3) CORTE LATERAL ----
    elems.append(f'<text x="{ox_pl:.1f}" y="{oy_fr_top - 4:.1f}" font-family="sans-serif" font-size="8" font-weight="bold" fill="{cor_sub}">VISTA FRONTAL</text>')
    elems.append(f'<text x="{ox_lat:.1f}" y="{oy_fr_top - 4:.1f}" font-family="sans-serif" font-size="8" font-weight="bold" fill="{cor_sub}">CORTE LATERAL</text>')

    y_tampo_top = oy_fr_top + (p["alt_frontao"] * esc if cl == "bancada" else 0.0)
    e_px = max(2.5, E * esc)
    p_px = max(8.0, P * esc)

    if cl == "bancada":
        # Frontão traseiro na frontal + lateral
        if p["alt_frontao"] > 0.005:
            hf_px = p["alt_frontao"] * esc
            elems.append(f'<rect x="{ox_pl:.1f}" y="{oy_fr_top:.1f}" width="{L * esc:.1f}" height="{hf_px:.1f}" fill="{fill_pedra}" stroke="{cor_rec}" stroke-width="1.2"/>')
            elems.append(f'<rect x="{ox_lat + p_px - e_px:.1f}" y="{oy_fr_top:.1f}" width="{e_px:.1f}" height="{hf_px:.1f}" fill="{fill_pedra}" stroke="{cor_rec}" stroke-width="1.2"/>')

        # Tampo + Saia na frontal e lateral
        h_saia_px = max(e_px, p["alt_saia"] * esc)
        elems.append(f'<rect x="{ox_pl:.1f}" y="{y_tampo_top:.1f}" width="{L * esc:.1f}" height="{h_saia_px:.1f}" fill="{fill_pedra}" stroke="{cor_pedra}" stroke-width="1.5"/>')
        # Tampo na lateral + saia frontal na lateral (frente à esquerda)
        elems.append(f'<rect x="{ox_lat:.1f}" y="{y_tampo_top:.1f}" width="{p_px:.1f}" height="{e_px:.1f}" fill="{fill_pedra}" stroke="{cor_pedra}" stroke-width="1.4"/>')
        if p["alt_saia"] > E + 0.003:
            elems.append(f'<rect x="{ox_lat:.1f}" y="{y_tampo_top + e_px:.1f}" width="{e_px:.1f}" height="{h_saia_px - e_px:.1f}" fill="{fill_pedra}" stroke="{cor_pedra}" stroke-width="1.4"/>')

        # Ilhargas descendo até o piso
        if tem_ilh_e or tem_ilh_d:
            hi_px = p["alt_ilharga"] * esc
            if tem_ilh_e:
                elems.append(f'<rect x="{ox_pl:.1f}" y="{y_tampo_top:.1f}" width="{max(3.0, e_px):.1f}" height="{hi_px:.1f}" fill="rgba(56,189,248,0.22)" stroke="{cor_pedra}" stroke-width="1.5"/>')
            if tem_ilh_d:
                elems.append(f'<rect x="{ox_pl + L * esc - max(3.0, e_px):.1f}" y="{y_tampo_top:.1f}" width="{max(3.0, e_px):.1f}" height="{hi_px:.1f}" fill="rgba(56,189,248,0.22)" stroke="{cor_pedra}" stroke-width="1.5"/>')
            # Ilharga em vista no corte lateral
            elems.append(f'<rect x="{ox_lat:.1f}" y="{y_tampo_top:.1f}" width="{p_px:.1f}" height="{hi_px:.1f}" fill="none" stroke="{cor_rec}" stroke-width="1.2" stroke-dasharray="4,2"/>')
    elif cl == "nicho":
        hn_px = H_vis * esc
        elems.append(f'<rect x="{ox_pl:.1f}" y="{oy_fr_top:.1f}" width="{L * esc:.1f}" height="{hn_px:.1f}" fill="{fill_pedra}" stroke="{cor_pedra}" stroke-width="1.5"/>')
        elems.append(f'<rect x="{ox_pl + e_px:.1f}" y="{oy_fr_top + e_px:.1f}" width="{max(4.0, L * esc - 2*e_px):.1f}" height="{max(4.0, hn_px - 2*e_px):.1f}" fill="none" stroke="{cor_rec}" stroke-width="1.1"/>')
        elems.append(f'<rect x="{ox_lat:.1f}" y="{oy_fr_top:.1f}" width="{p_px:.1f}" height="{hn_px:.1f}" fill="{fill_pedra}" stroke="{cor_pedra}" stroke-width="1.5"/>')
    else:
        hv_px = max(6.0, H_vis * esc * 0.55)
        elems.append(f'<rect x="{ox_pl:.1f}" y="{oy_fr_top:.1f}" width="{L * esc:.1f}" height="{hv_px:.1f}" fill="{fill_pedra}" stroke="{cor_pedra}" stroke-width="1.5"/>')
        elems.append(f'<rect x="{ox_lat:.1f}" y="{oy_fr_top:.1f}" width="{p_px:.1f}" height="{hv_px:.1f}" fill="{fill_pedra}" stroke="{cor_pedra}" stroke-width="1.5"/>')
        if p["pingadeira"]:
            elems.append(f'<rect x="{ox_lat + 4:.1f}" y="{oy_fr_top + hv_px - 3:.1f}" width="3" height="3" fill="{cor_cota}"/>')
            elems.append(f'<text x="{ox_lat:.1f}" y="{oy_fr_top + hv_px + 12:.1f}" font-family="sans-serif" font-size="7.5" fill="{cor_cota}">PINGADEIRA</text>')

    # Cota altura total à direita da lateral
    x_ch = ox_lat + p_px + 10
    elems.append(f'<line x1="{x_ch:.1f}" y1="{oy_fr_top:.1f}" x2="{x_ch:.1f}" y2="{oy_fr_bot:.1f}" stroke="{cor_cota}" stroke-width="0.9"/>')
    lbl_h = f"H={H_vis:.2f}m" if cl in ("bancada", "nicho", "soculo") else f"E={int(round(E*1000))}mm"
    elems.append(f'<text x="{x_ch + 4:.1f}" y="{0.5 * (oy_fr_top + oy_fr_bot) + 3:.1f}" font-family="sans-serif" font-size="8" fill="{cor_cota}">{lbl_h}</text>')

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{largura_px}" height="{altura_px}" '
        f'viewBox="0 0 {largura_px} {altura_px}">' + "".join(elems) + "</svg>"
    )


# ==============================================================================
# ADAPTADOR 4: QUADRO EXECUTIVO + RESUMO DE CHAPAS + PRANCHA DXF 1:1 (MARMORISTA)
# ==============================================================================

def montar_dados_quadro_marmoraria(
    pecas: list[dict],
    agrupar_iguais: bool = False,
    incluir_obs: bool = True,
    perda_pct: float = 15.0,
) -> tuple[list[str], list[list[str]], list[dict], int]:
    """
    Retorna `(colunas, linhas, resumo_por_pedra, total_pecas)`:
    - Quadro Executivo de Marmoraria (padrão idêntico ao de Esquadrias e Marcenaria)
    - Resumo de chapas (m² líquido e m² com perda %) agrupado por tipo de pedra.
    """
    ativos = [normalizar_peca_marmoraria(dict(p), idx=i) for i, p in enumerate(pecas or [], start=1) if p.get("ativo", True)]
    ativos.sort(key=lambda x: _chave_ordenacao_id(x["id"]))

    colunas = ["CÓDIGO", "AMBIENTE"]
    if agrupar_iguais:
        colunas.append("QTD.")
    colunas.extend(["PEÇA / TIPO", "PEDRA / MATERIAL", "COMP. (m)", "PROF. (m)", "ESP. (mm)", "CHAPA (m²)"])
    if incluir_obs:
        colunas.append("ILHARGA, RECORTES & ACABAMENTO")

    linhas = []
    por_pedra: dict[str, dict] = {}
    for p in ativos:
        ar = calcular_area_chapa_m2(p)
        rp = por_pedra.setdefault(p["pedra"], {"pedra": p["pedra"], "qtd_pecas": 0, "area_liquida_m2": 0.0})
        rp["qtd_pecas"] += 1
        rp["area_liquida_m2"] += ar

    fator_p = 1.0 + max(0.0, float(perda_pct)) / 100.0
    resumo_pedras = []
    for rp in sorted(por_pedra.values(), key=lambda x: -x["area_liquida_m2"]):
        liq = round(rp["area_liquida_m2"], 2)
        resumo_pedras.append(
            {
                "Pedra / Material": rp["pedra"],
                "Qtd. Peças": rp["qtd_pecas"],
                "Área Líquida (m²)": liq,
                f"Área c/ +{perda_pct:.0f}% Perda (m²)": round(liq * fator_p, 2),
            }
        )

    if not agrupar_iguais:
        for p in ativos:
            row = [
                p["id"],
                p["ambiente"] or "-",
                p["nome"],
                p["pedra"],
                f"{p['comprimento']:.2f}",
                f"{p['profundidade']:.2f}",
                f"{int(round(p['espessura'] * 1000))}",
                f"{calcular_area_chapa_m2(p):.2f}",
            ]
            if incluir_obs:
                row.append(gerar_descricao_peca_marmoraria(p))
            linhas.append(row)
    else:
        grupos: dict[tuple, list[dict]] = {}
        for p in ativos:
            desc = gerar_descricao_peca_marmoraria(p) if incluir_obs else ""
            ch = (p["tipo_peca"], p["pedra"], round(p["comprimento"], 2), round(p["profundidade"], 2), round(p["espessura"], 3), desc)
            grupos.setdefault(ch, []).append(p)
        for lst in sorted(grupos.values(), key=lambda g: _chave_ordenacao_id(g[0]["id"])):
            p0 = lst[0]
            ar_tot = sum(calcular_area_chapa_m2(x) for x in lst)
            row = [
                ", ".join(x["id"] for x in lst),
                ", ".join(dict.fromkeys(x["ambiente"] or "-" for x in lst)),
                str(len(lst)),
                p0["nome"],
                p0["pedra"],
                f"{p0['comprimento']:.2f}",
                f"{p0['profundidade']:.2f}",
                f"{int(round(p0['espessura'] * 1000))}",
                f"{ar_tot:.2f}",
            ]
            if incluir_obs:
                row.append(gerar_descricao_peca_marmoraria(p0))
            linhas.append(row)

    return colunas, linhas, resumo_pedras, len(ativos)


def exportar_detalhes_marmoraria_dxf(
    pecas: list[dict],
    colunas: int = 2,
    escala: float = 1.0,
    incluir_quadro: bool = True,
    agrupar_iguais: bool = False,
    incluir_obs: bool = True,
    perda_pct: float = 15.0,
) -> bytes:
    """
    Exporta Prancha Executiva de Marmoraria 1:1 em DXF para o Marmorista:
    - Quadro Executivo completo + Resumo de Área de Chapas por Pedra (com perda %)
    - Prancha 1:1 cotada de cada peça: Planta Superior (com frontões e recortes de cuba/cooktop cotados
      a partir da borda esquerda), Vista Frontal (com saia, frontão e ilhargas em 45°) e Corte Lateral.
    """
    import ezdxf

    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    if "DASHED" not in doc.linetypes:
        try:
            doc.linetypes.add("DASHED", pattern=[0.16, 0.10, -0.06], description="Tracejado _ _ _")
        except Exception:
            pass
    lt_dash = "DASHED" if "DASHED" in doc.linetypes else "CONTINUOUS"

    for ly, cor, lw, lt in [
        ("ARQ_MARM_PEDRA", 7, 25, "CONTINUOUS"),
        ("ARQ_MARM_FRONTAO", 4, 20, "CONTINUOUS"),
        ("ARQ_MARM_RECORTE", 30, 18, lt_dash),
        ("ARQ_MARM_COTAS", 1, 13, "CONTINUOUS"),
        ("ARQ_MARM_TEXTO", 2, 18, "CONTINUOUS"),
        ("ARQ_MARM_QUADRO", 8, 13, "CONTINUOUS"),
        ("ARQ_MARM_TAB_BORDAS", 7, 35, "CONTINUOUS"),
        ("ARQ_MARM_TAB_FUNDO", 253, 9, "CONTINUOUS"),
    ]:
        if ly not in doc.layers:
            doc.layers.add(ly, color=cor, lineweight=lw, linetype=lt)

    ativos = [normalizar_peca_marmoraria(dict(p), idx=i) for i, p in enumerate(pecas or [], start=1) if p.get("ativo", True)]
    ativos.sort(key=lambda x: _chave_ordenacao_id(x["id"]))
    if not ativos:
        stream = io.StringIO()
        doc.write(stream)
        return stream.getvalue().encode("utf-8")

    s = max(0.20, float(escala))
    x_prancha = 0.0

    # 1. Quadro Executivo de Marmoraria + Resumo por Pedra
    if incluir_quadro:
        cols_q, rows_q, resumo_p, tot_q = montar_dados_quadro_marmoraria(
            ativos, agrupar_iguais=agrupar_iguais, incluir_obs=incluir_obs, perda_pct=perda_pct
        )
        h_tit, h_cab, h_lin, h_rod = 0.48 * s, 0.38 * s, 0.32 * s, 0.36 * s
        largs = []
        for c_i, col in enumerate(cols_q):
            mc = max([len(col)] + [len(str(r[c_i])) for r in rows_q])
            cu = col.upper()
            if "ILHARGA" in cu or "RECORT" in cu:
                wc = max(5.2, min(13.0, mc * 0.085 + 0.5)) * s
            elif "PEDRA" in cu or "PEÇA" in cu:
                wc = max(2.6, min(4.8, mc * 0.10 + 0.4)) * s
            elif "AMBIENTE" in cu:
                wc = max(2.0, min(4.0, mc * 0.10 + 0.4)) * s
            else:
                wc = max(1.15, mc * 0.105 + 0.30) * s
            largs.append(wc)
        ltot = sum(largs)
        yc = 0.0
        try:
            ht = msp.add_hatch(dxfattribs={"layer": "ARQ_MARM_TAB_FUNDO"})
            ht.set_solid_fill()
            ht.paths.add_polyline_path([(0, yc), (ltot, yc), (ltot, yc - h_tit), (0, yc - h_tit)], is_closed=True)
        except Exception:
            pass
        msp.add_lwpolyline([(0, yc), (ltot, yc), (ltot, yc - h_tit), (0, yc - h_tit)], close=True, dxfattribs={"layer": "ARQ_MARM_TAB_BORDAS"})
        msp.add_text("QUADRO EXECUTIVO DE MARMORARIA & PEDRAS ORNAMENTAIS", dxfattribs={"layer": "ARQ_MARM_TEXTO", "height": 0.16 * s}).set_placement((0.15 * s, yc - 0.32 * s))
        yc -= h_tit

        try:
            hc = msp.add_hatch(dxfattribs={"layer": "ARQ_MARM_TAB_FUNDO"})
            hc.set_solid_fill()
            hc.paths.add_polyline_path([(0, yc), (ltot, yc), (ltot, yc - h_cab), (0, yc - h_cab)], is_closed=True)
        except Exception:
            pass
        msp.add_lwpolyline([(0, yc), (ltot, yc), (ltot, yc - h_cab), (0, yc - h_cab)], close=True, dxfattribs={"layer": "ARQ_MARM_TAB_BORDAS"})
        xc = 0.0
        for wc, col in zip(largs, cols_q):
            msp.add_text(col, dxfattribs={"layer": "ARQ_MARM_TEXTO", "height": 0.10 * s}).set_placement((xc + 0.07 * s, yc - 0.25 * s))
            xc += wc
        yc -= h_cab
        y_top_d = yc
        for row in rows_q:
            xc = 0.0
            for wc, val in zip(largs, row):
                msp.add_text(str(val)[:135], dxfattribs={"layer": "ARQ_MARM_PEDRA", "height": 0.088 * s}).set_placement((xc + 0.07 * s, yc - 0.21 * s))
                xc += wc
            yc -= h_lin
            msp.add_line((0, yc), (ltot, yc), dxfattribs={"layer": "ARQ_MARM_QUADRO"})
        xc = 0.0
        for wc in largs[:-1]:
            xc += wc
            msp.add_line((xc, y_top_d + h_cab), (xc, yc), dxfattribs={"layer": "ARQ_MARM_QUADRO"})
        msp.add_lwpolyline([(0, y_top_d), (ltot, y_top_d), (ltot, yc), (0, yc)], close=True, dxfattribs={"layer": "ARQ_MARM_TAB_BORDAS"})

        resumo_str = " | ".join(f"{r['Pedra / Material']}: {r['Área Líquida (m²)']:.2f}m² (c/ perda: {list(r.values())[-1]:.2f}m²)" for r in resumo_p[:4])
        msp.add_lwpolyline([(0, yc), (ltot, yc), (ltot, yc - h_rod), (0, yc - h_rod)], close=True, dxfattribs={"layer": "ARQ_MARM_TAB_BORDAS"})
        msp.add_text(f"TOTAL: {tot_q} PEÇAS | {resumo_str[:140]}", dxfattribs={"layer": "ARQ_MARM_TEXTO", "height": 0.10 * s}).set_placement((0.14 * s, yc - 0.24 * s))
        x_prancha = ltot + 1.50 * s

    # 2. Prancha 1:1 Cotada (Planta + Frontal + Corte Lateral de cada peça)
    max_l = max(p["comprimento"] + p["profundidade"] + 0.85 for p in ativos)
    max_h = max(p["profundidade"] + max(p["alt_ilharga"], p["alt_saia"], 0.20) + p["alt_frontao"] + 0.70 for p in ativos)
    cel_w = (max_l + 1.40) * s
    cel_h = (max_h + 1.55) * s
    n_cols = max(1, min(colunas, len(ativos)))

    msp.add_text("DETALHAMENTO EXECUTIVO DE MARMORARIA (PLANTA + FRONTAL + CORTE LATERAL — ESC. 1:1)", dxfattribs={"layer": "ARQ_MARM_TEXTO", "height": 0.15 * s}).set_placement((x_prancha, 0.25 * s))

    def _cota_h(xa, xb, yc, yref, txt):
        if abs(xb - xa) < 0.02:
            return
        ht = 0.062 * s
        msp.add_line((xa, yc), (xb, yc), dxfattribs={"layer": "ARQ_MARM_COTAS"})
        msp.add_line((xa, yref), (xa, yc - 0.025 * s), dxfattribs={"layer": "ARQ_MARM_COTAS"})
        msp.add_line((xb, yref), (xb, yc - 0.025 * s), dxfattribs={"layer": "ARQ_MARM_COTAS"})
        msp.add_text(txt, dxfattribs={"layer": "ARQ_MARM_COTAS", "height": ht}).set_placement((0.5 * (xa + xb) - len(txt) * ht * 0.28, yc + 0.025 * s))

    def _cota_v(ya, yb, xc, xref, txt):
        if abs(yb - ya) < 0.02:
            return
        ht = 0.062 * s
        msp.add_line((xc, ya), (xc, yb), dxfattribs={"layer": "ARQ_MARM_COTAS"})
        msp.add_line((xref, ya), (xc + 0.025 * s, ya), dxfattribs={"layer": "ARQ_MARM_COTAS"})
        msp.add_line((xref, yb), (xc + 0.025 * s, yb), dxfattribs={"layer": "ARQ_MARM_COTAS"})
        msp.add_text(txt, dxfattribs={"layer": "ARQ_MARM_COTAS", "height": ht, "rotation": 90}).set_placement((xc - 0.025 * s, 0.5 * (ya + yb) - len(txt) * ht * 0.28))

    for idx, p in enumerate(ativos):
        col, lin = idx % n_cols, idx // n_cols
        cx0, cy_top = x_prancha + col * cel_w, -lin * cel_h
        cy_bot = cy_top - cel_h
        msp.add_lwpolyline([(cx0, cy_top), (cx0 + cel_w, cy_top), (cx0 + cel_w, cy_bot), (cx0, cy_bot)], close=True, dxfattribs={"layer": "ARQ_MARM_QUADRO"})

        L_s, P_s, E_s = p["comprimento"] * s, p["profundidade"] * s, p["espessura"] * s
        cl = p["classe"]
        tem_ilh_e = p["ilharga"] in ("Ilharga Esquerda", "Ambas (Cascata / Pórtico)")
        tem_ilh_d = p["ilharga"] in ("Ilharga Direita", "Ambas (Cascata / Pórtico)")

        # Cabeçalho
        msp.add_text(f"{p['id']} - {p['nome']} ({p['ambiente'] or 'Geral'}) | {p['pedra']} ({p['acabamento_sup']})", dxfattribs={"layer": "ARQ_MARM_TEXTO", "height": 0.095 * s}).set_placement((cx0 + 0.12 * s, cy_top - 0.20 * s))
        msp.add_text(gerar_descricao_peca_marmoraria(p)[:125], dxfattribs={"layer": "ARQ_MARM_TEXTO", "height": 0.056 * s}).set_placement((cx0 + 0.12 * s, cy_top - 0.34 * s))

        # 1) PLANTA SUPERIOR
        ox_pl = cx0 + 0.45 * s
        oy_pl_top = cy_top - 0.56 * s
        oy_pl_bot = oy_pl_top - P_s
        msp.add_lwpolyline([(ox_pl, oy_pl_bot), (ox_pl + L_s, oy_pl_bot), (ox_pl + L_s, oy_pl_top), (ox_pl, oy_pl_top)], close=True, dxfattribs={"layer": "ARQ_MARM_PEDRA"})
        msp.add_text("PLANTA", dxfattribs={"layer": "ARQ_MARM_TEXTO", "height": 0.055 * s}).set_placement((ox_pl, oy_pl_top + 0.04 * s))

        if cl == "bancada" and p["alt_frontao"] > 0.005:
            msp.add_lwpolyline([(ox_pl, oy_pl_top - E_s), (ox_pl + L_s, oy_pl_top - E_s), (ox_pl + L_s, oy_pl_top), (ox_pl, oy_pl_top)], close=True, dxfattribs={"layer": "ARQ_MARM_FRONTAO"})
            if p["frontao_esq"]:
                msp.add_lwpolyline([(ox_pl, oy_pl_bot), (ox_pl + E_s, oy_pl_bot), (ox_pl + E_s, oy_pl_top), (ox_pl, oy_pl_top)], close=True, dxfattribs={"layer": "ARQ_MARM_FRONTAO"})
            if p["frontao_dir"]:
                msp.add_lwpolyline([(ox_pl + L_s - E_s, oy_pl_bot), (ox_pl + L_s, oy_pl_bot), (ox_pl + L_s, oy_pl_top), (ox_pl + L_s - E_s, oy_pl_top)], close=True, dxfattribs={"layer": "ARQ_MARM_FRONTAO"})

        if cl == "bancada" and p["tipo_cuba"] != "Sem Cuba" and p["larg_cuba"] > 0.04:
            xc_c = ox_pl + p["pos_cuba_x"] * s
            yc_c = oy_pl_bot + 0.46 * P_s
            hw_c, hp_c = 0.5 * p["larg_cuba"] * s, 0.5 * p["prof_cuba"] * s
            msp.add_lwpolyline([(xc_c - hw_c, yc_c - hp_c), (xc_c + hw_c, yc_c - hp_c), (xc_c + hw_c, yc_c + hp_c), (xc_c - hw_c, yc_c + hp_c)], close=True, dxfattribs={"layer": "ARQ_MARM_RECORTE"})
            msp.add_text(f"CUBA {p['larg_cuba']:.2f}x{p['prof_cuba']:.2f}", dxfattribs={"layer": "ARQ_MARM_TEXTO", "height": 0.048 * s}).set_placement((xc_c - hw_c, yc_c - 0.02 * s))
            _cota_h(ox_pl, xc_c, oy_pl_top + 0.14 * s, oy_pl_top, f"EIXO CUBA {p['pos_cuba_x']:.2f}")

        if cl == "bancada" and p["tipo_cooktop"] != "Sem Cooktop" and p["larg_cooktop"] > 0.04:
            xc_k = ox_pl + p["pos_cooktop_x"] * s
            yc_k = oy_pl_bot + 0.48 * P_s
            hw_k, hp_k = 0.5 * p["larg_cooktop"] * s, 0.5 * p["prof_cooktop"] * s
            msp.add_lwpolyline([(xc_k - hw_k, yc_k - hp_k), (xc_k + hw_k, yc_k - hp_k), (xc_k + hw_k, yc_k + hp_k), (xc_k - hw_k, yc_k + hp_k)], close=True, dxfattribs={"layer": "ARQ_MARM_RECORTE"})
            msp.add_text(f"COOK {p['larg_cooktop']:.2f}x{p['prof_cooktop']:.2f}", dxfattribs={"layer": "ARQ_MARM_TEXTO", "height": 0.048 * s}).set_placement((xc_k - hw_k, yc_k - 0.02 * s))

        _cota_h(ox_pl, ox_pl + L_s, oy_pl_bot - 0.16 * s, oy_pl_bot, f"L={p['comprimento']:.2f}")
        _cota_v(oy_pl_bot, oy_pl_top, ox_pl + L_s + 0.18 * s, ox_pl + L_s, f"P={p['profundidade']:.2f}")

        # 2) VISTA FRONTAL + 3) CORTE LATERAL
        oy_fr_base = cy_bot + 0.42 * s
        ox_lat = ox_pl + L_s + 0.65 * s
        if cl == "bancada":
            h_ab = (p["alt_ilharga"] if (tem_ilh_e or tem_ilh_d) else max(p["espessura"], p["alt_saia"])) * s
            y_t_top = oy_fr_base + h_ab
            h_saia_s = max(E_s, p["alt_saia"] * s)
            h_fr_s = p["alt_frontao"] * s
            # Frontal
            msp.add_lwpolyline([(ox_pl, y_t_top - h_saia_s), (ox_pl + L_s, y_t_top - h_saia_s), (ox_pl + L_s, y_t_top), (ox_pl, y_t_top)], close=True, dxfattribs={"layer": "ARQ_MARM_PEDRA"})
            if h_fr_s > 0.004:
                msp.add_lwpolyline([(ox_pl, y_t_top), (ox_pl + L_s, y_t_top), (ox_pl + L_s, y_t_top + h_fr_s), (ox_pl, y_t_top + h_fr_s)], close=True, dxfattribs={"layer": "ARQ_MARM_FRONTAO"})
            if tem_ilh_e:
                msp.add_lwpolyline([(ox_pl, oy_fr_base), (ox_pl + E_s, oy_fr_base), (ox_pl + E_s, y_t_top), (ox_pl, y_t_top)], close=True, dxfattribs={"layer": "ARQ_MARM_PEDRA"})
            if tem_ilh_d:
                msp.add_lwpolyline([(ox_pl + L_s - E_s, oy_fr_base), (ox_pl + L_s, oy_fr_base), (ox_pl + L_s, y_t_top), (ox_pl + L_s - E_s, y_t_top)], close=True, dxfattribs={"layer": "ARQ_MARM_PEDRA"})

            # Corte Lateral
            msp.add_lwpolyline([(ox_lat, y_t_top - E_s), (ox_lat + P_s, y_t_top - E_s), (ox_lat + P_s, y_t_top), (ox_lat, y_t_top)], close=True, dxfattribs={"layer": "ARQ_MARM_PEDRA"})
            if h_saia_s > E_s + 0.002:
                msp.add_lwpolyline([(ox_lat, y_t_top - h_saia_s), (ox_lat + E_s, y_t_top - h_saia_s), (ox_lat + E_s, y_t_top - E_s), (ox_lat, y_t_top - E_s)], close=True, dxfattribs={"layer": "ARQ_MARM_PEDRA"})
            if h_fr_s > 0.004:
                msp.add_lwpolyline([(ox_lat + P_s - E_s, y_t_top), (ox_lat + P_s, y_t_top), (ox_lat + P_s, y_t_top + h_fr_s), (ox_lat + P_s - E_s, y_t_top + h_fr_s)], close=True, dxfattribs={"layer": "ARQ_MARM_FRONTAO"})
            if tem_ilh_e or tem_ilh_d:
                msp.add_lwpolyline([(ox_lat, oy_fr_base), (ox_lat + P_s, oy_fr_base), (ox_lat + P_s, y_t_top), (ox_lat, y_t_top)], close=True, dxfattribs={"layer": "ARQ_MARM_RECORTE"})

            _cota_v(oy_fr_base, y_t_top + h_fr_s, ox_lat + P_s + 0.20 * s, ox_lat + P_s, f"H={(h_ab + h_fr_s)/s:.2f}")
            if p["alt_saia"] >= 0.03:
                _cota_v(y_t_top - h_saia_s, y_t_top, ox_pl - 0.16 * s, ox_pl, f"SAIA {p['alt_saia']:.2f}")
        else:
            h_p = max(E_s, (p["alt_saia"] if cl in ("nicho", "soculo") else p["espessura"]) * s)
            msp.add_lwpolyline([(ox_pl, oy_fr_base), (ox_pl + L_s, oy_fr_base), (ox_pl + L_s, oy_fr_base + h_p), (ox_pl, oy_fr_base + h_p)], close=True, dxfattribs={"layer": "ARQ_MARM_PEDRA"})
            msp.add_lwpolyline([(ox_lat, oy_fr_base), (ox_lat + P_s, oy_fr_base), (ox_lat + P_s, oy_fr_base + h_p), (ox_lat, oy_fr_base + h_p)], close=True, dxfattribs={"layer": "ARQ_MARM_PEDRA"})
            _cota_v(oy_fr_base, oy_fr_base + h_p, ox_lat + P_s + 0.18 * s, ox_lat + P_s, f"{h_p/s:.2f}")

        msp.add_text("VISTA FRONTAL", dxfattribs={"layer": "ARQ_MARM_TEXTO", "height": 0.055 * s}).set_placement((ox_pl, oy_fr_base - 0.16 * s))
        msp.add_text("CORTE LATERAL", dxfattribs={"layer": "ARQ_MARM_TEXTO", "height": 0.055 * s}).set_placement((ox_lat, oy_fr_base - 0.16 * s))

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")
