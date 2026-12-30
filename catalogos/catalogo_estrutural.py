"""
Catálogos Técnicos de Engenharia Estrutural & Geotecnia (Normas ABNT Brasileiras):
- Solos Brasileiros e tensões admissíveis (ABNT NBR 6122 / SPT);
- Velocidades Básicas do Vento por UF / Região (ABNT NBR 6123 — Isopletas V0);
- Classes de Agressividade Ambiental (CAA I a IV — NBR 6118);
- Cargas Acidentais por Uso da Edificação (ABNT NBR 6120:2019);
- Concretos Estruturais C20 a C50 (NBR 6118 / NBR 8953);
- Ferragens / Aços CA-50, CA-60 e Telas Soldadas (NBR 7480);
- Alvenarias, Tijolos e Blocos (NBR 6120);
- Sistemas de Lajes e Vigotas Treliçadas / Steel Deck (NBR 14859 / NBR 6118);
- Perfis Metálicos Gerdau (W, HP, Metalon/Tubular, UDC) e Aços Estruturais (ASTM A36, A572 Gr.50, USI SAC-350 — NBR 8800);
- Madeiras Estruturais Brasileiras e MLC (ABNT NBR 7190:2022).
"""

# 1. SOLOS & FUNDAÇÕES (ABNT NBR 6122)
CATALOGO_SOLOS = {
    "Areia Fofa / Aterro Arenoso (SPT 2–4)": {
        "spt_tipico": 3, "sigma_adm_kpa": 80.0, "peso_esp_kn_m3": 17.0, "empolamento_pct": 18.0, "compactacao_pct": 10.0,
        "fundacao_rec": "Estaca Escavada / Hélice Contínua ou Radier Enrijecido",
        "fundacoes_possiveis": ["Estaca Hélice Contínua", "Estaca Escavada (Broca)", "Radier Armado", "Estaca Raiz"],
        "obs": "Baixa capacidade superficial; risco de recalque diferencial sob sapatas isoladas.",
    },
    "Areia Medianamente Compacta (SPT 5–12) — Típico Litoral/Maricá": {
        "spt_tipico": 9, "sigma_adm_kpa": 180.0, "peso_esp_kn_m3": 18.5, "empolamento_pct": 20.0, "compactacao_pct": 12.0,
        "fundacao_rec": "Sapata Isolada / Radier (se NA profundo) ou Estaca Hélice/Escavada (se NA raso)",
        "fundacoes_possiveis": ["Sapata Isolada", "Radier Armado", "Estaca Hélice Contínua", "Estaca Escavada (Broca)"],
        "obs": "Bom comportamento drenado; conferir profundidade do lençol freático em áreas litorâneas.",
    },
    "Areia Compacta / Muito Compacta (SPT 15–35)": {
        "spt_tipico": 22, "sigma_adm_kpa": 320.0, "peso_esp_kn_m3": 19.5, "empolamento_pct": 22.0, "compactacao_pct": 10.0,
        "fundacao_rec": "Sapata Isolada ou Sapata Corrida (Fundação Direta Econômica)",
        "fundacoes_possiveis": ["Sapata Isolada", "Sapata Corrida", "Radier Armado"],
        "obs": "Excelente resistência superficial para edificações térreas e multipavimentos leves.",
    },
    "Argila Mole / Solo Orgânico / Turfa (SPT 1–3)": {
        "spt_tipico": 2, "sigma_adm_kpa": 45.0, "peso_esp_kn_m3": 15.5, "empolamento_pct": 30.0, "compactacao_pct": 25.0,
        "fundacao_rec": "Fundação Profunda Obrigatória (Estaca Hélice Contínua / Pré-Moldada até impenetrável)",
        "fundacoes_possiveis": ["Estaca Hélice Contínua", "Estaca Pré-Moldada de Concreto", "Estaca Raiz"],
        "obs": "PROIBIDO sapata rasa: risco severo de ruptura e recalques contínuos por adensamento.",
    },
    "Argila Média / Silte Argiloso (SPT 6–10)": {
        "spt_tipico": 8, "sigma_adm_kpa": 140.0, "peso_esp_kn_m3": 18.0, "empolamento_pct": 28.0, "compactacao_pct": 18.0,
        "fundacao_rec": "Sapata Isolada (obras até 2 pav.) ou Estaca Escavada / Hélice Contínua (3+ pav.)",
        "fundacoes_possiveis": ["Sapata Isolada", "Radier Armado", "Estaca Escavada (Broca)", "Estaca Hélice Contínua"],
        "obs": "Atenção à perda de resistência se saturada; prever drenagem perimetral.",
    },
    "Argila Rija / Dura ou Solo Residual / Saibro (SPT 12–28)": {
        "spt_tipico": 18, "sigma_adm_kpa": 260.0, "peso_esp_kn_m3": 19.0, "empolamento_pct": 30.0, "compactacao_pct": 15.0,
        "fundacao_rec": "Sapata Isolada / Sapata Corrida ou Tubulão a Céu Aberto (acima do NA)",
        "fundacoes_possiveis": ["Sapata Isolada", "Sapata Corrida", "Tubulão a Céu Aberto", "Estaca Escavada (Broca)"],
        "obs": "Solo coesivo de ótima estabilidade para escavação de valas e sapatas diretas.",
    },
    "Aterro Não Controlado / Entulho": {
        "spt_tipico": 2, "sigma_adm_kpa": 40.0, "peso_esp_kn_m3": 16.5, "empolamento_pct": 25.0, "compactacao_pct": 22.0,
        "fundacao_rec": "Transpassar camada de aterro com Estacas (Hélice / Raiz / Escavada) ou Troca de Solo",
        "fundacoes_possiveis": ["Estaca Hélice Contínua", "Estaca Raiz", "Estaca Escavada (Broca)"],
        "obs": "Aterros não compactados exigem fundação profunda ancorada no terreno natural firme.",
    },
    "Rocha Alterada / Rocha Sã (SPT > 40)": {
        "spt_tipico": 50, "sigma_adm_kpa": 800.0, "peso_esp_kn_m3": 24.0, "empolamento_pct": 45.0, "compactacao_pct": 5.0,
        "fundacao_rec": "Sapata Direta / Bloco Ancorado sobre Rocha",
        "fundacoes_possiveis": ["Sapata Isolada", "Sapata Corrida", "Estaca Raiz (em rocha inclinada)"],
        "obs": "Altíssima capacidade portante; prever chumbamento se houver inclinação acentuada.",
    },
}

# 2. VELOCIDADE BÁSICA DO VENTO V0 (ABNT NBR 6123 — ISOPLETAS DO BRASIL)
CATALOGO_VENTO_UF = {
    "RJ — Maricá / Niterói / Rio de Janeiro (Litoral)": {"v0_ms": 35.0, "caa_sug": "CAA III — Forte (Marinha / Litoral)"},
    "RJ — Região Serrana / Interior": {"v0_ms": 35.0, "caa_sug": "CAA II — Moderada (Urbana)"},
    "SP — Capital / Litoral / Interior": {"v0_ms": 40.0, "caa_sug": "CAA II — Moderada (Urbana)"},
    "MG — Belo Horizonte / Interior": {"v0_ms": 35.0, "caa_sug": "CAA II — Moderada (Urbana)"},
    "ES — Vitória / Litoral": {"v0_ms": 35.0, "caa_sug": "CAA III — Forte (Marinha / Litoral)"},
    "PR — Curitiba / Oeste": {"v0_ms": 45.0, "caa_sug": "CAA II — Moderada (Urbana)"},
    "SC — Florianópolis / Litoral": {"v0_ms": 45.0, "caa_sug": "CAA III — Forte (Marinha / Litoral)"},
    "RS — Porto Alegre / Fronteira": {"v0_ms": 48.0, "caa_sug": "CAA II — Moderada (Urbana)"},
    "BA / PE / CE / RN / PB / AL / SE (Nordeste)": {"v0_ms": 32.0, "caa_sug": "CAA III — Forte (Marinha / Litoral)"},
    "DF / GO / MT / MS (Centro-Oeste)": {"v0_ms": 38.0, "caa_sug": "CAA II — Moderada (Urbana)"},
    "AM / PA / RO / AC / RR / AP / TO (Norte)": {"v0_ms": 30.0, "caa_sug": "CAA II — Moderada (Urbana)"},
}

CATEGORIAS_RUGOSIDADE_NBR6123 = {
    "Cat. I — Orla Marítima / Superfície Lisa (mar/lagoa)": {"b": 1.10, "p": 0.06, "fr": 1.00},
    "Cat. II — Terreno Aberto / Poucos Obstáculos (loteamento aberto)": {"b": 1.00, "p": 0.085, "fr": 1.00},
    "Cat. III — Terreno Plano c/ Obstáculos (bairros residenciais)": {"b": 0.94, "p": 0.10, "fr": 1.00},
    "Cat. IV — Zona Urbana Densa (casas/prédios médios)": {"b": 0.86, "p": 0.12, "fr": 1.00},
    "Cat. V — Centro de Grande Metrópole (edifícios altos)": {"b": 0.74, "p": 0.15, "fr": 1.00},
}

CLASSES_AGRESSIVIDADE_NBR6118 = {
    "CAA I — Fraca (Rural / Submersa)": {"fck_min": 20, "cob_laje_mm": 20, "cob_viga_pilar_mm": 25},
    "CAA II — Moderada (Urbana)": {"fck_min": 25, "cob_laje_mm": 25, "cob_viga_pilar_mm": 30},
    "CAA III — Forte (Marinha / Litoral)": {"fck_min": 30, "cob_laje_mm": 35, "cob_viga_pilar_mm": 40},
    "CAA IV — Muito Forte (Respingos de Maré / Industrial)": {"fck_min": 40, "cob_laje_mm": 45, "cob_viga_pilar_mm": 50},
}

USOS_OBRA_NBR6120 = {
    "Residencial (Casas / Apartamentos)": {"q_kn_m2": 1.5, "revest_kn_m2": 1.0, "s3_vento": 1.00},
    "Escritórios / Salas Comerciais": {"q_kn_m2": 2.5, "revest_kn_m2": 1.2, "s3_vento": 1.00},
    "Comercial / Lojas / Restaurantes": {"q_kn_m2": 4.0, "revest_kn_m2": 1.3, "s3_vento": 1.00},
    "Garagem Veículos Leves (<= 25 kN)": {"q_kn_m2": 3.0, "revest_kn_m2": 1.0, "s3_vento": 1.00},
    "Escola / Clínica / Uso Público": {"q_kn_m2": 3.5, "revest_kn_m2": 1.2, "s3_vento": 1.10},
    "Galpão / Depósito Leve": {"q_kn_m2": 5.0, "revest_kn_m2": 0.8, "s3_vento": 0.95},
}

# 3. CONCRETOS ESTRUTURAIS (ABNT NBR 6118 / NBR 8953)
CATALOGO_CONCRETOS = {
    "C20 (fck 20 MPa — Apenas CAA I)": {"fck_mpa": 20.0, "eci_mpa": 25044.0, "ecs_mpa": 21287.0, "fctm_mpa": 2.21, "custo_m3": 470.0},
    "C25 (fck 25 MPa — Padrão Urbano CAA II)": {"fck_mpa": 25.0, "eci_mpa": 28000.0, "ecs_mpa": 24150.0, "fctm_mpa": 2.56, "custo_m3": 510.0},
    "C30 (fck 30 MPa — Recomendado Litoral CAA III)": {"fck_mpa": 30.0, "eci_mpa": 30672.0, "ecs_mpa": 26838.0, "fctm_mpa": 2.90, "custo_m3": 560.0},
    "C35 (fck 35 MPa — Médio/Alto Desempenho)": {"fck_mpa": 35.0, "eci_mpa": 33130.0, "ecs_mpa": 29403.0, "fctm_mpa": 3.21, "custo_m3": 615.0},
    "C40 (fck 40 MPa — Marinha Extrema CAA IV)": {"fck_mpa": 40.0, "eci_mpa": 35418.0, "ecs_mpa": 31876.0, "fctm_mpa": 3.51, "custo_m3": 680.0},
    "C50 (fck 50 MPa — Alta Resistência)": {"fck_mpa": 50.0, "eci_mpa": 39598.0, "ecs_mpa": 36628.0, "fctm_mpa": 4.07, "custo_m3": 790.0},
}

# 4. FERRAGENS / ARMADURAS (ABNT NBR 7480)
CATALOGO_FERRAGENS = {
    "CA-60 Ø 4.2 mm (Estribos / Tela)": {"aco": "CA-60", "fyk_mpa": 600.0, "diam_mm": 4.2, "area_cm2": 0.139, "massa_kg_m": 0.109},
    "CA-60 Ø 5.0 mm (Estribos Padrão)": {"aco": "CA-60", "fyk_mpa": 600.0, "diam_mm": 5.0, "area_cm2": 0.196, "massa_kg_m": 0.154},
    "CA-50 Ø 6.3 mm (Estribos / Distribuição)": {"aco": "CA-50", "fyk_mpa": 500.0, "diam_mm": 6.3, "area_cm2": 0.312, "massa_kg_m": 0.245},
    "CA-50 Ø 8.0 mm (Vigas Leves / Lajes)": {"aco": "CA-50", "fyk_mpa": 500.0, "diam_mm": 8.0, "area_cm2": 0.503, "massa_kg_m": 0.395},
    "CA-50 Ø 10.0 mm (Pilares / Vigas Resid.)": {"aco": "CA-50", "fyk_mpa": 500.0, "diam_mm": 10.0, "area_cm2": 0.785, "massa_kg_m": 0.617},
    "CA-50 Ø 12.5 mm (Vigas / Pilares Médios)": {"aco": "CA-50", "fyk_mpa": 500.0, "diam_mm": 12.5, "area_cm2": 1.227, "massa_kg_m": 0.963},
    "CA-50 Ø 16.0 mm (Vigas Grandes Vãos)": {"aco": "CA-50", "fyk_mpa": 500.0, "diam_mm": 16.0, "area_cm2": 2.011, "massa_kg_m": 1.578},
    "CA-50 Ø 20.0 mm (Transição / Pilares Altos)": {"aco": "CA-50", "fyk_mpa": 500.0, "diam_mm": 20.0, "area_cm2": 3.142, "massa_kg_m": 2.466},
    "CA-50 Ø 25.0 mm (Grandes Esforços)": {"aco": "CA-50", "fyk_mpa": 500.0, "diam_mm": 25.0, "area_cm2": 4.909, "massa_kg_m": 3.853},
}

# 5. TIJOLOS & ALVENARIAS (ABNT NBR 6120 — PESO COM REBOCO 2 FACES)
CATALOGO_ALVENARIAS = {
    "Tijolo Cerâmico Furado 9 cm (Parede 14 cm c/ reboco)": {"peso_kn_m2": 1.85, "esp_cm": 14.0, "fbk_mpa": 1.5},
    "Tijolo Cerâmico Furado 11,5 cm (Parede 15 cm c/ reboco)": {"peso_kn_m2": 2.10, "esp_cm": 15.0, "fbk_mpa": 1.5},
    "Tijolo Cerâmico Furado 14 cm (Parede 19 cm c/ reboco)": {"peso_kn_m2": 2.55, "esp_cm": 19.0, "fbk_mpa": 2.0},
    "Bloco Cerâmico Estrutural 14 cm": {"peso_kn_m2": 2.70, "esp_cm": 14.0, "fbk_mpa": 6.0},
    "Bloco de Concreto Vazado 14 cm (Vedação/Estrutural)": {"peso_kn_m2": 2.85, "esp_cm": 14.0, "fbk_mpa": 4.5},
    "Tijolo Maciço Comum (Parede 15 cm c/ reboco)": {"peso_kn_m2": 2.95, "esp_cm": 15.0, "fbk_mpa": 4.0},
    "Drywall / Gesso Acartonado (Parede Leve 9–12 cm)": {"peso_kn_m2": 0.45, "esp_cm": 10.0, "fbk_mpa": 0.0},
}

# 6. SISTEMAS DE LAJES & VIGOTAS (ABNT NBR 14859 / NBR 6118)
CATALOGO_LAJES_VIGOTAS = {
    "Laje Treliçada c/ EPS — Vigota TR8 (H8+4 = 12 cm)": {"h_cm": 12.0, "peso_pp_kn_m2": 2.05, "vao_max_m": 4.20, "tipo": "Concreto Armado", "ix_cm4_m": 11800.0},
    "Laje Treliçada c/ EPS — Vigota TR12 (H12+4 = 16 cm)": {"h_cm": 16.0, "peso_pp_kn_m2": 2.35, "vao_max_m": 5.40, "tipo": "Concreto Armado", "ix_cm4_m": 25500.0},
    "Laje Treliçada c/ EPS — Vigota TR16 (H16+5 = 21 cm)": {"h_cm": 21.0, "peso_pp_kn_m2": 2.75, "vao_max_m": 6.80, "tipo": "Concreto Armado", "ix_cm4_m": 52000.0},
    "Laje Treliçada c/ EPS — Vigota TR20 (H20+5 = 25 cm)": {"h_cm": 25.0, "peso_pp_kn_m2": 3.10, "vao_max_m": 8.00, "tipo": "Concreto Armado", "ix_cm4_m": 84000.0},
    "Laje Treliçada c/ Lajota Cerâmica — TR8 (H8+4 = 12 cm)": {"h_cm": 12.0, "peso_pp_kn_m2": 2.55, "vao_max_m": 4.00, "tipo": "Concreto Armado", "ix_cm4_m": 11500.0},
    "Laje Maciça Concreto Armado (h = 10 cm)": {"h_cm": 10.0, "peso_pp_kn_m2": 2.50, "vao_max_m": 4.00, "tipo": "Concreto Armado", "ix_cm4_m": 8333.0},
    "Laje Maciça Concreto Armado (h = 12 cm)": {"h_cm": 12.0, "peso_pp_kn_m2": 3.00, "vao_max_m": 4.80, "tipo": "Concreto Armado", "ix_cm4_m": 14400.0},
    "Laje Maciça Concreto Armado (h = 15 cm)": {"h_cm": 15.0, "peso_pp_kn_m2": 3.75, "vao_max_m": 6.00, "tipo": "Concreto Armado", "ix_cm4_m": 28125.0},
    "Steel Deck MF-50 (h_tot = 11 cm — Aço + Concreto)": {"h_cm": 11.0, "peso_pp_kn_m2": 2.15, "vao_max_m": 3.40, "tipo": "Aço", "ix_cm4_m": 11200.0},
    "Steel Deck MF-75 (h_tot = 14 cm — Aço + Concreto)": {"h_cm": 14.0, "peso_pp_kn_m2": 2.50, "vao_max_m": 4.60, "tipo": "Aço", "ix_cm4_m": 22800.0},
    "Assoalho / Tablado de Madeira Estrutural c/ Barrotes": {"h_cm": 16.0, "peso_pp_kn_m2": 0.95, "vao_max_m": 4.20, "tipo": "Madeira", "ix_cm4_m": 14000.0},
}

# 7. AÇOS ESTRUTURAIS & PERFIS COMERCIAIS GERDAU / TUBULARES (ABNT NBR 8800)
CATALOGO_ACOS_GRAUS = {
    "ASTM A36 / MR-250 (fy=250 MPa, fu=400 MPa)": {"fy_mpa": 250.0, "fu_mpa": 400.0, "E_mpa": 200000.0, "uso": "Perfis soldados, chapas e uso geral"},
    "ASTM A572 Gr.50 / AR-350 (fy=345 MPa, fu=450 MPa)": {"fy_mpa": 345.0, "fu_mpa": 450.0, "E_mpa": 200000.0, "uso": "Perfis Gerdau W/HP de alta resistência"},
    "USI SAC-350 / COR-TEN (fy=350 MPa, fu=500 MPa — Patinável/Litoral)": {"fy_mpa": 350.0, "fu_mpa": 500.0, "E_mpa": 200000.0, "uso": "Excelente resistência à corrosão atmosférica / litoral"},
    "ASTM A992 (fy=345 MPa, fu=450 MPa — Vigas W)": {"fy_mpa": 345.0, "fu_mpa": 450.0, "E_mpa": 200000.0, "uso": "Vigas laminadas de grandes vãos"},
    "NBR 7008 ZAR-250 (fy=250 MPa — Galvanizado Dobrado)": {"fy_mpa": 250.0, "fu_mpa": 360.0, "E_mpa": 200000.0, "uso": "Perfis U enrijecidos (Light Steel / Coberturas)"},
}

CATALOGO_PERFIS_ACO = {
    "W 150 x 13.0 (Viga Leve)": {"d_mm": 148, "bf_mm": 100, "tw_mm": 4.3, "A_cm2": 16.6, "Ix_cm4": 635, "Wx_cm3": 85.8, "Zx_cm3": 96.4, "rx_cm": 6.18, "ry_cm": 2.13, "massa_kg_m": 13.0},
    "W 150 x 18.0 (Viga/Pilar Leve)": {"d_mm": 153, "bf_mm": 102, "tw_mm": 5.8, "A_cm2": 23.4, "Ix_cm4": 939, "Wx_cm3": 122.8, "Zx_cm3": 139.4, "rx_cm": 6.34, "ry_cm": 2.19, "massa_kg_m": 18.0},
    "W 150 x 24.0 (Pilar/Viga Resid.)": {"d_mm": 160, "bf_mm": 102, "tw_mm": 6.6, "A_cm2": 31.1, "Ix_cm4": 1384, "Wx_cm3": 173.0, "Zx_cm3": 197.6, "rx_cm": 6.67, "ry_cm": 2.34, "massa_kg_m": 24.0},
    "W 200 x 19.3 (Viga Padrão 4–5m)": {"d_mm": 203, "bf_mm": 102, "tw_mm": 5.8, "A_cm2": 25.1, "Ix_cm4": 1686, "Wx_cm3": 166.1, "Zx_cm3": 190.6, "rx_cm": 8.19, "ry_cm": 2.14, "massa_kg_m": 19.3},
    "W 200 x 26.6 (Viga/Pilar Médio)": {"d_mm": 207, "bf_mm": 133, "tw_mm": 5.8, "A_cm2": 34.2, "Ix_cm4": 2611, "Wx_cm3": 252.3, "Zx_cm3": 282.5, "rx_cm": 8.73, "ry_cm": 3.12, "massa_kg_m": 26.6},
    "W 200 x 35.9 (Pilar Robusto)": {"d_mm": 201, "bf_mm": 165, "tw_mm": 6.2, "A_cm2": 45.7, "Ix_cm4": 3437, "Wx_cm3": 342.0, "Zx_cm3": 379.2, "rx_cm": 8.67, "ry_cm": 4.09, "massa_kg_m": 35.9},
    "W 250 x 32.7 (Viga Vão 5–7m)": {"d_mm": 258, "bf_mm": 146, "tw_mm": 6.1, "A_cm2": 42.1, "Ix_cm4": 4937, "Wx_cm3": 382.7, "Zx_cm3": 428.5, "rx_cm": 10.83, "ry_cm": 3.40, "massa_kg_m": 32.7},
    "W 310 x 38.7 (Viga Vão 6–8m)": {"d_mm": 310, "bf_mm": 165, "tw_mm": 5.8, "A_cm2": 49.7, "Ix_cm4": 8581, "Wx_cm3": 553.6, "Zx_cm3": 615.4, "rx_cm": 13.14, "ry_cm": 3.85, "massa_kg_m": 38.7},
    "W 360 x 44.0 (Viga Grande Vão 7–10m)": {"d_mm": 352, "bf_mm": 171, "tw_mm": 6.9, "A_cm2": 57.7, "Ix_cm4": 12258, "Wx_cm3": 696.5, "Zx_cm3": 784.3, "rx_cm": 14.58, "ry_cm": 3.79, "massa_kg_m": 44.0},
    "W 410 x 53.0 (Viga Transição / Vão 9–12m)": {"d_mm": 403, "bf_mm": 177, "tw_mm": 7.5, "A_cm2": 68.4, "Ix_cm4": 18734, "Wx_cm3": 929.7, "Zx_cm3": 1052.0, "rx_cm": 16.55, "ry_cm": 3.86, "massa_kg_m": 53.0},
    "Tubo Quadrado 150x150x4.75mm (Pilar Metalon)": {"d_mm": 150, "bf_mm": 150, "tw_mm": 9.5, "A_cm2": 27.2, "Ix_cm4": 950, "Wx_cm3": 126.7, "Zx_cm3": 148.0, "rx_cm": 5.91, "ry_cm": 5.91, "massa_kg_m": 21.4},
    "Tubo Quadrado 200x200x6.35mm (Pilar Pesado)": {"d_mm": 200, "bf_mm": 200, "tw_mm": 12.7, "A_cm2": 48.5, "Ix_cm4": 3020, "Wx_cm3": 302.0, "Zx_cm3": 354.0, "rx_cm": 7.89, "ry_cm": 7.89, "massa_kg_m": 38.1},
}

# 8. MADEIRAS ESTRUTURAIS BRASILEIRAS & MLC (ABNT NBR 7190:2022)
CATALOGO_MADEIRAS = {
    "Pinus Autoclavado (Conífera C25)": {"classe": "C25", "fc0k_mpa": 25.0, "fmk_mpa": 25.0, "fv0k_mpa": 4.0, "Ec0m_mpa": 10000.0, "dens_kg_m3": 550.0},
    "Eucalipto Citriodora / Grandis (Dicot. D30)": {"classe": "D30", "fc0k_mpa": 30.0, "fmk_mpa": 30.0, "fv0k_mpa": 5.0, "Ec0m_mpa": 13500.0, "dens_kg_m3": 750.0},
    "Angelim-Pedra / Garapa (Dicot. D40)": {"classe": "D40", "fc0k_mpa": 40.0, "fmk_mpa": 40.0, "fv0k_mpa": 6.0, "Ec0m_mpa": 15500.0, "dens_kg_m3": 830.0},
    "Itaúba / Maçaranduba (Dicot. D50)": {"classe": "D50", "fc0k_mpa": 50.0, "fmk_mpa": 50.0, "fv0k_mpa": 7.0, "Ec0m_mpa": 18500.0, "dens_kg_m3": 960.0},
    "Cumaru / Ipê (Dicot. D60 — Altíssima Resistência)": {"classe": "D60", "fc0k_mpa": 60.0, "fmk_mpa": 60.0, "fv0k_mpa": 8.0, "Ec0m_mpa": 21500.0, "dens_kg_m3": 1050.0},
    "MLC — Madeira Laminada Colada (GL28h)": {"classe": "GL28h", "fc0k_mpa": 28.0, "fmk_mpa": 28.0, "fv0k_mpa": 3.5, "Ec0m_mpa": 12600.0, "dens_kg_m3": 480.0},
    "MLC — Madeira Laminada Colada Alta (GL32h)": {"classe": "GL32h", "fc0k_mpa": 32.0, "fmk_mpa": 32.0, "fv0k_mpa": 4.0, "Ec0m_mpa": 14200.0, "dens_kg_m3": 520.0},
}

SECOES_COMERCIAIS_MADEIRA = [
    ("6 x 12 cm (Caibro / Viga Leve)", 6.0, 12.0),
    ("6 x 16 cm (Viga Leve 3m)", 6.0, 16.0),
    ("8 x 16 cm (Viga / Pilar Leve)", 8.0, 16.0),
    ("8 x 20 cm (Viga 4m)", 8.0, 20.0),
    ("10 x 20 cm (Viga / Pilar Padrão)", 10.0, 20.0),
    ("12 x 25 cm (Viga Vão 5m)", 12.0, 25.0),
    ("15 x 15 cm (Pilar Quadrado)", 15.0, 15.0),
    ("15 x 30 cm (Viga Grande Vão / MLC)", 15.0, 30.0),
    ("20 x 20 cm (Pilar Pesado)", 20.0, 20.0),
    ("20 x 40 cm (Viga MLC 7–9m)", 20.0, 40.0),
]
