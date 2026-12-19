import io
import math
import ezdxf
import numpy as np
import plotly.graph_objects as go


LAYERS_PADRAO_SAIDA = {
    "paredes_corte": ("ARQ_PAREDE_CORTE", 7),
    "paredes_vista": ("ARQ_PAREDE_VISTA", 8),
    "esquadrias_corte": ("ARQ_ESQ_CORTE", 5),
    "esquadrias_vista": ("ARQ_ESQ_VISTA", 4),
    "gesso_corte": ("ARQ_GESSO_CORTE", 6),
    "pilares_corte": ("EST_PILAR_CORTE", 30),
    "vigas_corte": ("EST_VIGA_CORTE", 40),
    "lajes_corte": ("EST_LAJE_CORTE", 9),
    "telhado": ("ARQ_TELHADO", 14),
    "eletrica": ("ELE_CAIXAS_4X2_4X4", 1),
    "simbolos": ("ARQ_SIMBOLOS_VISTAS", 3),
    "textos": ("ARQ_TITULOS_COTAS", 2),
}

CORES_PLOTLY_CAMADA = {
    "paredes_corte": "#ffffff",
    "paredes_vista": "#90a4ae",
    "esquadrias_corte": "#29b6f6",
    "esquadrias_vista": "#4fc3f7",
    "gesso_corte": "#ce93d8",
    "pilares_corte": "#ffb74d",
    "vigas_corte": "#ff8a65",
    "lajes_corte": "#cfd8dc",
    "telhado": "#e57373",
    "eletrica": "#ff1744",
    "simbolos": "#00e676",
    "textos": "#ffee58",
}


def _retangulo_linhas(u0, z0, u1, z1, camada: str, fechado=True) -> list[dict]:
    pts = [(u0, z0), (u1, z0), (u1, z1), (u0, z1)]
    if fechado:
        pts.append((u0, z0))
    return [{"camada": camada, "pts": pts}]


def _desenhar_caixa_eletrica_2d(u_c: float, z_c: float, caixa: str, funcao: str, altura_label: float) -> tuple[list[dict], list[dict]]:
    """
    Desenha exatamente as placas 4x2 e 4x4 com módulos internos (tomadas/interruptores)
    para posicionamento preciso nas vistas internas.
    """
    segs = []
    larg = 0.12 if caixa == "4x4" else 0.075
    alt = 0.12
    u0, u1 = u_c - larg / 2.0, u_c + larg / 2.0
    z0, z1 = z_c - alt / 2.0, z_c + alt / 2.0

    # Espelho externo da caixa
    segs.extend(_retangulo_linhas(u0, z0, u1, z1, "eletrica"))

    # Módulos internos
    colunas = 2 if caixa == "4x4" else 1
    if "Tripla" in funcao or "3" in funcao:
        linhas_mod = 3
    elif "Dupl" in funcao or "+" in funcao or "2" in funcao:
        linhas_mod = 2
    else:
        linhas_mod = 1

    marg_u = 0.014
    marg_z = 0.016
    mw = (larg - 2 * marg_u - (colunas - 1) * 0.008) / colunas
    mh = (alt - 2 * marg_z - (linhas_mod - 1) * 0.008) / linhas_mod

    for c in range(colunas):
        for r in range(linhas_mod):
            mu0 = u0 + marg_u + c * (mw + 0.008)
            mz0 = z0 + marg_z + r * (mh + 0.008)
            segs.extend(_retangulo_linhas(mu0, mz0, mu0 + mw, mz0 + mh, "eletrica"))

    textos = [
        {
            "camada": "eletrica",
            "u": u_c,
            "z": z1 + 0.05,
            "texto": f"{caixa} h={altura_label:.2f}",
            "h": 0.055,
        }
    ]
    return segs, textos


def _desenhar_perfil_telhado_2d(u_ini: float, u_fim: float, z_base: float, z_cumeeira: float, tipo_telha: str, modo_corte: bool, tipo_geom: str) -> list[dict]:
    segs = []
    if z_cumeeira <= z_base + 0.02:
        return segs

    um = 0.5 * (u_ini + u_fim)
    # Contorno estrutural do telhado conforme geometria
    if "1 Água" in tipo_geom:
        perfil_topo = [(u_ini, z_base), (u_fim, z_cumeeira)]
    else:
        perfil_topo = [(u_ini, z_base), (um, z_cumeeira), (u_fim, z_base)]

    esp_telha = 0.08 if "Sanduíche" in tipo_telha else (0.06 if "Colonial" in tipo_telha else 0.04)

    # Linha inferior (forro/beiral) e superior
    segs.append({"camada": "telhado", "pts": [(u_ini, z_base), (u_fim, z_base)]})
    segs.append({"camada": "telhado", "pts": perfil_topo})
    segs.append({"camada": "telhado", "pts": [(p[0], p[1] + esp_telha) for p in perfil_topo]})

    # Detalhamento do perfil da telha ao longo das águas
    for i in range(len(perfil_topo) - 1):
        p0, p1 = perfil_topo[i], perfil_topo[i + 1]
        comp = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        if comp < 0.2:
            continue
        if "Colonial" in tipo_telha:
            # Ondulação cerâmica colonial
            n_ondas = max(6, int(comp / 0.22))
            ts = np.linspace(0, 1, n_ondas * 4)
            pts_onda = []
            for t in ts:
                u = p0[0] + (p1[0] - p0[0]) * t
                z = p0[1] + (p1[1] - p0[1]) * t + esp_telha + 0.022 * abs(math.sin(t * n_ondas * math.pi))
                pts_onda.append((u, z))
            segs.append({"camada": "telhado", "pts": pts_onda})
        elif "Trapezoidal" in tipo_telha:
            # Perfil trapezoidal metálico
            n_trap = max(5, int(comp / 0.30))
            pts_trap = []
            for k in range(n_trap):
                t0 = k / n_trap
                t1 = (k + 0.25) / n_trap
                t2 = (k + 0.65) / n_trap
                t3 = (k + 0.90) / n_trap
                for t, dz in [(t0, 0.0), (t1, 0.035), (t2, 0.035), (t3, 0.0)]:
                    pts_trap.append((p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t + esp_telha + dz))
            segs.append({"camada": "telhado", "pts": pts_trap})
        else:
            # Telha Sanduíche: dupla face metálica + núcleo isolante intermediário
            segs.append(
                {
                    "camada": "telhado",
                    "pts": [(p0[0], p0[1] + esp_telha * 0.5), (p1[0], p1[1] + esp_telha * 0.5)],
                }
            )
            if modo_corte:
                n_hach = max(6, int(comp / 0.35))
                for k in range(1, n_hach):
                    t = k / n_hach
                    u = p0[0] + (p1[0] - p0[0]) * t
                    z = p0[1] + (p1[1] - p0[1]) * t
                    segs.append({"camada": "telhado", "pts": [(u, z), (u + 0.05, z + esp_telha)]})

    return segs


def gerar_vista_ou_corte(
    dados: dict,
    cfg_global: dict,
    telhado_info: dict,
    plano: dict,
) -> dict:
    """
    Projeta a maquete em 2D a partir de uma linha de corte/vista (x1,y1)->(x2,y2) e vetor de visão (nx,ny).
    Retorna segmentos 2D (u, z) separados por camada de saída e textos técnicos.
    """
    x1, y1, x2, y2 = plano["x1"], plano["y1"], plano["x2"], plano["y2"]
    dx, dy = x2 - x1, y2 - y1
    L_plano = math.hypot(dx, dy)
    if L_plano < 1e-4:
        return {"nome": plano.get("nome", "Vista"), "segmentos": [], "textos": [], "u_max": 1.0}

    # Vetor unitário tangente ao plano e normal de visão
    tx, ty = dx / L_plano, dy / L_plano
    nx, ny = plano["nx"], plano["ny"]
    # Garante orientação esquerda->direita coerente com o observador olhando na direção (nx, ny)
    # Produto vetorial t x n deve apontar para -Z para que t seja "direita" do observador
    if (tx * ny - ty * nx) > 0:
        x1, y1, x2, y2 = x2, y2, x1, y1
        tx, ty = -tx, -ty

    profundidade = float(plano.get("profundidade", 6.0))
    eh_vista_interna = plano.get("tipo") == "vista_ambiente"
    amb_alvo = plano.get("ambiente_alvo")

    def proj(px, py):
        rx, ry = px - x1, py - y1
        u = rx * tx + ry * ty
        v = rx * nx + ry * ny
        return u, v

    z_piso_base = float(cfg_global.get("nivel_piso_base", 0.0))
    esp_piso = float(cfg_global.get("espessura_laje_piso", 0.12))
    z_laje_sup = float(cfg_global.get("nivel_laje_sup", 2.90))
    esp_laje_sup = float(cfg_global.get("espessura_laje_sup", 0.12))

    amb_por_nome = {a["nome"]: a for a in dados.get("ambientes", [])}
    esq_por_parede = {}
    for e in dados.get("esquadrias", []):
        esq_por_parede.setdefault(e["wall_id"], []).append(e)

    segmentos = []
    textos = []

    # 1. Lajes em corte (inferior e superior)
    segmentos.extend(_retangulo_linhas(0.0, z_piso_base - esp_piso, L_plano, z_piso_base, "lajes_corte"))
    segmentos.extend(_retangulo_linhas(0.0, z_laje_sup, L_plano, z_laje_sup + esp_laje_sup, "lajes_corte"))

    # 2. Forro de gesso (1,5 cm) por ambiente interceptado ou selecionado
    for amb in dados.get("ambientes", []):
        if eh_vista_interna and amb_alvo and amb["nome"] != amb_alvo:
            continue
        bx0, by0, bx1, by1 = amb["bounds"]
        cantos = [(bx0, by0), (bx1, by0), (bx1, by1), (bx0, by1)]
        uvs = [proj(px, py) for px, py in cantos]
        us = [p[0] for p in uvs]
        vs = [p[1] for p in uvs]
        if max(vs) < -0.1 or min(vs) > profundidade:
            continue
        ua, ub = max(0.0, min(us)), min(L_plano, max(us))
        if ub - ua < 0.1:
            continue
        z_p = float(amb["nivel_piso"])
        z_g0 = z_p + float(amb["altura_gesso"])
        esp_g = float(amb["espessura_gesso"])
        # Piso acabado específico do ambiente se diferente do base
        if abs(z_p - z_piso_base) > 0.002:
            segmentos.append({"camada": "lajes_corte", "pts": [(ua, z_p), (ub, z_p)]})
        # Gesso em corte (espessura 1,5 cm)
        segmentos.extend(_retangulo_linhas(ua, z_g0, ub, z_g0 + esp_g, "gesso_corte"))
        textos.append(
            {
                "camada": "textos",
                "u": 0.5 * (ua + ub),
                "z": z_g0 - 0.14,
                "texto": f"{amb['nome']} (PD={amb['altura_gesso']:.2f}m)",
                "h": 0.09,
            }
        )

    # 3. Paredes (em corte quando cruzam v=0; em vista quando 0 < v <= profundidade)
    for w in dados.get("paredes", []):
        u1, v1 = proj(w["x1"], w["y1"])
        u2, v2 = proj(w["x2"], w["y2"])
        if max(u1, u2) < -0.25 or min(u1, u2) > L_plano + 0.25:
            continue

        # Verifica se a parede cruza o plano de corte (v1 e v2 com sinais opostos ou muito próximos de 0)
        cruza = (v1 <= 0.08 and v2 >= -0.08) or (v2 <= 0.08 and v1 >= -0.08)
        em_vista = max(v1, v2) > 0.05 and min(v1, v2) <= profundidade

        if cruza and abs(v2 - v1) > 0.15:
            # Interseção exata com v = 0 -> Parede em CORTE
            t_int = (0.0 - v1) / (v2 - v1)
            if -0.05 <= t_int <= 1.05:
                u_corte = u1 + t_int * (u2 - u1)
                if -0.1 <= u_corte <= L_plano + 0.1:
                    hesp = w["espessura"] / 2.0
                    segmentos.extend(
                        _retangulo_linhas(u_corte - hesp, z_piso_base, u_corte + hesp, z_laje_sup, "paredes_corte")
                    )
                    # Verifica esquadria cortada nesse ponto
                    dist_na_parede = t_int * w["comprimento"]
                    for ab in esq_por_parede.get(w["id"], []):
                        if ab["u0"] <= dist_na_parede <= ab["u1"]:
                            amb = amb_por_nome.get(ab.get("ambiente", ""), {})
                            z_ref = float(amb.get("nivel_piso", z_piso_base))
                            z_a = z_ref + (ab["peitoril"] if ab["tipo"] == "janela" else 0.0)
                            z_b = z_a + ab["altura"]
                            segmentos.extend(
                                _retangulo_linhas(u_corte - hesp, z_a, u_corte + hesp, z_b, "esquadrias_corte")
                            )
                            segmentos.append(
                                {"camada": "esquadrias_corte", "pts": [(u_corte, z_a), (u_corte, z_b)]}
                            )

        if em_vista and abs(u2 - u1) > 0.10:
            # Parede frontal / paralela em VISTA
            ua, ub = max(0.0, min(u1, u2)), min(L_plano, max(u1, u2))
            if ub > ua + 0.05:
                segmentos.extend(_retangulo_linhas(ua, z_piso_base, ub, z_laje_sup, "paredes_vista"))

                # Esquadrias em vista nessa parede
                for ab in esq_por_parede.get(w["id"], []):
                    f0 = ab["u0"] / w["comprimento"]
                    f1 = ab["u1"] / w["comprimento"]
                    eu0 = u1 + f0 * (u2 - u1)
                    eu1 = u1 + f1 * (u2 - u1)
                    e_min, e_max = min(eu0, eu1), max(eu0, eu1)
                    if e_max < 0.0 or e_min > L_plano:
                        continue
                    amb = amb_por_nome.get(ab.get("ambiente", ""), {})
                    z_ref = float(amb.get("nivel_piso", z_piso_base))
                    if ab["tipo"] == "porta":
                        h_sol = float(ab.get("soleira", 0.02))
                        z0_e = z_ref + h_sol
                        z1_e = z0_e + ab["altura"]
                        # Soleira
                        if h_sol > 0.002:
                            segmentos.extend(_retangulo_linhas(e_min, z_ref, e_max, z0_e, "esquadrias_vista"))
                        # Folha da porta + batente + linhas de abertura tracejadas em V
                        segmentos.extend(_retangulo_linhas(e_min, z0_e, e_max, z1_e, "esquadrias_vista"))
                        segmentos.extend(
                            _retangulo_linhas(e_min + 0.04, z0_e + 0.03, e_max - 0.04, z1_e - 0.04, "esquadrias_vista")
                        )
                        segmentos.append(
                            {
                                "camada": "esquadrias_vista",
                                "pts": [(e_min + 0.04, z0_e + 0.03), (e_max - 0.04, 0.5 * (z0_e + z1_e)), (e_min + 0.04, z1_e - 0.04)],
                            }
                        )
                    else:
                        z0_e = z_ref + ab["peitoril"]
                        z1_e = z0_e + ab["altura"]
                        segmentos.extend(_retangulo_linhas(e_min, z0_e, e_max, z1_e, "esquadrias_vista"))
                        segmentos.extend(
                            _retangulo_linhas(e_min + 0.04, z0_e + 0.04, e_max - 0.04, z1_e - 0.04, "esquadrias_vista")
                        )
                        # Divisão central de 2 folhas
                        em = 0.5 * (e_min + e_max)
                        segmentos.append({"camada": "esquadrias_vista", "pts": [(em, z0_e + 0.04), (em, z1_e - 0.04)]})

    # 4. Pilares (em corte ou em vista)
    for pil in dados.get("pilares", []):
        up, vp = proj(pil["cx"], pil["cy"])
        if -0.2 <= up <= L_plano + 0.2 and -0.25 <= vp <= profundidade:
            camada_p = "pilares_corte" if abs(vp) <= max(pil["bx"], pil["by"]) * 0.7 else "paredes_vista"
            larg_p = pil["bx"] if abs(tx) >= abs(ty) else pil["by"]
            segmentos.extend(_retangulo_linhas(up - larg_p / 2.0, z_piso_base, up + larg_p / 2.0, z_laje_sup, camada_p))

    # 5. Vigas (em corte ou projeção)
    for vg in dados.get("vigas", []):
        u1, v1 = proj(vg["x1"], vg["y1"])
        u2, v2 = proj(vg["x2"], vg["y2"])
        z0_v = z_piso_base + float(vg["altura_fundo_piso"])
        z1_v = z0_v + float(vg["altura"])

        cruza = (v1 <= 0.08 and v2 >= -0.08) or (v2 <= 0.08 and v1 >= -0.08)
        if cruza and abs(v2 - v1) > 0.15:
            t_int = (0.0 - v1) / (v2 - v1)
            if -0.05 <= t_int <= 1.05:
                uc = u1 + t_int * (u2 - u1)
                if 0.0 <= uc <= L_plano:
                    segmentos.extend(
                        _retangulo_linhas(uc - vg["largura"] / 2.0, z0_v, uc + vg["largura"] / 2.0, z1_v, "vigas_corte")
                    )
        elif max(v1, v2) > 0.0 and min(v1, v2) <= profundidade and abs(u2 - u1) > 0.15:
            ua, ub = max(0.0, min(u1, u2)), min(L_plano, max(u1, u2))
            if ub > ua + 0.05:
                segmentos.extend(_retangulo_linhas(ua, z0_v, ub, z1_v, "vigas_corte"))

    # 6. Pontos Elétricos (Caixas 4x2 e 4x4) na parede em vista
    for el in dados.get("eletrica", []):
        if eh_vista_interna and amb_alvo and el.get("ambiente") and el["ambiente"] != amb_alvo:
            continue
        ue, ve = proj(el["x"], el["y"])
        if 0.0 <= ue <= L_plano and 0.0 <= ve <= profundidade:
            amb = amb_por_nome.get(el.get("ambiente", ""), {})
            z_ref = float(amb.get("nivel_piso", z_piso_base))
            zc = z_ref + float(el.get("altura_m", 0.30))
            segs_el, txts_el = _desenhar_caixa_eletrica_2d(
                ue, zc, el.get("caixa", "4x2"), el.get("funcao", "Tomada Simples"), float(el.get("altura_m", 0.30))
            )
            segmentos.extend(segs_el)
            textos.extend(txts_el)

    # 7. Telhado (em cortes gerais e fachadas)
    if not eh_vista_interna and telhado_info.get("faces"):
        beiral = float(cfg_global.get("telhado", {}).get("beiral", 0.60))
        segs_tel = _desenhar_perfil_telhado_2d(
            -beiral,
            L_plano + beiral,
            telhado_info["z_base"],
            telhado_info["z_cumeeira"],
            telhado_info["tipo_telha"],
            modo_corte=(plano.get("tipo") == "corte"),
            tipo_geom=telhado_info.get("tipo_geometria", "2 Águas (Cumeeira X)"),
        )
        segmentos.extend(segs_tel)

    # 8. Cotas de nível principais à esquerda
    for z_val, rot in [(z_piso_base, f"N.P. {z_piso_base:+.2f}"), (z_laje_sup, f"LAJE {z_laje_sup:+.2f}")]:
        segmentos.append({"camada": "simbolos", "pts": [(-0.45, z_val), (-0.05, z_val)]})
        textos.append({"camada": "textos", "u": -0.50, "z": z_val + 0.04, "texto": rot, "h": 0.08})

    return {
        "nome": plano.get("nome", "VISTA 1"),
        "tipo": plano.get("tipo", "corte"),
        "u_max": L_plano,
        "z_max": max(z_laje_sup + esp_laje_sup, telhado_info.get("z_cumeeira", z_laje_sup) + 0.3),
        "segmentos": segmentos,
        "textos": textos,
    }


def gerar_planos_ambientes_lote(dados: dict, prefixo: str = "VISTA", num_inicial: int = 1, sequencial_global: bool = False) -> list[dict]:
    """
    Gera automaticamente as 4 vistas internas (VISTA 1=Direita, VISTA 2=Baixo, VISTA 3=Esquerda, VISTA 4=Cima)
    de cada ambiente reconhecido, seguindo o padrão executivo do símbolo de 4 setas.
    """
    planos = []
    contador = num_inicial

    for amb in dados.get("ambientes", []):
        minx, miny, maxx, maxy = amb["bounds"]
        cx, cy = amb["cx"], amb["cy"]
        larg = maxx - minx
        alt = maxy - miny
        if not sequencial_global:
            contador = num_inicial

        definicoes = [
            # (Ordem, x1, y1, x2, y2, nx, ny, prof, direcao)
            ("Leste/Dir", cx, miny, cx, maxy, 1.0, 0.0, (maxx - cx) + 0.30, "E"),   # VISTA 1 -> Direita
            ("Sul/Inf", minx, cy, maxx, cy, 0.0, -1.0, (cy - miny) + 0.30, "S"),    # VISTA 2 -> Baixo
            ("Oeste/Esq", cx, maxy, cx, miny, -1.0, 0.0, (cx - minx) + 0.30, "W"),  # VISTA 3 -> Esquerda
            ("Norte/Sup", maxx, cy, minx, cy, 0.0, 1.0, (maxy - cy) + 0.30, "N"),   # VISTA 4 -> Cima
        ]

        for rot_dir, x1, y1, x2, y2, nx, ny, prof, cod_dir in definicoes:
            planos.append(
                {
                    "nome": f"{prefixo} {contador} - {amb['nome']}",
                    "rotulo_curto": f"{prefixo} {contador}",
                    "numero": contador,
                    "direcao": cod_dir,
                    "tipo": "vista_ambiente",
                    "ambiente_alvo": amb["nome"],
                    "x1": x1,
                    "y1": y1,
                    "x2": x2,
                    "y2": y2,
                    "nx": nx,
                    "ny": ny,
                    "profundidade": prof,
                    "dim_amb": (larg, alt),
                }
            )
            contador += 1

    return planos


def gerar_planos_fachadas(dados: dict) -> list[dict]:
    minx, miny, maxx, maxy = dados.get("bounds_gerais", [0, 0, 8, 6])
    marg = 0.8
    prof = max(maxx - minx, maxy - miny) + 2.0
    return [
        {"nome": "FACHADA SUL (FRONTAL)", "tipo": "fachada", "x1": minx - marg, "y1": miny - marg, "x2": maxx + marg, "y2": miny - marg, "nx": 0.0, "ny": 1.0, "profundidade": prof},
        {"nome": "FACHADA NORTE (FUNDOS)", "tipo": "fachada", "x1": maxx + marg, "y1": maxy + marg, "x2": minx - marg, "y2": maxy + marg, "nx": 0.0, "ny": -1.0, "profundidade": prof},
        {"nome": "FACHADA LESTE (DIREITA)", "tipo": "fachada", "x1": maxx + marg, "y1": miny - marg, "x2": maxx + marg, "y2": maxy + marg, "nx": -1.0, "ny": 0.0, "profundidade": prof},
        {"nome": "FACHADA OESTE (ESQUERDA)", "tipo": "fachada", "x1": minx - marg, "y1": maxy + marg, "x2": minx - marg, "y2": miny - marg, "nx": 1.0, "ny": 0.0, "profundidade": prof},
    ]


def criar_figura_planta_2d_plotly(dados: dict, plano_ativo: dict | None = None, prefixo_vista: str = "VISTA", num_inicial: int = 1, sequencial_global: bool = False) -> go.Figure:
    """Planta baixa interativa 2D com ambientes, elétrica, símbolo executivo de 4 vistas e linha de corte ativa."""
    fig = go.Figure()

    # Paredes
    wx, wy = [], []
    for w in dados.get("paredes", []):
        wx.extend([w["x1"], w["x2"], None])
        wy.extend([w["y1"], w["y2"], None])
    fig.add_trace(go.Scatter(x=wx, y=wy, mode="lines", line=dict(color="#ffffff", width=4), name="Paredes"))

    # Esquadrias
    for tipo, cor, nome in [("porta", "#ff9800", "Portas"), ("janela", "#29b6f6", "Janelas")]:
        ex, ey = [], []
        for e in dados.get("esquadrias", []):
            if e["tipo"] == tipo:
                ex.append(e["cx"])
                ey.append(e["cy"])
        if ex:
            fig.add_trace(go.Scatter(x=ex, y=ey, mode="markers", marker=dict(size=9, color=cor, symbol="square"), name=nome))

    # Pilares
    px_l, py_l = [p["cx"] for p in dados.get("pilares", [])], [p["cy"] for p in dados.get("pilares", [])]
    if px_l:
        fig.add_trace(go.Scatter(x=px_l, y=py_l, mode="markers", marker=dict(size=10, color="#ffb74d", symbol="square-open", line=dict(width=2)), name="Pilares"))

    # Elétrica
    el_x = [e["x"] for e in dados.get("eletrica", [])]
    el_y = [e["y"] for e in dados.get("eletrica", [])]
    el_txt = [f"{e['id']} ({e['caixa']} {e['funcao']} h={e['altura_m']:.2f}m)" for e in dados.get("eletrica", [])]
    if el_x:
        fig.add_trace(go.Scatter(x=el_x, y=el_y, mode="markers", marker=dict(size=8, color="#ff1744"), text=el_txt, hoverinfo="text", name="Elétrica (4x2/4x4)"))

    # Símbolo executivo de 4 Vistas (triângulos verdes) no centro de cada ambiente
    sx, sy = [], []
    tx, ty, t_labels = [], [], []
    cnt = num_inicial
    for amb in dados.get("ambientes", []):
        cx, cy = amb["cx"], amb["cy"]
        r = 0.28
        if not sequencial_global:
            cnt = num_inicial

        # Triângulo Direita (VISTA 1)
        sx.extend([cx + r, cx + r + 0.16, cx + r, cx + r, None])
        sy.extend([cy - 0.10, cy, cy + 0.10, cy - 0.10, None])
        # Triângulo Baixo (VISTA 2)
        sx.extend([cx - 0.10, cx, cx + 0.10, cx - 0.10, None])
        sy.extend([cy - r, cy - r - 0.16, cy - r, cy - r, None])
        # Triângulo Esquerda (VISTA 3)
        sx.extend([cx - r, cx - r - 0.16, cx - r, cx - r, None])
        sy.extend([cy - 0.10, cy, cy + 0.10, cy - 0.10, None])
        # Triângulo Cima (VISTA 4)
        sx.extend([cx - 0.10, cx, cx + 0.10, cx - 0.10, None])
        sy.extend([cy + r, cy + r + 0.16, cy + r, cy + r, None])

        tx.append(cx)
        ty.append(cy)
        t_labels.append(f"<b>{amb['nome']}</b><br>{amb['area']:.2f}m² | {prefixo_vista} {cnt}..{cnt+3}")
        cnt += 4

    fig.add_trace(go.Scatter(x=sx, y=sy, mode="lines", line=dict(color="#00e676", width=1.6), name="Símbolo de Vistas"))
    fig.add_trace(go.Scatter(x=tx, y=ty, mode="text", text=t_labels, textfont=dict(color="#90caf9", size=10), showlegend=False))

    # Linha de Corte / Vista ativa
    if plano_ativo:
        x1, y1, x2, y2 = plano_ativo["x1"], plano_ativo["y1"], plano_ativo["x2"], plano_ativo["y2"]
        xm, ym = 0.5 * (x1 + x2), 0.5 * (y1 + y2)
        nx, ny = plano_ativo["nx"], plano_ativo["ny"]
        fig.add_trace(
            go.Scatter(
                x=[x1, x2],
                y=[y1, y2],
                mode="lines+markers",
                line=dict(color="#00e676", width=3.5, dash="dashdot"),
                marker=dict(size=9, color="#00e676"),
                name=f"Corte/Vista: {plano_ativo['nome']}",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=[xm, xm + nx * 0.9],
                y=[ym, ym + ny * 0.9],
                mode="lines+markers",
                line=dict(color="#ffea00", width=3),
                marker=dict(size=[4, 11], symbol=["circle", "triangle-up"], color="#ffea00"),
                name="Sentido da Visão",
            )
        )

    fig.update_layout(
        plot_bgcolor="#2e3b46",
        paper_bgcolor="#1e272e",
        font=dict(color="#eceff1"),
        xaxis=dict(scaleanchor="y", scaleratio=1, gridcolor="#3e4e5c", title="X (m)"),
        yaxis=dict(gridcolor="#3e4e5c", title="Y (m)"),
        margin=dict(l=10, r=10, t=30, b=10),
        height=520,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, x=0),
    )
    return fig


def criar_figura_vista_2d_plotly(vista: dict, fundo_escuro: bool = True) -> go.Figure:
    fig = go.Figure()
    por_camada = {}
    for seg in vista.get("segmentos", []):
        cam = seg["camada"]
        por_camada.setdefault(cam, ([], []))
        xs, ys = por_camada[cam]
        for u, z in seg["pts"]:
            xs.append(u)
            ys.append(z)
        xs.append(None)
        ys.append(None)

    for cam, (xs, ys) in por_camada.items():
        cor = CORES_PLOTLY_CAMADA.get(cam, "#ffffff")
        if not fundo_escuro and cor == "#ffffff":
            cor = "#111111"
        esp = 2.6 if "corte" in cam else 1.5
        fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", line=dict(color=cor, width=esp), name=cam.upper()))

    # Textos
    tx, tz, tt = [], [], []
    for t in vista.get("textos", []):
        tx.append(t["u"])
        tz.append(t["z"])
        tt.append(t["texto"])
    if tx:
        fig.add_trace(
            go.Scatter(
                x=tx,
                y=tz,
                mode="text",
                text=tt,
                textfont=dict(size=10, color="#ffee58" if fundo_escuro else "#222222"),
                showlegend=False,
            )
        )

    fig.update_layout(
        title=dict(text=f"<b>{vista['nome']}</b>", x=0.5),
        plot_bgcolor="#2b3742" if fundo_escuro else "#ffffff",
        paper_bgcolor="#1e272e" if fundo_escuro else "#f5f5f5",
        font=dict(color="#eceff1" if fundo_escuro else "#111111"),
        xaxis=dict(scaleanchor="y", scaleratio=1, gridcolor="#3e4e5c" if fundo_escuro else "#e0e0e0", title="Extensão (m)"),
        yaxis=dict(gridcolor="#3e4e5c" if fundo_escuro else "#e0e0e0", title="Cota Z (m)"),
        margin=dict(l=15, r=15, t=45, b=15),
        height=470,
    )
    return fig


def _desenhar_simbolo_4_vistas_dxf(msp, cx: float, cy: float, layer: str, prefixo: str, n_ini: int, escala: float = 1.0):
    """
    Desenha no DXF o símbolo executivo de 4 setas triangulares (VISTA 1=Dir, VISTA 2=Inf, VISTA 3=Esq, VISTA 4=Sup).
    """
    r = 0.25 * escala
    h_tri = 0.18 * escala
    b_tri = 0.11 * escala
    h_txt = 0.085 * escala

    # VISTA 1 (Direita)
    msp.add_lwpolyline([(cx + r, cy - b_tri), (cx + r + h_tri, cy), (cx + r, cy + b_tri)], close=True, dxfattribs={"layer": layer})
    msp.add_text(f"{prefixo} {n_ini}", dxfattribs={"layer": layer, "height": h_txt, "rotation": 90}).set_placement((cx + r - 0.06 * escala, cy - 0.14 * escala))

    # VISTA 2 (Baixo)
    msp.add_lwpolyline([(cx - b_tri, cy - r), (cx, cy - r - h_tri), (cx + b_tri, cy - r)], close=True, dxfattribs={"layer": layer})
    msp.add_text(f"{prefixo} {n_ini + 1}", dxfattribs={"layer": layer, "height": h_txt}).set_placement((cx - 0.16 * escala, cy - r + 0.05 * escala))

    # VISTA 3 (Esquerda)
    msp.add_lwpolyline([(cx - r, cy - b_tri), (cx - r - h_tri, cy), (cx - r, cy + b_tri)], close=True, dxfattribs={"layer": layer})
    msp.add_text(f"{prefixo} {n_ini + 2}", dxfattribs={"layer": layer, "height": h_txt, "rotation": 90}).set_placement((cx - r + 0.12 * escala, cy - 0.14 * escala))

    # VISTA 4 (Cima)
    msp.add_lwpolyline([(cx - b_tri, cy + r), (cx, cy + r + h_tri), (cx + b_tri, cy + r)], close=True, dxfattribs={"layer": layer})
    msp.add_text(f"{prefixo} {n_ini + 3}", dxfattribs={"layer": layer, "height": h_txt}).set_placement((cx - 0.16 * escala, cy + r - 0.12 * escala))


def exportar_vistas_dxf(
    vistas: list[dict],
    layers_saida: dict,
    dados_planta: dict | None = None,
    incluir_planta_chave: bool = True,
    prefixo_vista: str = "VISTA",
    num_inicial: int = 1,
    sequencial_global: bool = False,
    colunas_grade: int = 4,
) -> bytes:
    """
    Exporta uma vista individual ou lote ordenado em grade no DXF, com layers configuráveis
    e planta-chave contendo os símbolos executivos VISTA 1..4 em cada ambiente.
    """
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    # Cria layers configuradas pelo usuário
    mapa_real = {}
    for chave, (nome_padrao, cor_padrao) in LAYERS_PADRAO_SAIDA.items():
        nome_user = layers_saida.get(chave, nome_padrao).strip() or nome_padrao
        mapa_real[chave] = nome_user
        if nome_user not in doc.layers:
            doc.layers.add(nome_user, color=cor_padrao)

    y_base_grade = 0.0

    # Planta-chave com símbolos de vistas no topo (opcional)
    if incluir_planta_chave and dados_planta:
        for w in dados_planta.get("paredes", []):
            msp.add_line((w["x1"], w["y1"]), (w["x2"], w["y2"]), dxfattribs={"layer": mapa_real["paredes_corte"]})
        cnt = num_inicial
        for amb in dados_planta.get("ambientes", []):
            if not sequencial_global:
                cnt = num_inicial
            _desenhar_simbolo_4_vistas_dxf(msp, amb["cx"], amb["cy"], mapa_real["simbolos"], prefixo_vista, cnt)
            msp.add_text(
                f"{amb['nome']} ({amb['area']:.2f}m2)",
                dxfattribs={"layer": mapa_real["textos"], "height": 0.14},
            ).set_placement((amb["cx"] - 0.45, amb["cy"] - 0.65))
            cnt += 4
        bminx, bminy, bmaxx, bmaxy = dados_planta.get("bounds_gerais", [0, 0, 8, 6])
        y_base_grade = bminy - 7.5

    # Ordena todas as vistas em grade limpa
    esp_x = max([v.get("u_max", 4.0) for v in vistas] + [4.0]) + 3.0
    esp_y = max([v.get("z_max", 3.5) for v in vistas] + [3.5]) + 3.0

    for idx, vista in enumerate(vistas):
        col = idx % max(1, colunas_grade)
        lin = idx // max(1, colunas_grade)
        ox = col * esp_x
        oy = y_base_grade - lin * esp_y

        for seg in vista.get("segmentos", []):
            layer_dxf = mapa_real.get(seg["camada"], mapa_real["paredes_vista"])
            pts = [(ox + p[0], oy + p[1]) for p in seg["pts"]]
            if len(pts) >= 2:
                msp.add_lwpolyline(pts, dxfattribs={"layer": layer_dxf})

        for txt in vista.get("textos", []):
            layer_dxf = mapa_real.get(txt["camada"], mapa_real["textos"])
            msp.add_text(
                txt["texto"],
                dxfattribs={"layer": layer_dxf, "height": txt.get("h", 0.08)},
            ).set_placement((ox + txt["u"], oy + txt["z"]))

        # Moldura e título da vista
        u_max = vista.get("u_max", 4.0)
        msp.add_line((ox - 0.3, oy - 0.55), (ox + u_max + 0.3, oy - 0.55), dxfattribs={"layer": mapa_real["simbolos"]})
        msp.add_text(
            vista["nome"],
            dxfattribs={"layer": mapa_real["textos"], "height": 0.18},
        ).set_placement((ox, oy - 0.90))

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")