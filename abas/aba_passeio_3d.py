"""
Aba de Passeio 3D Interativo em Primeira Pessoa (WebGL / Three.js).

Permite caminhar por dentro da maquete BIM na altura dos olhos (padrão 1,70 m),
andar nas 4 direções (botões na tela + WASD/setas), olhar livremente em 360°
(horizontal e vertical), teleportar para qualquer ambiente ou ponto do minimapa,
alternar colisão com paredes, e ligar/desligar camadas arquitetônicas e MEP
(incluindo futuro suporte automático à camada `humanizacao`).
"""

import json
import math
import streamlit as st
import streamlit.components.v1 as components


# Paleta arquitetônica realista para passeio interno em primeira pessoa
_ESTILOS_CAMADAS = {
    "paredes":            {"grupo": "paredes",    "cor": "#f1f5f9", "opac": 1.00, "bordas": "#94a3b8", "metal": 0.02, "rough": 0.88},
    "vergas":             {"grupo": "paredes",    "cor": "#e2e8f0", "opac": 1.00, "bordas": "#94a3b8", "metal": 0.02, "rough": 0.88},
    "laje_piso":          {"grupo": "piso",       "cor": "#d6cfc2", "opac": 1.00, "bordas": "#a8a29e", "metal": 0.04, "rough": 0.78},
    "laje_sup":           {"grupo": "teto",       "cor": "#e2e8f0", "opac": 1.00, "bordas": "#94a3b8", "metal": 0.02, "rough": 0.90},
    "gesso":              {"grupo": "gesso",      "cor": "#ffffff", "opac": 1.00, "bordas": "#cbd5e1", "metal": 0.00, "rough": 0.94},
    "gesso_complexo":     {"grupo": "gesso",      "cor": "#f8fafc", "opac": 1.00, "bordas": "#94a3b8", "metal": 0.00, "rough": 0.92},
    "pilares":            {"grupo": "estrutura",  "cor": "#cbd5e1", "opac": 1.00, "bordas": "#64748b", "metal": 0.05, "rough": 0.85},
    "vigas":              {"grupo": "estrutura",  "cor": "#cbd5e1", "opac": 1.00, "bordas": "#64748b", "metal": 0.05, "rough": 0.85},
    "soleiras":           {"grupo": "piso",       "cor": "#334155", "opac": 1.00, "bordas": "#0f172a", "metal": 0.15, "rough": 0.35},
    "alizares":           {"grupo": "portas",     "cor": "#7c5838", "opac": 1.00, "bordas": "#3f2e21", "metal": 0.05, "rough": 0.55},
    "portas":             {"grupo": "portas",     "cor": "#9a6b47", "opac": 0.42, "bordas": "#5c3a21", "metal": 0.05, "rough": 0.60},
    "janelas":            {"grupo": "janelas",    "cor": "#7dd3fc", "opac": 0.28, "bordas": "#1e293b", "metal": 0.25, "rough": 0.15},
    "telhado":            {"grupo": "telhado",    "cor": "#b45332", "opac": 1.00, "bordas": "#6b2b14", "metal": 0.08, "rough": 0.80},
    "telhado_oitoes":     {"grupo": "telhado",    "cor": "#e2e8f0", "opac": 1.00, "bordas": "#94a3b8", "metal": 0.02, "rough": 0.88},
    "moveis":             {"grupo": "moveis",     "cor": "#b08968", "opac": 1.00, "bordas": "#5c3d24", "metal": 0.04, "rough": 0.65},
    "bancadas":           {"grupo": "moveis",     "cor": "#1e293b", "opac": 1.00, "bordas": "#0f172a", "metal": 0.18, "rough": 0.28},
    "moveis_internos":    {"grupo": "moveis",     "cor": "#d4a373", "opac": 1.00, "bordas": "#8d6e63", "metal": 0.02, "rough": 0.72},
    "marmoraria":         {"grupo": "moveis",     "cor": "#1f2937", "opac": 1.00, "bordas": "#030712", "metal": 0.22, "rough": 0.25},
    "humanizacao":        {"grupo": "moveis",     "cor": "#8b5cf6", "opac": 1.00, "bordas": "#4c1d95", "metal": 0.05, "rough": 0.70},
    "led_indireto":       {"grupo": "eletrica",   "cor": "#fde047", "opac": 1.00, "bordas": "",        "metal": 0.00, "rough": 0.20, "emissive": "#facc15"},
    "iluminacao":         {"grupo": "eletrica",   "cor": "#fef08a", "opac": 1.00, "bordas": "#ca8a04", "metal": 0.10, "rough": 0.25, "emissive": "#fde047"},
    "eletrica":           {"grupo": "eletrica",   "cor": "#ef4444", "opac": 1.00, "bordas": "#7f1d1d", "metal": 0.10, "rough": 0.50},
    "quadros_eletricos":  {"grupo": "eletrica",   "cor": "#2563eb", "opac": 1.00, "bordas": "#1e3a8a", "metal": 0.25, "rough": 0.40},
    "hvac":               {"grupo": "eletrica",   "cor": "#e2e8f0", "opac": 1.00, "bordas": "#0891b2", "metal": 0.15, "rough": 0.35},
    "hidro_equipamentos": {"grupo": "hidraulica", "cor": "#0284c7", "opac": 0.90, "bordas": "#0c4a6e", "metal": 0.10, "rough": 0.45},
    "hidro_pontos":       {"grupo": "hidraulica", "cor": "#38bdf8", "opac": 0.92, "bordas": "#0369a1", "metal": 0.20, "rough": 0.35},
}


def _safe_json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def _bim_para_three(x: float, y: float, z: float) -> tuple[float, float, float]:
    """Conversão dextrógira (sem espelhamento) de BIM Z-Up para Three.js Y-Up."""
    return (round(float(x), 4), round(float(z), 4), round(-float(y), 4))


def _extrair_triangulos_malha(lista_itens: list, eh_lista_faces: bool = False) -> list[float]:
    """Converte malhas `(verts, quads)` ou listas de faces poligonais em array flat `[x,y,z,...]` (Three.js Y-Up)."""
    pos: list[float] = []
    if not lista_itens:
        return pos

    def _emit_tri(p0, p1, p2):
        a = _bim_para_three(p0[0], p0[1], p0[2])
        b = _bim_para_three(p1[0], p1[1], p1[2])
        c = _bim_para_three(p2[0], p2[1], p2[2])
        pos.extend(a)
        pos.extend(b)
        pos.extend(c)

    if eh_lista_faces:
        for face in lista_itens:
            if not face or len(face) < 3:
                continue
            p0 = face[0]
            for k in range(1, len(face) - 1):
                _emit_tri(p0, face[k], face[k + 1])
        return pos

    for item in lista_itens:
        if not item or len(item) != 2:
            continue
        verts, quads = item
        if not verts or not quads:
            continue
        n_v = len(verts)
        for q in quads:
            if len(q) < 3:
                continue
            i0, i1, i2 = q[0], q[1], q[2]
            if i0 >= n_v or i1 >= n_v or i2 >= n_v:
                continue
            _emit_tri(verts[i0], verts[i1], verts[i2])
            if len(q) >= 4 and q[3] != q[2] and q[3] < n_v:
                _emit_tri(verts[i0], verts[i2], verts[q[3]])
    return pos


def _tubo_segmentos_para_triangulos(rotas: list[dict], raio_padrao_m: float = 0.016) -> list[float]:
    """
    Gera prismas quadrangulares leves em 3D ao longo de cada polilinha de tubulação/eletroduto,
    evitando a limitação de 1px de `GL_LINES` no WebGL (Windows) e mantendo 1 único draw call por rede.
    """
    pos: list[float] = []
    if not rotas:
        return pos

    def _emit_quad(a, b, c, d):
        ta = _bim_para_three(*a)
        tb = _bim_para_three(*b)
        tc = _bim_para_three(*c)
        td = _bim_para_three(*d)
        pos.extend(ta); pos.extend(tb); pos.extend(tc)
        pos.extend(ta); pos.extend(tc); pos.extend(td)

    for rota in rotas:
        pts = rota.get("pts") or []
        if len(pts) < 2:
            continue
        dn = float(rota.get("dn", 0) or 0)
        r = max(0.010, min(0.075, (dn / 2000.0) if dn > 0 else raio_padrao_m))
        for k in range(len(pts) - 1):
            x0, y0, z0 = float(pts[k][0]), float(pts[k][1]), float(pts[k][2])
            x1, y1, z1 = float(pts[k + 1][0]), float(pts[k + 1][1]), float(pts[k + 1][2])
            dx, dy, dz = x1 - x0, y1 - y0, z1 - z0
            L = math.sqrt(dx * dx + dy * dy + dz * dz)
            if L < 1e-4:
                continue
            ux, uy, uz = dx / L, dy / L, dz / L
            # Vetor auxiliar não-colinear para montar base ortonormal (v, w)
            if abs(uz) < 0.9:
                ax, ay, az = 0.0, 0.0, 1.0
            else:
                ax, ay, az = 1.0, 0.0, 0.0
            vx = uy * az - uz * ay
            vy = uz * ax - ux * az
            vz = ux * ay - uy * ax
            vl = math.sqrt(vx * vx + vy * vy + vz * vz) or 1.0
            vx, vy, vz = (vx / vl) * r, (vy / vl) * r, (vz / vl) * r

            wx = uy * vz - uz * vy
            wy = uz * vx - ux * vz
            wz = ux * vy - uy * vx
            wl = math.sqrt(wx * wx + wy * wy + wz * wz) or 1.0
            wx, wy, wz = (wx / wl) * r, (wy / wl) * r, (wz / wl) * r

            c0 = [
                (x0 + vx + wx, y0 + vy + wy, z0 + vz + wz),
                (x0 - vx + wx, y0 - vy + wy, z0 - vz + wz),
                (x0 - vx - wx, y0 - vy - wy, z0 - vz - wz),
                (x0 + vx - wx, y0 + vy - wy, z0 + vz - wz),
            ]
            c1 = [
                (x1 + vx + wx, y1 + vy + wy, z1 + vz + wz),
                (x1 - vx + wx, y1 - vy + wy, z1 - vz + wz),
                (x1 - vx - wx, y1 - vy - wy, z1 - vz - wz),
                (x1 + vx - wx, y1 + vy - wy, z1 + vz - wz),
            ]
            for s in range(4):
                sn = (s + 1) % 4
                _emit_quad(c0[s], c0[sn], c1[sn], c1[s])
    return pos


def montar_cena_passeio_json(
    dados: dict,
    cfg: dict,
    modelo_3d: dict,
    altura_olhos_m: float = 1.70,
    ambiente_inicial: str = "",
) -> dict:
    """Serializa toda a maquete BIM + tubulações + ambientes + paredes 2D de colisão para Three.js."""
    malhas = modelo_3d.get("malhas") or {}
    meshes_out: list[dict] = []

    tem_hum_colorida = bool(modelo_3d.get("humanizacao_3d"))
    for chave, est in _ESTILOS_CAMADAS.items():
        if chave == "humanizacao" and tem_hum_colorida:
            continue
        itens = malhas.get(chave)
        if not itens:
            continue
        eh_faces = chave in ("telhado", "telhado_oitoes")
        tris = _extrair_triangulos_malha(itens, eh_lista_faces=eh_faces)
        if tris:
            meshes_out.append({
                "id": chave,
                "grupo": est["grupo"],
                "cor": est["cor"],
                "opac": est["opac"],
                "bordas": est.get("bordas", ""),
                "metal": est.get("metal", 0.05),
                "rough": est.get("rough", 0.8),
                "emissive": est.get("emissive", ""),
                "pos": tris,
            })

    # Objetos 3D multiparte coloridos de humanização (camas, sofás, mesas, cadeiras, plantas, geladeiras)
    for idx_h, obj_h in enumerate(modelo_3d.get("humanizacao_3d") or []):
        tris_h = _extrair_triangulos_malha(obj_h.get("malhas") or [], eh_lista_faces=False)
        if tris_h:
            meshes_out.append({
                "id": f"hum_{idx_h}",
                "grupo": "humanizacao",
                "cor": str(obj_h.get("cor") or "#94a3b8"),
                "opac": float(obj_h.get("opac", 1.0)),
                "bordas": str(obj_h.get("bordas") or "#334155"),
                "metal": float(obj_h.get("metal", 0.05)),
                "rough": float(obj_h.get("rough", 0.72)),
                "emissive": "",
                "pos": tris_h,
            })

    # Tubulações Hidrossanitárias 3D (AF / AQ / ESG / AP) em volumes 3D reais
    tubos = modelo_3d.get("tubulacoes_3d") or {}
    for ch_t, cor_t, r_def in (
        ("af", "#2563eb", 0.014),
        ("aq", "#dc2626", 0.014),
        ("esg", "#b45309", 0.030),
        ("ap", "#0d9488", 0.032),
    ):
        tris_t = _tubo_segmentos_para_triangulos(tubos.get(ch_t) or [], raio_padrao_m=r_def)
        if tris_t:
            meshes_out.append({
                "id": f"tubo_{ch_t}",
                "grupo": "hidraulica",
                "cor": cor_t,
                "opac": 1.0,
                "bordas": "",
                "metal": 0.15,
                "rough": 0.40,
                "emissive": "",
                "pos": tris_t,
            })

    # Eletrodutos 3D (Alimentadores e Circuitos)
    eletros = modelo_3d.get("eletrodutos_3d") or {}
    for ch_e, cor_e, r_e in (("alimentadores", "#dc2626", 0.016), ("circuitos", "#f97316", 0.011)):
        tris_e = _tubo_segmentos_para_triangulos(eletros.get(ch_e) or [], raio_padrao_m=r_e)
        if tris_e:
            meshes_out.append({
                "id": f"eletro_{ch_e}",
                "grupo": "eletrica",
                "cor": cor_e,
                "opac": 1.0,
                "bordas": "",
                "metal": 0.10,
                "rough": 0.45,
                "emissive": "",
                "pos": tris_e,
            })

    # Paredes 2D para colisão suave + minimapa
    paredes_2d = []
    for w in dados.get("paredes", []):
        x1, y1, x2, y2 = float(w["x1"]), float(w["y1"]), float(w["x2"]), float(w["y2"])
        if math.hypot(x2 - x1, y2 - y1) >= 0.04:
            paredes_2d.append([round(x1, 3), round(y1, 3), round(x2, 3), round(y2, 3)])

    # Ambientes para teleporte e ajuste automático da cota do piso
    z_base_cfg = float(cfg.get("nivel_piso_base", 0.0))
    ambientes_out = []
    for a in dados.get("ambientes", []):
        ambientes_out.append({
            "nome": str(a.get("nome") or a.get("id") or "Ambiente"),
            "cx": round(float(a.get("cx", 0.0)), 3),
            "cy": round(float(a.get("cy", 0.0)), 3),
            "z_piso": round(float(a.get("nivel_piso", z_base_cfg)), 3),
            "area": round(float(a.get("area", 0.0)), 1),
        })

    # Pontos de iluminação (até 12 luzes internas suaves para dar profundidade realista aos cômodos)
    luzes_out = []
    for il in (dados.get("iluminacao") or [])[:12]:
        if il.get("ativo", True):
            tx, ty, tz = _bim_para_three(il.get("cx", 0.0), il.get("cy", 0.0), float(il.get("altura_z", 2.65)) - 0.12)
            luzes_out.append([tx, ty, tz])

    # Posição inicial da pessoa (centro do ambiente escolhido ou primeiro ambiente ou centro dos bounds)
    b = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]
    start_x = 0.5 * (float(b[0]) + float(b[2]))
    start_y = 0.5 * (float(b[1]) + float(b[3]))
    start_z_piso = z_base_cfg
    if ambientes_out:
        alvo = next((a for a in ambientes_out if a["nome"] == ambiente_inicial), None)
        if alvo is None:
            alvo = max(ambientes_out, key=lambda x: x["area"])
        start_x, start_y, start_z_piso = alvo["cx"], alvo["cy"], alvo["z_piso"]

    return {
        "meshes": meshes_out,
        "paredes_2d": paredes_2d,
        "ambientes": ambientes_out,
        "luzes": luzes_out,
        "bounds": [round(float(b[0]), 2), round(float(b[1]), 2), round(float(b[2]), 2), round(float(b[3]), 2)],
        "start": {
            "x": round(start_x, 3),
            "y": round(start_y, 3),
            "z_piso": round(start_z_piso, 3),
            "eye_h": round(float(altura_olhos_m), 2),
        },
    }


_TEMPLATE_HTML_PASSEIO_3D = r"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8" />
<style>
  * { box-sizing: border-box; user-select: none; -webkit-user-select: none; }
  html, body { margin: 0; padding: 0; width: 100%; height: 100%; overflow: hidden; background: #0f172a; font-family: system-ui, -apple-system, Segoe UI, sans-serif; color: #f8fafc; }
  #vp-root { position: relative; width: 100%; height: 100%; overflow: hidden; background: linear-gradient(180deg, #7dd3fc 0%, #dbeafe 48%, #cbd5e1 100%); }
  #vp-canvas { display: block; width: 100%; height: 100%; cursor: grab; touch-action: none; }
  #vp-canvas:active { cursor: grabbing; }

  /* Barra Superior HUD */
  .hud-top {
    position: absolute; top: 10px; left: 10px; right: 205px;
    display: flex; flex-wrap: wrap; align-items: center; gap: 6px;
    z-index: 20; pointer-events: none;
  }
  .hud-pill {
    pointer-events: auto;
    background: rgba(15, 23, 42, 0.86); backdrop-filter: blur(6px);
    border: 1px solid rgba(148, 163, 184, 0.35); border-radius: 8px;
    padding: 5px 9px; display: flex; align-items: center; gap: 6px; font-size: 12px;
    box-shadow: 0 4px 14px rgba(0,0,0,0.28);
  }
  .hud-pill select, .hud-pill input[type="range"] {
    background: #1e293b; color: #f8fafc; border: 1px solid #475569; border-radius: 5px;
    padding: 3px 6px; font-size: 12px; cursor: pointer;
  }
  .hud-btn {
    pointer-events: auto;
    background: rgba(15, 23, 42, 0.88); color: #e2e8f0;
    border: 1px solid rgba(148, 163, 184, 0.35); border-radius: 7px;
    padding: 5px 9px; font-size: 11.5px; font-weight: 600; cursor: pointer;
    transition: background 0.15s, border-color 0.15s;
  }
  .hud-btn:hover { background: #1e293b; border-color: #38bdf8; }
  .hud-btn.on { background: #0284c7; color: #fff; border-color: #38bdf8; }
  .hud-btn.warn { background: #b45309; color: #fff; border-color: #f59e0b; }

  /* Minimapa 2D (canto superior direito) */
  #minimap-box {
    position: absolute; top: 10px; right: 10px; width: 186px;
    background: rgba(15, 23, 42, 0.90); border: 1px solid rgba(56, 189, 248, 0.55);
    border-radius: 10px; padding: 6px; z-index: 25;
    box-shadow: 0 8px 24px rgba(0,0,0,0.45);
  }
  #minimap-hdr { display: flex; justify-content: space-between; align-items: center; font-size: 10.5px; color: #93c5fd; margin-bottom: 4px; font-weight: 700; }
  #minimap-canvas { width: 172px; height: 150px; background: #020617; border-radius: 6px; display: block; cursor: crosshair; }
  #minimap-coords { font-size: 10px; color: #cbd5e1; margin-top: 4px; text-align: center; font-family: monospace; }

  /* Controles de Caminhada (4 direções) — canto inferior esquerdo */
  #dpad-wrap {
    position: absolute; bottom: 14px; left: 14px; z-index: 25;
    background: rgba(15, 23, 42, 0.84); border: 1px solid rgba(148, 163, 184, 0.38);
    border-radius: 14px; padding: 10px; backdrop-filter: blur(6px);
    box-shadow: 0 10px 28px rgba(0,0,0,0.45);
  }
  .dpad-grid {
    display: grid; grid-template-columns: 52px 52px 52px; grid-template-rows: 46px 46px 46px; gap: 5px;
  }
  .nav-btn {
    background: #1e293b; color: #f8fafc; border: 1px solid #475569; border-radius: 9px;
    font-size: 18px; font-weight: 700; cursor: pointer; display: flex; flex-direction: column;
    align-items: center; justify-content: center; line-height: 1.05; touch-action: none;
    transition: transform 0.06s, background 0.1s;
  }
  .nav-btn span { font-size: 9px; font-weight: 600; color: #94a3b8; margin-top: 1px; }
  .nav-btn:hover { background: #334155; border-color: #38bdf8; }
  .nav-btn:active, .nav-btn.pressed { background: #0284c7; border-color: #7dd3fc; transform: scale(0.95); }
  .nav-btn.pressed span { color: #e0f2fe; }

  /* Controles de Olhar 360° (canto inferior direito) */
  #look-wrap {
    position: absolute; bottom: 14px; right: 14px; z-index: 25;
    background: rgba(15, 23, 42, 0.84); border: 1px solid rgba(148, 163, 184, 0.38);
    border-radius: 14px; padding: 10px; backdrop-filter: blur(6px);
    box-shadow: 0 10px 28px rgba(0,0,0,0.45);
  }
  .pad-title { font-size: 10px; text-transform: uppercase; letter-spacing: 0.06em; color: #94a3b8; text-align: center; margin-bottom: 5px; font-weight: 700; }

  /* Barra inferior central de ajuda & camadas */
  #hud-bottom-center {
    position: absolute; bottom: 14px; left: 50%; transform: translateX(-50%);
    z-index: 22; display: flex; flex-wrap: wrap; justify-content: center; gap: 5px;
    max-width: calc(100% - 400px);
  }
  #vp-loading {
    position: absolute; inset: 0; display: flex; align-items: center; justify-content: center;
    background: rgba(15, 23, 42, 0.92); color: #38bdf8; font-size: 15px; font-weight: 600; z-index: 50;
  }
  /* Mira sutil central */
  #crosshair {
    position: absolute; top: 50%; left: 50%; width: 10px; height: 10px;
    margin-left: -5px; margin-top: -5px; pointer-events: none; z-index: 15; opacity: 0.45;
  }
  #crosshair::before, #crosshair::after {
    content: ''; position: absolute; background: #0f172a; box-shadow: 0 0 2px #fff;
  }
  #crosshair::before { left: 4px; top: 0; width: 2px; height: 10px; }
  #crosshair::after { top: 4px; left: 0; width: 10px; height: 2px; }
</style>
</head>
<body>
<div id="vp-root">
  <div id="vp-loading">⏳ Carregando motor WebGL 3D (Three.js)...</div>
  <canvas id="vp-canvas"></canvas>
  <div id="crosshair"></div>

  <!-- HUD Topo: Teleporte, Altura Olhos, Velocidade, Modo Raio-X e Tela Cheia -->
  <div class="hud-top">
    <div class="hud-pill">
      <span>📍 Ambiente:</span>
      <select id="sel-amb-tp"></select>
    </div>
    <div class="hud-pill">
      <span>👁️ Olhos:</span>
      <input id="rng-eye" type="range" min="0.80" max="2.60" step="0.05" value="1.70" style="width:76px;" />
      <b id="lbl-eye" style="color:#38bdf8; min-width:42px;">1.70m</b>
      <button class="hud-btn" style="padding:2px 6px; font-size:10.5px;" onclick="window.__vpSetEye(1.70)">1.70</button>
      <button class="hud-btn" style="padding:2px 6px; font-size:10.5px;" onclick="window.__vpSetEye(1.20)">1.20</button>
    </div>
    <div class="hud-pill">
      <span>🏃 Vel:</span>
      <input id="rng-spd" type="range" min="0.8" max="6.0" step="0.2" value="2.4" style="width:58px;" />
    </div>
    <button id="btn-xray" class="hud-btn" onclick="window.__vpToggleXray()">🩻 Raio-X MEP</button>
    <button id="btn-col" class="hud-btn on" onclick="window.__vpToggleCol()">🧱 Colisão: ON</button>
    <button id="btn-fs" class="hud-btn" onclick="window.__vpFullscreen()">⛶ Tela Cheia</button>
  </div>

  <!-- Minimapa 2D clicável -->
  <div id="minimap-box">
    <div id="minimap-hdr">
      <span>🗺️ PLANTA (Clique p/ Ir)</span>
      <span id="lbl-bussola">N</span>
    </div>
    <canvas id="minimap-canvas" width="172" height="150"></canvas>
    <div id="minimap-coords">X: 0.00 | Y: 0.00 | Z: 1.70</div>
  </div>

  <!-- D-Pad Caminhar (4 direções) -->
  <div id="dpad-wrap">
    <div class="pad-title">🚶 Andar (ou W A S D)</div>
    <div class="dpad-grid">
      <div></div>
      <button class="nav-btn" data-act="fwd">↑<span>Frente</span></button>
      <div></div>
      <button class="nav-btn" data-act="left">←<span>Esq.</span></button>
      <button class="nav-btn" data-act="back">↓<span>Trás</span></button>
      <button class="nav-btn" data-act="right">→<span>Dir.</span></button>
      <div></div>
      <button class="nav-btn" style="font-size:11px; height:32px; grid-column:1 / span 3;" onclick="window.__vpResetView()">🎯 Nivelar Olhar (0°)</button>
    </div>
  </div>

  <!-- Camadas rápidas no centro inferior -->
  <div id="hud-bottom-center">
    <button class="hud-btn on" data-grp="paredes" onclick="window.__vpToggleGrp(this,'paredes')">Paredes</button>
    <button class="hud-btn on" data-grp="portas" onclick="window.__vpToggleGrp(this,'portas')">Portas</button>
    <button class="hud-btn on" data-grp="gesso" onclick="window.__vpToggleGrp(this,'gesso')">Gesso</button>
    <button class="hud-btn on" data-grp="telhado" onclick="window.__vpToggleGrp(this,'telhado')">Telhado</button>
    <button class="hud-btn on" data-grp="moveis" onclick="window.__vpToggleGrp(this,'moveis')">Móveis</button>
    <button class="hud-btn on" data-grp="humanizacao" onclick="window.__vpToggleGrp(this,'humanizacao')">🛋️ Humanização</button>
    <button class="hud-btn on" data-grp="eletrica" onclick="window.__vpToggleGrp(this,'eletrica')">⚡ Elétrica</button>
    <button class="hud-btn on" data-grp="hidraulica" onclick="window.__vpToggleGrp(this,'hidraulica')">💧 Hidráulica</button>
  </div>

  <!-- Pad Olhar 360° (além de arrastar o mouse em qualquer ponto) -->
  <div id="look-wrap">
    <div class="pad-title">👀 Olhar (ou Arraste)</div>
    <div class="dpad-grid">
      <div></div>
      <button class="nav-btn" data-act="lookUp">▲<span>Cima</span></button>
      <div></div>
      <button class="nav-btn" data-act="lookLeft">↺<span>Girar E</span></button>
      <button class="nav-btn" data-act="lookDown">▼<span>Baixo</span></button>
      <button class="nav-btn" data-act="lookRight">↻<span>Girar D</span></button>
      <button class="nav-btn" style="font-size:11px; height:32px; grid-column:1 / span 3;" onclick="window.__vpFlip180()">🔄 Meia-Volta 180°</button>
    </div>
  </div>
</div>

<script>
const CENA_DATA = __CENA_JSON__;

(function carregarThreeEIniciar() {
  const cdns = [
    'https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js',
    'https://cdn.jsdelivr.net/npm/three@0.128.0/build/three.min.js',
    'https://unpkg.com/three@0.128.0/build/three.min.js'
  ];
  let idx = 0;
  function tentar() {
    if (window.THREE) { iniciarPasseio(); return; }
    if (idx >= cdns.length) {
      document.getElementById('vp-loading').textContent = '⚠️ Não foi possível carregar o Three.js (verifique sua conexão com a internet).';
      return;
    }
    const sc = document.createElement('script');
    sc.src = cdns[idx++];
    sc.onload = function() {
      if (window.THREE) iniciarPasseio(); else tentar();
    };
    sc.onerror = tentar;
    document.head.appendChild(sc);
  }
  tentar();
})();

function iniciarPasseio() {
  const loadingEl = document.getElementById('vp-loading');
  const root = document.getElementById('vp-root');
  const canvas = document.getElementById('vp-canvas');
  const THREE = window.THREE;

  const renderer = new THREE.WebGLRenderer({ canvas: canvas, antialias: true, powerPreference: 'high-performance' });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setSize(root.clientWidth, root.clientHeight);
  renderer.outputEncoding = THREE.sRGBEncoding;

  const scene = new THREE.Scene();
  scene.background = new THREE.Color('#dbeafe');
  scene.fog = new THREE.Fog('#dbeafe', 28, 95);

  const camera = new THREE.PerspectiveCamera(68, root.clientWidth / Math.max(1, root.clientHeight), 0.06, 180);
  camera.rotation.order = 'YXZ';

  // Iluminação arquitetônica equilibrada (dia claro + luz interna suave sem sombras pretas)
  const hemi = new THREE.HemisphereLight('#ffffff', '#cbd5e1', 0.92);
  scene.add(hemi);
  const sun = new THREE.DirectionalLight('#fffbeb', 0.68);
  sun.position.set(18, 28, 16);
  scene.add(sun);
  const fill = new THREE.DirectionalLight('#e0f2fe', 0.34);
  fill.position.set(-16, 12, -18);
  scene.add(fill);

  // Luzes pontuais internas discretas a partir das luminárias do projeto
  (CENA_DATA.luzes || []).forEach(function(lz) {
    const pl = new THREE.PointLight('#fff7ed', 0.28, 7.5, 1.5);
    pl.position.set(lz[0], lz[1], lz[2]);
    scene.add(pl);
  });

  // Plano de terreno suave abaixo da casa
  const bnds = CENA_DATA.bounds || [0, 0, 10, 8];
  const cxB = 0.5 * (bnds[0] + bnds[2]);
  const cyB = 0.5 * (bnds[1] + bnds[3]);
  const spanB = Math.max(24, Math.hypot(bnds[2] - bnds[0], bnds[3] - bnds[1]) * 3.0);
  const ground = new THREE.Mesh(
    new THREE.PlaneGeometry(spanB, spanB),
    new THREE.MeshStandardMaterial({ color: '#cbd5e1', roughness: 0.95, metalness: 0.0 })
  );
  ground.rotation.x = -Math.PI / 2;
  // Posiciona plano base abaixo do elemento mais baixo da cena (suporta subsolos e jardins com Z negativo)
  let minYScene = (CENA_DATA.start ? Number(CENA_DATA.start.z_piso) : 0.0) - 0.16;
  (CENA_DATA.meshes || []).forEach(function(m) {
    const p = m.pos || [];
    for (let k = 1; k < p.length; k += 3) {
      if (p[k] - 0.04 < minYScene) minYScene = p[k] - 0.04;
    }
  });
  ground.position.set(cxB, minYScene - 0.02, -cyB);
  scene.add(ground);

  const grid = new THREE.GridHelper(spanB, Math.min(80, Math.round(spanB)), '#94a3b8', '#cbd5e1');
  grid.position.set(cxB, minYScene - 0.01, -cyB);
  grid.material.opacity = 0.35;
  grid.material.transparent = true;
  scene.add(grid);

  // Monta todos os grupos de malhas BIM
  const grupos3D = {};
  const matsParedes = [];

  function obterGrupo(nome) {
    if (!grupos3D[nome]) {
      const g = new THREE.Group();
      scene.add(g);
      grupos3D[nome] = g;
    }
    return grupos3D[nome];
  }

  (CENA_DATA.meshes || []).forEach(function(m) {
    if (!m.pos || m.pos.length < 9) return;
    const geom = new THREE.BufferGeometry();
    geom.setAttribute('position', new THREE.Float32BufferAttribute(m.pos, 3));
    geom.computeVertexNormals();

    const ehTransp = Number(m.opac) < 0.99;
    const matCfg = {
      color: new THREE.Color(m.cor || '#e2e8f0'),
      roughness: Number(m.rough !== undefined ? m.rough : 0.82),
      metalness: Number(m.metal !== undefined ? m.metal : 0.05),
      side: THREE.DoubleSide,
      transparent: ehTransp,
      opacity: Number(m.opac !== undefined ? m.opac : 1.0),
      depthWrite: !ehTransp
    };
    if (m.emissive) {
      matCfg.emissive = new THREE.Color(m.emissive);
      matCfg.emissiveIntensity = 0.55;
    }
    const mat = new THREE.MeshStandardMaterial(matCfg);
    const mesh = new THREE.Mesh(geom, mat);
    const grp = obterGrupo(m.grupo || 'outros');
    grp.add(mesh);

    if (m.grupo === 'paredes') matsParedes.push(mat);

    // Linhas de aresta sutis para leitura arquitetônica nítida (estilo SketchUp/BIM)
    if (m.bordas && m.pos.length <= 180000) {
      const eGeom = new THREE.EdgesGeometry(geom, 24);
      const eMat = new THREE.LineBasicMaterial({ color: m.bordas, transparent: true, opacity: 0.42 });
      grp.add(new THREE.LineSegments(eGeom, eMat));
    }
  });

  // Estado da Pessoa (em coordenadas BIM X, Y, Z_piso + altura olhos)
  const st = {
    x: CENA_DATA.start ? Number(CENA_DATA.start.x) : cxB,
    y: CENA_DATA.start ? Number(CENA_DATA.start.y) : cyB,
    zPiso: CENA_DATA.start ? Number(CENA_DATA.start.z_piso) : 0.0,
    eyeH: CENA_DATA.start ? Number(CENA_DATA.start.eye_h) : 1.70,
    yaw: 0.0,    // radianos: 0 = olhando Norte (+Y BIM / -Z Three)
    pitch: 0.0,  // radianos: + olha p/ cima, - olha p/ baixo
    speed: 2.4,
    colisao: true,
    xray: false
  };

  // Preenche dropdown de teleporte por ambiente
  const selAmb = document.getElementById('sel-amb-tp');
  const ambs = CENA_DATA.ambientes || [];
  if (ambs.length === 0) {
    selAmb.innerHTML = '<option value="-1">Centro do Projeto</option>';
  } else {
    selAmb.innerHTML = ambs.map(function(a, i) {
      return '<option value="' + i + '">' + a.nome + ' (' + a.area.toFixed(1) + ' m²)</option>';
    }).join('');
    selAmb.addEventListener('change', function() {
      const idxA = parseInt(selAmb.value, 10);
      if (ambs[idxA]) {
        st.x = ambs[idxA].cx;
        st.y = ambs[idxA].cy;
        st.zPiso = ambs[idxA].z_piso;
      }
    });
  }

  // Controles de altura dos olhos e velocidade
  const rngEye = document.getElementById('rng-eye');
  const lblEye = document.getElementById('lbl-eye');
  rngEye.value = st.eyeH.toFixed(2);
  lblEye.textContent = st.eyeH.toFixed(2) + 'm';
  rngEye.addEventListener('input', function() {
    st.eyeH = parseFloat(rngEye.value) || 1.70;
    lblEye.textContent = st.eyeH.toFixed(2) + 'm';
  });
  window.__vpSetEye = function(v) {
    st.eyeH = Number(v);
    rngEye.value = st.eyeH.toFixed(2);
    lblEye.textContent = st.eyeH.toFixed(2) + 'm';
  };

  const rngSpd = document.getElementById('rng-spd');
  rngSpd.addEventListener('input', function() {
    st.speed = parseFloat(rngSpd.value) || 2.4;
  });

  window.__vpResetView = function() { st.pitch = 0.0; };
  window.__vpFlip180 = function() { st.yaw += Math.PI; };

  window.__vpToggleCol = function() {
    st.colisao = !st.colisao;
    const b = document.getElementById('btn-col');
    b.textContent = st.colisao ? '🧱 Colisão: ON' : '👻 Colisão: OFF';
    b.className = st.colisao ? 'hud-btn on' : 'hud-btn warn';
  };

  window.__vpToggleXray = function() {
    st.xray = !st.xray;
    const b = document.getElementById('btn-xray');
    b.className = st.xray ? 'hud-btn warn' : 'hud-btn';
    matsParedes.forEach(function(mt) {
      mt.transparent = st.xray;
      mt.opacity = st.xray ? 0.18 : 1.0;
      mt.depthWrite = !st.xray;
      mt.needsUpdate = true;
    });
  };

  window.__vpToggleGrp = function(btn, grpName) {
    const g = grupos3D[grpName];
    if (!g) return;
    g.visible = !g.visible;
    btn.className = g.visible ? 'hud-btn on' : 'hud-btn';
  };

  window.__vpFullscreen = function() {
    if (!document.fullscreenElement) {
      if (root.requestFullscreen) root.requestFullscreen();
    } else {
      if (document.exitFullscreen) document.exitFullscreen();
    }
  };

  // Ações ativas (botões pressionados + teclado)
  const acts = { fwd: false, back: false, left: false, right: false, lookLeft: false, lookRight: false, lookUp: false, lookDown: false, fast: false };

  document.querySelectorAll('.nav-btn[data-act]').forEach(function(btn) {
    const a = btn.getAttribute('data-act');
    function onDown(e) { e.preventDefault(); acts[a] = true; btn.classList.add('pressed'); }
    function onUp(e) { e.preventDefault(); acts[a] = false; btn.classList.remove('pressed'); }
    btn.addEventListener('pointerdown', onDown);
    btn.addEventListener('pointerup', onUp);
    btn.addEventListener('pointerleave', onUp);
    btn.addEventListener('pointercancel', onUp);
  });

  window.addEventListener('keydown', function(e) {
    const k = e.key.toLowerCase();
    if (k === 'w' || e.key === 'ArrowUp') { acts.fwd = true; e.preventDefault(); }
    else if (k === 's' || e.key === 'ArrowDown') { acts.back = true; e.preventDefault(); }
    else if (k === 'a' || e.key === 'ArrowLeft') { acts.left = true; e.preventDefault(); }
    else if (k === 'd' || e.key === 'ArrowRight') { acts.right = true; e.preventDefault(); }
    else if (k === 'q') { st.zPiso = Math.max(-15.0, st.zPiso - 0.10); }
    else if (k === 'e') { st.zPiso = Math.min(30.0, st.zPiso + 0.10); }
    else if (e.key === 'Shift') { acts.fast = true; }
  });
  window.addEventListener('keyup', function(e) {
    const k = e.key.toLowerCase();
    if (k === 'w' || e.key === 'ArrowUp') acts.fwd = false;
    else if (k === 's' || e.key === 'ArrowDown') acts.back = false;
    else if (k === 'a' || e.key === 'ArrowLeft') acts.left = false;
    else if (k === 'd' || e.key === 'ArrowRight') acts.right = false;
    else if (e.key === 'Shift') acts.fast = false;
  });

  // Olhar 360° arrastando em qualquer ponto do canvas (mouse ou toque)
  let dragging = false;
  let lastPx = 0, lastPy = 0;
  canvas.addEventListener('pointerdown', function(e) {
    dragging = true;
    lastPx = e.clientX;
    lastPy = e.clientY;
    if (canvas.setPointerCapture) canvas.setPointerCapture(e.pointerId);
  });
  canvas.addEventListener('pointermove', function(e) {
    if (!dragging) return;
    const dx = e.clientX - lastPx;
    const dy = e.clientY - lastPy;
    lastPx = e.clientX;
    lastPy = e.clientY;
    st.yaw -= dx * 0.0046;
    st.pitch = Math.max(-1.42, Math.min(1.42, st.pitch - dy * 0.0042));
  });
  function stopDrag() { dragging = false; }
  canvas.addEventListener('pointerup', stopDrag);
  canvas.addEventListener('pointercancel', stopDrag);
  canvas.addEventListener('wheel', function(e) {
    e.preventDefault();
    camera.fov = Math.max(42, Math.min(92, camera.fov + (e.deltaY > 0 ? 3 : -3)));
    camera.updateProjectionMatrix();
  }, { passive: false });

  // Colisão suave 2D (círculo de raio 0.22m contra segmentos de parede)
  const paredes2D = CENA_DATA.paredes_2d || [];
  function resolverColisao(nx, ny) {
    if (!st.colisao || paredes2D.length === 0) return [nx, ny];
    const raio = 0.22;
    let rx = nx, ry = ny;
    for (let iter = 0; iter < 2; iter++) {
      for (let i = 0; i < paredes2D.length; i++) {
        const w = paredes2D[i];
        const x1 = w[0], y1 = w[1], x2 = w[2], y2 = w[3];
        const dx = x2 - x1, dy = y2 - y1;
        const l2 = dx * dx + dy * dy;
        if (l2 < 1e-6) continue;
        let t = ((rx - x1) * dx + (ry - y1) * dy) / l2;
        t = Math.max(0, Math.min(1, t));
        const px = x1 + t * dx, py = y1 + t * dy;
        const ex = rx - px, ey = ry - py;
        const d2 = ex * ex + ey * ey;
        if (d2 < raio * raio && d2 > 1e-9) {
          const d = Math.sqrt(d2);
          const push = raio - d;
          rx += (ex / d) * push;
          ry += (ey / d) * push;
        }
      }
    }
    return [rx, ry];
  }

  // Minimapa 2D interativo (desenho + teleporte ao clicar)
  const mmCanvas = document.getElementById('minimap-canvas');
  const mmCtx = mmCanvas.getContext('2d');
  const mmCoords = document.getElementById('minimap-coords');
  const lblBussola = document.getElementById('lbl-bussola');
  const padM = 1.0;
  const minX = bnds[0] - padM, maxX = bnds[2] + padM;
  const minY = bnds[1] - padM, maxY = bnds[3] + padM;
  const spanX = Math.max(1, maxX - minX), spanY = Math.max(1, maxY - minY);
  const mmScale = Math.min((mmCanvas.width - 14) / spanX, (mmCanvas.height - 14) / spanY);
  const mmOffX = (mmCanvas.width - spanX * mmScale) * 0.5;
  const mmOffY = (mmCanvas.height - spanY * mmScale) * 0.5;

  function bimToMM(bx, by) {
    return [mmOffX + (bx - minX) * mmScale, mmCanvas.height - mmOffY - (by - minY) * mmScale];
  }
  mmCanvas.addEventListener('click', function(e) {
    const rect = mmCanvas.getBoundingClientRect();
    const px = (e.clientX - rect.left) * (mmCanvas.width / rect.width);
    const py = (e.clientY - rect.top) * (mmCanvas.height / rect.height);
    st.x = minX + (px - mmOffX) / mmScale;
    st.y = minY + (mmCanvas.height - mmOffY - py) / mmScale;
  });

  function desenharMinimapa() {
    mmCtx.fillStyle = '#020617';
    mmCtx.fillRect(0, 0, mmCanvas.width, mmCanvas.height);

    // Paredes
    mmCtx.strokeStyle = '#94a3b8';
    mmCtx.lineWidth = 1.3;
    mmCtx.beginPath();
    for (let i = 0; i < paredes2D.length; i++) {
      const w = paredes2D[i];
      const a = bimToMM(w[0], w[1]);
      const b = bimToMM(w[2], w[3]);
      mmCtx.moveTo(a[0], a[1]);
      mmCtx.lineTo(b[0], b[1]);
    }
    mmCtx.stroke();

    // Posição + cone de visão (direção forward em BIM: fx = -sin(yaw), fy = cos(yaw))
    const p = bimToMM(st.x, st.y);
    const fx = -Math.sin(st.yaw);
    const fy = Math.cos(st.yaw);
    const angMM = Math.atan2(-fy, fx);

    mmCtx.fillStyle = 'rgba(56, 189, 248, 0.30)';
    mmCtx.beginPath();
    mmCtx.moveTo(p[0], p[1]);
    mmCtx.arc(p[0], p[1], 20, angMM - 0.52, angMM + 0.52);
    mmCtx.closePath();
    mmCtx.fill();

    mmCtx.fillStyle = '#38bdf8';
    mmCtx.beginPath();
    mmCtx.arc(p[0], p[1], 4.2, 0, Math.PI * 2);
    mmCtx.fill();
    mmCtx.strokeStyle = '#fef08a';
    mmCtx.lineWidth = 1.5;
    mmCtx.stroke();

    // Bússola + coordenadas
    const deg = (((-st.yaw * 180 / Math.PI) % 360) + 360) % 360;
    const dirs = ['N', 'NE', 'L', 'SE', 'S', 'SO', 'O', 'NO'];
    lblBussola.textContent = dirs[Math.round(deg / 45) % 8] + ' ' + Math.round(deg) + '°';
    mmCoords.textContent = 'X:' + st.x.toFixed(2) + ' Y:' + st.y.toFixed(2) + ' Z:' + (st.zPiso + st.eyeH).toFixed(2) + 'm';
  }

  // Redimensionamento responsivo
  function onResize() {
    const w = root.clientWidth || window.innerWidth;
    const h = root.clientHeight || window.innerHeight;
    camera.aspect = w / Math.max(1, h);
    camera.updateProjectionMatrix();
    renderer.setSize(w, h);
  }
  window.addEventListener('resize', onResize);
  document.addEventListener('fullscreenchange', function() { setTimeout(onResize, 60); });
  if (typeof ResizeObserver !== 'undefined') {
    const roVp = new ResizeObserver(function() {
      if ((root.clientWidth || 0) > 100 && (root.clientHeight || 0) > 100) onResize();
    });
    roVp.observe(root);
  }
  setTimeout(onResize, 200);

  // Loop 60 FPS
  loadingEl.style.display = 'none';
  let prevT = performance.now();

  function tick(now) {
    requestAnimationFrame(tick);
    const dt = Math.min(0.06, Math.max(0.001, (now - prevT) / 1000.0));
    prevT = now;

    // Giro pelos botões de olhar
    const rotSpd = 1.75;
    if (acts.lookLeft) st.yaw += rotSpd * dt;
    if (acts.lookRight) st.yaw -= rotSpd * dt;
    if (acts.lookUp) st.pitch = Math.min(1.42, st.pitch + 1.35 * dt);
    if (acts.lookDown) st.pitch = Math.max(-1.42, st.pitch - 1.35 * dt);

    // Caminhada relativa à direção atual do olhar (BIM X, Y)
    const fwdX = -Math.sin(st.yaw);
    const fwdY = Math.cos(st.yaw);
    const rightX = Math.cos(st.yaw);
    const rightY = Math.sin(st.yaw);

    let mx = 0, my = 0;
    if (acts.fwd) { mx += fwdX; my += fwdY; }
    if (acts.back) { mx -= fwdX; my -= fwdY; }
    if (acts.right) { mx += rightX; my += rightY; }
    if (acts.left) { mx -= rightX; my -= rightY; }

    const ml = Math.hypot(mx, my);
    if (ml > 1e-4) {
      const v = st.speed * (acts.fast ? 2.0 : 1.0) * dt;
      const nxt = resolverColisao(st.x + (mx / ml) * v, st.y + (my / ml) * v);
      st.x = nxt[0];
      st.y = nxt[1];
    }

    // Atualiza câmera Three.js (X = bim_x, Y = bim_z, Z = -bim_y)
    camera.position.set(st.x, st.zPiso + st.eyeH, -st.y);
    camera.rotation.y = st.yaw;
    camera.rotation.x = st.pitch;

    renderer.render(scene, camera);
    desenharMinimapa();
  }
  requestAnimationFrame(tick);
}
</script>
</body>
</html>
"""


def renderizar_aba_passeio_3d(
    dados: dict,
    cfg: dict,
    modelo_3d_ativo: dict,
    m3d_mod=None,
    ui_3d_mod=None,
) -> None:
    st.caption(
        "Caminhe por dentro da maquete na **altura dos olhos (1,70 m)** • "
        "Use os **botões das 4 direções** (ou `W A S D` / setas) para andar • "
        "**Clique e arraste** (ou use o pad direito) para olhar em **360°** • "
        "Clique no **minimapa** ou escolha um **ambiente** para teleportar."
    )

    c1, c2, c3 = st.columns([1.2, 1.0, 1.1])
    nomes_ambs = [a["nome"] for a in dados.get("ambientes", [])]
    amb_ini = c1.selectbox(
        "📍 Ambiente inicial do passeio:",
        options=["(Automático — Maior Ambiente)"] + nomes_ambs,
        key="passeio3d_amb_ini",
    )
    alt_olhos = c2.number_input(
        "👁️ Altura inicial dos olhos (m):",
        min_value=0.80,
        max_value=2.60,
        value=1.70,
        step=0.05,
        format="%.2f",
        key="passeio3d_alt_olhos",
    )
    pavs = dados.get("pavimentos", [])
    empilhar = False
    if len(pavs) > 1 and ui_3d_mod is not None and m3d_mod is not None:
        empilhar = c3.toggle(
            f"🏢 Incluir todos os {len(pavs)} pavimentos no passeio",
            value=True,
            key="passeio3d_empilhar",
        )
    else:
        c3.info("💡 Dica: ative **🩻 Raio-X MEP** na barra do passeio para enxergar tubulações e eletrodutos dentro das paredes.")

    modelo_exib = modelo_3d_ativo
    if empilhar and ui_3d_mod is not None and m3d_mod is not None:
        modelo_exib = ui_3d_mod.construir_modelo_3d_empilhado(dados, cfg, m3d_mod, modelo_3d_ativo)

    cena = montar_cena_passeio_json(
        dados,
        cfg,
        modelo_exib,
        altura_olhos_m=float(alt_olhos),
        ambiente_inicial="" if amb_ini.startswith("(") else amb_ini,
    )
    html_out = _TEMPLATE_HTML_PASSEIO_3D.replace("__CENA_JSON__", _safe_json(cena))
    components.html(html_out, height=700)
