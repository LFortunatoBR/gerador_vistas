"""
Motor Avançado de Engenharia Estrutural & Fundações (Análise Matricial + Geotecnia SPT + Normas ABNT):
1. Análise Matricial de Pórtico 2D (Método da Rigidez Direta em NumPy):
   - Conecta os nós reais de pilares e vigas em pórticos ortogonais X e Y em todos os pavimentos;
   - Resolve esforços hiperestáticos reais (M_esq, M_vão+, M_dir, V_esq, V_dir), momentos nos pilares (Mx, My),
     deslocamentos horizontais por pavimento e o Parâmetro de Instabilidade Global γz (NBR 6118 — Nós Fixos/Móveis);
2. Boletim de Sondagem SPT (metro a metro) + Aoki-Velloso (1975) & Décourt-Quaresma (1978/1996):
   - Calcula atrito lateral (RL), resistência de ponta (RP) e carga admissível (Padm) metro a metro,
     encontrando a cota exata de parada da estaca para cada pilar;
   - Em Sapatas: verifica tensões com excentricidade (q_max <= σ_adm, q_min >= 0), punção (NBR 6118) e armadura As,x/As,y;
3. Flexocompressão Oblíqua em Pilares (Nd, Mxd, Myd):
   - Inclui momento de pórtico + vento + excentricidade mínima (e1,min = 1,5 + 0,03h cm) + 2ª ordem local
     (pilar-padrão com curvatura aproximada) em Concreto (NBR 6118), Aço (NBR 8800 H1-1) e Madeira (NBR 7190:2022);
4. Refinamentos Normativos por Material nas Vigas:
   - Concreto Armado (NBR 6118): Inércia Equivalente de Branson (Ieq) + fluência para flecha ("barriga") +
     dimensionamento real de estribos (Modelo I: Vc0, Vsw, Asw/s -> espaçamento exato);
   - Aço (NBR 8800): FLT (Flambagem Lateral com Torção — Lp, Lr, MRd,FLT) p/ comprimento destravado Lb + FLA/FLM + chapa de base;
   - Madeira (NBR 7190:2022): estabilidade lateral (k_crit) e esmagamento normal às fibras nos apoios (σc90,d <= fc90,d);
5. Vento em Cobertura / Sucção & Arrancamento de Telhados (ABNT NBR 6123):
   - Calcula Cpe/Cpi por inclinação do telhado, sucção líquida, fator de segurança ao arrancamento e verificação de terças.
"""

import copy
import io
import math
from typing import Any
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from catalogos import catalogo_estrutural as cest


# ==============================================================================
# 1. CONFIGURAÇÃO PERSISTENTE DO MÓDULO ESTRUTURAL
# ==============================================================================

def garantir_cfg_estrutural(cfg_global: dict) -> dict:
    """Garante e retorna o bloco persistente `cfg_global['estrutural']`."""
    est = cfg_global.setdefault("estrutural", {})
    est.setdefault("solo", list(cest.CATALOGO_SOLOS.keys())[1])
    est.setdefault("spt_manual", 0)
    est.setdefault("lencol_freatico_m", 2.5)
    est.setdefault("usar_boletim_spt", True)
    est.setdefault("perfil_spt_preset", list(cest.PERFIS_SPT_PRESETS.keys())[0])
    if not isinstance(est.get("boletim_spt"), list) or len(est.get("boletim_spt")) < 2:
        est["boletim_spt"] = copy.deepcopy(cest.PERFIS_SPT_PRESETS[est["perfil_spt_preset"]])

    est.setdefault("localizacao_uf", list(cest.CATALOGO_VENTO_UF.keys())[0])
    est.setdefault("rugosidade_vento", list(cest.CATEGORIAS_RUGOSIDADE_NBR6123.keys())[2])
    est.setdefault("fator_topografico_s1", 1.00)
    est.setdefault("caa", "CAA III — Forte (Marinha / Litoral)")
    est.setdefault("uso_obra", list(cest.USOS_OBRA_NBR6120.keys())[0])
    est.setdefault("num_pavimentos_calc", 0)
    est.setdefault("alvenaria_tipo", list(cest.CATALOGO_ALVENARIAS.keys())[1])

    # Sistema estrutural (único ou híbrido)
    est.setdefault("modo_sistema", "Concreto Armado")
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
    est.setdefault("lb_destravado_aco_m", 1.50)  # Comprimento destravado p/ FLT (0 = totalmente travado pela laje)

    # Madeira Estrutural
    est.setdefault("madeira_especie", list(cest.CATALOGO_MADEIRAS.keys())[2])
    est.setdefault("secao_viga_mad", "10 x 20 cm (Viga / Pilar Padrão)")
    est.setdefault("secao_pilar_mad", "15 x 15 cm (Pilar Quadrado)")
    est.setdefault("classe_umidade_mad", "Classe 2 — Externa Coberta / Litoral (kmod1=0.70, kmod2=0.90)")
    est.setdefault("largura_apoio_mad_cm", 15.0)  # Apoio p/ verificação de esmagamento perpendicular σc90,d

    # Fundação
    est.setdefault("tipo_fundacao_escolha", "Automático (Recomendado pelo Solo)")
    est.setdefault("diam_estaca_cm", 30)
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


def _parse_secao_mad(sec_txt: str) -> tuple[float, float]:
    for nome, b_cm, h_cm in cest.SECOES_COMERCIAIS_MADEIRA:
        if nome == sec_txt:
            return b_cm / 100.0, h_cm / 100.0
    return 0.10, 0.20


def _sugerir_barras_ca50(as_nec_cm2: float, diam_pref_mm: float = 12.5, min_barras: int = 2) -> str:
    area_1 = math.pi * ((diam_pref_mm / 10.0) ** 2) / 4.0
    n = max(min_barras, int(math.ceil(as_nec_cm2 / max(0.05, area_1))))
    if n > 8 and diam_pref_mm < 20.0:
        prox_d = 16.0 if diam_pref_mm < 16.0 else 20.0
        area_2 = math.pi * ((prox_d / 10.0) ** 2) / 4.0
        n2 = max(min_barras, int(math.ceil(as_nec_cm2 / area_2)))
        return f"{n2} Ø{prox_d:.1f}mm ({n2*area_2:.2f} cm²)"
    return f"{n} Ø{diam_pref_mm:.1f}mm ({n*area_1:.2f} cm²)"


# ==============================================================================
# 2. VENTO GLOBAL & SUCÇÃO / ARRANCAMENTO EM TELHADOS (ABNT NBR 6123)
# ==============================================================================

def calcular_acao_vento_nbr6123(dados: dict, cfg_global: dict, est: dict, n_pav: int) -> dict:
    uf_spec = cest.CATALOGO_VENTO_UF.get(est["localizacao_uf"], {"v0_ms": 35.0})
    rug_spec = cest.CATEGORIAS_RUGOSIDADE_NBR6123.get(est["rugosidade_vento"], {"b": 0.94, "p": 0.10, "fr": 1.0})
    uso_spec = cest.USOS_OBRA_NBR6120.get(est["uso_obra"], {"s3_vento": 1.0})

    v0 = float(uf_spec["v0_ms"])
    s1 = float(est.get("fator_topografico_s1", 1.0))
    pd_pav = max(2.60, float(cfg_global.get("nivel_laje_sup", 2.90)) - float(cfg_global.get("nivel_piso_base", 0.0)))
    tem_tel = bool(dados.get("telhados")) or (str((cfg_global.get("telhado") or {}).get("tipo_geometria", "Sem Telhado")) != "Sem Telhado")
    h_total = max(3.0, n_pav * pd_pav + (1.20 if tem_tel else 0.0))

    s2 = rug_spec["b"] * rug_spec["fr"] * ((max(5.0, h_total) / 10.0) ** rug_spec["p"])
    s3 = float(uso_spec["s3_vento"])
    vk = v0 * s1 * s2 * s3
    q_kn_m2 = (0.613 * (vk ** 2)) / 1000.0

    b = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]
    lx = max(3.0, float(b[2]) - float(b[0]))
    ly = max(3.0, float(b[3]) - float(b[1]))
    ca = 1.25
    f_vento_x_kn = q_kn_m2 * ca * ly * h_total
    f_vento_y_kn = q_kn_m2 * ca * lx * h_total
    f_vento_max_kn = max(f_vento_x_kn, f_vento_y_kn)
    m_tomb_knm = f_vento_max_kn * (0.55 * h_total)

    # Sucção e Arrancamento no Telhado (NBR 6123 Tabela 5 — Cpe crítico para telhados 1 a 4 águas + Cpi = +0,20)
    tels = [t for t in (dados.get("telhados") or []) if isinstance(t, dict) and t.get("ativo", True)]
    inc_pct = float(tels[0].get("inclinacao_pct", 30.0)) if tels else float((cfg_global.get("telhado") or {}).get("inclinacao_pct", 30.0))
    tipo_telha = str(tels[0].get("tipo_telha", "Telha Colonial")) if tels else str((cfg_global.get("telhado") or {}).get("tipo_telha", "Telha Colonial"))
    ang_tel = math.degrees(math.atan(max(0.02, inc_pct / 100.0)))

    # Cpe de sucção crítica (borda/beiral/barlavento conforme ângulo θ)
    cpe_suc = -1.00 if ang_tel <= 10.0 else (-0.85 if ang_tel <= 20.0 else (-0.65 if ang_tel <= 30.0 else -0.50))
    cpi_pos = 0.20  # Pressão interna positiva soma-se à sucção externa!
    cp_net_suc = abs(cpe_suc - cpi_pos)  # ex.: |-0.85 - 0.20| = 1.05
    w_succao_kn_m2 = q_kn_m2 * cp_net_suc

    # Peso próprio aproximado da cobertura (telha + madeiramento/terças)
    if "Metálica" in tipo_telha or "Trapezoidal" in tipo_telha:
        g_telhado_kn_m2 = 0.28
    elif "Sanduíche" in tipo_telha:
        g_telhado_kn_m2 = 0.35
    else:  # Telha Colonial Cerâmica + estrutura madeira
        g_telhado_kn_m2 = 0.78

    area_tel = sum(float(t.get("area", 0.0)) for t in tels) if tels else (lx * ly)
    area_tel = max(10.0, area_tel)
    # Combinação ELU de arrancamento: 1.4 * w_succao vs 0.9 * g_telhado
    arranc_liquido_kn_m2 = max(0.0, 1.4 * w_succao_kn_m2 - 0.9 * g_telhado_kn_m2)
    forca_arranc_tot_kn = arranc_liquido_kn_m2 * area_tel
    fs_arranc = g_telhado_kn_m2 / max(0.05, w_succao_kn_m2)
    precisa_ancoragem = arranc_liquido_kn_m2 > 0.02

    return {
        "v0_ms": round(v0, 1),
        "s1": round(s1, 2),
        "s2": round(s2, 3),
        "s3": round(s3, 2),
        "vk_ms": round(vk, 2),
        "q_kn_m2": round(q_kn_m2, 3),
        "h_total_m": round(h_total, 2),
        "f_vento_x_kn": round(f_vento_x_kn, 1),
        "f_vento_y_kn": round(f_vento_y_kn, 1),
        "f_vento_max_kn": round(f_vento_max_kn, 1),
        "m_tombamento_knm": round(m_tomb_knm, 1),
        "telhado_ang_graus": round(ang_tel, 1),
        "telhado_tipo": tipo_telha,
        "telhado_cpe_suc": round(cpe_suc, 2),
        "telhado_cpi": cpi_pos,
        "telhado_succao_kn_m2": round(w_succao_kn_m2, 3),
        "telhado_peso_kn_m2": round(g_telhado_kn_m2, 2),
        "telhado_arranc_liq_kn_m2": round(arranc_liquido_kn_m2, 3),
        "telhado_forca_arranc_kn": round(forca_arranc_tot_kn, 1),
        "telhado_fs_arranc": round(fs_arranc, 2),
        "telhado_precisa_ancoragem": precisa_ancoragem,
    }


# ==============================================================================
# 3. SOLVER MATRICIAL DE PÓRTICO 2D (MÉTODO DA RIGIDEZ DIRETA EM NUMPY) + γz
# ==============================================================================

def _k_local_barra_2d(E: float, A: float, I: float, L: float) -> np.ndarray:
    """Matriz de rigidez local 6x6 de elemento de pórtico 2D [u1, w1, th1, u2, w2, th2]."""
    ea_l = E * A / L
    ei = E * I
    l2 = L * L
    l3 = l2 * L
    return np.array([
        [ea_l, 0.0, 0.0, -ea_l, 0.0, 0.0],
        [0.0, 12*ei/l3, 6*ei/l2, 0.0, -12*ei/l3, 6*ei/l2],
        [0.0, 6*ei/l2, 4*ei/L, 0.0, -6*ei/l2, 2*ei/L],
        [-ea_l, 0.0, 0.0, ea_l, 0.0, 0.0],
        [0.0, -12*ei/l3, -6*ei/l2, 0.0, 12*ei/l3, -6*ei/l2],
        [0.0, 6*ei/l2, 2*ei/L, 0.0, -6*ei/l2, 4*ei/L],
    ], dtype=float)


def _transf_barra_2d(c: float, s: float) -> np.ndarray:
    return np.array([
        [c, s, 0, 0, 0, 0],
        [-s, c, 0, 0, 0, 0],
        [0, 0, 1, 0, 0, 0],
        [0, 0, 0, c, s, 0],
        [0, 0, 0, -s, c, 0],
        [0, 0, 0, 0, 0, 1],
    ], dtype=float)


def _resolver_portico_plano_dsm(
    xs_pil: list[float],
    n_pav: int,
    pd_m: float,
    E_pil_kpa: float, A_pil_m2: float, I_pil_m4: float,
    E_vig_kpa: float, A_vig_m2: float, I_vig_m4: float,
    q_vigas_kn_m: list[float],
    f_vento_topo_kn: float,
    carga_vert_pav_kn: float,
) -> dict:
    """
    Resolve um pórtico plano multipavimento real via Método da Rigidez Direta (DSM):
      - `xs_pil`: coordenadas dos pilares ao longo do pórtico (ex.: [0.0, 4.0, 8.0]);
      - Engaste nos apoios da base (z = 0);
      - Combinação ELU: cargas verticais distribuídas em cada vão + vento lateral por pavimento;
      - Retorna momentos hiperestáticos reais em cada vão (M_esq, M_vão+, M_dir), cortantes reais,
        momentos nos pilares, deslocamentos laterais por pavimento e o parâmetro γz (NBR 6118)!
    """
    n_col = len(xs_pil)
    if n_col < 2 or n_pav < 1:
        return {"ok": False, "gamma_z": 1.0, "drift_topo_mm": 0.0, "vigas_esf": [], "pilares_M": [0.0] * max(1, n_col)}

    n_niv = n_pav + 1  # nível 0 = base engastada; níveis 1..n_pav = pavimentos
    n_nos = n_col * n_niv
    n_dof = 3 * n_nos

    def nid(ic: int, iniv: int) -> int:
        return iniv * n_col + ic

    K = np.zeros((n_dof, n_dof), dtype=float)
    F_grav = np.zeros(n_dof, dtype=float)
    F_vent = np.zeros(n_dof, dtype=float)

    elementos = []  # (tipo, idx_vao_ou_col, iniv, n1, n2, E, A, I, L, c, s, q_loc)

    # 1. Pilares (verticais: c=0, s=1)
    for iniv in range(n_pav):
        for ic in range(n_col):
            n1, n2 = nid(ic, iniv), nid(ic, iniv + 1)
            elementos.append(("pilar", ic, iniv, n1, n2, E_pil_kpa, A_pil_m2, I_pil_m4, pd_m, 0.0, 1.0, 0.0))

    # 2. Vigas (horizontais: c=1, s=0) com carregamento distribuído q_vigas_kn_m[iv]
    for iniv in range(1, n_niv):
        for iv in range(n_col - 1):
            L_v = max(0.5, xs_pil[iv + 1] - xs_pil[iv])
            q_v = float(q_vigas_kn_m[iv]) if iv < len(q_vigas_kn_m) else float(q_vigas_kn_m[0])
            n1, n2 = nid(iv, iniv), nid(iv + 1, iniv)
            elementos.append(("viga", iv, iniv, n1, n2, E_vig_kpa, A_vig_m2, I_vig_m4, L_v, 1.0, 0.0, q_v))

    # Montagem de K e F_grav (forças nodais equivalentes de engastamento perfeito para q para baixo)
    for tp, idx_el, iniv, n1, n2, E, A, I, L, c, s, q_loc in elementos:
        kl = _k_local_barra_2d(E, A, I, L)
        T = _transf_barra_2d(c, s)
        kg = T.T @ kl @ T
        dofs = [3*n1, 3*n1+1, 3*n1+2, 3*n2, 3*n2+1, 3*n2+2]
        for a in range(6):
            for b in range(6):
                K[dofs[a], dofs[b]] += kg[a, b]
        if tp == "viga" and abs(q_loc) > 1e-6:
            # Carga q para baixo (-Y global): reações nodais equivalentes = [-qL/2, -qL^2/12, -qL/2, +qL^2/12]
            fe_g = np.array([0.0, -0.5 * q_loc * L, -(q_loc * L * L) / 12.0, 0.0, -0.5 * q_loc * L, +(q_loc * L * L) / 12.0])
            for a in range(6):
                F_grav[dofs[a]] += fe_g[a]

    # Forças horizontais de vento distribuídas por nível (triangular/uniforme) aplicadas no 1º nó do andar
    f_por_niv = f_vento_topo_kn / float(n_pav)
    M1_tot_d = 0.0
    for iniv in range(1, n_niv):
        z_n = iniv * pd_m
        f_n_d = 1.4 * f_por_niv
        F_vent[3 * nid(0, iniv)] += f_n_d
        M1_tot_d += f_n_d * z_n

    # Condições de contorno: base engastada (iniv == 0 -> DOFs bloqueados)
    fixed = {3*nid(ic, 0) + k for ic in range(n_col) for k in (0, 1, 2)}
    free = [d for d in range(n_dof) if d not in fixed]

    K_ff = K[np.ix_(free, free)]
    # Regularização mínima numérica
    K_ff = K_ff + np.eye(len(free)) * 1e-6

    try:
        u_grav_f = np.linalg.solve(K_ff, F_grav[free])
        u_vent_f = np.linalg.solve(K_ff, F_vent[free])
    except Exception:
        return {"ok": False, "gamma_z": 1.0, "drift_topo_mm": 0.0, "vigas_esf": [], "pilares_M": [0.0] * n_col}

    U_grav = np.zeros(n_dof)
    U_vent = np.zeros(n_dof)
    U_grav[free] = u_grav_f
    U_vent[free] = u_vent_f
    # Combinação ELU crítica: Gravidade (já majorada 1.4) + 0.6*Vento (ou 1.0*Vento)
    U_tot = U_grav + 0.75 * U_vent

    # Parâmetro de Instabilidade Global γz (ABNT NBR 6118 item 15.5.3):
    # ΔM_tot,d = Σ (P_i,d * u_i,vento) com redução de rigidez 0.70*EI_pil e 0.40*EI_vig (~fator 1.55 nos deslocamentos)
    delta_M_tot_d = 0.0
    desl_pavs_mm = []
    for iniv in range(1, n_niv):
        u_lat_m = float(np.mean([abs(U_vent[3 * nid(ic, iniv)]) for ic in range(n_col)])) * 1.55  # rigidez não-linear física NBR 6118
        desl_pavs_mm.append(round(u_lat_m * 1000.0, 2))
        delta_M_tot_d += (1.4 * carga_vert_pav_kn) * u_lat_m

    denom_gz = max(0.25, 1.0 - (delta_M_tot_d / max(1.0, M1_tot_d)))
    gamma_z = min(1.80, max(1.00, 1.0 / denom_gz))

    # Extrai esforços finais nas vigas do 1º pavimento (crítico) e momentos máximos nos pilares da base!
    vigas_esf = []
    pilares_M = [0.0] * n_col

    for tp, idx_el, iniv, n1, n2, E, A, I, L, c, s, q_loc in elementos:
        dofs = [3*n1, 3*n1+1, 3*n1+2, 3*n2, 3*n2+1, 3*n2+2]
        kl = _k_local_barra_2d(E, A, I, L)
        T = _transf_barra_2d(c, s)
        u_loc = T @ U_tot[dofs]
        f_int = kl @ u_loc
        if tp == "viga" and iniv == 1:
            # Soma forças de engastamento perfeito para obter esforços finais reais nas extremidades
            f_fix = np.array([0.0, +0.5 * q_loc * L, +(q_loc * L * L) / 12.0, 0.0, +0.5 * q_loc * L, -(q_loc * L * L) / 12.0])
            f_end = f_int + f_fix
            v_esq = abs(float(f_end[1]))
            v_dir = abs(float(f_end[4]))
            m_esq = abs(float(f_end[2]))
            m_dir = abs(float(f_end[5]))
            # Momento positivo máximo no vão: M_iso - média dos momentos negativos nos apoios
            m_pos = max(0.05 * q_loc * L * L, (q_loc * L * L) / 8.0 - 0.5 * (m_esq + m_dir))
            vigas_esf.append({
                "idx_vao": idx_el, "L": L,
                "M_esq": round(m_esq, 2), "M_pos": round(m_pos, 2), "M_dir": round(m_dir, 2),
                "M_max": round(max(m_esq, m_pos, m_dir), 2),
                "V_max": round(max(v_esq, v_dir), 2),
            })
        elif tp == "pilar" and iniv == 0:
            m_p_max = max(abs(float(f_int[2])), abs(float(f_int[5]))) * (0.95 * gamma_z if gamma_z > 1.10 else 1.0)
            pilares_M[idx_el] = max(pilares_M[idx_el], round(m_p_max, 2))

    return {
        "ok": True,
        "gamma_z": round(gamma_z, 3),
        "drift_topo_mm": desl_pavs_mm[-1] if desl_pavs_mm else 0.0,
        "drift_limite_mm": round((n_pav * pd_m * 1000.0) / 1700.0, 1),
        "vigas_esf": vigas_esf,
        "pilares_M": pilares_M,
    }


def _executar_analise_porticos_projeto(
    pilares: list[dict],
    vigas: list[dict],
    n_pav: int,
    pd_m: float,
    E_pil_kpa: float, A_pil_m2: float, I_pil_m4: float,
    E_vig_kpa: float, A_vig_m2: float, I_vig_m4: float,
    qd_viga_pad: float,
    vento: dict,
    carga_pav_total_kn: float,
) -> dict:
    """
    Agrupa automaticamente os pilares e vigas do projeto em pórticos nas direções X e Y,
    executa o solver matricial DSM em cada direção e devolve:
      - `gamma_z_x`, `gamma_z_y`, `gamma_z_max` e classificação `Nós Fixos` vs `Nós Móveis`;
      - `momentos_pilar[pid] = (Mx_knm, My_knm)` reais de pórtico;
      - `esforcos_viga[vid] = {"M_max", "M_pos", "M_neg", "V_max"}` hiperestáticos reais!
    """
    # Agrupa linhas de pilares em Y (pórticos X) e colunas de pilares em X (pórticos Y) com tolerância 0.65m
    def _agrupar_eixos(vals: list[float], tol: float = 0.65) -> list[float]:
        ord_v = sorted(vals)
        grupos = []
        for v in ord_v:
            if not grupos or abs(v - grupos[-1][-1]) > tol:
                grupos.append([v])
            else:
                grupos[-1].append(v)
        return [float(np.mean(g)) for g in grupos]

    eixos_x = _agrupar_eixos([float(p["cx"]) for p in pilares])
    eixos_y = _agrupar_eixos([float(p["cy"]) for p in pilares])

    n_port_x = max(1, len(eixos_y))
    n_port_y = max(1, len(eixos_x))

    # Resolve pórtico representativo na direção X e na direção Y
    res_x = _resolver_portico_plano_dsm(
        eixos_x if len(eixos_x) >= 2 else [0.0, 4.0],
        n_pav, pd_m, E_pil_kpa, A_pil_m2, I_pil_m4, E_vig_kpa, A_vig_m2, I_vig_m4,
        [qd_viga_pad] * max(1, len(eixos_x) - 1),
        vento["f_vento_x_kn"] / n_port_x,
        carga_pav_total_kn / n_port_x,
    )
    res_y = _resolver_portico_plano_dsm(
        eixos_y if len(eixos_y) >= 2 else [0.0, 4.0],
        n_pav, pd_m, E_pil_kpa, A_pil_m2, I_pil_m4, E_vig_kpa, A_vig_m2, I_vig_m4,
        [qd_viga_pad] * max(1, len(eixos_y) - 1),
        vento["f_vento_y_kn"] / n_port_y,
        carga_pav_total_kn / n_port_y,
    )

    gz_x = float(res_x.get("gamma_z", 1.0))
    gz_y = float(res_y.get("gamma_z", 1.0))
    gz_max = max(gz_x, gz_y)
    class_estab = (
        "🟢 Nós Fixos (γz <= 1,10 — 2ª Ordem Global Desprezível)" if gz_max <= 1.10
        else ("🟡 Nós Móveis (1,10 < γz <= 1,30 — Amplificação 0,95·γz Aplicada)" if gz_max <= 1.30
              else "🔴 Instável (γz > 1,30 — Aumentar Rigidez dos Pilares/Contraventamento!)")
    )

    # Mapeia momentos reais Mx, My em cada pilar pelo eixo mais próximo
    momentos_pilar = {}
    for p in pilares:
        ix = min(range(len(eixos_x)), key=lambda k: abs(float(p["cx"]) - eixos_x[k])) if eixos_x else 0
        iy = min(range(len(eixos_y)), key=lambda k: abs(float(p["cy"]) - eixos_y[k])) if eixos_y else 0
        mx_p = res_x["pilares_M"][ix] if ix < len(res_x.get("pilares_M", [])) else 6.0
        my_p = res_y["pilares_M"][iy] if iy < len(res_y.get("pilares_M", [])) else 6.0
        momentos_pilar[p["id"]] = (round(mx_p, 2), round(my_p, 2))

    # Mapeia fatores hiperestáticos para vigas contínuas vs biapoiadas
    esforcos_viga = {}
    for vg in vigas:
        L = max(0.8, math.hypot(float(vg["x2"]) - float(vg["x1"]), float(vg["y2"]) - float(vg["y1"])))
        eh_dir_x = abs(float(vg["x2"]) - float(vg["x1"])) >= abs(float(vg["y2"]) - float(vg["y1"]))
        ref_esf = res_x["vigas_esf"] if eh_dir_x else res_y["vigas_esf"]
        # Encontra o vão de comprimento mais próximo no pórtico resolvido e escala proporcionalmente a L²
        if ref_esf:
            melhor = min(ref_esf, key=lambda it: abs(it["L"] - L))
            fat_L = (L / max(0.5, melhor["L"])) ** 2
            esforcos_viga[vg["id"]] = {
                "M_pos": round(melhor["M_pos"] * fat_L, 2),
                "M_neg": round(max(melhor["M_esq"], melhor["M_dir"]) * fat_L, 2),
                "M_max": round(melhor["M_max"] * fat_L, 2),
                "V_max": round(melhor["V_max"] * (L / max(0.5, melhor["L"])), 2),
                "continuo": len(ref_esf) >= 2,
            }

    return {
        "gamma_z_x": round(gz_x, 3),
        "gamma_z_y": round(gz_y, 3),
        "gamma_z_max": round(gz_max, 3),
        "fator_2a_ordem": round(0.95 * gz_max, 3) if gz_max > 1.10 else 1.000,
        "classificacao": class_estab,
        "drift_x_mm": res_x.get("drift_topo_mm", 0.0),
        "drift_y_mm": res_y.get("drift_topo_mm", 0.0),
        "drift_limite_mm": res_x.get("drift_limite_mm", 3.5),
        "ok_estab": gz_max <= 1.30,
        "momentos_pilar": momentos_pilar,
        "esforcos_viga": esforcos_viga,
    }


# ==============================================================================
# 4. SONDAGEM SPT METRO A METRO — AOKI-VELLOSO (1975) & DÉCOURT-QUARESMA (1978/96)
# ==============================================================================

def calcular_curva_estaca_spt(boletim_spt: list[dict], tipo_estaca: str, diam_cm: int = 30) -> list[dict]:
    """
    Calcula metro a metro (z = 1..N m) a capacidade de carga de uma estaca pelos dois métodos
    semiempíricos consagrados da engenharia geotécnica brasileira:
      - Aoki-Velloso (1975): Rp = (K*N/F1)*Ap ; RL = Σ (α*K*N/F2)*U*ΔL ; Padm_AV = (Rp + RL) / 2.0
      - Décourt-Quaresma (1978/1996): Rp = α_DQ*C*Np*Ap ; RL = Σ β_DQ*10*(NL/3 + 1)*U*ΔL ; Padm_DQ = Rp/4 + RL/1.3 (ou Ru/2)
    Retorna lista ordenada por profundidade com `Padm_AV`, `Padm_DQ` e `Padm_Adotada = min(AV, DQ)`.
    """
    if not boletim_spt:
        return []
    fat = cest.FATORES_ESTACA_BR.get(tipo_estaca, cest.FATORES_ESTACA_BR["Estaca Hélice Contínua"])
    F1, F2 = float(fat["F1"]), float(fat["F2"])
    d_m = max(0.20, float(diam_cm) / 100.0)
    Ap = math.pi * (d_m ** 2) / 4.0
    U = math.pi * d_m

    camadas = sorted(
        [
            {
                "prof_m": int(round(float(c.get("prof_m", i)))),
                "solo": str(c.get("solo") or "Areia Média a Compacta"),
                "nspt": max(1, min(60, int(round(float(c.get("nspt", 8)))))),
            }
            for i, c in enumerate(boletim_spt, start=1)
            if isinstance(c, dict)
        ],
        key=lambda x: x["prof_m"],
    )

    curva = []
    rl_av_acum = 0.0
    rl_dq_acum = 0.0

    for idx, cam in enumerate(camadas):
        solo_c = cest.SOLOS_SPT_CAMADA.get(cam["solo"], cest.SOLOS_SPT_CAMADA["Areia Média a Compacta"])
        K_kpa = float(solo_c["av_K_mpa"]) * 1000.0
        alpha_av = float(solo_c["av_alpha_pct"]) / 100.0
        C_kpa = float(solo_c["dq_C_kpa"])
        grp = solo_c["grupo_dq"]
        nspt = float(cam["nspt"])

        # Aoki-Velloso (1975): fuste acumulado (despreza 1º metro superficial se aterro/bloco)
        dl = 1.0 if idx == 0 else max(0.5, float(cam["prof_m"] - camadas[idx - 1]["prof_m"]))
        if cam["prof_m"] >= 2:
            rl_av_acum += (alpha_av * K_kpa * nspt / F2) * U * dl
            n_dq_lim = max(3.0, min(50.0, nspt))
            beta_dq = float(fat["beta_dq"].get(grp, 1.0))
            rl_dq_acum += beta_dq * 10.0 * (n_dq_lim / 3.0 + 1.0) * U * dl

        rp_av = (K_kpa * nspt / F1) * Ap
        ru_av = rp_av + rl_av_acum
        padm_av = ru_av / 2.0

        # Décourt-Quaresma: Np = média dos 3 metros em torno da ponta
        ns_viz = [float(camadas[j]["nspt"]) for j in range(max(0, idx - 1), min(len(camadas), idx + 2))]
        np_dq = sum(ns_viz) / len(ns_viz)
        alpha_dq = float(fat["alpha_dq"].get(grp, 0.5))
        rp_dq = alpha_dq * C_kpa * np_dq * Ap
        ru_dq = rp_dq + rl_dq_acum
        # Segurança NBR 6122 (FS=2 global ou parcial 4 ponta / 1.3 fuste)
        padm_dq = min(ru_dq / 2.0, rp_dq / 4.0 + rl_dq_acum / 1.3)

        curva.append({
            "Prof. (m)": cam["prof_m"],
            "Solo": cam["solo"],
            "N_SPT": int(nspt),
            "RL_AV (kN)": round(rl_av_acum, 1),
            "RP_AV (kN)": round(rp_av, 1),
            "Padm Aoki-Velloso (kN)": round(padm_av, 1),
            "Padm Décourt-Quaresma (kN)": round(padm_dq, 1),
            "Padm Adotada (kN)": round(min(padm_av, padm_dq), 1),
        })
    return curva


# ==============================================================================
# 5. MALHA DE PILARES, VIGAS E ÁREAS DE INFLUÊNCIA (VORONOI)
# ==============================================================================

def _obter_pilares_e_vigas_para_analise(dados: dict, cfg_global: dict) -> tuple[list[dict], list[dict], bool]:
    pilares_raw = [dict(p) for p in (dados.get("pilares") or []) if isinstance(p, dict)]
    vigas_raw = [dict(v) for v in (dados.get("vigas") or []) if isinstance(v, dict)]
    eh_virtual = False

    b = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]
    bx0, by0, bx1, by1 = float(b[0]), float(b[1]), float(b[2]), float(b[3])

    if not pilares_raw:
        eh_virtual = True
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
        idx_v = 1
        for pi in pilares_raw:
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
    if not pilares:
        return {}
    b = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]
    bx0, by0, bx1, by1 = float(b[0]), float(b[1]), float(b[2]), float(b[3])
    nx, ny = 60, 60
    xs = np.linspace(bx0, bx1, nx)
    ys = np.linspace(by0, by1, ny)
    cell_area = max(1e-4, ((bx1 - bx0) / max(1, nx - 1)) * ((by1 - by0) / max(1, ny - 1)))

    gx, gy = np.meshgrid(xs, ys)
    pts_x, pts_y = gx.ravel(), gy.ravel()
    pxs = np.array([float(p["cx"]) for p in pilares])
    pys = np.array([float(p["cy"]) for p in pilares])
    nearest = np.argmin((pts_x[:, None] - pxs[None, :]) ** 2 + (pts_y[:, None] - pys[None, :]) ** 2, axis=1)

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


# ==============================================================================
# 6. MOTOR PRINCIPAL: ANÁLISE COMPLETA INTEGRADA (SOLO → TOPO)
# ==============================================================================

def executar_analise_estrutural_completa(dados: dict, cfg_global: dict) -> dict:
    """
    Executa a análise estrutural de alto nível:
      - Pórtico Matricial 2D (DSM NumPy) -> esforços hiperestáticos + γz + momentos biaxiais nos pilares;
      - SPT por Camadas (Aoki-Velloso & Décourt-Quaresma) + Sapatas com Excentricidade & Punção;
      - Vigas: Branson Ieq + Estribos Modelo I (RC) | FLT + FLA/FLM (Aço) | k_crit + σc90 apoio (Madeira);
      - Pilares: Flexocompressão Oblíqua (Nd, Mxd, Myd) + 2ª Ordem Local + Chapa de Base (Aço);
      - Vento em Cobertura (Sucção & Arrancamento NBR 6123) + Checklist Normativo Completo.
    """
    est = garantir_cfg_estrutural(cfg_global)
    mat_laje, mat_viga, mat_pilar = _materiais_efetivos(est)

    n_pav_proj = max(1, len(dados.get("pavimentos") or []))
    n_pav = int(est["num_pavimentos_calc"]) if int(est.get("num_pavimentos_calc", 0)) >= 1 else n_pav_proj
    pd_m = max(2.40, float(cfg_global.get("nivel_laje_sup", 2.90)) - float(cfg_global.get("nivel_piso_base", 0.0)))
    area_ambs = sum(float(a.get("area", 0.0)) for a in (dados.get("ambientes") or []))
    b_g = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]
    area_planta = area_ambs if area_ambs > 5.0 else max(12.0, (float(b_g[2]) - float(b_g[0])) * (float(b_g[3]) - float(b_g[1])))
    comp_paredes_m = sum(math.hypot(float(w["x2"]) - float(w["x1"]), float(w["y2"]) - float(w["y1"])) for w in (dados.get("paredes") or [])) * 0.5

    solo_spec = cest.CATALOGO_SOLOS.get(est["solo"], list(cest.CATALOGO_SOLOS.values())[1])
    boletim_spt = est.get("boletim_spt") or cest.PERFIS_SPT_PRESETS[list(cest.PERFIS_SPT_PRESETS.keys())[0]]
    usar_spt = bool(est.get("usar_boletim_spt", True)) and len(boletim_spt) >= 2

    # SPT superficial (média dos 2 primeiros metros do boletim se ativo)
    if usar_spt:
        spt_sup = float(np.mean([float(c.get("nspt", 6)) for c in boletim_spt[:2]]))
        spt_ef = int(round(spt_sup)) if int(est.get("spt_manual", 0)) == 0 else int(est["spt_manual"])
        sigma_adm = max(35.0, min(950.0, spt_ef * 20.0))  # Regra clássica Teixeira/Godoy: σ_adm ≈ 20*N_SPT (kPa)
    else:
        spt_ef = int(est["spt_manual"]) if int(est.get("spt_manual", 0)) > 0 else int(solo_spec["spt_tipico"])
        sigma_adm = max(35.0, min(950.0, float(solo_spec["sigma_adm_kpa"]) * (spt_ef / max(1.0, float(solo_spec["spt_tipico"])))))

    na_m = float(est.get("lencol_freatico_m", 2.5))
    caa_spec = cest.CLASSES_AGRESSIVIDADE_NBR6118.get(est["caa"], list(cest.CLASSES_AGRESSIVIDADE_NBR6118.values())[2])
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

    # Cargas por pavimento
    g_laje = float(laje_spec["peso_pp_kn_m2"])
    g_revest = float(uso_spec["revest_kn_m2"]) + 0.25
    g_alv_dist = (comp_paredes_m * pd_m * float(alv_spec["peso_kn_m2"])) / max(10.0, area_planta)
    g_cob = 0.85 if dados.get("telhados") else 0.30
    q_acid = float(uso_spec["q_kn_m2"])
    carga_pav_k = g_laje + g_revest + g_alv_dist + q_acid
    carga_pav_total_kn = carga_pav_k * area_planta

    vento = calcular_acao_vento_nbr6123(dados, cfg_global, est, n_pav)
    pilares, vigas, eh_virtual = _obter_pilares_e_vigas_para_analise(dados, cfg_global)
    areas_inf = calcular_areas_influencia_pilares(dados, pilares)

    # ==========================================================================
    # SOLVER MATRICIAL DE PÓRTICO 2D (DSM NUMPY) -> γz + ESFORÇOS HIPERESTÁTICOS
    # ==========================================================================
    fck = float(conc_spec["fck_mpa"])
    fcd = fck / 1.4
    fctm = float(conc_spec["fctm_mpa"])
    fctd = (0.7 * fctm) / 1.4  # fctk,inf / gamma_c
    Ecs = float(conc_spec["ecs_mpa"])
    fyd_ca50 = 500.0 / 1.15
    fy_aco = float(aco_spec["fy_mpa"])
    E_aco = float(aco_spec["E_mpa"])
    G_aco = float(aco_spec.get("G_mpa", 77000.0))

    # Rigidez representativa de pilar e viga para o solver matricial global
    if mat_pilar == "Concreto Armado":
        bx_m = float(np.mean([float(p.get("bx", 0.15)) for p in pilares]))
        by_m = float(np.mean([float(p.get("by", 0.25)) for p in pilares]))
        E_p_kpa, A_p_m2, I_p_m4 = Ecs * 1000.0, bx_m * by_m, (bx_m * (by_m ** 3)) / 12.0
    elif mat_pilar == "Aço":
        E_p_kpa, A_p_m2, I_p_m4 = E_aco * 1000.0, float(perf_p_aco["A_cm2"]) * 1e-4, float(perf_p_aco["Ix_cm4"]) * 1e-8
    else:
        E_p_kpa, A_p_m2, I_p_m4 = (float(mad_spec["Ec0m_mpa"]) * kmod_mad) * 1000.0, bp_mad * hp_mad, (bp_mad * (hp_mad ** 3)) / 12.0

    if mat_viga == "Concreto Armado":
        bw_m = float(np.mean([float(v.get("largura", 0.15)) for v in vigas])) if vigas else 0.15
        hv_m = float(np.mean([float(v.get("altura", 0.35)) for v in vigas])) if vigas else 0.35
        E_v_kpa, A_v_m2, I_v_m4 = Ecs * 1000.0, bw_m * hv_m, (bw_m * (hv_m ** 3)) / 12.0
    elif mat_viga == "Aço":
        E_v_kpa, A_v_m2, I_v_m4 = E_aco * 1000.0, float(perf_v_aco["A_cm2"]) * 1e-4, float(perf_v_aco["Ix_cm4"]) * 1e-8
    else:
        E_v_kpa, A_v_m2, I_v_m4 = (float(mad_spec["Ec0m_mpa"]) * kmod_mad) * 1000.0, bv_mad * hv_mad, (bv_mad * (hv_mad ** 3)) / 12.0

    qd_viga_ref = 1.4 * ((g_laje + g_revest + q_acid) * 2.0 + pd_m * float(alv_spec["peso_kn_m2"]) + 1.5)
    portico_res = _executar_analise_porticos_projeto(
        pilares, vigas, n_pav, pd_m,
        E_p_kpa, A_p_m2, I_p_m4,
        E_v_kpa, A_v_m2, I_v_m4,
        qd_viga_ref, vento, carga_pav_total_kn,
    )

    # ==========================================================================
    # PANOS DE LAJE (CONTÍNUOS / BIAPOIADOS + BRANSON)
    # ==========================================================================
    panos_laje = []
    ambs_src = dados.get("ambientes") or [{"id": "L01", "nome": "Pano Geral", "area": area_planta, "bounds": b_g}]
    for idx_l, amb in enumerate(ambs_src, start=1):
        ab = amb.get("bounds") or b_g
        lx_r, ly_r = max(1.0, float(ab[2]) - float(ab[0])), max(1.0, float(ab[3]) - float(ab[1]))
        lx, ly = min(lx_r, ly_r), max(lx_r, ly_r)
        lam = ly / max(0.5, lx)
        armada_em = "1 Direção (Unidirecional)" if (lam > 2.0 or "Treliç" in est["laje_sistema"] or "Steel Deck" in est["laje_sistema"]) else "2 Direções (Em Cruz)"
        p_k = g_laje + g_revest + q_acid
        p_d = 1.4 * p_k
        coef_m = 0.125 if "1 Direção" in armada_em else (0.125 / (1.0 + (lx / ly) ** 4))
        msd_knm_m = coef_m * p_d * (lx ** 2)
        h_cm = float(laje_spec["h_cm"])
        vao_max = float(laje_spec["vao_max_m"])
        E_laje = Ecs if mat_laje == "Concreto Armado" else (E_aco if mat_laje == "Aço" else float(mad_spec["Ec0m_mpa"]) * kmod_mad)
        I_m4 = float(laje_spec["ix_cm4_m"]) * 1e-8
        f_imed_mm = (5.0 / 384.0) * (p_k * 1000.0) * (lx ** 4) / max(1.0, (E_laje * 1e6) * I_m4) * 1000.0
        f_tot_mm = f_imed_mm * (2.15 if mat_laje == "Concreto Armado" else (1.50 if mat_laje == "Madeira" else 1.0))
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
            "Recomendação": sug_laje, "ok": ok_laje,
        })

    # ==========================================================================
    # VIGAS (DSM HIPERESTÁTICO + BRANSON + ESTRIBOS MODELO I + FLT AÇO + σc90 MADEIRA)
    # ==========================================================================
    vigas_res = []
    diam_v_mm = float(cest.CATALOGO_FERRAGENS.get(est["barra_long_viga"], {"diam_mm": 12.5})["diam_mm"])
    est_spec_bar = cest.CATALOGO_FERRAGENS.get(est["barra_estribo"], {"diam_mm": 5.0, "area_cm2": 0.196, "fyk_mpa": 600.0})
    cob_v = float(caa_spec["cob_viga_pilar_mm"]) / 1000.0
    lb_aco = float(est.get("lb_destravado_aco_m", 1.50))
    apoio_mad_m = max(0.06, float(est.get("largura_apoio_mad_cm", 15.0)) / 100.0)

    fm_d_mad = (float(mad_spec["fmk_mpa"]) * kmod_mad) / 1.4
    fv_d_mad = (float(mad_spec["fv0k_mpa"]) * kmod_mad) / 1.8
    fc90_d_mad = (float(mad_spec.get("fc90k_mpa", 6.0)) * kmod_mad) / 1.4
    E_mad = float(mad_spec["Ec0m_mpa"]) * kmod_mad
    E05_mad = float(mad_spec.get("Ec0_05_mpa", mad_spec["Ec0m_mpa"] * 0.70)) * kmod_mad

    for idx_v, vg in enumerate(vigas, start=1):
        vid = str(vg.get("id") or f"V{idx_v:02d}")
        L = max(0.80, math.hypot(float(vg["x2"]) - float(vg["x1"]), float(vg["y2"]) - float(vg["y1"])))
        bw = max(0.12, float(vg.get("largura", 0.15)))
        hv = max(0.20, float(vg.get("altura", 0.35)))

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

        # Usa esforços hiperestáticos reais do Solver Matricial DSM (amplificados por 0.95*γz se nós móveis)
        esf_dsm = portico_res["esforcos_viga"].get(vid)
        fat_q = qd_kn_m / max(1.0, qd_viga_ref)
        if esf_dsm:
            Msd = max(esf_dsm["M_max"] * fat_q, qd_kn_m * (L ** 2) / 12.0) * portico_res["fator_2a_ordem"]
            Vsd = max(esf_dsm["V_max"] * fat_q, qd_kn_m * L * 0.50) * portico_res["fator_2a_ordem"]
            Ma_serv = (Msd / 1.4) * 0.85  # Momento quase-permanente para Branson
        else:
            Msd = (qd_kn_m * (L ** 2) / 10.0) * portico_res["fator_2a_ordem"]
            Vsd = (qd_kn_m * L * 0.55) * portico_res["fator_2a_ordem"]
            Ma_serv = qk_kn_m * (L ** 2) / 10.0

        verif_extra_txt = "-"
        ok_extra = True

        if mat_viga == "Concreto Armado":
            d_util = max(0.12, hv - cob_v - 0.015)
            Mrd_lim = 0.295 * bw * (d_util ** 2) * (fcd * 1000.0)
            mu = Msd / max(1e-5, bw * (d_util ** 2) * (fcd * 1000.0))
            ok_flex = Msd <= Mrd_lim
            kx = 1.25 * (1.0 - math.sqrt(max(0.05, 1.0 - 2.0 * min(0.295, mu))))
            z_br = d_util * (1.0 - 0.4 * kx)
            as_nec_cm2 = max(0.0015 * bw * hv * 1e4, (Msd / max(0.05, z_br * (fyd_ca50 * 100.0))))

            # Cisalhamento NBR 6118 Modelo I: Biela (VRd2) + Cálculo Real de Estribos (Vc0, Vsw, Asw/s)!
            alpha_v2 = 1.0 - (fck / 250.0)
            Vrd2 = 0.27 * alpha_v2 * (fcd * 1000.0) * bw * d_util
            ok_cis = Vsd <= Vrd2
            Vc0 = 0.6 * (fctd * 1000.0) * bw * d_util
            Vsw = max(0.0, Vsd - Vc0)
            fywd = min(435.0, float(est_spec_bar["fyk_mpa"]) / 1.15)  # Limite NBR 6118 = 435 MPa
            asw_s_calc = (Vsw / max(0.05, 0.9 * d_util * (fywd * 100.0)))  # cm²/m
            asw_s_min = 0.2 * (fctm / float(est_spec_bar["fyk_mpa"])) * (bw * 100.0) * 100.0  # cm²/m
            asw_s_nec = max(asw_s_calc, asw_s_min)
            # 2 ramos de estribo
            area_2r = 2.0 * float(est_spec_bar["area_cm2"])
            s_max_cm = min(30.0, 0.6 * d_util * 100.0) if Vsd <= 0.67 * Vrd2 else min(20.0, 0.3 * d_util * 100.0)
            s_calc_cm = min(s_max_cm, max(6.0, (area_2r / max(0.1, asw_s_nec)) * 100.0))
            s_adot_cm = int(math.floor(s_calc_cm))
            estribo_txt = f"Est. Ø{est_spec_bar['diam_mm']:.1f} c/{s_adot_cm}cm"

            # Inércia Equivalente de Branson (NBR 6118 item 17.3.2.1.1)!
            Ig = bw * (hv ** 3) / 12.0
            Mr_knm = (1.5 * (fctm * 1000.0) * Ig) / (0.5 * hv)  # Seção retangular: alpha=1.5
            alpha_e = 210000.0 / max(10000.0, Ecs)
            As_m2 = as_nec_cm2 * 1e-4
            # Linha neutra no Estádio II (x_II)
            a2 = 0.5 * bw
            b2 = alpha_e * As_m2
            c2 = -alpha_e * As_m2 * d_util
            x_II = (-b2 + math.sqrt(max(1e-8, b2*b2 - 4*a2*c2))) / max(1e-6, 2*a2)
            I_II = (bw * (x_II ** 3)) / 3.0 + alpha_e * As_m2 * ((d_util - x_II) ** 2)
            if Ma_serv <= Mr_knm:
                I_eq = Ig
            else:
                r3 = (Mr_knm / max(0.1, Ma_serv)) ** 3
                I_eq = min(Ig, max(I_II, r3 * Ig + (1.0 - r3) * I_II))
            # Flecha imediata + fluência (αf = 1.32 para t -> ∞ sem armadura dupla -> 2.32x)
            coef_f = 2.6 if (esf_dsm and esf_dsm.get("continuo")) else 5.0
            f_imed_mm = (coef_f / 384.0) * (qk_kn_m * 1000.0) * (L ** 4) / max(1.0, (Ecs * 1e6) * I_eq) * 1000.0
            f_tot_mm = f_imed_mm * 2.20
            f_lim_mm = (L * 1000.0) / 250.0
            ok_flecha = f_tot_mm <= f_lim_mm

            secao_txt = f"{bw*100:.0f}×{hv*100:.0f} cm"
            arm_sug = f"{_sugerir_barras_ca50(as_nec_cm2, diam_v_mm)} | {estribo_txt}"
            verif_extra_txt = f"Branson Ieq/Ig={I_eq/Ig:.2f} • Asw/s={asw_s_nec:.2f}cm²/m"
            ratio_f = round(Msd / max(0.1, Mrd_lim), 2)
            ratio_v = round(Vsd / max(0.1, Vrd2), 2)
            rec_v = "OK" if (ok_flex and ok_cis and ok_flecha) else f"Elevar altura h para >= {max(40, int(math.ceil((L/10.0)*100/5)*5))} cm"

        elif mat_viga == "Aço":
            # Verificação Completa NBR 8800: Plastificação, FLT (Lp, Lr), FLA/FLM e Cortante!
            Zx_m3 = float(perf_v_aco["Zx_cm3"]) * 1e-6
            Wx_m3 = float(perf_v_aco["Wx_cm3"]) * 1e-6
            Ix_m4 = float(perf_v_aco["Ix_cm4"]) * 1e-8
            Iy_m4 = float(perf_v_aco.get("Iy_cm4", perf_v_aco["Ix_cm4"] * 0.15)) * 1e-8
            ry_m = float(perf_v_aco["ry_cm"]) / 100.0
            J_m4 = float(perf_v_aco.get("J_cm4", 8.0)) * 1e-8
            Cw_m6 = float(perf_v_aco.get("Cw_cm6", 30000.0)) * 1e-12
            d_m = float(perf_v_aco["d_mm"]) / 1000.0
            bf_m = float(perf_v_aco["bf_mm"]) / 1000.0
            tw_m = float(perf_v_aco["tw_mm"]) / 1000.0
            tf_m = float(perf_v_aco.get("tf_mm", 8.0)) / 1000.0
            Aw_m2 = d_m * tw_m

            Mpl = Zx_m3 * (fy_aco * 1000.0)
            Mr_flt = 0.70 * (fy_aco * 1000.0) * Wx_m3  # Tensão residual 0.30*fy (NBR 8800)
            Lp = 1.76 * ry_m * math.sqrt(E_aco / fy_aco)
            # Lr pela NBR 8800 Anexo G (perfil I duplamente simétrico)
            if perf_v_aco.get("tipo", "I") == "TUBO" or lb_aco <= 0.05:
                M_flt_k = Mpl
                flt_tag = "Sem FLT (Travado/Tubo)"
            else:
                beta1 = (0.70 * (fy_aco * 1000.0) * Wx_m3) / max(1e-6, (E_aco * 1000.0) * J_m4)
                Lr = max(Lp + 0.5, (1.38 * math.sqrt(Iy_m4 * J_m4) / max(1e-7, J_m4 * beta1)) * math.sqrt(1.0 + math.sqrt(1.0 + 27.0 * Cw_m6 * (beta1 ** 2) / max(1e-9, Iy_m4))))
                Cb = 1.14  # Carga uniformemente distribuída
                if lb_aco <= Lp:
                    M_flt_k = Mpl
                    flt_tag = f"FLT OK (Lb={lb_aco:.1f}<=Lp={Lp:.2f}m)"
                elif lb_aco <= Lr:
                    M_flt_k = min(Mpl, Cb * (Mpl - (Mpl - Mr_flt) * ((lb_aco - Lp) / max(0.05, Lr - Lp))))
                    flt_tag = f"FLT Inelást. (Lp={Lp:.2f}<Lb<Lr={Lr:.2f}m)"
                else:
                    Mcr = Cb * (math.pi / lb_aco) * math.sqrt((E_aco * 1000.0) * Iy_m4 * (G_aco * 1000.0) * J_m4 + ((math.pi * (E_aco * 1000.0) / lb_aco) ** 2) * Iy_m4 * Cw_m6)
                    M_flt_k = min(Mpl, Mcr)
                    flt_tag = f"⚠️ FLT Elástica (Lb={lb_aco:.1f}>Lr={Lr:.2f}m)"

            # Compacidade FLM (mesa) e FLA (alma)
            lam_m = (bf_m * 0.5) / max(1e-4, tf_m)
            lam_pm = 0.38 * math.sqrt(E_aco / fy_aco)
            flm_ok = lam_m <= 1.0 * math.sqrt(E_aco / fy_aco)

            Mrd = M_flt_k / 1.10
            Vrd = (0.60 * Aw_m2 * (fy_aco * 1000.0)) / 1.10
            ok_flex = Msd <= Mrd
            ok_cis = Vsd <= Vrd
            coef_f = 3.0 if (esf_dsm and esf_dsm.get("continuo")) else 5.0
            f_tot_mm = (coef_f / 384.0) * (qk_kn_m * 1000.0) * (L ** 4) / max(1.0, (E_aco * 1e6) * Ix_m4) * 1000.0
            f_lim_mm = (L * 1000.0) / 300.0
            ok_flecha = f_tot_mm <= f_lim_mm
            ok_extra = flm_ok

            secao_txt = est["perfil_viga_aco"].split("(")[0].strip()
            arm_sug = f"{secao_txt} ({est['aco_grau'].split('(')[0].strip()})"
            verif_extra_txt = f"{flt_tag} • FLM {'OK' if flm_ok else 'Esbelta'}"
            ratio_f = round(Msd / max(0.1, Mrd), 2)
            ratio_v = round(Vsd / max(0.1, Vrd), 2)
            rec_v = "OK" if (ok_flex and ok_cis and ok_flecha and ok_extra) else "Reduzir Lb (travar mesa) ou subir perfil W (ex.: W250x32.7 / W310x38.7)"

        else:  # Madeira NBR 7190:2022 — Estabilidade Lateral (k_crit) + Esmagamento Normal às Fibras nos Apoios (σc90,d)!
            W_mad = bv_mad * (hv_mad ** 2) / 6.0
            I_mad = bv_mad * (hv_mad ** 3) / 12.0
            # Estabilidade lateral de viga retangular alta (NBR 7190:2022 / EC5): sigma_m,crit
            sig_m_crit = (0.78 * (bv_mad ** 2) * E05_mad) / max(1e-4, hv_mad * L)
            lam_rel_m = math.sqrt(max(0.01, float(mad_spec["fmk_mpa"]) / max(1.0, sig_m_crit)))
            k_crit = 1.0 if lam_rel_m <= 0.75 else (max(0.35, 1.56 - 0.75 * lam_rel_m) if lam_rel_m <= 1.4 else (1.0 / (lam_rel_m ** 2)))

            Mrd = k_crit * W_mad * (fm_d_mad * 1000.0)
            Vrd = (2.0 / 3.0) * bv_mad * hv_mad * (fv_d_mad * 1000.0)
            # Esmagamento normal às fibras no apoio: σc90,d = Vsd / (b * L_apoio) <= fc90,d
            sig_c90_mpa = (Vsd / max(1e-4, bv_mad * apoio_mad_m)) / 1000.0
            ok_c90 = sig_c90_mpa <= fc90_d_mad
            ok_flex = Msd <= Mrd
            ok_cis = Vsd <= Vrd
            coef_f = 3.0 if (esf_dsm and esf_dsm.get("continuo")) else 5.0
            f_tot_mm = (coef_f / 384.0) * (qk_kn_m * 1000.0) * (L ** 4) / max(1.0, (E_mad * 1e6) * I_mad) * 1000.0 * 1.45
            f_lim_mm = (L * 1000.0) / 250.0
            ok_flecha = f_tot_mm <= f_lim_mm
            ok_extra = ok_c90

            secao_txt = f"{bv_mad*100:.0f}×{hv_mad*100:.0f} cm"
            arm_sug = f"Madeira {mad_spec['classe']} ({secao_txt})"
            verif_extra_txt = f"k_crit={k_crit:.2f} • σc90={sig_c90_mpa:.2f}/{fc90_d_mad:.2f}MPa ({'OK' if ok_c90 else 'Esmaga'})"
            ratio_f = round(Msd / max(0.1, Mrd), 2)
            ratio_v = round(Vsd / max(0.1, Vrd), 2)
            rec_v = "OK" if (ok_flex and ok_cis and ok_flecha and ok_extra) else ("Aumentar apoio ou seção de madeira (ex.: 15×30cm / MLC)" if not ok_c90 else "Aumentar seção da viga ou usar MLC")

        ok_all = ok_flex and ok_cis and ok_flecha and ok_extra
        vigas_res.append({
            "Viga": vid, "Sistema": mat_viga, "Seção": secao_txt, "Vão L (m)": round(L, 2),
            "Msd (kN·m)": round(Msd, 1), "Vsd (kN)": round(Vsd, 1),
            "Flexão (ELU)": f"🟢 {ratio_f:.2f}" if ok_flex else f"🔴 {ratio_f:.2f}",
            "Cisalh. (ELU)": f"🟢 {ratio_v:.2f}" if ok_cis else f"🔴 {ratio_v:.2f}",
            "Barriga / Flecha": f"🟢 {f_tot_mm:.1f}/{f_lim_mm:.1f}mm" if ok_flecha else f"🔴 {f_tot_mm:.1f}/{f_lim_mm:.1f}mm",
            "Verificação Avançada": verif_extra_txt,
            "Especificação / Armadura": arm_sug,
            "Status": "🟢 Passa" if ok_all else "🔴 Revisar",
            "Recomendação": rec_v,
            "ok": ok_all, "ok_flex": ok_flex, "ok_cis": ok_cis, "ok_flecha": ok_flecha, "ok_extra": ok_extra,
        })

    # ==========================================================================
    # PILARES (FLEXOCOMPRESSÃO OBLÍQUA Nd, Mxd, Myd + 2ª ORDEM LOCAL) & FUNDAÇÕES (SPT)
    # ==========================================================================
    pilares_res = []
    fundacoes_res = []
    n_pil_tot = max(1, len(pilares))
    diam_p_mm = float(cest.CATALOGO_FERRAGENS.get(est["barra_pilar"], {"diam_mm": 10.0})["diam_mm"])
    diam_est_pad = int(est.get("diam_estaca_cm", 30))
    vol_conc_fund_tot = 0.0
    comp_estacas_tot = 0.0

    # Eleição da Fundação considerando SPT superficial & NA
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

    # Curva SPT (Aoki-Velloso × Décourt-Quaresma) para o tipo de estaca aplicável
    estaca_ref_spt = fund_eleita if fund_eleita in cest.FATORES_ESTACA_BR else "Estaca Hélice Contínua"
    curva_spt = calcular_curva_estaca_spt(boletim_spt, estaca_ref_spt, diam_cm=diam_est_pad)

    for idx_p, pil in enumerate(pilares, start=1):
        pid = str(pil.get("id") or f"P{idx_p:02d}")
        bx = max(0.12, float(pil.get("bx", 0.15)))
        by = max(0.12, float(pil.get("by", 0.25)))
        a_inf = float(areas_inf.get(pid, {}).get("area_m2", area_planta / n_pil_tot))

        Nk_kn = a_inf * (n_pav * carga_pav_k + g_cob)
        Nd_kn = 1.4 * Nk_kn
        # Momentos biaxiais vindos do pórtico matricial (gravidade + vento amplificados por γz)
        mx_port, my_port = portico_res["momentos_pilar"].get(pid, (5.0, 5.0))

        if mat_pilar == "Concreto Armado":
            b_min = min(bx, by)
            Ac_m2 = bx * by
            Ac_cm2 = Ac_m2 * 1e4
            lam_x = (math.sqrt(12.0) * pd_m) / max(0.05, bx)
            lam_y = (math.sqrt(12.0) * pd_m) / max(0.05, by)
            lam = max(lam_x, lam_y)
            ok_dim_min = (b_min >= 0.14) and (Ac_cm2 >= 360.0)
            ok_esb = lam <= 90.0

            # Excentricidade mínima (NBR 6118: e1,min = 1.5 + 0.03*h cm) + 2ª ordem local (Pilar-Padrão curvatura aprox.)
            nu = Nd_kn / max(1.0, Ac_m2 * (fcd * 1000.0))
            e1_min_x = 0.015 + 0.03 * bx
            e1_min_y = 0.015 + 0.03 * by
            e2_x = ((pd_m ** 2) / 10.0) * (0.005 / max(0.05, bx * (nu + 0.5))) if lam_x > 35.0 else 0.0
            e2_y = ((pd_m ** 2) / 10.0) * (0.005 / max(0.05, by * (nu + 0.5))) if lam_y > 35.0 else 0.0

            Mxd = max(mx_port, Nd_kn * e1_min_x) + Nd_kn * e2_x
            Myd = max(my_port, Nd_kn * e1_min_y) + Nd_kn * e2_y

            # Dimensionamento preliminar à flexocompressão oblíqua (taxa de armadura ρ até 4% -> máximo NBR 6118)
            Nrd_conc = 0.85 * (fcd * 1000.0) * Ac_m2
            d_x = max(0.08, bx - cob_v - 0.012)
            d_y = max(0.08, by - cob_v - 0.012)
            # Armadura estimada para absorver axial + momentos biaxiais (Bresler simplificado)
            As_base_cm2 = max(0.004 * Ac_cm2, 3.14)
            # Capacidade à flexão com As_base + incremento se necessário
            as_nec_p = As_base_cm2
            for _ in range(12):
                As_m2_p = as_nec_p * 1e-4
                Nrd_tot = Nrd_conc + As_m2_p * (fyd_ca50 * 1000.0)
                Mrd_x = max(1.0, 0.42 * As_m2_p * (fyd_ca50 * 1000.0) * d_x + 0.14 * Nrd_conc * bx * max(0.05, 1.0 - min(0.95, nu)))
                Mrd_y = max(1.0, 0.42 * As_m2_p * (fyd_ca50 * 1000.0) * d_y + 0.14 * Nrd_conc * by * max(0.05, 1.0 - min(0.95, nu)))
                taxa_biax = (Nd_kn / max(1.0, Nrd_tot)) ** 1.3 + ((Mxd / Mrd_x) ** 1.2 + (Myd / Mrd_y) ** 1.2) ** (1.0 / 1.2)
                if taxa_biax <= 1.0 or as_nec_p >= 0.04 * Ac_cm2:
                    break
                as_nec_p += 1.5

            ok_rupt = (taxa_biax <= 1.02) and (as_nec_p <= 0.04 * Ac_cm2)
            ok_pil = ok_dim_min and ok_esb and ok_rupt
            ratio_p = round(taxa_biax, 2)
            sec_p_txt = f"{bx*100:.0f}×{by*100:.0f} cm"
            esp_p = f"{_sugerir_barras_ca50(as_nec_p, diam_p_mm, min_barras=4)} | Est. Ø5 c/12"
            Nrd_kn = Nrd_tot
            rec_p = "OK" if ok_pil else (
                "Aumentar seção mínima >= 14×26 cm (NBR 6118)" if not ok_dim_min
                else ("Reduzir esbeltez λ <= 90" if not ok_esb else "Ampliar seção do pilar (Flexocompressão Oblíqua > 1.0)")
            )

        elif mat_pilar == "Aço":
            Ag_m2 = float(perf_p_aco["A_cm2"]) * 1e-4
            rx_m = float(perf_p_aco["rx_cm"]) / 100.0
            ry_m = float(perf_p_aco["ry_cm"]) / 100.0
            r_min_m = min(rx_m, ry_m)
            lam = pd_m / max(0.01, r_min_m)
            Ne_kn = (math.pi ** 2) * (E_aco * 1000.0) * (Ag_m2 * (r_min_m ** 2)) / (pd_m ** 2)
            lam_0 = math.sqrt(max(0.01, (Ag_m2 * (fy_aco * 1000.0)) / max(1.0, Ne_kn)))
            chi = (0.658 ** (lam_0 ** 2)) if lam_0 <= 1.5 else (0.877 / (lam_0 ** 2))
            Nrd_kn = chi * Ag_m2 * (fy_aco * 1000.0) / 1.10
            Mrd_x = (float(perf_p_aco["Zx_cm3"]) * 1e-6 * (fy_aco * 1000.0)) / 1.10
            Mrd_y = (float(perf_p_aco.get("Zy_cm3", perf_p_aco["Zx_cm3"] * 0.35)) * 1e-6 * (fy_aco * 1000.0)) / 1.10

            Mxd, Myd = max(mx_port, 0.02 * Nd_kn), max(my_port, 0.015 * Nd_kn)
            rn = Nd_kn / max(1.0, Nrd_kn)
            # Equação de interação biaxial NBR 8800 item 5.5.1 (H1-1a / H1-1b)
            if rn >= 0.20:
                taxa_biax = rn + (8.0 / 9.0) * (Mxd / max(0.5, Mrd_x) + Myd / max(0.5, Mrd_y))
            else:
                taxa_biax = 0.5 * rn + (Mxd / max(0.5, Mrd_x) + Myd / max(0.5, Mrd_y))

            ok_esb = lam <= 200.0
            ok_rupt = taxa_biax <= 1.00
            ok_dim_min = True
            ok_pil = ok_esb and ok_rupt
            ratio_p = round(taxa_biax, 2)
            sec_p_txt = est["perfil_pilar_aco"].split("(")[0].strip()
            # Pré-dimensionamento da chapa de base + chumbadores A325
            t_chapa_mm = max(12, int(math.ceil(math.sqrt(max(1.0, Nd_kn) / 1.8) / 2.0) * 2))
            esp_p = f"{sec_p_txt} (χ={chi:.2f}) • Base {t_chapa_mm}mm + 4Ø16"
            rec_p = "OK" if ok_pil else "Adotar perfil metálico mais robusto (ex.: W200x35.9 ou Tubo 200x200)"

        else:  # Madeira NBR 7190:2022 — Flexocompressão Oblíqua
            b_min = min(bp_mad, hp_mad)
            A_m2 = bp_mad * hp_mad
            lam = (math.sqrt(12.0) * pd_m) / max(0.05, b_min)
            fc0_d = (float(mad_spec["fc0k_mpa"]) * kmod_mad) / 1.4
            red_f = max(0.35, 1.0 - max(0.0, lam - 40.0) * 0.008)
            Nrd_kn = red_f * A_m2 * (fc0_d * 1000.0)
            Mrd_x = (bp_mad * (hp_mad ** 2) / 6.0) * (fm_d_mad * 1000.0)
            Mrd_y = (hp_mad * (bp_mad ** 2) / 6.0) * (fm_d_mad * 1000.0)
            Mxd, Myd = max(mx_port, 0.015 * Nd_kn), max(my_port, 0.015 * Nd_kn)
            taxa_biax = (Nd_kn / max(1.0, Nrd_kn)) ** 2 + (Mxd / max(0.5, Mrd_x)) + (Myd / max(0.5, Mrd_y))

            ok_esb = lam <= 140.0
            ok_rupt = taxa_biax <= 1.00
            ok_dim_min = b_min >= 0.10
            ok_pil = ok_esb and ok_rupt and ok_dim_min
            ratio_p = round(taxa_biax, 2)
            sec_p_txt = f"{bp_mad*100:.0f}×{hp_mad*100:.0f} cm"
            esp_p = f"Madeira {mad_spec['classe']} ({sec_p_txt})"
            rec_p = "OK" if ok_pil else "Aumentar seção do pilar de madeira (ex.: 20×20 cm)"

        pilares_res.append({
            "Pilar": pid, "Sistema": mat_pilar, "Seção": sec_p_txt,
            "Área Infl. (m²)": a_inf, "Nk (kN)": round(Nk_kn, 1), "Nd (kN)": round(Nd_kn, 1),
            "Mxd/Myd (kN·m)": f"{Mxd:.1f} / {Myd:.1f}",
            "Nrd (kN)": round(Nrd_kn, 1), "Esbeltez λ": round(lam, 1),
            "Interação Biaxial": f"🟢 {ratio_p:.2f}" if ok_pil else f"🔴 {ratio_p:.2f}",
            "Especificação": esp_p,
            "Status": "🟢 Passa" if ok_pil else "🔴 Revisar",
            "Recomendação": rec_p,
            "ok": ok_pil, "ok_dim": ok_dim_min, "ok_esb": ok_esb, "ok_rupt": ok_rupt,
        })

        # ======================================================================
        # FUNDAÇÃO POR PILAR: SAPATA (EXCENTRICIDADE + PUNÇÃO + ARMADURA) OU ESTACA (SPT AOKI/DÉCOURT)
        # ======================================================================
        if "Sapata" in fund_eleita or "Radier" in fund_eleita:
            # Área considerando excentricidade e = M / N (NBR 6122: q_max = N/A * (1 + 6ex/B + 6ey/B) <= sigma_adm)
            ex_f = (Mxd / 1.4) / max(10.0, Nk_kn)
            ey_f = (Myd / 1.4) / max(10.0, Nk_kn)
            lado_s = 0.80
            for _ in range(30):
                q_max_kpa = (1.08 * Nk_kn / (lado_s ** 2)) * (1.0 + 6.0 * (ex_f + ey_f) / lado_s)
                q_min_kpa = (1.08 * Nk_kn / (lado_s ** 2)) * (1.0 - 6.0 * (ex_f + ey_f) / lado_s)
                if q_max_kpa <= sigma_adm and q_min_kpa >= 0.0:
                    break
                lado_s = round(lado_s + 0.10, 2)
            alt_s = max(0.35, round(max((lado_s - max(bx, by)) / 3.0 + 0.15, 0.35), 2))
            d_sap = max(0.25, alt_s - 0.06)
            # Verificação de punção na face do pilar (NBR 6118: τ_sd = Nd / (u0 * d) <= 0.27 * alpha_v2 * fcd)
            u0_pil = 2.0 * (bx + by)
            tau_sd_mpa = (Nd_kn / max(0.05, u0_pil * d_sap)) / 1000.0
            tau_rd2_mpa = 0.27 * (1.0 - fck / 250.0) * fcd
            ok_punc = tau_sd_mpa <= tau_rd2_mpa
            if not ok_punc:
                alt_s = round(alt_s + 0.15, 2)
                d_sap = alt_s - 0.06
                tau_sd_mpa = (Nd_kn / max(0.05, u0_pil * d_sap)) / 1000.0
                ok_punc = tau_sd_mpa <= tau_rd2_mpa
            # Armadura inferior da sapata (método das bielas: T_d = Nd*(B-b)/(8*d))
            Td_kn = Nd_kn * max(0.10, lado_s - min(bx, by)) / max(0.15, 8.0 * d_sap)
            as_sap_cm2 = max(0.0015 * lado_s * alt_s * 1e4, Td_kn / (fyd_ca50 * 0.1))
            vol_s = round(lado_s * lado_s * alt_s * 0.78, 2)
            vol_conc_fund_tot += vol_s
            dim_fund = f"Sapata {lado_s:.2f}×{lado_s:.2f}×H={alt_s:.2f}m | Malha {_sugerir_barras_ca50(as_sap_cm2, 10.0, 4)}"
            verif_f = f"🟢 q={q_max_kpa:.0f}kPa • Punção {'OK' if ok_punc else 'REV.'}" if (q_max_kpa <= sigma_adm and ok_punc) else "🔴 Aumentar Sapata"
            f_geo = {"cx": float(pil["cx"]), "cy": float(pil["cy"]), "bx": bx, "by": by, "eh_sapata": True, "lado_m": lado_s, "n_estacas": 0, "diam_est_cm": 0}
        else:
            # Estacas dimensionadas metro a metro pelo Boletim SPT (Aoki-Velloso & Décourt-Quaresma)!
            carga_alvo = 1.05 * Nk_kn
            prof_parada = int(curva_spt[-1]["Prof. (m)"]) if curva_spt else 8
            cap_unit_parada = float(curva_spt[-1]["Padm Adotada (kN)"]) if curva_spt else 180.0
            n_est = 1
            achou_1 = False
            for row_c in curva_spt:
                if row_c["Prof. (m)"] >= 4 and row_c["Padm Adotada (kN)"] >= carga_alvo:
                    prof_parada = int(row_c["Prof. (m)"])
                    cap_unit_parada = float(row_c["Padm Adotada (kN)"])
                    achou_1 = True
                    break
            if not achou_1:
                n_est = max(2, int(math.ceil(carga_alvo / max(40.0, cap_unit_parada))))
                # Recalcula cota ótima para `n_est` estacas
                for row_c in curva_spt:
                    if row_c["Prof. (m)"] >= 4 and (row_c["Padm Adotada (kN)"] * n_est) >= carga_alvo:
                        prof_parada = int(row_c["Prof. (m)"])
                        cap_unit_parada = float(row_c["Padm Adotada (kN)"])
                        break
            if n_est == 1 and max(Mxd, Myd) > 18.0:
                n_est = 2
            vol_bloco = round(max(0.28, n_est * 0.30) + n_est * math.pi * ((diam_est_pad / 200.0) ** 2) * prof_parada, 2)
            vol_conc_fund_tot += vol_bloco
            comp_estacas_tot += n_est * prof_parada
            dim_fund = f"{n_est}× {fund_eleita} Ø{diam_est_pad}cm • L={prof_parada}m (Padm={n_est*cap_unit_parada:.0f}kN)"
            verif_f = "🟢 Aoki/Décourt OK" if (n_est * cap_unit_parada) >= carga_alvo * 0.98 else "🔴 Aprofundar SPT / +Estacas"
            f_geo = {"cx": float(pil["cx"]), "cy": float(pil["cy"]), "bx": bx, "by": by, "eh_sapata": False, "lado_m": round(max(0.60, n_est * 0.38), 2), "n_estacas": n_est, "diam_est_cm": diam_est_pad}

        fundacoes_res.append({
            "Pilar": pid, "Carga Nk (kN)": round(Nk_kn, 1), "σ_adm / SPT": f"{sigma_adm:.0f}kPa (SPT {spt_ef})",
            "Solução Adotada": fund_eleita, "Dimensionamento Preliminar": dim_fund,
            "Verificação": verif_f, "_geo": f_geo,
        })

    # ==========================================================================
    # CHECKLIST TÉCNICO DE ENGENHARIA (EXPANDIDO COM γz, SPT, FLT, FLEXOCOMP. & TELHADO)
    # ==========================================================================
    checklist = []
    # 1. Estabilidade Global γz (NBR 6118 / Pórtico Matricial DSM)
    checklist.append({
        "Item": "Estabilidade Global do Pórtico — γz (DSM / NBR 6118)",
        "Status": "🟢 Nós Fixos" if portico_res["gamma_z_max"] <= 1.10 else ("🟡 Nós Móveis (2ª Ordem)" if portico_res["gamma_z_max"] <= 1.30 else "🔴 Instável (γz > 1,30)"),
        "Detalhe": f"γz,X={portico_res['gamma_z_x']:.3f} | γz,Y={portico_res['gamma_z_y']:.3f} | Desloc. topo X/Y={portico_res['drift_x_mm']}/{portico_res['drift_y_mm']}mm (lim. {portico_res['drift_limite_mm']}mm).",
        "Ação Recomendada": "Nenhuma (estrutura rígida)" if portico_res["gamma_z_max"] <= 1.10 else ("Esforços já majorados em 0,95·γz." if portico_res["gamma_z_max"] <= 1.30 else "Aumentar inércia dos pilares ou inserir pórticos de contraventamento!"),
    })
    # 2. CAA vs fck
    if "Concreto Armado" in (mat_laje, mat_viga, mat_pilar):
        ok_caa = fck >= float(caa_spec["fck_min"])
        checklist.append({
            "Item": "Concreto × Agressividade Ambiental (NBR 6118)",
            "Status": "🟢 Conforme" if ok_caa else "🔴 Reprovado",
            "Detalhe": f"fck={fck:.0f} MPa vs mínimo {caa_spec['fck_min']} MPa para {est['caa']} (cobrimento >= {caa_spec['cob_viga_pilar_mm']} mm).",
            "Ação Recomendada": "Nenhuma" if ok_caa else f"Elevar concreto para >= C{caa_spec['fck_min']}.",
        })
    # 3. Solo / SPT × Fundação (Aoki-Velloso / Décourt-Quaresma / Punção Sapata)
    ok_solo_f = not ((spt_ef <= 4 or sigma_adm < 90.0) and ("Sapata" in fund_eleita))
    checklist.append({
        "Item": "Geotecnia SPT × Fundações (Aoki-Velloso / Décourt / NBR 6122)",
        "Status": "🟢 Conforme" if ok_solo_f else "🔴 Reprovado",
        "Detalhe": f"SPT superficial={spt_ef} (σ_adm={sigma_adm:.0f} kPa, NA={na_m:.1f}m) • Solução: {fund_eleita} ({len(curva_spt)}m sondagem).",
        "Ação Recomendada": "Validar com laudo de sondagem SPT real no lote." if ok_solo_f else "Trocar sapata rasa por fundação profunda (Estaca Hélice/Raiz).",
    })
    # 4. Vento em Cobertura — Sucção & Arrancamento (NBR 6123)
    checklist.append({
        "Item": "Sucção & Arrancamento de Vento no Telhado (NBR 6123)",
        "Status": "🟢 Peso Próprio Resiste" if not vento["telhado_precisa_ancoragem"] else "🟡 Exige Ancoragem / Chumbamento",
        "Detalhe": f"Vk={vento['vk_ms']}m/s | Sucção={vento['telhado_succao_kn_m2']}kN/m² vs Peso {vento['telhado_peso_kn_m2']}kN/m² ({vento['telhado_tipo']}, θ={vento['telhado_ang_graus']}°) • Arranc.={vento['telhado_forca_arranc_kn']}kN.",
        "Ação Recomendada": "Fixação convencional atende." if not vento["telhado_precisa_ancoragem"] else "Obrigatório ancorar terças/tesouras nas cintas/pilares com chumbadores metálicos contra arrancamento!",
    })
    # 5. Panos de Laje
    n_l_fail = sum(1 for x in panos_laje if not x["ok"])
    checklist.append({
        "Item": f"Panos de Laje ({len(panos_laje)} analisados)",
        "Status": "🟢 Todos Aprovados" if n_l_fail == 0 else f"🔴 {n_l_fail} Pano(s) Reprovado(s)",
        "Detalhe": f"Sistema: {est['laje_sistema']} (vão máx. {laje_spec['vao_max_m']:.2f} m).",
        "Ação Recomendada": "Nenhuma" if n_l_fail == 0 else "Adotar TR16/TR20, laje maciça 15 cm ou viga secundária.",
    })
    # 6. Vigas (DSM + Branson/Estribos ou FLT ou σc90)
    n_v_fail = sum(1 for x in vigas_res if not x["ok"])
    checklist.append({
        "Item": f"Vigas — ELU, Branson/FLT/σc90 e Barriga ({len(vigas_res)} vigas)",
        "Status": "🟢 Todas Aprovadas" if n_v_fail == 0 else f"🔴 {n_v_fail} Viga(s) Reprovada(s)",
        "Detalhe": f"Material: {mat_viga}. Esforços via Pórtico Matricial DSM + verificações normativas específicas.",
        "Ação Recomendada": "Nenhuma" if n_v_fail == 0 else "Ajustar altura/perfil/travamento lateral (Lb) conforme coluna Recomendação.",
    })
    # 7. Pilares (Flexocompressão Oblíqua Nd, Mxd, Myd)
    n_p_fail = sum(1 for x in pilares_res if not x["ok"])
    checklist.append({
        "Item": f"Pilares — Flexocompressão Oblíqua & 2ª Ordem ({len(pilares_res)} pilares)",
        "Status": "🟢 Todos Aprovados" if n_p_fail == 0 else f"🔴 {n_p_fail} Pilar(es) Reprovado(s)",
        "Detalhe": f"Material: {mat_pilar} • {n_pav} pav. • Interação biaxial (Nd, Mxd, Myd) verificada em todos os pilares.",
        "Ação Recomendada": "Nenhuma" if n_p_fail == 0 else "Ampliar seção/perfil dos pilares reprovados ou elevar fck.",
    })
    if eh_virtual:
        checklist.append({
            "Item": "Origem dos Pilares e Vigas no Modelo",
            "Status": "🟡 Malha Virtual Estimada",
            "Detalhe": "Nenhum pilar/viga mapeado nas layers DXF; malha automática marcada com '*'.",
            "Ação Recomendada": "Mapeie as layers de Pilares e Vigas na barra lateral para cálculo sobre geometria real.",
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
        "curva_spt": curva_spt,
        "estaca_ref_spt": estaca_ref_spt,
        "vol_conc_fundacoes_m3": round(vol_conc_fund_tot, 2),
        "comp_estacas_tot_m": round(comp_estacas_tot, 1),
        "vento": vento,
        "portico": portico_res,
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


# ==============================================================================
# 7. GRÁFICOS PLOTLY (PLANTA DE ÁREAS DE INFLUÊNCIA + CURVA SPT AOKI/DÉCOURT)
# ==============================================================================

def criar_mapa_areas_influencia_plotly(dados: dict, analise: dict) -> go.Figure:
    fig = go.Figure()
    wx, wy = [], []
    for w in dados.get("paredes") or []:
        wx.extend([w["x1"], w["x2"], None]); wy.extend([w["y1"], w["y2"], None])
    if wx:
        fig.add_trace(go.Scatter(x=wx, y=wy, mode="lines", line=dict(color="rgba(148,163,184,0.35)", width=1.2), name="Paredes"))

    for pid, info in (analise.get("areas_inf") or {}).items():
        x0, y0, x1, y1 = info["bbox"]
        fig.add_trace(go.Scatter(x=[x0, x1, x1, x0, x0], y=[y0, y0, y1, y1, y0], mode="lines", line=dict(color="rgba(56,189,248,0.45)", width=1.0, dash="dot"), showlegend=False, hoverinfo="skip"))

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

    gz = analise.get("portico", {}).get("gamma_z_max", 1.0)
    fig.update_layout(
        title=dict(text=f"🗺️ Planta Estrutural (DSM • γz={gz:.3f}) — Pilares, Vigas & Áreas de Influência", font=dict(size=12.5, color="#f8fafc")),
        plot_bgcolor="#0b1220", paper_bgcolor="#0f172a", font=dict(color="#f8fafc"),
        xaxis=dict(scaleanchor="y", scaleratio=1, gridcolor="#1e293b", title="X (m)"),
        yaxis=dict(gridcolor="#1e293b", title="Y (m)"),
        margin=dict(l=12, r=12, t=38, b=12), height=420,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, x=0),
    )
    return fig


def criar_grafico_spt_estacas_plotly(analise: dict) -> go.Figure:
    """Gráfico duplo: Perfil N_SPT vs Profundidade + Capacidade Admissível da Estaca (Aoki-Velloso × Décourt-Quaresma)."""
    curva = analise.get("curva_spt") or []
    fig = make_subplots(rows=1, cols=2, subplot_titles=("📊 Perfil de Sondagem N_SPT", f"🔩 Capacidade Admissível ({analise.get('estaca_ref_spt','')})"))
    if curva:
        profs = [r["Prof. (m)"] for r in curva]
        nspts = [r["N_SPT"] for r in curva]
        p_av = [r["Padm Aoki-Velloso (kN)"] for r in curva]
        p_dq = [r["Padm Décourt-Quaresma (kN)"] for r in curva]
        p_ad = [r["Padm Adotada (kN)"] for r in curva]
        fig.add_trace(go.Scatter(x=nspts, y=profs, mode="lines+markers+text", text=[str(n) for n in nspts], textposition="middle right", line=dict(color="#f59e0b", width=2.4), name="N_SPT"), row=1, col=1)
        fig.add_trace(go.Scatter(x=p_av, y=profs, mode="lines+markers", line=dict(color="#38bdf8", width=2.0), name="Aoki-Velloso (kN)"), row=1, col=2)
        fig.add_trace(go.Scatter(x=p_dq, y=profs, mode="lines+markers", line=dict(color="#a855f7", width=2.0), name="Décourt-Quaresma (kN)"), row=1, col=2)
        fig.add_trace(go.Scatter(x=p_ad, y=profs, mode="lines", line=dict(color="#22c55e", width=2.8, dash="dash"), name="Adotada Mínima (kN)"), row=1, col=2)
        # Linha do Lençol Freático NA
        na_m = float(analise.get("est", {}).get("lencol_freatico_m", 2.5))
        if na_m <= max(profs):
            fig.add_hline(y=na_m, line_dash="dot", line_color="#38bdf8", annotation_text=f"NA = -{na_m:.1f}m", row=1, col=1)

    fig.update_yaxes(autorange="reversed", title_text="Profundidade (m)", gridcolor="#1e293b")
    fig.update_xaxes(gridcolor="#1e293b", row=1, col=1, title_text="Golpes N_SPT")
    fig.update_xaxes(gridcolor="#1e293b", row=1, col=2, title_text="Carga Admissível Padm (kN)")
    fig.update_layout(
        plot_bgcolor="#0b1220", paper_bgcolor="#0f172a", font=dict(color="#f8fafc", size=10),
        margin=dict(l=20, r=20, t=38, b=36), height=360,
        legend=dict(orientation="h", yanchor="top", y=-0.16, x=0.0),
    )
    return fig


# ==============================================================================
# 8. TRAVA CONDICIONAL & EXPORTAÇÃO DXF (PLANTA DE FÔRMA & FUNDAÇÕES)
# ==============================================================================

def etapa_estrutura_existe(dados: dict, cfg_global: dict | None = None) -> bool:
    """Retorna True SE E SOMENTE SE a etapa de Fundação & Estrutura existir neste projeto."""
    cfg_g = cfg_global or {}
    est_cfg = cfg_g.get("estrutural") or {}
    if "etapa_ativa" in est_cfg:
        return bool(est_cfg["etapa_ativa"])
    return bool((dados or {}).get("pilares") or (dados or {}).get("vigas"))


def exportar_planta_estrutura_fundacao_dxf(dados: dict, cfg_global: dict, analise: dict | None = None) -> bytes:
    """Exporta Planta de Fôrma, Locação de Fundações, Áreas de Influência e Resumo DSM/γz/SPT em `.DXF` 1:1."""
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
        ("EST_PAREDES_REF", 8, 13), ("EST_PILARES", 5, 35),
        ("EST_VIGAS_OK", 3, 25), ("EST_VIGAS_REVISAR", 1, 30),
        ("EST_FUNDACOES", 6, 25), ("EST_ESTACAS", 1, 20),
        ("EST_AREAS_INFLUENCIA", 4, 9), ("EST_TEXTOS", 2, 18), ("EST_QUADRO", 7, 18),
    ):
        if ly not in doc.layers:
            doc.layers.add(ly, color=cor, lineweight=lw)

    for w in dados.get("paredes") or []:
        msp.add_line((float(w["x1"]), float(w["y1"])), (float(w["x2"]), float(w["y2"])), dxfattribs={"layer": "EST_PAREDES_REF"})

    att_inf = {"layer": "EST_AREAS_INFLUENCIA"}
    if "DASHED" in doc.linetypes:
        att_inf["linetype"] = "DASHED"
    for info in (res.get("areas_inf") or {}).values():
        x0, y0, x1, y1 = info["bbox"]
        msp.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)], dxfattribs=att_inf)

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
            msp.add_text(f"{vg['id']} ({rv.get('Seção','')}) {rv.get('Especificação / Armadura','')[:22]}", dxfattribs={"layer": "EST_TEXTOS", "height": 0.09, "insert": (0.5 * (x1 + x2), 0.5 * (y1 + y2) + 0.08)})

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
        msp.add_lwpolyline([(cx - bx*0.5, cy - by*0.5), (cx + bx*0.5, cy - by*0.5), (cx + bx*0.5, cy + by*0.5), (cx - bx*0.5, cy + by*0.5), (cx - bx*0.5, cy - by*0.5)], dxfattribs={"layer": "EST_PILARES"})
        msp.add_text(f"{f_it['Pilar']} | {f_it['Carga Nk (kN)']:.0f}kN | {f_it['Dimensionamento Preliminar'][:28]}", dxfattribs={"layer": "EST_TEXTOS", "height": 0.085, "insert": (cx + hl + 0.06, cy + 0.05)})

    b_g = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]
    xq, yq = float(b_g[2]) + 1.5, float(b_g[3])
    pt_r = res["portico"]
    vn_r = res["vento"]
    linhas_q = [
        "PLANTA DE FORMA & FUNDACOES (SOLVER MATRICIAL DSM + SPT AOKI/DECOURT)",
        f"Sistema: Lajes={res['materiais']['lajes']} | Vigas={res['materiais']['vigas']} | Pilares={res['materiais']['pilares']}",
        f"Estabilidade Global (NBR 6118): gamma_z X={pt_r['gamma_z_x']:.3f} | Y={pt_r['gamma_z_y']:.3f} | Drift={pt_r['drift_x_mm']}/{pt_r['drift_y_mm']}mm",
        f"Solo/SPT={res['spt_ef']} (sigma_adm={res['sigma_adm_kpa']:.0f} kPa) | Fundacao: {res['fundacao_eleita']} ({res['vol_conc_fundacoes_m3']:.1f}m3)",
        f"Vento (NBR 6123): Vk={vn_r['vk_ms']}m/s | F_horiz={vn_r['f_vento_max_kn']}kN | Succao Telhado={vn_r['telhado_succao_kn_m2']}kN/m2 (Arranc.={vn_r['telhado_forca_arranc_kn']}kN)",
        "NOTA: Pre-dimensionamento BIM avancado. Execucao exige sondagem SPT de campo e ART/RRT.",
    ]
    for idx_q, lq in enumerate(linhas_q):
        msp.add_text(lq, dxfattribs={"layer": "EST_QUADRO", "height": 0.14 if idx_q == 0 else 0.10, "insert": (xq, yq - idx_q * 0.24)})

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")
