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
    "Exaustor de Banheiro 100mm (Forro / Parede) 15W": {
        "potencia_w": 15.0,
        "fluxo_lm": 0.0,
        "temp_cor": "N/A (Exaustor)",
        "tensao": "Bivolt",
        "linear": False,
        "categoria": "Exaustor de Banheiro",
        "subtipo": "exaustor_banheiro",
    },
    "Exaustor de Banheiro 150mm (Alta Vazão) 25W": {
        "potencia_w": 25.0,
        "fluxo_lm": 0.0,
        "temp_cor": "N/A (Exaustor)",
        "tensao": "Bivolt",
        "linear": False,
        "categoria": "Exaustor de Banheiro",
        "subtipo": "exaustor_banheiro",
    },
    "Exaustor de Banheiro Silencioso c/ Timer 18W": {
        "potencia_w": 18.0,
        "fluxo_lm": 0.0,
        "temp_cor": "N/A (Exaustor)",
        "tensao": "Bivolt",
        "linear": False,
        "categoria": "Exaustor de Banheiro",
        "subtipo": "exaustor_banheiro",
    },
    "Exaustor de Banheiro c/ Luminária LED 12W (Total 30W)": {
        "potencia_w": 30.0,
        "fluxo_lm": 1000.0,
        "temp_cor": "4000K (Branco Neutro)",
        "tensao": "Bivolt",
        "linear": False,
        "categoria": "Exaustor de Banheiro",
        "subtipo": "exaustor_banheiro",
    },
    "Exaustor de Banheiro em Linha (Duto 125mm) 35W": {
        "potencia_w": 35.0,
        "fluxo_lm": 0.0,
        "temp_cor": "N/A (Exaustor)",
        "tensao": "Bivolt",
        "linear": False,
        "categoria": "Exaustor de Banheiro",
        "subtipo": "exaustor_banheiro",
    },
    "Trilho Magnético Eletrificado 48V (Embutir — Sem Emissão)": {
        "potencia_w": 0.0,
        "fluxo_lm": 0.0,
        "temp_cor": "N/A (Trilho Eletrificado)",
        "tensao": "48V",
        "linear": True,
        "emite_luz": False,
        "montagem_trilho": "Embutir",
        "categoria": "Trilho Magnético",
        "subtipo": "trilho_magnetico",
    },
    "Trilho Magnético Eletrificado 48V (Sobrepor — Sem Emissão)": {
        "potencia_w": 0.0,
        "fluxo_lm": 0.0,
        "temp_cor": "N/A (Trilho Eletrificado)",
        "tensao": "48V",
        "linear": True,
        "emite_luz": False,
        "montagem_trilho": "Sobrepor",
        "categoria": "Trilho Magnético",
        "subtipo": "trilho_magnetico",
    },
    "Spot Magnético p/ Trilho 48V 7W": {
        "potencia_w": 7.0,
        "fluxo_lm": 560.0,
        "temp_cor": "3000K (Branco Quente)",
        "tensao": "48V",
        "linear": False,
        "categoria": "Módulo Trilho Magnético",
        "subtipo": "spot",
    },
    "Spot Magnético Duplo p/ Trilho 48V 12W": {
        "potencia_w": 12.0,
        "fluxo_lm": 960.0,
        "temp_cor": "3000K (Branco Quente)",
        "tensao": "48V",
        "linear": False,
        "categoria": "Módulo Trilho Magnético",
        "subtipo": "spot",
    },
    "Módulo Linear Difuso p/ Trilho Magnético 48V 12W": {
        "potencia_w": 12.0,
        "fluxo_lm": 960.0,
        "temp_cor": "3000K (Branco Quente)",
        "tensao": "48V",
        "linear": False,
        "categoria": "Módulo Trilho Magnético",
        "subtipo": "plafon",
    },
    "Pendente Magnético p/ Trilho 48V 8W": {
        "potencia_w": 8.0,
        "fluxo_lm": 640.0,
        "temp_cor": "3000K (Branco Quente)",
        "tensao": "48V",
        "linear": False,
        "categoria": "Módulo Trilho Magnético",
        "subtipo": "pendente",
    },
}

OPCOES_TIPO_LIGACAO_ILUM = [
    "Simples (1 Interruptor)",
    "Simples em Série / Grupo (Múltiplas Luminárias)",
    "Three-Way Simples (2 Interruptores)",
    "Three-Way em Série / Grupo (2 Interruptores • Múltiplas Luminárias)",
    "Four-Way Simples (3+ Interruptores)",
    "Four-Way em Série / Grupo (3+ Interruptores • Múltiplas Luminárias)",
    "Sensor de Presença / Fotocélula",
    "Direto no Quadro (Sem Interruptor)",
]

_ALIASES_TIPO_LIGACAO = {
    "Simples em Série / Grupo (Múltiplas Luminárias)": "Simples em Série / Grupo (Múltiplas Luminárias)",
    "Three-Way em Série / Grupo (2 Interruptores • Múltiplas Luminárias)": "Three-Way Simples (2 Interruptores)",
    "Four-Way em Série / Grupo (3+ Interruptores • Múltiplas Luminárias)": "Four-Way Simples (3+ Interruptores)",
}


def normalizar_tipo_ligacao_rcp(tipo_raw: str, n_lums: int = 1, n_ints: int = 1) -> str:
    """Normaliza tipos legados e atuais preservando a distinção Simples vs Em Série para 1-Way, 3-Way e 4-Way."""
    tl = str(tipo_raw or "").strip()
    if tl in OPCOES_TIPO_LIGACAO_ILUM:
        return tl
    if tl in _ALIASES_TIPO_LIGACAO:
        base = _ALIASES_TIPO_LIGACAO[tl]
        if n_lums > 1:
            if "Three-Way" in base:
                return "Three-Way em Série / Grupo (2 Interruptores • Múltiplas Luminárias)"
            if "Four-Way" in base:
                return "Four-Way em Série / Grupo (3+ Interruptores • Múltiplas Luminárias)"
        return base
    tu = _norm(tl)
    eh_ser = ("SERIE" in tu) or ("GRUPO" in tu) or (n_lums > 1 and "SIMPLES" not in tu)
    if "FOUR" in tu or "4W" in tu or "INTERMED" in tu:
        return OPCOES_TIPO_LIGACAO_ILUM[5] if eh_ser else OPCOES_TIPO_LIGACAO_ILUM[4]
    if "THREE" in tu or "3W" in tu or "PARALEL" in tu:
        return OPCOES_TIPO_LIGACAO_ILUM[3] if eh_ser else OPCOES_TIPO_LIGACAO_ILUM[2]
    if "SERIE" in tu or "GRUPO" in tu:
        return OPCOES_TIPO_LIGACAO_ILUM[1]
    if "SENSOR" in tu or "FOTOCEL" in tu:
        return OPCOES_TIPO_LIGACAO_ILUM[6]
    if "DIRETO" in tu:
        return OPCOES_TIPO_LIGACAO_ILUM[7]
    if n_ints >= 3:
        return OPCOES_TIPO_LIGACAO_ILUM[5] if n_lums > 1 else OPCOES_TIPO_LIGACAO_ILUM[4]
    if n_ints == 2:
        return OPCOES_TIPO_LIGACAO_ILUM[3] if n_lums > 1 else OPCOES_TIPO_LIGACAO_ILUM[2]
    return OPCOES_TIPO_LIGACAO_ILUM[0]

OPCOES_TEMP_COR_RCP = [
    "2700K (Extra Quente)",
    "3000K (Branco Quente)",
    "4000K (Branco Neutro)",
    "5000K (Branco Neutro)",
    "6000K (Branco Frio)",
    "N/A (Exaustor)",
    "N/A (Trilho Eletrificado)",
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


def eh_modelo_trilho_magnetico(modelo: str) -> bool:
    """Retorna True se o modelo representa o trilho magnético eletrificado (sem emissão própria de luz)."""
    mu = _norm(modelo)
    if "TRILHO" not in mu:
        return False
    if any(k in mu for k in ("P/ TRILHO", "PARA TRILHO", "SPOT", "PENDENT", "MODULO")):
        return False
    return any(k in mu for k in ("MAGN", "ELETR", "SEM EMISS", "48V", "EMBUTIR", "SOBREPOR"))


def eh_trilho_magnetico(il: dict) -> bool:
    if not isinstance(il, dict):
        return False
    if str(il.get("subtipo") or "") == "trilho_magnetico":
        return True
    return eh_modelo_trilho_magnetico(str(il.get("modelo") or ""))


def eh_modelo_luminaria_para_trilho(modelo: str) -> bool:
    """Retorna True para módulos/spots/pendentes específicos de trilho magnético eletrificado."""
    mu = _norm(modelo)
    if eh_modelo_trilho_magnetico(modelo):
        return False
    return ("TRILHO" in mu) or ("MAGNET" in mu and "48V" in mu)


def classificar_subtipo_luminaria(modelo: str, linear: bool = False) -> str:
    mu = _norm(modelo)
    if eh_modelo_trilho_magnetico(modelo):
        return "trilho_magnetico"
    if "EXAUST" in mu:
        return "exaustor_banheiro"
    if "VENTIL" in mu:
        return "ventilador_teto"
    if "REFLET" in mu or "HOLOF" in mu or "QUINTAL" in mu:
        return "refletor_quintal"
    if "PENDENT" in mu or "LUSTRE" in mu:
        return "pendente"
    if "MODULO" in mu and "TRILHO" in mu:
        return "plafon"
    if "SPOT" in mu and "TRILHO" in mu:
        return "spot"
    if linear or "PERFIL" in mu or "FITA" in mu or ("TRILHO" in mu and "P/ TRILHO" not in mu):
        return "linear"
    if "ARAND" in mu or "BALIZ" in mu:
        return "arandela"
    if "PLAFON" in mu or "PAINEL" in mu or "TARTARUG" in mu:
        return "plafon"
    return "spot"


OPCOES_FORMATO_PERFIL_LED = [
    "Reto",
    "Em L",
    "Em U",
    "Retangular",
    "Traçado DXF / Livre",
]


def _limpar_pontos_path(pts_raw: list, fechar_tol: float = 0.025) -> tuple[list[list[float]], bool]:
    """Remove vértices duplicados consecutivos e detecta se o traçado fecha sobre o ponto inicial."""
    pts: list[list[float]] = []
    for p in (pts_raw or []):
        if isinstance(p, (list, tuple)) and len(p) >= 2:
            x, y = float(p[0]), float(p[1])
            if not (math.isfinite(x) and math.isfinite(y)):
                continue
            if not pts or math.hypot(x - pts[-1][0], y - pts[-1][1]) > 1e-4:
                pts.append([round(x, 4), round(y, 4)])
    fechado = False
    if len(pts) >= 3 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) <= fechar_tol:
        pts.pop()
        fechado = True
    if len(pts) >= 3:
        simp = [pts[0]]
        for k in range(1, len(pts) - 1):
            a, b, c = simp[-1], pts[k], pts[k + 1]
            v1x, v1y = b[0] - a[0], b[1] - a[1]
            v2x, v2y = c[0] - b[0], c[1] - b[1]
            l1, l2 = math.hypot(v1x, v1y), math.hypot(v2x, v2y)
            if l1 < 1e-4 or l2 < 1e-4:
                continue
            cross = abs(v1x * v2y - v1y * v2x) / (l1 * l2)
            dot = (v1x * v2x + v1y * v2y) / (l1 * l2)
            if cross < 0.012 and dot > 0.99:
                continue
            simp.append(b)
        simp.append(pts[-1])
        pts = simp
    return pts, fechado


def _comprimento_e_ponto_medio_path(pts: list[list[float]], fechado: bool = False) -> tuple[float, float, float, float]:
    """Retorna (comprimento_total_m, mid_x, mid_y, ang_dominante_deg) ao longo do traçado real."""
    if not pts or len(pts) < 2:
        if pts:
            return 0.0, pts[0][0], pts[0][1], 0.0
        return 0.0, 0.0, 0.0, 0.0
    segs = []
    tot = 0.0
    n = len(pts)
    n_seg = n if (fechado and n >= 3) else (n - 1)
    for k in range(n_seg):
        p1, p2 = pts[k], pts[(k + 1) % n]
        L = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        if L > 1e-4:
            segs.append((p1, p2, L))
            tot += L
    if not segs or tot <= 1e-4:
        return 0.0, pts[0][0], pts[0][1], 0.0

    if fechado:
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        mx, my = 0.5 * (min(xs) + max(xs)), 0.5 * (min(ys) + max(ys))
    else:
        alvo = tot * 0.5
        acum = 0.0
        mx, my = segs[0][0][0], segs[0][0][1]
        for p1, p2, L in segs:
            if acum + L >= alvo:
                t = (alvo - acum) / max(1e-6, L)
                mx = p1[0] + (p2[0] - p1[0]) * t
                my = p1[1] + (p2[1] - p1[1]) * t
                break
            acum += L

    seg_max = max(segs, key=lambda s: s[2])
    ang = math.degrees(math.atan2(seg_max[1][1] - seg_max[0][1], seg_max[1][0] - seg_max[0][0])) % 360.0
    return round(tot, 3), round(mx, 4), round(my, 4), round(ang, 1)


def _classificar_formato_path(pts: list[list[float]], fechado: bool) -> str:
    n = len(pts)
    if fechado:
        return "Retangular" if n == 4 else "Traçado DXF / Livre"
    if n <= 2:
        return "Reto"
    if n == 3:
        return "Em L"
    if n == 4:
        return "Em U"
    return "Traçado DXF / Livre"


def gerar_pontos_path_por_formato(
    cx: float,
    cy: float,
    formato: str,
    lado_a: float = 1.5,
    lado_b: float = 1.0,
    rot_deg: float = 0.0,
    espelhar: bool = False,
) -> tuple[list[list[float]], bool, float]:
    """Gera vértices 2D exatos para perfis LED nos formatos Reto, Em L, Em U ou Retangular com qualquer inclinação."""
    la = max(0.20, float(lado_a or 1.5))
    lb = max(0.20, float(lado_b or 1.0))
    sy = -1.0 if espelhar else 1.0

    if formato == "Em L":
        loc = [(-la * 0.5, -lb * 0.5 * sy), (la * 0.5, -lb * 0.5 * sy), (la * 0.5, lb * 0.5 * sy)]
        fechado = False
    elif formato == "Em U":
        loc = [(-la * 0.5, lb * 0.5 * sy), (-la * 0.5, -lb * 0.5 * sy), (la * 0.5, -lb * 0.5 * sy), (la * 0.5, lb * 0.5 * sy)]
        fechado = False
    elif formato == "Retangular":
        loc = [(-la * 0.5, -lb * 0.5), (la * 0.5, -lb * 0.5), (la * 0.5, lb * 0.5), (-la * 0.5, lb * 0.5)]
        fechado = True
    else:
        loc = [(-la * 0.5, 0.0), (la * 0.5, 0.0)]
        fechado = False

    rad = math.radians(float(rot_deg or 0.0))
    c_r, s_r = math.cos(rad), math.sin(rad)
    pts = [[round(cx + ux * c_r - uy * s_r, 4), round(cy + ux * s_r + uy * c_r, 4)] for ux, uy in loc]
    comp, _, _, _ = _comprimento_e_ponto_medio_path(pts, fechado=fechado)
    return pts, fechado, round(comp, 2)


def obter_segmentos_perfil_led(il: dict) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """
    Retorna a lista de segmentos `((x1, y1), (x2, y2))` de um perfil/fita LED.
    Respeita integralmente formatos em L, em U, retangulares, inclinados ou poligonais (`pontos_path`).
    """
    pts = il.get("pontos_path") or []
    if isinstance(pts, list) and len(pts) >= 2:
        fechado = bool(il.get("fechado", False))
        n = len(pts)
        n_seg = n if (fechado and n >= 3) else (n - 1)
        segs = []
        for k in range(n_seg):
            p1, p2 = pts[k], pts[(k + 1) % n]
            if len(p1) >= 2 and len(p2) >= 2:
                x1, y1, x2, y2 = float(p1[0]), float(p1[1]), float(p2[0]), float(p2[1])
                if math.hypot(x2 - x1, y2 - y1) > 1e-3:
                    segs.append(((x1, y1), (x2, y2)))
        if segs:
            return segs

    cx, cy = float(il.get("cx", 0.0)), float(il.get("cy", 0.0))
    hl = max(0.15, float(il.get("comprimento_m", 1.5)) * 0.5)
    rad = math.radians(float(il.get("rotacao_graus", 0.0)))
    dx, dy = hl * math.cos(rad), hl * math.sin(rad)
    return [((cx - dx, cy - dy), (cx + dx, cy + dy))]


def obter_vertices_perfil_led(il: dict) -> list[list[float]]:
    """
    Retorna os vértices exatos `[[x0, y0], [x1, y1], ...]` de um perfil/fita LED.
    Caso o perfil reto antigo ainda não tenha `pontos_path`, gera automaticamente `[P1_inicial, P2_final]`
    a partir de `(cx, cy, comprimento_m, rotacao_graus)` com 4 casas decimais.
    """
    pts = il.get("pontos_path") or []
    if isinstance(pts, list) and len(pts) >= 2:
        out = []
        for p in pts:
            if isinstance(p, (list, tuple)) and len(p) >= 2:
                out.append([round(float(p[0]), 4), round(float(p[1]), 4)])
        if len(out) >= 2:
            return out

    cx, cy = float(il.get("cx", 0.0)), float(il.get("cy", 0.0))
    hl = max(0.15, float(il.get("comprimento_m", 1.5)) * 0.5)
    rad = math.radians(float(il.get("rotacao_graus", 0.0)))
    dx, dy = hl * math.cos(rad), hl * math.sin(rad)
    return [
        [round(cx - dx, 4), round(cy - dy, 4)],
        [round(cx + dx, 4), round(cy + dy, 4)],
    ]


def _normalizar_vertices_exatos_usuario(pts_raw: list) -> list[list[float]]:
    """Mantém todos os vértices informados pelo usuário com 4 casas decimais, removendo apenas duplicados consecutivos."""
    out: list[list[float]] = []
    for p in (pts_raw or []):
        if isinstance(p, (list, tuple)) and len(p) >= 2:
            try:
                x, y = float(p[0]), float(p[1])
            except Exception:
                continue
            if not (math.isfinite(x) and math.isfinite(y)):
                continue
            if not out or math.hypot(x - out[-1][0], y - out[-1][1]) > 1e-4:
                out.append([round(x, 4), round(y, 4)])
    return out


def atualizar_vertices_perfil_led(
    dados: dict,
    il_id: str,
    pontos_path: list,
    fechado: bool = False,
) -> tuple[bool, str]:
    """Atualiza diretamente os eixos (X, Y) de cada ponta/vértice de um perfil LED preservando ligações e circuito."""
    normalizar_campos_rcp_iluminacao(dados)
    alvo = next((x for x in dados.get("iluminacao", []) if x["id"] == il_id), None)
    if not alvo:
        return False, f"Perfil {il_id} não encontrado."

    pts_ok = _normalizar_vertices_exatos_usuario(pontos_path)
    if len(pts_ok) < 2:
        return False, "Informe pelo menos 2 pontas distintas (Inicial e Final) com coordenadas X e Y."

    fech_ok = bool(fechado) and len(pts_ok) >= 3
    comp_p, mx_p, my_p, ang_p = _comprimento_e_ponto_medio_path(pts_ok, fechado=fech_ok)
    if comp_p < 0.05:
        return False, "O comprimento total entre as pontas deve ser de pelo menos 5 cm."

    alvo["linear"] = True
    alvo["subtipo"] = "trilho_magnetico" if eh_trilho_magnetico(alvo) else "linear"
    alvo["pontos_path"] = pts_ok
    alvo["fechado"] = fech_ok
    alvo["cx"] = mx_p
    alvo["cy"] = my_p
    alvo["rotacao_graus"] = ang_p
    alvo["comprimento_m"] = round(comp_p, 2)
    alvo["formato_perfil"] = _classificar_formato_path(pts_ok, fech_ok)
    l1 = math.hypot(pts_ok[1][0] - pts_ok[0][0], pts_ok[1][1] - pts_ok[0][1])
    alvo["lado_a_m"] = round(l1, 2)
    if len(pts_ok) >= 3:
        l2 = math.hypot(pts_ok[2][0] - pts_ok[1][0], pts_ok[2][1] - pts_ok[1][1])
        alvo["lado_b_m"] = round(l2, 2)
    if eh_trilho_magnetico(alvo):
        for _il_att in dados.get("iluminacao", []):
            if _il_att.get("ativo", True) and not eh_trilho_magnetico(_il_att) and str(_il_att.get("trilho_id") or "") == str(alvo["id"]):
                _s_old = _il_att.get("trilho_dist_m")
                encaixar_luminaria_em_trilho(dados, _il_att["id"], alvo["id"], dist_m=float(_s_old) if _s_old is not None else None)
    return True, f"📐 {il_id} atualizado com {len(pts_ok)} vértices exatos ({alvo['formato_perfil']} • {alvo['comprimento_m']:.2f} m)!"




# ==============================================================================
# MOTOR DE TRILHOS MAGNÉTICOS ELETRIFICADOS (EMBUTIR / SOBREPOR — SEM EMISSÃO)
# ==============================================================================

MODELO_TRILHO_EMBUTIR = "Trilho Magnético Eletrificado 48V (Embutir — Sem Emissão)"
MODELO_TRILHO_SOBREPOR = "Trilho Magnético Eletrificado 48V (Sobrepor — Sem Emissão)"


def listar_trilhos_magneticos(dados: dict) -> list[dict]:
    """Retorna todos os trilhos magnéticos eletrificados ativos com circuito, interruptores, estado ON/OFF e luminárias conectadas."""
    out = []
    ilums = [x for x in (dados.get("iluminacao") or []) if isinstance(x, dict) and x.get("ativo", True)]
    for tr in ilums:
        if not eh_trilho_magnetico(tr):
            continue
        segs = obter_segmentos_perfil_led(tr)
        comp_tot = round(sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in segs), 3)
        lums_objs = [x for x in ilums if not eh_trilho_magnetico(x) and str(x.get("trilho_id") or "") == str(tr["id"])]
        lums_no_trilho = [str(x["id"]) for x in lums_objs]
        pot_tot = round(sum(float(x.get("potencia_w", 0.0)) * max(1, int(x.get("qtd_no_ponto", 1) or 1)) for x in lums_objs), 1)
        out.append({
            "id": str(tr["id"]),
            "modelo": str(tr.get("modelo") or MODELO_TRILHO_EMBUTIR),
            "montagem": "Sobrepor" if "SOBREPOR" in _norm(tr.get("modelo", "")) else "Embutir",
            "ambiente": str(tr.get("ambiente") or ""),
            "comprimento_m": comp_tot if comp_tot > 0.05 else round(float(tr.get("comprimento_m", 1.5)), 2),
            "altura_z": float(tr.get("altura_z", 2.70)),
            "quadro_id": str(tr.get("quadro_id") or "QDG"),
            "circuito": str(tr.get("circuito") or "IL01"),
            "tecla_comando": str(tr.get("tecla_comando") or "").strip(),
            "tipo_ligacao": str(tr.get("tipo_ligacao") or OPCOES_TIPO_LIGACAO_ILUM[0]),
            "interruptores_ids": list(tr.get("interruptores_ids") or []),
            "ligada": bool(tr.get("ligada", True)),
            "potencia_total_w": pot_tot,
            "qtd_luminarias": len(lums_no_trilho),
            "luminarias_ids": lums_no_trilho,
        })
    return out


def obter_mapa_estado_trilhos(dados: dict) -> dict[str, bool]:
    """Retorna `{trilho_id: ligada_bool}` para todos os trilhos magnéticos eletrificados ativos."""
    return {
        str(x.get("id") or ""): bool(x.get("ligada", True))
        for x in (dados.get("iluminacao") or [])
        if isinstance(x, dict) and x.get("ativo", True) and eh_trilho_magnetico(x)
    }


def esta_luminaria_ligada(il: dict, trilhos_estado: dict[str, bool] | None = None) -> bool:
    """
    Retorna True se o ponto de iluminação está aceso (ON) e emite luz:
      - Trilho Magnético Eletrificado nunca emite luz própria (`False`);
      - Se `il['ligada']` for False -> `False`;
      - Se estiver conectada a um Trilho Magnético (`trilho_id`), respeita também o estado ON/OFF do trilho.
    """
    if not isinstance(il, dict) or not il.get("ativo", True):
        return False
    if eh_trilho_magnetico(il) or il.get("emite_luz") is False:
        return False
    if not bool(il.get("ligada", True)):
        return False
    tr_id = str(il.get("trilho_id") or "").strip()
    if tr_id and isinstance(trilhos_estado, dict) and tr_id in trilhos_estado:
        return bool(trilhos_estado[tr_id])
    return True


def sincronizar_luminarias_de_trilhos(dados: dict) -> int:
    """
    Garante que toda luminária conectada a um Trilho Magnético Eletrificado (`il['trilho_id']`)
    fique automaticamente atrelada ao circuito (`quadro_id`, `circuito`), comando (`tecla_comando`,
    `tipo_ligacao`, `interruptores_ids`) e estado ON/OFF (`ligada`) do trilho em que está encaixada.
    """
    ilums = [x for x in (dados.get("iluminacao") or []) if isinstance(x, dict)]
    trilhos_map = {
        str(x.get("id") or ""): x
        for x in ilums
        if x.get("ativo", True) and eh_trilho_magnetico(x)
    }

    for x in ilums:
        x.setdefault("ligada", True)

    sincronizadas = 0
    for il in ilums:
        if eh_trilho_magnetico(il):
            il["trilho_id"] = ""
            il["trilho_dist_m"] = None
            continue
        tr_id = str(il.get("trilho_id") or "").strip()
        if not tr_id:
            continue
        tr = trilhos_map.get(tr_id)
        if tr is None:
            il["trilho_id"] = ""
            il["trilho_dist_m"] = None
            continue

        il["quadro_id"] = str(tr.get("quadro_id") or "QDG").strip() or "QDG"
        il["circuito"] = str(tr.get("circuito") or "IL01").strip().upper() or "IL01"
        il["tecla_comando"] = str(tr.get("tecla_comando") or "").strip()
        il["tipo_ligacao"] = str(tr.get("tipo_ligacao") or OPCOES_TIPO_LIGACAO_ILUM[0])
        il["interruptores_ids"] = list(tr.get("interruptores_ids") or [])
        il["serie_anterior_id"] = ""
        il["ligada"] = bool(tr.get("ligada", True))
        if tr.get("ambiente") and not str(il.get("ambiente") or "").strip():
            il["ambiente"] = str(tr.get("ambiente"))
        sincronizadas += 1
    return sincronizadas


def acionar_interruptor_rcp(
    dados: dict,
    interruptor_id: str = "",
    tecla: str = "",
    trilho_id: str = "",
    estado: bool | None = None,
) -> tuple[bool, str, bool]:
    """
    Liga ou desliga as luminárias e trilhos magnéticos comandados por um interruptor (ou tecla / trilho).
    Ao acionar um interruptor ligado a um Trilho Magnético Eletrificado, o trilho e TODAS as luminárias
    conectadas a ele ligam ou desligam juntas!
    Retorna `(alterou, mensagem, novo_estado_ligada)`.
    """
    normalizar_campos_rcp_iluminacao(dados)
    ilums_at = [x for x in (dados.get("iluminacao") or []) if isinstance(x, dict) and x.get("ativo", True)]
    iid = str(interruptor_id or "").strip()
    tk = str(tecla or "").strip().lower()
    tid = str(trilho_id or "").strip()

    alvos = []
    if tid:
        for il in ilums_at:
            if str(il.get("id") or "") == tid or str(il.get("trilho_id") or "") == tid:
                alvos.append(il)
    elif iid:
        trilhos_acionados = set()
        for il in ilums_at:
            ints_il = [str(z) for z in (il.get("interruptores_ids") or [])]
            if iid not in ints_il:
                continue
            if tk and str(il.get("tecla_comando") or "").strip().lower() != tk:
                continue
            alvos.append(il)
            if eh_trilho_magnetico(il):
                trilhos_acionados.add(str(il.get("id") or ""))
        if trilhos_acionados:
            ids_ja = {str(x.get("id")) for x in alvos}
            for il in ilums_at:
                if str(il.get("trilho_id") or "") in trilhos_acionados and str(il.get("id")) not in ids_ja:
                    alvos.append(il)
                    ids_ja.add(str(il.get("id")))
    elif tk:
        for il in ilums_at:
            if str(il.get("tecla_comando") or "").strip().lower() == tk:
                alvos.append(il)

    if not alvos:
        alvo_desc = tid or iid or tk or "seleção"
        return False, f"Nenhuma luminária ou trilho magnético vinculado a {alvo_desc}.", True

    if estado is None:
        alguma_ligada = any(bool(x.get("ligada", True)) for x in alvos)
        novo_st = not alguma_ligada
    else:
        novo_st = bool(estado)

    for il in alvos:
        il["ligada"] = novo_st

    sincronizar_luminarias_de_trilhos(dados)

    n_trilhos = sum(1 for x in alvos if eh_trilho_magnetico(x))
    n_lums = sum(1 for x in alvos if not eh_trilho_magnetico(x))
    acao_txt = "LIGADAS" if novo_st else "DESLIGADAS"
    icone = "💡" if novo_st else "🌑"
    orig_txt = f"Trilho {tid}" if tid else (f"Interruptor {iid}" + (f" [{tecla}]" if tecla else ""))
    det_tr = f" ({n_trilhos} trilho(s) + {n_lums} luminária(s))" if n_trilhos else f" ({n_lums} luminária(s))"
    return True, f"{icone} {orig_txt}: {acao_txt}{det_tr}!", novo_st


def definir_estado_todos_interruptores(dados: dict, ligada: bool) -> tuple[bool, str]:
    """Liga ou desliga todas as luminárias e trilhos magnéticos ativos do projeto."""
    normalizar_campos_rcp_iluminacao(dados)
    st_b = bool(ligada)
    qtd = 0
    for il in dados.get("iluminacao") or []:
        if isinstance(il, dict) and il.get("ativo", True):
            il["ligada"] = st_b
            qtd += 1
    sincronizar_luminarias_de_trilhos(dados)
    return qtd > 0, (f"☀️ Todas as {qtd} luminárias/trilhos foram LIGADAS!" if st_b else f"🌑 Todas as {qtd} luminárias/trilhos foram DESLIGADAS!")


def obter_ponto_e_angulo_no_trilho(trilho: dict, dist_m: float) -> tuple[float, float, float, float]:
    """
    Caminha exatamente `dist_m` metros ao longo da polilinha do trilho magnético (`pontos_path`).
    Retorna `(x, y, rotacao_graus, comprimento_total_m)`.
    """
    segs = obter_segmentos_perfil_led(trilho)
    if not segs:
        return round(float(trilho.get("cx", 0.0)), 4), round(float(trilho.get("cy", 0.0)), 4), round(float(trilho.get("rotacao_graus", 0.0)), 1), 0.0

    lens = [math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in segs]
    tot = sum(lens)
    if tot <= 1e-5:
        a = segs[0][0]
        return round(a[0], 4), round(a[1], 4), 0.0, 0.0

    alvo = max(0.0, min(tot, float(dist_m)))
    acum = 0.0
    for (p1, p2), L in zip(segs, lens):
        if acum + L >= alvo - 1e-6 or L <= 1e-6:
            t = max(0.0, min(1.0, (alvo - acum) / max(1e-6, L)))
            x = p1[0] + (p2[0] - p1[0]) * t
            y = p1[1] + (p2[1] - p1[1]) * t
            ang = math.degrees(math.atan2(p2[1] - p1[1], p2[0] - p1[0])) % 360.0
            return round(x, 4), round(y, 4), round(ang, 1), round(tot, 3)
        acum += L

    p1, p2 = segs[-1]
    ang = math.degrees(math.atan2(p2[1] - p1[1], p2[0] - p1[0])) % 360.0
    return round(p2[0], 4), round(p2[1], 4), round(ang, 1), round(tot, 3)


def projetar_ponto_no_trilho(trilho: dict, x: float, y: float) -> dict:
    """Projeta ortogonalmente `(x, y)` sobre o segmento mais próximo do trilho magnético."""
    segs = obter_segmentos_perfil_led(trilho)
    if not segs:
        return {"x": round(x, 4), "y": round(y, 4), "rot_deg": 0.0, "dist_ao_trilho_m": 999.0, "s_ao_longo_m": 0.0, "comp_total_m": 0.0, "trilho_id": str(trilho.get("id") or "")}

    best = None
    acum = 0.0
    tot = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in segs)
    for p1, p2 in segs:
        dx, dy = p2[0] - p1[0], p2[1] - p1[1]
        L2 = dx * dx + dy * dy
        L = math.sqrt(L2)
        if L < 1e-5:
            continue
        t = max(0.0, min(1.0, ((x - p1[0]) * dx + (y - p1[1]) * dy) / L2))
        px = p1[0] + t * dx
        py = p1[1] + t * dy
        d = math.hypot(x - px, y - py)
        if best is None or d < best["dist_ao_trilho_m"]:
            ang = math.degrees(math.atan2(dy, dx)) % 360.0
            best = {
                "x": round(px, 4),
                "y": round(py, 4),
                "rot_deg": round(ang, 1),
                "dist_ao_trilho_m": round(d, 4),
                "s_ao_longo_m": round(acum + t * L, 3),
                "comp_total_m": round(tot, 3),
                "trilho_id": str(trilho.get("id") or ""),
            }
        acum += L
    return best or {"x": round(x, 4), "y": round(y, 4), "rot_deg": 0.0, "dist_ao_trilho_m": 999.0, "s_ao_longo_m": 0.0, "comp_total_m": round(tot, 3), "trilho_id": str(trilho.get("id") or "")}


def converter_para_trilho_magnetico(dados: dict, il_id: str, montagem: str = "Embutir") -> tuple[bool, str]:
    """Transforma um Perfil/Fita LED linear existente em Trilho Magnético Eletrificado (Embutir ou Sobrepor, 0W, 0lm)."""
    normalizar_campos_rcp_iluminacao(dados)
    alvo = next((x for x in dados.get("iluminacao", []) if x["id"] == il_id), None)
    if not alvo:
        return False, f"Elemento {il_id} não encontrado."

    eh_sobr = "SOBREPOR" in _norm(montagem)
    mod_tr = MODELO_TRILHO_SOBREPOR if eh_sobr else MODELO_TRILHO_EMBUTIR
    if not (isinstance(alvo.get("pontos_path"), list) and len(alvo.get("pontos_path") or []) >= 2):
        alvo["pontos_path"] = obter_vertices_perfil_led(alvo)
    alvo["modelo"] = mod_tr
    alvo["subtipo"] = "trilho_magnetico"
    alvo["linear"] = True
    alvo["emite_luz"] = False
    alvo["montagem_trilho"] = "Sobrepor" if eh_sobr else "Embutir"
    alvo["potencia_w"] = 0.0
    alvo["fluxo_lm"] = 0.0
    alvo["temp_cor"] = "N/A (Trilho Eletrificado)"
    alvo["tensao"] = "48V"
    sincronizar_comandos_nos_interruptores(dados)
    return True, f"🧲 {il_id} transformado em Trilho Magnético Eletrificado ({alvo['montagem_trilho']} • 0W / 0 lm — sem emissão própria)!"


def encaixar_luminaria_em_trilho(
    dados: dict,
    il_id: str,
    trilho_id: str,
    dist_m: float | None = None,
) -> tuple[bool, str]:
    """Posiciona/encaixa uma luminária existente sobre um Trilho Magnético, alinhando posição, altura Z e ângulo."""
    normalizar_campos_rcp_iluminacao(dados)
    il = next((x for x in dados.get("iluminacao", []) if x["id"] == il_id), None)
    tr = next((x for x in dados.get("iluminacao", []) if x["id"] == trilho_id and eh_trilho_magnetico(x)), None)
    if not il or not tr:
        return False, "Luminária ou trilho magnético não encontrado."
    if eh_trilho_magnetico(il):
        return False, "Não é possível encaixar um trilho dentro de outro trilho."

    if dist_m is None:
        proj = projetar_ponto_no_trilho(tr, float(il.get("cx", 0.0)), float(il.get("cy", 0.0)))
        nx, ny, nrot, s_pos = proj["x"], proj["y"], proj["rot_deg"], proj["s_ao_longo_m"]
    else:
        nx, ny, nrot, tot_c = obter_ponto_e_angulo_no_trilho(tr, float(dist_m))
        s_pos = round(max(0.0, min(tot_c, float(dist_m))), 3)

    eh_sobr = "SOBREPOR" in _norm(tr.get("modelo", ""))
    z_tr = float(tr.get("altura_z", 2.70))
    il["cx"] = nx
    il["cy"] = ny
    il["rotacao_graus"] = nrot
    il["altura_z"] = round(z_tr - 0.03, 2) if eh_sobr else round(z_tr, 2)
    il["trilho_id"] = str(tr["id"])
    il["trilho_dist_m"] = s_pos
    il["quadro_id"] = str(tr.get("quadro_id") or "QDG").strip() or "QDG"
    il["circuito"] = str(tr.get("circuito") or "IL01").strip().upper() or "IL01"
    il["tecla_comando"] = str(tr.get("tecla_comando") or "").strip()
    il["tipo_ligacao"] = str(tr.get("tipo_ligacao") or OPCOES_TIPO_LIGACAO_ILUM[0])
    il["interruptores_ids"] = list(tr.get("interruptores_ids") or [])
    il["serie_anterior_id"] = ""
    il["ligada"] = bool(tr.get("ligada", True))
    if tr.get("ambiente") and not il.get("ambiente"):
        il["ambiente"] = tr["ambiente"]
    if not str(il.get("obs") or "").strip():
        il["obs"] = f"No trilho {tr['id']} ({tr.get('montagem_trilho', 'Embutir')})"
    sincronizar_luminarias_de_trilhos(dados)
    sincronizar_comandos_nos_interruptores(dados)
    ints_txt = f" • Int: {','.join(il['interruptores_ids'])}" if il["interruptores_ids"] else ""
    return True, f"🧲 {il_id} ligada ao trilho {trilho_id} em s={s_pos:.2f}m • Circuito {il['quadro_id']}/{il['circuito']}{ints_txt}!"


def inserir_luminarias_no_trilho(
    dados: dict,
    trilho_id: str,
    modelo: str = "Spot Magnético p/ Trilho 48V 7W",
    qtd: int = 3,
    margem_m: float = 0.25,
    dist_unica_m: float | None = None,
    quadro_id: str | None = None,
    circuito: str | None = None,
) -> tuple[bool, str]:
    """Insere 1 ou N luminárias distribuídas exatamente ao longo do caminho de um Trilho Magnético Eletrificado."""
    normalizar_campos_rcp_iluminacao(dados)
    tr = next((x for x in dados.get("iluminacao", []) if x["id"] == trilho_id and eh_trilho_magnetico(x)), None)
    if not tr:
        return False, f"Trilho magnético {trilho_id} não encontrado."

    cat = injetar_modelos_em_catalogo_infra()
    mod_ok = str(modelo or "Spot Magnético p/ Trilho 48V 7W").strip()
    if eh_modelo_trilho_magnetico(mod_ok):
        mod_ok = "Spot Magnético p/ Trilho 48V 7W"
    spec = cat.get(mod_ok, {"potencia_w": 7.0, "fluxo_lm": 560.0, "temp_cor": "3000K (Branco Quente)", "tensao": "48V", "linear": False})
    sub = classificar_subtipo_luminaria(mod_ok, False)

    _, _, _, comp_tot = obter_ponto_e_angulo_no_trilho(tr, 0.0)
    if comp_tot < 0.10:
        return False, f"Trilho {trilho_id} possui comprimento inválido."

    if dist_unica_m is not None:
        dists = [max(0.0, min(comp_tot, float(dist_unica_m)))]
    else:
        n_q = max(1, min(24, int(qtd or 1)))
        marg = max(0.0, min(comp_tot * 0.40, float(margem_m or 0.0)))
        if n_q == 1:
            dists = [comp_tot * 0.5]
        elif bool(tr.get("fechado", False)):
            passo = comp_tot / float(n_q)
            dists = [round((k + 0.5) * passo, 3) for k in range(n_q)]
        else:
            span = max(0.05, comp_tot - 2.0 * marg)
            dists = [round(marg + span * (k / float(n_q - 1)), 3) for k in range(n_q)]

    eh_sobr = "SOBREPOR" in _norm(tr.get("modelo", ""))
    z_tr = float(tr.get("altura_z", 2.70))
    z_lum = round(z_tr - 0.03, 2) if eh_sobr else round(z_tr, 2)
    q_use = str(tr.get("quadro_id") or quadro_id or "QDG").strip() or "QDG"
    c_use = str(tr.get("circuito") or circuito or "IL01").strip().upper() or "IL01"
    amb_use = str(tr.get("ambiente") or "")
    tecla_tr = str(tr.get("tecla_comando") or "").strip()
    ints_tr = list(tr.get("interruptores_ids") or [])
    ligada_tr = bool(tr.get("ligada", True))

    nums = []
    for x in dados.get("iluminacao", []):
        m = re.match(r"^IL(\d+)$", str(x.get("id", "")), flags=re.I)
        if m:
            nums.append(int(m.group(1)))
    next_n = max(nums + [0]) + 1

    criadas = []
    for s_pos in dists:
        lx, ly, rot_d, _ = obter_ponto_e_angulo_no_trilho(tr, s_pos)
        novo_id = f"IL{next_n:02d}"
        next_n += 1
        dados["iluminacao"].append({
            "id": novo_id,
            "ativo": True,
            "modelo": mod_ok,
            "subtipo": sub,
            "emite_luz": True,
            "ambiente": amb_use,
            "quadro_id": q_use,
            "circuito": c_use,
            "cx": lx,
            "cy": ly,
            "altura_z": z_lum,
            "rotacao_graus": rot_d,
            "linear": False,
            "comprimento_m": 0.30,
            "pontos_path": [],
            "fechado": False,
            "formato_perfil": "",
            "qtd_no_ponto": 1,
            "potencia_w": float(spec.get("potencia_w", 7.0)),
            "fluxo_lm": float(spec.get("fluxo_lm", 560.0)),
            "tensao": str(spec.get("tensao", "48V")),
            "temp_cor": str(spec.get("temp_cor", "3000K (Branco Quente)")),
            "tecla_comando": tecla_tr,
            "tipo_ligacao": str(tr.get("tipo_ligacao") or OPCOES_TIPO_LIGACAO_ILUM[0]),
            "interruptores_ids": list(ints_tr),
            "serie_anterior_id": "",
            "ligada": ligada_tr,
            "trilho_id": str(tr["id"]),
            "trilho_dist_m": round(float(s_pos), 3),
            "obs": f"No trilho {tr['id']} ({tr.get('montagem_trilho', 'Embutir')})",
        })
        criadas.append(novo_id)

    sincronizar_luminarias_de_trilhos(dados)
    sincronizar_comandos_nos_interruptores(dados)
    return True, f"🧲 {len(criadas)} luminária(s) ({', '.join(criadas)}) posicionada(s) seguindo o trilho {trilho_id}!"


def _extrair_centerline_fita_fina(pts_ring: list[list[float]]) -> tuple[list[list[float]], bool] | None:
    """
    Dado um polígono fechado fino (ex.: HATCH ou LWPOLYLINE fechada de 1–26 cm de largura representando
    um perfil LED reto inclinado, em L ou em U), extrai a linha de eixo (centerline) sem duplicar o perímetro!
    """
    if len(pts_ring) < 3:
        return None
    try:
        from shapely.geometry import Polygon
        poly = Polygon(pts_ring)
        if not poly.is_valid:
            poly = poly.buffer(0)
            if poly.geom_type == "MultiPolygon":
                poly = max(poly.geoms, key=lambda g: g.area)
        area = float(poly.area)
        perim = float(poly.length)
        if perim < 0.30:
            return None
        esp_eq = (2.0 * area / perim) if perim > 1e-5 else 99.0

        # Caso 1: Retângulo fino (qualquer inclinação!) via Minimum Rotated Rectangle (OBB)
        mrr = poly.minimum_rotated_rectangle
        mrr_coords = list(mrr.exterior.coords)[:4]
        if len(mrr_coords) == 4:
            e01 = math.hypot(mrr_coords[1][0] - mrr_coords[0][0], mrr_coords[1][1] - mrr_coords[0][1])
            e12 = math.hypot(mrr_coords[2][0] - mrr_coords[1][0], mrr_coords[2][1] - mrr_coords[1][1])
            w_min, l_max = min(e01, e12), max(e01, e12)
            if w_min <= 0.26 and l_max >= 0.32 and (l_max / max(1e-4, w_min)) >= 2.4 and (area / max(1e-6, mrr.area)) >= 0.76:
                if e01 >= e12:
                    p_ini = [round(0.5 * (mrr_coords[0][0] + mrr_coords[3][0]), 4), round(0.5 * (mrr_coords[0][1] + mrr_coords[3][1]), 4)]
                    p_fim = [round(0.5 * (mrr_coords[1][0] + mrr_coords[2][0]), 4), round(0.5 * (mrr_coords[1][1] + mrr_coords[2][1]), 4)]
                else:
                    p_ini = [round(0.5 * (mrr_coords[0][0] + mrr_coords[1][0]), 4), round(0.5 * (mrr_coords[0][1] + mrr_coords[1][1]), 4)]
                    p_fim = [round(0.5 * (mrr_coords[2][0] + mrr_coords[3][0]), 4), round(0.5 * (mrr_coords[2][1] + mrr_coords[3][1]), 4)]
                return [p_ini, p_fim], False

        # Caso 2: Fita fina em L / U / Zig-zag (espessura equivalente <= 0.26 m)
        if esp_eq <= 0.26 and perim >= 0.80:
            coords = list(poly.exterior.coords)
            if len(coords) >= 5:
                lim_seg = max(0.16, min(0.32, esp_eq * 1.35))
                segs = []
                for k in range(len(coords) - 1):
                    a, b = coords[k], coords[k + 1]
                    L = math.hypot(b[0] - a[0], b[1] - a[1])
                    if L >= lim_seg:
                        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
                        segs.append({"a": a, "b": b, "L": L, "ux": ux, "uy": uy, "mx": 0.5 * (a[0] + b[0]), "my": 0.5 * (a[1] + b[1]), "used": False})
                eixos = []
                for i_s in range(len(segs)):
                    if segs[i_s]["used"]:
                        continue
                    s1 = segs[i_s]
                    melhor_j = None
                    melhor_d = 0.32
                    for j_s in range(i_s + 1, len(segs)):
                        if segs[j_s]["used"]:
                            continue
                        s2 = segs[j_s]
                        dot = abs(s1["ux"] * s2["ux"] + s1["uy"] * s2["uy"])
                        if dot < 0.96:
                            continue
                        dxm, dym = s2["mx"] - s1["mx"], s2["my"] - s1["my"]
                        d_perp = abs(dxm * (-s1["uy"]) + dym * s1["ux"])
                        proj_a = (s2["a"][0] - s1["a"][0]) * s1["ux"] + (s2["a"][1] - s1["a"][1]) * s1["uy"]
                        proj_b = (s2["b"][0] - s1["a"][0]) * s1["ux"] + (s2["b"][1] - s1["a"][1]) * s1["uy"]
                        lo, hi = min(proj_a, proj_b), max(proj_a, proj_b)
                        ov = min(s1["L"], hi) - max(0.0, lo)
                        if d_perp <= melhor_d and ov >= 0.15:
                            melhor_d = d_perp
                            melhor_j = j_s
                    if melhor_j is not None:
                        s2 = segs[melhor_j]
                        s1["used"] = True
                        s2["used"] = True
                        dxm, dym = s2["mx"] - s1["mx"], s2["my"] - s1["my"]
                        nx, ny = -s1["uy"], s1["ux"]
                        off_n = 0.5 * (dxm * nx + dym * ny)
                        pa2 = (s2["a"][0] - s1["a"][0]) * s1["ux"] + (s2["a"][1] - s1["a"][1]) * s1["uy"]
                        pb2 = (s2["b"][0] - s1["a"][0]) * s1["ux"] + (s2["b"][1] - s1["a"][1]) * s1["uy"]
                        t0 = 0.5 * (0.0 + min(pa2, pb2))
                        t1 = 0.5 * (s1["L"] + max(pa2, pb2))
                        p0 = [round(s1["a"][0] + s1["ux"] * t0 + nx * off_n, 4), round(s1["a"][1] + s1["uy"] * t0 + ny * off_n, 4)]
                        p1 = [round(s1["a"][0] + s1["ux"] * t1 + nx * off_n, 4), round(s1["a"][1] + s1["uy"] * t1 + ny * off_n, 4)]
                        eixos.append([p0, p1])

                if eixos:
                    if len(eixos) == 1:
                        return eixos[0], False
                    cadeia = list(eixos.pop(0))
                    mudou = True
                    while eixos and mudou:
                        mudou = False
                        melhor_idx = None
                        melhor_cfg = None
                        melhor_dist = 0.38
                        for idx_e, eg in enumerate(eixos):
                            for modo_c, dist_c in (
                                ("fim_p0", math.hypot(cadeia[-1][0] - eg[0][0], cadeia[-1][1] - eg[0][1])),
                                ("fim_p1", math.hypot(cadeia[-1][0] - eg[1][0], cadeia[-1][1] - eg[1][1])),
                                ("ini_p0", math.hypot(cadeia[0][0] - eg[0][0], cadeia[0][1] - eg[0][1])),
                                ("ini_p1", math.hypot(cadeia[0][0] - eg[1][0], cadeia[0][1] - eg[1][1])),
                            ):
                                if dist_c < melhor_dist:
                                    melhor_dist = dist_c
                                    melhor_idx = idx_e
                                    melhor_cfg = modo_c
                        if melhor_idx is not None:
                            eg = eixos.pop(melhor_idx)
                            if melhor_cfg == "fim_p0":
                                canto = [round(0.5 * (cadeia[-1][0] + eg[0][0]), 4), round(0.5 * (cadeia[-1][1] + eg[0][1]), 4)]
                                cadeia[-1] = canto
                                cadeia.append(eg[1])
                            elif melhor_cfg == "fim_p1":
                                canto = [round(0.5 * (cadeia[-1][0] + eg[1][0]), 4), round(0.5 * (cadeia[-1][1] + eg[1][1]), 4)]
                                cadeia[-1] = canto
                                cadeia.append(eg[0])
                            elif melhor_cfg == "ini_p0":
                                canto = [round(0.5 * (cadeia[0][0] + eg[0][0]), 4), round(0.5 * (cadeia[0][1] + eg[0][1]), 4)]
                                cadeia[0] = canto
                                cadeia.insert(0, eg[1])
                            else:
                                canto = [round(0.5 * (cadeia[0][0] + eg[1][0]), 4), round(0.5 * (cadeia[0][1] + eg[1][1]), 4)]
                                cadeia[0] = canto
                                cadeia.insert(0, eg[0])
                            mudou = True
                    pts_c, fech_c = _limpar_pontos_path(cadeia, fechar_tol=0.35)
                    if len(pts_c) >= 2:
                        return pts_c, fech_c
    except Exception:
        pass
    return None


def _extrair_aneis_hatch(ent, escala: float) -> list[list[list[float]]]:
    """Extrai polígonos de contorno (em metros) de uma entidade HATCH do AutoCAD."""
    aneis = []
    try:
        for path in ent.paths:
            pts_p = []
            if hasattr(path, "vertices") and path.vertices:
                for v in path.vertices:
                    pts_p.append([round(float(v[0]) * escala, 4), round(float(v[1]) * escala, 4)])
            elif hasattr(path, "edges") and path.edges:
                for ed in path.edges:
                    t_ed = getattr(ed, "EDGE_TYPE", type(ed).__name__)
                    if "Line" in str(t_ed):
                        s = ed.start
                        e = ed.end
                        pts_p.append([round(float(s[0]) * escala, 4), round(float(s[1]) * escala, 4)])
                        pts_p.append([round(float(e[0]) * escala, 4), round(float(e[1]) * escala, 4)])
                    elif "Arc" in str(t_ed):
                        c = ed.center
                        r = float(ed.radius) * escala
                        a0 = math.radians(float(ed.start_angle))
                        a1 = math.radians(float(ed.end_angle))
                        if a1 < a0:
                            a1 += 2 * math.pi
                        for step in range(9):
                            a = a0 + (a1 - a0) * (step / 8.0)
                            pts_p.append([round(float(c[0]) * escala + r * math.cos(a), 4), round(float(c[1]) * escala + r * math.sin(a), 4)])
            pts_limp, _ = _limpar_pontos_path(pts_p, fechar_tol=0.03)
            if len(pts_limp) >= 3:
                aneis.append(pts_limp)
    except Exception:
        pass
    return aneis


def normalizar_campos_rcp_iluminacao(dados: dict) -> None:
    """Garante campos de comando/ligação RCP em todos os pontos de `dados['iluminacao']` e sincroniza luminárias de gesso."""
    injetar_modelos_em_catalogo_infra()
    try:
        from motores import motor_gesso_iluminacao as _mgl_sync
        if hasattr(_mgl_sync, "sincronizar_luminarias_gesso_no_projeto") and dados.get("gesso_complexo"):
            _mgl_sync.sincronizar_luminarias_gesso_no_projeto(dados)
    except Exception:
        pass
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
        il["tipo_ligacao"] = normalizar_tipo_ligacao_rcp(
            il.get("tipo_ligacao", ""),
            n_lums=2 if str(il.get("serie_anterior_id") or "").strip() else 1,
            n_ints=len(il.get("interruptores_ids") or []),
        )
        ints = il.get("interruptores_ids")
        if not isinstance(ints, list):
            ints = []
        il["interruptores_ids"] = [str(x).strip() for x in ints if str(x).strip()]
        il["serie_anterior_id"] = str(il.get("serie_anterior_id") or "").strip()
        il["subtipo"] = classificar_subtipo_luminaria(il["modelo"], bool(il.get("linear", False)))
        if il["subtipo"] == "trilho_magnetico":
            il["linear"] = True
            il["emite_luz"] = False
            il["potencia_w"] = 0.0
            il["fluxo_lm"] = 0.0
            il["temp_cor"] = "N/A (Trilho Eletrificado)"
            il["montagem_trilho"] = "Sobrepor" if "SOBREPOR" in _norm(il["modelo"]) else "Embutir"
            il["trilho_id"] = ""
            il["trilho_dist_m"] = None
        else:
            il["emite_luz"] = True
            il.setdefault("trilho_id", "")
            il.setdefault("trilho_dist_m", None)
        if il["subtipo"] in ("linear", "trilho_magnetico"):
            pts_ex = il.get("pontos_path")
            if isinstance(pts_ex, list) and len(pts_ex) >= 2:
                pts_ok, fech_auto = _limpar_pontos_path(pts_ex)
                fech_ok = bool(il.get("fechado", fech_auto))
                comp_p, _, _, _ = _comprimento_e_ponto_medio_path(pts_ok, fechado=fech_ok)
                il["pontos_path"] = pts_ok
                il["fechado"] = fech_ok
                if comp_p > 0.05:
                    il["comprimento_m"] = round(comp_p, 2)
                il.setdefault("formato_perfil", _classificar_formato_path(pts_ok, fech_ok))
            else:
                il["pontos_path"] = obter_vertices_perfil_led(il)
                il["fechado"] = False
                il.setdefault("formato_perfil", "Reto")
            il.setdefault("lado_a_m", round(float(il.get("comprimento_m", 1.5)), 2))
            il.setdefault("lado_b_m", 1.0)
            il.setdefault("espelhar_perfil", False)
        else:
            il["pontos_path"] = []
            il["fechado"] = False
            il["formato_perfil"] = ""
        il.setdefault("ligada", True)
    sincronizar_luminarias_de_trilhos(dados)


def _contar_teclas_funcao_el(el: dict) -> int:
    """Estima a quantidade de interruptores (teclas) de uma caixa 4x2 ou 4x4."""
    n_man = int(el.get("n_teclas_manual") or 0)
    if n_man >= 1:
        return max(1, min(12, n_man))
    fu = _norm(el.get("funcao", ""))
    n_t = 1
    m_n = re.search(r"(\d+)\s*(?:INTERR|TECLA)", fu)
    if m_n:
        n_t = int(m_n.group(1))
    elif "SEXTUPL" in fu:
        n_t = 6
    elif "QUINTUPL" in fu:
        n_t = 5
    elif "QUADRUPL" in fu:
        n_t = 4
    elif "TRIPL" in fu:
        n_t = 3
    elif "DUPL" in fu:
        n_t = 2
    tc_salvo = el.get("teclas_config")
    if isinstance(tc_salvo, list) and len(tc_salvo) > n_t:
        n_t = len(tc_salvo)
    return max(1, min(12, n_t))


def obter_teclas_config_caixa(dados: dict, el: dict) -> list[dict]:
    """
    Retorna a configuração individual de cada interruptor (Tecla 1, Tecla 2, ..., Tecla N)
    dentro de uma mesma caixa 4x2 ou 4x4 — cada um com seu próprio Quadro de Luz, Circuito,
    Tecla, Tipo de Ligação (Simples / Série / 3-Way Simples ou Série / 4-Way Simples ou Série),
    Interruptores Parceiros e Luminárias comandadas.
    """
    el_id = str(el.get("id") or "")
    n_teclas = _contar_teclas_funcao_el(el)
    q_default = str(el.get("quadro_id") or "QDG").strip()
    if q_default.upper().startswith("SEM ") or not q_default:
        q_default = "QDG"
    c_default = str(el.get("circuito") or "IL01").strip().upper() or "IL01"

    lums_ativas = [il for il in dados.get("iluminacao", []) if il.get("ativo", True)]
    grupos_por_tecla: dict[str, list[dict]] = {}
    for il in lums_ativas:
        if el_id in (il.get("interruptores_ids") or []):
            tk = str(il.get("tecla_comando") or "").strip() or f"({il['id']})"
            grupos_por_tecla.setdefault(tk, []).append(il)

    slots_out: list[dict] = []
    tc_salvo = el.get("teclas_config")
    usados_teclas = set()

    if isinstance(tc_salvo, list) and tc_salvo:
        for idx_s, s_raw in enumerate(tc_salvo, start=1):
            if not isinstance(s_raw, dict):
                continue
            tecla_s = str(s_raw.get("tecla") or "").strip()[:8]
            lums_s = [str(x).strip() for x in (s_raw.get("luminarias_ids") or []) if str(x).strip()]
            if tecla_s and tecla_s in grupos_por_tecla:
                usados_teclas.add(tecla_s)
                lums_proj = [x["id"] for x in grupos_por_tecla[tecla_s]]
                if lums_proj:
                    lums_s = lums_proj
            parcs_s = [str(x).strip() for x in (s_raw.get("parceiros_ids") or []) if str(x).strip() and str(x).strip() != el_id]
            parcs_s = list(dict.fromkeys(parcs_s))
            q_s = str(s_raw.get("quadro_id") or q_default).strip() or q_default
            c_s = str(s_raw.get("circuito") or c_default).strip().upper() or c_default
            tl_s = normalizar_tipo_ligacao_rcp(
                s_raw.get("tipo_ligacao", OPCOES_TIPO_LIGACAO_ILUM[0]),
                n_lums=len(lums_s),
                n_ints=1 + len(parcs_s),
            )
            slots_out.append({
                "slot": idx_s,
                "quadro_id": q_s,
                "circuito": c_s,
                "tecla": tecla_s,
                "tipo_ligacao": tl_s,
                "parceiros_ids": parcs_s,
                "luminarias_ids": list(dict.fromkeys(lums_s)),
            })

    for tk, lst_il in sorted(grupos_por_tecla.items()):
        if tk in usados_teclas:
            continue
        ref = lst_il[0]
        parcs_g = []
        for x in lst_il:
            for pi in (x.get("interruptores_ids") or []):
                if pi != el_id and pi not in parcs_g:
                    parcs_g.append(pi)
        tecla_clean = "" if (tk.startswith("(") and tk.endswith(")")) else tk
        tl_g = normalizar_tipo_ligacao_rcp(
            ref.get("tipo_ligacao", OPCOES_TIPO_LIGACAO_ILUM[0]),
            n_lums=len(lst_il),
            n_ints=1 + len(parcs_g),
        )
        slot_vazio = next((s for s in slots_out if not s["luminarias_ids"] and not s["tecla"]), None)
        novo_s = {
            "slot": len(slots_out) + 1,
            "quadro_id": str(ref.get("quadro_id") or q_default).strip() or q_default,
            "circuito": str(ref.get("circuito") or c_default).strip().upper() or c_default,
            "tecla": tecla_clean,
            "tipo_ligacao": tl_g,
            "parceiros_ids": parcs_g,
            "luminarias_ids": [x["id"] for x in lst_il],
        }
        if slot_vazio is not None:
            novo_s["slot"] = slot_vazio["slot"]
            slot_vazio.update(novo_s)
        else:
            slots_out.append(novo_s)

    while len(slots_out) < n_teclas:
        slots_out.append({
            "slot": len(slots_out) + 1,
            "quadro_id": q_default,
            "circuito": c_default,
            "tecla": "",
            "tipo_ligacao": OPCOES_TIPO_LIGACAO_ILUM[0],
            "parceiros_ids": [],
            "luminarias_ids": [],
        })

    for i_ren, s_it in enumerate(slots_out, start=1):
        s_it["slot"] = i_ren
    return slots_out


def obter_interruptores_planta(dados: dict) -> list[dict]:
    """Retorna todas as caixas elétricas ativas que contenham pelo menos 1 interruptor, com suas teclas individuais."""
    out = []
    for el in dados.get("eletrica", []):
        if not el.get("ativa", True):
            continue
        fu = _norm(el.get("funcao", ""))
        eq = _norm(el.get("equipamento", ""))
        if any(k in fu for k in ("INTERR", "DIMMER", "PULSAD", "PARALEL", "THREE", "FOUR", "INTERMED", "SENSOR", "TECLA")) or ("INTERR" in eq):
            teclas_cfg = obter_teclas_config_caixa(dados, el)
            n_teclas = max(_contar_teclas_funcao_el(el), len(teclas_cfg))
            out.append({
                "id": el["id"],
                "x": float(el.get("x", 0.0)),
                "y": float(el.get("y", 0.0)),
                "altura_m": float(el.get("altura_m", 1.10)),
                "caixa": str(el.get("caixa", "4x2")),
                "funcao": str(el.get("funcao", "Interruptor Simples")),
                "ambiente": str(el.get("ambiente", "")),
                "quadro_id": str(el.get("quadro_id") or "QDG"),
                "circuito": str(el.get("circuito") or "IL01"),
                "n_teclas": n_teclas,
                "teclas_config": teclas_cfg,
                "comando_iluminacao": str(el.get("comando_iluminacao") or ""),
                "obs": str(el.get("obs") or ""),
            })
    return out


def salvar_teclas_caixa_interruptor(
    dados: dict,
    el_id: str,
    teclas_raw: list[dict],
    n_teclas_manual: int | None = None,
) -> tuple[bool, str]:
    """
    Salva a configuração individual de cada interruptor (Tecla 1, 2, ..., N) de uma caixa 4x2 ou 4x4:
    - Cada interruptor pode vir de um Quadro de Luz e Circuito diferentes;
    - Cada interruptor escolhe individualmente Simples / Simples em Série / Three-Way Simples ou Série / Four-Way Simples ou Série;
    - Atualiza `el["teclas_config"]`, todas as luminárias vinculadas em `dados["iluminacao"]` e sincroniza parceiros.
    """
    normalizar_campos_rcp_iluminacao(dados)
    el_alvo = next((x for x in dados.get("eletrica", []) if x["id"] == el_id), None)
    if not el_alvo:
        return False, f"Caixa elétrica {el_id} não encontrada."

    ilums_por_id = {x["id"]: x for x in dados.get("iluminacao", []) if x.get("ativo", True)}
    lums_por_circ: dict[str, list[str]] = {}
    for il in ilums_por_id.values():
        ch_c = f"{il.get('quadro_id', 'QDG')}/{il.get('circuito', 'IL01')}".upper()
        lums_por_circ.setdefault(ch_c, []).append(il["id"])

    slots_limpos: list[dict] = []
    todos_lums_da_caixa: set[str] = set()

    for idx_s, sr in enumerate(teclas_raw or [], start=1):
        if not isinstance(sr, dict):
            continue
        q_s = str(sr.get("quadro_id") or el_alvo.get("quadro_id") or "QDG").strip() or "QDG"
        c_s = str(sr.get("circuito") or "IL01").strip().upper() or "IL01"
        tecla_s = str(sr.get("tecla") or "").strip()[:8]
        parcs_s = list(dict.fromkeys(
            str(x).strip() for x in (sr.get("parceiros_ids") or [])
            if str(x).strip() and str(x).strip() != el_id
        ))
        lums_s = list(dict.fromkeys(
            str(x).strip() for x in (sr.get("luminarias_ids") or [])
            if str(x).strip() in ilums_por_id
        ))
        for ch_c in (sr.get("circuitos_sel") or []):
            for lid_c in lums_por_circ.get(str(ch_c).strip().upper(), []):
                if lid_c not in lums_s:
                    lums_s.append(lid_c)

        tl_s = normalizar_tipo_ligacao_rcp(
            sr.get("tipo_ligacao", OPCOES_TIPO_LIGACAO_ILUM[0]),
            n_lums=len(lums_s),
            n_ints=1 + len(parcs_s),
        )
        if lums_s and not tecla_s:
            tecla_s = _proxima_tecla_comando(dados)
            usadas_cx = {x["tecla"].lower() for x in slots_limpos if x.get("tecla")}
            while tecla_s.lower() in usadas_cx:
                idx_ch = ord(tecla_s[0].lower()) + 1 if len(tecla_s) == 1 and tecla_s.isalpha() else 123
                tecla_s = chr(idx_ch) if idx_ch <= 122 else f"t{len(slots_limpos) + 1}"

        slots_limpos.append({
            "slot": idx_s,
            "quadro_id": q_s,
            "circuito": c_s,
            "tecla": tecla_s,
            "tipo_ligacao": tl_s,
            "parceiros_ids": parcs_s,
            "luminarias_ids": lums_s,
        })
        todos_lums_da_caixa.update(lums_s)

    if not slots_limpos:
        slots_limpos = [{
            "slot": 1,
            "quadro_id": str(el_alvo.get("quadro_id") or "QDG").strip() or "QDG",
            "circuito": str(el_alvo.get("circuito") or "IL01").strip().upper() or "IL01",
            "tecla": "",
            "tipo_ligacao": OPCOES_TIPO_LIGACAO_ILUM[0],
            "parceiros_ids": [],
            "luminarias_ids": [],
        }]

    trilhos_sel_caixa = {lid for lid in todos_lums_da_caixa if lid in ilums_por_id and eh_trilho_magnetico(ilums_por_id[lid])}
    if trilhos_sel_caixa:
        for il_c in ilums_por_id.values():
            if not eh_trilho_magnetico(il_c) and str(il_c.get("trilho_id") or "") in trilhos_sel_caixa:
                todos_lums_da_caixa.add(il_c["id"])

    # 1. Remove el_id de luminárias/trilhos que anteriormente estavam ligados a esta caixa e foram desmarcados
    for il in ilums_por_id.values():
        if el_id in (il.get("interruptores_ids") or []) and il["id"] not in todos_lums_da_caixa:
            il["interruptores_ids"] = [x for x in il["interruptores_ids"] if x != el_id]

    # 2. Aplica a configuração individual de CADA interruptor (Quadro, Circuito, Tecla, Tipo, Parceiros) nos seus trilhos e luminárias
    qtd_vinculadas = 0
    for sl in slots_limpos:
        if not sl["luminarias_ids"]:
            continue
        ints_grupo = [el_id] + list(sl["parceiros_ids"])
        eh_serie = ("Série" in sl["tipo_ligacao"]) or ("Grupo" in sl["tipo_ligacao"])
        ant_id = ""
        for idx_l, lid in enumerate(sl["luminarias_ids"]):
            il = ilums_por_id.get(lid)
            if not il:
                continue
            il["quadro_id"] = sl["quadro_id"]
            il["circuito"] = sl["circuito"]
            il["tecla_comando"] = sl["tecla"]
            il["tipo_ligacao"] = sl["tipo_ligacao"]
            il["interruptores_ids"] = list(ints_grupo)
            il["serie_anterior_id"] = ant_id if (eh_serie and idx_l > 0) else ""
            ant_id = lid
            qtd_vinculadas += 1

    sincronizar_luminarias_de_trilhos(dados)

    # 3. Grava a configuração completa por interruptor dentro da caixa elétrica (persiste no Neon e .bim.json!)
    el_alvo["teclas_config"] = slots_limpos
    if n_teclas_manual is not None and int(n_teclas_manual) >= 1:
        el_alvo["n_teclas_manual"] = max(len(slots_limpos), int(n_teclas_manual))
    else:
        el_alvo["n_teclas_manual"] = max(int(el_alvo.get("n_teclas_manual") or 0), len(slots_limpos))

    if slots_limpos and (not el_alvo.get("quadro_id") or str(el_alvo.get("quadro_id")).upper().startswith("SEM ")):
        el_alvo["quadro_id"] = slots_limpos[0]["quadro_id"]
        el_alvo["circuito"] = slots_limpos[0]["circuito"]

    sincronizar_comandos_nos_interruptores(dados)
    return True, f"🔴 Caixa {el_id} salva: {len(slots_limpos)} interruptor(es) individuais configurados ({qtd_vinculadas} luminária(s) vinculadas)!"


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
        elif tp in ("LWPOLYLINE", "POLYLINE", "SOLID"):
            if tp == "LWPOLYLINE":
                pts_raw = [[float(p[0]) * escala, float(p[1]) * escala] for p in ent.get_points("xy")]
                eh_fech_ent = bool(ent.closed)
            elif tp == "POLYLINE":
                pts_raw = [[float(v.dxf.location.x) * escala, float(v.dxf.location.y) * escala] for v in ent.vertices]
                eh_fech_ent = bool(ent.is_closed)
            else:
                pts_raw = []
                for attr_v in ("vtx0", "vtx1", "vtx2", "vtx3"):
                    vv = getattr(ent.dxf, attr_v, None)
                    if vv is not None:
                        pts_raw.append([float(vv.x) * escala, float(vv.y) * escala])
                eh_fech_ent = True

            pts_ok, fech_auto = _limpar_pontos_path(pts_raw, fechar_tol=0.03)
            if len(pts_ok) < 2:
                continue
            fechado_real = eh_fech_ent or fech_auto
            xs = [p[0] for p in pts_ok]
            ys = [p[1] for p in pts_ok]
            dx_b, dy_b = max(xs) - min(xs), max(ys) - min(ys)
            ly_n = _norm(ly_raw)
            ly_eh_led = any(k in ly_n for k in ("PERFIL", "FITA", "LED", "SANCA", "RASGO", "LIN", "TRILHO"))

            if fechado_real and len(pts_ok) >= 3:
                cl_fita = _extrair_centerline_fita_fina(pts_ok)
                if cl_fita is not None:
                    c_pts, c_fech = cl_fita
                    comp, mx, my, ang = _comprimento_e_ponto_medio_path(c_pts, fechado=c_fech)
                    if 0.30 <= comp <= 35.0:
                        candidatos.append({
                            "cx": mx, "cy": my, "rot": ang, "nome": "PERFIL_LED", "layer": ly_raw,
                            "linear": True, "comp": round(comp, 2),
                            "pontos_path": c_pts, "fechado": c_fech,
                            "formato_perfil": _classificar_formato_path(c_pts, c_fech),
                        })
                elif max(dx_b, dy_b) <= 1.25 and max(dx_b, dy_b) >= 0.06 and (max(dx_b, dy_b) / max(1e-4, min(dx_b, dy_b))) < 2.5 and not ly_eh_led:
                    candidatos.append({
                        "cx": 0.5 * (min(xs) + max(xs)),
                        "cy": 0.5 * (min(ys) + max(ys)),
                        "rot": 0.0, "nome": "PLAFON_POLY", "layer": ly_raw, "linear": False, "comp": 1.5,
                    })
                else:
                    comp, mx, my, ang = _comprimento_e_ponto_medio_path(pts_ok, fechado=True)
                    if 0.80 <= comp <= 35.0:
                        candidatos.append({
                            "cx": mx, "cy": my, "rot": ang, "nome": "PERFIL_LED_RET", "layer": ly_raw,
                            "linear": True, "comp": round(comp, 2),
                            "pontos_path": pts_ok, "fechado": True,
                            "formato_perfil": _classificar_formato_path(pts_ok, True),
                        })
            else:
                comp, mx, my, ang = _comprimento_e_ponto_medio_path(pts_ok, fechado=False)
                if 0.30 <= comp <= 35.0:
                    candidatos.append({
                        "cx": mx, "cy": my, "rot": ang, "nome": "PERFIL_LED", "layer": ly_raw,
                        "linear": True, "comp": round(comp, 2),
                        "pontos_path": pts_ok, "fechado": False,
                        "formato_perfil": _classificar_formato_path(pts_ok, False),
                    })
        elif tp == "HATCH":
            aneis = _extrair_aneis_hatch(ent, escala)
            if not aneis:
                continue
            if len(aneis) == 2:
                try:
                    from shapely.geometry import Polygon
                    p0, p1 = Polygon(aneis[0]), Polygon(aneis[1])
                    ext_p, int_p = (p0, p1) if p0.area >= p1.area else (p1, p0)
                    if ext_p.contains(int_p.representative_point()):
                        ext_pts = aneis[0] if p0.area >= p1.area else aneis[1]
                        int_pts = aneis[1] if p0.area >= p1.area else aneis[0]
                        if len(ext_pts) == len(int_pts):
                            med_pts = []
                            for ep in ext_pts:
                                best_ip = min(int_pts, key=lambda ip: math.hypot(ep[0] - ip[0], ep[1] - ip[1]))
                                med_pts.append([round(0.5 * (ep[0] + best_ip[0]), 4), round(0.5 * (ep[1] + best_ip[1]), 4)])
                            aneis = [med_pts]
                        else:
                            aneis = [ext_pts]
                except Exception:
                    pass
            for anel in aneis:
                xs = [p[0] for p in anel]
                ys = [p[1] for p in anel]
                dx_b, dy_b = max(xs) - min(xs), max(ys) - min(ys)
                if max(dx_b, dy_b) < 0.06:
                    continue
                cl_h = _extrair_centerline_fita_fina(anel)
                if cl_h is not None:
                    c_pts, c_fech = cl_h
                    comp, mx, my, ang = _comprimento_e_ponto_medio_path(c_pts, fechado=c_fech)
                    if 0.30 <= comp <= 35.0:
                        candidatos.append({
                            "cx": mx, "cy": my, "rot": ang, "nome": "PERFIL_LED_HATCH", "layer": ly_raw,
                            "linear": True, "comp": round(comp, 2),
                            "pontos_path": c_pts, "fechado": c_fech,
                            "formato_perfil": _classificar_formato_path(c_pts, c_fech),
                        })
                elif max(dx_b, dy_b) <= 1.25 and (max(dx_b, dy_b) / max(1e-4, min(dx_b, dy_b))) < 2.5:
                    candidatos.append({
                        "cx": 0.5 * (min(xs) + max(xs)), "cy": 0.5 * (min(ys) + max(ys)),
                        "rot": 0.0, "nome": "PLAFON_HATCH", "layer": ly_raw, "linear": False, "comp": 1.5,
                    })
                else:
                    comp, mx, my, ang = _comprimento_e_ponto_medio_path(anel, fechado=True)
                    if 0.80 <= comp <= 35.0:
                        candidatos.append({
                            "cx": mx, "cy": my, "rot": ang, "nome": "PERFIL_LED_HATCH", "layer": ly_raw,
                            "linear": True, "comp": round(comp, 2),
                            "pontos_path": anel, "fechado": True,
                            "formato_perfil": _classificar_formato_path(anel, True),
                        })
        elif tp == "LINE":
            s, e = ent.dxf.start, ent.dxf.end
            p1 = [round(float(s.x) * escala, 4), round(float(s.y) * escala, 4)]
            p2 = [round(float(e.x) * escala, 4), round(float(e.y) * escala, 4)]
            comp = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
            if 0.35 <= comp <= 15.0 and any(k in _norm(ly_raw) for k in ("PERFIL", "FITA", "LED", "SANCA", "RASGO", "LIN", "TRILHO")):
                ang = math.degrees(math.atan2(p2[1] - p1[1], p2[0] - p1[0])) % 360.0
                candidatos.append({
                    "cx": round(0.5 * (p1[0] + p2[0]), 4),
                    "cy": round(0.5 * (p1[1] + p2[1]), 4),
                    "rot": round(ang, 1), "nome": "PERFIL_LED", "layer": ly_raw, "linear": True, "comp": round(comp, 2),
                    "pontos_path": [p1, p2], "fechado": False, "formato_perfil": "Reto",
                })

    # Encadeia segmentos LINE soltos na mesma layer de perfil LED que se tocam nas pontas (formando L, U ou Retângulo!)
    linhas_soltas = [c for c in candidatos if c.get("linear") and len(c.get("pontos_path") or []) == 2 and not c.get("fechado")]
    outros_cand = [c for c in candidatos if c not in linhas_soltas]
    if len(linhas_soltas) >= 2:
        por_ly: dict[str, list[dict]] = {}
        for lc in linhas_soltas:
            por_ly.setdefault(_norm(lc["layer"]), []).append(lc)
        for ly_k, grupo_l in por_ly.items():
            rest = [list(x["pontos_path"]) for x in grupo_l]
            ly_orig = grupo_l[0]["layer"]
            while rest:
                cad = rest.pop(0)
                mud = True
                while rest and mud:
                    mud = False
                    for idx_r, seg in enumerate(rest):
                        if math.hypot(cad[-1][0] - seg[0][0], cad[-1][1] - seg[0][1]) <= 0.08:
                            cad.append(seg[1]); rest.pop(idx_r); mud = True; break
                        if math.hypot(cad[-1][0] - seg[1][0], cad[-1][1] - seg[1][1]) <= 0.08:
                            cad.append(seg[0]); rest.pop(idx_r); mud = True; break
                        if math.hypot(cad[0][0] - seg[1][0], cad[0][1] - seg[1][1]) <= 0.08:
                            cad.insert(0, seg[0]); rest.pop(idx_r); mud = True; break
                        if math.hypot(cad[0][0] - seg[0][0], cad[0][1] - seg[0][1]) <= 0.08:
                            cad.insert(0, seg[1]); rest.pop(idx_r); mud = True; break
                pts_c, fech_c = _limpar_pontos_path(cad, fechar_tol=0.08)
                comp, mx, my, ang = _comprimento_e_ponto_medio_path(pts_c, fechado=fech_c)
                if 0.30 <= comp <= 35.0:
                    outros_cand.append({
                        "cx": mx, "cy": my, "rot": ang, "nome": "PERFIL_LED", "layer": ly_orig,
                        "linear": True, "comp": round(comp, 2),
                        "pontos_path": pts_c, "fechado": fech_c,
                        "formato_perfil": _classificar_formato_path(pts_c, fech_c),
                    })
        candidatos = outros_cand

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
            "pontos_path": list(c.get("pontos_path") or []),
            "fechado": bool(c.get("fechado", False)),
            "formato_perfil": str(c.get("formato_perfil") or ("Reto" if eh_lin else "")),
            "lado_a_m": round(c["comp"], 2) if eh_lin else 1.5,
            "lado_b_m": 1.0,
            "espelhar_perfil": False,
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
            tol_m = 1.25 if (ext.get("linear") and cur.get("linear")) else 0.35
            if math.hypot(float(ext["cx"]) - float(cur.get("cx", 0)), float(ext["cy"]) - float(cur.get("cy", 0))) <= tol_m:
                achou = j
                break
        if achou is not None:
            usados_idx.add(achou)
            if ext.get("linear") and ext.get("pontos_path"):
                cur_e = existentes[achou]
                cur_e["cx"] = ext["cx"]
                cur_e["cy"] = ext["cy"]
                cur_e["rotacao_graus"] = ext["rotacao_graus"]
                cur_e["comprimento_m"] = ext["comprimento_m"]
                cur_e["pontos_path"] = list(ext["pontos_path"])
                cur_e["fechado"] = bool(ext.get("fechado", False))
                cur_e["formato_perfil"] = str(ext.get("formato_perfil") or "Traçado DXF / Livre")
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
    """Atualiza `comando_iluminacao` de cada caixa elétrica refletindo cada interruptor individual (Quadro, Circuito, Tecla e Tipo)."""
    def _cod_tipo(tipo_l: str) -> str:
        eh_s = ("Série" in tipo_l) or ("Grupo" in tipo_l)
        if "Four-Way" in tipo_l:
            return "4W-Série" if eh_s else "4W"
        if "Three-Way" in tipo_l:
            return "3W-Série" if eh_s else "3W"
        if eh_s:
            return "S-Série"
        if "Sensor" in tipo_l:
            return "Sensor"
        return "S"

    mapa_int: dict[str, list[str]] = {}
    for il in dados.get("iluminacao", []):
        if not il.get("ativo", True):
            continue
        if eh_trilho_magnetico(il) and not (il.get("interruptores_ids") or []) and not str(il.get("tecla_comando") or "").strip():
            continue
        tecla = str(il.get("tecla_comando") or "").strip()
        tipo_l = str(il.get("tipo_ligacao") or OPCOES_TIPO_LIGACAO_ILUM[0])
        q_c = f"{il.get('quadro_id', 'QDG')}/{il.get('circuito', 'IL01')}"
        lbl_il = f"[{tecla or il['id']}:{_cod_tipo(tipo_l)} {q_c}] {il['id']}"
        for iid_int in (il.get("interruptores_ids") or []):
            mapa_int.setdefault(str(iid_int), []).append(lbl_il)

    for el in dados.get("eletrica", []):
        eid = el.get("id")
        tc = el.get("teclas_config")
        if isinstance(tc, list) and any(s.get("luminarias_ids") for s in tc if isinstance(s, dict)):
            partes = []
            for s in tc:
                if not isinstance(s, dict) or not s.get("luminarias_ids"):
                    continue
                cod = _cod_tipo(str(s.get("tipo_ligacao") or ""))
                q_c = f"{s.get('quadro_id', 'QDG')}/{s.get('circuito', 'IL01')}"
                tk = str(s.get("tecla") or f"I{s.get('slot', 1)}")
                lums_txt = "+".join(s["luminarias_ids"][:3]) + (f"+{len(s['luminarias_ids']) - 3}" if len(s["luminarias_ids"]) > 3 else "")
                partes.append(f"I{s.get('slot', 1)}[{tk}:{cod} {q_c}] {lums_txt}")
            if partes:
                el["comando_iluminacao"] = " | ".join(partes)[:220]
                continue
        if eid in mapa_int:
            el["comando_iluminacao"] = " + ".join(dict.fromkeys(mapa_int[eid]))[:220]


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
        eh_serie_tl = ("Série" in tl) or ("Grupo" in tl)
        if "Three-Way" in tl:
            fiacao = (
                f"Fase + 2 Retornos Paralelos (1,5 mm²) + Retorno em Série ({n_lum} lum.) + Neutro + PE"
                if eh_serie_tl
                else "Fase + 2 Retornos Paralelos (1,5 mm²) + 1 Retorno + Neutro + PE"
            )
            status = "🟢 OK (2 pontos)" if n_int == 2 else f"⚠️ Three-Way requer 2 interruptores (atual: {n_int})"
        elif "Four-Way" in tl:
            fiacao = (
                f"Fase + 2 Retornos Paralelos + 2 Retornos Intermediários + Série ({n_lum} lum.) (1,5 mm²)"
                if eh_serie_tl
                else "Fase + 2 Retornos Paralelos + 2 Retornos Intermediários (1,5 mm²)"
            )
            status = "🟢 OK (3+ pontos)" if n_int >= 3 else f"⚠️ Four-Way requer 3+ interruptores (atual: {n_int})"
        elif eh_serie_tl:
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
        eh_trilho = eh_modelo_trilho_magnetico(mod_n)
        eh_lin = True if eh_trilho else bool(cmd.get("linear", spec_n.get("linear", alvo.get("linear", False))))
        alvo["modelo"] = mod_n
        alvo["subtipo"] = classificar_subtipo_luminaria(mod_n, eh_lin)
        alvo["quadro_id"] = str(cmd.get("quadro_id") or alvo.get("quadro_id", "QDG")).strip() or "QDG"
        alvo["circuito"] = str(cmd.get("circuito") or alvo.get("circuito", "IL01")).strip().upper() or "IL01"
        if eh_trilho:
            alvo["emite_luz"] = False
            alvo["montagem_trilho"] = "Sobrepor" if "SOBREPOR" in _norm(mod_n) else "Embutir"
            alvo["potencia_w"] = 0.0
            alvo["fluxo_lm"] = 0.0
            alvo["temp_cor"] = "N/A (Trilho Eletrificado)"
            alvo["tensao"] = "48V"
            alvo["trilho_id"] = ""
            alvo["trilho_dist_m"] = None
        else:
            alvo["emite_luz"] = True
            alvo["potencia_w"] = round(max(0.0, float(cmd.get("potencia_w", alvo.get("potencia_w", 7.0)))), 1)
            alvo["fluxo_lm"] = round(max(0.0, float(cmd.get("fluxo_lm", alvo.get("fluxo_lm", 560.0)))), 0)
            alvo["temp_cor"] = str(cmd.get("temp_cor") or alvo.get("temp_cor", "3000K (Branco Quente)"))
            alvo["tensao"] = str(cmd.get("tensao") or alvo.get("tensao", "Bivolt"))
        alvo["linear"] = eh_lin
        cx_ant = float(alvo.get("cx", 2.0))
        cy_ant = float(alvo.get("cy", 2.0))
        rot_ant = float(alvo.get("rotacao_graus", 0.0))
        fmt_ant = str(alvo.get("formato_perfil") or "Reto")
        alvo["comprimento_m"] = round(max(0.2, min(35.0, float(cmd.get("comprimento_m", alvo.get("comprimento_m", 1.50))))), 2)
        alvo["qtd_no_ponto"] = max(1, int(cmd.get("qtd_no_ponto", alvo.get("qtd_no_ponto", 1))))
        alvo["cx"] = round(float(cmd.get("cx", cx_ant)), 4)
        alvo["cy"] = round(float(cmd.get("cy", cy_ant)), 4)
        alvo["altura_z"] = round(max(0.2, float(cmd.get("altura_z", alvo["altura_z"]))), 2)
        alvo["rotacao_graus"] = round(float(cmd.get("rotacao_graus", rot_ant)) % 360.0, 1)
        if eh_lin:
            pts_cmd_raw = cmd.get("pontos_path")
            pts_cmd_ok = _normalizar_vertices_exatos_usuario(pts_cmd_raw) if isinstance(pts_cmd_raw, list) else []
            if len(pts_cmd_ok) >= 2:
                fech_cmd = bool(cmd.get("fechado", alvo.get("fechado", False))) and len(pts_cmd_ok) >= 3
                comp_p, mx_p, my_p, ang_p = _comprimento_e_ponto_medio_path(pts_cmd_ok, fechado=fech_cmd)
                alvo["pontos_path"] = pts_cmd_ok
                alvo["fechado"] = fech_cmd
                alvo["cx"] = mx_p
                alvo["cy"] = my_p
                alvo["rotacao_graus"] = ang_p
                if comp_p >= 0.05:
                    alvo["comprimento_m"] = round(comp_p, 2)
                alvo["formato_perfil"] = _classificar_formato_path(pts_cmd_ok, fech_cmd)
                alvo["lado_a_m"] = round(math.hypot(pts_cmd_ok[1][0] - pts_cmd_ok[0][0], pts_cmd_ok[1][1] - pts_cmd_ok[0][1]), 2)
                if len(pts_cmd_ok) >= 3:
                    alvo["lado_b_m"] = round(math.hypot(pts_cmd_ok[2][0] - pts_cmd_ok[1][0], pts_cmd_ok[2][1] - pts_cmd_ok[1][1]), 2)
                alvo["espelhar_perfil"] = bool(cmd.get("espelhar_perfil", alvo.get("espelhar_perfil", False)))
            else:
                fmt_n = str(cmd.get("formato_perfil") or fmt_ant)
                lado_a_n = round(max(0.2, min(25.0, float(cmd.get("lado_a_m", alvo.get("lado_a_m", alvo["comprimento_m"]))))), 2)
                lado_b_n = round(max(0.2, min(25.0, float(cmd.get("lado_b_m", alvo.get("lado_b_m", 1.0))))), 2)
                esp_n = bool(cmd.get("espelhar_perfil", alvo.get("espelhar_perfil", False)))
                alvo["formato_perfil"] = fmt_n
                alvo["lado_a_m"] = lado_a_n
                alvo["lado_b_m"] = lado_b_n
                alvo["espelhar_perfil"] = esp_n
                if fmt_n in ("Reto", "Em L", "Em U", "Retangular"):
                    pts_g, fech_g, comp_g = gerar_pontos_path_por_formato(
                        alvo["cx"], alvo["cy"], fmt_n, lado_a=lado_a_n, lado_b=lado_b_n, rot_deg=alvo["rotacao_graus"], espelhar=esp_n
                    )
                    alvo["pontos_path"] = pts_g
                    alvo["fechado"] = fech_g
                    alvo["comprimento_m"] = comp_g
                elif alvo.get("pontos_path") and (abs(alvo["cx"] - cx_ant) > 1e-4 or abs(alvo["cy"] - cy_ant) > 1e-4 or abs(alvo["rotacao_graus"] - rot_ant) > 0.1):
                    d_rad = math.radians(alvo["rotacao_graus"] - rot_ant)
                    cd, sd = math.cos(d_rad), math.sin(d_rad)
                    novos_pts = []
                    for p in alvo["pontos_path"]:
                        ux, uy = float(p[0]) - cx_ant, float(p[1]) - cy_ant
                        novos_pts.append([round(alvo["cx"] + ux * cd - uy * sd, 4), round(alvo["cy"] + ux * sd + uy * cd, 4)])
                    alvo["pontos_path"] = novos_pts
        else:
            alvo["pontos_path"] = []
            alvo["fechado"] = False
            alvo["formato_perfil"] = ""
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
        if not eh_trilho and "trilho_id" in cmd:
            tr_id_cmd = str(cmd.get("trilho_id") or "").strip()
            if tr_id_cmd:
                dist_tr_raw = cmd.get("trilho_dist_m")
                dist_tr_v = None
                if dist_tr_raw is not None and str(dist_tr_raw).strip() != "":
                    try:
                        dist_tr_v = float(dist_tr_raw)
                    except Exception:
                        dist_tr_v = None
                encaixar_luminaria_em_trilho(dados, iid, tr_id_cmd, dist_m=dist_tr_v)
            else:
                alvo["trilho_id"] = ""
                alvo["trilho_dist_m"] = None
        sincronizar_luminarias_de_trilhos(dados)
        sincronizar_comandos_nos_interruptores(dados)
        return True, f"{'🧲' if eh_trilho else '💡'} {iid} ({alvo['modelo']}) atualizado na Planta Refletida de Teto!", raw_json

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

        eh_tr_n = eh_modelo_trilho_magnetico(mod_n)
        eh_lin = True if eh_tr_n else bool(spec_n.get("linear", False))
        sub = classificar_subtipo_luminaria(mod_n, eh_lin)
        rot_ins = 0.0
        trilho_snap_id = ""
        trilho_snap_s = None
        qdr_ins = "QDG"
        circ_ins = "IL01"
        tecla_ins = ""
        tlig_ins = OPCOES_TIPO_LIGACAO_ILUM[0]
        ints_ins = []
        ligada_ins = True
        obs_ins = ""

        tr_req_hud = str(cmd.get("trilho_id") or "").strip()
        if not eh_tr_n and not eh_lin and tr_req_hud != "__NENHUM__":
            melhor_pr = None
            melhor_tr = None
            if tr_req_hud and tr_req_hud != "__AUTO__":
                tr_exp = next((t for t in dados.get("iluminacao", []) if t.get("ativo", True) and eh_trilho_magnetico(t) and str(t["id"]) == tr_req_hud), None)
                if tr_exp is not None:
                    melhor_tr = tr_exp
                    melhor_pr = projetar_ponto_no_trilho(tr_exp, cx, cy)
            else:
                raio_snap = 0.75 if eh_modelo_luminaria_para_trilho(mod_n) else 0.35
                for tr_c in dados.get("iluminacao", []):
                    if tr_c.get("ativo", True) and eh_trilho_magnetico(tr_c):
                        pr = projetar_ponto_no_trilho(tr_c, cx, cy)
                        if pr["dist_ao_trilho_m"] <= raio_snap and (melhor_pr is None or pr["dist_ao_trilho_m"] < melhor_pr["dist_ao_trilho_m"]):
                            melhor_pr = pr
                            melhor_tr = tr_c
            if melhor_pr is not None and melhor_tr is not None:
                cx, cy = melhor_pr["x"], melhor_pr["y"]
                rot_ins = melhor_pr["rot_deg"]
                trilho_snap_id = str(melhor_tr["id"])
                trilho_snap_s = melhor_pr["s_ao_longo_m"]
                eh_sobr_t = "SOBREPOR" in _norm(melhor_tr.get("modelo", ""))
                alt_z = round(float(melhor_tr.get("altura_z", alt_z)) - (0.03 if eh_sobr_t else 0.0), 2)
                if melhor_tr.get("ambiente"):
                    amb_nome = melhor_tr["ambiente"]
                qdr_ins = str(melhor_tr.get("quadro_id") or "QDG")
                circ_ins = str(melhor_tr.get("circuito") or "IL01")
                tecla_ins = str(melhor_tr.get("tecla_comando") or "").strip()
                tlig_ins = str(melhor_tr.get("tipo_ligacao") or OPCOES_TIPO_LIGACAO_ILUM[0])
                ints_ins = list(melhor_tr.get("interruptores_ids") or [])
                ligada_ins = bool(melhor_tr.get("ligada", True))
                obs_ins = f"No trilho {trilho_snap_id} ({melhor_tr.get('montagem_trilho', 'Embutir')})"

        dados["iluminacao"].append({
            "id": novo_id,
            "ativo": True,
            "ligada": ligada_ins,
            "modelo": mod_n,
            "subtipo": sub,
            "emite_luz": not eh_tr_n,
            "montagem_trilho": ("Sobrepor" if "SOBREPOR" in _norm(mod_n) else "Embutir") if eh_tr_n else "",
            "ambiente": amb_nome,
            "quadro_id": qdr_ins,
            "circuito": circ_ins,
            "cx": cx,
            "cy": cy,
            "altura_z": alt_z,
            "rotacao_graus": rot_ins,
            "linear": eh_lin,
            "comprimento_m": 1.50,
            "qtd_no_ponto": 1,
            "potencia_w": 0.0 if eh_tr_n else float(spec_n.get("potencia_w", 10.0)),
            "fluxo_lm": 0.0 if eh_tr_n else float(spec_n.get("fluxo_lm", 800.0)),
            "tensao": "48V" if eh_tr_n else str(spec_n.get("tensao", "Bivolt")),
            "temp_cor": "N/A (Trilho Eletrificado)" if eh_tr_n else str(spec_n.get("temp_cor", "3000K (Branco Quente)")),
            "tecla_comando": tecla_ins,
            "tipo_ligacao": tlig_ins,
            "interruptores_ids": list(ints_ins),
            "serie_anterior_id": "",
            "trilho_id": trilho_snap_id,
            "trilho_dist_m": trilho_snap_s,
            "obs": obs_ins,
        })
        if trilho_snap_id:
            sincronizar_luminarias_de_trilhos(dados)
            sincronizar_comandos_nos_interruptores(dados)
        suf_tr = f" (ligada ao trilho {trilho_snap_id} • {qdr_ins}/{circ_ins}" + (f" • Int: {','.join(ints_ins)}" if ints_ins else "") + ")" if trilho_snap_id else ""
        return True, f"{'🧲' if (eh_tr_n or trilho_snap_id) else '💡'} {novo_id} ({mod_n}) inserida em ({cx:.2f}, {cy:.2f}){suf_tr}!", raw_json

    if acao == "ADD_LED_PATH_RCP":
        pts_ok = _normalizar_vertices_exatos_usuario(cmd.get("pontos_path") or [])
        if len(pts_ok) < 2:
            return False, "Trace ou digite pelo menos 2 pontas (Inicial e Final) para criar o perfil LED.", raw_json
        fech_ok = bool(cmd.get("fechado", False)) and len(pts_ok) >= 3
        comp_p, cx, cy, ang_p = _comprimento_e_ponto_medio_path(pts_ok, fechado=fech_ok)
        if comp_p < 0.05:
            return False, "Comprimento mínimo do perfil LED é 0,05 m.", raw_json

        cat = injetar_modelos_em_catalogo_infra()
        mod_n = str(cmd.get("modelo") or "Perfil LED Embutido 24V 18W/m")
        spec_n = cat.get(mod_n, {"potencia_w": 18.0, "fluxo_lm": 1600.0, "temp_cor": "3000K (Branco Quente)", "tensao": "24V", "linear": True})
        nums = []
        for x in dados["iluminacao"]:
            m = re.match(r"^IL(\d+)$", str(x.get("id", "")), flags=re.I)
            if m:
                nums.append(int(m.group(1)))
        novo_id = f"IL{max(nums + [0]) + 1:02d}"

        amb_nome = ""
        alt_z = round(float((cfg_global or {}).get("nivel_laje_sup", 2.90)) - 0.15, 2)
        try:
            from shapely.geometry import Point, Polygon
            pt = Point(cx, cy)
            for a in dados.get("ambientes", []):
                if a.get("poligono") and len(a["poligono"]) >= 4 and Polygon(a["poligono"]).buffer(0.15).contains(pt):
                    amb_nome = a["nome"]
                    alt_z = round(float(a.get("nivel_piso", 0.0)) + float(a.get("altura_gesso", 2.70)), 2) if a.get("tem_gesso", True) else alt_z
                    break
        except Exception:
            pass

        fmt_p = _classificar_formato_path(pts_ok, fech_ok)
        l1 = round(math.hypot(pts_ok[1][0] - pts_ok[0][0], pts_ok[1][1] - pts_ok[0][1]), 2)
        l2 = round(math.hypot(pts_ok[2][0] - pts_ok[1][0], pts_ok[2][1] - pts_ok[1][1]), 2) if len(pts_ok) >= 3 else 1.0
        eh_tr_p = eh_modelo_trilho_magnetico(mod_n)
        dados["iluminacao"].append({
            "id": novo_id,
            "ativo": True,
            "modelo": mod_n,
            "subtipo": "trilho_magnetico" if eh_tr_p else "linear",
            "emite_luz": not eh_tr_p,
            "montagem_trilho": ("Sobrepor" if "SOBREPOR" in _norm(mod_n) else "Embutir") if eh_tr_p else "",
            "ambiente": amb_nome,
            "quadro_id": str(cmd.get("quadro_id") or "QDG").strip() or "QDG",
            "circuito": str(cmd.get("circuito") or "IL01").strip().upper() or "IL01",
            "cx": cx,
            "cy": cy,
            "altura_z": alt_z,
            "rotacao_graus": ang_p,
            "linear": True,
            "comprimento_m": round(comp_p, 2),
            "pontos_path": pts_ok,
            "fechado": fech_ok,
            "formato_perfil": fmt_p,
            "lado_a_m": l1,
            "lado_b_m": l2,
            "espelhar_perfil": False,
            "qtd_no_ponto": 1,
            "potencia_w": 0.0 if eh_tr_p else float(spec_n.get("potencia_w", 18.0)),
            "fluxo_lm": 0.0 if eh_tr_p else float(spec_n.get("fluxo_lm", 1600.0)),
            "tensao": "48V" if eh_tr_p else str(spec_n.get("tensao", "24V")),
            "temp_cor": "N/A (Trilho Eletrificado)" if eh_tr_p else str(spec_n.get("temp_cor", "3000K (Branco Quente)")),
            "tecla_comando": "",
            "tipo_ligacao": OPCOES_TIPO_LIGACAO_ILUM[0],
            "interruptores_ids": [],
            "serie_anterior_id": "",
            "trilho_id": "",
            "trilho_dist_m": None,
            "obs": "",
        })
        if eh_tr_p:
            return True, f"🧲 Trilho Magnético {novo_id} ({fmt_p} • {comp_p:.2f} m • sem emissão) criado na RCP!", raw_json
        return True, f"📐 Perfil LED {novo_id} ({fmt_p} • {comp_p:.2f} m • {len(pts_ok)} pontas) criado na RCP!", raw_json

    if acao == "CONVERT_TO_RAIL_RCP":
        ok_cr, msg_cr = converter_para_trilho_magnetico(
            dados, str(cmd.get("id") or ""), montagem=str(cmd.get("montagem") or "Embutir")
        )
        return ok_cr, msg_cr, raw_json

    if acao == "ADD_LUMS_ON_RAIL_RCP":
        dist_u = cmd.get("dist_unica_m")
        dist_u_f = float(dist_u) if (dist_u is not None and str(dist_u).strip() != "") else None
        ok_ar, msg_ar = inserir_luminarias_no_trilho(
            dados,
            trilho_id=str(cmd.get("trilho_id") or ""),
            modelo=str(cmd.get("modelo") or "Spot Magnético p/ Trilho 48V 7W"),
            qtd=int(cmd.get("qtd", 3) or 3),
            margem_m=float(cmd.get("margem_m", 0.25) or 0.25),
            dist_unica_m=dist_u_f,
            quadro_id=str(cmd.get("quadro_id") or "").strip() or None,
            circuito=str(cmd.get("circuito") or "").strip().upper() or None,
        )
        return ok_ar, msg_ar, raw_json

    if acao == "SNAP_LUM_TO_RAIL_RCP":
        dist_s = cmd.get("dist_m")
        dist_s_f = float(dist_s) if (dist_s is not None and str(dist_s).strip() != "") else None
        ok_sr, msg_sr = encaixar_luminaria_em_trilho(
            dados, str(cmd.get("id") or ""), str(cmd.get("trilho_id") or ""), dist_m=dist_s_f
        )
        return ok_sr, msg_sr, raw_json

    if acao == "TOGGLE_SWITCH_RCP":
        est_cmd = cmd.get("estado")
        est_val = None if est_cmd is None else bool(est_cmd)
        ok_tg, msg_tg, _ = acionar_interruptor_rcp(
            dados,
            interruptor_id=str(cmd.get("interruptor_id") or ""),
            tecla=str(cmd.get("tecla") or ""),
            trilho_id=str(cmd.get("trilho_id") or ""),
            estado=est_val,
        )
        return ok_tg, msg_tg, raw_json

    if acao == "SET_ALL_LIGHTS_RCP":
        ok_al, msg_al = definir_estado_todos_interruptores(dados, bool(cmd.get("ligada", True)))
        return ok_al, msg_al, raw_json

    if acao == "BATCH_EDIT_ILU_RCP":
        ids_lote = list(dict.fromkeys(str(x).strip() for x in (cmd.get("ids") or []) if str(x).strip()))
        ok_be, msg_be = editar_luminarias_em_lote(dados, ids_lote, cmd)
        return ok_be, msg_be, raw_json

    if acao == "BATCH_DEL_ILU_RCP":
        ids_del = {str(x).strip() for x in (cmd.get("ids") or []) if str(x).strip()}
        if not ids_del:
            return False, "", raw_json
        antes = len(dados["iluminacao"])
        dados["iluminacao"] = [x for x in dados["iluminacao"] if x["id"] not in ids_del]
        remov = antes - len(dados["iluminacao"])
        for el in dados.get("eletrica", []):
            tc = el.get("teclas_config")
            if isinstance(tc, list):
                for sl in tc:
                    if isinstance(sl, dict) and sl.get("luminarias_ids"):
                        sl["luminarias_ids"] = [lid for lid in sl["luminarias_ids"] if lid not in ids_del]
        sincronizar_comandos_nos_interruptores(dados)
        return remov > 0, f"🗑️ {remov} luminária(s) removida(s) em lote!", raw_json

    if acao == "DEL_ILU_RCP":
        iid = str(cmd.get("id") or "")
        dados["iluminacao"] = [x for x in dados["iluminacao"] if x["id"] != iid]
        sincronizar_luminarias_de_trilhos(dados)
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

        if not ilums_sel:
            return False, "", raw_json

        pot_raw = cmd.get("potencia_w")
        pot_val = None
        if pot_raw is not None and str(pot_raw).strip() != "":
            try:
                p_f = float(pot_raw)
                if math.isfinite(p_f) and p_f > 0.0:
                    pot_val = p_f
            except Exception:
                pot_val = None

        z_raw = cmd.get("altura_z")
        z_val = None
        if z_raw is not None and str(z_raw).strip() != "":
            try:
                z_f = float(z_raw)
                if math.isfinite(z_f) and z_f > 0.0:
                    z_val = z_f
            except Exception:
                z_val = None

        ok_g, msg_g = aplicar_ligacao_grupo_luminarias(
            dados,
            luminarias_ids=ilums_sel,
            interruptores_ids=ints_sel,
            tipo_ligacao=str(cmd.get("tipo_ligacao") or OPCOES_TIPO_LIGACAO_ILUM[0]),
            tecla_comando=str(cmd.get("tecla_comando") or ""),
            quadro_id=str(cmd.get("quadro_id") or "").strip() or None,
            circuito=str(cmd.get("circuito") or "").strip().upper() or None,
            modelo_luminaria=str(cmd.get("modelo_luminaria") or "").strip() or None,
            potencia_w=pot_val,
            temp_cor=str(cmd.get("temp_cor") or "").strip() or None,
            altura_z=z_val,
        )
        return ok_g, msg_g, raw_json

    if acao == "SAVE_SWITCH_BOX_RCP":
        el_id = str(cmd.get("interruptor_id") or "").strip()
        teclas_raw = cmd.get("teclas_config") or []
        n_man = cmd.get("n_teclas_manual")
        ok_b, msg_b = salvar_teclas_caixa_interruptor(
            dados,
            el_id,
            teclas_raw,
            n_teclas_manual=int(n_man) if n_man is not None else None,
        )
        return ok_b, msg_b, raw_json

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
                tipo_l = "Four-Way em Série / Grupo (3+ Interruptores • Múltiplas Luminárias)"
            elif len(ints_sel) == 2:
                tipo_l = "Three-Way em Série / Grupo (2 Interruptores • Múltiplas Luminárias)"
            elif len(alvos) > 1:
                tipo_l = "Simples em Série / Grupo (Múltiplas Luminárias)"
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

        sincronizar_luminarias_de_trilhos(dados)
        sincronizar_comandos_nos_interruptores(dados)
        return True, f"🔗 Interruptor(es) {', '.join(ints_sel) or '—'} vinculados a {len(alvos)} item(ns) [{tecla}] ({tipo_l})!", raw_json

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
        elif sub == "exaustor_banheiro":
            # Grelha quadrada 16x16cm + colarinho de duto superior no forro/parede
            for args in (
                (cx, cy, 0.16, 0.16, z - 0.025, z + 0.015, rot),
                (cx, cy, 0.10, 0.10, z + 0.015, z + 0.10, rot),
            ):
                v, q = _prisma_rot_z(*args)
                if v:
                    malhas_extra.append((v, q))
        elif sub == "linear" and il.get("pontos_path"):
            for (x1, y1), (x2, y2) in obter_segmentos_perfil_led(il):
                L_seg = math.hypot(x2 - x1, y2 - y1)
                if L_seg < 0.04:
                    continue
                ang_s = math.degrees(math.atan2(y2 - y1, x2 - x1))
                v, q = _prisma_rot_z(0.5 * (x1 + x2), 0.5 * (y1 + y2), L_seg, 0.045, z - 0.025, z + 0.010, ang_s)
                if v:
                    malhas_extra.append((v, q))
    return malhas_extra


def gerar_malhas_3d_trilhos_magneticos(dados: dict) -> list:
    """Gera malhas 3D dos trilhos magnéticos eletrificados (canaleta escura Embutir ou Sobrepor, sem emissão)."""
    malhas_tr = []
    for il in dados.get("iluminacao", []):
        if not il.get("ativo", True) or not eh_trilho_magnetico(il):
            continue
        z = float(il.get("altura_z", 2.70))
        eh_sobr = "SOBREPOR" in _norm(il.get("modelo", ""))
        z0, z1 = (z - 0.045, z) if eh_sobr else (z - 0.012, z + 0.038)
        larg_tr = 0.042 if eh_sobr else 0.036
        for (x1, y1), (x2, y2) in obter_segmentos_perfil_led(il):
            L_seg = math.hypot(x2 - x1, y2 - y1)
            if L_seg < 0.04:
                continue
            ang_s = math.degrees(math.atan2(y2 - y1, x2 - x1))
            v, q = _prisma_rot_z(0.5 * (x1 + x2), 0.5 * (y1 + y2), L_seg, larg_tr, z0, z1, ang_s)
            if v:
                malhas_tr.append((v, q))
    return malhas_tr


# ==============================================================================
# MOTOR UNIFICADO DE REPRESENTAÇÃO GRÁFICA RCP (TETOS, LAJES, FORROS & OCULTOS)
# Compartilhado pela exportação DXF e pelo visor 2D interativo da aba RCP
# ==============================================================================

def calcular_cota_teto_ambiente_rcp(amb: dict, cfg_global: dict | None = None) -> tuple[float, str]:
    """
    Retorna `(z_teto_m, tipo_teto)` para qualquer ambiente:
      - `tem_gesso=True`  -> cota do forro de gesso (`nivel_piso + altura_gesso`)
      - `tem_gesso=False` -> cota da laje superior (`nivel_laje_sup`) ou teto aparente.
    """
    cfg = cfg_global or {}
    z_piso = float(amb.get("nivel_piso", cfg.get("nivel_piso_base", 0.0)) or 0.0)
    if amb.get("tem_gesso", True):
        return round(z_piso + float(amb.get("altura_gesso", 2.70) or 2.70), 3), "forro"
    z_laje = float(cfg.get("nivel_laje_sup", 2.90) or 2.90)
    tipo_t = "laje" if cfg.get("tem_laje_sup", True) else "teto"
    return round(max(z_piso + 2.20, z_laje), 3), tipo_t


def classificar_tier_altura_rcp(z_val: float, z_min: float, z_max: float) -> str:
    """
    Classifica uma cota de teto/forro/gesso segundo convenção RCP (olhando de baixo para cima):
      - `baixo` (mais próximo) -> linha cheia GROSSA/FORTE
      - `medio` (intermediário) -> linha cheia MÉDIA
      - `alto`  (mais distante) -> linha cheia FINA
    """
    span = float(z_max) - float(z_min)
    if span < 0.04:
        return "medio"
    frac = (float(z_val) - float(z_min)) / span
    if frac <= 0.34:
        return "baixo"
    if frac <= 0.72:
        return "medio"
    return "alto"


def _poligono_ambiente_rcp(amb: dict) -> list[list[float]]:
    pts = amb.get("poligono") or []
    limpos = [[round(float(p[0]), 4), round(float(p[1]), 4)] for p in pts if isinstance(p, (list, tuple)) and len(p) >= 2]
    if len(limpos) >= 3:
        if limpos[0] != limpos[-1]:
            limpos.append(list(limpos[0]))
        return limpos
    b = amb.get("bounds")
    if isinstance(b, (list, tuple)) and len(b) >= 4:
        x0, y0, x1, y1 = [round(float(v), 4) for v in b[:4]]
        return [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]
    return []


def gerar_camadas_tetos_rcp_unificado(dados: dict, cfg_global: dict | None = None) -> dict:
    """
    Gera a geometria RCP unificada para TODOS os tetos, lajes, forros de gesso, variações de altura,
    peças de gesso complexo e projeções ocultas acima do forro:
      - `tetos_poligonos`: TODOS os tetos/forros/lajes de ambiente (ordenados do mais alto para o mais baixo) -> LINHA CHEIA
      - `lajes_contorno`: polígonos de `lajes_sup` ativas -> LINHA CHEIA FINA (`alto`)
      - `linhas_baixo` / `linhas_medio` / `linhas_alto`: arestas visíveis de `gesso_complexo` e vigas aparentes -> LINHA CHEIA
      - `linhas_ocultas`: gessos escondidos, berços, detalhes ou vigas ACIMA de um forro mais baixo -> LINHA TRACEJADA FINA
    """
    cfg = cfg_global or {}
    ambs = [a for a in (dados.get("ambientes") or []) if isinstance(a, dict)]
    gessos = [g for g in (dados.get("gesso_complexo") or []) if isinstance(g, dict) and g.get("ativo", True)]
    tem_laje_sup = bool(cfg.get("tem_laje_sup", True))
    z_laje_sup = float(cfg.get("nivel_laje_sup", 2.90) or 2.90)

    cotas_z: list[float] = []
    for a in ambs:
        zt, _ = calcular_cota_teto_ambiente_rcp(a, cfg)
        cotas_z.append(zt)
    for gs in gessos:
        if gs.get("altura_z") is not None:
            cotas_z.append(float(gs["altura_z"]))
        if gs.get("altura_forro_principal") is not None:
            cotas_z.append(float(gs["altura_forro_principal"]))
    if tem_laje_sup:
        cotas_z.append(z_laje_sup)

    z_min = min(cotas_z) if cotas_z else 2.40
    z_max = max(cotas_z) if cotas_z else 3.00

    # 1. Todos os tetos/forros/lajes de ambientes (do mais alto p/ o mais baixo -> degraus sempre em linha cheia forte!)
    tetos_poligonos: list[dict] = []
    for a in sorted(ambs, key=lambda x: -calcular_cota_teto_ambiente_rcp(x, cfg)[0]):
        poly = _poligono_ambiente_rcp(a)
        zt, tipo_t = calcular_cota_teto_ambiente_rcp(a, cfg)
        tier = classificar_tier_altura_rcp(zt, z_min, z_max)
        rot_z = f"Forro +{zt:.2f}m" if tipo_t == "forro" else (f"Laje +{zt:.2f}m" if tipo_t == "laje" else f"Teto +{zt:.2f}m")
        tetos_poligonos.append({
            "nome": str(a.get("nome") or ""),
            "cx": round(float(a.get("cx", 0.0)), 4),
            "cy": round(float(a.get("cy", 0.0)), 4),
            "poligono": poly,
            "z_teto": zt,
            "tipo_teto": tipo_t,
            "tier": tier,
            "rotulo_z": rot_z,
        })

    # 2. Contorno de Laje Superior (se ativa)
    lajes_contorno: list[list[list[float]]] = []
    if tem_laje_sup:
        for lj in dados.get("lajes_sup") or []:
            if not isinstance(lj, dict) or not lj.get("ativo", True):
                continue
            pts_l = lj.get("poligono") or []
            if len(pts_l) >= 3:
                ring_l = [[round(float(p[0]), 4), round(float(p[1]), 4)] for p in pts_l if isinstance(p, (list, tuple)) and len(p) >= 2]
                if len(ring_l) >= 3:
                    if ring_l[0] != ring_l[-1]:
                        ring_l.append(list(ring_l[0]))
                    lajes_contorno.append(ring_l)

    linhas_baixo: list[tuple[tuple[float, float], tuple[float, float]]] = []
    linhas_medio: list[tuple[tuple[float, float], tuple[float, float]]] = []
    linhas_alto: list[tuple[tuple[float, float], tuple[float, float]]] = []
    linhas_ocultas: list[tuple[tuple[float, float], tuple[float, float]]] = []

    # 3. Vigas estruturais: acima de um forro mais baixo -> tracejada fina (`linhas_ocultas`); aparente -> linha cheia no tier!
    for vig in dados.get("vigas") or []:
        if not isinstance(vig, dict):
            continue
        x1, y1 = float(vig.get("x1", 0.0)), float(vig.get("y1", 0.0))
        x2, y2 = float(vig.get("x2", 0.0)), float(vig.get("y2", 0.0))
        if math.hypot(x2 - x1, y2 - y1) < 0.03:
            continue
        z_fv = float(vig.get("altura_fundo_piso", z_laje_sup - float(vig.get("altura", 0.40))) or (z_laje_sup - 0.40))
        mvx, mvy = 0.5 * (x1 + x2), 0.5 * (y1 + y2)
        oculta = False
        for a in ambs:
            if not a.get("tem_gesso", True):
                continue
            b = a.get("bounds")
            if isinstance(b, (list, tuple)) and len(b) >= 4:
                if float(b[0]) - 0.05 <= mvx <= float(b[2]) + 0.05 and float(b[1]) - 0.05 <= mvy <= float(b[3]) + 0.05:
                    zt_a, _ = calcular_cota_teto_ambiente_rcp(a, cfg)
                    if zt_a < z_fv - 0.01:
                        oculta = True
                        break
        seg_v = ((round(x1, 4), round(y1, 4)), (round(x2, 4), round(y2, 4)))
        if oculta:
            linhas_ocultas.append(seg_v)
        else:
            tv = classificar_tier_altura_rcp(z_fv, z_min, z_max)
            (linhas_baixo if tv == "baixo" else (linhas_medio if tv == "medio" else linhas_alto)).append(seg_v)

    # 4. Peças de Gesso Complexo (sancas, nichos, rasgos, molduras)
    try:
        from motores import motor_gesso_iluminacao as _mgl_u
    except Exception:
        _mgl_u = None

    for gs in gessos:
        usou_lt = False
        if _mgl_u is not None and hasattr(_mgl_u, "obter_linhas_tecnicas_planta_gesso"):
            try:
                lt = _mgl_u.obter_linhas_tecnicas_planta_gesso(gs, dados)
                for p1, p2 in lt.get("linhas_gesso_alto") or []:
                    linhas_alto.append(((float(p1[0]), float(p1[1])), (float(p2[0]), float(p2[1]))))
                    usou_lt = True
                for p1, p2 in lt.get("linhas_gesso_medio") or []:
                    linhas_medio.append(((float(p1[0]), float(p1[1])), (float(p2[0]), float(p2[1]))))
                    usou_lt = True
                for p1, p2 in lt.get("linhas_projecao") or []:
                    linhas_ocultas.append(((float(p1[0]), float(p1[1])), (float(p2[0]), float(p2[1]))))
                    usou_lt = True
                for p1, p2 in lt.get("linhas_gesso_baixo") or []:
                    linhas_baixo.append(((float(p1[0]), float(p1[1])), (float(p2[0]), float(p2[1]))))
                    usou_lt = True
            except Exception:
                usou_lt = False

        if not usou_lt:
            cx_g, cy_g = float(gs.get("cx", 0.0)), float(gs.get("cy", 0.0))
            lx_g = float(gs.get("largura", 2.0)) * 0.5
            ly_g = float(gs.get("comprimento", gs.get("profundidade", 2.0))) * 0.5
            cantos = [(cx_g - lx_g, cy_g - ly_g), (cx_g + lx_g, cy_g - ly_g), (cx_g + lx_g, cy_g + ly_g), (cx_g - lx_g, cy_g + ly_g)]
            tg = classificar_tier_altura_rcp(float(gs.get("altura_z", 2.50) or 2.50), z_min, z_max)
            dest = linhas_baixo if tg == "baixo" else (linhas_medio if tg == "medio" else linhas_alto)
            for k in range(4):
                dest.append((cantos[k], cantos[(k + 1) % 4]))
            if gs.get("tem_led_indireto", False):
                ins = 0.08
                if lx_g > ins and ly_g > ins:
                    ci = [(cx_g - lx_g + ins, cy_g - ly_g + ins), (cx_g + lx_g - ins, cy_g - ly_g + ins), (cx_g + lx_g - ins, cy_g + ly_g - ins), (cx_g - lx_g + ins, cy_g + ly_g - ins)]
                    for k in range(4):
                        linhas_ocultas.append((ci[k], ci[(k + 1) % 4]))

    # 5. Une geometricamente os tetos/forros de ambientes fisicamente integrados com a MESMA cota Z e mesmo tipo,
    #    eliminando a linha divisória falsa entre eles enquanto preserva os rótulos individuais de cada ambiente!
    usar_auto_int = bool((cfg.get("bioclimatico") or {}).get("integrar_abertos_auto", True))
    rotulos_ambientes = [
        {
            "nome": t["nome"], "cx": t["cx"], "cy": t["cy"],
            "z_teto": t["z_teto"], "tipo_teto": t["tipo_teto"],
            "tier": t["tier"], "rotulo_z": t["rotulo_z"],
        }
        for t in tetos_poligonos
    ]
    try:
        from motores import motor_integracao_ambientes as _mint_rcp
        tetos_poligonos, rotulos_ambientes = _mint_rcp.unir_poligonos_teto_por_integracao(
            tetos_poligonos, dados, usar_deteccao_auto=usar_auto_int, tol_z_m=0.02
        )
    except Exception:
        pass

    return {
        "z_min": z_min,
        "z_max": z_max,
        "tetos_poligonos": tetos_poligonos,
        "rotulos_ambientes": rotulos_ambientes,
        "lajes_contorno": lajes_contorno,
        "linhas_baixo": linhas_baixo,
        "linhas_medio": linhas_medio,
        "linhas_alto": linhas_alto,
        "linhas_ocultas": linhas_ocultas,
    }


# ==============================================================================
# EXPORTAÇÃO DXF DA PLANTA BAIXA REFLETIDA DE TETO (RCP — ABNT)
# ==============================================================================

def exportar_planta_refletida_teto_dxf(dados: dict, cfg_global: dict | None = None) -> bytes:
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

    for ly, cor, lw in (
        ("ARQ_RCP_BASE_CINZA", 9, 13),
        ("ARQ_RCP_MOBILIARIO_CINZA", 253, 9),
        ("ARQ_RCP_GESSO_BAIXO", 5, 40),       # Linha cheia grossa (0,40 mm) — Teto / Forro / Gesso mais baixo
        ("ARQ_RCP_GESSO_MEDIO", 140, 25),     # Linha cheia média (0,25 mm) — Nível intermediário / variação de altura
        ("ARQ_RCP_GESSO_ALTO", 8, 15),        # Linha cheia fina (0,15 mm) — Teto / Laje / Forro mais alto
        ("ARQ_RCP_GESSO_PROJECAO", 1, 9),     # Linha tracejada fina (0,09 mm) — Gesso oculto / detalhes e vigas acima do forro
        ("ARQ_RCP_LUMINARIAS", 2, 25),
        ("ARQ_RCP_TRILHOS_MAGNETICOS", 8, 30),
        ("ARQ_RCP_INTERRUPTORES", 1, 25),
        ("ARQ_RCP_COMANDOS", 6, 18),
        ("ARQ_RCP_TEXTOS", 7, 15),
    ):
        doc.layers.add(ly, color=cor, lineweight=lw)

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

    # 2. TODOS os tetos, lajes, forros de gesso, variações de altura (cheias) e detalhes ocultos acima do forro (tracejadas)
    camadas_rcp = gerar_camadas_tetos_rcp_unificado(dados, cfg_global=cfg_global)
    mapa_ly_tier = {
        "baixo": "ARQ_RCP_GESSO_BAIXO",
        "medio": "ARQ_RCP_GESSO_MEDIO",
        "alto": "ARQ_RCP_GESSO_ALTO",
    }
    for ring_l in camadas_rcp["lajes_contorno"]:
        msp.add_lwpolyline([(p[0], p[1]) for p in ring_l], dxfattribs={"layer": "ARQ_RCP_GESSO_ALTO"})

    for tp in camadas_rcp["tetos_poligonos"]:
        ly_t = mapa_ly_tier.get(tp["tier"], "ARQ_RCP_GESSO_MEDIO")
        if len(tp.get("poligono") or []) >= 4:
            msp.add_lwpolyline([(p[0], p[1]) for p in tp["poligono"]], dxfattribs={"layer": ly_t})
        for furo in (tp.get("furos") or []):
            if len(furo) >= 4:
                msp.add_lwpolyline([(p[0], p[1]) for p in furo], dxfattribs={"layer": ly_t})
    for ra in (camadas_rcp.get("rotulos_ambientes") or camadas_rcp["tetos_poligonos"]):
        msp.add_text(
            f"{ra['nome']} ({ra['rotulo_z']})",
            dxfattribs={"layer": "ARQ_RCP_TEXTOS", "height": 0.11, "insert": (ra["cx"], ra["cy"])},
        )

    for p1, p2 in camadas_rcp["linhas_alto"]:
        msp.add_line(p1, p2, dxfattribs={"layer": "ARQ_RCP_GESSO_ALTO"})
    for p1, p2 in camadas_rcp["linhas_medio"]:
        msp.add_line(p1, p2, dxfattribs={"layer": "ARQ_RCP_GESSO_MEDIO"})
    att_proj = {"layer": "ARQ_RCP_GESSO_PROJECAO"}
    if tem_dash:
        att_proj["linetype"] = "DASHED"
    for p1, p2 in camadas_rcp["linhas_ocultas"]:
        msp.add_line(p1, p2, dxfattribs=att_proj)
    for p1, p2 in camadas_rcp["linhas_baixo"]:
        msp.add_line(p1, p2, dxfattribs={"layer": "ARQ_RCP_GESSO_BAIXO"})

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
        elif sub == "exaustor_banheiro":
            s_ex = 0.11
            msp.add_lwpolyline(
                [(x - s_ex, y - s_ex), (x + s_ex, y - s_ex), (x + s_ex, y + s_ex), (x - s_ex, y + s_ex), (x - s_ex, y - s_ex)],
                dxfattribs={"layer": "ARQ_RCP_LUMINARIAS"},
            )
            msp.add_circle((x, y), radius=0.075, dxfattribs={"layer": "ARQ_RCP_LUMINARIAS"})
            for a_d in (45, 135, 225, 315):
                ar = rot + math.radians(a_d)
                msp.add_line((x, y), (x + 0.075 * math.cos(ar), y + 0.075 * math.sin(ar)), dxfattribs={"layer": "ARQ_RCP_LUMINARIAS"})
        elif sub == "trilho_magnetico":
            segs_tr = obter_segmentos_perfil_led(il)
            for (ax_t, ay_t), (bx_t, by_t) in segs_tr:
                Lt = math.hypot(bx_t - ax_t, by_t - ay_t)
                if Lt < 1e-4:
                    continue
                nx_t, ny_t = -(by_t - ay_t) / Lt * 0.018, (bx_t - ax_t) / Lt * 0.018
                msp.add_line((ax_t + nx_t, ay_t + ny_t), (bx_t + nx_t, by_t + ny_t), dxfattribs={"layer": "ARQ_RCP_TRILHOS_MAGNETICOS"})
                msp.add_line((ax_t - nx_t, ay_t - ny_t), (bx_t - nx_t, by_t - ny_t), dxfattribs={"layer": "ARQ_RCP_TRILHOS_MAGNETICOS"})
        elif sub == "linear":
            pts_p = il.get("pontos_path") or []
            if len(pts_p) >= 2:
                pts_dxf = [(float(pt[0]), float(pt[1])) for pt in pts_p]
                if bool(il.get("fechado", False)) and len(pts_dxf) >= 3:
                    pts_dxf.append(pts_dxf[0])
                msp.add_lwpolyline(pts_dxf, dxfattribs={"layer": "ARQ_RCP_LUMINARIAS"})
            else:
                hl = float(il.get("comprimento_m", 1.5)) * 0.5
                msp.add_line((x - hl * math.cos(rot), y - hl * math.sin(rot)), (x + hl * math.cos(rot), y + hl * math.sin(rot)), dxfattribs={"layer": "ARQ_RCP_LUMINARIAS"})
        else:
            r_l = 0.14 if sub == "plafon" else 0.09
            msp.add_circle((x, y), radius=r_l, dxfattribs={"layer": "ARQ_RCP_LUMINARIAS"})
            msp.add_line((x - r_l, y), (x + r_l, y), dxfattribs={"layer": "ARQ_RCP_LUMINARIAS"})
            msp.add_line((x, y - r_l), (x, y + r_l), dxfattribs={"layer": "ARQ_RCP_LUMINARIAS"})

        tecla = str(il.get("tecla_comando") or "").strip()
        if sub == "trilho_magnetico":
            m_tag = "SOBR." if "SOBREPOR" in _norm(il.get("modelo", "")) else "EMB."
            rotulo = f"{il['id']} [TRILHO {m_tag}] ({float(il.get('comprimento_m', 0)):.2f}m)"
        else:
            rotulo = f"{il['id']}{(' [' + tecla + ']') if tecla else ''} ({il.get('circuito', 'IL01')})"
        msp.add_text(rotulo, dxfattribs={"layer": "ARQ_RCP_TEXTOS", "height": 0.08, "insert": (x + 0.14, y - 0.06)})

        att_cmd = {"layer": "ARQ_RCP_COMANDOS"}
        if tem_dash:
            att_cmd["linetype"] = "DASHED"
        tr_pai_dxf = ilum_map.get(str(il.get("trilho_id") or "")) if not eh_trilho_magnetico(il) else None
        ant_s = ilum_map.get(str(il.get("serie_anterior_id") or ""))
        if tr_pai_dxf is not None and (tr_pai_dxf.get("interruptores_ids") or []):
            pass
        elif ant_s:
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


def _aplicar_modelo_em_luminaria(il: dict, modelo_novo: str, cat: dict) -> None:
    """Aplica o modelo de luminária escolhido e suas especificações de catálogo a um ponto de iluminação."""
    mod_s = str(modelo_novo or "").strip()
    if not mod_s:
        return
    spec = cat.get(mod_s) or {}
    eh_tr = eh_modelo_trilho_magnetico(mod_s)
    eh_lin = True if eh_tr else (bool(spec.get("linear", False)) or classificar_subtipo_luminaria(mod_s, False) == "linear")
    il["modelo"] = mod_s
    il["linear"] = eh_lin
    il["subtipo"] = classificar_subtipo_luminaria(mod_s, eh_lin)
    if eh_tr:
        il["emite_luz"] = False
        il["montagem_trilho"] = "Sobrepor" if "SOBREPOR" in _norm(mod_s) else "Embutir"
        il["potencia_w"] = 0.0
        il["fluxo_lm"] = 0.0
        il["temp_cor"] = "N/A (Trilho Eletrificado)"
        il["tensao"] = "48V"
    else:
        il["emite_luz"] = True
    if spec:
        il["potencia_w"] = round(float(spec.get("potencia_w", il.get("potencia_w", 10.0))), 1)
        il["fluxo_lm"] = round(float(spec.get("fluxo_lm", il.get("fluxo_lm", 800.0))), 0)
        il["temp_cor"] = str(spec.get("temp_cor", il.get("temp_cor", "3000K (Branco Quente)")))
        il["tensao"] = str(spec.get("tensao", il.get("tensao", "Bivolt")))
    if eh_lin:
        if not (isinstance(il.get("pontos_path"), list) and len(il.get("pontos_path") or []) >= 2):
            il["pontos_path"] = obter_vertices_perfil_led(il)
            il["fechado"] = False
            il.setdefault("formato_perfil", "Reto")
    else:
        il["pontos_path"] = []
        il["fechado"] = False
        il["formato_perfil"] = ""


def _sincronizar_teclas_config_por_grupo(
    dados: dict,
    ints_ok: list[str],
    lums_ok: list[str],
    tecla: str,
    tl: str,
    quadro_ef: str,
    circuito_ef: str,
) -> None:
    """
    Atualiza `el['teclas_config']` em cada caixa de interruptor envolvida no grupo sem apagar
    outras teclas independentes que já existam na mesma caixa 4x2 ou 4x4.
    """
    if not ints_ok or not lums_ok:
        return
    lums_set = set(lums_ok)
    ele_map = {str(e.get("id") or ""): e for e in dados.get("eletrica", [])}
    for iid in ints_ok:
        el = ele_map.get(iid)
        if not el:
            continue
        slots = obter_teclas_config_caixa(dados, el)
        parcs = [x for x in ints_ok if x != iid]

        # Encontra slot existente pela mesma tecla ou sobreposição de luminárias
        idx_alvo = None
        for i_s, sl in enumerate(slots):
            tk_s = str(sl.get("tecla") or "").strip()
            if tecla and tk_s and tk_s.lower() == tecla.lower():
                idx_alvo = i_s
                break
        if idx_alvo is None:
            for i_s, sl in enumerate(slots):
                if any(lid in lums_set for lid in (sl.get("luminarias_ids") or [])):
                    idx_alvo = i_s
                    break
        if idx_alvo is None:
            for i_s, sl in enumerate(slots):
                if not (sl.get("luminarias_ids") or []) and not str(sl.get("tecla") or "").strip():
                    idx_alvo = i_s
                    break

        novo_slot = {
            "slot": (idx_alvo + 1) if idx_alvo is not None else (len(slots) + 1),
            "quadro_id": quadro_ef,
            "circuito": circuito_ef,
            "tecla": tecla,
            "tipo_ligacao": tl,
            "parceiros_ids": parcs,
            "luminarias_ids": list(lums_ok),
        }
        if idx_alvo is not None:
            slots[idx_alvo] = novo_slot
        else:
            slots.append(novo_slot)

        # Garante que nenhuma outra tecla desta mesma caixa fique apontando para as mesmas luminárias
        alvo_final_idx = idx_alvo if idx_alvo is not None else (len(slots) - 1)
        for i_s, sl in enumerate(slots):
            sl["slot"] = i_s + 1
            if i_s != alvo_final_idx and sl.get("luminarias_ids"):
                sl["luminarias_ids"] = [x for x in sl["luminarias_ids"] if x not in lums_set]

        el["teclas_config"] = slots
        el["n_teclas_manual"] = max(int(el.get("n_teclas_manual") or 0), len(slots))


def aplicar_ligacao_grupo_luminarias(
    dados: dict,
    luminarias_ids: list[str],
    interruptores_ids: list[str],
    tipo_ligacao: str,
    tecla_comando: str = "",
    quadro_id: str | None = None,
    circuito: str | None = None,
    modelo_luminaria: str | None = None,
    potencia_w: float | None = None,
    temp_cor: str | None = None,
    altura_z: float | None = None,
) -> tuple[bool, str]:
    """
    Aplica ligação (Simples, Simples em Série, Three-Way/Four-Way Simples ou Série),
    Quadro de Luz, Circuito e Modelo de Luminária a todo o conjunto selecionado,
    mantendo `teclas_config` das caixas de interruptores e a aba Elétrica NBR 5410 sincronizadas.
    """
    normalizar_campos_rcp_iluminacao(dados)
    ints_ok = list(dict.fromkeys(str(x).strip() for x in (interruptores_ids or []) if str(x).strip()))
    lums_ok = list(dict.fromkeys(str(x).strip() for x in (luminarias_ids or []) if str(x).strip()))
    if not lums_ok:
        return False, "Nenhuma luminária selecionada."

    tl = normalizar_tipo_ligacao_rcp(
        tipo_ligacao,
        n_lums=len(lums_ok),
        n_ints=len(ints_ok) if ints_ok else 1,
    )
    if tl == OPCOES_TIPO_LIGACAO_ILUM[0]:
        if len(ints_ok) >= 3:
            tl = OPCOES_TIPO_LIGACAO_ILUM[5] if len(lums_ok) > 1 else OPCOES_TIPO_LIGACAO_ILUM[4]
        elif len(ints_ok) == 2:
            tl = OPCOES_TIPO_LIGACAO_ILUM[3] if len(lums_ok) > 1 else OPCOES_TIPO_LIGACAO_ILUM[2]

    tecla = str(tecla_comando or "").strip()[:8]
    if not tecla or (tecla.startswith("(") and tecla.endswith(")")):
        tecla = _proxima_tecla_comando(dados) if (ints_ok or len(lums_ok) > 1) else ""

    q_novo = str(quadro_id or "").strip()
    c_novo = str(circuito or "").strip().upper()
    mod_novo = str(modelo_luminaria or "").strip()
    pot_novo = None
    if potencia_w is not None:
        try:
            pf = float(potencia_w)
            if math.isfinite(pf) and pf > 0.0:
                pot_novo = round(max(0.5, min(5000.0, pf)), 1)
        except Exception:
            pot_novo = None
    cor_nova = str(temp_cor or "").strip()
    z_novo = None
    if altura_z is not None:
        try:
            zf_v = float(altura_z)
            if math.isfinite(zf_v) and zf_v > 0.0:
                z_novo = round(max(0.20, min(30.0, zf_v)), 2)
        except Exception:
            z_novo = None
    cat = injetar_modelos_em_catalogo_infra() if mod_novo else {}

    por_id = {x["id"]: x for x in dados.get("iluminacao", [])}
    eh_serie = ("Série" in tl) or ("Grupo" in tl) or len(lums_ok) > 1
    ant_id = ""
    alterados = 0
    quadro_ef = q_novo
    circuito_ef = c_novo

    for idx_l, lid in enumerate(lums_ok):
        il = por_id.get(lid)
        if not il:
            continue
        il["tecla_comando"] = tecla
        il["tipo_ligacao"] = tl
        il["interruptores_ids"] = list(ints_ok)
        il["serie_anterior_id"] = ant_id if (eh_serie and idx_l > 0) else ""
        if q_novo:
            il["quadro_id"] = q_novo
        if c_novo:
            il["circuito"] = c_novo
        if mod_novo:
            _aplicar_modelo_em_luminaria(il, mod_novo, cat)
        if pot_novo is not None:
            pot_ref = float(il.get("potencia_w") or 0.0)
            flx_ref = float(il.get("fluxo_lm") or 0.0)
            if pot_ref > 0.1 and flx_ref > 0.0 and abs(pot_novo - pot_ref) > 0.05:
                eff = max(60.0, min(130.0, flx_ref / pot_ref))
                il["fluxo_lm"] = round(pot_novo * eff, 0)
            elif flx_ref <= 0.0 and il.get("subtipo") != "exaustor_banheiro":
                il["fluxo_lm"] = round(pot_novo * 85.0, 0)
            il["potencia_w"] = pot_novo
        if cor_nova:
            il["temp_cor"] = cor_nova
        if z_novo is not None:
            il["altura_z"] = z_novo
        if not quadro_ef:
            quadro_ef = str(il.get("quadro_id") or "QDG").strip() or "QDG"
        if not circuito_ef:
            circuito_ef = str(il.get("circuito") or "IL01").strip().upper() or "IL01"
        ant_id = lid
        alterados += 1

    if alterados > 0:
        sincronizar_luminarias_de_trilhos(dados)
        trilhos_no_grp = {lid for lid in lums_ok if lid in por_id and eh_trilho_magnetico(por_id[lid])}
        lums_exp = list(lums_ok)
        if trilhos_no_grp:
            for _ilx in dados.get("iluminacao", []):
                if _ilx.get("ativo", True) and str(_ilx.get("trilho_id") or "") in trilhos_no_grp and _ilx["id"] not in lums_exp:
                    lums_exp.append(_ilx["id"])
        _sincronizar_teclas_config_por_grupo(
            dados, ints_ok, lums_exp, tecla, tl, quadro_ef or "QDG", circuito_ef or "IL01"
        )
        sincronizar_comandos_nos_interruptores(dados)

    extras_msg = []
    if q_novo or c_novo:
        extras_msg.append(f"Quadro {quadro_ef}/{circuito_ef}")
    if mod_novo:
        extras_msg.append(f"Modelo: {mod_novo}")
    if pot_novo is not None:
        extras_msg.append(f"Pot: {pot_novo:.1f}W")
    if cor_nova:
        extras_msg.append(f"Cor: {cor_nova.split(' ')[0]}")
    if z_novo is not None:
        extras_msg.append(f"Z: {z_novo:.2f}m")
    suf = f" • {' | '.join(extras_msg)}" if extras_msg else ""
    return alterados > 0, f"🔗 Ligação [{tecla or 'Auto'}] ({tl}): {', '.join(ints_ok) or 'Sem interruptor'} ➔ {', '.join(lums_ok)}{suf} gravada!"


def editar_luminarias_em_lote(
    dados: dict,
    ids: list[str],
    cfg_lote: dict,
) -> tuple[bool, str]:
    """
    Aplica em lote todas as configurações de edição de luminária (modelo, quadro, circuito,
    potência, fluxo, temperatura de cor, tensão, quantidade, altura Z, rotação, alinhamento
    opcional em X/Y, ambiente, observação, ativo, geometria linear opcional e acionamento/interruptores)
    a um conjunto de luminárias selecionadas, sincronizando `teclas_config` e a aba Elétrica NBR 5410.
    """
    normalizar_campos_rcp_iluminacao(dados)
    ids_ok = list(dict.fromkeys(str(x).strip() for x in (ids or []) if str(x).strip()))
    if not ids_ok:
        return False, "Nenhuma luminária selecionada para edição em lote."

    por_id = {x["id"]: x for x in dados.get("iluminacao", [])}
    alvos = [por_id[i] for i in ids_ok if i in por_id]
    if not alvos:
        return False, "As luminárias selecionadas não foram encontradas no projeto."

    cat = injetar_modelos_em_catalogo_infra()
    mod_n = str(cfg_lote.get("modelo") or alvos[0].get("modelo", "Spot Embutido DICROICA 7W")).strip()
    spec_n = cat.get(mod_n, {})
    eh_lin = bool(cfg_lote.get("linear", spec_n.get("linear", False))) or classificar_subtipo_luminaria(mod_n, False) == "linear"
    sub_n = classificar_subtipo_luminaria(mod_n, eh_lin)

    q_n = str(cfg_lote.get("quadro_id") or alvos[0].get("quadro_id", "QDG")).strip() or "QDG"
    c_n = str(cfg_lote.get("circuito") or alvos[0].get("circuito", "IL01")).strip().upper() or "IL01"
    pot_n = round(max(0.0, float(cfg_lote.get("potencia_w", spec_n.get("potencia_w", 7.0)))), 1)
    flx_n = round(max(0.0, float(cfg_lote.get("fluxo_lm", spec_n.get("fluxo_lm", 560.0)))), 0)
    cor_n = str(cfg_lote.get("temp_cor") or spec_n.get("temp_cor", "3000K (Branco Quente)")).strip()
    ten_n = str(cfg_lote.get("tensao") or spec_n.get("tensao", "Bivolt")).strip()
    qtd_n = max(1, int(cfg_lote.get("qtd_no_ponto", 1) or 1))
    comp_n = round(max(0.2, min(35.0, float(cfg_lote.get("comprimento_m", 1.50) or 1.50))), 2)
    z_n = round(max(0.20, min(30.0, float(cfg_lote.get("altura_z", 2.70) or 2.70))), 2)
    rot_n = round(float(cfg_lote.get("rotacao_graus", 0.0) or 0.0) % 360.0, 1)
    ativo_n = bool(cfg_lote.get("ativo", True))

    def _parse_opt_float(val):
        if val is None or str(val).strip() == "":
            return None
        try:
            fv = float(val)
            return round(fv, 4) if math.isfinite(fv) else None
        except Exception:
            return None

    alinhar_x = _parse_opt_float(cfg_lote.get("alinhar_x"))
    alinhar_y = _parse_opt_float(cfg_lote.get("alinhar_y"))

    amb_raw = cfg_lote.get("ambiente")
    aplicar_amb = (amb_raw is not None) and (str(amb_raw) != "__MANTER__")
    amb_n = str(amb_raw or "").strip() if aplicar_amb else ""

    aplicar_obs = bool(cfg_lote.get("aplicar_obs", False))
    obs_n = str(cfg_lote.get("obs") or "").strip()

    aplicar_geom_lin = bool(cfg_lote.get("aplicar_geom_linear", False))
    fmt_n = str(cfg_lote.get("formato_perfil") or "Reto").strip()
    lado_a_n = round(max(0.2, min(25.0, float(cfg_lote.get("lado_a_m", comp_n) or comp_n))), 2)
    lado_b_n = round(max(0.2, min(25.0, float(cfg_lote.get("lado_b_m", 1.0) or 1.0))), 2)
    esp_n = bool(cfg_lote.get("espelhar_perfil", False))

    aplicar_lig = bool(cfg_lote.get("aplicar_ligacao", True))
    ints_n = list(dict.fromkeys(str(x).strip() for x in (cfg_lote.get("interruptores_ids") or []) if str(x).strip()))
    tl_n = normalizar_tipo_ligacao_rcp(
        cfg_lote.get("tipo_ligacao", OPCOES_TIPO_LIGACAO_ILUM[0]),
        n_lums=len(alvos),
        n_ints=len(ints_n) if ints_n else 1,
    )
    tecla_n = str(cfg_lote.get("tecla_comando") or "").strip()[:8]
    if aplicar_lig and not tecla_n and (ints_n or len(alvos) > 1):
        tecla_n = _proxima_tecla_comando(dados)
    eh_serie_lote = ("Série" in tl_n) or ("Grupo" in tl_n) or bool(cfg_lote.get("encadear_serie", False))

    ant_id = ""
    ids_aplicados = []
    for idx_a, alvo in enumerate(alvos):
        cx_ant = float(alvo.get("cx", 2.0))
        cy_ant = float(alvo.get("cy", 2.0))
        era_lin = bool(alvo.get("linear", False))

        alvo["modelo"] = mod_n
        alvo["subtipo"] = sub_n
        alvo["linear"] = eh_lin
        alvo["quadro_id"] = q_n
        alvo["circuito"] = c_n
        alvo["potencia_w"] = pot_n
        alvo["fluxo_lm"] = flx_n
        alvo["temp_cor"] = cor_n
        alvo["tensao"] = ten_n
        alvo["qtd_no_ponto"] = qtd_n
        alvo["altura_z"] = z_n
        alvo["rotacao_graus"] = rot_n
        alvo["ativo"] = ativo_n

        nx = alinhar_x if alinhar_x is not None else cx_ant
        ny = alinhar_y if alinhar_y is not None else cy_ant
        dx_m, dy_m = nx - cx_ant, ny - cy_ant
        alvo["cx"] = round(nx, 4)
        alvo["cy"] = round(ny, 4)

        if eh_lin:
            if aplicar_geom_lin or (not era_lin) or not (isinstance(alvo.get("pontos_path"), list) and len(alvo.get("pontos_path") or []) >= 2):
                fmt_ef = fmt_n if fmt_n in ("Reto", "Em L", "Em U", "Retangular") else "Reto"
                pts_g, fech_g, comp_g = gerar_pontos_path_por_formato(
                    alvo["cx"], alvo["cy"], fmt_ef, lado_a=lado_a_n, lado_b=lado_b_n, rot_deg=rot_n, espelhar=esp_n
                )
                alvo["pontos_path"] = pts_g
                alvo["fechado"] = fech_g
                alvo["comprimento_m"] = comp_g
                alvo["formato_perfil"] = fmt_ef
                alvo["lado_a_m"] = lado_a_n
                alvo["lado_b_m"] = lado_b_n
                alvo["espelhar_perfil"] = esp_n
            elif abs(dx_m) > 1e-4 or abs(dy_m) > 1e-4:
                alvo["pontos_path"] = [
                    [round(float(p[0]) + dx_m, 4), round(float(p[1]) + dy_m, 4)]
                    for p in alvo["pontos_path"]
                ]
        else:
            alvo["comprimento_m"] = comp_n
            alvo["pontos_path"] = []
            alvo["fechado"] = False
            alvo["formato_perfil"] = ""

        if aplicar_amb:
            alvo["ambiente"] = amb_n
        if aplicar_obs:
            alvo["obs"] = obs_n

        if aplicar_lig:
            alvo["tecla_comando"] = tecla_n
            alvo["tipo_ligacao"] = tl_n
            alvo["interruptores_ids"] = list(ints_n)
            alvo["serie_anterior_id"] = ant_id if (eh_serie_lote and idx_a > 0) else ""

        ant_id = alvo["id"]
        ids_aplicados.append(alvo["id"])

    # Sincroniza caixas de interruptores (`teclas_config`) e resumo de comandos
    if aplicar_lig:
        if ints_n:
            _sincronizar_teclas_config_por_grupo(dados, ints_n, ids_aplicados, tecla_n, tl_n, q_n, c_n)
        else:
            # Se o usuário desmarcou todos os interruptores no lote, remove estas luminárias das teclas antigas
            set_ap = set(ids_aplicados)
            for el in dados.get("eletrica", []):
                tc = el.get("teclas_config")
                if isinstance(tc, list):
                    for sl in tc:
                        if isinstance(sl, dict) and sl.get("luminarias_ids"):
                            sl["luminarias_ids"] = [lid for lid in sl["luminarias_ids"] if lid not in set_ap]
    else:
        # Mesmo sem alterar ligação, propaga novo Quadro/Circuito para teclas que já comandam essas luminárias
        set_ap = set(ids_aplicados)
        for el in dados.get("eletrica", []):
            tc = el.get("teclas_config")
            if isinstance(tc, list):
                for sl in tc:
                    if isinstance(sl, dict) and any(lid in set_ap for lid in (sl.get("luminarias_ids") or [])):
                        sl["quadro_id"] = q_n
                        sl["circuito"] = c_n

    tr_lote_id = str(cfg_lote.get("trilho_id") or "").strip()
    if tr_lote_id and tr_lote_id != "__MANTER__" and not eh_modelo_trilho_magnetico(mod_n):
        for lid_l in ids_aplicados:
            if tr_lote_id == "__NENHUM__":
                por_id[lid_l]["trilho_id"] = ""
                por_id[lid_l]["trilho_dist_m"] = None
            else:
                encaixar_luminaria_em_trilho(dados, lid_l, tr_lote_id, dist_m=None)

    sincronizar_luminarias_de_trilhos(dados)
    sincronizar_comandos_nos_interruptores(dados)
    return True, (
        f"🛠️ {len(ids_aplicados)} luminária(s) atualizada(s) em lote ({mod_n} • {q_n}/{c_n} • "
        f"{pot_n:.1f}W • {cor_n.split(' ')[0]} • Z={z_n:.2f}m)!"
    )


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
