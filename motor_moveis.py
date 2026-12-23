import base64
import html
import math
import re
import base64
import html
import math
import re

from catalogos.catalogo_moveis import (
    OPCOES_CATEGORIA_MOVEL,
    OPCOES_MATERIAL_CAIXA,
    OPCOES_MATERIAL_TAMPO,
    OPCOES_ORIENTACAO_MOVEL,
    OPCOES_TIPO_FRENTE,
    PRESETS_CATEGORIA,
)


def _chave_ordenacao_id(codigo: str) -> tuple[str, int, str]:
    m = re.match(r"^([A-Za-z]+)(\d+)$", str(codigo or "").strip())
    if m:
        return (m.group(1).upper(), int(m.group(2)), str(codigo))
    return (str(codigo).upper(), 999999, str(codigo))


def criar_movel_padrao(
    categoria: str = "Armário Baixo / Balcão",
    idx: int = 1,
    cx: float = 2.0,
    cy: float = 2.0,
    ambiente: str = "",
    rotacao_graus: float = 0.0,
    z_piso_ambiente: float = 0.0,
) -> dict:
    """Cria um dicionário completo de móvel paramétrico com preset da categoria escolhida."""
    cat = categoria if categoria in PRESETS_CATEGORIA else OPCOES_CATEGORIA_MOVEL[0]
    p = PRESETS_CATEGORIA[cat]
    mov = {
        "id": f"M{idx:02d}",
        "ativo": True,
        "nome": f"{cat.split('/')[0].strip()} {idx:02d}",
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
        "material_tampo": p["material_tampo"],
        "esp_chapa": 0.018,
        "esp_tampo": float(p["esp_tampo"]),
        "alt_rodape": float(p["alt_rodape"]),
        "qtd_modulos": int(p["qtd_modulos"]),
        "qtd_prateleiras": int(p["qtd_prateleiras"]),
        "qtd_gavetas": int(p["qtd_gavetas"]),
        "tem_cabideiro": bool(p["tem_cabideiro"]),
        "tem_maleiro": bool(p["tem_maleiro"]),
        "obs_manual": "",
    }
    return normalizar_movel_dict(mov, idx=idx)


def normalizar_movel_dict(mov: dict, idx: int = 1) -> dict:
    """Garante contrato único e seguro para qualquer móvel (incluindo projetos antigos no Neon/JSON)."""
    cat = str(mov.get("categoria") or OPCOES_CATEGORIA_MOVEL[0])
    if cat not in OPCOES_CATEGORIA_MOVEL:
        cat = OPCOES_CATEGORIA_MOVEL[0]
    p = PRESETS_CATEGORIA[cat]

    mov["id"] = str(mov.get("id") or f"M{idx:02d}")
    mov["ativo"] = bool(mov.get("ativo", mov.get("ativa", True)))
    mov["nome"] = str(mov.get("nome") or f"{cat.split('/')[0].strip()} {idx:02d}")[:36]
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
    mt = str(mov.get("material_tampo") or p["material_tampo"])
    mov["material_tampo"] = mt

    mov["esp_chapa"] = round(max(0.012, min(0.060, float(mov.get("esp_chapa", 0.018)))), 4)
    esp_t = 0.0 if mt == "Sem Tampo" else float(mov.get("esp_tampo", p["esp_tampo"] or 0.03))
    mov["esp_tampo"] = round(max(0.0, min(0.15, esp_t)), 4)
    mov["alt_rodape"] = round(max(0.0, min(0.35, float(mov.get("alt_rodape", p["alt_rodape"])))), 4)
    mov["qtd_modulos"] = max(1, min(10, int(mov.get("qtd_modulos", p["qtd_modulos"]))))
    mov["qtd_prateleiras"] = max(0, min(12, int(mov.get("qtd_prateleiras", p["qtd_prateleiras"]))))
    mov["qtd_gavetas"] = max(0, min(12, int(mov.get("qtd_gavetas", p["qtd_gavetas"]))))
    mov["tem_cabideiro"] = bool(mov.get("tem_cabideiro", p["tem_cabideiro"]))
    mov["tem_maleiro"] = bool(mov.get("tem_maleiro", p["tem_maleiro"]))
    mov["obs_manual"] = str(mov.get("obs_manual") or "").strip()
    return mov


def gerar_descricao_movel(mov: dict) -> str:
    m = normalizar_movel_dict(dict(mov))
    partes = [f"{m['categoria']} ({m['tipo_frente']}) - {m['material_caixa']}"]
    if m["material_tampo"] != "Sem Tampo":
        partes.append(f"Tampo: {m['material_tampo']}")
    det = []
    if m["qtd_modulos"] > 1:
        det.append(f"{m['qtd_modulos']} mód.")
    if m["qtd_prateleiras"] > 0:
        det.append(f"{m['qtd_prateleiras']} prat.")
    if m["qtd_gavetas"] > 0:
        det.append(f"{m['qtd_gavetas']} gav.")
    if m["tem_cabideiro"]:
        det.append("cabideiro")
    if det:
        partes.append(", ".join(det))
    if m["obs_manual"]:
        partes.append(m["obs_manual"])
    return " | ".join(partes)


# ==============================================================================
# TRANSFORMAÇÃO LOCAL -> MUNDO (MÓVEL EM QUALQUER ORIENTAÇÃO)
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
# GERADOR PARAMÉTRICO DE PEÇAS LOCAIS (BOXES 3D + MÓDULOS EXTERNOS & INTERNOS)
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
    Constrói todas as peças paramétricas do móvel no sistema local (u, d, z):
    - caixas externas (`camada="moveis"` ou `"bancadas"`, `opaco=True`): laterais, tampo, base, rodapé, portas fechadas, frentes de gaveta.
    - modulação interna (`camada="moveis_internos"`, `opaco=False`): prateleiras, divisórias, gaveteiro interno, cabideiro, maleiro.
    - linhas_frente: simbologia frontal (linhas de abertura/giro das portas, setas de correr, puxadores) sobre d = -P/2.
    """
    m = normalizar_movel_dict(dict(mov))
    W, P, H = m["largura"], m["profundidade"], m["altura"]
    hw, hd = W / 2.0, P / 2.0
    t = m["esp_chapa"]
    esp_tampo = m["esp_tampo"] if m["material_tampo"] != "Sem Tampo" else 0.0
    rodape = min(H * 0.25, m["alt_rodape"])
    cat = m["categoria"]
    tf = m["tipo_frente"]
    aberto = (tf == "Aberto (Sem Portas)") or bool(m["portas_abertas"])
    n_mod = m["qtd_modulos"]
    n_prat = m["qtd_prateleiras"]
    n_gav = m["qtd_gavetas"]
    modelo_g = str(PRESETS_CATEGORIA.get(cat, {}).get("modelo_geom", "armario"))

    pecas: list[dict] = []
    linhas_frente: list[dict] = []

    def add_p(u0, u1, d0, d1, z0, z1, camada, opaco, parte, detalhe=""):
        b = _box_local(u0, u1, d0, d1, z0, z1, camada, opaco, parte, detalhe)
        if b:
            pecas.append(b)

    # Casos especiais guiados por `modelo_geom` no catálogo: Bancada/Mesa/Escrivaninha, Cama, Sofá
    if modelo_g == "bancada" or cat == "Bancada / Ilha / Mesa":
        z_tampo_bot = max(0.20, H - max(0.03, esp_tampo))
        add_p(-hw, hw, -hd, hd, z_tampo_bot, H, "bancadas", True, "tampo")
        add_p(-hw, -hw + max(0.04, t * 2), -hd + 0.03, hd - 0.03, 0.0, z_tampo_bot, "moveis", True, "lateral")
        add_p(hw - max(0.04, t * 2), hw, -hd + 0.03, hd - 0.03, 0.0, z_tampo_bot, "moveis", True, "lateral")
        if n_prat > 0:
            add_p(-hw + 0.04, hw - 0.04, -hd + 0.06, hd - 0.06, 0.22, 0.22 + t, "moveis_internos", False, "prateleira")
        return {"mov": m, "pecas": pecas, "linhas_frente": linhas_frente}

    if modelo_g == "cama" or cat == "Cama / Cabeceira":
        h_box = min(0.32, H * 0.35)
        h_colchao = min(0.26, H * 0.28)
        esp_cab = 0.08
        add_p(-hw, hw, hd - esp_cab, hd, 0.0, H, "moveis", True, "cabeceira")
        add_p(-hw + 0.04, hw - 0.04, -hd, hd - esp_cab, 0.06, 0.06 + h_box, "moveis", True, "base")
        add_p(-hw + 0.05, hw - 0.05, -hd + 0.02, hd - esp_cab - 0.01, 0.06 + h_box, 0.06 + h_box + h_colchao, "moveis", True, "colchao")
        return {"mov": m, "pecas": pecas, "linhas_frente": linhas_frente}

    if modelo_g == "sofa" or cat == "Sofá / Poltrona":
        h_ass = min(0.44, H * 0.52)
        larg_br = min(0.18, W * 0.12)
        esp_enc = min(0.22, P * 0.26)
        add_p(-hw, -hw + larg_br, -hd, hd, 0.05, min(H * 0.78, h_ass + 0.24), "moveis", True, "braco")
        add_p(hw - larg_br, hw, -hd, hd, 0.05, min(H * 0.78, h_ass + 0.24), "moveis", True, "braco")
        add_p(-hw + larg_br, hw - larg_br, hd - esp_enc, hd, 0.05, H, "moveis", True, "encosto")
        add_p(-hw + larg_br, hw - larg_br, -hd, hd - esp_enc, 0.05, h_ass, "moveis", True, "assento")
        w_int = W - 2 * larg_br
        for k in range(1, max(1, n_mod)):
            uk = -hw + larg_br + w_int * (k / n_mod)
            linhas_frente.append({"pts_loc": [(uk, -hd, 0.08), (uk, -hd, h_ass)], "camada": "moveis", "tracejado": False})
        return {"mov": m, "pecas": pecas, "linhas_frente": linhas_frente}

    # ==========================================================================
    # MARCENARIA DE ARMÁRIOS / BALCÕES / GABINETES / CLOSETS / ESTANTES / RACKS
    # ==========================================================================
    z_top_caixa = max(rodape + 0.15, H - esp_tampo)
    d_frente_caixa = -hd + (t if (not aberto and P > 0.10) else 0.0)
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

    # Vão útil interno
    u_i0, u_i1 = -hw + t, hw - t
    z_i0, z_i1 = rodape + t, z_top_caixa - t
    w_int = max(0.10, u_i1 - u_i0)
    h_int = max(0.10, z_i1 - z_i0)
    d_int0 = min(d_fundo_int - 0.008, d_frente_caixa + min(0.025, max(0.006, P * 0.20)))
    d_int1 = max(d_int0 + 0.006, d_fundo_int - 0.005)

    # 4. MODULAÇÃO INTERNA (`camada="moveis_internos"`, `opaco=False`)
    w_mod = w_int / float(n_mod)
    for k in range(1, n_mod):
        uk = u_i0 + k * w_mod
        add_p(uk - t / 2.0, uk + t / 2.0, d_int0, d_int1, z_i0, z_i1, "moveis_internos", False, "divisoria")

    z_topo_util = z_i1
    if m["tem_maleiro"] and h_int >= 1.60:
        z_mal = z_i1 - min(0.45, h_int * 0.20)
        add_p(u_i0, u_i1, d_int0, d_int1, z_mal - t / 2.0, z_mal + t / 2.0, "moveis_internos", False, "maleiro")
        z_topo_util = z_mal - t / 2.0

    if n_gav > 0 and tf != "Gavetas":
        h_gav_tot = min((z_topo_util - z_i0) * 0.45, n_gav * 0.17)
        h_g = h_gav_tot / float(n_gav)
        u_ga = u_i0 + 0.015
        u_gb = (u_i0 + w_mod - 0.015) if (n_mod >= 2 and h_int >= 1.40) else (u_i1 - 0.015)
        for g in range(n_gav):
            zg0 = z_i0 + g * h_g + 0.012
            zg1 = z_i0 + (g + 1) * h_g - 0.008
            add_p(u_ga, u_gb, d_int0, d_int0 + 0.020, zg0, zg1, "moveis_internos", False, "gaveta_interna")
        add_p(u_ga - 0.01, u_gb + 0.01, d_int0, d_int1, z_i0 + h_gav_tot, z_i0 + h_gav_tot + t, "moveis_internos", False, "tampo_gaveteiro")
    elif n_gav > 0 and tf == "Gavetas":
        h_g = h_int / float(n_gav)
        for g in range(n_gav):
            zg0 = z_i0 + g * h_g + 0.015
            zg1 = z_i0 + (g + 1) * h_g - 0.015
            add_p(u_i0 + 0.02, u_i1 - 0.02, d_int0, d_int1 - 0.03, zg0, zg1, "moveis_internos", False, "caixa_gaveta")

    if m["tem_cabideiro"] and (z_topo_util - z_i0) >= 0.90:
        z_cab = z_topo_util - 0.09
        d_cab = 0.5 * (d_int0 + d_int1)
        u_ca = (u_i0 + w_mod + 0.01) if (n_mod >= 2 and n_gav > 0 and h_int >= 1.40) else (u_i0 + 0.01)
        add_p(u_ca, u_i1 - 0.01, d_cab - 0.012, d_cab + 0.012, z_cab - 0.012, z_cab + 0.012, "moveis_internos", False, "cabideiro")

    if n_prat > 0:
        z_p_ini = z_i0
        z_p_fim = z_topo_util
        u_pa, u_pb = u_i0, u_i1
        if m["tem_cabideiro"] and n_mod >= 2:
            u_pa, u_pb = u_i0, u_i0 + w_mod
            if n_gav > 0:
                z_p_ini = z_i0 + min((z_topo_util - z_i0) * 0.45, n_gav * 0.17) + t
        passo_p = (z_p_fim - z_p_ini) / float(n_prat + 1)
        for r in range(1, n_prat + 1):
            zp = z_p_ini + r * passo_p
            add_p(u_pa + 0.005, u_pb - 0.005, d_int0, d_int1, zp - t / 2.0, zp + t / 2.0, "moveis_internos", False, "prateleira")

    # 5. FRENTES OPACAS (Portas / Gavetas / Basculante) em d = [-hd, -hd + t]
    if not aberto:
        folga = 0.003
        d_f0, d_f1 = -hd, -hd + t
        z_f0, z_f1 = rodape + folga, z_top_caixa - folga
        h_fr = max(0.08, z_f1 - z_f0)

        if tf == "Gavetas":
            n_g_ext = max(1, n_gav)
            wf = W / float(n_mod)
            hg = h_fr / float(n_g_ext)
            for c_i in range(n_mod):
                ua = -hw + c_i * wf + folga
                ub = -hw + (c_i + 1) * wf - folga
                for g in range(n_g_ext):
                    ga = z_f0 + g * hg + folga
                    gb = z_f0 + (g + 1) * hg - folga
                    add_p(ua, ub, d_f0, d_f1, ga, gb, "moveis", True, "frente_gaveta")
                    um, zm = 0.5 * (ua + ub), gb - min(0.04, (gb - ga) * 0.28)
                    pw = min(0.14, (ub - ua) * 0.35)
                    linhas_frente.append({"pts_loc": [(um - pw / 2.0, d_f0, zm), (um + pw / 2.0, d_f0, zm)], "camada": "moveis", "tracejado": False})

        elif tf == "Basculante":
            wf = W / float(n_mod)
            for c_i in range(n_mod):
                ua = -hw + c_i * wf + folga
                ub = -hw + (c_i + 1) * wf - folga
                add_p(ua, ub, d_f0, d_f1, z_f0, z_f1, "moveis", True, "porta_basculante")
                um = 0.5 * (ua + ub)
                linhas_frente.append({"pts_loc": [(ua, d_f0, z_f0), (um, d_f0, z_f1), (ub, d_f0, z_f0)], "camada": "moveis", "tracejado": True})

        elif tf == "Portas de Correr":
            n_p = max(2, n_mod)
            wf = W / float(n_p)
            zm = 0.5 * (z_f0 + z_f1)
            for c_i in range(n_p):
                ua = -hw + c_i * wf + folga
                ub = -hw + (c_i + 1) * wf - folga
                add_p(ua, ub, d_f0, d_f1, z_f0, z_f1, "moveis", True, "porta_correr")
                um = 0.5 * (ua + ub)
                s_dir = 1.0 if c_i % 2 == 0 else -1.0
                cs = min(0.24, (ub - ua) * 0.38)
                x0s, x1s = um - s_dir * cs * 0.5, um + s_dir * cs * 0.5
                linhas_frente.append({"pts_loc": [(x0s, d_f0, zm), (x1s, d_f0, zm)], "camada": "moveis", "tracejado": False})
                linhas_frente.append({"pts_loc": [(x1s - s_dir * 0.04, d_f0, zm + 0.025), (x1s, d_f0, zm), (x1s - s_dir * 0.04, d_f0, zm - 0.025)], "camada": "moveis", "tracejado": False})

        elif tf == "Misto (Portas + Gavetas)" and n_mod >= 2 and n_gav > 0:
            wf = W / float(n_mod)
            ua_g = -hw + folga
            ub_g = -hw + wf - folga
            hg = h_fr / float(n_gav)
            for g in range(n_gav):
                ga = z_f0 + g * hg + folga
                gb = z_f0 + (g + 1) * hg - folga
                add_p(ua_g, ub_g, d_f0, d_f1, ga, gb, "moveis", True, "frente_gaveta")
                um, zm = 0.5 * (ua_g + ub_g), gb - min(0.04, (gb - ga) * 0.28)
                pw = min(0.14, (ub_g - ua_g) * 0.35)
                linhas_frente.append({"pts_loc": [(um - pw / 2.0, d_f0, zm), (um + pw / 2.0, d_f0, zm)], "camada": "moveis", "tracejado": False})
            zm_p = 0.5 * (z_f0 + z_f1)
            for c_i in range(1, n_mod):
                ua = -hw + c_i * wf + folga
                ub = -hw + (c_i + 1) * wf - folga
                add_p(ua, ub, d_f0, d_f1, z_f0, z_f1, "moveis", True, "porta_abrir")
                dobr_e = (c_i % 2 == 1)
                xd, xf = (ua, ub) if dobr_e else (ub, ua)
                linhas_frente.append({"pts_loc": [(xd, d_f0, z_f0), (xf, d_f0, zm_p), (xd, d_f0, z_f1)], "camada": "moveis", "tracejado": True})

        else:  # Portas de Abrir
            wf = W / float(n_mod)
            zm = 0.5 * (z_f0 + z_f1)
            for c_i in range(n_mod):
                ua = -hw + c_i * wf + folga
                ub = -hw + (c_i + 1) * wf - folga
                add_p(ua, ub, d_f0, d_f1, z_f0, z_f1, "moveis", True, "porta_abrir")
                dobr_e = (c_i % 2 == 0)
                xd, xf = (ua, ub) if dobr_e else (ub, ua)
                linhas_frente.append({"pts_loc": [(xd, d_f0, z_f0), (xf, d_f0, zm), (xd, d_f0, z_f1)], "camada": "moveis", "tracejado": True})
                xp = (ub - 0.04) if dobr_e else (ua + 0.04)
                linhas_frente.append({"pts_loc": [(xp, d_f0, zm - 0.07), (xp, d_f0, zm + 0.07)], "camada": "moveis", "tracejado": False})

    return {"mov": m, "pecas": pecas, "linhas_frente": linhas_frente}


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
    """
    Retorna prismas 3D separados por camada (`moveis`, `bancadas`, `moveis_internos`)
    e metadados clicáveis (`pontos_moveis`) para Plotly 3D, DXF 3D e IFC4.
    """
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
                    f"{m['categoria']} ({m['tipo_frente']})<br>"
                    f"Dim: {m['largura']:.2f} x {m['profundidade']:.2f} x {m['altura']:.2f} m | Base Z: {m['z_base']:+.2f}m<br>"
                    f"Caixa: {m['material_caixa']} | Tampo: {m['material_tampo']}<br>"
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
    """
    Projeta todos os móveis ativos para o motor de oclusão de `motor_vistas_cortes.py`.
    Retorna (itens_vista, segs_corte), separando frentes opacas (`moveis`/`bancadas`)
    da modulação interna (`moveis_internos`) para que o tracejado seletivo funcione automaticamente.
    """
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
# ADAPTADOR 3: PRÉVIA TÉCNICA EM SVG (ELEVAÇÃO FRONTAL + MODULAÇÃO INTERNA)
# ==============================================================================

def gerar_svg_movel(
    mov: dict,
    mostrar_interno_tracejado: bool = True,
    largura_px: int = 330,
    altura_px: int = 270,
    tema_escuro: bool = True,
) -> str:
    """Gera miniatura técnica SVG frontal do móvel com cotas e modulação interna tracejada."""
    m = normalizar_movel_dict(dict(mov))
    pac = gerar_pecas_locais_movel(m)
    W, H, P = m["largura"], m["altura"], m["profundidade"]
    hw = W / 2.0

    bg = "#0f172a" if tema_escuro else "#ffffff"
    borda = "#334155" if tema_escuro else "#cbd5e1"
    cor_ext = "#e2e8f0" if tema_escuro else "#0f172a"
    cor_tampo = "#38bdf8" if tema_escuro else "#0369a1"
    cor_int = "#fbbf24" if tema_escuro else "#d97706"
    cor_simb = "#4ade80" if tema_escuro else "#15803d"
    cor_cota = "#94a3b8" if tema_escuro else "#334155"
    cor_sub = "#94a3b8" if tema_escuro else "#475569"

    pad_top, pad_bot, pad_esq, pad_dir = 44, 42, 24, 56
    area_w, area_h = largura_px - pad_esq - pad_dir, altura_px - pad_top - pad_bot
    esc = min(area_w / max(W, 0.25), area_h / max(H, 0.25))
    ox = pad_esq + 0.5 * (area_w - W * esc)
    oy_base = pad_top + area_h

    tx = lambda u_loc: ox + (u_loc + hw) * esc
    ty = lambda z_loc: oy_base - z_loc * esc

    elems = [
        f'<rect x="1" y="1" width="{largura_px - 2}" height="{altura_px - 2}" rx="8" fill="{bg}" stroke="{borda}" stroke-width="1.2"/>',
        f'<text x="12" y="19" font-family="sans-serif" font-size="12" font-weight="bold" fill="{cor_ext}">{html.escape(m["id"])} — {html.escape(m["nome"])}</text>',
        f'<text x="12" y="33" font-family="sans-serif" font-size="9.2" fill="{cor_sub}">{html.escape(m["tipo_frente"])} • {html.escape(m["material_caixa"])} • P={P:.2f}m</text>',
    ]

    eh_aberto = (m["tipo_frente"] == "Aberto (Sem Portas)") or m["portas_abertas"]

    for p in pac["pecas"]:
        if p["camada"] == "moveis_internos":
            continue
        x0, x1 = tx(p["u0"]), tx(p["u1"])
        y0, y1 = ty(p["z1"]), ty(p["z0"])
        cor = cor_tampo if p["camada"] == "bancadas" else cor_ext
        fill = "rgba(56, 189, 248, 0.14)" if p["camada"] == "bancadas" else "rgba(148, 163, 184, 0.08)"
        sw = 1.6 if p["parte"] in ("tampo", "lateral", "base", "chapeu") else 1.2
        elems.append(f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{max(0.5, x1 - x0):.1f}" height="{max(0.5, y1 - y0):.1f}" fill="{fill}" stroke="{cor}" stroke-width="{sw:.1f}"/>')

    if eh_aberto or mostrar_interno_tracejado:
        dash_i = "" if eh_aberto else ' stroke-dasharray="4,3"'
        for p in pac["pecas"]:
            if p["camada"] != "moveis_internos":
                continue
            x0, x1 = tx(p["u0"]), tx(p["u1"])
            y0, y1 = ty(p["z1"]), ty(p["z0"])
            elems.append(f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{max(0.5, x1 - x0):.1f}" height="{max(0.5, y1 - y0):.1f}" fill="none" stroke="{cor_int}" stroke-width="1.1"{dash_i}/>')

    for lf in pac["linhas_frente"]:
        pts_str = " ".join(f"{tx(pt[0]):.1f},{ty(pt[2]):.1f}" for pt in lf["pts_loc"])
        dash = ' stroke-dasharray="4,3"' if lf.get("tracejado") else ""
        elems.append(f'<polyline points="{pts_str}" fill="none" stroke="{cor_simb}" stroke-width="1.0"{dash}/>')

    y_cw = oy_base + 16
    elems.append(f'<line x1="{tx(-hw):.1f}" y1="{y_cw:.1f}" x2="{tx(hw):.1f}" y2="{y_cw:.1f}" stroke="{cor_cota}" stroke-width="0.9"/>')
    elems.append(f'<text x="{tx(0):.1f}" y="{y_cw + 12:.1f}" text-anchor="middle" font-family="sans-serif" font-size="9.5" fill="{cor_ext}">{W:.2f} m</text>')

    x_ch = tx(hw) + 14
    elems.append(f'<line x1="{x_ch:.1f}" y1="{ty(0):.1f}" x2="{x_ch:.1f}" y2="{ty(H):.1f}" stroke="{cor_cota}" stroke-width="0.9"/>')
    elems.append(f'<text x="{x_ch + 6:.1f}" y="{ty(H * 0.5) + 3:.1f}" font-family="sans-serif" font-size="9.5" fill="{cor_ext}">{H:.2f}m</text>')
    if abs(m["z_base"]) > 0.01:
        elems.append(f'<text x="{x_ch + 4:.1f}" y="{ty(0) + 12:.1f}" font-family="sans-serif" font-size="8.2" fill="{cor_sub}">Z={m["z_base"]:+.2f}</text>')

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{largura_px}" height="{altura_px}" '
        f'viewBox="0 0 {largura_px} {altura_px}">' + "".join(elems) + "</svg>"
    )


def svg_movel_para_data_uri(svg: str) -> str:
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii")


# ==============================================================================
# ADAPTADOR 4: QUADRO DE MARCENARIA + PRANCHA DE DETALHAMENTO EM DXF 1:1
# ==============================================================================

def montar_dados_quadro_moveis(moveis: list[dict]) -> tuple[list[str], list[list[str]], int]:
    ativos = [normalizar_movel_dict(dict(m), idx=i) for i, m in enumerate(moveis or [], start=1) if m.get("ativo", True)]
    ativos.sort(key=lambda x: _chave_ordenacao_id(x.get("id", "")))
    colunas = ["CÓD.", "AMBIENTE", "MÓVEL", "LARG. (m)", "PROF. (m)", "ALT. (m)", "BASE Z (m)", "ESPECIFICAÇÃO"]
    linhas = [
        [
            m["id"],
            m["ambiente"] or "-",
            m["nome"],
            f"{m['largura']:.2f}",
            f"{m['profundidade']:.2f}",
            f"{m['altura']:.2f}",
            f"{m['z_base']:+.2f}",
            gerar_descricao_movel(m),
        ]
        for m in ativos
    ]
    return colunas, linhas, len(ativos)


def exportar_detalhes_moveis_dxf(
    moveis: list[dict],
    incluir_interno_tracejado: bool = True,
    colunas: int = 2,
    escala: float = 1.0,
) -> bytes:
    """
    Exporta arquivo DXF 1:1 com prancha de marcenaria para todos os móveis ativos:
    para cada móvel desenha Vista Frontal (c/ modulação interna tracejada opcional) + Corte Lateral cotados.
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
    max_w = max(m["largura"] + m["profundidade"] + 0.65 for m in ativos)
    max_h = max(m["altura"] for m in ativos)
    cel_w = (max_w + 1.40) * s
    cel_h = (max_h + 1.55) * s
    n_cols = max(1, min(colunas, len(ativos)))

    def _cota_h(xa, xb, yc, yref, txt):
        if abs(xb - xa) < 0.02:
            return
        ht = 0.07 * s
        msp.add_line((xa, yc), (xb, yc), dxfattribs={"layer": "ARQ_MOV_COTAS"})
        msp.add_line((xa, yref), (xa, yc - 0.03 * s), dxfattribs={"layer": "ARQ_MOV_COTAS"})
        msp.add_line((xb, yref), (xb, yc - 0.03 * s), dxfattribs={"layer": "ARQ_MOV_COTAS"})
        msp.add_text(txt, dxfattribs={"layer": "ARQ_MOV_COTAS", "height": ht}).set_placement((0.5 * (xa + xb) - len(txt) * ht * 0.28, yc + 0.03 * s))

    def _cota_v(ya, yb, xc, xref, txt):
        if abs(yb - ya) < 0.02:
            return
        ht = 0.07 * s
        msp.add_line((xc, ya), (xc, yb), dxfattribs={"layer": "ARQ_MOV_COTAS"})
        msp.add_line((xref, ya), (xc + 0.03 * s, ya), dxfattribs={"layer": "ARQ_MOV_COTAS"})
        msp.add_line((xref, yb), (xc + 0.03 * s, yb), dxfattribs={"layer": "ARQ_MOV_COTAS"})
        msp.add_text(txt, dxfattribs={"layer": "ARQ_MOV_COTAS", "height": ht, "rotation": 90}).set_placement((xc - 0.03 * s, 0.5 * (ya + yb) - len(txt) * ht * 0.28))

    for idx, m in enumerate(ativos):
        col, lin = idx % n_cols, idx // n_cols
        cx0, cy_top = col * cel_w, -lin * cel_h
        cy_bot = cy_top - cel_h
        msp.add_lwpolyline([(cx0, cy_top), (cx0 + cel_w, cy_top), (cx0 + cel_w, cy_bot), (cx0, cy_bot)], close=True, dxfattribs={"layer": "ARQ_MOV_QUADRO"})

        pac = gerar_pecas_locais_movel(m)
        W_s, P_s, H_s = m["largura"] * s, m["profundidade"] * s, m["altura"] * s
        hw, hd = m["largura"] / 2.0, m["profundidade"] / 2.0
        ox_fr = cx0 + 0.45 * s
        oy = cy_bot + 0.62 * s
        ox_lat = ox_fr + W_s + 0.65 * s
        eh_aberto = (m["tipo_frente"] == "Aberto (Sem Portas)") or m["portas_abertas"]

        for p in pac["pecas"]:
            eh_int = p["camada"] == "moveis_internos"
            if eh_int and (not eh_aberto) and (not incluir_interno_tracejado):
                continue
            ly = "ARQ_MOV_INTERNO" if eh_int else ("ARQ_MOV_TAMPO" if p["camada"] == "bancadas" else "ARQ_MOV_EXT")
            attr = {"layer": ly}
            if eh_int and not eh_aberto and lt_dash == "DASHED":
                attr["linetype"] = "DASHED"

            # Vista Frontal (u x z)
            fx0, fx1 = ox_fr + (p["u0"] + hw) * s, ox_fr + (p["u1"] + hw) * s
            fz0, fz1 = oy + p["z0"] * s, oy + p["z1"] * s
            msp.add_lwpolyline([(fx0, fz0), (fx1, fz0), (fx1, fz1), (fx0, fz1)], close=True, dxfattribs=attr)

            # Corte Lateral (d x z — frente à esquerda, fundo à direita)
            lx0, lx1 = ox_lat + (p["d0"] + hd) * s, ox_lat + (p["d1"] + hd) * s
            attr_lat = {"layer": "ARQ_MOV_EXT" if eh_int else ly}
            msp.add_lwpolyline([(lx0, fz0), (lx1, fz0), (lx1, fz1), (lx0, fz1)], close=True, dxfattribs=attr_lat)

        for lf in pac["linhas_frente"]:
            pts = [(ox_fr + (pt[0] + hw) * s, oy + pt[2] * s) for pt in lf["pts_loc"]]
            attr_s = {"layer": "ARQ_MOV_SIMBOLO"}
            if lf.get("tracejado") and lt_dash == "DASHED":
                attr_s["linetype"] = "DASHED"
            msp.add_lwpolyline(pts, dxfattribs=attr_s)

        _cota_h(ox_fr, ox_fr + W_s, oy - 0.24 * s, oy, f"{m['largura']:.2f}")
        _cota_h(ox_lat, ox_lat + P_s, oy - 0.24 * s, oy, f"{m['profundidade']:.2f}")
        _cota_v(oy, oy + H_s, ox_lat + P_s + 0.24 * s, ox_lat + P_s, f"{m['altura']:.2f}")

        msp.add_text(f"{m['id']} - {m['nome']} ({m['ambiente'] or 'Geral'})", dxfattribs={"layer": "ARQ_MOV_TEXTO", "height": 0.11 * s}).set_placement((cx0 + 0.15 * s, cy_top - 0.24 * s))
        msp.add_text(gerar_descricao_movel(m), dxfattribs={"layer": "ARQ_MOV_TEXTO", "height": 0.068 * s}).set_placement((cx0 + 0.15 * s, cy_top - 0.40 * s))

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")
# ==============================================================================
# CATÁLOGO PARAMÉTRICO DE MÓVEIS & MARCENARIA (BIM 3D + VISTAS 2D + DXF)
# ==============================================================================

OPCOES_CATEGORIA_MOVEL = [
    "Armário Baixo / Balcão",
    "Armário Aéreo",
    "Guarda-Roupa / Closet",
    "Torre Quente / Cristaleira",
    "Gabinete de Banheiro",
    "Bancada / Ilha / Mesa",
    "Rack / Home TV",
    "Estante / Nicho Aberto",
    "Cama / Cabeceira",
    "Sofá / Poltrona",
]

OPCOES_TIPO_FRENTE = [
    "Portas de Abrir",
    "Portas de Correr",
    "Gavetas",
    "Misto (Portas + Gavetas)",
    "Basculante",
    "Aberto (Sem Portas)",
]

OPCOES_MATERIAL_CAIXA = [
    "MDF Tapuã",
    "MDF Branco TX",
    "MDF Freijó",
    "MDF Grafite",
    "MDF Cinza",
    "Madeira Maciça",
    "Metalon Preto Fosco",
    "Alvenaria / Drywall",
]

OPCOES_MATERIAL_TAMPO = [
    "Sem Tampo",
    "Granito Preto São Gabriel",
    "Quartzo Branco",
    "Mármore Travertino",
    "Porcelanato",
    "MDF Tapuã",
    "Vidro Temperado",
]

OPCOES_ORIENTACAO_MOVEL = {
    0.0: "Sul (-Y) [0°]",
    90.0: "Leste (+X) [90°]",
    180.0: "Norte (+Y) [180°]",
    270.0: "Oeste (-X) [270°]",
}

PRESETS_CATEGORIA = {
    "Armário Baixo / Balcão": {
        "largura": 1.80, "profundidade": 0.60, "altura": 0.88, "z_base": 0.00,
        "tipo_frente": "Misto (Portas + Gavetas)", "material_caixa": "MDF Tapuã",
        "material_tampo": "Granito Preto São Gabriel", "esp_tampo": 0.04, "alt_rodape": 0.10,
        "qtd_modulos": 3, "qtd_prateleiras": 1, "qtd_gavetas": 3, "tem_cabideiro": False, "tem_maleiro": False,
    },
    "Armário Aéreo": {
        "largura": 1.80, "profundidade": 0.35, "altura": 0.70, "z_base": 1.50,
        "tipo_frente": "Portas de Abrir", "material_caixa": "MDF Branco TX",
        "material_tampo": "Sem Tampo", "esp_tampo": 0.00, "alt_rodape": 0.00,
        "qtd_modulos": 3, "qtd_prateleiras": 1, "qtd_gavetas": 0, "tem_cabideiro": False, "tem_maleiro": False,
    },
    "Guarda-Roupa / Closet": {
        "largura": 2.40, "profundidade": 0.60, "altura": 2.50, "z_base": 0.00,
        "tipo_frente": "Portas de Correr", "material_caixa": "MDF Tapuã",
        "material_tampo": "Sem Tampo", "esp_tampo": 0.00, "alt_rodape": 0.08,
        "qtd_modulos": 3, "qtd_prateleiras": 4, "qtd_gavetas": 4, "tem_cabideiro": True, "tem_maleiro": True,
    },
    "Torre Quente / Cristaleira": {
        "largura": 0.75, "profundidade": 0.60, "altura": 2.30, "z_base": 0.00,
        "tipo_frente": "Misto (Portas + Gavetas)", "material_caixa": "MDF Grafite",
        "material_tampo": "Sem Tampo", "esp_tampo": 0.00, "alt_rodape": 0.10,
        "qtd_modulos": 1, "qtd_prateleiras": 4, "qtd_gavetas": 2, "tem_cabideiro": False, "tem_maleiro": False,
    },
    "Gabinete de Banheiro": {
        "largura": 1.00, "profundidade": 0.48, "altura": 0.62, "z_base": 0.25,
        "tipo_frente": "Gavetas", "material_caixa": "MDF Tapuã",
        "material_tampo": "Quartzo Branco", "esp_tampo": 0.04, "alt_rodape": 0.00,
        "qtd_modulos": 2, "qtd_prateleiras": 1, "qtd_gavetas": 2, "tem_cabideiro": False, "tem_maleiro": False,
    },
    "Bancada / Ilha / Mesa": {
        "largura": 1.80, "profundidade": 0.85, "altura": 0.76, "z_base": 0.00,
        "tipo_frente": "Aberto (Sem Portas)", "material_caixa": "Metalon Preto Fosco",
        "material_tampo": "Granito Preto São Gabriel", "esp_tampo": 0.04, "alt_rodape": 0.00,
        "qtd_modulos": 1, "qtd_prateleiras": 0, "qtd_gavetas": 0, "tem_cabideiro": False, "tem_maleiro": False,
    },
    "Rack / Home TV": {
        "largura": 2.20, "profundidade": 0.45, "altura": 0.55, "z_base": 0.00,
        "tipo_frente": "Gavetas", "material_caixa": "MDF Tapuã",
        "material_tampo": "MDF Tapuã", "esp_tampo": 0.03, "alt_rodape": 0.06,
        "qtd_modulos": 3, "qtd_prateleiras": 1, "qtd_gavetas": 3, "tem_cabideiro": False, "tem_maleiro": False,
    },
    "Estante / Nicho Aberto": {
        "largura": 1.40, "profundidade": 0.35, "altura": 2.10, "z_base": 0.00,
        "tipo_frente": "Aberto (Sem Portas)", "material_caixa": "MDF Tapuã",
        "material_tampo": "Sem Tampo", "esp_tampo": 0.00, "alt_rodape": 0.06,
        "qtd_modulos": 2, "qtd_prateleiras": 5, "qtd_gavetas": 0, "tem_cabideiro": False, "tem_maleiro": False,
    },
    "Cama / Cabeceira": {
        "largura": 1.68, "profundidade": 2.08, "altura": 1.15, "z_base": 0.00,
        "tipo_frente": "Aberto (Sem Portas)", "material_caixa": "MDF Tapuã",
        "material_tampo": "Sem Tampo", "esp_tampo": 0.00, "alt_rodape": 0.00,
        "qtd_modulos": 1, "qtd_prateleiras": 0, "qtd_gavetas": 0, "tem_cabideiro": False, "tem_maleiro": False,
    },
    "Sofá / Poltrona": {
        "largura": 2.20, "profundidade": 0.95, "altura": 0.85, "z_base": 0.00,
        "tipo_frente": "Aberto (Sem Portas)", "material_caixa": "MDF Cinza",
        "material_tampo": "Sem Tampo", "esp_tampo": 0.00, "alt_rodape": 0.00,
        "qtd_modulos": 3, "qtd_prateleiras": 0, "qtd_gavetas": 0, "tem_cabideiro": False, "tem_maleiro": False,
    },
}


def _chave_ordenacao_id(codigo: str) -> tuple[str, int, str]:
    m = re.match(r"^([A-Za-z]+)(\d+)$", str(codigo or "").strip())
    if m:
        return (m.group(1).upper(), int(m.group(2)), str(codigo))
    return (str(codigo).upper(), 999999, str(codigo))


def criar_movel_padrao(
    categoria: str = "Armário Baixo / Balcão",
    idx: int = 1,
    cx: float = 2.0,
    cy: float = 2.0,
    ambiente: str = "",
    rotacao_graus: float = 0.0,
    z_piso_ambiente: float = 0.0,
) -> dict:
    """Cria um dicionário completo de móvel paramétrico com preset da categoria escolhida."""
    cat = categoria if categoria in PRESETS_CATEGORIA else OPCOES_CATEGORIA_MOVEL[0]
    p = PRESETS_CATEGORIA[cat]
    mov = {
        "id": f"M{idx:02d}",
        "ativo": True,
        "nome": f"{cat.split('/')[0].strip()} {idx:02d}",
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
        "material_tampo": p["material_tampo"],
        "esp_chapa": 0.018,
        "esp_tampo": float(p["esp_tampo"]),
        "alt_rodape": float(p["alt_rodape"]),
        "qtd_modulos": int(p["qtd_modulos"]),
        "qtd_prateleiras": int(p["qtd_prateleiras"]),
        "qtd_gavetas": int(p["qtd_gavetas"]),
        "tem_cabideiro": bool(p["tem_cabideiro"]),
        "tem_maleiro": bool(p["tem_maleiro"]),
        "obs_manual": "",
    }
    return normalizar_movel_dict(mov, idx=idx)


def normalizar_movel_dict(mov: dict, idx: int = 1) -> dict:
    """Garante contrato único e seguro para qualquer móvel (incluindo projetos antigos no Neon/JSON)."""
    cat = str(mov.get("categoria") or OPCOES_CATEGORIA_MOVEL[0])
    if cat not in OPCOES_CATEGORIA_MOVEL:
        cat = OPCOES_CATEGORIA_MOVEL[0]
    p = PRESETS_CATEGORIA[cat]

    mov["id"] = str(mov.get("id") or f"M{idx:02d}")
    mov["ativo"] = bool(mov.get("ativo", mov.get("ativa", True)))
    mov["nome"] = str(mov.get("nome") or f"{cat.split('/')[0].strip()} {idx:02d}")[:36]
    mov["categoria"] = cat
    mov["ambiente"] = str(mov.get("ambiente") or "").strip()
    mov["cx"] = round(float(mov.get("cx", 2.0)), 4)
    mov["cy"] = round(float(mov.get("cy", 2.0)), 4)
    mov["z_base"] = round(float(mov.get("z_base", p["z_base"])), 4)
    mov["rotacao_graus"] = round(float(mov.get("rotacao_graus", 0.0)) % 360.0, 1)
    mov["largura"] = round(max(0.25, min(12.0, float(mov.get("largura", p["largura"])))), 4)
    mov["profundidade"] = round(max(0.15, min(4.0, float(mov.get("profundidade", p["profundidade"])))), 4)
    mov["altura"] = round(max(0.20, min(4.5, float(mov.get("altura", p["altura"])))), 4)

    tf = str(mov.get("tipo_frente") or p["tipo_frente"])
    if tf not in OPCOES_TIPO_FRENTE:
        tf = p["tipo_frente"]
    mov["tipo_frente"] = tf
    mov["portas_abertas"] = bool(mov.get("portas_abertas", False))

    mov["material_caixa"] = str(mov.get("material_caixa") or p["material_caixa"])
    mt = str(mov.get("material_tampo") or p["material_tampo"])
    mov["material_tampo"] = mt

    mov["esp_chapa"] = round(max(0.012, min(0.060, float(mov.get("esp_chapa", 0.018)))), 4)
    esp_t = 0.0 if mt == "Sem Tampo" else float(mov.get("esp_tampo", p["esp_tampo"] or 0.03))
    mov["esp_tampo"] = round(max(0.0, min(0.15, esp_t)), 4)
    mov["alt_rodape"] = round(max(0.0, min(0.35, float(mov.get("alt_rodape", p["alt_rodape"])))), 4)
    mov["qtd_modulos"] = max(1, min(10, int(mov.get("qtd_modulos", p["qtd_modulos"]))))
    mov["qtd_prateleiras"] = max(0, min(12, int(mov.get("qtd_prateleiras", p["qtd_prateleiras"]))))
    mov["qtd_gavetas"] = max(0, min(12, int(mov.get("qtd_gavetas", p["qtd_gavetas"]))))
    mov["tem_cabideiro"] = bool(mov.get("tem_cabideiro", p["tem_cabideiro"]))
    mov["tem_maleiro"] = bool(mov.get("tem_maleiro", p["tem_maleiro"]))
    mov["obs_manual"] = str(mov.get("obs_manual") or "").strip()
    return mov


def gerar_descricao_movel(mov: dict) -> str:
    m = normalizar_movel_dict(dict(mov))
    partes = [f"{m['categoria']} ({m['tipo_frente']}) - {m['material_caixa']}"]
    if m["material_tampo"] != "Sem Tampo":
        partes.append(f"Tampo: {m['material_tampo']}")
    det = []
    if m["qtd_modulos"] > 1:
        det.append(f"{m['qtd_modulos']} mód.")
    if m["qtd_prateleiras"] > 0:
        det.append(f"{m['qtd_prateleiras']} prat.")
    if m["qtd_gavetas"] > 0:
        det.append(f"{m['qtd_gavetas']} gav.")
    if m["tem_cabideiro"]:
        det.append("cabideiro")
    if det:
        partes.append(", ".join(det))
    if m["obs_manual"]:
        partes.append(m["obs_manual"])
    return " | ".join(partes)


# ==============================================================================
# TRANSFORMAÇÃO LOCAL -> MUNDO (MÓVEL EM QUALQUER ORIENTAÇÃO)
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


def poligono_planta_movel(mov: dict) -> tuple[list[tuple[float, float]], tuple[tuple[float, float], tuple[float, float]]]:
    """Retorna (poligono_fechado_xy, (p_frente_inicio, p_frente_fim)) para exibição na planta 2D."""
    m = normalizar_movel_dict(dict(mov))
    hw, hd = m["largura"] / 2.0, m["profundidade"] / 2.0
    cantos_loc = [(-hw, -hd), (hw, -hd), (hw, hd), (-hw, hd), (-hw, -hd)]
    poly = [_local_para_mundo(m, u, d, 0.0)[:2] for u, d in cantos_loc]
    pf_mid = _local_para_mundo(m, 0.0, -hd, 0.0)[:2]
    pf_out = _local_para_mundo(m, 0.0, -hd - min(0.28, m["profundidade"] * 0.45), 0.0)[:2]
    return poly, (pf_mid, pf_out)


# ==============================================================================
# GERADOR PARAMÉTRICO DE PEÇAS LOCAIS (BOXES 3D + MÓDULOS EXTERNOS & INTERNOS)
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
    Constrói todas as peças paramétricas do móvel no sistema local (u, d, z):
    - caixas externas (`camada="moveis"` ou `"bancadas"`, `opaco=True`): laterais, tampo, base, rodapé, portas fechadas, frentes de gaveta.
    - modulação interna (`camada="moveis_internos"`, `opaco=False`): prateleiras, divisórias, gaveteiro interno, cabideiro, maleiro.
    - linhas_frente: simbologia frontal (linhas de abertura/giro das portas, setas de correr, puxadores) sobre d = -P/2.
    """
    m = normalizar_movel_dict(dict(mov))
    W, P, H = m["largura"], m["profundidade"], m["altura"]
    hw, hd = W / 2.0, P / 2.0
    t = m["esp_chapa"]
    esp_tampo = m["esp_tampo"] if m["material_tampo"] != "Sem Tampo" else 0.0
    rodape = min(H * 0.25, m["alt_rodape"])
    cat = m["categoria"]
    tf = m["tipo_frente"]
    aberto = (tf == "Aberto (Sem Portas)") or bool(m["portas_abertas"])
    n_mod = m["qtd_modulos"]
    n_prat = m["qtd_prateleiras"]
    n_gav = m["qtd_gavetas"]

    pecas: list[dict] = []
    linhas_frente: list[dict] = []

    def add_p(u0, u1, d0, d1, z0, z1, camada, opaco, parte, detalhe=""):
        b = _box_local(u0, u1, d0, d1, z0, z1, camada, opaco, parte, detalhe)
        if b:
            pecas.append(b)

    # Casos especiais: Bancada/Mesa aberta, Cama, Sofá
    if cat == "Bancada / Ilha / Mesa":
        z_tampo_bot = max(0.20, H - max(0.03, esp_tampo))
        add_p(-hw, hw, -hd, hd, z_tampo_bot, H, "bancadas", True, "tampo")
        add_p(-hw, -hw + max(0.04, t * 2), -hd + 0.03, hd - 0.03, 0.0, z_tampo_bot, "moveis", True, "lateral")
        add_p(hw - max(0.04, t * 2), hw, -hd + 0.03, hd - 0.03, 0.0, z_tampo_bot, "moveis", True, "lateral")
        if n_prat > 0:
            add_p(-hw + 0.04, hw - 0.04, -hd + 0.06, hd - 0.06, 0.22, 0.22 + t, "moveis_internos", False, "prateleira")
        return {"mov": m, "pecas": pecas, "linhas_frente": linhas_frente}

    if cat == "Cama / Cabeceira":
        h_box = min(0.32, H * 0.35)
        h_colchao = min(0.26, H * 0.28)
        esp_cab = 0.08
        add_p(-hw, hw, hd - esp_cab, hd, 0.0, H, "moveis", True, "cabeceira")
        add_p(-hw + 0.04, hw - 0.04, -hd, hd - esp_cab, 0.06, 0.06 + h_box, "moveis", True, "base")
        add_p(-hw + 0.05, hw - 0.05, -hd + 0.02, hd - esp_cab - 0.01, 0.06 + h_box, 0.06 + h_box + h_colchao, "moveis", True, "colchao")
        return {"mov": m, "pecas": pecas, "linhas_frente": linhas_frente}

    if cat == "Sofá / Poltrona":
        h_ass = min(0.44, H * 0.52)
        larg_br = min(0.18, W * 0.12)
        esp_enc = min(0.22, P * 0.26)
        add_p(-hw, -hw + larg_br, -hd, hd, 0.05, min(H * 0.78, h_ass + 0.24), "moveis", True, "braco")
        add_p(hw - larg_br, hw, -hd, hd, 0.05, min(H * 0.78, h_ass + 0.24), "moveis", True, "braco")
        add_p(-hw + larg_br, hw - larg_br, hd - esp_enc, hd, 0.05, H, "moveis", True, "encosto")
        add_p(-hw + larg_br, hw - larg_br, -hd, hd - esp_enc, 0.05, h_ass, "moveis", True, "assento")
        w_int = W - 2 * larg_br
        for k in range(1, max(1, n_mod)):
            uk = -hw + larg_br + w_int * (k / n_mod)
            linhas_frente.append({"pts_loc": [(uk, -hd, 0.08), (uk, -hd, h_ass)], "camada": "moveis", "tracejado": False})
        return {"mov": m, "pecas": pecas, "linhas_frente": linhas_frente}

    # ==========================================================================
    # MARCENARIA DE ARMÁRIOS / BALCÕES / GABINETES / CLOSETS / ESTANTES / RACKS
    # ==========================================================================
    z_top_caixa = max(rodape + 0.15, H - esp_tampo)
    d_frente_caixa = -hd + (t if not aberto else 0.0)
    d_fundo_int = hd - 0.010

    # 1. Tampo / Bancada superior
    if esp_tampo > 0.005:
        cam_t = "bancadas" if any(k in m["material_tampo"].lower() for k in ("granito", "quartzo", "mármore", "porcelanato")) else "moveis"
        add_p(-hw - 0.01, hw + 0.01, -hd - 0.015, hd, z_top_caixa, H, cam_t, True, "tampo")

    # 2. Rodapé recuado
    if rodape > 0.005:
        add_p(-hw + 0.01, hw - 0.01, -hd + 0.05, hd - 0.01, 0.0, rodape, "moveis", True, "rodape")

    # 3. Caixaria estrutural (laterais, base, chapéu e fundo)
    add_p(-hw, -hw + t, d_frente_caixa, hd, rodape, z_top_caixa, "moveis", True, "lateral")
    add_p(hw - t, hw, d_frente_caixa, hd, rodape, z_top_caixa, "moveis", True, "lateral")
    add_p(-hw + t, hw - t, d_frente_caixa, hd, rodape, rodape + t, "moveis", True, "base")
    add_p(-hw + t, hw - t, d_frente_caixa, hd, z_top_caixa - t, z_top_caixa, "moveis", True, "chapeu")
    add_p(-hw + t, hw - t, d_fundo_int, hd, rodape + t, z_top_caixa - t, "moveis", True, "fundo")

    # Vão útil interno
    u_i0, u_i1 = -hw + t, hw - t
    z_i0, z_i1 = rodape + t, z_top_caixa - t
    w_int = max(0.10, u_i1 - u_i0)
    h_int = max(0.10, z_i1 - z_i0)
    d_int0 = d_frente_caixa + 0.025
    d_int1 = d_fundo_int - 0.005

    # 4. MODULAÇÃO INTERNA (`camada="moveis_internos"`, `opaco=False`)
    w_mod = w_int / float(n_mod)
    for k in range(1, n_mod):
        uk = u_i0 + k * w_mod
        add_p(uk - t / 2.0, uk + t / 2.0, d_int0, d_int1, z_i0, z_i1, "moveis_internos", False, "divisoria")

    z_topo_util = z_i1
    if m["tem_maleiro"] and h_int >= 1.60:
        z_mal = z_i1 - min(0.45, h_int * 0.20)
        add_p(u_i0, u_i1, d_int0, d_int1, z_mal - t / 2.0, z_mal + t / 2.0, "moveis_internos", False, "maleiro")
        z_topo_util = z_mal - t / 2.0

    if n_gav > 0 and tf != "Gavetas":
        h_gav_tot = min((z_topo_util - z_i0) * 0.45, n_gav * 0.17)
        h_g = h_gav_tot / float(n_gav)
        u_ga = u_i0 + 0.015
        u_gb = (u_i0 + w_mod - 0.015) if (n_mod >= 2 and h_int >= 1.40) else (u_i1 - 0.015)
        for g in range(n_gav):
            zg0 = z_i0 + g * h_g + 0.012
            zg1 = z_i0 + (g + 1) * h_g - 0.008
            add_p(u_ga, u_gb, d_int0, d_int0 + 0.020, zg0, zg1, "moveis_internos", False, "gaveta_interna")
        add_p(u_ga - 0.01, u_gb + 0.01, d_int0, d_int1, z_i0 + h_gav_tot, z_i0 + h_gav_tot + t, "moveis_internos", False, "tampo_gaveteiro")
    elif n_gav > 0 and tf == "Gavetas":
        h_g = h_int / float(n_gav)
        for g in range(n_gav):
            zg0 = z_i0 + g * h_g + 0.015
            zg1 = z_i0 + (g + 1) * h_g - 0.015
            add_p(u_i0 + 0.02, u_i1 - 0.02, d_int0, d_int1 - 0.03, zg0, zg1, "moveis_internos", False, "caixa_gaveta")

    if m["tem_cabideiro"] and (z_topo_util - z_i0) >= 0.90:
        z_cab = z_topo_util - 0.09
        d_cab = 0.5 * (d_int0 + d_int1)
        u_ca = (u_i0 + w_mod + 0.01) if (n_mod >= 2 and n_gav > 0 and h_int >= 1.40) else (u_i0 + 0.01)
        add_p(u_ca, u_i1 - 0.01, d_cab - 0.012, d_cab + 0.012, z_cab - 0.012, z_cab + 0.012, "moveis_internos", False, "cabideiro")

    if n_prat > 0:
        z_p_ini = z_i0
        z_p_fim = z_topo_util
        u_pa, u_pb = u_i0, u_i1
        if m["tem_cabideiro"] and n_mod >= 2:
            u_pa, u_pb = u_i0, u_i0 + w_mod
            if n_gav > 0:
                z_p_ini = z_i0 + min((z_topo_util - z_i0) * 0.45, n_gav * 0.17) + t
        passo_p = (z_p_fim - z_p_ini) / float(n_prat + 1)
        for r in range(1, n_prat + 1):
            zp = z_p_ini + r * passo_p
            add_p(u_pa + 0.005, u_pb - 0.005, d_int0, d_int1, zp - t / 2.0, zp + t / 2.0, "moveis_internos", False, "prateleira")

    # 5. FRENTES OPACAS (Portas / Gavetas / Basculante) em d = [-hd, -hd + t]
    if not aberto:
        folga = 0.003
        d_f0, d_f1 = -hd, -hd + t
        z_f0, z_f1 = rodape + folga, z_top_caixa - folga
        h_fr = max(0.08, z_f1 - z_f0)

        if tf == "Gavetas":
            n_g_ext = max(1, n_gav)
            wf = W / float(n_mod)
            hg = h_fr / float(n_g_ext)
            for c_i in range(n_mod):
                ua = -hw + c_i * wf + folga
                ub = -hw + (c_i + 1) * wf - folga
                for g in range(n_g_ext):
                    ga = z_f0 + g * hg + folga
                    gb = z_f0 + (g + 1) * hg - folga
                    add_p(ua, ub, d_f0, d_f1, ga, gb, "moveis", True, "frente_gaveta")
                    um, zm = 0.5 * (ua + ub), gb - min(0.04, (gb - ga) * 0.28)
                    pw = min(0.14, (ub - ua) * 0.35)
                    linhas_frente.append({"pts_loc": [(um - pw / 2.0, d_f0, zm), (um + pw / 2.0, d_f0, zm)], "camada": "moveis", "tracejado": False})

        elif tf == "Basculante":
            wf = W / float(n_mod)
            for c_i in range(n_mod):
                ua = -hw + c_i * wf + folga
                ub = -hw + (c_i + 1) * wf - folga
                add_p(ua, ub, d_f0, d_f1, z_f0, z_f1, "moveis", True, "porta_basculante")
                um = 0.5 * (ua + ub)
                linhas_frente.append({"pts_loc": [(ua, d_f0, z_f0), (um, d_f0, z_f1), (ub, d_f0, z_f0)], "camada": "moveis", "tracejado": True})

        elif tf == "Portas de Correr":
            n_p = max(2, n_mod)
            wf = W / float(n_p)
            zm = 0.5 * (z_f0 + z_f1)
            for c_i in range(n_p):
                ua = -hw + c_i * wf + folga
                ub = -hw + (c_i + 1) * wf - folga
                add_p(ua, ub, d_f0, d_f1, z_f0, z_f1, "moveis", True, "porta_correr")
                um = 0.5 * (ua + ub)
                s_dir = 1.0 if c_i % 2 == 0 else -1.0
                cs = min(0.24, (ub - ua) * 0.38)
                x0s, x1s = um - s_dir * cs * 0.5, um + s_dir * cs * 0.5
                linhas_frente.append({"pts_loc": [(x0s, d_f0, zm), (x1s, d_f0, zm)], "camada": "moveis", "tracejado": False})
                linhas_frente.append({"pts_loc": [(x1s - s_dir * 0.04, d_f0, zm + 0.025), (x1s, d_f0, zm), (x1s - s_dir * 0.04, d_f0, zm - 0.025)], "camada": "moveis", "tracejado": False})

        elif tf == "Misto (Portas + Gavetas)" and n_mod >= 2 and n_gav > 0:
            wf = W / float(n_mod)
            ua_g = -hw + folga
            ub_g = -hw + wf - folga
            hg = h_fr / float(n_gav)
            for g in range(n_gav):
                ga = z_f0 + g * hg + folga
                gb = z_f0 + (g + 1) * hg - folga
                add_p(ua_g, ub_g, d_f0, d_f1, ga, gb, "moveis", True, "frente_gaveta")
                um, zm = 0.5 * (ua_g + ub_g), gb - min(0.04, (gb - ga) * 0.28)
                pw = min(0.14, (ub_g - ua_g) * 0.35)
                linhas_frente.append({"pts_loc": [(um - pw / 2.0, d_f0, zm), (um + pw / 2.0, d_f0, zm)], "camada": "moveis", "tracejado": False})
            zm_p = 0.5 * (z_f0 + z_f1)
            for c_i in range(1, n_mod):
                ua = -hw + c_i * wf + folga
                ub = -hw + (c_i + 1) * wf - folga
                add_p(ua, ub, d_f0, d_f1, z_f0, z_f1, "moveis", True, "porta_abrir")
                dobr_e = (c_i % 2 == 1)
                xd, xf = (ua, ub) if dobr_e else (ub, ua)
                linhas_frente.append({"pts_loc": [(xd, d_f0, z_f0), (xf, d_f0, zm_p), (xd, d_f0, z_f1)], "camada": "moveis", "tracejado": True})

        else:  # Portas de Abrir
            wf = W / float(n_mod)
            zm = 0.5 * (z_f0 + z_f1)
            for c_i in range(n_mod):
                ua = -hw + c_i * wf + folga
                ub = -hw + (c_i + 1) * wf - folga
                add_p(ua, ub, d_f0, d_f1, z_f0, z_f1, "moveis", True, "porta_abrir")
                dobr_e = (c_i % 2 == 0)
                xd, xf = (ua, ub) if dobr_e else (ub, ua)
                linhas_frente.append({"pts_loc": [(xd, d_f0, z_f0), (xf, d_f0, zm), (xd, d_f0, z_f1)], "camada": "moveis", "tracejado": True})
                xp = (ub - 0.04) if dobr_e else (ua + 0.04)
                linhas_frente.append({"pts_loc": [(xp, d_f0, zm - 0.07), (xp, d_f0, zm + 0.07)], "camada": "moveis", "tracejado": False})

    return {"mov": m, "pecas": pecas, "linhas_frente": linhas_frente}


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
    """
    Retorna prismas 3D separados por camada (`moveis`, `bancadas`, `moveis_internos`)
    e metadados clicáveis (`pontos_moveis`) para Plotly 3D, DXF 3D e IFC4.
    """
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
                    f"{m['categoria']} ({m['tipo_frente']})<br>"
                    f"Dim: {m['largura']:.2f} x {m['profundidade']:.2f} x {m['altura']:.2f} m | Base Z: {m['z_base']:+.2f}m<br>"
                    f"Caixa: {m['material_caixa']} | Tampo: {m['material_tampo']}<br>"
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
    """
    Projeta todos os móveis ativos para o motor de oclusão de `motor_vistas_cortes.py`.
    Retorna (itens_vista, segs_corte), separando frentes opacas (`moveis`/`bancadas`)
    da modulação interna (`moveis_internos`) para que o tracejado seletivo funcione automaticamente.
    """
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
# ADAPTADOR 3: PRÉVIA TÉCNICA EM SVG (ELEVAÇÃO FRONTAL + MODULAÇÃO INTERNA)
# ==============================================================================

def gerar_svg_movel(
    mov: dict,
    mostrar_interno_tracejado: bool = True,
    largura_px: int = 330,
    altura_px: int = 270,
    tema_escuro: bool = True,
) -> str:
    """Gera miniatura técnica SVG frontal do móvel com cotas e modulação interna tracejada."""
    m = normalizar_movel_dict(dict(mov))
    pac = gerar_pecas_locais_movel(m)
    W, H, P = m["largura"], m["altura"], m["profundidade"]
    hw = W / 2.0

    bg = "#0f172a" if tema_escuro else "#ffffff"
    borda = "#334155" if tema_escuro else "#cbd5e1"
    cor_ext = "#e2e8f0" if tema_escuro else "#0f172a"
    cor_tampo = "#38bdf8" if tema_escuro else "#0369a1"
    cor_int = "#fbbf24" if tema_escuro else "#d97706"
    cor_simb = "#4ade80" if tema_escuro else "#15803d"
    cor_cota = "#94a3b8" if tema_escuro else "#334155"
    cor_sub = "#94a3b8" if tema_escuro else "#475569"

    pad_top, pad_bot, pad_esq, pad_dir = 44, 42, 24, 56
    area_w, area_h = largura_px - pad_esq - pad_dir, altura_px - pad_top - pad_bot
    esc = min(area_w / max(W, 0.25), area_h / max(H, 0.25))
    ox = pad_esq + 0.5 * (area_w - W * esc)
    oy_base = pad_top + area_h

    tx = lambda u_loc: ox + (u_loc + hw) * esc
    ty = lambda z_loc: oy_base - z_loc * esc

    elems = [
        f'<rect x="1" y="1" width="{largura_px - 2}" height="{altura_px - 2}" rx="8" fill="{bg}" stroke="{borda}" stroke-width="1.2"/>',
        f'<text x="12" y="19" font-family="sans-serif" font-size="12" font-weight="bold" fill="{cor_ext}">{html.escape(m["id"])} — {html.escape(m["nome"])}</text>',
        f'<text x="12" y="33" font-family="sans-serif" font-size="9.2" fill="{cor_sub}">{html.escape(m["tipo_frente"])} • {html.escape(m["material_caixa"])} • P={P:.2f}m</text>',
    ]

    eh_aberto = (m["tipo_frente"] == "Aberto (Sem Portas)") or m["portas_abertas"]

    for p in pac["pecas"]:
        if p["camada"] == "moveis_internos":
            continue
        x0, x1 = tx(p["u0"]), tx(p["u1"])
        y0, y1 = ty(p["z1"]), ty(p["z0"])
        cor = cor_tampo if p["camada"] == "bancadas" else cor_ext
        fill = "rgba(56, 189, 248, 0.14)" if p["camada"] == "bancadas" else "rgba(148, 163, 184, 0.08)"
        sw = 1.6 if p["parte"] in ("tampo", "lateral", "base", "chapeu") else 1.2
        elems.append(f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{max(0.5, x1 - x0):.1f}" height="{max(0.5, y1 - y0):.1f}" fill="{fill}" stroke="{cor}" stroke-width="{sw:.1f}"/>')

    if eh_aberto or mostrar_interno_tracejado:
        dash_i = "" if eh_aberto else ' stroke-dasharray="4,3"'
        for p in pac["pecas"]:
            if p["camada"] != "moveis_internos":
                continue
            x0, x1 = tx(p["u0"]), tx(p["u1"])
            y0, y1 = ty(p["z1"]), ty(p["z0"])
            elems.append(f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{max(0.5, x1 - x0):.1f}" height="{max(0.5, y1 - y0):.1f}" fill="none" stroke="{cor_int}" stroke-width="1.1"{dash_i}/>')

    for lf in pac["linhas_frente"]:
        pts_str = " ".join(f"{tx(pt[0]):.1f},{ty(pt[2]):.1f}" for pt in lf["pts_loc"])
        dash = ' stroke-dasharray="4,3"' if lf.get("tracejado") else ""
        elems.append(f'<polyline points="{pts_str}" fill="none" stroke="{cor_simb}" stroke-width="1.0"{dash}/>')

    y_cw = oy_base + 16
    elems.append(f'<line x1="{tx(-hw):.1f}" y1="{y_cw:.1f}" x2="{tx(hw):.1f}" y2="{y_cw:.1f}" stroke="{cor_cota}" stroke-width="0.9"/>')
    elems.append(f'<text x="{tx(0):.1f}" y="{y_cw + 12:.1f}" text-anchor="middle" font-family="sans-serif" font-size="9.5" fill="{cor_ext}">{W:.2f} m</text>')

    x_ch = tx(hw) + 14
    elems.append(f'<line x1="{x_ch:.1f}" y1="{ty(0):.1f}" x2="{x_ch:.1f}" y2="{ty(H):.1f}" stroke="{cor_cota}" stroke-width="0.9"/>')
    elems.append(f'<text x="{x_ch + 6:.1f}" y="{ty(H * 0.5) + 3:.1f}" font-family="sans-serif" font-size="9.5" fill="{cor_ext}">{H:.2f}m</text>')
    if abs(m["z_base"]) > 0.01:
        elems.append(f'<text x="{x_ch + 4:.1f}" y="{ty(0) + 12:.1f}" font-family="sans-serif" font-size="8.2" fill="{cor_sub}">Z={m["z_base"]:+.2f}</text>')

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{largura_px}" height="{altura_px}" '
        f'viewBox="0 0 {largura_px} {altura_px}">' + "".join(elems) + "</svg>"
    )


def svg_movel_para_data_uri(svg: str) -> str:
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii")


# ==============================================================================
# ADAPTADOR 4: QUADRO DE MARCENARIA + PRANCHA DE DETALHAMENTO EM DXF 1:1
# ==============================================================================

def montar_dados_quadro_moveis(moveis: list[dict]) -> tuple[list[str], list[list[str]], int]:
    ativos = [normalizar_movel_dict(dict(m), idx=i) for i, m in enumerate(moveis or [], start=1) if m.get("ativo", True)]
    ativos.sort(key=lambda x: _chave_ordenacao_id(x.get("id", "")))
    colunas = ["CÓD.", "AMBIENTE", "MÓVEL", "LARG. (m)", "PROF. (m)", "ALT. (m)", "BASE Z (m)", "ESPECIFICAÇÃO"]
    linhas = [
        [
            m["id"],
            m["ambiente"] or "-",
            m["nome"],
            f"{m['largura']:.2f}",
            f"{m['profundidade']:.2f}",
            f"{m['altura']:.2f}",
            f"{m['z_base']:+.2f}",
            gerar_descricao_movel(m),
        ]
        for m in ativos
    ]
    return colunas, linhas, len(ativos)


def exportar_detalhes_moveis_dxf(
    moveis: list[dict],
    incluir_interno_tracejado: bool = True,
    colunas: int = 2,
    escala: float = 1.0,
) -> bytes:
    """
    Exporta arquivo DXF 1:1 com prancha de marcenaria para todos os móveis ativos:
    para cada móvel desenha Vista Frontal (c/ modulação interna tracejada opcional) + Corte Lateral cotados.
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
    max_w = max(m["largura"] + m["profundidade"] + 0.65 for m in ativos)
    max_h = max(m["altura"] for m in ativos)
    cel_w = (max_w + 1.40) * s
    cel_h = (max_h + 1.55) * s
    n_cols = max(1, min(colunas, len(ativos)))

    def _cota_h(xa, xb, yc, yref, txt):
        if abs(xb - xa) < 0.02:
            return
        ht = 0.07 * s
        msp.add_line((xa, yc), (xb, yc), dxfattribs={"layer": "ARQ_MOV_COTAS"})
        msp.add_line((xa, yref), (xa, yc - 0.03 * s), dxfattribs={"layer": "ARQ_MOV_COTAS"})
        msp.add_line((xb, yref), (xb, yc - 0.03 * s), dxfattribs={"layer": "ARQ_MOV_COTAS"})
        msp.add_text(txt, dxfattribs={"layer": "ARQ_MOV_COTAS", "height": ht}).set_placement((0.5 * (xa + xb) - len(txt) * ht * 0.28, yc + 0.03 * s))

    def _cota_v(ya, yb, xc, xref, txt):
        if abs(yb - ya) < 0.02:
            return
        ht = 0.07 * s
        msp.add_line((xc, ya), (xc, yb), dxfattribs={"layer": "ARQ_MOV_COTAS"})
        msp.add_line((xref, ya), (xc + 0.03 * s, ya), dxfattribs={"layer": "ARQ_MOV_COTAS"})
        msp.add_line((xref, yb), (xc + 0.03 * s, yb), dxfattribs={"layer": "ARQ_MOV_COTAS"})
        msp.add_text(txt, dxfattribs={"layer": "ARQ_MOV_COTAS", "height": ht, "rotation": 90}).set_placement((xc - 0.03 * s, 0.5 * (ya + yb) - len(txt) * ht * 0.28))

    for idx, m in enumerate(ativos):
        col, lin = idx % n_cols, idx // n_cols
        cx0, cy_top = col * cel_w, -lin * cel_h
        cy_bot = cy_top - cel_h
        msp.add_lwpolyline([(cx0, cy_top), (cx0 + cel_w, cy_top), (cx0 + cel_w, cy_bot), (cx0, cy_bot)], close=True, dxfattribs={"layer": "ARQ_MOV_QUADRO"})

        pac = gerar_pecas_locais_movel(m)
        W_s, P_s, H_s = m["largura"] * s, m["profundidade"] * s, m["altura"] * s
        hw, hd = m["largura"] / 2.0, m["profundidade"] / 2.0
        ox_fr = cx0 + 0.45 * s
        oy = cy_bot + 0.62 * s
        ox_lat = ox_fr + W_s + 0.65 * s
        eh_aberto = (m["tipo_frente"] == "Aberto (Sem Portas)") or m["portas_abertas"]

        for p in pac["pecas"]:
            eh_int = p["camada"] == "moveis_internos"
            if eh_int and (not eh_aberto) and (not incluir_interno_tracejado):
                continue
            ly = "ARQ_MOV_INTERNO" if eh_int else ("ARQ_MOV_TAMPO" if p["camada"] == "bancadas" else "ARQ_MOV_EXT")
            attr = {"layer": ly}
            if eh_int and not eh_aberto and lt_dash == "DASHED":
                attr["linetype"] = "DASHED"

            # Vista Frontal (u x z)
            fx0, fx1 = ox_fr + (p["u0"] + hw) * s, ox_fr + (p["u1"] + hw) * s
            fz0, fz1 = oy + p["z0"] * s, oy + p["z1"] * s
            msp.add_lwpolyline([(fx0, fz0), (fx1, fz0), (fx1, fz1), (fx0, fz1)], close=True, dxfattribs=attr)

            # Corte Lateral (d x z — frente à esquerda, fundo à direita)
            lx0, lx1 = ox_lat + (p["d0"] + hd) * s, ox_lat + (p["d1"] + hd) * s
            attr_lat = {"layer": "ARQ_MOV_EXT" if eh_int else ly}
            msp.add_lwpolyline([(lx0, fz0), (lx1, fz0), (lx1, fz1), (lx0, fz1)], close=True, dxfattribs=attr_lat)

        for lf in pac["linhas_frente"]:
            pts = [(ox_fr + (pt[0] + hw) * s, oy + pt[2] * s) for pt in lf["pts_loc"]]
            attr_s = {"layer": "ARQ_MOV_SIMBOLO"}
            if lf.get("tracejado") and lt_dash == "DASHED":
                attr_s["linetype"] = "DASHED"
            msp.add_lwpolyline(pts, dxfattribs=attr_s)

        _cota_h(ox_fr, ox_fr + W_s, oy - 0.24 * s, oy, f"{m['largura']:.2f}")
        _cota_h(ox_lat, ox_lat + P_s, oy - 0.24 * s, oy, f"{m['profundidade']:.2f}")
        _cota_v(oy, oy + H_s, ox_lat + P_s + 0.24 * s, ox_lat + P_s, f"{m['altura']:.2f}")

        msp.add_text(f"{m['id']} - {m['nome']} ({m['ambiente'] or 'Geral'})", dxfattribs={"layer": "ARQ_MOV_TEXTO", "height": 0.11 * s}).set_placement((cx0 + 0.15 * s, cy_top - 0.24 * s))
        msp.add_text(gerar_descricao_movel(m), dxfattribs={"layer": "ARQ_MOV_TEXTO", "height": 0.068 * s}).set_placement((cx0 + 0.15 * s, cy_top - 0.40 * s))

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")
