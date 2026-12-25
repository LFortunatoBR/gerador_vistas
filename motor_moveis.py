import base64
import copy
import html
import math
import re

from catalogos.catalogo_moveis import (
    OPCOES_CATEGORIA_MOVEL,
    OPCOES_COR_ACABAMENTO,
    OPCOES_ESPESSURA_CHAPA_MM,
    OPCOES_MATERIAL_CAIXA,
    OPCOES_MATERIAL_TAMPO,
    OPCOES_ORIENTACAO_MOVEL,
    OPCOES_PUXADOR,
    OPCOES_TIPO_FRENTE,
    OPCOES_TIPO_MODULO,
    PRESETS_CATEGORIA,
)


def _chave_ordenacao_id(codigo: str) -> tuple[str, int, str]:
    m = re.match(r"^([A-Za-z]+)(\d+)$", str(codigo or "").strip())
    if m:
        return (m.group(1).upper(), int(m.group(2)), str(codigo))
    return (str(codigo).upper(), 999999, str(codigo))


def _parse_larguras_portas(larguras_str: str, qtd_portas: int, largura_mod: float) -> list[float]:
    """
    Converte uma string opcional como '0.45, 0.35' em larguras exatas de portas dentro de um módulo.
    Se vazia ou inválida, divide igualmente em `qtd_portas`.
    """
    n = max(1, int(qtd_portas))
    txt = str(larguras_str or "").strip()
    if txt:
        vals = []
        for ped in re.split(r"[,;/\s]+", txt):
            ped_c = ped.strip().replace(",", ".")
            if not ped_c:
                continue
            try:
                v = float(ped_c)
                if v > 0.05:
                    vals.append(v)
            except Exception:
                pass
        if vals:
            soma = sum(vals)
            if soma > 1e-4:
                return [largura_mod * (v / soma) for v in vals]
    return [largura_mod / float(n)] * n


def _normalizar_modulo_item(mod: dict, largura_padrao: float = 0.60) -> dict:
    tipo = str(mod.get("tipo") or "Portas de Abrir")
    if tipo not in OPCOES_TIPO_MODULO:
        tipo = "Portas de Abrir"
    nicho = bool(mod.get("nicho_aberto", tipo == "Nicho Aberto"))
    if tipo == "Nicho Aberto":
        nicho = True

    qtd_p = int(mod.get("qtd_portas", 0 if (nicho or tipo == "Gaveteiro") else 1))
    if nicho or tipo == "Gaveteiro":
        qtd_p = 0
    else:
        qtd_p = max(0, min(6, qtd_p))

    return {
        "largura_m": round(max(0.15, min(6.0, float(mod.get("largura_m", largura_padrao)))), 4),
        "tipo": tipo,
        "qtd_portas": qtd_p,
        "nicho_aberto": nicho,
        "qtd_prateleiras": max(0, min(12, int(mod.get("qtd_prateleiras", 1)))),
        "qtd_gavetas": max(0, min(12, int(mod.get("qtd_gavetas", 3 if tipo == "Gaveteiro" else 0)))),
        "tem_cabideiro": bool(mod.get("tem_cabideiro", tipo == "Cabideiro")),
        "tem_maleiro": bool(mod.get("tem_maleiro", False)),
        "larguras_portas_str": str(mod.get("larguras_portas_str") or "").strip(),
        "obs_modulo": str(mod.get("obs_modulo") or "").strip(),
    }


def gerar_modulos_padrao_do_movel(mov: dict) -> list[dict]:
    """Constrói uma lista de módulos coerente a partir dos campos clássicos quando `modulos_custom` não existe."""
    W = float(mov.get("largura", 1.20))
    n_mod = max(1, int(mov.get("qtd_modulos", 2)))
    tf = str(mov.get("tipo_frente") or "Portas de Abrir")
    n_prat = int(mov.get("qtd_prateleiras", 1))
    n_gav = int(mov.get("qtd_gavetas", 0))
    cab = bool(mov.get("tem_cabideiro", False))
    mal = bool(mov.get("tem_maleiro", False))
    w_cada = round(W / float(n_mod), 4)

    mods = []
    for k in range(n_mod):
        if tf == "Aberto (Sem Portas)":
            mods.append(_normalizar_modulo_item({
                "largura_m": w_cada, "tipo": "Nicho Aberto", "qtd_portas": 0, "nicho_aberto": True,
                "qtd_prateleiras": n_prat, "qtd_gavetas": 0, "tem_cabideiro": False, "tem_maleiro": mal,
            }))
        elif tf == "Gavetas":
            mods.append(_normalizar_modulo_item({
                "largura_m": w_cada, "tipo": "Gaveteiro", "qtd_portas": 0, "nicho_aberto": False,
                "qtd_prateleiras": 0, "qtd_gavetas": max(1, n_gav), "tem_cabideiro": False, "tem_maleiro": False,
            }))
        elif tf == "Misto (Portas + Gavetas)" and n_mod >= 2 and n_gav > 0:
            if k == 0:
                mods.append(_normalizar_modulo_item({
                    "largura_m": w_cada, "tipo": "Gaveteiro", "qtd_portas": 0, "nicho_aberto": False,
                    "qtd_prateleiras": 0, "qtd_gavetas": n_gav, "tem_cabideiro": False, "tem_maleiro": False,
                }))
            else:
                mods.append(_normalizar_modulo_item({
                    "largura_m": w_cada, "tipo": "Portas de Abrir", "qtd_portas": 1, "nicho_aberto": False,
                    "qtd_prateleiras": n_prat, "qtd_gavetas": 0, "tem_cabideiro": cab, "tem_maleiro": mal,
                }))
        elif tf == "Portas de Correr":
            mods.append(_normalizar_modulo_item({
                "largura_m": w_cada, "tipo": "Portas de Correr", "qtd_portas": 1, "nicho_aberto": False,
                "qtd_prateleiras": n_prat if k == 0 else (1 if not cab else 0),
                "qtd_gavetas": n_gav if k == 0 else 0,
                "tem_cabideiro": cab and (k > 0 or n_mod == 1),
                "tem_maleiro": mal,
            }))
        elif tf == "Basculante":
            mods.append(_normalizar_modulo_item({
                "largura_m": w_cada, "tipo": "Basculante", "qtd_portas": 1, "nicho_aberto": False,
                "qtd_prateleiras": n_prat, "qtd_gavetas": 0, "tem_cabideiro": False, "tem_maleiro": False,
            }))
        else:
            mods.append(_normalizar_modulo_item({
                "largura_m": w_cada, "tipo": "Portas de Abrir", "qtd_portas": 1, "nicho_aberto": False,
                "qtd_prateleiras": n_prat, "qtd_gavetas": n_gav if k == 0 else 0,
                "tem_cabideiro": cab and (k > 0 or n_mod == 1), "tem_maleiro": mal,
            }))
    return mods


def criar_movel_padrao(
    categoria: str = "Armário Baixo / Balcão",
    idx: int = 1,
    cx: float = 2.0,
    cy: float = 2.0,
    ambiente: str = "",
    rotacao_graus: float = 0.0,
    z_piso_ambiente: float = 0.0,
) -> dict:
    """Cria um dicionário completo de móvel paramétrico com preset e módulos da categoria escolhida."""
    cat = categoria if categoria in PRESETS_CATEGORIA else OPCOES_CATEGORIA_MOVEL[0]
    p = PRESETS_CATEGORIA[cat]
    mov = {
        "id": f"M{idx:02d}",
        "ativo": True,
        "nome": f"{cat.split('/')[0].split('(')[0].strip()} {idx:02d}",
        "categoria": cat,
        "ambiente": ambiente,
        "cx": round(float(cx), 4),
        "cy": round(float(cy), 4),
        "z_base": round(float(z_piso_ambiente) + float(p["z_base"]), 4),
        "rotacao_graus": round(float(rotacao_graus) % 360.0, 1),
        "largura": float(p["largura"]),
        "profundidade": float(p["profundidade"]),
        "altura": float(p["altura"]),
        "tipo_frente": p["tipo_frente"],
        "portas_abertas": False,
        "material_caixa": p["material_caixa"],
        "cor_caixa": str(p.get("cor_caixa") or OPCOES_COR_ACABAMENTO[0]),
        "material_frente": str(p.get("material_frente") or p["material_caixa"]),
        "cor_frente": str(p.get("cor_frente") or p.get("cor_caixa") or OPCOES_COR_ACABAMENTO[0]),
        "material_tampo": p["material_tampo"],
        "cor_tampo": str(p.get("cor_tampo") or ""),
        "puxador": str(p.get("puxador") or OPCOES_PUXADOR[0]),
        "esp_chapa": float(p.get("esp_chapa", 0.018)),
        "esp_tampo": float(p["esp_tampo"]),
        "alt_rodape": float(p["alt_rodape"]),
        "qtd_modulos": int(p["qtd_modulos"]),
        "qtd_prateleiras": int(p["qtd_prateleiras"]),
        "qtd_gavetas": int(p["qtd_gavetas"]),
        "tem_cabideiro": bool(p["tem_cabideiro"]),
        "tem_maleiro": bool(p["tem_maleiro"]),
        "modulos_custom": copy.deepcopy(p.get("modulos_custom")) if p.get("modulos_custom") else [],
        "obs_manual": "",
    }
    return normalizar_movel_dict(mov, idx=idx)


def normalizar_movel_dict(mov: dict, idx: int = 1) -> dict:
    """Garante contrato único e seguro para qualquer móvel (incluindo projetos antigos no Neon/JSON)."""
    cat = str(mov.get("categoria") or OPCOES_CATEGORIA_MOVEL[0])
    if cat not in PRESETS_CATEGORIA:
        cat = OPCOES_CATEGORIA_MOVEL[0]
    p = PRESETS_CATEGORIA[cat]

    mov["id"] = str(mov.get("id") or f"M{idx:02d}")
    mov["ativo"] = bool(mov.get("ativo", mov.get("ativa", True)))
    mov["nome"] = str(mov.get("nome") or f"{cat.split('/')[0].strip()} {idx:02d}")[:42]
    mov["categoria"] = cat
    mov["ambiente"] = str(mov.get("ambiente") or "").strip()
    mov["cx"] = round(float(mov.get("cx", 2.0)), 4)
    mov["cy"] = round(float(mov.get("cy", 2.0)), 4)
    mov["z_base"] = round(float(mov.get("z_base", p["z_base"])), 4)
    mov["rotacao_graus"] = round(float(mov.get("rotacao_graus", 0.0)) % 360.0, 1)
    mov["largura"] = round(max(0.25, min(12.0, float(mov.get("largura", p["largura"])))), 4)
    mov["profundidade"] = round(max(0.04, min(4.0, float(mov.get("profundidade", p["profundidade"])))), 4)
    mov["altura"] = round(max(0.20, min(4.5, float(mov.get("altura", p["altura"])))), 4)

    tf = str(mov.get("tipo_frente") or p["tipo_frente"])
    if tf not in OPCOES_TIPO_FRENTE:
        tf = p["tipo_frente"]
    mov["tipo_frente"] = tf
    mov["portas_abertas"] = bool(mov.get("portas_abertas", False))

    mov["material_caixa"] = str(mov.get("material_caixa") or p["material_caixa"])
    mov["cor_caixa"] = str(mov.get("cor_caixa") or p.get("cor_caixa") or OPCOES_COR_ACABAMENTO[0])
    mov["material_frente"] = str(mov.get("material_frente") or mov["material_caixa"])
    mov["cor_frente"] = str(mov.get("cor_frente") or mov["cor_caixa"])
    mt = str(mov.get("material_tampo") or p["material_tampo"])
    mov["material_tampo"] = mt
    mov["cor_tampo"] = str(mov.get("cor_tampo") or p.get("cor_tampo") or ("" if mt == "Sem Tampo" else mt))
    mov["puxador"] = str(mov.get("puxador") or p.get("puxador") or OPCOES_PUXADOR[0])

    mov["esp_chapa"] = round(max(0.012, min(0.060, float(mov.get("esp_chapa", p.get("esp_chapa", 0.018))))), 4)
    esp_t = 0.0 if mt == "Sem Tampo" else float(mov.get("esp_tampo", p["esp_tampo"] or 0.03))
    mov["esp_tampo"] = round(max(0.0, min(0.15, esp_t)), 4)
    mov["alt_rodape"] = round(max(0.0, min(0.35, float(mov.get("alt_rodape", p["alt_rodape"])))), 4)
    mov["qtd_modulos"] = max(1, min(10, int(mov.get("qtd_modulos", p["qtd_modulos"]))))
    mov["qtd_prateleiras"] = max(0, min(12, int(mov.get("qtd_prateleiras", p["qtd_prateleiras"]))))
    mov["qtd_gavetas"] = max(0, min(12, int(mov.get("qtd_gavetas", p["qtd_gavetas"]))))
    mov["tem_cabideiro"] = bool(mov.get("tem_cabideiro", p["tem_cabideiro"]))
    mov["tem_maleiro"] = bool(mov.get("tem_maleiro", p["tem_maleiro"]))
    mov["obs_manual"] = str(mov.get("obs_manual") or "").strip()

    # Normaliza lista de módulos individuais (se preenchida)
    mods_raw = mov.get("modulos_custom")
    if isinstance(mods_raw, list) and len(mods_raw) > 0:
        mods_ok = [_normalizar_modulo_item(m, largura_padrao=mov["largura"] / len(mods_raw)) for m in mods_raw]
        mov["modulos_custom"] = mods_ok
        mov["qtd_modulos"] = len(mods_ok)
    else:
        mov["modulos_custom"] = []
    return mov


def obter_modulos_efetivos(mov: dict) -> list[dict]:
    """
    Retorna a lista de módulos pronta para desenho/corte, escalando proporcionalmente
    para fechar exatamente na largura total `mov['largura']`.
    """
    m = normalizar_movel_dict(dict(mov))
    mods = copy.deepcopy(m["modulos_custom"]) if m.get("modulos_custom") else gerar_modulos_padrao_do_movel(m)
    soma = sum(float(x["largura_m"]) for x in mods)
    if soma > 1e-4 and abs(soma - m["largura"]) > 0.002:
        fator = m["largura"] / soma
        for x in mods:
            x["largura_m"] = round(float(x["largura_m"]) * fator, 4)
    return mods


def gerar_descricao_movel(mov: dict) -> str:
    m = normalizar_movel_dict(dict(mov))
    chapa_mm = int(round(m["esp_chapa"] * 1000))
    caixa_str = f"Caixa: {m['material_caixa']}" + (f" ({m['cor_caixa']})" if m["cor_caixa"] and m["cor_caixa"] != "Natural / Padrão do Material" else "")
    frente_str = f"Frentes: {m['material_frente']}" + (f" ({m['cor_frente']})" if m["cor_frente"] and m["cor_frente"] != "Natural / Padrão do Material" else "")
    partes = [f"{caixa_str} | {frente_str} | Chapa {chapa_mm}mm"]
    if m["material_tampo"] != "Sem Tampo":
        t_str = m["material_tampo"] + (f" ({m['cor_tampo']})" if m["cor_tampo"] and m["cor_tampo"] != m["material_tampo"] else "")
        partes.append(f"Tampo: {t_str} ({int(round(m['esp_tampo'] * 1000))}mm)")
    if m["puxador"] and m["puxador"] != "Sem Puxador":
        partes.append(f"Pux.: {m['puxador']}")

    modelo_g = str(PRESETS_CATEGORIA.get(m["categoria"], {}).get("modelo_geom", "armario"))
    if modelo_g == "armario":
        mods = obter_modulos_efetivos(m)
        res_mods = []
        for idx_md, md in enumerate(mods, start=1):
            peds = [f"M{idx_md}({md['largura_m']:.2f}m): {md['tipo']}"]
            if md["qtd_portas"] > 0:
                peds.append(f"{md['qtd_portas']}P")
            if md["qtd_gavetas"] > 0:
                peds.append(f"{md['qtd_gavetas']}Gav")
            if md["qtd_prateleiras"] > 0:
                peds.append(f"{md['qtd_prateleiras']}Prat")
            if md["tem_cabideiro"]:
                peds.append("Cabid")
            if md["tem_maleiro"]:
                peds.append("Mal")
            res_mods.append(" ".join(peds))
        partes.append(" + ".join(res_mods))

    if m["obs_manual"]:
        partes.append(m["obs_manual"])
    return " | ".join(partes)


# ==============================================================================
# TRANSFORMAÇÃO LOCAL -> MUNDO & ALINHAMENTO DE PRECISÃO (PAREDES / CANTOS / MÓVEIS)
# ==============================================================================

def _eixos_movel(mov: dict):
    """
    Sistema local do móvel (centrado em cx, cy; z_local = 0 na base z_base):
    - eixo U (largura): de -W/2 a +W/2 (esquerda -> direita olhando de frente para o móvel)
    - eixo D (profundidade): de -P/2 (frente/portas) a +P/2 (fundo/parede)
    0° = frente Sul (-Y) | 90° = frente Leste (+X) | 180° = frente Norte (+Y) | 270° = frente Oeste (-X).
    """
    rad = math.radians(float(mov.get("rotacao_graus", 0.0)))
    c, s = math.cos(rad), math.sin(rad)
    ux, uy = c, s
    dx, dy = -s, c
    fx, fy = -dx, -dy
    return (ux, uy), (dx, dy), (fx, fy)


def _local_para_mundo(mov: dict, u_loc: float, d_loc: float, z_loc: float) -> tuple[float, float, float]:
    (ux, uy), (dx, dy), _ = _eixos_movel(mov)
    cx, cy, zb = float(mov["cx"]), float(mov["cy"]), float(mov["z_base"])
    return (
        cx + u_loc * ux + d_loc * dx,
        cy + u_loc * uy + d_loc * dy,
        zb + z_loc,
    )


def _meias_extensoes_xy(mov: dict) -> tuple[float, float]:
    rad = math.radians(float(mov.get("rotacao_graus", 0.0)))
    c, s = abs(math.cos(rad)), abs(math.sin(rad))
    w, p = float(mov["largura"]), float(mov["profundidade"])
    return 0.5 * (w * c + p * s), 0.5 * (w * s + p * c)


def alinhar_movel_parede_ambiente(
    mov: dict,
    amb_obj: dict,
    parede: str,
    folga_m: float = 0.0,
    manter_eixo_paralelo: bool = False,
) -> dict:
    """
    Encosta exatamente a face traseira do móvel na parede escolhida do ambiente (`Norte`, `Sul`, `Leste`, `Oeste`),
    orientando a frente automaticamente para o interior do cômodo.
    """
    bx0, by0, bx1, by1 = amb_obj["bounds"]
    p = float(mov["profundidade"])
    w = float(mov["largura"])
    folga = max(0.0, float(folga_m))

    if "Norte" in parede:
        mov["rotacao_graus"] = 0.0
        mov["cy"] = round(by1 - p / 2.0 - folga, 4)
        if not manter_eixo_paralelo:
            mov["cx"] = round(0.5 * (bx0 + bx1), 4)
        else:
            mov["cx"] = round(max(bx0 + w / 2.0, min(bx1 - w / 2.0, float(mov["cx"]))), 4)
    elif "Sul" in parede:
        mov["rotacao_graus"] = 180.0
        mov["cy"] = round(by0 + p / 2.0 + folga, 4)
        if not manter_eixo_paralelo:
            mov["cx"] = round(0.5 * (bx0 + bx1), 4)
        else:
            mov["cx"] = round(max(bx0 + w / 2.0, min(bx1 - w / 2.0, float(mov["cx"]))), 4)
    elif "Leste" in parede:
        mov["rotacao_graus"] = 270.0
        mov["cx"] = round(bx1 - p / 2.0 - folga, 4)
        if not manter_eixo_paralelo:
            mov["cy"] = round(0.5 * (by0 + by1), 4)
        else:
            mov["cy"] = round(max(by0 + w / 2.0, min(by1 - w / 2.0, float(mov["cy"]))), 4)
    elif "Oeste" in parede:
        mov["rotacao_graus"] = 90.0
        mov["cx"] = round(bx0 + p / 2.0 + folga, 4)
        if not manter_eixo_paralelo:
            mov["cy"] = round(0.5 * (by0 + by1), 4)
        else:
            mov["cy"] = round(max(by0 + w / 2.0, min(by1 - w / 2.0, float(mov["cy"]))), 4)

    mov["ambiente"] = amb_obj["nome"]
    return normalizar_movel_dict(mov)


def alinhar_movel_canto_ambiente(mov: dict, amb_obj: dict, canto: str, folga_m: float = 0.0) -> dict:
    """Encosta exatamente o móvel no canto escolhido (`Noroeste`, `Nordeste`, `Sudoeste`, `Sudeste`) do ambiente."""
    bx0, by0, bx1, by1 = amb_obj["bounds"]
    hx, hy = _meias_extensoes_xy(mov)
    folga = max(0.0, float(folga_m))

    if "Noroeste" in canto:
        mov["cx"] = round(bx0 + hx + folga, 4)
        mov["cy"] = round(by1 - hy - folga, 4)
    elif "Nordeste" in canto:
        mov["cx"] = round(bx1 - hx - folga, 4)
        mov["cy"] = round(by1 - hy - folga, 4)
    elif "Sudoeste" in canto:
        mov["cx"] = round(bx0 + hx + folga, 4)
        mov["cy"] = round(by0 + hy + folga, 4)
    elif "Sudeste" in canto:
        mov["cx"] = round(bx1 - hx - folga, 4)
        mov["cy"] = round(by0 + hy + folga, 4)

    mov["ambiente"] = amb_obj["nome"]
    return normalizar_movel_dict(mov)


def colar_movel_em_movel(
    mov: dict,
    ref: dict,
    relacao: str = "À Direita (Sequência)",
    folga_m: float = 0.0,
) -> dict:
    """
    Posiciona `mov` exatamente colado a `ref` mantendo o alinhamento pelo fundo (parede):
    - `À Direita (Sequência)` / `À Esquerda (Sequência)`: encosta lateral-com-lateral alinhando fundo e base Z.
    - `Acima (Empilhar em Z)` / `Abaixo (Embaixo em Z)`: empilha alinhando exatamente o fundo na parede (ideal p/ aéreo 50cm em cima do de 38cm!).
    - `Fundo-com-Fundo (Oposto)`: encosta costas-com-costas (ilha/divisória).
    """
    ref_n = normalizar_movel_dict(dict(ref))
    mov["rotacao_graus"] = ref_n["rotacao_graus"]
    (ux, uy), (dx, dy), _ = _eixos_movel(ref_n)
    folga = float(folga_m)

    # Diferença de profundidade para manter o FUNDO (d = +P/2) no mesmo plano da parede!
    delta_d_fundo = 0.5 * (ref_n["profundidade"] - float(mov["profundidade"]))

    if "Direita" in relacao:
        desl_u = 0.5 * (ref_n["largura"] + float(mov["largura"])) + folga
        mov["cx"] = round(ref_n["cx"] + desl_u * ux + delta_d_fundo * dx, 4)
        mov["cy"] = round(ref_n["cy"] + desl_u * uy + delta_d_fundo * dy, 4)
        mov["z_base"] = round(ref_n["z_base"], 4)
    elif "Esquerda" in relacao:
        desl_u = -(0.5 * (ref_n["largura"] + float(mov["largura"])) + folga)
        mov["cx"] = round(ref_n["cx"] + desl_u * ux + delta_d_fundo * dx, 4)
        mov["cy"] = round(ref_n["cy"] + desl_u * uy + delta_d_fundo * dy, 4)
        mov["z_base"] = round(ref_n["z_base"], 4)
    elif "Acima" in relacao:
        mov["cx"] = round(ref_n["cx"] + delta_d_fundo * dx, 4)
        mov["cy"] = round(ref_n["cy"] + delta_d_fundo * dy, 4)
        mov["z_base"] = round(ref_n["z_base"] + ref_n["altura"] + folga, 4)
    elif "Abaixo" in relacao:
        mov["cx"] = round(ref_n["cx"] + delta_d_fundo * dx, 4)
        mov["cy"] = round(ref_n["cy"] + delta_d_fundo * dy, 4)
        mov["z_base"] = round(max(0.0, ref_n["z_base"] - float(mov["altura"]) - folga), 4)
    elif "Fundo" in relacao:
        mov["rotacao_graus"] = (ref_n["rotacao_graus"] + 180.0) % 360.0
        desl_d = 0.5 * (ref_n["profundidade"] + float(mov["profundidade"])) + folga
        mov["cx"] = round(ref_n["cx"] + desl_d * dx, 4)
        mov["cy"] = round(ref_n["cy"] + desl_d * dy, 4)
        mov["z_base"] = round(ref_n["z_base"], 4)

    if ref_n.get("ambiente"):
        mov["ambiente"] = ref_n["ambiente"]
    return normalizar_movel_dict(mov)


def poligono_planta_movel(mov: dict) -> tuple[list[tuple[float, float]], tuple[tuple[float, float], tuple[float, float]]]:
    """Retorna (poligono_fechado_xy, (p_frente_inicio, p_frente_fim)) para exibição na planta 2D."""
    m = normalizar_movel_dict(dict(mov))
    hw, hd = m["largura"] / 2.0, m["profundidade"] / 2.0
    cantos_loc = [(-hw, -hd), (hw, -hd), (hw, hd), (-hw, hd), (-hw, -hd)]
    poly = [_local_para_mundo(m, u, d, 0.0)[:2] for u, d in cantos_loc]
    pf_mid = _local_para_mundo(m, 0.0, -hd, 0.0)[:2]
    pf_out = _local_para_mundo(m, 0.0, -hd - min(0.28, max(0.08, m["profundidade"] * 0.45)), 0.0)[:2]
    return poly, (pf_mid, pf_out)


# ==============================================================================
# GERADOR PARAMÉTRICO DE PEÇAS LOCAIS (MÓDULO A MÓDULO + ESPESSURA DA CHAPA)
# ==============================================================================

def _box_local(u0, u1, d0, d1, z0, z1, camada: str, opaco: bool, parte: str, detalhe: str = "") -> dict | None:
    if (u1 - u0) < 0.004 or (d1 - d0) < 0.004 or (z1 - z0) < 0.004:
        return None
    return {
        "u0": float(u0), "u1": float(u1),
        "d0": float(d0), "d1": float(d1),
        "z0": float(z0), "z1": float(z1),
        "camada": camada,
        "opaco": bool(opaco),
        "parte": parte,
        "detalhe": detalhe,
    }


def gerar_pecas_locais_movel(mov: dict) -> dict:
    """
    Constrói todas as peças paramétricas do móvel no sistema local (u, d, z),
    suportando tanto móveis simétricos quanto modulação assimétrica módulo a módulo:
    - caixas externas (`camada="moveis"` / `"bancadas"`, `opaco=True`)
    - modulação interna (`camada="moveis_internos"`, `opaco=False`)
    - linhas_frente (simbologia frontal de portas/gavetas/puxadores)
    - modulos_coords (limites `(ua, ub, mod_dict)` de cada módulo para cotagem frontal!)
    """
    m = normalizar_movel_dict(dict(mov))
    W, P, H = m["largura"], m["profundidade"], m["altura"]
    hw, hd = W / 2.0, P / 2.0
    t = m["esp_chapa"]
    esp_tampo = m["esp_tampo"] if m["material_tampo"] != "Sem Tampo" else 0.0
    rodape = min(H * 0.25, m["alt_rodape"])
    cat = m["categoria"]
    portas_abertas_glob = bool(m["portas_abertas"])
    modelo_g = str(PRESETS_CATEGORIA.get(cat, {}).get("modelo_geom", "armario"))

    pecas: list[dict] = []
    linhas_frente: list[dict] = []
    modulos_coords: list[tuple[float, float, dict]] = []

    def add_p(u0, u1, d0, d1, z0, z1, camada, opaco, parte, detalhe=""):
        b = _box_local(u0, u1, d0, d1, z0, z1, camada, opaco, parte, detalhe)
        if b:
            pecas.append(b)

    # Casos especiais: Bancada/Mesa/Escrivaninha, Cama, Sofá
    if modelo_g == "bancada" or cat == "Bancada / Ilha / Mesa":
        z_tampo_bot = max(0.20, H - max(0.03, esp_tampo))
        add_p(-hw, hw, -hd, hd, z_tampo_bot, H, "bancadas", True, "tampo")
        add_p(-hw, -hw + max(0.04, t * 2), -hd + 0.03, hd - 0.03, 0.0, z_tampo_bot, "moveis", True, "lateral")
        add_p(hw - max(0.04, t * 2), hw, -hd + 0.03, hd - 0.03, 0.0, z_tampo_bot, "moveis", True, "lateral")
        if m["qtd_prateleiras"] > 0:
            add_p(-hw + 0.04, hw - 0.04, -hd + 0.06, hd - 0.06, 0.22, 0.22 + t, "moveis_internos", False, "prateleira")
        return {"mov": m, "pecas": pecas, "linhas_frente": linhas_frente, "modulos_coords": modulos_coords}

    if modelo_g == "cama" or cat == "Cama / Cabeceira":
        h_box = min(0.32, H * 0.35)
        h_colchao = min(0.26, H * 0.28)
        esp_cab = 0.08
        add_p(-hw, hw, hd - esp_cab, hd, 0.0, H, "moveis", True, "cabeceira")
        add_p(-hw + 0.04, hw - 0.04, -hd, hd - esp_cab, 0.06, 0.06 + h_box, "moveis", True, "base")
        add_p(-hw + 0.05, hw - 0.05, -hd + 0.02, hd - esp_cab - 0.01, 0.06 + h_box, 0.06 + h_box + h_colchao, "moveis", True, "colchao")
        return {"mov": m, "pecas": pecas, "linhas_frente": linhas_frente, "modulos_coords": modulos_coords}

    if modelo_g == "sofa" or cat == "Sofá / Poltrona":
        h_ass = min(0.44, H * 0.52)
        larg_br = min(0.18, W * 0.12)
        esp_enc = min(0.22, P * 0.26)
        add_p(-hw, -hw + larg_br, -hd, hd, 0.05, min(H * 0.78, h_ass + 0.24), "moveis", True, "braco")
        add_p(hw - larg_br, hw, -hd, hd, 0.05, min(H * 0.78, h_ass + 0.24), "moveis", True, "braco")
        add_p(-hw + larg_br, hw - larg_br, hd - esp_enc, hd, 0.05, H, "moveis", True, "encosto")
        add_p(-hw + larg_br, hw - larg_br, -hd, hd - esp_enc, 0.05, h_ass, "moveis", True, "assento")
        w_int = W - 2 * larg_br
        for k in range(1, max(1, m["qtd_modulos"])):
            uk = -hw + larg_br + w_int * (k / m["qtd_modulos"])
            linhas_frente.append({"pts_loc": [(uk, -hd, 0.08), (uk, -hd, h_ass)], "camada": "moveis", "tracejado": False})
        return {"mov": m, "pecas": pecas, "linhas_frente": linhas_frente, "modulos_coords": modulos_coords}

    # ==========================================================================
    # MARCENARIA MODULAR (SIMÉTRICA OU ASSIMÉTRICA MÓDULO A MÓDULO)
    # ==========================================================================
    mods = obter_modulos_efetivos(m)
    algum_fechado = any((not md["nicho_aberto"]) and (not portas_abertas_glob) for md in mods)
    z_top_caixa = max(rodape + 0.15, H - esp_tampo)
    d_frente_caixa = -hd + (t if (algum_fechado and P > 0.10) else 0.0)
    d_fundo_int = hd - min(0.010, P * 0.25)

    # 1. Tampo / Bancada superior
    if esp_tampo > 0.005:
        cam_t = "bancadas" if any(k in m["material_tampo"].lower() for k in ("granito", "quartzo", "mármore", "porcelanato")) else "moveis"
        add_p(-hw - 0.01, hw + 0.01, -hd - 0.015, hd, z_top_caixa, H, cam_t, True, "tampo")

    # 2. Rodapé recuado
    if rodape > 0.005:
        add_p(-hw + 0.01, hw - 0.01, -hd + min(0.05, P * 0.25), hd - 0.01, 0.0, rodape, "moveis", True, "rodape")

    # 3. Caixaria estrutural (laterais, base, chapéu e fundo)
    add_p(-hw, -hw + t, d_frente_caixa, hd, rodape, z_top_caixa, "moveis", True, "lateral")
    add_p(hw - t, hw, d_frente_caixa, hd, rodape, z_top_caixa, "moveis", True, "lateral")
    add_p(-hw + t, hw - t, d_frente_caixa, hd, rodape, rodape + t, "moveis", True, "base")
    add_p(-hw + t, hw - t, d_frente_caixa, hd, z_top_caixa - t, z_top_caixa, "moveis", True, "chapeu")
    add_p(-hw + t, hw - t, d_fundo_int, hd, rodape + t, z_top_caixa - t, "moveis", True, "fundo")

    z_i0, z_i1 = rodape + t, z_top_caixa - t
    h_int = max(0.10, z_i1 - z_i0)
    d_int0 = min(d_fundo_int - 0.008, d_frente_caixa + min(0.025, max(0.006, P * 0.20)))
    d_int1 = max(d_int0 + 0.006, d_fundo_int - 0.005)
    d_f0, d_f1 = -hd, -hd + t
    folga = 0.003
    z_f0, z_f1 = rodape + folga, z_top_caixa - folga
    h_fr = max(0.08, z_f1 - z_f0)

    # 4. Percorre cada módulo individual (com sua largura exata!)
    u_cursor = -hw
    for idx_md, md in enumerate(mods):
        wm = float(md["largura_m"])
        um0 = u_cursor
        um1 = hw if idx_md == len(mods) - 1 else min(hw, u_cursor + wm)
        u_cursor = um1
        modulos_coords.append((um0, um1, md))

        eh_nicho = bool(md["nicho_aberto"]) or (md["tipo"] == "Nicho Aberto")
        eh_aberto_md = eh_nicho or portas_abertas_glob
        tipo_m = md["tipo"]
        n_prat = int(md["qtd_prateleiras"])
        n_gav = int(md["qtd_gavetas"])
        n_portas = int(md["qtd_portas"])

        # Divisória vertical à direita deste módulo (entre módulos adjacentes)
        if idx_md < len(mods) - 1:
            cam_div = "moveis" if (eh_aberto_md or bool(mods[idx_md + 1]["nicho_aberto"])) else "moveis_internos"
            op_div = cam_div == "moveis"
            d0_div = d_frente_caixa if op_div else d_int0
            add_p(um1 - t / 2.0, um1 + t / 2.0, d0_div, d_int1, z_i0, z_i1, cam_div, op_div, "divisoria")

        # Limites internos úteis deste módulo
        ui0 = (um0 + t) if idx_md == 0 else (um0 + t / 2.0)
        ui1 = (um1 - t) if idx_md == len(mods) - 1 else (um1 - t / 2.0)
        if ui1 <= ui0 + 0.04:
            continue

        # Se o módulo é nicho aberto ou portas abertas, prateleiras saem em "moveis" (sólidas)
        cam_int = "moveis" if eh_aberto_md else "moveis_internos"
        op_int = eh_aberto_md
        d0_prat = d_frente_caixa if eh_aberto_md else d_int0

        z_topo_util = z_i1
        if md["tem_maleiro"] and h_int >= 1.50:
            z_mal = z_i1 - min(0.45, h_int * 0.20)
            add_p(ui0, ui1, d0_prat, d_int1, z_mal - t / 2.0, z_mal + t / 2.0, cam_int, op_int, "maleiro")
            z_topo_util = z_mal - t / 2.0

        z_p_ini = z_i0
        # Gavetas internas (quando o módulo tem portas e também gavetas) OU caixas internas de gaveteiro
        if n_gav > 0 and tipo_m != "Gaveteiro":
            h_gav_tot = min((z_topo_util - z_i0) * 0.48, n_gav * 0.17)
            h_g = h_gav_tot / float(n_gav)
            for g in range(n_gav):
                zg0 = z_i0 + g * h_g + 0.012
                zg1 = z_i0 + (g + 1) * h_g - 0.008
                add_p(ui0 + 0.012, ui1 - 0.012, d_int0, d_int0 + 0.020, zg0, zg1, cam_int, op_int, "gaveta_interna")
            add_p(ui0, ui1, d0_prat, d_int1, z_i0 + h_gav_tot, z_i0 + h_gav_tot + t, cam_int, op_int, "tampo_gaveteiro")
            z_p_ini = z_i0 + h_gav_tot + t
        elif n_gav > 0 and tipo_m == "Gaveteiro":
            h_g = h_int / float(n_gav)
            for g in range(n_gav):
                zg0 = z_i0 + g * h_g + 0.015
                zg1 = z_i0 + (g + 1) * h_g - 0.015
                add_p(ui0 + 0.015, ui1 - 0.015, d_int0, d_int1 - 0.02, zg0, zg1, "moveis_internos", False, "caixa_gaveta")

        if md["tem_cabideiro"] and (z_topo_util - z_p_ini) >= 0.70:
            z_cab = z_topo_util - 0.09
            d_cab = 0.5 * (d_int0 + d_int1)
            add_p(ui0 + 0.01, ui1 - 0.01, d_cab - 0.012, d_cab + 0.012, z_cab - 0.012, z_cab + 0.012, cam_int, op_int, "cabideiro")

        if n_prat > 0 and tipo_m != "Gaveteiro":
            passo_p = (z_topo_util - z_p_ini) / float(n_prat + 1)
            for r in range(1, n_prat + 1):
                zp = z_p_ini + r * passo_p
                add_p(ui0 + 0.003, ui1 - 0.003, d0_prat, d_int1, zp - t / 2.0, zp + t / 2.0, cam_int, op_int, "prateleira")

        # 5. FRENTES OPACAS DO MÓDULO (quando não é nicho aberto e portas não estão abertas)
        if not eh_aberto_md:
            if tipo_m == "Gaveteiro":
                n_g_ext = max(1, n_gav)
                hg = h_fr / float(n_g_ext)
                ua, ub = um0 + folga, um1 - folga
                for g in range(n_g_ext):
                    ga = z_f0 + g * hg + folga
                    gb = z_f0 + (g + 1) * hg - folga
                    add_p(ua, ub, d_f0, d_f1, ga, gb, "moveis", True, "frente_gaveta")
                    um_g, zm_g = 0.5 * (ua + ub), gb - min(0.04, (gb - ga) * 0.28)
                    pw_g = min(0.14, (ub - ua) * 0.35)
                    linhas_frente.append({"pts_loc": [(um_g - pw_g / 2.0, d_f0, zm_g), (um_g + pw_g / 2.0, d_f0, zm_g)], "camada": "moveis", "tracejado": False})
            elif n_portas > 0:
                largs_p = _parse_larguras_portas(md.get("larguras_portas_str", ""), n_portas, um1 - um0)
                up_cur = um0
                zm_p = 0.5 * (z_f0 + z_f1)
                for p_i, wp in enumerate(largs_p):
                    ua = up_cur + folga
                    ub = (um1 - folga) if p_i == len(largs_p) - 1 else (up_cur + wp - folga)
                    up_cur += wp
                    if ub <= ua + 0.03:
                        continue
                    if tipo_m == "Basculante":
                        add_p(ua, ub, d_f0, d_f1, z_f0, z_f1, "moveis", True, "porta_basculante")
                        linhas_frente.append({"pts_loc": [(ua, d_f0, z_f0), (0.5 * (ua + ub), d_f0, z_f1), (ub, d_f0, z_f0)], "camada": "moveis", "tracejado": True})
                    elif tipo_m == "Portas de Correr":
                        add_p(ua, ub, d_f0, d_f1, z_f0, z_f1, "moveis", True, "porta_correr")
                        um_c = 0.5 * (ua + ub)
                        s_dir = 1.0 if (idx_md + p_i) % 2 == 0 else -1.0
                        cs = min(0.24, (ub - ua) * 0.38)
                        x0s, x1s = um_c - s_dir * cs * 0.5, um_c + s_dir * cs * 0.5
                        linhas_frente.append({"pts_loc": [(x0s, d_f0, zm_p), (x1s, d_f0, zm_p)], "camada": "moveis", "tracejado": False})
                        linhas_frente.append({"pts_loc": [(x1s - s_dir * 0.04, d_f0, zm_p + 0.025), (x1s, d_f0, zm_p), (x1s - s_dir * 0.04, d_f0, zm_p - 0.025)], "camada": "moveis", "tracejado": False})
                    else:  # Portas de Abrir / Cabideiro
                        add_p(ua, ub, d_f0, d_f1, z_f0, z_f1, "moveis", True, "porta_abrir")
                        dobr_e = (p_i % 2 == 0)
                        xd, xf = (ua, ub) if dobr_e else (ub, ua)
                        linhas_frente.append({"pts_loc": [(xd, d_f0, z_f0), (xf, d_f0, zm_p), (xd, d_f0, z_f1)], "camada": "moveis", "tracejado": True})
                        xp = (ub - 0.035) if dobr_e else (ua + 0.035)
                        linhas_frente.append({"pts_loc": [(xp, d_f0, zm_p - 0.06), (xp, d_f0, zm_p + 0.06)], "camada": "moveis", "tracejado": False})

    return {"mov": m, "pecas": pecas, "linhas_frente": linhas_frente, "modulos_coords": modulos_coords}


# ==============================================================================
# ADAPTADOR 1: MALHAS 3D (motor_3d_ifc.py — Plotly 3D, DXF 3D e IFC4)
# ==============================================================================

def _box_local_para_prisma_3d(mov: dict, p: dict):
    u0, u1, d0, d1, z0, z1 = p["u0"], p["u1"], p["d0"], p["d1"], p["z0"], p["z1"]
    v = [
        _local_para_mundo(mov, u0, d0, z0),
        _local_para_mundo(mov, u1, d0, z0),
        _local_para_mundo(mov, u1, d1, z0),
        _local_para_mundo(mov, u0, d1, z0),
        _local_para_mundo(mov, u0, d0, z1),
        _local_para_mundo(mov, u1, d0, z1),
        _local_para_mundo(mov, u1, d1, z1),
        _local_para_mundo(mov, u0, d1, z1),
    ]
    quads = [
        (0, 3, 2, 1),
        (4, 5, 6, 7),
        (0, 1, 5, 4),
        (2, 3, 7, 6),
        (1, 2, 6, 5),
        (3, 0, 4, 7),
    ]
    return v, quads


def gerar_malhas_3d_moveis(moveis: list[dict]) -> dict:
    malhas_m = {"moveis": [], "bancadas": [], "moveis_internos": []}
    pontos_moveis = []

    for idx, mov_in in enumerate(moveis or [], start=1):
        m = normalizar_movel_dict(dict(mov_in), idx=idx)
        if not m["ativo"]:
            continue
        pac = gerar_pecas_locais_movel(m)
        for p in pac["pecas"]:
            cam = p["camada"] if p["camada"] in malhas_m else "moveis"
            malhas_m[cam].append(_box_local_para_prisma_3d(m, p))

        z_topo = m["z_base"] + m["altura"]
        pontos_moveis.append(
            {
                "id": m["id"],
                "nome": m["nome"],
                "x": m["cx"],
                "y": m["cy"],
                "z": round(z_topo + 0.06, 4),
                "info": (
                    f"<b>🪑 {m['id']} — {m['nome']}</b><br>"
                    f"{m['categoria']} ({len(obter_modulos_efetivos(m))} mód. | Chapa {int(round(m['esp_chapa']*1000))}mm)<br>"
                    f"Dim: {m['largura']:.2f} x {m['profundidade']:.2f} x {m['altura']:.2f} m | Base Z: {m['z_base']:+.2f}m<br>"
                    f"Caixa: {m['material_caixa']} ({m['cor_caixa']}) | Frentes: {m['material_frente']} ({m['cor_frente']})<br>"
                    f"<i>Clique no marcador para editar móvel</i>"
                ),
            }
        )
    return {"malhas": malhas_m, "pontos_moveis": pontos_moveis}


# ==============================================================================
# ADAPTADOR 2: PROJEÇÃO 2D COM OCLUSÃO E TRACEJADO SELETIVO (motor_vistas_cortes.py)
# ==============================================================================

def projetar_moveis_para_vista_2d(
    moveis: list[dict],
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

    for idx, mov_in in enumerate(moveis or [], start=1):
        m = normalizar_movel_dict(dict(mov_in), idx=idx)
        if not m["ativo"]:
            continue
        if eh_fachada and not bool(mov_in.get("visivel_fachada", False)):
            continue
        if eh_vista_interna and amb_alvo and m["ambiente"] and m["ambiente"] != amb_alvo:
            continue

        pac = gerar_pecas_locais_movel(m)
        zb = m["z_base"]

        for p in pac["pecas"]:
            cantos_base = [
                _local_para_mundo(m, p["u0"], p["d0"], 0.0)[:2],
                _local_para_mundo(m, p["u1"], p["d0"], 0.0)[:2],
                _local_para_mundo(m, p["u1"], p["d1"], 0.0)[:2],
                _local_para_mundo(m, p["u0"], p["d1"], 0.0)[:2],
            ]
            uvs = [proj_fn(px, py) for px, py in cantos_base]
            us = [q[0] for q in uvs]
            vs = [q[1] for q in uvs]

            if max(vs) < -0.02 or min(vs) > profundidade:
                continue
            ua, ub = max(0.0, min(us)), min(L_plano, max(us))
            za, zb_p = zb + p["z0"], zb + p["z1"]
            if (ub - ua) < 0.006 or (zb_p - za) < 0.006:
                continue

            cam = p["camada"]
            chave_oc = "moveis_internos" if cam == "moveis_internos" else "moveis"

            if (not eh_fachada) and min(vs) <= 0.01 and max(vs) >= -0.01:
                segs_corte.append(
                    {
                        "camada": cam,
                        "pts": [(ua, za), (ub, za), (ub, zb_p), (ua, zb_p), (ua, za)],
                    }
                )
                continue

            v_front = max(0.002, min(vs))
            if p["parte"].startswith("porta_") or p["parte"] == "frente_gaveta":
                v_ord = max(0.002, v_front - 0.004)
            elif cam == "moveis_internos":
                v_ord = max(0.006, v_front + 0.015)
            else:
                v_ord = v_front

            itens_vista.append(
                {
                    "kind": "objeto",
                    "v": v_ord,
                    "poly": sh_box(ua, za, ub, zb_p),
                    "camada": cam,
                    "chave_oculta": chave_oc,
                    "opaco": bool(p["opaco"]),
                    "obj": m,
                }
            )

        for lf in pac["linhas_frente"]:
            pts_w = [_local_para_mundo(m, u, d, z) for u, d, z in lf["pts_loc"]]
            uvzs = [(proj_fn(pw[0], pw[1])[0], proj_fn(pw[0], pw[1])[1], pw[2]) for pw in pts_w]
            vs_l = [q[1] for q in uvzs]
            if max(vs_l) < 0.002 or min(vs_l) > profundidade:
                continue
            pts_uz = [(q[0], q[2]) for q in uvzs]
            if max(q[0] for q in pts_uz) < 0.0 or min(q[0] for q in pts_uz) > L_plano:
                continue
            itens_vista.append(
                {
                    "kind": "linha_movel",
                    "v": max(0.002, min(vs_l) - 0.006),
                    "seg": {
                        "camada": lf["camada"],
                        "pts": pts_uz,
                        "tracejado": bool(lf.get("tracejado", False)),
                    },
                    "chave_oculta": "moveis",
                }
            )

    return itens_vista, segs_corte


# ==============================================================================
# ADAPTADOR 3: PRÉVIA TÉCNICA EM SVG (VISTA FRONTAL + VISTA/CORTE LATERAL COTADAS)
# ==============================================================================

def gerar_svg_movel(
    mov: dict,
    mostrar_interno_tracejado: bool = True,
    largura_px: int = 440,
    altura_px: int = 290,
    tema_escuro: bool = True,
    incluir_lateral: bool = True,
) -> str:
    """
    Gera prancha técnica SVG do móvel com Vista Frontal (incluindo cotas de cada módulo
    e modulação interna tracejada) + Vista/Corte Lateral lado a lado e legenda de materiais/cores.
    """
    m = normalizar_movel_dict(dict(mov))
    pac = gerar_pecas_locais_movel(m)
    W, H, P = m["largura"], m["altura"], m["profundidade"]
    hw, hd = W / 2.0, P / 2.0
    chapa_mm = int(round(m["esp_chapa"] * 1000))

    bg = "#0f172a" if tema_escuro else "#ffffff"
    borda = "#334155" if tema_escuro else "#cbd5e1"
    cor_ext = "#e2e8f0" if tema_escuro else "#0f172a"
    cor_tampo = "#38bdf8" if tema_escuro else "#0369a1"
    cor_int = "#fbbf24" if tema_escuro else "#d97706"
    cor_simb = "#4ade80" if tema_escuro else "#15803d"
    cor_cota = "#94a3b8" if tema_escuro else "#334155"
    cor_sub = "#94a3b8" if tema_escuro else "#475569"

    pad_top, pad_bot, pad_esq, pad_dir = 52, 50, 22, 54
    gap_lat_m = 0.28 if incluir_lateral else 0.0
    larg_tot_m = W + (P + gap_lat_m if incluir_lateral else 0.0)
    area_w = largura_px - pad_esq - pad_dir
    area_h = altura_px - pad_top - pad_bot
    esc = min(area_w / max(larg_tot_m, 0.30), area_h / max(H, 0.25))
    ox_fr = pad_esq + 0.5 * (area_w - larg_tot_m * esc)
    ox_lat = ox_fr + (W + gap_lat_m) * esc
    oy_base = pad_top + area_h

    tx_f = lambda u_loc: ox_fr + (u_loc + hw) * esc
    tx_l = lambda d_loc: ox_lat + (d_loc + hd) * esc
    ty = lambda z_loc: oy_base - z_loc * esc

    cor_c_txt = m["cor_caixa"] if m["cor_caixa"] != "Natural / Padrão do Material" else m["material_caixa"]
    cor_f_txt = m["cor_frente"] if m["cor_frente"] != "Natural / Padrão do Material" else m["material_frente"]
    sub1 = f"{m['ambiente'] or 'Geral'} • Caixa: {m['material_caixa']} ({cor_c_txt}) • Frentes: {cor_f_txt} • {chapa_mm}mm"
    sub2 = f"Dim: {W:.2f}×{P:.2f}×{H:.2f}m | Base Z={m['z_base']:+.2f}m" + (f" | Tampo: {m['material_tampo']}" if m["material_tampo"] != "Sem Tampo" else "")

    elems = [
        f'<rect x="1" y="1" width="{largura_px - 2}" height="{altura_px - 2}" rx="8" fill="{bg}" stroke="{borda}" stroke-width="1.2"/>',
        f'<text x="12" y="18" font-family="sans-serif" font-size="11.5" font-weight="bold" fill="{cor_ext}">{html.escape(m["id"])} — {html.escape(m["nome"])}</text>',
        f'<text x="12" y="31" font-family="sans-serif" font-size="8.6" fill="{cor_sub}">{html.escape(sub1[:84])}</text>',
        f'<text x="12" y="42" font-family="sans-serif" font-size="8.4" fill="{cor_tampo}">{html.escape(sub2[:84])}</text>',
    ]

    # 1) Peças externas (Frontal + Lateral)
    for p in pac["pecas"]:
        if p["camada"] == "moveis_internos":
            continue
        cor = cor_tampo if p["camada"] == "bancadas" else cor_ext
        fill = "rgba(56, 189, 248, 0.14)" if p["camada"] == "bancadas" else "rgba(148, 163, 184, 0.08)"
        sw = 1.5 if p["parte"] in ("tampo", "lateral", "base", "chapeu") else 1.1
        y0, y1 = ty(p["z1"]), ty(p["z0"])
        # Frontal
        fx0, fx1 = tx_f(p["u0"]), tx_f(p["u1"])
        elems.append(f'<rect x="{fx0:.1f}" y="{y0:.1f}" width="{max(0.6, fx1 - fx0):.1f}" height="{max(0.6, y1 - y0):.1f}" fill="{fill}" stroke="{cor}" stroke-width="{sw:.1f}"/>')
        # Lateral (frente à esquerda -> fundo à direita)
        if incluir_lateral:
            lx0, lx1 = tx_l(p["d0"]), tx_l(p["d1"])
            elems.append(f'<rect x="{lx0:.1f}" y="{y0:.1f}" width="{max(0.6, lx1 - lx0):.1f}" height="{max(0.6, y1 - y0):.1f}" fill="{fill}" stroke="{cor}" stroke-width="{sw:.1f}"/>')

    # 2) Modulação interna (tracejada na frontal quando fechada, sólida no corte lateral)
    for p in pac["pecas"]:
        if p["camada"] != "moveis_internos":
            continue
        y0, y1 = ty(p["z1"]), ty(p["z0"])
        if mostrar_interno_tracejado:
            fx0, fx1 = tx_f(p["u0"]), tx_f(p["u1"])
            elems.append(f'<rect x="{fx0:.1f}" y="{y0:.1f}" width="{max(0.6, fx1 - fx0):.1f}" height="{max(0.6, y1 - y0):.1f}" fill="none" stroke="{cor_int}" stroke-width="1.0" stroke-dasharray="4,3"/>')
        if incluir_lateral:
            lx0, lx1 = tx_l(p["d0"]), tx_l(p["d1"])
            elems.append(f'<rect x="{lx0:.1f}" y="{y0:.1f}" width="{max(0.6, lx1 - lx0):.1f}" height="{max(0.6, y1 - y0):.1f}" fill="none" stroke="{cor_int}" stroke-width="1.0"/>')

    # 3) Simbologia frontal (portas/puxadores)
    for lf in pac["linhas_frente"]:
        pts_str = " ".join(f"{tx_f(pt[0]):.1f},{ty(pt[2]):.1f}" for pt in lf["pts_loc"])
        dash = ' stroke-dasharray="4,3"' if lf.get("tracejado") else ""
        elems.append(f'<polyline points="{pts_str}" fill="none" stroke="{cor_simb}" stroke-width="0.95"{dash}/>')

    # 4) Cotas individuais de cada módulo (linha superior ou inferior intermediária) + largura total
    mods_c = pac.get("modulos_coords") or []
    if len(mods_c) > 1:
        y_cm = oy_base + 11
        for um0, um1, md in mods_c:
            xma, xmb = tx_f(um0), tx_f(um1)
            elems.append(f'<line x1="{xma:.1f}" y1="{y_cm:.1f}" x2="{xmb:.1f}" y2="{y_cm:.1f}" stroke="{cor_int}" stroke-width="0.8"/>')
            elems.append(f'<line x1="{xma:.1f}" y1="{y_cm - 3:.1f}" x2="{xma:.1f}" y2="{y_cm + 3:.1f}" stroke="{cor_int}" stroke-width="0.8"/>')
            elems.append(f'<line x1="{xmb:.1f}" y1="{y_cm - 3:.1f}" x2="{xmb:.1f}" y2="{y_cm + 3:.1f}" stroke="{cor_int}" stroke-width="0.8"/>')
            elems.append(f'<text x="{0.5 * (xma + xmb):.1f}" y="{y_cm + 9.5:.1f}" text-anchor="middle" font-family="sans-serif" font-size="7.8" fill="{cor_int}">{md["largura_m"]:.2f}</text>')

    y_cw = oy_base + (28 if len(mods_c) > 1 else 16)
    elems.append(f'<line x1="{tx_f(-hw):.1f}" y1="{y_cw:.1f}" x2="{tx_f(hw):.1f}" y2="{y_cw:.1f}" stroke="{cor_cota}" stroke-width="0.9"/>')
    elems.append(f'<text x="{tx_f(0):.1f}" y="{y_cw + 11:.1f}" text-anchor="middle" font-family="sans-serif" font-size="9" font-weight="bold" fill="{cor_ext}">FRONTAL: {W:.2f} m</text>')

    if incluir_lateral:
        elems.append(f'<line x1="{tx_l(-hd):.1f}" y1="{y_cw:.1f}" x2="{tx_l(hd):.1f}" y2="{y_cw:.1f}" stroke="{cor_cota}" stroke-width="0.9"/>')
        elems.append(f'<text x="{tx_l(0):.1f}" y="{y_cw + 11:.1f}" text-anchor="middle" font-family="sans-serif" font-size="8.6" font-weight="bold" fill="{cor_ext}">LAT: {P:.2f}m</text>')

    x_ch = (tx_l(hd) if incluir_lateral else tx_f(hw)) + 12
    elems.append(f'<line x1="{x_ch:.1f}" y1="{ty(0):.1f}" x2="{x_ch:.1f}" y2="{ty(H):.1f}" stroke="{cor_cota}" stroke-width="0.9"/>')
    elems.append(f'<text x="{x_ch + 5:.1f}" y="{ty(H * 0.5) + 3:.1f}" font-family="sans-serif" font-size="9" fill="{cor_ext}">{H:.2f}m</text>')
    if abs(m["z_base"]) > 0.01:
        elems.append(f'<text x="{x_ch + 4:.1f}" y="{ty(0) + 11:.1f}" font-family="sans-serif" font-size="8" fill="{cor_sub}">Z={m["z_base"]:+.2f}</text>')

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{largura_px}" height="{altura_px}" '
        f'viewBox="0 0 {largura_px} {altura_px}">' + "".join(elems) + "</svg>"
    )


def svg_movel_para_data_uri(svg: str) -> str:
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii")


# ==============================================================================
# ADAPTADOR 4: QUADRO EXECUTIVO DE MARCENARIA + PRANCHA DXF 1:1 (PARA MARCENEIRO)
# ==============================================================================

def montar_dados_quadro_moveis(
    moveis: list[dict],
    agrupar_iguais: bool = False,
    incluir_obs: bool = True,
) -> tuple[list[str], list[list[str]], int]:
    """
    Padrão Projeto Executivo (idêntico ao Quadro de Esquadrias):
    CÓD., AMBIENTE, [QTD.], MÓVEL, LARG.(m), PROF.(m), ALT.(m), BASE Z(m), [MATERIAIS / CORES / MODULAÇÃO].
    """
    ativos = [normalizar_movel_dict(dict(m), idx=i) for i, m in enumerate(moveis or [], start=1) if m.get("ativo", True)]
    ativos.sort(key=lambda x: _chave_ordenacao_id(x.get("id", "")))

    colunas = ["CÓDIGO", "AMBIENTE"]
    if agrupar_iguais:
        colunas.append("QTD.")
    colunas.extend(["MÓVEL", "LARG. (m)", "PROF. (m)", "ALT. (m)", "BASE Z (m)"])
    if incluir_obs:
        colunas.append("MATERIAIS, CORES & MODULAÇÃO")

    linhas = []
    if not agrupar_iguais:
        for m in ativos:
            row = [
                m["id"],
                m["ambiente"] or "-",
                m["nome"],
                f"{m['largura']:.2f}",
                f"{m['profundidade']:.2f}",
                f"{m['altura']:.2f}",
                f"{m['z_base']:+.2f}",
            ]
            if incluir_obs:
                row.append(gerar_descricao_movel(m))
            linhas.append(row)
    else:
        grupos: dict[tuple, list[dict]] = {}
        for m in ativos:
            desc_m = gerar_descricao_movel(m) if incluir_obs else ""
            ch = (
                m["categoria"],
                round(m["largura"], 2),
                round(m["profundidade"], 2),
                round(m["altura"], 2),
                round(m["z_base"], 2),
                desc_m,
            )
            grupos.setdefault(ch, []).append(m)
        for lst in sorted(grupos.values(), key=lambda g: _chave_ordenacao_id(g[0]["id"])):
            m0 = lst[0]
            row = [
                ", ".join(x["id"] for x in lst),
                ", ".join(dict.fromkeys(x["ambiente"] or "-" for x in lst)),
                str(len(lst)),
                m0["nome"],
                f"{m0['largura']:.2f}",
                f"{m0['profundidade']:.2f}",
                f"{m0['altura']:.2f}",
                f"{m0['z_base']:+.2f}",
            ]
            if incluir_obs:
                row.append(gerar_descricao_movel(m0))
            linhas.append(row)

    return colunas, linhas, len(ativos)


def _desenhar_quadro_marcenaria_dxf(
    msp,
    x0: float,
    y0: float,
    colunas: list[str],
    linhas: list[list[str]],
    tot_moveis: int,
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
        cu = col.upper()
        if "MATERIAIS" in cu or "MODULA" in cu:
            w_c = max(5.5, min(14.0, max_chars * 0.085 + 0.6)) * s
        elif "MÓVEL" in cu or "AMBIENTE" in cu:
            w_c = max(2.2, min(4.6, max_chars * 0.11 + 0.5)) * s
        elif "CÓDIGO" in cu:
            w_c = max(1.25, min(3.2, max_chars * 0.12 + 0.35)) * s
        else:
            w_c = max(1.30, max_chars * 0.11 + 0.35) * s
        larguras.append(w_c)

    larg_tot = sum(larguras)
    y_cur = y0

    if incluir_fundo:
        try:
            ht = msp.add_hatch(dxfattribs={"layer": "ARQ_MOV_TAB_FUNDO"})
            ht.set_solid_fill()
            ht.paths.add_polyline_path([(x0, y_cur), (x0 + larg_tot, y_cur), (x0 + larg_tot, y_cur - h_tit), (x0, y_cur - h_tit)], is_closed=True)
        except Exception:
            pass
    msp.add_lwpolyline([(x0, y_cur), (x0 + larg_tot, y_cur), (x0 + larg_tot, y_cur - h_tit), (x0, y_cur - h_tit)], close=True, dxfattribs={"layer": "ARQ_MOV_TAB_BORDAS"})
    msp.add_text("QUADRO EXECUTIVO DE MARCENARIA & MÓVEIS", dxfattribs={"layer": "ARQ_MOV_TEXTO", "height": 0.17 * s}).set_placement((x0 + 0.16 * s, y_cur - 0.34 * s))
    y_cur -= h_tit

    if incluir_fundo:
        try:
            hc = msp.add_hatch(dxfattribs={"layer": "ARQ_MOV_TAB_FUNDO"})
            hc.set_solid_fill()
            hc.paths.add_polyline_path([(x0, y_cur), (x0 + larg_tot, y_cur), (x0 + larg_tot, y_cur - h_cab), (x0, y_cur - h_cab)], is_closed=True)
        except Exception:
            pass
    msp.add_lwpolyline([(x0, y_cur), (x0 + larg_tot, y_cur), (x0 + larg_tot, y_cur - h_cab), (x0, y_cur - h_cab)], close=True, dxfattribs={"layer": "ARQ_MOV_TAB_BORDAS"})
    xc = x0
    for w_c, col in zip(larguras, colunas):
        msp.add_text(col, dxfattribs={"layer": "ARQ_MOV_TEXTO", "height": 0.11 * s}).set_placement((xc + 0.08 * s, y_cur - 0.26 * s))
        xc += w_c
    y_cur -= h_cab

    y_topo_dados = y_cur
    for row in linhas:
        xc = x0
        for w_c, val in zip(larguras, row):
            txt_v = str(val)[:150]
            msp.add_text(txt_v, dxfattribs={"layer": "ARQ_MOV_EXT", "height": 0.095 * s}).set_placement((xc + 0.08 * s, y_cur - 0.23 * s))
            xc += w_c
        y_cur -= h_lin
        msp.add_line((x0, y_cur), (x0 + larg_tot, y_cur), dxfattribs={"layer": "ARQ_MOV_QUADRO"})

    xc = x0
    for w_c in larguras[:-1]:
        xc += w_c
        msp.add_line((xc, y_topo_dados + h_cab), (xc, y_cur), dxfattribs={"layer": "ARQ_MOV_QUADRO"})

    msp.add_lwpolyline([(x0, y_topo_dados), (x0 + larg_tot, y_topo_dados), (x0 + larg_tot, y_cur), (x0, y_cur)], close=True, dxfattribs={"layer": "ARQ_MOV_TAB_BORDAS"})
    msp.add_lwpolyline([(x0, y_cur), (x0 + larg_tot, y_cur), (x0 + larg_tot, y_cur - h_rod), (x0, y_cur - h_rod)], close=True, dxfattribs={"layer": "ARQ_MOV_TAB_BORDAS"})
    msp.add_text(f"TOTAL DE MÓVEIS / PEÇAS DE MARCENARIA: {tot_moveis} un. (Dimensões em metros — conferir medidas em obra)", dxfattribs={"layer": "ARQ_MOV_TEXTO", "height": 0.105 * s}).set_placement((x0 + 0.14 * s, y_cur - 0.25 * s))
    return larg_tot


def exportar_detalhes_moveis_dxf(
    moveis: list[dict],
    incluir_interno_tracejado: bool = True,
    colunas: int = 2,
    escala: float = 1.0,
    incluir_quadro: bool = True,
    agrupar_iguais: bool = False,
    incluir_obs: bool = True,
    incluir_fundo_quadro: bool = True,
) -> bytes:
    """
    Exporta Prancha Executiva de Marcenaria 1:1 em DXF para o marceneiro:
    - Quadro Executivo completo (CÓD., Ambiente, dimensões, espessura da chapa, materiais/cores e modulação)
    - Ao lado: Vista Frontal cotada (largura total + largura exata de cada módulo + altura + base Z + abertura de portas
      + modulação interna tracejada) e Vista/Corte Lateral cotada (profundidade + prateleiras + tampo + rodapé).
    """
    import io
    import ezdxf

    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    if "DASHED" not in doc.linetypes:
        try:
            doc.linetypes.add("DASHED", pattern=[0.20, 0.12, -0.08], description="Tracejado _ _ _")
        except Exception:
            pass
    lt_dash = "DASHED" if "DASHED" in doc.linetypes else "CONTINUOUS"

    for nome, cor, lw, lt in [
        ("ARQ_MOV_EXT", 7, 25, "CONTINUOUS"),
        ("ARQ_MOV_TAMPO", 4, 25, "CONTINUOUS"),
        ("ARQ_MOV_INTERNO", 30, 13, lt_dash),
        ("ARQ_MOV_SIMBOLO", 3, 13, lt_dash),
        ("ARQ_MOV_COTAS", 1, 13, "CONTINUOUS"),
        ("ARQ_MOV_TEXTO", 2, 18, "CONTINUOUS"),
        ("ARQ_MOV_QUADRO", 8, 13, "CONTINUOUS"),
        ("ARQ_MOV_TAB_BORDAS", 7, 35, "CONTINUOUS"),
        ("ARQ_MOV_TAB_FUNDO", 253, 9, "CONTINUOUS"),
    ]:
        if nome not in doc.layers:
            doc.layers.add(nome, color=cor, lineweight=lw, linetype=lt)

    ativos = [normalizar_movel_dict(dict(m), idx=i) for i, m in enumerate(moveis or [], start=1) if m.get("ativo", True)]
    ativos.sort(key=lambda x: _chave_ordenacao_id(x.get("id", "")))
    if not ativos:
        stream = io.StringIO()
        doc.write(stream)
        return stream.getvalue().encode("utf-8")

    s = max(0.20, float(escala))
    x_prancha = 0.0

    # 1. Quadro Executivo de Marcenaria à esquerda (opcional)
    if incluir_quadro:
        cols_q, rows_q, tot_q = montar_dados_quadro_moveis(ativos, agrupar_iguais=agrupar_iguais, incluir_obs=incluir_obs)
        larg_tab = _desenhar_quadro_marcenaria_dxf(
            msp, 0.0, 0.0, cols_q, rows_q, tot_q, escala=s, incluir_fundo=incluir_fundo_quadro
        )
        x_prancha = larg_tab + 1.50 * s

    # 2. Prancha de Detalhamento Cotada (Vistas Frontais + Cortes Laterais)
    max_w = max(m["largura"] + m["profundidade"] + 0.75 for m in ativos)
    max_h = max(m["altura"] for m in ativos)
    cel_w = (max_w + 1.60) * s
    cel_h = (max_h + 1.95) * s
    n_cols = max(1, min(colunas, len(ativos)))

    msp.add_text("DETALHAMENTO EXECUTIVO DE MARCENARIA (VISTAS FRONTAIS + CORTES LATERAIS — ESC. 1:1)", dxfattribs={"layer": "ARQ_MOV_TEXTO", "height": 0.16 * s}).set_placement((x_prancha, 0.25 * s))

    def _cota_h(xa, xb, yc, yref, txt):
        if abs(xb - xa) < 0.02:
            return
        ht = 0.068 * s
        msp.add_line((xa, yc), (xb, yc), dxfattribs={"layer": "ARQ_MOV_COTAS"})
        msp.add_line((xa, yref), (xa, yc - 0.03 * s), dxfattribs={"layer": "ARQ_MOV_COTAS"})
        msp.add_line((xb, yref), (xb, yc - 0.03 * s), dxfattribs={"layer": "ARQ_MOV_COTAS"})
        msp.add_line((xa - 0.025 * s, yc - 0.025 * s), (xa + 0.025 * s, yc + 0.025 * s), dxfattribs={"layer": "ARQ_MOV_COTAS"})
        msp.add_line((xb - 0.025 * s, yc - 0.025 * s), (xb + 0.025 * s, yc + 0.025 * s), dxfattribs={"layer": "ARQ_MOV_COTAS"})
        msp.add_text(txt, dxfattribs={"layer": "ARQ_MOV_COTAS", "height": ht}).set_placement((0.5 * (xa + xb) - len(txt) * ht * 0.28, yc + 0.03 * s))

    def _cota_v(ya, yb, xc, xref, txt):
        if abs(yb - ya) < 0.02:
            return
        ht = 0.068 * s
        msp.add_line((xc, ya), (xc, yb), dxfattribs={"layer": "ARQ_MOV_COTAS"})
        msp.add_line((xref, ya), (xc + 0.03 * s, ya), dxfattribs={"layer": "ARQ_MOV_COTAS"})
        msp.add_line((xref, yb), (xc + 0.03 * s, yb), dxfattribs={"layer": "ARQ_MOV_COTAS"})
        msp.add_line((xc - 0.025 * s, ya - 0.025 * s), (xc + 0.025 * s, ya + 0.025 * s), dxfattribs={"layer": "ARQ_MOV_COTAS"})
        msp.add_line((xc - 0.025 * s, yb - 0.025 * s), (xc + 0.025 * s, yb + 0.025 * s), dxfattribs={"layer": "ARQ_MOV_COTAS"})
        msp.add_text(txt, dxfattribs={"layer": "ARQ_MOV_COTAS", "height": ht, "rotation": 90}).set_placement((xc - 0.03 * s, 0.5 * (ya + yb) - len(txt) * ht * 0.28))

    for idx, m in enumerate(ativos):
        col, lin = idx % n_cols, idx // n_cols
        cx0, cy_top = x_prancha + col * cel_w, -lin * cel_h
        cy_bot = cy_top - cel_h
        msp.add_lwpolyline([(cx0, cy_top), (cx0 + cel_w, cy_top), (cx0 + cel_w, cy_bot), (cx0, cy_bot)], close=True, dxfattribs={"layer": "ARQ_MOV_QUADRO"})

        pac = gerar_pecas_locais_movel(m)
        W_s, P_s, H_s = m["largura"] * s, m["profundidade"] * s, m["altura"] * s
        hw, hd = m["largura"] / 2.0, m["profundidade"] / 2.0
        ox_fr = cx0 + 0.50 * s
        oy = cy_bot + 0.78 * s
        ox_lat = ox_fr + W_s + 0.72 * s

        for p in pac["pecas"]:
            eh_int = p["camada"] == "moveis_internos"
            ly = "ARQ_MOV_INTERNO" if eh_int else ("ARQ_MOV_TAMPO" if p["camada"] == "bancadas" else "ARQ_MOV_EXT")
            attr_fr = {"layer": ly}
            if eh_int and lt_dash == "DASHED":
                attr_fr["linetype"] = "DASHED"

            fz0, fz1 = oy + p["z0"] * s, oy + p["z1"] * s
            # Vista Frontal (u x z)
            if (not eh_int) or incluir_interno_tracejado:
                fx0, fx1 = ox_fr + (p["u0"] + hw) * s, ox_fr + (p["u1"] + hw) * s
                msp.add_lwpolyline([(fx0, fz0), (fx1, fz0), (fx1, fz1), (fx0, fz1)], close=True, dxfattribs=attr_fr)

            # Vista / Corte Lateral (d x z — frente à esquerda, fundo à direita)
            lx0, lx1 = ox_lat + (p["d0"] + hd) * s, ox_lat + (p["d1"] + hd) * s
            attr_lat = {"layer": "ARQ_MOV_EXT" if eh_int else ly}
            msp.add_lwpolyline([(lx0, fz0), (lx1, fz0), (lx1, fz1), (lx0, fz1)], close=True, dxfattribs=attr_lat)

        for lf in pac["linhas_frente"]:
            pts = [(ox_fr + (pt[0] + hw) * s, oy + pt[2] * s) for pt in lf["pts_loc"]]
            attr_s = {"layer": "ARQ_MOV_SIMBOLO"}
            if lf.get("tracejado") and lt_dash == "DASHED":
                attr_s["linetype"] = "DASHED"
            msp.add_lwpolyline(pts, dxfattribs=attr_s)

        # Cotas individuais de cada módulo na frontal + largura total + profundidade + altura + base Z
        mods_c = pac.get("modulos_coords") or []
        if len(mods_c) > 1:
            for um0, um1, md in mods_c:
                _cota_h(ox_fr + (um0 + hw) * s, ox_fr + (um1 + hw) * s, oy - 0.18 * s, oy, f"{md['largura_m']:.2f}")
            _cota_h(ox_fr, ox_fr + W_s, oy - 0.42 * s, oy, f"TOTAL {m['largura']:.2f}")
        else:
            _cota_h(ox_fr, ox_fr + W_s, oy - 0.24 * s, oy, f"{m['largura']:.2f}")

        _cota_h(ox_lat, ox_lat + P_s, oy - 0.24 * s, oy, f"PROF {m['profundidade']:.2f}")
        _cota_v(oy, oy + H_s, ox_lat + P_s + 0.24 * s, ox_lat + P_s, f"ALT {m['altura']:.2f}")
        if m["alt_rodape"] >= 0.03:
            _cota_v(oy, oy + m["alt_rodape"] * s, ox_fr - 0.18 * s, ox_fr, f"ROD {m['alt_rodape']:.2f}")

        # Subtítulos de vista
        msp.add_text("VISTA FRONTAL", dxfattribs={"layer": "ARQ_MOV_TEXTO", "height": 0.065 * s}).set_placement((ox_fr, oy - 0.62 * s))
        msp.add_text("CORTE LATERAL", dxfattribs={"layer": "ARQ_MOV_TEXTO", "height": 0.065 * s}).set_placement((ox_lat, oy - 0.62 * s))

        # Cabeçalho da célula com materiais, cores e chapa
        chapa_mm = int(round(m["esp_chapa"] * 1000))
        msp.add_text(
            f"{m['id']} - {m['nome']} ({m['ambiente'] or 'Geral'}) | Base Z={m['z_base']:+.2f}m | Chapa {chapa_mm}mm",
            dxfattribs={"layer": "ARQ_MOV_TEXTO", "height": 0.105 * s},
        ).set_placement((cx0 + 0.14 * s, cy_top - 0.22 * s))
        msp.add_text(
            f"Caixa: {m['material_caixa']} ({m['cor_caixa']}) | Frentes: {m['material_frente']} ({m['cor_frente']}) | Pux.: {m['puxador']}",
            dxfattribs={"layer": "ARQ_MOV_TEXTO", "height": 0.065 * s},
        ).set_placement((cx0 + 0.14 * s, cy_top - 0.37 * s))
        desc_curta = gerar_descricao_movel(m)[:130]
        msp.add_text(desc_curta, dxfattribs={"layer": "ARQ_MOV_TEXTO", "height": 0.058 * s}).set_placement((cx0 + 0.14 * s, cy_top - 0.50 * s))

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")
