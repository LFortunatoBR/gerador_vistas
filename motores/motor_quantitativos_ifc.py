"""
Motor de Quantitativos BIM / IFC4 (QTO) e Orçamento de Obra Bruta.

Recursos:
- Pareamento geométrico de faces paralelas opostas para reconhecer cada corpo de `IfcWall`
  com comprimento, altura recortada pelo telhado e espessura real (evitando contar o dobro de tijolos)
- Extração de quantitativos compatíveis com IFC4 diretamente da Maquete 3D:
  * IfcWall (alvenaria líquida descontando portas/janelas/vergas, tijolos/blocos, chapisco e emboço 2 faces)
  * IfcSlab (lajes de piso e superior — área e volume de concreto)
  * IfcColumn e IfcBeam (pilares, vigas e vergas — volume de concreto + aço estimado opcional)
  * IfcRoof (área real inclinada das águas de cobertura — telhas coloniais/metálicas/sanduíche)
  * IfcCovering (forro de gesso 1,5 cm — área e volume)
- Auditor nativo de arquivos `.ifc` externos (IFC4 STEP) para conferência com Blender Bonsai / Revit
"""

import math
import re
from shapely.geometry import Polygon

from catalogos.catalogo_materiais_obra import (
    CATALOGO_TIJOLOS_BLOCOS,
    OPCOES_TIJOLOS_BLOCOS,
    buscar_preco_material,
    garantir_catalogos_obra_no_cfg,
)
from motor_dxf import (
    calcular_analise_telhado,
    consultar_cota_telhado_no_ponto,
    dist_2d,
    normalizar_telhado_dict,
    preparar_superficies_telhados,
    recortar_segmento_vertical_por_telhados,
)

try:
    from motores import motor_lajes as mlaj
except Exception:
    mlaj = None


def _area_poligono_pts(pts: list) -> float:
    if not pts or len(pts) < 3:
        return 0.0
    try:
        p = Polygon(pts)
        return float(abs(p.area)) if p.is_valid else float(abs(p.buffer(0).area))
    except Exception:
        return 0.0


def _parear_faces_paredes_ifc(
    paredes: list[dict],
    z_piso: float,
    z_laje_sup: float,
    superficies_tel: list,
    esp_padrao: float = 0.15,
) -> dict:
    """
    Pareia faces paralelas opostas (distância perpendicular entre 0,07 m e 0,36 m com
    sobreposição longitudinal) para estimar o comprimento de eixo, área líquida de alvenaria
    e espessura média real das paredes `IfcWall` sem duplicar tijolos.
    """
    segs = []
    for idx, w in enumerate(paredes or []):
        pa = (float(w["x1"]), float(w["y1"]))
        pb = (float(w["x2"]), float(w["y2"]))
        L = dist_2d(pa, pb)
        if L < 0.05:
            continue
        tx, ty = (pb[0] - pa[0]) / L, (pb[1] - pa[1]) / L
        # Normaliza direção (tx > 0 ou tx == 0 e ty > 0) para comparar paralelismo
        if tx < -1e-6 or (abs(tx) <= 1e-6 and ty < 0):
            pa, pb = pb, pa
            tx, ty = -tx, -ty
        nx, ny = -ty, tx

        area_f = 0.0
        for sa, sb, zb, zta, ztb in recortar_segmento_vertical_por_telhados(pa, pb, z_piso, z_laje_sup, superficies_tel):
            area_f += dist_2d(sa, sb) * max(0.0, 0.5 * (zta + ztb) - zb)
        h_med = area_f / max(L, 1e-6)
        segs.append(
            {
                "idx": idx,
                "pa": pa,
                "pb": pb,
                "L": L,
                "tx": tx,
                "ty": ty,
                "nx": nx,
                "ny": ny,
                "area": area_f,
                "h_med": h_med,
            }
        )

    area_faces_total = sum(s["area"] for s in segs)
    comp_faces_total = sum(s["L"] for s in segs)

    # Para cada face, calcula quanto do seu comprimento tem uma face paralela oposta (0.07..0.36m)
    soma_comp_pareado = 0.0
    soma_area_pareada = 0.0
    soma_esp_ponderada = 0.0
    peso_esp = 0.0

    for i, si in enumerate(segs):
        intervalos_cov = []
        melhor_esp_i = esp_padrao
        melhor_ov = 0.0
        for j, sj in enumerate(segs):
            if i == j:
                continue
            if abs(si["tx"] * sj["tx"] + si["ty"] * sj["ty"]) < 0.985:
                continue
            # Distância perpendicular entre as duas retas
            d_perp = abs((sj["pa"][0] - si["pa"][0]) * si["nx"] + (sj["pa"][1] - si["pa"][1]) * si["ny"])
            if not (0.07 <= d_perp <= 0.36):
                continue
            u0 = (sj["pa"][0] - si["pa"][0]) * si["tx"] + (sj["pa"][1] - si["pa"][1]) * si["ty"]
            u1 = (sj["pb"][0] - si["pa"][0]) * si["tx"] + (sj["pb"][1] - si["pa"][1]) * si["ty"]
            ua, ub = max(0.0, min(u0, u1)), min(si["L"], max(u0, u1))
            ov = ub - ua
            if ov >= 0.08:
                intervalos_cov.append((ua, ub))
                if ov > melhor_ov:
                    melhor_ov = ov
                    melhor_esp_i = d_perp

        # Funde intervalos cobertos em si para não ultrapassar si["L"]
        comp_cov = 0.0
        if intervalos_cov:
            intervalos_cov.sort()
            ca, cb = intervalos_cov[0]
            for a, b in intervalos_cov[1:]:
                if a <= cb + 1e-4:
                    cb = max(cb, b)
                else:
                    comp_cov += cb - ca
                    ca, cb = a, b
            comp_cov += cb - ca

        comp_cov = min(si["L"], comp_cov)
        soma_comp_pareado += comp_cov
        soma_area_pareada += comp_cov * si["h_med"]
        if comp_cov > 0.05:
            soma_esp_ponderada += melhor_esp_i * comp_cov
            peso_esp += comp_cov

    # Faces pareadas contribuem com 0.5 (2 faces = 1 parede física); faces avulsas (ex.: topo/borda)
    # descontam espessura de topo se curtas (<0.36m) ou contam 1.0 se parede de linha simples.
    comp_avulso_real = 0.0
    area_avulsa_real = 0.0
    for si in segs:
        if si["L"] < 0.36:
            # Fechamento de topo/boneca de parede (não conta como parede adicional!)
            continue
        # Já somado no total; deduziremos usando proporção pareada abaixo
    frac_pareada = soma_comp_pareado / max(comp_faces_total, 1e-6)
    esp_media_detectada = (soma_esp_ponderada / peso_esp) if peso_esp > 0.1 else esp_padrao

    if frac_pareada >= 0.35:
        # DXF de dupla face confirmado geometricamente
        comp_nao_pareado = max(0.0, comp_faces_total - soma_comp_pareado)
        # Retira topos de fechamento (<0.36m) da parcela não pareada
        comp_topos = sum(s["L"] for s in segs if s["L"] < 0.36)
        area_topos = sum(s["area"] for s in segs if s["L"] < 0.36)
        comp_eixo = 0.5 * soma_comp_pareado + max(0.0, comp_nao_pareado - comp_topos)
        area_eixo = 0.5 * soma_area_pareada + max(0.0, area_faces_total - soma_area_pareada - area_topos)
        modo_det = f"Pareamento geométrico ({frac_pareada*100:.0f}% dupla face • esp. média {esp_media_detectada*100:.1f} cm)"
    else:
        # DXF de linha simples (eixo) ou faces esparsas
        comp_eixo = comp_faces_total
        area_eixo = area_faces_total
        modo_det = "Linhas simples de parede"

    return {
        "comp_faces_total": round(comp_faces_total, 3),
        "area_faces_total": round(area_faces_total, 3),
        "comp_eixo": round(comp_eixo, 3),
        "area_eixo": round(area_eixo, 3),
        "esp_media_m": round(esp_media_detectada, 4),
        "frac_pareada": round(frac_pareada, 3),
        "modo_deteccao": modo_det,
    }


def calcular_quantitativos_ifc4_modelo(dados: dict, cfg_global: dict) -> dict:
    """
    Calcula o QTO BIM completo compatível com IFC4 (`IfcWall`, `IfcSlab`, `IfcColumn`,
    `IfcBeam`, `IfcRoof`, `IfcCovering`, `IfcDoor`, `IfcWindow`) a partir da maquete atual.
    """
    bloco_mat = garantir_catalogos_obra_no_cfg(cfg_global)
    p_obra = bloco_mat["parametros_obra"]

    z_piso = float(cfg_global.get("nivel_piso_base", 0.0))
    tem_lp = bool(cfg_global.get("tem_laje_piso", True))
    esp_lp = float(cfg_global.get("espessura_laje_piso", 0.12))
    z_laje_sup = float(cfg_global.get("nivel_laje_sup", 2.90))
    tem_ls = bool(cfg_global.get("tem_laje_sup", True))
    esp_ls = float(cfg_global.get("espessura_laje_sup", 0.12))
    z_topo_laje = z_laje_sup + (esp_ls if tem_ls else 0.0)

    superficies_tel = preparar_superficies_telhados(dados, cfg_global, z_topo_laje=z_topo_laje)
    esp_par_padrao = float(p_obra.get("espessura_parede_m", 0.15))

    # ------------------------------------------------------------------
    # 1. IfcWall (pareamento automático OU fator manual 0.5 / 1.0)
    # ------------------------------------------------------------------
    par_info = _parear_faces_paredes_ifc(
        dados.get("paredes", []), z_piso, z_laje_sup, superficies_tel, esp_padrao=esp_par_padrao
    )
    if bool(p_obra.get("pareamento_automatico_paredes", True)):
        comp_paredes_eixo = par_info["comp_eixo"]
        area_paredes_bruta_eixo = par_info["area_eixo"]
        esp_efetiva = par_info["esp_media_m"] if par_info["frac_pareada"] >= 0.35 else esp_par_padrao
        modo_par_txt = par_info["modo_deteccao"]
    else:
        fator_plano_medio = 0.5 if bool(p_obra.get("paredes_dupla_face_dxf", True)) else 1.0
        comp_paredes_eixo = par_info["comp_faces_total"] * fator_plano_medio
        area_paredes_bruta_eixo = par_info["area_faces_total"] * fator_plano_medio
        esp_efetiva = esp_par_padrao
        modo_par_txt = "Manual (÷2 dupla face)" if fator_plano_medio < 0.9 else "Manual (linha simples)"

    # ------------------------------------------------------------------
    # 2. IfcDoor e IfcWindow (vãos + fechamentos de peitoril/bandeira + vergas)
    # ------------------------------------------------------------------
    qtd_portas = 0
    qtd_janelas = 0
    area_portas = 0.0
    area_janelas = 0.0
    area_fechamentos_vaos = 0.0
    vol_vergas = 0.0

    for e in dados.get("esquadrias", []):
        if not e.get("ativa", True):
            continue
        larg = float(e.get("largura", 0.80))
        alt = float(e.get("altura", 2.10 if e.get("tipo") == "Porta" else 1.20))
        peit = float(e.get("peitoril", 0.0)) if e.get("tipo") != "Porta" else 0.0
        sol = float(e.get("soleira", 0.02)) if e.get("tipo") == "Porta" else 0.0
        alt_vg = float(e.get("alt_verga", 0.10))
        ext_vg = float(e.get("ext_verga", 0.30))
        esp_w = max(0.08, float(e.get("espessura", esp_efetiva)))

        h_vao_disp = max(0.20, z_laje_sup - z_piso)
        zt_e = consultar_cota_telhado_no_ponto(float(e.get("cx", 0.0)), float(e.get("cy", 0.0)), superficies_tel)
        if zt_e is not None:
            h_vao_disp = max(0.20, min(z_laje_sup, zt_e) - z_piso)

        area_v = larg * min(alt, h_vao_disp)
        if e.get("tipo") == "Porta":
            qtd_portas += 1
            area_portas += area_v
            h_band = max(0.0, h_vao_disp - (sol + alt))
            h_alv_band = max(0.0, h_band - alt_vg)
            area_fechamentos_vaos += larg * h_alv_band
            if h_band > 0.02 and alt_vg > 0.005:
                vol_vergas += (larg + 2.0 * ext_vg) * alt_vg * esp_w
        else:
            qtd_janelas += 1
            area_janelas += area_v
            h_peit = min(peit, h_vao_disp)
            h_band = max(0.0, h_vao_disp - (h_peit + alt))
            h_alv_peit = max(0.0, h_peit - (alt_vg if h_peit >= 0.15 else 0.0))
            h_alv_band = max(0.0, h_band - alt_vg)
            area_fechamentos_vaos += larg * (h_alv_peit + h_alv_band)
            if h_band > 0.02 and alt_vg > 0.005:
                vol_vergas += (larg + 2.0 * ext_vg) * alt_vg * esp_w
            if h_peit >= 0.15 and alt_vg > 0.005:
                vol_vergas += (larg + 2.0 * ext_vg) * alt_vg * esp_w

    area_vaos_total = area_portas + area_janelas
    area_paredes_liquida_eixo = max(0.0, area_paredes_bruta_eixo + area_fechamentos_vaos)
    area_paredes_bruta_total = area_paredes_liquida_eixo + area_vaos_total
    area_faces_reboco_total = area_paredes_liquida_eixo * 2.0
    vol_alvenaria_m3 = area_paredes_liquida_eixo * esp_efetiva

    # ------------------------------------------------------------------
    # 3. IfcSlab (Laje de Piso e Laje Superior)
    # ------------------------------------------------------------------
    area_laje_piso = 0.0
    area_laje_sup = 0.0
    def _area_item_laje(item) -> float:
        if isinstance(item, dict):
            a_val = float(item.get("area", 0.0) or 0.0)
            if a_val > 1e-4:
                return a_val
            a_ext = _area_poligono_pts(item.get("poligono") or [])
            a_furos = sum(_area_poligono_pts(f) for f in (item.get("furos") or []))
            return max(0.0, a_ext - a_furos)
        if hasattr(item, "area"):
            return float(item.area)
        return 0.0

    if mlaj is not None:
        lps = mlaj.obter_poligonos_laje_ativos(dados, cfg_global, tipo="piso")
        lss = mlaj.obter_poligonos_laje_ativos(dados, cfg_global, tipo="sup")
        area_laje_piso = sum(_area_item_laje(p) for p in lps)
        area_laje_sup = sum(_area_item_laje(p) for p in lss)
    else:
        bx0, by0, bx1, by1 = dados.get("bounds_gerais", [0.0, 0.0, 8.0, 6.0])
        a_ret = max(0.0, (bx1 - bx0 + 0.30) * (by1 - by0 + 0.30))
        area_laje_piso = a_ret if tem_lp else 0.0
        area_laje_sup = a_ret if tem_ls else 0.0

    vol_laje_piso = area_laje_piso * esp_lp if tem_lp else 0.0
    vol_laje_sup = area_laje_sup * esp_ls if tem_ls else 0.0

    # ------------------------------------------------------------------
    # 4. IfcColumn (Pilares) & IfcBeam (Vigas + Vergas)
    # ------------------------------------------------------------------
    vol_pilares = 0.0
    for pil in dados.get("pilares", []):
        bx_p, by_p = float(pil.get("bx", 0.20)), float(pil.get("by", 0.20))
        zt_p = consultar_cota_telhado_no_ponto(float(pil["cx"]), float(pil["cy"]), superficies_tel)
        z_tp = min(z_laje_sup, zt_p) if zt_p is not None else z_laje_sup
        vol_pilares += bx_p * by_p * max(0.0, z_tp - z_piso)

    vol_vigas = 0.0
    for vg in dados.get("vigas", []):
        lv = dist_2d((float(vg["x1"]), float(vg["y1"])), (float(vg["x2"]), float(vg["y2"])))
        vol_vigas += lv * float(vg.get("largura", 0.15)) * float(vg.get("altura", 0.40))

    vol_concreto_total = vol_laje_piso + vol_laje_sup + vol_pilares + vol_vigas + vol_vergas

    # ------------------------------------------------------------------
    # 5. IfcRoof (Área real inclinada das águas do telhado)
    # ------------------------------------------------------------------
    telhados_ativos = [t for t in dados.get("telhados", []) if t.get("ativo", True) and t.get("num_aguas") != "Sem Telhado"]
    area_telhado_proj = 0.0
    area_telhado_real = 0.0
    tipos_telha_area: dict[str, float] = {}
    for tel in telhados_ativos:
        t_norm = normalizar_telhado_dict(dict(tel), z_topo_laje=z_topo_laje)
        an = calcular_analise_telhado(t_norm, z_topo_laje=z_topo_laje)
        a_proj = float(an["poly_ef"].area) if an.get("poly_ef") is not None else float(tel.get("area", 0.0))
        a_real = sum(float(ag.get("area_real_m2", 0.0)) for ag in an.get("aguas", []))
        if a_real <= 0.01:
            a_real = a_proj * math.sqrt(1.0 + (float(an.get("inclinacao_efetiva_pct", 30.0)) / 100.0) ** 2)
        area_telhado_proj += a_proj
        area_telhado_real += a_real
        tt = str(t_norm.get("tipo_telha", "Telha Colonial"))
        tipos_telha_area[tt] = tipos_telha_area.get(tt, 0.0) + a_real

    # ------------------------------------------------------------------
    # 6. IfcCovering (Forro de Gesso 1,5 cm) & Piso total dos ambientes
    # ------------------------------------------------------------------
    area_forro_gesso = 0.0
    area_piso_ambientes = 0.0
    for amb in dados.get("ambientes", []):
        aa = float(amb.get("area", 0.0))
        if aa <= 0.01 and amb.get("poligono"):
            aa = _area_poligono_pts(amb["poligono"])
        area_piso_ambientes += aa
        if bool(amb.get("tem_gesso", True)):
            area_forro_gesso += aa

    # ------------------------------------------------------------------
    # 7. CÁLCULO DE INSUMOS DE OBRA BRUTA (TIJOLOS, ARGAMASSA, CONCRETO, TELHADO)
    # ------------------------------------------------------------------
    tij_nome = str(p_obra.get("tijolo_padrao") or OPCOES_TIJOLOS_BLOCOS[0])
    if tij_nome not in CATALOGO_TIJOLOS_BLOCOS:
        tij_nome = OPCOES_TIJOLOS_BLOCOS[0]
    tij_spec = CATALOGO_TIJOLOS_BLOCOS[tij_nome]

    perda_alv = float(p_obra.get("perda_alvenaria_pct", 10.0)) / 100.0
    perda_arg = float(p_obra.get("perda_argamassa_pct", 10.0)) / 100.0
    perda_conc = float(p_obra.get("perda_concreto_pct", 8.0)) / 100.0
    perda_tel = float(p_obra.get("perda_telhado_pct", 8.0)) / 100.0

    blocos_por_m2 = 1.0 / ((tij_spec["comprimento_m"] + tij_spec["junta_m"]) * (tij_spec["altura_m"] + tij_spec["junta_m"]))
    qtd_tijolos_base = area_paredes_liquida_eixo * blocos_por_m2
    qtd_tijolos_comprar = int(math.ceil(qtd_tijolos_base * (1.0 + perda_alv)))

    # Argamassa: Assentamento + Chapisco + Emboço/Reboco (2 faces)
    esp_chap_m = float(p_obra.get("espessura_chapisco_cm", 0.5)) / 100.0
    esp_emb_m = float(p_obra.get("espessura_emboco_cm", 2.0)) / 100.0
    vol_arg_assent = area_paredes_liquida_eixo * float(tij_spec["consumo_arg_m3_m2"])
    vol_arg_chap = area_faces_reboco_total * esp_chap_m
    vol_arg_emb = area_faces_reboco_total * esp_emb_m
    vol_arg_total = (vol_arg_assent + vol_arg_chap + vol_arg_emb) * (1.0 + perda_arg)

    sacos_cim_arg = vol_arg_total * 6.0
    sacos_cal_arg = ((vol_arg_assent + vol_arg_emb) * (1.0 + perda_arg)) * 4.5
    areia_m3_arg = vol_arg_total * 1.05
    litros_imperm = (sacos_cim_arg * 2.0) if bool(p_obra.get("usar_impermeabilizante_reboco", False)) else 0.0

    # Concreto Estrutural (Lajes + Pilares + Vigas + Vergas) — traço 1:2:3
    vol_conc_c_perda = vol_concreto_total * (1.0 + perda_conc)
    sacos_cim_conc = vol_conc_c_perda * float(p_obra.get("sacos_cimento_m3_concreto", 7.0))
    areia_m3_conc = vol_conc_c_perda * float(p_obra.get("areia_m3_m3_concreto", 0.50))
    brita_m3_conc = vol_conc_c_perda * float(p_obra.get("brita_m3_m3_concreto", 0.80))
    agua_l_conc = sacos_cim_conc * 50.0 * 0.50
    kg_aco = (vol_conc_c_perda * float(p_obra.get("taxa_aco_kg_m3", 85.0))) if bool(p_obra.get("incluir_aco_estimado", False)) else 0.0

    entidades_ifc4 = [
        {"entidade_ifc": "IfcWall", "descricao": f"Alvenaria / Paredes ({modo_par_txt})", "qtd_elem": len(dados.get("paredes", [])), "area_bruta_m2": round(area_paredes_bruta_total, 2), "area_liquida_m2": round(area_paredes_liquida_eixo, 2), "volume_m3": round(vol_alvenaria_m3, 2)},
        {"entidade_ifc": "IfcWall (2 Faces)", "descricao": "Superfície Total p/ Chapisco & Reboco", "qtd_elem": len(dados.get("paredes", [])), "area_bruta_m2": round(area_paredes_bruta_total * 2.0, 2), "area_liquida_m2": round(area_faces_reboco_total, 2), "volume_m3": round(vol_arg_total, 2)},
        {"entidade_ifc": "IfcDoor", "descricao": "Portas (Vãos descontados)", "qtd_elem": qtd_portas, "area_bruta_m2": round(area_portas, 2), "area_liquida_m2": round(area_portas, 2), "volume_m3": 0.0},
        {"entidade_ifc": "IfcWindow", "descricao": "Janelas (Vãos descontados)", "qtd_elem": qtd_janelas, "area_bruta_m2": round(area_janelas, 2), "area_liquida_m2": round(area_janelas, 2), "volume_m3": 0.0},
        {"entidade_ifc": "IfcSlab (Piso)", "descricao": f"Laje de Piso (e={esp_lp*100:.0f} cm)", "qtd_elem": 1 if area_laje_piso > 0 else 0, "area_bruta_m2": round(area_laje_piso, 2), "area_liquida_m2": round(area_laje_piso, 2), "volume_m3": round(vol_laje_piso, 2)},
        {"entidade_ifc": "IfcSlab (Superior)", "descricao": f"Laje Superior (e={esp_ls*100:.0f} cm)", "qtd_elem": 1 if area_laje_sup > 0 else 0, "area_bruta_m2": round(area_laje_sup, 2), "area_liquida_m2": round(area_laje_sup, 2), "volume_m3": round(vol_laje_sup, 2)},
        {"entidade_ifc": "IfcColumn", "descricao": "Pilares Estruturais", "qtd_elem": len(dados.get("pilares", [])), "area_bruta_m2": 0.0, "area_liquida_m2": 0.0, "volume_m3": round(vol_pilares, 2)},
        {"entidade_ifc": "IfcBeam", "descricao": "Vigas & Vergas Estruturais", "qtd_elem": len(dados.get("vigas", [])) + qtd_portas + qtd_janelas, "area_bruta_m2": 0.0, "area_liquida_m2": 0.0, "volume_m3": round(vol_vigas + vol_vergas, 2)},
        {"entidade_ifc": "IfcRoof", "descricao": "Cobertura / Telhado (Área real inclinada)", "qtd_elem": len(telhados_ativos), "area_bruta_m2": round(area_telhado_proj, 2), "area_liquida_m2": round(area_telhado_real, 2), "volume_m3": 0.0},
        {"entidade_ifc": "IfcCovering", "descricao": "Forro de Gesso (1,5 cm)", "qtd_elem": sum(1 for a in dados.get("ambientes", []) if a.get("tem_gesso", True)), "area_bruta_m2": round(area_forro_gesso, 2), "area_liquida_m2": round(area_forro_gesso, 2), "volume_m3": round(area_forro_gesso * 0.015, 3)},
    ]

    insumos_bruta = []

    def _add_ins(cat: str, mat: str, dim: str, un: str, qtd_val: float, preco_padrao: float, obs: str = ""):
        if qtd_val <= 0:
            return
        pu = buscar_preco_material(cfg_global, mat, padrao=preco_padrao)
        q_comp = math.ceil(qtd_val) if un in ("un", "sc", "gl", "lata", "barrica", "cx") else round(qtd_val, 2)
        insumos_bruta.append(
            {
                "disciplina": cat,
                "material": mat,
                "dimensao_emb": dim,
                "unidade": un,
                "qtd_base": round(qtd_val, 2),
                "qtd_comprar": q_comp,
                "preco_unit": round(pu, 2),
                "subtotal": round(q_comp * pu, 2),
                "obs": obs,
            }
        )

    if qtd_tijolos_comprar > 0:
        dim_t = f"{tij_spec['espessura_m']*100:g}x{tij_spec['altura_m']*100:g}x{tij_spec['comprimento_m']*100:g} cm"
        _add_ins("Alvenaria", tij_nome, dim_t, "un", qtd_tijolos_comprar, tij_spec["preco_unit"], f"{area_paredes_liquida_eixo:.1f} m² ({blocos_por_m2:.1f} un/m² +{perda_alv*100:.0f}%)")

    sacos_cim_total = sacos_cim_arg + sacos_cim_conc
    if sacos_cim_total > 0:
        _add_ins("Argamassa & Concreto", "Cimento CP II (F/E/Z)", "50 kg", "sc", sacos_cim_total, 38.00, f"Argamassa: {sacos_cim_arg:.1f} sc | Concreto: {sacos_cim_conc:.1f} sc")
    if sacos_cal_arg > 0:
        _add_ins("Argamassa & Concreto", "Cal Hidratada CH-I", "20 kg", "sc", sacos_cal_arg, 22.00, f"Assentamento + Emboço ({vol_arg_total:.2f} m³)")
    if (areia_m3_arg + areia_m3_conc) > 0:
        _add_ins("Argamassa & Concreto", "Areia Média Lavada", "1 m³", "m³", areia_m3_arg + areia_m3_conc, 145.00, f"Argamassa: {areia_m3_arg:.2f} m³ | Concreto: {areia_m3_conc:.2f} m³")
    if brita_m3_conc > 0:
        _add_ins("Argamassa & Concreto", "Brita 1 (Pedra Britada)", "1 m³", "m³", brita_m3_conc, 155.00, f"Concreto Lajes/Pilares/Vigas/Vergas ({vol_conc_c_perda:.2f} m³)")
    if kg_aco > 0:
        _add_ins("Estrutura", "Aço CA-50 / CA-60 (Estimado)", "1 kg", "kg", kg_aco, 8.90, f"Estimativa {float(p_obra.get('taxa_aco_kg_m3', 85.0)):.0f} kg/m³ concreto")
    if litros_imperm > 0:
        galoes_imp = litros_imperm / 18.0
        _add_ins("Argamassa & Concreto", "Aditivo Impermeabilizante", "18 L", "gl", galoes_imp, 120.00, f"{litros_imperm:.1f} L (2 L/sc cimento reboco)")

    for tt, a_tt in tipos_telha_area.items():
        if "Colonial" in tt:
            qtd_tel = a_tt * 16.0 * (1.0 + perda_tel)
            _add_ins("Cobertura", "Telha Colonial Cerâmica", "40x20 cm", "un", qtd_tel, 3.20, f"{a_tt:.1f} m² inclinados × 16 un/m² +{perda_tel*100:.0f}%")
        elif "Trapezoidal" in tt:
            _add_ins("Cobertura", "Telha Metálica Trapezoidal", "1,00 m²", "m²", a_tt * (1.0 + perda_tel), 58.00, f"{a_tt:.1f} m² inclinados +{perda_tel*100:.0f}%")
        else:
            _add_ins("Cobertura", "Telha Termoacústica Sanduíche", "1,00 m²", "m²", a_tt * (1.0 + perda_tel), 115.00, f"{a_tt:.1f} m² inclinados +{perda_tel*100:.0f}%")

    if area_forro_gesso > 0:
        _add_ins("Forro", "Forro de Gesso Acartonado / Placa (Material)", "1,00 m²", "m²", area_forro_gesso * 1.05, 68.00, f"{area_forro_gesso:.1f} m² + 5% perda")

    return {
        "entidades_ifc4": entidades_ifc4,
        "insumos_bruta": insumos_bruta,
        "pareamento_info": par_info,
        "resumo": {
            "comp_paredes_eixo_m": round(comp_paredes_eixo, 2),
            "espessura_media_parede_m": round(esp_efetiva, 3),
            "area_paredes_bruta_m2": round(area_paredes_bruta_total, 2),
            "area_paredes_liquida_m2": round(area_paredes_liquida_eixo, 2),
            "area_faces_reboco_m2": round(area_faces_reboco_total, 2),
            "area_vaos_m2": round(area_vaos_total, 2),
            "vol_alvenaria_m3": round(vol_alvenaria_m3, 2),
            "vol_argamassa_m3": round(vol_arg_total, 2),
            "vol_concreto_m3": round(vol_concreto_total, 2),
            "area_laje_piso_m2": round(area_laje_piso, 2),
            "area_laje_sup_m2": round(area_laje_sup, 2),
            "area_lajes_total_m2": round(area_laje_piso + area_laje_sup, 2),
            "vol_laje_piso_m3": round(vol_laje_piso, 2),
            "vol_laje_sup_m3": round(vol_laje_sup, 2),
            "area_telhado_real_m2": round(area_telhado_real, 2),
            "area_forro_gesso_m2": round(area_forro_gesso, 2),
            "area_piso_ambientes_m2": round(area_piso_ambientes, 2),
            "qtd_tijolos": qtd_tijolos_comprar,
            "sacos_cimento_total": int(math.ceil(sacos_cim_total)),
            "agua_concreto_l": round(agua_l_conc, 0),
            "custo_obra_bruta": round(sum(x["subtotal"] for x in insumos_bruta), 2),
        },
    }


def ler_quantitativos_arquivo_ifc4(ifc_bytes: bytes) -> dict:
    """
    Lê qualquer arquivo IFC4 (.ifc) (gerado pelo próprio app, Blender Bonsai ou Revit)
    em Python puro e extrai a contagem de entidades e `IFCELEMENTQUANTITY` (`Qto_*BaseQuantities`).
    """
    texto = ifc_bytes.decode("utf-8", errors="replace")
    alvos = ("IFCWALL", "IFCSLAB", "IFCROOF", "IFCCOLUMN", "IFCBEAM", "IFCDOOR", "IFCWINDOW", "IFCCOVERING", "IFCFURNISHINGELEMENT")
    contagens = {k: 0 for k in alvos}
    for ent in alvos:
        contagens[ent] = len(re.findall(rf"=\s*{ent}(?:STANDARDCASE)?\s*\(", texto, flags=re.IGNORECASE))

    q_areas: list[tuple[str, float]] = []
    q_vols: list[tuple[str, float]] = []
    for m in re.finditer(r"IFCQUANTITYAREA\s*\(\s*'([^']*)'\s*,[^,]*,[^,]*,\s*([0-9eE.+\-]+)", texto, flags=re.IGNORECASE):
        try:
            q_areas.append((m.group(1), float(m.group(2))))
        except ValueError:
            pass
    for m in re.finditer(r"IFCQUANTITYVOLUME\s*\(\s*'([^']*)'\s*,[^,]*,[^,]*,\s*([0-9eE.+\-]+)", texto, flags=re.IGNORECASE):
        try:
            q_vols.append((m.group(1), float(m.group(2))))
        except ValueError:
            pass

    return {
        "contagens": {k: v for k, v in contagens.items() if v > 0},
        "quantidades_area": q_areas,
        "quantidades_volume": q_vols,
    }
