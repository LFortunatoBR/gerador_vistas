"""
Aba de Passeio 3D Interativo em Primeira Pessoa — Motor Gráfico HD (WebGL / Three.js).

Recursos:
- Modelos 3D paramétricos arredondados e orgânicos construídos diretamente na GPU
  (camas com travesseiros, sofás com almofadas, poltronas renomadas Eames/Mole/Barcelona/Egg/Costela/Paulistano,
  poltrona de balanço, lareiras ecológicas com chamas, carros com silhueta inclinada, moto, bicicleta,
  árvores/palmeiras orgânicas, pessoas, pets e esquadrias com alizares interno/externo);
- Texturas PBR procedurais geradas em memória (madeira, linho/tecido, couro, pedra, inox escovado,
  folhagem, reboco e telha) + sombras suaves (PCFSoftShadowMap) + ACESFilmic Tone Mapping;
- Seletor instantâneo de qualidade/desempenho: Leve / Médio / Alto (sem recarregar o app);
- Seletor de horário do sol (Manhã, Meio-dia, Tarde e Noite com céu estrelado e luminárias internas acesas);
- Exportação direta da cena humanizada em `.GLB` (glTF 2.0 binário) pronta para Blender 5.2 (Cycles/Eevee);
- Navegação 1ª pessoa (WASD/setas + D-Pad + arrastar 360° + Q/E p/ subsolos/pavimentos + minimapa clicável).
"""

import json
import math
import streamlit as st
import streamlit.components.v1 as components

try:
    from catalogos import catalogo_humanizacao as chum
except Exception:
    chum = None


# Paleta arquitetônica realista + tipo de textura procedural para o passeio em 1ª pessoa
_ESTILOS_CAMADAS = {
    "paredes":            {"grupo": "paredes",    "cor": "#f1f5f9", "opac": 1.00, "bordas": "#94a3b8", "metal": 0.02, "rough": 0.90, "tex": "plaster"},
    "vergas":             {"grupo": "paredes",    "cor": "#e2e8f0", "opac": 1.00, "bordas": "#94a3b8", "metal": 0.02, "rough": 0.90, "tex": "plaster"},
    "laje_piso":          {"grupo": "piso",       "cor": "#d6cfc2", "opac": 1.00, "bordas": "#a8a29e", "metal": 0.04, "rough": 0.72, "tex": "stone"},
    "laje_sup":           {"grupo": "teto",       "cor": "#e2e8f0", "opac": 1.00, "bordas": "#94a3b8", "metal": 0.02, "rough": 0.90, "tex": "plaster"},
    "gesso":              {"grupo": "gesso",      "cor": "#ffffff", "opac": 1.00, "bordas": "#cbd5e1", "metal": 0.00, "rough": 0.94, "tex": ""},
    "gesso_complexo":     {"grupo": "gesso",      "cor": "#f8fafc", "opac": 1.00, "bordas": "#94a3b8", "metal": 0.00, "rough": 0.92, "tex": ""},
    "pilares":            {"grupo": "estrutura",  "cor": "#cbd5e1", "opac": 1.00, "bordas": "#64748b", "metal": 0.05, "rough": 0.85, "tex": "plaster"},
    "vigas":              {"grupo": "estrutura",  "cor": "#cbd5e1", "opac": 1.00, "bordas": "#64748b", "metal": 0.05, "rough": 0.85, "tex": "plaster"},
    "soleiras":           {"grupo": "piso",       "cor": "#334155", "opac": 1.00, "bordas": "#0f172a", "metal": 0.15, "rough": 0.30, "tex": "stone"},
    "escadas":            {"grupo": "estrutura",  "cor": "#b08968", "opac": 1.00, "bordas": "#5c3d24", "metal": 0.05, "rough": 0.62, "tex": "wood"},
    "rampas":             {"grupo": "piso",       "cor": "#cbd5e1", "opac": 1.00, "bordas": "#64748b", "metal": 0.05, "rough": 0.78, "tex": "stone"},
    "piscinas":           {"grupo": "piso",       "cor": "#e2e8f0", "opac": 1.00, "bordas": "#94a3b8", "metal": 0.04, "rough": 0.65, "tex": "stone"},
    "piscina_agua":       {"grupo": "piso",       "cor": "#38bdf8", "opac": 0.64, "bordas": "",        "metal": 0.10, "rough": 0.10, "tex": ""},
    "terreno_platos":     {"grupo": "piso",       "cor": "#65a30d", "opac": 1.00, "bordas": "#4d7c0f", "metal": 0.00, "rough": 0.94, "tex": "foliage"},
    "alizares":           {"grupo": "portas",     "cor": "#8b6343", "opac": 1.00, "bordas": "#3f2e21", "metal": 0.04, "rough": 0.55, "tex": "wood"},
    "portas":             {"grupo": "portas",     "cor": "#9a6b47", "opac": 0.42, "bordas": "#5c3a21", "metal": 0.05, "rough": 0.58, "tex": "wood"},
    "janelas":            {"grupo": "janelas",    "cor": "#7dd3fc", "opac": 0.28, "bordas": "#1e293b", "metal": 0.25, "rough": 0.12, "tex": ""},
    "telhado":            {"grupo": "telhado",    "cor": "#b45332", "opac": 1.00, "bordas": "#6b2b14", "metal": 0.06, "rough": 0.78, "tex": "roof"},
    "telhado_oitoes":     {"grupo": "telhado",    "cor": "#e2e8f0", "opac": 1.00, "bordas": "#94a3b8", "metal": 0.02, "rough": 0.88, "tex": "plaster"},
    "moveis":             {"grupo": "moveis",     "cor": "#b08968", "opac": 1.00, "bordas": "#5c3d24", "metal": 0.04, "rough": 0.62, "tex": "wood"},
    "bancadas":           {"grupo": "moveis",     "cor": "#1e293b", "opac": 1.00, "bordas": "#0f172a", "metal": 0.18, "rough": 0.24, "tex": "stone"},
    "moveis_internos":    {"grupo": "moveis",     "cor": "#d4a373", "opac": 1.00, "bordas": "#8d6e63", "metal": 0.02, "rough": 0.70, "tex": "wood"},
    "marmoraria":         {"grupo": "moveis",     "cor": "#1f2937", "opac": 1.00, "bordas": "#030712", "metal": 0.22, "rough": 0.22, "tex": "stone"},
    "humanizacao":        {"grupo": "humanizacao","cor": "#8b5cf6", "opac": 1.00, "bordas": "#4c1d95", "metal": 0.05, "rough": 0.70, "tex": ""},
    "led_indireto":       {"grupo": "eletrica",   "cor": "#fde047", "opac": 1.00, "bordas": "",        "metal": 0.00, "rough": 0.20, "emissive": "#facc15", "tex": ""},
    "iluminacao":         {"grupo": "eletrica",   "cor": "#fef08a", "opac": 1.00, "bordas": "#ca8a04", "metal": 0.10, "rough": 0.25, "emissive": "#fde047", "tex": ""},
    "eletrica":           {"grupo": "eletrica",   "cor": "#ef4444", "opac": 1.00, "bordas": "#7f1d1d", "metal": 0.10, "rough": 0.50, "tex": ""},
    "quadros_eletricos":  {"grupo": "eletrica",   "cor": "#2563eb", "opac": 1.00, "bordas": "#1e3a8a", "metal": 0.25, "rough": 0.40, "tex": "metal"},
    "hvac":               {"grupo": "eletrica",   "cor": "#e2e8f0", "opac": 1.00, "bordas": "#0891b2", "metal": 0.15, "rough": 0.35, "tex": ""},
    "hidro_equipamentos": {"grupo": "hidraulica", "cor": "#0284c7", "opac": 0.90, "bordas": "#0c4a6e", "metal": 0.10, "rough": 0.45, "tex": ""},
    "hidro_pontos":       {"grupo": "hidraulica", "cor": "#38bdf8", "opac": 0.92, "bordas": "#0369a1", "metal": 0.20, "rough": 0.35, "tex": "metal"},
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
    """Gera prismas quadrangulares leves em 3D ao longo de cada polilinha de tubulação/eletroduto."""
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


def _coletar_descritores_humanizacao_gpu(dados: dict, cfg: dict, empilhar_pavimentos: bool = False) -> list[dict]:
    """
    Serializa apenas os parâmetros compactos de cada bloco de humanização (~180 bytes por bloco)
    para que o motor Three.js construa geometria curva/orgânica de alta definição direto na GPU.
    """
    if chum is None:
        return []
    cat = chum.CATALOGO_HUMANIZACAO
    pal = chum.PALETA_CORES_HUMANIZACAO

    fontes: list[tuple[list, list, float]] = []
    pavs = [p for p in (dados.get("pavimentos") or []) if p.get("ativo", True)]
    if empilhar_pavimentos and len(pavs) > 1:
        for pav in sorted(pavs, key=lambda p: int(p.get("ordem", 1))):
            fontes.append((
                pav.get("humanizacao") or [],
                pav.get("ambientes") or [],
                float(pav.get("z_piso_base", 0.0)),
            ))
    else:
        fontes.append((
            dados.get("humanizacao") or [],
            dados.get("ambientes") or [],
            float(cfg.get("nivel_piso_base", 0.0)),
        ))

    out: list[dict] = []
    for lista_h, ambs_h, z_piso_pad in fontes:
        amb_map = {str(a.get("nome") or ""): a for a in ambs_h}
        for idx, o in enumerate(lista_h, start=1):
            if not o.get("ativo", True):
                continue
            mod = str(o.get("modelo") or "")
            if mod == "Mesa de Centro":
                mod = "Mesa de Centro Retangular"
            if mod not in cat:
                mod = next(iter(cat.keys()))
            sp = cat[mod]
            amb = amb_map.get(str(o.get("ambiente") or ""), {})
            z0 = float(amb.get("nivel_piso", z_piso_pad)) + float(o.get("z_base", sp.get("z_base", 0.0)))
            cor_nome = str(o.get("cor") or sp.get("cor_padrao", "Linho Fendi"))
            cor_hex = cor_nome if cor_nome.startswith("#") else pal.get(cor_nome, "#c7b8a3")
            out.append({
                "id": str(o.get("id") or f"HUM{idx:02d}"),
                "modelo": mod,
                "forma": str(sp.get("forma") or "box"),
                "cat": str(sp.get("categoria") or ""),
                "cx": round(float(o.get("cx", 2.0)), 4),
                "cy": round(float(o.get("cy", 2.0)), 4),
                "z0": round(z0, 4),
                "w": round(max(0.10, float(o.get("largura", sp["largura"]))), 3),
                "d": round(max(0.03, float(o.get("profundidade", sp["profundidade"]))), 3),
                "h": round(max(0.01, float(o.get("altura", sp["altura"]))), 3),
                "rot": round(float(o.get("rotacao_graus", 0.0)) % 360.0, 1),
                "sx": -1 if o.get("espelhar_x", False) else 1,
                "sy": -1 if o.get("espelhar_y", False) else 1,
                "lug": max(0, min(14, int(o.get("qtd_lugares", sp.get("qtd_lugares", 0)) or 0))),
                "cor": cor_hex,
                "cor_nm": cor_nome,
                "cor2": str(sp.get("cor_sec") or "#e2e8f0"),
                "cor3": str(sp.get("cor_det") or "#334155"),
                "ai_w": round(max(0.0, float(o.get("alizar_int_larg", sp.get("alizar_int_larg", 0.0)) or 0.0)), 4),
                "ai_e": round(max(0.0, float(o.get("alizar_int_esp", sp.get("alizar_int_esp", 0.0)) or 0.0)), 4),
                "ae_w": round(max(0.0, float(o.get("alizar_ext_larg", sp.get("alizar_ext_larg", 0.0)) or 0.0)), 4),
                "ae_e": round(max(0.0, float(o.get("alizar_ext_esp", sp.get("alizar_ext_esp", 0.0)) or 0.0)), 4),
                "eh_jan": ("Janela" in mod) or (float(o.get("z_base", sp.get("z_base", 0.0))) > 0.12),
            })
    return out


def _cor_temp_luz(temp_cor: str) -> str:
    s = str(temp_cor or "").upper()
    if "2700" in s or "EXTRA" in s:
        return "#ffd28a"
    if "3000" in s or "QUENTE" in s:
        return "#ffe2ad"
    if "4000" in s or "NEUTR" in s:
        return "#fff5e4"
    if "6000" in s or "6500" in s or "FRIO" in s:
        return "#e0f2fe"
    return "#ffe4b5"


def montar_cena_passeio_json(
    dados: dict,
    cfg: dict,
    modelo_3d: dict,
    altura_olhos_m: float = 1.70,
    ambiente_inicial: str = "",
    empilhar_pavimentos: bool = False,
    qualidade_inicial: str = "medio",
    horario_inicial: str = "meio_dia",
) -> dict:
    """Serializa a maquete BIM + descritores HD de humanização + tubulações + ambientes para Three.js."""
    malhas = modelo_3d.get("malhas") or {}
    meshes_out: list[dict] = []

    hum_gpu = _coletar_descritores_humanizacao_gpu(dados, cfg, empilhar_pavimentos=empilhar_pavimentos)
    usar_hum_gpu = len(hum_gpu) > 0
    tem_hum_colorida = bool(modelo_3d.get("humanizacao_3d"))

    for chave, est in _ESTILOS_CAMADAS.items():
        if chave == "humanizacao" and (usar_hum_gpu or tem_hum_colorida):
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
                "tex": est.get("tex", ""),
                "pos": tris,
            })

    # Fallback: se não houver catálogo GPU disponível, usa malhas coloridas pré-geradas
    if (not usar_hum_gpu) and tem_hum_colorida:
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
                    "tex": "",
                    "pos": tris_h,
                })

    # Tubulações Hidrossanitárias 3D (AF / AQ / ESG / AP)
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
                "tex": "",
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
                "tex": "",
                "pos": tris_e,
            })

    paredes_2d = []
    for w in dados.get("paredes", []):
        x1, y1, x2, y2 = float(w["x1"]), float(w["y1"]), float(w["x2"]), float(w["y2"])
        if math.hypot(x2 - x1, y2 - y1) >= 0.04:
            paredes_2d.append([round(x1, 3), round(y1, 3), round(x2, 3), round(y2, 3)])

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

    # Coleta luminárias reais (teto, perfis LED e abajures) — multi-pavimentos quando empilhado
    luzes_out = []
    pavs_at_l = [p for p in (dados.get("pavimentos") or []) if p.get("ativo", True)]
    if empilhar_pavimentos and len(pavs_at_l) > 1:
        fontes_luz = [
            (
                p.get("iluminacao") or [],
                p.get("gesso_complexo") or [],
                p.get("ambientes") or [],
                float(p.get("z_piso_base", 0.0)),
            )
            for p in sorted(pavs_at_l, key=lambda x: int(x.get("ordem", 1)))
        ]
    else:
        fontes_luz = [(
            dados.get("iluminacao") or [],
            dados.get("gesso_complexo") or [],
            dados.get("ambientes") or [],
            z_base_cfg,
        )]

    pts_luz_bim = []
    for il_list, gs_list, amb_list_l, z_p_ref in fontes_luz:
        for il in il_list:
            if not il.get("ativo", True):
                continue
            ix, iy = float(il.get("cx", 0.0)), float(il.get("cy", 0.0))
            iz = float(il.get("altura_z", z_p_ref + 2.65)) - 0.12
            pot_w = float(il.get("potencia_w", 12.0) or 12.0) * max(1, int(il.get("qtd_no_ponto", 1) or 1))
            if il.get("linear"):
                pot_w *= max(0.5, float(il.get("comprimento_m", 1.5) or 1.5))
            tx, ty, tz = _bim_para_three(ix, iy, iz)
            luzes_out.append({
                "x": tx, "y": ty, "z": tz,
                "cor": _cor_temp_luz(il.get("temp_cor", "3000K")),
                "int": round(max(0.75, min(1.65, 0.80 + pot_w / 35.0)), 2),
                "dist": 9.5,
                "tipo": "lum",
            })
            pts_luz_bim.append((ix, iy, iz))

        for gs in gs_list:
            if not gs.get("ativo", True) or not gs.get("tem_led_indireto", False):
                continue
            gx, gy = float(gs.get("cx", 0.0)), float(gs.get("cy", 0.0))
            gz = float(gs.get("altura_z", z_p_ref + 2.60)) - 0.10
            tx, ty, tz = _bim_para_three(gx, gy, gz)
            luzes_out.append({
                "x": tx, "y": ty, "z": tz,
                "cor": "#ffd89b",
                "int": 0.95,
                "dist": 8.0,
                "tipo": "led",
            })
            pts_luz_bim.append((gx, gy, gz))

        # Fallback inteligente para o modo Noite: ambientes sem luminária cadastrada recebem luz suave no teto
        for a_l in amb_list_l:
            ax, ay = float(a_l.get("cx", 0.0)), float(a_l.get("cy", 0.0))
            az = float(a_l.get("nivel_piso", z_p_ref)) + float(a_l.get("altura_gesso", 2.70)) - 0.18
            ja_coberto = any(math.hypot(ax - px, ay - py) < 3.4 and abs(az - pz) < 2.2 for px, py, pz in pts_luz_bim)
            if not ja_coberto:
                tx, ty, tz = _bim_para_three(ax, ay, az)
                luzes_out.append({
                    "x": tx, "y": ty, "z": tz,
                    "cor": "#ffe4b5",
                    "int": 1.05,
                    "dist": 9.0,
                    "tipo": "amb",
                })
                pts_luz_bim.append((ax, ay, az))

    # Abajures / Luminárias de Piso posicionados na Humanização também acendem à noite!
    for h_g in hum_gpu:
        if h_g.get("forma") == "luminaria_piso":
            tx, ty, tz = _bim_para_three(h_g["cx"], h_g["cy"], h_g["z0"] + h_g["h"] - 0.16)
            luzes_out.append({
                "x": tx, "y": ty, "z": tz,
                "cor": "#ffcf87",
                "int": 1.10,
                "dist": 6.5,
                "tipo": "abajur",
            })

    # Limita a 18 luzes pontuais (priorizando luminárias reais e abajures) para manter 60 FPS na GPU
    prio_luz = {"lum": 0, "abajur": 1, "led": 2, "amb": 3}
    luzes_out.sort(key=lambda item: prio_luz.get(item.get("tipo", "amb"), 9))
    luzes_out = luzes_out[:18]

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
        "hum_gpu": hum_gpu,
        "paredes_2d": paredes_2d,
        "ambientes": ambientes_out,
        "luzes": luzes_out,
        "bounds": [round(float(b[0]), 2), round(float(b[1]), 2), round(float(b[2]), 2), round(float(b[3]), 2)],
        "qualidade": str(qualidade_inicial or "medio"),
        "horario": str(horario_inicial or "meio_dia"),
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

  .hud-top {
    position: absolute; top: 10px; left: 10px; right: 204px;
    display: flex; flex-wrap: wrap; align-items: center; gap: 6px;
    z-index: 20; pointer-events: none;
  }
  .hud-pill {
    pointer-events: auto;
    display: flex; align-items: center; gap: 5px;
    background: rgba(15, 23, 42, 0.88); backdrop-filter: blur(6px);
    border: 1px solid rgba(148, 163, 184, 0.35); border-radius: 8px;
    padding: 4px 8px; font-size: 11.5px; box-shadow: 0 4px 14px rgba(0,0,0,0.28);
  }
  .hud-pill select {
    background: #1e293b; color: #f8fafc; border: 1px solid #475569; border-radius: 5px;
    padding: 3px 6px; font-size: 11.5px; max-width: 150px;
  }
  .hud-btn {
    pointer-events: auto;
    background: rgba(15, 23, 42, 0.88); color: #e2e8f0;
    border: 1px solid rgba(148, 163, 184, 0.38); border-radius: 7px;
    padding: 5px 8px; font-size: 11.5px; font-weight: 600; cursor: pointer;
    transition: background 0.15s, border-color 0.15s;
  }
  .hud-btn:hover { background: #1e293b; border-color: #38bdf8; }
  .hud-btn.on { background: #0284c7; color: #fff; border-color: #38bdf8; }
  .hud-btn.warn { background: #b45309; color: #fff; border-color: #f59e0b; }
  .hud-btn.ok { background: #15803d; color: #fff; border-color: #4ade80; }

  .q-seg { display: inline-flex; gap: 2px; }
  .q-btn {
    background: #1e293b; color: #cbd5e1; border: 1px solid #475569; border-radius: 5px;
    padding: 3px 6px; font-size: 10.5px; font-weight: 600; cursor: pointer;
  }
  .q-btn.active { background: #0284c7; color: #fff; border-color: #7dd3fc; }

  #minimap-box {
    position: absolute; top: 10px; right: 10px; width: 184px;
    background: rgba(15, 23, 42, 0.90); border: 1px solid rgba(56, 189, 248, 0.55);
    border-radius: 10px; padding: 6px; z-index: 25; box-shadow: 0 8px 24px rgba(0,0,0,0.45);
  }
  #minimap-hdr { display: flex; justify-content: space-between; align-items: center; font-size: 10.5px; color: #93c5fd; margin-bottom: 4px; font-weight: 700; }
  #minimap-canvas { width: 172px; height: 150px; background: #020617; border-radius: 6px; display: block; cursor: crosshair; }
  #minimap-coords { font-size: 10px; color: #cbd5e1; text-align: center; margin-top: 4px; font-family: monospace; }

  #dpad-wrap {
    position: absolute; left: 14px; bottom: 14px; z-index: 25;
    background: rgba(15, 23, 42, 0.84); border: 1px solid rgba(148, 163, 184, 0.38);
    border-radius: 12px; padding: 8px; backdrop-filter: blur(5px);
    box-shadow: 0 10px 28px rgba(0,0,0,0.45);
  }
  .pad-title { font-size: 10px; text-transform: uppercase; letter-spacing: 0.04em; color: #93c5fd; text-align: center; margin-bottom: 5px; font-weight: 700; }
  .dpad-grid {
    display: grid; grid-template-columns: 52px 52px 52px; grid-template-rows: 46px 46px 46px; gap: 5px;
  }
  .nav-btn {
    background: #1e293b; color: #f8fafc; border: 1px solid #475569; border-radius: 9px;
    font-size: 15px; font-weight: 700; cursor: pointer; display: flex; flex-direction: column;
    align-items: center; justify-content: center; line-height: 1.05; touch-action: none;
    transition: transform 0.06s, background 0.1s;
  }
  .nav-btn span { font-size: 9px; font-weight: 500; color: #94a3b8; margin-top: 1px; }
  .nav-btn:hover { background: #334155; border-color: #38bdf8; }
  .nav-btn:active, .nav-btn.pressed { background: #0284c7; border-color: #7dd3fc; transform: scale(0.95); }
  .nav-btn:active span, .nav-btn.pressed span { color: #e0f2fe; }

  #look-wrap {
    position: absolute; right: 14px; bottom: 14px; z-index: 25;
    background: rgba(15, 23, 42, 0.84); border: 1px solid rgba(148, 163, 184, 0.38);
    border-radius: 12px; padding: 8px; backdrop-filter: blur(5px);
    box-shadow: 0 10px 28px rgba(0,0,0,0.45);
  }

  #hud-bottom-center {
    position: absolute; left: 50%; bottom: 14px; transform: translateX(-50%);
    display: flex; flex-wrap: wrap; justify-content: center; gap: 5px; max-width: 52%;
    z-index: 20;
  }

  #vp-loading {
    position: absolute; inset: 0; display: flex; align-items: center; justify-content: center;
    background: rgba(15, 23, 42, 0.92); color: #38bdf8; font-size: 15px; font-weight: 600; z-index: 50;
  }
  #vp-toast {
    position: absolute; top: 56px; left: 50%; transform: translateX(-50%);
    background: rgba(15, 23, 42, 0.94); color: #4ade80; border: 1px solid #22c55e;
    border-radius: 8px; padding: 6px 14px; font-size: 12px; font-weight: 600;
    z-index: 60; display: none; box-shadow: 0 8px 24px rgba(0,0,0,0.45);
  }
  #crosshair {
    position: absolute; top: 50%; left: 50%; width: 10px; height: 10px;
    margin-left: -5px; margin-top: -5px; pointer-events: none; z-index: 10; opacity: 0.45;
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
  <div id="vp-loading">⏳ Carregando motor gráfico HD WebGL (Three.js)...</div>
  <div id="vp-toast"></div>
  <canvas id="vp-canvas"></canvas>
  <div id="crosshair"></div>

  <!-- HUD Topo -->
  <div class="hud-top">
    <div class="hud-pill">
      <span>📍 Ambiente:</span>
      <select id="sel-amb-tp"></select>
    </div>
    <div class="hud-pill">
      <span>👁️ Olhos:</span>
      <input id="rng-eye" type="range" min="0.80" max="2.60" step="0.05" value="1.70" style="width:68px;" />
      <b id="lbl-eye" style="color:#38bdf8; min-width:40px;">1.70m</b>
      <button class="hud-btn" style="padding:2px 5px; font-size:10px;" onclick="window.__vpSetEye(1.70)">1.70</button>
      <button class="hud-btn" style="padding:2px 5px; font-size:10px;" onclick="window.__vpSetEye(1.20)">1.20</button>
    </div>
    <div class="hud-pill">
      <span>🏃 Vel:</span>
      <input id="rng-spd" type="range" min="0.8" max="6.0" step="0.2" value="2.4" style="width:52px;" />
    </div>
    <div class="hud-pill">
      <span>🎨 Qualidade:</span>
      <div class="q-seg">
        <button id="qbtn-leve" class="q-btn" onclick="window.__vpSetQualidade('leve')">⚡ Leve</button>
        <button id="qbtn-medio" class="q-btn active" onclick="window.__vpSetQualidade('medio')">✨ Médio</button>
        <button id="qbtn-alto" class="q-btn" onclick="window.__vpSetQualidade('alto')">💎 Alto</button>
      </div>
    </div>
    <div class="hud-pill">
      <span>☀️ Sol:</span>
      <div class="q-seg">
        <button id="hbtn-manha" class="q-btn" onclick="window.__vpSetHorario('manha')" title="Manhã (~08:30 — Sol Leste)">🌅 Manhã</button>
        <button id="hbtn-meio_dia" class="q-btn active" onclick="window.__vpSetHorario('meio_dia')" title="Meio-dia (~12:30 — Sol Alto)">☀️ Meio-dia</button>
        <button id="hbtn-tarde" class="q-btn" onclick="window.__vpSetHorario('tarde')" title="Tarde (~16:45 — Golden Hour Oeste)">🌇 Tarde</button>
        <button id="hbtn-noite" class="q-btn" onclick="window.__vpSetHorario('noite')" title="Noite (~21:30 — Luminárias Acesas)">🌙 Noite</button>
      </div>
      <button id="btn-luzes" class="q-btn" onclick="window.__vpToggleLuzes()" title="Ligar/Desligar luminárias internas (Tecla L)">💡 Auto</button>
    </div>
    <button id="btn-xray" class="hud-btn" onclick="window.__vpToggleXray()">🩻 Raio-X MEP</button>
    <button id="btn-col" class="hud-btn on" onclick="window.__vpToggleCol()">🧱 Colisão: ON</button>
    <button id="btn-glb" class="hud-btn ok" onclick="window.__vpExportarGLB()" title="Baixar cena completa em glTF binário (.glb) pronta para abrir no Blender">📦 Exportar .GLB</button>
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

  <!-- D-Pad Caminhar -->
  <div id="dpad-wrap">
    <div class="pad-title">🚶 Andar (W A S D • Q/E Z)</div>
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

  <!-- Camadas rápidas -->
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

  <!-- Pad Olhar 360° -->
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
      document.getElementById('vp-loading').textContent = '⚠️ Não foi possível carregar o Three.js (verifique sua conexão).';
      return;
    }
    const sc = document.createElement('script');
    sc.src = cdns[idx++];
    sc.onload = function() { if (window.THREE) iniciarPasseio(); else tentar(); };
    sc.onerror = tentar;
    document.head.appendChild(sc);
  }
  tentar();
})();

function iniciarPasseio() {
  const loadingEl = document.getElementById('vp-loading');
  const toastEl = document.getElementById('vp-toast');
  const root = document.getElementById('vp-root');
  const canvas = document.getElementById('vp-canvas');
  const THREE = window.THREE;

  let toastTimer = null;
  function showToast(msg, okColor) {
    toastEl.textContent = msg;
    toastEl.style.color = okColor || '#4ade80';
    toastEl.style.borderColor = okColor || '#22c55e';
    toastEl.style.display = 'block';
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(function() { toastEl.style.display = 'none'; }, 3600);
  }

  // ============================================================================
  // 1. RENDERER PBR + TONE MAPPING ACES FILMIC + SOMBRAS SUAVES
  // ============================================================================
  const renderer = new THREE.WebGLRenderer({ canvas: canvas, antialias: true, powerPreference: 'high-performance' });
  renderer.setSize(root.clientWidth || window.innerWidth, root.clientHeight || window.innerHeight);
  renderer.outputEncoding = THREE.sRGBEncoding;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.08;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;

  const scene = new THREE.Scene();
  scene.background = new THREE.Color('#d8ecfe');
  scene.fog = new THREE.Fog('#dceeff', 32, 115);

  const camera = new THREE.PerspectiveCamera(68, (root.clientWidth || 800) / Math.max(1, root.clientHeight || 600), 0.06, 200);
  camera.rotation.order = 'YXZ';

  // ============================================================================
  // 2. GERADOR DE TEXTURAS PBR PROCEDURAIS EM CANVAS (0 KB DE DOWNLOAD!)
  // ============================================================================
  function criarCanvasTex(size, drawFn, repX, repY, isColor) {
    const c = document.createElement('canvas');
    c.width = size; c.height = size;
    const g = c.getContext('2d');
    drawFn(g, size);
    const t = new THREE.CanvasTexture(c);
    t.wrapS = THREE.RepeatWrapping;
    t.wrapT = THREE.RepeatWrapping;
    t.repeat.set(repX || 1, repY || 1);
    if (isColor) t.encoding = THREE.sRGBEncoding;
    t.anisotropy = Math.min(4, renderer.capabilities.getMaxAnisotropy() || 1);
    return t;
  }

  // Pseudo-random determinístico para texturas limpas e consistentes
  function prng(seed) {
    let s = seed | 0;
    return function() {
      s = (s + 0x6D2B79F5) | 0;
      let t = Math.imul(s ^ (s >>> 15), 1 | s);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  const TEX = {
    wood: criarCanvasTex(256, function(g, S) {
      g.fillStyle = '#d8d2c9'; g.fillRect(0, 0, S, S);
      const rnd = prng(101);
      for (let y = 0; y < S; y++) {
        const wave = Math.sin(y * 0.14) * 14 + Math.sin(y * 0.04) * 10;
        const v = Math.max(145, Math.min(248, Math.round(212 + wave + (rnd() - 0.5) * 14)));
        g.fillStyle = 'rgb(' + v + ',' + Math.round(v * 0.96) + ',' + Math.round(v * 0.91) + ')';
        g.fillRect(0, y, S, 1);
      }
      g.strokeStyle = 'rgba(90, 62, 36, 0.14)';
      for (let k = 0; k < 28; k++) {
        const yy = rnd() * S;
        g.beginPath(); g.moveTo(0, yy);
        g.bezierCurveTo(S * 0.33, yy + (rnd() - 0.5) * 10, S * 0.66, yy + (rnd() - 0.5) * 10, S, yy);
        g.stroke();
      }
    }, 1, 1, true),

    fabric: criarCanvasTex(128, function(g, S) {
      g.fillStyle = '#e5e5e5'; g.fillRect(0, 0, S, S);
      const rnd = prng(202);
      for (let i = 0; i < S; i += 4) {
        g.fillStyle = 'rgba(0,0,0,' + (0.04 + rnd() * 0.04).toFixed(3) + ')';
        g.fillRect(0, i, S, 2);
        g.fillStyle = 'rgba(255,255,255,' + (0.05 + rnd() * 0.04).toFixed(3) + ')';
        g.fillRect(i, 0, 2, S);
      }
    }, 3, 3, true),

    leather: criarCanvasTex(128, function(g, S) {
      g.fillStyle = '#dcdcdc'; g.fillRect(0, 0, S, S);
      const rnd = prng(303);
      for (let k = 0; k < 420; k++) {
        const x = rnd() * S, y = rnd() * S, r = 1.5 + rnd() * 3.5;
        const v = Math.round(195 + (rnd() - 0.5) * 38);
        g.fillStyle = 'rgba(' + v + ',' + v + ',' + v + ',0.35)';
        g.beginPath(); g.arc(x, y, r, 0, Math.PI * 2); g.fill();
      }
    }, 2, 2, true),

    stone: criarCanvasTex(256, function(g, S) {
      g.fillStyle = '#d9dce0'; g.fillRect(0, 0, S, S);
      const rnd = prng(404);
      for (let k = 0; k < 2200; k++) {
        const x = rnd() * S, y = rnd() * S, sz = 1 + rnd() * 2.5;
        const v = Math.round(170 + rnd() * 80);
        g.fillStyle = 'rgba(' + v + ',' + v + ',' + v + ',0.35)';
        g.fillRect(x, y, sz, sz);
      }
      g.strokeStyle = 'rgba(255,255,255,0.16)'; g.lineWidth = 1.2;
      for (let k = 0; k < 8; k++) {
        g.beginPath(); g.moveTo(rnd() * S, rnd() * S);
        g.quadraticCurveTo(rnd() * S, rnd() * S, rnd() * S, rnd() * S);
        g.stroke();
      }
    }, 1, 1, true),

    metal: criarCanvasTex(128, function(g, S) {
      g.fillStyle = '#e2e8f0'; g.fillRect(0, 0, S, S);
      const rnd = prng(505);
      for (let y = 0; y < S; y++) {
        const v = Math.round(215 + (rnd() - 0.5) * 26);
        g.fillStyle = 'rgb(' + v + ',' + v + ',' + v + ')';
        g.fillRect(0, y, S, 1);
      }
    }, 1, 2, true),

    foliage: criarCanvasTex(128, function(g, S) {
      g.fillStyle = '#c8dcc8'; g.fillRect(0, 0, S, S);
      const rnd = prng(606);
      for (let k = 0; k < 340; k++) {
        const x = rnd() * S, y = rnd() * S, rx = 3 + rnd() * 6, ry = 2 + rnd() * 4;
        const v = Math.round(165 + rnd() * 85);
        g.fillStyle = 'rgba(' + Math.round(v * 0.88) + ',' + v + ',' + Math.round(v * 0.85) + ',0.55)';
        g.beginPath(); g.ellipse(x, y, rx, ry, rnd() * Math.PI, 0, Math.PI * 2); g.fill();
      }
    }, 2, 2, true),

    plaster: criarCanvasTex(128, function(g, S) {
      g.fillStyle = '#f2f2f2'; g.fillRect(0, 0, S, S);
      const rnd = prng(707);
      for (let k = 0; k < 900; k++) {
        const v = Math.round(226 + (rnd() - 0.5) * 24);
        g.fillStyle = 'rgba(' + v + ',' + v + ',' + v + ',0.40)';
        g.fillRect(rnd() * S, rnd() * S, 2, 2);
      }
    }, 2, 2, true),

    roof: criarCanvasTex(128, function(g, S) {
      g.fillStyle = '#d4c8c0'; g.fillRect(0, 0, S, S);
      for (let y = 0; y < S; y += 16) {
        g.fillStyle = 'rgba(0,0,0,0.14)'; g.fillRect(0, y, S, 3);
        g.fillStyle = 'rgba(255,255,255,0.10)'; g.fillRect(0, y + 3, S, 4);
      }
      for (let x = 0; x < S; x += 22) {
        g.fillStyle = 'rgba(0,0,0,0.08)'; g.fillRect(x, 0, 2, S);
      }
    }, 2, 2, true),

    contactShadow: (function() {
      const c = document.createElement('canvas');
      c.width = 128; c.height = 128;
      const g = c.getContext('2d');
      const gr = g.createRadialGradient(64, 64, 8, 64, 64, 60);
      gr.addColorStop(0.0, 'rgba(15, 23, 42, 0.36)');
      gr.addColorStop(0.55, 'rgba(15, 23, 42, 0.16)');
      gr.addColorStop(1.0, 'rgba(15, 23, 42, 0.00)');
      g.fillStyle = gr;
      g.fillRect(0, 0, 128, 128);
      const t = new THREE.CanvasTexture(c);
      return t;
    })()
  };

  // ============================================================================
  // 3. ILUMINAÇÃO ARQUITETÔNICA + SKY DOME + SOMBRA SOLAR CONFIGURÁVEL
  // ============================================================================
  const bnds = CENA_DATA.bounds || [0, 0, 10, 8];
  const cxB = 0.5 * (bnds[0] + bnds[2]);
  const cyB = 0.5 * (bnds[1] + bnds[3]);
  const spanB = Math.max(26, Math.hypot(bnds[2] - bnds[0], bnds[3] - bnds[1]) * 3.0);

  const hemi = new THREE.HemisphereLight('#f0f9ff', '#b8b0a4', 0.88);
  scene.add(hemi);

  const sun = new THREE.DirectionalLight('#fff7e6', 0.92);
  sun.position.set(cxB + 18, 28, -cyB + 16);
  sun.target.position.set(cxB, 0, -cyB);
  scene.add(sun.target);
  sun.castShadow = true;
  const shExt = Math.max(14, Math.hypot(bnds[2] - bnds[0], bnds[3] - bnds[1]) * 0.85);
  sun.shadow.camera.left = -shExt;
  sun.shadow.camera.right = shExt;
  sun.shadow.camera.top = shExt;
  sun.shadow.camera.bottom = -shExt;
  sun.shadow.camera.near = 2.0;
  sun.shadow.camera.far = 85.0;
  sun.shadow.bias = -0.0006;
  sun.shadow.normalBias = 0.025;
  sun.shadow.mapSize.set(1024, 1024);
  scene.add(sun);

  const fill = new THREE.DirectionalLight('#dbeafe', 0.36);
  fill.position.set(cxB - 16, 12, -cyB - 18);
  scene.add(fill);

  // Disco visual do Sol / Lua no céu (helper excluído da exportação .GLB)
  const sunOrb = new THREE.Mesh(
    new THREE.SphereGeometry(2.8, 16, 12),
    new THREE.MeshBasicMaterial({ color: '#fff7d6', fog: false })
  );
  sunOrb.userData.isHelper = true;
  scene.add(sunOrb);

  // Céu estrelado discreto (visível somente no modo Noite, excluído do .GLB)
  const starPos = [];
  const rndStar = prng(909);
  for (let ks = 0; ks < 260; ks++) {
    const th = rndStar() * Math.PI * 2;
    const ph = Math.acos(0.14 + rndStar() * 0.85);
    const rs = 92.0;
    starPos.push(cxB + rs * Math.sin(ph) * Math.cos(th), rs * Math.cos(ph), -cyB + rs * Math.sin(ph) * Math.sin(th));
  }
  const starGeom = new THREE.BufferGeometry();
  starGeom.setAttribute('position', new THREE.Float32BufferAttribute(starPos, 3));
  const starField = new THREE.Points(
    starGeom,
    new THREE.PointsMaterial({ color: '#e2e8f0', size: 0.75, sizeAttenuation: true, fog: false, transparent: true, opacity: 0.85 })
  );
  starField.visible = false;
  starField.userData.isHelper = true;
  scene.add(starField);

  // Luzes pontuais internas (luminárias, perfis LED, abajures e fallback de ambientes)
  const luzesInternas = [];
  const halosLuz = [];
  const haloGeom = new THREE.SphereGeometry(0.055, 10, 8);
  (CENA_DATA.luzes || []).forEach(function(lz) {
    const lx = Array.isArray(lz) ? lz[0] : Number(lz.x || 0);
    const ly = Array.isArray(lz) ? lz[1] : Number(lz.y || 2.5);
    const lz3 = Array.isArray(lz) ? lz[2] : Number(lz.z || 0);
    const corL = Array.isArray(lz) ? '#ffe4b5' : (lz.cor || '#ffe4b5');
    const baseInt = Array.isArray(lz) ? 1.0 : Number(lz.int || 1.0);
    const distL = Array.isArray(lz) ? 9.0 : Number(lz.dist || 9.0);
    const tipoL = Array.isArray(lz) ? 'lum' : (lz.tipo || 'lum');

    const pl = new THREE.PointLight(corL, 0.25, distL, 1.55);
    pl.position.set(lx, ly, lz3);
    pl.userData.baseInt = baseInt;
    pl.userData.tipoLuz = tipoL;
    scene.add(pl);
    luzesInternas.push(pl);

    // Pequeno bulbo luminoso visível quando aceso (para luminárias reais e fallback no teto)
    if (tipoL === 'lum' || tipoL === 'amb') {
      const hMat = new THREE.MeshBasicMaterial({ color: corL, transparent: true, opacity: 0.90 });
      const hMesh = new THREE.Mesh(haloGeom, hMat);
      hMesh.position.set(lx, ly + 0.06, lz3);
      hMesh.visible = false;
      hMesh.userData.isHelper = true;
      scene.add(hMesh);
      halosLuz.push(hMesh);
    }
  });

  // Plano de terreno suave abaixo do elemento mais baixo (suporta subsolos e jardins com Z negativo!)
  let minYScene = (CENA_DATA.start ? Number(CENA_DATA.start.z_piso) : 0.0) - 0.16;
  (CENA_DATA.meshes || []).forEach(function(m) {
    const p = m.pos || [];
    for (let k = 1; k < p.length; k += 3) {
      if (p[k] - 0.04 < minYScene) minYScene = p[k] - 0.04;
    }
  });
  (CENA_DATA.hum_gpu || []).forEach(function(h) {
    if (Number(h.z0 || 0) - 0.04 < minYScene) minYScene = Number(h.z0 || 0) - 0.04;
  });

  const ground = new THREE.Mesh(
    new THREE.PlaneGeometry(spanB, spanB),
    new THREE.MeshStandardMaterial({ color: '#cbd5e1', roughness: 0.96, metalness: 0.0 })
  );
  ground.rotation.x = -Math.PI / 2;
  ground.position.set(cxB, minYScene - 0.02, -cyB);
  ground.receiveShadow = true;
  ground.userData.isHelper = true;
  scene.add(ground);

  const grid = new THREE.GridHelper(spanB, Math.min(80, Math.round(spanB)), '#94a3b8', '#cbd5e1');
  grid.position.set(cxB, minYScene - 0.01, -cyB);
  grid.material.opacity = 0.30;
  grid.material.transparent = true;
  grid.userData.isHelper = true;
  scene.add(grid);

  // ============================================================================
  // 4. GRUPOS BIM ARQUITETÔNICOS COM AUTO-UV TRIPLANAR PARA TEXTURAS PBR!
  // ============================================================================
  const grupos3D = {};
  const matsParedes = [];
  const matsArqComTex = [];
  const matsEmissivosLuz = [];
  const linhasBordasArq = [];

  function obterGrupo(nome) {
    if (!grupos3D[nome]) {
      const g = new THREE.Group();
      g.name = 'grupo_' + nome;
      scene.add(g);
      grupos3D[nome] = g;
    }
    return grupos3D[nome];
  }

  function gerarUVTriplanar(geom, escalaUV) {
    const pos = geom.attributes.position;
    const norm = geom.attributes.normal;
    if (!pos || !norm) return;
    const uvs = new Float32Array(pos.count * 2);
    const s = escalaUV || 0.55;
    for (let i = 0; i < pos.count; i++) {
      const x = pos.getX(i), y = pos.getY(i), z = pos.getZ(i);
      const ax = Math.abs(norm.getX(i)), ay = Math.abs(norm.getY(i)), az = Math.abs(norm.getZ(i));
      if (ay >= ax && ay >= az) {
        uvs[i * 2] = x * s; uvs[i * 2 + 1] = z * s;
      } else if (ax >= az) {
        uvs[i * 2] = z * s; uvs[i * 2 + 1] = y * s;
      } else {
        uvs[i * 2] = x * s; uvs[i * 2 + 1] = y * s;
      }
    }
    geom.setAttribute('uv', new THREE.BufferAttribute(uvs, 2));
  }

  (CENA_DATA.meshes || []).forEach(function(m) {
    if (!m.pos || m.pos.length < 9) return;
    const geom = new THREE.BufferGeometry();
    geom.setAttribute('position', new THREE.Float32BufferAttribute(m.pos, 3));
    geom.computeVertexNormals();
    if (m.tex && TEX[m.tex]) {
      gerarUVTriplanar(geom, m.tex === 'roof' ? 0.85 : (m.tex === 'wood' ? 0.90 : 0.45));
    }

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
    if (m.emissive) {
      matsEmissivosLuz.push(mat);
    }
    if (m.tex && TEX[m.tex]) {
      matsArqComTex.push({ mat: mat, texKey: m.tex, bump: (m.tex === 'wood' || m.tex === 'stone' || m.tex === 'roof') ? 0.015 : 0.006 });
    }

    const mesh = new THREE.Mesh(geom, mat);
    mesh.name = m.id || 'bim_mesh';
    mesh.castShadow = !ehTransp && m.grupo !== 'piso' && m.grupo !== 'gesso';
    mesh.receiveShadow = !ehTransp;
    const grp = obterGrupo(m.grupo || 'outros');
    grp.add(mesh);

    if (m.grupo === 'paredes') matsParedes.push(mat);

    if (m.bordas && m.pos.length <= 180000) {
      const eGeom = new THREE.EdgesGeometry(geom, 26);
      const eMat = new THREE.LineBasicMaterial({ color: m.bordas, transparent: true, opacity: 0.28 });
      const ls = new THREE.LineSegments(eGeom, eMat);
      ls.userData.isEdge = true;
      grp.add(ls);
      linhasBordasArq.push(ls);
    }
  });

  // ============================================================================
  // 5. MOTOR PROCEDURAL HD DE HUMANIZAÇÃO NA GPU (CURVAS, ALMOFADAS & PBR)
  // ============================================================================
  let qualidadeAtual = CENA_DATA.qualidade || 'medio';
  const matCache = {};
  const luzesFogo = [];

  function obterMat(corHex, kind, opac, emissiveHex) {
    const useTex = (qualidadeAtual !== 'leve');
    const useBump = (qualidadeAtual === 'alto');
    const key = [corHex, kind || 'std', opac || 1, emissiveHex || '', useTex ? 1 : 0, useBump ? 1 : 0].join('|');
    if (matCache[key]) return matCache[key];

    const op = opac !== undefined ? opac : 1.0;
    const tr = op < 0.99;
    let rough = 0.72, metal = 0.04, texKey = '';
    if (kind === 'wood') { rough = 0.56; metal = 0.03; texKey = 'wood'; }
    else if (kind === 'fabric') { rough = 0.88; metal = 0.0; texKey = 'fabric'; }
    else if (kind === 'leather') { rough = 0.42; metal = 0.06; texKey = 'leather'; }
    else if (kind === 'stone') { rough = 0.48; metal = 0.08; texKey = 'stone'; }
    else if (kind === 'metal') { rough = 0.26; metal = 0.78; texKey = 'metal'; }
    else if (kind === 'chrome') { rough = 0.16; metal = 0.90; texKey = 'metal'; }
    else if (kind === 'paint') { rough = 0.22; metal = 0.48; texKey = ''; }
    else if (kind === 'glass') { rough = 0.08; metal = 0.15; texKey = ''; }
    else if (kind === 'foliage') { rough = 0.86; metal = 0.0; texKey = 'foliage'; }
    else if (kind === 'rubber') { rough = 0.88; metal = 0.04; texKey = ''; }
    else if (kind === 'skin') { rough = 0.76; metal = 0.0; texKey = ''; }
    else if (kind === 'water') { rough = 0.10; metal = 0.10; texKey = ''; }
    else if (kind === 'flame') { rough = 0.20; metal = 0.0; texKey = ''; }

    const cfg = {
      color: new THREE.Color(corHex || '#cbd5e1'),
      roughness: rough,
      metalness: metal,
      side: THREE.DoubleSide,
      transparent: tr,
      opacity: op,
      depthWrite: !tr
    };
    if (useTex && texKey && TEX[texKey]) {
      cfg.map = TEX[texKey];
      if (useBump) {
        cfg.bumpMap = TEX[texKey];
        cfg.bumpScale = (kind === 'fabric' || kind === 'leather') ? 0.008 : 0.014;
      }
    }
    if (emissiveHex) {
      cfg.emissive = new THREE.Color(emissiveHex);
      cfg.emissiveIntensity = kind === 'flame' ? 1.25 : 0.65;
    }
    const m = new THREE.MeshStandardMaterial(cfg);
    if (emissiveHex && kind !== 'flame') {
      matsEmissivosLuz.push(m);
    }
    matCache[key] = m;
    return m;
  }

  function inferirTipoMatPorCor(corNm, defKind) {
    const s = String(corNm || '').toLowerCase();
    if (s.indexOf('madeira') >= 0 || s.indexOf('freij') >= 0 || s.indexOf('nogueira') >= 0) return 'wood';
    if (s.indexOf('couro') >= 0) return 'leather';
    if (s.indexOf('inox') >= 0 || s.indexOf('alum') >= 0 || s.indexOf('prata') >= 0) return 'metal';
    if (s.indexOf('verde') >= 0) return defKind === 'foliage' ? 'foliage' : 'fabric';
    if (s.indexOf('linho') >= 0 || s.indexOf('bege') >= 0) return 'fabric';
    return defKind || 'std';
  }

  function makeRoundedBoxGeom(w, h, d, rIn) {
    const r = Math.min(rIn || 0.03, w * 0.28, h * 0.28, d * 0.28);
    if (qualidadeAtual === 'leve' || r < 0.006) {
      return new THREE.BoxGeometry(Math.max(0.005, w), Math.max(0.005, h), Math.max(0.005, d));
    }
    const segs = qualidadeAtual === 'alto' ? 4 : 2;
    const iw = Math.max(0.004, w - 2 * r), ih = Math.max(0.004, h - 2 * r), id = Math.max(0.004, d - 2 * r);
    const hw = iw / 2, hh = ih / 2;
    const sh = new THREE.Shape();
    sh.moveTo(-hw, -hh);
    sh.lineTo(hw, -hh);
    sh.lineTo(hw, hh);
    sh.lineTo(-hw, hh);
    sh.closePath();
    const geom = new THREE.ExtrudeGeometry(sh, {
      depth: id,
      bevelEnabled: true,
      bevelSegments: segs,
      steps: 1,
      bevelSize: r,
      bevelThickness: r
    });
    geom.center();
    return geom;
  }

  function posicoesCadeirasRet(w, d, nL) {
    if (nL <= 0) return [];
    if (nL === 1) return [[0, -d / 2 - 0.25, 0]];
    if (nL === 2) return [[0, -d / 2 - 0.25, 0], [0, d / 2 + 0.25, 180]];
    const out = [];
    if (nL === 4 && Math.abs(w - d) < 0.25) {
      return [[0, -d / 2 - 0.25, 0], [0, d / 2 + 0.25, 180], [-w / 2 - 0.25, 0, 270], [w / 2 + 0.25, 0, 90]];
    }
    const temP = (nL >= 6 && nL % 2 === 0) || (nL % 2 === 1);
    const nP = (temP && nL >= 6) ? 2 : (nL % 2 === 1 ? 1 : 0);
    const nLad = Math.max(0, nL - nP);
    const nTop = Math.ceil(nLad / 2), nBot = nLad - nTop;
    for (let k = 0; k < nTop; k++) out.push([-w / 2 + (k + 0.5) * (w / Math.max(1, nTop)), d / 2 + 0.25, 180]);
    for (let k = 0; k < nBot; k++) out.push([-w / 2 + (k + 0.5) * (w / Math.max(1, nBot)), -d / 2 - 0.25, 0]);
    if (nP >= 1) out.push([-w / 2 - 0.25, 0, 270]);
    if (nP >= 2) out.push([w / 2 + 0.25, 0, 90]);
    return out;
  }

  function posicoesCadeirasRed(diam, nL) {
    const out = [];
    const r = diam / 2 + 0.25;
    for (let k = 0; k < nL; k++) {
      const a = 2 * Math.PI * k / nL;
      out.push([r * Math.cos(a), r * Math.sin(a), a * 180 / Math.PI + 90]);
    }
    return out;
  }

  function construirBlocoHumanizacaoHD(o) {
    const grp = new THREE.Group();
    grp.name = o.id + '_' + o.forma;
    grp.position.set(o.cx, o.z0, -o.cy);
    grp.rotation.y = Number(o.rot || 0) * Math.PI / 180.0;
    grp.scale.set(o.sx || 1, 1, o.sy || 1);

    const w = o.w, d = o.d, h = o.h;
    const hw = w / 2, hd = d / 2;
    const f = o.forma;
    const c1 = o.cor, c2 = o.cor2, c3 = o.cor3;
    const segC = qualidadeAtual === 'alto' ? 20 : (qualidadeAtual === 'medio' ? 14 : 8);
    const segS = qualidadeAtual === 'alto' ? 14 : (qualidadeAtual === 'medio' ? 10 : 6);
    const castSh = (qualidadeAtual !== 'leve') && (f !== 'tapete');

    // Helpers em coordenadas locais BIM (lx, ly, lz_centro) -> Three (lx, lz, -ly)
    function addMesh(geom, mat, lx, ly, lz, rx, ry, rz, noShadow) {
      const mesh = new THREE.Mesh(geom, mat);
      mesh.position.set(lx, lz, -ly);
      if (rx) mesh.rotation.x = rx;
      if (ry) mesh.rotation.y = ry;
      if (rz) mesh.rotation.z = rz;
      mesh.castShadow = castSh && !noShadow;
      mesh.receiveShadow = !noShadow;
      grp.add(mesh);
      return mesh;
    }
    function boxB(x0, y0, x1, y1, z0, z1, mat, rBevel) {
      const bw = Math.abs(x1 - x0), bd = Math.abs(y1 - y0), bh = Math.abs(z1 - z0);
      if (bw < 0.004 || bd < 0.004 || bh < 0.004) return null;
      const g = (rBevel && rBevel > 0) ? makeRoundedBoxGeom(bw, bh, bd, rBevel) : new THREE.BoxGeometry(bw, bh, bd);
      return addMesh(g, mat, 0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1));
    }
    function cylB(lx, ly, rBot, rTop, z0, z1, mat, segs) {
      const bh = z1 - z0;
      if (bh < 0.004 || Math.max(rBot, rTop) < 0.002) return null;
      return addMesh(new THREE.CylinderGeometry(rTop, rBot, bh, segs || segC), mat, lx, ly, 0.5 * (z0 + z1));
    }
    function sphB(lx, ly, lz, rx, ry, rz, mat, segs) {
      const m = addMesh(new THREE.SphereGeometry(1.0, segs || segS, Math.max(5, Math.round((segs || segS) * 0.75))), mat, lx, ly, lz);
      m.scale.set(rx, rz, ry);
      return m;
    }
    function wheelB(lx, ly, lz, raio, larg, matPneu, matAro) {
      const gP = new THREE.CylinderGeometry(raio, raio, larg, segC);
      gP.rotateZ(Math.PI / 2);
      addMesh(gP, matPneu, lx, ly, lz);
      const gA = new THREE.CylinderGeometry(raio * 0.58, raio * 0.58, larg + 0.012, Math.max(8, segC - 4));
      gA.rotateZ(Math.PI / 2);
      addMesh(gA, matAro, lx, ly, lz);
    }

    function addCadeiraHD(ccx, ccy, cangDeg, matEst, matPerna, cw, cd, hAss, hTot) {
      const sub = new THREE.Group();
      sub.position.set(ccx, 0, -ccy);
      sub.rotation.y = cangDeg * Math.PI / 180.0;
      const hwC = cw / 2, hdC = cd / 2;
      // 4 pés torneados
      [[-hwC + 0.04, -hdC + 0.04], [hwC - 0.04, -hdC + 0.04], [-hwC + 0.04, hdC - 0.04], [hwC - 0.04, hdC - 0.04]].forEach(function(pt) {
        const leg = new THREE.Mesh(new THREE.CylinderGeometry(0.014, 0.020, hAss, 8), matPerna);
        leg.position.set(pt[0], hAss / 2, -pt[1]);
        leg.castShadow = castSh; leg.receiveShadow = true;
        sub.add(leg);
      });
      // Assento arredondado
      const seat = new THREE.Mesh(makeRoundedBoxGeom(cw, 0.065, cd, 0.02), matEst);
      seat.position.set(0, hAss, 0);
      seat.castShadow = castSh; seat.receiveShadow = true;
      sub.add(seat);
      // Encosto levemente inclinado (-Y local -> +Z Three)
      const hEnc = Math.max(0.22, hTot - hAss);
      const back = new THREE.Mesh(makeRoundedBoxGeom(cw * 0.96, hEnc, 0.055, 0.018), matEst);
      back.position.set(0, hAss + hEnc / 2, hdC - 0.03);
      back.rotation.x = 0.11;
      back.castShadow = castSh; back.receiveShadow = true;
      sub.add(back);
      grp.add(sub);
    }

    // Sombra de contato suave sob o bloco (exceto itens de parede/bancada elevada ou esquadrias)
    if (f.indexOf('esq_') !== 0 && f !== 'tv' && f !== 'quadro' && f !== 'tapete' && o.z0 <= 0.15) {
      const shM = new THREE.Mesh(
        new THREE.PlaneGeometry(w * 1.18, d * 1.18),
        new THREE.MeshBasicMaterial({ map: TEX.contactShadow, transparent: true, depthWrite: false, opacity: 0.72 })
      );
      shM.rotation.x = -Math.PI / 2;
      shM.position.set(0, 0.005, 0);
      shM.userData.isHelper = true;
      grp.add(shM);
    }

    const mPrim = obterMat(c1, inferirTipoMatPorCor(o.cor_nm, 'fabric'));
    const mWood = obterMat(c3 || '#6b4423', 'wood');
    const mMetal = obterMat('#334155', 'metal');
    const mChrome = obterMat('#cbd5e1', 'chrome');
    const mWhite = obterMat('#f8fafc', 'fabric');

    // ---------------- 1. DORMITÓRIO ----------------
    if (f === 'cama') {
      const mCab = obterMat(c1, inferirTipoMatPorCor(o.cor_nm, 'fabric'));
      const mEd = obterMat(c1, 'fabric');
      // 4 pés madeira
      [[-hw + 0.08, -hd + 0.08], [hw - 0.08, -hd + 0.08], [-hw + 0.08, hd - 0.16], [hw - 0.08, hd - 0.16]].forEach(function(pt) {
        cylB(pt[0], pt[1], 0.022, 0.032, 0, 0.08, mWood, 8);
      });
      // Box estofado + colchão branco arredondado + edredom dobrado + manta
      boxB(-hw, -hd, hw, hd - 0.08, 0.08, 0.30, obterMat(c3, 'fabric'), 0.015);
      boxB(-hw + 0.02, -hd + 0.02, hw - 0.02, hd - 0.10, 0.30, 0.54, mWhite, 0.045);
      boxB(-hw - 0.01, -hd - 0.01, hw + 0.01, 0.18 * d, 0.51, 0.59, mEd, 0.035);
      boxB(-hw - 0.02, -hd + 0.08, hw + 0.02, -hd + 0.42, 0.57, 0.62, obterMat(c3, 'fabric'), 0.02);
      // Cabeceira estofada com painéis verticais
      boxB(-hw - 0.05, hd - 0.10, hw + 0.05, hd, 0.0, h, mCab, 0.025);
      // Travesseiros macios (elipsoides!)
      const nTr = w < 1.15 ? 1 : 2;
      const tw = (w - 0.22 - (nTr - 1) * 0.08) / nTr;
      for (let k = 0; k < nTr; k++) {
        const px = -hw + 0.11 + tw / 2 + k * (tw + 0.08);
        sphB(px, hd - 0.30, 0.61, tw * 0.48, 0.18, 0.095, mWhite);
        sphB(px, hd - 0.50, 0.61, tw * 0.34, 0.11, 0.085, mEd);
      }
    } else if (f === 'beliche') {
      const mEst = obterMat(c1, 'wood');
      [[-hw + 0.03, -hd + 0.03], [hw - 0.03, -hd + 0.03], [-hw + 0.03, hd - 0.03], [hw - 0.03, hd - 0.03]].forEach(function(pt) {
        boxB(pt[0] - 0.03, pt[1] - 0.03, pt[0] + 0.03, pt[1] + 0.03, 0, h, mEst, 0.008);
      });
      [0.30, 1.24].forEach(function(zb) {
        boxB(-hw + 0.03, -hd + 0.03, hw - 0.03, hd - 0.03, zb - 0.08, zb, mEst, 0.008);
        boxB(-hw + 0.04, -hd + 0.04, hw - 0.04, hd - 0.04, zb, zb + 0.17, mWhite, 0.035);
        sphB(0, hd - 0.26, zb + 0.21, hw * 0.68, 0.16, 0.08, mWhite);
      });
      boxB(-hw + 0.04, -hd, hw - 0.04, -hd + 0.035, 1.44, h - 0.04, mEst, 0.006);
      // Escada lateral
      for (let k = 0; k < 5; k++) {
        boxB(hw - 0.03, -hd + 0.25, hw + 0.04, -hd + 0.65, 0.26 + k * 0.28, 0.30 + k * 0.28, mEst, 0.005);
      }
    } else if (f === 'berco') {
      const mB = obterMat(c1, 'wood');
      boxB(-hw + 0.04, -hd + 0.04, hw - 0.04, hd - 0.04, 0.30, 0.46, mWhite, 0.03);
      boxB(-hw, -hd, hw, hd, 0.24, 0.30, mB, 0.008);
      boxB(-hw, -hd, hw, hd, h - 0.05, h, mB, 0.01);
      for (let k = 0; k <= 8; k++) {
        const yy = -hd + 0.04 + k * ((d - 0.08) / 8);
        cylB(-hw + 0.02, yy, 0.01, 0.01, 0.28, h - 0.04, mB, 6);
        cylB(hw - 0.02, yy, 0.01, 0.01, 0.28, h - 0.04, mB, 6);
      }
      [[-hw + 0.02, -hd + 0.02], [hw - 0.02, -hd + 0.02], [-hw + 0.02, hd - 0.02], [hw - 0.02, hd - 0.02]].forEach(function(pt) {
        cylB(pt[0], pt[1], 0.018, 0.022, 0, h, mB, 8);
      });

    // ---------------- 2. SOFÁS & POLTRONAS ----------------
    } else if (f === 'sofa_reto') {
      const mS = obterMat(c1, inferirTipoMatPorCor(o.cor_nm, 'fabric'));
      const mEnc = obterMat(c2, 'fabric');
      const br = Math.min(0.16, w * 0.10), enc = Math.min(0.24, d * 0.26);
      [[-hw + 0.08, -hd + 0.08], [hw - 0.08, -hd + 0.08], [-hw + 0.08, hd - 0.08], [hw - 0.08, hd - 0.08]].forEach(function(pt) {
        cylB(pt[0], pt[1], 0.018, 0.028, 0, 0.11, mWood, 8);
      });
      boxB(-hw, -hd + 0.03, hw, hd, 0.11, 0.27, mS, 0.02);
      // Braços arredondados
      boxB(-hw, -hd + 0.02, -hw + br, hd, 0.24, 0.64, mS, 0.035);
      boxB(hw - br, -hd + 0.02, hw, hd, 0.24, 0.64, mS, 0.035);
      // Encosto traseiro
      boxB(-hw + br, hd - 0.14, hw - br, hd, 0.24, h * 0.90, mS, 0.03);
      // Almofadas individuais de assento + encosto inclinado
      const nA = Math.max(2, Math.min(6, o.lug || 3));
      const spA = (w - 2 * br) / nA;
      for (let k = 0; k < nA; k++) {
        const ax0 = -hw + br + k * spA + 0.012, ax1 = -hw + br + (k + 1) * spA - 0.012;
        boxB(ax0, -hd, ax1, hd - enc + 0.04, 0.27, 0.45, mS, 0.045);
        const bk = boxB(ax0 + 0.01, hd - enc - 0.04, ax1 - 0.01, hd - 0.11, 0.44, h, mEnc, 0.055);
        if (bk) bk.rotation.x = -0.14;
      }
      // 2 almofadas decorativas nos cantos
      sphB(-hw + br + 0.14, hd - enc - 0.10, 0.56, 0.16, 0.09, 0.16, obterMat(c3, 'fabric'));
      sphB(hw - br - 0.14, hd - enc - 0.10, 0.56, 0.16, 0.09, 0.16, obterMat(c3, 'fabric'));

    } else if (f === 'sofa_l') {
      const mS = obterMat(c1, inferirTipoMatPorCor(o.cor_nm, 'fabric'));
      const mEnc = obterMat(c2, 'fabric');
      const br = 0.16, enc = 0.24;
      const profC = Math.min(0.95, d * 0.56), largCh = Math.min(1.05, w * 0.38);
      const yFc = hd - profC, xChl = hw - largCh;
      // Base principal + chaise
      boxB(-hw, yFc + 0.03, hw, hd, 0.10, 0.26, mS, 0.02);
      boxB(xChl, -hd + 0.03, hw, yFc + 0.04, 0.10, 0.26, mS, 0.02);
      // Braços & estrutura traseira
      boxB(-hw, yFc + 0.02, -hw + br, hd, 0.24, 0.64, mS, 0.035);
      boxB(hw - br, -hd + 0.04, hw, hd, 0.24, 0.62, mS, 0.035);
      boxB(-hw + br, hd - 0.14, hw - br, hd, 0.24, h * 0.90, mS, 0.03);
      // Almofadas corpo principal + chaise longa
      const nD = Math.max(2, Math.min(5, o.lug || 4));
      const spD = (w - 2 * br) / nD;
      for (let k = 0; k < nD; k++) {
        const ax0 = -hw + br + k * spD + 0.012, ax1 = -hw + br + (k + 1) * spD - 0.012;
        const yF = (0.5 * (ax0 + ax1) >= xChl) ? -hd : yFc;
        boxB(ax0, yF, ax1, hd - enc + 0.04, 0.26, 0.45, mS, 0.045);
        const bk = boxB(ax0 + 0.01, hd - enc - 0.04, ax1 - 0.01, hd - 0.11, 0.44, h, mEnc, 0.055);
        if (bk) bk.rotation.x = -0.14;
      }

    } else if (f === 'poltrona') {
      const mP = obterMat(c1, inferirTipoMatPorCor(o.cor_nm, 'leather'));
      const br = Math.min(0.13, w * 0.16), enc = Math.min(0.20, d * 0.25);
      [[-hw + 0.08, -hd + 0.08], [hw - 0.08, -hd + 0.08], [-hw + 0.08, hd - 0.08], [hw - 0.08, hd - 0.08]].forEach(function(pt) {
        cylB(pt[0], pt[1], 0.016, 0.024, 0, 0.16, mWood, 8);
      });
      boxB(-hw, -hd + 0.02, hw, hd, 0.16, 0.30, mP, 0.02);
      boxB(-hw + br, -hd, hw - br, hd - enc + 0.04, 0.28, 0.45, mP, 0.045);
      boxB(-hw, -hd + 0.02, -hw + br, hd, 0.26, 0.62, mP, 0.035);
      boxB(hw - br, -hd + 0.02, hw, hd, 0.26, 0.62, mP, 0.035);
      const bk = boxB(-hw + br, hd - enc, hw - br, hd, 0.42, h, mP, 0.05);
      if (bk) bk.rotation.x = -0.14;

    } else if (f === 'poltrona_balanco') {
      const mP = obterMat(c1, inferirTipoMatPorCor(o.cor_nm, 'fabric'));
      const mW = obterMat(c2, 'wood');
      // Dois arcos curvos de balanço reais (TorusGeometry!)
      [-hw + 0.03, hw - 0.03].forEach(function(sx) {
        const arcG = new THREE.TorusGeometry(hd * 1.35, 0.024, 8, 22, 1.35);
        arcG.rotateY(Math.PI / 2);
        addMesh(arcG, mW, sx, 0, hd * 1.35 + 0.02, 0, 0, -Math.PI / 2 - 1.35 / 2);
        cylB(sx, -hd * 0.45, 0.016, 0.018, 0.07, 0.58, mW, 8);
        cylB(sx, hd * 0.45, 0.016, 0.018, 0.07, 0.58, mW, 8);
        boxB(sx - 0.025, -hd * 0.55, sx + 0.025, hd * 0.55, 0.56, 0.61, mW, 0.014);
      });
      const stM = boxB(-hw + 0.05, -hd * 0.58, hw - 0.05, hd * 0.48, 0.34, 0.47, mP, 0.04);
      if (stM) stM.rotation.x = 0.08;
      const bkM = boxB(-hw + 0.05, hd * 0.28, hw - 0.05, hd * 0.54, 0.45, h, mP, 0.05);
      if (bkM) bkM.rotation.x = -0.20;

    // ---------------- 3. POLTRONAS RENOMADAS ----------------
    } else if (f === 'poltrona_mole') {
      const mCouro = obterMat(c1, 'leather');
      const mMad = obterMat(c2, 'wood');
      // Estrutura icônica em toras torneadas de madeira maciça
      [-hw + 0.06, hw - 0.06].forEach(function(sx) {
        cylB(sx, -hd + 0.14, 0.045, 0.045, 0, 0.52, mMad, 12);
        cylB(sx, hd - 0.14, 0.045, 0.045, 0, 0.52, mMad, 12);
        const rail = new THREE.CylinderGeometry(0.048, 0.048, d * 0.92, 12);
        rail.rotateX(Math.PI / 2);
        addMesh(rail, mMad, sx, 0, 0.50);
      });
      // Almofadão voluptuoso em couro (assento + encosto reclinado + rolos laterais)
      boxB(-hw + 0.10, -hd + 0.04, hw - 0.10, hd - 0.14, 0.25, 0.48, mCouro, 0.08);
      const bkM = boxB(-hw + 0.10, hd - 0.36, hw - 0.10, hd, 0.42, h, mCouro, 0.09);
      if (bkM) bkM.rotation.x = -0.22;
      sphB(-hw + 0.14, 0, 0.56, 0.10, hd * 0.55, 0.10, mCouro);
      sphB(hw - 0.14, 0, 0.56, 0.10, hd * 0.55, 0.10, mCouro);

    } else if (f === 'poltrona_eames') {
      const mCouro = obterMat(c1, 'leather');
      const mJac = obterMat(c2, 'wood');
      // Base giratória 5 pontas + concha jacarandá inclinada + almofadas couro
      const cyP = 0.40 * hd;
      cylB(0, cyP, 0.032, 0.032, 0.06, 0.30, mChrome, 10);
      for (let k = 0; k < 5; k++) {
        const a = 2 * Math.PI * k / 5;
        const spk = new THREE.BoxGeometry(0.03, 0.028, 0.34);
        addMesh(spk, mChrome, Math.sin(a) * 0.16, cyP + Math.cos(a) * 0.16, 0.05, 0, a, 0);
      }
      const shAss = boxB(-hw, -0.02 * hd, hw, hd - 0.02, 0.29, 0.35, mJac, 0.025);
      if (shAss) shAss.rotation.x = 0.16;
      const cuAss = boxB(-hw + 0.04, 0.0, hw - 0.04, hd - 0.08, 0.35, 0.48, mCouro, 0.055);
      if (cuAss) cuAss.rotation.x = 0.16;
      const shBk = boxB(-hw + 0.02, hd - 0.24, hw - 0.02, hd, 0.42, h, mJac, 0.03);
      if (shBk) shBk.rotation.x = -0.24;
      const cuBk = boxB(-hw + 0.06, hd - 0.32, hw - 0.06, hd - 0.06, 0.45, h - 0.02, mCouro, 0.06);
      if (cuBk) cuBk.rotation.x = -0.24;
      // Puff otomana (-Y)
      const cyO = -0.66 * hd;
      cylB(0, cyO, 0.028, 0.028, 0.06, 0.28, mChrome, 10);
      for (let k = 0; k < 4; k++) {
        const a = Math.PI / 4 + Math.PI / 2 * k;
        addMesh(new THREE.BoxGeometry(0.026, 0.024, 0.28), mChrome, Math.sin(a) * 0.13, cyO + Math.cos(a) * 0.13, 0.045, 0, a, 0);
      }
      boxB(-hw * 0.78, -hd, hw * 0.78, -0.32 * hd, 0.28, 0.33, mJac, 0.02);
      boxB(-hw * 0.75, -hd + 0.02, hw * 0.75, -0.34 * hd, 0.33, 0.44, mCouro, 0.05);

    } else if (f === 'poltrona_barcelona') {
      const mCouro = obterMat(c1, 'leather');
      // Pernas em X cromadas nas laterais
      [-hw + 0.04, hw - 0.04].forEach(function(sx) {
        addMesh(new THREE.BoxGeometry(0.025, 0.56, 0.038), mChrome, sx, 0, 0.22, 0.78, 0, 0);
        addMesh(new THREE.BoxGeometry(0.025, 0.56, 0.038), mChrome, sx, 0, 0.22, -0.78, 0, 0);
      });
      const stB = boxB(-hw, -hd, hw, hd - 0.12, 0.35, 0.46, mCouro, 0.035);
      if (stB) stB.rotation.x = 0.12;
      const bkB = boxB(-hw, hd - 0.20, hw, hd, 0.42, h, mCouro, 0.035);
      if (bkB) bkB.rotation.x = -0.22;

    } else if (f === 'poltrona_egg') {
      const mEgg = obterMat(c1, inferirTipoMatPorCor(o.cor_nm, 'fabric'));
      const r = 0.5 * Math.min(w, d);
      // Base giratória estrela 4 pontas + haste
      cylB(0, 0, 0.035, 0.035, 0.06, 0.35, mChrome, 12);
      for (let k = 0; k < 4; k++) {
        const a = Math.PI / 4 + Math.PI / 2 * k;
        addMesh(new THREE.BoxGeometry(0.032, 0.024, r * 0.85), mChrome, Math.sin(a) * r * 0.32, Math.cos(a) * r * 0.32, 0.045, 0, a, 0);
      }
      // Concha envolvente escultural curva!
      const shellG = new THREE.CylinderGeometry(r * 0.94, r * 0.80, h - 0.36, segC, 1, true, Math.PI * 0.65, Math.PI * 1.70);
      addMesh(shellG, mEgg, 0, 0, 0.36 + (h - 0.36) / 2);
      // Assento macio arredondado interno
      sphB(0, -r * 0.08, 0.40, r * 0.74, r * 0.68, 0.11, mEgg);
      // Topo arredondado do encosto (orelhas da Egg)
      sphB(0, r * 0.55, h - 0.10, r * 0.78, r * 0.24, 0.12, mEgg);

    } else if (f === 'poltrona_paulistano') {
      const mCouro = obterMat(c1, 'leather');
      const mAco = obterMat(c2, 'metal');
      [-hw + 0.02, hw - 0.02].forEach(function(sx) {
        cylB(sx, -hd + 0.04, 0.011, 0.011, 0.02, 0.44, mAco, 8);
        cylB(sx, hd - 0.04, 0.011, 0.011, 0.02, h, mAco, 8);
        const baseB = new THREE.CylinderGeometry(0.011, 0.011, d - 0.06, 8);
        baseB.rotateX(Math.PI / 2);
        addMesh(baseB, mAco, sx, 0, 0.02);
      });
      const stP = boxB(-hw + 0.03, -hd + 0.04, hw - 0.03, hd - 0.08, 0.35, 0.43, mCouro, 0.028);
      if (stP) stP.rotation.x = 0.16;
      const bkP = boxB(-hw + 0.03, hd - 0.16, hw - 0.03, hd - 0.02, 0.42, h, mCouro, 0.028);
      if (bkP) bkP.rotation.x = -0.20;

    } else if (f === 'poltrona_costela') {
      const mEst = obterMat(c1, inferirTipoMatPorCor(o.cor_nm, 'fabric'));
      const mRip = obterMat(c2, 'wood');
      // Base metálica + 7 ripas paralelas de madeira curvadas + almofada estofada
      boxB(-hw + 0.06, -hd + 0.10, hw - 0.06, hd - 0.10, 0, 0.03, mMetal, 0.006);
      for (let k = 0; k < 7; k++) {
        const ly = -hd + 0.08 + k * ((d - 0.16) / 6);
        const lz = 0.24 + (k / 6) * 0.46;
        boxB(-hw, ly - 0.032, hw, ly + 0.032, lz, lz + 0.032, mRip, 0.008);
      }
      const stC = boxB(-hw + 0.04, -hd + 0.04, hw - 0.04, hd - 0.12, 0.32, 0.46, mEst, 0.05);
      if (stC) stC.rotation.x = 0.14;
      const bkC = boxB(-hw + 0.04, hd - 0.26, hw - 0.04, hd, 0.46, h, mEst, 0.055);
      if (bkC) bkC.rotation.x = -0.24;

    // ---------------- 4. LAREIRAS & FOGO ----------------
    } else if (f === 'lareira_eco') {
      const mBase = obterMat(c1, inferirTipoMatPorCor(o.cor_nm, 'stone'));
      const mGlass = obterMat('#e0f2fe', 'glass', 0.26);
      const mFire = obterMat('#ff7a18', 'flame', 0.90, '#ff6a00');
      const mCore = obterMat('#fef08a', 'flame', 0.95, '#fde047');
      boxB(-hw, -hd, hw, hd, 0, h * 0.56, mBase, 0.015);
      boxB(-hw * 0.74, -hd * 0.28, hw * 0.74, hd * 0.28, h * 0.56, h * 0.64, mChrome, 0.005);
      boxB(-hw * 0.92, -hd * 0.88, hw * 0.92, -hd * 0.82, h * 0.54, h, mGlass, 0);
      boxB(-hw * 0.92, hd * 0.82, hw * 0.92, hd * 0.88, h * 0.54, h, mGlass, 0);
      const nCh = Math.max(3, Math.round(w / 0.20));
      for (let k = 0; k < nCh; k++) {
        const fx = -hw * 0.58 + (k + 0.5) * ((w * 0.58) / nCh);
        cylB(fx, 0, 0.036, 0.004, h * 0.63, h * 1.12, mFire, 7);
        cylB(fx, 0, 0.018, 0.002, h * 0.63, h * 0.95, mCore, 6);
      }
      if (qualidadeAtual !== 'leve' && luzesFogo.length < 4) {
        const plF = new THREE.PointLight('#ff9440', 0.65, 5.0, 1.8);
        plF.position.set(0, h * 0.95, 0);
        grp.add(plF);
        luzesFogo.push(plF);
      }
    } else if (f === 'lareira_chamine' || f === 'churrasqueira') {
      const mCorpo = obterMat(c1, 'stone');
      const mFire = obterMat('#ff7a18', 'flame', 0.90, '#ff6a00');
      boxB(-hw, -hd, hw, hd, 0, 0.82, mCorpo, 0.015);
      boxB(-hw, -hd, -hw + 0.12, hd, 0.82, 1.48, mCorpo, 0.01);
      boxB(hw - 0.12, -hd, hw, hd, 0.82, 1.48, mCorpo, 0.01);
      boxB(-hw, hd - 0.14, hw, hd, 0.82, 1.48, mCorpo, 0.01);
      // Coifa piramidal (Cylinder 4 lados!) + duto chaminé
      const coifa = new THREE.CylinderGeometry(hw * 0.45, hw * 1.32, 0.42, 4);
      coifa.rotateY(Math.PI / 4);
      addMesh(coifa, mCorpo, 0, 0, 1.69);
      boxB(-hw * 0.34, -hd * 0.34, hw * 0.34, hd * 0.34, 1.88, h, obterMat(c3, 'metal'), 0.01);
      cylB(0, 0, hw * 0.30, 0.03, 0.82, 1.18, mFire, 8);
    } else if (f === 'fogo_chao') {
      const r = 0.5 * Math.min(w, d);
      const mPedra = obterMat(c1, 'stone');
      cylB(0, 0, r * 0.80, r, 0, h, mPedra, segC);
      cylB(0, 0, r * 0.62, r * 0.62, h * 0.72, h * 0.94, obterMat('#1e293b', 'stone'), segC);
      cylB(0, 0, r * 0.28, 0.02, h * 0.90, h + 0.42, obterMat('#ff7a18', 'flame', 0.90, '#ff6a00'), 8);
      cylB(0, 0, r * 0.14, 0.01, h * 0.90, h + 0.28, obterMat('#fef08a', 'flame', 0.95, '#fde047'), 6);

    // ---------------- 5. MESAS, CADEIRAS & ESCRITÓRIO ----------------
    } else if (f === 'mesa_ret') {
      const mT = obterMat(c1, inferirTipoMatPorCor(o.cor_nm, 'wood'));
      const mC = obterMat(c2, 'fabric');
      boxB(-hw, -hd, hw, hd, h - 0.045, h, mT, 0.012);
      [[-hw + 0.09, -hd + 0.09], [hw - 0.09, -hd + 0.09], [-hw + 0.09, hd - 0.09], [hw - 0.09, hd - 0.09]].forEach(function(pt) {
        cylB(pt[0], pt[1], 0.022, 0.034, 0, h - 0.045, mWood, 10);
      });
      posicoesCadeirasRet(w, d, o.lug).forEach(function(p) {
        addCadeiraHD(p[0], p[1], p[2], mC, mWood, 0.44, 0.44, 0.46, 0.84);
      });
    } else if (f === 'mesa_red') {
      const diam = 0.5 * (w + d);
      const mT = obterMat(c1, inferirTipoMatPorCor(o.cor_nm, 'wood'));
      const mC = obterMat(c2, 'fabric');
      cylB(0, 0, diam / 2, diam / 2, h - 0.042, h, mT, Math.max(16, segC + 4));
      cylB(0, 0, diam * 0.24, diam * 0.08, 0, h - 0.042, mWood, segC);
      posicoesCadeirasRed(diam, o.lug).forEach(function(p) {
        addCadeiraHD(p[0], p[1], p[2], mC, mWood, 0.44, 0.44, 0.46, 0.84);
      });
    } else if (f === 'mesa_centro') {
      const mT = obterMat(c1, inferirTipoMatPorCor(o.cor_nm, 'wood'));
      boxB(-hw, -hd, hw, hd, h - 0.038, h, mT, 0.012);
      [[-hw + 0.06, -hd + 0.06], [hw - 0.06, -hd + 0.06], [-hw + 0.06, hd - 0.06], [hw - 0.06, hd - 0.06]].forEach(function(pt) {
        cylB(pt[0], pt[1], 0.015, 0.020, 0, h - 0.038, mMetal, 8);
      });
    } else if (f === 'mesa_centro_red') {
      const r = 0.5 * Math.min(w, d);
      const mT = obterMat(c1, inferirTipoMatPorCor(o.cor_nm, 'wood'));
      cylB(0, 0, r, r, h - 0.036, h, mT, Math.max(16, segC + 4));
      cylB(0, 0, r * 0.40, r * 0.22, 0, h - 0.036, mMetal, segC);
    } else if (f === 'aparador') {
      const mT = obterMat(c1, inferirTipoMatPorCor(o.cor_nm, 'wood'));
      boxB(-hw, -hd, hw, hd, 0.18, h, mT, 0.012);
      [[-hw + 0.08, -hd + 0.06], [hw - 0.08, -hd + 0.06], [-hw + 0.08, hd - 0.06], [hw - 0.08, hd - 0.06]].forEach(function(pt) {
        cylB(pt[0], pt[1], 0.016, 0.022, 0, 0.18, mMetal, 8);
      });
    } else if (f === 'escrivaninha') {
      const mT = obterMat(c1, inferirTipoMatPorCor(o.cor_nm, 'wood'));
      boxB(-hw, -hd, hw, hd, h - 0.036, h, mT, 0.01);
      boxB(-hw + 0.04, -hd + 0.04, -hw + 0.09, hd - 0.04, 0, h - 0.036, mMetal, 0.008);
      boxB(hw - 0.40, -hd + 0.04, hw - 0.04, hd - 0.04, 0.04, h - 0.036, mT, 0.01);
      addCadeiraHD(0, -hd - 0.25, 0, obterMat(c3, 'fabric'), mMetal, 0.44, 0.44, 0.46, 0.84);
    } else if (f === 'cadeira') {
      addCadeiraHD(0, 0, 180, obterMat(c2, 'fabric'), obterMat(c1, 'wood'), w, d, 0.46, h);
    } else if (f === 'cadeira_escritorio') {
      const r = 0.5 * Math.min(w, d);
      const mE = obterMat(c1, 'leather');
      cylB(0, 0, 0.028, 0.028, 0.06, 0.45, mMetal, 10);
      for (let k = 0; k < 5; k++) {
        const a = 2 * Math.PI * k / 5;
        addMesh(new THREE.BoxGeometry(0.028, 0.024, r * 0.90), mChrome, Math.sin(a) * r * 0.42, Math.cos(a) * r * 0.42, 0.05, 0, a, 0);
        cylB(Math.sin(a) * r * 0.80, Math.cos(a) * r * 0.80, 0.022, 0.022, 0, 0.044, obterMat('#09090b', 'rubber'), 8);
      }
      boxB(-hw * 0.72, -hd * 0.68, hw * 0.72, hd * 0.68, 0.45, 0.52, mE, 0.03);
      const bkE = boxB(-hw * 0.68, hd * 0.50, hw * 0.68, hd * 0.68, 0.52, h, obterMat(c2, 'fabric'), 0.035);
      if (bkE) bkE.rotation.x = -0.10;
    } else if (f === 'banqueta') {
      const r = 0.5 * Math.min(w, d);
      cylB(0, 0, r * 0.78, r * 0.74, 0, 0.025, mMetal, segC);
      cylB(0, 0, 0.028, 0.028, 0.025, 0.66, mChrome, 10);
      const ring = new THREE.TorusGeometry(r * 0.68, 0.012, 8, segC);
      ring.rotateX(Math.PI / 2);
      addMesh(ring, mChrome, 0, 0, 0.26);
      cylB(0, 0, r * 0.88, r * 0.86, 0.66, 0.73, obterMat(c2, 'leather'), segC);
      boxB(-r * 0.78, r * 0.52, r * 0.78, r * 0.84, 0.72, h, obterMat(c2, 'leather'), 0.025);
    } else if (f === 'pufe') {
      const r = 0.5 * Math.min(w, d);
      cylB(0, 0, r * 0.94, r, 0.03, h - 0.04, mPrim, segC);
      sphB(0, 0, h - 0.04, r * 0.98, r * 0.98, 0.06, mPrim);

    // ---------------- 6. COZINHA, ELETROS & BANHO ----------------
    } else if (f === 'geladeira' || f === 'geladeira_side') {
      const mInox = obterMat(c1, inferirTipoMatPorCor(o.cor_nm, 'metal'));
      boxB(-hw, -hd + 0.06, hw, hd, 0.03, h, mInox, 0.015);
      if (f === 'geladeira_side') {
        boxB(-hw, -hd, -0.008, -hd + 0.06, 0.04, h - 0.01, mInox, 0.012);
        boxB(0.008, -hd, hw, -hd + 0.06, 0.04, h - 0.01, mInox, 0.012);
        cylB(-0.04, -hd - 0.022, 0.01, 0.01, 0.85, 1.48, mChrome, 8);
        cylB(0.04, -hd - 0.022, 0.01, 0.01, 0.85, 1.48, mChrome, 8);
        boxB(-hw * 0.68, -hd - 0.008, -hw * 0.28, -hd + 0.01, 1.02, 1.38, obterMat('#0f172a', 'glass', 0.88), 0.006);
      } else {
        boxB(-hw, -hd, hw, -hd + 0.06, 0.04, h * 0.64, mInox, 0.012);
        boxB(-hw, -hd, hw, -hd + 0.06, h * 0.655, h, mInox, 0.012);
        cylB(-hw + 0.06, -hd - 0.022, 0.01, 0.01, h * 0.45, h * 0.84, mChrome, 8);
      }
    } else if (f === 'fogao') {
      const mInox = obterMat(c1, 'metal');
      const mVid = obterMat('#0f172a', 'glass', 0.90);
      boxB(-hw, -hd, hw, hd, 0.03, h - 0.03, mInox, 0.01);
      boxB(-hw + 0.05, -hd - 0.01, hw - 0.05, -hd, 0.15, h - 0.18, mVid, 0.008);
      cylB(0, -hd - 0.035, 0.01, 0.01, h - 0.20, h - 0.20, mChrome, 8);
      boxB(-hw, -hd, hw, hd, h - 0.03, h, obterMat('#18181b', 'metal'), 0.006);
      [[-hw * 0.48, -hd * 0.30, 0.07], [hw * 0.48, -hd * 0.30, 0.07], [-hw * 0.48, hd * 0.34, 0.08], [hw * 0.48, hd * 0.34, 0.08]].forEach(function(b) {
        const ring = new THREE.TorusGeometry(b[2], 0.01, 6, 12);
        ring.rotateX(Math.PI / 2);
        addMesh(ring, mMetal, b[0], b[1], h + 0.012);
      });
    } else if (f === 'lavadora') {
      boxB(-hw, -hd, hw, hd, 0.02, h, obterMat(c1, 'paint'), 0.014);
      const ring = new THREE.TorusGeometry(Math.min(hw, hd) * 0.56, 0.026, 8, segC);
      addMesh(ring, mChrome, 0, -hd - 0.012, h * 0.48);
      const drum = new THREE.CylinderGeometry(Math.min(hw, hd) * 0.52, Math.min(hw, hd) * 0.52, 0.02, segC);
      drum.rotateX(Math.PI / 2);
      addMesh(drum, obterMat('#0f172a', 'glass', 0.85), 0, -hd - 0.008, h * 0.48);
    } else if (f === 'banheira') {
      const mCer = obterMat(c1, 'paint');
      const mWat = obterMat('#38bdf8', 'water', 0.62);
      boxB(-hw, -hd, hw, hd, 0.04, h, mCer, 0.14);
      boxB(-hw + 0.10, -hd + 0.10, hw - 0.10, hd - 0.10, h - 0.08, h - 0.03, mWat, 0.05);
      // Misturador de piso cromado
      cylB(-hw - 0.08, 0, 0.02, 0.016, 0, h + 0.24, mChrome, 8);
    } else if (f === 'spa_externo') {
      boxB(-hw, -hd, hw, hd, 0, h - 0.06, obterMat(c1, 'wood'), 0.02);
      boxB(-hw - 0.03, -hd - 0.03, hw + 0.03, hd + 0.03, h - 0.06, h, mWhite, 0.02);
      boxB(-hw + 0.16, -hd + 0.16, hw - 0.16, hd - 0.16, h - 0.12, h - 0.02, obterMat('#38bdf8', 'water', 0.68), 0.01);

    // ---------------- 7. JARDIM, LAZER & PAISAGISMO (ORGÂNICOS!) ----------------
    } else if (f === 'chaise_jardim' || f === 'espreguicadeira') {
      const mEst = obterMat(c1, 'fabric');
      const mEstW = obterMat(c2, 'wood');
      boxB(-hw, -hd, hw, hd, 0.25, 0.32, mEstW, 0.015);
      [[-hw + 0.06, -hd + 0.10], [hw - 0.06, -hd + 0.10], [-hw + 0.06, hd - 0.12], [hw - 0.06, hd - 0.12]].forEach(function(pt) {
        cylB(pt[0], pt[1], 0.02, 0.024, 0, 0.25, mEstW, 8);
      });
      boxB(-hw + 0.03, -hd + 0.02, hw - 0.03, hd * 0.28, 0.32, 0.42, mEst, 0.035);
      // Encosto reclinado contínuo em ângulo ergonômico!
      const encL = hd * 0.74;
      const bkE = new THREE.Mesh(makeRoundedBoxGeom(w - 0.06, 0.09, encL, 0.03), mEst);
      bkE.position.set(0, 0.37 + Math.sin(0.56) * encL * 0.5, -(hd * 0.26 + Math.cos(0.56) * encL * 0.5));
      bkE.rotation.x = 0.56;
      bkE.castShadow = castSh; bkE.receiveShadow = true;
      grp.add(bkE);
      // Travesseiro rolo no topo
      const pil = new THREE.CylinderGeometry(0.065, 0.065, w * 0.68, 10);
      pil.rotateZ(Math.PI / 2);
      addMesh(pil, obterMat(c3, 'fabric'), 0, hd * 0.78, h - 0.04);
      if (f === 'espreguicadeira') {
        wheelB(-hw - 0.02, hd - 0.14, 0.09, 0.09, 0.035, mEstW, mChrome);
        wheelB(hw + 0.02, hd - 0.14, 0.09, 0.09, 0.035, mEstW, mChrome);
      }
    } else if (f === 'ombrelone') {
      const r = 0.5 * Math.min(w, d);
      cylB(0, 0, 0.28, 0.24, 0, 0.09, obterMat(c3, 'stone'), 12);
      cylB(0, 0, 0.026, 0.026, 0.09, h - 0.22, obterMat(c2, 'wood'), 10);
      cylB(0, 0, r, 0.06, h - 0.38, h, obterMat(c1, 'fabric'), 8);
    } else if (f === 'planta_red') {
      const r = 0.5 * Math.min(w, d);
      const hv = Math.min(0.42, h * 0.36);
      const mF1 = obterMat(c1, 'foliage'), mF2 = obterMat(c3, 'foliage');
      cylB(0, 0, r * 0.42, r * 0.58, 0, hv, obterMat(c2, 'stone'), segC);
      cylB(0, 0, r * 0.50, r * 0.50, hv - 0.02, hv + 0.005, obterMat('#3f2e21', 'stone'), segC);
      cylB(0, 0, r * 0.08, r * 0.05, hv, h * 0.68, mWood, 8);
      // Copa orgânica com múltiplos volumes esféricos
      const nP = qualidadeAtual === 'leve' ? 3 : 6;
      for (let k = 0; k < nP; k++) {
        const a = 2 * Math.PI * k / nP;
        const radOff = k === 0 ? 0 : r * 0.42;
        const zz = k === 0 ? h * 0.80 : h * (0.56 + (k % 2) * 0.16);
        sphB(radOff * Math.cos(a), radOff * Math.sin(a), zz, r * 0.56, r * 0.56, h * 0.24, (k % 2 === 0) ? mF1 : mF2);
      }
    } else if (f === 'arbusto_red') {
      const r = 0.5 * Math.min(w, d);
      const mF1 = obterMat(c1, 'foliage'), mF2 = obterMat(c2, 'foliage');
      sphB(0, 0, h * 0.48, r * 0.82, r * 0.82, h * 0.50, mF1);
      for (let k = 0; k < 5; k++) {
        const a = 2 * Math.PI * k / 5;
        sphB(r * 0.38 * Math.cos(a), r * 0.38 * Math.sin(a), h * (0.38 + (k % 2) * 0.18), r * 0.48, r * 0.48, h * 0.36, (k % 2 === 0) ? mF2 : mF1);
      }
    } else if (f === 'arbusto_linear' || f === 'jardineira') {
      const mF1 = obterMat(c1, 'foliage'), mF2 = obterMat(c3, 'foliage');
      let zBaseF = 0;
      if (f === 'jardineira') {
        zBaseF = Math.min(0.45, h * 0.48);
        boxB(-hw, -hd, hw, hd, 0, zBaseF, obterMat(c2, 'stone'), 0.015);
      }
      const nPl = Math.max(3, Math.round(w / 0.40));
      const rP = Math.min(hd * 0.96, (w / nPl) * 0.62);
      const hFol = Math.max(0.25, h - zBaseF);
      for (let k = 0; k < nPl; k++) {
        const lx = -hw + (k + 0.5) * (w / nPl);
        sphB(lx, (k % 2 === 0 ? 0.03 : -0.03), zBaseF + hFol * 0.52, rP, hd * 0.92, hFol * 0.54, (k % 2 === 0) ? mF1 : mF2);
      }
    } else if (f === 'arvore_grande') {
      const r = 0.5 * Math.min(w, d);
      const mTr = obterMat(c2, 'wood');
      const mF1 = obterMat(c1, 'foliage'), mF2 = obterMat(c3, 'foliage');
      // Tronco + 3 galhos principais inclinados
      cylB(0, 0, Math.max(0.14, r * 0.11), Math.max(0.08, r * 0.07), 0, h * 0.48, mTr, 10);
      for (let b = 0; b < 3; b++) {
        const a = 2 * Math.PI * b / 3 + 0.4;
        const brM = new THREE.Mesh(new THREE.CylinderGeometry(0.04, 0.08, h * 0.24, 7), mTr);
        brM.position.set(r * 0.16 * Math.cos(a), h * 0.50, -r * 0.16 * Math.sin(a));
        brM.rotation.z = -0.45 * Math.cos(a);
        brM.rotation.x = -0.45 * Math.sin(a);
        brM.castShadow = castSh;
        grp.add(brM);
      }
      // Copa exuberante orgânica de múltiplos clusters!
      sphB(0, 0, h * 0.74, r * 0.68, r * 0.68, h * 0.26, mF1);
      const nCl = qualidadeAtual === 'leve' ? 5 : 9;
      for (let k = 0; k < nCl; k++) {
        const a = 2 * Math.PI * k / nCl;
        const rad = r * (0.42 + (k % 3) * 0.14);
        const zz = h * (0.56 + (k % 3) * 0.12);
        const sz = r * (0.44 + ((k + 1) % 2) * 0.12);
        sphB(rad * Math.cos(a), rad * Math.sin(a), zz, sz, sz, h * 0.19, (k % 2 === 0) ? mF2 : mF1);
      }
    } else if (f === 'palmeira_alta') {
      const r = 0.5 * Math.min(w, d);
      const mTr = obterMat(c2, 'wood');
      const mF1 = obterMat(c1, 'foliage'), mF2 = obterMat(c3, 'foliage');
      cylB(0, 0, 0.20, 0.10, 0, h * 0.80, mTr, 10);
      cylB(0, 0, 0.11, 0.13, h * 0.76, h * 0.88, mF2, 8);
      // 10 frondes arqueadas elegantes!
      const nFr = qualidadeAtual === 'leve' ? 6 : 10;
      for (let k = 0; k < nFr; k++) {
        const a = 2 * Math.PI * k / nFr;
        const frGrp = new THREE.Group();
        frGrp.position.set(0, h * 0.86, 0);
        frGrp.rotation.y = a;
        const seg1 = new THREE.Mesh(new THREE.BoxGeometry(0.32, 0.05, r * 0.58), (k % 2 === 0) ? mF1 : mF2);
        seg1.position.set(0, 0.18, -r * 0.28);
        seg1.rotation.x = 0.34;
        seg1.castShadow = castSh;
        frGrp.add(seg1);
        const seg2 = new THREE.Mesh(new THREE.BoxGeometry(0.24, 0.04, r * 0.56), (k % 2 === 0) ? mF2 : mF1);
        seg2.position.set(0, 0.10, -r * 0.76);
        seg2.rotation.x = -0.42;
        seg2.castShadow = castSh;
        frGrp.add(seg2);
        grp.add(frGrp);
      }

    // ---------------- 8. VEÍCULOS (CARRO ESCULPIDO, MOTO & BICICLETA) ----------------
    } else if (f === 'carro' || f === 'carro_suv') {
      const ehSuv = (f === 'carro_suv');
      const rW = ehSuv ? 0.37 : 0.32;
      const mPaint = obterMat(c1, 'paint');
      const mGlass = obterMat('#0ea5e9', 'glass', 0.45);
      const mTire = obterMat('#18181b', 'rubber');
      // 4 rodas com pneus e aros metálicos
      [[-hw * 0.86, -hd * 0.62], [hw * 0.86, -hd * 0.62], [-hw * 0.86, hd * 0.62], [hw * 0.86, hd * 0.62]].forEach(function(pt) {
        wheelB(pt[0], pt[1], rW, rW, 0.22, mTire, mChrome);
      });
      // Perfil lateral real extrudado (capô + para-brisa inclinado + teto + vidro traseiro + porta-malas!)
      const shCar = new THREE.Shape();
      const yF = -hd, yT = hd;
      const zCh = 0.26, zCap = h * (ehSuv ? 0.56 : 0.52), zRoof = h;
      shCar.moveTo(yF, zCh);
      shCar.lineTo(yF + 0.08, zCap * 0.88);
      shCar.lineTo(yF + d * 0.24, zCap);
      shCar.lineTo(yF + d * 0.40, zRoof);
      shCar.lineTo(yT - d * (ehSuv ? 0.14 : 0.26), zRoof);
      shCar.lineTo(yT - d * (ehSuv ? 0.04 : 0.12), zCap);
      shCar.lineTo(yT, zCap * 0.90);
      shCar.lineTo(yT, zCh);
      shCar.closePath();
      const extCar = new THREE.ExtrudeGeometry(shCar, {
        depth: w * 0.88,
        bevelEnabled: qualidadeAtual !== 'leve',
        bevelSegments: 2,
        bevelSize: 0.05,
        bevelThickness: 0.05
      });
      extCar.center();
      // Shape está em (y_bim, z_bim) -> rotacionar para alinhar com Three (x, y, z=-y_bim)
      extCar.rotateY(Math.PI / 2);
      addMesh(extCar, mPaint, 0, 0, zCh + (zRoof - zCh) * 0.5);
      // Faixa de vidros escura envolvente na cabine
      boxB(-hw * 0.91, -hd * 0.24, hw * 0.91, hd * (ehSuv ? 0.64 : 0.46), zCap + 0.02, zRoof - 0.08, mGlass, 0.02);
      // Faróis dianteiros (-Y) e lanternas traseiras (+Y) + retrovisores
      boxB(-hw * 0.82, -hd - 0.015, -hw * 0.46, -hd + 0.02, zCap * 0.62, zCap * 0.82, obterMat('#fef9c3', 'flame', 0.95, '#fef08a'), 0.01);
      boxB(hw * 0.46, -hd - 0.015, hw * 0.82, -hd + 0.02, zCap * 0.62, zCap * 0.82, obterMat('#fef9c3', 'flame', 0.95, '#fef08a'), 0.01);
      boxB(-hw * 0.82, hd - 0.02, -hw * 0.46, hd + 0.015, zCap * 0.62, zCap * 0.82, obterMat('#ef4444', 'flame', 0.95, '#dc2626'), 0.01);
      boxB(hw * 0.46, hd - 0.02, hw * 0.82, hd + 0.015, zCap * 0.62, zCap * 0.82, obterMat('#ef4444', 'flame', 0.95, '#dc2626'), 0.01);
      boxB(-hw - 0.02, -hd * 0.32, -hw * 0.88, -hd * 0.22, zCap + 0.04, zCap + 0.14, mPaint, 0.015);
      boxB(hw * 0.88, -hd * 0.32, hw + 0.02, -hd * 0.22, zCap + 0.04, zCap + 0.14, mPaint, 0.015);

    } else if (f === 'moto' || f === 'bicicleta') {
      const ehMoto = (f === 'moto');
      const rW = ehMoto ? 0.32 : 0.34;
      const mPaint = obterMat(c1, 'paint');
      const mTire = obterMat('#18181b', 'rubber');
      wheelB(0, -hd + rW, rW, rW, ehMoto ? 0.13 : 0.045, mTire, mChrome);
      wheelB(0, hd - rW, rW, rW, ehMoto ? 0.15 : 0.045, mTire, mChrome);
      // Garfo dianteiro inclinado + guidão
      const fork = new THREE.Mesh(new THREE.CylinderGeometry(ehMoto ? 0.028 : 0.014, ehMoto ? 0.022 : 0.012, h * 0.72, 8), mChrome);
      fork.position.set(0, rW + h * 0.30, -(-hd + rW + 0.14));
      fork.rotation.x = -0.36;
      fork.castShadow = castSh;
      grp.add(fork);
      const bar = new THREE.CylinderGeometry(0.016, 0.016, w, 8);
      bar.rotateZ(Math.PI / 2);
      addMesh(bar, mChrome, 0, -hd * 0.44, h - 0.10);
      if (ehMoto) {
        boxB(-0.16, -hd * 0.42, 0.16, hd * 0.46, 0.34, 0.76, mPaint, 0.05);
        boxB(-0.14, -0.02, 0.14, hd * 0.56, 0.74, 0.88, obterMat('#18181b', 'leather'), 0.04);
        sphB(0, -hd * 0.52, 0.84, 0.09, 0.07, 0.09, obterMat('#fef9c3', 'flame', 0.95, '#fef08a'));
      } else {
        // Quadro diamante da bicicleta
        const topT = new THREE.CylinderGeometry(0.014, 0.014, d * 0.44, 6);
        topT.rotateX(Math.PI / 2);
        addMesh(topT, mPaint, 0, -0.05, 0.78);
        cylB(0, 0.16, 0.014, 0.014, 0.36, 0.88, mPaint, 6);
        boxB(-0.07, 0.08, 0.07, 0.28, 0.88, 0.93, obterMat('#18181b', 'leather'), 0.02);
      }

    // ---------------- 9. PESSOAS & ANIMAIS (SILHUETA SUAVIZADA) ----------------
    } else if (f === 'pessoa_pe' || f === 'casal_pe') {
      const xsP = (f === 'pessoa_pe') ? [0.0] : [-hw * 0.48, hw * 0.48];
      xsP.forEach(function(ox, idxP) {
        const hp = h * (idxP === 1 ? 0.94 : 1.0);
        const mRoupa = obterMat(idxP === 0 ? c1 : c3, 'fabric');
        const mCalca = obterMat('#1e293b', 'fabric');
        const mPele = obterMat(c2, 'skin');
        cylB(ox - 0.085, 0, 0.052, 0.072, 0.04, hp * 0.48, mCalca, 10);
        cylB(ox + 0.085, 0, 0.052, 0.072, 0.04, hp * 0.48, mCalca, 10);
        boxB(ox - 0.13, -0.09, ox - 0.04, 0.05, 0, 0.05, mMetal, 0.015);
        boxB(ox + 0.04, -0.09, ox + 0.13, 0.05, 0, 0.05, mMetal, 0.015);
        cylB(ox, 0, 0.12, 0.165, hp * 0.48, hp * 0.81, mRoupa, 12);
        cylB(ox - 0.20, 0, 0.042, 0.052, hp * 0.45, hp * 0.79, mRoupa, 8);
        cylB(ox + 0.20, 0, 0.042, 0.052, hp * 0.45, hp * 0.79, mRoupa, 8);
        cylB(ox, 0, 0.045, 0.045, hp * 0.80, hp * 0.86, mPele, 8);
        sphB(ox, 0, hp * 0.92, 0.092, 0.10, 0.11, mPele);
      });
    } else if (f === 'pessoa_sentada') {
      const mRoupa = obterMat(c1, 'fabric'), mCalca = obterMat(c3, 'fabric'), mPele = obterMat(c2, 'skin');
      cylB(-0.085, -hd + 0.08, 0.05, 0.065, 0, 0.46, mCalca, 8);
      cylB(0.085, -hd + 0.08, 0.05, 0.065, 0, 0.46, mCalca, 8);
      boxB(-0.17, -hd + 0.02, 0.17, hd * 0.44, 0.42, 0.56, mCalca, 0.05);
      cylB(0, hd * 0.34, 0.12, 0.16, 0.54, h * 0.80, mRoupa, 12);
      sphB(0, hd * 0.32, h * 0.91, 0.092, 0.10, 0.11, mPele);
    } else if (f === 'cachorro' || f === 'gato') {
      const mPelo = obterMat(c1, 'fabric'), mDet = obterMat(c2, 'fabric');
      const hLeg = h * 0.44;
      [[-hw * 0.46, -hd * 0.36], [hw * 0.46, -hd * 0.36], [-hw * 0.46, hd * 0.40], [hw * 0.46, hd * 0.40]].forEach(function(pt) {
        cylB(pt[0], pt[1], hw * 0.13, hw * 0.16, 0, hLeg, mPelo, 8);
      });
      sphB(0, hd * 0.04, h * 0.58, hw * 0.62, hd * 0.54, h * 0.20, mPelo);
      sphB(0, -hd * 0.54, h * 0.80, hw * 0.42, hd * 0.24, h * 0.18, mPelo);
      sphB(0, -hd * 0.80, h * 0.74, hw * 0.22, hd * 0.18, h * 0.10, mDet);
      // Orelhas pontudas (estilo Pastor Branco / Alemão ou Gato!)
      cylB(-hw * 0.24, -hd * 0.52, hw * 0.12, 0.01, h * 0.90, h * 1.10, mPelo, 6);
      cylB(hw * 0.24, -hd * 0.52, hw * 0.12, 0.01, h * 0.90, h * 1.10, mPelo, 6);
      // Cauda
      const tail = new THREE.Mesh(new THREE.CylinderGeometry(hw * 0.08, hw * 0.14, hd * 0.52, 7), mDet);
      tail.position.set(0, h * 0.58, -(hd * 0.68));
      tail.rotation.x = 0.85;
      grp.add(tail);

    // ---------------- 10. ESQUADRIAS COM ALIZARES INTERNO & EXTERNO ----------------
    } else if (f.indexOf('esq_') === 0) {
      const mEsq = obterMat(c1, inferirTipoMatPorCor(o.cor_nm, 'wood'));
      const mGlass = obterMat(c2 || '#7dd3fc', 'glass', 0.26);
      const mf = Math.min(0.055, w * 0.07);
      // Batente / Marco
      boxB(-hw, -hd, -hw + mf, hd, 0, h, mEsq, 0.005);
      boxB(hw - mf, -hd, hw, hd, 0, h, mEsq, 0.005);
      boxB(-hw, -hd, hw, hd, h - mf, h, mEsq, 0.005);

      // Alizares Interno (-hd) e Externo (+hd) com relevo suave!
      [[o.ai_w, o.ai_e, -hd - o.ai_e, -hd], [o.ae_w, o.ae_e, hd, hd + o.ae_e]].forEach(function(al) {
        const aw = al[0], ae = al[1], ya0 = al[2], ya1 = al[3];
        if (aw > 0.002 && ae > 0.001) {
          const ov = Math.min(0.015, aw * 0.4);
          const zba = o.eh_jan ? -aw : 0.0;
          boxB(-hw - aw, ya0, -hw + ov, ya1, zba, h + aw, mEsq, 0.004);
          boxB(hw - ov, ya0, hw + aw, ya1, zba, h + aw, mEsq, 0.004);
          boxB(-hw + ov, ya0, hw - ov, ya1, h - ov, h + aw, mEsq, 0.004);
          if (o.eh_jan) boxB(-hw + ov, ya0, hw - ov, ya1, -aw, ov, mEsq, 0.004);
        }
      });

      if (f === 'esq_correr' || f === 'esq_basculante' || f === 'esq_fixa') {
        boxB(-hw, -hd, hw, hd, 0, mf, mEsq, 0.004);
        const nf = (f === 'esq_correr') ? Math.max(2, Math.min(6, o.lug || 2)) : 1;
        const fw = (w - 2 * mf) / nf;
        for (let k = 0; k < nf; k++) {
          const xk0 = -hw + mf + k * fw, xk1 = xk0 + fw;
          const y0 = (k % 2 === 0) ? -0.015 : 0.015;
          boxB(xk0 + 0.02, y0, xk1 - 0.02, y0 + 0.012, mf, h - mf, mGlass, 0);
          if (k > 0) boxB(xk0 - 0.018, -0.025, xk0 + 0.018, 0.04, mf, h - mf, mEsq, 0.003);
        }
      } else if (f === 'esq_portao') {
        boxB(-hw + mf, -0.025, hw - mf, 0.025, 0.02, h - mf, mEsq, 0.008);
      } else {
        boxB(-hw + mf, -0.02, hw - mf, 0.02, 0.005, h - mf, mEsq, 0.006);
        // Maçaneta / puxador tubular metálico
        cylB(hw - 0.11, -0.048, 0.01, 0.01, 0.92, 1.18, mChrome, 8);
        cylB(hw - 0.11, 0.048, 0.01, 0.01, 0.92, 1.18, mChrome, 8);
      }

    // ---------------- 11. UTENSÍLIOS, LUMINÁRIA, TV, TAPETE & PADRÃO ----------------
    } else if (f === 'luminaria_piso') {
      const r = 0.5 * Math.min(w, d);
      cylB(0, 0, r * 0.65, r * 0.62, 0, 0.03, mMetal, segC);
      cylB(0, 0, 0.016, 0.016, 0.03, h - 0.30, mMetal, 10);
      cylB(0, 0, r, r * 0.72, h - 0.34, h, obterMat(c1, 'fabric', 0.92, '#fde68a'), segC);
    } else if (f === 'fruteira') {
      const r = 0.5 * Math.min(w, d);
      cylB(0, 0, r * 0.50, r, 0, h * 0.68, obterMat(c1, 'wood'), segC);
      sphB(-r * 0.28, 0.02, h * 0.78, 0.045, 0.045, 0.045, obterMat('#ef4444', 'paint'));
      sphB(r * 0.22, -0.04, h * 0.78, 0.048, 0.048, 0.048, obterMat('#f59e0b', 'paint'));
      sphB(0.02, r * 0.25, h * 0.76, 0.042, 0.042, 0.042, obterMat('#22c55e', 'paint'));
    } else if (f === 'utensilio_red') {
      const r = 0.5 * Math.min(w, d);
      cylB(0, 0, r * 0.88, r * 0.80, 0, h, obterMat(c1, 'paint'), segC);
    } else if (f === 'tv') {
      boxB(-hw, -hd, hw, hd * 0.4, 0, h, mMetal, 0.008);
      boxB(-hw + 0.02, -hd - 0.004, hw - 0.02, -hd + 0.01, 0.02, h - 0.02, obterMat('#09090b', 'glass', 0.96), 0);
    } else if (f === 'quadro') {
      boxB(-hw, -hd, hw, hd, 0, h, obterMat(c1, 'wood'), 0.006);
      boxB(-hw + 0.04, -hd - 0.004, hw - 0.04, -hd + 0.01, 0.04, h - 0.04, obterMat(c2, 'fabric'), 0);
    } else if (f === 'tapete') {
      boxB(-hw, -hd, hw, hd, 0, Math.max(0.012, h), obterMat(c1, 'fabric'), 0.005);
    } else {
      boxB(-hw, -hd, hw, hd, 0, h, mPrim, 0.015);
    }

    return grp;
  }

  function limparGrupoHumanizacao() {
    const gH = obterGrupo('humanizacao');
    while (gH.children.length > 0) {
      const ch = gH.children[0];
      gH.remove(ch);
      ch.traverse(function(node) {
        if (node.geometry && typeof node.geometry.dispose === 'function') node.geometry.dispose();
      });
    }
    luzesFogo.length = 0;
  }

  function reconstruirHumanizacaoHD() {
    limparGrupoHumanizacao();
    const lista = CENA_DATA.hum_gpu || [];
    if (lista.length === 0) return;
    const gH = obterGrupo('humanizacao');
    lista.forEach(function(o) {
      gH.add(construirBlocoHumanizacaoHD(o));
    });
  }

  // ============================================================================
  // 6. SELETOR DE HORÁRIO DO SOL (MANHÃ / MEIO-DIA / TARDE / NOITE) & QUALIDADE
  // ============================================================================
  let horarioAtual = CENA_DATA.horario || 'meio_dia';
  let luzesManual = null; // null = automático pelo horário; true = forçar ON; false = forçar OFF

  const PRESETS_SOL = {
    manha: {
      nome: '🌅 Manhã (08:30 — Sol Leste)',
      sky: '#cde7ff', fog: '#dceeff', ground: '#c7d2de',
      sunPos: [28, 13, -10], sunCor: '#ffe3ba', sunInt: 0.96, orbCor: '#fff3c4',
      hemiSky: '#e0f2fe', hemiGnd: '#c4b8a8', hemiInt: 0.78,
      fillPos: [-16, 10, 14], fillCor: '#dbeafe', fillInt: 0.30,
      exposure: 1.06, luzMult: 0.18, luzOnAuto: false, emissInt: 0.35, stars: false
    },
    meio_dia: {
      nome: '☀️ Meio-dia (12:30 — Luz Plena)',
      sky: '#c9e6ff', fog: '#d8ecfe', ground: '#cbd5e1',
      sunPos: [7, 34, -10], sunCor: '#fffaf0', sunInt: 1.08, orbCor: '#ffffff',
      hemiSky: '#f0f9ff', hemiGnd: '#b8b0a4', hemiInt: 0.92,
      fillPos: [-16, 12, -18], fillCor: '#e0f2fe', fillInt: 0.36,
      exposure: 1.08, luzMult: 0.22, luzOnAuto: false, emissInt: 0.45, stars: false
    },
    tarde: {
      nome: '🌇 Tarde (16:45 — Golden Hour Oeste)',
      sky: '#f2b885', fog: '#f5c79d', ground: '#b5a292',
      sunPos: [-28, 9.5, -8], sunCor: '#ff9b54', sunInt: 1.06, orbCor: '#ffae52',
      hemiSky: '#fed7aa', hemiGnd: '#7a6254', hemiInt: 0.66,
      fillPos: [18, 12, 16], fillCor: '#93c5fd', fillInt: 0.30,
      exposure: 1.04, luzMult: 0.62, luzOnAuto: true, emissInt: 1.05, stars: false
    },
    noite: {
      nome: '🌙 Noite (21:30 — Luminárias Internas Acesas)',
      sky: '#0a1324', fog: '#0e1a30', ground: '#1e293b',
      sunPos: [-14, 24, 16], sunCor: '#7aa2e3', sunInt: 0.20, orbCor: '#dbeafe',
      hemiSky: '#1e3a5f', hemiGnd: '#0f172a', hemiInt: 0.26,
      fillPos: [16, 10, -14], fillCor: '#1e293b', fillInt: 0.14,
      exposure: 1.18, luzMult: 1.38, luzOnAuto: true, emissInt: 1.90, stars: true
    }
  };

  function atualizarLuzesInternas() {
    const p = PRESETS_SOL[horarioAtual] || PRESETS_SOL.meio_dia;
    const acesas = (luzesManual === null) ? p.luzOnAuto : luzesManual;
    const mult = acesas ? (horarioAtual === 'noite' ? 1.38 : (horarioAtual === 'tarde' ? 0.85 : 0.72)) : 0.0;

    // Em modo Leve à noite, ainda mantemos até 6 luzes-chave acesas para o interior ficar bem iluminado!
    let maxLuzes = 18;
    if (qualidadeAtual === 'leve') maxLuzes = acesas ? 6 : 0;
    else if (qualidadeAtual === 'medio') maxLuzes = acesas ? 10 : 4;

    luzesInternas.forEach(function(pl, idx) {
      if (acesas && idx < maxLuzes) {
        pl.visible = true;
        pl.intensity = (pl.userData.baseInt || 1.0) * mult;
      } else if (!acesas && horarioAtual !== 'noite' && qualidadeAtual !== 'leve' && idx < 4 && pl.userData.tipoLuz === 'lum') {
        pl.visible = true;
        pl.intensity = 0.14;
      } else {
        pl.visible = false;
      }
    });

    halosLuz.forEach(function(hm, idx) {
      hm.visible = acesas && idx < maxLuzes;
    });

    const emInt = acesas ? (horarioAtual === 'noite' ? 1.90 : 1.15) : 0.28;
    matsEmissivosLuz.forEach(function(mat) {
      mat.emissiveIntensity = emInt;
    });

    luzesFogo.forEach(function(pf) {
      pf.visible = (qualidadeAtual !== 'leve') || (horarioAtual === 'noite');
      pf.intensity = (horarioAtual === 'noite') ? 1.25 : 0.65;
    });

    const bLuz = document.getElementById('btn-luzes');
    if (bLuz) {
      if (luzesManual === null) {
        bLuz.textContent = acesas ? '💡 Auto (ON)' : '💡 Auto (OFF)';
        bLuz.className = 'q-btn' + (acesas ? ' active' : '');
      } else {
        bLuz.textContent = acesas ? '💡 Luzes: ON' : '💡 Luzes: OFF';
        bLuz.className = 'q-btn' + (acesas ? ' active' : '');
      }
    }
  }

  function aplicarHorario(h) {
    horarioAtual = PRESETS_SOL[h] ? h : 'meio_dia';
    const p = PRESETS_SOL[horarioAtual];
    ['manha', 'meio_dia', 'tarde', 'noite'].forEach(function(k) {
      const b = document.getElementById('hbtn-' + k);
      if (b) b.className = 'q-btn' + (k === horarioAtual ? ' active' : '');
    });

    scene.background = new THREE.Color(p.sky);
    scene.fog.color.set(p.fog);
    ground.material.color.set(p.ground);

    sun.position.set(cxB + p.sunPos[0], p.sunPos[1], -cyB + p.sunPos[2]);
    sun.color.set(p.sunCor);
    sun.intensity = p.sunInt;

    // Posiciona o disco do Sol/Lua na mesma direção ao longe no céu
    const dLen = Math.hypot(p.sunPos[0], p.sunPos[1], p.sunPos[2]) || 1;
    sunOrb.position.set(
      cxB + (p.sunPos[0] / dLen) * 82,
      Math.max(5, (p.sunPos[1] / dLen) * 82),
      -cyB + (p.sunPos[2] / dLen) * 82
    );
    sunOrb.material.color.set(p.orbCor);
    starField.visible = Boolean(p.stars);

    hemi.color.set(p.hemiSky);
    hemi.groundColor.set(p.hemiGnd);
    hemi.intensity = p.hemiInt;

    fill.position.set(cxB + p.fillPos[0], p.fillPos[1], -cyB + p.fillPos[2]);
    fill.color.set(p.fillCor);
    fill.intensity = p.fillInt;

    renderer.toneMappingExposure = p.exposure;
    atualizarLuzesInternas();
    renderer.shadowMap.needsUpdate = true;
  }

  window.__vpSetHorario = function(h) {
    luzesManual = null; // volta ao comportamento automático do novo horário
    aplicarHorario(h);
    const p = PRESETS_SOL[horarioAtual];
    showToast(p.nome, horarioAtual === 'noite' ? '#fde047' : '#38bdf8');
  };

  window.__vpToggleLuzes = function() {
    const p = PRESETS_SOL[horarioAtual] || PRESETS_SOL.meio_dia;
    const estadoAtual = (luzesManual === null) ? p.luzOnAuto : luzesManual;
    luzesManual = !estadoAtual;
    atualizarLuzesInternas();
    showToast(luzesManual ? '💡 Luminárias internas ACESAS' : '🌑 Luminárias internas APAGADAS', luzesManual ? '#fde047' : '#94a3b8');
  };

  function aplicarQualidade(q, reconstruirHum) {
    qualidadeAtual = q || 'medio';
    ['leve', 'medio', 'alto'].forEach(function(k) {
      const b = document.getElementById('qbtn-' + k);
      if (b) b.className = 'q-btn' + (k === qualidadeAtual ? ' active' : '');
    });

    const dpr = window.devicePixelRatio || 1;
    if (qualidadeAtual === 'leve') {
      renderer.setPixelRatio(1);
      renderer.shadowMap.enabled = false;
      sun.castShadow = false;
      linhasBordasArq.forEach(function(ls) { ls.material.opacity = 0.36; });
    } else if (qualidadeAtual === 'medio') {
      renderer.setPixelRatio(Math.min(dpr, 1.5));
      renderer.shadowMap.enabled = true;
      sun.castShadow = true;
      sun.shadow.mapSize.set(1024, 1024);
      if (sun.shadow.map) { sun.shadow.map.dispose(); sun.shadow.map = null; }
      linhasBordasArq.forEach(function(ls) { ls.material.opacity = 0.22; });
    } else {
      renderer.setPixelRatio(Math.min(dpr, 2.0));
      renderer.shadowMap.enabled = true;
      sun.castShadow = true;
      sun.shadow.mapSize.set(2048, 2048);
      if (sun.shadow.map) { sun.shadow.map.dispose(); sun.shadow.map = null; }
      linhasBordasArq.forEach(function(ls) { ls.material.opacity = 0.14; });
    }

    // Liga/desliga texturas PBR nos materiais arquitetônicos
    const useTex = (qualidadeAtual !== 'leve');
    const useBump = (qualidadeAtual === 'alto');
    matsArqComTex.forEach(function(entry) {
      entry.mat.map = useTex ? TEX[entry.texKey] : null;
      entry.mat.bumpMap = (useTex && useBump) ? TEX[entry.texKey] : null;
      entry.mat.bumpScale = entry.bump || 0.01;
      entry.mat.needsUpdate = true;
    });

    if (reconstruirHum !== false) {
      reconstruirHumanizacaoHD();
    }
    aplicarHorario(horarioAtual);
    renderer.shadowMap.needsUpdate = true;
  }

  window.__vpSetQualidade = function(q) {
    aplicarQualidade(q, true);
    const lbl = q === 'alto' ? '💎 Qualidade ALTA (sombras 2K + bump PBR + curvas HD)' : (q === 'leve' ? '⚡ Modo LEVE (máximo FPS)' : '✨ Qualidade MÉDIA (equilíbrio HD + 60 FPS)');
    showToast(lbl, '#38bdf8');
  };

  aplicarQualidade(qualidadeAtual, true);

  // ============================================================================
  // 7. EXPORTAÇÃO DIRETA DA CENA HUMANIZADA EM .GLB (PARA BLENDER 5.2)
  // ============================================================================
  function carregarGLTFExporter(cb) {
    if (THREE.GLTFExporter) { cb(null); return; }
    const urls = [
      'https://cdn.jsdelivr.net/npm/three@0.128.0/examples/js/exporters/GLTFExporter.js',
      'https://unpkg.com/three@0.128.0/examples/js/exporters/GLTFExporter.js'
    ];
    let i = 0;
    function next() {
      if (THREE.GLTFExporter) { cb(null); return; }
      if (i >= urls.length) { cb(new Error('Falha ao carregar GLTFExporter')); return; }
      const sc = document.createElement('script');
      sc.src = urls[i++];
      sc.onload = function() { if (THREE.GLTFExporter) cb(null); else next(); };
      sc.onerror = next;
      document.head.appendChild(sc);
    }
    next();
  }

  window.__vpExportarGLB = function() {
    const btn = document.getElementById('btn-glb');
    if (btn) btn.textContent = '⏳ Gerando .GLB...';
    carregarGLTFExporter(function(err) {
      if (err || !THREE.GLTFExporter) {
        if (btn) btn.textContent = '📦 Exportar .GLB';
        showToast('⚠️ Não foi possível carregar o exportador GLB (verifique internet).', '#f87171');
        return;
      }
      try {
        // Monta raiz limpa somente com malhas visíveis (sem GridHelper, sem arestas 2D e sem decals de sombra)
        const exportRoot = new THREE.Group();
        exportRoot.name = 'Maquete_BIM_Humanizada';
        Object.keys(grupos3D).forEach(function(k) {
          const g = grupos3D[k];
          if (!g || !g.visible) return;
          const cl = g.clone(true);
          const toRemove = [];
          cl.traverse(function(node) {
            if (node.userData && (node.userData.isHelper || node.userData.isEdge)) toRemove.push(node);
            else if (node.isLight || node.isLineSegments) toRemove.push(node);
          });
          toRemove.forEach(function(n) { if (n.parent) n.parent.remove(n); });
          exportRoot.add(cl);
        });

        const exporter = new THREE.GLTFExporter();
        exporter.parse(
          exportRoot,
          function(result) {
            const blob = new Blob([result], { type: 'model/gltf-binary' });
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = 'maquete_passeio_humanizada.glb';
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            setTimeout(function() { URL.revokeObjectURL(url); }, 1500);
            if (btn) btn.textContent = '📦 Exportar .GLB';
            showToast('✅ Arquivo maquete_passeio_humanizada.glb baixado! Abra no Blender via File > Import > glTF 2.0.', '#4ade80');
          },
          { binary: true, onlyVisible: true }
        );
      } catch (e) {
        console.error(e);
        if (btn) btn.textContent = '📦 Exportar .GLB';
        showToast('⚠️ Erro ao gerar .GLB: ' + (e.message || e), '#f87171');
      }
    });
  };

  // ============================================================================
  // 8. NAVEGAÇÃO 1ª PESSOA, COLISÃO, MINIMAPA & CONTROLES
  // ============================================================================
  const st = {
    x: CENA_DATA.start ? Number(CENA_DATA.start.x) : cxB,
    y: CENA_DATA.start ? Number(CENA_DATA.start.y) : cyB,
    zPiso: CENA_DATA.start ? Number(CENA_DATA.start.z_piso) : 0.0,
    eyeH: CENA_DATA.start ? Number(CENA_DATA.start.eye_h) : 1.70,
    yaw: 0.0,
    pitch: 0.0,
    speed: 2.4,
    colisao: true,
    xray: false
  };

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
    b.textContent = st.colisao ? '🧱 Colisão: ON' : '👻 Atravessar';
    b.className = 'hud-btn ' + (st.colisao ? 'on' : 'warn');
  };

  window.__vpToggleXray = function() {
    st.xray = !st.xray;
    const b = document.getElementById('btn-xray');
    b.className = 'hud-btn' + (st.xray ? ' warn' : '');
    matsParedes.forEach(function(mat) {
      mat.transparent = st.xray;
      mat.opacity = st.xray ? 0.22 : 1.0;
      mat.depthWrite = !st.xray;
      mat.needsUpdate = true;
    });
  };

  window.__vpToggleGrp = function(btn, grpName) {
    const g = grupos3D[grpName];
    const on = !btn.classList.contains('on');
    btn.classList.toggle('on', on);
    if (g) g.visible = on;
  };

  window.__vpFullscreen = function() {
    if (!document.fullscreenElement) {
      if (root.requestFullscreen) root.requestFullscreen();
    } else {
      if (document.exitFullscreen) document.exitFullscreen();
    }
  };

  const acts = { fwd: false, back: false, left: false, right: false, lookUp: false, lookDown: false, lookLeft: false, lookRight: false, fast: false };
  document.querySelectorAll('.nav-btn[data-act]').forEach(function(btn) {
    const act = btn.getAttribute('data-act');
    function onStart(e) { e.preventDefault(); acts[act] = true; btn.classList.add('pressed'); }
    function onEnd(e) { e.preventDefault(); acts[act] = false; btn.classList.remove('pressed'); }
    btn.addEventListener('pointerdown', onStart);
    btn.addEventListener('pointerup', onEnd);
    btn.addEventListener('pointerleave', onEnd);
    btn.addEventListener('pointercancel', onEnd);
  });

  window.addEventListener('keydown', function(e) {
    const tag = (e.target && e.target.tagName) ? e.target.tagName.toUpperCase() : '';
    if (tag === 'INPUT' || tag === 'SELECT') return;
    const k = e.key.toLowerCase();
    if (k === 'w' || e.key === 'ArrowUp') { acts.fwd = true; e.preventDefault(); }
    else if (k === 's' || e.key === 'ArrowDown') { acts.back = true; e.preventDefault(); }
    else if (k === 'a' || e.key === 'ArrowLeft') { acts.left = true; e.preventDefault(); }
    else if (k === 'd' || e.key === 'ArrowRight') { acts.right = true; e.preventDefault(); }
    else if (k === 'shift') acts.fast = true;
    else if (k === 'q') { st.zPiso = Math.max(-15.0, st.zPiso - 0.10); }
    else if (k === 'e') { st.zPiso = Math.min(30.0, st.zPiso + 0.10); }
    else if (k === 'l') { window.__vpToggleLuzes(); }
  });
  window.addEventListener('keyup', function(e) {
    const k = e.key.toLowerCase();
    if (k === 'w' || e.key === 'ArrowUp') acts.fwd = false;
    else if (k === 's' || e.key === 'ArrowDown') acts.back = false;
    else if (k === 'a' || e.key === 'ArrowLeft') acts.left = false;
    else if (k === 'd' || e.key === 'ArrowRight') acts.right = false;
    else if (k === 'shift') acts.fast = false;
  });

  let dragOn = false, lastX = 0, lastY = 0;
  canvas.addEventListener('pointerdown', function(e) {
    dragOn = true; lastX = e.clientX; lastY = e.clientY;
    if (canvas.setPointerCapture) canvas.setPointerCapture(e.pointerId);
  });
  canvas.addEventListener('pointermove', function(e) {
    if (!dragOn) return;
    const dx = e.clientX - lastX;
    const dy = e.clientY - lastY;
    lastX = e.clientX; lastY = e.clientY;
    st.yaw -= dx * 0.0052;
    st.pitch = Math.max(-1.42, Math.min(1.42, st.pitch - dy * 0.0044));
  });
  function stopDrag() { dragOn = false; }
  canvas.addEventListener('pointerup', stopDrag);
  canvas.addEventListener('pointercancel', stopDrag);

  canvas.addEventListener('wheel', function(e) {
    e.preventDefault();
    const step = (e.deltaY < 0 ? 0.35 : -0.35);
    const fx = -Math.sin(st.yaw) * step;
    const fy = Math.cos(st.yaw) * step;
    const p = resolverColisao(st.x + fx, st.y + fy);
    st.x = p[0]; st.y = p[1];
  }, { passive: false });

  const paredes2d = CENA_DATA.paredes_2d || [];
  function resolverColisao(nx, ny) {
    if (!st.colisao || paredes2d.length === 0) return [nx, ny];
    const r = 0.22;
    let x = nx, y = ny;
    for (let it = 0; it < 2; it++) {
      for (let i = 0; i < paredes2d.length; i++) {
        const w = paredes2d[i];
        const vx = w[2] - w[0], vy = w[3] - w[1];
        const len2 = vx * vx + vy * vy;
        if (len2 < 1e-6) continue;
        let t = ((x - w[0]) * vx + (y - w[1]) * vy) / len2;
        t = Math.max(0, Math.min(1, t));
        const px = w[0] + t * vx, py = w[1] + t * vy;
        const dx = x - px, dy = y - py;
        const d2 = dx * dx + dy * dy;
        if (d2 < r * r && d2 > 1e-9) {
          const d = Math.sqrt(d2);
          const push = r - d;
          x += (dx / d) * push;
          y += (dy / d) * push;
        }
      }
    }
    return [x, y];
  }

  // Minimapa 2D
  const mmCanvas = document.getElementById('minimap-canvas');
  const mmCtx = mmCanvas.getContext('2d');
  const mmCoords = document.getElementById('minimap-coords');
  const lblBussola = document.getElementById('lbl-bussola');
  const padM = 0.8;
  const minX = bnds[0] - padM, maxX = bnds[2] + padM;
  const minY = bnds[1] - padM, maxY = bnds[3] + padM;
  const mmScale = Math.min((mmCanvas.width - 12) / Math.max(1, maxX - minX), (mmCanvas.height - 12) / Math.max(1, maxY - minY));
  const mmOffX = (mmCanvas.width - (maxX - minX) * mmScale) * 0.5;
  const mmOffY = (mmCanvas.height - (maxY - minY) * mmScale) * 0.5;

  function bimParaMM(bx, by) {
    return [mmOffX + (bx - minX) * mmScale, mmCanvas.height - (mmOffY + (by - minY) * mmScale)];
  }
  function mmParaBIM(mx, my) {
    return [minX + (mx - mmOffX) / mmScale, minY + ((mmCanvas.height - my) - mmOffY) / mmScale];
  }

  mmCanvas.addEventListener('pointerdown', function(e) {
    const rect = mmCanvas.getBoundingClientRect();
    const mx = (e.clientX - rect.left) * (mmCanvas.width / rect.width);
    const my = (e.clientY - rect.top) * (mmCanvas.height / rect.height);
    const pt = mmParaBIM(mx, my);
    st.x = pt[0]; st.y = pt[1];
  });

  function desenharMinimapa() {
    mmCtx.fillStyle = '#020617';
    mmCtx.fillRect(0, 0, mmCanvas.width, mmCanvas.height);

    mmCtx.strokeStyle = '#cbd5e1';
    mmCtx.lineWidth = 1.4;
    mmCtx.beginPath();
    for (let i = 0; i < paredes2d.length; i++) {
      const w = paredes2d[i];
      const a = bimParaMM(w[0], w[1]);
      const b = bimParaMM(w[2], w[3]);
      mmCtx.moveTo(a[0], a[1]);
      mmCtx.lineTo(b[0], b[1]);
    }
    mmCtx.stroke();

    const p = bimParaMM(st.x, st.y);
    const dirX = -Math.sin(st.yaw);
    const dirY = Math.cos(st.yaw);
    const angMM = Math.atan2(-dirY, dirX);

    mmCtx.fillStyle = 'rgba(56, 189, 248, 0.30)';
    mmCtx.beginPath();
    mmCtx.moveTo(p[0], p[1]);
    mmCtx.arc(p[0], p[1], 22, angMM - 0.52, angMM + 0.52);
    mmCtx.closePath();
    mmCtx.fill();

    mmCtx.fillStyle = '#fde047';
    mmCtx.beginPath();
    mmCtx.arc(p[0], p[1], 3.8, 0, Math.PI * 2);
    mmCtx.fill();

    const deg = (((Math.atan2(dirX, dirY) * 180 / Math.PI) % 360) + 360) % 360;
    const dirs = ['N', 'NE', 'L', 'SE', 'S', 'SO', 'O', 'NO'];
    lblBussola.textContent = dirs[Math.round(deg / 45) % 8] + ' ' + Math.round(deg) + '°';
    mmCoords.textContent = 'X:' + st.x.toFixed(2) + ' Y:' + st.y.toFixed(2) + ' Z:' + (st.zPiso + st.eyeH).toFixed(2) + 'm';
  }

  function onResize() {
    const w = root.clientWidth || window.innerWidth;
    const h = root.clientHeight || window.innerHeight;
    if (w < 60 || h < 60) return;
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

  loadingEl.style.display = 'none';
  let prevT = performance.now();

  function tick(now) {
    requestAnimationFrame(tick);
    const dt = Math.min(0.06, Math.max(0.001, (now - prevT) / 1000.0));
    prevT = now;

    const rotSpd = 1.75;
    if (acts.lookLeft) st.yaw += rotSpd * dt;
    if (acts.lookRight) st.yaw -= rotSpd * dt;
    if (acts.lookUp) st.pitch = Math.min(1.42, st.pitch + 1.35 * dt);
    if (acts.lookDown) st.pitch = Math.max(-1.42, st.pitch - 1.35 * dt);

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
        "Caminhe por dentro da maquete em **Qualidade HD na GPU** (`⚡ Leve` / `✨ Médio` / `💎 Alto`) • "
        "Use os **botões das 4 direções** (ou `W A S D` / setas, `Q`/`E` p/ subir ou descer níveis) • "
        "**Clique e arraste** para olhar em **360°** • Use **📦 Exportar .GLB** para abrir a cena humanizada direto no **Blender**."
    )

    pui = cfg.setdefault("estado_ui", {}).setdefault("passeio3d", {})
    c1, c2, c3, c4, c5 = st.columns([1.15, 0.78, 0.90, 0.98, 0.95])
    nomes_ambs = [a["nome"] for a in dados.get("ambientes", [])]
    op_ambs = ["(Automático — Maior)"] + nomes_ambs
    amb_salvo = pui.get("passeio3d_amb_ini", op_ambs[0])
    idx_amb = op_ambs.index(amb_salvo) if amb_salvo in op_ambs else 0
    amb_ini = c1.selectbox(
        "📍 Ambiente inicial:",
        options=op_ambs,
        index=idx_amb,
        key="passeio3d_amb_ini",
    )
    pui["passeio3d_amb_ini"] = amb_ini

    alt_olhos = c2.number_input(
        "👁️ Olhos (m):",
        min_value=0.80,
        max_value=2.60,
        value=float(pui.get("passeio3d_alt_olhos", 1.70)),
        step=0.05,
        format="%.2f",
        key="passeio3d_alt_olhos",
    )
    pui["passeio3d_alt_olhos"] = float(alt_olhos)

    op_qual = ["✨ Médio (HD + 60 FPS)", "💎 Alto (Sombras 2K + Bump)", "⚡ Leve (Máx. FPS)"]
    q_salva = pui.get("passeio3d_qual_ini", op_qual[0])
    qual_sel = c3.selectbox(
        "🎨 Qualidade:",
        options=op_qual,
        index=op_qual.index(q_salva) if q_salva in op_qual else 0,
        key="passeio3d_qual_ini",
    )
    pui["passeio3d_qual_ini"] = qual_sel
    qual_cod = "alto" if "Alto" in qual_sel else ("leve" if "Leve" in qual_sel else "medio")

    op_hor = ["☀️ Meio-dia (12:30)", "🌅 Manhã (08:30)", "🌇 Tarde (16:45)", "🌙 Noite (Luzes Acesas)"]
    h_salvo = pui.get("passeio3d_hor_ini", op_hor[0])
    hor_sel = c4.selectbox(
        "☀️ Horário / Luz:",
        options=op_hor,
        index=op_hor.index(h_salvo) if h_salvo in op_hor else 0,
        key="passeio3d_hor_ini",
    )
    pui["passeio3d_hor_ini"] = hor_sel
    hor_cod = "manha" if "Manhã" in hor_sel else ("tarde" if "Tarde" in hor_sel else ("noite" if "Noite" in hor_sel else "meio_dia"))

    pavs = dados.get("pavimentos", [])
    empilhar = False
    if len(pavs) > 1 and ui_3d_mod is not None and m3d_mod is not None:
        empilhar = c5.toggle(
            f"🏢 Empilhar {len(pavs)} pav.",
            value=bool(pui.get("passeio3d_empilhar", True)),
            key="passeio3d_empilhar",
        )
        pui["passeio3d_empilhar"] = bool(empilhar)
    else:
        c5.caption("💡 **Q/E** sobe/desce nível • **L** liga/desliga luzes internas.")

    modelo_exib = modelo_3d_ativo
    if empilhar and ui_3d_mod is not None and m3d_mod is not None:
        modelo_exib = ui_3d_mod.construir_modelo_3d_empilhado(dados, cfg, m3d_mod, modelo_3d_ativo)

    cena = montar_cena_passeio_json(
        dados,
        cfg,
        modelo_exib,
        altura_olhos_m=float(alt_olhos),
        ambiente_inicial="" if amb_ini.startswith("(") else amb_ini,
        empilhar_pavimentos=bool(empilhar),
        qualidade_inicial=qual_cod,
        horario_inicial=hor_cod,
    )
    html_out = _TEMPLATE_HTML_PASSEIO_3D.replace("__CENA_JSON__", _safe_json(cena))
    components.html(html_out, height=710)
