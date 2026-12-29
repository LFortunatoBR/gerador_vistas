import json
import streamlit as st
import streamlit.components.v1 as components

try:
    import motor_esquadrias as mesq
except Exception:
    mesq = None

try:
    import motor_moveis as mmov
except Exception:
    mmov = None

try:
    from catalogos import catalogo_eletrica as cele
except Exception:
    cele = None

try:
    from catalogos import catalogo_infra as cinfra
except Exception:
    cinfra = None

try:
    from catalogos import catalogo_marmoraria as cmarm
except Exception:
    cmarm = None

try:
    from catalogos import catalogo_hidraulica as chidro
except Exception:
    chidro = None


OPCOES_FUNCAO_ELE_4X2_PADRAO = list(
    getattr(
        cele,
        "OPCOES_FUNCAO_ELE_4X2",
        [
            "Tomada Simples",
            "Tomada Dupla",
            "Tomada Tripla",
            "Tomada + USB",
            "2 Tomadas + USB Central",
            "Interruptor Simples",
            "Interruptor Duplo",
            "Interruptor Triplo",
            "Interruptor + Tomada",
            "1 Interruptor + 2 Tomadas",
            "Interruptor Duplo + Tomada",
            "Campainha",
            "Caixa de Passagem",
            "Caixa Cega",
            "Rede",
            "Telefone",
            "Antena TV",
            "Dados + Interfone",
            "Rede + Antena TV",
        ],
    )
)

OPCOES_FUNCAO_ELE_4X4_PADRAO = list(
    getattr(
        cele,
        "OPCOES_FUNCAO_ELE_4X4",
        OPCOES_FUNCAO_ELE_4X2_PADRAO
        + [
            "3 Interruptores + Tomada",
            "3 Interruptores + 2 Tomadas",
            "3 Interruptores + 3 Tomadas",
            "4 Interruptores + Tomada",
            "4 Interruptores + 2 Tomadas",
            "5 Interruptores",
            "5 Interruptores + Tomada",
            "6 Interruptores",
            "Dados + Interfone",
            "Rede + Antena TV",
        ],
    )
)


def _safe_json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")


def _montar_catalogos(dados: dict, opcoes_ele_4x2=None, opcoes_ele_4x4=None) -> tuple[dict, dict, dict]:
    cat_esq = {
        "tip_porta": list(getattr(mesq, "OPCOES_TIPOLOGIA_PORTA", ["Abrir (1 Folha)", "Correr (2 Folhas)"])),
        "tip_janela": list(getattr(mesq, "OPCOES_TIPOLOGIA_JANELA", ["Correr (2 Folhas)", "Basculante (1 Módulo)"])),
        "mat_porta": list(getattr(mesq, "OPCOES_MATERIAL_PORTA", ["Madeira Lisa", "Vidro Temperado"])),
        "mat_janela": list(getattr(mesq, "OPCOES_MATERIAL_JANELA", ["Alumínio + Vidro", "Vidro Temperado"])),
        "sentidos": list(getattr(mesq, "OPCOES_SENTIDO_ABERTURA", ["Direita", "Esquerda", "Simétrico / Central"])),
    }

    quadros_disp = [
        q["id"]
        for q in dados.get("quadros_eletricos", [])
        if q.get("ativo", True) and q.get("tipo") != "ENTRADA"
    ] or ["QDG"]

    equips_map = {}
    if cele is not None:
        for k_eq, v_eq in cele.CATALOGO_EQUIPAMENTOS_ELETRICOS.items():
            equips_map[k_eq] = {
                "potencia_w": float(v_eq["potencia_w"]),
                "tensao_pref": int(v_eq["tensao_pref"]),
            }
    else:
        equips_map = {
            "Tomada de Uso Geral (TUG 100 VA)": {"potencia_w": 100.0, "tensao_pref": 127},
            "Tomada Cozinha / Bancada (TUG 600 VA)": {"potencia_w": 600.0, "tensao_pref": 127},
            "Chuveiro Elétrico 6.800W": {"potencia_w": 6800.0, "tensao_pref": 220},
        }

    # Opções de iluminação do projeto para associar a interruptores
    opcoes_ilum_proj = ["Nenhuma / Não definida", "Iluminação Geral do Ambiente"]
    for il_p in dados.get("iluminacao", []):
        if il_p.get("ativo", True):
            opcoes_ilum_proj.append(f"{il_p['id']} ({il_p.get('circuito') or 'IL'}) — {il_p.get('ambiente') or 'Geral'}: {il_p.get('modelo', '')[:28]}")
    for gs_p in dados.get("gesso_complexo", []):
        if gs_p.get("ativo", True) and gs_p.get("tem_led_indireto", False):
            opcoes_ilum_proj.append(f"LED {gs_p['id']} — {gs_p.get('ambiente') or 'Geral'}: {gs_p.get('tipo_gesso', '')[:28]}")
    opcoes_ilum_proj = list(dict.fromkeys(opcoes_ilum_proj))

    _extra_passivas = [
        "Caixa de Passagem",
        "Caixa Cega",
        "Rede",
        "Telefone",
        "Antena TV",
        "Dados + Interfone",
        "Rede + Antena TV",
    ]
    _f4x2 = list(dict.fromkeys(list(opcoes_ele_4x2 or OPCOES_FUNCAO_ELE_4X2_PADRAO) + _extra_passivas))
    _f4x4 = list(dict.fromkeys(list(opcoes_ele_4x4 or OPCOES_FUNCAO_ELE_4X4_PADRAO) + _extra_passivas))
    _quadros_modal = ["Sem ligação com Quadro de Luz"] + [q for q in quadros_disp if q != "Sem ligação com Quadro de Luz"]
    _equips_modal = ["Sem Carga Elétrica (Passagem / Telecom / Dados)"] + [
        k for k in equips_map.keys() if k != "Sem Carga Elétrica (Passagem / Telecom / Dados)"
    ]
    espec_mods = dict(getattr(cele, "ESPEC_MODULOS_CAIXA", {}))
    cat_ele = {
        "f_4x2": _f4x2,
        "f_4x4": _f4x4,
        "espec_modulos": espec_mods,
        "quadros": _quadros_modal,
        "quadros_reais": quadros_disp,
        "equipamentos": _equips_modal,
        "equip_specs": equips_map,
        "opcoes_ilum_proj": opcoes_ilum_proj,
        "criterio_carga": str((st.session_state.get("cfg_global") or {}).get("eletrica_nbr5410", {}).get("criterio_carga_tomada") or "continuo_80"),
    }
    cat_mov = {
        "categorias": list(getattr(mmov, "OPCOES_CATEGORIA_MOVEL", ["Armário Baixo / Balcão", "Guarda-Roupa / Closet"])),
        "frentes": list(getattr(mmov, "OPCOES_TIPO_FRENTE", ["Portas de Abrir", "Portas de Correr", "Gavetas", "Aberto (Sem Portas)"])),
        "mat_caixa": list(getattr(mmov, "OPCOES_MATERIAL_CAIXA", ["MDF Tapuã", "MDF Branco TX"])),
        "mat_tampo": list(getattr(mmov, "OPCOES_MATERIAL_TAMPO", ["Sem Tampo", "Granito Preto São Gabriel"])),
    }
    sistemas_q = list(getattr(cele, "OPCOES_SISTEMA_FORNECIMENTO", [
        "Monofásico 127V (F+N+T)",
        "Monofásico 220V (F+N+T)",
        "Bifásico 127/220V (2F+N+T)",
        "Trifásico 127/220V (3F+N+T)",
        "Trifásico 220/380V (3F+N+T)",
    ]))
    disjs_ent = [int(x) for x in getattr(cele, "DISJUNTORES_ENTRADA_A", [32, 40, 50, 63, 70, 80, 100, 125, 150, 175, 200])]
    ce_atual = (st.session_state.get("cfg_global") or {}).get("eletrica_nbr5410") or {}
    todos_ids_q = [q["id"] for q in dados.get("quadros_eletricos", [])] or ["ENTRADA", "QDG"]
    cat_qdr = {
        "tipos": ["ENTRADA", "QDG", "QDS"],
        "pais": [""] + todos_ids_q,
        "rotas_alim": ["Teto / Acima do Gesso", "Embaixo do Chão (Piso / Subterrâneo)"],
        "sistemas": sistemas_q,
        "disjuntores_entrada": disjs_ent,
        "sistema_atual": str(ce_atual.get("sistema_fornecimento") or "Bifásico 127/220V (2F+N+T)"),
        "disjuntor_entrada_atual": int(ce_atual.get("disjuntor_entrada_a", 63)),
    }
    # Catálogo Marmoraria
    cat_mrm = {
        "tipos": list(getattr(cmarm, "OPCOES_TIPO_PECA_MARMORARIA", ["Bancada de Cozinha", "Bancada de Banheiro / Lavabo", "Soleira de Porta", "Peitoril / Pingadeira de Janela", "Tento de Box (Bagete / Divisor)", "Sóculo de Alvenaria / Pedra (Base Armário)"])),
        "pedras": list(getattr(cmarm, "OPCOES_PEDRA_MARMORARIA", ["Granito Preto São Gabriel", "Quartzo Branco Puro (Supernano)", "Mármore Branco Paraná"])),
        "superficies": list(getattr(cmarm, "OPCOES_ACABAMENTO_SUPERFICIE", ["Polido", "Escovado / Levigado (Fosco)", "Acetinado"])),
        "bordas": list(getattr(cmarm, "OPCOES_ACABAMENTO_BORDA", ["Meia-Esquadria 45°", "Reto Polido", "Com Pingadeira (Friso Inferior)"])),
        "ilhargas": list(getattr(cmarm, "OPCOES_ILHARGA", ["Sem Ilharga", "Ilharga Esquerda", "Ilharga Direita", "Ambas (Cascata / Pórtico)"])),
        "cubas": list(getattr(cmarm, "OPCOES_TIPO_CUBA", ["Sem Cuba", "Cuba Embutir Inox (50x40)", "Cuba Esculpida na Própria Pedra"])),
        "cooktops": list(getattr(cmarm, "OPCOES_TIPO_COOKTOP", ["Sem Cooktop", "Cooktop 4 Bocas (56x48)", "Cooktop 5 Bocas (73x48)"])),
    }

    # Catálogo Iluminação (inclui Ventilador de Teto c/ Luminária e Refletores Quintal)
    try:
        from motores import motor_planta_refletida_teto as _mrcp_cat
        _mrcp_cat.injetar_modelos_em_catalogo_infra()
    except Exception:
        _mrcp_cat = None
    lum_specs = {}
    if cinfra is not None and hasattr(cinfra, "CATALOGO_LUMINARIAS"):
        for k_l, v_l in cinfra.CATALOGO_LUMINARIAS.items():
            lum_specs[k_l] = {
                "potencia_w": float(v_l.get("potencia_w", 10.0)),
                "fluxo_lm": float(v_l.get("fluxo_lm", 800.0)),
                "temp_cor": str(v_l.get("temp_cor", "3000K (Branco Quente)")),
                "tensao": str(v_l.get("tensao", "Bivolt")),
                "linear": bool(v_l.get("linear", False)),
            }
    else:
        lum_specs = {
            "Spot Embutido DICROICA 7W": {"potencia_w": 7.0, "fluxo_lm": 560.0, "temp_cor": "3000K (Branco Quente)", "tensao": "Bivolt", "linear": False},
            "Plafon LED Sobrepor 24W": {"potencia_w": 24.0, "fluxo_lm": 2100.0, "temp_cor": "4000K (Branco Neutro)", "tensao": "Bivolt", "linear": False},
            "Perfil LED Embutido 24V 18W/m": {"potencia_w": 18.0, "fluxo_lm": 1600.0, "temp_cor": "3000K (Branco Quente)", "tensao": "24V", "linear": True},
        }
    if _mrcp_cat is not None:
        for _kl, _vl in _mrcp_cat.NOVOS_MODELOS_ILUMINACAO.items():
            if _kl not in lum_specs:
                lum_specs[_kl] = {"potencia_w": float(_vl.get("potencia_w", 30.0)), "fluxo_lm": float(_vl.get("fluxo_lm", 2500.0)), "temp_cor": str(_vl.get("temp_cor", "4000K (Branco Neutro)")), "tensao": str(_vl.get("tensao", "Bivolt")), "linear": bool(_vl.get("linear", False))}
    cat_ilu = {
        "modelos": list(lum_specs.keys()),
        "specs": lum_specs,
        "temp_cores": list(getattr(cinfra, "OPCOES_TEMPERATURA_COR", ["2700K (Extra Quente)", "3000K (Branco Quente)", "4000K (Branco Neutro)", "6000K (Branco Frio)"])),
        "quadros": quadros_disp,
    }

    # Catálogo HVAC (Ar-Condicionado)
    hvac_specs = {}
    if cinfra is not None and hasattr(cinfra, "CATALOGO_HVAC"):
        for k_h, v_h in cinfra.CATALOGO_HVAC.items():
            hvac_specs[k_h] = {
                "tipo": str(v_h.get("tipo", "evaporadora")),
                "btu": int(v_h.get("btu", 12000)),
                "potencia_w": int(v_h.get("potencia_w", 1080)),
                "tensao": str(v_h.get("tensao", "220V")),
                "disjuntor_a": int(v_h.get("disjuntor_a", 16)),
                "largura": float(v_h.get("largura", 0.85)),
                "profundidade": float(v_h.get("profundidade", 0.22)),
                "altura": float(v_h.get("altura", 0.30)),
            }
    else:
        hvac_specs = {
            "Split Hi-Wall 12.000 BTU/h Inverter": {"tipo": "evaporadora", "btu": 12000, "potencia_w": 1080, "tensao": "220V", "disjuntor_a": 16, "largura": 0.85, "profundidade": 0.22, "altura": 0.30},
            "Split Hi-Wall 18.000 BTU/h Inverter": {"tipo": "evaporadora", "btu": 18000, "potencia_w": 1650, "tensao": "220V", "disjuntor_a": 20, "largura": 0.98, "profundidade": 0.24, "altura": 0.32},
        }
    cat_hvc = {
        "modelos": list(hvac_specs.keys()),
        "specs": hvac_specs,
        "quadros": quadros_disp,
    }

    nos_h = dados.get("hidro_nos", [])
    pts_h = dados.get("hidro_pontos", [])
    todos_els_h = [""] + [n["id"] for n in nos_h] + [p["id"] for p in pts_h]
    cat_hid = {
        "tipos_no": list(getattr(chidro, "OPCOES_TIPO_NO_HIDRO", ["RESERVATORIO", "AQUECEDOR", "SUBIDA_AF", "COLUNA_AF", "CONEXAO_AF", "SUBIDA_AQ", "COLUNA_AQ", "CONEXAO_AQ", "TUBO_QUEDA_ESG", "CONEXAO_ESG", "CONEXAO_AP", "CAIXA_GORDURA", "CAIXA_INSPECAO", "CAIXA_PLUVIAL", "REDE_PUBLICA"])),
        "pecas": list(getattr(chidro, "OPCOES_PECAS_HIDRO", ["Torneira de Cozinha", "Torneira de Banheiro (Lavatório)", "Chuveiro (Misturador AF + AQ)"])),
        "conexoes": list(getattr(chidro, "OPCOES_CONEXAO_HIDRO", ["Joelho 90°", "Joelho 45°", "Curva 90°", "Tê 90° (Passagem Direta)", "Tê 90° (Saída Lateral — 2 Jusantes)", "Junção Y 45°", "Tê Sanitário / Curva c/ Visita", "Registro de Gaveta", "Registro de Pressão"])),
        "dns_mm": [str(x) for x in getattr(chidro, "OPCOES_DN_HIDRO_MM", [0, 20, 22, 25, 28, 32, 40, 50, 60, 75, 100, 150])],
        "todos_nos": todos_els_h,
        "cols_af": todos_els_h,
        "cols_aq": todos_els_h,
        "dest_esg": todos_els_h,
        "dest_ap": todos_els_h,
    }
    return cat_esq, cat_ele, cat_mov, cat_qdr, cat_mrm, cat_ilu, cat_hvc, cat_hid


def _montar_metadados(dados: dict) -> tuple[dict, dict, dict, dict, list[str]]:
    meta_esq = {
        e["id"]: {
            "id": e["id"],
            "tipo": e.get("tipo", "Porta"),
            "ambiente": e.get("ambiente", ""),
            "tipologia": e.get("tipologia", ""),
            "material": e.get("material", ""),
            "sentido_abertura": e.get("sentido_abertura", "Direita"),
            "bandeira_fixa": bool(e.get("bandeira_fixa", False)),
            "altura_bandeira": round(float(e.get("altura_bandeira", 0.0)), 3),
            "obs_manual": str(e.get("obs_manual", "")),
            "largura": round(float(e.get("largura", 0.80)), 3),
            "altura": round(float(e.get("altura", 2.10)), 3),
            "peitoril": round(float(e.get("peitoril", 0.0)), 3),
            "soleira": round(float(e.get("soleira", 0.0)), 3),
            "alizar_int_larg": round(float(e.get("alizar_int_larg", 0.07 if e.get("tipo") == "Porta" else 0.05)), 4),
            "alizar_int_esp": round(float(e.get("alizar_int_esp", 0.015)), 4),
            "alizar_ext_larg": round(float(e.get("alizar_ext_larg", 0.07 if e.get("tipo") == "Porta" else 0.05)), 4),
            "alizar_ext_esp": round(float(e.get("alizar_ext_esp", 0.015)), 4),
            "ativa": bool(e.get("ativa", True)),
            "layer": e.get("layer", ""),
        }
        for e in dados.get("esquadrias", [])
    }

    meta_amb = {
        a["id"]: {
            "id": a["id"],
            "nome": a["nome"],
            "area": round(float(a.get("area", 0.0)), 2),
            "nivel_piso": round(float(a.get("nivel_piso", 0.0)), 3),
            "tem_gesso": bool(a.get("tem_gesso", True)),
            "altura_gesso": round(float(a.get("altura_gesso", 2.70)), 3),
        }
        for a in dados.get("ambientes", [])
    }

    meta_ele = {
        el["id"]: {
            "id": el["id"],
            "bloco_dxf": el.get("bloco_dxf", ""),
            "ambiente": el.get("ambiente", ""),
            "caixa": el.get("caixa", "4x2"),
            "funcao": el.get("funcao", "Tomada Simples"),
            "altura_m": round(float(el.get("altura_m", 0.30)), 3),
            "sem_quadro_luz": bool(el.get("sem_quadro_luz", False)),
            "quadro_id": str(el.get("quadro_id") or ("Sem ligação com Quadro de Luz" if el.get("sem_quadro_luz") else "QDG")),
            "circuito": "" if el.get("sem_quadro_luz") else str(el.get("circuito") or ""),
            "equipamento": str(el.get("equipamento") or ("Sem Carga Elétrica (Passagem / Telecom / Dados)" if el.get("sem_quadro_luz") else "Tomada de Uso Geral (TUG 100 VA)")),
            "potencia_w": 0.0 if el.get("sem_quadro_luz") else round(float(el.get("potencia_w", 100.0) or 0.0), 1),
            "tensao_v": 0 if el.get("sem_quadro_luz") else int(el.get("tensao_v") if el.get("tensao_v") is not None else 127),
            "qtd_tomadas_20a": int(el.get("qtd_tomadas_20a", 0) or 0),
            "qtd_tomadas_220v": int(el.get("qtd_tomadas_220v", 0) or 0),
            "comando_iluminacao": str(el.get("comando_iluminacao") or ""),
            "comanda_exaustor": bool(el.get("comanda_exaustor", False)),
            "rotacao_graus": round(float(el.get("rotacao_graus", 0.0)) % 360.0, 1),
            "obs": str(el.get("obs") or ""),
            "ativa": bool(el.get("ativa", True)),
        }
        for el in dados.get("eletrica", [])
    }

    meta_mov = {
        m["id"]: {
            "id": m["id"],
            "nome": m.get("nome", m["id"]),
            "categoria": m.get("categoria", "Armário Baixo / Balcão"),
            "ambiente": m.get("ambiente", ""),
            "tipo_frente": m.get("tipo_frente", "Portas de Abrir"),
            "portas_abertas": bool(m.get("portas_abertas", False)),
            "material_caixa": m.get("material_caixa", "MDF Tapuã"),
            "material_tampo": m.get("material_tampo", "Sem Tampo"),
            "largura": round(float(m.get("largura", 1.20)), 3),
            "profundidade": round(float(m.get("profundidade", 0.60)), 3),
            "altura": round(float(m.get("altura", 0.90)), 3),
            "z_base": round(float(m.get("z_base", 0.0)), 3),
            "cx": round(float(m.get("cx", 0.0)), 4),
            "cy": round(float(m.get("cy", 0.0)), 4),
            "rotacao_graus": round(float(m.get("rotacao_graus", 0.0)), 1),
            "qtd_modulos": int(m.get("qtd_modulos", 2)),
            "qtd_prateleiras": int(m.get("qtd_prateleiras", 1)),
            "qtd_gavetas": int(m.get("qtd_gavetas", 0)),
            "tem_cabideiro": bool(m.get("tem_cabideiro", False)),
            "tem_maleiro": bool(m.get("tem_maleiro", False)),
            "ativo": bool(m.get("ativo", True)),
        }
        for m in dados.get("moveis", [])
    }

    meta_qdr = {
        q["id"]: {
            "id": q["id"],
            "tipo": str(q.get("tipo") or "QDS").upper(),
            "nome": str(q.get("nome") or q["id"]),
            "pai_id": str(q.get("pai_id") or ""),
            "rota_alimentacao": str(q.get("rota_alimentacao") or "Teto / Acima do Gesso"),
            "ambiente": str(q.get("ambiente") or ""),
            "cx": round(float(q.get("cx", 2.0)), 4),
            "cy": round(float(q.get("cy", 2.0)), 4),
            "z_inst": round(float(q.get("z_inst", 1.50)), 3),
            "rotacao_graus": round(float(q.get("rotacao_graus", 0.0)) % 360.0, 1),
            "distancia_pai_manual_m": round(float(q.get("distancia_pai_manual_m", 0.0)), 2),
            "tem_dps": bool(q.get("tem_dps", True)),
            "tem_idr": bool(q.get("tem_idr", True)),
            "reserva_pct": round(float(q.get("reserva_pct", 25.0)), 1),
            "obs": str(q.get("obs") or ""),
            "ativo": bool(q.get("ativo", True)),
        }
        for q in dados.get("quadros_eletricos", [])
    }

    meta_mrm = {
        p["id"]: {
            "id": p["id"],
            "nome": str(p.get("nome") or p["id"]),
            "tipo_peca": str(p.get("tipo_peca") or "Bancada de Cozinha"),
            "classe": str(p.get("classe") or "bancada"),
            "ambiente": str(p.get("ambiente") or ""),
            "pedra": str(p.get("pedra") or "Granito Preto São Gabriel"),
            "acabamento_sup": str(p.get("acabamento_sup") or "Polido"),
            "borda": str(p.get("borda") or "Meia-Esquadria 45°"),
            "comprimento": round(float(p.get("comprimento", 1.50)), 3),
            "profundidade": round(float(p.get("profundidade", 0.60)), 3),
            "espessura_mm": int(round(float(p.get("espessura", 0.02)) * 1000)),
            "z_topo": round(float(p.get("z_topo", 0.90)), 3),
            "alt_saia": round(float(p.get("alt_saia", 0.06)), 3),
            "alt_frontao": round(float(p.get("alt_frontao", 0.10)), 3),
            "frontao_esq": bool(p.get("frontao_esq", False)),
            "frontao_dir": bool(p.get("frontao_dir", False)),
            "ilharga": str(p.get("ilharga") or "Sem Ilharga"),
            "alt_ilharga": round(float(p.get("alt_ilharga", 0.90)), 3),
            "tipo_cuba": str(p.get("tipo_cuba") or "Sem Cuba"),
            "pos_cuba_x": round(float(p.get("pos_cuba_x", 0.70)), 3),
            "tipo_cooktop": str(p.get("tipo_cooktop") or "Sem Cooktop"),
            "pos_cooktop_x": round(float(p.get("pos_cooktop_x", 1.50)), 3),
            "cx": round(float(p.get("cx", 2.0)), 4),
            "cy": round(float(p.get("cy", 2.0)), 4),
            "rotacao_graus": round(float(p.get("rotacao_graus", 0.0)), 1),
            "obs_manual": str(p.get("obs_manual") or ""),
            "ativo": bool(p.get("ativo", True)),
        }
        for p in dados.get("marmoraria", [])
    }

    meta_ilu = {
        il["id"]: {
            "id": il["id"],
            "modelo": str(il.get("modelo") or "Spot Embutido DICROICA 7W"),
            "ambiente": str(il.get("ambiente") or ""),
            "quadro_id": str(il.get("quadro_id") or "QDG"),
            "circuito": str(il.get("circuito") or "IL01"),
            "cx": round(float(il.get("cx", 2.0)), 4),
            "cy": round(float(il.get("cy", 2.0)), 4),
            "altura_z": round(float(il.get("altura_z", 2.70)), 3),
            "rotacao_graus": round(float(il.get("rotacao_graus", 0.0)), 1),
            "linear": bool(il.get("linear", False)),
            "comprimento_m": round(float(il.get("comprimento_m", 1.50)), 3),
            "qtd_no_ponto": int(il.get("qtd_no_ponto", 1)),
            "potencia_w": round(float(il.get("potencia_w", 7.0)), 2),
            "fluxo_lm": round(float(il.get("fluxo_lm", 560.0)), 1),
            "tensao": str(il.get("tensao") or "Bivolt"),
            "temp_cor": str(il.get("temp_cor") or "3000K (Branco Quente)"),
            "obs": str(il.get("obs") or ""),
            "ativo": bool(il.get("ativo", True)),
        }
        for il in dados.get("iluminacao", [])
    }

    meta_hvc = {
        eq["id"]: {
            "id": eq["id"],
            "modelo": str(eq.get("modelo") or "Split Hi-Wall 12.000 BTU/h Inverter"),
            "tipo": str(eq.get("tipo") or "evaporadora"),
            "ambiente": str(eq.get("ambiente") or ""),
            "quadro_id": str(eq.get("quadro_id") or "QDG"),
            "circuito": str(eq.get("circuito") or f"AC_{eq['id']}"),
            "btu": int(eq.get("btu", 12000)),
            "potencia_w": int(eq.get("potencia_w", 1080)),
            "tensao_v": int(eq.get("tensao_v", 220 if "220" in str(eq.get("tensao", "220V")) else 127)),
            "disjuntor_a": int(eq.get("disjuntor_a", 16)),
            "cx": round(float(eq.get("cx", 2.0)), 4),
            "cy": round(float(eq.get("cy", 2.0)), 4),
            "z_inst": round(float(eq.get("z_inst", 2.30)), 3),
            "rotacao_graus": round(float(eq.get("rotacao_graus", 0.0)), 1),
            "largura": round(float(eq.get("largura", 0.85)), 3),
            "profundidade": round(float(eq.get("profundidade", 0.22)), 3),
            "altura": round(float(eq.get("altura", 0.30)), 3),
            "dreno_embutido": bool(eq.get("dreno_embutido", True)),
            "obs": str(eq.get("obs") or ""),
            "ativo": bool(eq.get("ativo", True)),
        }
        for eq in dados.get("hvac", [])
    }

    meta_hdn = {
        n["id"]: {
            "id": n["id"],
            "tipo": str(n.get("tipo") or "COLUNA_AF"),
            "nome": str(n.get("nome") or n["id"]),
            "pai_id": str(n.get("pai_id") or ""),
            "jusante_id": str(n.get("jusante_id") or ""),
            "jusante_2_id": str(n.get("jusante_2_id") or ""),
            "tipo_conexao": str(n.get("tipo_conexao") or "Joelho 90°"),
            "dn_manual_mm": int(n.get("dn_manual_mm", 0) or 0),
            "ambiente": str(n.get("ambiente") or ""),
            "cx": round(float(n.get("cx", 2.0)), 4),
            "cy": round(float(n.get("cy", 2.0)), 4),
            "z_inst": round(float(n.get("z_inst", 0.0)), 3),
            "rotacao_graus": round(float(n.get("rotacao_graus", 0.0)) % 360.0, 1),
            "volume_l": int(n.get("volume_l", 0) or 0),
            "obs": str(n.get("obs") or ""),
            "ativo": bool(n.get("ativo", True)),
        }
        for n in dados.get("hidro_nos", [])
    }

    meta_hdp = {
        p["id"]: {
            "id": p["id"],
            "peca": str(p.get("peca") or "Torneira de Banheiro (Lavatório)"),
            "ambiente": str(p.get("ambiente") or ""),
            "cx": round(float(p.get("cx", 2.0)), 4),
            "cy": round(float(p.get("cy", 2.0)), 4),
            "altura_m": round(float(p.get("altura_m", 0.60)), 3),
            "rotacao_graus": round(float(p.get("rotacao_graus", 0.0)) % 360.0, 1),
            "usa_af": bool(p.get("usa_af", True)),
            "usa_aq": bool(p.get("usa_aq", False)),
            "usa_esg": bool(p.get("usa_esg", True)),
            "usa_ap": bool(p.get("usa_ap", False)),
            "coluna_af": str(p.get("coluna_af") or ""),
            "coluna_aq": str(p.get("coluna_aq") or ""),
            "destino_esg": str(p.get("destino_esg") or ""),
            "destino_ap": str(p.get("destino_ap") or ""),
            "tipo_conexao_af": str(p.get("tipo_conexao_af") or "Joelho 90° c/ Bucha Latão"),
            "tipo_conexao_aq": str(p.get("tipo_conexao_aq") or "Joelho 90° c/ Bucha Latão"),
            "tipo_conexao_esg": str(p.get("tipo_conexao_esg") or "Joelho 45°"),
            "dn_af_manual_mm": int(p.get("dn_af_manual_mm", 0) or 0),
            "dn_aq_manual_mm": int(p.get("dn_aq_manual_mm", 0) or 0),
            "dn_esg_manual_mm": int(p.get("dn_esg_manual_mm", 0) or 0),
            "obs": str(p.get("obs") or ""),
            "ativo": bool(p.get("ativo", True)),
        }
        for p in dados.get("hidro_pontos", [])
    }

    lista_ambs = [a["nome"] for a in dados.get("ambientes", [])]
    return meta_esq, meta_amb, meta_ele, meta_mov, meta_qdr, meta_mrm, meta_ilu, meta_hvc, meta_hdn, meta_hdp, lista_ambs


_TEMPLATE_HTML_MODAL_3D = """
<div id="gv-status-bar" style="font-family:sans-serif; font-size:12px; color:#94a3b8; background:#0f172a; border:1px solid #334155; border-radius:6px; padding:4px 10px; display:flex; align-items:center; justify-content:space-between; gap:8px;">
    <span id="gv-status-txt" style="flex:1; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">⏳ Conectando edição 3D e trava de câmera...</span>
    <button id="gv-btn-chain-mode" onclick="window.parent.__gvToggleChainHidro()" style="background:#0284c7; color:#fff; border:none; border-radius:5px; padding:3px 10px; font-size:11.5px; font-weight:bold; cursor:pointer; white-space:nowrap;">🔗 Ligar Hidráulica em Sequência (P1 ➔ P2 ➔ P3)</button>
    <span style="font-size:10.5px; color:#64748b;">#__RENDER_SEQ__</span>
</div>
<script>
(function() {
    const statusEl = document.getElementById('gv-status-txt');
    function setStatus(msg, cor) {
        if (statusEl) {
            statusEl.textContent = msg;
            if (cor) statusEl.style.color = cor;
        }
    }

    try {
        const parentWin = window.parent;
        const parentDoc = parentWin.document;

        // Prioridade de seleção em 3D: marcadores pontuais têm preferência sobre vãos/ambientes atrás
        const PREFIXOS_EDITAVEIS = ['QDR:', 'HDN:', 'HDP:', 'ELE:', 'HVC:', 'ILU:', 'MRM:', 'MOV:', 'ESQ:', 'AMB:'];

        parentWin.__gvMetaEsq = __JSON_ESQ__;
        parentWin.__gvCatEsq = __JSON_CAT_ESQ__;
        parentWin.__gvMetaAmb = __JSON_AMB__;
        parentWin.__gvMetaEle = __JSON_ELE__;
        parentWin.__gvCatEle = __JSON_CAT_ELE__;
        parentWin.__gvMetaMov = __JSON_MOV__;
        parentWin.__gvCatMov = __JSON_CAT_MOV__;
        parentWin.__gvMetaQdr = __JSON_QDR__;
        parentWin.__gvCatQdr = __JSON_CAT_QDR__;
        parentWin.__gvMetaMrm = __JSON_MRM__;
        parentWin.__gvCatMrm = __JSON_CAT_MRM__;
        parentWin.__gvMetaIlu = __JSON_ILU__;
        parentWin.__gvCatIlu = __JSON_CAT_ILU__;
        parentWin.__gvMetaHvc = __JSON_HVC__;
        parentWin.__gvCatHvc = __JSON_CAT_HVC__;
        parentWin.__gvMetaHdn = __JSON_HDN__;
        parentWin.__gvMetaHdp = __JSON_HDP__;
        parentWin.__gvCatHid = __JSON_CAT_HID__;
        parentWin.__gvListaAmbs = __JSON_LISTA_AMBS__;
        parentWin.__gvSetStatus = setStatus;

        function escHtml(str) {
            return String(str || '')
                .replace(/&/g, '&amp;')
                .replace(/</g, '&lt;')
                .replace(/>/g, '&gt;')
                .replace(/"/g, '&quot;');
        }

        function montarOpts(lista, atual) {
            const itens = (lista || []).slice();
            if (atual && !itens.includes(atual)) itens.unshift(atual);
            return itens.map(function(it) {
                return '<option value="' + escHtml(it) + '"' + (it === atual ? ' selected' : '') + '>' + escHtml(it) + '</option>';
            }).join('');
        }

        function preencherSelect(selEl, lista, atual) {
            if (!selEl) return;
            selEl.innerHTML = montarOpts(lista, atual);
        }

        function obterPlot3D() {
            const plots = parentDoc.querySelectorAll('.js-plotly-plot');
            for (const p of plots) {
                const temScene = Boolean(
                    (p._fullLayout && p._fullLayout.scene) ||
                    p.querySelector('.gl-container canvas') ||
                    p.querySelector('canvas.gl-canvas')
                );
                if (temScene && typeof p.on === 'function') {
                    return p;
                }
            }
            return null;
        }

        function lerCamera3D(plot3d) {
            try {
                const sc = plot3d && plot3d._fullLayout && plot3d._fullLayout.scene && plot3d._fullLayout.scene._scene;
                if (sc && typeof sc.getCamera === 'function') {
                    const c = sc.getCamera();
                    if (c && c.eye) return JSON.parse(JSON.stringify(c));
                }
                const cam = (plot3d && plot3d._fullLayout && plot3d._fullLayout.scene && plot3d._fullLayout.scene.camera)
                    || (plot3d && plot3d.layout && plot3d.layout.scene && plot3d.layout.scene.camera);
                return (cam && cam.eye) ? JSON.parse(JSON.stringify(cam)) : null;
            } catch (_) {
                return null;
            }
        }

        function aplicarCamera3D(plot3d, cam) {
            if (!plot3d || !cam || !cam.eye) return;
            try {
                const copia = JSON.parse(JSON.stringify(cam));
                if (plot3d.layout && plot3d.layout.scene) {
                    plot3d.layout.scene.camera = copia;
                }
                if (plot3d._fullLayout && plot3d._fullLayout.scene) {
                    const sc = plot3d._fullLayout.scene._scene;
                    if (sc && typeof sc.setCamera === 'function') {
                        sc.setCamera(copia);
                    }
                    if (sc && sc.glplot && typeof sc.glplot.redraw === 'function') {
                        sc.glplot.redraw();
                    }
                }
            } catch (_) {}
        }

        function garantirModal() {
            let m = parentDoc.getElementById('gv-modal-edit-3d');
            if (!m) {
                m = parentDoc.createElement('div');
                m.id = 'gv-modal-edit-3d';
                m.style.cssText = 'display:none; position:fixed; top:50%; left:50%; transform:translate(-50%, -50%); width:465px; max-width:94vw; max-height:92vh; overflow-y:auto; background:#0f172a; color:#f8fafc; border:2px solid #38bdf8; border-radius:12px; padding:18px 20px; z-index:999999; box-shadow:0 22px 55px rgba(0,0,0,0.78); font-family:sans-serif; font-size:13px;';
                parentDoc.body.appendChild(m);
            }
            return m;
        }
        garantirModal();

        function enviarParaStreamlit(obj) {
            const inputBridge = parentDoc.querySelector('input[aria-label="BRIDGE_3D_EDIT_INPUT"]');
            if (!inputBridge) {
                setStatus('🔴 Campo ponte BRIDGE_3D_EDIT_INPUT não encontrado.', '#f87171');
                return;
            }
            const plotAtual = obterPlot3D();
            const camAtual = lerCamera3D(plotAtual);
            if (camAtual) parentWin.__gvLastCam3D = camAtual;

            obj.ts = Date.now();
            const payload = JSON.stringify(obj);
            const setter = Object.getOwnPropertyDescriptor(parentWin.HTMLInputElement.prototype, 'value').set;
            inputBridge.focus();
            setter.call(inputBridge, payload);
            inputBridge.dispatchEvent(new parentWin.Event('input', { bubbles: true }));
            inputBridge.dispatchEvent(new parentWin.Event('change', { bubbles: true }));
            inputBridge.dispatchEvent(new parentWin.KeyboardEvent('keydown', { key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true }));
            inputBridge.blur();
        }

        function lerNum(id, padrao) {
            const el = parentDoc.getElementById(id);
            if (!el) return padrao;
            const v = parseFloat(String(el.value || '').replace(',', '.'));
            return isNaN(v) ? padrao : v;
        }

        // ---- Helpers globais dos modais ----
        parentWin.__gvFecharModal = function() {
            const m = parentDoc.getElementById('gv-modal-edit-3d');
            if (m) m.style.display = 'none';
        };

        parentWin.__gvStepInput = function(idInput, delta, minVal) {
            const el = parentDoc.getElementById(idInput);
            if (!el) return;
            let v = parseFloat(String(el.value || '0').replace(',', '.'));
            if (isNaN(v)) v = 0;
            v = Math.max(minVal, v + delta);
            el.value = v.toFixed(2);
        };

        parentWin.__gvSyncAmbInput = function() {
            const sel = parentDoc.getElementById('gv-esq-amb-sel');
            const inp = parentDoc.getElementById('gv-esq-amb-rename');
            if (sel && inp) inp.value = sel.value;
        };

        parentWin.__gvSyncTipoLabel = function() {
            const selTipo = parentDoc.getElementById('gv-esq-tipo');
            const lbl = parentDoc.getElementById('gv-lbl-peitsol');
            const selTip = parentDoc.getElementById('gv-esq-tipologia');
            const selMat = parentDoc.getElementById('gv-esq-material');
            const cat = parentWin.__gvCatEsq || {};
            if (selTipo && lbl) {
                const ehP = selTipo.value === 'Porta';
                lbl.textContent = ehP ? 'Soleira da Porta (m):' : 'Peitoril da Janela (m):';
                preencherSelect(selTip, ehP ? cat.tip_porta : cat.tip_janela, selTip ? selTip.value : '');
                preencherSelect(selMat, ehP ? cat.mat_porta : cat.mat_janela, selMat ? selMat.value : '');
            }
        };

        parentWin.__gvPresetAlizarEsq = function(aiL, aiE, aeL, aeE) {
            const setF = function(id, v) { const el = parentDoc.getElementById(id); if (el) el.value = Number(v).toFixed(3); };
            setF('gv-esq-ai-l', aiL); setF('gv-esq-ai-e', aiE);
            setF('gv-esq-ae-l', aeL); setF('gv-esq-ae-e', aeE);
        };

        parentWin.__gvToggleBandeiraEsq = function() {
            const chk = parentDoc.getElementById('gv-esq-bandeira');
            const wrap = parentDoc.getElementById('gv-esq-band-wrap');
            if (chk && wrap) {
                wrap.style.opacity = chk.checked ? '1' : '0.38';
                wrap.style.pointerEvents = chk.checked ? 'auto' : 'none';
            }
        };

        parentWin.__gvToggleGessoAmb = function() {
            const chk = parentDoc.getElementById('gv-amb-tem-gesso');
            const wrap = parentDoc.getElementById('gv-amb-gesso-wrap');
            if (chk && wrap) {
                wrap.style.opacity = chk.checked ? '1' : '0.38';
                wrap.style.pointerEvents = chk.checked ? 'auto' : 'none';
            }
        };

        parentWin.__gvSyncEleAmbInput = function() {
            const sel = parentDoc.getElementById('gv-ele-amb-sel');
            const inp = parentDoc.getElementById('gv-ele-amb-rename');
            if (sel && inp) inp.value = sel.value;
        };

        parentWin.__gvSetEleAlt = function(val) {
            const inp = parentDoc.getElementById('gv-ele-alt');
            if (inp) inp.value = Number(val).toFixed(2);
        };

        function contarModulosEle(funcao) {
            const catE = parentWin.__gvCatEle || {};
            const espec = catE.espec_modulos || {};
            if (funcao && espec[funcao]) {
                return { tomadas: Number(espec[funcao].tomadas || 0), interruptores: Number(espec[funcao].interruptores || 0) };
            }
            const fu = String(funcao || '').toUpperCase();
            let nt = 0;
            if (fu.includes('TOMADA')) {
                if (fu.includes('TRIPL') || fu.includes('3 TOMAD')) nt = 3;
                else if (fu.includes('2 TOMAD') || (fu.includes('DUPL') && !fu.includes('INTERRUPT'))) nt = 2;
                else nt = 1;
            }
            let ni = 0;
            if (fu.includes('INTERRUPT')) {
                if (fu.includes('6 ')) ni = 6;
                else if (fu.includes('5 ')) ni = 5;
                else if (fu.includes('4 ')) ni = 4;
                else if (fu.includes('3 ') || fu.includes('TRIPL')) ni = 3;
                else if (fu.includes('2 ') || fu.includes('DUPL')) ni = 2;
                else ni = 1;
            }
            return { tomadas: nt, interruptores: ni };
        }

        function preencherQtdTomSelect(selEl, maxN, valAtual) {
            if (!selEl) return;
            const nMax = Math.max(1, Number(maxN || 1));
            const clamped = Math.max(1, Math.min(nMax, Number(valAtual || 1)));
            let opts = '';
            for (let k = 1; k <= nMax; k++) {
                opts += '<option value="' + k + '"' + (k === clamped ? ' selected' : '') + '>' + k + (k === 1 ? ' tomada' : ' tomadas') + '</option>';
            }
            selEl.innerHTML = opts;
        }

        parentWin.__gvAtualizarResumoTomadasEle = function(syncTensao) {
            const selFunc = parentDoc.getElementById('gv-ele-funcao');
            const selEq = parentDoc.getElementById('gv-ele-equip');
            const blTom = parentDoc.getElementById('gv-ele-bloco-tomadas');
            const blInt = parentDoc.getElementById('gv-ele-bloco-interr');
            const chk20 = parentDoc.getElementById('gv-ele-chk-20a');
            const sel20 = parentDoc.getElementById('gv-ele-qtd-20a');
            const chk220 = parentDoc.getElementById('gv-ele-chk-220v');
            const sel220 = parentDoc.getElementById('gv-ele-qtd-220v');
            const resEl = parentDoc.getElementById('gv-ele-resumo-tomadas');
            const titTom = parentDoc.getElementById('gv-ele-tit-tomadas');
            const selTens = parentDoc.getElementById('gv-ele-tensao');
            if (!selFunc) return;

            const cnt = contarModulosEle(selFunc.value);
            const nt = cnt.tomadas;
            const ni = cnt.interruptores;

            if (blTom) blTom.style.display = nt > 0 ? 'block' : 'none';
            if (titTom) titTom.textContent = '🔌 Tomadas da Caixa (Total fixo: ' + nt + (nt === 1 ? ' tomada' : ' tomadas') + ' — Padrão 10A / 127V):';

            if (nt > 0 && chk20 && sel20 && chk220 && sel220) {
                const cur20 = Math.max(1, Math.min(nt, parseInt(sel20.value || '1', 10) || 1));
                const cur220 = Math.max(1, Math.min(nt, parseInt(sel220.value || '1', 10) || 1));
                preencherQtdTomSelect(sel20, nt, cur20);
                preencherQtdTomSelect(sel220, nt, cur220);
                sel20.disabled = !chk20.checked;
                sel20.style.opacity = chk20.checked ? '1' : '0.45';
                sel220.disabled = !chk220.checked;
                sel220.style.opacity = chk220.checked ? '1' : '0.45';

                const q20 = chk20.checked ? Math.min(nt, parseInt(sel20.value || '1', 10)) : 0;
                const q10 = nt - q20;
                const q220 = chk220.checked ? Math.min(nt, parseInt(sel220.value || '1', 10)) : 0;
                const q127 = nt - q220;

                const pA = [];
                if (q10 > 0) pA.push(q10 + '×10A');
                if (q20 > 0) pA.push(q20 + '×20A');
                const pV = [];
                if (q127 > 0) pV.push(q127 + '×127V');
                if (q220 > 0) pV.push(q220 + '×220V');

                if (resEl) {
                    resEl.textContent = 'Resultado (' + nt + ' total, sem somar): ' + pA.join(' + ') + '  |  ' + pV.join(' + ');
                }
                if (syncTensao && selTens) {
                    if (q220 === nt) selTens.value = '220';
                    else if (q220 === 0 && selTens.value === '220') selTens.value = '127';
                }
            }

            const eqVal = selEq ? String(selEq.value || '') : '';
            const mostraInt = (ni > 0) || eqVal.includes('Interruptor') || eqVal.includes('Exaustor') || eqVal.includes('Iluminação');
            if (blInt) blInt.style.display = mostraInt ? 'block' : 'none';
            if (parentWin.__gvAtualizarInfoCapEle) parentWin.__gvAtualizarInfoCapEle();
        };

        const QUADRO_SEM_LIGACAO = 'Sem ligação com Quadro de Luz';
        const EQUIP_SEM_CARGA = 'Sem Carga Elétrica (Passagem / Telecom / Dados)';

        function ehFuncaoSemCargaEle(funcao) {
            const fu = String(funcao || '').trim().toUpperCase();
            if (!fu) return false;
            if (fu.includes('TOMAD') || fu.includes('INTERR') || fu.includes('CAMPAINH') || fu.includes('EXAUST') || fu.includes('DIMMER') || fu.includes('SENSOR')) {
                return false;
            }
            return (
                fu.includes('REDE') || fu.includes('RJ45') || fu.includes('TELEF') ||
                fu.includes('ANTENA') || fu.includes('TV') || fu.includes('PASSAGEM') ||
                fu.includes('CAIXA CEGA') || fu.includes('CEGA') || fu.includes('DADOS') ||
                fu.includes('INTERF') || fu.includes('HDMI') || fu.includes('FIBRA') || fu.includes('COAX')
            );
        }

        parentWin.__gvAtualizarModoCargaEle = function() {
            const selFunc = parentDoc.getElementById('gv-ele-funcao');
            const selQdr = parentDoc.getElementById('gv-ele-quadro');
            const inpCirc = parentDoc.getElementById('gv-ele-circuito');
            const wrapCarga = parentDoc.getElementById('gv-ele-wrap-carga-ele');
            const avisoSem = parentDoc.getElementById('gv-ele-aviso-sem-carga');
            if (!selFunc) return;

            const funcPassiva = ehFuncaoSemCargaEle(selFunc.value);
            const semQuadro = Boolean(selQdr && selQdr.value === QUADRO_SEM_LIGACAO);
            const semCarga = funcPassiva || semQuadro;

            if (inpCirc) {
                inpCirc.disabled = semQuadro;
                inpCirc.style.opacity = semQuadro ? '0.45' : '1';
                if (semQuadro) {
                    inpCirc.value = '';
                    inpCirc.placeholder = 'Sem ligação';
                } else {
                    inpCirc.placeholder = 'ex: C01, TUE01';
                }
            }
            if (wrapCarga) wrapCarga.style.display = semCarga ? 'none' : 'block';
            if (avisoSem) {
                avisoSem.style.display = semCarga ? 'block' : 'none';
                avisoSem.innerHTML = semQuadro
                    ? '📡 <b>Sem ligação com Quadro de Luz</b> — Ponto de passagem / telecom / dados: <b>sem carga máxima (W)</b> e <b>sem tensão (V)</b>. Não gera circuito nem eletroduto elétrico no 3D.'
                    : '📡 <b>Ponto de Passagem / Telecom / Dados</b> — <b>Sem carga máxima (W)</b> e <b>sem tensão (V)</b>. Para desligar totalmente do quadro, selecione <i>Sem ligação com Quadro de Luz</i> acima.';
            }
        };

        parentWin.__gvAoMudarFuncaoEle = function() {
            const selFunc = parentDoc.getElementById('gv-ele-funcao');
            const selQdr = parentDoc.getElementById('gv-ele-quadro');
            const inpCirc = parentDoc.getElementById('gv-ele-circuito');
            const selEq = parentDoc.getElementById('gv-ele-equip');
            const inpPot = parentDoc.getElementById('gv-ele-pot');
            const selTens = parentDoc.getElementById('gv-ele-tensao');
            const catE = parentWin.__gvCatEle || {};
            if (!selFunc) return;

            const funcPassiva = ehFuncaoSemCargaEle(selFunc.value);
            if (funcPassiva) {
                if (selQdr) selQdr.value = QUADRO_SEM_LIGACAO;
                if (inpCirc) inpCirc.value = '';
                if (selEq) selEq.value = EQUIP_SEM_CARGA;
                if (inpPot) inpPot.value = '0';
                if (selTens) selTens.value = '0';
            } else {
                if (selQdr && selQdr.value === QUADRO_SEM_LIGACAO) {
                    const qReal = (catE.quadros_reais && catE.quadros_reais[0]) || 'QDG';
                    selQdr.value = qReal;
                }
                if (inpCirc && !String(inpCirc.value || '').trim()) inpCirc.value = 'C01';
                if (selTens && (!selTens.value || selTens.value === '0')) selTens.value = '127';
                if (selEq && selEq.value === EQUIP_SEM_CARGA) {
                    selEq.value = 'Tomada de Uso Geral (TUG 100 VA)';
                    parentWin.__gvSyncEleEquip();
                }
            }
            parentWin.__gvAtualizarResumoTomadasEle(false);
            parentWin.__gvAtualizarModoCargaEle();
        };

        parentWin.__gvAoMudarQuadroEle = function() {
            const selQdr = parentDoc.getElementById('gv-ele-quadro');
            const selFunc = parentDoc.getElementById('gv-ele-funcao');
            const inpCirc = parentDoc.getElementById('gv-ele-circuito');
            const inpPot = parentDoc.getElementById('gv-ele-pot');
            const selTens = parentDoc.getElementById('gv-ele-tensao');
            if (!selQdr) return;
            const semQ = selQdr.value === QUADRO_SEM_LIGACAO;
            const funcPassiva = selFunc ? ehFuncaoSemCargaEle(selFunc.value) : false;
            if (semQ) {
                if (inpCirc) inpCirc.value = '';
                if (inpPot) inpPot.value = '0';
                if (selTens) selTens.value = '0';
            } else if (!funcPassiva) {
                if (inpCirc && !String(inpCirc.value || '').trim()) inpCirc.value = 'C01';
                if (selTens && (!selTens.value || selTens.value === '0')) selTens.value = '127';
            }
            parentWin.__gvAtualizarModoCargaEle();
        };

        function calcCapTomadaEle(tensaoV, correnteA) {
            const v = Math.round(Number(tensaoV || 127));
            const i = Number(correnteA || 10) >= 20 ? 20 : 10;
            const nom = v * i;
            const cont = Math.round(nom * 0.80);
            const caboMin = i >= 20 ? '4,0 mm² (ou 2,5 mm² isolado)' : '2,5 mm²';
            const disjRef = i >= 20 ? '20 A' : '16 A';
            return { v, i, nom, cont, caboMin, disjRef };
        }

        parentWin.__gvAtualizarInfoCapEle = function() {
            const boxInfo = parentDoc.getElementById('gv-ele-cap-info');
            const selTens = parentDoc.getElementById('gv-ele-tensao');
            const chk20 = parentDoc.getElementById('gv-ele-chk-20a');
            const inpPot = parentDoc.getElementById('gv-ele-pot');
            if (!boxInfo || !selTens) return;
            const v = parseInt(selTens.value || '127', 10) || 127;
            const i = (chk20 && chk20.checked) ? 20 : 10;
            const c = calcCapTomadaEle(v, i);
            const pAtual = parseFloat(String((inpPot && inpPot.value) || '0').replace(',', '.')) || 0;
            const aviso = pAtual > c.nom ? ' <span style="color:#f87171;">⚠️ Acima da tomada ' + i + 'A!</span>' : '';
            boxInfo.innerHTML =
                '⚡ <b>Tomada ' + c.i + 'A / ' + c.v + 'V:</b> Nominal <b>' + c.nom + ' W</b> • Contínuo 80%: <b>~' + c.cont + ' W</b>' +
                '<br>🔌 <b>Cabo mín.:</b> ' + c.caboMin + ' &nbsp;|&nbsp; <b>Disj. ref.:</b> ' + c.disjRef + aviso;
        };

        parentWin.__gvAplicarPresetPotEle = function(modo) {
            const selTens = parentDoc.getElementById('gv-ele-tensao');
            const chk20 = parentDoc.getElementById('gv-ele-chk-20a');
            const inpPot = parentDoc.getElementById('gv-ele-pot');
            if (!selTens || !inpPot) return;
            const v = parseInt(selTens.value || '127', 10) || 127;
            const i = (chk20 && chk20.checked) ? 20 : 10;
            const c = calcCapTomadaEle(v, i);
            if (modo === 'nominal') inpPot.value = String(c.nom);
            else if (modo === 'nbr100') inpPot.value = (i >= 20 ? '600' : '100');
            else inpPot.value = String(c.cont);
            parentWin.__gvAtualizarInfoCapEle();
        };

        parentWin.__gvSyncEleTensaoOuTomada = function(syncTom220) {
            const selTens = parentDoc.getElementById('gv-ele-tensao');
            const chk20 = parentDoc.getElementById('gv-ele-chk-20a');
            const chk220 = parentDoc.getElementById('gv-ele-chk-220v');
            const sel220 = parentDoc.getElementById('gv-ele-qtd-220v');
            const selFunc = parentDoc.getElementById('gv-ele-funcao');
            const inpPot = parentDoc.getElementById('gv-ele-pot');
            const catE = parentWin.__gvCatEle || {};
            const crit = catE.criterio_carga || 'continuo_80';

            if (syncTom220 && selTens && chk220 && selFunc) {
                const nt = contarModulosEle(selFunc.value).tomadas;
                if (nt > 0) {
                    if (selTens.value === '220') {
                        chk220.checked = true;
                        if (sel220) {
                            preencherQtdTomSelect(sel220, nt, nt);
                            sel220.value = String(nt);
                        }
                    } else if (selTens.value === '127' || selTens.value === '110') {
                        chk220.checked = false;
                    }
                }
            }
            parentWin.__gvAtualizarResumoTomadasEle(false);

            if (selTens && inpPot) {
                const v = parseInt(selTens.value || '127', 10) || 127;
                const i = (chk20 && chk20.checked) ? 20 : 10;
                const c = calcCapTomadaEle(v, i);
                if (crit === 'nominal_100') inpPot.value = String(c.nom);
                else inpPot.value = String(c.cont);
                parentWin.__gvAtualizarInfoCapEle();
            }
        };

        parentWin.__gvSyncEleCaixaOpcoes = function(elid) {
            const selCaixa = parentDoc.getElementById('gv-ele-caixa');
            const selFunc = parentDoc.getElementById('gv-ele-funcao');
            const tit = parentDoc.getElementById('gv-ele-modal-titulo');
            const catE = parentWin.__gvCatEle || {};
            if (!selCaixa || !selFunc) return;
            const caixaAtual = selCaixa.value;
            const lista = caixaAtual === '4x4' ? catE.f_4x4 : catE.f_4x2;
            preencherSelect(selFunc, lista, selFunc.value);
            if (tit && elid) {
                tit.textContent = '⚡ Editar ' + elid + ' (Caixa ' + caixaAtual + ')';
            }
            parentWin.__gvAtualizarResumoTomadasEle(false);
            if (parentWin.__gvAtualizarModoCargaEle) parentWin.__gvAtualizarModoCargaEle();
        };

        parentWin.__gvSyncEleEquip = function() {
            const selEq = parentDoc.getElementById('gv-ele-equip');
            const inpPot = parentDoc.getElementById('gv-ele-pot');
            const selTens = parentDoc.getElementById('gv-ele-tensao');
            const chkEx = parentDoc.getElementById('gv-ele-cmd-exaustor');
            const catE = parentWin.__gvCatEle || {};
            const specs = catE.equip_specs || {};
            if (selEq && specs[selEq.value]) {
                const sp = specs[selEq.value];
                const eqTxt = String(selEq.value || '').toUpperCase();
                const ehTug = eqTxt.includes('TUG') || eqTxt.includes('USO GERAL');
                if (selTens) selTens.value = String(sp.tensao_pref);
                if (ehTug && (catE.criterio_carga || 'continuo_80') !== 'nbr_minimo') {
                    const chk20 = parentDoc.getElementById('gv-ele-chk-20a');
                    const v = parseInt((selTens && selTens.value) || sp.tensao_pref || '127', 10) || 127;
                    const i = (chk20 && chk20.checked) ? 20 : 10;
                    const c = calcCapTomadaEle(v, i);
                    if (inpPot) inpPot.value = String((catE.criterio_carga === 'nominal_100') ? c.nom : c.cont);
                } else {
                    if (inpPot) inpPot.value = Number(sp.potencia_w).toFixed(0);
                }
                if (chkEx && String(selEq.value).includes('Exaustor')) {
                    chkEx.checked = true;
                }
            }
            parentWin.__gvAtualizarResumoTomadasEle(false);
        };

        parentWin.__gvToggleExaustorEle = function() {
            const chkEx = parentDoc.getElementById('gv-ele-cmd-exaustor');
            const inpPot = parentDoc.getElementById('gv-ele-pot');
            if (chkEx && inpPot && chkEx.checked) {
                const vAtual = parseFloat(String(inpPot.value || '0').replace(',', '.')) || 0;
                if (vAtual < 10) inpPot.value = '40';
            }
        };

        parentWin.__gvSyncMovAmbInput = function() {
            const sel = parentDoc.getElementById('gv-mov-amb-sel');
            const inp = parentDoc.getElementById('gv-mov-amb-rename');
            if (sel && inp) inp.value = sel.value;
        };

        parentWin.__gvRotMov = function(delta) {
            const inp = parentDoc.getElementById('gv-mov-rot');
            if (!inp) return;
            let v = parseFloat(String(inp.value || '0').replace(',', '.'));
            if (isNaN(v)) v = 0;
            v = ((v + delta) % 360 + 360) % 360;
            inp.value = v.toFixed(0);
        };

        parentWin.__gvSyncQdrAmbInput = function() {
            const sel = parentDoc.getElementById('gv-qdr-amb-sel');
            const inp = parentDoc.getElementById('gv-qdr-amb-rename');
            if (sel && inp) inp.value = sel.value;
        };

        parentWin.__gvSetQdrAlt = function(val) {
            const inp = parentDoc.getElementById('gv-qdr-z');
            if (inp) inp.value = Number(val).toFixed(2);
        };

        parentWin.__gvSyncQdrTipo = function() {
            const selT = parentDoc.getElementById('gv-qdr-tipo');
            const blEnt = parentDoc.getElementById('gv-qdr-bloco-entrada');
            const blDist = parentDoc.getElementById('gv-qdr-bloco-dist');
            if (!selT) return;
            const ehEnt = selT.value === 'ENTRADA';
            if (blEnt) blEnt.style.display = ehEnt ? 'block' : 'none';
            if (blDist) blDist.style.display = ehEnt ? 'none' : 'block';
        };

        parentWin.__gvSalvarQdr = function(qid) {
            const tipoEl = parentDoc.getElementById('gv-qdr-tipo');
            const ehEnt = tipoEl && tipoEl.value === 'ENTRADA';
            enviarParaStreamlit({
                action: 'EDIT_QDR',
                id: qid,
                tipo: tipoEl ? tipoEl.value : 'QDS',
                nome: parentDoc.getElementById('gv-qdr-nome').value,
                pai_id: ehEnt ? '' : (parentDoc.getElementById('gv-qdr-pai') ? parentDoc.getElementById('gv-qdr-pai').value : 'QDG'),
                rota_alimentacao: ehEnt ? '' : (parentDoc.getElementById('gv-qdr-rota') ? parentDoc.getElementById('gv-qdr-rota').value : 'Teto / Acima do Gesso'),
                ambiente_sel: parentDoc.getElementById('gv-qdr-amb-sel').value,
                novo_nome_amb: parentDoc.getElementById('gv-qdr-amb-rename').value,
                cx: lerNum('gv-qdr-cx', 2.0),
                cy: lerNum('gv-qdr-cy', 2.0),
                z_inst: lerNum('gv-qdr-z', 1.50),
                rotacao_graus: lerNum('gv-qdr-rot', 0.0),
                distancia_pai_manual_m: ehEnt ? 0.0 : lerNum('gv-qdr-dist', 0.0),
                tem_dps: parentDoc.getElementById('gv-qdr-dps') ? parentDoc.getElementById('gv-qdr-dps').checked : true,
                tem_idr: parentDoc.getElementById('gv-qdr-idr') ? parentDoc.getElementById('gv-qdr-idr').checked : true,
                reserva_pct: lerNum('gv-qdr-res', 25.0),
                sistema_fornecimento: parentDoc.getElementById('gv-qdr-sys') ? parentDoc.getElementById('gv-qdr-sys').value : '',
                disjuntor_entrada_a: Math.round(lerNum('gv-qdr-disj-ent', 63)),
                obs: parentDoc.getElementById('gv-qdr-obs').value,
                ativo: parentDoc.getElementById('gv-qdr-ativo').checked
            });
            parentWin.__gvFecharModal();
        };

        // ---- Helpers & Save Handlers: Marmoraria (MRM), Iluminação (ILU) e Ar-Condicionado (HVC) ----
        parentWin.__gvRotInput = function(idInput, delta) {
            const inp = parentDoc.getElementById(idInput);
            if (!inp) return;
            let v = parseFloat(String(inp.value || '0').replace(',', '.'));
            if (isNaN(v)) v = 0;
            v = ((v + delta) % 360 + 360) % 360;
            inp.value = v.toFixed(0);
        };

        parentWin.__gvSetVal = function(idInput, val) {
            const inp = parentDoc.getElementById(idInput);
            if (!inp) return;
            const n = Number(val);
            inp.value = (String(idInput).indexOf('-rot') >= 0) ? n.toFixed(0) : n.toFixed(2);
        };

        parentWin.__gvSyncSelToInput = function(selId, inpId) {
            const s = parentDoc.getElementById(selId);
            const i = parentDoc.getElementById(inpId);
            if (s && i) i.value = s.value;
        };

        parentWin.__gvSyncIluModelo = function() {
            const sel = parentDoc.getElementById('gv-ilu-modelo');
            const specs = (parentWin.__gvCatIlu && parentWin.__gvCatIlu.specs) || {};
            if (!sel || !specs[sel.value]) return;
            const sp = specs[sel.value];
            const iPot = parentDoc.getElementById('gv-ilu-pot');
            const iFlx = parentDoc.getElementById('gv-ilu-fluxo');
            const sCor = parentDoc.getElementById('gv-ilu-cor');
            const sTen = parentDoc.getElementById('gv-ilu-tensao');
            const wLin = parentDoc.getElementById('gv-ilu-wrap-lin');
            const wQtd = parentDoc.getElementById('gv-ilu-wrap-qtd');
            if (iPot) iPot.value = Number(sp.potencia_w).toFixed(1);
            if (iFlx) iFlx.value = Number(sp.fluxo_lm).toFixed(0);
            if (sCor && sp.temp_cor) sCor.value = sp.temp_cor;
            if (sTen && sp.tensao) sTen.value = sp.tensao;
            if (wLin) wLin.style.display = sp.linear ? 'block' : 'none';
            if (wQtd) wQtd.style.display = sp.linear ? 'none' : 'block';
        };

        parentWin.__gvSyncHvcModelo = function() {
            const sel = parentDoc.getElementById('gv-hvc-modelo');
            const specs = (parentWin.__gvCatHvc && parentWin.__gvCatHvc.specs) || {};
            if (!sel || !specs[sel.value]) return;
            const sp = specs[sel.value];
            const sTipo = parentDoc.getElementById('gv-hvc-tipo');
            const iBtu = parentDoc.getElementById('gv-hvc-btu');
            const iPot = parentDoc.getElementById('gv-hvc-pot');
            const iDisj = parentDoc.getElementById('gv-hvc-disj');
            const sTen = parentDoc.getElementById('gv-hvc-tensao');
            if (sTipo) sTipo.value = sp.tipo;
            if (iBtu) iBtu.value = String(sp.btu);
            if (iPot) iPot.value = String(sp.potencia_w);
            if (iDisj) iDisj.value = String(sp.disjuntor_a);
            if (sTen) sTen.value = String(sp.tensao).includes('127') ? '127' : '220';
        };

        parentWin.__gvSalvarMrm = function(pid) {
            enviarParaStreamlit({
                action: 'EDIT_MRM',
                id: pid,
                nome: parentDoc.getElementById('gv-mrm-nome').value,
                pedra: parentDoc.getElementById('gv-mrm-pedra').value,
                acabamento_sup: parentDoc.getElementById('gv-mrm-sup').value,
                borda: parentDoc.getElementById('gv-mrm-borda').value,
                comprimento: lerNum('gv-mrm-comp', 1.50),
                profundidade: lerNum('gv-mrm-prof', 0.60),
                espessura_mm: Math.round(lerNum('gv-mrm-esp', 20)),
                z_topo: lerNum('gv-mrm-z', 0.90),
                alt_saia: lerNum('gv-mrm-saia', 0.06),
                alt_frontao: lerNum('gv-mrm-front', 0.10),
                frontao_esq: parentDoc.getElementById('gv-mrm-fe') ? parentDoc.getElementById('gv-mrm-fe').checked : false,
                frontao_dir: parentDoc.getElementById('gv-mrm-fd') ? parentDoc.getElementById('gv-mrm-fd').checked : false,
                ilharga: parentDoc.getElementById('gv-mrm-ilh') ? parentDoc.getElementById('gv-mrm-ilh').value : 'Sem Ilharga',
                alt_ilharga: lerNum('gv-mrm-ailh', 0.90),
                tipo_cuba: parentDoc.getElementById('gv-mrm-cuba') ? parentDoc.getElementById('gv-mrm-cuba').value : 'Sem Cuba',
                pos_cuba_x: lerNum('gv-mrm-cubax', 0.70),
                tipo_cooktop: parentDoc.getElementById('gv-mrm-cook') ? parentDoc.getElementById('gv-mrm-cook').value : 'Sem Cooktop',
                pos_cooktop_x: lerNum('gv-mrm-cookx', 1.50),
                ambiente_sel: parentDoc.getElementById('gv-mrm-amb-sel').value,
                novo_nome_amb: parentDoc.getElementById('gv-mrm-amb-rename').value,
                cx: lerNum('gv-mrm-cx', 2.0),
                cy: lerNum('gv-mrm-cy', 2.0),
                rotacao_graus: lerNum('gv-mrm-rot', 0.0),
                obs_manual: parentDoc.getElementById('gv-mrm-obs').value,
                ativo: parentDoc.getElementById('gv-mrm-ativo').checked
            });
            parentWin.__gvFecharModal();
        };

        parentWin.__gvSalvarIlu = function(iid) {
            const selMod = parentDoc.getElementById('gv-ilu-modelo');
            const specs = (parentWin.__gvCatIlu && parentWin.__gvCatIlu.specs) || {};
            const ehLin = Boolean(selMod && specs[selMod.value] ? specs[selMod.value].linear : false);
            enviarParaStreamlit({
                action: 'EDIT_ILU',
                id: iid,
                modelo: selMod ? selMod.value : 'Spot Embutido DICROICA 7W',
                quadro_id: parentDoc.getElementById('gv-ilu-quadro').value,
                circuito: parentDoc.getElementById('gv-ilu-circ').value,
                potencia_w: lerNum('gv-ilu-pot', 7.0),
                fluxo_lm: lerNum('gv-ilu-fluxo', 560.0),
                temp_cor: parentDoc.getElementById('gv-ilu-cor').value,
                tensao: parentDoc.getElementById('gv-ilu-tensao').value,
                linear: ehLin,
                comprimento_m: lerNum('gv-ilu-comp', 1.50),
                qtd_no_ponto: Math.max(1, Math.round(lerNum('gv-ilu-qtd', 1))),
                ambiente_sel: parentDoc.getElementById('gv-ilu-amb-sel').value,
                novo_nome_amb: parentDoc.getElementById('gv-ilu-amb-rename').value,
                cx: lerNum('gv-ilu-cx', 2.0),
                cy: lerNum('gv-ilu-cy', 2.0),
                altura_z: lerNum('gv-ilu-z', 2.70),
                rotacao_graus: lerNum('gv-ilu-rot', 0.0),
                obs: parentDoc.getElementById('gv-ilu-obs') ? parentDoc.getElementById('gv-ilu-obs').value : '',
                ativo: parentDoc.getElementById('gv-ilu-ativo').checked
            });
            parentWin.__gvFecharModal();
        };

        parentWin.__gvSalvarHvc = function(hid) {
            enviarParaStreamlit({
                action: 'EDIT_HVC',
                id: hid,
                modelo: parentDoc.getElementById('gv-hvc-modelo').value,
                tipo: parentDoc.getElementById('gv-hvc-tipo').value,
                quadro_id: parentDoc.getElementById('gv-hvc-quadro').value,
                circuito: parentDoc.getElementById('gv-hvc-circ').value,
                btu: Math.round(lerNum('gv-hvc-btu', 12000)),
                potencia_w: Math.round(lerNum('gv-hvc-pot', 1080)),
                tensao_v: Math.round(lerNum('gv-hvc-tensao', 220)),
                disjuntor_a: Math.round(lerNum('gv-hvc-disj', 16)),
                ambiente_sel: parentDoc.getElementById('gv-hvc-amb-sel').value,
                novo_nome_amb: parentDoc.getElementById('gv-hvc-amb-rename').value,
                cx: lerNum('gv-hvc-cx', 2.0),
                cy: lerNum('gv-hvc-cy', 2.0),
                z_inst: lerNum('gv-hvc-z', 2.30),
                rotacao_graus: lerNum('gv-hvc-rot', 0.0),
                dreno_embutido: parentDoc.getElementById('gv-hvc-dreno').checked,
                obs: parentDoc.getElementById('gv-hvc-obs').value,
                ativo: parentDoc.getElementById('gv-hvc-ativo').checked
            });
            parentWin.__gvFecharModal();
        };

        parentWin.__gvSalvarHdn = function(nid) {
            enviarParaStreamlit({
                action: 'EDIT_HDN',
                id: nid,
                tipo: parentDoc.getElementById('gv-hdn-tipo').value,
                nome: parentDoc.getElementById('gv-hdn-nome').value,
                pai_id: parentDoc.getElementById('gv-hdn-pai').value,
                jusante_id: parentDoc.getElementById('gv-hdn-j1') ? parentDoc.getElementById('gv-hdn-j1').value : '',
                jusante_2_id: parentDoc.getElementById('gv-hdn-j2') ? parentDoc.getElementById('gv-hdn-j2').value : '',
                tipo_conexao: parentDoc.getElementById('gv-hdn-con') ? parentDoc.getElementById('gv-hdn-con').value : 'Joelho 90°',
                dn_manual_mm: Math.round(lerNum('gv-hdn-dn', 0)),
                ambiente_sel: parentDoc.getElementById('gv-hdn-amb-sel').value,
                novo_nome_amb: parentDoc.getElementById('gv-hdn-amb-rename').value,
                cx: lerNum('gv-hdn-cx', 2.0),
                cy: lerNum('gv-hdn-cy', 2.0),
                z_inst: lerNum('gv-hdn-z', 0.0),
                rotacao_graus: lerNum('gv-hdn-rot', 0.0),
                volume_l: Math.round(lerNum('gv-hdn-vol', 0)),
                obs: parentDoc.getElementById('gv-hdn-obs').value,
                ativo: parentDoc.getElementById('gv-hdn-ativo').checked
            });
            parentWin.__gvFecharModal();
        };

        parentWin.__gvSalvarHdp = function(pid) {
            enviarParaStreamlit({
                action: 'EDIT_HDP',
                id: pid,
                peca: parentDoc.getElementById('gv-hdp-peca').value,
                usa_af: parentDoc.getElementById('gv-hdp-af').checked,
                usa_aq: parentDoc.getElementById('gv-hdp-aq').checked,
                usa_esg: parentDoc.getElementById('gv-hdp-esg').checked,
                usa_ap: parentDoc.getElementById('gv-hdp-ap').checked,
                coluna_af: parentDoc.getElementById('gv-hdp-caf').value,
                coluna_aq: parentDoc.getElementById('gv-hdp-caq').value,
                destino_esg: parentDoc.getElementById('gv-hdp-desg').value,
                destino_ap: parentDoc.getElementById('gv-hdp-dap').value,
                tipo_conexao_af: parentDoc.getElementById('gv-hdp-con-af') ? parentDoc.getElementById('gv-hdp-con-af').value : 'Joelho 90° c/ Bucha Latão',
                tipo_conexao_aq: parentDoc.getElementById('gv-hdp-con-af') ? parentDoc.getElementById('gv-hdp-con-af').value : 'Joelho 90° c/ Bucha Latão',
                tipo_conexao_esg: parentDoc.getElementById('gv-hdp-con-esg') ? parentDoc.getElementById('gv-hdp-con-esg').value : 'Joelho 45°',
                dn_af_manual_mm: Math.round(lerNum('gv-hdp-dn-af', 0)),
                dn_aq_manual_mm: Math.round(lerNum('gv-hdp-dn-aq', 0)),
                dn_esg_manual_mm: Math.round(lerNum('gv-hdp-dn-esg', 0)),
                ambiente_sel: parentDoc.getElementById('gv-hdp-amb-sel').value,
                novo_nome_amb: parentDoc.getElementById('gv-hdp-amb-rename').value,
                cx: lerNum('gv-hdp-cx', 2.0),
                cy: lerNum('gv-hdp-cy', 2.0),
                altura_m: lerNum('gv-hdp-alt', 0.60),
                rotacao_graus: lerNum('gv-hdp-rot', 0.0),
                obs: parentDoc.getElementById('gv-hdp-obs').value,
                ativo: parentDoc.getElementById('gv-hdp-ativo').checked
            });
            parentWin.__gvFecharModal();
        };

        parentWin.__gvConverterHdpParaHdn = function(pid) {
            enviarParaStreamlit({
                action: 'CONVERT_HDP_TO_HDN',
                id: pid,
                novo_tipo_no: parentDoc.getElementById('gv-hdp-conv-tipo') ? parentDoc.getElementById('gv-hdp-conv-tipo').value : 'CONEXAO_ESG',
                tipo_conexao: parentDoc.getElementById('gv-hdp-conv-con') ? parentDoc.getElementById('gv-hdp-conv-con').value : 'Tê 90° (Saída Lateral — 2 Jusantes)',
                dn_manual_mm: Math.round(lerNum('gv-hdp-conv-dn', 0))
            });
            parentWin.__gvFecharModal();
        };

        parentWin.__gvConverterHdnParaHdp = function(nid) {
            enviarParaStreamlit({
                action: 'CONVERT_HDN_TO_HDP',
                id: nid,
                nova_peca: parentDoc.getElementById('gv-hdn-conv-peca') ? parentDoc.getElementById('gv-hdn-conv-peca').value : 'Ralo Seco / Ralo Linear (Box)'
            });
            parentWin.__gvFecharModal();
        };

        // ---- Handlers de salvamento ----
        parentWin.__gvSalvarEsq = function(eid) {
            enviarParaStreamlit({
                action: 'EDIT_ESQ',
                id: eid,
                tipo: parentDoc.getElementById('gv-esq-tipo').value,
                tipologia: parentDoc.getElementById('gv-esq-tipologia').value,
                material: parentDoc.getElementById('gv-esq-material').value,
                sentido_abertura: parentDoc.getElementById('gv-esq-sentido').value,
                bandeira_fixa: parentDoc.getElementById('gv-esq-bandeira').checked,
                altura_bandeira: lerNum('gv-esq-alt-band', 0.35),
                obs_manual: parentDoc.getElementById('gv-esq-obs').value,
                ambiente_sel: parentDoc.getElementById('gv-esq-amb-sel').value,
                novo_nome_amb: parentDoc.getElementById('gv-esq-amb-rename').value,
                peit_sol: lerNum('gv-esq-peitsol', 0.0),
                altura: lerNum('gv-esq-alt', 1.20),
                largura: lerNum('gv-esq-larg', 0.80),
                alizar_int_larg: lerNum('gv-esq-ai-l', 0.07),
                alizar_int_esp: lerNum('gv-esq-ai-e', 0.015),
                alizar_ext_larg: lerNum('gv-esq-ae-l', 0.07),
                alizar_ext_esp: lerNum('gv-esq-ae-e', 0.015),
                ativa: parentDoc.getElementById('gv-esq-ativa').checked,
                aplicar_ambiente: parentDoc.getElementById('gv-esq-all-amb').checked
            });
            parentWin.__gvFecharModal();
        };

        parentWin.__gvSalvarAmb = function(aid) {
            enviarParaStreamlit({
                action: 'EDIT_AMB',
                id: aid,
                nome: parentDoc.getElementById('gv-amb-nome').value,
                nivel_piso: lerNum('gv-amb-piso', 0.0),
                tem_gesso: parentDoc.getElementById('gv-amb-tem-gesso').checked,
                altura_gesso: lerNum('gv-amb-gesso', 2.70)
            });
            parentWin.__gvFecharModal();
        };

        parentWin.__gvSalvarEle = function(elid) {
            const funcVal = parentDoc.getElementById('gv-ele-funcao').value;
            const cnt = contarModulosEle(funcVal);
            const chk20 = parentDoc.getElementById('gv-ele-chk-20a');
            const sel20 = parentDoc.getElementById('gv-ele-qtd-20a');
            const chk220 = parentDoc.getElementById('gv-ele-chk-220v');
            const sel220 = parentDoc.getElementById('gv-ele-qtd-220v');
            const selCmdIl = parentDoc.getElementById('gv-ele-cmd-ilum');
            const chkEx = parentDoc.getElementById('gv-ele-cmd-exaustor');
            const q20 = (cnt.tomadas > 0 && chk20 && chk20.checked && sel20) ? Math.min(cnt.tomadas, parseInt(sel20.value || '1', 10) || 1) : 0;
            const q220 = (cnt.tomadas > 0 && chk220 && chk220.checked && sel220) ? Math.min(cnt.tomadas, parseInt(sel220.value || '1', 10) || 1) : 0;
            const cmdIl = (selCmdIl && selCmdIl.value && selCmdIl.value !== 'Nenhuma / Não definida') ? selCmdIl.value : '';

            const quadroVal = parentDoc.getElementById('gv-ele-quadro').value;
            const semQuadro = (quadroVal === QUADRO_SEM_LIGACAO);
            const semCarga = semQuadro || ehFuncaoSemCargaEle(funcVal);

            enviarParaStreamlit({
                action: 'EDIT_ELE',
                id: elid,
                caixa: parentDoc.getElementById('gv-ele-caixa').value,
                funcao: funcVal,
                qtd_tomadas_20a: semCarga ? 0 : q20,
                qtd_tomadas_220v: semCarga ? 0 : q220,
                comando_iluminacao: semCarga ? '' : cmdIl,
                comanda_exaustor: semCarga ? false : Boolean(chkEx && chkEx.checked),
                sem_quadro_luz: semQuadro,
                quadro_id: quadroVal,
                circuito: semQuadro ? '' : parentDoc.getElementById('gv-ele-circuito').value,
                equipamento: semCarga ? EQUIP_SEM_CARGA : parentDoc.getElementById('gv-ele-equip').value,
                potencia_w: semCarga ? 0.0 : lerNum('gv-ele-pot', 100.0),
                tensao_v: semCarga ? 0 : Math.round(lerNum('gv-ele-tensao', 127)),
                ambiente_sel: parentDoc.getElementById('gv-ele-amb-sel').value,
                novo_nome_amb: parentDoc.getElementById('gv-ele-amb-rename').value,
                altura_m: lerNum('gv-ele-alt', 0.30),
                rotacao_graus: lerNum('gv-ele-rot', 0.0),
                obs: parentDoc.getElementById('gv-ele-obs') ? parentDoc.getElementById('gv-ele-obs').value : '',
                ativa: parentDoc.getElementById('gv-ele-ativa').checked,
                aplicar_ambiente: parentDoc.getElementById('gv-ele-all-amb').checked
            });
            parentWin.__gvFecharModal();
        };

        parentWin.__gvSalvarMov = function(mid) {
            enviarParaStreamlit({
                action: 'EDIT_MOV',
                id: mid,
                nome: parentDoc.getElementById('gv-mov-nome').value,
                categoria: parentDoc.getElementById('gv-mov-cat').value,
                tipo_frente: parentDoc.getElementById('gv-mov-frente').value,
                portas_abertas: parentDoc.getElementById('gv-mov-abertas').checked,
                material_caixa: parentDoc.getElementById('gv-mov-matc').value,
                material_tampo: parentDoc.getElementById('gv-mov-matt').value,
                ambiente_sel: parentDoc.getElementById('gv-mov-amb-sel').value,
                novo_nome_amb: parentDoc.getElementById('gv-mov-amb-rename').value,
                largura: lerNum('gv-mov-larg', 1.20),
                profundidade: lerNum('gv-mov-prof', 0.60),
                altura: lerNum('gv-mov-alt', 0.90),
                z_base: lerNum('gv-mov-zbase', 0.0),
                cx: lerNum('gv-mov-cx', 2.0),
                cy: lerNum('gv-mov-cy', 2.0),
                rotacao_graus: lerNum('gv-mov-rot', 0.0),
                qtd_modulos: Math.max(1, Math.round(lerNum('gv-mov-mod', 2))),
                qtd_prateleiras: Math.max(0, Math.round(lerNum('gv-mov-prat', 1))),
                qtd_gavetas: Math.max(0, Math.round(lerNum('gv-mov-gav', 0))),
                tem_cabideiro: parentDoc.getElementById('gv-mov-cabid').checked,
                tem_maleiro: parentDoc.getElementById('gv-mov-maleiro').checked,
                ativo: parentDoc.getElementById('gv-mov-ativo').checked
            });
            parentWin.__gvFecharModal();
        };

        // ---- Modal 1: Portas e Janelas ----
        function abrirModalEsq(eid) {
            const info = parentWin.__gvMetaEsq && parentWin.__gvMetaEsq[eid];
            if (!info) return;
            const modal = garantirModal();
            const ehPorta = info.tipo === 'Porta';
            const valPeitSol = ehPorta ? info.soleira : info.peitoril;
            const cat = parentWin.__gvCatEsq || {};
            const optsAmb = '<option value="">(Sem ambiente)</option>' + montarOpts(parentWin.__gvListaAmbs || [], info.ambiente);
            const optsTip = montarOpts(ehPorta ? cat.tip_porta : cat.tip_janela, info.tipologia);
            const optsMat = montarOpts(ehPorta ? cat.mat_porta : cat.mat_janela, info.material);
            const optsSent = montarOpts(cat.sentidos || ['Direita', 'Esquerda', 'Simétrico / Central'], info.sentido_abertura || 'Direita');
            const bandOn = Boolean(info.bandeira_fixa);
            const altBandVal = Number(info.altura_bandeira || (bandOn ? 0.35 : 0.0)).toFixed(2);

            modal.innerHTML = `
                <div style="display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid #334155; padding-bottom:10px; margin-bottom:12px;">
                    <span style="font-size:16px; font-weight:bold; color:${ehPorta ? '#fb923c' : '#38bdf8'};">${ehPorta ? '🚪' : '🪟'} Editar ${escHtml(info.id)} (${escHtml(info.tipo)})</span>
                    <button onclick="window.__gvFecharModal()" style="background:transparent; border:none; color:#94a3b8; font-size:20px; cursor:pointer;">✖</button>
                </div>

                <div style="display:grid; grid-template-columns:1fr 1fr; gap:10px; margin-bottom:10px;">
                    <div>
                        <label style="display:block; font-size:12px; color:#cbd5e1; margin-bottom:4px;">Tipo de Vão:</label>
                        <select id="gv-esq-tipo" onchange="window.__gvSyncTipoLabel()" style="width:100%; background:#1e293b; color:#fff; border:1px solid #475569; border-radius:6px; padding:7px;">
                            <option value="Porta"${ehPorta ? ' selected' : ''}>Porta</option>
                            <option value="Janela"${!ehPorta ? ' selected' : ''}>Janela</option>
                        </select>
                    </div>
                    <div>
                        <label style="display:block; font-size:12px; color:#cbd5e1; margin-bottom:4px;">Largura (m):</label>
                        <input id="gv-esq-larg" type="number" step="0.05" value="${Number(info.largura).toFixed(2)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:6px; padding:7px; font-weight:bold; text-align:center;" />
                    </div>
                </div>

                <div style="background:#1e293b; padding:10px 12px; border-radius:8px; margin-bottom:10px;">
                    <label style="display:block; font-size:12px; color:#38bdf8; margin-bottom:4px;">Tipologia / Sistema de Abertura:</label>
                    <select id="gv-esq-tipologia" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px; margin-bottom:8px;">
                        ${optsTip}
                    </select>
                    <div style="display:grid; grid-template-columns:1.3fr 0.9fr; gap:8px; margin-bottom:8px;">
                        <div>
                            <label style="display:block; font-size:12px; color:#cbd5e1; margin-bottom:4px;">Material / Preenchimento:</label>
                            <select id="gv-esq-material" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px;">
                                ${optsMat}
                            </select>
                        </div>
                        <div>
                            <label style="display:block; font-size:12px; color:#cbd5e1; margin-bottom:4px;">Sentido:</label>
                            <select id="gv-esq-sentido" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px;">
                                ${optsSent}
                            </select>
                        </div>
                    </div>
                    <div style="display:flex; align-items:center; justify-content:space-between; gap:8px; margin-bottom:6px;">
                        <label style="font-size:12px; color:#e2e8f0; cursor:pointer;"><input id="gv-esq-bandeira" type="checkbox" ${bandOn ? 'checked' : ''} onchange="window.__gvToggleBandeiraEsq()" /> Bandeira fixa superior</label>
                        <div id="gv-esq-band-wrap" style="display:flex; align-items:center; gap:6px; opacity:${bandOn ? '1' : '0.38'}; pointer-events:${bandOn ? 'auto' : 'none'};">
                            <span style="font-size:11px; color:#cbd5e1;">Alt. (m):</span>
                            <input id="gv-esq-alt-band" type="number" step="0.05" min="0" max="1.20" value="${altBandVal}" style="width:68px; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:4px; text-align:center;" />
                        </div>
                    </div>
                    <input id="gv-esq-obs" type="text" value="${escHtml(info.obs_manual || '')}" placeholder="Obs. extra p/ tabela DXF (opcional)..." style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px 8px; font-size:12px;" />
                </div>

                <div style="background:#1e293b; padding:10px 12px; border-radius:8px; margin-bottom:10px;">
                    <label style="display:block; font-size:12px; color:#cbd5e1; margin-bottom:4px;">Ambiente Associado:</label>
                    <select id="gv-esq-amb-sel" onchange="window.__gvSyncAmbInput()" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px; margin-bottom:8px;">
                        ${optsAmb}
                    </select>
                    <label style="display:block; font-size:12px; color:#fde047; margin-bottom:4px;">Nome do Ambiente (edite para renomear no projeto):</label>
                    <input id="gv-esq-amb-rename" type="text" value="${escHtml(info.ambiente)}" placeholder="Ex: Quarto Casal, Banheiro Suíte..." style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:7px 10px;" />
                </div>

                <div style="margin-bottom:10px;">
                    <label id="gv-lbl-peitsol" style="display:block; font-size:12px; font-weight:bold; color:#e2e8f0; margin-bottom:5px;">${ehPorta ? 'Soleira da Porta (m):' : 'Peitoril da Janela (m):'}</label>
                    <div style="display:flex; gap:6px;">
                        <button onclick="window.__gvStepInput('gv-esq-peitsol', -0.05, 0)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:7px 12px; cursor:pointer; font-weight:bold;">-0.05</button>
                        <input id="gv-esq-peitsol" type="number" step="0.05" value="${Number(valPeitSol).toFixed(2)}" style="flex:1; background:#020617; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:7px; font-size:15px; font-weight:bold; text-align:center;" />
                        <button onclick="window.__gvStepInput('gv-esq-peitsol', 0.05, 0)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:7px 12px; cursor:pointer; font-weight:bold;">+0.05</button>
                    </div>
                </div>

                <div style="margin-bottom:12px;">
                    <label style="display:block; font-size:12px; font-weight:bold; color:#e2e8f0; margin-bottom:5px;">Altura do Vão (m):</label>
                    <div style="display:flex; gap:6px;">
                        <button onclick="window.__gvStepInput('gv-esq-alt', -0.05, 0.30)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:7px 12px; cursor:pointer; font-weight:bold;">-0.05</button>
                        <input id="gv-esq-alt" type="number" step="0.05" value="${Number(info.altura).toFixed(2)}" style="flex:1; background:#020617; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:7px; font-size:15px; font-weight:bold; text-align:center;" />
                        <button onclick="window.__gvStepInput('gv-esq-alt', 0.05, 0.30)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:7px 12px; cursor:pointer; font-weight:bold;">+0.05</button>
                    </div>
                </div>

                <div style="background:#1e293b; padding:9px 11px; border-radius:8px; margin-bottom:11px; border:1px solid #334155;">
                    <div style="font-size:11.5px; color:#fde047; font-weight:bold; margin-bottom:6px;">🖼️ Alizares / Guarnições — Interno e Externo (m) [0 = Sem]:</div>
                    <div style="display:grid; grid-template-columns:1fr 1fr 1fr 1fr; gap:6px; margin-bottom:6px;">
                        <div>
                            <label style="display:block; font-size:10.5px; color:#93c5fd;">Int. Larg:</label>
                            <input id="gv-esq-ai-l" type="number" step="0.005" min="0" max="0.30" value="${Number(info.alizar_int_larg !== undefined ? info.alizar_int_larg : (ehPorta ? 0.07 : 0.05)).toFixed(3)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #38bdf8; border-radius:5px; padding:5px; text-align:center;" />
                        </div>
                        <div>
                            <label style="display:block; font-size:10.5px; color:#93c5fd;">Int. Esp:</label>
                            <input id="gv-esq-ai-e" type="number" step="0.005" min="0" max="0.10" value="${Number(info.alizar_int_esp !== undefined ? info.alizar_int_esp : 0.015).toFixed(3)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px; text-align:center;" />
                        </div>
                        <div>
                            <label style="display:block; font-size:10.5px; color:#fdba74;">Ext. Larg:</label>
                            <input id="gv-esq-ae-l" type="number" step="0.005" min="0" max="0.30" value="${Number(info.alizar_ext_larg !== undefined ? info.alizar_ext_larg : (ehPorta ? 0.07 : 0.05)).toFixed(3)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #f59e0b; border-radius:5px; padding:5px; text-align:center;" />
                        </div>
                        <div>
                            <label style="display:block; font-size:10.5px; color:#fdba74;">Ext. Esp:</label>
                            <input id="gv-esq-ae-e" type="number" step="0.005" min="0" max="0.10" value="${Number(info.alizar_ext_esp !== undefined ? info.alizar_ext_esp : 0.015).toFixed(3)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px; text-align:center;" />
                        </div>
                    </div>
                    <div style="display:flex; gap:5px;">
                        <button onclick="window.__gvPresetAlizarEsq(0.07, 0.015, 0.07, 0.015)" style="flex:1; background:#0f172a; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:3px; font-size:10.5px; cursor:pointer;">Padrão 7cm</button>
                        <button onclick="window.__gvPresetAlizarEsq(0.05, 0.015, 0.05, 0.015)" style="flex:1; background:#0f172a; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:3px; font-size:10.5px; cursor:pointer;">Fino 5cm</button>
                        <button onclick="window.__gvPresetAlizarEsq(0.07, 0.015, 0.0, 0.0)" style="flex:1; background:#0f172a; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:3px; font-size:10.5px; cursor:pointer;">Só Interno</button>
                        <button onclick="window.__gvPresetAlizarEsq(0.0, 0.0, 0.0, 0.0)" style="flex:1; background:#0f172a; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:3px; font-size:10.5px; cursor:pointer;">Sem Alizar</button>
                    </div>
                </div>

                <div style="margin-bottom:14px; display:flex; flex-direction:column; gap:6px; font-size:12px; color:#cbd5e1;">
                    <label style="cursor:pointer;"><input id="gv-esq-all-amb" type="checkbox" /> Aplicar medidas, alizares, tipologia e material a todas as ${ehPorta ? 'Portas' : 'Janelas'} deste ambiente</label>
                    <label style="cursor:pointer;"><input id="gv-esq-ativa" type="checkbox" ${info.ativa ? 'checked' : ''} /> Esquadria ativa no 3D e nas vistas (desmarque para remover)</label>
                </div>

                <div style="display:flex; gap:8px;">
                    <button onclick="window.__gvSalvarEsq('${escHtml(info.id)}')" style="flex:2; background:#0284c7; color:#fff; border:none; border-radius:8px; padding:10px; font-size:14px; font-weight:bold; cursor:pointer;">💾 Salvar e Atualizar 3D</button>
                    <button onclick="window.__gvFecharModal()" style="flex:0.8; background:#475569; color:#fff; border:none; border-radius:8px; padding:10px; cursor:pointer;">Cancelar</button>
                </div>
            `;
            modal.style.display = 'block';
        }

        // ---- Modal 2: Ambientes ----
        function abrirModalAmb(aid) {
            const info = parentWin.__gvMetaAmb && parentWin.__gvMetaAmb[aid];
            if (!info) return;
            const modal = garantirModal();
            const temGesso = info.tem_gesso !== false;
            modal.innerHTML = `
                <div style="display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid #334155; padding-bottom:10px; margin-bottom:12px;">
                    <span style="font-size:16px; font-weight:bold; color:#38bdf8;">🏷️ Editar Ambiente (${Number(info.area).toFixed(2)} m²)</span>
                    <button onclick="window.__gvFecharModal()" style="background:transparent; border:none; color:#94a3b8; font-size:20px; cursor:pointer;">✖</button>
                </div>

                <div style="margin-bottom:12px;">
                    <label style="display:block; font-size:12px; color:#fde047; margin-bottom:4px;">Nome do Ambiente:</label>
                    <input id="gv-amb-nome" type="text" value="${escHtml(info.nome)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:8px 10px; font-size:14px;" />
                </div>

                <div style="margin-bottom:12px;">
                    <label style="display:block; font-size:12px; font-weight:bold; color:#e2e8f0; margin-bottom:5px;">Nível do Piso (m):</label>
                    <div style="display:flex; gap:6px;">
                        <button onclick="window.__gvStepInput('gv-amb-piso', -0.01, -2.0)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:7px 12px; cursor:pointer; font-weight:bold;">-0.01</button>
                        <input id="gv-amb-piso" type="number" step="0.01" value="${Number(info.nivel_piso).toFixed(2)}" style="flex:1; background:#020617; color:#fff; border:1px solid #475569; border-radius:6px; padding:7px; font-size:15px; font-weight:bold; text-align:center;" />
                        <button onclick="window.__gvStepInput('gv-amb-piso', 0.01, -2.0)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:7px 12px; cursor:pointer; font-weight:bold;">+0.01</button>
                    </div>
                </div>

                <div style="background:#1e293b; padding:10px 12px; border-radius:8px; margin-bottom:14px;">
                    <label style="display:flex; align-items:center; gap:8px; font-size:13px; font-weight:bold; color:#f8fafc; cursor:pointer; margin-bottom:8px;">
                        <input id="gv-amb-tem-gesso" type="checkbox" ${temGesso ? 'checked' : ''} onchange="window.__gvToggleGessoAmb()" style="width:16px; height:16px; cursor:pointer;" />
                        Possui forro de gesso (espessura 1,5 cm)
                    </label>
                    <div id="gv-amb-gesso-wrap" style="opacity:${temGesso ? '1' : '0.38'}; pointer-events:${temGesso ? 'auto' : 'none'}; transition:opacity 0.15s;">
                        <label style="display:block; font-size:12px; color:#cbd5e1; margin-bottom:5px;">Altura do Forro de Gesso (m):</label>
                        <div style="display:flex; gap:6px;">
                            <button onclick="window.__gvStepInput('gv-amb-gesso', -0.05, 1.80)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:7px 12px; cursor:pointer; font-weight:bold;">-0.05</button>
                            <input id="gv-amb-gesso" type="number" step="0.05" value="${Number(info.altura_gesso).toFixed(2)}" style="flex:1; background:#020617; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:7px; font-size:15px; font-weight:bold; text-align:center;" />
                            <button onclick="window.__gvStepInput('gv-amb-gesso', 0.05, 1.80)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:7px 12px; cursor:pointer; font-weight:bold;">+0.05</button>
                        </div>
                    </div>
                </div>

                <div style="display:flex; gap:8px;">
                    <button onclick="window.__gvSalvarAmb('${escHtml(info.id)}')" style="flex:2; background:#0284c7; color:#fff; border:none; border-radius:8px; padding:10px; font-size:14px; font-weight:bold; cursor:pointer;">💾 Salvar Ambiente</button>
                    <button onclick="window.__gvFecharModal()" style="flex:0.8; background:#475569; color:#fff; border:none; border-radius:8px; padding:10px; cursor:pointer;">Cancelar</button>
                </div>
            `;
            modal.style.display = 'block';
        }

        // ---- Modal 3: Caixas Elétricas (4x2 / 4x4 + Módulos 10A/20A & 127V/220V + Comando Luz/Exaustor + Circuito) ----
        function abrirModalEle(elid) {
            const info = parentWin.__gvMetaEle && parentWin.__gvMetaEle[elid];
            if (!info) return;
            const modal = garantirModal();
            const catE = parentWin.__gvCatEle || {};
            const optsAmb = '<option value="">(Sem ambiente)</option>' + montarOpts(parentWin.__gvListaAmbs || [], info.ambiente);
            const listaF = info.caixa === '4x4' ? catE.f_4x4 : catE.f_4x2;
            const optsFunc = montarOpts(listaF, info.funcao);
            const ehPassivaIni = ehFuncaoSemCargaEle(info.funcao);
            const semQIni = Boolean(info.sem_quadro_luz) || (info.quadro_id === QUADRO_SEM_LIGACAO) || (ehPassivaIni && !info.quadro_id);
            const qdrIni = semQIni ? QUADRO_SEM_LIGACAO : (info.quadro_id || 'QDG');
            const eqIni = (ehPassivaIni || semQIni) ? EQUIP_SEM_CARGA : (info.equipamento || 'Tomada de Uso Geral (TUG 100 VA)');
            const optsQuadro = montarOpts(catE.quadros || [QUADRO_SEM_LIGACAO, 'QDG'], qdrIni);
            const optsEquip = montarOpts(catE.equipamentos || [EQUIP_SEM_CARGA, 'Tomada de Uso Geral (TUG 100 VA)'], eqIni);
            const optsIlum = montarOpts(catE.opcoes_ilum_proj || ['Nenhuma / Não definida', 'Iluminação Geral do Ambiente'], info.comando_iluminacao || 'Nenhuma / Não definida');
            const tensAtual = (ehPassivaIni || semQIni) ? '0' : String(info.tensao_v || 127);

            const cntIni = contarModulosEle(info.funcao);
            const ntIni = cntIni.tomadas;
            const q20Ini = Math.min(ntIni, Math.max(0, Number(info.qtd_tomadas_20a || 0)));
            const q220Ini = Math.min(ntIni, Math.max(0, Number(info.qtd_tomadas_220v || 0)));
            const tem20Ini = q20Ini > 0;
            const tem220Ini = q220Ini > 0;

            modal.innerHTML = `
                <div style="display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid #334155; padding-bottom:10px; margin-bottom:10px;">
                    <span id="gv-ele-modal-titulo" style="font-size:16px; font-weight:bold; color:#f87171;">⚡ Editar ${escHtml(info.id)} (Caixa ${escHtml(info.caixa)})</span>
                    <button onclick="window.__gvFecharModal()" style="background:transparent; border:none; color:#94a3b8; font-size:20px; cursor:pointer;">✖</button>
                </div>

                <div style="display:grid; grid-template-columns:0.70fr 1.70fr; gap:8px; margin-bottom:10px;">
                    <div>
                        <label style="display:block; font-size:11.5px; color:#cbd5e1; margin-bottom:3px;">Caixa:</label>
                        <select id="gv-ele-caixa" onchange="window.__gvSyncEleCaixaOpcoes('${escHtml(info.id)}')" style="width:100%; background:#1e293b; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px;">
                            <option value="4x2"${info.caixa === '4x2' ? ' selected' : ''}>4x2</option>
                            <option value="4x4"${info.caixa === '4x4' ? ' selected' : ''}>4x4</option>
                        </select>
                    </div>
                    <div>
                        <label style="display:block; font-size:11.5px; color:#cbd5e1; margin-bottom:3px;">Função / Módulos:</label>
                        <select id="gv-ele-funcao" onchange="window.__gvAoMudarFuncaoEle()" style="width:100%; background:#1e293b; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px;">
                            ${optsFunc}
                        </select>
                    </div>
                </div>

                <div id="gv-ele-bloco-tomadas" style="display:${ntIni > 0 ? 'block' : 'none'}; background:#172554; padding:9px 11px; border-radius:8px; margin-bottom:10px; border:1px solid #3b82f6;">
                    <div id="gv-ele-tit-tomadas" style="font-size:11px; color:#93c5fd; font-weight:bold; margin-bottom:6px;">🔌 Tomadas da Caixa (Padrão 10A / 127V):</div>
                    <div style="display:grid; grid-template-columns:1.15fr 0.85fr; gap:6px; align-items:center; margin-bottom:6px;">
                        <label style="font-size:12px; color:#f8fafc; cursor:pointer;">
                            <input id="gv-ele-chk-20a" type="checkbox" ${tem20Ini ? 'checked' : ''} onchange="window.__gvSyncEleTensaoOuTomada(false)" /> Possui tomada(s) 20A?
                        </label>
                        <select id="gv-ele-qtd-20a" onchange="window.__gvAtualizarResumoTomadasEle(false)" style="width:100%; background:#0f172a; color:#fde047; border:1px solid #475569; border-radius:5px; padding:4px 6px; font-weight:bold;">
                            <option value="${Math.max(1, q20Ini)}" selected>${Math.max(1, q20Ini)}</option>
                        </select>
                    </div>
                    <div style="display:grid; grid-template-columns:1.15fr 0.85fr; gap:6px; align-items:center; margin-bottom:7px;">
                        <label style="font-size:12px; color:#f8fafc; cursor:pointer;">
                            <input id="gv-ele-chk-220v" type="checkbox" ${tem220Ini ? 'checked' : ''} onchange="window.__gvAtualizarResumoTomadasEle(true); window.__gvSyncEleTensaoOuTomada(false);" /> Possui tomada(s) 220V?
                        </label>
                        <select id="gv-ele-qtd-220v" onchange="window.__gvAtualizarResumoTomadasEle(true)" style="width:100%; background:#0f172a; color:#38bdf8; border:1px solid #475569; border-radius:5px; padding:4px 6px; font-weight:bold;">
                            <option value="${Math.max(1, q220Ini)}" selected>${Math.max(1, q220Ini)}</option>
                        </select>
                    </div>
                    <div id="gv-ele-resumo-tomadas" style="font-size:11px; color:#4ade80; background:#0f172a; border-radius:5px; padding:5px 8px; font-weight:bold;"></div>
                </div>

                <div id="gv-ele-bloco-interr" style="display:none; background:#1e293b; padding:9px 11px; border-radius:8px; margin-bottom:10px; border:1px solid #ca8a04;">
                    <div style="font-size:11px; color:#facc15; font-weight:bold; margin-bottom:6px;">💡 Comando dos Interruptores (Iluminação do Projeto / Exaustor):</div>
                    <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Iluminação / LED do Projeto Comandada:</label>
                    <select id="gv-ele-cmd-ilum" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:5px; margin-bottom:7px;">
                        ${optsIlum}
                    </select>
                    <label style="font-size:12px; color:#fef08a; cursor:pointer;">
                        <input id="gv-ele-cmd-exaustor" type="checkbox" ${info.comanda_exaustor ? 'checked' : ''} onchange="window.__gvToggleExaustorEle()" /> Aciona Exaustor de Banheiro (+40W)
                    </label>
                </div>

                <div style="background:#1e293b; padding:9px 11px; border-radius:8px; margin-bottom:10px; border:1px solid #334155;">
                    <div style="font-size:11px; color:#fde047; font-weight:bold; margin-bottom:6px;">⚡ Circuito, Quadro de Luz e Carga Máxima (NBR 5410):</div>
                    <div style="display:grid; grid-template-columns:1.25fr 0.75fr; gap:8px; margin-bottom:8px;">
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Quadro de Luz:</label>
                            <select id="gv-ele-quadro" onchange="window.__gvAoMudarQuadroEle()" style="width:100%; background:#0f172a; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:6px;">
                                ${optsQuadro}
                            </select>
                        </div>
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Circuito (ex: C01, TUE01):</label>
                            <input id="gv-ele-circuito" type="text" value="${escHtml(semQIni ? '' : (info.circuito || 'C01'))}" style="width:100%; box-sizing:border-box; background:#020617; color:#fde047; border:1px solid #38bdf8; border-radius:6px; padding:6px 8px; font-weight:bold; text-align:center;" />
                        </div>
                    </div>
                    <div id="gv-ele-aviso-sem-carga" style="display:none; font-size:11px; color:#93c5fd; background:#0f172a; border:1px dashed #3b82f6; border-radius:6px; padding:7px 9px; line-height:1.45; margin-bottom:8px;"></div>
                    <div id="gv-ele-wrap-carga-ele">
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Equipamento Conectado (auto-preenche potência):</label>
                        <select id="gv-ele-equip" onchange="window.__gvSyncEleEquip()" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px; margin-bottom:8px;">
                            ${optsEquip}
                        </select>
                        <div style="display:grid; grid-template-columns:1.2fr 0.8fr; gap:8px; margin-bottom:6px;">
                            <div>
                                <label style="display:block; font-size:11px; color:#4ade80; margin-bottom:3px;">Carga Máxima Ligada (W):</label>
                                <input id="gv-ele-pot" type="number" min="0" max="20000" step="10" value="${Number(info.potencia_w || 0).toFixed(0)}" oninput="window.__gvAtualizarInfoCapEle()" style="width:100%; box-sizing:border-box; background:#020617; color:#4ade80; border:1px solid #22c55e; border-radius:6px; padding:6px; font-weight:bold; text-align:center;" />
                            </div>
                            <div>
                                <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Tensão (V):</label>
                                <select id="gv-ele-tensao" onchange="window.__gvSyncEleTensaoOuTomada(true)" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px;">
                                    <option value="0"${tensAtual === '0' ? ' selected' : ''}>— (Sem tensão)</option>
                                    <option value="110"${tensAtual === '110' ? ' selected' : ''}>110 V</option>
                                    <option value="127"${tensAtual === '127' ? ' selected' : ''}>127 V</option>
                                    <option value="220"${tensAtual === '220' ? ' selected' : ''}>220 V</option>
                                    <option value="380"${tensAtual === '380' ? ' selected' : ''}>380 V</option>
                                </select>
                            </div>
                        </div>
                        <div id="gv-ele-cap-info" style="font-size:10.5px; color:#cbd5e1; background:#0f172a; border:1px solid #334155; border-radius:6px; padding:5px 8px; line-height:1.45; margin-bottom:6px;"></div>
                        <div style="display:flex; gap:5px; margin-bottom:8px;">
                            <button type="button" onclick="window.__gvAplicarPresetPotEle('continuo')" style="flex:1; background:#0f172a; color:#4ade80; border:1px solid #22c55e; border-radius:5px; padding:4px; font-size:10.5px; cursor:pointer; font-weight:bold;">Contínuo 80%</button>
                            <button type="button" onclick="window.__gvAplicarPresetPotEle('nominal')" style="flex:1; background:#0f172a; color:#38bdf8; border:1px solid #0284c7; border-radius:5px; padding:4px; font-size:10.5px; cursor:pointer; font-weight:bold;">Nominal 100%</button>
                            <button type="button" onclick="window.__gvAplicarPresetPotEle('nbr100')" style="flex:1; background:#0f172a; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:4px; font-size:10.5px; cursor:pointer;">NBR Mín.</button>
                        </div>
                    </div>
                    <label style="display:block; font-size:11px; color:#93c5fd; margin-bottom:3px;">📝 Observação / Função e Ponto de Apoio:</label>
                    <input id="gv-ele-obs" type="text" value="${escHtml(info.obs || '')}" placeholder="Ex: Apoio bancada de estudos / TV sala / Ponto RJ45 escrivaninha..." style="width:100%; box-sizing:border-box; background:#020617; color:#f8fafc; border:1px solid #3b82f6; border-radius:6px; padding:6px 8px; font-size:12px;" />
                </div>

                <div style="background:#1e293b; padding:9px 11px; border-radius:8px; margin-bottom:10px;">
                    <label style="display:block; font-size:11.5px; color:#cbd5e1; margin-bottom:3px;">Ambiente Associado:</label>
                    <select id="gv-ele-amb-sel" onchange="window.__gvSyncEleAmbInput()" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:5px; margin-bottom:6px;">
                        ${optsAmb}
                    </select>
                    <input id="gv-ele-amb-rename" type="text" value="${escHtml(info.ambiente)}" placeholder="Renomear ambiente (opcional)..." style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:6px 8px; font-size:12px;" />
                </div>

                <div style="margin-bottom:10px;">
                    <label style="display:block; font-size:11.5px; font-weight:bold; color:#e2e8f0; margin-bottom:4px;">Altura do Piso (m):</label>
                    <div style="display:flex; gap:6px; margin-bottom:6px;">
                        <button onclick="window.__gvStepInput('gv-ele-alt', -0.05, 0.05)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:6px 12px; cursor:pointer; font-weight:bold;">-0.05</button>
                        <input id="gv-ele-alt" type="number" step="0.05" value="${Number(info.altura_m).toFixed(2)}" style="flex:1; background:#020617; color:#fff; border:1px solid #f87171; border-radius:6px; padding:6px; font-size:14px; font-weight:bold; text-align:center;" />
                        <button onclick="window.__gvStepInput('gv-ele-alt', 0.05, 0.05)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:6px 12px; cursor:pointer; font-weight:bold;">+0.05</button>
                    </div>
                    <div style="display:flex; gap:6px;">
                        <button onclick="window.__gvSetEleAlt(0.30)" style="flex:1; background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:4px; font-size:11px; cursor:pointer;">Baixa 0.30</button>
                        <button onclick="window.__gvSetEleAlt(1.10)" style="flex:1; background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:4px; font-size:11px; cursor:pointer;">Média 1.10</button>
                        <button onclick="window.__gvSetEleAlt(1.20)" style="flex:1; background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:4px; font-size:11px; cursor:pointer;">Bancada 1.20</button>
                        <button onclick="window.__gvSetEleAlt(2.00)" style="flex:1; background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:4px; font-size:11px; cursor:pointer;">Alta 2.00</button>
                    </div>
                </div>

                <div style="margin-bottom:10px;">
                    <label style="display:block; font-size:11px; color:#fde047; margin-bottom:3px;">Rotação Eixo Z (°) da Caixa 4x2/4x4:</label>
                    <div style="display:flex; gap:6px;">
                        <input id="gv-ele-rot" type="number" step="15" value="${Number(info.rotacao_graus || 0).toFixed(0)}" style="flex:1; background:#020617; color:#fde047; border:1px solid #475569; border-radius:6px; padding:5px; text-align:center; font-weight:bold;" />
                        <button onclick="window.__gvRotInput('gv-ele-rot', 90)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:5px 12px; cursor:pointer; font-weight:bold;">+90°</button>
                        <button onclick="window.__gvSetVal('gv-ele-rot', 0)" style="background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:6px; padding:5px 10px; font-size:11px; cursor:pointer;">0°</button>
                        <button onclick="window.__gvSetVal('gv-ele-rot', 90)" style="background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:6px; padding:5px 10px; font-size:11px; cursor:pointer;">90°</button>
                    </div>
                </div>

                <div style="margin-bottom:12px; display:flex; flex-direction:column; gap:5px; font-size:12px; color:#cbd5e1;">
                    <label style="cursor:pointer;"><input id="gv-ele-all-amb" type="checkbox" /> Aplicar altura a todos os pontos desta mesma função neste ambiente</label>
                    <label style="cursor:pointer;"><input id="gv-ele-ativa" type="checkbox" ${info.ativa ? 'checked' : ''} /> Ponto elétrico ativo no 3D, vistas e circuitos (desmarque para remover)</label>
                </div>

                <div style="display:flex; gap:8px;">
                    <button onclick="window.__gvSalvarEle('${escHtml(info.id)}')" style="flex:2; background:#dc2626; color:#fff; border:none; border-radius:8px; padding:10px; font-size:14px; font-weight:bold; cursor:pointer;">💾 Salvar e Atualizar 3D / Circuitos</button>
                    <button onclick="window.__gvFecharModal()" style="flex:0.8; background:#475569; color:#fff; border:none; border-radius:8px; padding:10px; cursor:pointer;">Cancelar</button>
                </div>
            `;
            modal.style.display = 'block';
            parentWin.__gvAtualizarResumoTomadasEle(false);
            parentWin.__gvAtualizarModoCargaEle();
        }

        // ---- Modal 4: Móveis & Marcenaria ----
        function abrirModalMov(mid) {
            const info = parentWin.__gvMetaMov && parentWin.__gvMetaMov[mid];
            if (!info) return;
            const modal = garantirModal();
            const cat = parentWin.__gvCatMov || {};
            const optsAmb = '<option value="">(Sem ambiente)</option>' + montarOpts(parentWin.__gvListaAmbs || [], info.ambiente);

            modal.innerHTML = `
                <div style="display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid #334155; padding-bottom:10px; margin-bottom:12px;">
                    <span style="font-size:16px; font-weight:bold; color:#34d399;">🪑 Editar ${escHtml(info.id)} — ${escHtml(info.nome)}</span>
                    <button onclick="window.__gvFecharModal()" style="background:transparent; border:none; color:#94a3b8; font-size:20px; cursor:pointer;">✖</button>
                </div>

                <div style="display:grid; grid-template-columns:1fr 1fr; gap:8px; margin-bottom:10px;">
                    <div>
                        <label style="display:block; font-size:12px; color:#cbd5e1; margin-bottom:3px;">Nome do Móvel:</label>
                        <input id="gv-mov-nome" type="text" value="${escHtml(info.nome)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #34d399; border-radius:6px; padding:6px 8px;" />
                    </div>
                    <div>
                        <label style="display:block; font-size:12px; color:#cbd5e1; margin-bottom:3px;">Categoria:</label>
                        <select id="gv-mov-cat" style="width:100%; background:#1e293b; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px;">
                            ${montarOpts(cat.categorias, info.categoria)}
                        </select>
                    </div>
                </div>

                <div style="background:#1e293b; padding:9px 11px; border-radius:8px; margin-bottom:10px;">
                    <div style="display:grid; grid-template-columns:1fr 1fr; gap:8px; margin-bottom:8px;">
                        <div>
                            <label style="display:block; font-size:11px; color:#38bdf8; margin-bottom:3px;">Tipo de Frente:</label>
                            <select id="gv-mov-frente" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px;">
                                ${montarOpts(cat.frentes, info.tipo_frente)}
                            </select>
                        </div>
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Material Caixa:</label>
                            <select id="gv-mov-matc" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px;">
                                ${montarOpts(cat.mat_caixa, info.material_caixa)}
                            </select>
                        </div>
                    </div>
                    <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Tampo / Bancada:</label>
                    <select id="gv-mov-matt" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px;">
                        ${montarOpts(cat.mat_tampo, info.material_tampo)}
                    </select>
                </div>

                <div style="display:grid; grid-template-columns:1fr 1fr 1fr 1fr; gap:6px; margin-bottom:10px;">
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Larg (m):</label>
                        <input id="gv-mov-larg" type="number" step="0.05" value="${Number(info.largura).toFixed(2)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #34d399; border-radius:5px; padding:6px; text-align:center; font-weight:bold;" />
                    </div>
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Prof (m):</label>
                        <input id="gv-mov-prof" type="number" step="0.05" value="${Number(info.profundidade).toFixed(2)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:6px; text-align:center;" />
                    </div>
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Alt (m):</label>
                        <input id="gv-mov-alt" type="number" step="0.05" value="${Number(info.altura).toFixed(2)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #34d399; border-radius:5px; padding:6px; text-align:center; font-weight:bold;" />
                    </div>
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Base Z:</label>
                        <input id="gv-mov-zbase" type="number" step="0.05" value="${Number(info.z_base).toFixed(2)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:6px; text-align:center;" />
                    </div>
                </div>

                <div style="display:grid; grid-template-columns:1fr 1fr 1.2fr; gap:6px; margin-bottom:10px;">
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Posição X (m):</label>
                        <input id="gv-mov-cx" type="number" step="0.05" value="${Number(info.cx).toFixed(3)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:6px; text-align:center;" />
                    </div>
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Posição Y (m):</label>
                        <input id="gv-mov-cy" type="number" step="0.05" value="${Number(info.cy).toFixed(3)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:6px; text-align:center;" />
                    </div>
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Rotação (°):</label>
                        <div style="display:flex; gap:4px;">
                            <input id="gv-mov-rot" type="number" step="90" value="${Number(info.rotacao_graus).toFixed(0)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:6px; text-align:center;" />
                            <button onclick="window.__gvRotMov(90)" style="background:#334155; color:#fff; border:none; border-radius:5px; padding:0 8px; cursor:pointer; font-weight:bold;">+90°</button>
                        </div>
                    </div>
                </div>

                <div style="background:#1e293b; padding:8px 11px; border-radius:8px; margin-bottom:10px;">
                    <div style="font-size:11px; color:#fde047; margin-bottom:6px; font-weight:bold;">Modulação Interna (camada tracejada):</div>
                    <div style="display:grid; grid-template-columns:1fr 1fr 1fr; gap:6px; margin-bottom:6px;">
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1;">Módulos:</label>
                            <input id="gv-mov-mod" type="number" min="1" max="10" step="1" value="${Number(info.qtd_modulos)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px; text-align:center;" />
                        </div>
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1;">Prateleiras:</label>
                            <input id="gv-mov-prat" type="number" min="0" max="12" step="1" value="${Number(info.qtd_prateleiras)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px; text-align:center;" />
                        </div>
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1;">Gavetas:</label>
                            <input id="gv-mov-gav" type="number" min="0" max="12" step="1" value="${Number(info.qtd_gavetas)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px; text-align:center;" />
                        </div>
                    </div>
                    <div style="display:flex; gap:12px; font-size:12px; color:#cbd5e1;">
                        <label style="cursor:pointer;"><input id="gv-mov-cabid" type="checkbox" ${info.tem_cabideiro ? 'checked' : ''} /> Cabideiro</label>
                        <label style="cursor:pointer;"><input id="gv-mov-maleiro" type="checkbox" ${info.tem_maleiro ? 'checked' : ''} /> Maleiro</label>
                        <label style="cursor:pointer;"><input id="gv-mov-abertas" type="checkbox" ${info.portas_abertas ? 'checked' : ''} /> Portas Abertas</label>
                    </div>
                </div>

                <div style="background:#1e293b; padding:8px 11px; border-radius:8px; margin-bottom:10px;">
                    <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Ambiente Associado:</label>
                    <select id="gv-mov-amb-sel" onchange="window.__gvSyncMovAmbInput()" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:5px; margin-bottom:6px;">
                        ${optsAmb}
                    </select>
                    <input id="gv-mov-amb-rename" type="text" value="${escHtml(info.ambiente)}" placeholder="Renomear ambiente (opcional)..." style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:6px 8px; font-size:12px;" />
                </div>

                <div style="margin-bottom:12px; font-size:12px; color:#cbd5e1;">
                    <label style="cursor:pointer;"><input id="gv-mov-ativo" type="checkbox" ${info.ativo ? 'checked' : ''} /> Móvel ativo no 3D, vistas e marcenaria (desmarque para ocultar)</label>
                </div>

                <div style="display:flex; gap:8px;">
                    <button onclick="window.__gvSalvarMov('${escHtml(info.id)}')" style="flex:2; background:#059669; color:#fff; border:none; border-radius:8px; padding:10px; font-size:14px; font-weight:bold; cursor:pointer;">💾 Salvar e Atualizar 3D</button>
                    <button onclick="window.__gvFecharModal()" style="flex:0.8; background:#475569; color:#fff; border:none; border-radius:8px; padding:10px; cursor:pointer;">Cancelar</button>
                </div>
            `;
            modal.style.display = 'block';
        }

        // ---- Modal 5: Quadros de Luz (ENTRADA / QDG / QDS 01, QDS 02...) ----
        function abrirModalQdr(qid) {
            const info = parentWin.__gvMetaQdr && parentWin.__gvMetaQdr[qid];
            if (!info) return;
            const modal = garantirModal();
            const catQ = parentWin.__gvCatQdr || {};
            const ehEnt = info.tipo === 'ENTRADA';
            const optsAmb = '<option value="">(Sem ambiente)</option>' + montarOpts(parentWin.__gvListaAmbs || [], info.ambiente);
            const paisLista = (catQ.pais || ['', 'ENTRADA', 'QDG']).filter(function(p) { return p !== info.id; });
            const optsPai = montarOpts(paisLista, info.pai_id || '');
            const optsSys = montarOpts(catQ.sistemas || ['Bifásico 127/220V (2F+N+T)'], catQ.sistema_atual || 'Bifásico 127/220V (2F+N+T)');
            const optsDisjEnt = montarOpts((catQ.disjuntores_entrada || [40, 50, 63, 80, 100]).map(String), String(catQ.disjuntor_entrada_atual || 63));

            modal.innerHTML = `
                <div style="display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid #334155; padding-bottom:10px; margin-bottom:10px;">
                    <span style="font-size:16px; font-weight:bold; color:#60a5fa;">⚡ Editar ${escHtml(info.id)} (${escHtml(info.tipo)})</span>
                    <button onclick="window.__gvFecharModal()" style="background:transparent; border:none; color:#94a3b8; font-size:20px; cursor:pointer;">✖</button>
                </div>

                <div style="display:grid; grid-template-columns:0.75fr 1.65fr; gap:8px; margin-bottom:10px;">
                    <div>
                        <label style="display:block; font-size:11.5px; color:#cbd5e1; margin-bottom:3px;">Tipo:</label>
                        <select id="gv-qdr-tipo" onchange="window.__gvSyncQdrTipo()" style="width:100%; background:#1e293b; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px;">
                            <option value="ENTRADA"${info.tipo === 'ENTRADA' ? ' selected' : ''}>ENTRADA</option>
                            <option value="QDG"${info.tipo === 'QDG' ? ' selected' : ''}>QDG</option>
                            <option value="QDS"${info.tipo === 'QDS' ? ' selected' : ''}>QDS</option>
                        </select>
                    </div>
                    <div>
                        <label style="display:block; font-size:11.5px; color:#cbd5e1; margin-bottom:3px;">Nome / Identificação:</label>
                        <input id="gv-qdr-nome" type="text" value="${escHtml(info.nome)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:6px 8px;" />
                    </div>
                </div>

                <div id="gv-qdr-bloco-entrada" style="display:${ehEnt ? 'block' : 'none'}; background:#1e293b; padding:9px 11px; border-radius:8px; margin-bottom:10px; border:1px solid #3b82f6;">
                    <div style="font-size:11px; color:#fde047; font-weight:bold; margin-bottom:6px;">⚡ Padrão de Entrada da Concessionária:</div>
                    <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Sistema de Fornecimento:</label>
                    <select id="gv-qdr-sys" style="width:100%; background:#0f172a; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:6px; margin-bottom:8px;">
                        ${optsSys}
                    </select>
                    <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Disjuntor de Entrada (A):</label>
                    <select id="gv-qdr-disj-ent" style="width:100%; background:#0f172a; color:#4ade80; border:1px solid #22c55e; border-radius:6px; padding:6px; font-weight:bold;">
                        ${optsDisjEnt}
                    </select>
                </div>

                <div id="gv-qdr-bloco-dist" style="display:${ehEnt ? 'none' : 'block'}; background:#1e293b; padding:9px 11px; border-radius:8px; margin-bottom:10px; border:1px solid #334155;">
                    <div style="font-size:11px; color:#38bdf8; font-weight:bold; margin-bottom:6px;">🔌 Alimentação, Proteções (NBR 5410) e Reserva:</div>
                    <div style="display:grid; grid-template-columns:1fr 1fr 0.8fr; gap:8px; margin-bottom:8px;">
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Alimentado por:</label>
                            <select id="gv-qdr-pai" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px;">
                                ${optsPai}
                            </select>
                        </div>
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Dist. Manual (m):</label>
                            <input id="gv-qdr-dist" type="number" min="0" max="300" step="0.5" value="${Number(info.distancia_pai_manual_m || 0).toFixed(1)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px; text-align:center;" />
                        </div>
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Reserva (%):</label>
                            <input id="gv-qdr-res" type="number" min="0" max="100" step="5" value="${Number(info.reserva_pct || 25).toFixed(0)}" style="width:100%; box-sizing:border-box; background:#020617; color:#4ade80; border:1px solid #475569; border-radius:6px; padding:6px; text-align:center; font-weight:bold;" />
                        </div>
                    </div>
                    <div style="margin-bottom:8px;">
                        <label style="display:block; font-size:11px; color:#fde047; margin-bottom:3px;">Passagem do Eletroduto Alimentador (Pai → este Quadro):</label>
                        <select id="gv-qdr-rota" style="width:100%; background:#0f172a; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:6px;">
                            ${montarOpts(catQ.rotas_alim || ['Teto / Acima do Gesso', 'Embaixo do Chão (Piso / Subterrâneo)'], info.rota_alimentacao || 'Teto / Acima do Gesso')}
                        </select>
                    </div>
                    <div style="display:flex; gap:16px; font-size:12px; color:#e2e8f0;">
                        <label style="cursor:pointer;"><input id="gv-qdr-dps" type="checkbox" ${info.tem_dps ? 'checked' : ''} /> Proteção Surtos (DPS)</label>
                        <label style="cursor:pointer;"><input id="gv-qdr-idr" type="checkbox" ${info.tem_idr ? 'checked' : ''} /> Proteção Choques (IDR 30mA)</label>
                    </div>
                </div>

                <div style="background:#1e293b; padding:9px 11px; border-radius:8px; margin-bottom:10px;">
                    <label style="display:block; font-size:11.5px; color:#cbd5e1; margin-bottom:3px;">Ambiente Associado:</label>
                    <select id="gv-qdr-amb-sel" onchange="window.__gvSyncQdrAmbInput()" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:5px; margin-bottom:6px;">
                        ${optsAmb}
                    </select>
                    <input id="gv-qdr-amb-rename" type="text" value="${escHtml(info.ambiente)}" placeholder="Renomear ambiente (opcional)..." style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:6px 8px; font-size:12px;" />
                </div>

                <div style="display:grid; grid-template-columns:1fr 1fr 1.25fr; gap:6px; margin-bottom:8px;">
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Posição X (m):</label>
                        <input id="gv-qdr-cx" type="number" step="0.05" value="${Number(info.cx).toFixed(3)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:6px; text-align:center;" />
                    </div>
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Posição Y (m):</label>
                        <input id="gv-qdr-cy" type="number" step="0.05" value="${Number(info.cy).toFixed(3)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:6px; text-align:center;" />
                    </div>
                    <div>
                        <label style="display:block; font-size:11px; color:#fde047; margin-bottom:3px;">Rotação Eixo Z (°):</label>
                        <div style="display:flex; gap:4px;">
                            <input id="gv-qdr-rot" type="number" step="15" value="${Number(info.rotacao_graus || 0).toFixed(0)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fde047; border:1px solid #38bdf8; border-radius:5px; padding:6px; text-align:center; font-weight:bold;" />
                            <button onclick="window.__gvRotInput('gv-qdr-rot', 90)" style="background:#334155; color:#fff; border:none; border-radius:5px; padding:0 8px; cursor:pointer; font-weight:bold;" title="Girar +90° no eixo Z">+90°</button>
                        </div>
                    </div>
                </div>
                <div style="display:flex; gap:5px; margin-bottom:10px;">
                    <button onclick="window.__gvSetVal('gv-qdr-rot', 0)" style="flex:1; background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:3px; font-size:11px; cursor:pointer;">0° (Eixo X)</button>
                    <button onclick="window.__gvSetVal('gv-qdr-rot', 90)" style="flex:1; background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:3px; font-size:11px; cursor:pointer;">90° (Eixo Y)</button>
                    <button onclick="window.__gvSetVal('gv-qdr-rot', 180)" style="flex:1; background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:3px; font-size:11px; cursor:pointer;">180°</button>
                    <button onclick="window.__gvSetVal('gv-qdr-rot', 270)" style="flex:1; background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:3px; font-size:11px; cursor:pointer;">270°</button>
                </div>

                <div style="margin-bottom:10px;">
                    <label style="display:block; font-size:11.5px; font-weight:bold; color:#e2e8f0; margin-bottom:4px;">Altura de Instalação Z (m):</label>
                    <div style="display:flex; gap:6px; margin-bottom:6px;">
                        <button onclick="window.__gvStepInput('gv-qdr-z', -0.05, 0.20)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:6px 12px; cursor:pointer; font-weight:bold;">-0.05</button>
                        <input id="gv-qdr-z" type="number" step="0.05" value="${Number(info.z_inst).toFixed(2)}" style="flex:1; background:#020617; color:#fff; border:1px solid #60a5fa; border-radius:6px; padding:6px; font-size:14px; font-weight:bold; text-align:center;" />
                        <button onclick="window.__gvStepInput('gv-qdr-z', 0.05, 0.20)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:6px 12px; cursor:pointer; font-weight:bold;">+0.05</button>
                    </div>
                    <div style="display:flex; gap:6px;">
                        <button onclick="window.__gvSetQdrAlt(1.20)" style="flex:1; background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:4px; font-size:11px; cursor:pointer;">1.20m</button>
                        <button onclick="window.__gvSetQdrAlt(1.40)" style="flex:1; background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:4px; font-size:11px; cursor:pointer;">1.40m</button>
                        <button onclick="window.__gvSetQdrAlt(1.50)" style="flex:1; background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:4px; font-size:11px; cursor:pointer;">Padrão 1.50m</button>
                        <button onclick="window.__gvSetQdrAlt(1.60)" style="flex:1; background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:4px; font-size:11px; cursor:pointer;">1.60m</button>
                    </div>
                </div>

                <input id="gv-qdr-obs" type="text" value="${escHtml(info.obs || '')}" placeholder="Observações técnicas do quadro (opcional)..." style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px 8px; font-size:12px; margin-bottom:10px;" />

                <div style="margin-bottom:12px; font-size:12px; color:#cbd5e1;">
                    <label style="cursor:pointer;"><input id="gv-qdr-ativo" type="checkbox" ${info.ativo ? 'checked' : ''} /> Quadro ativo no 3D e no cálculo NBR 5410</label>
                </div>

                <div style="display:flex; gap:8px;">
                    <button onclick="window.__gvSalvarQdr('${escHtml(info.id)}')" style="flex:2; background:#2563eb; color:#fff; border:none; border-radius:8px; padding:10px; font-size:14px; font-weight:bold; cursor:pointer;">💾 Salvar Quadro e Atualizar 3D</button>
                    <button onclick="window.__gvFecharModal()" style="flex:0.8; background:#475569; color:#fff; border:none; border-radius:8px; padding:10px; cursor:pointer;">Cancelar</button>
                </div>
            `;
            modal.style.display = 'block';
        }

        // ---- Modal 6: Marmoraria / Pedras Ornamentais (MRM:) ----
        function abrirModalMrm(pid) {
            const info = parentWin.__gvMetaMrm && parentWin.__gvMetaMrm[pid];
            if (!info) return;
            const modal = garantirModal();
            const cat = parentWin.__gvCatMrm || {};
            const optsAmb = '<option value="">(Sem ambiente)</option>' + montarOpts(parentWin.__gvListaAmbs || [], info.ambiente);
            const ehBanc = info.classe === 'bancada';

            const blocoBanc = ehBanc ? `
                <div style="background:#1e293b; padding:9px 11px; border-radius:8px; margin-bottom:10px; border:1px solid #334155;">
                    <div style="font-size:11px; color:#38bdf8; font-weight:bold; margin-bottom:6px;">🪨 Ilharga, Saia, Frontão & Recortes:</div>
                    <div style="display:grid; grid-template-columns:1.35fr 0.85fr; gap:8px; margin-bottom:8px;">
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Ilharga Lateral (45°):</label>
                            <select id="gv-mrm-ilh" style="width:100%; background:#0f172a; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:5px;">
                                ${montarOpts(cat.ilhargas, info.ilharga)}
                            </select>
                        </div>
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Alt. Ilharga (m):</label>
                            <input id="gv-mrm-ailh" type="number" step="0.02" value="${Number(info.alt_ilharga || 0.90).toFixed(2)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px; text-align:center;" />
                        </div>
                    </div>
                    <div style="display:grid; grid-template-columns:1fr 1fr 1fr; gap:6px; margin-bottom:8px; align-items:center;">
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:2px;">Saia (m):</label>
                            <input id="gv-mrm-saia" type="number" step="0.01" value="${Number(info.alt_saia || 0).toFixed(2)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px; text-align:center;" />
                        </div>
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:2px;">Frontão (m):</label>
                            <input id="gv-mrm-front" type="number" step="0.02" value="${Number(info.alt_frontao || 0).toFixed(2)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px; text-align:center;" />
                        </div>
                        <div style="font-size:11px; color:#cbd5e1; display:flex; flex-direction:column; gap:3px;">
                            <label style="cursor:pointer;"><input id="gv-mrm-fe" type="checkbox" ${info.frontao_esq ? 'checked' : ''} /> Front. Esq</label>
                            <label style="cursor:pointer;"><input id="gv-mrm-fd" type="checkbox" ${info.frontao_dir ? 'checked' : ''} /> Front. Dir</label>
                        </div>
                    </div>
                    <div style="display:grid; grid-template-columns:1.5fr 0.7fr; gap:6px; margin-bottom:6px;">
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:2px;">Cuba:</label>
                            <select id="gv-mrm-cuba" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px;">
                                ${montarOpts(cat.cubas, info.tipo_cuba)}
                            </select>
                        </div>
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:2px;">Eixo X (m):</label>
                            <input id="gv-mrm-cubax" type="number" step="0.02" value="${Number(info.pos_cuba_x || 0.70).toFixed(2)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px; text-align:center;" />
                        </div>
                    </div>
                    <div style="display:grid; grid-template-columns:1.5fr 0.7fr; gap:6px;">
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:2px;">Cooktop:</label>
                            <select id="gv-mrm-cook" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px;">
                                ${montarOpts(cat.cooktops, info.tipo_cooktop)}
                            </select>
                        </div>
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:2px;">Eixo X (m):</label>
                            <input id="gv-mrm-cookx" type="number" step="0.02" value="${Number(info.pos_cooktop_x || 1.50).toFixed(2)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px; text-align:center;" />
                        </div>
                    </div>
                </div>
            ` : `
                <input id="gv-mrm-saia" type="hidden" value="${Number(info.alt_saia || 0).toFixed(2)}" />
                <input id="gv-mrm-front" type="hidden" value="0" />
                <input id="gv-mrm-ailh" type="hidden" value="0" />
                <input id="gv-mrm-cubax" type="hidden" value="0" />
                <input id="gv-mrm-cookx" type="hidden" value="0" />
            `;

            modal.innerHTML = `
                <div style="display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid #334155; padding-bottom:10px; margin-bottom:10px;">
                    <span style="font-size:16px; font-weight:bold; color:#e2e8f0;">🪨 Editar ${escHtml(info.id)} — ${escHtml(info.nome)}</span>
                    <button onclick="window.__gvFecharModal()" style="background:transparent; border:none; color:#94a3b8; font-size:20px; cursor:pointer;">✖</button>
                </div>

                <div style="display:grid; grid-template-columns:1fr 1.2fr; gap:8px; margin-bottom:8px;">
                    <div>
                        <label style="display:block; font-size:11.5px; color:#cbd5e1; margin-bottom:3px;">Nome da Peça:</label>
                        <input id="gv-mrm-nome" type="text" value="${escHtml(info.nome)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:6px 8px;" />
                    </div>
                    <div>
                        <label style="display:block; font-size:11.5px; color:#cbd5e1; margin-bottom:3px;">Pedra / Material:</label>
                        <select id="gv-mrm-pedra" style="width:100%; background:#1e293b; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px;">
                            ${montarOpts(cat.pedras, info.pedra)}
                        </select>
                    </div>
                </div>

                <div style="display:grid; grid-template-columns:1fr 1fr; gap:8px; margin-bottom:10px;">
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Superfície:</label>
                        <select id="gv-mrm-sup" style="width:100%; background:#1e293b; color:#fff; border:1px solid #475569; border-radius:6px; padding:5px;">
                            ${montarOpts(cat.superficies, info.acabamento_sup)}
                        </select>
                    </div>
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Acabamento Borda:</label>
                        <select id="gv-mrm-borda" style="width:100%; background:#1e293b; color:#fff; border:1px solid #475569; border-radius:6px; padding:5px;">
                            ${montarOpts(cat.bordas, info.borda)}
                        </select>
                    </div>
                </div>

                <div style="display:grid; grid-template-columns:1fr 1fr 0.8fr 0.9fr; gap:6px; margin-bottom:10px;">
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:2px;">Comp (m):</label>
                        <input id="gv-mrm-comp" type="number" step="0.02" value="${Number(info.comprimento).toFixed(2)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #38bdf8; border-radius:5px; padding:6px; text-align:center; font-weight:bold;" />
                    </div>
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:2px;">Prof (m):</label>
                        <input id="gv-mrm-prof" type="number" step="0.01" value="${Number(info.profundidade).toFixed(2)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:6px; text-align:center;" />
                    </div>
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:2px;">Esp(mm):</label>
                        <input id="gv-mrm-esp" type="number" step="5" value="${Number(info.espessura_mm || 20)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:6px; text-align:center;" />
                    </div>
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:2px;">Topo Z:</label>
                        <input id="gv-mrm-z" type="number" step="0.02" value="${Number(info.z_topo).toFixed(2)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #38bdf8; border-radius:5px; padding:6px; text-align:center; font-weight:bold;" />
                    </div>
                </div>

                ${blocoBanc}

                <div style="display:grid; grid-template-columns:1fr 1fr 1.2fr; gap:6px; margin-bottom:8px;">
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:2px;">Posição X (m):</label>
                        <input id="gv-mrm-cx" type="number" step="0.05" value="${Number(info.cx).toFixed(3)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px; text-align:center;" />
                    </div>
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:2px;">Posição Y (m):</label>
                        <input id="gv-mrm-cy" type="number" step="0.05" value="${Number(info.cy).toFixed(3)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px; text-align:center;" />
                    </div>
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:2px;">Rotação (°):</label>
                        <div style="display:flex; gap:4px;">
                            <input id="gv-mrm-rot" type="number" step="90" value="${Number(info.rotacao_graus).toFixed(0)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px; text-align:center;" />
                            <button onclick="window.__gvRotInput('gv-mrm-rot', 90)" style="background:#334155; color:#fff; border:none; border-radius:5px; padding:0 8px; cursor:pointer; font-weight:bold;">+90°</button>
                        </div>
                    </div>
                </div>

                <div style="background:#1e293b; padding:8px 10px; border-radius:8px; margin-bottom:8px;">
                    <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Ambiente Associado:</label>
                    <select id="gv-mrm-amb-sel" onchange="window.__gvSyncSelToInput('gv-mrm-amb-sel','gv-mrm-amb-rename')" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:5px; margin-bottom:5px;">
                        ${optsAmb}
                    </select>
                    <input id="gv-mrm-amb-rename" type="text" value="${escHtml(info.ambiente)}" placeholder="Renomear ambiente (opcional)..." style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:5px 8px; font-size:12px;" />
                </div>

                <input id="gv-mrm-obs" type="text" value="${escHtml(info.obs_manual || '')}" placeholder="Obs. para marmorista (furo torneira, reforço...)" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px 8px; font-size:12px; margin-bottom:10px;" />

                <div style="margin-bottom:12px; font-size:12px; color:#cbd5e1;">
                    <label style="cursor:pointer;"><input id="gv-mrm-ativo" type="checkbox" ${info.ativo ? 'checked' : ''} /> Peça ativa no 3D, vistas e quadro de marmoraria</label>
                </div>

                <div style="display:flex; gap:8px;">
                    <button onclick="window.__gvSalvarMrm('${escHtml(info.id)}')" style="flex:2; background:#475569; color:#fff; border:1px solid #94a3b8; border-radius:8px; padding:10px; font-size:14px; font-weight:bold; cursor:pointer;">💾 Salvar Peça e Atualizar 3D</button>
                    <button onclick="window.__gvFecharModal()" style="flex:0.8; background:#334155; color:#fff; border:none; border-radius:8px; padding:10px; cursor:pointer;">Cancelar</button>
                </div>
            `;
            modal.style.display = 'block';
        }

        // ---- Modal 7: Pontos de Iluminação & Fitas LED (ILU:) ----
        function abrirModalIlu(iid) {
            const info = parentWin.__gvMetaIlu && parentWin.__gvMetaIlu[iid];
            if (!info) return;
            const modal = garantirModal();
            const cat = parentWin.__gvCatIlu || {};
            const optsAmb = '<option value="">(Sem ambiente)</option>' + montarOpts(parentWin.__gvListaAmbs || [], info.ambiente);
            const optsQuad = montarOpts(cat.quadros || ['QDG'], info.quadro_id || 'QDG');

            modal.innerHTML = `
                <div style="display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid #334155; padding-bottom:10px; margin-bottom:10px;">
                    <span style="font-size:16px; font-weight:bold; color:#facc15;">💡 Editar ${escHtml(info.id)} — Iluminação</span>
                    <button onclick="window.__gvFecharModal()" style="background:transparent; border:none; color:#94a3b8; font-size:20px; cursor:pointer;">✖</button>
                </div>

                <div style="margin-bottom:10px;">
                    <label style="display:block; font-size:11.5px; color:#cbd5e1; margin-bottom:3px;">Modelo de Luminária / Fita LED (auto-preenche potência/fluxo):</label>
                    <select id="gv-ilu-modelo" onchange="window.__gvSyncIluModelo()" style="width:100%; background:#1e293b; color:#fff; border:1px solid #facc15; border-radius:6px; padding:6px;">
                        ${montarOpts(cat.modelos, info.modelo)}
                    </select>
                </div>

                <div style="background:#1e293b; padding:9px 11px; border-radius:8px; margin-bottom:10px; border:1px solid #334155;">
                    <div style="display:grid; grid-template-columns:1fr 0.9fr; gap:8px; margin-bottom:8px;">
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Quadro de Luz:</label>
                            <select id="gv-ilu-quadro" style="width:100%; background:#0f172a; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:6px;">
                                ${optsQuad}
                            </select>
                        </div>
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Circuito (ex: IL01):</label>
                            <input id="gv-ilu-circ" type="text" value="${escHtml(info.circuito || 'IL01')}" style="width:100%; box-sizing:border-box; background:#020617; color:#fde047; border:1px solid #38bdf8; border-radius:6px; padding:6px; font-weight:bold; text-align:center;" />
                        </div>
                    </div>
                    <div style="display:grid; grid-template-columns:1fr 1fr 1fr; gap:6px; margin-bottom:8px;">
                        <div>
                            <label style="display:block; font-size:11px; color:#4ade80; margin-bottom:2px;">Pot. (W ou W/m):</label>
                            <input id="gv-ilu-pot" type="number" step="0.5" value="${Number(info.potencia_w).toFixed(1)}" style="width:100%; box-sizing:border-box; background:#020617; color:#4ade80; border:1px solid #22c55e; border-radius:5px; padding:5px; text-align:center; font-weight:bold;" />
                        </div>
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:2px;">Fluxo (lm):</label>
                            <input id="gv-ilu-fluxo" type="number" step="50" value="${Number(info.fluxo_lm).toFixed(0)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px; text-align:center;" />
                        </div>
                        <div id="gv-ilu-wrap-qtd" style="display:${info.linear ? 'none' : 'block'};">
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:2px;">Qtd. Ponto:</label>
                            <input id="gv-ilu-qtd" type="number" min="1" max="20" step="1" value="${Number(info.qtd_no_ponto || 1)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px; text-align:center;" />
                        </div>
                        <div id="gv-ilu-wrap-lin" style="display:${info.linear ? 'block' : 'none'};">
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:2px;">Compr. (m):</label>
                            <input id="gv-ilu-comp" type="number" min="0.2" max="30" step="0.1" value="${Number(info.comprimento_m || 1.50).toFixed(2)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px; text-align:center;" />
                        </div>
                    </div>
                    <div style="display:grid; grid-template-columns:1.35fr 0.65fr; gap:6px;">
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:2px;">Temperatura de Cor:</label>
                            <select id="gv-ilu-cor" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px;">
                                ${montarOpts(cat.temp_cores, info.temp_cor)}
                            </select>
                        </div>
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:2px;">Tensão:</label>
                            <select id="gv-ilu-tensao" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px;">
                                ${montarOpts(['Bivolt', '127V', '220V', '12V', '24V'], info.tensao)}
                            </select>
                        </div>
                    </div>
                </div>

                <div style="display:grid; grid-template-columns:1fr 1fr 1.1fr; gap:6px; margin-bottom:8px;">
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:2px;">Posição X (m):</label>
                        <input id="gv-ilu-cx" type="number" step="0.05" value="${Number(info.cx).toFixed(3)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px; text-align:center;" />
                    </div>
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:2px;">Posição Y (m):</label>
                        <input id="gv-ilu-cy" type="number" step="0.05" value="${Number(info.cy).toFixed(3)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px; text-align:center;" />
                    </div>
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:2px;">Rotação (°):</label>
                        <div style="display:flex; gap:4px;">
                            <input id="gv-ilu-rot" type="number" step="90" value="${Number(info.rotacao_graus).toFixed(0)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px; text-align:center;" />
                            <button onclick="window.__gvRotInput('gv-ilu-rot', 90)" style="background:#334155; color:#fff; border:none; border-radius:5px; padding:0 8px; cursor:pointer; font-weight:bold;">+90°</button>
                        </div>
                    </div>
                </div>

                <div style="margin-bottom:10px;">
                    <label style="display:block; font-size:11.5px; font-weight:bold; color:#e2e8f0; margin-bottom:4px;">Altura Z da Luminária (m):</label>
                    <div style="display:flex; gap:6px; margin-bottom:6px;">
                        <button onclick="window.__gvStepInput('gv-ilu-z', -0.05, 0.20)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:6px 12px; cursor:pointer; font-weight:bold;">-0.05</button>
                        <input id="gv-ilu-z" type="number" step="0.05" value="${Number(info.altura_z).toFixed(2)}" style="flex:1; background:#020617; color:#fff; border:1px solid #facc15; border-radius:6px; padding:6px; font-size:14px; font-weight:bold; text-align:center;" />
                        <button onclick="window.__gvStepInput('gv-ilu-z', 0.05, 0.20)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:6px 12px; cursor:pointer; font-weight:bold;">+0.05</button>
                    </div>
                    <div style="display:flex; gap:6px;">
                        <button onclick="window.__gvSetVal('gv-ilu-z', 2.40)" style="flex:1; background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:4px; font-size:11px; cursor:pointer;">2.40m</button>
                        <button onclick="window.__gvSetVal('gv-ilu-z', 2.60)" style="flex:1; background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:4px; font-size:11px; cursor:pointer;">2.60m</button>
                        <button onclick="window.__gvSetVal('gv-ilu-z', 2.70)" style="flex:1; background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:4px; font-size:11px; cursor:pointer;">Forro 2.70m</button>
                        <button onclick="window.__gvSetVal('gv-ilu-z', 2.90)" style="flex:1; background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:4px; font-size:11px; cursor:pointer;">Laje 2.90m</button>
                    </div>
                </div>

                <div style="background:#1e293b; padding:8px 10px; border-radius:8px; margin-bottom:10px;">
                    <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Ambiente Associado:</label>
                    <select id="gv-ilu-amb-sel" onchange="window.__gvSyncSelToInput('gv-ilu-amb-sel','gv-ilu-amb-rename')" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:5px; margin-bottom:5px;">
                        ${optsAmb}
                    </select>
                    <input id="gv-ilu-amb-rename" type="text" value="${escHtml(info.ambiente)}" placeholder="Renomear ambiente (opcional)..." style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:5px 8px; font-size:12px;" />
                </div>

                <div style="background:#1e293b; padding:8px 10px; border-radius:8px; margin-bottom:10px; border:1px solid #334155;">
                    <label style="display:block; font-size:11px; color:#fde047; margin-bottom:3px;">📝 Observação / Função e Ponto de Apoio da Iluminação:</label>
                    <input id="gv-ilu-obs" type="text" value="${escHtml(info.obs || '')}" placeholder="Ex: Apoio bancada de estudos / Destaque quadro / Leitura cabeceira..." style="width:100%; box-sizing:border-box; background:#020617; color:#f8fafc; border:1px solid #ca8a04; border-radius:6px; padding:6px 8px; font-size:12px;" />
                </div>

                <div style="margin-bottom:12px; font-size:12px; color:#cbd5e1;">
                    <label style="cursor:pointer;"><input id="gv-ilu-ativo" type="checkbox" ${info.ativo ? 'checked' : ''} /> Ponto de iluminação ativo no 3D, Lux e circuitos NBR 5410</label>
                </div>

                <div style="display:flex; gap:8px;">
                    <button onclick="window.__gvSalvarIlu('${escHtml(info.id)}')" style="flex:2; background:#ca8a04; color:#fff; border:none; border-radius:8px; padding:10px; font-size:14px; font-weight:bold; cursor:pointer;">💾 Salvar Iluminação e Atualizar 3D</button>
                    <button onclick="window.__gvFecharModal()" style="flex:0.8; background:#475569; color:#fff; border:none; border-radius:8px; padding:10px; cursor:pointer;">Cancelar</button>
                </div>
            `;
            modal.style.display = 'block';
        }

        // ---- Modal 8: Ar-Condicionado / HVAC (HVC:) ----
        function abrirModalHvc(hid) {
            const info = parentWin.__gvMetaHvc && parentWin.__gvMetaHvc[hid];
            if (!info) return;
            const modal = garantirModal();
            const cat = parentWin.__gvCatHvc || {};
            const optsAmb = '<option value="">(Externo / Sem ambiente)</option>' + montarOpts(parentWin.__gvListaAmbs || [], info.ambiente);
            const optsQuad = montarOpts(cat.quadros || ['QDG'], info.quadro_id || 'QDG');
            const tensStr = String(info.tensao_v || 220);

            modal.innerHTML = `
                <div style="display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid #334155; padding-bottom:10px; margin-bottom:10px;">
                    <span style="font-size:16px; font-weight:bold; color:#22d3ee;">❄️ Editar ${escHtml(info.id)} — Ar-Condicionado</span>
                    <button onclick="window.__gvFecharModal()" style="background:transparent; border:none; color:#94a3b8; font-size:20px; cursor:pointer;">✖</button>
                </div>

                <div style="display:grid; grid-template-columns:1.55fr 0.75fr; gap:8px; margin-bottom:10px;">
                    <div>
                        <label style="display:block; font-size:11.5px; color:#cbd5e1; margin-bottom:3px;">Modelo (auto-preenche BTU/Potência):</label>
                        <select id="gv-hvc-modelo" onchange="window.__gvSyncHvcModelo()" style="width:100%; background:#1e293b; color:#fff; border:1px solid #22d3ee; border-radius:6px; padding:6px;">
                            ${montarOpts(cat.modelos, info.modelo)}
                        </select>
                    </div>
                    <div>
                        <label style="display:block; font-size:11.5px; color:#cbd5e1; margin-bottom:3px;">Unidade:</label>
                        <select id="gv-hvc-tipo" style="width:100%; background:#1e293b; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px;">
                            <option value="evaporadora"${info.tipo !== 'condensadora' ? ' selected' : ''}>Evaporadora</option>
                            <option value="condensadora"${info.tipo === 'condensadora' ? ' selected' : ''}>Condensadora</option>
                        </select>
                    </div>
                </div>

                <div style="background:#1e293b; padding:9px 11px; border-radius:8px; margin-bottom:10px; border:1px solid #334155;">
                    <div style="font-size:11px; color:#fde047; font-weight:bold; margin-bottom:6px;">⚡ Circuito Dedicado (NBR 5410) & Capacidade:</div>
                    <div style="display:grid; grid-template-columns:1fr 0.9fr; gap:8px; margin-bottom:8px;">
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Quadro de Luz:</label>
                            <select id="gv-hvc-quadro" style="width:100%; background:#0f172a; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:6px;">
                                ${optsQuad}
                            </select>
                        </div>
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Circuito (ex: AC01):</label>
                            <input id="gv-hvc-circ" type="text" value="${escHtml(info.circuito || 'AC01')}" style="width:100%; box-sizing:border-box; background:#020617; color:#fde047; border:1px solid #38bdf8; border-radius:6px; padding:6px; font-weight:bold; text-align:center;" />
                        </div>
                    </div>
                    <div style="display:grid; grid-template-columns:1fr 1fr 0.8fr 0.8fr; gap:6px;">
                        <div>
                            <label style="display:block; font-size:11px; color:#22d3ee; margin-bottom:2px;">BTU/h:</label>
                            <input id="gv-hvc-btu" type="number" step="1000" value="${Number(info.btu || 12000)}" style="width:100%; box-sizing:border-box; background:#020617; color:#22d3ee; border:1px solid #06b6d4; border-radius:5px; padding:5px; text-align:center; font-weight:bold;" />
                        </div>
                        <div>
                            <label style="display:block; font-size:11px; color:#4ade80; margin-bottom:2px;">Pot. (W):</label>
                            <input id="gv-hvc-pot" type="number" step="50" value="${Number(info.potencia_w || 1080)}" style="width:100%; box-sizing:border-box; background:#020617; color:#4ade80; border:1px solid #22c55e; border-radius:5px; padding:5px; text-align:center; font-weight:bold;" />
                        </div>
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:2px;">Tensão:</label>
                            <select id="gv-hvc-tensao" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px;">
                                <option value="220"${tensStr === '220' ? ' selected' : ''}>220V</option>
                                <option value="127"${tensStr === '127' ? ' selected' : ''}>127V</option>
                                <option value="380"${tensStr === '380' ? ' selected' : ''}>380V</option>
                            </select>
                        </div>
                        <div>
                            <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:2px;">Disj.(A):</label>
                            <input id="gv-hvc-disj" type="number" step="2" value="${Number(info.disjuntor_a || 16)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px; text-align:center;" />
                        </div>
                    </div>
                </div>

                <div style="display:grid; grid-template-columns:1fr 1fr 1.1fr; gap:6px; margin-bottom:8px;">
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:2px;">Posição X (m):</label>
                        <input id="gv-hvc-cx" type="number" step="0.05" value="${Number(info.cx).toFixed(3)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px; text-align:center;" />
                    </div>
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:2px;">Posição Y (m):</label>
                        <input id="gv-hvc-cy" type="number" step="0.05" value="${Number(info.cy).toFixed(3)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px; text-align:center;" />
                    </div>
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:2px;">Rotação (°):</label>
                        <div style="display:flex; gap:4px;">
                            <input id="gv-hvc-rot" type="number" step="90" value="${Number(info.rotacao_graus).toFixed(0)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px; text-align:center;" />
                            <button onclick="window.__gvRotInput('gv-hvc-rot', 90)" style="background:#334155; color:#fff; border:none; border-radius:5px; padding:0 8px; cursor:pointer; font-weight:bold;">+90°</button>
                        </div>
                    </div>
                </div>

                <div style="margin-bottom:10px;">
                    <label style="display:block; font-size:11.5px; font-weight:bold; color:#e2e8f0; margin-bottom:4px;">Altura de Instalação Z (m):</label>
                    <div style="display:flex; gap:6px; margin-bottom:6px;">
                        <button onclick="window.__gvStepInput('gv-hvc-z', -0.05, 0.05)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:6px 12px; cursor:pointer; font-weight:bold;">-0.05</button>
                        <input id="gv-hvc-z" type="number" step="0.05" value="${Number(info.z_inst).toFixed(2)}" style="flex:1; background:#020617; color:#fff; border:1px solid #22d3ee; border-radius:6px; padding:6px; font-size:14px; font-weight:bold; text-align:center;" />
                        <button onclick="window.__gvStepInput('gv-hvc-z', 0.05, 0.05)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:6px 12px; cursor:pointer; font-weight:bold;">+0.05</button>
                    </div>
                    <div style="display:flex; gap:6px;">
                        <button onclick="window.__gvSetVal('gv-hvc-z', 0.50)" style="flex:1; background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:4px; font-size:11px; cursor:pointer;">Cond. 0.50m</button>
                        <button onclick="window.__gvSetVal('gv-hvc-z', 2.20)" style="flex:1; background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:4px; font-size:11px; cursor:pointer;">Hi-Wall 2.20m</button>
                        <button onclick="window.__gvSetVal('gv-hvc-z', 2.35)" style="flex:1; background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:4px; font-size:11px; cursor:pointer;">Hi-Wall 2.35m</button>
                        <button onclick="window.__gvSetVal('gv-hvc-z', 2.65)" style="flex:1; background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:4px; font-size:11px; cursor:pointer;">Cassete 2.65m</button>
                    </div>
                </div>

                <div style="background:#1e293b; padding:8px 10px; border-radius:8px; margin-bottom:8px;">
                    <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Ambiente Associado:</label>
                    <select id="gv-hvc-amb-sel" onchange="window.__gvSyncSelToInput('gv-hvc-amb-sel','gv-hvc-amb-rename')" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:5px; margin-bottom:5px;">
                        ${optsAmb}
                    </select>
                    <input id="gv-hvc-amb-rename" type="text" value="${escHtml(info.ambiente)}" placeholder="Renomear ambiente (opcional)..." style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:5px 8px; font-size:12px;" />
                </div>

                <input id="gv-hvc-obs" type="text" value="${escHtml(info.obs || '')}" placeholder="Observações (ponto dreno, caixa passagem...)" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px 8px; font-size:12px; margin-bottom:8px;" />

                <div style="margin-bottom:12px; display:flex; flex-direction:column; gap:5px; font-size:12px; color:#cbd5e1;">
                    <label style="cursor:pointer;"><input id="gv-hvc-dreno" type="checkbox" ${info.dreno_embutido ? 'checked' : ''} /> Ponto de dreno embutido na parede</label>
                    <label style="cursor:pointer;"><input id="gv-hvc-ativo" type="checkbox" ${info.ativo ? 'checked' : ''} /> Equipamento ativo no 3D, BTU e circuitos NBR 5410</label>
                </div>

                <div style="display:flex; gap:8px;">
                    <button onclick="window.__gvSalvarHvc('${escHtml(info.id)}')" style="flex:2; background:#0891b2; color:#fff; border:none; border-radius:8px; padding:10px; font-size:14px; font-weight:bold; cursor:pointer;">💾 Salvar Ar-Condicionado e Atualizar 3D</button>
                    <button onclick="window.__gvFecharModal()" style="flex:0.8; background:#475569; color:#fff; border:none; border-radius:8px; padding:10px; cursor:pointer;">Cancelar</button>
                </div>
            `;
            modal.style.display = 'block';
        }

        // ---- Modal 9: Nó Hidráulico (HDN: Reservatório / Aquecedor / Colunas / Caixas) ----
        function abrirModalHdn(nid) {
            const info = parentWin.__gvMetaHdn && parentWin.__gvMetaHdn[nid];
            if (!info) return;
            const modal = garantirModal();
            const cat = parentWin.__gvCatHid || {};
            const optsAmb = '<option value="">(Externo / Cobertura)</option>' + montarOpts(parentWin.__gvListaAmbs || [], info.ambiente);
            const pais = (cat.todos_nos || ['']).filter(function(x) { return x !== info.id; });

            modal.innerHTML = `
                <div style="display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid #334155; padding-bottom:10px; margin-bottom:10px;">
                    <span style="font-size:16px; font-weight:bold; color:#38bdf8;">💧 Editar ${escHtml(info.id)} — Nó Hidrossanitário</span>
                    <button onclick="window.__gvFecharModal()" style="background:transparent; border:none; color:#94a3b8; font-size:20px; cursor:pointer;">✖</button>
                </div>

                <div style="display:grid; grid-template-columns:1fr 1.3fr; gap:8px; margin-bottom:10px;">
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Tipo:</label>
                        <select id="gv-hdn-tipo" style="width:100%; background:#1e293b; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:6px;">
                            ${montarOpts(cat.tipos_no, info.tipo)}
                        </select>
                    </div>
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Descrição:</label>
                        <input id="gv-hdn-nome" type="text" value="${escHtml(info.nome)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px 8px;" />
                    </div>
                </div>

                <div style="background:#1e293b; padding:9px 11px; border-radius:8px; margin-bottom:10px; border:1px solid #334155;">
                    <div style="font-size:11px; color:#38bdf8; font-weight:bold; margin-bottom:6px;">🔗 Topologia Montante → Jusante (Tê aceita 2 Jusantes) & Conexão:</div>
                    <div style="display:grid; grid-template-columns:1fr 1fr 1fr; gap:6px; margin-bottom:8px;">
                        <div>
                            <label style="display:block; font-size:10.5px; color:#cbd5e1; margin-bottom:2px;">Montante (Entrada):</label>
                            <select id="gv-hdn-pai" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px;">
                                ${montarOpts(pais, info.pai_id)}
                            </select>
                        </div>
                        <div>
                            <label style="display:block; font-size:10.5px; color:#93c5fd; margin-bottom:2px;">Jusante 1 (Direta):</label>
                            <select id="gv-hdn-j1" style="width:100%; background:#0f172a; color:#fff; border:1px solid #38bdf8; border-radius:5px; padding:5px;">
                                ${montarOpts(pais, info.jusante_id || '')}
                            </select>
                        </div>
                        <div>
                            <label style="display:block; font-size:10.5px; color:#fde047; margin-bottom:2px;">Jusante 2 (Tê Lat.):</label>
                            <select id="gv-hdn-j2" style="width:100%; background:#0f172a; color:#fff; border:1px solid #facc15; border-radius:5px; padding:5px;">
                                ${montarOpts(pais, info.jusante_2_id || '')}
                            </select>
                        </div>
                    </div>
                    <div style="display:grid; grid-template-columns:1.5fr 0.75fr 0.85fr; gap:6px;">
                        <div>
                            <label style="display:block; font-size:10.5px; color:#cbd5e1; margin-bottom:2px;">Tipo de Conexão:</label>
                            <select id="gv-hdn-con" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px;">
                                ${montarOpts(cat.conexoes || ['Joelho 90°'], info.tipo_conexao || 'Joelho 90°')}
                            </select>
                        </div>
                        <div>
                            <label style="display:block; font-size:10.5px; color:#cbd5e1; margin-bottom:2px;">DN(mm) 0=Auto:</label>
                            <select id="gv-hdn-dn" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px;">
                                ${montarOpts(cat.dns_mm || ['0','20','22','25','28','32','40','50','75','100'], String(info.dn_manual_mm || 0))}
                            </select>
                        </div>
                        <div>
                            <label style="display:block; font-size:10.5px; color:#4ade80; margin-bottom:2px;">Vol. Res. (L):</label>
                            <input id="gv-hdn-vol" type="number" min="0" max="50000" step="500" value="${Number(info.volume_l || 0)}" style="width:100%; box-sizing:border-box; background:#020617; color:#4ade80; border:1px solid #475569; border-radius:5px; padding:5px; text-align:center; font-weight:bold;" />
                        </div>
                    </div>
                </div>

                <div style="display:grid; grid-template-columns:1fr 1fr 1.2fr; gap:6px; margin-bottom:8px;">
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:2px;">Posição X (m):</label>
                        <input id="gv-hdn-cx" type="number" step="0.05" value="${Number(info.cx).toFixed(3)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px; text-align:center;" />
                    </div>
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:2px;">Posição Y (m):</label>
                        <input id="gv-hdn-cy" type="number" step="0.05" value="${Number(info.cy).toFixed(3)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px; text-align:center;" />
                    </div>
                    <div>
                        <label style="display:block; font-size:11px; color:#fde047; margin-bottom:2px;">Rotação Z (°):</label>
                        <div style="display:flex; gap:4px;">
                            <input id="gv-hdn-rot" type="number" step="15" value="${Number(info.rotacao_graus || 0).toFixed(0)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fde047; border:1px solid #38bdf8; border-radius:5px; padding:5px; text-align:center; font-weight:bold;" />
                            <button onclick="window.__gvRotInput('gv-hdn-rot', 90)" style="background:#334155; color:#fff; border:none; border-radius:5px; padding:0 8px; cursor:pointer; font-weight:bold;">+90°</button>
                        </div>
                    </div>
                </div>

                <div style="margin-bottom:10px;">
                    <label style="display:block; font-size:11.5px; font-weight:bold; color:#e2e8f0; margin-bottom:4px;">Cota de Instalação Z (m):</label>
                    <div style="display:flex; gap:6px;">
                        <button onclick="window.__gvStepInput('gv-hdn-z', -0.10, -3.0)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:6px 12px; cursor:pointer; font-weight:bold;">-0.10</button>
                        <input id="gv-hdn-z" type="number" step="0.05" value="${Number(info.z_inst).toFixed(2)}" style="flex:1; background:#020617; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:6px; font-size:14px; font-weight:bold; text-align:center;" />
                        <button onclick="window.__gvStepInput('gv-hdn-z', 0.10, -3.0)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:6px 12px; cursor:pointer; font-weight:bold;">+0.10</button>
                    </div>
                </div>

                <div style="background:#1e293b; padding:8px 10px; border-radius:8px; margin-bottom:8px;">
                    <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Ambiente Associado:</label>
                    <select id="gv-hdn-amb-sel" onchange="window.__gvSyncSelToInput('gv-hdn-amb-sel','gv-hdn-amb-rename')" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:5px; margin-bottom:5px;">
                        ${optsAmb}
                    </select>
                    <input id="gv-hdn-amb-rename" type="text" value="${escHtml(info.ambiente)}" placeholder="Renomear ambiente (opcional)..." style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:5px 8px; font-size:12px;" />
                </div>

                <input id="gv-hdn-obs" type="text" value="${escHtml(info.obs || '')}" placeholder="Observações técnicas..." style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px 8px; font-size:12px; margin-bottom:10px;" />

                <div style="margin-bottom:12px; font-size:12px; color:#cbd5e1;">
                    <label style="cursor:pointer;"><input id="gv-hdn-ativo" type="checkbox" ${info.ativo ? 'checked' : ''} /> Nó ativo no 3D, planta hidráulica e cálculos NBR</label>
                </div>

                <div style="background:#172554; padding:8px 10px; border-radius:8px; margin-bottom:10px; border:1px dashed #38bdf8;">
                    <div style="font-size:11px; color:#93c5fd; font-weight:bold; margin-bottom:5px;">🔄 Ou converter este Nó em Peça / Ralo / Ramal (HDP):</div>
                    <div style="display:flex; gap:6px;">
                        <select id="gv-hdn-conv-peca" style="flex:1; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px; font-size:11.5px;">
                            ${montarOpts(cat.pecas || ['Ralo Seco / Ralo Linear (Box)'], 'Ralo Seco / Ralo Linear (Box)')}
                        </select>
                        <button onclick="window.__gvConverterHdnParaHdp('${escHtml(info.id)}')" style="background:#0f766e; color:#fff; border:none; border-radius:6px; padding:6px 10px; font-size:11.5px; font-weight:bold; cursor:pointer; white-space:nowrap;">🔄 Converter</button>
                    </div>
                </div>

                <div style="display:flex; gap:8px;">
                    <button onclick="window.__gvSalvarHdn('${escHtml(info.id)}')" style="flex:2; background:#0284c7; color:#fff; border:none; border-radius:8px; padding:10px; font-size:14px; font-weight:bold; cursor:pointer;">💾 Salvar Nó e Atualizar 3D</button>
                    <button onclick="window.__gvFecharModal()" style="flex:0.8; background:#475569; color:#fff; border:none; border-radius:8px; padding:10px; cursor:pointer;">Cancelar</button>
                </div>
            `;
            modal.style.display = 'block';
        }

        // ---- Modal 10: Ponto / Peça Sanitária (HDP: AF / AQ / ESG / AP) ----
        function abrirModalHdp(pid) {
            const info = parentWin.__gvMetaHdp && parentWin.__gvMetaHdp[pid];
            if (!info) return;
            const modal = garantirModal();
            const cat = parentWin.__gvCatHid || {};
            const optsAmb = '<option value="">(Sem ambiente)</option>' + montarOpts(parentWin.__gvListaAmbs || [], info.ambiente);
            const todosSemEu = (cat.todos_nos || ['']).filter(function(x) { return x !== info.id; });

            modal.innerHTML = `
                <div style="display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid #334155; padding-bottom:10px; margin-bottom:10px;">
                    <span style="font-size:16px; font-weight:bold; color:#0ea5e9;">🚿 Editar ${escHtml(info.id)} — Ponto Hidrossanitário</span>
                    <button onclick="window.__gvFecharModal()" style="background:transparent; border:none; color:#94a3b8; font-size:20px; cursor:pointer;">✖</button>
                </div>

                <div style="margin-bottom:10px;">
                    <label style="display:block; font-size:11.5px; color:#cbd5e1; margin-bottom:3px;">Peça Sanitária / Ponto:</label>
                    <select id="gv-hdp-peca" style="width:100%; background:#1e293b; color:#fff; border:1px solid #0ea5e9; border-radius:6px; padding:6px;">
                        ${montarOpts(cat.pecas, info.peca)}
                    </select>
                </div>

                <div style="background:#1e293b; padding:9px 11px; border-radius:8px; margin-bottom:10px; border:1px solid #334155;">
                    <div style="font-size:11px; color:#38bdf8; font-weight:bold; margin-bottom:6px;">💧 Redes Conectadas (AF / AQ / ESG / AP):</div>
                    <div style="display:flex; gap:14px; font-size:12px; color:#f8fafc; margin-bottom:8px;">
                        <label style="cursor:pointer;"><input id="gv-hdp-af" type="checkbox" ${info.usa_af ? 'checked' : ''} /> 🔵 AF</label>
                        <label style="cursor:pointer;"><input id="gv-hdp-aq" type="checkbox" ${info.usa_aq ? 'checked' : ''} /> 🔴 AQ</label>
                        <label style="cursor:pointer;"><input id="gv-hdp-esg" type="checkbox" ${info.usa_esg ? 'checked' : ''} /> 🟤 ESG</label>
                        <label style="cursor:pointer;"><input id="gv-hdp-ap" type="checkbox" ${info.usa_ap ? 'checked' : ''} /> 🟢 AP</label>
                    </div>
                    <div style="display:grid; grid-template-columns:1fr 1fr; gap:6px;">
                        <div>
                            <label style="display:block; font-size:10.5px; color:#93c5fd;">Coluna AF:</label>
                            <select id="gv-hdp-caf" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:5px; padding:4px;">${montarOpts(todosSemEu, info.coluna_af)}</select>
                        </div>
                        <div>
                            <label style="display:block; font-size:10.5px; color:#fca5a5;">Aquecedor/Col. AQ:</label>
                            <select id="gv-hdp-caq" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:5px; padding:4px;">${montarOpts(todosSemEu, info.coluna_aq)}</select>
                        </div>
                        <div>
                            <label style="display:block; font-size:10.5px; color:#fcd34d;">Destino Esgoto:</label>
                            <select id="gv-hdp-desg" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:5px; padding:4px;">${montarOpts(todosSemEu, info.destino_esg)}</select>
                        </div>
                        <div>
                            <label style="display:block; font-size:10.5px; color:#5eead4;">Destino Pluvial:</label>
                            <select id="gv-hdp-dap" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:5px; padding:4px;">${montarOpts(todosSemEu, info.destino_ap)}</select>
                        </div>
                    </div>
                    <div style="display:grid; grid-template-columns:1.35fr 1.35fr; gap:6px; margin-top:7px;">
                        <div>
                            <label style="display:block; font-size:10.5px; color:#93c5fd;">Conexão AF / AQ:</label>
                            <select id="gv-hdp-con-af" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:5px; padding:4px;">${montarOpts(cat.conexoes || ['Joelho 90° c/ Bucha Latão'], info.tipo_conexao_af || 'Joelho 90° c/ Bucha Latão')}</select>
                        </div>
                        <div>
                            <label style="display:block; font-size:10.5px; color:#fcd34d;">Conexão Esgoto:</label>
                            <select id="gv-hdp-con-esg" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:5px; padding:4px;">${montarOpts(cat.conexoes || ['Joelho 45°'], info.tipo_conexao_esg || 'Joelho 45°')}</select>
                        </div>
                    </div>
                    <div style="display:grid; grid-template-columns:1fr 1fr 1fr; gap:6px; margin-top:6px;">
                        <div>
                            <label style="display:block; font-size:10px; color:#93c5fd;">DN AF (0=Auto):</label>
                            <select id="gv-hdp-dn-af" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:5px; padding:4px;">${montarOpts(cat.dns_mm || ['0','20','25','32','40','50'], String(info.dn_af_manual_mm || 0))}</select>
                        </div>
                        <div>
                            <label style="display:block; font-size:10px; color:#fca5a5;">DN AQ (0=Auto):</label>
                            <select id="gv-hdp-dn-aq" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:5px; padding:4px;">${montarOpts(cat.dns_mm || ['0','20','22','25','28','32'], String(info.dn_aq_manual_mm || 0))}</select>
                        </div>
                        <div>
                            <label style="display:block; font-size:10px; color:#fcd34d;">DN ESG (0=Auto):</label>
                            <select id="gv-hdp-dn-esg" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:5px; padding:4px;">${montarOpts(cat.dns_mm || ['0','40','50','75','100','150'], String(info.dn_esg_manual_mm || 0))}</select>
                        </div>
                    </div>
                </div>

                <div style="display:grid; grid-template-columns:1fr 1fr 1.2fr; gap:6px; margin-bottom:8px;">
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:2px;">Posição X (m):</label>
                        <input id="gv-hdp-cx" type="number" step="0.05" value="${Number(info.cx).toFixed(3)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px; text-align:center;" />
                    </div>
                    <div>
                        <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:2px;">Posição Y (m):</label>
                        <input id="gv-hdp-cy" type="number" step="0.05" value="${Number(info.cy).toFixed(3)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:5px; padding:5px; text-align:center;" />
                    </div>
                    <div>
                        <label style="display:block; font-size:11px; color:#fde047; margin-bottom:2px;">Rotação Z (°):</label>
                        <div style="display:flex; gap:4px;">
                            <input id="gv-hdp-rot" type="number" step="15" value="${Number(info.rotacao_graus || 0).toFixed(0)}" style="width:100%; box-sizing:border-box; background:#020617; color:#fde047; border:1px solid #38bdf8; border-radius:5px; padding:5px; text-align:center; font-weight:bold;" />
                            <button onclick="window.__gvRotInput('gv-hdp-rot', 90)" style="background:#334155; color:#fff; border:none; border-radius:5px; padding:0 8px; cursor:pointer; font-weight:bold;">+90°</button>
                        </div>
                    </div>
                </div>

                <div style="margin-bottom:10px;">
                    <label style="display:block; font-size:11.5px; font-weight:bold; color:#e2e8f0; margin-bottom:4px;">Altura do Ponto do Piso (m):</label>
                    <div style="display:flex; gap:6px; margin-bottom:5px;">
                        <button onclick="window.__gvStepInput('gv-hdp-alt', -0.05, 0.0)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:6px 12px; cursor:pointer; font-weight:bold;">-0.05</button>
                        <input id="gv-hdp-alt" type="number" step="0.05" value="${Number(info.altura_m).toFixed(2)}" style="flex:1; background:#020617; color:#fff; border:1px solid #0ea5e9; border-radius:6px; padding:6px; font-size:14px; font-weight:bold; text-align:center;" />
                        <button onclick="window.__gvStepInput('gv-hdp-alt', 0.05, 0.0)" style="background:#334155; color:#fff; border:none; border-radius:6px; padding:6px 12px; cursor:pointer; font-weight:bold;">+0.05</button>
                    </div>
                    <div style="display:flex; gap:5px;">
                        <button onclick="window.__gvSetVal('gv-hdp-alt', 0.20)" style="flex:1; background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:3px; font-size:11px; cursor:pointer;">Vaso 0.20m</button>
                        <button onclick="window.__gvSetVal('gv-hdp-alt', 0.60)" style="flex:1; background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:3px; font-size:11px; cursor:pointer;">Pia/Lav 0.60m</button>
                        <button onclick="window.__gvSetVal('gv-hdp-alt', 1.10)" style="flex:1; background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:3px; font-size:11px; cursor:pointer;">Reg. 1.10m</button>
                        <button onclick="window.__gvSetVal('gv-hdp-alt', 2.10)" style="flex:1; background:#1e293b; color:#cbd5e1; border:1px solid #475569; border-radius:5px; padding:3px; font-size:11px; cursor:pointer;">Chuv. 2.10m</button>
                    </div>
                </div>

                <div style="background:#1e293b; padding:8px 10px; border-radius:8px; margin-bottom:8px;">
                    <label style="display:block; font-size:11px; color:#cbd5e1; margin-bottom:3px;">Ambiente Associado:</label>
                    <select id="gv-hdp-amb-sel" onchange="window.__gvSyncSelToInput('gv-hdp-amb-sel','gv-hdp-amb-rename')" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:6px; padding:5px; margin-bottom:5px;">
                        ${optsAmb}
                    </select>
                    <input id="gv-hdp-amb-rename" type="text" value="${escHtml(info.ambiente)}" placeholder="Renomear ambiente (opcional)..." style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #38bdf8; border-radius:6px; padding:5px 8px; font-size:12px;" />
                </div>

                <input id="gv-hdp-obs" type="text" value="${escHtml(info.obs || '')}" placeholder="Observações (monocomando, misturador, caixa sifonada...)" style="width:100%; box-sizing:border-box; background:#020617; color:#fff; border:1px solid #475569; border-radius:6px; padding:6px 8px; font-size:12px; margin-bottom:10px;" />

                <div style="margin-bottom:12px; font-size:12px; color:#cbd5e1;">
                    <label style="cursor:pointer;"><input id="gv-hdp-ativo" type="checkbox" ${info.ativo ? 'checked' : ''} /> Ponto hidráulico ativo no 3D, redes e orçamento</label>
                </div>

                <div style="background:#451a03; padding:9px 11px; border-radius:8px; margin-bottom:10px; border:1px solid #f59e0b;">
                    <div style="font-size:11px; color:#fde047; font-weight:bold; margin-bottom:6px;">🔄 Transformar este Ponto em Conexão (Tê Esgoto / Curva / Caixa / Subida / Queda):</div>
                    <div style="display:grid; grid-template-columns:1.1fr 1.2fr 0.65fr; gap:5px; margin-bottom:6px;">
                        <select id="gv-hdp-conv-tipo" style="width:100%; background:#0f172a; color:#fff; border:1px solid #f59e0b; border-radius:5px; padding:4px; font-size:11px;">
                            ${montarOpts(cat.tipos_no || ['CONEXAO_ESG', 'CONEXAO_AF', 'CAIXA_GORDURA', 'CAIXA_INSPECAO'], 'CONEXAO_ESG')}
                        </select>
                        <select id="gv-hdp-conv-con" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:5px; padding:4px; font-size:11px;">
                            ${montarOpts(cat.conexoes || ['Tê 90° (Saída Lateral — 2 Jusantes)', 'Junção Y 45°', 'Curva 90°'], 'Tê 90° (Saída Lateral — 2 Jusantes)')}
                        </select>
                        <select id="gv-hdp-conv-dn" style="width:100%; background:#0f172a; color:#fff; border:1px solid #475569; border-radius:5px; padding:4px; font-size:11px;">
                            ${montarOpts(cat.dns_mm || ['0','40','50','75','100'], '0')}
                        </select>
                    </div>
                    <button onclick="window.__gvConverterHdpParaHdn('${escHtml(info.id)}')" style="width:100%; background:#d97706; color:#fff; border:none; border-radius:6px; padding:6px; font-size:12px; font-weight:bold; cursor:pointer;">🔄 Converter ${escHtml(info.id)} em Nó / Conexão Agora</button>
                </div>

                <div style="display:flex; gap:8px;">
                    <button onclick="window.__gvSalvarHdp('${escHtml(info.id)}')" style="flex:2; background:#0284c7; color:#fff; border:none; border-radius:8px; padding:10px; font-size:14px; font-weight:bold; cursor:pointer;">💾 Salvar Ponto e Atualizar 3D</button>
                    <button onclick="window.__gvFecharModal()" style="flex:0.8; background:#475569; color:#fff; border:none; border-radius:8px; padding:10px; cursor:pointer;">Cancelar</button>
                </div>
            `;
            modal.style.display = 'block';
        }

        // ---- Modo Ligar Hidráulica em Sequência (P1 -> P2 -> P3...) direto no 3D ----
        if (typeof parentWin.__gvChainAtivo !== 'boolean') parentWin.__gvChainAtivo = false;
        if (!parentWin.__gvChainRede) parentWin.__gvChainRede = 'ESG';
        if (!parentWin.__gvChainDn) parentWin.__gvChainDn = '0';
        if (!parentWin.__gvChainAnchor) parentWin.__gvChainAnchor = null;
        if (!Array.isArray(parentWin.__gvChainPares)) parentWin.__gvChainPares = [];
        if (typeof parentWin.__gvChainTempTraces !== 'number') parentWin.__gvChainTempTraces = 0;

        function obterCoordHidro3D(idH) {
            const mN = parentWin.__gvMetaHdn && parentWin.__gvMetaHdn[idH];
            if (mN) return { x: Number(mN.cx), y: Number(mN.cy), z: Number(mN.z_inst) };
            const mP = parentWin.__gvMetaHdp && parentWin.__gvMetaHdp[idH];
            if (mP) return { x: Number(mP.cx), y: Number(mP.cy), z: Number(mP.altura_m || 0) };
            return null;
        }

        function garantirHudChain() {
            let hud = parentDoc.getElementById('gv-hud-chain-hidro');
            if (!hud) {
                hud = parentDoc.createElement('div');
                hud.id = 'gv-hud-chain-hidro';
                hud.style.cssText = 'display:none; position:fixed; bottom:18px; left:50%; transform:translateX(-50%); background:rgba(15,23,42,0.97); color:#f8fafc; border:2px solid #f59e0b; border-radius:10px; padding:9px 14px; z-index:999990; box-shadow:0 12px 32px rgba(0,0,0,0.72); font-family:sans-serif; font-size:12.5px; align-items:center; gap:8px; flex-wrap:wrap; max-width:96vw;';
                parentDoc.body.appendChild(hud);
            }
            return hud;
        }

        function limparTracesTempChain() {
            const p3 = obterPlot3D();
            if (p3 && parentWin.Plotly && parentWin.__gvChainTempTraces > 0) {
                const tot = p3.data ? p3.data.length : 0;
                const idxs = [];
                for (let k = 0; k < parentWin.__gvChainTempTraces; k++) {
                    if (tot - 1 - k >= 0) idxs.push(tot - 1 - k);
                }
                if (idxs.length > 0) {
                    try { parentWin.Plotly.deleteTraces(p3, idxs); } catch (_) {}
                }
            }
            parentWin.__gvChainTempTraces = 0;
        }

        parentWin.__gvAtualizarHudChain = function() {
            const hud = garantirHudChain();
            const btnBar = document.getElementById('gv-btn-chain-mode');
            if (!parentWin.__gvChainAtivo) {
                hud.style.display = 'none';
                if (btnBar) { btnBar.textContent = '🔗 Ligar Hidráulica em Sequência (P1 ➔ P2 ➔ P3)'; btnBar.style.background = '#0284c7'; }
                return;
            }
            if (btnBar) { btnBar.textContent = '🟢 Modo Sequência ATIVO (Clique p/ Sair)'; btnBar.style.background = '#d97706'; }
            const r = parentWin.__gvChainRede || 'ESG';
            const dn = parentWin.__gvChainDn || '0';
            const anc = parentWin.__gvChainAnchor || 'Clique no 1º ponto (Montante)';
            const nPares = parentWin.__gvChainPares.length;
            hud.style.display = 'flex';
            hud.innerHTML = `
                <span style="font-weight:bold; color:#fde047;">🔗 Ligar em Sequência:</span>
                <select onchange="window.__gvSetChainRede(this.value)" style="background:#1e293b; color:#fff; border:1px solid #f59e0b; border-radius:5px; padding:4px 6px; font-weight:bold;">
                    <option value="ESG"${r==='ESG'?' selected':''}>🟤 Esgoto (ESG)</option>
                    <option value="AF"${r==='AF'?' selected':''}>🔵 Água Fria (AF)</option>
                    <option value="AQ"${r==='AQ'?' selected':''}>🔴 Água Quente (AQ)</option>
                    <option value="AP"${r==='AP'?' selected':''}>🟢 Pluvial (AP)</option>
                </select>
                <select onchange="window.__gvSetChainDn(this.value)" style="background:#1e293b; color:#fff; border:1px solid #475569; border-radius:5px; padding:4px 6px;">
                    <option value="0"${dn==='0'?' selected':''}>DN Auto ABNT</option>
                    <option value="20"${dn==='20'?' selected':''}>DN 20mm</option>
                    <option value="22"${dn==='22'?' selected':''}>DN 22mm</option>
                    <option value="25"${dn==='25'?' selected':''}>DN 25mm</option>
                    <option value="32"${dn==='32'?' selected':''}>DN 32mm</option>
                    <option value="40"${dn==='40'?' selected':''}>DN 40mm</option>
                    <option value="50"${dn==='50'?' selected':''}>DN 50mm</option>
                    <option value="75"${dn==='75'?' selected':''}>DN 75mm</option>
                    <option value="100"${dn==='100'?' selected':''}>DN 100mm</option>
                    <option value="150"${dn==='150'?' selected':''}>DN 150mm</option>
                </select>
                <span>📍 <b>Atual:</b> <code style="color:#38bdf8;">${escHtml(anc)}</code></span>
                <button onclick="window.__gvChainUndo()" title="Desfaz último clique (Backspace)" style="background:#b45309; color:#fff; border:none; border-radius:5px; padding:5px 9px; cursor:pointer; font-weight:bold;">↩️ Voltar</button>
                <button onclick="window.__gvChainNovoRamal()" title="Solta ponta p/ começar outro ramal (ESC)" style="background:#475569; color:#fff; border:none; border-radius:5px; padding:5px 9px; cursor:pointer;">✂️ Novo Ramal</button>
                <button onclick="window.__gvChainSalvar()" style="background:${nPares>0?'#16a34a':'#334155'}; color:#fff; border:1px solid #22c55e; border-radius:5px; padding:5px 11px; cursor:pointer; font-weight:bold;">💾 Gravar ${nPares} Trecho(s)</button>
                <button onclick="window.__gvToggleChainHidro()" style="background:#991b1b; color:#fff; border:none; border-radius:5px; padding:5px 8px; cursor:pointer;">✖</button>
            `;
        };

        parentWin.__gvSetChainRede = function(val) { parentWin.__gvChainRede = val; parentWin.__gvAtualizarHudChain(); };
        parentWin.__gvSetChainDn = function(val) { parentWin.__gvChainDn = val; parentWin.__gvAtualizarHudChain(); };
        parentWin.__gvChainNovoRamal = function() { parentWin.__gvChainAnchor = null; parentWin.__gvAtualizarHudChain(); };

        parentWin.__gvChainUndo = function() {
            if (parentWin.__gvChainPares.length > 0) {
                const ult = parentWin.__gvChainPares.pop();
                parentWin.__gvChainAnchor = ult[0];
                const p3 = obterPlot3D();
                if (p3 && parentWin.Plotly && parentWin.__gvChainTempTraces > 0) {
                    try { parentWin.Plotly.deleteTraces(p3, -1); parentWin.__gvChainTempTraces--; } catch (_) {}
                }
            } else {
                parentWin.__gvChainAnchor = null;
            }
            parentWin.__gvAtualizarHudChain();
        };

        parentWin.__gvToggleChainHidro = function() {
            parentWin.__gvChainAtivo = !parentWin.__gvChainAtivo;
            if (!parentWin.__gvChainAtivo) {
                limparTracesTempChain();
                parentWin.__gvChainPares = [];
                parentWin.__gvChainAnchor = null;
            }
            parentWin.__gvAtualizarHudChain();
        };

        parentWin.__gvChainSalvar = function() {
            if (!parentWin.__gvChainPares.length) return;
            const paresCopia = parentWin.__gvChainPares.slice();
            const redeEnv = parentWin.__gvChainRede || 'ESG';
            const dnEnv = parseInt(parentWin.__gvChainDn || '0', 10) || 0;
            limparTracesTempChain();
            parentWin.__gvChainPares = [];
            parentWin.__gvChainAnchor = null;
            parentWin.__gvAtualizarHudChain();
            enviarParaStreamlit({
                action: 'CHAIN_HIDRO',
                rede: redeEnv,
                dn_mm: dnEnv,
                pares: paresCopia
            });
        };

        function processarCliqueChainHidro(idAlvo) {
            if (!idAlvo) return;
            const anc = parentWin.__gvChainAnchor;
            if (!anc) {
                parentWin.__gvChainAnchor = idAlvo;
                parentWin.__gvAtualizarHudChain();
                setStatus('🔗 Montante definido: ' + idAlvo + ' — agora clique no próximo ponto/conexão/caixa (Jusante)!', '#fde047');
                return;
            }
            if (anc === idAlvo) {
                parentWin.__gvChainUndo();
                return;
            }
            const c1 = obterCoordHidro3D(anc);
            const c2 = obterCoordHidro3D(idAlvo);
            const p3 = obterPlot3D();
            if (c1 && c2 && p3 && parentWin.Plotly) {
                const r = parentWin.__gvChainRede || 'ESG';
                const corL = r === 'ESG' ? '#d97706' : (r === 'AQ' ? '#ef4444' : (r === 'AP' ? '#14b8a6' : '#3b82f6'));
                try {
                    parentWin.Plotly.addTraces(p3, [{
                        type: 'scatter3d',
                        mode: 'lines+markers',
                        x: [c1.x, c2.x], y: [c1.y, c2.y], z: [c1.z, c2.z],
                        line: { color: corL, width: 7 },
                        marker: { size: 4, color: '#22c55e' },
                        name: '🔗 ' + anc + ' ➔ ' + idAlvo,
                        showlegend: false
                    }]);
                    parentWin.__gvChainTempTraces++;
                } catch (_) {}
            }
            parentWin.__gvChainPares.push([anc, idAlvo]);
            parentWin.__gvChainAnchor = idAlvo;
            parentWin.__gvAtualizarHudChain();
            setStatus('🔗 Conectado: ' + anc + ' ➔ ' + idAlvo + ' — continue clicando ou clique em 💾 Gravar!', '#4ade80');
        }

        parentWin.__gvAtualizarHudChain();

        // ---- Roteamento centralizado de cliques ----
        parentWin.__gvAbrirPorCodigo = function(cod) {
            if (!cod) return;
            try {
                const s = String(cod);
                if (parentWin.__gvChainAtivo && (s.startsWith('HDN:') || s.startsWith('HDP:'))) {
                    processarCliqueChainHidro(s.slice(4));
                    return;
                }
                if (s.startsWith('QDR:')) abrirModalQdr(s.slice(4));
                else if (s.startsWith('HDN:')) abrirModalHdn(s.slice(4));
                else if (s.startsWith('HDP:')) abrirModalHdp(s.slice(4));
                else if (s.startsWith('MRM:')) abrirModalMrm(s.slice(4));
                else if (s.startsWith('ILU:')) abrirModalIlu(s.slice(4));
                else if (s.startsWith('HVC:')) abrirModalHvc(s.slice(4));
                else if (s.startsWith('ESQ:')) abrirModalEsq(s.slice(4));
                else if (s.startsWith('AMB:')) abrirModalAmb(s.slice(4));
                else if (s.startsWith('ELE:')) abrirModalEle(s.slice(4));
                else if (s.startsWith('MOV:')) abrirModalMov(s.slice(4));
            } catch (err) {
                console.error('[GV3D AbrirModal Error]', err);
                if (typeof parentWin.__gvSetStatus === 'function') {
                    parentWin.__gvSetStatus('🔴 Erro ao abrir edição: ' + (err && err.message ? err.message : String(err)), '#f87171');
                }
            }
        };

        function extrairCodDePontos(points) {
            if (!Array.isArray(points)) return null;
            let melhorCod = null;
            let melhorPrio = 999;
            for (const pt of points) {
                if (!pt) continue;
                let raw = pt.customdata;
                if ((raw === undefined || raw === null) && typeof pt.pointNumber === 'number') {
                    if (pt.data && Array.isArray(pt.data.customdata)) {
                        raw = pt.data.customdata[pt.pointNumber];
                    } else if (pt.fullData && Array.isArray(pt.fullData.customdata)) {
                        raw = pt.fullData.customdata[pt.pointNumber];
                    }
                }
                if (raw === undefined || raw === null) continue;
                const cd = Array.isArray(raw) ? String(raw[0]) : String(raw);
                for (let idxP = 0; idxP < PREFIXOS_EDITAVEIS.length; idxP++) {
                    if (cd.startsWith(PREFIXOS_EDITAVEIS[idxP])) {
                        if (idxP < melhorPrio) {
                            melhorPrio = idxP;
                            melhorCod = cd;
                        }
                        break;
                    }
                }
            }
            return melhorCod;
        }
        parentWin.__gvExtrairCod3D = extrairCodDePontos;

        if (!parentWin.__gvEscListener) {
            parentWin.__gvEscListener = true;
            parentWin.addEventListener('keydown', function(e) {
                const tag = (e.target && e.target.tagName) ? e.target.tagName.toUpperCase() : '';
                if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
                if (e.key === 'Escape') {
                    const m = parentDoc.getElementById('gv-modal-edit-3d');
                    if (m) m.style.display = 'none';
                    if (parentWin.__gvChainAtivo && typeof parentWin.__gvChainNovoRamal === 'function') {
                        parentWin.__gvChainNovoRamal();
                    }
                } else if (e.key === 'Backspace' && parentWin.__gvChainAtivo && typeof parentWin.__gvChainUndo === 'function') {
                    e.preventDefault();
                    parentWin.__gvChainUndo();
                }
            });
        }

        // ---- Vínculo ao Plotly 3D + trava de câmera ----
        let tentativas = 0;
        function vincularEventos3D() {
            const plot3d = obterPlot3D();
            if (!plot3d) {
                tentativas += 1;
                if (tentativas < 60) {
                    setTimeout(vincularEventos3D, 250);
                } else {
                    setStatus('⚠️ Gráfico 3D ainda não detectado nesta aba.', '#fbbf24');
                }
                return;
            }

            if (parentWin.__gvLastCam3D) {
                const camSalva = parentWin.__gvLastCam3D;
                [0, 80, 220, 450].forEach(function(ms) {
                    setTimeout(function() { aplicarCamera3D(plot3d, camSalva); }, ms);
                });
            }

            setStatus('🟢 Edição 3D ativa — clique em qualquer Quadro, Nó/Ponto Hidráulico (HDN/HDP), Porta, Janela, Elétrica, Móvel, Marmoraria, Iluminação, AC ou Ambiente.', '#4ade80');

            if (plot3d.__gvClickBoundV9) return;
            plot3d.__gvClickBoundV9 = true;

            let ultimoHoverCod = null;
            let clearTimer = null;
            let downPos = null;
            let ultimoCliqueTs = 0;
            let precisaRestaurarCam = false;

            function salvarCamAtual() {
                const c = lerCamera3D(plot3d);
                if (c) parentWin.__gvLastCam3D = c;
            }

            function agendarRestauracaoCam() {
                const alvoCam = parentWin.__gvLastCam3D;
                if (!alvoCam) return;
                [0, 40, 120, 260].forEach(function(ms) {
                    setTimeout(function() { aplicarCamera3D(plot3d, alvoCam); }, ms);
                });
            }

            plot3d.on('plotly_relayout', function(ev) {
                if (ev && (ev['scene.camera'] || ev['scene.camera.eye'])) salvarCamAtual();
            });
            plot3d.on('plotly_legendclick', function() { salvarCamAtual(); precisaRestaurarCam = true; });
            plot3d.on('plotly_legenddoubleclick', function() { salvarCamAtual(); precisaRestaurarCam = true; });
            plot3d.on('plotly_restyle', function() {
                if (precisaRestaurarCam || parentWin.__gvLastCam3D) {
                    precisaRestaurarCam = true;
                    agendarRestauracaoCam();
                }
            });
            plot3d.on('plotly_afterplot', function() {
                if (precisaRestaurarCam && parentWin.__gvLastCam3D) {
                    precisaRestaurarCam = false;
                    agendarRestauracaoCam();
                }
            });

            plot3d.on('plotly_hover', function(data) {
                if (data && data.points && data.points.length > 0) {
                    const extrair = parentWin.__gvExtrairCod3D || extrairCodDePontos;
                    const cod = extrair(data.points);
                    if (clearTimer) { clearTimeout(clearTimer); clearTimer = null; }
                    if (cod) {
                        ultimoHoverCod = cod;
                        if (typeof parentWin.__gvSetStatus === 'function') {
                            parentWin.__gvSetStatus('🟢 Em foco: ' + cod + ' — clique agora para abrir a edição.', '#38bdf8');
                        }
                    } else {
                        // Limpa o foco anterior imediatamente ao passar por cima de itens somente informativos!
                        ultimoHoverCod = null;
                        if (typeof parentWin.__gvSetStatus === 'function') {
                            parentWin.__gvSetStatus('🟢 Edição 3D ativa — passe o mouse sobre um Quadro, Porta, Janela, Caixa Elétrica, Móvel ou Ambiente.', '#4ade80');
                        }
                    }
                }
            });
            plot3d.on('plotly_unhover', function() {
                if (clearTimer) clearTimeout(clearTimer);
                clearTimer = setTimeout(function() { ultimoHoverCod = null; }, 160);
            });
            plot3d.on('plotly_click', function(data) {
                if (data && data.points && data.points.length > 0) {
                    const extrair = parentWin.__gvExtrairCod3D || extrairCodDePontos;
                    const cod = extrair(data.points);
                    if (cod && (Date.now() - ultimoCliqueTs > 220)) {
                        ultimoCliqueTs = Date.now();
                        salvarCamAtual();
                        if (typeof parentWin.__gvAbrirPorCodigo === 'function') {
                            parentWin.__gvAbrirPorCodigo(cod);
                        }
                    }
                }
            });

            plot3d.addEventListener('click', function(e) {
                const btn = e.target && e.target.closest ? e.target.closest('a.modebar-btn') : null;
                if (btn) {
                    const attr = btn.getAttribute('data-attr') || '';
                    if (attr === 'resetDefault' || attr === 'resetLastSave') {
                        parentWin.__gvLastCam3D = null;
                        precisaRestaurarCam = false;
                    }
                }
            }, true);

            const glContainer = plot3d.querySelector('.gl-container') || plot3d;
            if (glContainer) {
                glContainer.addEventListener('mousedown', function(e) {
                    if (e.button === 0) downPos = { x: e.clientX, y: e.clientY };
                }, true);
                glContainer.addEventListener('mouseup', function(e) {
                    setTimeout(salvarCamAtual, 30);
                    if (e.button === 0 && downPos) {
                        const d = Math.hypot(e.clientX - downPos.x, e.clientY - downPos.y);
                        downPos = null;
                        if (d < 8 && ultimoHoverCod && (Date.now() - ultimoCliqueTs > 220)) {
                            const alvo = ultimoHoverCod;
                            setTimeout(function() {
                                if (Date.now() - ultimoCliqueTs > 220) {
                                    ultimoCliqueTs = Date.now();
                                    salvarCamAtual();
                                    if (typeof parentWin.__gvAbrirPorCodigo === 'function') {
                                        parentWin.__gvAbrirPorCodigo(alvo);
                                    }
                                }
                            }, 40);
                        }
                    }
                }, true);
                glContainer.addEventListener('wheel', function() {
                    setTimeout(salvarCamAtual, 60);
                }, { passive: true });
            }
        }

        vincularEventos3D();
    } catch (err) {
        console.error('[GV3D Modal Error]', err);
        setStatus('🔴 Erro na ponte 3D: ' + (err && err.message ? err.message : String(err)), '#f87171');
    }
})();
</script>
"""


def renderizar_ponte_edicao_3d(
    dados: dict,
    opcoes_ele_4x2: list[str] | None = None,
    opcoes_ele_4x4: list[str] | None = None,
) -> None:
    """
    Renderiza o campo-ponte oculto (`BRIDGE_3D_EDIT_INPUT`) e a ponte JS completa
    para edição no gráfico 3D (Portas, Janelas, Ambientes, Elétrica c/ Circuitos e Móveis) + trava de câmera.
    """
    st.markdown(
        """
        <style>
        div[data-testid="stTextInput"]:has(input[aria-label="BRIDGE_3D_EDIT_INPUT"]) {
            opacity: 0.01 !important;
            height: 1px !important;
            width: 1px !important;
            overflow: hidden !important;
            position: fixed !important;
            bottom: 0px !important;
            right: 0px !important;
            pointer-events: none !important;
            z-index: -10 !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    st.text_input("BRIDGE_3D_EDIT_INPUT", key="bridge_3d_edit_input", label_visibility="collapsed")

    meta_esq, meta_amb, meta_ele, meta_mov, meta_qdr, meta_mrm, meta_ilu, meta_hvc, meta_hdn, meta_hdp, lista_ambs = _montar_metadados(dados)
    cat_esq, cat_ele, cat_mov, cat_qdr, cat_mrm, cat_ilu, cat_hvc, cat_hid = _montar_catalogos(dados, opcoes_ele_4x2, opcoes_ele_4x4)

    st.session_state["_gv3d_render_seq"] = st.session_state.get("_gv3d_render_seq", 0) + 1
    render_seq = st.session_state["_gv3d_render_seq"]

    html_final = (
        _TEMPLATE_HTML_MODAL_3D
        .replace("__RENDER_SEQ__", str(render_seq))
        .replace("__JSON_ESQ__", _safe_json(meta_esq))
        .replace("__JSON_CAT_ESQ__", _safe_json(cat_esq))
        .replace("__JSON_AMB__", _safe_json(meta_amb))
        .replace("__JSON_ELE__", _safe_json(meta_ele))
        .replace("__JSON_CAT_ELE__", _safe_json(cat_ele))
        .replace("__JSON_MOV__", _safe_json(meta_mov))
        .replace("__JSON_CAT_MOV__", _safe_json(cat_mov))
        .replace("__JSON_QDR__", _safe_json(meta_qdr))
        .replace("__JSON_CAT_QDR__", _safe_json(cat_qdr))
        .replace("__JSON_MRM__", _safe_json(meta_mrm))
        .replace("__JSON_CAT_MRM__", _safe_json(cat_mrm))
        .replace("__JSON_ILU__", _safe_json(meta_ilu))
        .replace("__JSON_CAT_ILU__", _safe_json(cat_ilu))
        .replace("__JSON_HVC__", _safe_json(meta_hvc))
        .replace("__JSON_CAT_HVC__", _safe_json(cat_hvc))
        .replace("__JSON_HDN__", _safe_json(meta_hdn))
        .replace("__JSON_HDP__", _safe_json(meta_hdp))
        .replace("__JSON_CAT_HID__", _safe_json(cat_hid))
        .replace("__JSON_LISTA_AMBS__", _safe_json(lista_ambs))
    )
    components.html(html_final, height=34)
