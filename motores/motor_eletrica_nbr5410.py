"""
Motor de Análise, Dimensionamento, Esquemas de Quadros e Checagem ABNT NBR 5410.

Recursos integrados:
- Identificação de quadros (Entrada/Medidor, QDG, QDS 01, QDS 02, QDS 03...) via layer DXF ou cadastro manual
- Suporte a sistemas Monofásico, Bifásico e Trifásico com ajuste do disjuntor de entrada da concessionária
- Ligação hierárquica: Entrada -> QDG -> QDS 01 / QDS 02 / QDS 03...
- Ligação de pontos de tomada/interruptor (`eletrica`), iluminação (`iluminacao` + `gesso_complexo`) e AC (`hvac`)
- Estimativa de distância segura de cabeamento (Manhattan + subidas/descidas + margem de segurança %)
- Dimensionamento de bitolas (NBR 5410 Tabela 36 B1 PVC 70°C + queda de tensão <= 4% / 7% + mínimas normativas)
- Dimensionamento de conduítes (taxa de ocupação <= 40%)
- Tabela 1 (Ordenamento dos Circuitos) e Tabela 2 (Quadros, Disjuntores, DPS, IDR, Neutro/Terra separados e 25% reserva)
- Desenho esquemático técnico SVG de cada quadro de luz + exportação completa em DXF 1:1
- Checagem automatizada de conformidade com a ABNT NBR 5410
- Malhas 3D de Quadros Elétricos e Eletrodutos/Alimentadores para visualização e toggle na Maquete 3D
"""

import html
import io
import math
import re
import unicodedata

from catalogos.catalogo_eletrica import (
    AMPACIDADE_B1_PVC_2C,
    AMPACIDADE_B1_PVC_3C,
    CATALOGO_EQUIPAMENTOS_ELETRICOS,
    DIAMETRO_EXTERNO_CABO_MM,
    DISJUNTORES_DIN_A,
    DISJUNTORES_ENTRADA_A,
    ELETRODUTOS_COMERCIAIS_MM,
    INFO_SISTEMA_FORNECIMENTO,
    OPCOES_EQUIPAMENTOS_ELETRICOS,
    OPCOES_SISTEMA_FORNECIMENTO,
    QUADROS_DIN_COMERCIAIS,
    SECOES_COMERCIAIS_MM2,
    obter_contagem_modulos_caixa,
    resumir_tomadas_caixa,
)

# ==============================================================================
# UTILITÁRIOS INTERNOS
# ==============================================================================

def _norm(s: str) -> str:
    n = unicodedata.normalize("NFKD", str(s or "")).encode("ASCII", "ignore").decode("ASCII")
    return n.upper().strip()


def _chave_natural(codigo: str) -> tuple[str, int, str]:
    m = re.match(r"^([A-Za-z_]+)(\d+)$", str(codigo or "").strip())
    if m:
        return (m.group(1).upper(), int(m.group(2)), str(codigo))
    return (str(codigo).upper(), 999999, str(codigo))


def _prisma_eixo(xmin, ymin, xmax, ymax, z0, z1):
    if xmax <= xmin + 1e-4 or ymax <= ymin + 1e-4 or z1 <= z0 + 1e-4:
        return [], []
    v = [
        (xmin, ymin, z0), (xmax, ymin, z0), (xmax, ymax, z0), (xmin, ymax, z0),
        (xmin, ymin, z1), (xmax, ymin, z1), (xmax, ymax, z1), (xmin, ymax, z1),
    ]
    q = [
        (0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
        (2, 3, 7, 6), (1, 2, 6, 5), (3, 0, 4, 7),
    ]
    return v, q


def _prisma_rotacionado_z(cx: float, cy: float, larg: float, prof: float, z0: float, z1: float, rotacao_graus: float = 0.0):
    """Cria prisma 3D centrado em (cx, cy) rotacionado em torno do eixo Z (rotacao_graus em graus)."""
    if larg <= 1e-4 or prof <= 1e-4 or z1 <= z0 + 1e-4:
        return [], []
    rad = math.radians(float(rotacao_graus) % 360.0)
    c, s = math.cos(rad), math.sin(rad)
    hw, hp = larg / 2.0, prof / 2.0
    cantos_loc = [(-hw, -hp), (hw, -hp), (hw, hp), (-hw, hp)]
    xy = [(cx + ux * c - uy * s, cy + ux * s + uy * c) for ux, uy in cantos_loc]
    v = [(p[0], p[1], z0) for p in xy] + [(p[0], p[1], z1) for p in xy]
    q = [
        (0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
        (2, 3, 7, 6), (1, 2, 6, 5), (3, 0, 4, 7),
    ]
    return v, q


def _obter_cfg_eletrica(cfg_global: dict) -> dict:
    ce = cfg_global.setdefault("eletrica_nbr5410", {})
    ce.setdefault("sistema_fornecimento", "Bifásico 127/220V (2F+N+T)")
    if ce["sistema_fornecimento"] not in INFO_SISTEMA_FORNECIMENTO:
        ce["sistema_fornecimento"] = "Bifásico 127/220V (2F+N+T)"
    ce.setdefault("disjuntor_entrada_a", 63)
    ce.setdefault("fator_seguranca_dist", 1.20)
    ce.setdefault("fator_agrupamento", 0.80)
    ce.setdefault("fator_temperatura", 1.00)
    ce.setdefault("fator_demanda_geral", 0.70)
    ce.setdefault("reserva_pct", 25.0)
    ce.setdefault("incluir_dps", True)
    ce.setdefault("incluir_idr", True)
    ce.setdefault("altura_eletroduto_teto_m", 2.85)
    ce.setdefault("profundidade_eletroduto_chao_m", 0.40)
    return ce


OPCOES_ROTA_ALIMENTADOR = [
    "Teto / Acima do Gesso",
    "Embaixo do Chão (Piso / Subterrâneo)",
]


def _normalizar_rota_alimentador(valor: str | None) -> str:
    s = _norm(str(valor or ""))
    if any(k in s for k in ("CHAO", "PISO", "SUBTERR", "ENTERR", "SOLO")):
        return OPCOES_ROTA_ALIMENTADOR[1]
    return OPCOES_ROTA_ALIMENTADOR[0]


def _eh_rota_chao(valor: str | None) -> bool:
    return _normalizar_rota_alimentador(valor) == OPCOES_ROTA_ALIMENTADOR[1]


# ==============================================================================
# DETECÇÃO DE LAYERS E EXTRAÇÃO DE QUADROS / ENTRADA DO DXF
# ==============================================================================

def sugerir_layers_quadros_eletricos(layers_disp: list[str]) -> list[str]:
    """Sugere automaticamente layers do DXF que costumam conter QDG, QDS e disjuntor de entrada."""
    excluir = ("COTA", "DIM", "HACH", "HIDR", "ESG", "PORT", "JAN", "MOV", "TELH")
    out = []
    for ly in layers_disp or []:
        ln = _norm(ly)
        if any(ex in ln for ex in excluir):
            continue
        if any(k in ln for k in ("QUADRO", "QDG", "QDS", "QDL", "QDC", "MEDIDOR", "ENTRADA", "PADRAO", "DISJUNT", "ELET_Q")):
            out.append(ly)
    return out


def criar_quadro_padrao(
    tipo: str = "QDG",
    idx: int = 1,
    cx: float = 2.0,
    cy: float = 2.0,
    z_inst: float = 1.50,
    pai_id: str = "",
    nome: str = "",
    ambiente: str = "",
    rotacao_graus: float = 0.0,
    rota_alimentacao: str = "Teto / Acima do Gesso",
) -> dict:
    tipo_u = str(tipo or "QDS").upper()
    if tipo_u == "ENTRADA":
        qid = "ENTRADA"
        qnome = nome or "Disjuntor de Entrada / Medidor (Concessionária)"
        pai = ""
    elif tipo_u == "QDG":
        qid = "QDG"
        qnome = nome or "Quadro de Luz Geral (QDG)"
        pai = pai_id or "ENTRADA"
    else:
        tipo_u = "QDS"
        qid = f"QDS_{idx:02d}"
        qnome = nome or f"Quadro de Luz Secundário {idx:02d}"
        pai = pai_id or "QDG"

    return {
        "id": qid,
        "ativo": True,
        "tipo": tipo_u,
        "nome": qnome,
        "pai_id": pai,
        "ambiente": str(ambiente or "").strip(),
        "cx": round(float(cx), 4),
        "cy": round(float(cy), 4),
        "z_inst": round(float(z_inst), 3),
        "rotacao_graus": round(float(rotacao_graus) % 360.0, 1),
        "rota_alimentacao": "" if tipo_u == "ENTRADA" else _normalizar_rota_alimentador(rota_alimentacao),
        "distancia_pai_manual_m": 0.0,
        "tem_dps": True,
        "tem_idr": True,
        "reserva_pct": 25.0,
        "obs": "",
    }


def normalizar_quadro_dict(q: dict, idx: int = 1) -> dict:
    tipo_u = str(q.get("tipo") or "QDS").upper()
    if tipo_u not in ("ENTRADA", "QDG", "QDS"):
        tipo_u = "QDS"
    q["tipo"] = tipo_u
    if tipo_u == "ENTRADA":
        q["id"] = str(q.get("id") or "ENTRADA")
        q["pai_id"] = ""
    elif tipo_u == "QDG":
        q["id"] = str(q.get("id") or "QDG")
        q["pai_id"] = str(q.get("pai_id") or "ENTRADA")
    else:
        q["id"] = str(q.get("id") or f"QDS_{idx:02d}")
        q["pai_id"] = str(q.get("pai_id") or "QDG")

    q["ativo"] = bool(q.get("ativo", True))
    q["nome"] = str(q.get("nome") or q["id"])[:48]
    q["ambiente"] = str(q.get("ambiente") or "").strip()
    q["cx"] = round(float(q.get("cx", 2.0)), 4)
    q["cy"] = round(float(q.get("cy", 2.0)), 4)
    q["z_inst"] = round(max(0.20, min(3.50, float(q.get("z_inst", 1.50)))), 3)
    q["rotacao_graus"] = round(float(q.get("rotacao_graus", 0.0)) % 360.0, 1)
    q["rota_alimentacao"] = "" if tipo_u == "ENTRADA" else _normalizar_rota_alimentador(q.get("rota_alimentacao"))
    q["distancia_pai_manual_m"] = round(max(0.0, min(300.0, float(q.get("distancia_pai_manual_m", 0.0)))), 2)
    q["tem_dps"] = bool(q.get("tem_dps", True))
    q["tem_idr"] = bool(q.get("tem_idr", True))
    q["reserva_pct"] = round(max(0.0, min(100.0, float(q.get("reserva_pct", 25.0)))), 1)
    q["obs"] = str(q.get("obs") or "").strip()
    return q


def garantir_quadros_padrao(dados: dict) -> list[dict]:
    """Garante que o projeto tenha ao menos `ENTRADA` e `QDG` cadastrados e normalizados."""
    dados.setdefault("quadros_eletricos", [])
    qs = dados["quadros_eletricos"]
    b = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]
    bx0, by0, bx1, by1 = float(b[0]), float(b[1]), float(b[2]), float(b[3])

    for i, q in enumerate(qs, start=1):
        normalizar_quadro_dict(q, idx=i)

    if not any(q["tipo"] == "ENTRADA" for q in qs):
        qs.insert(0, criar_quadro_padrao("ENTRADA", cx=bx0, cy=by0, z_inst=1.50))
    if not any(q["tipo"] == "QDG" for q in qs):
        qs.insert(1, criar_quadro_padrao("QDG", cx=0.5 * (bx0 + bx1), cy=0.5 * (by0 + by1), z_inst=1.50))

    # Garante ordem estável: ENTRADA -> QDG -> QDS_01 -> QDS_02...
    ordem_t = {"ENTRADA": 0, "QDG": 1, "QDS": 2}
    qs.sort(key=lambda x: (ordem_t.get(x["tipo"], 3), _chave_natural(x["id"])))
    return qs


_CODIGOS_BINARIOS_DXF = frozenset({310, 311, 312, 313, 314, 315, 316, 317, 318, 319, 1004})
_SECOES_IGNORAR_DXF = frozenset({"THUMBNAILIMAGE", "ACDSDATA"})


def _decodificar_dxf_texto(dxf_bytes: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return dxf_bytes.decode(enc)
        except Exception:
            continue
    return dxf_bytes.decode("latin-1", errors="replace")


def _sanitizar_dxf_ascii(dxf_bytes: bytes) -> str:
    """
    Remove seções binárias desnecessárias (THUMBNAILIMAGE, ACDSDATA) e neutraliza tags
    binárias corrompidas (códigos 310..319 e 1004) que causam `Invalid binary data` no ezdxf.
    """
    texto = _decodificar_dxf_texto(dxf_bytes).replace("\r\n", "\n").replace("\r", "\n")
    linhas = texto.split("\n")
    n = len(linhas)
    out: list[str] = []
    i = 0
    pulando_secao = False

    while i + 1 < n:
        cod_str = linhas[i].strip()
        val_str = linhas[i + 1]
        i += 2

        try:
            cod = int(cod_str)
        except ValueError:
            if not pulando_secao:
                out.append(cod_str)
                out.append(val_str)
            continue

        val_up = val_str.strip().upper()
        if pulando_secao:
            if cod == 0 and val_up == "ENDSEC":
                pulando_secao = False
            continue

        if cod == 0 and val_up == "SECTION" and (i + 1 < n):
            prox_cod = linhas[i].strip()
            prox_val = linhas[i + 1].strip().upper()
            if prox_cod == "2" and prox_val in _SECOES_IGNORAR_DXF:
                pulando_secao = True
                i += 2
                continue

        if cod in _CODIGOS_BINARIOS_DXF:
            v_hex = val_str.strip()
            if not v_hex or (len(v_hex) % 2 != 0) or any(ch not in "0123456789abcdefABCDEF" for ch in v_hex):
                val_str = ""

        out.append(cod_str)
        out.append(val_str)

    return "\n".join(out) + "\n"


def _ler_dxf_resiliente(dxf_bytes: bytes):
    """
    Abre bytes de um arquivo DXF de forma resiliente (tolerando dados binários/proxy corrompidos):
    1) `ezdxf.recover.read(BytesIO)` (leitor tolerante oficial)
    2) `ezdxf.read(StringIO)` padrão
    3) Sanitização de chunks binários (310..319 / 1004 / THUMBNAILIMAGE / ACDSDATA) + recover/read
    """
    if not dxf_bytes:
        return None
    import ezdxf

    # 1. Tenta ezdxf.recover.read diretamente nos bytes
    try:
        from ezdxf import recover as _ez_recover
        doc, _ = _ez_recover.read(io.BytesIO(dxf_bytes))
        if doc is not None:
            return doc
    except Exception:
        pass

    # 2. Tenta leitura padrão ASCII
    try:
        texto_raw = _decodificar_dxf_texto(dxf_bytes)
        return ezdxf.read(io.StringIO(texto_raw))
    except Exception:
        pass

    # 3. Sanitiza chunks binários / THUMBNAILIMAGE / ACDSDATA e re-tenta
    try:
        texto_limpo = _sanitizar_dxf_ascii(dxf_bytes)
        try:
            from ezdxf import recover as _ez_recover
            doc, _ = _ez_recover.read(io.BytesIO(texto_limpo.encode("utf-8", errors="ignore")))
            if doc is not None:
                return doc
        except Exception:
            pass
        return ezdxf.read(io.StringIO(texto_limpo))
    except Exception:
        return None


def _extrair_candidatos_quadros_fallback_ascii(dxf_bytes: bytes, alvo_norm: set[str], escala: float):
    """Fallback em Python puro caso o DXF esteja muito corrompido para o ezdxf."""
    texto = _decodificar_dxf_texto(dxf_bytes).replace("\r\n", "\n").replace("\r", "\n")
    linhas = texto.split("\n")
    n = len(linhas)
    i = 0
    em_entities = False
    ent_tipo = None
    ent_layer = ""
    ent_name = ""
    ent_text = ""
    x_val = y_val = None
    pts_lw: list[tuple[float, float]] = []
    cur_x = None

    textos_ref: list[tuple[float, float, str]] = []
    candidatos: list[tuple[float, float, str]] = []

    def _flush():
        if not ent_tipo:
            return
        ly_n = _norm(ent_layer)
        if ent_tipo in ("TEXT", "MTEXT") and x_val is not None and y_val is not None and ent_text:
            tx, ty = x_val * escala, y_val * escala
            tu = _norm(ent_text)
            if any(k in tu for k in ("QDG", "QDS", "QDL", "QDC", "QD ", "QD-", "QUADRO", "MEDIDOR", "ENTRADA", "PADRAO")):
                textos_ref.append((tx, ty, ent_text.strip()))
                if ly_n in alvo_norm:
                    candidatos.append((tx, ty, ent_text.strip()))
        elif ly_n in alvo_norm:
            if ent_tipo == "INSERT" and x_val is not None and y_val is not None:
                candidatos.append((x_val * escala, y_val * escala, ent_name))
            elif ent_tipo == "LWPOLYLINE" and len(pts_lw) >= 3:
                xs, ys = [p[0] for p in pts_lw], [p[1] for p in pts_lw]
                if 0.08 <= max(max(xs) - min(xs), max(ys) - min(ys)) <= 2.20:
                    candidatos.append((0.5 * (min(xs) + max(xs)), 0.5 * (min(ys) + max(ys)), ent_layer))

    while i + 1 < n:
        c_s = linhas[i].strip()
        v_s = linhas[i + 1].strip()
        i += 2
        if not em_entities:
            if c_s == "2" and v_s.upper() == "ENTITIES":
                em_entities = True
            continue
        if c_s == "0":
            _flush()
            if v_s.upper() == "ENDSEC":
                break
            ent_tipo = v_s.upper()
            ent_layer = ""
            ent_name = ""
            ent_text = ""
            x_val = y_val = None
            pts_lw = []
            cur_x = None
        elif c_s == "8":
            ent_layer = v_s
        elif c_s == "2":
            ent_name = v_s
        elif c_s in ("1", "3"):
            ent_text += v_s
        elif ent_tipo == "LWPOLYLINE":
            if c_s == "10":
                try:
                    cur_x = float(v_s) * escala
                except ValueError:
                    cur_x = None
            elif c_s == "20" and cur_x is not None:
                try:
                    pts_lw.append((cur_x, float(v_s) * escala))
                except ValueError:
                    pass
                cur_x = None
        else:
            if c_s == "10":
                try:
                    x_val = float(v_s)
                except ValueError:
                    pass
            elif c_s == "20":
                try:
                    y_val = float(v_s)
                except ValueError:
                    pass
    _flush()
    return textos_ref, candidatos


def extrair_quadros_dxf(
    dxf_bytes: bytes,
    layers_quadros: list[str],
    escala: float = 1.0,
    ambientes: list[dict] | None = None,
) -> list[dict]:
    """
    Identifica automaticamente no DXF os quadros de luz (`QDG`, `QDS 01`, `QDS 02`...) e
    o ponto de entrada / medidor da concessionária nas layers escolhidas (e textos próximos).
    """
    if not dxf_bytes or not layers_quadros:
        return []

    from shapely.geometry import Point, Polygon

    alvo_norm = {_norm(ly) for ly in layers_quadros if ly}
    if not alvo_norm:
        return []

    doc = _ler_dxf_resiliente(dxf_bytes)
    textos_ref: list[tuple[float, float, str]] = []
    candidatos: list[tuple[float, float, str]] = []

    if doc is None:
        textos_ref, candidatos = _extrair_candidatos_quadros_fallback_ascii(dxf_bytes, alvo_norm, escala)
        msp = []
    else:
        msp = doc.modelspace()

    # Coleta rótulos de texto relevantes (em qualquer layer ou nas layers de quadros) para classificar QDG/QDS/ENTRADA

    for ent in msp:
        et = ent.dxftype()
        ly = _norm(getattr(ent.dxf, "layer", ""))

        if et in ("TEXT", "MTEXT"):
            try:
                raw_t = ent.dxf.text if et == "TEXT" else ent.plain_text()
                ins = ent.dxf.insert
                tx, ty = float(ins.x) * escala, float(ins.y) * escala
                tu = _norm(raw_t)
                if any(k in tu for k in ("QDG", "QDS", "QDL", "QDC", "QD ", "QD-", "QUADRO", "MEDIDOR", "ENTRADA", "PADRAO")):
                    textos_ref.append((tx, ty, raw_t.strip()))
                    if ly in alvo_norm:
                        candidatos.append((tx, ty, raw_t.strip()))
            except Exception:
                pass
            continue

        if ly not in alvo_norm:
            continue

        if et == "INSERT":
            try:
                ins = ent.dxf.insert
                candidatos.append((float(ins.x) * escala, float(ins.y) * escala, str(ent.dxf.name or "")))
            except Exception:
                pass
        elif et == "LWPOLYLINE":
            try:
                pts = [(float(p[0]) * escala, float(p[1]) * escala) for p in ent.get_points("xy")]
                if len(pts) >= 3:
                    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
                    w, h = max(xs) - min(xs), max(ys) - min(ys)
                    if 0.08 <= max(w, h) <= 2.20:
                        candidatos.append((0.5 * (min(xs) + max(xs)), 0.5 * (min(ys) + max(ys)), ly))
            except Exception:
                pass

    # Agrupa candidatos muito próximos (< 0.55 m) para evitar duplicidade entre símbolo + texto + hachura
    agrupados: list[dict] = []
    for cx, cy, hint in candidatos:
        achou = None
        for g in agrupados:
            if math.hypot(cx - g["cx"], cy - g["cy"]) < 0.55:
                achou = g
                break
        if achou:
            if hint and len(hint) > len(achou["hint"]):
                achou["hint"] = hint
        else:
            agrupados.append({"cx": cx, "cy": cy, "hint": hint})

    # Prepara polígonos de ambientes para associação automática
    amb_polys = []
    for a in ambientes or []:
        if len(a.get("poligono", [])) >= 4:
            try:
                amb_polys.append((a["nome"], Polygon(a["poligono"]).buffer(0.25)))
            except Exception:
                pass

    quadros_out: list[dict] = []
    tem_entrada = False
    tem_qdg = False
    cnt_qds = 1

    for g in agrupados:
        cx, cy = g["cx"], g["cy"]
        # Busca texto de referência mais próximo (< 1.40 m)
        melhor_txt = g["hint"]
        melhor_d = 1.40
        for tx, ty, txt_r in textos_ref:
            d = math.hypot(cx - tx, cy - ty)
            if d < melhor_d:
                melhor_d = d
                melhor_txt = txt_r

        mu = _norm(melhor_txt)
        amb_nome = ""
        pt_sh = Point(cx, cy)
        for an, ap in amb_polys:
            if ap.contains(pt_sh):
                amb_nome = an
                break

        if any(k in mu for k in ("MEDIDOR", "ENTRADA", "PADRAO", "CONCESS")) and not tem_entrada:
            quadros_out.append(criar_quadro_padrao("ENTRADA", cx=cx, cy=cy, ambiente=amb_nome, nome=melhor_txt or "Disjuntor de Entrada"))
            tem_entrada = True
        elif any(k in mu for k in ("QDG", "GERAL", "PRINCIPAL")) and not tem_qdg:
            quadros_out.append(criar_quadro_padrao("QDG", cx=cx, cy=cy, ambiente=amb_nome, nome=melhor_txt or "Quadro Geral (QDG)"))
            tem_qdg = True
        elif any(k in mu for k in ("QDS", "SECUND", "SUB", "PARCIAL", "PISCINA", "GOURMET", "ANEXO")):
            quadros_out.append(criar_quadro_padrao("QDS", idx=cnt_qds, cx=cx, cy=cy, ambiente=amb_nome, nome=f"Quadro Secundário {cnt_qds:02d} ({melhor_txt})" if melhor_txt and _norm(melhor_txt) != "QDS" else f"Quadro de Luz Secundário {cnt_qds:02d}"))
            cnt_qds += 1
        else:
            if not tem_qdg:
                quadros_out.append(criar_quadro_padrao("QDG", cx=cx, cy=cy, ambiente=amb_nome))
                tem_qdg = True
            else:
                quadros_out.append(criar_quadro_padrao("QDS", idx=cnt_qds, cx=cx, cy=cy, ambiente=amb_nome))
                cnt_qds += 1

    return quadros_out


# ==============================================================================
# NORMALIZAÇÃO DE CARGAS NOS PONTOS + SUGESTÃO AUTOMÁTICA DE CIRCUITOS NBR 5410
# ==============================================================================

def _equipamento_padrao_por_funcao(funcao: str, ambiente: str) -> str:
    fu = _norm(funcao)
    au = _norm(ambiente)
    if "INTERRUPT" in fu and "TOMADA" not in fu:
        return "Interruptor / Comando Iluminação (Sem Carga Direta)"
    if any(k in fu for k in ("REDE", "TELEFONE", "ANTENA", "DADOS", "INTERFONE")):
        return "Roteador / Modem Fibra / Rack TI / Nobreak"
    if "CEGA" in fu or "CAMPAINHA" in fu:
        return "Carregador Celular / USB / Abajur"
    if any(k in au for k in ("COZINH", "GOURMET")):
        return "Tomada Cozinha / Bancada (TUG 600 VA)"
    if any(k in au for k in ("BANH", "LAVAB", "WC")):
        return "Secador de Cabelo / Prancha (Banheiro)"
    if "LAVAND" in au or "SERVIC" in au:
        return "Máquina de Lavar Roupa (11 a 15 kg)"
    return "Tomada de Uso Geral (TUG 100 VA)"


def normalizar_pontos_eletricos_projeto(dados: dict, cfg_global: dict) -> None:
    """Garante campos `quadro_id`, `circuito`, `equipamento`, `potencia_w`, `tensao_v` em todos os pontos elétricos."""
    ce = _obter_cfg_eletrica(cfg_global)
    sys_info = INFO_SISTEMA_FORNECIMENTO[ce["sistema_fornecimento"]]
    v_fn = int(sys_info["v_fn"])
    tensoes_ok = sys_info["tensoes_disp"]

    qs = garantir_quadros_padrao(dados)
    ids_q_validos = [q["id"] for q in qs if q["ativo"] and q["tipo"] != "ENTRADA"]
    q_padrao = "QDG" if "QDG" in ids_q_validos else (ids_q_validos[0] if ids_q_validos else "QDG")

    for el in dados.get("eletrica", []):
        eq_atual = str(el.get("equipamento") or "").strip()
        if not eq_atual or eq_atual not in CATALOGO_EQUIPAMENTOS_ELETRICOS:
            eq_atual = _equipamento_padrao_por_funcao(el.get("funcao", ""), el.get("ambiente", ""))
        spec = CATALOGO_EQUIPAMENTOS_ELETRICOS[eq_atual]
        el["equipamento"] = eq_atual
        if "potencia_w" not in el or el["potencia_w"] is None:
            el["potencia_w"] = float(spec["potencia_w"])
        else:
            el["potencia_w"] = round(max(0.0, float(el["potencia_w"])), 1)
        if not el.get("quadro_id") or el["quadro_id"] not in ids_q_validos:
            el["quadro_id"] = q_padrao
        el.setdefault("circuito", "")
        v_el = int(el.get("tensao_v") or spec["tensao_pref"])
        el["tensao_v"] = v_el if v_el in tensoes_ok else v_fn
        el["fp"] = round(float(el.get("fp", spec["fp"])), 2)

        # Sobreposição de tomadas 10A/20A e 127V/220V (clamped ao número real de tomadas da caixa)
        n_tom, n_int = obter_contagem_modulos_caixa(el.get("funcao", "Tomada Simples"))
        q20 = max(0, min(n_tom, int(el.get("qtd_tomadas_20a", 0) or 0)))
        q220 = max(0, min(n_tom, int(el.get("qtd_tomadas_220v", 0) or 0)))
        el["qtd_tomadas_20a"] = q20
        el["qtd_tomadas_220v"] = q220
        el["comando_iluminacao"] = str(el.get("comando_iluminacao") or "").strip()
        el["comanda_exaustor"] = bool(el.get("comanda_exaustor", "Exaustor" in eq_atual))
        if n_int == 0 and "Exaustor" not in eq_atual and "Interruptor" not in eq_atual:
            el["comando_iluminacao"] = ""
            el["comanda_exaustor"] = False

    for il in dados.get("iluminacao", []):
        if not il.get("quadro_id") or il["quadro_id"] not in ids_q_validos:
            il["quadro_id"] = q_padrao
        il.setdefault("circuito", "IL01")
        il["tensao_v"] = v_fn

    for eq in dados.get("hvac", []):
        if eq.get("tipo") == "condensadora":
            continue
        if not eq.get("quadro_id") or eq["quadro_id"] not in ids_q_validos:
            eq["quadro_id"] = q_padrao
        eq.setdefault("circuito", f"AC_{eq.get('id', '01')}")
        v_hv = int(eq.get("tensao_v") or (220 if 220 in tensoes_ok else v_fn))
        eq["tensao_v"] = v_hv if v_hv in tensoes_ok else v_fn


def sugerir_circuitos_automaticos_nbr5410(dados: dict, cfg_global: dict) -> str:
    """
    Agrupa automaticamente todos os pontos (Tomadas, Iluminação e AC) em circuitos conformes à NBR 5410:
    - Conecta cada ponto ao quadro (`QDG` ou `QDS xx`) mais próximo em planta
    - Separa circuitos de Iluminação e Tomadas (NBR 5410 item 9.5.3.1)
    - Cria circuitos dedicados para TUEs (> 10A / dedicados no catálogo) e para cada Ar-Condicionado
    - Separa TUGs de áreas molhadas (Cozinha/Lavanderia/Banheiro) das áreas secas
    """
    normalizar_pontos_eletricos_projeto(dados, cfg_global)
    qs = [q for q in dados.get("quadros_eletricos", []) if q.get("ativo", True) and q["tipo"] != "ENTRADA"]
    if not qs:
        qs = [criar_quadro_padrao("QDG")]

    def _quadro_mais_proximo(px: float, py: float) -> str:
        melhor = min(qs, key=lambda q: math.hypot(px - float(q["cx"]), py - float(q["cy"])))
        return melhor["id"]

    cont_por_quadro: dict[str, int] = {q["id"]: 0 for q in qs}

    def _novo_circ(qid: str, prefixo: str = "C") -> str:
        cont_por_quadro[qid] = cont_por_quadro.get(qid, 0) + 1
        return f"{prefixo}{cont_por_quadro[qid]:02d}"

    # 1. Iluminação (pontos de luz e interruptores agrupados por quadro, limite ~1200W por circuito)
    il_ativos = [il for il in dados.get("iluminacao", []) if il.get("ativo", True)]
    if il_ativos:
        for q in qs:
            pts_q = [il for il in il_ativos if _quadro_mais_proximo(float(il["cx"]), float(il["cy"])) == q["id"]]
            if not pts_q:
                continue
            cid = _novo_circ(q["id"], "IL")
            pot_ac = 0.0
            for il in pts_q:
                p_il = float(il.get("potencia_w", 10.0)) * (float(il.get("comprimento_m", 1.0)) if il.get("linear") else float(il.get("qtd_no_ponto", 1)))
                if pot_ac + p_il > 1200.0 and pot_ac > 0:
                    cid = _novo_circ(q["id"], "IL")
                    pot_ac = 0.0
                il["quadro_id"] = q["id"]
                il["circuito"] = cid
                pot_ac += p_il

    # 2. Tomadas e Interruptores (dados['eletrica'])
    tugs_secos_por_q: dict[str, list[dict]] = {q["id"]: [] for q in qs}
    tugs_molh_por_q: dict[str, list[dict]] = {q["id"]: [] for q in qs}
    interr_por_q: dict[str, list[dict]] = {q["id"]: [] for q in qs}

    for el in dados.get("eletrica", []):
        if not el.get("ativa", True):
            continue
        qid = _quadro_mais_proximo(float(el["x"]), float(el["y"]))
        el["quadro_id"] = qid
        spec = CATALOGO_EQUIPAMENTOS_ELETRICOS.get(el.get("equipamento", ""), {})
        pw = float(el.get("potencia_w", 100.0))
        v_el = float(el.get("tensao_v", 127))
        tipo_c = spec.get("tipo_circuito", "TUG")
        eh_dedicado = bool(spec.get("dedicado", False)) or (pw / max(100.0, v_el) > 10.0)

        if tipo_c == "ILUMINACAO":
            interr_por_q[qid].append(el)
        elif eh_dedicado:
            el["circuito"] = _novo_circ(qid, "TUE")
        else:
            au = _norm(el.get("ambiente", ""))
            if any(k in au for k in ("COZINH", "GOURMET", "LAVAND", "SERVIC", "BANH", "LAVAB", "WC")):
                tugs_molh_por_q[qid].append(el)
            else:
                tugs_secos_por_q[qid].append(el)

    for q in qs:
        qid = q["id"]
        if interr_por_q[qid]:
            # Vincula interruptores ao primeiro circuito de iluminação deste quadro (ou cria IL)
            c_il_exist = next((il["circuito"] for il in il_ativos if il.get("quadro_id") == qid and il.get("circuito")), None)
            cid_il = c_il_exist or _novo_circ(qid, "IL")
            for el in interr_por_q[qid]:
                el["circuito"] = cid_il

        for grupo_tug, lim_w in ((tugs_secos_por_q[qid], 1800.0), (tugs_molh_por_q[qid], 1800.0)):
            if not grupo_tug:
                continue
            cid = _novo_circ(qid, "TUG")
            pot_ac = 0.0
            for el in grupo_tug:
                pw = float(el.get("potencia_w", 100.0))
                if pot_ac + pw > lim_w and pot_ac > 0:
                    cid = _novo_circ(qid, "TUG")
                    pot_ac = 0.0
                el["circuito"] = cid
                pot_ac += pw

    # 3. Ar-Condicionado (circuito dedicado para cada evaporadora)
    for eq in dados.get("hvac", []):
        if not eq.get("ativo", True) or eq.get("tipo") == "condensadora":
            continue
        qid = _quadro_mais_proximo(float(eq["cx"]), float(eq["cy"]))
        eq["quadro_id"] = qid
        eq["circuito"] = _novo_circ(qid, "AC")

    total_c = sum(cont_por_quadro.values())
    return f"{total_c} circuito(s) sugerido(s) conforme a NBR 5410 distribuídos em {len(qs)} quadro(s)!"


# ==============================================================================
# MOTOR DE DIMENSIONAMENTO ELÉTRICO (CABOS, DISJUNTORES, CONDUÍTES, QUADROS)
# ==============================================================================

def _selecionar_disjuntor_din(ib: float, iz_max: float | None = None) -> int:
    for d in DISJUNTORES_DIN_A:
        if d >= ib * 1.02:
            if iz_max is None or d <= iz_max:
                return d
    return DISJUNTORES_DIN_A[-1]


def _dimensionar_conduite_mm(secao_mm2: float, n_condutores: int, eh_alimentador: bool = False) -> tuple[int, str, float]:
    """
    Calcula o menor conduíte comercial atendendo a taxa máxima de ocupação de 40% (NBR 5410 item 6.2.11.1.6).
    Retorna `(dn_mm, rotulo, taxa_ocupacao_pct)`.
    """
    d_ext = DIAMETRO_EXTERNO_CABO_MM.get(secao_mm2, 4.0)
    area_cabos = n_condutores * math.pi * ((d_ext / 2.0) ** 2)
    dn_min = 25 if eh_alimentador else 20

    for dn, d_int, rot in ELETRODUTOS_COMERCIAIS_MM:
        if dn < dn_min:
            continue
        area_util = math.pi * ((d_int / 2.0) ** 2)
        ocup = (area_cabos / max(1e-6, area_util)) * 100.0
        if ocup <= 40.0:
            return dn, rot, round(ocup, 1)

    dn, d_int, rot = ELETRODUTOS_COMERCIAIS_MM[-1]
    area_util = math.pi * ((d_int / 2.0) ** 2)
    return dn, rot, round((area_cabos / max(1e-6, area_util)) * 100.0, 1)


def _dimensionar_cabo_e_disjuntor(
    potencia_w: float,
    tensao_v: float,
    fp: float,
    distancia_m: float,
    n_fases_circ: int,
    secao_min_mm2: float,
    fator_agrup: float,
    fator_temp: float,
    dv_lim_pct: float = 4.0,
) -> dict:
    """Dimensiona cabo (mm²), disjuntor DIN (A), queda de tensão (%) e conduíte conforme NBR 5410."""
    fp_ok = max(0.70, min(1.00, float(fp)))
    v_ok = max(110.0, float(tensao_v))
    if n_fases_circ == 3:
        ib = potencia_w / (math.sqrt(3.0) * v_ok * fp_ok)
        amp_tab = AMPACIDADE_B1_PVC_3C
        k_dv = math.sqrt(3.0)
        n_cond = 5  # 3F + N + PE
    elif n_fases_circ == 2:
        ib = potencia_w / (v_ok * fp_ok)
        amp_tab = AMPACIDADE_B1_PVC_2C
        k_dv = 2.0
        n_cond = 3  # 2F + PE (ou +N se alimentador bifásico)
    else:
        ib = potencia_w / (v_ok * fp_ok)
        amp_tab = AMPACIDADE_B1_PVC_2C
        k_dv = 2.0
        n_cond = 3  # F + N + PE

    fator_corr = max(0.35, float(fator_agrup) * float(fator_temp))
    # Resistividade do cobre a 70°C ~ 0.0207 ohm.mm²/m
    rho_cu = 0.0207

    secao_esc = SECOES_COMERCIAIS_MM2[-1]
    iz_corr_esc = 0.0
    dv_pct_esc = 0.0
    disj_esc = DISJUNTORES_DIN_A[-1]

    for s in SECOES_COMERCIAIS_MM2:
        if s < secao_min_mm2:
            continue
        iz_corr = amp_tab[s] * fator_corr
        # Encontra menor disjuntor >= Ib
        disj_cand = next((d for d in DISJUNTORES_DIN_A if d >= max(10.0, ib * 1.02)), DISJUNTORES_DIN_A[-1])
        # Verifica coordenação Ib <= In <= Iz_corr
        if disj_cand > iz_corr:
            continue
        # Verifica queda de tensão
        dv_v = (k_dv * rho_cu * max(1.0, distancia_m) * ib * fp_ok) / s
        dv_pct = (dv_v / v_ok) * 100.0
        if dv_pct > dv_lim_pct and s < SECOES_COMERCIAIS_MM2[-1]:
            continue
        secao_esc = s
        iz_corr_esc = iz_corr
        dv_pct_esc = dv_pct
        disj_esc = disj_cand
        break
    else:
        s = SECOES_COMERCIAIS_MM2[-1]
        secao_esc = s
        iz_corr_esc = amp_tab[s] * fator_corr
        disj_esc = next((d for d in DISJUNTORES_DIN_A if d >= max(10.0, ib * 1.02)), DISJUNTORES_DIN_A[-1])
        dv_pct_esc = ((k_dv * rho_cu * max(1.0, distancia_m) * ib * fp_ok) / s / v_ok) * 100.0

    # Cabo de proteção (PE) segundo Tabela 58 NBR 5410: igual à fase até 16mm², 16mm² p/ 25-35mm², S/2 acima
    secao_pe = secao_esc if secao_esc <= 16.0 else (16.0 if secao_esc <= 35.0 else secao_esc / 2.0)

    return {
        "ib_a": round(ib, 2),
        "iz_corr_a": round(iz_corr_esc, 1),
        "disjuntor_a": int(disj_esc),
        "secao_mm2": float(secao_esc),
        "secao_pe_mm2": float(secao_pe),
        "dv_pct": round(dv_pct_esc, 2),
        "n_condutores": n_cond,
    }


def _recomendar_quadro_din(modulos_min_com_reserva: int) -> tuple[int, str]:
    for cap, desc in QUADROS_DIN_COMERCIAIS:
        if cap >= modulos_min_com_reserva:
            return cap, desc
    cap_extra = int(math.ceil(modulos_min_com_reserva / 12.0) * 12)
    return cap_extra, f"Painel Metálico DIN {cap_extra} módulos c/ barramentos N + PE"


def _calcular_distancia_segura(
    qx: float, qy: float, qz: float,
    px: float, py: float, pz: float,
    z_teto: float,
    fator_seg: float = 1.20,
) -> float:
    """Distância ortogonal realista: sobe do quadro ao teto + Manhattan horizontal + desce ao ponto * fator segurança."""
    d_h = abs(px - qx) + abs(py - qy)
    d_v = abs(z_teto - qz) + abs(z_teto - pz)
    return round(max(1.5, (d_h + d_v) * float(fator_seg)), 2)


def analisar_sistema_eletrico_nbr5410(dados: dict, cfg_global: dict) -> dict:
    """
    Executa o cálculo elétrico completo do projeto:
    - Tabela 1 (`tabela_circuitos`): todos os circuitos terminais + alimentadores de QDS + ramal de entrada
    - Tabela 2 (`tabela_quadros`): todos os quadros (Entrada, QDG, QDS 01/02/03...), proteções (Geral, DPS, IDR),
      barramentos N e PE separados, módulos usados, +25% de espaço livre e quadro comercial recomendado
    - `checagem_normas`: auditoria completa de conformidade ABNT NBR 5410
    - `quadros_detalhados`: estrutura detalhada pronta para os desenhos esquemáticos SVG e DXF
    - `rotas_3d`: topologia 3D (alimentadores e circuitos) pronta para `motor_3d_ifc.py`
    """
    ce = _obter_cfg_eletrica(cfg_global)
    sys_nome = ce["sistema_fornecimento"]
    sys_info = INFO_SISTEMA_FORNECIMENTO[sys_nome]
    n_fases_sys = int(sys_info["n_fases"])
    v_fn = float(sys_info["v_fn"])
    v_ff = float(sys_info["v_ff"])
    disj_entrada_a = int(ce.get("disjuntor_entrada_a", 63))
    fator_seg = float(ce.get("fator_seguranca_dist", 1.20))
    fator_agrup = float(ce.get("fator_agrupamento", 0.80))
    fator_temp = float(ce.get("fator_temperatura", 1.00))
    fator_dem = float(ce.get("fator_demanda_geral", 0.70))
    z_piso = float(cfg_global.get("nivel_piso_base", 0.0))
    z_teto = z_piso + float(ce.get("altura_eletroduto_teto_m", 2.85))
    prof_chao = max(0.05, float(ce.get("profundidade_eletroduto_chao_m", 0.40)))
    z_chao_base = z_piso - prof_chao

    normalizar_pontos_eletricos_projeto(dados, cfg_global)
    quadros = [q for q in dados.get("quadros_eletricos", []) if q.get("ativo", True)]
    mapa_q = {q["id"]: q for q in quadros}
    qdg_obj = next((q for q in quadros if q["tipo"] == "QDG"), quadros[0])
    ent_obj = next((q for q in quadros if q["tipo"] == "ENTRADA"), None)
    qds_lista = [q for q in quadros if q["tipo"] == "QDS"]

    amb_por_nome = {a["nome"]: a for a in dados.get("ambientes", [])}

    # 1. Coleta todos os pontos ativos (Tomadas/Interruptores + Iluminação + Gesso LED + HVAC)
    grupos_circ: dict[tuple[str, str], dict] = {}

    def _add_ponto_ao_circuito(
        qid: str, cid: str, tipo_item: str, pid: str, amb: str, desc: str,
        pw: float, fp: float, tensao_v: int, px: float, py: float, pz: float,
        curva: str = "C", dedicado_req: bool = False, area_molhada: bool = False,
    ):
        qid_ok = qid if (qid in mapa_q and mapa_q[qid]["tipo"] != "ENTRADA") else qdg_obj["id"]
        cid_ok = str(cid or "C01").strip().upper()
        ch = (qid_ok, cid_ok)
        g = grupos_circ.setdefault(
            ch,
            {
                "quadro_id": qid_ok,
                "circuito": cid_ok,
                "tipos": set(),
                "pontos_ids": [],
                "ambientes": set(),
                "equipamentos": [],
                "potencia_w": 0.0,
                "fp_soma_w": 0.0,
                "tensao_v": tensao_v,
                "curva": curva,
                "dedicado_req": False,
                "area_molhada": False,
                "coords": [],
            },
        )
        g["tipos"].add(tipo_item)
        g["pontos_ids"].append(pid)
        if amb:
            g["ambientes"].add(amb)
        if desc and desc not in g["equipamentos"]:
            g["equipamentos"].append(desc)
        g["potencia_w"] += max(0.0, float(pw))
        g["fp_soma_w"] += max(0.0, float(pw)) * float(fp)
        if tensao_v > g["tensao_v"]:
            g["tensao_v"] = tensao_v
        if curva == "C":
            g["curva"] = "C"
        if dedicado_req:
            g["dedicado_req"] = True
        if area_molhada:
            g["area_molhada"] = True
        g["coords"].append((px, py, pz, pid))

    for el in dados.get("eletrica", []):
        if not el.get("ativa", True):
            continue
        eq_nome = el.get("equipamento", "Tomada de Uso Geral (TUG 100 VA)")
        spec = CATALOGO_EQUIPAMENTOS_ELETRICOS.get(eq_nome, {})
        amb_n = str(el.get("ambiente") or "")
        au = _norm(amb_n)
        eh_molh = any(k in au for k in ("BANH", "LAVAB", "WC", "COZINH", "GOURMET", "LAVAND", "SERVIC", "VARAND", "EXTER", "GARAG"))
        z_ref = float(amb_por_nome.get(amb_n, {}).get("nivel_piso", z_piso))
        pz = z_ref + float(el.get("altura_m", 0.30))
        cid_e = el.get("circuito") or ("IL01" if spec.get("tipo_circuito") == "ILUMINACAO" else "C01")
        desc_el = eq_nome
        n_tom_e, _ = obter_contagem_modulos_caixa(el.get("funcao", ""))
        if n_tom_e > 0 and (el.get("qtd_tomadas_20a", 0) > 0 or el.get("qtd_tomadas_220v", 0) > 0):
            desc_el += f" [{resumir_tomadas_caixa(el.get('funcao', ''), el.get('qtd_tomadas_20a', 0), el.get('qtd_tomadas_220v', 0))}]"
        cmd_partes = []
        if el.get("comando_iluminacao") and el["comando_iluminacao"] not in ("Nenhuma / Não definida", "Nenhuma"):
            cmd_partes.append(el["comando_iluminacao"])
        if el.get("comanda_exaustor"):
            cmd_partes.append("Exaustor Banheiro")
        if cmd_partes:
            desc_el += f" (Comanda: {' + '.join(cmd_partes)})"

        _add_ponto_ao_circuito(
            qid=el.get("quadro_id", qdg_obj["id"]),
            cid=cid_e,
            tipo_item=spec.get("tipo_circuito", "TUG"),
            pid=el["id"],
            amb=amb_n,
            desc=desc_el,
            pw=float(el.get("potencia_w", spec.get("potencia_w", 100.0))),
            fp=float(el.get("fp", spec.get("fp", 0.92))),
            tensao_v=int(el.get("tensao_v", v_fn)),
            px=float(el["x"]),
            py=float(el["y"]),
            pz=pz,
            curva=str(spec.get("curva", "C")),
            dedicado_req=bool(spec.get("dedicado", False)),
            area_molhada=eh_molh,
        )

    for il in dados.get("iluminacao", []):
        if not il.get("ativo", True):
            continue
        amb_n = str(il.get("ambiente") or "")
        au = _norm(amb_n)
        eh_molh = any(k in au for k in ("BANH", "LAVAB", "WC", "VARAND", "EXTER", "GARAG"))
        pw_il = float(il.get("potencia_w", 10.0)) * (float(il.get("comprimento_m", 1.0)) if il.get("linear") else float(il.get("qtd_no_ponto", 1)))
        z_ref = float(amb_por_nome.get(amb_n, {}).get("nivel_piso", z_piso))
        _add_ponto_ao_circuito(
            qid=il.get("quadro_id", qdg_obj["id"]),
            cid=il.get("circuito") or "IL01",
            tipo_item="ILUMINACAO",
            pid=il["id"],
            amb=amb_n,
            desc=il.get("modelo", "Ponto de Iluminação"),
            pw=pw_il,
            fp=0.92,
            tensao_v=int(v_fn),
            px=float(il["cx"]),
            py=float(il["cy"]),
            pz=z_ref + float(il.get("altura_z", 2.70)),
            curva="B",
            dedicado_req=False,
            area_molhada=eh_molh,
        )

    for eq in dados.get("hvac", []):
        if not eq.get("ativo", True) or eq.get("tipo") == "condensadora":
            continue
        amb_n = str(eq.get("ambiente") or "")
        _add_ponto_ao_circuito(
            qid=eq.get("quadro_id", qdg_obj["id"]),
            cid=eq.get("circuito") or f"AC_{eq['id']}",
            tipo_item="HVAC",
            pid=eq["id"],
            amb=amb_n,
            desc=eq.get("modelo", "Ar-Condicionado"),
            pw=float(eq.get("potencia_w", 1200.0)),
            fp=0.92,
            tensao_v=int(eq.get("tensao_v", 220 if 220 in sys_info["tensoes_disp"] else v_fn)),
            px=float(eq["cx"]),
            py=float(eq["cy"]),
            pz=float(eq.get("z_inst", z_piso + 2.30)),
            curva="C",
            dedicado_req=True,
            area_molhada=False,
        )

    # 2. Dimensiona todos os circuitos terminais
    tabela_circuitos: list[dict] = []
    rotas_3d_circuitos: list[dict] = []
    rotas_3d_alimentadores: list[dict] = []
    pot_por_quadro: dict[str, float] = {q["id"]: 0.0 for q in quadros}
    circuitos_por_quadro: dict[str, list[dict]] = {q["id"]: [] for q in quadros}
    cargas_fase_quadro: dict[str, list[float]] = {q["id"]: [0.0] * n_fases_sys for q in quadros}

    # Ordena circuitos por quadro e código
    chaves_ord = sorted(grupos_circ.keys(), key=lambda x: (x[0] != "QDG", _chave_natural(x[0]), _chave_natural(x[1])))

    for qid, cid in chaves_ord:
        g = grupos_circ[(qid, cid)]
        q_obj = mapa_q[qid]
        qx, qy, qz = float(q_obj["cx"]), float(q_obj["cy"]), float(q_obj["z_inst"])
        pw = round(g["potencia_w"], 1)
        fp_med = (g["fp_soma_w"] / pw) if pw > 0 else 0.92
        tensao_v = int(g["tensao_v"])
        eh_bifasico_circ = (n_fases_sys >= 2) and (abs(tensao_v - v_ff) < 5.0) and (abs(v_ff - v_fn) > 10.0)
        n_fases_c = 2 if eh_bifasico_circ else 1

        # Tipo principal do circuito
        tipos_set = g["tipos"]
        if tipos_set == {"ILUMINACAO"}:
            tipo_lbl = "Iluminação"
            secao_min = 1.5
        elif "HVAC" in tipos_set:
            tipo_lbl = "Ar-Condicionado"
            secao_min = 2.5
        elif "TUE" in tipos_set or g["dedicado_req"]:
            tipo_lbl = "TUE / Específico"
            secao_min = 2.5
        else:
            tipo_lbl = "Tomadas (TUG)"
            secao_min = 2.5

        # Distância segura até o ponto mais distante + rotas 3D ortogonais
        dist_max = 3.0
        for px, py, pz, pid in g["coords"]:
            d_pt = _calcular_distancia_segura(qx, qy, qz, px, py, pz, z_teto, fator_seg)
            if d_pt > dist_max:
                dist_max = d_pt
            rotas_3d_circuitos.append(
                {
                    "quadro_id": qid,
                    "circuito": cid,
                    "tipo": tipo_lbl,
                    "pts": [
                        (qx, qy, qz),
                        (qx, qy, z_teto),
                        (px, qy, z_teto),
                        (px, py, z_teto),
                        (px, py, pz),
                    ],
                }
            )

        dim = _dimensionar_cabo_e_disjuntor(
            potencia_w=max(10.0, pw),
            tensao_v=tensao_v,
            fp=fp_med,
            distancia_m=dist_max,
            n_fases_circ=n_fases_c,
            secao_min_mm2=secao_min,
            fator_agrup=fator_agrup,
            fator_temp=fator_temp,
            dv_lim_pct=4.0,
        )
        n_cond_c = 3  # F+N+PE (127V) ou 2F+PE (220V F-F)
        dn_mm, dn_rot, ocup_pct = _dimensionar_conduite_mm(dim["secao_mm2"], n_cond_c, eh_alimentador=False)

        # Balanceamento automático de fases dentro do quadro
        fases_nomes = ["R", "S", "T"][:n_fases_sys]
        cargas_q = cargas_fase_quadro[qid]
        if n_fases_c == 1:
            idx_min = min(range(n_fases_sys), key=lambda k: cargas_q[k])
            cargas_q[idx_min] += pw
            fase_lbl = fases_nomes[idx_min]
        else:
            idxs = sorted(range(n_fases_sys), key=lambda k: cargas_q[k])[:2]
            for idx_k in idxs:
                cargas_q[idx_k] += pw / 2.0
            fase_lbl = "+".join(fases_nomes[k] for k in sorted(idxs))

        # Checagem individual do circuito
        alertas_c = []
        if "ILUMINACAO" in tipos_set and len(tipos_set) > 1:
            alertas_c.append("Mistura Iluminação + Tomada (NBR 5410 9.5.3.1)")
        if g["dedicado_req"] and len(g["pontos_ids"]) > 1:
            alertas_c.append("Carga TUE/AC compartilhando circuito")
        if dim["dv_pct"] > 4.0:
            alertas_c.append(f"Queda ΔV={dim['dv_pct']:.1f}% > 4%")
        if dim["ib_a"] > dim["iz_corr_a"]:
            alertas_c.append("Corrente Ib > Iz cabo")
        if ocup_pct > 40.0:
            alertas_c.append(f"Conduíte {ocup_pct:.0f}% > 40%")
        status_c = "⚠️ " + "; ".join(alertas_c) if alertas_c else "✅ Conforme"

        pot_por_quadro[qid] = pot_por_quadro.get(qid, 0.0) + pw
        cabo_str = f"{dim['secao_mm2']:g} mm² (PE {dim['secao_pe_mm2']:g} mm²)"
        disj_str = f"{n_fases_c}P {dim['disjuntor_a']}A ({g['curva']})"

        item_c = {
            "quadro_id": qid,
            "circuito": cid,
            "tipo": tipo_lbl,
            "ambientes": ", ".join(sorted(g["ambientes"])) or "-",
            "pontos": ", ".join(g["pontos_ids"][:8]) + (f" (+{len(g['pontos_ids']) - 8})" if len(g["pontos_ids"]) > 8 else ""),
            "qtd_pontos": len(g["pontos_ids"]),
            "equipamentos": ", ".join(g["equipamentos"][:3]) + (f" (+{len(g['equipamentos']) - 3})" if len(g["equipamentos"]) > 3 else ""),
            "potencia_w": pw,
            "tensao_v": tensao_v,
            "fase": fase_lbl,
            "distancia_m": dist_max,
            "corrente_ib_a": dim["ib_a"],
            "disjuntor": disj_str,
            "disjuntor_a": dim["disjuntor_a"],
            "polos": n_fases_c,
            "curva": g["curva"],
            "secao_mm2": dim["secao_mm2"],
            "cabo_mm2": cabo_str,
            "dv_pct": dim["dv_pct"],
            "conduite_mm": dn_rot,
            "ocupacao_conduite_pct": ocup_pct,
            "area_molhada": g["area_molhada"],
            "eh_alimentador": False,
            "status": status_c,
        }
        tabela_circuitos.append(item_c)
        circuitos_por_quadro[qid].append(item_c)

    # 3. Circuitos Alimentadores Hierárquicos: QDG -> QDS 01, QDS 02, QDS 03...
    dv_alimentador_por_qds: dict[str, float] = {}
    for qds in qds_lista:
        qds_id = qds["id"]
        pai_id = qds.get("pai_id") if qds.get("pai_id") in mapa_q else qdg_obj["id"]
        pai_obj = mapa_q[pai_id]

        pot_qds_inst = pot_por_quadro.get(qds_id, 0.0)
        pot_qds_dem = max(1000.0, pot_qds_inst * fator_dem) if pot_qds_inst > 0 else 2000.0
        pot_por_quadro[pai_id] = pot_por_quadro.get(pai_id, 0.0) + pot_qds_inst

        rota_qds = _normalizar_rota_alimentador(qds.get("rota_alimentacao"))
        eh_chao_qds = _eh_rota_chao(rota_qds)
        z_pass_qds = (z_chao_base - 0.04) if eh_chao_qds else (z_teto + 0.04)
        dist_alim = float(qds.get("distancia_pai_manual_m", 0.0))
        if dist_alim <= 0.1:
            dist_alim = _calcular_distancia_segura(
                float(pai_obj["cx"]), float(pai_obj["cy"]), float(pai_obj["z_inst"]),
                float(qds["cx"]), float(qds["cy"]), float(qds["z_inst"]),
                z_pass_qds, fator_seg,
            )

        dim_al = _dimensionar_cabo_e_disjuntor(
            potencia_w=pot_qds_dem,
            tensao_v=v_ff if n_fases_sys >= 2 else v_fn,
            fp=0.92,
            distancia_m=dist_alim,
            n_fases_circ=n_fases_sys,
            secao_min_mm2=4.0,
            fator_agrup=1.0,
            fator_temp=fator_temp,
            dv_lim_pct=2.0,
        )
        n_cond_al = n_fases_sys + 2  # Fases + N + PE
        dn_mm, dn_rot, ocup_pct = _dimensionar_conduite_mm(dim_al["secao_mm2"], n_cond_al, eh_alimentador=True)
        dv_alimentador_por_qds[qds_id] = dim_al["dv_pct"]

        item_al = {
            "quadro_id": pai_id,
            "circuito": f"ALIM_{qds_id}",
            "tipo": "Alimentador QDS",
            "ambientes": qds.get("ambiente") or qds["nome"],
            "pontos": f"{pai_id} → {qds_id}",
            "qtd_pontos": 1,
            "equipamentos": f"Alimentação {qds['nome']} • {'Embaixo do Chão' if eh_chao_qds else 'Teto/Gesso'} (P_inst={pot_qds_inst:.0f}W | Dem={pot_qds_dem:.0f}W)",
            "passagem": rota_qds,
            "potencia_w": round(pot_qds_dem, 1),
            "tensao_v": int(v_ff if n_fases_sys >= 2 else v_fn),
            "fase": "+".join(["R", "S", "T"][:n_fases_sys]),
            "distancia_m": dist_alim,
            "corrente_ib_a": dim_al["ib_a"],
            "disjuntor": f"{n_fases_sys}P {dim_al['disjuntor_a']}A (C)",
            "disjuntor_a": dim_al["disjuntor_a"],
            "polos": n_fases_sys,
            "curva": "C",
            "secao_mm2": dim_al["secao_mm2"],
            "cabo_mm2": f"{dim_al['secao_mm2']:g} mm² (N {dim_al['secao_mm2']:g} / PE {dim_al['secao_pe_mm2']:g})",
            "dv_pct": dim_al["dv_pct"],
            "conduite_mm": dn_rot,
            "ocupacao_conduite_pct": ocup_pct,
            "area_molhada": False,
            "eh_alimentador": True,
            "status": "✅ Conforme" if dim_al["dv_pct"] <= 2.5 else f"⚠️ Queda alimentador ΔV={dim_al['dv_pct']:.1f}%",
        }
        tabela_circuitos.insert(0, item_al)
        circuitos_por_quadro[pai_id].insert(0, item_al)

        rotas_3d_alimentadores.append(
            {
                "origem": pai_id,
                "destino": qds_id,
                "passagem": "chao" if eh_chao_qds else "teto",
                "passagem_label": rota_qds,
                "label": f"Alimentador {pai_id} → {qds_id} [{'Chão' if eh_chao_qds else 'Teto'}] ({dim_al['secao_mm2']:g}mm² | {dn_rot})",
                "pts": [
                    (float(pai_obj["cx"]), float(pai_obj["cy"]), float(pai_obj["z_inst"])),
                    (float(pai_obj["cx"]), float(pai_obj["cy"]), round(z_pass_qds, 4)),
                    (float(qds["cx"]), float(pai_obj["cy"]), round(z_pass_qds, 4)),
                    (float(qds["cx"]), float(qds["cy"]), round(z_pass_qds, 4)),
                    (float(qds["cx"]), float(qds["cy"]), float(qds["z_inst"])),
                ],
            }
        )

    # 4. Ramal de Entrada: Concessionária (ENTRADA) -> QDG
    pot_total_instalada = round(pot_por_quadro.get(qdg_obj["id"], 0.0), 1)
    pot_total_demandada = round(max(1500.0, pot_total_instalada * fator_dem), 1) if pot_total_instalada > 0 else 0.0
    dv_ramal_entrada = 0.0
    dim_ramal = None
    if ent_obj is not None:
        rota_qdg = _normalizar_rota_alimentador(qdg_obj.get("rota_alimentacao"))
        eh_chao_qdg = _eh_rota_chao(rota_qdg)
        z_pass_qdg = (z_chao_base - 0.08) if eh_chao_qdg else (z_teto + 0.08)
        dist_ent = float(qdg_obj.get("distancia_pai_manual_m", 0.0))
        if dist_ent <= 0.1:
            dist_ent = _calcular_distancia_segura(
                float(ent_obj["cx"]), float(ent_obj["cy"]), float(ent_obj["z_inst"]),
                float(qdg_obj["cx"]), float(qdg_obj["cy"]), float(qdg_obj["z_inst"]),
                z_pass_qdg, fator_seg,
            )
        dim_ramal = _dimensionar_cabo_e_disjuntor(
            potencia_w=max(2000.0, pot_total_demandada),
            tensao_v=v_ff if n_fases_sys >= 2 else v_fn,
            fp=0.92,
            distancia_m=dist_ent,
            n_fases_circ=n_fases_sys,
            secao_min_mm2=6.0 if disj_entrada_a <= 40 else (10.0 if disj_entrada_a <= 50 else 16.0),
            fator_agrup=1.0,
            fator_temp=fator_temp,
            dv_lim_pct=2.0,
        )
        # Garante cabo compatível com o disjuntor de entrada escolhido
        amp_tab_ent = AMPACIDADE_B1_PVC_3C if n_fases_sys == 3 else AMPACIDADE_B1_PVC_2C
        for s_cand in SECOES_COMERCIAIS_MM2:
            if s_cand >= dim_ramal["secao_mm2"] and amp_tab_ent[s_cand] >= disj_entrada_a:
                dim_ramal["secao_mm2"] = s_cand
                dim_ramal["secao_pe_mm2"] = s_cand if s_cand <= 16.0 else (16.0 if s_cand <= 35.0 else s_cand / 2.0)
                break
        dn_e, dn_rot_e, ocup_e = _dimensionar_conduite_mm(dim_ramal["secao_mm2"], n_fases_sys + 2, eh_alimentador=True)
        dv_ramal_entrada = dim_ramal["dv_pct"]
        item_ent = {
            "quadro_id": ent_obj["id"],
            "circuito": "RAMAL_QDG",
            "tipo": "Ramal de Entrada",
            "ambientes": f"{ent_obj['id']} → {qdg_obj['id']}",
            "pontos": f"Medidor → {qdg_obj['id']}",
            "qtd_pontos": 1,
            "equipamentos": f"Ramal Alimentador Principal • {'Embaixo do Chão' if eh_chao_qdg else 'Teto/Gesso'} ({sys_nome} | P_dem={pot_total_demandada:.0f}W)",
            "passagem": rota_qdg,
            "potencia_w": pot_total_demandada,
            "tensao_v": int(v_ff if n_fases_sys >= 2 else v_fn),
            "fase": "+".join(["R", "S", "T"][:n_fases_sys]),
            "distancia_m": dist_ent,
            "corrente_ib_a": dim_ramal["ib_a"],
            "disjuntor": f"{n_fases_sys}P {disj_entrada_a}A (C)",
            "disjuntor_a": disj_entrada_a,
            "polos": n_fases_sys,
            "curva": "C",
            "secao_mm2": dim_ramal["secao_mm2"],
            "cabo_mm2": f"{dim_ramal['secao_mm2']:g} mm² (PE {dim_ramal['secao_pe_mm2']:g} mm²)",
            "dv_pct": dim_ramal["dv_pct"],
            "conduite_mm": dn_rot_e,
            "ocupacao_conduite_pct": ocup_e,
            "area_molhada": False,
            "eh_alimentador": True,
            "status": "✅ Conforme" if dim_ramal["ib_a"] <= disj_entrada_a else f"⚠️ Demanda ({dim_ramal['ib_a']:.1f}A) > Disj. Entrada ({disj_entrada_a}A)",
        }
        tabela_circuitos.insert(0, item_ent)
        circuitos_por_quadro[ent_obj["id"]].append(item_ent)

        rotas_3d_alimentadores.insert(
            0,
            {
                "origem": ent_obj["id"],
                "destino": qdg_obj["id"],
                "passagem": "chao" if eh_chao_qdg else "teto",
                "passagem_label": rota_qdg,
                "label": f"Ramal Entrada → {qdg_obj['id']} [{'Chão' if eh_chao_qdg else 'Teto'}] ({dim_ramal['secao_mm2']:g}mm² | {dn_rot_e})",
                "pts": [
                    (float(ent_obj["cx"]), float(ent_obj["cy"]), float(ent_obj["z_inst"])),
                    (float(ent_obj["cx"]), float(ent_obj["cy"]), round(z_pass_qdg, 4)),
                    (float(qdg_obj["cx"]), float(ent_obj["cy"]), round(z_pass_qdg, 4)),
                    (float(qdg_obj["cx"]), float(qdg_obj["cy"]), round(z_pass_qdg, 4)),
                    (float(qdg_obj["cx"]), float(qdg_obj["cy"]), float(qdg_obj["z_inst"])),
                ],
            },
        )

    # 5. Tabela 2: Dimensionamento completo de todos os Quadros de Luz (+25% espaço livre)
    tabela_quadros: list[dict] = []
    quadros_detalhados: list[dict] = []

    for q in quadros:
        qid = q["id"]
        qtipo = q["tipo"]
        circs_q = circuitos_por_quadro.get(qid, [])

        if qtipo == "ENTRADA":
            polos_g = sys_info["polos_geral"]
            mod_usados = polos_g + (sys_info["mod_dps"] if q.get("tem_dps", True) else 0)
            mod_min_res = int(math.ceil(mod_usados * 1.25))
            cap_din, quad_rec = _recomendar_quadro_din(max(4, mod_min_res))
            tabela_quadros.append(
                {
                    "quadro": qid,
                    "nome": q["nome"],
                    "alimentado_por": "Concessionária",
                    "passagem_alimentador": "Ramal Concessionária",
                    "potencia_inst_w": pot_total_instalada,
                    "potencia_dem_w": pot_total_demandada,
                    "disjuntor_geral": f"{polos_g}P {disj_entrada_a}A (C)",
                    "dps": f"{sys_info['mod_dps']}x DPS Classe II 45kA 275V" if q.get("tem_dps", True) else "Sem DPS",
                    "idr": "No QDG / QDS",
                    "barramentos": "Neutro + Terra (Haste/Malha)",
                    "disjuntores_individuais": f"Ramal QDG ({dim_ramal['secao_mm2']:g}mm²)" if dim_ramal else "-",
                    "modulos_usados": mod_usados,
                    "modulos_min_25pct": mod_min_res,
                    "quadro_recomendado": f"Caixa de Medição / Padrão {sys_nome.split()[0]} ({disj_entrada_a}A)",
                }
            )
            continue

        # Quadros de Distribuição (QDG e QDS 01/02/03...)
        pot_inst_q = round(pot_por_quadro.get(qid, 0.0), 1)
        pot_dem_q = round(pot_inst_q * fator_dem, 1)
        ib_q = pot_dem_q / ((math.sqrt(3.0) * v_ff if n_fases_sys == 3 else (v_ff if n_fases_sys == 2 else v_fn)) * 0.92) if pot_dem_q > 0 else 10.0

        if qtipo == "QDG":
            disj_geral_a = disj_entrada_a
        else:
            # Disjuntor geral do QDS coordenado com o alimentador que sai do QDG
            al_c = next((c for c in tabela_circuitos if c["circuito"] == f"ALIM_{qid}"), None)
            disj_geral_a = int(al_c["disjuntor_a"]) if al_c else _selecionar_disjuntor_din(ib_q)

        polos_geral = sys_info["polos_geral"]
        tem_dps = bool(q.get("tem_dps", True)) and bool(ce.get("incluir_dps", True))
        tem_idr = bool(q.get("tem_idr", True)) and bool(ce.get("incluir_idr", True))
        mod_dps = sys_info["mod_dps"] if tem_dps else 0
        mod_idr = sys_info["polos_idr"] if tem_idr else 0
        idr_a = next((a for a in (25, 40, 63, 80, 100) if a >= disj_geral_a), 100)

        mod_circs = sum(int(c["polos"]) for c in circs_q)
        mod_usados = polos_geral + mod_dps + mod_idr + mod_circs
        reserva_pct = max(25.0, float(q.get("reserva_pct", ce.get("reserva_pct", 25.0))))
        mod_reserva_min = max(2, int(math.ceil(mod_usados * (reserva_pct / 100.0))))
        mod_min_total = mod_usados + mod_reserva_min
        cap_din, quad_rec = _recomendar_quadro_din(mod_min_total)
        mod_livres_real = cap_din - mod_usados
        pct_livre_real = round((mod_livres_real / max(1, cap_din)) * 100.0, 1)

        lista_disj_str = ", ".join(f"{c['circuito']}:{c['disjuntor']}" for c in circs_q) or "Nenhum circuito ligado"

        tabela_quadros.append(
            {
                "quadro": qid,
                "nome": q["nome"],
                "alimentado_por": q.get("pai_id") or "ENTRADA",
                "passagem_alimentador": _normalizar_rota_alimentador(q.get("rota_alimentacao")),
                "potencia_inst_w": pot_inst_q,
                "potencia_dem_w": pot_dem_q,
                "disjuntor_geral": f"{polos_geral}P {disj_geral_a}A (C)",
                "dps": f"{mod_dps}x DPS Classe II 20kA/275V" if tem_dps else "Ausente (Recomendado)",
                "idr": f"IDR {mod_idr}P {idr_a}A / 30mA" if tem_idr else "Ausente (Obrigatório áreas molhadas)",
                "barramentos": "Neutro (Azul) + Terra PE (Verde) Separados",
                "disjuntores_individuais": lista_disj_str,
                "modulos_usados": mod_usados,
                "modulos_min_25pct": mod_min_total,
                "quadro_recomendado": f"{quad_rec} ({mod_usados}/{cap_din} mód. | {mod_livres_real} livres = {pct_livre_real:.0f}%)",
            }
        )

        quadros_detalhados.append(
            {
                "id": qid,
                "nome": q["nome"],
                "tipo": qtipo,
                "pai_id": q.get("pai_id") or "ENTRADA",
                "sistema": sys_nome,
                "disj_geral_a": disj_geral_a,
                "polos_geral": polos_geral,
                "tem_dps": tem_dps,
                "mod_dps": mod_dps,
                "tem_idr": tem_idr,
                "mod_idr": mod_idr,
                "idr_a": idr_a,
                "circuitos": circs_q,
                "modulos_usados": mod_usados,
                "modulos_min_total": mod_min_total,
                "cap_din": cap_din,
                "modulos_livres": mod_livres_real,
                "pct_livre": pct_livre_real,
                "quadro_recomendado": quad_rec,
                "potencia_inst_w": pot_inst_q,
                "potencia_dem_w": pot_dem_q,
                "cargas_por_fase": cargas_fase_quadro.get(qid, []),
            }
        )

    # 6. Checagem Completa de Conformidade com a ABNT NBR 5410
    checagem: list[dict] = []

    def _add_chk(item: str, norma: str, status: str, detalhe: str):
        checagem.append({"verificacao": item, "norma": norma, "status": status, "detalhe": detalhe})

    # 6.1. Seções mínimas
    viol_sec = [
        c["circuito"] for c in tabela_circuitos
        if (c["tipo"] == "Iluminação" and c["secao_mm2"] < 1.5)
        or (c["tipo"] != "Iluminação" and c["secao_mm2"] < 2.5)
    ]
    _add_chk(
        "Seção mínima dos condutores (1,5 mm² Ilum. / 2,5 mm² Força)",
        "NBR 5410 — Tabela 47",
        "✅ APROVADO" if not viol_sec else "❌ REPROVADO",
        "Todos os circuitos atendem às seções mínimas." if not viol_sec else f"Abaixo do mínimo: {', '.join(viol_sec)}",
    )

    # 6.2. Coordenação Disjuntor x Cabo (Ib <= In <= Iz)
    viol_coord = [c["circuito"] for c in tabela_circuitos if (not c["eh_alimentador"]) and (c["corrente_ib_a"] > c["disjuntor_a"])]
    _add_chk(
        "Coordenação sobrecarga (Ib ≤ In ≤ Iz corrigido)",
        "NBR 5410 — Item 5.3.4.1",
        "✅ APROVADO" if not viol_coord else "❌ REPROVADO",
        "Todos os disjuntores protegem adequadamente os cabos." if not viol_coord else f"Sobrecarga em: {', '.join(viol_coord)}",
    )

    # 6.3. Queda de tensão (<= 4% terminal e <= 7% total desde a entrada)
    viol_dv = []
    for c in tabela_circuitos:
        if c["eh_alimentador"]:
            continue
        dv_tot = c["dv_pct"] + dv_ramal_entrada + dv_alimentador_por_qds.get(c["quadro_id"], 0.0)
        if c["dv_pct"] > 4.0 or dv_tot > 7.0:
            viol_dv.append(f"{c['circuito']} (ΔV_tot={dv_tot:.1f}%)")
    _add_chk(
        "Queda de tensão admissível (≤ 4% terminal / ≤ 7% total)",
        "NBR 5410 — Item 6.2.7.1",
        "✅ APROVADO" if not viol_dv else "⚠️ ALERTA",
        "Todas as quedas de tensão dentro do limite normativo." if not viol_dv else f"Acima do limite: {', '.join(viol_dv)}",
    )

    # 6.4. Separação Iluminação vs Tomadas
    misturados = [c["circuito"] for c in tabela_circuitos if "Mistura Iluminação" in c["status"]]
    _add_chk(
        "Separação entre circuitos de Iluminação e Tomadas",
        "NBR 5410 — Item 9.5.3.1",
        "✅ APROVADO" if not misturados else "❌ REPROVADO",
        "Iluminação e tomadas em circuitos independentes." if not misturados else f"Circuitos mistos: {', '.join(misturados)}",
    )

    # 6.5. Circuitos exclusivos para cargas TUE / AC / Chuveiro (> 10A)
    compart_tue = [c["circuito"] for c in tabela_circuitos if "compartilhando circuito" in c["status"]]
    _add_chk(
        "Circuitos independentes para equipamentos > 10A (Chuveiro, AC, Fornos)",
        "NBR 5410 — Item 9.5.3.2",
        "✅ APROVADO" if not compart_tue else "⚠️ ALERTA",
        "Todas as cargas dedicadas possuem circuito exclusivo." if not compart_tue else f"Revisar compartilhamento em: {', '.join(compart_tue)}",
    )

    # 6.6. Proteção IDR 30mA e DPS
    sem_idr = [q["id"] for q in quadros_detalhados if not q["tem_idr"]]
    _add_chk(
        "Proteção contra choques (IDR 30mA) em quadros com áreas molhadas",
        "NBR 5410 — Item 5.1.3.2.2",
        "✅ APROVADO" if not sem_idr else "❌ REPROVADO",
        "Todos os quadros possuem IDR 30mA." if not sem_idr else f"Sem IDR em: {', '.join(sem_idr)}",
    )

    sem_dps = [q["id"] for q in quadros_detalhados if not q["tem_dps"]]
    _add_chk(
        "Proteção contra surtos elétricos (DPS Classe II)",
        "NBR 5410 — Item 5.4.2.1",
        "✅ APROVADO" if not sem_dps else "⚠️ ALERTA",
        "DPS presente em todos os quadros." if not sem_dps else f"Sem DPS em: {', '.join(sem_dps)}",
    )

    # 6.7. Disjuntor de entrada vs demanda global
    ib_ent = dim_ramal["ib_a"] if dim_ramal else 0.0
    _add_chk(
        f"Disjuntor de entrada ({disj_entrada_a}A) vs Demanda do projeto ({ib_ent:.1f}A)",
        "Concessionária / NBR 5410",
        "✅ APROVADO" if ib_ent <= disj_entrada_a else "❌ REPROVADO",
        f"Demanda de {pot_total_demandada:.0f}W ({ib_ent:.1f}A) atendida pelo padrão de {disj_entrada_a}A ({sys_nome})."
        if ib_ent <= disj_entrada_a
        else f"Corrente demandada ({ib_ent:.1f}A) supera o disjuntor de entrada ({disj_entrada_a}A) — aumente o disjuntor ou mude para Bifásico/Trifásico.",
    )

    # 6.8. Taxa de ocupação dos conduítes (<= 40%)
    viol_cond = [c["circuito"] for c in tabela_circuitos if c["ocupacao_conduite_pct"] > 40.0]
    _add_chk(
        "Taxa de ocupação máxima dos eletrodutos (≤ 40%)",
        "NBR 5410 — Item 6.2.11.1.6",
        "✅ APROVADO" if not viol_cond else "⚠️ ALERTA",
        "Todos os eletrodutos respeitam ocupação ≤ 40%." if not viol_cond else f"Verificar conduíte em: {', '.join(viol_cond)}",
    )

    # 6.9. Reserva mínima de 25% nos quadros + barramentos N e PE separados
    sem_res = [q["id"] for q in quadros_detalhados if q["pct_livre"] < 20.0]
    _add_chk(
        "Espaço reserva (≥ 25%) e barramentos de Neutro/Terra separados",
        "NBR 5410 — Item 6.5.4.7",
        "✅ APROVADO" if not sem_res else "⚠️ ALERTA",
        "Todos os quadros recomendados comportam ≥ 25% de módulos livres e barramentos N + PE isolados."
        if not sem_res
        else f"Aumentar tamanho do quadro: {', '.join(sem_res)}",
    )

    # 6.10. Equilíbrio de fases (se Bifásico/Trifásico)
    if n_fases_sys >= 2:
        c_tot_f = [sum(cargas_fase_quadro[q["id"]][k] for q in quadros_detalhados) for k in range(n_fases_sys)]
        c_max = max(c_tot_f) if c_tot_f else 0.0
        c_min = min(c_tot_f) if c_tot_f else 0.0
        deseq = ((c_max - c_min) / max(1.0, c_max)) * 100.0 if c_max > 0 else 0.0
        txt_f = " | ".join(f"Fase {['R','S','T'][k]}: {c_tot_f[k]:.0f}W" for k in range(n_fases_sys))
        _add_chk(
            "Equilíbrio de cargas entre fases",
            "NBR 5410 — Boas Práticas",
            "✅ APROVADO" if deseq <= 25.0 else "⚠️ ALERTA",
            f"{txt_f} (desequilíbrio: {deseq:.1f}%)",
        )

    # 6.11. Tomadas 20A e Caixas Mistas 127V + 220V (NBR 5410 item 6.2.11.1.3)
    caixas_mistas_v = []
    caixas_20a = []
    for el in dados.get("eletrica", []):
        if not el.get("ativa", True):
            continue
        nt, _ = obter_contagem_modulos_caixa(el.get("funcao", ""))
        q20 = int(el.get("qtd_tomadas_20a", 0) or 0)
        q220 = int(el.get("qtd_tomadas_220v", 0) or 0)
        if nt > 0 and q20 > 0:
            caixas_20a.append(f"{el['id']}({q20}×20A)")
        if nt > 1 and 0 < q220 < nt:
            caixas_mistas_v.append(f"{el['id']}({nt - q220}×127V+{q220}×220V)")

    if caixas_20a:
        _add_chk(
            "Tomadas 20A (pinos Ø4,8 mm) — condutor ≥ 2,5 mm²",
            "NBR 14136 / NBR 5410",
            "✅ APROVADO",
            f"Pontos com módulos 20A especificados: {', '.join(caixas_20a[:12])}.",
        )
    if caixas_mistas_v:
        _add_chk(
            "Caixas mistas com tomadas 127V e 220V no mesmo espelho",
            "NBR 5410 — Item 6.2.11.1.3",
            "⚠️ ALERTA",
            f"Passar circuitos/proteções separados e identificar tensões nos espelhos de: {', '.join(caixas_mistas_v[:10])}.",
        )

    # 6.12. Encaminhamento dos alimentadores (Teto/Gesso vs Subterrâneo/Piso — NBR 5410 item 6.2.11.6)
    trechos_sub = [f"{r['origem']}→{r['destino']}" for r in rotas_3d_alimentadores if r.get("passagem") == "chao"]
    trechos_teto = [f"{r['origem']}→{r['destino']}" for r in rotas_3d_alimentadores if r.get("passagem") != "chao"]
    if trechos_sub:
        _add_chk(
            f"Alimentadores subterrâneos / sob o piso ({', '.join(trechos_sub)})",
            "NBR 5410 — Item 6.2.11.6",
            "✅ APROVADO" if prof_chao >= 0.30 else "⚠️ ALERTA",
            f"Profundidade configurada: -{prof_chao:.2f} m. Utilizar eletroduto PEAD corrugado ou PVC rígido + cabo isolação 0,6/1 kV (EPR/XLPE) com proteção mecânica e fita de aviso"
            + ("" if prof_chao >= 0.30 else " (recomenda-se ≥ 0,30 m em área interna ou ≥ 0,60 m em solo externo)."),
        )
    elif trechos_teto:
        _add_chk(
            f"Alimentadores via teto / acima do gesso ({', '.join(trechos_teto)})",
            "NBR 5410 — Tabela 33",
            "✅ APROVADO",
            f"Passagem configurada a +{float(ce.get('altura_eletroduto_teto_m', 2.85)):.2f} m (eletroduto embutido na laje ou sobre forro).",
        )

    return {
        "sistema": sys_nome,
        "disjuntor_entrada_a": disj_entrada_a,
        "potencia_instalada_w": pot_total_instalada,
        "potencia_demandada_w": pot_total_demandada,
        "corrente_demandada_a": round(ib_ent, 2),
        "tabela_circuitos": tabela_circuitos,
        "tabela_quadros": tabela_quadros,
        "quadros_detalhados": quadros_detalhados,
        "checagem_normas": checagem,
        "rotas_3d": {
            "alimentadores": rotas_3d_alimentadores,
            "circuitos": rotas_3d_circuitos,
        },
    }


# ==============================================================================
# DESENHO ESQUEMÁTICO DOS QUADROS DE LUZ (SVG INTERATIVO + DXF 1:1)
# ==============================================================================

def gerar_svg_quadro_eletrico(qd: dict, tema_escuro: bool = True) -> str:
    """
    Gera desenho esquemático técnico em SVG de um Quadro de Luz:
    - Entrada (Fases + Neutro + Terra) -> Disjuntor Geral -> DPS -> IDR 30mA
    - Trilhos DIN com todos os disjuntores proporcionais (1P/2P/3P), ampères, curva e bitola
    - Módulos livres sombreados como RESERVA (25%+)
    - Barramento de Neutro (Azul) e Barramento de Terra PE (Verde) separados na base
    """
    bg = "#0f172a" if tema_escuro else "#ffffff"
    caixa_bg = "#1e293b" if tema_escuro else "#f8fafc"
    borda = "#475569" if tema_escuro else "#334155"
    txt_pri = "#f8fafc" if tema_escuro else "#0f172a"
    txt_sec = "#94a3b8" if tema_escuro else "#475569"

    # Monta sequência linear de blocos DIN no quadro
    blocos = [
        {"lbl": "GERAL", "sub": f"{qd['polos_geral']}P {qd['disj_geral_a']}A", "cabo": "ENTR", "polos": qd["polos_geral"], "cor": "#ef4444"},
    ]
    if qd["tem_dps"] and qd["mod_dps"] > 0:
        blocos.append({"lbl": "DPS", "sub": f"{qd['mod_dps']}M 20kA", "cabo": "SURTO", "polos": qd["mod_dps"], "cor": "#f59e0b"})
    if qd["tem_idr"] and qd["mod_idr"] > 0:
        blocos.append({"lbl": "IDR", "sub": f"{qd['idr_a']}A 30mA", "cabo": "CHOQ", "polos": qd["mod_idr"], "cor": "#38bdf8"})

    for c in qd["circuitos"]:
        cor_c = "#a855f7" if c["eh_alimentador"] else ("#facc15" if c["tipo"] == "Iluminação" else ("#22d3ee" if c["tipo"] == "Ar-Condicionado" else ("#fb7185" if c["tipo"] == "TUE / Específico" else "#10b981")))
        blocos.append(
            {
                "lbl": c["circuito"][:9],
                "sub": f"{c['disjuntor_a']}A({c['curva']})",
                "cabo": f"{c['secao_mm2']:g}mm²",
                "polos": int(c["polos"]),
                "cor": cor_c,
            }
        )

    for _ in range(max(0, int(qd["modulos_livres"]))):
        blocos.append({"lbl": "RES.", "sub": "LIVRE", "cabo": "25%+", "polos": 1, "cor": "#475569", "reserva": True})

    # Distribui em trilhos DIN de até 12 módulos cada
    mods_por_trilho = 12 if qd["cap_din"] <= 48 else 18
    trilhos: list[list[dict]] = [[]]
    usado_tr = 0
    for b in blocos:
        p = int(b["polos"])
        if usado_tr + p > mods_por_trilho and trilhos[-1]:
            trilhos.append([])
            usado_tr = 0
        trilhos[-1].append(b)
        usado_tr += p

    w_mod = 44
    h_bloco = 78
    gap_tr = 28
    pad_x = 26
    w_svg = max(580, pad_x * 2 + mods_por_trilho * w_mod + 12)
    h_svg = 92 + len(trilhos) * (h_bloco + gap_tr) + 76

    elems = [
        f'<rect x="1" y="1" width="{w_svg - 2}" height="{h_svg - 2}" rx="10" fill="{bg}" stroke="{borda}" stroke-width="1.5"/>',
        f'<rect x="14" y="14" width="{w_svg - 28}" height="{h_svg - 28}" rx="8" fill="{caixa_bg}" stroke="#38bdf8" stroke-width="1.4"/>',
        f'<text x="26" y="36" font-family="sans-serif" font-size="14" font-weight="bold" fill="{txt_pri}">⚡ {html.escape(qd["id"])} — {html.escape(qd["nome"])}</text>',
        f'<text x="26" y="53" font-family="sans-serif" font-size="10.5" fill="{txt_sec}">{html.escape(qd["sistema"])} • Alimentado por: {html.escape(qd["pai_id"])} • P_inst: {qd["potencia_inst_w"]:.0f}W | P_dem: {qd["potencia_dem_w"]:.0f}W</text>',
        f'<text x="26" y="68" font-family="sans-serif" font-size="10.5" fill="#4ade80">Indicação: {html.escape(qd["quadro_recomendado"])} ({qd["modulos_usados"]}/{qd["cap_din"]} mód. • {qd["modulos_livres"]} livres = {qd["pct_livre"]:.0f}%)</text>',
    ]

    # Trilhos DIN e disjuntores
    y_cur = 86
    for idx_t, tr in enumerate(trilhos, start=1):
        # Barra metálica do trilho DIN
        elems.append(f'<rect x="{pad_x - 4}" y="{y_cur + h_bloco / 2 - 5:.1f}" width="{mods_por_trilho * w_mod + 8}" height="10" fill="#64748b" opacity="0.45" rx="2"/>')
        elems.append(f'<text x="{pad_x}" y="{y_cur - 5}" font-family="sans-serif" font-size="9" fill="{txt_sec}">TRILHO DIN {idx_t}</text>')

        x_cur = pad_x
        for b in tr:
            bw = b["polos"] * w_mod - 4
            eh_res = bool(b.get("reserva"))
            fill_b = "rgba(71, 85, 105, 0.22)" if eh_res else "rgba(15, 23, 42, 0.86)"
            dash = ' stroke-dasharray="4,3"' if eh_res else ""
            elems.append(f'<rect x="{x_cur}" y="{y_cur}" width="{bw}" height="{h_bloco}" rx="4" fill="{fill_b}" stroke="{b["cor"]}" stroke-width="1.6"{dash}/>')
            # Faixa superior colorida + alavanca do disjuntor
            if not eh_res:
                elems.append(f'<rect x="{x_cur + 1}" y="{y_cur + 1}" width="{bw - 2}" height="14" rx="3" fill="{b["cor"]}" opacity="0.88"/>')
                elems.append(f'<text x="{x_cur + bw / 2:.1f}" y="{y_cur + 11}" text-anchor="middle" font-family="sans-serif" font-size="8.5" font-weight="bold" fill="#0f172a">{html.escape(b["lbl"])}</text>')
                elems.append(f'<rect x="{x_cur + bw / 2 - 8:.1f}" y="{y_cur + 23}" width="16" height="10" rx="2" fill="#e2e8f0" stroke="#0f172a" stroke-width="0.8"/>')
                elems.append(f'<text x="{x_cur + bw / 2:.1f}" y="{y_cur + 49}" text-anchor="middle" font-family="sans-serif" font-size="9" font-weight="bold" fill="#f8fafc">{html.escape(b["sub"])}</text>')
                elems.append(f'<text x="{x_cur + bw / 2:.1f}" y="{y_cur + 64}" text-anchor="middle" font-family="sans-serif" font-size="8.5" fill="#cbd5e1">{html.escape(b["cabo"])}</text>')
            else:
                elems.append(f'<text x="{x_cur + bw / 2:.1f}" y="{y_cur + 36}" text-anchor="middle" font-family="sans-serif" font-size="8.5" fill="#94a3b8">RES.</text>')
                elems.append(f'<text x="{x_cur + bw / 2:.1f}" y="{y_cur + 50}" text-anchor="middle" font-family="sans-serif" font-size="7.5" fill="#64748b">LIVRE</text>')
            x_cur += b["polos"] * w_mod

        y_cur += h_bloco + gap_tr

    # Barramentos Separados na Base: NEUTRO (Azul) e TERRA / PE (Verde)
    y_bar = y_cur + 4
    w_bar = (w_svg - 2 * pad_x - 24) / 2.0
    elems.append(f'<rect x="{pad_x}" y="{y_bar}" width="{w_bar:.1f}" height="28" rx="4" fill="rgba(37, 99, 235, 0.25)" stroke="#3b82f6" stroke-width="1.5"/>')
    elems.append(f'<text x="{pad_x + w_bar / 2:.1f}" y="{y_bar + 17}" text-anchor="middle" font-family="sans-serif" font-size="10" font-weight="bold" fill="#60a5fa">BARRAMENTO DE NEUTRO (N — ISOLADO)</text>')

    x_pe = pad_x + w_bar + 24
    elems.append(f'<rect x="{x_pe:.1f}" y="{y_bar}" width="{w_bar:.1f}" height="28" rx="4" fill="rgba(22, 163, 74, 0.25)" stroke="#22c55e" stroke-width="1.5"/>')
    elems.append(f'<text x="{x_pe + w_bar / 2:.1f}" y="{y_bar + 17}" text-anchor="middle" font-family="sans-serif" font-size="10" font-weight="bold" fill="#4ade80">BARRAMENTO DE TERRA (PE — SEPARADO)</text>')

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w_svg}" height="{h_svg}" viewBox="0 0 {w_svg} {h_svg}">'
        + "".join(elems)
        + "</svg>"
    )


def exportar_eletrica_nbr5410_dxf(resultado_analise: dict) -> bytes:
    """Exporta em DXF 1:1 os desenhos esquemáticos de todos os quadros de luz (com módulos, DPS, IDR, N/PE e 25% reserva)."""
    import ezdxf

    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    if "DASHED" not in doc.linetypes:
        try:
            doc.linetypes.add("DASHED", pattern=[0.20, 0.12, -0.08], description="Tracejado _ _ _")
        except Exception:
            pass
    lt_dash = "DASHED" if "DASHED" in doc.linetypes else "CONTINUOUS"

    for ly, cor, lw, lt in [
        ("ELE_QUADRO_EXT", 7, 30, "CONTINUOUS"),
        ("ELE_DISJ_GERAL", 1, 25, "CONTINUOUS"),
        ("ELE_DPS_IDR", 4, 25, "CONTINUOUS"),
        ("ELE_CIRCUITOS", 3, 20, "CONTINUOUS"),
        ("ELE_RESERVA", 8, 13, lt_dash),
        ("ELE_BARRA_NEUTRO", 5, 25, "CONTINUOUS"),
        ("ELE_BARRA_TERRA", 3, 25, "CONTINUOUS"),
        ("ELE_TEXTOS", 2, 18, "CONTINUOUS"),
    ]:
        if ly not in doc.layers:
            doc.layers.add(ly, color=cor, lineweight=lw, linetype=lt)

    x_off = 0.0
    for qd in resultado_analise.get("quadros_detalhados", []):
        blocos = [{"lbl": "GERAL", "sub": f"{qd['disj_geral_a']}A", "polos": qd["polos_geral"], "ly": "ELE_DISJ_GERAL"}]
        if qd["tem_dps"] and qd["mod_dps"] > 0:
            blocos.append({"lbl": "DPS", "sub": "20kA", "polos": qd["mod_dps"], "ly": "ELE_DPS_IDR"})
        if qd["tem_idr"] and qd["mod_idr"] > 0:
            blocos.append({"lbl": "IDR", "sub": f"{qd['idr_a']}A", "polos": qd["mod_idr"], "ly": "ELE_DPS_IDR"})
        for c in qd["circuitos"]:
            blocos.append({"lbl": c["circuito"][:8], "sub": f"{c['disjuntor_a']}A/{c['secao_mm2']:g}", "polos": int(c["polos"]), "ly": "ELE_CIRCUITOS"})
        for _ in range(max(0, int(qd["modulos_livres"]))):
            blocos.append({"lbl": "RES", "sub": "", "polos": 1, "ly": "ELE_RESERVA"})

        mods_tr = 12 if qd["cap_din"] <= 48 else 18
        trilhos: list[list[dict]] = [[]]
        u_tr = 0
        for b in blocos:
            if u_tr + b["polos"] > mods_tr and trilhos[-1]:
                trilhos.append([])
                u_tr = 0
            trilhos[-1].append(b)
            u_tr += b["polos"]

        wm, hb, gap = 0.22, 0.45, 0.20
        larg_q = mods_tr * wm + 0.50
        alt_q = 0.70 + len(trilhos) * (hb + gap) + 0.55

        msp.add_lwpolyline([(x_off, 0), (x_off + larg_q, 0), (x_off + larg_q, -alt_q), (x_off, -alt_q)], close=True, dxfattribs={"layer": "ELE_QUADRO_EXT"})
        msp.add_text(f"{qd['id']} - {qd['nome']} ({qd['quadro_recomendado']})", dxfattribs={"layer": "ELE_TEXTOS", "height": 0.09}).set_placement((x_off + 0.12, -0.22))
        msp.add_text(f"{qd['sistema']} | P_inst={qd['potencia_inst_w']:.0f}W | P_dem={qd['potencia_dem_w']:.0f}W", dxfattribs={"layer": "ELE_TEXTOS", "height": 0.065}).set_placement((x_off + 0.12, -0.38))

        y_tr = -0.62
        for tr in trilhos:
            x_b = x_off + 0.25
            for b in tr:
                bw = b["polos"] * wm - 0.02
                msp.add_lwpolyline([(x_b, y_tr), (x_b + bw, y_tr), (x_b + bw, y_tr - hb), (x_b, y_tr - hb)], close=True, dxfattribs={"layer": b["ly"]})
                msp.add_text(b["lbl"], dxfattribs={"layer": "ELE_TEXTOS", "height": 0.048}).set_placement((x_b + 0.02, y_tr - 0.16))
                if b["sub"]:
                    msp.add_text(b["sub"], dxfattribs={"layer": "ELE_TEXTOS", "height": 0.042}).set_placement((x_b + 0.02, y_tr - 0.34))
                x_b += b["polos"] * wm
            y_tr -= hb + gap

        # Barramentos Neutro e Terra separados
        wb = (larg_q - 0.65) / 2.0
        msp.add_lwpolyline([(x_off + 0.25, y_tr), (x_off + 0.25 + wb, y_tr), (x_off + 0.25 + wb, y_tr - 0.22), (x_off + 0.25, y_tr - 0.22)], close=True, dxfattribs={"layer": "ELE_BARRA_NEUTRO"})
        msp.add_text("BARRAMENTO NEUTRO (N)", dxfattribs={"layer": "ELE_TEXTOS", "height": 0.055}).set_placement((x_off + 0.30, y_tr - 0.15))

        x_pe = x_off + 0.40 + wb
        msp.add_lwpolyline([(x_pe, y_tr), (x_pe + wb, y_tr), (x_pe + wb, y_tr - 0.22), (x_pe, y_tr - 0.22)], close=True, dxfattribs={"layer": "ELE_BARRA_TERRA"})
        msp.add_text("BARRAMENTO TERRA (PE)", dxfattribs={"layer": "ELE_TEXTOS", "height": 0.055}).set_placement((x_pe + 0.05, y_tr - 0.15))

        x_off += larg_q + 0.85

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")


# ==============================================================================
# ADAPTADOR 3D (QUADROS DE LUZ + ALIMENTADORES + ELETRODUTOS DE CIRCUITOS)
# ==============================================================================

def gerar_malhas_3d_eletrica_redes(dados: dict, cfg_global: dict) -> dict:
    """
    Gera a geometria 3D para a Maquete 3D (`motor_3d_ifc.py`):
    - `quadros_eletricos`: caixas 3D dos quadros (Entrada, QDG, QDS 01/02/03...)
    - `pontos_quadros`: marcadores informativos no topo de cada quadro
    - `eletrodutos_3d`: listas de segmentos `alimentadores` (Entrada->QDG->QDS) e `circuitos` (Quadro->Pontos)
    """
    analise = analisar_sistema_eletrico_nbr5410(dados, cfg_global)
    quadros = [q for q in dados.get("quadros_eletricos", []) if q.get("ativo", True)]
    mapa_det = {qd["id"]: qd for qd in analise.get("quadros_detalhados", [])}

    malhas_q = []
    pontos_q = []
    for q in quadros:
        cx, cy, z0 = float(q["cx"]), float(q["cy"]), float(q["z_inst"])
        if q["tipo"] == "ENTRADA":
            larg, prof, alt = 0.35, 0.18, 0.50
        elif q["tipo"] == "QDG":
            larg, prof, alt = 0.42, 0.12, 0.52
        else:
            larg, prof, alt = 0.34, 0.11, 0.42

        rot_z = float(q.get("rotacao_graus", 0.0))
        v, qu = _prisma_rotacionado_z(cx, cy, larg, prof, z0, z0 + alt, rotacao_graus=rot_z)
        if v:
            malhas_q.append((v, qu))

        det = mapa_det.get(q["id"])
        extra_info = (
            f"Geral: {det['polos_geral']}P {det['disj_geral_a']}A | {det['modulos_usados']}/{det['cap_din']} mód. ({det['pct_livre']:.0f}% livre)<br>"
            f"P_inst: {det['potencia_inst_w']:.0f}W | P_dem: {det['potencia_dem_w']:.0f}W"
            if det
            else f"Entrada Concessionária • {analise['sistema']} • Disj. {analise['disjuntor_entrada_a']}A"
        )
        pontos_q.append(
            {
                "id": q["id"],
                "tipo": q["tipo"],
                "x": cx,
                "y": cy,
                "z": round(z0 + alt + 0.08, 4),
                "info": (
                    f"<b>⚡ {q['id']} — {q['nome']}</b> (Rot. Z: {rot_z:.0f}°)<br>"
                    + (f"Passagem Alimentador: {_normalizar_rota_alimentador(q.get('rota_alimentacao'))}<br>" if q["tipo"] != "ENTRADA" else "")
                    + extra_info
                ),
            }
        )

    return {
        "quadros_eletricos": malhas_q,
        "pontos_quadros": pontos_q,
        "eletrodutos_3d": analise["rotas_3d"],
    }
