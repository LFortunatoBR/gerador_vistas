"""
Motor Hidrossanitário Profissional Completo (AF, AQ, ESG e AP — ABNT NBR 5626/1998, NBR 5626/2020,
NBR 7198, NBR 8160 e NBR 10844).
"""

import html
import io
import math
import re
import unicodedata
import plotly.graph_objects as go

from catalogos.catalogo_hidraulica import (
    ALIASES_PECAS_HIDRO,
    CATALOGO_NOS_HIDRO,
    CATALOGO_PECAS_HIDRO,
    COMPRIMENTO_EQUIVALENTE_ABNT,
    CONDUTORES_AP_PVC,
    OPCOES_CONEXAO_HIDRO,
    OPCOES_DN_HIDRO_MM,
    OPCOES_EQUACAO_PERDA,
    OPCOES_MATERIAL_AQ,
    OPCOES_METODO_VAZAO,
    OPCOES_PECAS_HIDRO,
    OPCOES_SISTEMA_AQUECIMENTO,
    OPCOES_TIPO_NO_HIDRO,
    PRECOS_EQUIP_HIDRO,
    RESERVATORIOS_COMERCIAIS_L,
    TUBOS_AF_PVC,
    TUBOS_AQ_COMERCIAIS,
    TUBOS_ESG_PVC,
    obter_leq_conexao_m,
)

try:
    from motores import motor_eletrica_nbr5410 as _mel_dxf
except Exception:
    _mel_dxf = None


def _norm(s: str) -> str:
    n = unicodedata.normalize("NFKD", str(s or "")).encode("ASCII", "ignore").decode("ASCII")
    return n.upper().replace("_", " ").replace("-", " ").strip()


def _chave_nat(codigo: str) -> tuple[str, int, str]:
    m = re.match(r"^([A-Za-z_]+)(\d+)$", str(codigo or "").strip())
    if m:
        return (m.group(1).upper(), int(m.group(2)), str(codigo))
    return (str(codigo).upper(), 999999, str(codigo))


def _prisma_rotacionado_z(cx: float, cy: float, larg: float, prof: float, z0: float, z1: float, rotacao_graus: float = 0.0):
    if larg <= 1e-4 or prof <= 1e-4 or z1 <= z0 + 1e-4:
        return [], []
    rad = math.radians(float(rotacao_graus) % 360.0)
    c, s = math.cos(rad), math.sin(rad)
    hw, hp = larg / 2.0, prof / 2.0
    xy = [(cx + ux * c - uy * s, cy + ux * s + uy * c) for ux, uy in ((-hw, -hp), (hw, -hp), (hw, hp), (-hw, hp))]
    v = [(p[0], p[1], z0) for p in xy] + [(p[0], p[1], z1) for p in xy]
    q = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (2, 3, 7, 6), (1, 2, 6, 5), (3, 0, 4, 7)]
    return v, q


def _resolver_nome_peca(peca: str) -> str:
    p = str(peca or "").strip()
    if p in CATALOGO_PECAS_HIDRO:
        return p
    if p in ALIASES_PECAS_HIDRO:
        return ALIASES_PECAS_HIDRO[p]
    return OPCOES_PECAS_HIDRO[0]


def obter_cfg_hidraulica(cfg_global: dict) -> dict:
    ch = cfg_global.setdefault("hidraulica_nbr", {})
    ch.setdefault("num_moradores", 4)
    ch.setdefault("consumo_per_capita_l_dia", 150)
    ch.setdefault("dias_reserva", 2.0)

    sys_ant = str(ch.get("sistema_aquecimento", ""))
    if "usar_aquecimento" not in ch:
        ch["usar_aquecimento"] = ("Sem Água Quente" not in sys_ant)
    if sys_ant not in OPCOES_SISTEMA_AQUECIMENTO:
        if "Solar" in sys_ant and "Boiler" in sys_ant:
            ch["sistema_aquecimento"] = "Solar + Boiler (Apoio)"
        elif "Solar" in sys_ant:
            ch["sistema_aquecimento"] = "Somente Solar (Termossifão)"
        elif "Elétr" in sys_ant or "Boiler" in sys_ant:
            ch["sistema_aquecimento"] = "Boiler (Acumulação)"
        else:
            ch["sistema_aquecimento"] = "Aquecedor a Gás (Passagem GLP/GN)"

    ch.setdefault("material_aq", "PPR Termofusão PN20")
    if ch["material_aq"] not in OPCOES_MATERIAL_AQ:
        ch["material_aq"] = OPCOES_MATERIAL_AQ[0]

    ch.setdefault("metodo_vazao", OPCOES_METODO_VAZAO[0])
    if ch["metodo_vazao"] not in OPCOES_METODO_VAZAO:
        ch["metodo_vazao"] = OPCOES_METODO_VAZAO[0]

    ch.setdefault("equacao_perda_carga", OPCOES_EQUACAO_PERDA[0])
    if ch["equacao_perda_carga"] not in OPCOES_EQUACAO_PERDA:
        ch["equacao_perda_carga"] = OPCOES_EQUACAO_PERDA[0]

    ch.setdefault("temp_agua_fria_c", 20.0)
    ch.setdefault("temp_agua_quente_c", 60.0)
    ch.setdefault("temp_uso_misturador_c", 40.0)
    ch.setdefault("intensidade_chuva_mm_h", 150.0)
    ch.setdefault("altura_barrilete_sobre_laje_m", 0.55)
    ch.setdefault("incluir_no_orcamento_global", True)
    ch.setdefault(
        "filtros_dxf",
        {
            "reservatorio": "RESERV, CAIXA DAGUA, CAIXA D AGUA, CAIXA DE AGUA, CX AGUA, CX DAGUA, CX D AGUA, RESERVATORIO, CISTERNA",
            "caixa_pluvial": "PLUVIAL, CX AP, CXAP, AREIA, CAIXA PLUVIAL, AGUAS PLUVIAIS",
            "caixa_inspecao": "INSPECAO, CXI, CI, CAIXA INSPECAO, CAIXA DE INSPECAO",
            "caixa_gordura": "GORDURA, CXG, CG, CGS, CGD, CAIXA GORDURA, CAIXA DE GORDURA",
            "subida_queda": "SUBIDA, QUEDA, COLUNA, PRUMADA, RECALQUE, TQ, TUBO QUEDA, TUBO DE QUEDA",
            "ralo_sifonado": "RALO SIF, CX SIF, CAIXA SIF, SIFONAD, RS, CS",
            "ralo_seco": "RALO SECO, RALO LINEAR, RALO BOX, GRELHA, RALO",
        },
    )
    flt = ch["filtros_dxf"]
    if "CAIXA DE AGUA" not in _norm(flt.get("reservatorio", "")):
        flt["reservatorio"] = (str(flt.get("reservatorio", "")).strip(", ") + ", CAIXA DE AGUA, CAIXA DAGUA").strip(", ")
    return ch


def _prefixo_no(tipo_u: str) -> str:
    mapa = {
        "RESERVATORIO": "RES",
        "AQUECEDOR": "AQC",
        "SUBIDA_AF": "SAF",
        "COLUNA_AF": "AF",
        "CONEXAO_AF": "CAF",
        "SUBIDA_AQ": "SAQ",
        "COLUNA_AQ": "AQ",
        "CONEXAO_AQ": "CAQ",
        "TUBO_QUEDA_ESG": "TQ",
        "CONEXAO_ESG": "CESG",
        "CONEXAO_AP": "CAP",
        "CAIXA_GORDURA": "CXG",
        "CAIXA_INSPECAO": "CXI",
        "CAIXA_PLUVIAL": "CXAP",
        "REDE_PUBLICA": "REDE",
    }
    return mapa.get(tipo_u, "NO")


def criar_no_hidro(
    tipo: str = "COLUNA_AF",
    idx: int = 1,
    cx: float = 2.0,
    cy: float = 2.0,
    z_inst: float | None = None,
    pai_id: str = "",
    jusante_id: str = "",
    jusante_2_id: str = "",
    nome: str = "",
    ambiente: str = "",
    rotacao_graus: float = 0.0,
    volume_l: int = 1000,
    tipo_conexao: str = "",
    dn_manual_mm: int = 0,
    z_laje_sup: float = 3.02,
    z_piso_base: float = 0.0,
) -> dict:
    tipo_u = str(tipo or "COLUNA_AF").upper()
    if tipo_u not in CATALOGO_NOS_HIDRO:
        tipo_u = "COLUNA_AF"
    spec = CATALOGO_NOS_HIDRO[tipo_u]

    nid = f"{_prefixo_no(tipo_u)}{idx:02d}"
    if z_inst is None:
        if "z_padrao_rel_laje" in spec:
            z_inst = float(z_laje_sup) + float(spec["z_padrao_rel_laje"])
        else:
            z_inst = float(z_piso_base) + float(spec.get("z_padrao_rel_piso", 0.0))

    # Sem ligações automáticas por padrão: todas as conexões ficam sob controle manual do usuário.

    con_pad = tipo_conexao or spec.get("conexao_padrao", "Joelho 90°")
    if con_pad not in OPCOES_CONEXAO_HIDRO:
        con_pad = OPCOES_CONEXAO_HIDRO[0]

    return {
        "id": nid,
        "ativo": True,
        "tipo": tipo_u,
        "sistema": spec["sistema"],
        "nome": str(nome or spec["nome_padrao"])[:52],
        "pai_id": str(pai_id or "").strip().upper(),
        "jusante_id": str(jusante_id or "").strip().upper(),
        "jusante_2_id": str(jusante_2_id or "").strip().upper(),
        "tipo_conexao": con_pad,
        "dn_manual_mm": int(dn_manual_mm or 0),
        "ambiente": str(ambiente or "").strip(),
        "cx": round(float(cx), 4),
        "cy": round(float(cy), 4),
        "z_inst": round(float(z_inst), 3),
        "rotacao_graus": round(float(rotacao_graus) % 360.0, 1),
        "volume_l": int(volume_l) if tipo_u == "RESERVATORIO" else 0,
        "obs": "",
    }


def normalizar_no_hidro(no: dict, idx: int = 1) -> dict:
    tipo_u = str(no.get("tipo") or "COLUNA_AF").upper()
    if tipo_u not in CATALOGO_NOS_HIDRO:
        tipo_u = "COLUNA_AF"
    spec = CATALOGO_NOS_HIDRO[tipo_u]
    no["tipo"] = tipo_u
    no["sistema"] = spec["sistema"]
    no["id"] = str(no.get("id") or f"{_prefixo_no(tipo_u)}{idx:02d}").strip().upper()
    no["ativo"] = bool(no.get("ativo", True))
    no["nome"] = str(no.get("nome") or spec["nome_padrao"])[:52]
    no["pai_id"] = str(no.get("pai_id") or "").strip().upper()
    if "jusante_id" not in no:
        if tipo_u in ("CAIXA_GORDURA", "CAIXA_INSPECAO") and no["pai_id"]:
            no["jusante_id"] = no["pai_id"]
            no["pai_id"] = ""
        else:
            no["jusante_id"] = ""
    no["jusante_id"] = str(no.get("jusante_id") or "").strip().upper()
    no["jusante_2_id"] = str(no.get("jusante_2_id") or "").strip().upper()
    con = str(no.get("tipo_conexao") or spec.get("conexao_padrao", "Joelho 90°"))
    no["tipo_conexao"] = con if con in OPCOES_CONEXAO_HIDRO else OPCOES_CONEXAO_HIDRO[0]
    dn_m = int(no.get("dn_manual_mm", 0) or 0)
    no["dn_manual_mm"] = dn_m if dn_m in OPCOES_DN_HIDRO_MM else 0
    no["ambiente"] = str(no.get("ambiente") or "").strip()
    no["cx"] = round(float(no.get("cx", 2.0)), 4)
    no["cy"] = round(float(no.get("cy", 2.0)), 4)
    no["z_inst"] = round(max(-3.0, min(25.0, float(no.get("z_inst", 0.0)))), 3)
    no["rotacao_graus"] = round(float(no.get("rotacao_graus", 0.0)) % 360.0, 1)
    no["volume_l"] = int(no.get("volume_l", 1000 if tipo_u == "RESERVATORIO" else 0) or 0)
    no["obs"] = str(no.get("obs") or "").strip()
    return no


def criar_ponto_hidro(
    peca: str = "Torneira de Banheiro (Lavatório)",
    idx: int = 1,
    cx: float = 2.0,
    cy: float = 2.0,
    ambiente: str = "",
    coluna_af: str = "",
    coluna_aq: str = "",
    destino_esg: str = "",
    destino_ap: str = "",
    rotacao_graus: float = 0.0,
    altura_m: float | None = None,
    usar_aq_override: bool | None = None,
    tipo_conexao_af: str = "Joelho 90° c/ Bucha Latão",
    tipo_conexao_aq: str = "Joelho 90° c/ Bucha Latão",
    tipo_conexao_esg: str = "Joelho 45°",
    dn_af_manual_mm: int = 0,
    dn_aq_manual_mm: int = 0,
    dn_esg_manual_mm: int = 0,
) -> dict:
    peca_ok = _resolver_nome_peca(peca)
    spec = CATALOGO_PECAS_HIDRO[peca_ok]
    usa_aq = bool(spec["usa_aq"]) if usar_aq_override is None else bool(usar_aq_override)
    h_uso = float(spec["h_af_m"] if spec["usa_af"] else spec["h_esg_m"]) if altura_m is None else float(altura_m)
    dest_esg_ok = str(destino_esg or "").strip().upper() if spec["usa_esg"] else ""

    return {
        "id": f"HD{idx:02d}",
        "ativo": True,
        "peca": peca_ok,
        "ambiente": str(ambiente or "").strip(),
        "cx": round(float(cx), 4),
        "cy": round(float(cy), 4),
        "altura_m": round(h_uso, 3),
        "rotacao_graus": round(float(rotacao_graus) % 360.0, 1),
        "usa_af": bool(spec["usa_af"]),
        "usa_aq": usa_aq,
        "usa_esg": bool(spec["usa_esg"]),
        "usa_ap": bool(spec["usa_ap"]),
        "coluna_af": str(coluna_af if spec["usa_af"] else "").strip().upper(),
        "coluna_aq": str(coluna_aq if usa_aq else "").strip().upper(),
        "destino_esg": str(dest_esg_ok).strip().upper(),
        "destino_ap": str(destino_ap if spec["usa_ap"] else "").strip().upper(),
        "tipo_conexao_af": tipo_conexao_af if tipo_conexao_af in OPCOES_CONEXAO_HIDRO else "Joelho 90° c/ Bucha Latão",
        "tipo_conexao_aq": tipo_conexao_aq if tipo_conexao_aq in OPCOES_CONEXAO_HIDRO else "Joelho 90° c/ Bucha Latão",
        "tipo_conexao_esg": tipo_conexao_esg if tipo_conexao_esg in OPCOES_CONEXAO_HIDRO else "Joelho 45°",
        "dn_af_manual_mm": int(dn_af_manual_mm or 0),
        "dn_aq_manual_mm": int(dn_aq_manual_mm or 0),
        "dn_esg_manual_mm": int(dn_esg_manual_mm or 0),
        "obs": "",
    }


def normalizar_ponto_hidro(pt: dict, idx: int = 1) -> dict:
    peca_ok = _resolver_nome_peca(pt.get("peca", ""))
    spec = CATALOGO_PECAS_HIDRO[peca_ok]
    pt["id"] = str(pt.get("id") or f"HD{idx:02d}").strip().upper()
    pt["ativo"] = bool(pt.get("ativo", True))
    pt["peca"] = peca_ok
    pt["ambiente"] = str(pt.get("ambiente") or "").strip()
    pt["cx"] = round(float(pt.get("cx", 2.0)), 4)
    pt["cy"] = round(float(pt.get("cy", 2.0)), 4)
    pt["altura_m"] = round(max(0.0, min(3.5, float(pt.get("altura_m", spec["h_af_m"])))), 3)
    pt["rotacao_graus"] = round(float(pt.get("rotacao_graus", 0.0)) % 360.0, 1)
    pt["usa_af"] = bool(pt.get("usa_af", spec["usa_af"]))
    pt["usa_aq"] = bool(pt.get("usa_aq", spec["usa_aq"]))
    pt["usa_esg"] = bool(pt.get("usa_esg", spec["usa_esg"]))
    pt["usa_ap"] = bool(pt.get("usa_ap", spec["usa_ap"]))
    pt["coluna_af"] = str(pt.get("coluna_af") or "").strip().upper()
    pt["coluna_aq"] = str(pt.get("coluna_aq") or "").strip().upper()
    pt["destino_esg"] = str(pt.get("destino_esg") or "").strip().upper()
    pt["destino_ap"] = str(pt.get("destino_ap") or "").strip().upper()

    for ch_con, def_con in (
        ("tipo_conexao_af", "Joelho 90° c/ Bucha Latão"),
        ("tipo_conexao_aq", "Joelho 90° c/ Bucha Latão"),
        ("tipo_conexao_esg", "Joelho 45°"),
    ):
        v_c = str(pt.get(ch_con) or def_con)
        pt[ch_con] = v_c if v_c in OPCOES_CONEXAO_HIDRO else def_con

    for ch_dn in ("dn_af_manual_mm", "dn_aq_manual_mm", "dn_esg_manual_mm"):
        dn_v = int(pt.get(ch_dn, 0) or 0)
        pt[ch_dn] = dn_v if dn_v in OPCOES_DN_HIDRO_MM else 0

    pt["obs"] = str(pt.get("obs") or "").strip()
    return pt


def _no_ativo_no_sistema(no: dict, usa_aq_global: bool) -> bool:
    """Retorna True somente se o nó está marcado como ativo E sua rede não está desativada (ex.: AQ desligado)."""
    if not bool(no.get("ativo", True)):
        return False
    if (not usa_aq_global) and str(no.get("sistema", "")).upper() == "AQ":
        return False
    return True


def garantir_estrutura_hidraulica(dados: dict, cfg_global: dict) -> tuple[list[dict], list[dict]]:
    ch = obter_cfg_hidraulica(cfg_global)
    dados.setdefault("hidro_nos", [])
    dados.setdefault("hidro_pontos", [])
    dados.setdefault("hidro_ligacoes", [])

    nos = dados["hidro_nos"]
    pts = dados["hidro_pontos"]
    b = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]
    bx0, by0, bx1, by1 = float(b[0]), float(b[1]), float(b[2]), float(b[3])
    z_piso = float(cfg_global.get("nivel_piso_base", 0.0))
    z_laje = float(cfg_global.get("nivel_laje_sup", 2.90))
    esp_ls = float(cfg_global.get("espessura_laje_sup", 0.12)) if cfg_global.get("tem_laje_sup", True) else 0.0
    z_topo = z_laje + esp_ls

    for i, n in enumerate(nos, start=1):
        normalizar_no_hidro(n, idx=i)
    for i, p in enumerate(pts, start=1):
        normalizar_ponto_hidro(p, idx=i)

    # Só cria os nós iniciais quando o projeto ainda não possui NENHUM nó hidráulico — todos SEM ligações por padrão!
    if not nos:
        usa_aq = bool(ch.get("usar_aquecimento", True))
        nos.append(criar_no_hidro("RESERVATORIO", idx=1, cx=0.5 * (bx0 + bx1), cy=0.5 * (by0 + by1), z_laje_sup=z_topo, z_piso_base=z_piso, volume_l=1000))
        nos.append(criar_no_hidro("COLUNA_AF", idx=1, cx=0.5 * (bx0 + bx1), cy=0.5 * (by0 + by1) - 0.5, z_laje_sup=z_topo, z_piso_base=z_piso))
        aq_ini = criar_no_hidro("AQUECEDOR", idx=1, cx=bx1 - 0.4, cy=by1 - 0.4, z_laje_sup=z_topo, z_piso_base=z_piso)
        aq_ini["ativo"] = usa_aq
        nos.append(aq_ini)
        nos.append(criar_no_hidro("CAIXA_GORDURA", idx=1, cx=bx1 + 0.6, cy=0.5 * (by0 + by1), z_laje_sup=z_topo, z_piso_base=z_piso))
        nos.append(criar_no_hidro("CAIXA_INSPECAO", idx=1, cx=bx0 - 0.5, cy=by0 - 0.4, z_laje_sup=z_topo, z_piso_base=z_piso))
        nos.append(criar_no_hidro("CAIXA_PLUVIAL", idx=1, cx=bx1 + 0.6, cy=by0 - 0.4, z_laje_sup=z_topo, z_piso_base=z_piso))
        nos.append(criar_no_hidro("REDE_PUBLICA", idx=1, cx=bx0 - 1.1, cy=by0 - 1.2, z_laje_sup=z_topo, z_piso_base=z_piso))
        ch["migracao_sem_ligacoes_padrao"] = True
    elif not ch.get("migracao_sem_ligacoes_padrao", False):
        # Migração única para projetos já salvos: remove as ligações automáticas antigas e mantém só o que o usuário ajustou!
        limpar_ligacoes_padrao_preservando_manuais(dados, cfg_global)
        ch["migracao_sem_ligacoes_padrao"] = True

    return nos, pts


def limpar_ligacoes_padrao_preservando_manuais(dados: dict, cfg_global: dict | None = None) -> tuple[int, str]:
    """
    Remove ligações que foram preenchidas automaticamente pelas versões anteriores (AF01, AQC01, CXI01,
    CXG01, CXAP01, RES01, REDE01), preservando 100% de todas as ligações salvas em `hidro_ligacoes`,
    marcadas como `ligacao_manual=True` ou apontando para nós/pontos personalizados.
    """
    pares_manuais = {
        (str(lg.get("rede", "")).upper(), str(lg.get("origem", "")).upper(), str(lg.get("destino", "")).upper())
        for lg in dados.get("hidro_ligacoes", [])
        if lg.get("ativo", True)
    }
    pares_any = {(o, d) for _, o, d in pares_manuais}
    removidas = 0

    for n in dados.get("hidro_nos", []):
        if n.get("ligacao_manual"):
            continue
        nid = str(n.get("id", "")).upper()
        tp = str(n.get("tipo", "")).upper()
        pid = str(n.get("pai_id", "")).upper()
        j1 = str(n.get("jusante_id", "")).upper()

        if pid and (pid, nid) not in pares_any:
            if (tp in ("COLUNA_AF", "AQUECEDOR") and pid == "RES01") or (tp == "COLUNA_AQ" and pid == "AQC01"):
                n["pai_id"] = ""
                removidas += 1
        if j1 and (nid, j1) not in pares_any:
            if (tp == "CAIXA_GORDURA" and j1 == "CXI01") or (tp == "CAIXA_INSPECAO" and j1 == "REDE01") or (tp == "SUBIDA_AF" and j1 == "RES01"):
                n["jusante_id"] = ""
                removidas += 1

    for p in dados.get("hidro_pontos", []):
        if p.get("ligacao_manual"):
            continue
        pid = str(p.get("id", "")).upper()
        caf = str(p.get("coluna_af", "")).upper()
        caq = str(p.get("coluna_aq", "")).upper()
        desg = str(p.get("destino_esg", "")).upper()
        dap = str(p.get("destino_ap", "")).upper()

        if caf == "AF01" and (caf, pid) not in pares_any:
            p["coluna_af"] = ""
            removidas += 1
        if caq == "AQC01" and (caq, pid) not in pares_any:
            p["coluna_aq"] = ""
            removidas += 1
        if desg in ("CXI01", "CXG01") and (pid, desg) not in pares_any:
            p["destino_esg"] = ""
            removidas += 1
        if dap == "CXAP01" and (pid, dap) not in pares_any:
            p["destino_ap"] = ""
            removidas += 1

    return removidas, f"🧹 {removidas} ligação(ões) automática(s) removida(s); todas as suas ligações salvas foram preservadas!"


def limpar_todas_ligacoes_hidro(dados: dict, cfg_global: dict | None = None) -> tuple[int, str]:
    """Remove TODAS as ligações hidrossanitárias (AF, AQ, ESG e AP) para começar o traçado 100% do zero."""
    cont = len(dados.get("hidro_ligacoes", []))
    dados["hidro_ligacoes"] = []
    for n in dados.get("hidro_nos", []):
        for k in ("pai_id", "jusante_id", "jusante_2_id"):
            if n.get(k):
                cont += 1
                n[k] = ""
        n["ligacao_manual"] = False
    for p in dados.get("hidro_pontos", []):
        for k in ("coluna_af", "coluna_aq", "destino_esg", "destino_ap"):
            if p.get(k):
                cont += 1
                p[k] = ""
        p["ligacao_manual"] = False
    if cfg_global is not None:
        obter_cfg_hidraulica(cfg_global)["migracao_sem_ligacoes_padrao"] = True
    return cont, f"🗑️ Todas as {cont} ligação(ões) foram limpas! Agora só aparecerão os trechos que você criar."


def sincronizar_edicao_links_elemento(dados: dict, el_id: str, alteracoes: list[tuple[str, str, str, str]]) -> None:
    """
    Ao limpar ou alterar montante/jusante de um nó/ponto na tabela ou no modal 3D,
    remove também o vínculo recíproco no outro extremo e em `hidro_ligacoes`,
    garantindo que a tubulação removida desapareça imediatamente.
    """
    eid = str(el_id or "").strip().upper()
    if not eid:
        return
    novas = list(dados.get("hidro_ligacoes") or [])
    mapa_n = {str(n.get("id", "")).upper(): n for n in dados.get("hidro_nos", [])}
    mapa_p = {str(p.get("id", "")).upper(): p for p in dados.get("hidro_pontos", [])}

    for rede, lado, ant_raw, nov_raw in alteracoes:
        ant = str(ant_raw or "").strip().upper()
        nov = str(nov_raw or "").strip().upper()
        r_u = str(rede or "").upper()
        if ant and ant != nov:
            if lado == "origem":
                # Removida a ligação ant -> eid
                novas = [x for x in novas if not (str(x.get("rede", "")).upper() == r_u and str(x.get("origem", "")).upper() == ant and str(x.get("destino", "")).upper() == eid)]
                if ant in mapa_n:
                    na = mapa_n[ant]
                    if str(na.get("jusante_id", "")).upper() == eid:
                        na["jusante_id"] = ""
                    if str(na.get("jusante_2_id", "")).upper() == eid:
                        na["jusante_2_id"] = ""
                if ant in mapa_p:
                    pa = mapa_p[ant]
                    if r_u == "ESG" and str(pa.get("destino_esg", "")).upper() == eid:
                        pa["destino_esg"] = ""
                    if r_u == "AP" and str(pa.get("destino_ap", "")).upper() == eid:
                        pa["destino_ap"] = ""
            else:
                # Removida a ligação eid -> ant
                novas = [x for x in novas if not (str(x.get("rede", "")).upper() == r_u and str(x.get("origem", "")).upper() == eid and str(x.get("destino", "")).upper() == ant)]
                if ant in mapa_n:
                    na = mapa_n[ant]
                    if str(na.get("pai_id", "")).upper() == eid:
                        na["pai_id"] = ""
                if ant in mapa_p:
                    pa = mapa_p[ant]
                    if r_u == "AF" and str(pa.get("coluna_af", "")).upper() == eid:
                        pa["coluna_af"] = ""
                    if r_u == "AQ" and str(pa.get("coluna_aq", "")).upper() == eid:
                        pa["coluna_aq"] = ""
    dados["hidro_ligacoes"] = novas



# ==============================================================================
# CONVERSÃO BIDIRECIONAL (PONTO HDP ↔ NÓ/CONEXÃO HDN) & LIGAÇÕES EM SEQUÊNCIA
# ==============================================================================

def listar_todos_elementos_hidro(dados: dict, cfg_global: dict | None = None) -> list[dict]:
    """Retorna lista unificada de TODOS os nós (HDN) e pontos (HDP) ativos para dropdowns universais."""
    ch = obter_cfg_hidraulica(cfg_global or {})
    usa_aq = bool(ch.get("usar_aquecimento", True))
    out = []
    for n in dados.get("hidro_nos", []):
        if _no_ativo_no_sistema(n, usa_aq):
            out.append({
                "id": n["id"],
                "classe": "HDN",
                "sistema": n.get("sistema", "AF"),
                "label": f"{n['id']} ({n['sistema']} — {n['nome'][:24]})",
            })
    for p in dados.get("hidro_pontos", []):
        if p.get("ativo", True):
            siss = "/".join(s for s, f in (("AF", p.get("usa_af")), ("AQ", p.get("usa_aq") and usa_aq), ("ESG", p.get("usa_esg")), ("AP", p.get("usa_ap"))) if f) or "-"
            out.append({
                "id": p["id"],
                "classe": "HDP",
                "sistema": siss,
                "label": f"{p['id']} ({siss} — {p['peca'][:24]})",
            })
    return out


def _substituir_referencias_id_hidro(dados: dict, id_antigo: str, id_novo: str) -> None:
    """Propaga a mudança de ID (conversão HDP ↔ HDN) em todos os nós, pontos e ligações sequenciais."""
    ant = str(id_antigo or "").strip().upper()
    nov = str(id_novo or "").strip().upper()
    if not ant or not nov or ant == nov:
        return
    for n in dados.get("hidro_nos", []):
        for campo in ("pai_id", "jusante_id", "jusante_2_id"):
            if str(n.get(campo, "")).strip().upper() == ant:
                n[campo] = nov
    for p in dados.get("hidro_pontos", []):
        for campo in ("coluna_af", "coluna_aq", "destino_esg", "destino_ap"):
            if str(p.get(campo, "")).strip().upper() == ant:
                p[campo] = nov
    for lg in dados.get("hidro_ligacoes", []):
        if str(lg.get("origem", "")).strip().upper() == ant:
            lg["origem"] = nov
        if str(lg.get("destino", "")).strip().upper() == ant:
            lg["destino"] = nov


def converter_ponto_para_no(
    dados: dict,
    cfg_global: dict,
    ponto_id: str,
    novo_tipo_no: str = "CONEXAO_ESG",
    tipo_conexao: str = "",
    dn_manual_mm: int = 0,
) -> tuple[bool, str, str]:
    """
    Converte qualquer ponto `HDP` (mesmo que tenha sido importado como Água) em qualquer nó `HDN`
    (ex.: Conexão Tê de Esgoto `CONEXAO_ESG`, Curva/Tê AF, Caixa de Gordura, Caixa de Inspeção, Subida/Queda).
    Preserva posição `(cx, cy, z)`, ambiente, rotação e redireciona todas as ligações existentes!
    """
    garantir_estrutura_hidraulica(dados, cfg_global)
    pid_u = str(ponto_id or "").strip().upper()
    idx_p = next((i for i, p in enumerate(dados["hidro_pontos"]) if str(p.get("id", "")).upper() == pid_u), None)
    if idx_p is None:
        return False, f"Ponto '{pid_u}' não encontrado.", ""

    pt = dados["hidro_pontos"].pop(idx_p)
    tipo_u = str(novo_tipo_no or "CONEXAO_ESG").upper()
    if tipo_u not in CATALOGO_NOS_HIDRO:
        tipo_u = "CONEXAO_ESG"
    spec = CATALOGO_NOS_HIDRO[tipo_u]

    pref = _prefixo_no(tipo_u)
    usados = {str(n.get("id", "")).upper() for n in dados["hidro_nos"]}
    prox_n = 1
    while f"{pref}{prox_n:02d}" in usados:
        prox_n += 1

    z_piso = float(cfg_global.get("nivel_piso_base", 0.0))
    z_laje = float(cfg_global.get("nivel_laje_sup", 2.90))
    esp_ls = float(cfg_global.get("espessura_laje_sup", 0.12)) if cfg_global.get("tem_laje_sup", True) else 0.0
    z_topo = z_laje + esp_ls
    amb_map = {a["nome"]: a for a in dados.get("ambientes", [])}
    z_ref = float(amb_map.get(pt.get("ambiente", ""), {}).get("nivel_piso", z_piso))

    # Preserva cota adequada ao novo sistema
    sist = spec["sistema"]
    if sist in ("ESG", "AP"):
        z_novo = z_ref + float(spec.get("z_padrao_rel_piso", -0.25))
        pai_ini = ""
        j1_ini = str(pt.get("destino_esg") if sist == "ESG" else pt.get("destino_ap") or "").strip().upper()
    elif tipo_u == "RESERVATORIO":
        z_novo = z_topo + float(spec.get("z_padrao_rel_laje", 0.60))
        pai_ini = ""
        j1_ini = ""
    else:
        z_novo = z_ref + float(pt.get("altura_m", spec.get("z_padrao_rel_piso", 0.60)))
        pai_ini = str(pt.get("coluna_af") if sist == "AF" else pt.get("coluna_aq") or "").strip().upper()
        j1_ini = ""

    dn_ini = int(dn_manual_mm or 0)
    if dn_ini == 0:
        dn_ini = int(pt.get("dn_esg_manual_mm" if sist == "ESG" else ("dn_aq_manual_mm" if sist == "AQ" else "dn_af_manual_mm"), 0) or 0)

    con_ini = tipo_conexao or (pt.get("tipo_conexao_esg") if sist == "ESG" else pt.get("tipo_conexao_af")) or spec.get("conexao_padrao", "Tê 90° (Saída Lateral — 2 Jusantes)")

    novo_no = criar_no_hidro(
        tipo=tipo_u,
        idx=prox_n,
        cx=float(pt["cx"]),
        cy=float(pt["cy"]),
        z_inst=z_novo,
        pai_id=pai_ini,
        jusante_id=j1_ini,
        jusante_2_id="",
        nome=f"{spec['nome_padrao']} (ex-{pid_u})",
        ambiente=pt.get("ambiente", ""),
        rotacao_graus=float(pt.get("rotacao_graus", 0.0)),
        volume_l=1000 if tipo_u == "RESERVATORIO" else 0,
        tipo_conexao=con_ini,
        dn_manual_mm=dn_ini,
        z_laje_sup=z_topo,
        z_piso_base=z_piso,
    )
    novo_no["ativo"] = bool(pt.get("ativo", True))
    dados["hidro_nos"].append(novo_no)
    _substituir_referencias_id_hidro(dados, pid_u, novo_no["id"])
    return True, f"Ponto {pid_u} convertido para {novo_no['id']} ({spec['nome_padrao']} — {con_ini})!", novo_no["id"]


def converter_no_para_ponto(
    dados: dict,
    cfg_global: dict,
    no_id: str,
    nova_peca: str = "Ralo Seco / Ralo Linear (Box)",
) -> tuple[bool, str, str]:
    """Converte um nó `HDN` em um ponto/peça/ralo `HDP`, preservando coordenadas e redirecionando referências."""
    garantir_estrutura_hidraulica(dados, cfg_global)
    nid_u = str(no_id or "").strip().upper()
    idx_n = next((i for i, n in enumerate(dados["hidro_nos"]) if str(n.get("id", "")).upper() == nid_u), None)
    if idx_n is None:
        return False, f"Nó '{nid_u}' não encontrado.", ""

    no = dados["hidro_nos"].pop(idx_n)
    peca_ok = _resolver_nome_peca(nova_peca)
    spec_p = CATALOGO_PECAS_HIDRO[peca_ok]

    usados = {str(p.get("id", "")).upper() for p in dados["hidro_pontos"]}
    prox_p = 1
    while f"HD{prox_p:02d}" in usados:
        prox_p += 1

    ch = obter_cfg_hidraulica(cfg_global)
    usa_aq = bool(ch.get("usar_aquecimento", True))
    col_af = str(no.get("pai_id") or "") if spec_p["usa_af"] else ""
    dest_esg = str(no.get("jusante_id") or "") if spec_p["usa_esg"] else ""

    novo_pt = criar_ponto_hidro(
        peca=peca_ok,
        idx=prox_p,
        cx=float(no["cx"]),
        cy=float(no["cy"]),
        ambiente=no.get("ambiente", ""),
        coluna_af=col_af,
        coluna_aq=str(no.get("pai_id") or "") if (spec_p["usa_aq"] and usa_aq) else "",
        destino_esg=dest_esg,
        destino_ap=str(no.get("jusante_id") or "") if spec_p["usa_ap"] else "",
        rotacao_graus=float(no.get("rotacao_graus", 0.0)),
        usar_aq_override=None if usa_aq else False,
    )
    novo_pt["ativo"] = bool(no.get("ativo", True))
    dados["hidro_pontos"].append(novo_pt)
    _substituir_referencias_id_hidro(dados, nid_u, novo_pt["id"])
    return True, f"Nó {nid_u} convertido para {novo_pt['id']} ({peca_ok})!", novo_pt["id"]


def aplicar_sequencia_ligacoes_hidro(
    dados: dict,
    cfg_global: dict,
    pares_orig_dest: list[tuple[str, str]],
    rede: str = "ESG",
    dn_mm: int = 0,
) -> tuple[bool, str]:
    """
    Aplica uma sequência de ligações Montante → Jusante `[(A, B), (B, C), ...]` para AF, AQ, ESG ou AP.
    Funciona entre QUAISQUER combinações de Pontos (`HDP`) e Nós/Conexões/Caixas (`HDN`)!
    """
    garantir_estrutura_hidraulica(dados, cfg_global)
    rede_u = str(rede or "ESG").upper()
    if rede_u not in ("AF", "AQ", "ESG", "AP"):
        rede_u = "ESG"
    dn_val = int(dn_mm or 0)

    mapa_nos = {str(n["id"]).upper(): n for n in dados["hidro_nos"]}
    mapa_pts = {str(p["id"]).upper(): p for p in dados["hidro_pontos"]}
    ligs = dados.setdefault("hidro_ligacoes", [])

    adicionadas = 0
    for orig_raw, dest_raw in pares_orig_dest or []:
        o_id = str(orig_raw or "").strip().upper()
        d_id = str(dest_raw or "").strip().upper()
        if not o_id or not d_id or o_id == d_id:
            continue
        if (o_id not in mapa_nos and o_id not in mapa_pts) or (d_id not in mapa_nos and d_id not in mapa_pts):
            continue

        # 1. Atualiza os campos topológicos diretos nos nós e pontos envolvidos (marca como manual)
        if o_id in mapa_pts:
            mapa_pts[o_id]["ligacao_manual"] = True
        if o_id in mapa_nos:
            mapa_nos[o_id]["ligacao_manual"] = True
        if d_id in mapa_pts:
            mapa_pts[d_id]["ligacao_manual"] = True
        if d_id in mapa_nos:
            mapa_nos[d_id]["ligacao_manual"] = True
        if rede_u in ("ESG", "AP"):
            # Fluxo por gravidade: Origem (Montante) -> Destino (Jusante)
            if o_id in mapa_pts:
                po = mapa_pts[o_id]
                if rede_u == "ESG":
                    po["usa_esg"] = True
                    po["destino_esg"] = d_id
                    if dn_val > 0:
                        po["dn_esg_manual_mm"] = dn_val
                else:
                    po["usa_ap"] = True
                    po["destino_ap"] = d_id
            elif o_id in mapa_nos:
                no = mapa_nos[o_id]
                j1 = str(no.get("jusante_id") or "").strip().upper()
                if not j1 or j1 == d_id:
                    no["jusante_id"] = d_id
                elif str(no.get("jusante_2_id") or "").strip().upper() in ("", d_id) and "TÊ" in _norm(no.get("tipo_conexao", "")):
                    no["jusante_2_id"] = d_id
                else:
                    no["jusante_id"] = d_id
                if dn_val > 0:
                    no["dn_manual_mm"] = dn_val

            if d_id in mapa_pts and rede_u == "ESG":
                mapa_pts[d_id]["usa_esg"] = True
            elif d_id in mapa_pts and rede_u == "AP":
                mapa_pts[d_id]["usa_ap"] = True

        else:
            # Água pressurizada (AF / AQ): Origem (Montante) -> Destino (Jusante)
            if d_id in mapa_pts:
                pd_pt = mapa_pts[d_id]
                if rede_u == "AF":
                    pd_pt["usa_af"] = True
                    pd_pt["coluna_af"] = o_id
                    if dn_val > 0:
                        pd_pt["dn_af_manual_mm"] = dn_val
                else:
                    pd_pt["usa_aq"] = True
                    pd_pt["coluna_aq"] = o_id
                    if dn_val > 0:
                        pd_pt["dn_aq_manual_mm"] = dn_val
            elif d_id in mapa_nos:
                nd = mapa_nos[d_id]
                nd["pai_id"] = o_id
                if dn_val > 0:
                    nd["dn_manual_mm"] = dn_val

            if o_id in mapa_nos:
                no = mapa_nos[o_id]
                j1 = str(no.get("jusante_id") or "").strip().upper()
                j2 = str(no.get("jusante_2_id") or "").strip().upper()
                if not j1 or j1 == d_id:
                    no["jusante_id"] = d_id
                elif not j2 or j2 == d_id:
                    no["jusante_2_id"] = d_id
            elif o_id in mapa_pts:
                if rede_u == "AF":
                    mapa_pts[o_id]["usa_af"] = True
                else:
                    mapa_pts[o_id]["usa_aq"] = True

        # 2. Registra/atualiza na lista explícita `hidro_ligacoes` (deduplicado por rede+origem+destino)
        existente = next(
            (lg for lg in ligs if str(lg.get("rede", "")).upper() == rede_u and str(lg.get("origem", "")).upper() == o_id and str(lg.get("destino", "")).upper() == d_id),
            None,
        )
        if existente is not None:
            existente["ativo"] = True
            if dn_val > 0:
                existente["dn_mm"] = dn_val
        else:
            usados_l = {str(x.get("id", "")).upper() for x in ligs}
            nl = 1
            while f"LIG{nl:02d}" in usados_l:
                nl += 1
            ligs.append({
                "id": f"LIG{nl:02d}",
                "ativo": True,
                "rede": rede_u,
                "origem": o_id,
                "destino": d_id,
                "dn_mm": dn_val,
            })
        adicionadas += 1

    if adicionadas == 0:
        return False, "Nenhuma ligação válida informada na sequência."
    return True, f"🔗 {adicionadas} trecho(s) conectado(s) em sequência na rede {rede_u}!"


def sugerir_layers_hidraulica(layers_disp: list[str]) -> list[str]:
    excluir = ("COTA", "DIM", "HACH", "ELETR", "ILUM", "PORT", "JAN", "TELH")
    out = []
    for ly in layers_disp or []:
        ln = _norm(ly)
        if any(ex in ln for ex in excluir):
            continue
        if any(k in ln for k in ("HIDR", "AGUA", "ESG", "SANIT", "LOUCA", "BANC", "RALO", "PLUV", "AF", "AQ", "GORDUR", "INSPEC", "RESERV", "CAIXA")):
            out.append(ly)
    return out


def _extrair_handles_bloco_dinamico(obj_dxf) -> list[str]:
    handles = []
    if obj_dxf is None:
        return handles
    try:
        if hasattr(obj_dxf, "xdata") and obj_dxf.xdata:
            for appid in obj_dxf.xdata.data.keys():
                for code, val in obj_dxf.get_xdata(appid):
                    if code in (1005, 340, 341, 330):
                        handles.append(str(val))
    except Exception:
        pass
    try:
        if hasattr(obj_dxf, "tags"):
            for tag in obj_dxf.tags:
                if tag.code in (1005, 340, 341, 330):
                    handles.append(str(tag.value))
    except Exception:
        pass
    return handles


def _extrair_nome_real_bloco_dxf(doc, ent) -> str:
    """
    Resolve blocos dinâmicos `*U...` do AutoCAD via:
    1) XDATA / ExtensionDict / BlockRecord (handles 1005, 340, 341, 330 -> nome do bloco original)
    2) Atributos (`ATTRIB`)
    3) Descrição e sub-entidades (`TEXT`, `MTEXT`, `INSERT`) internas do bloco
    """
    nome_bruto = str(getattr(ent.dxf, "name", "") or "").strip()
    layer_n = str(getattr(ent.dxf, "layer", "") or "").strip()
    if not nome_bruto.startswith("*U"):
        return nome_bruto

    handles_testar = []
    handles_testar.extend(_extrair_handles_bloco_dinamico(ent))

    try:
        if getattr(ent, "has_extension_dict", False):
            xdict = ent.get_extension_dict()
            for _, v_obj in xdict.items():
                handles_testar.extend(_extrair_handles_bloco_dinamico(v_obj))
                if hasattr(v_obj, "items"):
                    for _, sub_obj in v_obj.items():
                        handles_testar.extend(_extrair_handles_bloco_dinamico(sub_obj))
    except Exception:
        pass

    try:
        if hasattr(doc, "block_records") and nome_bruto in doc.block_records:
            blk_rec = doc.block_records.get(nome_bruto)
            handles_testar.extend(_extrair_handles_bloco_dinamico(blk_rec))
            if getattr(blk_rec, "has_extension_dict", False):
                xdict_br = blk_rec.get_extension_dict()
                for _, v_obj in xdict_br.items():
                    handles_testar.extend(_extrair_handles_bloco_dinamico(v_obj))
                    if hasattr(v_obj, "items"):
                        for _, sub_obj in v_obj.items():
                            handles_testar.extend(_extrair_handles_bloco_dinamico(sub_obj))
    except Exception:
        pass

    for h_cand in handles_testar:
        try:
            ent_ref = doc.entitydb.get(h_cand)
            if ent_ref is not None and ent_ref.dxftype() in ("BLOCK_RECORD", "BLOCK"):
                nome_orig = str(getattr(ent_ref.dxf, "name", "") or "").strip()
                if nome_orig and not nome_orig.startswith("*"):
                    return f"{nome_orig} ({nome_bruto})"
        except Exception:
            pass

    textos = []
    try:
        for att in getattr(ent, "attribs", []):
            tv = str(getattr(att.dxf, "text", "") or "").strip()
            if tv:
                textos.append(tv)
    except Exception:
        pass
    try:
        if nome_bruto in doc.blocks:
            blk = doc.blocks.get(nome_bruto)
            desc = str(getattr(getattr(blk, "block", None), "dxf", None) and getattr(blk.block.dxf, "description", "") or "").strip()
            if desc:
                textos.append(desc)
            for sub in blk:
                dt = sub.dxftype()
                if dt in ("TEXT", "MTEXT"):
                    tv = str(getattr(sub.dxf, "text", "") or (sub.plain_text() if hasattr(sub, "plain_text") else "")).strip()
                    if tv:
                        textos.append(tv)
                elif dt == "INSERT":
                    sn = str(getattr(sub.dxf, "name", "") or "").strip()
                    if sn and not sn.startswith("*"):
                        textos.append(sn)
    except Exception:
        pass

    if textos:
        return " ".join(dict.fromkeys(textos))[:45]
    return f"{nome_bruto} [{layer_n}]"


def _match_kw_lista(texto_norm: str, csv_kws: str) -> bool:
    kws = [_norm(k) for k in str(csv_kws or "").split(",") if k.strip()]
    palavras = set(texto_norm.split())
    for k in kws:
        if not k:
            continue
        if len(k) <= 2:
            if k in palavras:
                return True
        elif k in texto_norm:
            return True
    return False


def _classificar_entidade_hidro_dxf(nome_bloco: str, layer_nome: str, filtros_dxf: dict | None = None, texto_prox: str = "") -> tuple[str, str]:
    f = filtros_dxf or {}
    bn = _norm(nome_bloco)
    ln = _norm(layer_nome)
    tn = _norm(texto_prox)
    tu = f"{bn} {ln} {tn}".strip()
    palavras = set(tu.split())

    if _match_kw_lista(tu, f.get("reservatorio", "RESERV, CAIXA DAGUA, CAIXA D AGUA, CAIXA DE AGUA, CX AGUA, CX DAGUA, CX D AGUA, RESERVATORIO, CISTERNA")):
        return ("NO", "RESERVATORIO")
    if _match_kw_lista(tu, f.get("caixa_gordura", "GORDURA, CXG, CG, CGS, CGD, CAIXA GORDURA, CAIXA DE GORDURA")):
        return ("NO", "CAIXA_GORDURA")
    if _match_kw_lista(tu, f.get("caixa_inspecao", "INSPECAO, CXI, CI, CAIXA INSPECAO, CAIXA DE INSPECAO")) and "PLUV" not in tu:
        return ("NO", "CAIXA_INSPECAO")
    if _match_kw_lista(tu, f.get("caixa_pluvial", "PLUVIAL, CX AP, CXAP, AREIA, CAIXA PLUVIAL, AGUAS PLUVIAIS")):
        if any(k in tu for k in ("CAIXA", "CX", "AREIA", "INSPEC")):
            return ("NO", "CAIXA_PLUVIAL")
        return ("PONTO", "Condutor Vertical Águas Pluviais (AP)")
    if any(k in tu for k in ("BOILER", "AQUECEDOR", "SOLAR")):
        return ("NO", "AQUECEDOR")
    if any(k in tu for k in ("FOSSA", "REDE PUBLICA", "COLETOR PUBLICO")):
        return ("NO", "REDE_PUBLICA")

    eh_aq = any(k in tu for k in ("QUENTE", "PPR", "CPVC")) or "AQ" in palavras
    eh_esg = any(k in tu for k in ("ESGOTO", "SANIT", "DESCARGA")) or "ESG" in palavras

    if any(k in tu for k in ("SUBIDA", "RECALQUE", "COLUNA SUBIDA")):
        return ("NO", "SUBIDA_AQ" if eh_aq else "SUBIDA_AF")
    if any(k in tu for k in ("TUBO QUEDA", "TUBO DE QUEDA", "DESCIDA", "COLUNA", "PRUMADA")) or "TQ" in palavras:
        if eh_esg or "TQ" in palavras:
            return ("NO", "TUBO_QUEDA_ESG")
        return ("NO", "COLUNA_AQ" if eh_aq else "COLUNA_AF")
    if any(k in palavras for k in ("TE", "TEE", "JUNCAO")) or any(k in tu for k in ("DERIVAC", "CONEXAO TE", "REGISTRO GAVETA", "JOELHO", "CURVA")):
        if eh_esg or "JUNCAO" in palavras:
            return ("NO", "CONEXAO_ESG")
        return ("NO", "CONEXAO_AQ" if eh_aq else "CONEXAO_AF")

    if _match_kw_lista(tu, f.get("ralo_sifonado", "RALO SIF, CX SIF, CAIXA SIF, SIFONAD, RS, CS")):
        return ("PONTO", "Ralo Sifonado (Caixa Sifonada 150mm)")
    if _match_kw_lista(tu, f.get("ralo_seco", "RALO SECO, RALO LINEAR, RALO BOX, GRELHA, RALO")):
        return ("PONTO", "Ralo Seco / Ralo Linear (Box)")
    if "DRENO" in tu and not any(k in tu for k in ("CHUV", "PIA", "VASO", "BACIA", "TANQUE")):
        return ("PONTO", "Ralo Seco / Ralo Linear (Box)")
    if "RAMAL" in tu and "DESCARGA" in tu:
        if any(k in tu for k in ("BACIA", "VASO", "100")):
            return ("PONTO", "Ramal de Descarga — Bacia Sanitária (DN 100mm)")
        if any(k in tu for k in ("PIA", "TANQUE", "50")):
            return ("PONTO", "Ramal de Descarga — Ralo de Pia / Tanque (DN 50mm)")
        return ("PONTO", "Ramal de Descarga — Lavatório / Ralo Seco (DN 40mm)")

    if any(k in tu for k in ("VALVULA DESCARGA", "HYDRA")):
        return ("PONTO", "Bacia Sanitária c/ Válvula de Descarga")
    if any(k in tu for k in ("VASO", "BACIA", "WC", "SANITAR")):
        return ("PONTO", "Caixa de Bacia Sanitária (Caixa Acoplada)")
    if "HIGIEN" in tu or "DH" in palavras:
        return ("PONTO", "Ducha Higiênica")
    if any(k in tu for k in ("HIDROMASS", "BANHEIR", "SPA", "JACUZZI")):
        return ("PONTO", "Banheira de Hidromassagem")
    if "MULTIJATO" in tu:
        return ("PONTO", "Chuveiro Multijato / Spa (Alto Padrão)")
    if "CHUVEIRO ELETR" in tu:
        return ("PONTO", "Chuveiro Elétrico (Só Água Fria)")
    if any(k in tu for k in ("CHUV", "DUCHA", "BOX")):
        return ("PONTO", "Chuveiro (Misturador AF + AQ)")
    if any(k in tu for k in ("LAVA LOUCA", "LOUCA", "MLL")):
        return ("PONTO", "Máquina de Lavar Louça")
    if any(k in tu for k in ("LAVAR ROUPA", "MAQ", "LAVADORA", "MLR")):
        return ("PONTO", "Máquina de Lavar Roupa")
    if any(k in tu for k in ("FILTRO", "PURIFIC", "BEBEDOURO")):
        return ("PONTO", "Filtro de Água / Purificador")
    if any(k in tu for k in ("GELADEIR", "SIDE BY SIDE", "FRIGOBAR")):
        return ("PONTO", "Água para Geladeira (Side-by-Side)")
    if "TANQUE" in tu:
        return ("PONTO", "Torneira de Tanque")
    if any(k in tu for k in ("JARDIM", "QUINTAL", "EXTERNA", "TORNEIRA EXT")):
        return ("PONTO", "Torneira de Jardim")
    if any(k in tu for k in ("PIA", "COZINH", "GOURMET", "CUBA COZ")):
        return ("PONTO", "Torneira de Cozinha")
    if eh_aq:
        return ("PONTO", "Chuveiro (Misturador AF + AQ)")
    return ("PONTO", "Torneira de Banheiro (Lavatório)")


def _coletar_inserts_recursivo(doc, ent, escala: float, prof: int = 0) -> list[tuple[str, str, float, float, float]]:
    out = []
    if ent.dxftype() != "INSERT":
        return out
    try:
        ins = ent.dxf.insert
        px, py = float(ins.x) * escala, float(ins.y) * escala
        rot = float(getattr(ent.dxf, "rotation", 0.0) or 0.0)
        ly = str(getattr(ent.dxf, "layer", "") or "")
        bname = _extrair_nome_real_bloco_dxf(doc, ent)
        out.append((bname, ly, px, py, rot))
    except Exception:
        return out

    if prof < 2:
        try:
            for ve in ent.virtual_entities():
                if ve.dxftype() == "INSERT":
                    out.extend(_coletar_inserts_recursivo(doc, ve, escala, prof=prof + 1))
        except Exception:
            pass
    return out


def extrair_hidraulica_completa_dxf(
    dxf_bytes: bytes,
    layers_hidro: list[str],
    cfg_global: dict | None = None,
    escala: float = 1.0,
    ambientes: list[dict] | None = None,
) -> tuple[list[dict], list[dict]]:
    if not dxf_bytes or _mel_dxf is None:
        return [], []
    ch = obter_cfg_hidraulica(cfg_global or {})
    filtros = ch.get("filtros_dxf", {})
    alvo_norm = {_norm(ly) for ly in (layers_hidro or []) if ly}

    doc = _mel_dxf._ler_dxf_resiliente(dxf_bytes)
    if doc is None:
        return [], []

    from shapely.geometry import Point, Polygon
    amb_polys = []
    for a in ambientes or []:
        if len(a.get("poligono", [])) >= 4:
            try:
                amb_polys.append((a["nome"], Polygon(a["poligono"]).buffer(0.22)))
            except Exception:
                pass

    z_piso = float((cfg_global or {}).get("nivel_piso_base", 0.0))
    z_laje = float((cfg_global or {}).get("nivel_laje_sup", 2.90))
    esp_ls = float((cfg_global or {}).get("espessura_laje_sup", 0.12)) if (cfg_global or {}).get("tem_laje_sup", True) else 0.0
    z_topo = z_laje + esp_ls
    usa_aq = bool(ch.get("usar_aquecimento", True))

    nos_out: list[dict] = []
    pts_out: list[dict] = []
    cont_no: dict[str, int] = {}
    idx_pt = 1

    textos_hidro: list[tuple[float, float, str, str]] = []
    for ent in doc.modelspace():
        et = ent.dxftype()
        if et in ("TEXT", "MTEXT"):
            try:
                raw_t = ent.dxf.text if et == "TEXT" else ent.plain_text()
                ins = ent.dxf.insert
                tx, ty = float(ins.x) * escala, float(ins.y) * escala
                ly_t = str(getattr(ent.dxf, "layer", "") or "")
                tu = _norm(raw_t)
                if tu and len(tu) <= 60 and any(
                    k in tu for k in (
                        "RESERV", "CAIXA", "DAGUA", "AGUA", "GORDUR", "INSPEC", "PLUV", "AREIA",
                        "RALO", "SIFON", "SUBID", "QUEDA", "BOILER", "AQUEC", "RAMAL", "DREN",
                        "CXG", "CXI", "CXAP", "BACIA", "VASO", "CHUV", "PIA", "TANQUE", "CISTERNA",
                    )
                ):
                    textos_hidro.append((tx, ty, raw_t.strip(), ly_t))
            except Exception:
                pass

    def _texto_proximo(px: float, py: float, raio: float = 1.40) -> str:
        melhor_d = raio
        melhor_t = ""
        for tx, ty, tr, _ in textos_hidro:
            d = math.hypot(px - tx, py - ty)
            if d < melhor_d:
                melhor_d = d
                melhor_t = tr
        return melhor_t

    def _amb_no_ponto(px: float, py: float) -> str:
        pt_sh = Point(px, py)
        for an, ap in amb_polys:
            if ap.contains(pt_sh):
                return an
        return ""

    def _registrar(cat: str, sub: str, px: float, py: float, rot: float, origem_lbl: str):
        nonlocal idx_pt
        amb_n = _amb_no_ponto(px, py)
        if cat == "NO":
            if any(n["tipo"] == sub and math.hypot(n["cx"] - px, n["cy"] - py) < 0.35 for n in nos_out):
                return
            cont_no[sub] = cont_no.get(sub, 0) + 1
            nos_out.append(
                criar_no_hidro(
                    tipo=sub, idx=cont_no[sub], cx=px, cy=py, ambiente=amb_n,
                    nome=f"{CATALOGO_NOS_HIDRO[sub]['nome_padrao']} ({origem_lbl[:18]})" if origem_lbl else "",
                    rotacao_graus=rot, z_laje_sup=z_topo, z_piso_base=z_piso,
                )
            )
        else:
            if any(p["peca"] == sub and math.hypot(p["cx"] - px, p["cy"] - py) < 0.22 for p in pts_out):
                return
            pts_out.append(
                criar_ponto_hidro(
                    peca=sub, idx=idx_pt, cx=px, cy=py, ambiente=amb_n,
                    rotacao_graus=rot, usar_aq_override=None if usa_aq else False,
                )
            )
            idx_pt += 1

    chaves_auto = ("reservatorio", "caixa_pluvial", "caixa_inspecao", "caixa_gordura", "ralo_sifonado", "ralo_seco", "subida_queda")

    for ent in doc.modelspace():
        et = ent.dxftype()
        ly_raw = str(getattr(ent.dxf, "layer", "") or "")
        ly_n = _norm(ly_raw)
        esta_na_layer = (ly_n in alvo_norm) if alvo_norm else False

        if et == "INSERT":
            for bname, ly_i, px, py, rot in _coletar_inserts_recursivo(doc, ent, escala, prof=0):
                ly_in = _norm(ly_i)
                na_ly_i = (ly_in in alvo_norm) if alvo_norm else False
                bn_u = _norm(bname)
                comb_u = f"{bn_u} {ly_in}".strip()
                eh_match_auto = any(_match_kw_lista(comb_u, filtros.get(k, "")) for k in chaves_auto)
                if not na_ly_i and not eh_match_auto:
                    continue
                tp = _texto_proximo(px, py, raio=1.25) if bname.startswith("*U") else ""
                cat, sub = _classificar_entidade_hidro_dxf(bname, ly_i, filtros, texto_prox=tp)
                _registrar(cat, sub, px, py, rot, bname)

        elif et == "CIRCLE":
            try:
                cen = ent.dxf.center
                r = float(ent.dxf.radius) * escala
                if not (0.015 <= r <= 2.20):
                    continue
                px, py = float(cen.x) * escala, float(cen.y) * escala
            except Exception:
                continue
            tp = _texto_proximo(px, py, raio=1.40)
            comb_c = _norm(f"{ly_raw} {tp}")
            eh_match_auto = any(_match_kw_lista(comb_c, filtros.get(k, "")) for k in ("reservatorio", "caixa_pluvial", "caixa_inspecao", "caixa_gordura", "ralo_sifonado", "ralo_seco"))
            if not esta_na_layer and not eh_match_auto:
                continue
            cat, sub = _classificar_entidade_hidro_dxf(tp or ly_raw, ly_raw, filtros, texto_prox=tp)
            _registrar(cat, sub, px, py, 0.0, tp or ly_raw)

        elif et in ("LWPOLYLINE", "POLYLINE"):
            try:
                if et == "LWPOLYLINE":
                    pts_lw = [(float(p[0]) * escala, float(p[1]) * escala) for p in ent.get_points("xy")]
                    fechada = bool(getattr(ent, "closed", False)) or (len(pts_lw) >= 4 and math.hypot(pts_lw[0][0] - pts_lw[-1][0], pts_lw[0][1] - pts_lw[-1][1]) < 0.08)
                else:
                    pts_lw = [(float(v.dxf.location.x) * escala, float(v.dxf.location.y) * escala) for v in ent.vertices]
                    fechada = bool(getattr(ent, "is_closed", False)) or (len(pts_lw) >= 4 and math.hypot(pts_lw[0][0] - pts_lw[-1][0], pts_lw[0][1] - pts_lw[-1][1]) < 0.08)
                if len(pts_lw) < 3 or not fechada:
                    continue
                xs, ys = [p[0] for p in pts_lw], [p[1] for p in pts_lw]
                w, h = max(xs) - min(xs), max(ys) - min(ys)
                if not (0.08 <= max(w, h) <= 3.80):
                    continue
                px, py = 0.5 * (min(xs) + max(xs)), 0.5 * (min(ys) + max(ys))
            except Exception:
                continue
            tp = _texto_proximo(px, py, raio=1.40)
            comb_p = _norm(f"{ly_raw} {tp}")
            eh_match_auto = any(_match_kw_lista(comb_p, filtros.get(k, "")) for k in ("reservatorio", "caixa_pluvial", "caixa_inspecao", "caixa_gordura", "ralo_sifonado", "ralo_seco"))
            if not esta_na_layer and not eh_match_auto:
                continue
            cat, sub = _classificar_entidade_hidro_dxf(tp or ly_raw, ly_raw, filtros, texto_prox=tp)
            _registrar(cat, sub, px, py, 0.0, tp or ly_raw)

    for tx, ty, tr, ly_t in textos_hidro:
        tn = _norm(tr)
        if any(
            _match_kw_lista(tn, filtros.get(k, ""))
            for k in ("reservatorio", "caixa_pluvial", "caixa_inspecao", "caixa_gordura", "ralo_sifonado", "ralo_seco")
        ):
            cat, sub = _classificar_entidade_hidro_dxf(tr, ly_t, filtros)
            if cat == "NO":
                if not any(n["tipo"] == sub and math.hypot(n["cx"] - tx, n["cy"] - ty) < 1.20 for n in nos_out):
                    _registrar(cat, sub, tx, ty, 0.0, tr)
            elif sub in ("Ralo Sifonado (Caixa Sifonada 150mm)", "Ralo Seco / Ralo Linear (Box)"):
                if not any(p["peca"] == sub and math.hypot(p["cx"] - tx, p["cy"] - ty) < 0.85 for p in pts_out):
                    _registrar(cat, sub, tx, ty, 0.0, tr)

    return nos_out, pts_out


def inspecionar_blocos_hidraulicos_dxf(
    dxf_bytes: bytes,
    layers_hidro: list[str],
    cfg_global: dict | None = None,
    escala: float = 1.0,
) -> list[dict]:
    if not dxf_bytes or _mel_dxf is None:
        return []
    ch = obter_cfg_hidraulica(cfg_global or {})
    filtros = ch.get("filtros_dxf", {})
    alvo_norm = {_norm(ly) for ly in (layers_hidro or []) if ly}
    doc = _mel_dxf._ler_dxf_resiliente(dxf_bytes)
    if doc is None:
        return []

    cont: dict[tuple[str, str, str], int] = {}
    for ent in doc.modelspace():
        et = ent.dxftype()
        ly_raw = str(getattr(ent.dxf, "layer", "") or "")
        ly_n = _norm(ly_raw)
        if et == "INSERT":
            bname = _extrair_nome_real_bloco_dxf(doc, ent)
            comb = _norm(f"{bname} {ly_raw}")
            eh_rel = (ly_n in alvo_norm) or any(
                _match_kw_lista(comb, filtros.get(k, ""))
                for k in ("reservatorio", "caixa_pluvial", "caixa_inspecao", "caixa_gordura", "ralo_sifonado", "ralo_seco")
            )
            if eh_rel:
                k = (ly_raw, "INSERT", bname)
                cont[k] = cont.get(k, 0) + 1
        elif ly_n in alvo_norm and et in ("CIRCLE", "LWPOLYLINE", "POLYLINE", "LINE", "TEXT", "MTEXT"):
            k = (ly_raw, et, f"({et})")
            cont[k] = cont.get(k, 0) + 1

    rows = []
    for (ly_r, tipo_e, nome_e), qtd in sorted(cont.items(), key=lambda x: (-x[1], x[0][0])):
        cat, sub = _classificar_entidade_hidro_dxf(nome_e, ly_r, filtros)
        rows.append({"Layer DXF": ly_r, "Entidade": tipo_e, "Bloco / Nome Resolvido": nome_e, "Qtd": qtd, "Classificação Auto": f"{cat}: {sub}"})
    return rows


def extrair_pontos_hidro_dxf(
    dxf_bytes: bytes,
    layers_hidro: list[str],
    escala: float = 1.0,
    ambientes: list[dict] | None = None,
) -> list[dict]:
    _, pts = extrair_hidraulica_completa_dxf(dxf_bytes, layers_hidro, cfg_global={}, escala=escala, ambientes=ambientes)
    return pts


def mesclar_hidraulica_extraida_no_projeto(dados: dict, cfg_global: dict, nos_ext: list[dict], pts_ext: list[dict]) -> str:
    nos_atuais, _ = garantir_estrutura_hidraulica(dados, cfg_global)
    atualizados = 0
    adicionados_n = 0
    for ne in nos_ext:
        existente = next((n for n in nos_atuais if n["tipo"] == ne["tipo"] and not n.get("_matched_dxf")), None)
        if existente is not None:
            existente["cx"] = ne["cx"]
            existente["cy"] = ne["cy"]
            if ne.get("ambiente"):
                existente["ambiente"] = ne["ambiente"]
            existente["_matched_dxf"] = True
            atualizados += 1
        else:
            cnt = sum(1 for n in nos_atuais if n["tipo"] == ne["tipo"]) + 1
            ne["id"] = f"{_prefixo_no(ne['tipo'])}{cnt:02d}"
            nos_atuais.append(ne)
            adicionados_n += 1
    for n in nos_atuais:
        n.pop("_matched_dxf", None)

    if pts_ext:
        dados["hidro_pontos"] = pts_ext

    return f"DXF Hidráulico lido: {atualizados} nó(s) reposicionado(s), {adicionados_n} nó(s) novo(s) e {len(pts_ext)} ponto(s)/ralo(s) detectado(s)!"


def sugerir_kit_hidrossanitario_automatico(dados: dict, cfg_global: dict) -> str:
    ch = obter_cfg_hidraulica(cfg_global)
    usa_aq_proj = bool(ch.get("usar_aquecimento", True))
    z_piso = float(cfg_global.get("nivel_piso_base", 0.0))
    z_laje = float(cfg_global.get("nivel_laje_sup", 2.90))
    esp_ls = float(cfg_global.get("espessura_laje_sup", 0.12)) if cfg_global.get("tem_laje_sup", True) else 0.0
    z_topo = z_laje + esp_ls

    nos, _ = garantir_estrutura_hidraulica(dados, cfg_global)
    novos_pts = []
    idx_p = 1
    idx_col_af = 1
    colunas_criadas = [n for n in nos if n["tipo"] == "COLUNA_AF"]
    aq_no = next((n for n in nos if n["tipo"] == "AQUECEDOR"), None)
    cxg_no = next((n for n in nos if n["tipo"] == "CAIXA_GORDURA"), None)
    cxi_no = next((n for n in nos if n["tipo"] == "CAIXA_INSPECAO"), None)
    cxap_no = next((n for n in nos if n["tipo"] == "CAIXA_PLUVIAL"), None)

    for amb in dados.get("ambientes", []):
        an = amb["nome"]
        au = _norm(an)
        bx0, by0, bx1, by1 = amb["bounds"]
        w, h = max(0.8, bx1 - bx0), max(0.8, by1 - by0)
        cx, cy = float(amb["cx"]), float(amb["cy"])

        eh_banh = any(k in au for k in ("BANH", "WC", "SUIT")) and "QUARTO" not in au
        eh_lavabo = "LAVAB" in au
        eh_coz = any(k in au for k in ("COZINH", "GOURMET", "COPA"))
        eh_lavand = any(k in au for k in ("LAVAND", "SERVIC"))

        if not (eh_banh or eh_lavabo or eh_coz or eh_lavand):
            continue

        if idx_col_af == 1 and colunas_criadas:
            colunas_criadas[0]["cx"] = round(bx0 + 0.15, 4)
            colunas_criadas[0]["cy"] = round(by1 - 0.15, 4)
            colunas_criadas[0]["ambiente"] = an
        else:
            col_af_novo = f"AF{idx_col_af:02d}"
            if not any(n["id"] == col_af_novo for n in nos):
                nos.append(criar_no_hidro("COLUNA_AF", idx=idx_col_af, cx=bx0 + 0.15, cy=by1 - 0.15, ambiente=an, z_laje_sup=z_topo, z_piso_base=z_piso))
        idx_col_af += 1

        # Sem ligações automáticas por padrão: o usuário conecta manualmente na sequência desejada
        col_af_id = ""
        aq_id = ""
        cxi_id = ""
        cxg_id = ""

        if eh_banh or eh_lavabo:
            novos_pts.append(criar_ponto_hidro("Caixa de Bacia Sanitária (Caixa Acoplada)", idx=idx_p, cx=bx0 + 0.35 * w, cy=by1 - 0.32, ambiente=an, coluna_af=col_af_id, destino_esg=cxi_id))
            idx_p += 1
            novos_pts.append(criar_ponto_hidro("Ducha Higiênica", idx=idx_p, cx=bx0 + 0.25 * w, cy=by1 - 0.22, ambiente=an, coluna_af=col_af_id, coluna_aq=aq_id, usar_aq_override=False))
            idx_p += 1
            novos_pts.append(criar_ponto_hidro("Torneira de Banheiro (Lavatório)", idx=idx_p, cx=bx0 + 0.72 * w, cy=by1 - 0.26, ambiente=an, coluna_af=col_af_id, coluna_aq=aq_id, destino_esg=cxi_id, usar_aq_override=usa_aq_proj))
            idx_p += 1
            novos_pts.append(criar_ponto_hidro("Ralo Sifonado (Caixa Sifonada 150mm)", idx=idx_p, cx=cx, cy=cy, ambiente=an, destino_esg=cxi_id))
            idx_p += 1
            if eh_banh:
                pc_ch = "Chuveiro (Misturador AF + AQ)" if usa_aq_proj else "Chuveiro Elétrico (Só Água Fria)"
                novos_pts.append(criar_ponto_hidro(pc_ch, idx=idx_p, cx=bx0 + 0.22 * w, cy=by0 + 0.28 * h, ambiente=an, coluna_af=col_af_id, coluna_aq=aq_id, destino_esg=cxi_id, usar_aq_override=usa_aq_proj))
                idx_p += 1
                novos_pts.append(criar_ponto_hidro("Ralo Seco / Ralo Linear (Box)", idx=idx_p, cx=bx0 + 0.32 * w, cy=by0 + 0.22 * h, ambiente=an, destino_esg=cxi_id))
                idx_p += 1

        elif eh_coz:
            novos_pts.append(criar_ponto_hidro("Torneira de Cozinha", idx=idx_p, cx=cx, cy=by1 - 0.30, ambiente=an, coluna_af=col_af_id, coluna_aq=aq_id, destino_esg=cxg_id, usar_aq_override=usa_aq_proj))
            idx_p += 1
            novos_pts.append(criar_ponto_hidro("Filtro de Água / Purificador", idx=idx_p, cx=cx + 0.35, cy=by1 - 0.25, ambiente=an, coluna_af=col_af_id))
            idx_p += 1
            novos_pts.append(criar_ponto_hidro("Água para Geladeira (Side-by-Side)", idx=idx_p, cx=bx1 - 0.35, cy=by1 - 0.30, ambiente=an, coluna_af=col_af_id))
            idx_p += 1
            novos_pts.append(criar_ponto_hidro("Máquina de Lavar Louça", idx=idx_p, cx=cx - 0.65, cy=by1 - 0.32, ambiente=an, coluna_af=col_af_id, destino_esg=cxg_id))
            idx_p += 1

        elif eh_lavand:
            novos_pts.append(criar_ponto_hidro("Torneira de Tanque", idx=idx_p, cx=bx0 + 0.35 * w, cy=by1 - 0.30, ambiente=an, coluna_af=col_af_id, destino_esg=cxi_id))
            idx_p += 1
            novos_pts.append(criar_ponto_hidro("Máquina de Lavar Roupa", idx=idx_p, cx=bx0 + 0.72 * w, cy=by1 - 0.32, ambiente=an, coluna_af=col_af_id, destino_esg=cxi_id))
            idx_p += 1
            novos_pts.append(criar_ponto_hidro("Ralo Sifonado (Caixa Sifonada 150mm)", idx=idx_p, cx=cx, cy=cy, ambiente=an, destino_esg=cxi_id))
            idx_p += 1

    cxap_id = ""
    for tel in dados.get("telhados", []):
        if not tel.get("ativo", True) or tel.get("num_aguas") == "Sem Telhado":
            continue
        tb = tel.get("bounds") or dados.get("bounds_gerais") or [0, 0, 8, 6]
        novos_pts.append(criar_ponto_hidro("Condutor Vertical Águas Pluviais (AP)", idx=idx_p, cx=tb[2] + 0.08, cy=tb[1] + 0.08, ambiente=f"Cobertura ({tel.get('nome', tel['id'])})", destino_ap=cxap_id))
        idx_p += 1

    dados["hidro_pontos"] = novos_pts
    return f"Kit hidrossanitário gerado: {len(nos)} nós (Reservatório/Colunas/Caixas) e {len(novos_pts)} pontos sanitários/pluviais!"


def calcular_vazao_empirica_nbr5626_1998(soma_pesos: float, q_min_max_ls: float = 0.0) -> float:
    q_p = 0.30 * math.sqrt(max(0.0, float(soma_pesos)))
    return round(max(float(q_min_max_ls), q_p), 3)


def calcular_vazao_hunter_probabilistico_2020(itens_q_p: list[tuple[float, float]]) -> float:
    validos = [(float(q), max(0.02, min(0.50, float(p)))) for q, p in (itens_q_p or []) if float(q) > 0.0]
    if not validos:
        return 0.0
    if len(validos) == 1:
        return round(validos[0][0], 3)

    q_max_ind = max(q for q, _ in validos)
    q_soma = sum(q for q, _ in validos)
    mu = sum(q * p for q, p in validos)
    var = sum((q ** 2) * p * (1.0 - p) for q, p in validos)
    sigma = math.sqrt(max(0.0, var))
    q_hunter = min(q_soma, max(q_max_ind, mu + 2.326 * sigma))
    return round(q_hunter, 3)


def calcular_perda_unitaria_j_mca_m(vazao_ls: float, di_mm: float, equacao: str, eh_aq: bool = False) -> float:
    q_ls = max(0.001, float(vazao_ls))
    di = max(10.0, float(di_mm))
    if "Hazen" in str(equacao):
        c_hw = 150.0 if eh_aq else 140.0
        q_m3s = q_ls / 1000.0
        d_m = di / 1000.0
        return 10.643 * (q_m3s ** 1.852) * (c_hw ** -1.852) * (d_m ** -4.87)
    q_m3s = q_ls / 1000.0
    d_m = di / 1000.0
    j_fwh = 0.000859 * (q_m3s ** 1.75) * (d_m ** -4.75)
    return j_fwh * (0.90 if eh_aq else 1.0)


def _selecionar_tubo_por_vazao(vazao_ls: float, tabela_tubos: list, dn_min_mm: int = 20, dn_manual_mm: int = 0, equacao: str = "", eh_aq: bool = False) -> tuple[int, float, float, float, float]:
    q_m3s = max(0.0001, float(vazao_ls)) / 1000.0
    if dn_manual_mm and dn_manual_mm > 0:
        dn, di, pr = min(tabela_tubos, key=lambda t: abs(t[0] - dn_manual_mm))
        area = math.pi * ((di / 1000.0) ** 2) / 4.0
        vel = q_m3s / max(1e-8, area)
        j_u = calcular_perda_unitaria_j_mca_m(vazao_ls, di, equacao, eh_aq=eh_aq)
        return dn, di, round(vel, 2), round(j_u, 4), pr

    for dn, di, pr in tabela_tubos:
        if dn < dn_min_mm:
            continue
        area = math.pi * ((di / 1000.0) ** 2) / 4.0
        vel = q_m3s / max(1e-8, area)
        if vel <= 2.95:
            j_u = calcular_perda_unitaria_j_mca_m(vazao_ls, di, equacao, eh_aq=eh_aq)
            return dn, di, round(vel, 2), round(j_u, 4), pr

    dn, di, pr = tabela_tubos[-1]
    area = math.pi * ((di / 1000.0) ** 2) / 4.0
    vel = q_m3s / max(1e-8, area)
    j_u = calcular_perda_unitaria_j_mca_m(vazao_ls, di, equacao, eh_aq=eh_aq)
    return dn, di, round(vel, 2), round(j_u, 4), pr


def _dim_tubo_esg(soma_uhc: int, tem_bacia: bool, dn_min_mm: int = 40, dn_manual_mm: int = 0) -> tuple[int, float, float]:
    if dn_manual_mm and dn_manual_mm >= 40:
        dn, _, _, pr = min(TUBOS_ESG_PVC, key=lambda t: abs(t[0] - dn_manual_mm))
        return dn, (1.0 if dn >= 100 else 2.0), pr

    dn_base = 100 if tem_bacia else dn_min_mm
    for dn, max_1, max_2, pr in TUBOS_ESG_PVC:
        if dn < dn_base:
            continue
        decliv = 1.0 if dn >= 100 else 2.0
        lim = max_1 if decliv == 1.0 else max_2
        if soma_uhc <= lim:
            return dn, decliv, pr
    dn, _, _, pr = TUBOS_ESG_PVC[-1]
    return dn, 1.0, pr


def _dim_condutor_ap(vazao_l_min: float) -> tuple[int, float]:
    for dn, q_max, pr in CONDUTORES_AP_PVC:
        if vazao_l_min <= q_max:
            return dn, pr
    return CONDUTORES_AP_PVC[-1][0], CONDUTORES_AP_PVC[-1][2]


def _recomendar_reservatorio_l(vol_min_l: float) -> tuple[int, float]:
    for vol, pr in RESERVATORIOS_COMERCIAIS_L:
        if vol >= vol_min_l:
            return vol, pr
    v_ex = int(math.ceil(vol_min_l / 1000.0) * 1000)
    return v_ex, round(v_ex * 0.72, 2)


def _comprimento_polilinha_3d(pts: list[tuple[float, float, float]]) -> float:
    return sum(
        math.sqrt((pts[i + 1][0] - pts[i][0]) ** 2 + (pts[i + 1][1] - pts[i][1]) ** 2 + (pts[i + 1][2] - pts[i][2]) ** 2)
        for i in range(len(pts) - 1)
    )


def _contar_joelhos_polilinha_3d(pts: list[tuple[float, float, float]]) -> int:
    if len(pts) < 3:
        return 0
    cnt = 0
    for i in range(1, len(pts) - 1):
        v1 = (pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1], pts[i][2] - pts[i - 1][2])
        v2 = (pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1], pts[i + 1][2] - pts[i][2])
        n1 = math.sqrt(v1[0] ** 2 + v1[1] ** 2 + v1[2] ** 2)
        n2 = math.sqrt(v2[0] ** 2 + v2[1] ** 2 + v2[2] ** 2)
        if n1 > 0.02 and n2 > 0.02:
            cos_a = max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1] + v1[2] * v2[2]) / (n1 * n2)))
            if math.degrees(math.acos(cos_a)) >= 30.0:
                cnt += 1
    return cnt


def analisar_sistema_hidrossanitario(dados: dict, cfg_global: dict) -> dict:
    ch = obter_cfg_hidraulica(cfg_global)
    usa_aq_cfg = bool(ch.get("usar_aquecimento", True))
    nos, pts = garantir_estrutura_hidraulica(dados, cfg_global)
    nos_ativos = [n for n in nos if _no_ativo_no_sistema(n, usa_aq_cfg)]
    pts_ativos = [p for p in pts if p.get("ativo", True)]
    mapa_nos = {n["id"]: n for n in nos_ativos}

    z_piso = float(cfg_global.get("nivel_piso_base", 0.0))
    z_laje = float(cfg_global.get("nivel_laje_sup", 2.90))
    esp_ls = float(cfg_global.get("espessura_laje_sup", 0.12)) if cfg_global.get("tem_laje_sup", True) else 0.0
    z_topo_laje = z_laje + esp_ls
    z_barrilete = z_topo_laje + float(ch.get("altura_barrilete_sobre_laje_m", 0.55))
    amb_por_nome = {a["nome"]: a for a in dados.get("ambientes", [])}

    usa_aq_global = bool(ch.get("usar_aquecimento", True))
    sys_aq_nome = str(ch.get("sistema_aquecimento", OPCOES_SISTEMA_AQUECIMENTO[0]))
    metodo_vazao = str(ch.get("metodo_vazao", OPCOES_METODO_VAZAO[0]))
    equacao_perda = str(ch.get("equacao_perda_carga", OPCOES_EQUACAO_PERDA[0]))

    t_fria = float(ch.get("temp_agua_fria_c", 20.0))
    t_quente = max(t_fria + 10.0, float(ch.get("temp_agua_quente_c", 60.0)))
    t_uso = min(t_quente - 2.0, max(t_fria + 2.0, float(ch.get("temp_uso_misturador_c", 40.0))))
    frac_aq_mist = round(max(0.20, min(0.85, (t_uso - t_fria) / max(1.0, t_quente - t_fria))), 2)
    frac_af_mist = round(1.0 - frac_aq_mist, 2)

    def _vazao_metodo(soma_pesos: float, itens_q_p: list[tuple[float, float]]) -> tuple[float, float, float]:
        q_max_ind = max([q for q, _ in itens_q_p], default=0.0)
        q_emp = calcular_vazao_empirica_nbr5626_1998(soma_pesos, q_min_max_ls=q_max_ind)
        q_hun = calcular_vazao_hunter_probabilistico_2020(itens_q_p)
        if "Hunter" in metodo_vazao and "Híbrido" not in metodo_vazao:
            return q_hun, q_emp, q_hun
        if "Híbrido" in metodo_vazao:
            return max(q_emp, q_hun), q_emp, q_hun
        return q_emp, q_emp, q_hun

    consumo_diario_l = float(ch["num_moradores"]) * float(ch["consumo_per_capita_l_dia"])
    vol_min_res = consumo_diario_l * float(ch["dias_reserva"])
    vol_com_res, preco_res = _recomendar_reservatorio_l(vol_min_res)
    res_no = next((n for n in nos_ativos if n["tipo"] == "RESERVATORIO"), nos_ativos[0] if nos_ativos else criar_no_hidro("RESERVATORIO", idx=1, z_laje_sup=z_topo_laje, z_piso_base=z_piso))
    z_res_fundo = float(res_no["z_inst"])
    z_res_na = z_res_fundo + 0.35

    rotas_3d = {"af": [], "aq": [], "esg": [], "ap": []}
    metros_af_dn: dict[int, float] = {}
    metros_aq_dn: dict[int, float] = {}
    metros_esg_dn: dict[int, float] = {}
    metros_ap_dn: dict[int, float] = {}
    cont_conexoes: dict[tuple[str, str, int], int] = {}

    def _add_con(rede: str, nome_con: str, dn: int, qtd: int = 1):
        if qtd <= 0:
            return
        k = (rede, nome_con, int(dn))
        cont_conexoes[k] = cont_conexoes.get(k, 0) + int(qtd)

    tabela_trechos: list[dict] = []
    checklist_pv: list[dict] = []
    idx_trecho = 1

    # Mapa unificado de TODOS os elementos ativos (Nós HDN + Pontos HDP) com suas cotas 3D
    mapa_pts = {p["id"]: p for p in pts_ativos}
    mapa_todos: dict[str, dict] = {}
    for n in nos_ativos:
        mapa_todos[n["id"]] = {
            "id": n["id"], "classe": "HDN", "obj": n,
            "cx": float(n["cx"]), "cy": float(n["cy"]),
            "z_af": float(n["z_inst"]), "z_aq": float(n["z_inst"]),
            "z_esg": float(n["z_inst"]), "z_ap": float(n["z_inst"]),
            "sistema": n["sistema"], "ambiente": n.get("ambiente", ""),
            "nome": n.get("nome", n["id"]), "tipo": n["tipo"],
            "dn_manual_mm": int(n.get("dn_manual_mm", 0) or 0),
            "tipo_conexao": n.get("tipo_conexao", "Joelho 90°"),
        }
    for p in pts_ativos:
        sp_p = CATALOGO_PECAS_HIDRO[p["peca"]]
        amb_p = amb_por_nome.get(p.get("ambiente", ""), {})
        z_ref_p = float(amb_p.get("nivel_piso", z_piso))
        z_af_p = z_ref_p + float(p["altura_m"])
        z_esg_p = z_ref_p + float(sp_p["h_esg_m"]) - (0.12 if float(sp_p["h_esg_m"]) <= 0.05 else 0.0)
        mapa_todos[p["id"]] = {
            "id": p["id"], "classe": "HDP", "obj": p,
            "cx": float(p["cx"]), "cy": float(p["cy"]),
            "z_af": z_af_p, "z_aq": z_af_p,
            "z_esg": z_esg_p, "z_ap": z_topo_laje if "Condutor" in p["peca"] else z_ref_p,
            "sistema": "ESG" if (p["usa_esg"] and not p["usa_af"]) else ("AP" if p["usa_ap"] else ("AQ" if (p["usa_aq"] and not p["usa_af"]) else "AF")),
            "ambiente": p.get("ambiente", ""),
            "nome": p["peca"], "tipo": "PONTO",
            "dn_manual_mm": int(p.get("dn_esg_manual_mm" if (p["usa_esg"] and not p["usa_af"]) else "dn_af_manual_mm", 0) or 0),
            "tipo_conexao": p.get("tipo_conexao_esg" if (p["usa_esg"] and not p["usa_af"]) else "tipo_conexao_af", "Joelho 90°"),
        }

    # Consolida TODAS as arestas (de Nós HDN, de Pontos HDP e de Ligações Manuais `hidro_ligacoes`)
    arestas_nos: list[tuple[str, str, str, str, int]] = []  # (orig, dest, sist, rotulo, dn_ov)
    pares_vistos: set[tuple[str, str, str]] = set()

    def _add_aresta(orig_id: str, dest_id: str, sist: str, rot: str, dn_ov: int = 0):
        o = str(orig_id or "").strip().upper()
        d = str(dest_id or "").strip().upper()
        s = str(sist or "AF").upper()
        if not o or not d or o == d or o not in mapa_todos or d not in mapa_todos:
            return
        if (s, o, d) in pares_vistos:
            return
        pares_vistos.add((s, o, d))
        arestas_nos.append((o, d, s, rot, int(dn_ov or 0)))

    # 1) Ligações explícitas em sequência (`hidro_ligacoes`) têm prioridade de DN
    for lg in dados.get("hidro_ligacoes", []):
        if not lg.get("ativo", True):
            continue
        _add_aresta(lg.get("origem", ""), lg.get("destino", ""), lg.get("rede", "ESG"), "Ligação Sequencial", int(lg.get("dn_mm", 0) or 0))

    # 2) Ligações dos Nós (`hidro_nos`: pai_id, jusante_id, jusante_2_id) — agora aceitam tanto HDN quanto HDP!
    for n in nos_ativos:
        nid = n["id"]
        sist = n["sistema"]
        dn_n = int(n.get("dn_manual_mm", 0) or 0)
        pid = n.get("pai_id", "")
        if pid:
            _add_aresta(pid, nid, sist, "Montante → Nó", dn_n)
        j1 = n.get("jusante_id", "")
        if j1:
            _add_aresta(nid, j1, sist, "Jusante 1 (Direta)", dn_n)
        j2 = n.get("jusante_2_id", "")
        if j2:
            _add_aresta(nid, j2, sist, "Jusante 2 (Saída Tê)", dn_n)

    # 3) Mapeia pontos por montante (AF/AQ) e por jusante (ESG/AP) — aceita HDN E HDP!
    pts_por_no_af: dict[str, list[dict]] = {}
    pts_por_no_aq: dict[str, list[dict]] = {}
    pts_por_dest_esg: dict[str, list[dict]] = {}
    pts_por_dest_ap: dict[str, list[dict]] = {}

    # Somente ligações EXPLICITAMENTE configuradas pelo usuário (zero ligações automáticas/fallback!)
    for p in pts_ativos:
        pid = p["id"]
        if p["usa_af"]:
            cid = str(p.get("coluna_af") or "").strip().upper()
            if cid and cid in mapa_todos and cid != pid:
                pts_por_no_af.setdefault(cid, []).append(p)
        if p["usa_aq"] and usa_aq_global:
            cid = str(p.get("coluna_aq") or "").strip().upper()
            if cid and cid in mapa_todos and cid != pid:
                pts_por_no_aq.setdefault(cid, []).append(p)
        if p["usa_esg"]:
            did = str(p.get("destino_esg") or "").strip().upper()
            if did and did in mapa_todos and did != pid:
                pts_por_dest_esg.setdefault(did, []).append(p)
                _add_aresta(pid, did, "ESG", "Ramal Descarga / Esgoto", int(p.get("dn_esg_manual_mm", 0) or 0))
        if p["usa_ap"]:
            did = str(p.get("destino_ap") or "").strip().upper()
            if did and did in mapa_todos and did != pid:
                pts_por_dest_ap.setdefault(did, []).append(p)
                _add_aresta(pid, did, "AP", "Condutor / Ramal AP", 0)

    filhos_por_no: dict[str, list[str]] = {}
    for orig, dest, sist, _, _ in arestas_nos:
        if sist in ("AF", "AQ"):
            filhos_por_no.setdefault(orig, []).append(dest)
    for col_id_k, lp_k in pts_por_no_af.items():
        for pk in lp_k:
            filhos_por_no.setdefault(col_id_k, []).append(pk["id"])

    def _coletar_pts_jusante(no_id: str, mapa_pts_local: dict, visitados=None) -> list[dict]:
        if visitados is None:
            visitados = set()
        if no_id in visitados:
            return []
        visitados.add(no_id)
        out = []
        if no_id in mapa_pts:
            out.append(mapa_pts[no_id])
        out.extend(mapa_pts_local.get(no_id, []))
        for f_id in filhos_por_no.get(no_id, []):
            out.extend(_coletar_pts_jusante(f_id, mapa_pts_local, visitados))
        # Deduplica por ID mantendo ordem
        vistos_p = set()
        unicos = []
        for x in out:
            if x["id"] not in vistos_p:
                vistos_p.add(x["id"])
                unicos.append(x)
        return unicos

    # 4. Trechos entre Nós / Ligações Sequenciais AF e AQ (exclui pares que já serão desenhados como sub-ramais terminais)
    pares_subramal_af = {(col_id, p["id"]) for col_id, lp in pts_por_no_af.items() for p in lp}
    pares_subramal_aq = {(col_id, p["id"]) for col_id, lp in pts_por_no_aq.items() for p in lp}

    perda_acum_no: dict[str, float] = {res_no["id"]: 0.0}
    for orig_id, dest_id, sist, rot_saida, dn_ov in arestas_nos:
        if sist == "AQ" and not usa_aq_global:
            continue
        if sist not in ("AF", "AQ"):
            continue
        if sist == "AF" and (orig_id, dest_id) in pares_subramal_af:
            continue
        if sist == "AQ" and (orig_id, dest_id) in pares_subramal_aq:
            continue

        e_o, e_d = mapa_todos[orig_id], mapa_todos[dest_id]
        eh_aq_tr = (sist == "AQ")
        pts_jus = _coletar_pts_jusante(dest_id, pts_por_no_aq if eh_aq_tr else pts_por_no_af)

        soma_p = 0.0
        itens_qp = []
        for pj in pts_jus:
            sp_j = CATALOGO_PECAS_HIDRO[pj["peca"]]
            eh_mist = bool(pj["usa_af"] and pj["usa_aq"] and usa_aq_global)
            fator_m = (frac_aq_mist if eh_aq_tr else frac_af_mist) if eh_mist else 1.0
            soma_p += float(sp_j["peso_aq"] if eh_aq_tr else sp_j["peso_af"]) * fator_m
            if float(sp_j["vazao_min_ls"]) > 0:
                itens_qp.append((float(sp_j["vazao_min_ls"]) * fator_m, float(sp_j["prob_hunter"])))

        if not itens_qp:
            soma_p = max(0.3, soma_p or 0.7)
            itens_qp = [(0.25, 0.12)]

        q_proj, q_emp, q_hun = _vazao_metodo(soma_p, itens_qp)
        tab_t = TUBOS_AQ_COMERCIAIS if eh_aq_tr else TUBOS_AF_PVC
        dn_min = 22 if eh_aq_tr else 25
        dn_man = dn_ov or int(e_d.get("dn_manual_mm", 0) or 0)
        dn, di, vel, j_u, _ = _selecionar_tubo_por_vazao(q_proj, tab_t, dn_min_mm=dn_min, dn_manual_mm=dn_man, equacao=equacao_perda, eh_aq=eh_aq_tr)

        zo = float(e_o["z_aq"] if eh_aq_tr else e_o["z_af"])
        zd = float(e_d["z_aq"] if eh_aq_tr else e_d["z_af"])
        z_pass = z_barrilete if (e_o["tipo"] == "RESERVATORIO" or e_d["tipo"] == "RESERVATORIO") else max(zo, zd)
        pts_seg = [
            (e_o["cx"], e_o["cy"], zo),
            (e_o["cx"], e_o["cy"], z_pass),
            (e_d["cx"], e_o["cy"], z_pass),
            (e_d["cx"], e_d["cy"], z_pass),
            (e_d["cx"], e_d["cy"], zd),
        ]
        l_real = _comprimento_polilinha_3d(pts_seg)
        n_curvas = _contar_joelhos_polilinha_3d(pts_seg)
        con_no = e_d.get("tipo_conexao") or "Joelho 90°"
        con_orig = "Tê 90° (Saída Lateral — 2 Jusantes)" if "Jusante 2" in rot_saida else (e_o.get("tipo_conexao") or "Tê 90° (Passagem Direta)")
        l_eq = obter_leq_conexao_m(con_orig, dn) + obter_leq_conexao_m(con_no, dn) + max(0, n_curvas - 1) * obter_leq_conexao_m("Joelho 90°", dn)
        l_tot = l_real + l_eq
        dh = j_u * l_tot
        dh_acum = perda_acum_no.get(orig_id, 0.0) + dh
        perda_acum_no[dest_id] = dh_acum

        p_est_mca = max(0.0, z_res_na - zd)
        p_din_mca = max(0.0, p_est_mca - dh_acum)
        st_tr = "✅ OK" if vel <= 3.0 else f"❌ Vel. {vel:.2f} m/s > 3,0"

        if eh_aq_tr:
            metros_aq_dn[dn] = metros_aq_dn.get(dn, 0.0) + l_real
            rotas_3d["aq"].append({"pts": pts_seg, "label": f"AQ {orig_id}→{dest_id} (DN {dn}mm | {rot_saida})", "dn": dn})
            _add_con("AQ", con_no, dn, 1)
            _add_con("AQ", "Joelho 90°", dn, max(0, n_curvas - 1))
        else:
            metros_af_dn[dn] = metros_af_dn.get(dn, 0.0) + l_real
            rotas_3d["af"].append({"pts": pts_seg, "label": f"AF {orig_id}→{dest_id} (DN {dn}mm | {rot_saida})", "dn": dn})
            _add_con("AF", con_no, dn, 1)
            _add_con("AF", "Joelho 90°", dn, max(0, n_curvas - 1))

        tabela_trechos.append(
            {
                "trecho": f"T{idx_trecho:02d}",
                "rede": sist,
                "ligacao": f"{orig_id} → {dest_id}",
                "tipo_ramal": rot_saida,
                "soma_pesos": round(soma_p, 2),
                "q_empirico_ls": q_emp,
                "q_hunter_ls": q_hun,
                "q_projeto_ls": q_proj,
                "q_min_norma_ls": round(max([q for q, _ in itens_qp], default=0.0), 3),
                "dn_mm": dn,
                "di_mm": di,
                "velocidade_ms": vel,
                "l_real_m": round(l_real, 2),
                "l_eq_m": round(l_eq, 2),
                "l_total_m": round(l_tot, 2),
                "j_mca_m": j_u,
                "perda_dh_mca": round(dh, 3),
                "p_estatica_mca": round(p_est_mca, 2),
                "p_dinamica_kpa": round(p_din_mca * 9.81, 1),
                "p_min_kpa": 10.0,
                "status": st_tr,
            }
        )
        idx_trecho += 1

    # 5. Água Fria (AF) — sub-ramais até cada ponto (montante pode ser HDN OU HDP!)
    tabela_af: list[dict] = []
    for col_id, lista_p in sorted(pts_por_no_af.items(), key=lambda x: _chave_nat(x[0])):
        col_el = mapa_todos[col_id]
        soma_p = 0.0
        itens_qp = []
        for p in lista_p:
            sp = CATALOGO_PECAS_HIDRO[p["peca"]]
            eh_mist = bool(p["usa_af"] and p["usa_aq"] and usa_aq_global)
            fm = frac_af_mist if eh_mist else 1.0
            soma_p += float(sp["peso_af"]) * fm
            if float(sp["vazao_min_ls"]) > 0:
                itens_qp.append((float(sp["vazao_min_ls"]) * fm, float(sp["prob_hunter"])))

        tem_valv = any("Válvula" in p["peca"] for p in lista_p)
        q_col, q_emp_c, q_hun_c = _vazao_metodo(soma_p, itens_qp or [(0.15, 0.10)])
        dn_c, di_c, vel_c, j_c, _ = _selecionar_tubo_por_vazao(
            q_col, TUBOS_AF_PVC, dn_min_mm=40 if tem_valv else 25,
            dn_manual_mm=int(col_el.get("dn_manual_mm", 0) or 0), equacao=equacao_perda, eh_aq=False,
        )

        p_din_min_col = 999.0
        vel_max_col = vel_c
        comp_col_tot = 0.0
        dh_base_col = perda_acum_no.get(col_id, 0.25)

        for p in lista_p:
            sp = CATALOGO_PECAS_HIDRO[p["peca"]]
            z_p = float(mapa_todos[p["id"]]["z_af"])
            z_ramal = float(col_el["z_af"])
            pts_ram = [
                (col_el["cx"], col_el["cy"], z_ramal),
                (float(p["cx"]), col_el["cy"], z_ramal),
                (float(p["cx"]), float(p["cy"]), z_ramal),
                (float(p["cx"]), float(p["cy"]), z_p),
            ]
            l_real_p = _comprimento_polilinha_3d(pts_ram)
            eh_mist = bool(p["usa_af"] and p["usa_aq"] and usa_aq_global)
            q_min_p = float(sp["vazao_min_ls"]) * (frac_af_mist if eh_mist else 1.0)
            dn_p, di_p, vel_p, j_p, _ = _selecionar_tubo_por_vazao(
                max(0.05, q_min_p), TUBOS_AF_PVC, dn_min_mm=max(20, int(sp["dn_af_mm"])),
                dn_manual_mm=int(p.get("dn_af_manual_mm", 0) or 0), equacao=equacao_perda, eh_aq=False,
            )
            con_p = p.get("tipo_conexao_af") or "Joelho 90° c/ Bucha Latão"
            n_j = _contar_joelhos_polilinha_3d(pts_ram)
            l_eq_p = obter_leq_conexao_m("Tê 90° (Saída Lateral — 2 Jusantes)", dn_p) + obter_leq_conexao_m(con_p, dn_p) + max(0, n_j - 1) * obter_leq_conexao_m("Joelho 90°", dn_p)
            if "Chuveiro" in p["peca"]:
                l_eq_p += obter_leq_conexao_m("Registro de Pressão", dn_p)
                _add_con("AF", "Registro de Pressão", dn_p, 1)
            dh_p = j_p * (l_real_p + l_eq_p)
            p_est_p = max(0.0, z_res_na - z_p)
            p_din_p = max(0.0, p_est_p - dh_base_col - dh_p)
            p_din_kpa = round(p_din_p * 9.81, 1)
            p_min_kpa = float(sp["pressao_min_kpa"])

            p_din_min_col = min(p_din_min_col, p_din_p)
            vel_max_col = max(vel_max_col, vel_p)
            comp_col_tot += l_real_p

            metros_af_dn[dn_p] = metros_af_dn.get(dn_p, 0.0) + l_real_p
            rotas_3d["af"].append({"pts": pts_ram, "label": f"AF {col_id}→{p['id']} ({p['peca']} | DN {dn_p}mm)", "dn": dn_p})
            _add_con("AF", con_p, dn_p, 1)
            _add_con("AF", "Tê 90° (Saída Lateral — 2 Jusantes)", dn_p, 1)
            _add_con("AF", "Joelho 90°", dn_p, max(0, n_j - 1))

            if p_din_kpa < p_min_kpa:
                st_p = f"⚠️ Pressão {p_din_kpa:.1f} < {p_min_kpa:.0f} kPa (Pressurizar/Elevar CX)"
            elif p_est_p > 40.0:
                st_p = f"⚠️ Estática {p_est_p:.1f} mca > 40 mca (Instalar VRP)"
            elif vel_p > 3.0:
                st_p = f"❌ Velocidade {vel_p:.2f} m/s > 3,0 m/s"
            else:
                st_p = "✅ Conforme (Pressão & Vel.)"

            tabela_trechos.append(
                {
                    "trecho": f"T{idx_trecho:02d}", "rede": "AF",
                    "ligacao": f"{col_id} → {p['id']} ({p['peca'][:20]})",
                    "tipo_ramal": f"Sub-ramal ({con_p[:18]})",
                    "soma_pesos": round(float(sp["peso_af"]) * (frac_af_mist if eh_mist else 1.0), 2),
                    "q_empirico_ls": round(q_min_p, 3), "q_hunter_ls": round(q_min_p, 3),
                    "q_projeto_ls": round(q_min_p, 3), "q_min_norma_ls": round(float(sp["vazao_min_ls"]), 3),
                    "dn_mm": dn_p, "di_mm": di_p, "velocidade_ms": vel_p,
                    "l_real_m": round(l_real_p, 2), "l_eq_m": round(l_eq_p, 2), "l_total_m": round(l_real_p + l_eq_p, 2),
                    "j_mca_m": j_p, "perda_dh_mca": round(dh_p, 3),
                    "p_estatica_mca": round(p_est_p, 2), "p_dinamica_kpa": p_din_kpa, "p_min_kpa": p_min_kpa, "status": st_p,
                }
            )
            idx_trecho += 1
            if float(sp["vazao_min_ls"]) > 0:
                checklist_pv.append(
                    {
                        "ponto": f"{p['id']} — {p['peca']}", "ambiente": p.get("ambiente") or "-", "rede": "AF",
                        "dn_mm": dn_p, "vazao_min_ls": round(float(sp["vazao_min_ls"]), 2), "velocidade_ms": vel_p,
                        "vel_ok": "✅ OK (≤3,0)" if vel_p <= 3.0 else "❌ >3,0 m/s",
                        "p_dinamica_kpa": p_din_kpa, "p_min_kpa": p_min_kpa,
                        "pressao_ok": "✅ OK" if (p_din_kpa >= p_min_kpa and p_est_p <= 40.0) else ("⚠️ VRP (>40 mca)" if p_est_p > 40.0 else "⚠️ Pressurizar"),
                    }
                )

        tabela_af.append(
            {
                "coluna_af": col_id, "ambientes": ", ".join(sorted({p["ambiente"] or "-" for p in lista_p})),
                "qtd_pontos": len(lista_p), "soma_pesos": round(soma_p, 2), "vazao_l_s": q_col,
                "vazao_empirica_ls": q_emp_c, "vazao_hunter_ls": q_hun_c, "dn_mm": f"{dn_c} mm",
                "velocidade_m_s": vel_max_col, "pressao_min_mca": round(p_din_min_col if p_din_min_col < 900 else 0.0, 2),
                "comprimento_m": round(comp_col_tot, 1),
                "status": "✅ Conforme" if (p_din_min_col >= 1.0 and vel_max_col <= 3.0) else "⚠️ Verificar Pressão/Vel.",
            }
        )

    # 6. Água Quente (AQ — NBR 7198 / Misturadores)
    tabela_aq: list[dict] = []
    vazao_aq_total_ls = 0.0
    if usa_aq_global:
        for col_id, lista_p in sorted(pts_por_no_aq.items(), key=lambda x: _chave_nat(x[0])):
            col_el = mapa_todos[col_id]
            soma_p = 0.0
            itens_qp = []
            for p in lista_p:
                sp = CATALOGO_PECAS_HIDRO[p["peca"]]
                eh_mist = bool(p["usa_af"] and p["usa_aq"])
                fm = frac_aq_mist if eh_mist else 1.0
                soma_p += float(sp["peso_aq"] or sp["peso_af"]) * fm
                if float(sp["vazao_min_ls"]) > 0:
                    itens_qp.append((float(sp["vazao_min_ls"]) * fm, float(sp["prob_hunter"])))

            q_aq, _, _ = _vazao_metodo(soma_p, itens_qp or [(0.15, 0.10)])
            vazao_aq_total_ls += q_aq
            dn_q, di_q, vel_q, j_q, _ = _selecionar_tubo_por_vazao(
                q_aq, TUBOS_AQ_COMERCIAIS, dn_min_mm=22,
                dn_manual_mm=int(col_el.get("dn_manual_mm", 0) or 0), equacao=equacao_perda, eh_aq=True,
            )
            dh_base_aq = perda_acum_no.get(col_id, 0.35)
            comp_aq = 0.0
            p_din_min_aq = 999.0

            for p in lista_p:
                sp = CATALOGO_PECAS_HIDRO[p["peca"]]
                z_p = float(mapa_todos[p["id"]]["z_aq"])
                z_r = float(col_el["z_aq"])
                pts_r = [
                    (col_el["cx"], col_el["cy"], z_r),
                    (float(p["cx"]), col_el["cy"], z_r),
                    (float(p["cx"]), float(p["cy"]), z_r),
                    (float(p["cx"]), float(p["cy"]), z_p),
                ]
                l_r = _comprimento_polilinha_3d(pts_r)
                comp_aq += l_r
                q_p_aq = float(sp["vazao_min_ls"]) * (frac_aq_mist if p["usa_af"] else 1.0)
                dn_p, di_p, vel_p, j_p, _ = _selecionar_tubo_por_vazao(
                    max(0.04, q_p_aq), TUBOS_AQ_COMERCIAIS, dn_min_mm=22,
                    dn_manual_mm=int(p.get("dn_aq_manual_mm", 0) or 0), equacao=equacao_perda, eh_aq=True,
                )
                con_p = p.get("tipo_conexao_aq") or "Joelho 90° c/ Bucha Latão"
                n_j = _contar_joelhos_polilinha_3d(pts_r)
                l_eq_p = obter_leq_conexao_m("Tê 90° (Saída Lateral — 2 Jusantes)", dn_p) + obter_leq_conexao_m(con_p, dn_p) + max(0, n_j - 1) * obter_leq_conexao_m("Joelho 90°", dn_p)
                dh_p = j_p * (l_r + l_eq_p)
                p_est_p = max(0.0, z_res_na - z_p)
                p_din_p = max(0.0, p_est_p - dh_base_aq - dh_p)
                p_din_kpa = round(p_din_p * 9.81, 1)
                p_min_kpa = float(sp["pressao_min_kpa"])
                p_din_min_aq = min(p_din_min_aq, p_din_p)

                metros_aq_dn[dn_p] = metros_aq_dn.get(dn_p, 0.0) + l_r
                rotas_3d["aq"].append({"pts": pts_r, "label": f"AQ {col_id}→{p['id']} ({p['peca']} | DN {dn_p}mm)", "dn": dn_p})
                _add_con("AQ", con_p, dn_p, 1)
                _add_con("AQ", "Tê 90° (Saída Lateral — 2 Jusantes)", dn_p, 1)
                _add_con("AQ", "Joelho 90°", dn_p, max(0, n_j - 1))

                tabela_trechos.append(
                    {
                        "trecho": f"T{idx_trecho:02d}", "rede": "AQ",
                        "ligacao": f"{col_id} → {p['id']} ({p['peca'][:20]})",
                        "tipo_ramal": f"Misturador {int(frac_aq_mist*100)}% AQ",
                        "soma_pesos": round(float(sp["peso_aq"] or sp["peso_af"]) * frac_aq_mist, 2),
                        "q_empirico_ls": round(q_p_aq, 3), "q_hunter_ls": round(q_p_aq, 3),
                        "q_projeto_ls": round(q_p_aq, 3), "q_min_norma_ls": round(q_p_aq, 3),
                        "dn_mm": dn_p, "di_mm": di_p, "velocidade_ms": vel_p,
                        "l_real_m": round(l_r, 2), "l_eq_m": round(l_eq_p, 2), "l_total_m": round(l_r + l_eq_p, 2),
                        "j_mca_m": j_p, "perda_dh_mca": round(dh_p, 3),
                        "p_estatica_mca": round(p_est_p, 2), "p_dinamica_kpa": p_din_kpa, "p_min_kpa": p_min_kpa,
                        "status": "✅ Conforme" if (p_din_kpa >= p_min_kpa and vel_p <= 3.0) else "⚠️ Pressão/Vel. AQ",
                    }
                )
                idx_trecho += 1
                if float(sp["vazao_min_ls"]) > 0:
                    checklist_pv.append(
                        {
                            "ponto": f"{p['id']} — {p['peca']}", "ambiente": p.get("ambiente") or "-", "rede": "AQ",
                            "dn_mm": dn_p, "vazao_min_ls": round(q_p_aq, 2), "velocidade_ms": vel_p,
                            "vel_ok": "✅ OK (≤3,0)" if vel_p <= 3.0 else "❌ >3,0 m/s",
                            "p_dinamica_kpa": p_din_kpa, "p_min_kpa": p_min_kpa,
                            "pressao_ok": "✅ OK" if p_din_kpa >= p_min_kpa else "⚠️ Pressurizar AQ",
                        }
                    )

            tabela_aq.append(
                {
                    "origem_aq": col_id, "sistema": sys_aq_nome, "material": ch["material_aq"],
                    "qtd_pontos": len(lista_p), "soma_pesos": round(soma_p, 2), "vazao_l_s": q_aq,
                    "fracao_mistura_aq": f"{int(frac_aq_mist * 100)}% ({t_quente:.0f}°C→{t_uso:.0f}°C)",
                    "dn_mm": f"{dn_q} mm", "velocidade_m_s": vel_q, "comprimento_m": round(comp_aq, 1),
                    "status": "✅ Conforme" if (vel_q <= 3.0 and p_din_min_aq >= 1.0) else "⚠️ Pressurizar/Ajustar DN",
                }
            )

    demanda_aq_l_dia = round(float(ch["num_moradores"]) * 50.0, 0) if usa_aq_global else 0.0
    vazao_aquecedor_lmin = round(max(15.0, vazao_aq_total_ls * 60.0), 1) if (usa_aq_global and vazao_aq_total_ls > 0) else 0.0
    vol_boiler_rec_l = next((v for v in (200, 300, 400, 500, 600, 800, 1000) if v >= demanda_aq_l_dia), 1000) if usa_aq_global else 0
    area_solar_m2 = round(max(2.0, demanda_aq_l_dia / 65.0), 1) if (usa_aq_global and "Solar" in sys_aq_nome) else 0.0
    pot_termica_kw = round(vazao_aq_total_ls * 4.186 * (t_quente - t_fria), 1) if usa_aq_global else 0.0

    # 7. Esgoto Sanitário (ESG — NBR 8160) em Grafo Universal (HDP → HDP → Conexão/Tê/Curva → Caixas → Rede Pública!)
    arestas_esg = [(o, d, rot, dnv) for o, d, s, rot, dnv in arestas_nos if s == "ESG"]
    entradas_esg_por_no: dict[str, list[str]] = {}
    for o_e, d_e, _, _ in arestas_esg:
        entradas_esg_por_no.setdefault(d_e, []).append(o_e)

    def _acumular_uhc_montante(el_id: str, visitados=None) -> tuple[int, bool, set[str], int]:
        """Percorre todo o ramo a montante de `el_id` acumulando UHC, bacia sanitária, ambientes e qtd de pontos."""
        if visitados is None:
            visitados = set()
        if el_id in visitados or el_id not in mapa_todos:
            return 0, False, set(), 0
        visitados.add(el_id)
        el = mapa_todos[el_id]
        uhc_tot = 0
        tem_bac = False
        ambs = set()
        qtd_pts = 0
        if el["ambiente"]:
            ambs.add(el["ambiente"])
        if el["classe"] == "HDP":
            sp_e = CATALOGO_PECAS_HIDRO[el["obj"]["peca"]]
            uhc_tot += int(sp_e["uhc"])
            if ("Bacia" in el["obj"]["peca"]) or (int(sp_e["dn_esg_mm"]) >= 100):
                tem_bac = True
            qtd_pts += 1
        for m_id in entradas_esg_por_no.get(el_id, []):
            u_m, b_m, a_m, q_m = _acumular_uhc_montante(m_id, visitados)
            uhc_tot += u_m
            tem_bac = tem_bac or b_m
            ambs.update(a_m)
            qtd_pts += q_m
        return uhc_tot, tem_bac, ambs, qtd_pts

    tabela_esg: list[dict] = []
    esg_por_destino: dict[str, dict] = {}

    for o_id, d_id, rot_e, dn_ov_e in arestas_esg:
        e_o, e_d = mapa_todos[o_id], mapa_todos[d_id]
        uhc_o, bac_o, ambs_o, q_o = _acumular_uhc_montante(o_id)
        dn_min_o = 75 if e_o["tipo"] == "CAIXA_GORDURA" else (100 if e_o["tipo"] in ("CAIXA_INSPECAO", "TUBO_QUEDA_ESG") else (int(CATALOGO_PECAS_HIDRO[e_o["obj"]["peca"]]["dn_esg_mm"]) if e_o["classe"] == "HDP" else 50))
        dn_man_o = dn_ov_e or int(e_o["obj"].get("dn_esg_manual_mm", 0) if e_o["classe"] == "HDP" else e_o["obj"].get("dn_manual_mm", 0) or 0)
        dn_seg, decliv_seg, _ = _dim_tubo_esg(max(1, uhc_o), tem_bacia=bac_o, dn_min_mm=max(40, dn_min_o), dn_manual_mm=dn_man_o)

        zo_e = float(e_o["z_esg"])
        zd_e = float(e_d["z_esg"])
        # Se ambos estiverem na mesma cota, aplica queda geométrica mínima visual pela declividade
        dist_xy_e = math.hypot(e_d["cx"] - e_o["cx"], e_d["cy"] - e_o["cy"])
        if abs(zo_e - zd_e) < 0.005 and dist_xy_e > 0.05:
            zd_e = round(zo_e - dist_xy_e * (decliv_seg / 100.0), 4)

        if e_o["classe"] == "HDP":
            z_piso_o = float(amb_por_nome.get(e_o["ambiente"], {}).get("nivel_piso", z_piso))
            pts_e = [(e_o["cx"], e_o["cy"], z_piso_o), (e_o["cx"], e_o["cy"], zo_e), (e_d["cx"], e_d["cy"], zd_e)]
        else:
            pts_e = [(e_o["cx"], e_o["cy"], zo_e), (e_d["cx"], e_d["cy"], zd_e)]

        comp_e = _comprimento_polilinha_3d(pts_e)
        metros_esg_dn[dn_seg] = metros_esg_dn.get(dn_seg, 0.0) + comp_e
        rotas_3d["esg"].append({"pts": pts_e, "label": f"ESG {o_id}→{d_id} (DN {dn_seg}mm | {uhc_o} UHC | i≥{decliv_seg:.0f}%)", "dn": dn_seg})

        con_o = e_o["obj"].get("tipo_conexao_esg") if e_o["classe"] == "HDP" else e_o["obj"].get("tipo_conexao")
        _add_con("ESG", con_o or "Joelho 45°", dn_seg, 1)
        if len(entradas_esg_por_no.get(d_id, [])) >= 2 or e_d["tipo"] in ("CONEXAO_ESG", "TUBO_QUEDA_ESG"):
            _add_con("ESG", e_d.get("tipo_conexao") or "Junção Y 45°", dn_seg, 1)

        agg = esg_por_destino.setdefault(d_id, {"uhc": 0, "bac": False, "ambs": set(), "qtd": 0, "comp": 0.0, "dn_max": 40})
        agg["uhc"] = max(agg["uhc"], _acumular_uhc_montante(d_id)[0])
        agg["bac"] = agg["bac"] or bac_o
        agg["ambs"].update(ambs_o)
        agg["qtd"] += max(1, q_o)
        agg["comp"] += comp_e
        agg["dn_max"] = max(agg["dn_max"], dn_seg)

    for d_id, agg in sorted(esg_por_destino.items(), key=lambda x: _chave_nat(x[0])):
        ed = mapa_todos[d_id]
        dn_f, decliv_f, _ = _dim_tubo_esg(agg["uhc"], tem_bacia=agg["bac"], dn_min_mm=agg["dn_max"])
        tabela_esg.append(
            {
                "destino_caixa": f"{d_id} ({ed['nome'][:24]})",
                "ambientes": ", ".join(sorted(agg["ambs"])) or "-",
                "qtd_pontos": agg["qtd"],
                "soma_uhc": agg["uhc"],
                "dn_subcoletor_mm": f"{dn_f} mm",
                "declividade_min_pct": f"{decliv_f:.0f}%",
                "comprimento_m": round(agg["comp"], 1),
                "status": "✅ Conforme (NBR 8160)",
            }
        )

    # 8. Águas Pluviais (AP — NBR 10844) em Grafo Universal
    tabela_ap: list[dict] = []
    area_cobertura_m2 = sum(float(t.get("area", 0.0)) for t in dados.get("telhados", []) if t.get("ativo", True) and t.get("num_aguas") != "Sem Telhado")
    if area_cobertura_m2 <= 0.1:
        area_cobertura_m2 = sum(float(a.get("area", 0.0)) for a in dados.get("ambientes", [])) * 1.15
    intens_chuva = float(ch.get("intensidade_chuva_mm_h", 150.0))
    vazao_ap_total_lmin = round((intens_chuva * area_cobertura_m2) / 60.0, 1)

    pts_ap_todos = [p for p in pts_ativos if p["usa_ap"]]
    n_cond_ap = max(1, len(pts_ap_todos))
    vazao_por_cond = round(vazao_ap_total_lmin / n_cond_ap, 1)
    dn_ap_rec, _ = _dim_condutor_ap(vazao_por_cond)

    arestas_ap = [(o, d, rot, dnv) for o, d, s, rot, dnv in arestas_nos if s == "AP"]
    ap_por_dest: dict[str, dict] = {}
    for o_id, d_id, _, dn_ov_a in arestas_ap:
        e_o, e_d = mapa_todos[o_id], mapa_todos[d_id]
        dn_a = dn_ov_a or dn_ap_rec
        pts_a = [(e_o["cx"], e_o["cy"], e_o["z_ap"]), (e_o["cx"], e_o["cy"], e_d["z_ap"]), (e_d["cx"], e_d["cy"], e_d["z_ap"])]
        comp_a = _comprimento_polilinha_3d(pts_a)
        metros_ap_dn[dn_a] = metros_ap_dn.get(dn_a, 0.0) + comp_a
        rotas_3d["ap"].append({"pts": pts_a, "label": f"AP {o_id}→{d_id} (DN {dn_a}mm)", "dn": dn_a})
        _add_con("AP", "Joelho 90°", dn_a, 2)
        agg_a = ap_por_dest.setdefault(d_id, {"qtd": 0, "comp": 0.0, "dn": dn_a})
        agg_a["qtd"] += 1
        agg_a["comp"] += comp_a
        agg_a["dn"] = max(agg_a["dn"], dn_a)

    for d_id, agg_a in sorted(ap_por_dest.items(), key=lambda x: _chave_nat(x[0])):
        tabela_ap.append(
            {
                "caixa_pluvial": d_id,
                "qtd_condutores": agg_a["qtd"],
                "area_contrib_m2": round(area_cobertura_m2 * (agg_a["qtd"] / max(1, len(arestas_ap))), 1),
                "vazao_l_min": round(vazao_por_cond * agg_a["qtd"], 1),
                "dn_condutor_mm": f"{agg_a['dn']} mm",
                "comprimento_m": round(agg_a["comp"], 1),
                "status": "✅ Conforme (NBR 10844)",
            }
        )

    checagem: list[dict] = []

    def _chk(item: str, norma: str, st_txt: str, det: str):
        checagem.append({"verificacao": item, "norma": norma, "status": st_txt, "detalhe": det})

    vol_cad = sum(int(n.get("volume_l", 0)) for n in nos_ativos if n["tipo"] == "RESERVATORIO")
    _chk(
        "Volume do Reservatório Superior (reserva mínima)",
        "ABNT NBR 5626",
        "✅ APROVADO" if vol_cad >= vol_min_res else "⚠️ ALERTA",
        f"Cadastrado: {vol_cad} L | Mínimo ({ch['num_moradores']} mor. × {ch['consumo_per_capita_l_dia']} L × {ch['dias_reserva']}d): {vol_min_res:.0f} L (Rec.: {vol_com_res} L).",
    )

    viol_vel = [t["trecho"] for t in tabela_trechos if float(t["velocidade_ms"]) > 3.0]
    _chk(
        "Velocidade máxima nas tubulações (≤ 3,0 m/s)",
        "ABNT NBR 5626 — Item 6.5.3",
        "✅ APROVADO" if not viol_vel else "❌ REPROVADO",
        "Todos os trechos AF/AQ operam com velocidade ≤ 3,0 m/s." if not viol_vel else f"Velocidade excessiva nos trechos: {', '.join(viol_vel)}. Aumente o DN.",
    )

    viol_pmin = [c["ponto"] for c in checklist_pv if "Pressurizar" in c["pressao_ok"]]
    _chk(
        "Pressão dinâmica mínima nos pontos de utilização (≥ 10–20 kPa)",
        "ABNT NBR 5626 — Tabela 2",
        "✅ APROVADO" if not viol_pmin else "⚠️ ALERTA",
        "Todos os pontos atendem à pressão mínima normativa." if not viol_pmin else f"Pressão insuficiente em: {', '.join(viol_pmin[:5])} — elevar reservatório ou usar pressurizador.",
    )

    viol_pmax = [c["ponto"] for c in checklist_pv if "VRP" in c["pressao_ok"]]
    _chk(
        "Pressão estática máxima admissível (≤ 400 kPa / 40 mca)",
        "ABNT NBR 5626 — Item 6.5.2",
        "✅ APROVADO" if not viol_pmax else "⚠️ ALERTA",
        "Pressão estática dentro do limite de 40 mca." if not viol_pmax else f"Instalar VRP nos trechos de: {', '.join(viol_pmax[:5])}.",
    )

    if usa_aq_global:
        _chk(
            f"Sistema de Água Quente ({sys_aq_nome}) — Misturadores ({int(frac_aq_mist*100)}% AQ)",
            "ABNT NBR 7198",
            "✅ APROVADO",
            f"Tubulação {ch['material_aq']} | Demanda: {demanda_aq_l_dia:.0f} L/dia | "
            + (f"Aquecedor ≥ {vazao_aquecedor_lmin:.0f} L/min ({pot_termica_kw:.1f} kW)" if "Gás" in sys_aq_nome else (f"Coletor Solar ≈ {area_solar_m2:.1f} m² + Reservatório {vol_boiler_rec_l} L" if "Solar" in sys_aq_nome else f"Boiler Rec.: {vol_boiler_rec_l} L")),
        )
    else:
        _chk(
            "Sistema de Água Quente desativado (somente AF / Chuveiro Elétrico)",
            "ABNT NBR 5626",
            "✅ APROVADO",
            "Opção de aquecimento central desativada — tubulações dimensionadas apenas para Água Fria.",
        )

    tem_pia_coz = any(CATALOGO_PECAS_HIDRO[p["peca"]]["vai_caixa_gordura"] for p in pts_ativos)
    tem_cxg = any(n["tipo"] == "CAIXA_GORDURA" for n in nos_ativos)
    _chk(
        "Caixa de Gordura para pias de cozinha e lava-louças",
        "ABNT NBR 8160 — Item 5.1.5",
        "✅ APROVADO" if (not tem_pia_coz or tem_cxg) else "❌ REPROVADO",
        "Caixa de Gordura conectada antes da Caixa de Inspeção." if (not tem_pia_coz or tem_cxg) else "Falta Caixa de Gordura para a pia da cozinha!",
    )

    tem_banh_pt = any(CATALOGO_PECAS_HIDRO[p["peca"]]["categoria"] == "Banheiro" for p in pts_ativos)
    tem_ralo_sif = any(CATALOGO_PECAS_HIDRO[p["peca"]]["eh_ralo_sifonado"] for p in pts_ativos)
    _chk(
        "Ralo Sifonado / Caixa Sifonada em banheiros (fecho hídrico ≥ 50 mm)",
        "ABNT NBR 8160 — Item 4.2.3",
        "✅ APROVADO" if (not tem_banh_pt or tem_ralo_sif) else "⚠️ ALERTA",
        "Ralo sifonado presente." if (not tem_banh_pt or tem_ralo_sif) else "Adicione Ralo Sifonado para desconexão de gases do esgoto primário.",
    )

    _chk(
        "Drenagem de Águas Pluviais da cobertura (AP independente do esgoto)",
        "ABNT NBR 10844",
        "✅ APROVADO" if (pts_ap_todos or area_cobertura_m2 < 5.0) else "⚠️ ALERTA",
        f"Área: {area_cobertura_m2:.1f} m² | I={intens_chuva:.0f} mm/h → Q={vazao_ap_total_lmin:.1f} L/min | {n_cond_ap} condutor(es) DN {dn_ap_rec} mm.",
    )

    insumos_orcamento: list[dict] = []
    bom_detalhado: list[dict] = []

    def _add_bom(disc: str, cat_item: str, mat: str, emb: str, un: str, qb: float, qc: float, pr: float, obs: str):
        sub = round(qc * pr, 2)
        bom_detalhado.append({"rede": disc, "categoria": cat_item, "item": mat, "dn_emb": emb, "unidade": un, "qtd_calculada": round(qb, 2), "qtd_comprar": round(qc, 2), "preco_unit": pr, "subtotal": sub, "obs": obs})
        insumos_orcamento.append({"disciplina": f"Hidráulica ({disc})", "material": mat, "dimensao_emb": emb, "unidade": un, "qtd_base": round(qb, 2), "qtd_comprar": round(qc, 2), "preco_unit": pr, "subtotal": sub, "obs": obs})

    _add_bom("AF", "Equipamento", f"Reservatório Superior Polietileno {vol_com_res} L", f"{vol_com_res} L", "un", 1.0, 1.0, preco_res, f"Mín. NBR 5626: {vol_min_res:.0f} L")
    if usa_aq_global:
        if "Gás" in sys_aq_nome:
            _add_bom("AQ", "Equipamento", f"Aquecedor de Passagem a Gás ({vazao_aquecedor_lmin:.0f} L/min)", f"{vazao_aquecedor_lmin:.0f} L/min", "un", 1.0, 1.0, PRECOS_EQUIP_HIDRO["aquecedor_gas_21l"], f"NBR 7198 ({pot_termica_kw:.1f} kW)")
        elif "Solar" in sys_aq_nome:
            n_placas = max(1, int(math.ceil(area_solar_m2 / 2.0)))
            _add_bom("AQ", "Equipamento", "Placa Coletora Solar Térmica (2,0 m²)", "2,0 m²", "un", n_placas, n_placas, PRECOS_EQUIP_HIDRO["placa_solar_2m2"], f"Área solar est.: {area_solar_m2:.1f} m²")
            _add_bom("AQ", "Equipamento", f"Reservatório Térmico / Boiler {vol_boiler_rec_l} L", f"{vol_boiler_rec_l} L", "un", 1.0, 1.0, PRECOS_EQUIP_HIDRO["boiler_200l"], sys_aq_nome)
        else:
            _add_bom("AQ", "Equipamento", f"Boiler de Acumulação Elétrico {vol_boiler_rec_l} L", f"{vol_boiler_rec_l} L", "un", 1.0, 1.0, PRECOS_EQUIP_HIDRO["boiler_200l"], f"Demanda AQ: {demanda_aq_l_dia:.0f} L/dia")

    mapa_pr_af = {d: pr for d, _, pr in TUBOS_AF_PVC}
    for dn, m_tot in sorted(metros_af_dn.items()):
        m_c = round(m_tot * 1.05, 1)
        barras = int(math.ceil(m_c / 6.0))
        _add_bom("AF", "Tubulação", f"Tubo PVC Soldável Água Fria DN {dn} mm", f"DN {dn}mm (barra 6m)", "m", m_tot, barras * 6.0, mapa_pr_af.get(dn, 6.0), f"{barras} barra(s) 6m (+5% perda)")

    mapa_pr_aq = {d: pr for d, _, pr in TUBOS_AQ_COMERCIAIS}
    for dn, m_tot in sorted(metros_aq_dn.items()):
        m_c = round(m_tot * 1.05, 1)
        barras = int(math.ceil(m_c / 3.0))
        _add_bom("AQ", "Tubulação", f"Tubo {ch['material_aq']} Água Quente DN {dn} mm", f"DN {dn}mm (barra 3m)", "m", m_tot, barras * 3.0, mapa_pr_aq.get(dn, 15.0), f"{barras} barra(s) 3m (+5% perda)")

    mapa_pr_esg = {d: pr for d, _, _, pr in TUBOS_ESG_PVC}
    for dn, m_tot in sorted(metros_esg_dn.items()):
        m_c = round(m_tot * 1.05, 1)
        barras = int(math.ceil(m_c / 6.0))
        _add_bom("ESG", "Tubulação", f"Tubo PVC Esgoto Série Normal DN {dn} mm", f"DN {dn}mm (barra 6m)", "m", m_tot, barras * 6.0, mapa_pr_esg.get(dn, 18.0), f"{barras} barra(s) 6m (+5% perda)")

    mapa_pr_ap = {d: pr for d, _, pr in CONDUTORES_AP_PVC}
    for dn, m_tot in sorted(metros_ap_dn.items()):
        m_c = round(m_tot * 1.05, 1)
        barras = int(math.ceil(m_c / 6.0))
        _add_bom("AP", "Tubulação", f"Tubo PVC Águas Pluviais DN {dn} mm", f"DN {dn}mm (barra 6m)", "m", m_tot, barras * 6.0, mapa_pr_ap.get(dn, 26.0), f"{barras} barra(s) 6m (+5% perda)")

    for (rede_c, nome_c, dn_c), qtd_c in sorted(cont_conexoes.items()):
        if "Registro de Gaveta" in nome_c:
            pr_c = PRECOS_EQUIP_HIDRO["registro_gaveta_25"]
        elif "Registro de Pressão" in nome_c:
            pr_c = PRECOS_EQUIP_HIDRO["registro_pressao_25"]
        elif rede_c == "AQ":
            pr_c = PRECOS_EQUIP_HIDRO["te_aq"] if "Tê" in nome_c else PRECOS_EQUIP_HIDRO["joelho_aq"]
        elif rede_c == "ESG":
            pr_c = PRECOS_EQUIP_HIDRO["juncao_esg"] if "Junção" in nome_c else PRECOS_EQUIP_HIDRO["joelho_esg"]
        else:
            pr_c = PRECOS_EQUIP_HIDRO["te_90_af"] if "Tê" in nome_c else PRECOS_EQUIP_HIDRO["joelho_90_af"]
        _add_bom(rede_c, "Conexão / Peça", f"{nome_c} — DN {dn_c} mm ({rede_c})", f"DN {dn_c}mm", "un", qtd_c, qtd_c, pr_c, "Contagem real da topologia")

    for tipo_cx, chave_pr, lbl_cx, rede_cx in (
        ("CAIXA_GORDURA", "caixa_gordura", "Caixa de Gordura PVC c/ Cesto (NBR 8160)", "ESG"),
        ("CAIXA_INSPECAO", "caixa_inspecao", "Caixa de Inspeção Esgoto 60x60 cm", "ESG"),
        ("CAIXA_PLUVIAL", "caixa_pluvial", "Caixa de Areia / Inspeção Pluvial (AP)", "AP"),
    ):
        q_cx = sum(1 for n in nos_ativos if n["tipo"] == tipo_cx)
        if q_cx > 0:
            _add_bom(rede_cx, "Caixa / Dispositivo", lbl_cx, "Unidade", "un", q_cx, q_cx, PRECOS_EQUIP_HIDRO[chave_pr], "Infraestrutura")

    q_rs = sum(1 for p in pts_ativos if CATALOGO_PECAS_HIDRO[p["peca"]]["eh_ralo_sifonado"])
    if q_rs > 0:
        _add_bom("ESG", "Ralo / Dispositivo", "Ralo Sifonado / Caixa Sifonada 150x150x50mm", "150mm", "un", q_rs, q_rs, PRECOS_EQUIP_HIDRO["ralo_sifonado"], "Fecho hídrico ≥ 50 mm")
    q_rse = sum(1 for p in pts_ativos if CATALOGO_PECAS_HIDRO[p["peca"]]["eh_ralo_seco"])
    if q_rse > 0:
        _add_bom("ESG", "Ralo / Dispositivo", "Ralo Seco / Linear de Box c/ Grelha Inox", "DN 40mm", "un", q_rse, q_rse, PRECOS_EQUIP_HIDRO["ralo_seco"], "Esgoto secundário")

    tot_m_tubos = round(sum(metros_af_dn.values()) + sum(metros_aq_dn.values()) + sum(metros_esg_dn.values()) + sum(metros_ap_dn.values()), 1)
    custo_total = round(sum(x["subtotal"] for x in insumos_orcamento), 2)

    return {
        "resumo": {
            "consumo_diario_l": round(consumo_diario_l, 0),
            "vol_reservatorio_min_l": round(vol_min_res, 0),
            "vol_reservatorio_rec_l": vol_com_res,
            "usar_aquecimento": usa_aq_global,
            "sistema_aquecimento": sys_aq_nome if usa_aq_global else "Desativado (Somente AF)",
            "fracao_aq_mist": frac_aq_mist,
            "vol_boiler_rec_l": vol_boiler_rec_l,
            "vazao_aquecedor_lmin": vazao_aquecedor_lmin,
            "area_solar_m2": area_solar_m2,
            "pot_termica_kw": pot_termica_kw,
            "metodo_vazao": metodo_vazao,
            "equacao_perda_carga": equacao_perda,
            "qtd_nos": len(nos_ativos),
            "qtd_pontos": len(pts_ativos),
            "qtd_af": sum(1 for p in pts_ativos if p["usa_af"]),
            "qtd_aq": sum(1 for p in pts_ativos if p["usa_aq"] and usa_aq_global),
            "qtd_esg": sum(1 for p in pts_ativos if p["usa_esg"]),
            "qtd_ap": sum(1 for p in pts_ativos if p["usa_ap"]),
            "area_cobertura_m2": round(area_cobertura_m2, 1),
            "vazao_ap_total_lmin": vazao_ap_total_lmin,
            "metros_tubos_total": tot_m_tubos,
            "custo_hidraulica": custo_total,
        },
        "tabela_trechos": tabela_trechos,
        "checklist_pressao_velocidade": checklist_pv,
        "tabela_af": tabela_af,
        "tabela_aq": tabela_aq,
        "tabela_esg": tabela_esg,
        "tabela_ap": tabela_ap,
        "checagem_normas": checagem,
        "bom_detalhado": bom_detalhado,
        "insumos_orcamento": insumos_orcamento,
        "rotas_3d": rotas_3d,
    }


def gerar_malhas_3d_hidraulica(dados: dict, cfg_global: dict) -> dict:
    ch = obter_cfg_hidraulica(cfg_global)
    usa_aq_cfg = bool(ch.get("usar_aquecimento", True))
    analise = analisar_sistema_hidrossanitario(dados, cfg_global)
    nos = [n for n in dados.get("hidro_nos", []) if _no_ativo_no_sistema(n, usa_aq_cfg)]
    pts = [p for p in dados.get("hidro_pontos", []) if p.get("ativo", True)]
    z_piso_base = float(cfg_global.get("nivel_piso_base", 0.0))
    amb_por_nome = {a["nome"]: a for a in dados.get("ambientes", [])}

    malhas_nos = []
    marc_nos = []
    tipos_tubo_con = {"SUBIDA_AF", "COLUNA_AF", "CONEXAO_AF", "SUBIDA_AQ", "COLUNA_AQ", "CONEXAO_AQ", "TUBO_QUEDA_ESG", "CONEXAO_ESG", "CONEXAO_AP"}
    for n in nos:
        spec = CATALOGO_NOS_HIDRO.get(n["tipo"], CATALOGO_NOS_HIDRO["COLUNA_AF"])
        cx, cy, z_inst = float(n["cx"]), float(n["cy"]), float(n["z_inst"])
        rot_z = float(n.get("rotacao_graus", 0.0))
        alt_n = float(spec["alt_m"])
        if n["tipo"] in tipos_tubo_con:
            z0 = z_inst - 0.5 * alt_n
            z1 = z_inst + 0.5 * alt_n
            z_marc = z1 + 0.04
        else:
            z0 = z_inst
            z1 = z_inst + alt_n
            z_marc = z1 + 0.08
        v, q = _prisma_rotacionado_z(cx, cy, spec["larg_m"], spec["prof_m"], z0, z1, rotacao_graus=rot_z)
        if v:
            malhas_nos.append((v, q))
        vol_txt = f" | Vol: {n['volume_l']} L" if n["tipo"] == "RESERVATORIO" else ""
        dn_txt = f" | DN {n['dn_manual_mm']}mm" if n.get("dn_manual_mm", 0) > 0 else " | DN Auto"
        j_txt = f"Jus: {n.get('jusante_id') or '-'}" + (f" + {n['jusante_2_id']} (Tê)" if n.get("jusante_2_id") else "")
        marc_nos.append(
            {
                "id": n["id"],
                "tipo": n["tipo"],
                "sistema": n["sistema"],
                "cor": spec.get("cor_hex", "#0284c7"),
                "x": cx,
                "y": cy,
                "z": round(z_marc, 4),
                "info": (
                    f"<b>💧 {n['id']} — {n['nome']}</b> ({n['sistema']}{vol_txt}{dn_txt})<br>"
                    f"Conexão: {n.get('tipo_conexao', '-')} | Mont: {n.get('pai_id') or '-'} | {j_txt}<br>"
                    f"Z={z_inst:+.2f}m | Rot. Z: {rot_z:.0f}° • <i>Clique no ponto para editar nó/Tê</i>"
                ),
            }
        )

    malhas_pts = []
    marc_pts = []
    for p in pts:
        spec = CATALOGO_PECAS_HIDRO.get(p["peca"], CATALOGO_PECAS_HIDRO[OPCOES_PECAS_HIDRO[0]])
        amb = amb_por_nome.get(p.get("ambiente", ""), {})
        z_ref = float(amb.get("nivel_piso", z_piso_base))
        cx, cy = float(p["cx"]), float(p["cy"])
        rot_z = float(p.get("rotacao_graus", 0.0))
        h_pt = float(p["altura_m"])
        alt_p = float(spec["alt_m"])
        # Centraliza a conexão compacta exatamente na cota do ponto hidráulico (ou rente ao piso para ralos/descarga)
        if h_pt <= 0.06:
            z0 = z_ref
            z1 = z_ref + alt_p
        else:
            z0 = max(z_ref, z_ref + h_pt - 0.5 * alt_p)
            z1 = z0 + alt_p
        v, q = _prisma_rotacionado_z(cx, cy, spec["larg_m"], spec["prof_m"], z0, z1, rotacao_graus=rot_z)
        if v:
            malhas_pts.append((v, q))
        siss = [s for s, flag in (("AF", p["usa_af"]), ("AQ", p["usa_aq"]), ("ESG", p["usa_esg"]), ("AP", p["usa_ap"])) if flag]
        if p["usa_ap"] and not p["usa_af"]:
            cor_pt = "#0d9488"
        elif p["usa_esg"] and not p["usa_af"]:
            cor_pt = "#d97706"
        elif p["usa_aq"] and usa_aq_cfg:
            cor_pt = "#ef4444"
        else:
            cor_pt = "#0ea5e9"
        marc_pts.append(
            {
                "id": p["id"],
                "cor": cor_pt,
                "x": cx,
                "y": cy,
                "z": round(z1 + 0.04, 4),
                "info": (
                    f"<b>🚿 {p['id']} — {p['peca']}</b> (Q_mín: {spec['vazao_min_ls']:.2f} L/s | P_mín: {spec['pressao_min_kpa']:.0f} kPa)<br>"
                    f"Redes: {' + '.join(siss) or '-'} | Ambiente: {p['ambiente'] or '(Geral)'}<br>"
                    f"H={h_pt:.2f}m | AF:{p['coluna_af'] or '-'} | ESG:{p['destino_esg'] or '-'} • <i>Clique no ponto para editar</i>"
                ),
            }
        )

    return {
        "hidro_equipamentos": malhas_nos,
        "hidro_pontos": malhas_pts,
        "pontos_nos_hidro": marc_nos,
        "pontos_pecas_hidro": marc_pts,
        "tubulacoes_3d": analise["rotas_3d"],
    }


def projetar_hidro_para_vista_2d(
    dados: dict,
    cfg_global: dict,
    plano: dict,
    ambiente_alvo: str | None = None,
) -> tuple[list[dict], list[dict]]:
    segs_out = []
    txts_out = []
    pts = [p for p in dados.get("hidro_pontos", []) if p.get("ativo", True)]
    if not pts:
        return segs_out, txts_out

    x1, y1, x2, y2 = float(plano["x1"]), float(plano["y1"]), float(plano["x2"]), float(plano["y2"])
    L = math.hypot(x2 - x1, y2 - y1)
    if L < 1e-4:
        return segs_out, txts_out
    ux, uy = (x2 - x1) / L, (y2 - y1) / L
    nx, ny = float(plano["nx"]), float(plano["ny"])
    prof_max = float(plano.get("profundidade", 4.0))
    z_piso_base = float(cfg_global.get("nivel_piso_base", 0.0))
    amb_por_nome = {a["nome"]: a for a in dados.get("ambientes", [])}

    for p in pts:
        if ambiente_alvo and p.get("ambiente") and p["ambiente"] != ambiente_alvo:
            continue
        dx, dy = float(p["cx"]) - x1, float(p["cy"]) - y1
        u = dx * ux + dy * uy
        prof = dx * nx + dy * ny
        if u < -0.15 or u > L + 0.15 or prof < -0.25 or prof > prof_max + 0.25:
            continue
        amb = amb_por_nome.get(p.get("ambiente", ""), {})
        z_ref = float(amb.get("nivel_piso", z_piso_base))
        zp = z_ref + float(p["altura_m"])
        r = 0.045
        if p["usa_af"]:
            segs_out.append({"camada": "hidro_af", "pts": [(u - r, zp - r), (u + r, zp - r), (u + r, zp + r), (u - r, zp + r), (u - r, zp - r)], "prof": prof})
            segs_out.append({"camada": "hidro_af", "pts": [(u, zp + r), (u, z_ref + 2.55)], "prof": prof})
            txts_out.append({"u": u, "z": zp + 0.10, "texto": f"AF {p['id']} H={float(p['altura_m']):.2f}", "camada": "textos"})
        if p["usa_aq"]:
            u_q = u + 0.10
            segs_out.append({"camada": "hidro_aq", "pts": [(u_q - r, zp - r), (u_q + r, zp - r), (u_q + r, zp + r), (u_q - r, zp + r), (u_q - r, zp - r)], "prof": prof})
            segs_out.append({"camada": "hidro_aq", "pts": [(u_q, zp + r), (u_q, z_ref + 2.50)], "prof": prof})
        if p["usa_esg"]:
            z_e = z_ref + float(CATALOGO_PECAS_HIDRO[p["peca"]]["h_esg_m"])
            segs_out.append({"camada": "hidro_esg", "pts": [(u, z_e), (u, z_ref)], "prof": prof})
    return segs_out, txts_out


def criar_figura_planta_hidraulica_2d(
    dados: dict,
    analise: dict,
    mostrar_af: bool = True,
    mostrar_aq: bool = True,
    mostrar_esg: bool = True,
    mostrar_ap: bool = True,
    colisoes: list[dict] | None = None,
) -> go.Figure:
    fig = go.Figure()

    wx, wy = [], []
    for w in dados.get("paredes", []):
        wx.extend([w["x1"], w["x2"], None])
        wy.extend([w["y1"], w["y2"], None])
    if wx:
        fig.add_trace(go.Scatter(x=wx, y=wy, mode="lines", line=dict(color="#64748b", width=1.6), name="Paredes", hoverinfo="skip"))

    for amb in dados.get("ambientes", []):
        fig.add_trace(go.Scatter(x=[amb["cx"]], y=[amb["cy"]], mode="text", text=[amb["nome"]], textfont=dict(color="#94a3b8", size=9.5), showlegend=False, hoverinfo="skip"))

    rotas = analise.get("rotas_3d", {})
    for ch_r, flag, cor, dash, nome_l in (
        ("af", mostrar_af, "#3b82f6", "solid", "🔵 Água Fria (AF)"),
        ("aq", mostrar_aq, "#ef4444", "dash", "🔴 Água Quente (AQ)"),
        ("esg", mostrar_esg, "#b45309", "solid", "🟤 Esgoto (ESG)"),
        ("ap", mostrar_ap, "#14b8a6", "dot", "🟢 Águas Pluviais (AP)"),
    ):
        if not flag:
            continue
        rx, ry = [], []
        for rt in rotas.get(ch_r, []):
            pts_r = rt.get("pts", [])
            for p in pts_r:
                rx.append(p[0]); ry.append(p[1])
            rx.append(None); ry.append(None)
        if rx:
            fig.add_trace(go.Scatter(x=rx, y=ry, mode="lines", line=dict(color=cor, width=2.8, dash=dash), name=nome_l))

    usa_aq_2d = bool(analise.get("resumo", {}).get("usar_aquecimento", True))
    nos_at = [n for n in dados.get("hidro_nos", []) if _no_ativo_no_sistema(n, usa_aq_2d)]
    if nos_at:
        fig.add_trace(
            go.Scatter(
                x=[n["cx"] for n in nos_at], y=[n["cy"] for n in nos_at],
                mode="markers+text",
                text=[n["id"] for n in nos_at], textposition="top center",
                textfont=dict(size=9.5, color="#f8fafc"),
                marker=dict(size=12, symbol="square", color=[CATALOGO_NOS_HIDRO.get(n["tipo"], {}).get("cor_hex", "#3b82f6") for n in nos_at], line=dict(color="#fff", width=1.2)),
                hovertext=[f"{n['id']} — {n['nome']}<br>Mont: {n.get('pai_id') or '-'} | Jus: {n.get('jusante_id') or '-'} / {n.get('jusante_2_id') or '-'}" for n in nos_at],
                hoverinfo="text", name="Nós / Caixas / Tês",
            )
        )

    pts_at = [p for p in dados.get("hidro_pontos", []) if p.get("ativo", True)]
    if pts_at:
        fig.add_trace(
            go.Scatter(
                x=[p["cx"] for p in pts_at], y=[p["cy"] for p in pts_at],
                mode="markers+text",
                text=[p["id"] for p in pts_at], textposition="bottom center",
                textfont=dict(size=8.5, color="#cbd5e1"),
                marker=dict(size=8.5, symbol="circle", color="#38bdf8", line=dict(color="#0f172a", width=1)),
                hovertext=[f"{p['id']} — {p['peca']} (H={float(p['altura_m']):.2f}m)" for p in pts_at],
                hoverinfo="text", name="Peças / Ralos / Ramais",
            )
        )

    if colisoes:
        fig.add_trace(
            go.Scatter(
                x=[c["x"] for c in colisoes], y=[c["y"] for c in colisoes],
                mode="markers+text",
                text=[c["id"] for c in colisoes], textposition="top center",
                textfont=dict(size=9, color="#fca5a5"),
                marker=dict(size=13, symbol="x", color="#ef4444", line=dict(color="#fef08a", width=1.5)),
                hovertext=[f"{c['id']} ({c['severidade']})<br>{c['elemento_eletrico']}<br>× {c['elemento_hidraulico']}<br>Dist: {c['distancia_cm']} cm" for c in colisoes],
                hoverinfo="text", name="⚠️ Colisões Elét. × Hidro",
            )
        )

    fig.update_layout(
        plot_bgcolor="#1e293b", paper_bgcolor="#0f172a", font=dict(color="#f8fafc"),
        xaxis=dict(scaleanchor="y", scaleratio=1, gridcolor="#334155", title="X (m)"),
        yaxis=dict(gridcolor="#334155", title="Y (m)"),
        margin=dict(l=10, r=10, t=30, b=10), height=520,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, x=0),
    )
    return fig


def gerar_svg_esquema_vertical_hidro(analise: dict, cfg_global: dict) -> str:
    rm = analise["resumo"]
    usa_aq = rm.get("usar_aquecimento", True)
    aq_txt = html.escape(f"{rm['sistema_aquecimento']} (Boiler {rm['vol_boiler_rec_l']}L / {rm['vazao_aquecedor_lmin']}L/m)") if usa_aq else "Aquecimento Desativado (Só AF)"
    return f"""
<svg viewBox="0 0 820 260" width="100%" style="background:#0f172a;border-radius:10px;border:1px solid #334155;font-family:Arial,sans-serif;">
  <text x="18" y="24" fill="#f8fafc" font-size="13" font-weight="bold">ESQUEMA VERTICAL — RESERVATÓRIO → BARRILETE → COLUNAS / TÊS → PEÇAS → CAIXAS (NBR 5626 / 7198 / 8160 / 10844)</text>
  <rect x="40" y="42" width="155" height="54" rx="6" fill="#1d4ed8" stroke="#93c5fd" stroke-width="2"/>
  <text x="117" y="66" fill="#fff" font-size="11" font-weight="bold" text-anchor="middle">RESERVATÓRIO ({rm['vol_reservatorio_rec_l']} L)</text>
  <text x="117" y="83" fill="#dbeafe" font-size="9.5" text-anchor="middle">Mín.: {rm['vol_reservatorio_min_l']:.0f} L</text>

  <line x1="195" y1="69" x2="430" y2="69" stroke="#3b82f6" stroke-width="4"/>
  <text x="310" y="61" fill="#93c5fd" font-size="9.5" text-anchor="middle">BARRILETE AF + REG. GAVETA</text>

  <line x1="290" y1="69" x2="290" y2="178" stroke="#3b82f6" stroke-width="3"/>
  <circle cx="290" cy="120" r="6" fill="#60a5fa" stroke="#fff"/>
  <line x1="290" y1="120" x2="365" y2="120" stroke="#3b82f6" stroke-width="2.5"/>
  <text x="298" y="114" fill="#93c5fd" font-size="8.5">Tê (1 Mont. → 2 Jus.)</text>
  <rect x="230" y="178" width="125" height="34" rx="5" fill="#1e3a8a" stroke="#60a5fa"/>
  <text x="292" y="199" fill="#e0f2fe" font-size="10" text-anchor="middle">PEÇAS AF ({rm['qtd_af']} pts)</text>

  <line x1="430" y1="69" x2="430" y2="108" stroke="#3b82f6" stroke-width="2.5"/>
  <rect x="372" y="108" width="195" height="40" rx="6" fill="{'#991b1b' if usa_aq else '#334155'}" stroke="{'#fca5a5' if usa_aq else '#64748b'}"/>
  <text x="470" y="125" fill="#fff" font-size="9.5" font-weight="bold" text-anchor="middle">{aq_txt[:34]}</text>
  <text x="470" y="140" fill="#fecaca" font-size="8.5" text-anchor="middle">AQ: {rm['qtd_aq']} pts | Mistura {int(rm.get('fracao_aq_mist',0.5)*100)}% AQ</text>
  <line x1="470" y1="148" x2="470" y2="178" stroke="#ef4444" stroke-width="3" stroke-dasharray="5,3"/>
  <rect x="405" y="178" width="130" height="34" rx="5" fill="#7f1d1d" stroke="#f87171"/>
  <text x="470" y="199" fill="#fee2e2" font-size="10" text-anchor="middle">MISTURADORES ({rm['qtd_aq']} pts)</text>

  <rect x="595" y="54" width="185" height="44" rx="6" fill="#0f766e" stroke="#5eead4"/>
  <text x="687" y="73" fill="#fff" font-size="10" font-weight="bold" text-anchor="middle">PLUVIAL AP ({rm['vazao_ap_total_lmin']:.0f} L/min)</text>
  <text x="687" y="88" fill="#ccfbf1" font-size="8.5" text-anchor="middle">Área: {rm['area_cobertura_m2']:.1f} m² → CXAP</text>

  <line x1="292" y1="212" x2="292" y2="236" stroke="#b45309" stroke-width="3"/>
  <line x1="292" y1="236" x2="770" y2="236" stroke="#b45309" stroke-width="3.5"/>
  <rect x="595" y="182" width="185" height="34" rx="5" fill="#78350f" stroke="#fbbf24"/>
  <text x="687" y="203" fill="#fef3c7" font-size="9.5" font-weight="bold" text-anchor="middle">ESGOTO ({rm['qtd_esg']} pts): CXG → CXI → REDE</text>
</svg>
"""


def exportar_hidraulica_dxf(dados: dict, analise: dict) -> bytes:
    import ezdxf
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    for ly, cor in (("HIDRO_ARQ_BASE", 8), ("HIDRO_AF", 5), ("HIDRO_AQ", 1), ("HIDRO_ESG", 32), ("HIDRO_AP", 4), ("HIDRO_NOS_PECAS", 7), ("HIDRO_TEXTOS", 2)):
        if ly not in doc.layers:
            doc.layers.add(ly, color=cor)

    for w in dados.get("paredes", []):
        msp.add_line((w["x1"], w["y1"]), (w["x2"], w["y2"]), dxfattribs={"layer": "HIDRO_ARQ_BASE"})

    mapa_ly = {"af": "HIDRO_AF", "aq": "HIDRO_AQ", "esg": "HIDRO_ESG", "ap": "HIDRO_AP"}
    for ch_r, ly_r in mapa_ly.items():
        for rt in analise.get("rotas_3d", {}).get(ch_r, []):
            pts = rt.get("pts", [])
            for i in range(len(pts) - 1):
                msp.add_line((pts[i][0], pts[i][1]), (pts[i + 1][0], pts[i + 1][1]), dxfattribs={"layer": ly_r})

    usa_aq_exp = bool(analise.get("resumo", {}).get("usar_aquecimento", True))
    for n in dados.get("hidro_nos", []):
        if not _no_ativo_no_sistema(n, usa_aq_exp):
            continue
        cx, cy = float(n["cx"]), float(n["cy"])
        msp.add_lwpolyline([(cx - 0.18, cy - 0.18), (cx + 0.18, cy - 0.18), (cx + 0.18, cy + 0.18), (cx - 0.18, cy + 0.18)], close=True, dxfattribs={"layer": "HIDRO_NOS_PECAS"})
        msp.add_text(f"{n['id']} ({n['sistema']})", dxfattribs={"layer": "HIDRO_TEXTOS", "height": 0.12}).set_placement((cx + 0.22, cy))

    for p in dados.get("hidro_pontos", []):
        if not p.get("ativo", True):
            continue
        cx, cy = float(p["cx"]), float(p["cy"])
        msp.add_circle((cx, cy), radius=0.09, dxfattribs={"layer": "HIDRO_NOS_PECAS"})
        msp.add_text(f"{p['id']} H={float(p['altura_m']):.2f}", dxfattribs={"layer": "HIDRO_TEXTOS", "height": 0.09}).set_placement((cx + 0.12, cy))

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")


def gerar_memorial_hidraulico_pdf_bytes(dados: dict, cfg_global: dict, analise: dict) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.pdfgen import canvas as rl_c
    from reportlab.platypus import Paragraph, Table, TableStyle

    buf = io.BytesIO()
    pw, ph = landscape(A4)
    c = rl_c.Canvas(buf, pagesize=(pw, ph))
    rm = analise["resumo"]
    styles = getSampleStyleSheet()
    st_cel = ParagraphStyle("cel", parent=styles["Normal"], fontSize=6.8, leading=8.5, alignment=1)
    st_hdr = ParagraphStyle("hdr", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=7.0, leading=8.5, textColor=colors.white, alignment=1)

    def _cabecalho(pag: int):
        c.setFont("Helvetica-Bold", 14)
        c.drawString(36, ph - 36, "MEMORIAL DE CÁLCULO HIDROSSANITÁRIO EXECUTIVO (NBR 5626 / 7198 / 8160 / 10844)")
        c.setFont("Helvetica", 8.5)
        c.drawString(36, ph - 50, f"Método Vazão: {rm['metodo_vazao']}  |  Perda de Carga: {rm['equacao_perda_carga']}  |  Página {pag}")
        c.line(36, ph - 56, pw - 36, ph - 56)
        return ph - 74

    pag = 1
    y = _cabecalho(pag)

    c.setFont("Helvetica-Bold", 10.5)
    c.drawString(36, y, "1. Resumo Geral — Reservatório, Sistema de Aquecimento e Demandas")
    y -= 16
    c.setFont("Helvetica", 8.8)
    c.drawString(42, y, f"• Reservatório Superior: Consumo {rm['consumo_diario_l']:.0f} L/dia | Reserva Mín.: {rm['vol_reservatorio_min_l']:.0f} L | Comercial Recomendado: {rm['vol_reservatorio_rec_l']} L")
    y -= 13
    c.drawString(42, y, f"• Aquecimento (AQ): {rm['sistema_aquecimento']} | Fração Mistura AQ: {int(rm['fracao_aq_mist']*100)}% | Boiler Rec.: {rm['vol_boiler_rec_l']} L | Aquecedor: {rm['vazao_aquecedor_lmin']} L/min | Solar: {rm['area_solar_m2']} m²")
    y -= 13
    c.drawString(42, y, f"• Rede: {rm['qtd_af']} pts AF | {rm['qtd_aq']} pts AQ | {rm['qtd_esg']} pts ESG | {rm['qtd_ap']} pts AP ({rm['vazao_ap_total_lmin']:.0f} L/min) | Metragem Total Est.: {rm['metros_tubos_total']:.1f} m")
    y -= 22

    def _desenhar_tab(titulo: str, cols: list[str], rows: list[list[str]], col_weights: list[float]):
        nonlocal y, pag
        if y < 140:
            c.showPage()
            pag += 1
            y = _cabecalho(pag)
        c.setFont("Helvetica-Bold", 10)
        c.drawString(36, y, titulo)
        y -= 10
        if not rows:
            c.setFont("Helvetica", 8.5)
            c.drawString(42, y - 6, "Sem itens nesta seção.")
            y -= 22
            return
        w_tot = pw - 72
        s_w = sum(col_weights)
        cw = [w_tot * (w / s_w) for w in col_weights]
        data = [[Paragraph(str(col), st_hdr) for col in cols]]
        for r in rows[:28]:
            data.append([Paragraph(str(v), st_cel) for v in r])
        tb = Table(data, colWidths=cw)
        tb.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]))
        _, th = tb.wrap(w_tot, y)
        if y - th < 36:
            c.showPage()
            pag += 1
            y = _cabecalho(pag)
            c.setFont("Helvetica-Bold", 10)
            c.drawString(36, y, titulo)
            y -= 10
        tb.drawOn(c, 36, y - th)
        y -= th + 18

    tr_rows = [
        [t["trecho"], t["rede"], t["ligacao"], f"{t['soma_pesos']}", f"{t['q_projeto_ls']:.2f}", f"DN{t['dn_mm']}", f"{t['velocidade_ms']:.2f}", f"{t['l_real_m']:.1f}+{t['l_eq_m']:.1f}", f"{t['perda_dh_mca']:.2f}", f"{t['p_dinamica_kpa']:.1f}", t["status"]]
        for t in analise.get("tabela_trechos", [])
    ]
    _desenhar_tab(
        "2. Cálculo de Perda de Carga Trecho a Trecho (L_real + L_eq, Velocidade e Pressão Dinâmica)",
        ["Tr.", "Rede", "Montante → Jusante", "ΣP", "Q (L/s)", "DN", "V (m/s)", "Lr+Leq(m)", "ΔH(mca)", "Pdin(kPa)", "Status"],
        tr_rows, [0.45, 0.45, 2.2, 0.5, 0.65, 0.6, 0.65, 0.9, 0.7, 0.75, 1.5],
    )

    chk_rows = [[x["verificacao"], x["norma"], x["status"], x["detalhe"]] for x in analise.get("checagem_normas", [])]
    _desenhar_tab(
        "3. Checklist de Verificação Normativa (Pressão, Velocidade, Vazão e Esgoto)",
        ["Critério Verificado", "Norma ABNT", "Situação", "Diagnóstico"],
        chk_rows, [2.2, 1.3, 1.0, 3.8],
    )

    c.save()
    return buf.getvalue()


def gerar_lista_materiais_hidro_pdf_bytes(analise: dict) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.pdfgen import canvas as rl_c
    from reportlab.platypus import Paragraph, Table, TableStyle

    buf = io.BytesIO()
    pw, ph = A4
    c = rl_c.Canvas(buf, pagesize=A4)
    styles = getSampleStyleSheet()
    st_cel = ParagraphStyle("c2", parent=styles["Normal"], fontSize=7.2, leading=9.0, alignment=1)
    st_hdr = ParagraphStyle("h2", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=7.4, leading=9.0, textColor=colors.white, alignment=1)

    c.setFont("Helvetica-Bold", 14)
    c.drawString(40, ph - 42, "QUANTITATIVO ABNT DE PEÇAS, CONEXÕES E TUBULAÇÕES HIDROSSANITÁRIAS")
    c.setFont("Helvetica", 9)
    c.drawString(40, ph - 58, f"Metragem Total Estimada: {analise['resumo']['metros_tubos_total']:.1f} m  |  Custo Est.: R$ {analise['resumo']['custo_hidraulica']:,.2f}")
    c.line(40, ph - 64, pw - 40, ph - 64)

    cols = ["Rede", "Categoria", "Descrição do Material / Peça", "DN / Emb.", "Qtd. Compra", "Un.", "Subtotal"]
    rows = [
        [x["rede"], x["categoria"], x["item"], x["dn_emb"], f"{x['qtd_comprar']:.1f}", x["unidade"], f"R$ {x['subtotal']:,.2f}"]
        for x in analise.get("bom_detalhado", [])
    ]
    rows.append(["", "", "TOTAL ESTIMADO HIDROSSANITÁRIO", "", "", "", f"R$ {analise['resumo']['custo_hidraulica']:,.2f}"])

    w_tot = pw - 80
    weights = [0.55, 1.05, 2.7, 0.9, 0.75, 0.45, 0.95]
    sw = sum(weights)
    cw = [w_tot * (w / sw) for w in weights]

    y = ph - 82
    chunk = 34
    for i0 in range(0, len(rows), chunk):
        if i0 > 0:
            c.showPage()
            y = ph - 50
        data = [[Paragraph(col, st_hdr) for col in cols]]
        for r in rows[i0 : i0 + chunk]:
            data.append([Paragraph(str(v), st_cel) for v in r])
        tb = Table(data, colWidths=cw)
        tb.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]))
        _, th = tb.wrap(w_tot, y)
        tb.drawOn(c, 40, y - th)

    c.save()
    return buf.getvalue()
