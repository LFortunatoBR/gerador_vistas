"""
Motor de Auditoria Automática de Compatibilização (QA BIM) e Controle de Revisões (R00, R01, R02...).
Verifica automaticamente conflitos espaciais e normativos antes da emissão de pranchas de obra.
"""

import hashlib
import json
import math
from datetime import datetime
import plotly.graph_objects as go
from shapely.geometry import Point, Polygon

from core import escritorio_config as ecfg
from motores import motor_elementos_especiais as mesp
from motores import motor_projeto_legal as mleg


def _poligono_bloco_rot(cx: float, cy: float, w: float, d: float, rot_deg: float) -> Polygon:
    rad = math.radians(float(rot_deg))
    c, s = math.cos(rad), math.sin(rad)
    hw, hd = w / 2.0, d / 2.0
    pts = []
    for lx, ly in ((-hw, -hd), (hw, -hd), (hw, hd), (-hw, hd)):
        pts.append((cx + lx * c - ly * s, cy + lx * s + ly * c))
    return Polygon(pts)


def executar_auditoria_qa_bim(dados: dict, cfg_global: dict) -> dict:
    alertas: list[dict] = []

    def add_alerta(sev: str, disc: str, elem: str, amb: str, desc: str, solucao: str, x: float | None = None, y: float | None = None):
        alertas.append({
            "Severidade": sev,
            "Disciplina": disc,
            "Elemento": elem,
            "Ambiente": amb or "-",
            "Ocorrência": desc,
            "Ação Recomendada": solucao,
            "x": x,
            "y": y,
        })

    # 1. Conflitos de abertura de Portas × Mobiliário / Humanização
    polys_mob = []
    for m in dados.get("moveis", []):
        if m.get("ativo", True):
            polys_mob.append((f"Móvel {m['id']} ({m.get('nome','')})", _poligono_bloco_rot(float(m["cx"]), float(m["cy"]), float(m["largura"]), float(m["profundidade"]), float(m.get("rotacao_graus", 0.0))), float(m.get("z_base", 0.0))))
    for ho in dados.get("humanizacao", []):
        if ho.get("ativo", True) and not ho.get("origem_esq_id") and "Tapete" not in str(ho.get("modelo", "")) and "Quadro" not in str(ho.get("modelo", "")) and "TV" not in str(ho.get("modelo", "")):
            if float(ho.get("z_base", 0.0)) < 0.50:
                polys_mob.append((f"{ho['id']} ({ho.get('nome','')})", _poligono_bloco_rot(float(ho["cx"]), float(ho["cy"]), float(ho["largura"]), float(ho["profundidade"]), float(ho.get("rotacao_graus", 0.0))), float(ho.get("z_base", 0.0))))

    for e in dados.get("esquadrias", []):
        if not e.get("ativa", True) or e.get("tipo") != "Porta":
            continue
        tip_u = str(e.get("tipologia") or "").upper()
        if "CORRER" in tip_u:
            continue
        p1, p2 = e.get("p1_vao"), e.get("p2_vao")
        if not p1 or not p2:
            continue
        larg = float(e.get("largura", 0.80))
        zona_giro = Point(float(p1[0]), float(p1[1])).buffer(max(0.55, larg * 0.88))
        for nm_m, pm, zb_m in polys_mob:
            if zb_m < 1.80 and zona_giro.intersects(pm):
                inter_a = zona_giro.intersection(pm).area
                if inter_a > 0.04:
                    add_alerta(
                        "🔴 Crítico", "Arquitetura × Layout", f"{e['id']} × {nm_m}", str(e.get("ambiente") or ""),
                        f"Raio de abertura da porta {e['id']} colide com {nm_m} (sobreposição {inter_a:.2f} m²).",
                        "Desloque o móvel/bloco, inverta o sentido da porta ou troque para porta de correr.",
                        float(e.get("cx", p1[0])), float(e.get("cy", p1[1])),
                    )

    # 2. Pilares sobrepostos a vãos de Portas/Janelas
    for pil in dados.get("pilares", []):
        pp = Point(float(pil["cx"]), float(pil["cy"])).buffer(max(float(pil.get("bx", 0.2)), float(pil.get("by", 0.2))) * 0.6)
        for e in dados.get("esquadrias", []):
            if not e.get("ativa", True):
                continue
            p1, p2 = e.get("p1_vao"), e.get("p2_vao")
            if p1 and p2 and pp.intersects(Point(0.5 * (p1[0] + p2[0]), 0.5 * (p1[1] + p2[1])).buffer(float(e.get("largura", 0.8)) * 0.45)):
                add_alerta(
                    "🔴 Crítico", "Estrutura × Vãos", f"{pil['id']} × {e['id']}", str(e.get("ambiente") or ""),
                    f"Pilar estrutural {pil['id']} interfere no vão de {e['id']}.",
                    "Reposicione a esquadria ou ajuste o eixo estrutural do pilar.",
                    float(pil["cx"]), float(pil["cy"]),
                )

    # 3. Segurança Elétrica × Pontos Hidráulicos (< 0,60 m em área molhada) & Quadros sem IDR/DPS
    for el in dados.get("eletrica", []):
        if not el.get("ativa", True):
            continue
        ex, ey = float(el["x"]), float(el["y"])
        for hp in dados.get("hidro_pontos", []):
            if not hp.get("ativo", True):
                continue
            d_eh = math.hypot(ex - float(hp["cx"]), ey - float(hp["cy"]))
            if d_eh < 0.45 and abs(float(el.get("altura_m", 0.30)) - float(hp.get("altura_m", 0.60))) < 0.40:
                add_alerta(
                    "🟠 Alerta", "Elétrica × Hidráulica", f"{el['id']} × {hp['id']}", str(el.get("ambiente") or ""),
                    f"Caixa elétrica {el['id']} a apenas {d_eh*100:.0f} cm do ponto de água {hp['id']} ({hp.get('peca','')}).",
                    "Afaste >= 60 cm da prumada/cuba ou assegure proteção IDR 30mA (NBR 5410).",
                    ex, ey,
                )

    for q in dados.get("quadros_eletricos", []):
        if q.get("ativo", True) and q.get("tipo") != "ENTRADA":
            if not q.get("tem_idr", True) or not q.get("tem_dps", True):
                add_alerta(
                    "🔴 Crítico", "Elétrica NBR 5410", q["id"], str(q.get("ambiente") or ""),
                    f"Quadro {q['id']} está sem proteção obrigatória IDR 30mA ou DPS.",
                    "Ative IDR e DPS no quadro na aba Elétrica & NBR 5410.",
                    float(q.get("cx", 0.0)), float(q.get("cy", 0.0)),
                )

    # 4. Hidráulica: pontos órfãos sem ligação
    for hp in dados.get("hidro_pontos", []):
        if not hp.get("ativo", True):
            continue
        sem_af = hp.get("usa_af") and not str(hp.get("coluna_af") or "").strip()
        sem_esg = hp.get("usa_esg") and not str(hp.get("destino_esg") or "").strip()
        if sem_af or sem_esg:
            add_alerta(
                "🟠 Alerta", "Hidrossanitário", hp["id"], str(hp.get("ambiente") or ""),
                f"Ponto {hp['id']} ({hp.get('peca','')}) sem ligação de {'AF' if sem_af else ''} {'/ ESG' if sem_esg else ''}.",
                "Conecte o ponto a uma coluna/caixa ou ligação manual na aba Hidráulica.",
                float(hp["cx"]), float(hp["cy"]),
            )

    # 5. Iluminação: ambientes sem nenhum ponto de luz
    ambs_com_luz = {str(i.get("ambiente") or "") for i in dados.get("iluminacao", []) if i.get("ativo", True)}
    for a in dados.get("ambientes", []):
        if a["nome"] not in ambs_com_luz and float(a.get("area", 0.0)) >= 2.0:
            add_alerta(
                "🔵 Informativo", "Luminotécnica", a["nome"], a["nome"],
                f"Ambiente '{a['nome']}' ({float(a['area']):.1f} m²) ainda não possui luminárias cadastradas.",
                "Cadastre spots/plafons na aba Gesso Complexo & Iluminação e valide no Mapa de Calor.",
                float(a["cx"]), float(a["cy"]),
            )

    # 6. Escadas fora de Blondel & Rampas fora da NBR 9050
    for e_s in dados.get("escadas", []):
        if e_s.get("ativo", True):
            me = mesp.calcular_metricas_escada(e_s)
            if not me["conforme"]:
                add_alerta(
                    "🔴 Crítico", "Escadas (NBR 9077)", e_s["id"], str(e_s.get("ambiente") or ""),
                    f"Escada {e_s['id']} fora da fórmula de Blondel (2e+p = {me['blondel_m']:.3f}m | e={me['espelho_m']*100:.1f}cm).",
                    "Ative o cálculo Blondel automático ou ajuste o número de degraus.",
                    float(e_s["cx"]), float(e_s["cy"]),
                )
    for r_s in dados.get("rampas", []):
        if r_s.get("ativo", True):
            mr = mesp.calcular_metricas_rampa(r_s)
            if not mr["conforme"]:
                add_alerta(
                    "🔴 Crítico", "Acessibilidade (NBR 9050)", r_s["id"], "Externo",
                    f"Rampa {r_s['id']} com inclinação {mr['inclinacao_pct']:.2f}% ou largura {mr['largura_m']:.2f}m fora da NBR 9050.",
                    "Ajuste inclinação <= 8,33% e largura livre >= 1,20 m.",
                    float(r_s["cx"]), float(r_s["cy"]),
                )

    # 7. Validação Legal (TO/CA/TP e Iluminação/Ventilação)
    res_leg = mleg.analisar_projeto_legal(dados, cfg_global)
    for ind in res_leg["indices"]:
        if "🔴" in str(ind["Status"]):
            add_alerta("🔴 Crítico", "Projeto Legal", ind["Parâmetro Urbanístico"], "Geral", f"{ind['Parâmetro Urbanístico']}: projetado {ind['Projetado']} vs exigido {ind['Exigido']}.", "Ajuste área construída, permeável ou afastamentos na aba Projeto Legal.")
    for va in res_leg["validacao_ambientes"]:
        if "🔴" in str(va["Status Código Obras"]):
            amb_o = next((a for a in dados.get("ambientes", []) if a["nome"] == va["Ambiente"]), None)
            add_alerta(
                "🟠 Alerta", "Código de Obras", va["Ambiente"], va["Ambiente"],
                f"Vão de iluminação/ventilação ({va['Ilum. Proj (m²)']} m²) abaixo do mínimo legal ({va['Ilum. Mín (m²)']} m²).",
                "Amplie a esquadria externa do ambiente ou adote ventilação mecânica quando permitido.",
                float(amb_o["cx"]) if amb_o else None, float(amb_o["cy"]) if amb_o else None,
            )

    n_crit = sum(1 for a in alertas if "🔴" in a["Severidade"])
    n_alrt = sum(1 for a in alertas if "🟠" in a["Severidade"])
    n_info = sum(1 for a in alertas if "🔵" in a["Severidade"])
    score = max(0, min(100, 100 - n_crit * 12 - n_alrt * 4 - n_info * 1))

    return {
        "score": score,
        "n_criticos": n_crit,
        "n_alertas": n_alrt,
        "n_infos": n_info,
        "alertas": alertas,
    }


def criar_mapa_alertas_qa_plotly(dados: dict, res_qa: dict) -> go.Figure:
    fig = go.Figure()
    wx, wy = [], []
    for w in dados.get("paredes", []):
        wx.extend([w["x1"], w["x2"], None])
        wy.extend([w["y1"], w["y2"], None])
    if wx:
        fig.add_trace(go.Scatter(x=wx, y=wy, mode="lines", line=dict(color="#64748b", width=1.6), name="Paredes", hoverinfo="skip"))

    for sev_key, cor_s, simb in (("🔴", "#ef4444", "x"), ("🟠", "#f59e0b", "triangle-up"), ("🔵", "#38bdf8", "circle")):
        pts = [a for a in res_qa["alertas"] if sev_key in a["Severidade"] and a.get("x") is not None]
        if pts:
            fig.add_trace(go.Scatter(
                x=[p["x"] for p in pts], y=[p["y"] for p in pts],
                mode="markers",
                marker=dict(size=12, color=cor_s, symbol=simb, line=dict(color="#ffffff", width=1.2)),
                hovertext=[f"<b>{p['Severidade']} {p['Disciplina']}</b><br>{p['Elemento']}<br>{p['Ocorrência']}" for p in pts],
                hoverinfo="text",
                name=f"{sev_key} ({len(pts)})",
            ))

    fig.update_layout(
        title=dict(text=f"<b>🛡️ Mapa Espacial de Auditoria QA BIM (Score: {res_qa['score']}/100)</b>", x=0.5, font=dict(color="#f8fafc")),
        plot_bgcolor="#0b1220", paper_bgcolor="#0f172a", font=dict(color="#f8fafc"),
        xaxis=dict(scaleanchor="y", scaleratio=1, gridcolor="#1e293b", title="X (m)"),
        yaxis=dict(gridcolor="#1e293b", title="Y (m)"),
        margin=dict(l=12, r=12, t=42, b=12), height=440,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, x=0),
    )
    return fig


# ==============================================================================
# CONTROLE DE REVISÕES (R00, R01, R02...) + DIFF AUTOMÁTICO
# ==============================================================================

def _extrair_metricas_snapshot(dados: dict, cfg_global: dict) -> dict:
    return {
        "ambientes": len(dados.get("ambientes", [])),
        "area_util_m2": round(sum(float(a.get("area", 0.0)) for a in dados.get("ambientes", [])), 2),
        "portas": sum(1 for e in dados.get("esquadrias", []) if e.get("ativa", True) and e.get("tipo") == "Porta"),
        "janelas": sum(1 for e in dados.get("esquadrias", []) if e.get("ativa", True) and e.get("tipo") == "Janela"),
        "moveis": sum(1 for m in dados.get("moveis", []) if m.get("ativo", True)),
        "humanizacao": sum(1 for h in dados.get("humanizacao", []) if h.get("ativo", True)),
        "marmoraria": sum(1 for m in dados.get("marmoraria", []) if m.get("ativo", True)),
        "iluminacao": sum(1 for i in dados.get("iluminacao", []) if i.get("ativo", True)),
        "eletrica": sum(1 for e in dados.get("eletrica", []) if e.get("ativa", True)),
        "hidraulica": sum(1 for h in dados.get("hidro_pontos", []) if h.get("ativo", True)),
        "hvac": sum(1 for h in dados.get("hvac", []) if h.get("ativo", True)),
        "escadas_rampas_pisc": sum(1 for x in (dados.get("escadas", []) + dados.get("rampas", []) + dados.get("piscinas", [])) if x.get("ativo", True)),
        "pavimentos": len(dados.get("pavimentos", [])) or 1,
    }


def registrar_nova_revisao(dados: dict, cfg_global: dict, justificativa: str, autor: str = "", fase: str = "") -> dict:
    dados.setdefault("revisoes", [])
    esc = ecfg.normalizar_cfg_escritorio(cfg_global)
    num = len(dados["revisoes"])
    cod = f"R{num:02d}"
    mets = _extrair_metricas_snapshot(dados, cfg_global)
    qa = executar_auditoria_qa_bim(dados, cfg_global)
    sig = hashlib.sha1(json.dumps(mets, sort_keys=True).encode("utf-8")).hexdigest()[:8].upper()

    rev = {
        "codigo": cod,
        "data": datetime.now().strftime("%d/%m/%Y %H:%M"),
        "autor": str(autor or esc.get("responsavel") or "Equipe Técnica"),
        "fase": str(fase or esc.get("fase_projeto") or "Projeto Executivo"),
        "justificativa": str(justificativa or "Emissão de revisão").strip(),
        "score_qa": int(qa["score"]),
        "criticos_qa": int(qa["n_criticos"]),
        "hash": sig,
        "metricas": mets,
    }
    dados["revisoes"].append(rev)
    esc["revisao_atual"] = cod
    ecfg.normalizar_cfg_escritorio(cfg_global)
    return rev


def comparar_revisoes(rev_a: dict, rev_b: dict) -> list[dict]:
    ma = rev_a.get("metricas") or {}
    mb = rev_b.get("metricas") or {}
    labels = {
        "pavimentos": "Pavimentos", "ambientes": "Ambientes", "area_util_m2": "Área Útil (m²)",
        "portas": "Portas Ativas", "janelas": "Janelas Ativas", "moveis": "Marcenaria / Móveis",
        "humanizacao": "Blocos Humanização", "marmoraria": "Peças Marmoraria",
        "iluminacao": "Pontos Iluminação", "eletrica": "Caixas Elétricas",
        "hidraulica": "Pontos Hidráulicos", "hvac": "Aparelhos AC (HVAC)",
        "escadas_rampas_pisc": "Escadas / Rampas / Piscinas",
    }
    out = []
    for k, lbl in labels.items():
        va, vb = ma.get(k, 0), mb.get(k, 0)
        delta = round(float(vb) - float(va), 2)
        out.append({
            "Indicador": lbl,
            f"{rev_a['codigo']}": va,
            f"{rev_b['codigo']}": vb,
            "Diferença (Δ)": f"{delta:+.2f}" if isinstance(va, float) or isinstance(vb, float) else f"{int(delta):+d}",
        })
    return out
