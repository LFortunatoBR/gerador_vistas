"""
Motor de Análises Ambientais Integrado ao Modelo BIM:
1. Análise Luminotécnica por Ambiente (NBR ISO/CIE 8995-1 — Lux médio, W/m², Drivers/Fontes LED)
2. Análise Térmica / Resfriamento por Ambiente (Carga Térmica em BTU/h, insolação real pelas janelas,
   ocupação, iluminação e comparação automática com o HVAC modelado).
"""

import math
import unicodedata

from catalogos.catalogo_infra import (
    CAPACIDADES_COMERCIAIS_BTU,
    LUX_ALVO_POR_AMBIENTE,
)
from motores.motor_gesso_iluminacao import (
    calcular_perimetro_led_gesso,
    normalizar_gesso_complexo,
    normalizar_ponto_iluminacao,
)
from motores.motor_infra_hvac import normalizar_equipamento_hvac


def _norm_txt(s: str) -> str:
    s_n = unicodedata.normalize("NFKD", str(s or "")).encode("ASCII", "ignore").decode("ASCII")
    return s_n.upper().strip()


def lux_alvo_ambiente(nome_amb: str) -> tuple[float, str]:
    nu = _norm_txt(nome_amb)
    for chaves, lux, ref in LUX_ALVO_POR_AMBIENTE:
        if any(k in nu for k in chaves):
            return lux, ref
    return 150.0, "Uso Residencial Geral (150 lux)"


def analisar_iluminacao_projeto(dados: dict, cfg_global: dict, fator_manutencao: float = 0.80) -> dict:
    """
    Calcula o balanço luminotécnico por ambiente usando o método dos lúmens simplificado:
      E_med (lux) = (Fluxo_total_lm * Fu * Fm) / Area_m2
    Inclui dimensionamento automático de fontes/drivers para todas as fitas de LED (12V e 24V) com folga de 20%.
    """
    ambientes = dados.get("ambientes", [])
    amb_por_nome = {a["nome"]: a for a in ambientes}
    z_laje = float(cfg_global.get("nivel_laje_sup", 2.90))

    # Mapeia luminárias e gesso complexo por ambiente
    ilum_por_amb: dict[str, list[dict]] = {a["nome"]: [] for a in ambientes}
    gesso_por_amb: dict[str, list[dict]] = {a["nome"]: [] for a in ambientes}

    for i, il_in in enumerate(dados.get("iluminacao", []), start=1):
        il = normalizar_ponto_iluminacao(dict(il_in), idx=i)
        if not il["ativo"]:
            continue
        if il["ambiente"] in ilum_por_amb:
            ilum_por_amb[il["ambiente"]].append(il)

    for i, g_in in enumerate(dados.get("gesso_complexo", []), start=1):
        g = normalizar_gesso_complexo(dict(g_in), idx=i)
        if not g["ativo"]:
            continue
        if g["ambiente"] in gesso_por_amb:
            gesso_por_amb[g["ambiente"]].append(g)

    linhas_amb = []
    drivers_led = []
    pot_total_projeto = 0.0
    lm_total_projeto = 0.0

    for amb in ambientes:
        nome = amb["nome"]
        area = max(0.5, float(amb.get("area", 1.0)))
        bx0, by0, bx1, by1 = amb.get("bounds", [0, 0, 2, 2])
        lx, ly = max(0.8, bx1 - bx0), max(0.8, by1 - by0)
        z_p = float(amb.get("nivel_piso", 0.0))
        h_teto = float(amb.get("altura_gesso", z_laje - z_p)) if amb.get("tem_gesso", True) else max(2.2, z_laje - z_p)
        h_util = max(1.2, h_teto - 0.75)  # plano de trabalho a 0.75m

        # Índice do recinto K = (a*b) / (h*(a+b)) -> estima Fator de Utilização (Fu) entre 0.48 e 0.78
        k_recinto = (lx * ly) / max(0.5, h_util * (lx + ly))
        fu = max(0.48, min(0.78, 0.42 + 0.16 * min(k_recinto, 2.25)))

        fluxo_lm = 0.0
        pot_w = 0.0
        qtd_pontos = 0
        led_m_total = 0.0
        pot_led_12v = 0.0
        pot_led_24v = 0.0

        for il in ilum_por_amb[nome]:
            if il["linear"]:
                comp = il["comprimento_m"]
                pw = il["potencia_w"] * comp
                fl = il["fluxo_lm"] * comp * 0.75  # perda difusor/indireta
                led_m_total += comp
                if il["tensao"] == "12V":
                    pot_led_12v += pw
                else:
                    pot_led_24v += pw
            else:
                q = il["qtd_no_ponto"]
                pw = il["potencia_w"] * q
                fl = il["fluxo_lm"] * q
                qtd_pontos += q
            pot_w += pw
            fluxo_lm += fl

        for g in gesso_por_amb[nome]:
            comp_g, _ = calcular_perimetro_led_gesso(g, amb)
            if comp_g > 0.05 and g["potencia_led_wm"] > 0:
                pw_g = comp_g * g["potencia_led_wm"]
                fl_g = comp_g * g["fluxo_led_lmm"] * 0.62  # luz indireta rebatida no forro
                pot_w += pw_g
                fluxo_lm += fl_g
                led_m_total += comp_g
                if g["tensao_led"] == "12V":
                    pot_led_12v += pw_g
                else:
                    pot_led_24v += pw_g

        lux_est = (fluxo_lm * fu * fator_manutencao) / area if fluxo_lm > 0 else 0.0
        lux_alvo, ref_norma = lux_alvo_ambiente(nome)
        razao = lux_est / max(1.0, lux_alvo)
        if fluxo_lm <= 0.1:
            status = "Sem Iluminação"
        elif razao < 0.85:
            status = "Abaixo da Norma"
        elif razao <= 1.35:
            status = "Adequado"
        else:
            status = "Acima / Intenso"

        lm_faltantes = max(0.0, (lux_alvo * area) / max(0.2, fu * fator_manutencao) - fluxo_lm)
        pot_total_projeto += pot_w
        lm_total_projeto += fluxo_lm

        linhas_amb.append(
            {
                "ambiente": nome,
                "area_m2": round(area, 2),
                "pe_direito_m": round(h_teto, 2),
                "pontos_luz": qtd_pontos,
                "fita_led_m": round(led_m_total, 2),
                "potencia_w": round(pot_w, 1),
                "densidade_wm2": round(pot_w / area, 2),
                "fluxo_lm": round(fluxo_lm, 0),
                "lux_alvo": round(lux_alvo, 0),
                "lux_estimado": round(lux_est, 0),
                "status": status,
                "lm_sugerido_add": round(lm_faltantes, 0),
                "referencia": ref_norma,
            }
        )

        for tensao_str, pw_t in (("12V", pot_led_12v), ("24V", pot_led_24v)):
            if pw_t > 0.5:
                v_num = 12.0 if tensao_str == "12V" else 24.0
                pw_proj = pw_t * 1.20  # margem de segurança de 20% para fonte chaveada
                amp_proj = pw_proj / v_num
                # Potências comerciais típicas de drivers
                comerciais = [30, 60, 100, 120, 150, 200, 240, 300, 360, 480]
                driver_w = next((c for c in comerciais if c >= pw_proj), int(math.ceil(pw_proj / 60.0) * 60))
                drivers_led.append(
                    {
                        "ambiente": nome,
                        "tensao": tensao_str,
                        "potencia_real_w": round(pw_t, 1),
                        "potencia_com_folga_w": round(pw_proj, 1),
                        "corrente_min_a": round(amp_proj, 2),
                        "fonte_sugerida": f"Fonte {tensao_str} {driver_w}W ({driver_w / v_num:.1f}A)",
                    }
                )

    return {
        "ambientes": linhas_amb,
        "drivers_led": drivers_led,
        "potencia_total_w": round(pot_total_projeto, 1),
        "fluxo_total_lm": round(lm_total_projeto, 0),
    }


def _selecionar_btu_comercial(carga_btu: float) -> int:
    for cap in CAPACIDADES_COMERCIAIS_BTU:
        if cap >= carga_btu:
            return cap
    return int(math.ceil(carga_btu / 12000.0) * 12000)


def analisar_resfriamento_projeto(
    dados: dict,
    cfg_global: dict,
    insolacao_padrao: str = "Sol da Tarde (Oeste / Norte Forte)",
    pessoas_por_amb: dict[str, int] | None = None,
    equip_w_por_amb: dict[str, float] | None = None,
    ultimo_pavimento: bool = True,
) -> dict:
    """
    Calcula a carga térmica residencial estimada (BTU/h) por ambiente integrando:
    - Área e pé-direito real (fator volumétrico para pés-direitos > 2.80m)
    - Área real de janelas/envidraçamento já modelada em `dados['esquadrias']`
    - Insolação / cobertura direta (último pavimento sob laje/telhado)
    - Pessoas (600 BTU/h por ocupante além do primeiro)
    - Dissipação térmica de iluminação instalada + eletrônicos (3.412 BTU/h por Watt)
    - Comparação direta com os equipamentos já inseridos em `dados['hvac']`
    """
    ambientes = dados.get("ambientes", [])
    z_laje = float(cfg_global.get("nivel_laje_sup", 2.90))
    pessoas_map = pessoas_por_amb or {}
    equip_map = equip_w_por_amb or {}

    # Base de BTU/m² segundo insolação
    if "Tarde" in insolacao_padrao:
        btu_m2_base = 800.0
        btu_vidro_m2 = 1100.0
    elif "Manhã" in insolacao_padrao:
        btu_m2_base = 650.0
        btu_vidro_m2 = 750.0
    else:
        btu_m2_base = 600.0
        btu_vidro_m2 = 500.0

    # Iluminação já calculada
    res_luz = analisar_iluminacao_projeto(dados, cfg_global)
    pot_luz_amb = {r["ambiente"]: r["potencia_w"] for r in res_luz["ambientes"]}

    # Área real de janelas por ambiente
    vidro_por_amb: dict[str, float] = {a["nome"]: 0.0 for a in ambientes}
    for e in dados.get("esquadrias", []):
        if not e.get("ativa", True) or e.get("tipo") != "Janela":
            continue
        an = str(e.get("ambiente", ""))
        if an in vidro_por_amb:
            vidro_por_amb[an] += float(e.get("largura", 0.0)) * float(e.get("altura", 0.0))

    # Capacidade HVAC já instalada por ambiente
    hvac_btu_amb: dict[str, int] = {a["nome"]: 0 for a in ambientes}
    hvac_pot_amb: dict[str, int] = {a["nome"]: 0 for a in ambientes}
    for i, eq_in in enumerate(dados.get("hvac", []), start=1):
        eq = normalizar_equipamento_hvac(dict(eq_in), idx=i)
        if not eq["ativo"] or eq["tipo"] == "condensadora":
            continue
        if eq["ambiente"] in hvac_btu_amb:
            hvac_btu_amb[eq["ambiente"]] += eq["btu"]
            hvac_pot_amb[eq["ambiente"]] += eq["potencia_w"]

    linhas = []
    btu_rec_total = 0
    btu_inst_total = 0
    pot_hvac_total_w = 0

    for amb in ambientes:
        nome = amb["nome"]
        nu = _norm_txt(nome)
        area = max(0.5, float(amb.get("area", 1.0)))
        z_p = float(amb.get("nivel_piso", 0.0))
        h_teto = float(amb.get("altura_gesso", z_laje - z_p)) if amb.get("tem_gesso", True) else max(2.2, z_laje - z_p)

        # Fator volumétrico se pé-direito > 2.80m
        fator_pd = max(1.0, h_teto / 2.80)
        fator_cobertura = 1.12 if ultimo_pavimento else 1.00

        # Ocupação padrão inteligente por tipo de cômodo
        if nome in pessoas_map:
            n_pess = max(1, int(pessoas_map[nome]))
        elif any(k in nu for k in ("SALA", "ESTAR", "JANTAR", "GOURMET")):
            n_pess = max(2, int(round(area / 5.0)))
        elif any(k in nu for k in ("QUARTO", "SUITE", "DORMIT")):
            n_pess = 2
        else:
            n_pess = 1

        eq_w = float(equip_map.get(nome, 250.0 if any(k in nu for k in ("SALA", "COZINH", "ESCRIT")) else 120.0))
        luz_w = float(pot_luz_amb.get(nome, 0.0))
        area_vidro = round(vidro_por_amb.get(nome, 0.0), 2)

        q_area = area * btu_m2_base * fator_pd * fator_cobertura
        q_vidro = area_vidro * btu_vidro_m2
        q_pessoas = max(0, n_pess - 1) * 600.0
        q_cargas_int = (eq_w + luz_w) * 3.412

        carga_total = round(q_area + q_vidro + q_pessoas + q_cargas_int, 0)
        btu_rec = _selecionar_btu_comercial(carga_total)
        btu_inst = int(hvac_btu_amb.get(nome, 0))
        pot_inst = int(hvac_pot_amb.get(nome, 0))

        climatizavel = not any(k in nu for k in ("BANH", "LAVAB", "WC", "CIRCUL", "CORRED", "GARAG", "LAVAND", "VARAND", "SACAD"))

        if btu_inst == 0:
            status = "Sem AC" if climatizavel else "Opcional"
        elif btu_inst < carga_total * 0.90:
            status = "Subdimensionado"
        elif btu_inst <= carga_total * 1.45:
            status = "Adequado"
        else:
            status = "Superdimensionado"

        if climatizavel:
            btu_rec_total += btu_rec
        btu_inst_total += btu_inst
        pot_hvac_total_w += pot_inst

        linhas.append(
            {
                "ambiente": nome,
                "climatizavel": climatizavel,
                "area_m2": round(area, 2),
                "pe_direito_m": round(h_teto, 2),
                "area_janelas_m2": area_vidro,
                "pessoas": n_pess,
                "carga_termica_btu": int(carga_total),
                "btu_recomendado": int(btu_rec),
                "btu_instalado": btu_inst,
                "potencia_hvac_w": pot_inst,
                "status": status,
            }
        )

    return {
        "ambientes": linhas,
        "btu_recomendado_total": btu_rec_total,
        "btu_instalado_total": btu_inst_total,
        "potencia_hvac_total_w": pot_hvac_total_w,
    }
