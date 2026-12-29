"""
Motor de Cargas de Tomadas (ABNT NBR 14136), Observações/Pontos de Apoio e
Conferência Integral de Circuitos, Cabos e Disjuntores (ABNT NBR 5410).

Atende:
- Capacidade real das tomadas por Tensão × Corrente (10A / 20A):
  * 110 V / 10 A -> 1.100 W nominais | ~880 W uso contínuo (80%)
  * 127 V / 10 A -> 1.270 W nominais | ~1.016 W uso contínuo (80%)
  * 110 V / 20 A -> 2.200 W nominais | ~1.760 W uso contínuo (80%)
  * 127 V / 20 A -> 2.540 W nominais | ~2.032 W uso contínuo (80%)
  * 220 V / 10 A -> 2.200 W nominais | ~1.760 W uso contínuo (80%)
  * 220 V / 20 A -> 4.400 W nominais | ~3.520 W uso contínuo (80%)
- Correlação Tipo de Tomada × Diâmetro/Seção do Cabo (mm²) × Disjuntor DIN (A) (NBR 5410 Tab. 36 B1 PVC 70°C);
- Conferência do circuito completo (total de tomadas 10A/20A + iluminações + AC no mesmo circuito),
  verificando sobrecarga simultânea, aquecimento de cabos (Ib <= In <= Iz'), queda de tensão (<= 4%)
  e atualização automática dos disjuntores no Quadro de Luz.
"""

import math
import re


CRITERIOS_CARGA_TOMADA = {
    "continuo_80": "Uso Contínuo 80% Recomendado (127V/10A=1.016W • 20A=2.032W • 220V/10A=1.760W • 20A=3.520W)",
    "nominal_100": "Capacidade Nominal 100% da Tomada (127V/10A=1.270W • 20A=2.540W • 220V/10A=2.200W • 20A=4.400W)",
    "nbr_minimo": "Previsão Mínima NBR 5410 (100 VA áreas secas / 600 VA molhadas)",
}

OPCOES_CRITERIO_CARGA_LABELS = list(CRITERIOS_CARGA_TOMADA.values())
LABEL_PARA_CRITERIO = {v: k for k, v in CRITERIOS_CARGA_TOMADA.items()}

# Tabela NBR 14136: (tensao_v, corrente_a) -> (nominal_w, continuo_80_w)
TABELA_CAPACIDADE_TOMADAS = {
    (110, 10): (1100.0, 880.0),
    (127, 10): (1270.0, 1016.0),
    (110, 20): (2200.0, 1760.0),
    (127, 20): (2540.0, 2032.0),
    (220, 10): (2200.0, 1760.0),
    (220, 20): (4400.0, 3520.0),
    (380, 10): (3800.0, 3040.0),
    (380, 20): (7600.0, 6080.0),
}

# NBR 5410 Tabela 36 — Método de referência B1 (eletroduto embutido em alvenaria), Cobre PVC 70°C
AMPACIDADE_B1_2C = {
    1.5: 17.5,
    2.5: 24.0,
    4.0: 32.0,
    6.0: 41.0,
    10.0: 57.0,
    16.0: 76.0,
    25.0: 101.0,
    35.0: 125.0,
    50.0: 151.0,
}

AMPACIDADE_B1_3C = {
    1.5: 15.5,
    2.5: 21.0,
    4.0: 28.0,
    6.0: 36.0,
    10.0: 50.0,
    16.0: 68.0,
    25.0: 89.0,
    35.0: 110.0,
    50.0: 134.0,
}

SECOES_CABO_MM2 = [1.5, 2.5, 4.0, 6.0, 10.0, 16.0, 25.0, 35.0, 50.0]
DISJUNTORES_DIN_A = [10, 16, 20, 25, 32, 40, 50, 63, 70, 80, 100, 125]
QUADROS_DIN_COMERCIAIS = [8, 12, 16, 18, 24, 30, 36, 48, 60]

DIAMETRO_EXT_CABO_MM = {
    1.5: 3.0,
    2.5: 3.6,
    4.0: 4.2,
    6.0: 4.8,
    10.0: 6.2,
    16.0: 7.4,
    25.0: 9.2,
    35.0: 10.6,
    50.0: 12.6,
}

ELETRODUTOS_MM = [20, 25, 32, 40, 50]


def obter_criterio_carga_tomada(cfg_global: dict) -> str:
    ce = cfg_global.setdefault("eletrica_nbr5410", {})
    crit = str(ce.get("criterio_carga_tomada") or "continuo_80")
    if crit not in CRITERIOS_CARGA_TOMADA:
        crit = "continuo_80"
    ce["criterio_carga_tomada"] = crit
    return crit


def calcular_capacidade_tomada(tensao_v: int, corrente_a: int = 10) -> dict:
    """Retorna potência nominal (V*I), uso contínuo recomendado (80%), cabo mínimo e disjuntor de referência."""
    v = int(tensao_v or 127)
    i = 20 if int(corrente_a or 10) >= 20 else 10
    if (v, i) in TABELA_CAPACIDADE_TOMADAS:
        p_nom, p_cont = TABELA_CAPACIDADE_TOMADAS[(v, i)]
    else:
        p_nom = round(float(v * i), 1)
        p_cont = round(p_nom * 0.80, 1)

    cabo_min = 2.5 if i == 10 else 4.0
    disj_max = 16 if i == 10 else 20
    return {
        "tensao_v": v,
        "corrente_a": i,
        "pot_nominal_w": p_nom,
        "pot_continua_w": p_cont,
        "cabo_min_mm2": cabo_min,
        "cabo_min_isolado_mm2": 2.5,
        "disjuntor_ref_a": disj_max,
    }


def eh_equipamento_tug(equipamento: str) -> bool:
    eu = str(equipamento or "").upper()
    return ("TUG" in eu) or ("USO GERAL" in eu) or ("BANCADA" in eu and "600" in eu) or (eu.strip() == "")


def contar_tomadas_funcao(funcao: str, cele_mod=None) -> tuple[int, int]:
    """Retorna `(n_tomadas, n_interruptores)` da caixa 4x2/4x4."""
    if cele_mod is not None and hasattr(cele_mod, "obter_contagem_modulos_caixa"):
        try:
            return cele_mod.obter_contagem_modulos_caixa(funcao)
        except Exception:
            pass
    fu = str(funcao or "").upper()
    if any(k in fu for k in ("REDE", "RJ45", "TV", "ANTENA", "HDMI", "TELEF", "CEGA", "INTERF")):
        return 0, 0
    n_tom = 0
    n_int = 0
    m_t = re.search(r"(\d+)\s*TOMAD", fu)
    if m_t:
        n_tom = int(m_t.group(1))
    elif "TOMADA TRIPL" in fu:
        n_tom = 3
    elif "TOMADA DUPL" in fu:
        n_tom = 2
    elif "TOMAD" in fu:
        n_tom = 1
    m_i = re.search(r"(\d+)\s*INTERR", fu)
    if m_i:
        n_int = int(m_i.group(1))
    elif "INTERR" in fu:
        n_int = 1
    return n_tom, n_int


def potencia_padrao_ponto_por_tomada(
    el: dict,
    criterio: str = "continuo_80",
    cele_mod=None,
) -> float:
    """
    Calcula a potência recomendada (W) para um ponto de tomada a partir de `tensao_v` e `qtd_tomadas_20a`.
    Em `nbr_minimo`, mantém 100 VA (áreas secas) / 600 VA (áreas molhadas).
    Em `continuo_80` / `nominal_100`, aplica a tabela NBR 14136 (110V/127V/220V × 10A/20A).
    """
    v = int(el.get("tensao_v") or 127)
    q20 = int(el.get("qtd_tomadas_20a", 0) or 0)
    corrente = 20 if q20 > 0 else 10
    if criterio == "nbr_minimo":
        amb_u = str(el.get("ambiente") or "").upper()
        eh_molh = any(k in amb_u for k in ("COZINH", "COPA", "GOURM", "LAVAND", "SERVIC", "BANH", "LAVAB"))
        return 600.0 if (eh_molh or q20 > 0) else 100.0
    cap = calcular_capacidade_tomada(v, corrente)
    return cap["pot_nominal_w"] if criterio == "nominal_100" else cap["pot_continua_w"]


def aplicar_criterio_em_todas_tugs(dados: dict, cfg_global: dict, cele_mod=None) -> int:
    """Atualiza `potencia_w` de todos os pontos TUG do projeto conforme critério + tensão + 10A/20A."""
    crit = obter_criterio_carga_tomada(cfg_global)
    atualizados = 0
    for el in dados.get("eletrica", []):
        if not el.get("ativa", True) or eh_ponto_sem_carga(el):
            continue
        n_tom, _ = contar_tomadas_funcao(el.get("funcao", ""), cele_mod=cele_mod)
        if n_tom <= 0:
            continue
        if eh_equipamento_tug(el.get("equipamento", "")):
            el["potencia_w"] = potencia_padrao_ponto_por_tomada(el, criterio=crit, cele_mod=cele_mod)
            atualizados += 1
    return atualizados


def gerar_tabela_referencia_tomadas_cabos(fator_agrupamento: float = 0.80) -> list[dict]:
    """Tabela normativa relacionando Tomada (NBR 14136) × Potência × Cabo (mm²) × Disjuntor (NBR 5410)."""
    fc = max(0.45, min(1.0, float(fator_agrupamento or 0.80)))
    iz_25_corr = round(AMPACIDADE_B1_2C[2.5] * fc, 1)
    iz_40_corr = round(AMPACIDADE_B1_2C[4.0] * fc, 1)
    cabo_20a = "2,5 mm²" if iz_25_corr >= 20.0 else "4,0 mm²"
    obs_20a = (
        f"2,5 mm² suporta {iz_25_corr:.1f}A com Fc={fc:.2f}"
        if iz_25_corr >= 20.0
        else f"Com Fc={fc:.2f}, 2,5 mm² cai p/ {iz_25_corr:.1f}A (<20A) -> usar 4,0 mm² ({iz_40_corr:.1f}A)"
    )

    return [
        {
            "Tipo de Circuito / Tomada": "Iluminação (LED / Pontos de Luz)",
            "Tensão (V)": "127 / 220 V",
            "Pot. Nominal": "Até 1.270 W (127V) / 2.200 W (220V)",
            "Uso Contínuo (80%)": "~1.016 W / ~1.760 W",
            "Cabo Mínimo (NBR 5410)": "1,5 mm²",
            "Disjuntor DIN Típico": "10 A",
            "Regra de Proteção (NBR 5410)": "Circuito exclusivo de iluminação (separado de tomadas — item 9.5.3.1)",
        },
        {
            "Tipo de Circuito / Tomada": "Tomada 10 A — 110 V",
            "Tensão (V)": "110 V",
            "Pot. Nominal": "1.100 W",
            "Uso Contínuo (80%)": "~880 W",
            "Cabo Mínimo (NBR 5410)": "2,5 mm²",
            "Disjuntor DIN Típico": "10 A ou 16 A",
            "Regra de Proteção (NBR 5410)": f"Seção mínima 2,5 mm² (Iz'={iz_25_corr:.1f}A); dividir circuito se soma > 16 A",
        },
        {
            "Tipo de Circuito / Tomada": "Tomada 10 A — 127 V (Padrão Brasil)",
            "Tensão (V)": "127 V",
            "Pot. Nominal": "1.270 W",
            "Uso Contínuo (80%)": "~1.016 W",
            "Cabo Mínimo (NBR 5410)": "2,5 mm²",
            "Disjuntor DIN Típico": "16 A (máx. 20 A)",
            "Regra de Proteção (NBR 5410)": f"2,5 mm² (Iz'={iz_25_corr:.1f}A); máx. ~2.030 W simultâneos no circuito em 127V/16A",
        },
        {
            "Tipo de Circuito / Tomada": "Tomada 20 A — 110 V",
            "Tensão (V)": "110 V",
            "Pot. Nominal": "2.200 W",
            "Uso Contínuo (80%)": "~1.760 W",
            "Cabo Mínimo (NBR 5410)": cabo_20a,
            "Disjuntor DIN Típico": "20 A",
            "Regra de Proteção (NBR 5410)": obs_20a,
        },
        {
            "Tipo de Circuito / Tomada": "Tomada 20 A — 127 V (Cozinha / Área Serviço)",
            "Tensão (V)": "127 V",
            "Pot. Nominal": "2.540 W",
            "Uso Contínuo (80%)": "~2.032 W",
            "Cabo Mínimo (NBR 5410)": cabo_20a,
            "Disjuntor DIN Típico": "20 A",
            "Regra de Proteção (NBR 5410)": obs_20a + "; ideal circuito exclusivo p/ equipamentos > 1.500 W",
        },
        {
            "Tipo de Circuito / Tomada": "Tomada 10 A — 220 V",
            "Tensão (V)": "220 V",
            "Pot. Nominal": "2.200 W",
            "Uso Contínuo (80%)": "~1.760 W",
            "Cabo Mínimo (NBR 5410)": "2,5 mm²",
            "Disjuntor DIN Típico": "16 A (Bipolar)",
            "Regra de Proteção (NBR 5410)": "Circuito 220V (F+F ou F+N); disjuntor 16 A protege cabo 2,5 mm² e tomadas 10A",
        },
        {
            "Tipo de Circuito / Tomada": "Tomada 20 A — 220 V (TUE / Bancada Pesada)",
            "Tensão (V)": "220 V",
            "Pot. Nominal": "4.400 W",
            "Uso Contínuo (80%)": "~3.520 W",
            "Cabo Mínimo (NBR 5410)": cabo_20a,
            "Disjuntor DIN Típico": "20 A (Bipolar)",
            "Regra de Proteção (NBR 5410)": obs_20a + "; acima de 20 A (ex. chuveiro) usar ligação direta c/ cabo 6–10 mm²",
        },
    ]


def _escolher_conduite_mm(cabo_mm2: float, n_cond: int = 3) -> tuple[str, float]:
    d_c = DIAMETRO_EXT_CABO_MM.get(float(cabo_mm2), 4.2)
    area_cabos = n_cond * math.pi * ((d_c / 2.0) ** 2)
    for dn in ELETRODUTOS_MM:
        d_int = dn * 0.78
        area_int = math.pi * ((d_int / 2.0) ** 2)
        ocup = (area_cabos / max(1.0, area_int)) * 100.0
        if ocup <= 40.0:
            return f"Ø{dn} mm", round(ocup, 1)
    d_int = 50 * 0.78
    ocup = (area_cabos / (math.pi * ((d_int / 2.0) ** 2))) * 100.0
    return "Ø50 mm", round(ocup, 1)


def _selecionar_disjuntor_e_cabo(
    ib_a: float,
    tensao_v: int,
    dist_m: float,
    cabo_min_mm2: float,
    fc: float,
    ft: float,
    eh_trifasico: bool = False,
) -> tuple[int, float, float, float]:
    """
    Coordena Disjuntor DIN (In) e Cabo (mm²) pela ABNT NBR 5410:
      1) In >= Ib
      2) Iz'(cabo) = Iz(B1) * Fc * Ft >= In  (evita superaquecimento do cabo)
      3) Queda de tensão ΔV <= 4,0% (circuitos terminais)
    """
    amp_tab = AMPACIDADE_B1_3C if eh_trifasico else AMPACIDADE_B1_2C
    in_a = next((d for d in DISJUNTORES_DIN_A if d >= max(1.0, ib_a)), DISJUNTORES_DIN_A[-1])
    rho_cu = 0.0178  # Ohm.mm²/m a 70°C
    fator_dv = math.sqrt(3.0) if eh_trifasico else 2.0

    cabo_esc = SECOES_CABO_MM2[-1]
    iz_corr_esc = amp_tab[cabo_esc] * fc * ft
    dv_esc = 0.0

    for s in SECOES_CABO_MM2:
        if s < cabo_min_mm2 - 1e-6:
            continue
        iz_corr = amp_tab[s] * fc * ft
        dv_pct = (fator_dv * rho_cu * max(1.0, dist_m) * max(0.1, ib_a) / (s * max(100.0, float(tensao_v)))) * 100.0
        if iz_corr >= in_a - 1e-6 and dv_pct <= 4.0:
            cabo_esc = s
            iz_corr_esc = iz_corr
            dv_esc = dv_pct
            break
    else:
        iz_corr_esc = amp_tab[cabo_esc] * fc * ft
        dv_esc = (fator_dv * rho_cu * max(1.0, dist_m) * max(0.1, ib_a) / (cabo_esc * max(100.0, float(tensao_v)))) * 100.0

    return int(in_a), float(cabo_esc), round(iz_corr_esc, 1), round(dv_esc, 2)


EQUIP_COMANDO_ILUM = "Comando de Iluminação (Teclas / RCP)"


def eh_caixa_somente_interruptor(el: dict, cele_mod=None) -> bool:
    """
    Retorna True quando a caixa 4x2/4x4 contém APENAS interruptores (0 tomadas de força e
    sem carga dedicada tipo chuveiro/AC), de modo que a carga elétrica real pertence às luminárias
    comandadas e cada tecla pode vir de um Quadro de Luz e Circuito independentes.
    """
    if not isinstance(el, dict) or eh_ponto_sem_carga(el):
        return False
    eq_u = str(el.get("equipamento") or "").upper()
    if any(k in eq_u for k in ("CHUVEIRO", "TORNEIRA", "COOKTOP", "FORNO", "AQUECEDOR", "SECADORA", "AR-COND", "AR COND", "SPLIT", "MICRO")):
        return False
    n_tom, n_int = contar_tomadas_funcao(el.get("funcao", ""), cele_mod=cele_mod)
    if n_tom > 0:
        return False
    fu = str(el.get("funcao") or "").upper()
    tem_int_nome = any(k in fu for k in ("INTERR", "DIMMER", "PULSAD", "PARALEL", "THREE", "FOUR", "INTERMED", "SENSOR", "TECLA"))
    tem_tc = isinstance(el.get("teclas_config"), list) and len(el.get("teclas_config") or []) > 0
    return bool(n_int > 0 or tem_int_nome or tem_tc)


def _cod_tipo_lig_curto(tipo_l: str) -> str:
    tl = str(tipo_l or "")
    eh_s = ("Série" in tl) or ("Grupo" in tl)
    if "Four-Way" in tl:
        return "4W-Série" if eh_s else "4W"
    if "Three-Way" in tl:
        return "3W-Série" if eh_s else "3W"
    if eh_s:
        return "S-Série"
    if "Sensor" in tl:
        return "Sensor"
    if "Direto" in tl:
        return "Direto"
    return "S"


def _condutores_min_tipo_ligacao(tipo_l: str) -> int:
    """Retorna o número mínimo de condutores no eletroduto conforme ligação (F+N+PE + retornos 3W/4W)."""
    tl = str(tipo_l or "")
    if "Four-Way" in tl:
        return 6  # Fase + 2 Retornos Paralelos + 2 Retornos Intermediários + Neutro/PE
    if "Three-Way" in tl:
        return 5  # Fase + 2 Retornos Paralelos + Neutro + PE
    return 3      # Fase + Neutro + PE


def _extrair_slots_efetivos_caixa(dados: dict, el: dict, ids_q_ativos: list[str] | None = None) -> list[dict]:
    """
    Obtém os slots individuais de interruptores de uma caixa (`el['teclas_config']` ou reconstruídos
    a partir das luminárias vinculadas na RCP), já saneados para quadros ativos.
    """
    el_id = str(el.get("id") or "")
    q_padrao = (ids_q_ativos[0] if ids_q_ativos else "QDG")
    set_q = {q.upper() for q in (ids_q_ativos or [])}

    def _norm_q(qv: str) -> str:
        qs = str(qv or "").strip()
        if not qs or qs.upper().startswith("SEM "):
            return q_padrao
        if set_q and qs.upper() not in set_q:
            return q_padrao
        return qs

    slots: list[dict] = []
    tc_raw = el.get("teclas_config")
    if isinstance(tc_raw, list) and tc_raw:
        for idx_s, sr in enumerate(tc_raw, start=1):
            if not isinstance(sr, dict):
                continue
            lums = [str(x).strip() for x in (sr.get("luminarias_ids") or []) if str(x).strip()]
            parcs = [str(x).strip() for x in (sr.get("parceiros_ids") or []) if str(x).strip() and str(x).strip() != el_id]
            slots.append({
                "slot": int(sr.get("slot") or idx_s),
                "quadro_id": _norm_q(sr.get("quadro_id") or el.get("quadro_id") or q_padrao),
                "circuito": str(sr.get("circuito") or "IL01").strip().upper() or "IL01",
                "tecla": str(sr.get("tecla") or "").strip(),
                "tipo_ligacao": str(sr.get("tipo_ligacao") or "Simples (1 Interruptor)"),
                "parceiros_ids": list(dict.fromkeys(parcs)),
                "luminarias_ids": list(dict.fromkeys(lums)),
            })
        return slots

    grupos: dict[tuple[str, str, str], dict] = {}
    for il in dados.get("iluminacao", []):
        if not il.get("ativo", True):
            continue
        ints_il = [str(x).strip() for x in (il.get("interruptores_ids") or []) if str(x).strip()]
        if el_id not in ints_il:
            continue
        q_i = _norm_q(il.get("quadro_id") or q_padrao)
        c_i = str(il.get("circuito") or "IL01").strip().upper() or "IL01"
        tk_i = str(il.get("tecla_comando") or "").strip()
        gk = (q_i.upper(), c_i, tk_i or il["id"])
        g = grupos.setdefault(
            gk,
            {
                "slot": len(grupos) + 1,
                "quadro_id": q_i,
                "circuito": c_i,
                "tecla": tk_i,
                "tipo_ligacao": str(il.get("tipo_ligacao") or "Simples (1 Interruptor)"),
                "parceiros_ids": [],
                "luminarias_ids": [],
            },
        )
        g["luminarias_ids"].append(il["id"])
        for p_id in ints_il:
            if p_id != el_id and p_id not in g["parceiros_ids"]:
                g["parceiros_ids"].append(p_id)
    return list(grupos.values())


def sincronizar_teclas_interruptores_com_eletrica(
    dados: dict,
    cfg_global: dict | None = None,
    cele_mod=None,
) -> dict:
    """
    Sincroniza a configuração individual de cada tecla (`teclas_config`) das caixas de interruptores
    com os quadros de luz ativos e com a aba Elétrica & NBR 5410:
    - Remapeia teclas apontando para QDS excluído para o primeiro quadro ativo (QDG);
    - Em caixas somente-interruptor com teclas/luminárias vinculadas, zera carga fantasma (0 W) na caixa
      (pois a potência real já é computada nas luminárias) e alinha quadro/circuito principal ao 1º slot;
    - Retorna índice `por_circuito`, `por_caixa`, `caixas_multi_quadro` e `alertas_3w_4w`.
    """
    qs_ativos = [
        str(q.get("id") or "QDG").strip()
        for q in (dados.get("quadros_eletricos") or [])
        if q.get("ativo", True) and str(q.get("tipo") or "").upper() != "ENTRADA"
    ]
    if not qs_ativos:
        qs_ativos = ["QDG"]
    set_q_u = {q.upper() for q in qs_ativos}
    q_fallback = qs_ativos[0]

    for il in dados.get("iluminacao", []):
        if not il.get("ativo", True):
            continue
        q_il = str(il.get("quadro_id") or "").strip()
        if (not q_il) or (q_il.upper() not in set_q_u):
            il["quadro_id"] = q_fallback

    por_circuito: dict[tuple[str, str], list[dict]] = {}
    por_caixa: dict[str, list[dict]] = {}
    caixas_multi_quadro: list[dict] = []
    alertas_3w_4w: list[str] = []
    grupos_3w_4w_vistos: set[tuple[str, str, str]] = set()

    fonte_ele_sync = dados.get("_eletrica_original") if isinstance(dados.get("_eletrica_original"), list) else dados.get("eletrica", [])
    for el in fonte_ele_sync:
        if not el.get("ativa", True) or el.get("_virtual_tecla_slot"):
            continue
        if eh_ponto_sem_carga(el):
            continue

        el_id = str(el.get("id") or "")
        eh_so_int = eh_caixa_somente_interruptor(el, cele_mod=cele_mod)
        slots = _extrair_slots_efetivos_caixa(dados, el, ids_q_ativos=qs_ativos)

        if isinstance(el.get("teclas_config"), list) and el["teclas_config"]:
            for s_orig, s_clean in zip(el["teclas_config"], slots):
                if isinstance(s_orig, dict):
                    s_orig["quadro_id"] = s_clean["quadro_id"]
                    s_orig["circuito"] = s_clean["circuito"]

        if not slots:
            continue

        por_caixa[el_id] = slots
        quadros_da_caixa = list(dict.fromkeys(s["quadro_id"].upper() for s in slots if s.get("quadro_id")))
        n_tom_el, _ = contar_tomadas_funcao(el.get("funcao", ""), cele_mod=cele_mod)
        if n_tom_el > 0:
            q_el_u = str(el.get("quadro_id") or q_fallback).strip().upper()
            if q_el_u and not q_el_u.startswith("SEM ") and q_el_u not in quadros_da_caixa:
                quadros_da_caixa.insert(0, q_el_u)
        if len(quadros_da_caixa) >= 2:
            caixas_multi_quadro.append({
                "id": el_id,
                "ambiente": str(el.get("ambiente") or ""),
                "caixa": str(el.get("caixa") or "4x2"),
                "quadros": quadros_da_caixa,
                "n_teclas": len(slots),
            })

        tem_algum_vinc = any(s.get("luminarias_ids") for s in slots) or bool(el.get("teclas_config"))
        if eh_so_int and tem_algum_vinc:
            el["potencia_w"] = 0.0
            eq_cur = str(el.get("equipamento") or "")
            if (not eq_cur) or eh_equipamento_tug(eq_cur) or "INTERR" in eq_cur.upper() or eq_cur == EQUIP_COMANDO_ILUM:
                el["equipamento"] = EQUIP_COMANDO_ILUM
            el["quadro_id"] = slots[0]["quadro_id"]
            el["circuito"] = slots[0]["circuito"]

        for sl in slots:
            qid_u = str(sl["quadro_id"] or q_fallback).strip().upper()
            cid_u = str(sl["circuito"] or "IL01").strip().upper()
            tl_s = str(sl.get("tipo_ligacao") or "Simples (1 Interruptor)")
            cod_s = _cod_tipo_lig_curto(tl_s)
            n_pts_int = 1 + len(sl.get("parceiros_ids") or [])
            item_c = {
                "el_id": el_id,
                "slot": sl["slot"],
                "tecla": sl["tecla"],
                "quadro_id": sl["quadro_id"],
                "circuito": sl["circuito"],
                "tipo_ligacao": tl_s,
                "cod": cod_s,
                "n_cond_min": _condutores_min_tipo_ligacao(tl_s),
                "parceiros_ids": list(sl.get("parceiros_ids") or []),
                "luminarias_ids": list(sl.get("luminarias_ids") or []),
                "ambiente": str(el.get("ambiente") or ""),
                "x": float(el.get("x", 0.0)),
                "y": float(el.get("y", 0.0)),
                "altura_m": float(el.get("altura_m", 1.10)),
            }
            por_circuito.setdefault((qid_u, cid_u), []).append(item_c)

            ch_v = (qid_u, cid_u, sl["tecla"] or f"{el_id}_I{sl['slot']}")
            if ch_v not in grupos_3w_4w_vistos:
                if "Three-Way" in tl_s and n_pts_int != 2:
                    grupos_3w_4w_vistos.add(ch_v)
                    alertas_3w_4w.append(
                        f"{el_id} (Tecla {sl['slot']} • {qid_u}/{cid_u}): Three-Way exige 2 interruptores (atual: {n_pts_int})"
                    )
                elif "Four-Way" in tl_s and n_pts_int < 3:
                    grupos_3w_4w_vistos.add(ch_v)
                    alertas_3w_4w.append(
                        f"{el_id} (Tecla {sl['slot']} • {qid_u}/{cid_u}): Four-Way exige 3+ interruptores (atual: {n_pts_int})"
                    )

    return {
        "por_circuito": por_circuito,
        "por_caixa": por_caixa,
        "caixas_multi_quadro": caixas_multi_quadro,
        "alertas_3w_4w": alertas_3w_4w,
        "quadros_ativos": qs_ativos,
    }


def resumir_teclas_caixa_texto(dados: dict, el: dict, ids_q_ativos: list[str] | None = None) -> str:
    """Resumo compacto de todas as teclas individuais de uma caixa elétrica (Quadro/Circuito/Tipo)."""
    slots = _extrair_slots_efetivos_caixa(dados, el, ids_q_ativos=ids_q_ativos)
    if not slots:
        return "—"
    partes = []
    for s in slots:
        tk = f"[{s['tecla']}]" if s.get("tecla") else ""
        cod = _cod_tipo_lig_curto(s.get("tipo_ligacao", ""))
        n_l = len(s.get("luminarias_ids") or [])
        partes.append(f"I{s['slot']}{tk}: {s['quadro_id']}/{s['circuito']} ({cod}, {n_l} lum.)")
    return " | ".join(partes)


def sincronizar_edicao_luminaria_para_teclas(dados: dict, il_id: str, novo_quadro: str, novo_circuito: str) -> None:
    """Quando o usuário altera Quadro ou Circuito de uma luminária na aba Elétrica, atualiza as teclas correspondentes."""
    nq = str(novo_quadro or "QDG").strip() or "QDG"
    nc = str(novo_circuito or "IL01").strip().upper() or "IL01"
    for el in dados.get("eletrica", []):
        tc = el.get("teclas_config")
        if not isinstance(tc, list):
            continue
        for sl in tc:
            if isinstance(sl, dict) and il_id in (sl.get("luminarias_ids") or []):
                sl["quadro_id"] = nq
                sl["circuito"] = nc


def enriquecer_analise_eletrica_circuitos(
    dados: dict,
    cfg_global: dict,
    analise: dict,
    cele_mod=None,
) -> dict:
    """
    Pós-processa `analise` (gerada por `mel.analisar_sistema_eletrico_nbr5410`) para:
    - Contabilizar o total de tomadas (10A / 20A), iluminações e AC em CADA circuito;
    - Correlacionar o tipo de tomada com o diâmetro mínimo do cabo e o disjuntor DIN do circuito;
    - Verificar sobrecarga simultânea (se todas as tomadas/pontos do circuito estiverem em uso)
      e aquecimento de cabos (Ib <= In <= Iz');
    - Agregar as observações/pontos de apoio (`obs`) de tomadas e luminárias;
    - Atualizar os disjuntores e potências na `tabela_quadros` e `quadros_detalhados` (SVG/DXF).
    """
    if not isinstance(analise, dict):
        return analise

    ce = cfg_global.setdefault("eletrica_nbr5410", {})
    fc = max(0.45, min(1.0, float(ce.get("fator_agrupamento", 0.80) or 0.80)))
    ft = max(0.60, min(1.0, float(ce.get("fator_temperatura", 1.00) or 1.00)))
    fd = max(0.35, min(1.0, float(ce.get("fator_demanda_geral", 0.70) or 0.70)))
    crit = obter_criterio_carga_tomada(cfg_global)

    sync_teclas = sincronizar_teclas_interruptores_com_eletrica(dados, cfg_global, cele_mod=cele_mod)
    teclas_por_circ = sync_teclas["por_circuito"]
    quadros_pos = {
        str(q.get("id") or "QDG").strip().upper(): (
            float(q.get("cx", 0.0)),
            float(q.get("cy", 0.0)),
            float(q.get("z_inst", 1.50)),
        )
        for q in (dados.get("quadros_eletricos") or [])
        if q.get("ativo", True)
    }
    fseg_dist = max(1.0, float(ce.get("fator_seguranca_dist", 1.20) or 1.20))
    h_teto_el = float(ce.get("altura_eletroduto_teto_m", 2.75) or 2.75)

    grupos: dict[tuple[str, str], dict] = {}

    def _get_grp(qid: str, cid: str) -> dict:
        key = (str(qid or "QDG").strip().upper(), str(cid or "C01").strip().upper())
        return grupos.setdefault(
            key,
            {
                "n_caixas": 0,
                "qtd_tom_10a": 0,
                "qtd_tom_20a": 0,
                "qtd_ilum": 0,
                "qtd_hvac": 0,
                "qtd_teclas": 0,
                "teclas_desc": [],
                "teclas_ids": [],
                "ambientes_set": set(),
                "n_cond_teclas": 3,
                "fiacao_teclas": [],
                "dist_teclas_max": 0.0,
                "pot_config_w": 0.0,
                "pot_simultanea_w": 0.0,
                "tensoes": [],
                "obs_list": [],
                "tem_tue_direta": False,
                "alertas_ponto": [],
            },
        )

    for el in dados.get("eletrica", []):
        if not el.get("ativa", True) or el.get("_virtual_tecla_slot") or eh_ponto_sem_carga(el):
            continue
        if eh_caixa_somente_interruptor(el, cele_mod=cele_mod) and (str(el.get("id") or "") in sync_teclas["por_caixa"]):
            continue
        g = _get_grp(el.get("quadro_id", "QDG"), el.get("circuito", "C01"))
        g["n_caixas"] += 1
        if el.get("ambiente"):
            g["ambientes_set"].add(str(el["ambiente"]))
        n_tom, _ = contar_tomadas_funcao(el.get("funcao", ""), cele_mod=cele_mod)
        q20 = min(n_tom, max(0, int(el.get("qtd_tomadas_20a", 0) or 0)))
        q10 = max(0, n_tom - q20)
        g["qtd_tom_10a"] += q10
        g["qtd_tom_20a"] += q20

        v_el = int(el.get("tensao_v") or 127)
        g["tensoes"].append(v_el)
        p_el = max(0.0, float(el.get("potencia_w", 0.0) or 0.0))
        g["pot_config_w"] += p_el

        eq_u = str(el.get("equipamento") or "").upper()
        if any(k in eq_u for k in ("CHUVEIRO", "TORNEIRA", "COOKTOP", "FORNO", "AQUECEDOR", "SECADORA")):
            g["tem_tue_direta"] = True

        if n_tom > 0:
            cap_10 = calcular_capacidade_tomada(v_el, 10)
            cap_20 = calcular_capacidade_tomada(v_el, 20)
            p_unit_10 = cap_10["pot_nominal_w"] if crit == "nominal_100" else cap_10["pot_continua_w"]
            p_unit_20 = cap_20["pot_nominal_w"] if crit == "nominal_100" else cap_20["pot_continua_w"]
            if eh_equipamento_tug(el.get("equipamento", "")):
                p_sim_ponto = max(p_el, q10 * p_unit_10 + q20 * p_unit_20)
            else:
                p_sim_ponto = p_el
                cap_ponto = cap_20 if q20 > 0 else cap_10
                if (not g["tem_tue_direta"]) and p_el > cap_ponto["pot_nominal_w"] + 1.0:
                    g["alertas_ponto"].append(
                        f"{el['id']} ({p_el:.0f}W > tomada {cap_ponto['corrente_a']}A/{v_el}V={cap_ponto['pot_nominal_w']:.0f}W)"
                    )
            g["pot_simultanea_w"] += p_sim_ponto
        else:
            g["pot_simultanea_w"] += p_el

        obs_el = str(el.get("obs") or "").strip()
        if obs_el:
            g["obs_list"].append(f"{el['id']}: {obs_el}")

    for il in dados.get("iluminacao", []):
        if not il.get("ativo", True):
            continue
        g = _get_grp(il.get("quadro_id", "QDG"), il.get("circuito", "IL01"))
        qtd_i = 1 if il.get("linear") else max(1, int(il.get("qtd_no_ponto", 1) or 1))
        g["qtd_ilum"] += qtd_i
        p_il = float(il.get("potencia_w", 10.0) or 10.0) * (
            float(il.get("comprimento_m", 1.5) or 1.5) if il.get("linear") else float(qtd_i)
        )
        g["pot_config_w"] += p_il
        g["pot_simultanea_w"] += p_il
        obs_il = str(il.get("obs") or "").strip()
        if obs_il:
            g["obs_list"].append(f"{il['id']}: {obs_il}")

    for hv in dados.get("hvac", []):
        if not hv.get("ativo", True) or hv.get("tipo") == "condensadora":
            continue
        g = _get_grp(hv.get("quadro_id", "QDG"), hv.get("circuito", f"AC_{hv['id']}"))
        g["qtd_hvac"] += 1
        p_hv = float(hv.get("potencia_w", 1080) or 1080)
        g["pot_config_w"] += p_hv
        g["pot_simultanea_w"] += p_hv
        g["tensoes"].append(int(hv.get("tensao_v") or 220))
        obs_hv = str(hv.get("obs") or "").strip()
        if obs_hv:
            g["obs_list"].append(f"{hv['id']}: {obs_hv}")

    for (qid_t, cid_t), lista_tc in teclas_por_circ.items():
        g = _get_grp(qid_t, cid_t)
        qx, qy, qz = quadros_pos.get(qid_t, (0.0, 0.0, 1.50))
        for tc in lista_tc:
            g["qtd_teclas"] += 1
            tk_str = f":{tc['tecla']}" if tc.get("tecla") else ""
            lbl_tc = f"{tc['el_id']}[I{tc['slot']}{tk_str} {tc['cod']}]"
            if lbl_tc not in g["teclas_desc"]:
                g["teclas_desc"].append(lbl_tc)
            if tc["el_id"] not in g["teclas_ids"]:
                g["teclas_ids"].append(tc["el_id"])
            if tc.get("ambiente"):
                g["ambientes_set"].add(tc["ambiente"])
            if tc["n_cond_min"] > g["n_cond_teclas"]:
                g["n_cond_teclas"] = tc["n_cond_min"]
            tl_t = tc["tipo_ligacao"]
            if "Four-Way" in tl_t:
                ftxt = "4-Way (F+2Par+2Int+N+PE)"
            elif "Three-Way" in tl_t:
                ftxt = "3-Way (F+2Par+N+PE)"
            elif "Série" in tl_t or "Grupo" in tl_t:
                ftxt = "Série (F+Ret.Grupo+N+PE)"
            elif "Sensor" in tl_t:
                ftxt = "Sensor (F+Ret+N+PE)"
            else:
                ftxt = "Simples (F+Ret+N+PE)"
            if ftxt not in g["fiacao_teclas"]:
                g["fiacao_teclas"].append(ftxt)
            d_est = (abs(tc["x"] - qx) + abs(tc["y"] - qy) + abs(h_teto_el - qz) + abs(h_teto_el - tc["altura_m"])) * fseg_dist
            if d_est > g["dist_teclas_max"]:
                g["dist_teclas_max"] = round(d_est, 1)

    tab_circs = analise.setdefault("tabela_circuitos", [])
    chaves_exist = {
        (str(r.get("quadro_id") or "QDG").strip().upper(), str(r.get("circuito") or "C01").strip().upper())
        for r in tab_circs
    }
    for (qid_g, cid_g), g_info in sorted(grupos.items()):
        if (qid_g, cid_g) not in chaves_exist:
            eh_il_g = (g_info["qtd_tom_10a"] + g_info["qtd_tom_20a"] + g_info["qtd_hvac"] == 0)
            tab_circs.append({
                "quadro_id": qid_g,
                "circuito": cid_g,
                "tipo": "Iluminação" if eh_il_g else "TUG",
                "ambientes": ", ".join(sorted(g_info["ambientes_set"])) or "Geral",
                "pontos": ", ".join(g_info["teclas_ids"]) or "-",
                "equipamentos": "Iluminação / Interruptores" if eh_il_g else "Pontos Elétricos",
                "potencia_w": round(g_info["pot_config_w"], 1),
                "tensao_v": max(g_info["tensoes"]) if g_info["tensoes"] else 127,
                "fase": "F+N+PE",
                "distancia_m": max(6.0, round(g_info["dist_teclas_max"], 1)),
            })
            chaves_exist.add((qid_g, cid_g))

    tab_circs[:] = [
        r for r in tab_circs
        if (str(r.get("quadro_id") or "QDG").strip().upper(), str(r.get("circuito") or "C01").strip().upper()) in grupos
    ]

    circ_map_atualizado: dict[tuple[str, str], dict] = {}
    n_sobrecargas = 0
    n_misturados = 0
    n_disj_acima_tom = 0

    for row in tab_circs:
        qid = str(row.get("quadro_id") or "QDG").strip().upper()
        cid = str(row.get("circuito") or "C01").strip().upper()
        g = grupos.get((qid, cid))
        if g is None:
            row.setdefault("composicao_pontos", "-")
            row.setdefault("tipo_tomada_cabo", "-")
            row.setdefault("pot_simultanea_w", float(row.get("potencia_w", 0.0)))
            row.setdefault("cap_circuito_w", 0.0)
            row.setdefault("uso_simultaneo_pct", 0.0)
            row.setdefault("obs_pontos", "")
            row.setdefault("alerta_circuito", "OK")
            continue

        tens_v = int(row.get("tensao_v") or (max(g["tensoes"]) if g["tensoes"] else 127))
        if g["tensoes"] and max(g["tensoes"]) != tens_v:
            tens_v = max(g["tensoes"])
        eh_tri = tens_v >= 380 or "3F" in str(row.get("fase") or "").upper()
        n_cond_base = 4 if eh_tri else 3
        n_cond = max(n_cond_base, int(g.get("n_cond_teclas", 3) or 3))
        dist_m = max(1.0, float(row.get("distancia_m", 15.0) or 15.0), float(g.get("dist_teclas_max", 0.0) or 0.0))
        row["distancia_m"] = round(dist_m, 1)

        n_t10, n_t20, n_il, n_hv = g["qtd_tom_10a"], g["qtd_tom_20a"], g["qtd_ilum"], g["qtd_hvac"]
        n_tc = int(g.get("qtd_teclas", 0) or 0)
        n_tom_tot = n_t10 + n_t20

        partes_comp = []
        if n_t10 > 0:
            partes_comp.append(f"{n_t10}×Tom.10A")
        if n_t20 > 0:
            partes_comp.append(f"{n_t20}×Tom.20A")
        if n_il > 0:
            partes_comp.append(f"{n_il}×Luz")
        if n_tc > 0:
            partes_comp.append(f"{n_tc}×Int.")
        if n_hv > 0:
            partes_comp.append(f"{n_hv}×AC")
        if not partes_comp and g["n_caixas"] > 0:
            partes_comp.append(f"{g['n_caixas']}×Pt")
        comp_str = " + ".join(partes_comp) or "-"

        iz_25_corr = AMPACIDADE_B1_2C[2.5] * fc * ft
        if n_tom_tot == 0 and n_hv == 0 and not g["tem_tue_direta"]:
            cabo_min = 1.5
            tipo_tom_lbl = "Iluminação (≥1,5 mm²)"
        elif n_t20 > 0:
            cabo_min = 2.5 if iz_25_corr >= 20.0 else 4.0
            tipo_tom_lbl = f"Tomada 20A (≥{cabo_min:.1f} mm²)".replace(".", ",")
        else:
            cabo_min = 2.5
            tipo_tom_lbl = "Tomada 10A / Força (≥2,5 mm²)"

        pot_proj = round(g["pot_config_w"], 1) if (g["pot_config_w"] > 0.0 or n_tc > 0) else round(float(row.get("potencia_w", 0.0) or 0.0), 1)
        fp = 0.95 if (n_hv == 0) else 0.92
        ib_a = pot_proj / max(1.0, (math.sqrt(3.0) if eh_tri else 1.0) * tens_v * fp)

        in_a, cabo_mm2, iz_corr, dv_pct = _selecionar_disjuntor_e_cabo(
            ib_a=ib_a, tensao_v=tens_v, dist_m=dist_m,
            cabo_min_mm2=cabo_min, fc=fc, ft=ft, eh_trifasico=eh_tri,
        )
        if n_t20 > 0 and in_a < 20:
            in_a, cabo_mm2, iz_corr, dv_pct = _selecionar_disjuntor_e_cabo(
                ib_a=max(ib_a, 19.5), tensao_v=tens_v, dist_m=dist_m,
                cabo_min_mm2=cabo_min, fc=fc, ft=ft, eh_trifasico=eh_tri,
            )

        polos_lbl = "3P" if eh_tri else ("2P" if tens_v >= 220 and "F+N" not in str(row.get("fase") or "").upper() else "1P")
        disj_str = f"{polos_lbl} {in_a}A"
        cond_str, ocup_pct = _escolher_conduite_mm(cabo_mm2, n_cond=n_cond)

        i_cap_ef = min(float(in_a), iz_corr)
        cap_circ_w = round((math.sqrt(3.0) if eh_tri else 1.0) * tens_v * i_cap_ef * fp, 0)
        pot_sim = round(g["pot_simultanea_w"], 0)
        uso_sim_pct = round((pot_sim / max(1.0, cap_circ_w)) * 100.0, 1)

        alertas_c = list(g["alertas_ponto"])
        if n_tom_tot > 0 and n_il > 0:
            n_misturados += 1
            alertas_c.append("Iluminação + Tomadas no mesmo circuito (separar — NBR 5410 9.5.3.1)")

        if n_tom_tot > 0 and (not g["tem_tue_direta"]):
            max_tom_a = 20 if n_t20 > 0 else 10
            if in_a > 20:
                n_disj_acima_tom += 1
                n_div = max(2, int(math.ceil(ib_a / float(max_tom_a))))
                alertas_c.append(f"Disj. {in_a}A > limite tomadas {max_tom_a}A: dividir em {n_div} circuitos")
            elif max_tom_a == 10 and in_a > 16:
                n_disj_acima_tom += 1
                alertas_c.append(f"Disj. {in_a}A > tomadas 10A (trocar p/ tomada 20A ou limitar a 16A)")

        if pot_sim > cap_circ_w * 1.02:
            n_sobrecargas += 1
            n_div_s = max(2, int(math.ceil(pot_sim / max(1.0, cap_circ_w))))
            alertas_c.append(f"Se todas em uso ({pot_sim:.0f}W > {cap_circ_w:.0f}W): risco de sobrecarga — dividir em {n_div_s} circ.")

        if dv_pct > 4.0:
            alertas_c.append(f"Queda de tensão {dv_pct:.2f}% > 4%")

        row["tensao_v"] = tens_v
        row["potencia_w"] = pot_proj
        row["corrente_ib_a"] = round(ib_a, 2)
        row["disjuntor"] = disj_str
        row["disjuntor_a"] = in_a
        row["cabo_mm2"] = f"{cabo_mm2:.1f}".replace(".", ",")
        row["cabo_num_mm2"] = cabo_mm2
        row["iz_corrigido_a"] = iz_corr
        row["dv_pct"] = dv_pct
        row["conduite_mm"] = cond_str
        row["ocupacao_conduite_pct"] = ocup_pct
        row["composicao_pontos"] = comp_str
        row["tipo_tomada_cabo"] = tipo_tom_lbl
        row["pot_simultanea_w"] = pot_sim
        row["cap_circuito_w"] = cap_circ_w
        row["uso_simultaneo_pct"] = uso_sim_pct
        if n_tc > 0 and n_il == 0 and n_tom_tot == 0 and n_hv == 0:
            alertas_c.append("Tecla(s) configurada(s) sem luminária vinculada ainda")
        pts_atuais = [
            p.strip().split("·")[0]
            for p in str(row.get("pontos") or "").split(",")
            if p.strip() and p.strip() != "-"
        ]
        for tid_sw in g.get("teclas_ids") or []:
            if tid_sw not in pts_atuais:
                pts_atuais.append(tid_sw)
        if pts_atuais:
            row["pontos"] = ", ".join(dict.fromkeys(pts_atuais))
        row["interruptores_teclas"] = ", ".join(g["teclas_desc"]) if g.get("teclas_desc") else "-"
        row["fiacao_comandos"] = " • ".join(g["fiacao_teclas"]) if g.get("fiacao_teclas") else "-"
        row["obs_pontos"] = " | ".join(g["obs_list"]) if g["obs_list"] else "-"
        if alertas_c:
            row["alerta_circuito"] = " • ".join(alertas_c)
            row["status"] = "🔴 Revisar" if (in_a > 20 and n_tom_tot > 0 and not g["tem_tue_direta"]) or (n_tom_tot > 0 and n_il > 0) else "🟠 Atenção"
        else:
            row["alerta_circuito"] = f"🟢 Protegido (Ib={ib_a:.1f}A ≤ In={in_a}A ≤ Iz'={iz_corr:.1f}A)"
            row["status"] = "🟢 OK"

        circ_map_atualizado[(qid, cid)] = row

    por_quadro: dict[str, list[dict]] = {}
    for row in analise.get("tabela_circuitos") or []:
        qid = str(row.get("quadro_id") or "QDG").strip().upper()
        por_quadro.setdefault(qid, []).append(row)

    for qrow in analise.get("tabela_quadros") or []:
        qid = str(qrow.get("quadro") or "").strip().upper()
        circs_q = por_quadro.get(qid)
        if not circs_q:
            continue
        p_inst = round(sum(float(c.get("potencia_w", 0.0)) for c in circs_q), 1)
        p_dem = round(p_inst * fd, 1)
        qrow["potencia_inst_w"] = p_inst
        qrow["potencia_dem_w"] = p_dem
        qrow["disjuntores_individuais"] = ", ".join(f"{c['circuito']}:{c['disjuntor']}" for c in circs_q)

        v_sys = 220.0
        i_q = p_dem / (math.sqrt(3.0) * v_sys * 0.92) if "Trif" in str(ce.get("sistema_fornecimento", "")) else p_dem / (v_sys * 0.92)
        in_max_c = max(int(c.get("disjuntor_a", 16)) for c in circs_q)
        in_geral = next((d for d in DISJUNTORES_DIN_A if d >= max(i_q, in_max_c)), DISJUNTORES_DIN_A[-1])
        pref_g = "3P" if "Trif" in str(ce.get("sistema_fornecimento", "")) else ("2P" if "Bif" in str(ce.get("sistema_fornecimento", "")) else "1P")
        qrow["disjuntor_geral"] = f"{pref_g} {in_geral}A"

    for qrow in analise.get("tabela_quadros") or []:
        qid = str(qrow.get("quadro") or "").strip().upper()
        circs_q = por_quadro.get(qid) or []
        if not circs_q:
            qrow["potencia_inst_w"] = 0.0
            qrow["potencia_dem_w"] = 0.0
            qrow["disjuntores_individuais"] = "—"
            continue
        mod_c = sum(3 if "3P" in str(c.get("disjuntor", "")) else (2 if "2P" in str(c.get("disjuntor", "")) else 1) for c in circs_q)
        pol_g = 3 if "3P" in str(qrow.get("disjuntor_geral", "")) else (2 if "2P" in str(qrow.get("disjuntor_geral", "")) else 1)
        mod_dps = 0 if "Não" in str(qrow.get("dps", "")) else (3 if pol_g == 3 else 2)
        mod_idr = 0 if "Não" in str(qrow.get("idr", "")) else (4 if pol_g == 3 else 2)
        mod_us = pol_g + mod_dps + mod_idr + mod_c
        res_f = 1.0 + max(0.10, float(ce.get("reserva_pct", 25.0) or 25.0) / 100.0)
        mod_min = int(math.ceil(mod_us * res_f))
        qrow["modulos_usados"] = mod_us
        qrow["modulos_min_25pct"] = mod_min
        tam_q = next((t for t in (8, 12, 16, 18, 24, 30, 36, 48, 60, 72) if t >= mod_min), 72)
        qrow["quadro_recomendado"] = f"Quadro {tam_q} módulos DIN"

    for qd in analise.get("quadros_detalhados") or []:
        qid = str(qd.get("id") or qd.get("quadro") or "").strip().upper()
        circs_q = por_quadro.get(qid) or []
        exist_qd = {str(c.get("circuito") or "").strip().upper(): c for c in (qd.get("circuitos") or [])}
        novos_c_qd = []
        for upd in circs_q:
            cid_u = str(upd.get("circuito") or "").strip().upper()
            base_c = dict(exist_qd.get(cid_u) or {})
            base_c.update({
                "circuito": upd["circuito"],
                "tipo": upd.get("tipo", base_c.get("tipo", "Iluminação")),
                "ambientes": upd.get("ambientes", base_c.get("ambientes", "")),
                "potencia_w": upd["potencia_w"],
                "corrente_ib_a": upd["corrente_ib_a"],
                "disjuntor": upd["disjuntor"],
                "disjuntor_a": upd["disjuntor_a"],
                "cabo_mm2": upd["cabo_mm2"],
                "polos": 3 if "3P" in str(upd["disjuntor"]) else (2 if "2P" in str(upd["disjuntor"]) else 1),
            })
            novos_c_qd.append(base_c)
        qd["circuitos"] = novos_c_qd
        qrow_m = next((qr for qr in (analise.get("tabela_quadros") or []) if str(qr.get("quadro") or "").strip().upper() == qid), None)
        if qrow_m:
            qd["potencia_inst_w"] = qrow_m["potencia_inst_w"]
            qd["potencia_dem_w"] = qrow_m["potencia_dem_w"]
            qd["disjuntor_geral"] = qrow_m["disjuntor_geral"]
            qd["modulos_usados"] = qrow_m.get("modulos_usados", qd.get("modulos_usados", 0))
            qd["modulos_min_25pct"] = qrow_m.get("modulos_min_25pct", qd.get("modulos_min_25pct", 0))

    tot_inst = sum(float(c.get("potencia_w", 0.0)) for c in (analise.get("tabela_circuitos") or []))
    analise["potencia_instalada_w"] = round(tot_inst, 1)
    analise["potencia_demandada_w"] = round(tot_inst * fd, 1)
    sys_s = str(ce.get("sistema_fornecimento", ""))
    v_ent = 380.0 if ("380" in sys_s) else (220.0 if ("220" in sys_s or "Bif" in sys_s or "Trif" in sys_s) else 127.0)
    f_ent = math.sqrt(3.0) if "Trif" in sys_s else 1.0
    analise["corrente_demandada_a"] = round(analise["potencia_demandada_w"] / max(1.0, f_ent * v_ent * 0.92), 1)

    chks = analise.setdefault("checagem_normas", [])
    chks.append({
        "verificacao": "Coordenação Tomada (10A/20A) × Cabo × Disjuntor",
        "norma": "ABNT NBR 14136 / NBR 5410 (5.3.4)",
        "status": "✅ APROVADO" if n_disj_acima_tom == 0 else "⚠️ ALERTA",
        "detalhe": (
            "Todos os circuitos de tomadas possuem disjuntor e cabo compatíveis com a corrente das tomadas."
            if n_disj_acima_tom == 0
            else f"{n_disj_acima_tom} circuito(s) com disjuntor acima da corrente nominal das tomadas instaladas — divida o circuito ou especifique tomada 20A."
        ),
    })
    chks.append({
        "verificacao": "Conferência de Carga Simultânea por Circuito (Aquecimento)",
        "norma": "ABNT NBR 5410 (Tabela 36 / Fc)",
        "status": "✅ APROVADO" if n_sobrecargas == 0 else "⚠️ ALERTA",
        "detalhe": (
            "Mesmo com todas as tomadas/pontos do circuito em uso simultâneo, a carga permanece dentro da capacidade do cabo/disjuntor."
            if n_sobrecargas == 0
            else f"{n_sobrecargas} circuito(s) podem sofrer sobrecarga/desarme se todas as tomadas forem usadas simultaneamente — veja a coluna 'Uso Simult. (%)' na Tabela 1."
        ),
    })
    if n_misturados > 0:
        chks.append({
            "verificacao": "Separação de Circuitos de Iluminação e Tomadas",
            "norma": "ABNT NBR 5410 (Item 9.5.3.1)",
            "status": "❌ REPROVADO",
            "detalhe": f"{n_misturados} circuito(s) misturam iluminação e tomadas no mesmo disjuntor — separe em circuitos independentes.",
        })

    # Checagem NBR 5410: Caixas 4x2/4x4 com teclas vindas de Quadros de Luz diferentes
    caixas_mq = sync_teclas["caixas_multi_quadro"]
    if caixas_mq:
        det_mq = "; ".join(f"{c['id']} ({c['ambiente'] or c['caixa']}: {' + '.join(c['quadros'])})" for c in caixas_mq[:6])
        chks.append({
            "verificacao": "Caixas de Interruptores Alimentadas por Múltiplos Quadros",
            "norma": "ABNT NBR 5410 (6.2.11 / 5.1.2.2)",
            "status": "⚠️ ALERTA",
            "detalhe": (
                f"{len(caixas_mq)} caixa(s) recebem circuitos de quadros distintos ({det_mq}) — "
                "identificar claramente cada circuito/quadro no interior da caixa e garantir mesma tensão de isolamento (≥450/750V)."
            ),
        })

    # Checagem NBR 5410: Integridade das ligações Three-Way (2 pontos) e Four-Way (3+ pontos) por tecla
    al_34 = sync_teclas["alertas_3w_4w"]
    if sync_teclas["por_caixa"]:
        chks.append({
            "verificacao": "Conferência de Teclas Individuais (Simples / 3-Way / 4-Way)",
            "norma": "ABNT NBR 5410 (Comandos & Ocupação Conduítes)",
            "status": "✅ APROVADO" if not al_34 else "⚠️ ALERTA",
            "detalhe": (
                f"{len(sync_teclas['por_caixa'])} caixa(s) com interruptores sincronizadas aos quadros e conduítes dimensionados para retornos paralelos/intermediários."
                if not al_34
                else " • ".join(al_34[:5])
            ),
        })

    analise["resumo_teclas_sync"] = sync_teclas
    return analise


# ==============================================================================
# CAIXAS 4x2 / 4x4 SEM CARGA ELÉTRICA (REDE, TELEFONE, TV, PASSAGEM, DADOS/INTERFONE)
# ==============================================================================

QUADRO_SEM_LIGACAO = "Sem ligação com Quadro de Luz"
EQUIP_SEM_CARGA = "Sem Carga Elétrica (Passagem / Telecom / Dados)"
TENSAO_SEM_LABEL = "— (Sem tensão)"

FUNCOES_SEM_CARGA_EXTRA = [
    "Caixa de Passagem",
    "Caixa Cega",
    "Rede",
    "Telefone",
    "Antena TV",
    "Dados + Interfone",
    "Rede + Antena TV",
]


def expandir_opcoes_funcao_ele(lista_base: list[str] | None) -> list[str]:
    """Garante que Caixa de Passagem, Rede, Telefone, Antena TV, Dados + Interfone e Rede + Antena TV existam nas opções 4x2/4x4."""
    base = list(lista_base or [])
    for item in FUNCOES_SEM_CARGA_EXTRA:
        if item not in base:
            base.append(item)
    return base


def eh_funcao_sem_carga_eletrica(funcao: str) -> bool:
    """
    Identifica caixas 4x2/4x4 passivas ou de sinais (Rede, Telefone, Antena TV,
    Caixa de Passagem, Caixa Cega, Dados + Interfone, Rede + Antena TV)
    que não possuem tomadas de energia nem interruptores — logo sem carga (W) e sem tensão (V).
    """
    fu = str(funcao or "").strip().upper()
    if not fu:
        return False
    # Se possui tomada de força, interruptor ou campainha, é ponto energizado
    if any(k in fu for k in ("TOMAD", "INTERR", "CAMPAINH", "EXAUST", "DIMMER", "SENSOR")):
        return False
    return any(
        k in fu
        for k in (
            "REDE",
            "RJ45",
            "TELEF",
            "ANTENA",
            "TV",
            "PASSAGEM",
            "CAIXA CEGA",
            "CEGA",
            "DADOS",
            "INTERF",
            "HDMI",
            "FIBRA",
            "COAX",
        )
    )


def eh_ponto_sem_quadro(el: dict) -> bool:
    """Retorna True se o ponto foi configurado sem ligação com Quadro de Luz."""
    if not isinstance(el, dict):
        return False
    if bool(el.get("sem_quadro_luz", False)):
        return True
    qid = str(el.get("quadro_id") or "").strip().upper()
    return qid in ("", "SEM_QUADRO", "NENHUM", "NONE", "—") or qid.startswith("SEM LIG") or qid.startswith("SEM QUADRO")


def eh_ponto_sem_carga(el: dict) -> bool:
    """Retorna True se o ponto não possui carga elétrica (W) nem tensão (V)."""
    if not isinstance(el, dict):
        return False
    return eh_ponto_sem_quadro(el) or eh_funcao_sem_carga_eletrica(el.get("funcao", ""))


def normalizar_pontos_eletricos_seguro(
    dados: dict,
    cfg_global: dict,
    mel_mod,
    cele_mod=None,
) -> None:
    """
    Executa a normalização padrão da NBR 5410 preservando:
      1) Pontos passivos / telecom / passagem (`Rede`, `Telefone`, `Antena TV`,
         `Caixa de Passagem`, `Caixa Cega`, `Dados + Interfone`, `Rede + Antena TV`):
         sempre sem carga (0 W), sem tensão (0 V), e com `Sem ligação com Quadro de Luz`
         por padrão (respeitando se o usuário optar por vincular a algum quadro manualmente);
      2) Qualquer caixa explicitamente marcada como `Sem ligação com Quadro de Luz`:
         sem circuito, 0 W e sem tensão (0 V);
      3) Tensão 110 V em pontos energizados quando escolhida manualmente.
    """
    snap = {}
    for el in dados.get("eletrica", []):
        eid = el.get("id")
        snap[eid] = {
            "sem_quadro_explicit": el.get("sem_quadro_luz", None),
            "quadro_id": str(el.get("quadro_id") or ""),
            "circuito": str(el.get("circuito") or ""),
            "tensao_v": int(el.get("tensao_v") or 0),
            "potencia_w": el.get("potencia_w", None),
            "equipamento": str(el.get("equipamento") or ""),
            "teclas_config": el.get("teclas_config"),
            "n_teclas_manual": el.get("n_teclas_manual"),
        }

    if mel_mod is not None and hasattr(mel_mod, "normalizar_pontos_eletricos_projeto"):
        mel_mod.normalizar_pontos_eletricos_projeto(dados, cfg_global)

    for el in dados.get("eletrica", []):
        eid = el.get("id")
        st_ant = snap.get(eid, {})
        func_passiva = eh_funcao_sem_carga_eletrica(el.get("funcao", ""))
        qid_ant_u = st_ant.get("quadro_id", "").strip().upper()
        era_sem_q = (
            st_ant.get("sem_quadro_explicit") is True
            or qid_ant_u.startswith("SEM LIG")
            or qid_ant_u.startswith("SEM QUADRO")
            or qid_ant_u in ("SEM_QUADRO", "NENHUM", "—")
        )

        if func_passiva:
            # Sempre sem carga elétrica (W) e sem tensão (V)
            el["potencia_w"] = 0.0
            el["tensao_v"] = 0
            el["qtd_tomadas_20a"] = 0
            el["qtd_tomadas_220v"] = 0
            el["equipamento"] = EQUIP_SEM_CARGA
            if st_ant.get("sem_quadro_explicit") is False and not era_sem_q and qid_ant_u:
                el["sem_quadro_luz"] = False
                el["quadro_id"] = st_ant["quadro_id"]
                el["circuito"] = st_ant["circuito"]
            else:
                el["sem_quadro_luz"] = True
                el["quadro_id"] = QUADRO_SEM_LIGACAO
                el["circuito"] = ""
        elif era_sem_q:
            el["sem_quadro_luz"] = True
            el["quadro_id"] = QUADRO_SEM_LIGACAO
            el["circuito"] = ""
            el["equipamento"] = EQUIP_SEM_CARGA
            el["potencia_w"] = 0.0
            el["tensao_v"] = 0
            el["qtd_tomadas_20a"] = 0
            el["qtd_tomadas_220v"] = 0
        else:
            el["sem_quadro_luz"] = False
            if st_ant.get("tensao_v") == 110:
                el["tensao_v"] = 110
        if st_ant.get("teclas_config") is not None:
            el["teclas_config"] = st_ant["teclas_config"]
        if st_ant.get("n_teclas_manual") is not None:
            el["n_teclas_manual"] = st_ant["n_teclas_manual"]

    sincronizar_teclas_interruptores_com_eletrica(dados, cfg_global, cele_mod=cele_mod)


def filtrar_dados_eletricos_com_quadro(dados: dict) -> dict:
    """
    Retorna cópia rasa de `dados` contendo em `eletrica`:
    - APENAS pontos energizados ligados a um Quadro de Luz (exclui Rede, TV, Passagem, Sem Quadro);
    - Para caixas com teclas individuais de interruptores (`teclas_config`) vindas de múltiplos Quadros/Circuitos,
      expande ramais de comando de 0 W para cada (Quadro, Circuito) distinto, garantindo que o roteamento 3D
      de eletrodutos e as distâncias de circuito alcancem a caixa a partir de TODOS os quadros envolvidos
      sem duplicar carga elétrica.
    """
    if not isinstance(dados, dict):
        return dados

    qs_ativos = [
        str(q.get("id") or "QDG").strip()
        for q in (dados.get("quadros_eletricos") or [])
        if q.get("ativo", True) and str(q.get("tipo") or "").upper() != "ENTRADA"
    ] or ["QDG"]

    ele_filtrada = []
    for el in dados.get("eletrica", []):
        if eh_ponto_sem_carga(el):
            continue
        slots = _extrair_slots_efetivos_caixa(dados, el, ids_q_ativos=qs_ativos)
        eh_so_int = eh_caixa_somente_interruptor(el)

        if eh_so_int and slots:
            vistos_qc: set[tuple[str, str]] = set()
            for idx_s, sl in enumerate(slots):
                k_qc = (sl["quadro_id"].upper(), sl["circuito"].upper())
                if k_qc in vistos_qc:
                    continue
                vistos_qc.add(k_qc)
                cop = dict(el)
                cop["id"] = el["id"] if idx_s == 0 else f"{el['id']}·{sl['quadro_id']}/{sl['circuito']}"
                cop["quadro_id"] = sl["quadro_id"]
                cop["circuito"] = sl["circuito"]
                cop["potencia_w"] = 0.0
                cop["equipamento"] = EQUIP_COMANDO_ILUM
                cop["_virtual_tecla_slot"] = (idx_s > 0)
                cop["_origem_caixa_id"] = el["id"]
                ele_filtrada.append(cop)
        else:
            ele_filtrada.append(el)
            if slots:
                q_base = str(el.get("quadro_id") or qs_ativos[0]).strip().upper()
                c_base = str(el.get("circuito") or "C01").strip().upper()
                vistos_qc = {(q_base, c_base)}
                for sl in slots:
                    k_qc = (sl["quadro_id"].upper(), sl["circuito"].upper())
                    if k_qc in vistos_qc:
                        continue
                    vistos_qc.add(k_qc)
                    cop = dict(el)
                    cop["id"] = f"{el['id']}·{sl['quadro_id']}/{sl['circuito']}"
                    cop["quadro_id"] = sl["quadro_id"]
                    cop["circuito"] = sl["circuito"]
                    cop["potencia_w"] = 0.0
                    cop["funcao"] = "Interruptor Simples"
                    cop["equipamento"] = EQUIP_COMANDO_ILUM
                    cop["_virtual_tecla_slot"] = True
                    cop["_origem_caixa_id"] = el["id"]
                    ele_filtrada.append(cop)

    return {**dados, "eletrica": ele_filtrada, "_eletrica_original": list(dados.get("eletrica") or [])}
