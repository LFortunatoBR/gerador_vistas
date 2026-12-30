"""
Motor Completo de Terraplanagem (Volumes de Corte, Aterro, Compensação Interna,
Empolamento, Compactação, Bota-Fora vs. Compra de Terra e Orçamento Logístico):
- Integra automaticamente `dados["terreno_platos"]`, `dados["piscinas"]` e escavação de fundações;
- Suporta Malha Topográfica Editável (Cotas Naturais em N×M pontos × Cota de Projeto) com cálculo
  por prismas retangulares (método das alturas ponderadas);
- Calcula empolamento (corte -> solto para bota-fora) e fator de compactação (aterro -> solto para compra),
  apresentando a diferença final exata (m³ e R$) para compra de aterro ou bota-fora + viagens de caminhão;
- Gera Mapa de Calor 2D de Corte/Aterro e Perfil Longitudinal do Terreno em Plotly.
"""

import math
import numpy as np
import plotly.graph_objects as go

from catalogos import catalogo_estrutural as cest
from motores import motor_elementos_especiais as mesp


def garantir_cfg_terraplanagem(cfg_global: dict) -> dict:
    tp = cfg_global.setdefault("terraplanagem", {})
    tp.setdefault("solo_terraplanagem", list(cest.CATALOGO_SOLOS.keys())[1])
    tp.setdefault("empolamento_pct", 25.0)
    tp.setdefault("compactacao_pct", 15.0)
    tp.setdefault("capacidade_caminhao_m3", 12.0)
    tp.setdefault("incluir_piscinas", True)
    tp.setdefault("incluir_fundacoes", True)
    tp.setdefault("vol_escavacao_fundacao_extra_m3", 0.0)
    # Custos unitários de referência (R$/m³) — 100% editáveis!
    tp.setdefault("custo_corte_m3", 28.0)
    tp.setdefault("custo_espalhamento_comp_m3", 32.0)
    tp.setdefault("custo_bota_fora_m3", 65.0)      # transporte + taxa de descarte licenciado
    tp.setdefault("custo_compra_aterro_m3", 85.0)  # terra boa posta em obra
    # Malha topográfica (opcional)
    tp.setdefault("usar_malha_topografica", False)
    tp.setdefault("malha_larg_x_m", 15.0)
    tp.setdefault("malha_comp_y_m", 30.0)
    tp.setdefault("malha_cota_projeto_m", 0.00)
    tp.setdefault("malha_cotas_naturais", [
        [-0.35, -0.25, -0.15, -0.10],
        [-0.20, -0.10,  0.05,  0.15],
        [ 0.00,  0.15,  0.30,  0.40],
        [ 0.15,  0.30,  0.45,  0.60],
    ])
    return tp


def calcular_volumes_malha_topografica(tp: dict) -> dict:
    """Calcula corte e aterro célula a célula sobre uma malha topográfica N×M pelo método dos prismas."""
    grid = np.array(tp.get("malha_cotas_naturais") or [[0.0, 0.0], [0.0, 0.0]], dtype=float)
    if grid.ndim != 2 or grid.shape[0] < 2 or grid.shape[1] < 2:
        grid = np.zeros((2, 2), dtype=float)
    ny, nx = grid.shape
    lx = max(1.0, float(tp.get("malha_larg_x_m", 15.0)))
    ly = max(1.0, float(tp.get("malha_comp_y_m", 30.0)))
    z_proj = float(tp.get("malha_cota_projeto_m", 0.0))

    dx = lx / (nx - 1)
    dy = ly / (ny - 1)
    area_cel = dx * dy

    # Subdivide cada célula em sub-malha 5x5 bilinear para capturar exatamente a linha de passagem (corte=0)!
    corte_m3 = 0.0
    aterro_m3 = 0.0
    dz_grid = grid - z_proj  # >0 = terreno mais alto que projeto -> CORTE; <0 = terreno mais baixo -> ATERRO

    for j in range(ny - 1):
        for i in range(nx - 1):
            z00, z10 = dz_grid[j, i], dz_grid[j, i + 1]
            z01, z11 = dz_grid[j + 1, i], dz_grid[j + 1, i + 1]
            sub_a = area_cel / 25.0
            for sy in range(5):
                v = (sy + 0.5) / 5.0
                for sx in range(5):
                    u = (sx + 0.5) / 5.0
                    dz_p = (1 - u) * (1 - v) * z00 + u * (1 - v) * z10 + (1 - u) * v * z01 + u * v * z11
                    if dz_p > 0:
                        corte_m3 += dz_p * sub_a
                    else:
                        aterro_m3 += (-dz_p) * sub_a

    return {
        "corte_m3": round(corte_m3, 2),
        "aterro_m3": round(aterro_m3, 2),
        "area_m2": round(lx * ly, 2),
        "dz_grid": dz_grid,
        "xs": np.linspace(0.0, lx, nx),
        "ys": np.linspace(0.0, ly, ny),
    }


def calcular_balanco_terraplanagem(dados: dict, cfg_global: dict) -> dict:
    """
    Calcula o balanço completo de terraplanagem (corte, aterro, compensação interna,
    bota-fora empolado ou compra de aterro solto, viagens de caminhão e custos totais R$).
    """
    tp = garantir_cfg_terraplanagem(cfg_global)
    emp = max(0.0, float(tp.get("empolamento_pct", 25.0))) / 100.0
    comp = max(0.0, float(tp.get("compactacao_pct", 15.0))) / 100.0
    cap_cam = max(4.0, float(tp.get("capacidade_caminhao_m3", 12.0)))

    linhas = []
    corte_tot = 0.0
    aterro_tot = 0.0

    # 1. Platôs de Terreno (`dados["terreno_platos"]`)
    for i, t_raw in enumerate(dados.get("terreno_platos") or [], start=1):
        t = mesp.normalizar_plato_terreno(dict(t_raw), idx=i)
        if not t["ativo"]:
            continue
        area = t["largura_m"] * t["comprimento_m"]
        dz = t["z_natural"] - t["z_projeto"]  # >0 = corte, <0 = aterro
        vol = abs(dz) * area
        if dz > 0:
            corte_tot += vol
            op = "Corte (Escavação)"
        elif dz < 0:
            aterro_tot += vol
            op = "Aterro Compactado"
        else:
            op = "Em Nível"
        linhas.append({
            "Origem": t["id"], "Descrição": t["nome"], "Área (m²)": round(area, 2),
            "Z Natural (m)": t["z_natural"], "Z Projeto (m)": t["z_projeto"],
            "Operação": op, "Corte (m³)": round(vol if dz > 0 else 0.0, 2), "Aterro (m³)": round(vol if dz < 0 else 0.0, 2),
        })

    # 2. Malha Topográfica (quando ativada)
    malha_res = calcular_volumes_malha_topografica(tp)
    if bool(tp.get("usar_malha_topografica", False)):
        corte_tot += malha_res["corte_m3"]
        aterro_tot += malha_res["aterro_m3"]
        linhas.append({
            "Origem": "MALHA", "Descrição": f"Malha Topográfica ({tp['malha_larg_x_m']:.0f}×{tp['malha_comp_y_m']:.0f}m)",
            "Área (m²)": malha_res["area_m2"], "Z Natural (m)": "-", "Z Projeto (m)": tp["malha_cota_projeto_m"],
            "Operação": "Corte + Aterro (Malha)", "Corte (m³)": malha_res["corte_m3"], "Aterro (m³)": malha_res["aterro_m3"],
        })

    # 3. Escavação de Piscinas
    if bool(tp.get("incluir_piscinas", True)):
        for i, p_raw in enumerate(dados.get("piscinas") or [], start=1):
            p = mesp.normalizar_piscina(dict(p_raw), idx=i)
            if not p["ativo"]:
                continue
            mp = mesp.calcular_metricas_piscina(p)
            v_esc = round(mp["volume_m3"] * 1.18, 2)
            corte_tot += v_esc
            linhas.append({
                "Origem": p["id"], "Descrição": f"Escavação {p['nome']}", "Área (m²)": mp["area_espelho_m2"],
                "Z Natural (m)": p["z_borda"], "Z Projeto (m)": round(p["z_borda"] - p["profundidade_m"], 2),
                "Operação": "Corte (Piscina)", "Corte (m³)": v_esc, "Aterro (m³)": 0.0,
            })

    # 4. Escavação de Fundações / Baldrames (integrado ao módulo Fundação & Estrutura!)
    if bool(tp.get("incluir_fundacoes", True)):
        v_fund_est = float(tp.get("vol_escavacao_fundacao_extra_m3", 0.0))
        if v_fund_est <= 0.01:
            n_pil = max(4, len(dados.get("pilares") or []))
            comp_par = sum(math.hypot(float(w["x2"]) - float(w["x1"]), float(w["y2"]) - float(w["y1"])) for w in (dados.get("paredes") or [])) * 0.5
            v_fund_est = round(n_pil * 1.25 + comp_par * 0.25 * 0.45, 2)
        if v_fund_est > 0.1:
            corte_tot += v_fund_est
            linhas.append({
                "Origem": "FUND", "Descrição": "Escavação de Sapatas/Blocos e Vigas Baldrames", "Área (m²)": "-",
                "Z Natural (m)": "-", "Z Projeto (m)": "-",
                "Operação": "Corte (Fundações)", "Corte (m³)": round(v_fund_est, 2), "Aterro (m³)": 0.0,
            })

    # ==========================================================================
    # BALANÇO DE MASSAS (GEOMÉTRICO × COMPACTADO × EMPOLADO)
    # 1 m³ de corte no banco rende (1 - comp) m³ de aterro compactado se for reaproveitável!
    # ==========================================================================
    rendimento_comp = max(0.50, 1.0 - comp)
    aterro_necessario_banco = aterro_tot / rendimento_comp  # m³ de corte natural necessários para gerar `aterro_tot` compactado
    vol_reaproveitado_banco = min(corte_tot, aterro_necessario_banco)
    vol_reaproveitado_comp = vol_reaproveitado_banco * rendimento_comp

    sobra_corte_banco = max(0.0, corte_tot - vol_reaproveitado_banco)
    falta_aterro_comp = max(0.0, aterro_tot - vol_reaproveitado_comp)

    bota_fora_empolado_m3 = sobra_corte_banco * (1.0 + emp)
    compra_aterro_solto_m3 = (falta_aterro_comp / rendimento_comp) * (1.0 + emp)

    caminhoes_bota_fora = int(math.ceil(bota_fora_empolado_m3 / cap_cam)) if bota_fora_empolado_m3 > 0.2 else 0
    caminhoes_compra = int(math.ceil(compra_aterro_solto_m3 / cap_cam)) if compra_aterro_solto_m3 > 0.2 else 0

    # Custos Estimados (R$)
    c_corte = corte_tot * float(tp.get("custo_corte_m3", 28.0))
    c_comp = aterro_tot * float(tp.get("custo_espalhamento_comp_m3", 32.0))
    c_bf = bota_fora_empolado_m3 * float(tp.get("custo_bota_fora_m3", 65.0))
    c_compra = compra_aterro_solto_m3 * float(tp.get("custo_compra_aterro_m3", 85.0))
    c_total = c_corte + c_comp + c_bf + c_compra

    if sobra_corte_banco > 0.2:
        veredicto = f"🚛 EXCESSO DE CORTE — Necessário Bota-Fora de {bota_fora_empolado_m3:.1f} m³ solto ({caminhoes_bota_fora} viagens de {cap_cam:.0f} m³)"
    elif falta_aterro_comp > 0.2:
        veredicto = f"📥 DÉFICIT DE TERRA — Necessária Compra de Aterro de {compra_aterro_solto_m3:.1f} m³ solto ({caminhoes_compra} viagens de {cap_cam:.0f} m³)"
    else:
        veredicto = "⚖️ COMPENSAÇÃO EQUILIBRADA — Corte e aterro se compensam integralmente na obra!"

    return {
        "corte_banco_m3": round(corte_tot, 2),
        "aterro_compactado_m3": round(aterro_tot, 2),
        "reaproveitamento_m3": round(vol_reaproveitado_comp, 2),
        "saldo_geometrico_m3": round(corte_tot - aterro_tot, 2),
        "bota_fora_empolado_m3": round(bota_fora_empolado_m3, 2),
        "compra_aterro_solto_m3": round(compra_aterro_solto_m3, 2),
        "caminhoes_bota_fora": caminhoes_bota_fora,
        "caminhoes_compra": caminhoes_compra,
        "custo_corte_rs": round(c_corte, 2),
        "custo_compactacao_rs": round(c_comp, 2),
        "custo_bota_fora_rs": round(c_bf, 2),
        "custo_compra_aterro_rs": round(c_compra, 2),
        "custo_total_rs": round(c_total, 2),
        "veredicto": veredicto,
        "linhas": linhas,
        "malha": malha_res,
    }


def criar_figuras_terraplanagem_plotly(balanco: dict, tp: dict) -> tuple[go.Figure, go.Figure]:
    """Retorna `(fig_mapa_calor_corte_aterro, fig_perfil_longitudinal)`."""
    mr = balanco["malha"]
    dz = mr["dz_grid"]
    xs, ys = mr["xs"], mr["ys"]

    fig_hm = go.Figure(data=go.Heatmap(
        z=dz, x=xs, y=ys,
        colorscale=[[0.0, "#2563eb"], [0.5, "#f8fafc"], [1.0, "#dc2626"]],
        zmid=0.0,
        colorbar=dict(title="ΔZ (m)<br>+Corte / -Aterro"),
    ))
    fig_hm.update_layout(
        title="🗺️ Mapa de Corte (+Vermelho) × Aterro (-Azul) na Malha Topográfica",
        xaxis_title="Largura X (m)", yaxis_title="Comprimento Y (m)",
        plot_bgcolor="#0b1220", paper_bgcolor="#0f172a", font=dict(color="#f8fafc"),
        height=370, margin=dict(l=20, r=20, t=42, b=30),
    )

    # Perfil longitudinal ao longo do eixo central Y
    mid_col = dz.shape[1] // 2
    z_proj = float(tp.get("malha_cota_projeto_m", 0.0))
    z_nat_prof = dz[:, mid_col] + z_proj
    fig_pf = go.Figure()
    fig_pf.add_trace(go.Scatter(x=ys, y=z_nat_prof, mode="lines+markers", line=dict(color="#f59e0b", width=2.5), name="Terreno Natural (Z)"))
    fig_pf.add_trace(go.Scatter(x=ys, y=[z_proj] * len(ys), mode="lines", line=dict(color="#38bdf8", width=2.2, dash="dash"), fill="tonexty", fillcolor="rgba(56,189,248,0.16)", name=f"Platô Projeto (Z={z_proj:+.2f}m)"))
    fig_pf.update_layout(
        title="✂️ Perfil Longitudinal do Terreno (Natural × Projeto)",
        xaxis_title="Eixo Y (m)", yaxis_title="Cota Z (m)",
        plot_bgcolor="#0b1220", paper_bgcolor="#0f172a", font=dict(color="#f8fafc"),
        height=370, margin=dict(l=20, r=20, t=42, b=30),
        legend=dict(orientation="h", yanchor="bottom", y=1.01, x=0),
    )
    return fig_hm, fig_pf


def etapa_terraplanagem_existe(dados: dict, cfg_global: dict | None = None) -> bool:
    """
    Retorna True SE E SOMENTE SE a etapa de Terraplanagem existir neste projeto:
    - Há ao menos um platô ativo com diferença de cota (corte/aterro) em `dados['terreno_platos']`, OU
    - A Malha Topográfica foi ativada (`usar_malha_topografica=True`), OU
    - Há piscinas ativas com escavação habilitada, OU
    - O usuário ativou explicitamente `cfg['terraplanagem']['etapa_ativa'] = True`.
    """
    cfg_g = cfg_global or {}
    tp = cfg_g.get("terraplanagem") or {}
    if "etapa_ativa" in tp:
        return bool(tp["etapa_ativa"])
    platos_at = [
        t for t in ((dados or {}).get("terreno_platos") or [])
        if isinstance(t, dict) and t.get("ativo", True) and abs(float(t.get("z_projeto", 0.0)) - float(t.get("z_natural", 0.0))) > 0.005
    ]
    if platos_at:
        return True
    if bool(tp.get("usar_malha_topografica", False)):
        return True
    pisc_at = [p for p in ((dados or {}).get("piscinas") or []) if isinstance(p, dict) and p.get("ativo", True)]
    if pisc_at and bool(tp.get("incluir_piscinas", True)):
        return True
    return False


def exportar_terraplanagem_dxf(dados: dict, cfg_global: dict, balanco: dict | None = None) -> bytes:
    """
    Exporta a Planta de Terraplanagem (Platôs de Corte/Aterro + Malha Topográfica com ΔZ),
    Perfil Longitudinal (Natural × Projeto) e Quadro de Balanço de Massas em `.DXF` 1:1.
    """
    import io
    try:
        import ezdxf
    except Exception:
        return b""

    tp = garantir_cfg_terraplanagem(cfg_global)
    bal = balanco if balanco is not None else calcular_balanco_terraplanagem(dados, cfg_global)

    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    if "DASHED" not in doc.linetypes:
        try:
            doc.linetypes.add("DASHED", pattern=[0.20, 0.12, -0.08], description="Tracejado")
        except Exception:
            pass

    for ly, cor, lw in (
        ("TER_PAREDES_REF", 8, 13),
        ("TER_CORTE", 1, 25),
        ("TER_ATERRO", 5, 25),
        ("TER_MALHA_TOPO", 9, 13),
        ("TER_PERFIL_NATURAL", 30, 25),
        ("TER_PERFIL_PROJETO", 4, 25),
        ("TER_TEXTOS", 2, 18),
        ("TER_QUADRO", 7, 18),
    ):
        if ly not in doc.layers:
            doc.layers.add(ly, color=cor, lineweight=lw)

    # 1. Paredes de referência
    for w in dados.get("paredes") or []:
        msp.add_line((float(w["x1"]), float(w["y1"])), (float(w["x2"]), float(w["y2"])), dxfattribs={"layer": "TER_PAREDES_REF"})

    max_x_ref = float((dados.get("bounds_gerais") or [0, 0, 12, 10])[2])
    max_y_ref = float((dados.get("bounds_gerais") or [0, 0, 12, 10])[3])

    # 2. Platôs de Corte / Aterro com hachura diferenciada
    for i, t_raw in enumerate(dados.get("terreno_platos") or [], start=1):
        t = mesp.normalizar_plato_terreno(dict(t_raw), idx=i)
        if not t["ativo"]:
            continue
        hw, hl = t["largura_m"] * 0.5, t["comprimento_m"] * 0.5
        pts = [mesp._tf_pt(t["cx"], t["cy"], t["rotacao_graus"], px, py) for px, py in ((-hw, -hl), (hw, -hl), (hw, hl), (-hw, hl), (-hw, -hl))]
        dz = t["z_natural"] - t["z_projeto"]
        eh_corte = dz > 0
        ly_p = "TER_CORTE" if eh_corte else "TER_ATERRO"
        msp.add_lwpolyline(pts, dxfattribs={"layer": ly_p})
        try:
            ht = msp.add_hatch(dxfattribs={"layer": ly_p})
            ht.set_pattern_fill("ANSI31" if eh_corte else "ANSI32", scale=0.40)
            ht.paths.add_polyline_path(pts[:-1], is_closed=True)
        except Exception:
            pass
        msp.add_text(
            f"{t['id']} {t['nome']} ({'CORTE' if eh_corte else 'ATERRO'} {abs(dz):.2f}m)",
            dxfattribs={"layer": "TER_TEXTOS", "height": 0.16, "insert": (t["cx"] - 1.5, t["cy"])},
        )
        max_x_ref = max(max_x_ref, max(p[0] for p in pts))
        max_y_ref = max(max_y_ref, max(p[1] for p in pts))

    # 3. Malha Topográfica (se ativa)
    if bool(tp.get("usar_malha_topografica", False)):
        mr = bal["malha"]
        xs, ys, dz_g = mr["xs"], mr["ys"], mr["dz_grid"]
        for xv in xs:
            msp.add_line((float(xv), float(ys[0])), (float(xv), float(ys[-1])), dxfattribs={"layer": "TER_MALHA_TOPO"})
        for yv in ys:
            msp.add_line((float(xs[0]), float(yv)), (float(xs[-1]), float(yv)), dxfattribs={"layer": "TER_MALHA_TOPO"})
        for j, yv in enumerate(ys):
            for i, xv in enumerate(xs):
                dv = float(dz_g[j, i])
                msp.add_text(f"{dv:+.2f}", dxfattribs={"layer": "TER_CORTE" if dv > 0 else "TER_ATERRO", "height": 0.14, "insert": (float(xv) + 0.08, float(yv) + 0.08)})
        max_x_ref = max(max_x_ref, float(xs[-1]))
        max_y_ref = max(max_y_ref, float(ys[-1]))

    # 4. Perfil Longitudinal ao lado da planta
    ox_p = max_x_ref + 3.0
    oy_p = 1.0
    mr = bal["malha"]
    ys_p = mr["ys"]
    mid_c = mr["dz_grid"].shape[1] // 2
    z_proj = float(tp.get("malha_cota_projeto_m", 0.0))
    pts_nat = [(ox_p + float(y), oy_p + float(mr["dz_grid"][j, mid_c] + z_proj) * 2.0) for j, y in enumerate(ys_p)]
    pts_prj = [(ox_p + float(ys_p[0]), oy_p + z_proj * 2.0), (ox_p + float(ys_p[-1]), oy_p + z_proj * 2.0)]
    if len(pts_nat) >= 2:
        msp.add_lwpolyline(pts_nat, dxfattribs={"layer": "TER_PERFIL_NATURAL"})
        att_pr = {"layer": "TER_PERFIL_PROJETO"}
        if "DASHED" in doc.linetypes:
            att_pr["linetype"] = "DASHED"
        msp.add_lwpolyline(pts_prj, dxfattribs=att_pr)
        msp.add_text("PERFIL LONGITUDINAL (EXAGERO VERTICAL 2x)", dxfattribs={"layer": "TER_QUADRO", "height": 0.20, "insert": (ox_p, oy_p + 2.8)})

    # 5. Quadro de Balanço de Massas
    yq = max(max_y_ref, oy_p + 6.0)
    linhas_b = [
        "BALANCO DE MASSAS — TERRAPLANAGEM",
        f"Volume Total Corte (Banco): {bal['corte_banco_m3']:.2f} m3",
        f"Volume Total Aterro (Compactado): {bal['aterro_compactado_m3']:.2f} m3",
        f"Compensacao Interna: {bal['reaproveitamento_m3']:.2f} m3",
        f"Bota-Fora Empolado (+{tp['empolamento_pct']:.0f}%): {bal['bota_fora_empolado_m3']:.2f} m3 ({bal['caminhoes_bota_fora']} viagens)",
        f"Compra Aterro Solto: {bal['compra_aterro_solto_m3']:.2f} m3 ({bal['caminhoes_compra']} viagens)",
        f"Custo Total Estimado: R$ {bal['custo_total_rs']:.2f}",
    ]
    for idx_b, lb in enumerate(linhas_b):
        msp.add_text(lb, dxfattribs={"layer": "TER_QUADRO", "height": 0.20 if idx_b == 0 else 0.14, "insert": (ox_p, yq - idx_b * 0.32)})

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")
