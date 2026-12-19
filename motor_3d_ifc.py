import io
import math
import uuid
import ezdxf
import numpy as np
import plotly.graph_objects as go


def _prisma_retangular_orientado(p1, p2, espessura: float, z0: float, z1: float) -> tuple[list[tuple], list[tuple]]:
    """
    Gera exatamente 8 vértices e 6 faces quadriláteras (vértices mínimos, sem subdivisões).
    """
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    L = math.hypot(dx, dy)
    if L < 1e-5 or z1 <= z0:
        return [], []
    nx, ny = -dy / L * (espessura / 2.0), dx / L * (espessura / 2.0)

    v = [
        (p1[0] - nx, p1[1] - ny, z0),  # 0
        (p2[0] - nx, p2[1] - ny, z0),  # 1
        (p2[0] + nx, p2[1] + ny, z0),  # 2
        (p1[0] + nx, p1[1] + ny, z0),  # 3
        (p1[0] - nx, p1[1] - ny, z1),  # 4
        (p2[0] - nx, p2[1] - ny, z1),  # 5
        (p2[0] + nx, p2[1] + ny, z1),  # 6
        (p1[0] + nx, p1[1] + ny, z1),  # 7
    ]
    quads = [
        (0, 3, 2, 1),  # base
        (4, 5, 6, 7),  # topo
        (0, 1, 5, 4),  # face frontal
        (2, 3, 7, 6),  # face posterior
        (1, 2, 6, 5),  # lateral fim
        (3, 0, 4, 7),  # lateral início
    ]
    return v, quads


def _prisma_eixo_alinhado(xmin, ymin, xmax, ymax, z0, z1):
    if xmax <= xmin or ymax <= ymin or z1 <= z0:
        return [], []
    v = [
        (xmin, ymin, z0),
        (xmax, ymin, z0),
        (xmax, ymax, z0),
        (xmin, ymax, z0),
        (xmin, ymin, z1),
        (xmax, ymin, z1),
        (xmax, ymax, z1),
        (xmin, ymax, z1),
    ]
    quads = [
        (0, 3, 2, 1),
        (4, 5, 6, 7),
        (0, 1, 5, 4),
        (2, 3, 7, 6),
        (1, 2, 6, 5),
        (3, 0, 4, 7),
    ]
    return v, quads


def _poligono_extrusao_quads(coords_2d: list[tuple[float, float]], z0: float, z1: float):
    """Extruda um polígono 2D em prismas limpos (tampa inferior, superior e laterais)."""
    pts = list(coords_2d)
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts = pts[:-1]
    n = len(pts)
    if n < 3 or z1 <= z0:
        return [], []
    verts = [(x, y, z0) for x, y in pts] + [(x, y, z1) for x, y in pts]
    quads = []
    # Laterais (quads de 4 vértices)
    for i in range(n):
        j = (i + 1) % n
        quads.append((i, j, n + j, n + i))
    # Tampas em leque triangular (compatível com DXF 3DFACE e Plotly)
    for i in range(1, n - 1):
        quads.append((0, i + 1, i, i))
        quads.append((n, n + i, n + i + 1, n + i + 1))
    return verts, quads


def gerar_geometria_telhado(bounds: list[float], cfg_telhado: dict, z_base_telhado: float) -> dict:
    """
    Gera faces de telhado (1 água, 2 águas X/Y, 4 águas) respeitando inclinação (%) ou altura da cumeeira.
    """
    tipo_geom = cfg_telhado.get("tipo_geometria", "2 Águas (Cumeeira X)")
    if tipo_geom == "Sem Telhado":
        return {"faces": [], "tipo_telha": cfg_telhado.get("tipo_telha", "Telha Colonial"), "z_cumeeira": z_base_telhado}

    minx, miny, maxx, maxy = bounds
    beiral = float(cfg_telhado.get("beiral", 0.60))
    x0, y0, x1, y1 = minx - beiral, miny - beiral, maxx + beiral, maxy + beiral
    lx, ly = x1 - x0, y1 - y0
    xm, ym = 0.5 * (x0 + x1), 0.5 * (y0 + y1)

    modo_altura = cfg_telhado.get("modo_altura", "Por Inclinação (%)")
    incl_pct = float(cfg_telhado.get("inclinacao_pct", 30.0))
    h_cumeeira_user = float(cfg_telhado.get("altura_cumeeira", 1.20))

    if modo_altura == "Por Inclinação (%)":
        if tipo_geom == "1 Água":
            h_cum = ly * (incl_pct / 100.0)
        elif tipo_geom == "2 Águas (Cumeeira X)":
            h_cum = (ly / 2.0) * (incl_pct / 100.0)
        elif tipo_geom == "2 Águas (Cumeeira Y)":
            h_cum = (lx / 2.0) * (incl_pct / 100.0)
        else:
            h_cum = (min(lx, ly) / 2.0) * (incl_pct / 100.0)
    else:
        h_cum = h_cumeeira_user

    z0 = z_base_telhado
    zc = z_base_telhado + h_cum
    faces = []  # lista de listas de pontos 3D (3 ou 4 pontos)

    if tipo_geom == "1 Água":
        faces.append([(x0, y0, z0), (x1, y0, z0), (x1, y1, zc), (x0, y1, zc)])
    elif tipo_geom == "2 Águas (Cumeeira X)":
        faces.append([(x0, y0, z0), (x1, y0, z0), (x1, ym, zc), (x0, ym, zc)])
        faces.append([(x1, y1, z0), (x0, y1, z0), (x0, ym, zc), (x1, ym, zc)])
        # Oitões triangulares
        faces.append([(x0, y0, z0), (x0, y1, z0), (x0, ym, zc)])
        faces.append([(x1, y1, z0), (x1, y0, z0), (x1, ym, zc)])
    elif tipo_geom == "2 Águas (Cumeeira Y)":
        faces.append([(x0, y0, z0), (xm, y0, zc), (xm, y1, zc), (x0, y1, z0)])
        faces.append([(x1, y1, z0), (xm, y1, zc), (xm, y0, zc), (x1, y0, z0)])
        faces.append([(x0, y0, z0), (x1, y0, z0), (xm, y0, zc)])
        faces.append([(x1, y1, z0), (x0, y1, z0), (xm, y1, zc)])
    else:  # 4 Águas
        if lx >= ly:
            d = ly / 2.0
            rx0, rx1 = x0 + d, x1 - d
            faces.append([(x0, y0, z0), (x1, y0, z0), (rx1, ym, zc), (rx0, ym, zc)])
            faces.append([(x1, y1, z0), (x0, y1, z0), (rx0, ym, zc), (rx1, ym, zc)])
            faces.append([(x0, y1, z0), (x0, y0, z0), (rx0, ym, zc)])
            faces.append([(x1, y0, z0), (x1, y1, z0), (rx1, ym, zc)])
        else:
            d = lx / 2.0
            ry0, ry1 = y0 + d, y1 - d
            faces.append([(x0, y0, z0), (xm, ry0, zc), (xm, ry1, zc), (x0, y1, z0)])
            faces.append([(x1, y1, z0), (xm, ry1, zc), (xm, ry0, zc), (x1, y0, z0)])
            faces.append([(x0, y0, z0), (x1, y0, z0), (xm, ry0, zc)])
            faces.append([(x1, y1, z0), (x0, y1, z0), (xm, ry1, zc)])

    return {
        "faces": faces,
        "tipo_telha": cfg_telhado.get("tipo_telha", "Telha Colonial"),
        "tipo_geometria": tipo_geom,
        "z_base": z0,
        "z_cumeeira": round(zc, 3),
        "h_cumeeira": round(h_cum, 3),
        "bounds_telhado": [x0, y0, x1, y1],
    }


def construir_modelo_3d(dados: dict, cfg_global: dict) -> dict:
    """
    Constrói toda a geometria 3D com mínimo de vértices:
    - Paredes particionadas exatamente nos vãos das esquadrias (pilares laterais + peitoril + verga)
    - Esquadrias (portas + soleiras + janelas)
    - Lajes inferior e superior, Forro de gesso (1,5 cm) por ambiente
    - Pilares, Vigas, Caixas Elétricas 4x2/4x4 e Telhado
    """
    z_piso_base = float(cfg_global.get("nivel_piso_base", 0.0))
    esp_laje_piso = float(cfg_global.get("espessura_laje_piso", 0.12))
    z_laje_sup = float(cfg_global.get("nivel_laje_sup", 2.90))
    esp_laje_sup = float(cfg_global.get("espessura_laje_sup", 0.12))

    # Indexa ambientes por nome para buscar níveis de piso
    amb_por_nome = {a["nome"]: a for a in dados.get("ambientes", [])}

    # Agrupa esquadrias por wall_id
    esq_por_parede = {}
    for esq in dados.get("esquadrias", []):
        esq_por_parede.setdefault(esq["wall_id"], []).append(esq)

    malhas = {
        "paredes": [],
        "portas": [],
        "soleiras": [],
        "janelas": [],
        "pilares": [],
        "vigas": [],
        "laje_piso": [],
        "laje_sup": [],
        "gesso": [],
        "eletrica": [],
        "telhado": [],
    }

    # 1. Paredes com recortes exatos das esquadrias (vértices mínimos)
    for w in dados.get("paredes", []):
        L = w["comprimento"]
        dx, dy = w["x2"] - w["x1"], w["y2"] - w["y1"]
        ux, uy = dx / L, dy / L
        esp = float(w["espessura"])

        def pt(u):
            return (w["x1"] + ux * u, w["y1"] + uy * u)

        aberturas = sorted(esq_por_parede.get(w["id"], []), key=lambda e: e["u0"])
        cursor = 0.0

        for ab in aberturas:
            u0 = max(cursor, float(ab["u0"]))
            u1 = min(L, float(ab["u1"]))
            if u1 <= u0 + 0.02:
                continue

            # Trecho maciço antes da abertura
            if u0 > cursor + 0.01:
                malhas["paredes"].append(_prisma_retangular_orientado(pt(cursor), pt(u0), esp, z_piso_base, z_laje_sup))

            amb = amb_por_nome.get(ab.get("ambiente", ""), {})
            z_ref = float(amb.get("nivel_piso", z_piso_base))
            peitoril = float(ab.get("peitoril", 0.0)) if ab["tipo"] == "janela" else float(ab.get("soleira", 0.02))
            altura_ab = float(ab.get("altura", 2.10 if ab["tipo"] == "porta" else 1.20))
            z_ini = z_ref + (peitoril if ab["tipo"] == "janela" else 0.0)
            z_fim = min(z_laje_sup, z_ini + altura_ab)

            # Peitoril abaixo da janela
            if ab["tipo"] == "janela" and z_ini > z_piso_base + 0.01:
                malhas["paredes"].append(_prisma_retangular_orientado(pt(u0), pt(u1), esp, z_piso_base, z_ini))

            # Verga / bandeira acima da porta ou janela
            if z_fim < z_laje_sup - 0.01:
                malhas["paredes"].append(_prisma_retangular_orientado(pt(u0), pt(u1), esp, z_fim, z_laje_sup))

            # Geometria da esquadria
            if ab["tipo"] == "porta":
                h_sol = float(ab.get("soleira", 0.02))
                if h_sol > 0.002:
                    malhas["soleiras"].append(
                        _prisma_retangular_orientado(pt(u0), pt(u1), esp + 0.02, z_ref, z_ref + h_sol)
                    )
                malhas["portas"].append(
                    _prisma_retangular_orientado(pt(u0), pt(u1), 0.04, z_ref + h_sol, z_fim)
                )
            else:
                malhas["janelas"].append(
                    _prisma_retangular_orientado(pt(u0), pt(u1), 0.05, z_ini, z_fim)
                )

            cursor = u1

        # Trecho maciço final da parede
        if cursor < L - 0.01:
            malhas["paredes"].append(_prisma_retangular_orientado(pt(cursor), pt(L), esp, z_piso_base, z_laje_sup))

    # 2. Pilares
    for pil in dados.get("pilares", []):
        cx, cy = pil["cx"], pil["cy"]
        hx, hy = pil["bx"] / 2.0, pil["by"] / 2.0
        malhas["pilares"].append(_prisma_eixo_alinhado(cx - hx, cy - hy, cx + hx, cy + hy, z_piso_base, z_laje_sup))

    # 3. Vigas
    for vg in dados.get("vigas", []):
        z0_v = z_piso_base + float(vg["altura_fundo_piso"])
        z1_v = z0_v + float(vg["altura"])
        malhas["vigas"].append(
            _prisma_retangular_orientado((vg["x1"], vg["y1"]), (vg["x2"], vg["y2"]), float(vg["largura"]), z0_v, z1_v)
        )

    # 4. Lajes inferior e superior
    bminx, bminy, bmaxx, bmaxy = dados.get("bounds_gerais", [0, 0, 8, 6])
    malhas["laje_piso"].append(
        _prisma_eixo_alinhado(bminx - 0.15, bminy - 0.15, bmaxx + 0.15, bmaxy + 0.15, z_piso_base - esp_laje_piso, z_piso_base)
    )
    malhas["laje_sup"].append(
        _prisma_eixo_alinhado(bminx - 0.15, bminy - 0.15, bmaxx + 0.15, bmaxy + 0.15, z_laje_sup, z_laje_sup + esp_laje_sup)
    )

    # 5. Forro de gesso por ambiente (espessura 1,5 cm padrão)
    for amb in dados.get("ambientes", []):
        z_g0 = float(amb.get("nivel_piso", 0.0)) + float(amb.get("altura_gesso", 2.60))
        esp_g = float(amb.get("espessura_gesso", 0.015))
        malhas["gesso"].append(_poligono_extrusao_quads(amb["poligono"], z_g0, z_g0 + esp_g))

    # 6. Caixas elétricas 4x2 e 4x4 em 3D
    for el in dados.get("eletrica", []):
        amb = amb_por_nome.get(el.get("ambiente", ""), {})
        z_ref = float(amb.get("nivel_piso", z_piso_base))
        zc = z_ref + float(el.get("altura_m", 0.30))
        larg = 0.12 if el.get("caixa") == "4x4" else 0.075
        alt = 0.12
        malhas["eletrica"].append(
            _prisma_eixo_alinhado(
                el["x"] - larg / 2.0,
                el["y"] - 0.04,
                el["x"] + larg / 2.0,
                el["y"] + 0.04,
                zc - alt / 2.0,
                zc + alt / 2.0,
            )
        )

    # 7. Telhado
    telhado_info = gerar_geometria_telhado(
        dados.get("bounds_gerais", [0, 0, 8, 6]),
        cfg_global.get("telhado", {}),
        z_base_telhado=z_laje_sup + esp_laje_sup,
    )
    malhas["telhado"] = telhado_info["faces"]

    return {"malhas": malhas, "telhado_info": telhado_info}


def _combinar_para_plotly_mesh(lista_prismas: list):
    xs, ys, zs = [], [], []
    ii, jj, kk = [], [], []
    edge_x, edge_y, edge_z = [], [], []
    offset = 0

    for verts, quads in lista_prismas:
        if not verts or not quads:
            continue
        for vx, vy, vz in verts:
            xs.append(vx)
            ys.append(vy)
            zs.append(vz)
        arestas_vistas = set()
        for q in quads:
            a, b, c, d = q
            ii.append(offset + a)
            jj.append(offset + b)
            kk.append(offset + c)
            if c != d:
                ii.append(offset + a)
                jj.append(offset + c)
                kk.append(offset + d)
                lados = [(a, b), (b, c), (c, d), (d, a)]
            else:
                lados = [(a, b), (b, c), (c, a)]
            for u, v in lados:
                chave = (min(u, v), max(u, v))
                if chave not in arestas_vistas:
                    arestas_vistas.add(chave)
                    edge_x.extend([verts[u][0], verts[v][0], None])
                    edge_y.extend([verts[u][1], verts[v][1], None])
                    edge_z.extend([verts[u][2], verts[v][2], None])
        offset += len(verts)

    return xs, ys, zs, ii, jj, kk, edge_x, edge_y, edge_z


def criar_figura_3d_plotly(modelo_3d: dict, plano_corte: dict | None = None) -> go.Figure:
    """
    Visualização 3D estilo Raio-X Arquitetônico BIM com camadas alternáveis na legenda.
    """
    malhas = modelo_3d["malhas"]
    fig = go.Figure()

    camadas_cfg = [
        ("paredes", "Paredes 3D (Faces Raio-X)", "#90a4ae", 0.28, "#37474f", 1.8),
        ("portas", "Vãos de Porta (3D)", "#fb8c00", 0.45, "#e65100", 2.0),
        ("soleiras", "Soleiras de Portas", "#6d4c41", 0.70, "#4e342e", 1.2),
        ("janelas", "Vãos de Janela (3D)", "#29b6f6", 0.42, "#0277bd", 2.0),
        ("pilares", "Pilares Estruturais", "#546e7a", 0.65, "#263238", 2.0),
        ("vigas", "Vigas Estruturais", "#8d6e63", 0.50, "#4e342e", 1.8),
        ("gesso", "Forro de Gesso (1,5 cm)", "#e0f7fa", 0.25, "#00acc1", 1.0),
        ("laje_piso", "Laje de Piso", "#cfd8dc", 0.35, "#78909c", 1.0),
        ("laje_sup", "Laje Superior", "#b0bec5", 0.20, "#607d8b", 1.0),
        ("eletrica", "Caixas Elétricas (4x2 / 4x4)", "#e53935", 0.85, "#b71c1c", 2.0),
    ]

    for chave, nome_legenda, cor, opac, cor_borda, larg_borda in camadas_cfg:
        xs, ys, zs, ii, jj, kk, ex, ey, ez = _combinar_para_plotly_mesh(malhas.get(chave, []))
        if not xs:
            continue
        visivel_inicial = "legendonly" if chave in ("laje_sup",) else True
        fig.add_trace(
            go.Mesh3d(
                x=xs,
                y=ys,
                z=zs,
                i=ii,
                j=jj,
                k=kk,
                color=cor,
                opacity=opac,
                name=nome_legenda,
                legendgroup=chave,
                visible=visivel_inicial,
                flatshading=True,
                hoverinfo="name",
            )
        )
        fig.add_trace(
            go.Scatter3d(
                x=ex,
                y=ey,
                z=ez,
                mode="lines",
                line=dict(color=cor_borda, width=larg_borda),
                name=f"{nome_legenda} (Arestas)",
                legendgroup=chave,
                showlegend=False,
                visible=visivel_inicial,
                hoverinfo="skip",
            )
        )

    # Telhado
    faces_telhado = malhas.get("telhado", [])
    if faces_telhado:
        tipo_telha = modelo_3d["telhado_info"].get("tipo_telha", "Telha Colonial")
        cor_telha = (
            "#bf5b37"
            if "Colonial" in tipo_telha
            else "#78909c" if "Trapezoidal" in tipo_telha else "#90a4ae"
        )
        tx, ty, tz, ti, tj, tk = [], [], [], [], [], []
        ex, ey, ez = [], [], []
        off = 0
        for f in faces_telhado:
            for p in f:
                tx.append(p[0])
                ty.append(p[1])
                tz.append(p[2])
            ti.append(off)
            tj.append(off + 1)
            kk_idx = off + 2
            tk.append(kk_idx)
            if len(f) == 4:
                ti.append(off)
                tj.append(off + 2)
                tk.append(off + 3)
            for idx_p in range(len(f)):
                p_a = f[idx_p]
                p_b = f[(idx_p + 1) % len(f)]
                ex.extend([p_a[0], p_b[0], None])
                ey.extend([p_a[1], p_b[1], None])
                ez.extend([p_a[2], p_b[2], None])
            off += len(f)

        fig.add_trace(
            go.Mesh3d(
                x=tx,
                y=ty,
                z=tz,
                i=ti,
                j=tj,
                k=tk,
                color=cor_telha,
                opacity=0.42,
                name=f"Telhado ({tipo_telha})",
                legendgroup="telhado",
                flatshading=True,
            )
        )
        fig.add_trace(
            go.Scatter3d(
                x=ex,
                y=ey,
                z=ez,
                mode="lines",
                line=dict(color="#4e342e", width=2.2),
                legendgroup="telhado",
                showlegend=False,
                hoverinfo="skip",
            )
        )

    # Plano de Corte / Linha de Vista ativa no 3D
    if plano_corte:
        x1, y1 = plano_corte["x1"], plano_corte["y1"]
        x2, y2 = plano_corte["x2"], plano_corte["y2"]
        z_max = modelo_3d["telhado_info"].get("z_cumeeira", 3.5) + 0.5
        fig.add_trace(
            go.Mesh3d(
                x=[x1, x2, x2, x1],
                y=[y1, y2, y2, y1],
                z=[-0.3, -0.3, z_max, z_max],
                i=[0, 0],
                j=[1, 2],
                k=[2, 3],
                color="#00e676",
                opacity=0.22,
                name=f"Plano Ativo: {plano_corte.get('nome', 'Corte')}",
            )
        )
        # Seta indicando direção de visualização
        xm, ym = 0.5 * (x1 + x2), 0.5 * (y1 + y2)
        nx, ny = plano_corte["nx"], plano_corte["ny"]
        fig.add_trace(
            go.Scatter3d(
                x=[xm, xm + nx * 1.2],
                y=[ym, ym + ny * 1.2],
                z=[1.2, 1.2],
                mode="lines+markers",
                line=dict(color="#00c853", width=6),
                marker=dict(size=[3, 7], color="#00c853"),
                name="Direção da Vista/Corte",
            )
        )

    fig.update_layout(
        scene=dict(
            aspectmode="data",
            bgcolor="#ffffff",
            xaxis=dict(title="X (m)", backgroundcolor="#fafafa", gridcolor="#e0e0e0"),
            yaxis=dict(title="Y (m)", backgroundcolor="#fafafa", gridcolor="#e0e0e0"),
            zaxis=dict(title="Z (m)", backgroundcolor="#fafafa", gridcolor="#e0e0e0"),
        ),
        paper_bgcolor="#ffffff",
        margin=dict(l=0, r=0, t=10, b=0),
        height=640,
        legend=dict(
            title=dict(text="<b>Camadas 3D (Clique p/ Ocultar):</b>", font=dict(color="#ffffff", size=12)),
            bgcolor="rgba(18, 22, 28, 0.90)",
            bordercolor="#37474f",
            borderwidth=1,
            font=dict(color="#eceff1", size=11),
            x=0.99,
            y=0.99,
            xanchor="right",
            yanchor="top",
        ),
    )
    return fig


def exportar_maquete_3d_dxf(modelo_3d: dict) -> bytes:
    """
    Exporta a maquete 3D em DXF usando faces 3DFACE quadriláteras limpas (mínimo de vértices),
    compatível com SketchUp, Blender, AutoCAD e Ingetrazo.
    """
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    mapa_layers = {
        "paredes": ("3D_PAREDES", 7),
        "portas": ("3D_PORTAS", 30),
        "soleiras": ("3D_SOLEIRAS", 42),
        "janelas": ("3D_JANELAS", 4),
        "pilares": ("3D_PILARES", 8),
        "vigas": ("3D_VIGAS", 32),
        "gesso": ("3D_GESSO", 141),
        "laje_piso": ("3D_LAJE_PISO", 9),
        "laje_sup": ("3D_LAJE_SUPERIOR", 9),
        "eletrica": ("3D_ELETRICA", 1),
    }

    for layer, cor in list(mapa_layers.values()) + [("3D_TELHADO", 14)]:
        doc.layers.add(layer, color=cor)

    malhas = modelo_3d["malhas"]
    for chave, (layer, _) in mapa_layers.items():
        for verts, quads in malhas.get(chave, []):
            for q in quads:
                pts = [verts[i] for i in q]
                msp.add_3dface(pts, dxfattribs={"layer": layer})

    for face in malhas.get("telhado", []):
        pts = list(face) if len(face) == 4 else [face[0], face[1], face[2], face[2]]
        msp.add_3dface(pts, dxfattribs={"layer": "3D_TELHADO"})

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")


def _ifc_guid() -> str:
    # Gera identificador IFC padrão de 22 caracteres
    chars = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$"
    n = uuid.uuid4().int
    out = []
    for _ in range(22):
        out.append(chars[n % 64])
        n //= 64
    return "".join(out)


def exportar_maquete_ifc4(dados: dict, cfg_global: dict, modelo_3d: dict) -> bytes:
    """
    Gera arquivo IFC4 (ISO-10303-21) nativo com paredes limpas (IfcWall) e recortes booleanos
    paramétricos (IfcOpeningElement + IfcRelVoidsElement) exatamente como interpretado no
    Blender (Bonsai/BlenderBIM), SketchUp e Ingetrazo.
    """
    linhas = []
    nid = [1]

    def add(texto: str) -> int:
        idx = nid[0]
        nid[0] += 1
        linhas.append(f"#{idx}={texto};")
        return idx

    # Cabeçalho básico de contexto e unidades (metros)
    owner = add("IFCOWNERHISTORY(#2,#5,$,.NOCHANGE.,$,$,$,0)")
    add("IFCPERSONANDORGANIZATION(#3,#4,$)")
    add("IFCPERSON($,'Arquiteto','BIM',$,$,$,$,$)")
    add("IFCORGANIZATION($,'Gerador Vistas BIM',$,$,$)")
    add("IFCAPPLICATION(#4,'1.0','Gerador Vistas 3D & IFC','GV3D')")

    orig = add("IFCCARTESIANPOINT((0.,0.,0.))")
    dir_z = add("IFCDIRECTION((0.,0.,1.))")
    dir_x = add("IFCDIRECTION((1.,0.,0.))")
    ax_world = add(f"IFCAXIS2PLACEMENT3D(#{orig},#{dir_z},#{dir_x})")
    ctx = add(f"IFCGEOMETRICREPRESENTATIONCONTEXT($,'Model',3,1.E-5,#{ax_world},$)")
    subctx = add(f"IFCGEOMETRICREPRESENTATIONSUBCONTEXT('Body','Model',*,*,*,*,#{ctx},$,.MODEL_VIEW.,$)")

    u_len = add("IFCSIUNIT(*,.LENGTHUNIT.,$,.METRE.)")
    u_area = add("IFCSIUNIT(*,.AREAUNIT.,$,.SQUARE_METRE.)")
    u_vol = add("IFCSIUNIT(*,.VOLUMEUNIT.,$,.CUBIC_METRE.)")
    u_assign = add(f"IFCUNITASSIGNMENT((#{u_len},#{u_area},#{u_vol}))")

    proj = add(f"IFCPROJECT('{_ifc_guid()}',#{owner},'Projeto Arquitetonico BIM',$,$,$,$,(#{ctx}),#{u_assign})")
    pl_site = add(f"IFCLOCALPLACEMENT($,#{ax_world})")
    site = add(f"IFCSITE('{_ifc_guid()}',#{owner},'Terreno',$,$,#{pl_site},$,$,.ELEMENT.,$,$,$,$,$)")
    pl_bldg = add(f"IFCLOCALPLACEMENT(#{pl_site},#{ax_world})")
    bldg = add(f"IFCBUILDING('{_ifc_guid()}',#{owner},'Edificacao',$,$,#{pl_bldg},$,$,.ELEMENT.,$,$,$)")
    pl_st = add(f"IFCLOCALPLACEMENT(#{pl_bldg},#{ax_world})")
    storey = add(f"IFCBUILDINGSTOREY('{_ifc_guid()}',#{owner},'Pavimento Terreo',$,$,#{pl_st},$,$,.ELEMENT.,0.)")

    add(f"IFCRELAGGREGATES('{_ifc_guid()}',#{owner},$,$,#{proj},(#{site}))")
    add(f"IFCRELAGGREGATES('{_ifc_guid()}',#{owner},$,$,#{site},(#{bldg}))")
    add(f"IFCRELAGGREGATES('{_ifc_guid()}',#{owner},$,$,#{bldg},(#{storey}))")

    elementos_pavimento = []

    def criar_extrusao_retangular(cx, cy, z0, lx, ly, altura, ang_rad=0.0):
        c_pt = add(f"IFCCARTESIANPOINT(({cx:.4f},{cy:.4f},{z0:.4f}))")
        dx_r = add(f"IFCDIRECTION(({math.cos(ang_rad):.6f},{math.sin(ang_rad):.6f},0.))")
        ax3 = add(f"IFCAXIS2PLACEMENT3D(#{c_pt},#{dir_z},#{dx_r})")
        pl = add(f"IFCLOCALPLACEMENT(#{pl_st},#{ax3})")
        p0_2d = add("IFCCARTESIANPOINT((0.,0.))")
        ax2 = add(f"IFCAXIS2PLACEMENT2D(#{p0_2d},$)")
        prof = add(f"IFCRECTANGLEPROFILEDEF(.AREA.,$,#{ax2},{lx:.4f},{ly:.4f})")
        ax_ext = add(f"IFCAXIS2PLACEMENT3D(#{orig},#{dir_z},#{dir_x})")
        solid = add(f"IFCEXTRUDEDAREASOLID(#{prof},#{ax_ext},#{dir_z},{altura:.4f})")
        srep = add(f"IFCSHAPEREPRESENTATION(#{subctx},'Body','SweptSolid',(#{solid}))")
        pds = add(f"IFCPRODUCTDEFINITIONSHAPE($,$,(#{srep}))")
        return pl, pds

    z_piso = float(cfg_global.get("nivel_piso_base", 0.0))
    z_laje = float(cfg_global.get("nivel_laje_sup", 2.90))
    h_parede = max(0.5, z_laje - z_piso)
    amb_por_nome = {a["nome"]: a for a in dados.get("ambientes", [])}

    esq_por_parede = {}
    for e in dados.get("esquadrias", []):
        esq_por_parede.setdefault(e["wall_id"], []).append(e)

    # Paredes inteiras + Recortes booleanos (IfcOpeningElement) + Portas/Janelas
    for w in dados.get("paredes", []):
        mx = 0.5 * (w["x1"] + w["x2"])
        my = 0.5 * (w["y1"] + w["y2"])
        ang = math.atan2(w["y2"] - w["y1"], w["x2"] - w["x1"])
        pl_w, pds_w = criar_extrusao_retangular(mx, my, z_piso, w["comprimento"], w["espessura"], h_parede, ang)
        wall_id = add(f"IFCWALL('{_ifc_guid()}',#{owner},'{w['id']}',$,$,#{pl_w},#{pds_w},$,.STANDARD.)")
        elementos_pavimento.append(wall_id)

        L = w["comprimento"]
        ux, uy = (w["x2"] - w["x1"]) / L, (w["y2"] - w["y1"]) / L
        for ab in esq_por_parede.get(w["id"], []):
            amb = amb_por_nome.get(ab.get("ambiente", ""), {})
            z_ref = float(amb.get("nivel_piso", z_piso))
            um = 0.5 * (ab["u0"] + ab["u1"])
            ox = w["x1"] + ux * um
            oy = w["y1"] + uy * um
            z_ini = z_ref + (float(ab.get("peitoril", 1.10)) if ab["tipo"] == "janela" else 0.0)
            alt_ab = float(ab.get("altura", 2.10 if ab["tipo"] == "porta" else 1.20))

            pl_op, pds_op = criar_extrusao_retangular(ox, oy, z_ini, ab["largura"], w["espessura"] + 0.04, alt_ab, ang)
            op_id = add(f"IFCOPENINGELEMENT('{_ifc_guid()}',#{owner},'Vao_{ab['id']}',$,$,#{pl_op},#{pds_op},$,.OPENING.)")
            add(f"IFCRELVOIDSELEMENT('{_ifc_guid()}',#{owner},$,$,#{wall_id},#{op_id})")

            pl_e, pds_e = criar_extrusao_retangular(ox, oy, z_ini, ab["largura"], 0.05, alt_ab, ang)
            if ab["tipo"] == "porta":
                el_id = add(f"IFCDOOR('{_ifc_guid()}',#{owner},'{ab['id']}',$,$,#{pl_e},#{pds_e},$,{alt_ab:.3f},{ab['largura']:.3f},.DOOR.,.SINGLE_SWING_LEFT.,$)")
            else:
                el_id = add(f"IFCWINDOW('{_ifc_guid()}',#{owner},'{ab['id']}',$,$,#{pl_e},#{pds_e},$,{alt_ab:.3f},{ab['largura']:.3f},.WINDOW.,.SINGLE_PANEL.,$)")
            add(f"IFCRELFILLSELEMENT('{_ifc_guid()}',#{owner},$,$,#{op_id},#{el_id})")
            elementos_pavimento.append(el_id)

    # Pilares
    for p in dados.get("pilares", []):
        pl_p, pds_p = criar_extrusao_retangular(p["cx"], p["cy"], z_piso, p["bx"], p["by"], h_parede, 0.0)
        cid = add(f"IFCCOLUMN('{_ifc_guid()}',#{owner},'{p['id']}',$,$,#{pl_p},#{pds_p},$,.COLUMN.)")
        elementos_pavimento.append(cid)

    # Vigas
    for v in dados.get("vigas", []):
        mx, my = 0.5 * (v["x1"] + v["x2"]), 0.5 * (v["y1"] + v["y2"])
        Lv = math.hypot(v["x2"] - v["x1"], v["y2"] - v["y1"])
        ang = math.atan2(v["y2"] - v["y1"], v["x2"] - v["x1"])
        pl_v, pds_v = criar_extrusao_retangular(mx, my, z_piso + v["altura_fundo_piso"], Lv, v["largura"], v["altura"], ang)
        bid = add(f"IFCBEAM('{_ifc_guid()}',#{owner},'{v['id']}',$,$,#{pl_v},#{pds_v},$,.BEAM.)")
        elementos_pavimento.append(bid)

    # Lajes (Piso e Superior)
    bminx, bminy, bmaxx, bmaxy = dados.get("bounds_gerais", [0, 0, 8, 6])
    cx_b, cy_b = 0.5 * (bminx + bmaxx), 0.5 * (bminy + bmaxy)
    lx_b, ly_b = (bmaxx - bminx) + 0.3, (bmaxy - bminy) + 0.3
    esp_p = float(cfg_global.get("espessura_laje_piso", 0.12))
    esp_s = float(cfg_global.get("espessura_laje_sup", 0.12))

    pl_lp, pds_lp = criar_extrusao_retangular(cx_b, cy_b, z_piso - esp_p, lx_b, ly_b, esp_p, 0.0)
    elementos_pavimento.append(add(f"IFCSLAB('{_ifc_guid()}',#{owner},'Laje_Piso',$,$,#{pl_lp},#{pds_lp},$,.FLOOR.)"))

    pl_ls, pds_ls = criar_extrusao_retangular(cx_b, cy_b, z_laje, lx_b, ly_b, esp_s, 0.0)
    elementos_pavimento.append(add(f"IFCSLAB('{_ifc_guid()}',#{owner},'Laje_Superior',$,$,#{pl_ls},#{pds_ls},$,.ROOF.)"))

    # Forros de gesso (1,5 cm) por ambiente
    for amb in dados.get("ambientes", []):
        bx0, by0, bx1, by1 = amb["bounds"]
        z_g = float(amb["nivel_piso"]) + float(amb["altura_gesso"])
        pl_g, pds_g = criar_extrusao_retangular(
            0.5 * (bx0 + bx1), 0.5 * (by0 + by1), z_g, bx1 - bx0, by1 - by0, float(amb["espessura_gesso"]), 0.0
        )
        elementos_pavimento.append(
            add(f"IFCCOVERING('{_ifc_guid()}',#{owner},'Gesso_{amb['nome']}',$,$,#{pl_g},#{pds_g},$,.CEILING.)")
        )

    if elementos_pavimento:
        refs = ",".join(f"#{e}" for e in elementos_pavimento)
        add(f"IFCRELCONTAINEDINSPATIALSTRUCTURE('{_ifc_guid()}',#{owner},$,$,({refs}),#{storey})")

    header = """ISO-10303-21;
HEADER;
FILE_DESCRIPTION(('ViewDefinition [CoordinationView]'),'2;1');
FILE_NAME('maquete_3d.ifc','2026-12-18T22:00:00',('Arquiteto'),('Gerador Vistas BIM'),'Python Native IFC4','Gerador Vistas BIM','');
FILE_SCHEMA(('IFC4'));
ENDSEC;
DATA;
"""
    footer = "\nENDSEC;\nEND-ISO-10303-21;\n"
    return (header + "\n".join(linhas) + footer).encode("utf-8")