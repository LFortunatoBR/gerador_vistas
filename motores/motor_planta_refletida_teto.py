"""
Motor da Planta Baixa Refletida de Teto (RCP — Reflected Ceiling Plan):
- Estende o catálogo de luminárias com Ventilador de Teto c/ Luminária LED e Refletores p/ Quintal;
- Extrai automaticamente pontos de iluminação das layers de luminárias no DXF (INSERT, CIRCLE, POINT, LWPOLYLINE);
- Gerencia ligações interativas entre luminárias e interruptores:
  * Simples (1 interruptor)
  * Em Série / Grupo (múltiplas luminárias acionadas juntas em cadeia)
  * Three-Way / Paralelo (2 interruptores)
  * Four-Way / Intermediário (3 ou mais interruptores)
  * Sensor de Presença / Fotocélula
  * Direto no Quadro
- Gera malhas 3D detalhadas para Ventilador de Teto (3 pás + bojo LED) e Refletor de Quintal;
- Exporta a Planta Baixa Refletida de Teto completa em DXF (ABNT).
"""

import io
import json
import math
import re
import unicodedata

NOVOS_MODELOS_ILUMINACAO = {
    "Ventilador de Teto c/ Luminária LED 24W": {
        "potencia_w": 154.0,  # 130W motor + 24W LED
        "fluxo_lm": 2100.0,
        "temp_cor": "3000K (Branco Quente)",
        "tensao": "127V",
        "linear": False,
        "categoria": "Ventilador c/ Luminária",
        "subtipo": "ventilador_teto",
    },
    "Ventilador de Teto Inverter c/ Luminária LED 36W": {
        "potencia_w": 76.0,   # 40W motor inverter + 36W LED
        "fluxo_lm": 3200.0,
        "temp_cor": "4000K (Branco Neutro)",
        "tensao": "Bivolt",
        "linear": False,
        "categoria": "Ventilador c/ Luminária",
        "subtipo": "ventilador_teto",
    },
    "Refletor LED Externo Quintal IP66 30W": {
        "potencia_w": 30.0,
        "fluxo_lm": 2700.0,
        "temp_cor": "6000K (Branco Frio)",
        "tensao": "Bivolt",
        "linear": False,
        "categoria": "Refletor Externo",
        "subtipo": "refletor_quintal",
    },
    "Refletor LED Externo Quintal IP66 50W": {
        "potencia_w": 50.0,
        "fluxo_lm": 4500.0,
        "temp_cor": "6000K (Branco Frio)",
        "tensao": "Bivolt",
        "linear": False,
        "categoria": "Refletor Externo",
        "subtipo": "refletor_quintal",
    },
    "Refletor LED Externo Quintal IP66 100W": {
        "potencia_w": 100.0,
        "fluxo_lm": 9000.0,
        "temp_cor": "6000K (Branco Frio)",
        "tensao": "Bivolt",
        "linear": False,
        "categoria": "Refletor Externo",
        "subtipo": "refletor_quintal",
    },
    "Refletor LED Quintal c/ Sensor Presença IP66 50W": {
        "potencia_w": 50.0,
        "fluxo_lm": 4500.0,
        "temp_cor": "5000K (Branco Neutro)",
        "tensao": "Bivolt",
        "linear": False,
        "categoria": "Refletor Externo",
        "subtipo": "refletor_quintal",
    },
}

OPCOES_TIPO_LIGACAO_ILUM = [
    "Simples (1 Interruptor)",
    "Em Série / Grupo (Múltiplas Luminárias)",
    "Three-Way / Paralelo (2 Interruptores)",
    "Four-Way / Intermediário (3+ Interruptores)",
    "Sensor de Presença / Fotocélula",
    "Direto no Quadro (Sem Interruptor)",
]

OPCOES_TEMP_COR_RCP = [
    "2700K (Extra Quente)",
    "3000K (Branco Quente)",
    "4000K (Branco Neutro)",
    "5000K (Branco Neutro)",
    "6000K (Branco Frio)",
]

CORES_TECLAS_RCP = [
    "#facc15",  # a - amarelo
    "#38bdf8",  # b - azul claro
    "#f472b6",  # c - rosa
    "#34d399",  # d - verde esmeralda
    "#fb923c",  # e - laranja
    "#c084fc",  # f - roxo claro
    "#22d3ee",  # g - ciano
    "#a3e635",  # h - lima
    "#fb7185",  # i - coral
    "#60a5fa",  # j - azul
]


def _norm(txt: str) -> str:
    n = unicodedata.normalize("NFKD", str(txt or "")).encode("ASCII", "ignore").decode("ASCII")
    return n.upper().strip()


def injetar_modelos_em_catalogo_infra() -> dict:
    """
    Injeta Ventilador de Teto c/ Luminária e Refletores p/ Quintal diretamente em
    `catalogos.catalogo_infra.CATALOGO_LUMINARIAS` em tempo de execução (sem sobrescrever o arquivo).
    """
    catalogo_merged = {}
    try:
        from catalogos import catalogo_infra as cinfra
        cat = getattr(cinfra, "CATALOGO_LUMINARIAS", None)
        if isinstance(cat, dict):
            for k, v in NOVOS_MODELOS_ILUMINACAO.items():
                if k not in cat:
                    cat[k] = dict(v)
            if hasattr(cinfra, "OPCOES_LUMINARIAS") and isinstance(cinfra.OPCOES_LUMINARIAS, list):
                for k in NOVOS_MODELOS_ILUMINACAO:
                    if k not in cinfra.OPCOES_LUMINARIAS:
                        cinfra.OPCOES_LUMINARIAS.append(k)
            catalogo_merged = dict(cat)
    except Exception:
        pass

    if not catalogo_merged:
        catalogo_merged = {
            "Spot Embutido DICROICA 7W": {"potencia_w": 7.0, "fluxo_lm": 560.0, "temp_cor": "3000K (Branco Quente)", "tensao": "Bivolt", "linear": False},
            "Plafon LED Sobrepor 24W": {"potencia_w": 24.0, "fluxo_lm": 2100.0, "temp_cor": "4000K (Branco Neutro)", "tensao": "Bivolt", "linear": False},
            "Painel LED Embutir 36W": {"potencia_w": 36.0, "fluxo_lm": 3000.0, "temp_cor": "4000K (Branco Neutro)", "tensao": "Bivolt", "linear": False},
            "Pendente Decorativo LED 15W": {"potencia_w": 15.0, "fluxo_lm": 1200.0, "temp_cor": "3000K (Branco Quente)", "tensao": "Bivolt", "linear": False},
            "Arandela Parede LED 8W": {"potencia_w": 8.0, "fluxo_lm": 640.0, "temp_cor": "3000K (Branco Quente)", "tensao": "Bivolt", "linear": False},
            "Perfil LED Embutido 24V 18W/m": {"potencia_w": 18.0, "fluxo_lm": 1600.0, "temp_cor": "3000K (Branco Quente)", "tensao": "24V", "linear": True},
        }
        catalogo_merged.update({k: dict(v) for k, v in NOVOS_MODELOS_ILUMINACAO.items()})
    return catalogo_merged


def classificar_subtipo_luminaria(modelo: str, linear: bool = False) -> str:
    mu = _norm(modelo)
    if "VENTIL" in mu:
        return "ventilador_teto"
    if "REFLET" in mu or "HOLOF" in mu or "QUINTAL" in mu:
        return "refletor_quintal"
    if linear or "PERFIL" in mu or "FITA" in mu or "TRILHO" in mu:
        return "linear"
    if "PENDENT" in mu or "LUSTRE" in mu:
        return "pendente"
    if "ARAND" in mu or "BALIZ" in mu:
        return "arandela"
    if "PLAFON" in mu or "PAINEL" in mu or "TARTARUG" in mu:
        return "plafon"
    return "spot"


def normalizar_campos_rcp_iluminacao(dados: dict) -> None:
    """Garante campos de comando/ligação RCP em todos os pontos de `dados['iluminacao']`."""
    injetar_modelos_em_catalogo_infra()
    dados.setdefault("iluminacao", [])
    for idx, il in enumerate(dados["iluminacao"], start=1):
        il.setdefault("id", f"IL{idx:02d}")
        il.setdefault("ativo", True)
        il.setdefault("modelo", "Spot Embutido DICROICA 7W")
        il.setdefault("ambiente", "")
        il.setdefault("quadro_id", "QDG")
        il.setdefault("circuito", "IL01")
        il.setdefault("cx", 2.0)
        il.setdefault("cy", 2.0)
        il.setdefault("altura_z", 2.70)
        il.setdefault("rotacao_graus", 0.0)
        il.setdefault("linear", classificar_subtipo_luminaria(il["modelo"]) == "linear")
        il.setdefault("comprimento_m", 1.50)
        il.setdefault("qtd_no_ponto", 1)
        il.setdefault("potencia_w", 7.0)
        il.setdefault("fluxo_lm", 560.0)
        il.setdefault("tensao", "Bivolt")
        il.setdefault("temp_cor", "3000K (Branco Quente)")
        il.setdefault("obs", "")
        il.setdefault("tecla_comando", "")
        tl = str(il.get("tipo_ligacao") or OPCOES_TIPO_LIGACAO_ILUM[0])
        if tl not in OPCOES_TIPO_LIGACAO_ILUM:
            tl = OPCOES_TIPO_LIGACAO_ILUM[0]
        il["tipo_ligacao"] = tl
        ints = il.get("interruptores_ids")
        if not isinstance(ints, list):
            ints = []
        il["interruptores_ids"] = [str(x).strip() for x in ints if str(x).strip()]
        il["serie_anterior_id"] = str(il.get("serie_anterior_id") or "").strip()
        il["subtipo"] = classificar_subtipo_luminaria(il["modelo"], bool(il.get("linear", False)))


def obter_interruptores_planta(dados: dict) -> list[dict]:
    """Retorna todas as caixas elétricas ativas que contenham pelo menos 1 interruptor."""
    out = []
    for el in dados.get("eletrica", []):
        if not el.get("ativa", True):
            continue
        fu = _norm(el.get("funcao", ""))
        eq = _norm(el.get("equipamento", ""))
        if any(k in fu for k in ("INTERR", "DIMMER", "PULSAD", "PARALEL", "THREE", "FOUR", "INTERMED", "SENSOR", "TECLA")) or ("INTERR" in eq):
            # Quantidade estimada de teclas
            n_teclas = 1
            m_n = re.search(r"(\d+)\s*INTERR", fu)
            if m_n:
                n_teclas = int(m_n.group(1))
            elif "TRIPL" in fu:
                n_teclas = 3
            elif "DUPL" in fu:
                n_teclas = 2
            elif "PARALEL" in fu or "THREE" in fu:
                n_teclas = 1
            out.append({
                "id": el["id"],
                "x": float(el.get("x", 0.0)),
                "y": float(el.get("y", 0.0)),
                "altura_m": float(el.get("altura_m", 1.10)),
                "caixa": str(el.get("caixa", "4x2")),
                "funcao": str(el.get("funcao", "Interruptor Simples")),
                "ambiente": str(el.get("ambiente", "")),
                "n_teclas": n_teclas,
                "comando_iluminacao": str(el.get("comando_iluminacao") or ""),
                "obs": str(el.get("obs") or ""),
            })
    return out


# ==============================================================================
# EXTRAÇÃO AUTOMÁTICA DE LUMINÁRIAS A PARTIR DAS LAYERS DO DXF
# ==============================================================================

def sugerir_layers_iluminacao(layers_disp: list[str]) -> list[str]:
    """Sugere layers do DXF que contêm luminárias, spots, plafons, ventiladores de teto e refletores."""
    excluir = ("COTA", "DIM", "TEXT", "TXT", "HACH", "HIDR", "ESG", "TOMAD", "PORT", "JAN", "MOV", "TELH", "PILAR", "VIGA", "ALVEN")
    incluir = ("ILUM", "LUMIN", "SPOT", "PLAFON", "LUZ", "REFLET", "VENTIL", "PENDENT", "ARAND", "LED", "FORRO_L", "LUSTRE")
    out = []
    for ly in layers_disp or []:
        ln = _norm(ly)
        if any(ex in ln for ex in excluir):
            continue
        if any(inc in ln for inc in incluir):
            out.append(ly)
    return out


def _inferir_modelo_por_nome(nome_bloco: str, layer_nome: str, eh_linear: bool = False) -> tuple[str, dict]:
    cat = injetar_modelos_em_catalogo_infra()
    txt = _norm(f"{nome_bloco} {layer_nome}")

    def _pick(candidatos: list[str], fallback: str) -> tuple[str, dict]:
        for c in candidatos:
            if c in cat:
                return c, dict(cat[c])
        for k, v in cat.items():
            ku = _norm(k)
            if any(_norm(c) in ku for c in candidatos):
                return k, dict(v)
        fb = fallback if fallback in cat else next(iter(cat.keys()))
        return fb, dict(cat[fb])

    if "VENTIL" in txt or "FAN" in txt:
        return _pick(["Ventilador de Teto c/ Luminária LED 24W"], "Ventilador de Teto c/ Luminária LED 24W")
    if "REFLET" in txt or "HOLOF" in txt or "QUINTAL" in txt or "EXTER" in txt or "JARD" in txt:
        if "100" in txt:
            return _pick(["Refletor LED Externo Quintal IP66 100W"], "Refletor LED Externo Quintal IP66 50W")
        if "30" in txt:
            return _pick(["Refletor LED Externo Quintal IP66 30W"], "Refletor LED Externo Quintal IP66 50W")
        return _pick(["Refletor LED Externo Quintal IP66 50W"], "Refletor LED Externo Quintal IP66 50W")
    if eh_linear or "PERFIL" in txt or "FITA" in txt or "RASGO" in txt or "TRILHO" in txt:
        return _pick(["Perfil LED Embutido 24V 18W/m", "PERFIL", "FITA"], "Perfil LED Embutido 24V 18W/m")
    if "PENDENT" in txt or "LUSTRE" in txt:
        return _pick(["Pendente Decorativo LED 15W", "PENDENTE"], "Spot Embutido DICROICA 7W")
    if "ARAND" in txt or "BALIZ" in txt:
        return _pick(["Arandela Parede LED 8W", "ARANDELA"], "Spot Embutido DICROICA 7W")
    if "PLAFON" in txt or "PAINEL" in txt or "TETO" in txt or "CENTRAL" in txt:
        return _pick(["Plafon LED Sobrepor 24W", "PLAFON", "PAINEL"], "Plafon LED Sobrepor 24W")
    return _pick(["Spot Embutido DICROICA 7W", "SPOT"], "Spot Embutido DICROICA 7W")


def extrair_iluminacao_dxf(
    dxf_bytes: bytes,
    layers_ilum: list[str],
    escala: float = 1.0,
    ambientes: list[dict] | None = None,
    cfg_global: dict | None = None,
    mdxf_mod=None,
) -> list[dict]:
    """
    Lê pontos de iluminação diretamente das layers escolhidas no DXF:
    - Blocos INSERT (capturando posição, rotação e nome do bloco);
    - Círculos (CIRCLE) com raio entre 0,03 m e 0,85 m;
    - Pontos (POINT);
    - Polilinhas fechadas pequenas (plafons/painéis) ou polilinhas abertas (perfis/fitas LED).
    """
    if not dxf_bytes or not layers_ilum:
        return []

    set_ly = {_norm(x) for x in layers_ilum}
    doc = None
    if mdxf_mod is not None and hasattr(mdxf_mod, "_ler_doc_dxf"):
        try:
            doc = mdxf_mod._ler_doc_dxf(dxf_bytes)
        except Exception:
            doc = None

    if doc is None:
        import ezdxf, os, tempfile
        with tempfile.NamedTemporaryFile(suffix=".dxf", delete=False) as tf:
            tf.write(dxf_bytes)
            tmp = tf.name
        try:
            try:
                doc = ezdxf.readfile(tmp)
            except Exception:
                from ezdxf import recover
                doc, _ = recover.readfile(tmp)
        finally:
            try:
                os.remove(tmp)
            except Exception:
                pass

    msp = doc.modelspace()
    candidatos = []

    for ent in msp:
        ly_raw = str(getattr(ent.dxf, "layer", "") or "")
        if _norm(ly_raw) not in set_ly:
            continue
        tp = ent.dxftype()
        if tp == "INSERT":
            ins = ent.dxf.insert
            cx = float(ins.x) * escala
            cy = float(ins.y) * escala
            rot = float(getattr(ent.dxf, "rotation", 0.0) or 0.0) % 360.0
            bnome = str(getattr(ent.dxf, "name", "") or "")
            candidatos.append({"cx": cx, "cy": cy, "rot": rot, "nome": bnome, "layer": ly_raw, "linear": False, "comp": 1.5})
        elif tp == "CIRCLE":
            c = ent.dxf.center
            r = float(ent.dxf.radius) * escala
            if 0.025 <= r <= 0.90:
                candidatos.append({"cx": float(c.x) * escala, "cy": float(c.y) * escala, "rot": 0.0, "nome": "CIRCLE", "layer": ly_raw, "linear": False, "comp": 1.5})
        elif tp == "POINT":
            loc = ent.dxf.location
            candidatos.append({"cx": float(loc.x) * escala, "cy": float(loc.y) * escala, "rot": 0.0, "nome": "POINT", "layer": ly_raw, "linear": False, "comp": 1.5})
        elif tp == "LWPOLYLINE":
            pts = [(float(p[0]) * escala, float(p[1]) * escala) for p in ent.get_points("xy")]
            if len(pts) < 2:
                continue
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            dx_b, dy_b = max(xs) - min(xs), max(ys) - min(ys)
            if ent.closed and max(dx_b, dy_b) <= 1.40 and max(dx_b, dy_b) >= 0.06:
                candidatos.append({
                    "cx": 0.5 * (min(xs) + max(xs)),
                    "cy": 0.5 * (min(ys) + max(ys)),
                    "rot": 0.0, "nome": "PLAFON_POLY", "layer": ly_raw, "linear": False, "comp": 1.5,
                })
            elif not ent.closed:
                comp = sum(math.hypot(pts[k + 1][0] - pts[k][0], pts[k + 1][1] - pts[k][1]) for k in range(len(pts) - 1))
                if 0.35 <= comp <= 12.0:
                    ang = math.degrees(math.atan2(pts[-1][1] - pts[0][1], pts[-1][0] - pts[0][0])) % 360.0
                    candidatos.append({
                        "cx": 0.5 * (pts[0][0] + pts[-1][0]),
                        "cy": 0.5 * (pts[0][1] + pts[-1][1]),
                        "rot": round(ang, 1), "nome": "PERFIL_LED", "layer": ly_raw, "linear": True, "comp": round(comp, 2),
                    })
        elif tp == "LINE":
            s, e = ent.dxf.start, ent.dxf.end
            p1 = (float(s.x) * escala, float(s.y) * escala)
            p2 = (float(e.x) * escala, float(e.y) * escala)
            comp = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
            if 0.45 <= comp <= 10.0 and any(k in _norm(ly_raw) for k in ("PERFIL", "FITA", "LED", "LIN", "TRILHO")):
                ang = math.degrees(math.atan2(p2[1] - p1[1], p2[0] - p1[0])) % 360.0
                candidatos.append({
                    "cx": 0.5 * (p1[0] + p2[0]),
                    "cy": 0.5 * (p1[1] + p2[1]),
                    "rot": round(ang, 1), "nome": "PERFIL_LED", "layer": ly_raw, "linear": True, "comp": round(comp, 2),
                })

    # Deduplica pontos muito próximos (< 0,18 m)
    unicos = []
    for c in candidatos:
        if any(math.hypot(c["cx"] - u["cx"], c["cy"] - u["cy"]) < 0.18 for u in unicos):
            continue
        unicos.append(c)

    # Mapeamento espacial de ambientes
    amb_polys = []
    try:
        from shapely.geometry import Point, Polygon
        for a in (ambientes or []):
            poly_pts = a.get("poligono")
            if poly_pts and len(poly_pts) >= 4:
                amb_polys.append((a, Polygon(poly_pts)))
    except Exception:
        Point = None

    z_piso_g = float((cfg_global or {}).get("nivel_piso_base", 0.0))
    z_laje_g = float((cfg_global or {}).get("nivel_laje_sup", 2.90))

    resultado = []
    for idx, c in enumerate(unicos, start=1):
        amb_nome = ""
        alt_z = round(z_laje_g - 0.15, 2)
        if Point is not None and amb_polys:
            pt = Point(c["cx"], c["cy"])
            for amb, poly in amb_polys:
                if poly.buffer(0.15).contains(pt):
                    amb_nome = amb["nome"]
                    zp = float(amb.get("nivel_piso", z_piso_g))
                    alt_z = round(zp + float(amb.get("altura_gesso", 2.70)), 2) if amb.get("tem_gesso", True) else round(z_laje_g - 0.05, 2)
                    break

        modelo, spec = _inferir_modelo_por_nome(c["nome"], c["layer"], eh_linear=c["linear"])
        eh_lin = bool(c["linear"] or spec.get("linear", False))
        sub = classificar_subtipo_luminaria(modelo, eh_lin)
        if sub == "refletor_quintal" and not amb_nome:
            alt_z = round(z_piso_g + 2.60, 2)
        elif sub == "ventilador_teto":
            alt_z = round(max(2.35, alt_z - 0.15), 2)

        resultado.append({
            "id": f"IL{idx:02d}",
            "ativo": True,
            "modelo": modelo,
            "subtipo": sub,
            "ambiente": amb_nome,
            "quadro_id": "QDG",
            "circuito": "IL01",
            "cx": round(c["cx"], 4),
            "cy": round(c["cy"], 4),
            "altura_z": alt_z,
            "rotacao_graus": round(c["rot"], 1),
            "linear": eh_lin,
            "comprimento_m": round(c["comp"], 2),
            "qtd_no_ponto": 1,
            "potencia_w": float(spec.get("potencia_w", 10.0)),
            "fluxo_lm": float(spec.get("fluxo_lm", 800.0)),
            "tensao": str(spec.get("tensao", "Bivolt")),
            "temp_cor": str(spec.get("temp_cor", "3000K (Branco Quente)")),
            "tecla_comando": "",
            "tipo_ligacao": OPCOES_TIPO_LIGACAO_ILUM[0],
            "interruptores_ids": [],
            "serie_anterior_id": "",
            "obs": f"Extraído DXF ({c['nome']})" if c["nome"] not in ("CIRCLE", "POINT") else "",
            "origem_dxf_layer": c["layer"],
        })
    return resultado


def mesclar_iluminacao_extraida_no_projeto(dados: dict, ilum_extraidas: list[dict]) -> tuple[int, int]:
    """
    Mescla luminárias extraídas do DXF preservando todas as edições já feitas pelo usuário
    (match por proximidade <= 0,35 m). Retorna `(mantidas, novas)`.
    """
    existentes = list(dados.get("iluminacao") or [])
    usados_idx: set[int] = set()
    novas = 0
    mantidas = 0

    def _prox_id(lista):
        nums = []
        for x in lista:
            m = re.match(r"^IL(\d+)$", str(x.get("id", "")), flags=re.I)
            if m:
                nums.append(int(m.group(1)))
        return f"IL{max(nums + [0]) + 1:02d}"

    for ext in (ilum_extraidas or []):
        achou = None
        for j, cur in enumerate(existentes):
            if j in usados_idx:
                continue
            if math.hypot(float(ext["cx"]) - float(cur.get("cx", 0)), float(ext["cy"]) - float(cur.get("cy", 0))) <= 0.35:
                achou = j
                break
        if achou is not None:
            usados_idx.add(achou)
            mantidas += 1
        else:
            novo_item = dict(ext)
            novo_item["id"] = _prox_id(existentes)
            existentes.append(novo_item)
            novas += 1

    dados["iluminacao"] = existentes
    normalizar_campos_rcp_iluminacao(dados)
    return mantidas, novas


# ==============================================================================
# SINCRONIA DE COMANDOS (SIMPLES, EM SÉRIE, THREE-WAY, FOUR-WAY) & PONTE 2D
# ==============================================================================

def _proxima_tecla_comando(dados: dict) -> str:
    usadas = {str(il.get("tecla_comando") or "").strip().lower() for il in dados.get("iluminacao", []) if il.get("tecla_comando")}
    for ch in "abcdefghijklmnopqrstuvwxyz":
        if ch not in usadas:
            return ch
    n = 1
    while f"k{n}" in usadas:
        n += 1
    return f"k{n}"


def sincronizar_comandos_nos_interruptores(dados: dict) -> None:
    """Atualiza o resumo textual `comando_iluminacao` de cada interruptor a partir das ligações da RCP."""
    mapa_int: dict[str, list[str]] = {}
    for il in dados.get("iluminacao", []):
        if not il.get("ativo", True):
            continue
        tecla = str(il.get("tecla_comando") or "").strip()
        tipo_l = str(il.get("tipo_ligacao") or OPCOES_TIPO_LIGACAO_ILUM[0])
        cod_t = "3W" if "Three-Way" in tipo_l else ("4W" if "Four-Way" in tipo_l else ("Série" if "Série" in tipo_l else "S"))
        lbl_il = f"[{tecla or il['id']}:{cod_t}] {il['id']}"
        for iid_int in (il.get("interruptores_ids") or []):
            mapa_int.setdefault(str(iid_int), []).append(lbl_il)

    for el in dados.get("eletrica", []):
        if el["id"] in mapa_int:
            el["comando_iluminacao"] = " + ".join(dict.fromkeys(mapa_int[el["id"]]))[:90]


def resumir_ligacoes_rcp(dados: dict) -> list[dict]:
    """Agrupa ligações por tecla/grupo mostrando tipo, interruptores, luminárias e fiação NBR 5410."""
    normalizar_campos_rcp_iluminacao(dados)
    grupos: dict[str, dict] = {}
    for il in dados.get("iluminacao", []):
        if not il.get("ativo", True):
            continue
        tecla = str(il.get("tecla_comando") or "").strip() or f"({il['id']})"
        g = grupos.setdefault(
            tecla,
            {
                "tecla": tecla,
                "tipo_ligacao": il.get("tipo_ligacao", OPCOES_TIPO_LIGACAO_ILUM[0]),
                "interruptores": [],
                "luminarias": [],
                "ambientes": set(),
                "circuito": f"{il.get('quadro_id', 'QDG')}/{il.get('circuito', 'IL01')}",
                "pot_w": 0.0,
            },
        )
        g["luminarias"].append(il["id"])
        for xi in (il.get("interruptores_ids") or []):
            if xi not in g["interruptores"]:
                g["interruptores"].append(xi)
        if il.get("ambiente"):
            g["ambientes"].add(il["ambiente"])
        p_il = float(il.get("potencia_w", 7.0)) * (float(il.get("comprimento_m", 1.5)) if il.get("linear") else float(il.get("qtd_no_ponto", 1)))
        g["pot_w"] += p_il

    tabela = []
    for tecla, g in sorted(grupos.items(), key=lambda kv: kv[0]):
        tl = g["tipo_ligacao"]
        n_int = len(g["interruptores"])
        n_lum = len(g["luminarias"])
        if "Three-Way" in tl:
            fiacao = "Fase + 2 Retornos Paralelos (1,5 mm²) + Neutro + PE"
            status = "🟢 OK (2 pontos)" if n_int == 2 else f"⚠️ Three-Way requer 2 interruptores (atual: {n_int})"
        elif "Four-Way" in tl:
            fiacao = "Fase + 2 Retornos Paralelos + 2 Retornos Intermediários (1,5 mm²)"
            status = "🟢 OK (3+ pontos)" if n_int >= 3 else f"⚠️ Four-Way requer 3+ interruptores (atual: {n_int})"
        elif "Série" in tl:
            fiacao = f"Fase + Retorno encadeado em série ({n_lum} luminárias no mesmo comando)"
            status = "🟢 OK" if n_int >= 1 else "🟠 Vincule ao menos 1 interruptor"
        elif "Sensor" in tl:
            fiacao = "Fase + Neutro + Retorno Sensor/Fotocélula (1,5 mm²)"
            status = "🟢 Automático"
        elif "Direto" in tl:
            fiacao = "Direto no disjuntor do quadro (sem interruptor)"
            status = "🟢 Direto"
        else:
            fiacao = "Fase + 1 Retorno Simples (1,5 mm²) + Neutro + PE"
            status = "🟢 OK" if n_int >= 1 else "🟠 Sem interruptor vinculado"

        tabela.append({
            "Tecla / Grupo": g["tecla"],
            "Tipo de Ligação": tl,
            "Quadro / Circ.": g["circuito"],
            "Interruptores": ", ".join(g["interruptores"]) if g["interruptores"] else "—",
            "Luminárias": ", ".join(g["luminarias"]),
            "Pot. Grupo (W)": round(g["pot_w"], 1),
            "Fiação NBR 5410": fiacao,
            "Conferência": status,
        })
    return tabela


def processar_comando_rcp_2d(dados: dict, raw_json: str, ultimo_proc: str, cfg_global: dict | None = None) -> tuple[bool, str, str]:
    """Processa ações vindas da Planta Baixa Refletida de Teto interativa."""
    if not raw_json or raw_json == ultimo_proc:
        return False, "", ultimo_proc
    try:
        cmd = json.loads(raw_json)
    except Exception:
        return False, "", raw_json

    normalizar_campos_rcp_iluminacao(dados)
    acao = cmd.get("action")

    if acao == "EDIT_ILU_RCP":
        iid = str(cmd.get("id") or "")
        alvo = next((x for x in dados["iluminacao"] if x["id"] == iid), None)
        if not alvo:
            return False, "", raw_json
        cat = injetar_modelos_em_catalogo_infra()
        mod_n = str(cmd.get("modelo") or alvo["modelo"])
        spec_n = cat.get(mod_n, {})
        eh_lin = bool(cmd.get("linear", spec_n.get("linear", alvo.get("linear", False))))
        alvo["modelo"] = mod_n
        alvo["subtipo"] = classificar_subtipo_luminaria(mod_n, eh_lin)
        alvo["quadro_id"] = str(cmd.get("quadro_id") or alvo.get("quadro_id", "QDG")).strip() or "QDG"
        alvo["circuito"] = str(cmd.get("circuito") or alvo.get("circuito", "IL01")).strip().upper() or "IL01"
        alvo["potencia_w"] = round(max(0.0, float(cmd.get("potencia_w", alvo.get("potencia_w", 7.0)))), 1)
        alvo["fluxo_lm"] = round(max(0.0, float(cmd.get("fluxo_lm", alvo.get("fluxo_lm", 560.0)))), 0)
        alvo["temp_cor"] = str(cmd.get("temp_cor") or alvo.get("temp_cor", "3000K (Branco Quente)"))
        alvo["tensao"] = str(cmd.get("tensao") or alvo.get("tensao", "Bivolt"))
        alvo["linear"] = eh_lin
        alvo["comprimento_m"] = round(max(0.2, float(cmd.get("comprimento_m", alvo.get("comprimento_m", 1.50)))), 2)
        alvo["qtd_no_ponto"] = max(1, int(cmd.get("qtd_no_ponto", alvo.get("qtd_no_ponto", 1))))
        alvo["cx"] = round(float(cmd.get("cx", alvo["cx"])), 4)
        alvo["cy"] = round(float(cmd.get("cy", alvo["cy"])), 4)
        alvo["altura_z"] = round(max(0.2, float(cmd.get("altura_z", alvo["altura_z"]))), 2)
        alvo["rotacao_graus"] = round(float(cmd.get("rotacao_graus", alvo.get("rotacao_graus", 0.0))) % 360.0, 1)
        alvo["ambiente"] = str(cmd.get("ambiente") or "").strip()
        alvo["obs"] = str(cmd.get("obs") or "").strip()
        alvo["tecla_comando"] = str(cmd.get("tecla_comando") or "").strip()[:8]
        tl = str(cmd.get("tipo_ligacao") or OPCOES_TIPO_LIGACAO_ILUM[0])
        alvo["tipo_ligacao"] = tl if tl in OPCOES_TIPO_LIGACAO_ILUM else OPCOES_TIPO_LIGACAO_ILUM[0]
        ints = cmd.get("interruptores_ids") or []
        alvo["interruptores_ids"] = [str(x).strip() for x in ints if str(x).strip()]
        alvo["serie_anterior_id"] = str(cmd.get("serie_anterior_id") or "").strip()
        alvo["ativo"] = bool(cmd.get("ativo", True))
        if bool(cmd.get("aplicar_mesmo_circuito", False)):
            chave_circ_alvo = f"{alvo['quadro_id']}/{alvo['circuito']}".upper()
            tecla_ref = alvo["tecla_comando"] or _proxima_tecla_comando(dados)
            alvo["tecla_comando"] = tecla_ref
            eh_serie_c = ("Série" in alvo["tipo_ligacao"])
            ant_c = alvo["id"]
            for outro in dados["iluminacao"]:
                if outro["id"] == alvo["id"] or not outro.get("ativo", True):
                    continue
                if f"{outro.get('quadro_id', 'QDG')}/{outro.get('circuito', 'IL01')}".upper() == chave_circ_alvo:
                    outro["tecla_comando"] = tecla_ref
                    outro["tipo_ligacao"] = alvo["tipo_ligacao"]
                    outro["interruptores_ids"] = list(alvo["interruptores_ids"])
                    outro["serie_anterior_id"] = ant_c if eh_serie_c else ""
                    ant_c = outro["id"]
        sincronizar_comandos_nos_interruptores(dados)
        return True, f"💡 {iid} ({alvo['modelo']}) atualizado na Planta Refletida de Teto!", raw_json

    if acao == "ADD_ILU_RCP":
        cat = injetar_modelos_em_catalogo_infra()
        mod_n = str(cmd.get("modelo") or "Spot Embutido DICROICA 7W")
        spec_n = cat.get(mod_n, {"potencia_w": 7.0, "fluxo_lm": 560.0, "temp_cor": "3000K (Branco Quente)", "tensao": "Bivolt", "linear": False})
        nums = []
        for x in dados["iluminacao"]:
            m = re.match(r"^IL(\d+)$", str(x.get("id", "")), flags=re.I)
            if m:
                nums.append(int(m.group(1)))
        novo_id = f"IL{max(nums + [0]) + 1:02d}"
        cx = round(float(cmd.get("cx", 2.0)), 4)
        cy = round(float(cmd.get("cy", 2.0)), 4)

        amb_nome = ""
        alt_z = round(float((cfg_global or {}).get("nivel_laje_sup", 2.90)) - 0.15, 2)
        try:
            from shapely.geometry import Point, Polygon
            pt = Point(cx, cy)
            for a in dados.get("ambientes", []):
                if a.get("poligono") and len(a["poligono"]) >= 4 and Polygon(a["poligono"]).buffer(0.12).contains(pt):
                    amb_nome = a["nome"]
                    alt_z = round(float(a.get("nivel_piso", 0.0)) + float(a.get("altura_gesso", 2.70)), 2) if a.get("tem_gesso", True) else alt_z
                    break
        except Exception:
            pass

        eh_lin = bool(spec_n.get("linear", False))
        sub = classificar_subtipo_luminaria(mod_n, eh_lin)
        dados["iluminacao"].append({
            "id": novo_id,
            "ativo": True,
            "modelo": mod_n,
            "subtipo": sub,
            "ambiente": amb_nome,
            "quadro_id": "QDG",
            "circuito": "IL01",
            "cx": cx,
            "cy": cy,
            "altura_z": alt_z,
            "rotacao_graus": 0.0,
            "linear": eh_lin,
            "comprimento_m": 1.50,
            "qtd_no_ponto": 1,
            "potencia_w": float(spec_n.get("potencia_w", 10.0)),
            "fluxo_lm": float(spec_n.get("fluxo_lm", 800.0)),
            "tensao": str(spec_n.get("tensao", "Bivolt")),
            "temp_cor": str(spec_n.get("temp_cor", "3000K (Branco Quente)")),
            "tecla_comando": "",
            "tipo_ligacao": OPCOES_TIPO_LIGACAO_ILUM[0],
            "interruptores_ids": [],
            "serie_anterior_id": "",
            "obs": "",
        })
        return True, f"💡 {novo_id} ({mod_n}) inserida em ({cx:.2f}, {cy:.2f})!", raw_json

    if acao == "DEL_ILU_RCP":
        iid = str(cmd.get("id") or "")
        dados["iluminacao"] = [x for x in dados["iluminacao"] if x["id"] != iid]
        sincronizar_comandos_nos_interruptores(dados)
        return True, f"🗑️ Luminária {iid} removida!", raw_json

    if acao == "LINK_RCP_GROUP":
        ints_sel = list(dict.fromkeys(str(x).strip() for x in (cmd.get("interruptores_ids") or []) if str(x).strip()))
        ilums_sel = [str(x).strip() for x in (cmd.get("luminarias_ids") or []) if str(x).strip()]
        circs_sel = {str(x).strip().upper() for x in (cmd.get("circuitos") or []) if str(x).strip()}
        if circs_sel:
            for il_c in dados["iluminacao"]:
                if il_c.get("ativo", True):
                    ch_c = f"{il_c.get('quadro_id', 'QDG')}/{il_c.get('circuito', 'IL01')}".upper()
                    if ch_c in circs_sel and il_c["id"] not in ilums_sel:
                        ilums_sel.append(il_c["id"])

        tipo_l = str(cmd.get("tipo_ligacao") or "").strip()
        if tipo_l not in OPCOES_TIPO_LIGACAO_ILUM:
            tipo_l = OPCOES_TIPO_LIGACAO_ILUM[0]
        # Se o usuário selecionou 2+ interruptores e deixou em Simples, promove automaticamente para Three-Way / Four-Way
        if tipo_l == OPCOES_TIPO_LIGACAO_ILUM[0]:
            if len(ints_sel) >= 3:
                tipo_l = "Four-Way / Intermediário (3+ Interruptores)"
            elif len(ints_sel) == 2:
                tipo_l = "Three-Way / Paralelo (2 Interruptores)"

        tecla = str(cmd.get("tecla_comando") or "").strip()[:8] or _proxima_tecla_comando(dados)

        if not ilums_sel:
            return False, "", raw_json

        por_id = {x["id"]: x for x in dados["iluminacao"]}
        eh_serie = ("Série" in tipo_l) or len(ilums_sel) > 1
        ant_id = ""
        for idx_i, iid in enumerate(ilums_sel):
            il = por_id.get(iid)
            if not il:
                continue
            il["tecla_comando"] = tecla
            il["tipo_ligacao"] = tipo_l
            il["interruptores_ids"] = list(ints_sel)
            il["serie_anterior_id"] = ant_id if (eh_serie and idx_i > 0) else ""
            ant_id = iid

        sincronizar_comandos_nos_interruptores(dados)
        return True, f"🔗 Ligação [{tecla}] ({tipo_l}): {', '.join(ints_sel) or 'Auto'} ➔ {', '.join(ilums_sel)} gravada!", raw_json

    if acao == "LINK_RCP_SWITCH":
        # Ação disparada ao clicar diretamente em um Interruptor no gráfico 2D da RCP!
        int_principal = str(cmd.get("interruptor_id") or "").strip()
        ints_sel = [str(x).strip() for x in (cmd.get("interruptores_ids") or []) if str(x).strip()]
        if int_principal and int_principal not in ints_sel and not bool(cmd.get("permitir_remover_principal", False)):
            ints_sel.insert(0, int_principal)
        ints_sel = list(dict.fromkeys(ints_sel))

        circs_sel = {str(x).strip().upper() for x in (cmd.get("circuitos") or []) if str(x).strip()}
        ilums_sel = [str(x).strip() for x in (cmd.get("luminarias_ids") or []) if str(x).strip()]

        alvos = []
        vistos = set()
        for il in dados["iluminacao"]:
            if not il.get("ativo", True):
                continue
            ch_c = f"{il.get('quadro_id', 'QDG')}/{il.get('circuito', 'IL01')}".upper()
            if il["id"] in ilums_sel or ch_c in circs_sel:
                if il["id"] not in vistos:
                    alvos.append(il)
                    vistos.add(il["id"])

        if not alvos:
            return False, "Selecione ao menos um circuito ou luminária para vincular.", raw_json

        tipo_l = str(cmd.get("tipo_ligacao") or "").strip()
        if tipo_l not in OPCOES_TIPO_LIGACAO_ILUM:
            if len(ints_sel) >= 3:
                tipo_l = "Four-Way / Intermediário (3+ Interruptores)"
            elif len(ints_sel) == 2:
                tipo_l = "Three-Way / Paralelo (2 Interruptores)"
            elif len(alvos) > 1:
                tipo_l = "Em Série / Grupo (Múltiplas Luminárias)"
            else:
                tipo_l = OPCOES_TIPO_LIGACAO_ILUM[0]

        tecla = str(cmd.get("tecla_comando") or "").strip()[:8]
        if not tecla:
            tecla_exist = next((str(x.get("tecla_comando") or "").strip() for x in alvos if str(x.get("tecla_comando") or "").strip()), "")
            tecla = tecla_exist or _proxima_tecla_comando(dados)

        eh_serie = ("Série" in tipo_l) or len(alvos) > 1
        ant_id = ""
        for idx_i, il in enumerate(alvos):
            il["tecla_comando"] = tecla
            il["tipo_ligacao"] = tipo_l
            il["interruptores_ids"] = list(ints_sel)
            il["serie_anterior_id"] = ant_id if (eh_serie and idx_i > 0) else ""
            ant_id = il["id"]

        sincronizar_comandos_nos_interruptores(dados)
        return True, f"🔗 Interruptor(es) {', '.join(ints_sel) or '—'} vinculados a {len(alvos)} luminária(s) [{tecla}] ({tipo_l})!", raw_json

    if acao == "MOVE_ILU_RCP":
        iid = str(cmd.get("id") or "")
        alvo = next((x for x in dados["iluminacao"] if x["id"] == iid), None)
        if not alvo:
            return False, "", raw_json
        alvo["cx"] = round(float(cmd.get("cx", alvo["cx"])), 4)
        alvo["cy"] = round(float(cmd.get("cy", alvo["cy"])), 4)
        return True, f"📍 {iid} movida para ({alvo['cx']:.2f}, {alvo['cy']:.2f})!", raw_json

    return False, "", raw_json


# ==============================================================================
# MALHAS 3D EXTRAS (VENTILADOR DE TETO 3 PÁS & REFLETOR DE QUINTAL)
# ==============================================================================

def _prisma_rot_z(cx: float, cy: float, lx: float, ly: float, z0: float, z1: float, rot_deg: float = 0.0):
    if lx <= 1e-4 or ly <= 1e-4 or z1 <= z0 + 1e-4:
        return [], []
    rad = math.radians(float(rot_deg))
    c, s = math.cos(rad), math.sin(rad)
    hx, hy = lx * 0.5, ly * 0.5
    xy = [(cx + ux * c - uy * s, cy + ux * s + uy * c) for ux, uy in ((-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy))]
    v = [(p[0], p[1], z0) for p in xy] + [(p[0], p[1], z1) for p in xy]
    q = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (2, 3, 7, 6), (1, 2, 6, 5), (3, 0, 4, 7)]
    return v, q


def gerar_malhas_3d_iluminacao_extra(dados: dict) -> list:
    """Gera malhas 3D detalhadas (pás/haste/bojo) para Ventilador de Teto e corpo direcional para Refletores."""
    malhas_extra = []
    for il in dados.get("iluminacao", []):
        if not il.get("ativo", True):
            continue
        sub = classificar_subtipo_luminaria(il.get("modelo", ""), bool(il.get("linear", False)))
        cx = float(il.get("cx", 2.0))
        cy = float(il.get("cy", 2.0))
        z = float(il.get("altura_z", 2.60))
        rot = float(il.get("rotacao_graus", 0.0))

        if sub == "ventilador_teto":
            # Haste vertical + corpo motor + bojo luminária LED + 3 pás a 120°
            for args in (
                (cx, cy, 0.04, 0.04, z, z + 0.22, rot),
                (cx, cy, 0.22, 0.22, z - 0.05, z + 0.03, rot),
                (cx, cy, 0.20, 0.20, z - 0.11, z - 0.05, rot),
            ):
                v, q = _prisma_rot_z(*args)
                if v:
                    malhas_extra.append((v, q))
            for ang_pa in (0.0, 120.0, 240.0):
                a_tot = rot + ang_pa
                rad = math.radians(a_tot)
                px = cx + 0.30 * math.cos(rad)
                py = cy + 0.30 * math.sin(rad)
                v, q = _prisma_rot_z(px, py, 0.48, 0.13, z - 0.01, z + 0.01, a_tot)
                if v:
                    malhas_extra.append((v, q))

        elif sub == "refletor_quintal":
            # Corpo do refletor LED direcionado conforme rotacao_graus
            v, q = _prisma_rot_z(cx, cy, 0.24, 0.10, z - 0.09, z + 0.09, rot)
            if v:
                malhas_extra.append((v, q))
    return malhas_extra


# ==============================================================================
# EXPORTAÇÃO DXF DA PLANTA BAIXA REFLETIDA DE TETO (RCP — ABNT)
# ==============================================================================

def exportar_planta_refletida_teto_dxf(dados: dict) -> bytes:
    import ezdxf
    normalizar_campos_rcp_iluminacao(dados)
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    if "DASHED" not in doc.linetypes:
        try:
            doc.linetypes.add("DASHED", pattern=[0.20, 0.12, -0.08], description="Tracejado")
        except Exception:
            pass
    tem_dash = "DASHED" in doc.linetypes

    for ly, cor in (
        ("ARQ_RCP_BASE_CINZA", 9),
        ("ARQ_RCP_MOBILIARIO_CINZA", 253),
        ("ARQ_RCP_GESSO_SANCAS", 4),
        ("ARQ_RCP_LUMINARIAS", 2),
        ("ARQ_RCP_INTERRUPTORES", 1),
        ("ARQ_RCP_COMANDOS", 6),
        ("ARQ_RCP_TEXTOS", 7),
    ):
        doc.layers.add(ly, color=cor)

    # 1. Base cinza fraca (paredes + esquadrias + móveis)
    for w in dados.get("paredes", []):
        msp.add_line((float(w["x1"]), float(w["y1"])), (float(w["x2"]), float(w["y2"])), dxfattribs={"layer": "ARQ_RCP_BASE_CINZA"})
    for e in dados.get("esquadrias", []):
        if not e.get("ativa", True):
            continue
        p1, p2 = e.get("p1_vao"), e.get("p2_vao")
        if p1 and p2:
            msp.add_line((float(p1[0]), float(p1[1])), (float(p2[0]), float(p2[1])), dxfattribs={"layer": "ARQ_RCP_BASE_CINZA"})
    for m in list(dados.get("moveis", [])) + list(dados.get("humanizacao", [])):
        if not m.get("ativo", True):
            continue
        cx_m, cy_m = float(m.get("cx", 0)), float(m.get("cy", 0))
        lw = float(m.get("largura", 0.6)) * 0.5
        lp = float(m.get("profundidade", 0.6)) * 0.5
        rot = math.radians(float(m.get("rotacao_graus", 0.0)))
        c_r, s_r = math.cos(rot), math.sin(rot)
        pts_m = [(cx_m + ux * c_r - uy * s_r, cy_m + ux * s_r + uy * c_r) for ux, uy in ((-lw, -lp), (lw, -lp), (lw, lp), (-lw, lp), (-lw, -lp))]
        msp.add_lwpolyline(pts_m, dxfattribs={"layer": "ARQ_RCP_MOBILIARIO_CINZA"})

    # 2. Detalhes de Gesso / Forro / Sancas (Destaque ciano)
    for amb in dados.get("ambientes", []):
        if amb.get("tem_gesso", True) and amb.get("poligono") and len(amb["poligono"]) >= 4:
            msp.add_lwpolyline([(float(p[0]), float(p[1])) for p in amb["poligono"]], dxfattribs={"layer": "ARQ_RCP_GESSO_SANCAS"})
        msp.add_text(
            f"{amb['nome']} (F={float(amb.get('altura_gesso', 2.70)):.2f}m)" if amb.get("tem_gesso", True) else amb["nome"],
            dxfattribs={"layer": "ARQ_RCP_TEXTOS", "height": 0.11, "insert": (float(amb["cx"]), float(amb["cy"]))},
        )
    for gs in dados.get("gesso_complexo", []):
        if not gs.get("ativo", True):
            continue
        cx_g, cy_g = float(gs.get("cx", 0)), float(gs.get("cy", 0))
        lx_g = float(gs.get("largura", 2.0)) * 0.5
        ly_g = float(gs.get("comprimento", gs.get("profundidade", 2.0))) * 0.5
        msp.add_lwpolyline(
            [(cx_g - lx_g, cy_g - ly_g), (cx_g + lx_g, cy_g - ly_g), (cx_g + lx_g, cy_g + ly_g), (cx_g - lx_g, cy_g + ly_g), (cx_g - lx_g, cy_g - ly_g)],
            dxfattribs={"layer": "ARQ_RCP_GESSO_SANCAS"},
        )

    # 3. Interruptores (Destaque vermelho)
    ints_map = {}
    for it in obter_interruptores_planta(dados):
        ints_map[it["id"]] = it
        ix, iy = it["x"], it["y"]
        msp.add_circle((ix, iy), radius=0.07, dxfattribs={"layer": "ARQ_RCP_INTERRUPTORES"})
        msp.add_text(it["id"], dxfattribs={"layer": "ARQ_RCP_INTERRUPTORES", "height": 0.08, "insert": (ix + 0.09, iy + 0.04)})

    # 4. Luminárias (Destaque amarelo) + Linhas de Comando (Magenta tracejado)
    ilum_map = {il["id"]: il for il in dados.get("iluminacao", []) if il.get("ativo", True)}
    for il in ilum_map.values():
        x, y = float(il["cx"]), float(il["cy"])
        sub = il.get("subtipo") or classificar_subtipo_luminaria(il.get("modelo", ""), bool(il.get("linear", False)))
        rot = math.radians(float(il.get("rotacao_graus", 0.0)))
        if sub == "ventilador_teto":
            msp.add_circle((x, y), radius=0.14, dxfattribs={"layer": "ARQ_RCP_LUMINARIAS"})
            for a_d in (0, 120, 240):
                ar = rot + math.radians(a_d)
                msp.add_line((x, y), (x + 0.52 * math.cos(ar), y + 0.52 * math.sin(ar)), dxfattribs={"layer": "ARQ_RCP_LUMINARIAS"})
        elif sub == "refletor_quintal":
            c_r, s_r = math.cos(rot), math.sin(rot)
            msp.add_lwpolyline(
                [(x + ux * c_r - uy * s_r, y + ux * s_r + uy * c_r) for ux, uy in ((-0.12, -0.07), (0.12, -0.07), (0.12, 0.07), (-0.12, 0.07), (-0.12, -0.07))],
                dxfattribs={"layer": "ARQ_RCP_LUMINARIAS"},
            )
            msp.add_line((x, y), (x + 0.45 * math.cos(rot - 0.35), y + 0.45 * math.sin(rot - 0.35)), dxfattribs={"layer": "ARQ_RCP_LUMINARIAS"})
            msp.add_line((x, y), (x + 0.45 * math.cos(rot + 0.35), y + 0.45 * math.sin(rot + 0.35)), dxfattribs={"layer": "ARQ_RCP_LUMINARIAS"})
        elif sub == "linear":
            hl = float(il.get("comprimento_m", 1.5)) * 0.5
            msp.add_line((x - hl * math.cos(rot), y - hl * math.sin(rot)), (x + hl * math.cos(rot), y + hl * math.sin(rot)), dxfattribs={"layer": "ARQ_RCP_LUMINARIAS"})
        else:
            r_l = 0.14 if sub == "plafon" else 0.09
            msp.add_circle((x, y), radius=r_l, dxfattribs={"layer": "ARQ_RCP_LUMINARIAS"})
            msp.add_line((x - r_l, y), (x + r_l, y), dxfattribs={"layer": "ARQ_RCP_LUMINARIAS"})
            msp.add_line((x, y - r_l), (x, y + r_l), dxfattribs={"layer": "ARQ_RCP_LUMINARIAS"})

        tecla = str(il.get("tecla_comando") or "").strip()
        rotulo = f"{il['id']}{(' [' + tecla + ']') if tecla else ''} ({il.get('circuito', 'IL01')})"
        msp.add_text(rotulo, dxfattribs={"layer": "ARQ_RCP_TEXTOS", "height": 0.08, "insert": (x + 0.14, y - 0.06)})

        att_cmd = {"layer": "ARQ_RCP_COMANDOS"}
        if tem_dash:
            att_cmd["linetype"] = "DASHED"
        ant_s = ilum_map.get(str(il.get("serie_anterior_id") or ""))
        if ant_s:
            msp.add_line((float(ant_s["cx"]), float(ant_s["cy"])), (x, y), dxfattribs=att_cmd)
        else:
            for iid_int in (il.get("interruptores_ids") or []):
                it_obj = ints_map.get(iid_int)
                if it_obj:
                    msp.add_line((it_obj["x"], it_obj["y"]), (x, y), dxfattribs=att_cmd)

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")


# ==============================================================================
# EDIÇÃO INTERATIVA DA TABELA DE COMANDOS (SUPORTE A MÚLTIPLOS INTERRUPTORES)
# ==============================================================================

def listar_circuitos_iluminacao(dados: dict) -> list[dict]:
    """Retorna os circuitos únicos de iluminação ativos (ex.: QDG/IL01, QDS_02/C18) com suas luminárias e interruptores."""
    normalizar_campos_rcp_iluminacao(dados)
    por_circ: dict[str, dict] = {}
    for il in dados.get("iluminacao", []):
        if not il.get("ativo", True):
            continue
        chave = f"{il.get('quadro_id', 'QDG')}/{il.get('circuito', 'IL01')}"
        c = por_circ.setdefault(
            chave,
            {
                "circuito_chave": chave,
                "quadro_id": il.get("quadro_id", "QDG"),
                "circuito": il.get("circuito", "IL01"),
                "luminarias": [],
                "interruptores": [],
                "teclas": [],
                "pot_w": 0.0,
            },
        )
        c["luminarias"].append(il["id"])
        for xi in (il.get("interruptores_ids") or []):
            if xi not in c["interruptores"]:
                c["interruptores"].append(xi)
        tc = str(il.get("tecla_comando") or "").strip()
        if tc and tc not in c["teclas"]:
            c["teclas"].append(tc)
        p_il = float(il.get("potencia_w", 7.0)) * (float(il.get("comprimento_m", 1.5)) if il.get("linear") else float(il.get("qtd_no_ponto", 1)))
        c["pot_w"] += p_il

    out = []
    for ch, info in sorted(por_circ.items()):
        info["pot_w"] = round(info["pot_w"], 1)
        out.append(info)
    return out


def aplicar_ligacao_grupo_luminarias(
    dados: dict,
    luminarias_ids: list[str],
    interruptores_ids: list[str],
    tipo_ligacao: str,
    tecla_comando: str = "",
    quadro_id: str | None = None,
    circuito: str | None = None,
) -> tuple[bool, str]:
    """Aplica uma ligação (Simples, Série, Three-Way, Four-Way...) a um conjunto ou circuito de luminárias."""
    normalizar_campos_rcp_iluminacao(dados)
    ints_ok = list(dict.fromkeys(str(x).strip() for x in (interruptores_ids or []) if str(x).strip()))
    lums_ok = list(dict.fromkeys(str(x).strip() for x in (luminarias_ids or []) if str(x).strip()))
    if not lums_ok:
        return False, "Nenhuma luminária selecionada."

    tl = str(tipo_ligacao or OPCOES_TIPO_LIGACAO_ILUM[0])
    if tl not in OPCOES_TIPO_LIGACAO_ILUM:
        tl = OPCOES_TIPO_LIGACAO_ILUM[0]
    if tl == OPCOES_TIPO_LIGACAO_ILUM[0]:
        if len(ints_ok) >= 3:
            tl = "Four-Way / Intermediário (3+ Interruptores)"
        elif len(ints_ok) == 2:
            tl = "Three-Way / Paralelo (2 Interruptores)"

    tecla = str(tecla_comando or "").strip()[:8]
    if not tecla or (tecla.startswith("(") and tecla.endswith(")")):
        tecla = _proxima_tecla_comando(dados) if (ints_ok or len(lums_ok) > 1) else ""

    por_id = {x["id"]: x for x in dados.get("iluminacao", [])}
    eh_serie = ("Série" in tl) or len(lums_ok) > 1
    ant_id = ""
    alterados = 0
    for idx_l, lid in enumerate(lums_ok):
        il = por_id.get(lid)
        if not il:
            continue
        il["tecla_comando"] = tecla
        il["tipo_ligacao"] = tl
        il["interruptores_ids"] = list(ints_ok)
        il["serie_anterior_id"] = ant_id if (eh_serie and idx_l > 0) else ""
        if quadro_id is not None and str(quadro_id).strip():
            il["quadro_id"] = str(quadro_id).strip()
        if circuito is not None and str(circuito).strip():
            il["circuito"] = str(circuito).strip().upper()
        ant_id = lid
        alterados += 1

    sincronizar_comandos_nos_interruptores(dados)
    return alterados > 0, f"Ligação atualizada: {', '.join(ints_ok) or 'Sem interruptor'} ➔ {', '.join(lums_ok)} ({tl})."


# ==============================================================================
# CORREÇÃO DE ASPECT RATIO / DISTORÇÃO EM CANVAS 2D DENTRO DE ABAS OCULTAS (st.tabs)
# ==============================================================================

_JS_FIX_CANVAS_DISTORCAO = r"""
;(function __gvFixCanvasAspectGuard(){
  if (window.__gvCanvasGuardInstalled) return;
  window.__gvCanvasGuardInstalled = true;

  function _ehDistorcido(cv) {
    var r = cv.getBoundingClientRect();
    var w = Math.round(r.width || cv.clientWidth || 0);
    var h = Math.round(r.height || cv.clientHeight || 0);
    if (w < 120 || h < 120) return { ok: true, w: w, h: h, ry: 1 };
    var rx = cv.width / w;
    var ry = cv.height / h;
    var ruim = (Math.abs(rx - ry) > 0.035) || (Math.abs(cv.width - w) > 8 && Math.abs(rx - (window.devicePixelRatio || 1)) > 0.08);
    return { ok: !ruim, w: w, h: h, rx: rx, ry: (ry > 0.5 && ry < 4.0) ? ry : 1 };
  }

  function _clicarEnquadrar() {
    var btns = document.querySelectorAll('button');
    for (var i = 0; i < btns.length; i++) {
      var txt = (btns[i].textContent || '').trim();
      if (txt.indexOf('Enquadrar') >= 0 || txt.indexOf('Reset') >= 0) {
        try { btns[i].click(); } catch(_) {}
        break;
      }
    }
  }

  function corrigirTodosCanvas() {
    var cvs = document.querySelectorAll('canvas');
    var algumRuim = false;
    cvs.forEach(function(cv){
      if (!_ehDistorcido(cv).ok) algumRuim = true;
    });
    if (!algumRuim) return;

    // 1) Tenta primeiro o resize nativo do script
    try { window.dispatchEvent(new Event('resize')); } catch(_) {}

    // 2) Se ainda continuar distorcido (canvas 300px esticado em CSS), corrige o buffer preservando DPR!
    setTimeout(function(){
      var corrigiu = false;
      document.querySelectorAll('canvas').forEach(function(cv){
        var st = _ehDistorcido(cv);
        if (!st.ok && st.w >= 120 && st.h >= 120) {
          var mult = (st.ry && Math.abs(st.ry - (window.devicePixelRatio || 1)) < 0.2) ? st.ry : 1;
          cv.width = Math.round(st.w * mult);
          cv.height = Math.round(st.h * mult);
          corrigiu = true;
        }
      });
      if (corrigiu) {
        try { window.dispatchEvent(new Event('resize')); } catch(_) {}
        setTimeout(_clicarEnquadrar, 30);
      } else {
        setTimeout(_clicarEnquadrar, 20);
      }
    }, 35);
  }

  if (typeof ResizeObserver !== 'undefined') {
    var ro = new ResizeObserver(function(){ setTimeout(corrigirTodosCanvas, 20); });
    ro.observe(document.documentElement);
    document.querySelectorAll('canvas').forEach(function(cv){
      ro.observe(cv);
      if (cv.parentElement) ro.observe(cv.parentElement);
    });
  }
  if (typeof IntersectionObserver !== 'undefined') {
    var io = new IntersectionObserver(function(entries){
      if (entries.some(function(e){ return e.isIntersecting; })) {
        setTimeout(corrigirTodosCanvas, 30);
        setTimeout(corrigirTodosCanvas, 220);
      }
    });
    io.observe(document.documentElement);
  }
  window.addEventListener('resize', function(){ setTimeout(corrigirTodosCanvas, 40); });
  setTimeout(corrigirTodosCanvas, 60);
  setTimeout(corrigirTodosCanvas, 280);
  setTimeout(corrigirTodosCanvas, 800);
})();
"""


def _injetar_fix_canvas_em_html(html_str: str) -> str:
    if not isinstance(html_str, str) or "<canvas" not in html_str or "__gvCanvasGuardInstalled" in html_str:
        return html_str
    idx = html_str.rfind("</script>")
    if idx != -1:
        return html_str[:idx] + "\n" + _JS_FIX_CANVAS_DISTORCAO + "\n" + html_str[idx:]
    return html_str + "\n<script>" + _JS_FIX_CANVAS_DISTORCAO + "</script>"


def corrigir_canvas_distorcido_infra_2d(*modulos) -> None:
    """
    Aplica correção de aspect-ratio (ResizeObserver + IntersectionObserver + auto-Enquadrar)
    nos templates HTML `<canvas>` de módulos 2D (como `motor_planta_infra_2d` e `motor_planta_moveis_2d`)
    para impedir distorção horizontal quando renderizados dentro de abas `st.tabs` inicialmente ocultas.
    """
    for mod in modulos:
        if mod is None or getattr(mod, "_gv_canvas_aspect_patched", False):
            continue
        try:
            # 1) Patcheia qualquer template HTML global no módulo que contenha <canvas
            for attr_name in list(vars(mod).keys()):
                val = getattr(mod, attr_name, None)
                if isinstance(val, str) and "<canvas" in val and "</script>" in val:
                    setattr(mod, attr_name, _injetar_fix_canvas_em_html(val))

            # 2) Garante também via wrapper no `components.html` caso o HTML seja montado dinamicamente
            comp_ref = getattr(mod, "components", None)
            if comp_ref is not None and hasattr(comp_ref, "html") and not getattr(comp_ref, "_gv_html_wrapped", False):
                orig_html_fn = comp_ref.html

                def _html_wrapper(html, *args, _orig=orig_html_fn, **kwargs):
                    return _orig(_injetar_fix_canvas_em_html(html), *args, **kwargs)

                comp_ref.html = _html_wrapper
                comp_ref._gv_html_wrapped = True

            setattr(mod, "_gv_canvas_aspect_patched", True)
        except Exception:
            pass
