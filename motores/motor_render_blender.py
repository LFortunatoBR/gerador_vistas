"""
Motor de Link Headless com o Blender (Cycles / EEVEE Next / Workbench) com Controles Estilo Enscape.
"""

import json
import math
import os
import platform
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from typing import Any

import plotly.graph_objects as go


OPCOES_MOTOR_BLENDER = [
    "Cycles (Fotorrealista — Path Tracing)",
    "EEVEE Next (Tempo Real — Ultra Rápido)",
    "Workbench (Maquete / Estudo Volumétrico)",
]

OPCOES_DISPOSITIVO = [
    "Auto (GPU preferencial / fallback CPU)",
    "GPU (OPTIX / CUDA / HIP / METAL)",
    "CPU",
]

OPCOES_ESTILO_ENSCAPE = [
    "Fotorrealista (Normal)",
    "Maquete Branca (White Mode)",
    "Poliestireno / Clay (Polystyrol)",
    "Vista de Luz (Light View — Falsas Cores)",
]

OPCOES_PROJECAO_CAM = [
    "Perspectiva 2 Pontos (Verticais Retas — Arquitetura)",
    "Perspectiva (3 Pontos — Livre)",
    "Ortográfica (Isométrica / Elevação)",
]

OPCOES_CEU_TIPO = [
    "Céu Físico Nishita (Sol Real)",
    "HDRI Externo (.hdr / .exr)",
    "Estúdio Neutro (Fundo Limpo)",
]

OPCOES_QUALIDADE = {
    "Rascunho (32 samples — Muito Rápido)": 32,
    "Médio (64 samples — Equilibrado)": 64,
    "Alto (128 samples — Apresentação)": 128,
    "Ultra (256 samples — Final 4K)": 256,
}

OPCOES_RESOLUCAO = {
    "HD — 1280 × 720 (16:9)": (1280, 720),
    "Full HD — 1920 × 1080 (16:9)": (1920, 1080),
    "Quad HD — 2560 × 1440 (16:9)": (2560, 1440),
    "4K UHD — 3840 × 2160 (16:9)": (3840, 2160),
    "Instagram Feed — 1080 × 1080 (1:1)": (1080, 1080),
    "Stories / Reels — 1080 × 1920 (9:16)": (1080, 1920),
    "Personalizada": (1600, 900),
}

OPCOES_FORMATO_SAIDA = ["PNG", "JPEG", "WEBP"]

OPCOES_LOOK_COR = [
    "None",
    "Very Low Contrast",
    "Low Contrast",
    "Medium Low Contrast",
    "Medium Contrast",
    "Medium High Contrast",
    "High Contrast",
    "Very High Contrast",
]

PRESETS_RAPIDOS_ENSCAPE = {
    "☀️ Dia Claro (Arquitetura)": {
        "motor": OPCOES_MOTOR_BLENDER[0], "estilo": OPCOES_ESTILO_ENSCAPE[0],
        "hora_dia": 10.5, "azimute_sol": 135.0, "intensidade_sol": 1.0,
        "exposicao_ev": 0.0, "temp_cor_k": 5800, "saturacao": 105, "bloom_pct": 12,
        "luzes_artificiais_pct": 35, "contornos_pct": 0, "nevoa_pct": 5, "look_cor": "Medium High Contrast",
    },
    "🌇 Golden Hour (Fim de Tarde)": {
        "motor": OPCOES_MOTOR_BLENDER[0], "estilo": OPCOES_ESTILO_ENSCAPE[0],
        "hora_dia": 17.2, "azimute_sol": 265.0, "intensidade_sol": 1.25,
        "exposicao_ev": 0.35, "temp_cor_k": 6600, "saturacao": 115, "bloom_pct": 25,
        "luzes_artificiais_pct": 120, "contornos_pct": 0, "nevoa_pct": 15, "look_cor": "High Contrast",
    },
    "🌙 Noturno (Luzes Internas)": {
        "motor": OPCOES_MOTOR_BLENDER[0], "estilo": OPCOES_ESTILO_ENSCAPE[0],
        "hora_dia": 21.0, "azimute_sol": 220.0, "intensidade_sol": 0.15,
        "exposicao_ev": 0.80, "temp_cor_k": 5200, "saturacao": 105, "bloom_pct": 35,
        "luzes_artificiais_pct": 165, "contornos_pct": 0, "nevoa_pct": 8, "look_cor": "Medium High Contrast",
    },
    "⬜ Maquete Branca (White Mode)": {
        "motor": OPCOES_MOTOR_BLENDER[0], "estilo": OPCOES_ESTILO_ENSCAPE[1],
        "hora_dia": 11.0, "azimute_sol": 145.0, "intensidade_sol": 0.95,
        "exposicao_ev": 0.15, "temp_cor_k": 6200, "saturacao": 95, "bloom_pct": 5,
        "luzes_artificiais_pct": 40, "contornos_pct": 35, "nevoa_pct": 0, "look_cor": "Medium Contrast",
    },
    "⚡ Preview Rápido (EEVEE Next)": {
        "motor": OPCOES_MOTOR_BLENDER[1], "estilo": OPCOES_ESTILO_ENSCAPE[0],
        "hora_dia": 11.0, "azimute_sol": 135.0, "intensidade_sol": 1.0,
        "exposicao_ev": 0.0, "temp_cor_k": 5800, "saturacao": 105, "bloom_pct": 15,
        "luzes_artificiais_pct": 80, "contornos_pct": 0, "nevoa_pct": 0, "look_cor": "Medium High Contrast",
    },
}

_MATERIAIS_CAMADAS_BLENDER = {
    "paredes": {"cor": "#ecebe6", "rough": 0.82, "metal": 0.0, "alpha": 1.0, "tipo": "reboco"},
    "vergas": {"cor": "#d6d5cf", "rough": 0.86, "metal": 0.0, "alpha": 1.0, "tipo": "concreto"},
    "pilares": {"cor": "#c8c9c4", "rough": 0.78, "metal": 0.0, "alpha": 1.0, "tipo": "concreto"},
    "vigas": {"cor": "#c8c9c4", "rough": 0.78, "metal": 0.0, "alpha": 1.0, "tipo": "concreto"},
    "laje_piso": {"cor": "#d8d1c5", "rough": 0.34, "metal": 0.0, "alpha": 1.0, "tipo": "piso"},
    "laje_sup": {"cor": "#e6e8eb", "rough": 0.85, "metal": 0.0, "alpha": 1.0, "tipo": "reboco"},
    "gesso": {"cor": "#f8fafc", "rough": 0.88, "metal": 0.0, "alpha": 1.0, "tipo": "gesso"},
    "gesso_complexo": {"cor": "#f1f5f9", "rough": 0.86, "metal": 0.0, "alpha": 1.0, "tipo": "gesso"},
    "led_indireto": {"cor": "#ffe9b8", "rough": 0.20, "metal": 0.0, "alpha": 1.0, "emissive": 8.0, "tipo": "emissivo"},
    "iluminacao": {"cor": "#fff4d6", "rough": 0.18, "metal": 0.1, "alpha": 1.0, "emissive": 6.0, "tipo": "emissivo"},
    "portas": {"cor": "#8d6342", "rough": 0.45, "metal": 0.0, "alpha": 1.0, "tipo": "madeira"},
    "soleiras": {"cor": "#3f464e", "rough": 0.22, "metal": 0.05, "alpha": 1.0, "tipo": "pedra"},
    "alizares": {"cor": "#f1eee8", "rough": 0.40, "metal": 0.0, "alpha": 1.0, "tipo": "madeira"},
    "janelas": {"cor": "#bae6fd", "rough": 0.04, "metal": 0.05, "alpha": 0.22, "tipo": "vidro"},
    "moveis": {"cor": "#a67c52", "rough": 0.46, "metal": 0.02, "alpha": 1.0, "tipo": "madeira"},
    "bancadas": {"cor": "#2c343e", "rough": 0.18, "metal": 0.05, "alpha": 1.0, "tipo": "pedra"},
    "moveis_internos": {"cor": "#d4b48c", "rough": 0.55, "metal": 0.0, "alpha": 1.0, "tipo": "madeira"},
    "humanizacao": {"cor": "#94a3b8", "rough": 0.65, "metal": 0.08, "alpha": 1.0, "tipo": "tecido"},
    "marmoraria": {"cor": "#333c47", "rough": 0.16, "metal": 0.05, "alpha": 1.0, "tipo": "pedra"},
    "escadas": {"cor": "#b08968", "rough": 0.50, "metal": 0.05, "alpha": 1.0, "tipo": "madeira"},
    "rampas": {"cor": "#b8bcc2", "rough": 0.78, "metal": 0.0, "alpha": 1.0, "tipo": "concreto"},
    "piscinas": {"cor": "#cbd5e1", "rough": 0.55, "metal": 0.0, "alpha": 1.0, "tipo": "pedra"},
    "piscina_agua": {"cor": "#0ea5e9", "rough": 0.03, "metal": 0.0, "alpha": 0.35, "tipo": "agua"},
    "terreno_platos": {"cor": "#6f8c54", "rough": 0.94, "metal": 0.0, "alpha": 1.0, "tipo": "grama"},
    "telhado": {"cor": "#b55635", "rough": 0.68, "metal": 0.05, "alpha": 1.0, "tipo": "telha"},
    "telhado_oitoes": {"cor": "#e6e4de", "rough": 0.84, "metal": 0.0, "alpha": 1.0, "tipo": "reboco"},
    "hvac": {"cor": "#f1f5f9", "rough": 0.32, "metal": 0.15, "alpha": 1.0, "tipo": "plastico"},
    "eletrica": {"cor": "#e2e8f0", "rough": 0.35, "metal": 0.05, "alpha": 1.0, "tipo": "plastico"},
    "quadros_eletricos": {"cor": "#cbd5e1", "rough": 0.38, "metal": 0.45, "alpha": 1.0, "tipo": "metal"},
    "hidro_pontos": {"cor": "#cbd5e1", "rough": 0.25, "metal": 0.75, "alpha": 1.0, "tipo": "metal"},
}


def detectar_blender_local() -> str:
    no_path = shutil.which("blender")
    if no_path:
        return no_path
    candidatos = []
    if platform.system() == "Windows":
        for ver in ("5.2", "5.1", "5.0", "4.5", "4.4", "4.3", "4.2", "4.1", "4.0", "3.6"):
            candidatos.append(rf"C:\Program Files\Blender Foundation\Blender {ver}lender.exe")
            candidatos.append(rf"C:\Program Files\Blender Foundation\Blender {ver} LTSlender.exe")
    elif platform.system() == "Darwin":
        candidatos.append("/Applications/Blender.app/Contents/MacOS/Blender")
    else:
        candidatos.extend(["/usr/bin/blender", "/usr/local/bin/blender", "/snap/bin/blender"])
    for c in candidatos:
        if os.path.isfile(c):
            return c
    return ""


def garantir_cfg_render_blender(cfg_global: dict) -> dict:
    rb = cfg_global.setdefault("render_blender", {})
    rb.setdefault("modo_conexao", "Ponte Navegador ➔ Blender Local (funciona no Streamlit Cloud)")
    rb.setdefault("url_ponte", "http://127.0.0.1:8765")
    rb.setdefault("blender_exe", detectar_blender_local() or r"C:\Program Files\Blender Foundation\Blender 5.2lender.exe")
    rb.setdefault("token_ponte", "")
    rb.setdefault("motor", OPCOES_MOTOR_BLENDER[0])
    rb.setdefault("dispositivo", OPCOES_DISPOSITIVO[0])
    rb.setdefault("estilo", OPCOES_ESTILO_ENSCAPE[0])
    rb.setdefault("contornos_pct", 0)
    rb.setdefault("qualidade", list(OPCOES_QUALIDADE.keys())[1])
    rb.setdefault("denoise_ai", True)
    rb.setdefault("max_bounces", 8)
    rb.setdefault("preset_camera", "Interior — Ambiente Selecionado")
    rb.setdefault("ambiente_cam", "")
    rb.setdefault("projecao", OPCOES_PROJECAO_CAM[0])
    rb.setdefault("lente_mm", 24.0)
    rb.setdefault("cam_x", 2.0)
    rb.setdefault("cam_y", 2.0)
    rb.setdefault("cam_z", 1.60)
    rb.setdefault("alvo_x", 5.0)
    rb.setdefault("alvo_y", 4.0)
    rb.setdefault("alvo_z", 1.45)
    rb.setdefault("usar_dof", False)
    rb.setdefault("dof_fstop", 4.0)
    rb.setdefault("dof_foco_m", 4.5)
    rb.setdefault("color_mgmt", "AgX")
    rb.setdefault("look_cor", "Medium High Contrast")
    rb.setdefault("exposicao_ev", 0.0)
    rb.setdefault("temp_cor_k", 5800)
    rb.setdefault("saturacao", 105)
    rb.setdefault("bloom_pct", 15)
    rb.setdefault("vinheta_pct", 10)
    rb.setdefault("tipo_ceu", OPCOES_CEU_TIPO[0])
    rb.setdefault("hdri_caminho_local", "")
    rb.setdefault("hdri_forca", 1.0)
    rb.setdefault("hdri_rotacao_graus", 0.0)
    rb.setdefault("hora_dia", 10.5)
    rb.setdefault("azimute_sol", 135.0)
    rb.setdefault("intensidade_sol", 1.0)
    rb.setdefault("nevoa_pct", 5)
    rb.setdefault("luzes_artificiais_pct", 100)
    rb.setdefault("resolucao_preset", list(OPCOES_RESOLUCAO.keys())[0])
    rb.setdefault("largura_px", 1280)
    rb.setdefault("altura_px", 720)
    rb.setdefault("formato", "PNG")
    rb.setdefault("fundo_transparente", False)
    rb.setdefault("ocultar_teto_topo", False)
    rb.setdefault("incluir_mep_visivel", False)
    return rb


def _cor_temp_rgb(temp_str: str) -> tuple[float, float, float]:
    s = str(temp_str or "3000K")
    if "2700" in s: return (1.0, 0.78, 0.54)
    if "3000" in s: return (1.0, 0.85, 0.66)
    if "4000" in s: return (1.0, 0.94, 0.86)
    if "5000" in s: return (0.98, 0.98, 1.0)
    if "6000" in s or "6500" in s: return (0.90, 0.95, 1.0)
    return (1.0, 0.86, 0.68)


def _limpar_num(v: Any, default: float = 0.0) -> float:
    try:
        x = float(v)
        return default if (math.isnan(x) or math.isinf(x)) else round(x, 4)
    except Exception:
        return default


def calcular_camera_por_preset(dados: dict, cfg_global: dict, rb: dict) -> tuple[list[float], list[float]]:
    preset = str(rb.get("preset_camera") or "Interior — Ambiente Selecionado")
    b = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]
    bx0, by0, bx1, by1 = float(b[0]), float(b[1]), float(b[2]), float(b[3])
    cx, cy = 0.5 * (bx0 + bx1), 0.5 * (by0 + by1)
    dx, dy = max(3.0, bx1 - bx0), max(3.0, by1 - by0)
    span = math.hypot(dx, dy)
    z0 = float(cfg_global.get("nivel_piso_base", 0.0))
    z_teto = float(cfg_global.get("nivel_laje_sup", 2.90))

    if preset == "Manual (Coordenadas X, Y, Z)":
        return (
            [_limpar_num(rb.get("cam_x"), cx), _limpar_num(rb.get("cam_y"), cy), _limpar_num(rb.get("cam_z"), z0 + 1.60)],
            [_limpar_num(rb.get("alvo_x"), cx + 2.0), _limpar_num(rb.get("alvo_y"), cy + 2.0), _limpar_num(rb.get("alvo_z"), z0 + 1.45)],
        )
    if preset == "Interior — Ambiente Selecionado":
        ambs = dados.get("ambientes") or []
        nome_a = str(rb.get("ambiente_cam") or "")
        amb = next((a for a in ambs if a.get("nome") == nome_a), None)
        if amb is None and ambs:
            amb = max(ambs, key=lambda x: float(x.get("area", 0.0)))
        if amb:
            ab = amb.get("bounds") or b
            ax0, ay0, ax1, ay1 = float(ab[0]), float(ab[1]), float(ab[2]), float(ab[3])
            zp = float(amb.get("nivel_piso", z0))
            px = ax0 + 0.16 * max(0.8, ax1 - ax0)
            py = ay0 + 0.16 * max(0.8, ay1 - ay0)
            tx = ax0 + 0.78 * max(0.8, ax1 - ax0)
            ty = ay0 + 0.78 * max(0.8, ay1 - ay0)
            return ([round(px, 3), round(py, 3), round(zp + 1.55, 3)], [round(tx, 3), round(ty, 3), round(zp + 1.45, 3)])
    if "Frontal (Sul)" in preset:
        return ([round(cx + 0.20 * dx, 3), round(by0 - 0.85 * span, 3), round(z0 + 1.75, 3)], [round(cx, 3), round(cy, 3), round(z0 + 0.55 * z_teto, 3)])
    if "Posterior (Norte)" in preset:
        return ([round(cx - 0.20 * dx, 3), round(by1 + 0.85 * span, 3), round(z0 + 1.75, 3)], [round(cx, 3), round(cy, 3), round(z0 + 0.55 * z_teto, 3)])
    if "Lateral Leste" in preset:
        return ([round(bx1 + 0.85 * span, 3), round(cy - 0.15 * dy, 3), round(z0 + 1.75, 3)], [round(cx, 3), round(cy, 3), round(z0 + 0.55 * z_teto, 3)])
    if "Lateral Oeste" in preset:
        return ([round(bx0 - 0.85 * span, 3), round(cy + 0.15 * dy, 3), round(z0 + 1.75, 3)], [round(cx, 3), round(cy, 3), round(z0 + 0.55 * z_teto, 3)])
    if "Aérea" in preset or "Isométrica" in preset:
        return ([round(bx0 - 0.65 * span, 3), round(by0 - 0.65 * span, 3), round(z_teto + 0.75 * span, 3)], [round(cx, 3), round(cy, 3), round(z0 + 0.40 * z_teto, 3)])
    return ([round(cx, 3), round(by0 - 0.8 * span, 3), round(z0 + 1.70, 3)], [round(cx, 3), round(cy, 3), round(z0 + 1.50, 3)])


def montar_payload_render_blender(
    dados: dict,
    cfg_global: dict,
    modelo_3d: dict,
    hdri_bytes_b64: str = "",
    hdri_ext: str = ".hdr",
) -> dict:
    rb = garantir_cfg_render_blender(cfg_global)
    malhas = (modelo_3d or {}).get("malhas") or {}
    ocultar_teto = bool(rb.get("ocultar_teto_topo", False))
    inc_mep = bool(rb.get("incluir_mep_visivel", False))

    camadas_out = []
    # Envia todas as camadas para permitir alternar Teto/MEP ao vivo no Visor 3D;
    # o script do Blender também respeita `enscape.ocultar_teto_topo` e `enscape.incluir_mep_visivel`.
    for chave, mat_spec in _MATERIAIS_CAMADAS_BLENDER.items():
        itens = malhas.get(chave)
        if not itens:
            continue

        verts_all: list[list[float]] = []
        faces_all: list[list[int]] = []
        eh_faces_diretas = chave in ("telhado", "telhado_oitoes")

        if eh_faces_diretas:
            for face in itens:
                if not face or len(face) < 3:
                    continue
                off = len(verts_all)
                for p in face:
                    verts_all.append([_limpar_num(p[0]), _limpar_num(p[1]), _limpar_num(p[2])])
                faces_all.append(list(range(off, off + len(face))))
        else:
            for item in itens:
                if not item or len(item) != 2:
                    continue
                vs, qs = item
                if not vs or not qs:
                    continue
                off = len(verts_all)
                for p in vs:
                    verts_all.append([_limpar_num(p[0]), _limpar_num(p[1]), _limpar_num(p[2])])
                for q in qs:
                    idxs = [int(i) + off for i in q]
                    if len(idxs) == 4 and idxs[2] == idxs[3]:
                        idxs = idxs[:3]
                    if len(set(idxs)) >= 3:
                        faces_all.append(idxs)

        if verts_all and faces_all:
            camadas_out.append({"nome": chave, "mat": dict(mat_spec), "verts": verts_all, "faces": faces_all})

    hum_objs = (modelo_3d or {}).get("humanizacao_3d") or []
    if hum_objs:
        camadas_out = [c for c in camadas_out if c["nome"] != "humanizacao"]
        for idx_h, h_obj in enumerate(hum_objs):
            vs_h, fs_h = [], []
            for item in (h_obj.get("malhas") or []):
                if not item or len(item) != 2:
                    continue
                vs, qs = item
                if not vs or not qs:
                    continue
                off = len(vs_h)
                for p in vs:
                    vs_h.append([_limpar_num(p[0]), _limpar_num(p[1]), _limpar_num(p[2])])
                for q in qs:
                    idxs = [int(i) + off for i in q]
                    if len(idxs) == 4 and idxs[2] == idxs[3]:
                        idxs = idxs[:3]
                    if len(set(idxs)) >= 3:
                        fs_h.append(idxs)
            if vs_h and fs_h:
                camadas_out.append({
                    "nome": f"hum_{idx_h:03d}",
                    "mat": {
                        "cor": str(h_obj.get("cor") or "#94a3b8"),
                        "rough": _limpar_num(h_obj.get("rough", 0.65), 0.65),
                        "metal": _limpar_num(h_obj.get("metal", 0.05), 0.05),
                        "alpha": _limpar_num(h_obj.get("opac", 1.0), 1.0),
                        "tipo": "humanizacao",
                    },
                    "verts": vs_h,
                    "faces": fs_h,
                })

    luzes_out = []
    z0_p = float(cfg_global.get("nivel_piso_base", 0.0))
    for il in dados.get("iluminacao") or []:
        if not isinstance(il, dict) or not il.get("ativo", True):
            continue
        pot_w = max(3.0, float(il.get("potencia_w", 12.0) or 12.0))
        qtd = max(1, int(il.get("qtd_no_ponto", 1) or 1))
        eh_lin = bool(il.get("linear", False))
        luzes_out.append({
            "id": str(il.get("id") or f"L{len(luzes_out)+1}"),
            "tipo": "AREA" if eh_lin else "POINT",
            "x": _limpar_num(il.get("cx", 0.0)),
            "y": _limpar_num(il.get("cy", 0.0)),
            "z": _limpar_num(float(il.get("altura_z", z0_p + 2.65)) - 0.08),
            "watts_blender": round(pot_w * qtd * 3.8, 1),
            "rgb": list(_cor_temp_rgb(il.get("temp_cor", "3000K"))),
            "tamanho_m": round(max(0.18, float(il.get("comprimento_m", 1.2) or 1.2)), 2) if eh_lin else 0.14,
            "rot_z_deg": _limpar_num(il.get("rotacao_graus", 0.0)),
        })

    for gs in dados.get("gesso_complexo") or []:
        if not isinstance(gs, dict) or not gs.get("ativo", True) or not gs.get("tem_led_indireto", False):
            continue
        luzes_out.append({
            "id": f"LED_{gs.get('id', 'GS')}",
            "tipo": "AREA",
            "x": _limpar_num(gs.get("cx", 0.0)),
            "y": _limpar_num(gs.get("cy", 0.0)),
            "z": _limpar_num(float(gs.get("altura_z", z0_p + 2.60)) - 0.06),
            "watts_blender": round(max(25.0, float(gs.get("comprimento_m", 3.0) or 3.0) * 28.0), 1),
            "rgb": [1.0, 0.85, 0.64],
            "tamanho_m": round(max(0.8, min(3.5, float(gs.get("comprimento_m", 2.0) or 2.0) * 0.5)), 2),
            "rot_z_deg": 0.0,
        })

    cam_pos, cam_alvo = calcular_camera_por_preset(dados, cfg_global, rb)
    res_p = rb.get("resolucao_preset", list(OPCOES_RESOLUCAO.keys())[0])
    if res_p in OPCOES_RESOLUCAO and res_p != "Personalizada":
        w_px, h_px = OPCOES_RESOLUCAO[res_p]
    else:
        w_px = max(320, min(4096, int(rb.get("largura_px", 1280))))
        h_px = max(240, min(4096, int(rb.get("altura_px", 720))))

    b = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]
    samples = int(OPCOES_QUALIDADE.get(rb.get("qualidade", ""), 64))

    ambs_min = [
        {
            "nome": str(a.get("nome") or f"Amb {i}"),
            "cx": _limpar_num(a.get("cx", 0.0)),
            "cy": _limpar_num(a.get("cy", 0.0)),
            "z_piso": _limpar_num(a.get("nivel_piso", z0_p)),
            "area": _limpar_num(a.get("area", 0.0)),
            "bounds": [_limpar_num(v) for v in (a.get("bounds") or b)],
        }
        for i, a in enumerate(dados.get("ambientes") or [], start=1)
        if isinstance(a, dict)
    ]
    paredes_2d = [
        [_limpar_num(w["x1"]), _limpar_num(w["y1"]), _limpar_num(w["x2"]), _limpar_num(w["y2"])]
        for w in (dados.get("paredes") or [])
        if isinstance(w, dict) and math.hypot(float(w.get("x2", 0)) - float(w.get("x1", 0)), float(w.get("y2", 0)) - float(w.get("y1", 0))) >= 0.04
    ]

    return {
        "bounds": [_limpar_num(b[0]), _limpar_num(b[1]), _limpar_num(b[2]), _limpar_num(b[3])],
        "z_piso_base": _limpar_num(z0_p),
        "z_laje_sup": _limpar_num(cfg_global.get("nivel_laje_sup", 2.90), 2.90),
        "ambientes": ambs_min,
        "paredes_2d": paredes_2d,
        "camadas": camadas_out,
        "luzes": luzes_out,
        "camera": {
            "pos": cam_pos,
            "alvo": cam_alvo,
            "projecao": str(rb.get("projecao", OPCOES_PROJECAO_CAM[0])),
            "lente_mm": _limpar_num(rb.get("lente_mm", 24.0), 24.0),
            "shift_y": _limpar_num(rb.get("shift_y", 0.0), 0.0),
            "ortho_scale": _limpar_num(rb.get("ortho_scale", 12.0), 12.0),
            "usar_dof": bool(rb.get("usar_dof", False)),
            "dof_fstop": _limpar_num(rb.get("dof_fstop", 4.0), 4.0),
            "dof_foco_m": _limpar_num(rb.get("dof_foco_m", 4.5), 4.5),
        },
        "enscape": {
            "motor": str(rb.get("motor", OPCOES_MOTOR_BLENDER[0])),
            "dispositivo": str(rb.get("dispositivo", OPCOES_DISPOSITIVO[0])),
            "estilo": str(rb.get("estilo", OPCOES_ESTILO_ENSCAPE[0])),
            "contornos_pct": int(rb.get("contornos_pct", 0)),
            "samples": samples,
            "denoise_ai": bool(rb.get("denoise_ai", True)),
            "max_bounces": int(rb.get("max_bounces", 8)),
            "color_mgmt": str(rb.get("color_mgmt", "AgX")),
            "look_cor": str(rb.get("look_cor", "Medium High Contrast")),
            "exposicao_ev": _limpar_num(rb.get("exposicao_ev", 0.0), 0.0),
            "temp_cor_k": int(rb.get("temp_cor_k", 5800)),
            "saturacao": int(rb.get("saturacao", 105)),
            "bloom_pct": int(rb.get("bloom_pct", 15)),
            "vinheta_pct": int(rb.get("vinheta_pct", 10)),
            "tipo_ceu": str(rb.get("tipo_ceu", OPCOES_CEU_TIPO[0])),
            "hdri_caminho_local": str(rb.get("hdri_caminho_local") or "").strip(),
            "hdri_bytes_b64": hdri_bytes_b64,
            "hdri_ext": hdri_ext,
            "hdri_forca": _limpar_num(rb.get("hdri_forca", 1.0), 1.0),
            "hdri_rotacao_graus": _limpar_num(rb.get("hdri_rotacao_graus", 0.0), 0.0),
            "hora_dia": _limpar_num(rb.get("hora_dia", 10.5), 10.5),
            "azimute_sol": _limpar_num(rb.get("azimute_sol", 135.0), 135.0),
            "intensidade_sol": _limpar_num(rb.get("intensidade_sol", 1.0), 1.0),
            "nevoa_pct": int(rb.get("nevoa_pct", 5)),
            "luzes_artificiais_pct": int(rb.get("luzes_artificiais_pct", 100)),
            "largura_px": w_px,
            "altura_px": h_px,
            "formato": str(rb.get("formato", "PNG")).upper(),
            "fundo_transparente": bool(rb.get("fundo_transparente", False)),
            "ocultar_teto_topo": ocultar_teto,
            "incluir_mep_visivel": inc_mep,
        },
    }


SCRIPT_BPY_RENDER_HEADLESS = '"""\nScript Headless Blender (blender --background --factory-startup --python script.py -- cena.json saida.png)\nReconstroi a cena BIM em off-screen com correspondencia exata 1:1 da camera do Visor 3D Interativo\n(sensor 36mm HORIZONTAL, Perspectiva 2 Pontos c/ shift_y exato, Ortografica c/ ortho_scale exato,\nDoF f-stop/foco), aplica os estilos Enscape e grava SOMENTE a imagem renderizada.\n"""\n\nimport base64\nimport json\nimport math\nimport os\nimport sys\nimport tempfile\n\nimport bpy\nfrom mathutils import Vector\n\n\ndef _hex_to_linear_rgba(hex_str, alpha=1.0):\n    h = str(hex_str or "#cccccc").strip().lstrip("#")\n    if len(h) != 6:\n        h = "cccccc"\n    r, g, b = int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0\n    def _s2l(c):\n        return (c / 12.92) if c <= 0.04045 else (((c + 0.055) / 1.055) ** 2.4)\n    return (_s2l(r), _s2l(g), _s2l(b), float(alpha))\n\n\ndef _kelvin_gain_rgb(kelvin):\n    k = max(2500.0, min(10000.0, float(kelvin)))\n    t = (k - 6000.0) / 4000.0\n    if t >= 0:\n        return (1.0 - 0.14 * t, 1.0 - 0.03 * t, 1.0 + 0.14 * t)\n    w = -t\n    return (1.0 + 0.16 * w, 1.0 + 0.03 * w, 1.0 - 0.18 * w)\n\n\ndef _criar_material_pbr(nome, mat_spec, estilo_enscape):\n    mat = bpy.data.materials.new(name=nome)\n    mat.use_nodes = True\n    nt = mat.node_tree\n    nt.nodes.clear()\n\n    out_n = nt.nodes.new("ShaderNodeOutputMaterial")\n    out_n.location = (400, 0)\n    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")\n    bsdf.location = (80, 0)\n    nt.links.new(bsdf.outputs["BSDF"], out_n.inputs["Surface"])\n\n    tipo = str(mat_spec.get("tipo") or "reboco")\n    alpha = float(mat_spec.get("alpha", 1.0))\n    emissive = float(mat_spec.get("emissive", 0.0))\n    rough = float(mat_spec.get("rough", 0.7))\n    metal = float(mat_spec.get("metal", 0.0))\n    rgba = _hex_to_linear_rgba(mat_spec.get("cor", "#cccccc"), 1.0)\n\n    eh_white = "Maquete Branca" in estilo_enscape\n    eh_clay = "Poliestireno" in estilo_enscape or "Clay" in estilo_enscape\n    eh_lightview = "Vista de Luz" in estilo_enscape\n\n    if (eh_white or eh_clay or eh_lightview) and tipo not in ("vidro", "agua", "emissivo"):\n        if eh_white:\n            rgba = (0.86, 0.86, 0.86, 1.0)\n            rough, metal = 0.78, 0.0\n        elif eh_clay:\n            rgba = (0.84, 0.81, 0.76, 1.0)\n            rough, metal = 0.72, 0.0\n            if "Subsurface Weight" in bsdf.inputs:\n                bsdf.inputs["Subsurface Weight"].default_value = 0.25\n        else:\n            rgba = (0.62, 0.62, 0.62, 1.0)\n            rough, metal = 0.90, 0.0\n\n    bsdf.inputs["Base Color"].default_value = rgba\n    if "Roughness" in bsdf.inputs:\n        bsdf.inputs["Roughness"].default_value = max(0.02, min(1.0, rough))\n    if "Metallic" in bsdf.inputs:\n        bsdf.inputs["Metallic"].default_value = max(0.0, min(1.0, metal))\n\n    if tipo in ("vidro", "agua"):\n        for tr_name in ("Transmission Weight", "Transmission"):\n            if tr_name in bsdf.inputs:\n                bsdf.inputs[tr_name].default_value = 0.88 if tipo == "vidro" else 0.78\n                break\n        if "IOR" in bsdf.inputs:\n            bsdf.inputs["IOR"].default_value = 1.50 if tipo == "vidro" else 1.333\n        if "Alpha" in bsdf.inputs:\n            bsdf.inputs["Alpha"].default_value = max(0.18, min(0.65, alpha))\n        if hasattr(mat, "blend_method"):\n            try:\n                mat.blend_method = "BLEND"\n            except Exception:\n                pass\n    elif alpha < 0.98 and "Alpha" in bsdf.inputs:\n        bsdf.inputs["Alpha"].default_value = alpha\n\n    if (not eh_white and not eh_clay and not eh_lightview) and tipo in ("reboco", "concreto", "madeira", "pedra", "telha", "grama"):\n        tex_coord = nt.nodes.new("ShaderNodeTexCoord")\n        tex_coord.location = (-620, -160)\n        noise = nt.nodes.new("ShaderNodeTexNoise")\n        noise.location = (-380, -160)\n        noise.inputs["Scale"].default_value = 22.0 if tipo in ("reboco", "concreto") else (9.0 if tipo == "madeira" else 14.0)\n        noise.inputs["Detail"].default_value = 6.0\n        bump = nt.nodes.new("ShaderNodeBump")\n        bump.location = (-140, -160)\n        bump.inputs["Strength"].default_value = 0.06 if tipo in ("reboco", "pedra") else (0.12 if tipo in ("concreto", "telha", "grama") else 0.09)\n        bump.inputs["Distance"].default_value = 0.015\n        nt.links.new(tex_coord.outputs["Object"], noise.inputs["Vector"])\n        nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])\n        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])\n\n    if emissive > 0.0:\n        for em_c in ("Emission Color", "Emission"):\n            if em_c in bsdf.inputs:\n                bsdf.inputs[em_c].default_value = rgba\n                break\n        if "Emission Strength" in bsdf.inputs:\n            bsdf.inputs["Emission Strength"].default_value = emissive\n\n    return mat\n\n\ndef _configurar_motor_render(scene, ens):\n    motor_txt = str(ens.get("motor") or "Cycles")\n    disp_txt = str(ens.get("dispositivo") or "Auto")\n    samples = max(8, int(ens.get("samples", 64)))\n    denoise = bool(ens.get("denoise_ai", True))\n    max_b = max(2, int(ens.get("max_bounces", 8)))\n\n    if "Workbench" in motor_txt:\n        scene.render.engine = "BLENDER_WORKBENCH"\n        try:\n            scene.display.shading.light = "STUDIO"\n            scene.display.shading.color_type = "MATERIAL" if "Fotorrealista" in str(ens.get("estilo", "")) else "SINGLE"\n            scene.display.shading.show_cavity = True\n            scene.display.shading.show_shadows = True\n        except Exception:\n            pass\n    elif "EEVEE" in motor_txt:\n        for eng in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):\n            try:\n                scene.render.engine = eng\n                break\n            except Exception:\n                continue\n        try:\n            scene.eevee.taa_render_samples = min(128, max(16, samples))\n        except Exception:\n            pass\n        for attr, val in (("use_raytracing", True), ("use_gtao", True), ("use_bloom", int(ens.get("bloom_pct", 0)) > 0)):\n            if hasattr(scene.eevee, attr):\n                try:\n                    setattr(scene.eevee, attr, val)\n                except Exception:\n                    pass\n    else:\n        scene.render.engine = "CYCLES"\n        scene.cycles.samples = samples\n        scene.cycles.use_adaptive_sampling = True\n        scene.cycles.adaptive_threshold = 0.025\n        scene.cycles.max_bounces = max_b\n        scene.cycles.diffuse_bounces = min(4, max_b)\n        scene.cycles.glossy_bounces = min(4, max_b)\n        scene.cycles.transmission_bounces = min(6, max_b)\n        scene.cycles.transparent_max_bounces = min(8, max_b)\n        scene.cycles.use_denoising = denoise\n        if denoise:\n            for d_name in ("OPENIMAGEDENOISE", "OPTIX"):\n                try:\n                    scene.cycles.denoiser = d_name\n                    break\n                except Exception:\n                    continue\n\n        usar_cpu_forcado = disp_txt.strip().upper() == "CPU"\n        gpu_ativada = False\n        if not usar_cpu_forcado:\n            try:\n                prefs = bpy.context.preferences.addons["cycles"].preferences\n                for backend in ("OPTIX", "CUDA", "HIP", "ONEAPI", "METAL"):\n                    try:\n                        prefs.compute_device_type = backend\n                        prefs.get_devices()\n                        gpus = [d for d in prefs.devices if d.type != "CPU"]\n                        if gpus:\n                            for d in prefs.devices:\n                                d.use = (d.type != "CPU")\n                            scene.cycles.device = "GPU"\n                            gpu_ativada = True\n                            break\n                    except Exception:\n                        continue\n            except Exception:\n                gpu_ativada = False\n        if not gpu_ativada:\n            scene.cycles.device = "CPU"\n\n\ndef _configurar_mundo_e_ceu(scene, ens, temp_files):\n    world = bpy.data.worlds.new("Mundo_Enscape")\n    scene.world = world\n    world.use_nodes = True\n    nt = world.node_tree\n    nt.nodes.clear()\n\n    out_w = nt.nodes.new("ShaderNodeOutputWorld")\n    out_w.location = (450, 0)\n    bg = nt.nodes.new("ShaderNodeBackground")\n    bg.location = (220, 0)\n    nt.links.new(bg.outputs["Background"], out_w.inputs["Surface"])\n\n    tipo_ceu = str(ens.get("tipo_ceu") or "Céu Físico Nishita")\n    hora = float(ens.get("hora_dia", 10.5))\n    az_deg = float(ens.get("azimute_sol", 135.0))\n    int_sol = float(ens.get("intensidade_sol", 1.0))\n\n    if 5.5 <= hora <= 18.5:\n        t_dia = (hora - 5.5) / 13.0\n        elev_deg = max(2.0, 68.0 * math.sin(math.pi * t_dia))\n    else:\n        elev_deg = -12.0\n    eh_noite = elev_deg < 1.5\n\n    hdri_path = ""\n    if "HDRI" in tipo_ceu:\n        b64_h = str(ens.get("hdri_bytes_b64") or "")\n        if b64_h:\n            ext_h = str(ens.get("hdri_ext") or ".hdr")\n            tf_h = tempfile.NamedTemporaryFile(suffix=ext_h, delete=False)\n            tf_h.write(base64.b64decode(b64_h))\n            tf_h.close()\n            hdri_path = tf_h.name\n            temp_files.append(hdri_path)\n        elif ens.get("hdri_caminho_local") and os.path.isfile(str(ens["hdri_caminho_local"])):\n            hdri_path = str(ens["hdri_caminho_local"])\n\n    if hdri_path and os.path.isfile(hdri_path):\n        tc = nt.nodes.new("ShaderNodeTexCoord")\n        mp = nt.nodes.new("ShaderNodeMapping")\n        mp.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(float(ens.get("hdri_rotacao_graus", 0.0))))\n        env = nt.nodes.new("ShaderNodeTexEnvironment")\n        env.image = bpy.data.images.load(hdri_path, check_existing=True)\n        nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])\n        nt.links.new(mp.outputs["Vector"], env.inputs["Vector"])\n        nt.links.new(env.outputs["Color"], bg.inputs["Color"])\n        bg.inputs["Strength"].default_value = max(0.05, float(ens.get("hdri_forca", 1.0)))\n    elif "Estúdio" in tipo_ceu:\n        bg.inputs["Color"].default_value = (0.82, 0.85, 0.90, 1.0)\n        bg.inputs["Strength"].default_value = 0.85 * int_sol\n        sun_d = bpy.data.lights.new("Sol_Estudio", type="SUN")\n        sun_d.energy = 2.5 * int_sol\n        sun_o = bpy.data.objects.new("Sol_Estudio", sun_d)\n        scene.collection.objects.link(sun_o)\n        sun_o.rotation_euler = (math.radians(48.0), 0.0, math.radians(az_deg))\n    else:\n        if eh_noite:\n            bg.inputs["Color"].default_value = (0.012, 0.020, 0.042, 1.0)\n            bg.inputs["Strength"].default_value = max(0.12, 0.35 * int_sol)\n            moon_d = bpy.data.lights.new("Luar_Noturno", type="SUN")\n            moon_d.energy = 0.18 * int_sol\n            moon_d.color = (0.68, 0.80, 1.0)\n            moon_o = bpy.data.objects.new("Luar_Noturno", moon_d)\n            scene.collection.objects.link(moon_o)\n            moon_o.rotation_euler = (math.radians(52.0), 0.0, math.radians(az_deg))\n        else:\n            sky = nt.nodes.new("ShaderNodeTexSky")\n            sky.location = (-80, 0)\n            for sky_tp in ("NISHITA", "PREETHAM"):\n                try:\n                    sky.sky_type = sky_tp\n                    break\n                except Exception:\n                    continue\n            if hasattr(sky, "sun_elevation"):\n                sky.sun_elevation = math.radians(elev_deg)\n            if hasattr(sky, "sun_rotation"):\n                sky.sun_rotation = math.radians(az_deg)\n            if hasattr(sky, "sun_intensity"):\n                sky.sun_intensity = max(0.1, int_sol)\n            if hasattr(sky, "air_density"):\n                sky.air_density = 1.0 + (int(ens.get("nevoa_pct", 0)) / 100.0) * 1.8\n            if hasattr(sky, "dust_density"):\n                sky.dust_density = 1.0 + (int(ens.get("nevoa_pct", 0)) / 100.0) * 2.5\n            nt.links.new(sky.outputs["Color"], bg.inputs["Color"])\n            bg.inputs["Strength"].default_value = 0.55 if "CYCLES" in scene.render.engine else 0.90\n            if "CYCLES" not in scene.render.engine:\n                sun_d = bpy.data.lights.new("Sol_EEVEE", type="SUN")\n                sun_d.energy = 3.2 * int_sol\n                sun_d.color = (1.0, 0.90, 0.74) if elev_deg < 20.0 else (1.0, 0.97, 0.92)\n                sun_o = bpy.data.objects.new("Sol_EEVEE", sun_d)\n                scene.collection.objects.link(sun_o)\n                sun_o.rotation_euler = (math.radians(90.0 - elev_deg), 0.0, math.radians(az_deg))\n\n    nevoa_pct = int(ens.get("nevoa_pct", 0))\n    if nevoa_pct >= 10 and "CYCLES" in scene.render.engine:\n        try:\n            vol = nt.nodes.new("ShaderNodeVolumeScatter")\n            vol.location = (220, -180)\n            vol.inputs["Density"].default_value = (nevoa_pct / 100.0) * 0.0045\n            vol.inputs["Anisotropy"].default_value = 0.55\n            nt.links.new(vol.outputs["Volume"], out_w.inputs["Volume"])\n        except Exception:\n            pass\n\n\ndef _configurar_compositor_enscape(scene, ens):\n    bloom_pct = int(ens.get("bloom_pct", 0))\n    sat_pct = int(ens.get("saturacao", 100))\n    temp_k = int(ens.get("temp_cor_k", 5800))\n    vin_pct = int(ens.get("vinheta_pct", 0))\n\n    if bloom_pct <= 0 and sat_pct == 100 and abs(temp_k - 6000) < 150 and vin_pct <= 0:\n        return\n\n    nt = None\n    try:\n        if hasattr(scene, "compositing_node_group"):\n            ng = bpy.data.node_groups.new("Comp_Enscape", "CompositorNodeTree")\n            scene.compositing_node_group = ng\n            nt = ng\n        else:\n            scene.use_nodes = True\n            nt = scene.node_tree\n    except Exception:\n        return\n    if nt is None:\n        return\n\n    nt.nodes.clear()\n    rl = nt.nodes.new("CompositorNodeRLayers")\n    rl.location = (-400, 0)\n    cur_out = rl.outputs["Image"]\n\n    if bloom_pct > 0:\n        try:\n            gl = nt.nodes.new("CompositorNodeGlare")\n            gl.location = (-160, 0)\n            gl.glare_type = "FOG_GLOW"\n            if hasattr(gl, "quality"):\n                gl.quality = "MEDIUM"\n            if hasattr(gl, "threshold"):\n                gl.threshold = max(0.4, 1.35 - (bloom_pct / 100.0) * 0.85)\n            if hasattr(gl, "mix"):\n                gl.mix = -1.0 + (bloom_pct / 100.0) * 0.75\n            nt.links.new(cur_out, gl.inputs["Image"])\n            cur_out = gl.outputs["Image"]\n        except Exception:\n            pass\n\n    if abs(temp_k - 6000) >= 150:\n        try:\n            cb = nt.nodes.new("CompositorNodeColorBalance")\n            cb.location = (60, 0)\n            cb.correction_method = "LIFT_GAMMA_GAIN"\n            cb.gain = _kelvin_gain_rgb(temp_k)\n            nt.links.new(cur_out, cb.inputs["Image"])\n            cur_out = cb.outputs["Image"]\n        except Exception:\n            pass\n\n    if sat_pct != 100:\n        try:\n            hsv = nt.nodes.new("CompositorNodeHueSat")\n            hsv.location = (260, 0)\n            if "Saturation" in hsv.inputs:\n                hsv.inputs["Saturation"].default_value = max(0.0, min(2.0, sat_pct / 100.0))\n            nt.links.new(cur_out, hsv.inputs["Image"])\n            cur_out = hsv.outputs["Image"]\n        except Exception:\n            pass\n\n    comp = None\n    for out_cls in ("CompositorNodeComposite", "NodeGroupOutput"):\n        try:\n            comp = nt.nodes.new(out_cls)\n            comp.location = (520, 0)\n            break\n        except Exception:\n            continue\n    if comp is not None and len(comp.inputs) > 0:\n        nt.links.new(cur_out, comp.inputs[0])\n\n\ndef main():\n    argv = sys.argv\n    if "--" not in argv:\n        raise RuntimeError("Uso: blender -b -P script.py -- cena.json saida.png")\n    args = argv[argv.index("--") + 1:]\n    cena_path, out_path = args[0], args[1]\n\n    with open(cena_path, "r", encoding="utf-8") as f:\n        payload = json.load(f)\n\n    bpy.ops.wm.read_factory_settings(use_empty=True)\n    scene = bpy.context.scene\n    ens = payload.get("enscape") or {}\n    cam_cfg = payload.get("camera") or {}\n    temp_files = []\n\n    try:\n        estilo = str(ens.get("estilo") or "Fotorrealista (Normal)")\n        ocultar_teto = bool(ens.get("ocultar_teto_topo", False))\n        inc_mep = bool(ens.get("incluir_mep_visivel", False))\n        set_teto = {"telhado", "telhado_oitoes", "laje_sup", "gesso", "gesso_complexo"}\n        set_mep = {"eletrica", "quadros_eletricos", "hidro_equipamentos", "hidro_pontos", "cftv"}\n\n        for cam in payload.get("camadas") or []:\n            nome = str(cam.get("nome") or "Obj")\n            if ocultar_teto and nome in set_teto:\n                continue\n            if (not inc_mep) and nome in set_mep:\n                continue\n            verts = cam.get("verts") or []\n            faces = cam.get("faces") or []\n            if not verts or not faces:\n                continue\n            me = bpy.data.meshes.new("ME_" + nome)\n            me.from_pydata(verts, [], faces)\n            me.update()\n            ob = bpy.data.objects.new(nome, me)\n            scene.collection.objects.link(ob)\n            mat = _criar_material_pbr("MAT_" + nome, cam.get("mat") or {}, estilo)\n            ob.data.materials.append(mat)\n\n        bnds = payload.get("bounds") or [0.0, 0.0, 10.0, 8.0]\n        cx_g = 0.5 * (bnds[0] + bnds[2])\n        cy_g = 0.5 * (bnds[1] + bnds[3])\n        z_g = float(payload.get("z_piso_base", 0.0)) - 0.16\n        me_g = bpy.data.meshes.new("ME_Solo_Entorno")\n        me_g.from_pydata(\n            [(cx_g - 120, cy_g - 120, z_g), (cx_g + 120, cy_g - 120, z_g), (cx_g + 120, cy_g + 120, z_g), (cx_g - 120, cy_g + 120, z_g)],\n            [], [(0, 1, 2, 3)],\n        )\n        ob_g = bpy.data.objects.new("Solo_Entorno", me_g)\n        scene.collection.objects.link(ob_g)\n        ob_g.data.materials.append(_criar_material_pbr("MAT_Solo_Entorno", {"cor": "#bfc4ba", "rough": 0.94, "metal": 0.0, "tipo": "grama"}, estilo))\n\n        mult_luz = max(0.0, float(ens.get("luzes_artificiais_pct", 100)) / 100.0)\n        if mult_luz > 0.01:\n            for lz in payload.get("luzes") or []:\n                ltp = "AREA" if lz.get("tipo") == "AREA" else "POINT"\n                ld = bpy.data.lights.new(name=str(lz.get("id") or "Luz"), type=ltp)\n                ld.energy = float(lz.get("watts_blender", 45.0)) * mult_luz\n                rgb = lz.get("rgb") or [1.0, 0.88, 0.72]\n                ld.color = (float(rgb[0]), float(rgb[1]), float(rgb[2]))\n                if ltp == "AREA":\n                    ld.shape = "RECTANGLE"\n                    ld.size = max(0.15, float(lz.get("tamanho_m", 1.0)))\n                    ld.size_y = 0.08\n                else:\n                    ld.shadow_soft_size = float(lz.get("tamanho_m", 0.14))\n                lo = bpy.data.objects.new(name=str(lz.get("id") or "Luz"), object_data=ld)\n                scene.collection.objects.link(lo)\n                lo.location = (float(lz["x"]), float(lz["y"]), float(lz["z"]))\n                lo.rotation_euler = (0.0, 0.0, math.radians(float(lz.get("rot_z_deg", 0.0))))\n\n        # Câmera calibrada 1:1 com o Visor 3D Interativo (sensor_fit = HORIZONTAL, 36 mm!)\n        cam_data = bpy.data.cameras.new("Cam_Enscape")\n        cam_data.sensor_fit = "HORIZONTAL"\n        cam_data.sensor_width = 36.0\n        cam_obj = bpy.data.objects.new("Cam_Enscape", cam_data)\n        scene.collection.objects.link(cam_obj)\n        scene.camera = cam_obj\n\n        p_cam = Vector(cam_cfg.get("pos") or [2.0, 2.0, 1.6])\n        p_alvo = Vector(cam_cfg.get("alvo") or [5.0, 4.0, 1.5])\n        cam_obj.location = p_cam\n        direc = p_alvo - p_cam\n        if direc.length < 0.05:\n            direc = Vector((1.0, 1.0, 0.0))\n\n        proj_txt = str(cam_cfg.get("projecao") or "Perspectiva 2 Pontos")\n        if "Ortográfica" in proj_txt:\n            cam_data.type = "ORTHO"\n            ortho_def = max(6.0, math.hypot(bnds[2] - bnds[0], bnds[3] - bnds[1]) * 1.25)\n            cam_data.ortho_scale = max(1.5, float(cam_cfg.get("ortho_scale", ortho_def) or ortho_def))\n            cam_obj.rotation_euler = direc.to_track_quat("-Z", "Y").to_euler()\n        elif "2 Pontos" in proj_txt:\n            cam_data.type = "PERSP"\n            cam_data.lens = max(12.0, min(120.0, float(cam_cfg.get("lente_mm", 24.0))))\n            dir_xy = Vector((direc.x, direc.y, 0.0))\n            if dir_xy.length < 0.05:\n                dir_xy = Vector((1.0, 0.0, 0.0))\n            cam_obj.rotation_euler = dir_xy.to_track_quat("-Z", "Y").to_euler()\n            if "shift_y" in cam_cfg and cam_cfg.get("shift_y") is not None:\n                cam_data.shift_y = max(-0.45, min(0.45, float(cam_cfg["shift_y"])))\n            else:\n                dz_ratio = direc.z / max(0.2, dir_xy.length)\n                cam_data.shift_y = max(-0.35, min(0.35, dz_ratio * (cam_data.lens / 36.0)))\n        else:\n            cam_data.type = "PERSP"\n            cam_data.lens = max(12.0, min(120.0, float(cam_cfg.get("lente_mm", 24.0))))\n            cam_obj.rotation_euler = direc.to_track_quat("-Z", "Y").to_euler()\n            cam_data.shift_y = max(-0.45, min(0.45, float(cam_cfg.get("shift_y", 0.0) or 0.0)))\n\n        cam_data.clip_start = 0.05\n        cam_data.clip_end = 500.0\n        if bool(cam_cfg.get("usar_dof", False)):\n            cam_data.dof.use_dof = True\n            cam_data.dof.focus_distance = max(0.3, float(cam_cfg.get("dof_foco_m", direc.length)))\n            cam_data.dof.aperture_fstop = max(1.2, min(22.0, float(cam_cfg.get("dof_fstop", 4.0))))\n\n        _configurar_motor_render(scene, ens)\n        _configurar_mundo_e_ceu(scene, ens, temp_files)\n\n        cont_pct = int(ens.get("contornos_pct", 0))\n        if cont_pct > 0:\n            try:\n                scene.render.use_freestyle = True\n                scene.render.line_thickness = max(0.4, (cont_pct / 100.0) * 2.2)\n            except Exception:\n                pass\n\n        cm_vt = "False Color" if "Vista de Luz" in estilo else str(ens.get("color_mgmt") or "AgX")\n        for vt_cand in (cm_vt, "AgX", "Filmic", "Standard"):\n            try:\n                scene.view_settings.view_transform = vt_cand\n                break\n            except Exception:\n                continue\n        look_nm = str(ens.get("look_cor") or "None")\n        if "Vista de Luz" not in estilo and look_nm != "None":\n            for lk_cand in (scene.view_settings.view_transform + " - " + look_nm, look_nm, "None"):\n                try:\n                    scene.view_settings.look = lk_cand\n                    break\n                except Exception:\n                    continue\n        scene.view_settings.exposure = float(ens.get("exposicao_ev", 0.0))\n\n        _configurar_compositor_enscape(scene, ens)\n\n        scene.render.resolution_x = max(320, int(ens.get("largura_px", 1280)))\n        scene.render.resolution_y = max(240, int(ens.get("altura_px", 720)))\n        scene.render.resolution_percentage = 100\n        scene.render.film_transparent = bool(ens.get("fundo_transparente", False))\n\n        fmt = str(ens.get("formato") or "PNG").upper()\n        scene.render.image_settings.file_format = fmt if fmt in ("PNG", "JPEG", "WEBP") else "PNG"\n        if fmt == "PNG":\n            scene.render.image_settings.color_mode = "RGBA" if scene.render.film_transparent else "RGB"\n        elif fmt in ("JPEG", "WEBP"):\n            scene.render.image_settings.quality = 92\n\n        scene.render.filepath = out_path\n        bpy.ops.render.render(write_still=True)\n    finally:\n        for tf in temp_files:\n            try:\n                os.remove(tf)\n            except Exception:\n                pass\n\n\nif __name__ == "__main__":\n    main()\n'


def obter_script_bpy_render() -> str:
    return SCRIPT_BPY_RENDER_HEADLESS


def _ext_e_mime(formato: str) -> tuple[str, str]:
    f = str(formato or "PNG").upper()
    if f == "JPEG":
        return ".jpg", "image/jpeg"
    if f == "WEBP":
        return ".webp", "image/webp"
    return ".png", "image/png"


def renderizar_blender_local(payload: dict, blender_exe: str, timeout_s: int = 420) -> tuple[bool, bytes, str, str, float]:
    """Executa `blender --background --factory-startup --python ...` em off-screen e retorna somente a imagem."""
    if not blender_exe or not os.path.isfile(blender_exe):
        return False, b"", "image/png", f"Executável do Blender não encontrado em: `{blender_exe}`", 0.0

    ext, mime = _ext_e_mime((payload.get("enscape") or {}).get("formato", "PNG"))
    t0 = time.time()
    with tempfile.TemporaryDirectory(prefix="gv_blender_off_") as tmpd:
        cena_p = os.path.join(tmpd, "cena.json")
        script_p = os.path.join(tmpd, "render_headless.py")
        out_p = os.path.join(tmpd, f"render{ext}")
        with open(cena_p, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
        with open(script_p, "w", encoding="utf-8") as f:
            f.write(SCRIPT_BPY_RENDER_HEADLESS)

        cmd = [blender_exe, "--background", "--factory-startup", "--python", script_p, "--", cena_p, out_p]
        kw_sub: dict[str, Any] = {"capture_output": True, "text": True, "timeout": timeout_s}
        if platform.system() == "Windows":
            kw_sub["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)

        try:
            proc = subprocess.run(cmd, **kw_sub)
        except subprocess.TimeoutExpired:
            return False, b"", mime, f"Tempo limite de {timeout_s}s atingido. Reduza resolução/samples ou use EEVEE Next.", time.time() - t0
        except Exception as exc:
            return False, b"", mime, f"Falha ao executar Blender: {exc}", time.time() - t0

        dt = round(time.time() - t0, 1)
        if os.path.isfile(out_p) and os.path.getsize(out_p) > 200:
            with open(out_p, "rb") as fi:
                return True, fi.read(), mime, f"Render concluído em {dt:.1f}s!", dt

        tail = (proc.stderr or proc.stdout or "")[-600:].strip()
        return False, b"", mime, f"Blender terminou (código {proc.returncode}) sem gerar imagem.\n{tail}", dt


def renderizar_via_ponte_http(payload: dict, url_ponte: str, token: str = "", timeout_s: int = 420) -> tuple[bool, bytes, str, str, float]:
    """Envia a cena + script para a Ponte HTTP (`ponte_render_blender.py`) e recebe somente a imagem renderizada."""
    base = str(url_ponte or "").strip().rstrip("/")
    if not base.startswith(("http://", "https://")):
        return False, b"", "image/png", "Informe uma URL válida (ex.: http://127.0.0.1:8765 ou https://xxxx.trycloudflare.com).", 0.0

    _, mime = _ext_e_mime((payload.get("enscape") or {}).get("formato", "PNG"))
    body = json.dumps({"payload": payload, "script_bpy": SCRIPT_BPY_RENDER_HEADLESS}, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if token:
        headers["X-Render-Token"] = token.strip()

    t0 = time.time()
    req = urllib.request.Request(f"{base}/render", data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            img_bytes = resp.read()
            ctype = resp.headers.get("Content-Type", mime)
            dt = round(time.time() - t0, 1)
            if len(img_bytes) > 200:
                return True, img_bytes, ctype, f"Imagem recebida da Ponte Blender em {dt:.1f}s!", dt
            return False, b"", mime, "Ponte respondeu sem imagem válida.", dt
    except urllib.error.HTTPError as e:
        det = e.read().decode("utf-8", errors="ignore")[:500]
        return False, b"", mime, f"Erro HTTP {e.code} na Ponte Blender: {det}", round(time.time() - t0, 1)
    except Exception as exc:
        return False, b"", mime, f"Não foi possível conectar à Ponte `{base}`: {exc}", round(time.time() - t0, 1)


def criar_mapa_camera_2d_plotly(dados: dict, cam_pos: list[float], cam_alvo: list[float], lente_mm: float = 24.0) -> go.Figure:
    fig = go.Figure()
    wx, wy = [], []
    for w in dados.get("paredes") or []:
        wx.extend([w["x1"], w["x2"], None]); wy.extend([w["y1"], w["y2"], None])
    if wx:
        fig.add_trace(go.Scatter(x=wx, y=wy, mode="lines", line=dict(color="#cbd5e1", width=1.6), name="Paredes"))

    for a in dados.get("ambientes") or []:
        fig.add_trace(go.Scatter(x=[a["cx"]], y=[a["cy"]], mode="text", text=[a["nome"]], textfont=dict(size=9, color="#94a3b8"), showlegend=False))

    cx, cy = float(cam_pos[0]), float(cam_pos[1])
    tx, ty = float(cam_alvo[0]), float(cam_alvo[1])
    dx, dy = tx - cx, ty - cy
    dist = max(1.0, math.hypot(dx, dy))
    ang_c = math.atan2(dy, dx)
    half_fov = math.atan(18.0 / max(12.0, float(lente_mm)))
    cone_r = min(14.0, max(2.5, dist * 1.15))
    p_l = (cx + cone_r * math.cos(ang_c + half_fov), cy + cone_r * math.sin(ang_c + half_fov))
    p_r = (cx + cone_r * math.cos(ang_c - half_fov), cy + cone_r * math.sin(ang_c - half_fov))

    fig.add_trace(go.Scatter(
        x=[cx, p_l[0], p_r[0], cx], y=[cy, p_l[1], p_r[1], cy],
        mode="lines", fill="toself", fillcolor="rgba(56, 189, 248, 0.22)",
        line=dict(color="#38bdf8", width=1.4, dash="dot"), name="Cone FOV",
    ))
    fig.add_trace(go.Scatter(x=[cx, tx], y=[cy, ty], mode="lines+markers", line=dict(color="#f59e0b", width=2.2), marker=dict(size=[11, 8], color=["#f59e0b", "#ef4444"], symbol=["circle", "x"]), name="Câmera ➔ Alvo"))

    fig.update_layout(
        title=dict(text=f"📷 Posição da Câmera & Cone de Visão (Lente {lente_mm:.0f} mm)", font=dict(size=12, color="#f8fafc")),
        plot_bgcolor="#0b1220", paper_bgcolor="#0f172a", font=dict(color="#f8fafc"),
        xaxis=dict(scaleanchor="y", scaleratio=1, gridcolor="#1e293b", title="X (m)"),
        yaxis=dict(gridcolor="#1e293b", title="Y (m)"),
        margin=dict(l=12, r=12, t=34, b=12), height=320,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, x=0),
    )
    return fig
