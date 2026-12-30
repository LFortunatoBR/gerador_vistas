"""
Motor de Análise Estrutural & Fundações (Pré-dimensionamento & Verificações Normativas):
- Lê diretamente os elementos já interpretados do projeto BIM (`pilares`, `vigas`, `paredes`,
  `ambientes`, `pavimentos`, `telhados`, `lajes_sup`, `escadas`, `piscinas`);
- Calcula ação do vento (ABNT NBR 6123: V0, S1, S2, S3, pressão dinâmica q e força horizontal);
- Calcula áreas de influência de cada pilar (Voronoi / malha estrutural) e identifica os panos de laje;
- Analisa e verifica TODOS os elementos em 3 sistemas (ou Híbrido / Misto entre Lajes, Vigas e Pilares):
    1) Concreto Armado (ABNT NBR 6118): flexão (ruptura ELU + área de aço As e sugestão de barras CA-50),
       cisalhamento (biela comprimida Vrd2 + estribos CA-60), flecha imediata + fluência ("barriga de viga" <= L/250),
       flambagem/esbeltez de pilares (lambda <= 90) e seção mínima (14cm / 360cm²);
    2) Estrutura Metálica — Aço (ABNT NBR 8800): resistência à flexão M_Rd, cortante V_Rd,
       flecha elástica <= L/250 (L/300), compressão/flambagem de pilares (chi * A * fy / gamma_a1)
       e sugestão automática de perfil Gerdau W / Tubular;
    3) Estrutura em Madeira (ABNT NBR 7190:2022): kmod, flexão (sigma_md <= f_md), cisalhamento (tau_d <= f_vd),
       flecha total (imediata + fluência <= L/250) e flambagem de pilares;
- Elege e dimensiona a melhor solução de Fundação conforme Solo/SPT/Lençol Freático (ABNT NBR 6122);
- Gera Checklist Técnico de Conformidade Engenharia (OK / Atenção / Reprovado + Ação Corretiva).
"""

import math
from typing import Any
import numpy as np
import plotly.graph_objects as go

from catalogos import catalogo_estrutural as cest


def garantir_cfg_estrutural(cfg_global: dict) -> dict:
    """Garante e retorna o bloco persistente `cfg_global['estrutural']`."""
    est = cfg_global.setdefault("estrutural", {})
    est.setdefault("solo", list(cest.CATALOGO_SOLOS.keys())[1])  # Areia Medianamente Compacta (Litoral/Maricá)
    est.setdefault("spt_manual", 0)  # 0 = usa SPT típico do solo
    est.setdefault("lencol_freatico_m", 3.5)
    est.setdefault("localizacao_uf", list(cest.CATALOGO_VENTO_UF.keys())[0])
    est.setdefault("rugosidade_vento", list(cest.CATEGORIAS_RUGOSIDADE_NBR6123.keys())[2])
    est.setdefault("fator_topografico_s1", 1.00)
    est.setdefault("caa", "CAA III — Forte (Marinha / Litoral)")
    est.setdefault("uso_obra", list(cest.USOS_OBRA_NBR6120.keys())[0])
    est.setdefault("num_pavimentos_calc", 0)  # 0 = automático a partir de dados["pavimentos"]
    est.setdefault("alvenaria_tipo", list(cest.CATALOGO_ALVENARIAS.keys())[1])

    # Escolha do sistema estrutural (único ou híbrido/misto!)
    est.setdefault("modo_sistema", "Concreto Armado")  # "Concreto Armado" | "Aço (Metálica)" | "Madeira" | "Misto / Híbrido"
    est.setdefault("mat_lajes", "Concreto Armado")
    est.setdefault("mat_vigas", "Concreto Armado")
    est.setdefault("mat_pilares", "Concreto Armado")

    # Concreto Armado
    est.setdefault("concreto_classe", "C30 (fck 30 MPa — Recomendado Litoral CAA III)")
    est.setdefault("laje_sistema", list(cest.CATALOGO_LAJES_VIGOTAS.keys())[1])
    est.setdefault("barra_long_viga", "CA-50 Ø 12.5 mm (Vigas / Pilares Médios)")
    est.setdefault("barra_estribo", "CA-60 Ø 5.0 mm (Estribos Padrão)")
    est.setdefault("barra_pilar", "CA-50 Ø 10.0 mm (Pilares / Vigas Resid.)")

    # Aço Estrutural
    est.setdefault("aco_grau", list(cest.CATALOGO_ACOS_GRAUS.keys())[1])
    est.setdefault("perfil_viga_aco", "W 200 x 26.6 (Viga/Pilar Médio)")
    est.setdefault("perfil_pilar_aco", "W 150 x 24.0 (Pilar/Viga Resid.)")

    # Madeira Estrutural
    est.setdefault("madeira_especie", list(cest.CATALOGO_MADEIRAS.keys())[2])
    est.setdefault("secao_viga_mad", "10 x 20 cm (Viga / Pilar Padrão)")
    est.setdefault("secao_pilar_mad", "15 x 15 cm (Pilar Quadrado)")
    est.setdefault("classe_umidade_mad", "Classe 2 — Externa Coberta / Litoral (kmod1=0.70, kmod2=0.90)")

    # Override de fundação
    est.setdefault("tipo_fundacao_escolha", "Automático (Recomendado pelo Solo)")
    return est


def _materiais_efetivos(est: dict) -> tuple[str, str, str]:
    modo = est.get("modo_sistema", "Concreto Armado")
    if modo == "Concreto Armado":
        return "Concreto Armado", "Concreto Armado", "Concreto Armado"
    if "Aço" in modo or "Metálica" in modo:
        return "Aço", "Aço", "Aço"
    if "Madeira" in modo:
        return "Madeira", "Madeira", "Madeira"
    return (
        str(est.get("mat_lajes", "Concreto Armado")),
        str(est.get("mat_vigas", "Concreto Armado")),
        str(est.get("mat_pilares", "Concreto Armado")),
    )


def calcular_acao_vento_nbr6123(dados: dict, cfg_global: dict, est: dict, n_pav: int) -> dict:
    uf_spec = cest.CATALOGO_VENTO_UF.get(est["localizacao_uf"], {"v0_ms": 35.0})
    rug_spec = cest.CATEGORIAS_RUGOSIDADE_NBR6123.get(est["rugosidade_vento"], {"b": 0.94, "p": 0.10, "fr": 1.0})
    uso_spec = cest.USOS_OBRA_NBR6120.get(est["uso_obra"], {"s3_vento": 1.0})

    v0 = float(uf_spec["v0_ms"])
    s1 = float(est.get("fator_topografico_s1", 1.0))
    pd_pav = max(2.60, float(cfg_global.get("nivel_laje_sup", 2.90)) - float(cfg_global.get("nivel_piso_base", 0.0)))
    h_total = max(3.0, n_pav * pd_pav + (1.20 if dados.get("telhados") else 0.0))

    # Fator S2 (NBR 6123: b * Fr * (z/10)^p)
    s2 = rug_spec["b"] * rug_spec["fr"] * ((max(5.0, h_total) / 10.0) ** rug_spec["p"])
    s3 = float(uso_spec["s3_vento"])
    vk = v0 * s1 * s2 * s3
    q_pa = 0.613 * (vk ** 2)
    q_kn_m2 = q_pa / 1000.0

    b = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]
    lx = max(3.0, float(b[2]) - float(b[0]))
    ly = max(3.0, float(b[3]) - float(b[1]))
    ca = 1.25  # coeficiente de arrasto conservador para edificação retangular
    f_vento_x_kn = q_kn_m2 * ca * ly * h_total
    f_vento_y_kn = q_kn_m2 * ca * lx * h_total
    f_vento_max_kn = max(f_vento_x_kn, f_vento_y_kn)
    m_tomb_knm = f_vento_max_kn * (0.55 * h_total)

    return {
        "v0_ms": round(v0, 1),
        "s1": round(s1, 2),
        "s2": round(s2, 3),
        "s3": round(s3, 2),
        "vk_ms": round(vk, 2),
        "q_kn_m2": round(q_kn_m2, 3),
        "h_total_m": round(h_total, 2),
        "f_vento_max_kn": round(f_vento_max_kn, 1),
        "m_tombamento_knm": round(m_tomb_knm, 1),
    }


def _obter_pilares_e_vigas_para_analise(dados: dict, cfg_global: dict) -> tuple[list[dict], list[dict], bool]:
    """
    Usa prioritariamente os `pilares` e `vigas` já interpretados do DXF pelo app.
    Se o projeto ainda não tiver pilares/vigas mapeados no DXF, gera uma malha estrutural
    virtual a partir dos cantos dos ambientes/paredes para permitir análise e pré-dimensionamento!
    """
    pilares_raw = [dict(p) for p in (dados.get("pilares") or []) if isinstance(p, dict)]
    vigas_raw = [dict(v) for v in (dados.get("vigas") or []) if isinstance(v, dict)]
    eh_virtual = False

    b = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]
    bx0, by0, bx1, by1 = float(b[0]), float(b[1]), float(b[2]), float(b[3])

    if not pilares_raw:
        eh_virtual = True
        # Gera malha de pilares ~3,5–4,2 m nos limites da edificação (ou cantos dos ambientes)
        nx = max(2, min(6, int(math.ceil(max(3.0, bx1 - bx0) / 3.8)) + 1))
        ny = max(2, min(6, int(math.ceil(max(3.0, by1 - by0) / 3.8)) + 1))
        xs = np.linspace(bx0, bx1, nx)
        ys = np.linspace(by0, by1, ny)
        idx_p = 1
        for y in ys:
            for x in xs:
                pilares_raw.append({"id": f"P{idx_p:02d}*", "cx": round(float(x), 3), "cy": round(float(y), 3), "bx": 0.15, "by": 0.25, "virtual": True})
                idx_p += 1

    if not vigas_raw and len(pilares_raw) >= 2:
        # Liga pilares vizinhos ortogonais em vigas virtuais 15×35 cm para análise de vãos!
        idx_v = 1
        n_p = len(pilares_raw)
        for i in range(n_p):
            pi = pilares_raw[i]
            # Vizinho mais próximo em +X (mesma linha Y tol 0.60m) e +Y (mesma coluna X tol 0.60m)
            cand_x = [p for p in pilares_raw if p["cx"] > pi["cx"] + 0.8 and abs(p["cy"] - pi["cy"]) <= 0.65]
            if cand_x:
                px_n = min(cand_x, key=lambda p: p["cx"] - pi["cx"])
                if (px_n["cx"] - pi["cx"]) <= 9.0:
                    vigas_raw.append({"id": f"V{idx_v:02d}*", "x1": pi["cx"], "y1": pi["cy"], "x2": px_n["cx"], "y2": px_n["cy"], "largura": 0.15, "altura": 0.35, "virtual": True})
                    idx_v += 1
            cand_y = [p for p in pilares_raw if p["cy"] > pi["cy"] + 0.8 and abs(p["cx"] - pi["cx"]) <= 0.65]
            if cand_y:
                py_n = min(cand_y, key=lambda p: p["cy"] - pi["cy"])
                if (py_n["cy"] - pi["cy"]) <= 9.0:
                    vigas_raw.append({"id": f"V{idx_v:02d}*", "x1": pi["cx"], "y1": pi["cy"], "x2": py_n["cx"], "y2": py_n["cy"], "largura": 0.15, "altura": 0.35, "virtual": True})
                    idx_v += 1

    return pilares_raw, vigas_raw, eh_virtual


def calcular_areas_influencia_pilares(dados: dict, pilares: list[dict]) -> dict[str, dict]:
    """
    Calcula a área de influência exata de cada pilar via grade discreta de Voronoi
    sobre o retângulo/polígono da edificação, retornando `area_m2` e `bbox_inf`.
    """
    if not pilares:
        return {}
    b = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]
    bx0, by0, bx1, by1 = float(b[0]), float(b[1]), float(b[2]), float(b[3])
    nx, ny = 60, 60
    xs = np.linspace(bx0, bx1, nx)
    ys = np.linspace(by0, by1, ny)
    dx = (bx1 - bx0) / max(1, nx - 1)
    dy = (by1 - by0) / max(1, ny - 1)
    cell_area = max(1e-4, dx * dy)

    gx, gy = np.meshgrid(xs, ys)
    pts_x, pts_y = gx.ravel(), gy.ravel()
    pxs = np.array([float(p["cx"]) for p in pilares])
    pys = np.array([float(p["cy"]) for p in pilares])

    d2 = (pts_x[:, None] - pxs[None, :]) ** 2 + (pts_y[:, None] - pys[None, :]) ** 2
    nearest = np.argmin(d2, axis=1)

    res = {}
    for idx_p, p in enumerate(pilares):
        mask = (nearest == idx_p)
        area_inf = float(np.sum(mask)) * cell_area
        if np.any(mask):
            ux0, ux1 = float(np.min(pts_x[mask])), float(np.max(pts_x[mask]))
            uy0, uy1 = float(np.min(pts_y[mask])), float(np.max(pts_y[mask]))
        else:
            ux0, ux1, uy0, uy1 = float(p["cx"]) - 1.0, float(p["cx"]) + 1.0, float(p["cy"]) - 1.0, float(p["cy"]) + 1.0
        res[p["id"]] = {
            "area_m2": round(max(1.0, area_inf), 2),
            "lx_inf": round(max(0.5, ux1 - ux0), 2),
            "ly_inf": round(max(0.5, uy1 - uy0), 2),
            "bbox": (ux0, uy0, ux1, uy1),
        }
    return res


def _sugerir_barras_ca50(as_nec_cm2: float, diam_pref_mm: float = 12.5, min_barras: int = 2) -> str:
    area_1 = math.pi * ((diam_pref_mm / 10.0) ** 2) / 4.0
    n = max(min_barras, int(math.ceil(as_nec_cm2 / max(0.05, area_1))))
    if n > 8 and diam_pref_mm < 20.0:
        prox_d = 16.0 if diam_pref_mm < 16.0 else 20.0
        area_2 = math.pi * ((prox_d / 10.0) ** 2) / 4.0
        n2 = max(min_barras, int(math.ceil(as_nec_cm2 / area_2)))
        return f"{n2} Ø{prox_d:.1f}mm ({n2*area_2:.2f} cm²)"
    return f"{n} Ø{diam_pref_mm:.1f}mm ({n*area_1:.2f} cm²)"


def _parse_secao_mad(sec_txt: str) -> tuple[float, float]:
    """Retorna `(b_m, h_m)` a partir do nome comercial da madeira."""
    for nome, b_cm, h_cm in cest.SECOES_COMERCIAIS_MADEIRA:
        if nome == sec_txt:
            return b_cm / 100.0, h_cm / 100.0
    return 0.10, 0.20


def executar_analise_estrutural_completa(dados: dict, cfg_global: dict) -> dict:
    """
    Executa a análise completa de Fundações, Panos de Laje, Vigas, Pilares e Checklist Normativo
    para Concreto Armado (NBR 6118), Aço (NBR 8800), Madeira (NBR 7190) ou Sistema Híbrido!
    """
    est = garantir_cfg_estrutural(cfg_global)
    mat_laje, mat_viga, mat_pilar = _materiais_efetivos(est)

    # 1. Quantitativos reais do projeto BIM
    n_pav_proj = max(1, len(dados.get("pavimentos") or []))
    n_pav = int(est["num_pavimentos_calc"]) if int(est.get("num_pavimentos_calc", 0)) >= 1 else n_pav_proj
    pd_m = max(2.40, float(cfg_global.get("nivel_laje_sup", 2.90)) - float(cfg_global.get("nivel_piso_base", 0.0)))
    area_ambs = sum(float(a.get("area", 0.0)) for a in (dados.get("ambientes") or []))
    b_g = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]
    area_planta = area_ambs if area_ambs > 5.0 else max(12.0, (float(b_g[2]) - float(b_g[0])) * (float(b_g[3]) - float(b_g[1])))
    comp_paredes_m = sum(math.hypot(float(w["x2"]) - float(w["x1"]), float(w["y2"]) - float(w["y1"])) for w in (dados.get("paredes") or [])) * 0.5  # faces / 2 = eixo

    solo_spec = cest.CATALOGO_SOLOS.get(est["solo"], list(cest.CATALOGO_SOLOS.values())[1])
    spt_ef = int(est["spt_manual"]) if int(est.get("spt_manual", 0)) > 0 else int(solo_spec["spt_tipico"])
    sigma_adm = float(solo_spec["sigma_adm_kpa"]) * (spt_ef / max(1.0, float(solo_spec["spt_tipico"])))
    sigma_adm = max(35.0, min(950.0, sigma_adm))
    na_m = float(est.get("lencol_freatico_m", 3.5))
    caa_spec = cest.CLASSES_AGRESSIVIDADE_NBR6118.get(est["caa"], list(cest.CLASSES_AGRESSIVIDADE_NBR6118.values())[1])
    uso_spec = cest.USOS_OBRA_NBR6120.get(est["uso_obra"], list(cest.USOS_OBRA_NBR6120.values())[0])
    alv_spec = cest.CATALOGO_ALVENARIAS.get(est["alvenaria_tipo"], list(cest.CATALOGO_ALVENARIAS.values())[1])
    conc_spec = cest.CATALOGO_CONCRETOS.get(est["concreto_classe"], list(cest.CATALOGO_CONCRETOS.values())[2])
    laje_spec = cest.CATALOGO_LAJES_VIGOTAS.get(est["laje_sistema"], list(cest.CATALOGO_LAJES_VIGOTAS.values())[1])
    aco_spec = cest.CATALOGO_ACOS_GRAUS.get(est["aco_grau"], list(cest.CATALOGO_ACOS_GRAUS.values())[1])
    perf_v_aco = cest.CATALOGO_PERFIS_ACO.get(est["perfil_viga_aco"], list(cest.CATALOGO_PERFIS_ACO.values())[4])
    perf_p_aco = cest.CATALOGO_PERFIS_ACO.get(est["perfil_pilar_aco"], list(cest.CATALOGO_PERFIS_ACO.values())[2])
    mad_spec = cest.CATALOGO_MADEIRAS.get(est["madeira_especie"], list(cest.CATALOGO_MADEIRAS.values())[2])
    bv_mad, hv_mad = _parse_secao_mad(est["secao_viga_mad"])
    bp_mad, hp_mad = _parse_secao_mad(est["secao_pilar_mad"])
    kmod_mad = 0.70 * 0.90 * 0.80 if "Classe 2" in str(est.get("classe_umidade_mad", "")) else (0.70 * 1.00 * 0.80 if "Classe 1" in str(est.get("classe_umidade_mad", "")) else 0.70 * 0.80 * 0.80)

    # Cargas distribuídas por pavimento (kN/m²)
    g_laje = float(laje_spec["peso_pp_kn_m2"])
    g_revest = float(uso_spec["revest_kn_m2"]) + 0.25  # revest + forro gesso
    g_alv_dist = (comp_paredes_m * pd_m * float(alv_spec["peso_kn_m2"])) / max(10.0, area_planta)
    g_cob = 0.85 if dados.get("telhados") else 0.30
    q_acid = float(uso_spec["q_kn_m2"])
    carga_pav_k = g_laje + g_revest + g_alv_dist + q_acid  # kN/m² característica por pavimento
    carga_pav_d = 1.4 * (g_laje + g_revest + g_alv_dist) + 1.4 * q_acid

    vento = calcular_acao_vento_nbr6123(dados, cfg_global, est, n_pav)
    pilares, vigas, eh_virtual = _obter_pilares_e_vigas_para_analise(dados, cfg_global)
    areas_inf = calcular_areas_influencia_pilares(dados, pilares)

    # ==========================================================================
    # 2. PANOS DE LAJE (BASEADOS NOS AMBIENTES & ÁREAS DE INFLUÊNCIA)
    # ==========================================================================
    panos_laje = []
    ambs_src = dados.get("ambientes") or [{"id": "L01", "nome": "Pano Geral", "area": area_planta, "bounds": b_g}]
    for idx_l, amb in enumerate(ambs_src, start=1):
        ab = amb.get("bounds") or b_g
        lx_r = max(1.0, float(ab[2]) - float(ab[0]))
        ly_r = max(1.0, float(ab[3]) - float(ab[1]))
        lx, ly = min(lx_r, ly_r), max(lx_r, ly_r)
        lam = ly / max(0.5, lx)
        armada_em = "1 Direção (Unidirecional)" if (lam > 2.0 or "Treliç" in est["laje_sistema"] or "Steel Deck" in est["laje_sistema"]) else "2 Direções (Em Cruz)"
        p_k = g_laje + g_revest + q_acid
        p_d = 1.4 * p_k
        # Momento fletor característico/cálculo aproximado (coeficiente Marcus p/ placa apoiada)
        coef_m = 0.125 if "1 Direção" in armada_em else (0.125 / (1.0 + (lx / ly) ** 4))
        msd_knm_m = coef_m * p_d * (lx ** 2)
        h_cm = float(laje_spec["h_cm"])
        vao_max = float(laje_spec["vao_max_m"])
        # Flecha aproximada (ELS-DEF, limite L/250)
        E_laje = conc_spec["ecs_mpa"] if mat_laje == "Concreto Armado" else (200000.0 if mat_laje == "Aço" else mad_spec["Ec0m_mpa"])
        I_m4 = float(laje_spec["ix_cm4_m"]) * 1e-8
        f_imed_mm = (5.0 / 384.0) * (p_k * 1000.0) * (lx ** 4) / max(1.0, (E_laje * 1e6) * I_m4) * 1000.0
        f_tot_mm = f_imed_mm * (2.1 if mat_laje == "Concreto Armado" else (1.5 if mat_laje == "Madeira" else 1.0))
        f_lim_mm = (lx * 1000.0) / 250.0
        ok_laje = (lx <= vao_max * 1.05) and (f_tot_mm <= f_lim_mm)
        sug_laje = "OK" if ok_laje else (
            "Adotar Vigota TR16/TR20 ou Laje Maciça 15cm" if mat_laje == "Concreto Armado"
            else ("Adicionar viga secundária metálica (reduzir vão)" if mat_laje == "Aço" else "Reduzir espaçamento dos barrotes ou usar MLC")
        )
        panos_laje.append({
            "Pano": f"L{idx_l:02d} — {amb.get('nome', f'Laje {idx_l}')[:22]}",
            "Lx (m)": round(lx, 2), "Ly (m)": round(ly, 2), "λ (Ly/Lx)": round(lam, 2),
            "Sistema": mat_laje, "Tipo": armada_em, "h (cm)": h_cm,
            "Msd (kN·m/m)": round(msd_knm_m, 2),
            "Flecha (mm)": round(f_tot_mm, 1), "Lim L/250 (mm)": round(f_lim_mm, 1),
            "Status": "🟢 Aprovada" if ok_laje else "🔴 Revisar Espessura/Vão",
            "Recomendação": sug_laje,
            "ok": ok_laje,
        })

    # ==========================================================================
    # 3. ANÁLISE DE VIGAS (FLEXÃO/RUPTURA, CISALHAMENTO E FLECHA "BARRIGA")
    # ==========================================================================
    vigas_res = []
    fck = float(conc_spec["fck_mpa"])
    fcd = fck / 1.4
    Ecs = float(conc_spec["ecs_mpa"])
    fyd_ca50 = 500.0 / 1.15
    diam_v_mm = float(cest.CATALOGO_FERRAGENS.get(est["barra_long_viga"], {"diam_mm": 12.5})["diam_mm"])
    cob_v = float(caa_spec["cob_viga_pilar_mm"]) / 1000.0

    fy_aco = float(aco_spec["fy_mpa"])
    E_aco = float(aco_spec["E_mpa"])
    fm_d_mad = (float(mad_spec["fmk_mpa"]) * kmod_mad) / 1.4
    fv_d_mad = (float(mad_spec["fv0k_mpa"]) * kmod_mad) / 1.8
    E_mad = float(mad_spec["Ec0m_mpa"]) * kmod_mad

    for idx_v, vg in enumerate(vigas, start=1):
        vid = str(vg.get("id") or f"V{idx_v:02d}")
        L = max(0.80, math.hypot(float(vg["x2"]) - float(vg["x1"]), float(vg["y2"]) - float(vg["y1"])))
        bw = max(0.12, float(vg.get("largura", 0.15)))
        hv = max(0.20, float(vg.get("altura", 0.35)))

        # Faixa tributária da laje sobre a viga (~L/2 limitado a 2.5m) + parede sobre viga
        larg_trib = min(2.60, max(1.20, L * 0.45))
        q_laje_k = (g_laje + g_revest + q_acid) * larg_trib
        q_par_k = pd_m * float(alv_spec["peso_kn_m2"])
        if mat_viga == "Concreto Armado":
            pp_v = bw * hv * 25.0
        elif mat_viga == "Aço":
            pp_v = (float(perf_v_aco["massa_kg_m"]) * 9.81) / 1000.0
        else:
            pp_v = bv_mad * hv_mad * (float(mad_spec["dens_kg_m3"]) * 9.81 / 1000.0)

        qk_kn_m = pp_v + q_laje_k + q_par_k
        qd_kn_m = 1.4 * qk_kn_m
        # Viga parcialmente engastada (coef 1/10 no vão para estimativa segura de edificação residencial)
        Msd = qd_kn_m * (L ** 2) / 10.0  # kN.m
        Vsd = qd_kn_m * L * 0.55         # kN

        if mat_viga == "Concreto Armado":
            d_util = max(0.12, hv - cob_v - 0.015)
            # Momento limite domínio 3 (x/d = 0.45 -> mu_lim = 0.295)
            Mrd_lim = 0.295 * bw * (d_util ** 2) * (fcd * 1000.0)  # kN.m
            mu = Msd / max(1e-5, bw * (d_util ** 2) * (fcd * 1000.0))
            ok_flex = Msd <= Mrd_lim
            kx = 1.25 * (1.0 - math.sqrt(max(0.05, 1.0 - 2.0 * min(0.295, mu))))
            z_br = d_util * (1.0 - 0.4 * kx)
            as_nec_cm2 = max(0.0015 * bw * hv * 1e4, (Msd / max(0.05, z_br * (fyd_ca50 * 100.0))))
            # Cisalhamento (NBR 6118 Modelo I: VRd2 = 0.27 * alpha_v2 * fcd * bw * d)
            alpha_v2 = 1.0 - (fck / 250.0)
            Vrd2 = 0.27 * alpha_v2 * (fcd * 1000.0) * bw * d_util
            ok_cis = Vsd <= Vrd2
            # Flecha ("Barriga de viga") com inércia fissurada aproximada (0.45 * Ig) e fluência (2.2x)
            Ig = bw * (hv ** 3) / 12.0
            I_ef = 0.45 * Ig
            f_imed_mm = (2.5 / 384.0) * (qk_kn_m * 1000.0) * (L ** 4) / max(1.0, (Ecs * 1e6) * I_ef) * 1000.0
            f_tot_mm = f_imed_mm * 2.15
            f_lim_mm = (L * 1000.0) / 250.0
            ok_flecha = f_tot_mm <= f_lim_mm
            secao_txt = f"{bw*100:.0f}×{hv*100:.0f} cm"
            arm_sug = f"{_sugerir_barras_ca50(as_nec_cm2, diam_v_mm)} | Est. Ø5 c/15"
            ratio_f = round(Msd / max(0.1, Mrd_lim), 2)
            ratio_v = round(Vsd / max(0.1, Vrd2), 2)
            rec_v = "OK" if (ok_flex and ok_cis and ok_flecha) else (
                f"Aumentar altura h para >= {max(40, int(math.ceil((L / 10.0) * 100 / 5) * 5))} cm"
            )
        elif mat_viga == "Aço":
            Zx_m3 = float(perf_v_aco["Zx_cm3"]) * 1e-6
            Ix_m4 = float(perf_v_aco["Ix_cm4"]) * 1e-8
            Aw_m2 = (float(perf_v_aco["d_mm"]) * float(perf_v_aco["tw_mm"])) * 1e-6
            Mrd = (Zx_m3 * (fy_aco * 1000.0)) / 1.10  # kN.m
            Vrd = (0.60 * Aw_m2 * (fy_aco * 1000.0)) / 1.10
            ok_flex = Msd <= Mrd
            ok_cis = Vsd <= Vrd
            f_tot_mm = (3.0 / 384.0) * (qk_kn_m * 1000.0) * (L ** 4) / max(1.0, (E_aco * 1e6) * Ix_m4) * 1000.0
            f_lim_mm = (L * 1000.0) / 300.0
            ok_flecha = f_tot_mm <= f_lim_mm
            secao_txt = est["perfil_viga_aco"].split("(")[0].strip()
            arm_sug = f"{secao_txt} ({est['aco_grau'].split('(')[0].strip()})"
            ratio_f = round(Msd / max(0.1, Mrd), 2)
            ratio_v = round(Vsd / max(0.1, Vrd), 2)
            rec_v = "OK" if (ok_flex and ok_cis and ok_flecha) else "Adotar perfil W de maior altura (ex.: W250x32.7 / W310x38.7)"
        else:  # Madeira NBR 7190
            W_mad = bv_mad * (hv_mad ** 2) / 6.0
            I_mad = bv_mad * (hv_mad ** 3) / 12.0
            Mrd = W_mad * (fm_d_mad * 1000.0)
            Vrd = (2.0 / 3.0) * bv_mad * hv_mad * (fv_d_mad * 1000.0)
            ok_flex = Msd <= Mrd
            ok_cis = Vsd <= Vrd
            f_tot_mm = (3.0 / 384.0) * (qk_kn_m * 1000.0) * (L ** 4) / max(1.0, (E_mad * 1e6) * I_mad) * 1000.0 * 1.45
            f_lim_mm = (L * 1000.0) / 250.0
            ok_flecha = f_tot_mm <= f_lim_mm
            secao_txt = f"{bv_mad*100:.0f}×{hv_mad*100:.0f} cm"
            arm_sug = f"Madeira {mad_spec['classe']} ({secao_txt})"
            ratio_f = round(Msd / max(0.1, Mrd), 2)
            ratio_v = round(Vsd / max(0.1, Vrd), 2)
            rec_v = "OK" if (ok_flex and ok_cis and ok_flecha) else "Aumentar seção da viga de madeira (ex.: 15×30 cm ou MLC)"

        ok_all = ok_flex and ok_cis and ok_flecha
        vigas_res.append({
            "Viga": vid, "Sistema": mat_viga, "Seção": secao_txt, "Vão L (m)": round(L, 2),
            "Carga qd (kN/m)": round(qd_kn_m, 1), "Msd (kN·m)": round(Msd, 1), "Vsd (kN)": round(Vsd, 1),
            "Flexão (ELU)": f"🟢 {ratio_f:.2f}" if ok_flex else f"🔴 {ratio_f:.2f}",
            "Cisalh. (ELU)": f"🟢 {ratio_v:.2f}" if ok_cis else f"🔴 {ratio_v:.2f}",
            "Barriga / Flecha": f"🟢 {f_tot_mm:.1f}/{f_lim_mm:.1f}mm" if ok_flecha else f"🔴 {f_tot_mm:.1f}/{f_lim_mm:.1f}mm",
            "Especificação / Armadura": arm_sug,
            "Status": "🟢 Passa" if ok_all else "🔴 Revisar",
            "Recomendação": rec_v,
            "ok": ok_all, "ok_flex": ok_flex, "ok_cis": ok_cis, "ok_flecha": ok_flecha,
        })

    # ==========================================================================
    # 4. ANÁLISE DE PILARES (CARGA ACUMULADA, FLAMBAGEM/RUPTURA) & FUNDAÇÕES (NBR 6122)
    # ==========================================================================
    pilares_res = []
    fundacoes_res = []
    n_pil_tot = max(1, len(pilares))
    m_vento_pil = vento["m_tombamento_knm"] / n_pil_tot
    diam_p_mm = float(cest.CATALOGO_FERRAGENS.get(est["barra_pilar"], {"diam_mm": 10.0})["diam_mm"])
    vol_conc_fund_tot = 0.0
    comp_estacas_tot = 0.0

    # Eleição automática da solução de fundação
    tipo_fund_esc = str(est.get("tipo_fundacao_escolha", "Automático (Recomendado pelo Solo)"))
    if tipo_fund_esc == "Automático (Recomendado pelo Solo)":
        if spt_ef <= 4 or sigma_adm < 90.0:
            fund_eleita = "Estaca Hélice Contínua"
        elif na_m < 2.0 and n_pav >= 2:
            fund_eleita = "Estaca Hélice Contínua"
        elif sigma_adm >= 150.0 and n_pav <= 3:
            fund_eleita = "Sapata Isolada"
        else:
            fund_eleita = "Estaca Escavada (Broca)"
    else:
        fund_eleita = tipo_fund_esc

    for idx_p, pil in enumerate(pilares, start=1):
        pid = str(pil.get("id") or f"P{idx_p:02d}")
        bx = max(0.12, float(pil.get("bx", 0.15)))
        by = max(0.12, float(pil.get("by", 0.25)))
        a_inf = float(areas_inf.get(pid, {}).get("area_m2", area_planta / n_pil_tot))

        # Carga vertical total acumulada na base do pilar (todos os pavimentos + cobertura)
        Nk_kn = a_inf * (n_pav * carga_pav_k + g_cob)
        Nd_kn = 1.4 * Nk_kn

        if mat_pilar == "Concreto Armado":
            b_min = min(bx, by)
            Ac_m2 = bx * by
            Ac_cm2 = Ac_m2 * 1e4
            lam = (math.sqrt(12.0) * pd_m) / max(0.05, b_min)
            ok_dim_min = (b_min >= 0.14) and (Ac_cm2 >= 360.0)
            ok_esb = lam <= 90.0
            # Capacidade resistente aproximada considerando excentricidade mínima e 2ª ordem (fator redutor por esbeltez)
            red_flamb = max(0.45, 1.0 - max(0.0, lam - 35.0) * 0.0085)
            As_min_cm2 = max(0.004 * Ac_cm2, 3.14)
            Nrd_kn = red_flamb * (0.85 * (fcd * 1000.0) * Ac_m2 + (As_min_cm2 * 1e-4) * (fyd_ca50 * 1000.0))
            ok_rupt = Nd_kn <= Nrd_kn
            ok_pil = ok_dim_min and ok_esb and ok_rupt
            ratio_p = round(Nd_kn / max(1.0, Nrd_kn), 2)
            sec_p_txt = f"{bx*100:.0f}×{by*100:.0f} cm"
            esp_p = _sugerir_barras_ca50(As_min_cm2, diam_p_mm, min_barras=4)
            rec_p = "OK" if ok_pil else (
                "Aumentar seção mínima para >= 14×26 cm (NBR 6118 >= 360cm²)" if not ok_dim_min
                else ("Reduzir esbeltez (aumentar menor dimensão b)" if not ok_esb else "Aumentar seção do pilar ou elevar fck")
            )
        elif mat_pilar == "Aço":
            Ag_m2 = float(perf_p_aco["A_cm2"]) * 1e-4
            r_min_m = min(float(perf_p_aco["rx_cm"]), float(perf_p_aco["ry_cm"])) / 100.0
            lam = pd_m / max(0.01, r_min_m)
            Ne_kn = (math.pi ** 2) * (E_aco * 1000.0) * (Ag_m2 * (r_min_m ** 2)) / (pd_m ** 2)
            lam_0 = math.sqrt(max(0.01, (Ag_m2 * (fy_aco * 1000.0)) / max(1.0, Ne_kn)))
            chi = (0.658 ** (lam_0 ** 2)) if lam_0 <= 1.5 else (0.877 / (lam_0 ** 2))
            Nrd_kn = chi * Ag_m2 * (fy_aco * 1000.0) / 1.10
            ok_esb = lam <= 200.0
            ok_rupt = Nd_kn <= Nrd_kn
            ok_dim_min = True
            ok_pil = ok_esb and ok_rupt
            ratio_p = round(Nd_kn / max(1.0, Nrd_kn), 2)
            sec_p_txt = est["perfil_pilar_aco"].split("(")[0].strip()
            esp_p = f"{sec_p_txt} (χ={chi:.2f})"
            rec_p = "OK" if ok_pil else "Adotar perfil metálico de maior raio de giração (ex.: W200x35.9 ou Tubo 200x200)"
        else:  # Madeira NBR 7190
            b_min = min(bp_mad, hp_mad)
            A_m2 = bp_mad * hp_mad
            lam = (math.sqrt(12.0) * pd_m) / max(0.05, b_min)
            fc0_d = (float(mad_spec["fc0k_mpa"]) * kmod_mad) / 1.4
            red_f = max(0.35, 1.0 - max(0.0, lam - 40.0) * 0.008)
            Nrd_kn = red_f * A_m2 * (fc0_d * 1000.0)
            ok_esb = lam <= 140.0
            ok_rupt = Nd_kn <= Nrd_kn
            ok_dim_min = b_min >= 0.10
            ok_pil = ok_esb and ok_rupt and ok_dim_min
            ratio_p = round(Nd_kn / max(1.0, Nrd_kn), 2)
            sec_p_txt = f"{bp_mad*100:.0f}×{hp_mad*100:.0f} cm"
            esp_p = f"Madeira {mad_spec['classe']} ({sec_p_txt})"
            rec_p = "OK" if ok_pil else "Aumentar seção do pilar de madeira (ex.: 20×20 cm)"

        pilares_res.append({
            "Pilar": pid, "Sistema": mat_pilar, "Seção": sec_p_txt,
            "Área Infl. (m²)": a_inf, "Nk (kN)": round(Nk_kn, 1), "Nd (kN)": round(Nd_kn, 1),
            "Nrd (kN)": round(Nrd_kn, 1), "Esbeltez λ": round(lam, 1),
            "Taxa Uso": f"🟢 {ratio_p:.2f}" if ok_pil else f"🔴 {ratio_p:.2f}",
            "Especificação": esp_p,
            "Status": "🟢 Passa" if ok_pil else "🔴 Revisar",
            "Recomendação": rec_p,
            "ok": ok_pil, "ok_dim": ok_dim_min, "ok_esb": ok_esb, "ok_rupt": ok_rupt,
        })

        # Dimensionamento preliminar da Fundação deste pilar (NBR 6122)
        if "Sapata" in fund_eleita or "Radier" in fund_eleita:
            area_sap = max(0.64, (1.08 * Nk_kn) / max(35.0, sigma_adm))
            lado_s = math.ceil(math.sqrt(area_sap) * 20.0) / 20.0  # múltiplo de 5 cm
            alt_s = max(0.35, round(max((lado_s - max(bx, by)) / 3.0 + 0.15, 0.35), 2))
            vol_s = round(lado_s * lado_s * alt_s * 0.78, 2)
            vol_conc_fund_tot += vol_s
            dim_fund = f"Sapata {lado_s:.2f} × {lado_s:.2f} × H={alt_s:.2f} m"
            verif_f = "🟢 Tensão OK" if (1.08 * Nk_kn / (lado_s * lado_s)) <= sigma_adm * 1.02 else "🔴 Aumentar Sapata"
        else:
            # Estacas (Hélice Contínua / Escavada / Raiz): capacidade unitária estimada por SPT
            diam_est_cm = 30 if Nk_kn <= 250 else (40 if Nk_kn <= 550 else 50)
            prof_est_m = 6.0 if spt_ef >= 8 else (10.0 if spt_ef >= 4 else 14.0)
            cap_est_kn = max(90.0, (diam_est_cm / 30.0) * 180.0 * (min(20, max(4, spt_ef)) / 10.0))
            n_est = max(1, int(math.ceil((1.05 * Nk_kn) / cap_est_kn)))
            if n_est == 1 and m_vento_pil > 12.0:
                n_est = 2
            vol_bloco = round(max(0.25, n_est * 0.28) + n_est * math.pi * ((diam_est_cm / 200.0) ** 2) * prof_est_m, 2)
            vol_conc_fund_tot += vol_bloco
            comp_estacas_tot += n_est * prof_est_m
            dim_fund = f"{n_est}× {fund_eleita} Ø{diam_est_cm}cm (L≈{prof_est_m:.0f}m)"
            verif_f = "🟢 Capacidade OK"

        f_geo = {
            "cx": float(pil["cx"]), "cy": float(pil["cy"]),
            "bx": float(bx), "by": float(by),
            "eh_sapata": ("Sapata" in fund_eleita or "Radier" in fund_eleita),
            "lado_m": float(lado_s) if ("Sapata" in fund_eleita or "Radier" in fund_eleita) else round(max(0.55, n_est * 0.35), 2),
            "n_estacas": 0 if ("Sapata" in fund_eleita or "Radier" in fund_eleita) else int(n_est),
            "diam_est_cm": 0 if ("Sapata" in fund_eleita or "Radier" in fund_eleita) else int(diam_est_cm),
        }
        fundacoes_res.append({
            "Pilar": pid, "Carga Nk (kN)": round(Nk_kn, 1), "σ_adm Solo (kPa)": round(sigma_adm, 0),
            "Solução Adotada": fund_eleita, "Dimensionamento Preliminar": dim_fund,
            "Verificação": verif_f, "_geo": f_geo,
        })

    # ==========================================================================
    # 5. CHECKLIST DE CONFORMIDADE ENGENHARIA (PASS / ATENÇÃO / REPROVADO)
    # ==========================================================================
    checklist = []
    # Check 1: CAA vs fck (NBR 6118)
    if "Concreto Armado" in (mat_laje, mat_viga, mat_pilar):
        ok_caa = fck >= float(caa_spec["fck_min"])
        checklist.append({
            "Item": "Concreto × Agressividade Ambiental (NBR 6118)",
            "Status": "🟢 Conforme" if ok_caa else "🔴 Reprovado",
            "Detalhe": f"fck={fck:.0f} MPa vs mínimo {caa_spec['fck_min']} MPa para {est['caa']} (cobrimento viga/pilar >= {caa_spec['cob_viga_pilar_mm']} mm).",
            "Ação Recomendada": "Nenhuma" if ok_caa else f"Elevar classe do concreto para >= C{caa_spec['fck_min']} imediatamente.",
        })
    # Check 2: Solo vs Fundação (NBR 6122)
    ok_solo_f = not ((spt_ef <= 4 or sigma_adm < 90.0) and ("Sapata" in fund_eleita))
    checklist.append({
        "Item": "Adequação Solo × Tipo de Fundação (NBR 6122)",
        "Status": "🟢 Conforme" if ok_solo_f else "🔴 Reprovado",
        "Detalhe": f"Solo SPT≈{spt_ef} (σ_adm={sigma_adm:.0f} kPa, NA={na_m:.1f}m) com solução '{fund_eleita}'.",
        "Ação Recomendada": "Confirmar via sondagem SPT em campo antes da obra." if ok_solo_f else "Substituir sapata rasa por fundação profunda (Estaca Hélice/Raiz).",
    })
    # Check 3: Vento NBR 6123
    checklist.append({
        "Item": "Ação do Vento & Contraventamento (NBR 6123)",
        "Status": "🟢 Conforme" if vento["vk_ms"] <= 42.0 else "🟡 Atenção",
        "Detalhe": f"V0={vento['v0_ms']} m/s → Vk={vento['vk_ms']} m/s • Pressão q={vento['q_kn_m2']} kN/m² • F_horiz={vento['f_vento_max_kn']} kN.",
        "Ação Recomendada": "Garantir pórticos rígidos / contraventamento em X e Y" if vento["vk_ms"] > 38.0 else "Pórticos convencionais atendem.",
    })
    # Check 4: Panos de Laje
    n_l_fail = sum(1 for x in panos_laje if not x["ok"])
    checklist.append({
        "Item": f"Panos de Laje ({len(panos_laje)} analisados)",
        "Status": "🟢 Todos Aprovados" if n_l_fail == 0 else f"🔴 {n_l_fail} Pano(s) com Vão/Flecha Excessiva",
        "Detalhe": f"Sistema: {est['laje_sistema']} (vão máx. econômico {laje_spec['vao_max_m']:.2f} m).",
        "Ação Recomendada": "Nenhuma" if n_l_fail == 0 else "Adotar vigota de maior altura (TR16/TR20), laje maciça 15 cm ou inserir viga intermediária.",
    })
    # Check 5: Vigas (Ruptura, Cisalhamento, Barriga)
    n_v_fail = sum(1 for x in vigas_res if not x["ok"])
    n_v_bar = sum(1 for x in vigas_res if not x["ok_flecha"])
    checklist.append({
        "Item": f"Vigas — Flexão, Cisalhamento e Barriga ({len(vigas_res)} vigas)",
        "Status": "🟢 Todas Aprovadas" if n_v_fail == 0 else f"🔴 {n_v_fail} Viga(s) Reprovada(s) ({n_v_bar} c/ barriga > L/250)",
        "Detalhe": f"Material: {mat_viga}. Verificados ELU (flexão + cisalhamento) e ELS (flecha total).",
        "Ação Recomendada": "Nenhuma" if n_v_fail == 0 else "Aumentar altura das vigas reprovadas ou trocar perfil metálico/madeira conforme coluna Recomendação.",
    })
    # Check 6: Pilares (Ruptura, Esbeltez/Flambagem, Seção Mínima)
    n_p_fail = sum(1 for x in pilares_res if not x["ok"])
    checklist.append({
        "Item": f"Pilares — Ruptura, Flambagem e Seção Mínima ({len(pilares_res)} pilares)",
        "Status": "🟢 Todos Aprovados" if n_p_fail == 0 else f"🔴 {n_p_fail} Pilar(es) Reprovado(s)",
        "Detalhe": f"Material: {mat_pilar} • {n_pav} pavimento(s) • Carga total na base ≈ {sum(p['Nk (kN)'] for p in pilares_res):.0f} kN.",
        "Ação Recomendada": "Nenhuma" if n_p_fail == 0 else "Ampliar seção dos pilares reprovados (mín. 14×26 cm em concreto) ou elevar fck/perfil.",
    })
    if eh_virtual:
        checklist.append({
            "Item": "Origem dos Pilares e Vigas no Modelo",
            "Status": "🟡 Malha Virtual Estimada",
            "Detalhe": "Nenhum pilar/viga foi mapeado nas layers DXF; o motor gerou malha automática marcada com '*'.",
            "Ação Recomendada": "Mapeie as layers de Pilares e Vigas na barra lateral e sincronize o DXF para análise real exata.",
        })

    return {
        "est": est,
        "eh_virtual": eh_virtual,
        "n_pav": n_pav,
        "area_planta_m2": round(area_planta, 2),
        "area_total_construida_m2": round(area_planta * n_pav, 2),
        "carga_total_obra_kn": round(sum(p["Nk (kN)"] for p in pilares_res), 1),
        "sigma_adm_kpa": round(sigma_adm, 0),
        "spt_ef": spt_ef,
        "fundacao_eleita": fund_eleita,
        "vol_conc_fundacoes_m3": round(vol_conc_fund_tot, 2),
        "comp_estacas_tot_m": round(comp_estacas_tot, 1),
        "vento": vento,
        "pilares_raw": pilares,
        "vigas_raw": vigas,
        "areas_inf": areas_inf,
        "panos_laje": panos_laje,
        "vigas": vigas_res,
        "pilares": pilares_res,
        "fundacoes": fundacoes_res,
        "checklist": checklist,
        "materiais": {"lajes": mat_laje, "vigas": mat_viga, "pilares": mat_pilar},
    }


def criar_mapa_areas_influencia_plotly(dados: dict, analise: dict) -> go.Figure:
    """Mapa 2D estrutural mostrando paredes, vigas (verde/vermelho), pilares e áreas de influência."""
    fig = go.Figure()
    wx, wy = [], []
    for w in dados.get("paredes") or []:
        wx.extend([w["x1"], w["x2"], None]); wy.extend([w["y1"], w["y2"], None])
    if wx:
        fig.add_trace(go.Scatter(x=wx, y=wy, mode="lines", line=dict(color="rgba(148,163,184,0.35)", width=1.2), name="Paredes"))

    # Áreas de influência dos pilares
    for pid, info in (analise.get("areas_inf") or {}).items():
        x0, y0, x1, y1 = info["bbox"]
        fig.add_trace(go.Scatter(
            x=[x0, x1, x1, x0, x0], y=[y0, y0, y1, y1, y0], mode="lines",
            line=dict(color="rgba(56,189,248,0.45)", width=1.0, dash="dot"),
            showlegend=False, hoverinfo="skip",
        ))

    # Vigas coloridas por status (verde = passa, vermelho = revisar)
    v_ok_x, v_ok_y, v_no_x, v_no_y = [], [], [], []
    status_v = {r["Viga"]: r["ok"] for r in analise.get("vigas", [])}
    for vg in analise.get("vigas_raw") or []:
        ok = status_v.get(vg["id"], True)
        (v_ok_x if ok else v_no_x).extend([vg["x1"], vg["x2"], None])
        (v_ok_y if ok else v_no_y).extend([vg["y1"], vg["y2"], None])
    if v_ok_x:
        fig.add_trace(go.Scatter(x=v_ok_x, y=v_ok_y, mode="lines", line=dict(color="#22c55e", width=3.2), name="Vigas Aprovadas"))
    if v_no_x:
        fig.add_trace(go.Scatter(x=v_no_x, y=v_no_y, mode="lines", line=dict(color="#ef4444", width=3.8), name="Vigas c/ Revisão"))

    # Pilares com área de influência e status
    status_p = {r["Pilar"]: r for r in analise.get("pilares", [])}
    px_ok, py_ok, pt_ok, px_no, py_no, pt_no = [], [], [], [], [], []
    for p in analise.get("pilares_raw") or []:
        rp = status_p.get(p["id"], {"ok": True, "Área Infl. (m²)": 0, "Nk (kN)": 0})
        lbl = f"<b>{p['id']}</b><br>{rp['Área Infl. (m²)']:.1f}m² • {rp['Nk (kN)']:.0f}kN"
        if rp["ok"]:
            px_ok.append(p["cx"]); py_ok.append(p["cy"]); pt_ok.append(lbl)
        else:
            px_no.append(p["cx"]); py_no.append(p["cy"]); pt_no.append(lbl)
    if px_ok:
        fig.add_trace(go.Scatter(x=px_ok, y=py_ok, mode="markers+text", text=pt_ok, textposition="top center", textfont=dict(size=8.5, color="#86efac"), marker=dict(size=11, color="#22c55e", symbol="square"), name="Pilares Aprovados"))
    if px_no:
        fig.add_trace(go.Scatter(x=px_no, y=py_no, mode="markers+text", text=pt_no, textposition="top center", textfont=dict(size=8.5, color="#fca5a5"), marker=dict(size=12, color="#ef4444", symbol="square"), name="Pilares c/ Revisão"))

    fig.update_layout(
        title=dict(text="🗺️ Planta Estrutural — Pilares, Vigas e Áreas de Influência", font=dict(size=13, color="#f8fafc")),
        plot_bgcolor="#0b1220", paper_bgcolor="#0f172a", font=dict(color="#f8fafc"),
        xaxis=dict(scaleanchor="y", scaleratio=1, gridcolor="#1e293b", title="X (m)"),
        yaxis=dict(gridcolor="#1e293b", title="Y (m)"),
        margin=dict(l=12, r=12, t=38, b=12), height=440,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, x=0),
    )
    return fig


def etapa_estrutura_existe(dados: dict, cfg_global: dict | None = None) -> bool:
    """
    Retorna True SE E SOMENTE SE a etapa de Fundação & Estrutura existir neste projeto:
    - O usuário ativou explicitamente `cfg['estrutural']['etapa_ativa'] = True`, OU
    - O projeto possui pilares ou vigas reais (`dados['pilares']` / `dados['vigas']`)
      e o usuário não desativou explicitamente `etapa_ativa = False`.
    """
    cfg_g = cfg_global or {}
    est_cfg = cfg_g.get("estrutural") or {}
    if "etapa_ativa" in est_cfg:
        return bool(est_cfg["etapa_ativa"])
    tem_elem_reais = bool((dados or {}).get("pilares") or (dados or {}).get("vigas"))
    return tem_elem_reais


def exportar_planta_estrutura_fundacao_dxf(dados: dict, cfg_global: dict, analise: dict | None = None) -> bytes:
    """
    Exporta a Planta de Fôrma, Locação de Fundações, Áreas de Influência e Quadro Resumo
    em arquivo AutoCAD `.DXF` (escala real 1:1 em metros) com layers técnicas dedicadas.
    """
    import io
    try:
        import ezdxf
    except Exception:
        return b""

    res = analise if analise is not None else executar_analise_estrutural_completa(dados, cfg_global)
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    if "DASHED" not in doc.linetypes:
        try:
            doc.linetypes.add("DASHED", pattern=[0.20, 0.12, -0.08], description="Tracejado")
        except Exception:
            pass

    for ly, cor, lw in (
        ("EST_PAREDES_REF", 8, 13),
        ("EST_PILARES", 5, 35),
        ("EST_VIGAS_OK", 3, 25),
        ("EST_VIGAS_REVISAR", 1, 30),
        ("EST_FUNDACOES", 6, 25),
        ("EST_ESTACAS", 1, 20),
        ("EST_AREAS_INFLUENCIA", 4, 9),
        ("EST_TEXTOS", 2, 18),
        ("EST_QUADRO", 7, 18),
    ):
        if ly not in doc.layers:
            doc.layers.add(ly, color=cor, lineweight=lw)

    # 1. Paredes de referência
    for w in dados.get("paredes") or []:
        msp.add_line((float(w["x1"]), float(w["y1"])), (float(w["x2"]), float(w["y2"])), dxfattribs={"layer": "EST_PAREDES_REF"})

    # 2. Áreas de influência dos pilares (tracejado fino)
    att_inf = {"layer": "EST_AREAS_INFLUENCIA"}
    if "DASHED" in doc.linetypes:
        att_inf["linetype"] = "DASHED"
    for pid, info in (res.get("areas_inf") or {}).items():
        x0, y0, x1, y1 = info["bbox"]
        msp.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)], dxfattribs=att_inf)

    # 3. Vigas (coloridas por aprovação)
    st_v = {r["Viga"]: r for r in res.get("vigas", [])}
    for vg in res.get("vigas_raw") or []:
        rv = st_v.get(vg["id"], {"ok": True, "Seção": "15x35"})
        ly_v = "EST_VIGAS_OK" if rv.get("ok", True) else "EST_VIGAS_REVISAR"
        x1, y1, x2, y2 = float(vg["x1"]), float(vg["y1"]), float(vg["x2"]), float(vg["y2"])
        bw = max(0.12, float(vg.get("largura", 0.15)))
        dx, dy = x2 - x1, y2 - y1
        L = math.hypot(dx, dy)
        if L > 0.05:
            nx, ny = -dy / L * (bw * 0.5), dx / L * (bw * 0.5)
            msp.add_lwpolyline([(x1 - nx, y1 - ny), (x2 - nx, y2 - ny), (x2 + nx, y2 + ny), (x1 + nx, y1 + ny), (x1 - nx, y1 - ny)], dxfattribs={"layer": ly_v})
            msp.add_text(f"{vg['id']} ({rv.get('Seção','')})", dxfattribs={"layer": "EST_TEXTOS", "height": 0.10, "insert": (0.5 * (x1 + x2), 0.5 * (y1 + y2) + 0.08)})

    # 4. Fundações (Sapatas ou Blocos + Estacas) e Pilares
    for f_it in res.get("fundacoes") or []:
        g = f_it.get("_geo") or {}
        cx, cy = float(g.get("cx", 0.0)), float(g.get("cy", 0.0))
        bx, by = float(g.get("bx", 0.15)), float(g.get("by", 0.25))
        lado = float(g.get("lado_m", 0.80))
        hl = lado * 0.5
        msp.add_lwpolyline([(cx - hl, cy - hl), (cx + hl, cy - hl), (cx + hl, cy + hl), (cx - hl, cy + hl), (cx - hl, cy - hl)], dxfattribs={"layer": "EST_FUNDACOES"})
        if not g.get("eh_sapata", True) and int(g.get("n_estacas", 0)) >= 1:
            n_e = int(g["n_estacas"])
            r_e = max(0.10, float(g.get("diam_est_cm", 30)) / 200.0)
            if n_e == 1:
                msp.add_circle((cx, cy), radius=r_e, dxfattribs={"layer": "EST_ESTACAS"})
            else:
                for ke in range(n_e):
                    ang_e = 2.0 * math.pi * ke / n_e
                    msp.add_circle((cx + (hl * 0.45) * math.cos(ang_e), cy + (hl * 0.45) * math.sin(ang_e)), radius=r_e, dxfattribs={"layer": "EST_ESTACAS"})
        # Pilar sólido
        msp.add_lwpolyline([(cx - bx*0.5, cy - by*0.5), (cx + bx*0.5, cy - by*0.5), (cx + bx*0.5, cy + by*0.5), (cx - bx*0.5, cy + by*0.5), (cx - bx*0.5, cy - by*0.5)], dxfattribs={"layer": "EST_PILARES"})
        msp.add_text(f"{f_it['Pilar']} | {f_it['Carga Nk (kN)']:.0f}kN | {f_it['Dimensionamento Preliminar'][:22]}", dxfattribs={"layer": "EST_TEXTOS", "height": 0.09, "insert": (cx + hl + 0.06, cy + 0.05)})

    # 5. Quadro Técnico Resumo à direita da planta
    b_g = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]
    xq = float(b_g[2]) + 1.5
    yq = float(b_g[3])
    linhas_q = [
        f"PLANTA DE FORMA & FUNDACOES (PRE-DIMENSIONAMENTO ABNT)",
        f"Sistema: Lajes={res['materiais']['lajes']} | Vigas={res['materiais']['vigas']} | Pilares={res['materiais']['pilares']}",
        f"Solo: SPT={res['spt_ef']} (sigma_adm={res['sigma_adm_kpa']:.0f} kPa) | Fundacao Eleita: {res['fundacao_eleita']}",
        f"Vento NBR 6123: Vk={res['vento']['vk_ms']} m/s | q={res['vento']['q_kn_m2']} kN/m2 | F_horiz={res['vento']['f_vento_max_kn']} kN",
        f"Carga Total Obra ({res['n_pav']} pav.): {res['carga_total_obra_kn']:.0f} kN | Concreto Fundacoes: {res['vol_conc_fundacoes_m3']:.1f} m3",
        "NOTA: Pre-dimensionamento BIM. Execucao exige sondagem SPT e ART/RRT de engenheiro calculista.",
    ]
    for idx_q, lq in enumerate(linhas_q):
        msp.add_text(lq, dxfattribs={"layer": "EST_QUADRO", "height": 0.14 if idx_q == 0 else 0.10, "insert": (xq, yq - idx_q * 0.24)})

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")
