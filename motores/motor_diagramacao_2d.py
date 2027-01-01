"""
Motor de Diagramação 2D Interativa (Pré-Plotagem WYSIWYG) para o Caderno Executivo PDF.
Permite arrastar, ocultar e redimensionar diretamente sobre a folha real (A3, A2, A1 ou A0):
  - Rótulos de ambientes, Rosas de Vistas, bolhas de portas/janelas, Símbolo de Norte,
    linhas/bolhas de corte, afastamento das cotas externas, detalhes e cobertura;
  - Rótulos individuais de Elétrica (quadros `QDR:*` e caixas 4x2/4x4 `ELE:*` em `ELE-01`),
    Iluminação & Clima (`ILU:*` e `HVAC:*` em `ILU-01` / `ELE-01`) e Hidráulica
    (caixas/colunas `HDN:*` e pontos `HDP:*` em `HID-01`), com símbolos fixos e linhas de chamada!
Salva tudo em `dados["layout_anotacoes_pdf"][cod_prancha]` (persistente no Neon / .bim.json).
"""

import json
import math
from catalogos import catalogo_caderno_a3 as ca3


def garantir_layout_anotacoes_pdf(dados: dict) -> dict:
    if not isinstance(dados, dict):
        return {}
    lay = dados.get("layout_anotacoes_pdf")
    if not isinstance(lay, dict):
        lay = {}
        dados["layout_anotacoes_pdf"] = lay
    return lay


def obter_layout_prancha(dados: dict, cod_prancha: str) -> dict:
    lay = garantir_layout_anotacoes_pdf(dados)
    bl = lay.get(str(cod_prancha or "ARQ-01"))
    return bl if isinstance(bl, dict) else {}


def processar_comando_diagramacao_2d(
    dados: dict,
    raw_json: str,
    ultimo_proc: str,
) -> tuple[bool, str, str]:
    """Processa o JSON enviado pelo editor 2D HTML5 e grava em `dados['layout_anotacoes_pdf']`."""
    if not raw_json or raw_json == ultimo_proc:
        return False, "", ultimo_proc
    try:
        cmd = json.loads(raw_json)
    except Exception:
        return False, "", raw_json

    acao = str(cmd.get("action") or "")
    cod = str(cmd.get("codigo") or "ARQ-01").strip()
    lay = garantir_layout_anotacoes_pdf(dados)

    if acao == "SALVAR_LAYOUT":
        novo_m = cmd.get("layout")
        if isinstance(novo_m, dict):
            lay[cod] = novo_m
            return True, f"📐 Diagramação da prancha {cod} salva ({len(novo_m)} elementos sincronizados com o PDF)!", raw_json
    elif acao == "RESET_PRANCHA":
        lay.pop(cod, None)
        return True, f"↺ Prancha {cod} restaurada para posicionamento automático anti-colisão.", raw_json

    return False, "", raw_json


def _world_to_paper_mm(xm: float, ym: float, cx_m: float, cy_m: float, cx_vp: float, cy_vp: float, fat: float, rot90: bool) -> tuple[float, float]:
    dx, dy = float(xm) - cx_m, float(ym) - cy_m
    if rot90:
        return cx_vp - dy * fat, cy_vp + dx * fat
    return cx_vp + dx * fat, cy_vp + dy * fat


def extrair_cena_diagramacao_2d(
    dados: dict,
    cfg_global: dict,
    prancha_info: dict,
    cortes_efetivos: list[dict],
    bridge_label: str = "bridge_diag_2d_hidden",
) -> dict:
    """Monta a cena 1:1 (em mm na folha real ABNT) para o editor 2D de Pré-Plotagem (ARQ + MEP)."""
    cod = str(prancha_info.get("codigo") or "ARQ-01")
    tipo = str(prancha_info.get("tipo") or "ARQ_PLANTA")
    bloco = ca3.garantir_cfg_caderno_a3(cfg_global)
    sel = bloco["selecao"]
    tip = bloco["tipografia"]
    fg = float(tip.get("fator_global", 1.0) or 1.0)

    b = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]
    bx0, by0, bx1, by1 = float(b[0]), float(b[1]), float(b[2]), float(b[3])
    res_rodape = 46.0 if tipo == "PAG_PISOS" else 14.0
    fit = ca3.resolver_folha_e_escala_abnt(
        bx1 - bx0, by1 - by0,
        escala_pref=str(prancha_info.get("escala_pref") or sel.get("escala_planta", "Auto (Melhor Escala ABNT)")),
        modo_ajuste=str(sel.get("modo_ajuste_folha", ca3.MODOS_AJUSTE_FOLHA[0])),
        formato_base=str(sel.get("formato_folha_base", "A3")),
        com_legenda=True,
        reserva_rodape_mm=res_rodape,
        permitir_rot90=bool(sel.get("permitir_rotacao_90", True)),
        folga_m=2.6,
    )

    fat = 1000.0 / float(max(1, fit["escala_den"]))
    rot90 = bool(fit["rot90"])
    cx_m, cy_m = 0.5 * (bx0 + bx1), 0.5 * (by0 + by1)
    cx_vp = fit["vp_x"] + 6.0 + 0.5 * (fit["vp_w"] - 14.0)
    cy_vp = fit["vp_y"] + res_rodape + 0.5 * (fit["vp_h"] - res_rodape - 8.0)

    def to_mm(xm: float, ym: float) -> tuple[float, float]:
        return _world_to_paper_mm(xm, ym, cx_m, cy_m, cx_vp, cy_vp, fat, rot90)

    cantos_b = [to_mm(bx0, by0), to_mm(bx1, by0), to_mm(bx1, by1), to_mm(bx0, by1)]
    b_x0_mm = min(p[0] for p in cantos_b)
    b_x1_mm = max(p[0] for p in cantos_b)
    b_y0_mm = min(p[1] for p in cantos_b)
    b_y1_mm = max(p[1] for p in cantos_b)

    manual = obter_layout_prancha(dados, cod)
    paredes_mm = []
    for w in dados.get("paredes") or []:
        p1, p2 = to_mm(float(w["x1"]), float(w["y1"])), to_mm(float(w["x2"]), float(w["y2"]))
        paredes_mm.append([round(p1[0], 2), round(p1[1], 2), round(p2[0], 2), round(p2[1], 2)])

    esqs_mm = []
    simbolos_mep: list[dict] = []
    itens: list[dict] = []

    h_amb = float(tip.get("ambientes_mm", 2.2)) * fg
    h_cota = float(tip.get("cotas_mm", 2.0)) * fg
    h_simb = float(tip.get("simbolos_mm", 1.8)) * fg
    h_mep = max(1.15, h_simb * 0.85)

    # 1. Cotas Externas
    ch_m = manual.get("COTA_H") if isinstance(manual.get("COTA_H"), dict) else {}
    cv_m = manual.get("COTA_V") if isinstance(manual.get("COTA_V"), dict) else {}
    off_h = float(ch_m.get("off_mm", 6.5))
    off_v = float(cv_m.get("off_mm", 6.5))
    span_h_val = (by1 - by0) if rot90 else (bx1 - bx0)
    span_v_val = (bx1 - bx0) if rot90 else (by1 - by0)
    itens.append({
        "id": "COTA_H", "tipo": "cota_h", "label": f"{span_h_val:.2f}",
        "x_mm": round(0.5 * (b_x0_mm + b_x1_mm), 2), "y_mm": round(b_y0_mm - off_h, 2),
        "w_mm": round(max(12.0, h_cota * 5.2), 2), "h_mm": round(max(3.5, h_cota * 1.9), 2),
        "font_mm": round(h_cota, 2), "visivel": bool(ch_m.get("visivel", True)),
    })
    itens.append({
        "id": "COTA_V", "tipo": "cota_v", "label": f"{span_v_val:.2f}",
        "x_mm": round(b_x0_mm - off_v, 2), "y_mm": round(0.5 * (b_y0_mm + b_y1_mm), 2),
        "w_mm": round(max(12.0, h_cota * 5.2), 2), "h_mm": round(max(3.5, h_cota * 1.9), 2),
        "font_mm": round(h_cota, 2), "visivel": bool(cv_m.get("visivel", True)),
    })

    # 2. Símbolo de Norte
    n_m = manual.get("NORTE") if isinstance(manual.get("NORTE"), dict) else {}
    if "x" in n_m and "y" in n_m:
        nx_mm, ny_mm = to_mm(float(n_m["x"]), float(n_m["y"]))
    else:
        nx_mm = min(fit["vp_x"] + fit["vp_w"] - 10.0, b_x1_mm + 16.0)
        ny_mm = min(fit["vp_y"] + fit["vp_h"] - 10.0, b_y1_mm - 4.0)
    itens.append({
        "id": "NORTE", "tipo": "norte", "label": "N",
        "x_mm": round(nx_mm, 2), "y_mm": round(ny_mm, 2),
        "w_mm": 15.0, "h_mm": 17.5, "visivel": bool(n_m.get("visivel", True)),
    })

    # 3. Cortes AA / BB (ARQ_PLANTA)
    cortes_pairs = []
    if tipo == "ARQ_PLANTA" and cortes_efetivos:
        for ic, ct in enumerate(cortes_efetivos[:2]):
            p1 = to_mm(float(ct["x1"]), float(ct["y1"]))
            p2 = to_mm(float(ct["x2"]), float(ct["y2"]))
            dx_c, dy_c = p2[0] - p1[0], p2[1] - p1[1]
            if abs(dx_c) >= abs(dy_c):
                yl = 0.5 * (p1[1] + p2[1])
                p1 = (min(p1[0], p2[0], b_x0_mm - off_v - 6.5), yl)
                p2 = (max(p1[0], p2[0], b_x1_mm + 7.5), yl)
            else:
                xl = 0.5 * (p1[0] + p2[0])
                p1 = (xl, min(p1[1], p2[1], b_y0_mm - off_h - 5.5))
                p2 = (xl, max(p1[1], p2[1], b_y1_mm + 6.5))

            nome_ct = str(ct.get("nome", "AA")).strip()
            partes_ct = [t.strip() for t in nome_ct.replace("—", "-").split("-") if t.strip()]
            if len(partes_ct) >= 2 and len(partes_ct[-1]) <= 2 and len(partes_ct[-2].split()[-1]) <= 2:
                lb1, lb2 = partes_ct[-2].split()[-1][:2], partes_ct[-1][:2]
            else:
                suf = nome_ct.split()[-1][:2] if nome_ct.split() else "A"
                lb1, lb2 = suf, suf

            id1, id2 = f"CORTE:{ic}:P1", f"CORTE:{ic}:P2"
            cortes_pairs.append([id1, id2])
            for cid, pt_def, lbl_c in ((id1, p1, lb1), (id2, p2, lb2)):
                cm = manual.get(cid) if isinstance(manual.get(cid), dict) else {}
                cx_c, cy_c = to_mm(float(cm["x"]), float(cm["y"])) if ("x" in cm and "y" in cm) else pt_def
                itens.append({
                    "id": cid, "tipo": "corte", "label": lbl_c,
                    "x_mm": round(cx_c, 2), "y_mm": round(cy_c, 2),
                    "w_mm": 5.4, "h_mm": 5.4, "visivel": bool(cm.get("visivel", True)),
                })

    # 4. Ambientes + Rosas de Vistas
    if tipo != "ARQ_COBERTURA":
        for amb in dados.get("ambientes") or []:
            nm = str(amb.get("nome") or "")
            if not nm:
                continue
            aid = f"AMB:{nm}"
            am = manual.get(aid) if isinstance(manual.get(aid), dict) else {}
            ax_d, ay_d = to_mm(float(amb["cx"]), float(amb["cy"]))
            ax, ay = to_mm(float(am["x"]), float(am["y"])) if ("x" in am and "y" in am) else (ax_d, ay_d)
            pd_a = float(amb.get("altura_gesso", 2.70)) if amb.get("tem_gesso", True) else float(cfg_global.get("nivel_laje_sup", 2.90))
            if tipo == "ARQ_PLANTA":
                lbl_a = f"{nm.upper()}\n{float(amb.get('area', 0.0)):.2f}m² • PD:{pd_a:.2f}"
                h_box_a = h_amb * 2.8 + 1.5
            elif tipo == "FORRO_LUZ" and amb.get("tem_gesso", True):
                lbl_a = f"{nm.upper()}\nFORRO H={pd_a:.2f}m"
                h_box_a = h_amb * 2.6 + 1.2
            else:
                lbl_a = nm.upper()
                h_box_a = h_amb * 1.6 + 1.0
            w_est = max(10.0, len(nm) * h_amb * 0.72 + 2.5)
            itens.append({
                "id": aid, "tipo": "amb", "label": lbl_a,
                "x_mm": round(ax, 2), "y_mm": round(ay, 2),
                "orig_x_mm": round(ax_d, 2), "orig_y_mm": round(ay_d, 2),
                "anchor_x_mm": round(ax_d, 2), "anchor_y_mm": round(ay_d, 2),
                "w_mm": round(w_est, 2), "h_mm": round(h_box_a, 2),
                "font_mm": round(h_amb, 2),
                "visivel": bool(am.get("visivel", True)),
                "escala_txt": float(am.get("escala_txt", 1.0)),
            })

            if tipo == "ARQ_PLANTA":
                rid = f"ROSA:{nm}"
                rm = manual.get(rid) if isinstance(manual.get(rid), dict) else {}
                rx, ry = to_mm(float(rm["x"]), float(rm["y"])) if ("x" in rm and "y" in rm) else (ax_d, ay_d - 6.8)
                itens.append({
                    "id": rid, "tipo": "rosa", "label": f"Vistas {nm}",
                    "x_mm": round(rx, 2), "y_mm": round(ry, 2),
                    "orig_x_mm": round(ax_d, 2), "orig_y_mm": round(ay_d - 6.8, 2),
                    "anchor_x_mm": round(ax_d, 2), "anchor_y_mm": round(ay_d, 2),
                    "w_mm": 7.6, "h_mm": 7.6,
                    "visivel": bool(rm.get("visivel", True)),
                    "escala_txt": float(rm.get("escala_txt", 1.0)),
                })

    # 5. Portas & Janelas
    for e in dados.get("esquadrias") or []:
        if not e.get("ativa", True):
            continue
        p1, p2 = to_mm(float(e["p1_vao"][0]), float(e["p1_vao"][1])), to_mm(float(e["p2_vao"][0]), float(e["p2_vao"][1]))
        esqs_mm.append([round(p1[0], 2), round(p1[1], 2), round(p2[0], 2), round(p2[1], 2)])
        if tipo == "ARQ_PLANTA":
            eid = f"ESQ:{e['id']}"
            em = manual.get(eid) if isinstance(manual.get(eid), dict) else {}
            mx_d, my_d = 0.5 * (p1[0] + p2[0]), 0.5 * (p1[1] + p2[1])
            ex, ey = to_mm(float(em["x"]), float(em["y"])) if ("x" in em and "y" in em) else (mx_d, my_d + 2.8)
            diam = max(4.2, h_simb * 2.3)
            itens.append({
                "id": eid, "tipo": "esq", "label": str(e["id"]),
                "x_mm": round(ex, 2), "y_mm": round(ey, 2),
                "orig_x_mm": round(mx_d, 2), "orig_y_mm": round(my_d + 2.8, 2),
                "anchor_x_mm": round(mx_d, 2), "anchor_y_mm": round(my_d, 2),
                "w_mm": round(diam, 2), "h_mm": round(diam, 2),
                "visivel": bool(em.get("visivel", True)),
                "escala_txt": float(em.get("escala_txt", 1.0)),
            })

    # 6. Telhados (ARQ-02)
    if tipo == "ARQ_COBERTURA":
        for tel in dados.get("telhados") or []:
            if not tel.get("ativo", True) or tel.get("num_aguas") == "Sem Telhado":
                continue
            tid = f"COB:{tel['id']}"
            tm = manual.get(tid) if isinstance(manual.get(tid), dict) else {}
            tx_d, ty_d = to_mm(float(tel.get("cx", cx_m)), float(tel.get("cy", cy_m)))
            tx, ty = to_mm(float(tm["x"]), float(tm["y"])) if ("x" in tm and "y" in tm) else (tx_d, ty_d + 5.0)
            itens.append({
                "id": tid, "tipo": "cob", "label": f"{tel['id']} • {tel.get('tipo_telha','')[:14]}",
                "x_mm": round(tx, 2), "y_mm": round(ty, 2),
                "orig_x_mm": round(tx_d, 2), "orig_y_mm": round(ty_d + 5.0, 2),
                "anchor_x_mm": round(tx_d, 2), "anchor_y_mm": round(ty_d, 2),
                "w_mm": 26.0, "h_mm": 6.5, "font_mm": round(h_amb * 0.9, 2),
                "visivel": bool(tm.get("visivel", True)),
                "escala_txt": float(tm.get("escala_txt", 1.0)),
            })

    # 7. Chamadas de Detalhe (ARQ-01)
    if tipo == "ARQ_PLANTA":
        for det in dados.get("detalhes_executivo") or []:
            if not det.get("ativo", True) or det.get("origem") != "Planta Baixa":
                continue
            did = f"DET:{det['id']}"
            dm = manual.get(did) if isinstance(manual.get(did), dict) else {}
            p1_d = to_mm(float(det["x1"]), float(det["y1"]))
            dx, dy = to_mm(float(dm["x"]), float(dm["y"])) if ("x" in dm and "y" in dm) else (p1_d[0] + 10.0, p1_d[1] + 5.0)
            itens.append({
                "id": did, "tipo": "det", "label": str(det["id"]),
                "x_mm": round(dx, 2), "y_mm": round(dy, 2),
                "orig_x_mm": round(p1_d[0] + 10.0, 2), "orig_y_mm": round(p1_d[1] + 5.0, 2),
                "anchor_x_mm": round(p1_d[0], 2), "anchor_y_mm": round(p1_d[1], 2),
                "w_mm": 9.5, "h_mm": 9.5, "font_mm": round(h_simb, 2),
                "visivel": bool(dm.get("visivel", True)),
            })

    # 8. Rótulos MEP Editáveis: Luminárias (`ILU:*`) & HVAC (`HVAC:*`) em `FORRO_LUZ` e `ELE_PLANTA`
    if tipo in ("FORRO_LUZ", "ELE_PLANTA"):
        for il in dados.get("iluminacao") or []:
            if not isinstance(il, dict) or not il.get("ativo", True):
                continue
            il_id = str(il.get("id") or "")
            if not il_id:
                continue
            ax_i, ay_i = to_mm(float(il.get("cx", 0.0)), float(il.get("cy", 0.0)))
            simbolos_mep.append({
                "tipo": "ilu", "x_mm": round(ax_i, 2), "y_mm": round(ay_i, 2),
                "linear": bool(il.get("linear", False)),
                "comp_mm": round(max(3.5, float(il.get("comprimento_m", 1.2)) * fat), 2),
            })
            key_i = f"ILU:{il_id}"
            im = manual.get(key_i) if isinstance(manual.get(key_i), dict) else {}
            lbl_i = f"{str(il.get('modelo') or il_id)[:18]}"
            lx_i, ly_i = to_mm(float(im["x"]), float(im["y"])) if ("x" in im and "y" in im) else (ax_i, ay_i - 3.2)
            w_i = max(8.5, len(lbl_i) * h_mep * 0.62 + 1.8)
            itens.append({
                "id": key_i, "tipo": "ilu", "label": lbl_i, "cor": "#a16207",
                "x_mm": round(lx_i, 2), "y_mm": round(ly_i, 2),
                "orig_x_mm": round(ax_i, 2), "orig_y_mm": round(ay_i - 3.2, 2),
                "anchor_x_mm": round(ax_i, 2), "anchor_y_mm": round(ay_i, 2),
                "w_mm": round(w_i, 2), "h_mm": round(max(2.6, h_mep * 1.65), 2),
                "font_mm": round(h_mep, 2),
                "visivel": bool(im.get("visivel", True)),
                "escala_txt": float(im.get("escala_txt", 1.0)),
            })

    if tipo == "FORRO_LUZ":
        for hv in dados.get("hvac") or []:
            if not isinstance(hv, dict) or not hv.get("ativo", True):
                continue
            hv_id = str(hv.get("id") or "")
            if not hv_id:
                continue
            ax_h, ay_h = to_mm(float(hv.get("cx", 0.0)), float(hv.get("cy", 0.0)))
            simbolos_mep.append({"tipo": "hvac", "x_mm": round(ax_h, 2), "y_mm": round(ay_h, 2)})
            key_h = f"HVAC:{hv_id}"
            hm = manual.get(key_h) if isinstance(manual.get(key_h), dict) else {}
            lbl_h = f"AC {int(hv.get('btu', 12000) or 12000) // 1000}k BTU"
            lx_h, ly_h = to_mm(float(hm["x"]), float(hm["y"])) if ("x" in hm and "y" in hm) else (ax_h, ay_h + 3.0)
            w_h = max(10.0, len(lbl_h) * h_mep * 0.68 + 2.0)
            itens.append({
                "id": key_h, "tipo": "hvac", "label": lbl_h, "cor": "#0e7490",
                "x_mm": round(lx_h, 2), "y_mm": round(ly_h, 2),
                "orig_x_mm": round(ax_h, 2), "orig_y_mm": round(ay_h + 3.0, 2),
                "anchor_x_mm": round(ax_h, 2), "anchor_y_mm": round(ay_h, 2),
                "w_mm": round(w_h, 2), "h_mm": round(max(2.8, h_mep * 1.7), 2),
                "font_mm": round(h_mep * 1.05, 2),
                "visivel": bool(hm.get("visivel", True)),
                "escala_txt": float(hm.get("escala_txt", 1.0)),
            })

    # 9. Rótulos MEP Editáveis: Quadros (`QDR:*`) & Pontos Elétricos (`ELE:*`) em `ELE_PLANTA`
    if tipo == "ELE_PLANTA":
        for qd in dados.get("quadros_eletricos") or []:
            if not isinstance(qd, dict) or not qd.get("ativo", True):
                continue
            qd_id = str(qd.get("id") or "")
            if not qd_id:
                continue
            ax_q, ay_q = to_mm(float(qd.get("cx", 0.0)), float(qd.get("cy", 0.0)))
            simbolos_mep.append({"tipo": "qdr", "x_mm": round(ax_q, 2), "y_mm": round(ay_q, 2)})
            key_q = f"QDR:{qd_id}"
            qm = manual.get(key_q) if isinstance(manual.get(key_q), dict) else {}
            lx_q, ly_q = to_mm(float(qm["x"]), float(qm["y"])) if ("x" in qm and "y" in qm) else (ax_q, ay_q + 3.4)
            w_q = max(8.5, len(qd_id) * h_simb * 0.72 + 2.0)
            itens.append({
                "id": key_q, "tipo": "qdr", "label": qd_id, "cor": "#b91c1c",
                "x_mm": round(lx_q, 2), "y_mm": round(ly_q, 2),
                "orig_x_mm": round(ax_q, 2), "orig_y_mm": round(ay_q + 3.4, 2),
                "anchor_x_mm": round(ax_q, 2), "anchor_y_mm": round(ay_q, 2),
                "w_mm": round(w_q, 2), "h_mm": round(max(3.0, h_simb * 1.75), 2),
                "font_mm": round(h_simb * 1.1, 2),
                "visivel": bool(qm.get("visivel", True)),
                "escala_txt": float(qm.get("escala_txt", 1.0)),
            })

        for el in dados.get("eletrica") or []:
            if not isinstance(el, dict) or not el.get("ativa", True):
                continue
            el_id = str(el.get("id") or "")
            if not el_id:
                continue
            ax_e, ay_e = to_mm(float(el.get("x", 0.0)), float(el.get("y", 0.0)))
            alt_e = float(el.get("altura_m", 0.30))
            fn_u = str(el.get("funcao") or "").upper()
            eh_int = ("INTERRUPT" in fn_u) and ("TOMAD" not in fn_u)
            simbolos_mep.append({
                "tipo": "ele_int" if eh_int else "ele_tom",
                "x_mm": round(ax_e, 2), "y_mm": round(ay_e, 2),
                "cor": "#1e293b" if alt_e >= 1.80 else ("#94a3b8" if alt_e >= 0.80 else "#ffffff"),
            })
            key_e = f"ELE:{el_id}"
            em = manual.get(key_e) if isinstance(manual.get(key_e), dict) else {}
            circ_s = str(el.get("circuito") or "").strip()
            lbl_e = f"{circ_s} H={alt_e:.2f}m".strip() if circ_s else f"{el_id} H={alt_e:.2f}m"
            lx_e, ly_e = to_mm(float(em["x"]), float(em["y"])) if ("x" in em and "y" in em) else (ax_e + 3.8, ay_e)
            w_e = max(9.5, len(lbl_e) * h_mep * 0.62 + 1.8)
            itens.append({
                "id": key_e, "tipo": "ele", "label": lbl_e, "cor": "#c2410c",
                "x_mm": round(lx_e, 2), "y_mm": round(ly_e, 2),
                "orig_x_mm": round(ax_e + 3.8, 2), "orig_y_mm": round(ay_e, 2),
                "anchor_x_mm": round(ax_e, 2), "anchor_y_mm": round(ay_e, 2),
                "w_mm": round(w_e, 2), "h_mm": round(max(2.6, h_mep * 1.65), 2),
                "font_mm": round(h_mep, 2),
                "visivel": bool(em.get("visivel", True)),
                "escala_txt": float(em.get("escala_txt", 1.0)),
            })

    # 10. Rótulos MEP Editáveis: Nós Hidráulicos (`HDN:*`) & Pontos (`HDP:*`) em `HID_PLANTA`
    if tipo == "HID_PLANTA":
        cores_sis = {"AF": "#0369a1", "AQ": "#c2410c", "ESG": "#7c2d12", "AP": "#1d4ed8"}
        for hn in dados.get("hidro_nos") or []:
            if not isinstance(hn, dict) or not hn.get("ativo", True):
                continue
            hn_id = str(hn.get("id") or "")
            if not hn_id:
                continue
            sis = str(hn.get("sistema") or "AF").upper()
            cor_n = cores_sis.get(sis, "#0369a1")
            ax_n, ay_n = to_mm(float(hn.get("cx", 0.0)), float(hn.get("cy", 0.0)))
            simbolos_mep.append({"tipo": "hdn", "x_mm": round(ax_n, 2), "y_mm": round(ay_n, 2), "cor": cor_n})
            key_n = f"HDN:{hn_id}"
            nm_d = manual.get(key_n) if isinstance(manual.get(key_n), dict) else {}
            lx_n, ly_n = to_mm(float(nm_d["x"]), float(nm_d["y"])) if ("x" in nm_d and "y" in nm_d) else (ax_n, ay_n + 3.6)
            w_n = max(8.5, len(hn_id) * h_simb * 0.68 + 1.8)
            itens.append({
                "id": key_n, "tipo": "hdn", "label": hn_id, "cor": cor_n,
                "x_mm": round(lx_n, 2), "y_mm": round(ly_n, 2),
                "orig_x_mm": round(ax_n, 2), "orig_y_mm": round(ay_n + 3.6, 2),
                "anchor_x_mm": round(ax_n, 2), "anchor_y_mm": round(ay_n, 2),
                "w_mm": round(w_n, 2), "h_mm": round(max(2.9, h_simb * 1.7), 2),
                "font_mm": round(h_simb * 1.02, 2),
                "visivel": bool(nm_d.get("visivel", True)),
                "escala_txt": float(nm_d.get("escala_txt", 1.0)),
            })

        for hp in dados.get("hidro_pontos") or []:
            if not isinstance(hp, dict) or not hp.get("ativo", True):
                continue
            hp_id = str(hp.get("id") or "")
            if not hp_id:
                continue
            cor_p = "#dc2626" if hp.get("usa_aq") else ("#0369a1" if hp.get("usa_af", True) else "#7c2d12")
            ax_p, ay_p = to_mm(float(hp.get("cx", 0.0)), float(hp.get("cy", 0.0)))
            simbolos_mep.append({"tipo": "hdp", "x_mm": round(ax_p, 2), "y_mm": round(ay_p, 2), "cor": cor_p})
            key_p = f"HDP:{hp_id}"
            pm_d = manual.get(key_p) if isinstance(manual.get(key_p), dict) else {}
            lbl_p = f"{hp_id} H={float(hp.get('altura_m', 0.0)):.2f}"
            lx_p, ly_p = to_mm(float(pm_d["x"]), float(pm_d["y"])) if ("x" in pm_d and "y" in pm_d) else (ax_p + 3.6, ay_p)
            w_p = max(9.5, len(lbl_p) * h_mep * 0.62 + 1.8)
            itens.append({
                "id": key_p, "tipo": "hdp", "label": lbl_p, "cor": cor_p,
                "x_mm": round(lx_p, 2), "y_mm": round(ly_p, 2),
                "orig_x_mm": round(ax_p + 3.6, 2), "orig_y_mm": round(ay_p, 2),
                "anchor_x_mm": round(ax_p, 2), "anchor_y_mm": round(ay_p, 2),
                "w_mm": round(w_p, 2), "h_mm": round(max(2.6, h_mep * 1.65), 2),
                "font_mm": round(h_mep, 2),
                "visivel": bool(pm_d.get("visivel", True)),
                "escala_txt": float(pm_d.get("escala_txt", 1.0)),
            })

    return {
        "codigo": cod,
        "escala_str": fit["escala_str"],
        "alerta": fit["alerta"],
        "com_legenda": True,
        "bridge_label": bridge_label,
        "folha": {
            "formato": fit["formato"],
            "larg_mm": fit["larg_mm"], "alt_mm": fit["alt_mm"],
            "xL": fit["xL"], "xR": fit["xR"], "yB": fit["yB"], "yT": fit["yT"],
            "vp_x": fit["vp_x"], "vp_y": fit["vp_y"], "vp_w": fit["vp_w"], "vp_h": fit["vp_h"],
        },
        "transform": {
            "cx_m": round(cx_m, 4), "cy_m": round(cy_m, 4),
            "cx_vp": round(cx_vp, 3), "cy_vp": round(cy_vp, 3),
            "fat": round(fat, 5), "rot90": rot90,
        },
        "bounds_mm": [round(b_x0_mm, 2), round(b_y0_mm, 2), round(b_x1_mm, 2), round(b_y1_mm, 2)],
        "paredes": paredes_mm,
        "esquadrias": esqs_mm,
        "simbolos_mep": simbolos_mep,
        "cortes_pairs": cortes_pairs,
        "itens": itens,
    }


def gerar_html_editor_diagramacao_2d(cena: dict) -> str:
    payload = json.dumps(cena, ensure_ascii=False, separators=(",", ":")).replace("</", r"<\/")
    return _HTML_EDITOR_DIAG_2D.replace("__SCENE_JSON__", payload)


_HTML_EDITOR_DIAG_2D = '<!DOCTYPE html>\n<html lang="pt-BR">\n<head>\n<meta charset="utf-8" />\n<style>\n  * { box-sizing: border-box; font-family: system-ui, -apple-system, Segoe UI, sans-serif; user-select: none; -webkit-user-select: none; }\n  html, body { margin: 0; padding: 0; background: #0f172a; color: #f8fafc; overflow: hidden; }\n  .wrap { display: flex; flex-direction: column; height: 100vh; width: 100vw; border: 1px solid #334155; border-radius: 10px; background: #0b1220; overflow: hidden; }\n  .bar { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 6px; padding: 7px 10px; background: #0f172a; border-bottom: 1px solid #1e293b; }\n  .grp { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }\n  .pill { display: inline-flex; align-items: center; gap: 5px; padding: 3px 9px; border-radius: 999px; font-size: 11px; font-weight: 700; background: #1e293b; border: 1px solid #334155; color: #38bdf8; }\n  .pill.mep { color: #fbbf24; border-color: #b45309; background: rgba(180,83,9,0.18); }\n  .pill.warn { color: #fbbf24; border-color: #d97706; background: rgba(217,119,6,0.16); }\n  .pill.ok { color: #4ade80; border-color: #16a34a; background: rgba(22,163,74,0.15); }\n  .btn { cursor: pointer; border: 1px solid #334155; border-radius: 6px; padding: 4px 9px; font-size: 11.5px; font-weight: 600; background: #1e293b; color: #e2e8f0; }\n  .btn:hover { background: #334155; color: #fff; }\n  .btn.primary { background: #0284c7; border-color: #38bdf8; color: #fff; font-weight: 700; padding: 5px 12px; }\n  .btn.primary:hover { background: #0369a1; }\n  .btn.save { background: #16a34a; border-color: #22c55e; color: #fff; font-weight: 700; padding: 5px 13px; }\n  .btn.save:hover { background: #15803d; }\n  .btn.danger { background: #7f1d1d; border-color: #ef4444; color: #fee2e2; }\n  .stage { position: relative; flex: 1 1 auto; overflow: hidden; background: #1e293b; }\n  #dg-cv { display: block; width: 100%; height: 100%; cursor: default; }\n  .toast { position: absolute; top: 10px; left: 50%; transform: translateX(-50%); display: none; z-index: 20; background: rgba(15,23,42,0.94); border: 1px solid #22c55e; color: #4ade80; padding: 5px 12px; border-radius: 8px; font-size: 11.5px; font-weight: 600; pointer-events: none; }\n  .dock { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; padding: 7px 10px; background: #0f172a; border-top: 1px solid #1e293b; font-size: 11px; color: #cbd5e1; }\n  .ctrl { display: inline-flex; align-items: center; gap: 5px; background: #162033; border: 1px solid #293852; border-radius: 6px; padding: 3px 8px; }\n  .ctrl label { color: #94a3b8; font-weight: 600; }\n  .ctrl input[type="range"] { width: 72px; accent-color: #38bdf8; }\n</style>\n</head>\n<body>\n<div class="wrap">\n  <div class="bar">\n    <div class="grp">\n      <span id="dg-info" class="pill">📐 Prancha</span>\n      <span id="dg-mep-pill" class="pill mep" style="display:none;">⚡ 0 MEP</span>\n      <span id="dg-col-pill" class="pill ok">✓ 0 colisões</span>\n    </div>\n    <div class="grp">\n      <button id="btn-zout" class="btn" type="button" title="Afastar">➖</button>\n      <button id="btn-fit" class="btn" type="button" title="Enquadrar Folha">⛶ Folha</button>\n      <button id="btn-zin" class="btn" type="button" title="Aproximar">➕</button>\n      <button id="btn-auto" class="btn primary" type="button" title="Separar automaticamente símbolos e rótulos sobrepostos">✨ Auto-Organizar</button>\n      <button id="btn-reset" class="btn danger" type="button" title="Voltar todas as posições ao automático">↺ Resetar</button>\n      <button id="btn-save" class="btn save" type="button">💾 Aplicar Posições no PDF</button>\n    </div>\n  </div>\n\n  <div class="stage" id="dg-stage">\n    <div id="dg-toast" class="toast"></div>\n    <canvas id="dg-cv"></canvas>\n  </div>\n\n  <div class="dock">\n    <div class="grp" id="sel-panel">\n      <span id="sel-lbl" style="font-weight:700; color:#38bdf8;">Arraste qualquer rótulo (Ambientes, Elétrica, Luminárias, Hidráulica, Portas, Cortes, Cotas ou Norte)</span>\n      <div class="ctrl" id="ctrl-vis" style="display:none;">\n        <label style="cursor:pointer;"><input id="chk-vis" type="checkbox" checked /> Visível</label>\n      </div>\n      <div class="ctrl" id="ctrl-scl" style="display:none;">\n        <label>Tamanho:</label>\n        <input id="rng-scl" type="range" min="0.65" max="1.65" step="0.05" value="1.0" />\n        <span id="lbl-scl" style="min-width:34px; color:#38bdf8; font-weight:700;">1.00×</span>\n      </div>\n      <button id="btn-item-reset" class="btn" style="display:none;" type="button">↺ Origem</button>\n    </div>\n    <div class="grp" style="color:#94a3b8;">\n      <span>🖱️ Arraste item: Mover • Scroll: Zoom • Botão Dir./Espaço+Arraste: Pan</span>\n    </div>\n  </div>\n</div>\n\n<script id="dg-data" type="application/json">__SCENE_JSON__</script>\n<script>\n(function() {\n  const S = JSON.parse(document.getElementById(\'dg-data\').textContent || \'{}\');\n  const FOLHA = S.folha || { formato: \'A3\', larg_mm: 420, alt_mm: 297, xL: 25, xR: 410, yB: 10, yT: 287, vp_x: 28, vp_y: 62, vp_w: 293, vp_h: 221 };\n  const T = S.transform || { cx_m: 5, cy_m: 4, cx_vp: 174, cy_vp: 172, fat: 5.0, rot90: false };\n  const BRIDGE_LBL = String(S.bridge_label || \'bridge_diag_2d_hidden\');\n\n  const stage = document.getElementById(\'dg-stage\');\n  const cv = document.getElementById(\'dg-cv\');\n  const ctx = cv.getContext(\'2d\');\n  const infoEl = document.getElementById(\'dg-info\');\n  const mepPill = document.getElementById(\'dg-mep-pill\');\n  const colPill = document.getElementById(\'dg-col-pill\');\n  const toastEl = document.getElementById(\'dg-toast\');\n  const selLbl = document.getElementById(\'sel-lbl\');\n  const ctrlVis = document.getElementById(\'ctrl-vis\');\n  const ctrlScl = document.getElementById(\'ctrl-scl\');\n  const chkVis = document.getElementById(\'chk-vis\');\n  const rngScl = document.getElementById(\'rng-scl\');\n  const lblScl = document.getElementById(\'lbl-scl\');\n  const btnItemReset = document.getElementById(\'btn-item-reset\');\n\n  infoEl.textContent = \'📐 \' + (S.codigo || \'ARQ-01\') + \' • Folha \' + FOLHA.formato + \' (\' + Math.round(FOLHA.larg_mm) + \'×\' + Math.round(FOLHA.alt_mm) + \'mm) • Escala \' + (S.escala_str || \'1:100\') + (T.rot90 ? \' • Rot. 90°\' : \'\');\n\n  const simbolosMep = S.simbolos_mep || [];\n  const TIPOS_MEP = { qdr: true, ele: true, ilu: true, hvac: true, hdn: true, hdp: true };\n  const itens = (S.itens || []).map(function(it) {\n    const ox = it.orig_x_mm !== undefined ? it.orig_x_mm : it.x_mm;\n    const oy = it.orig_y_mm !== undefined ? it.orig_y_mm : it.y_mm;\n    return Object.assign({}, it, {\n      orig_x_mm: ox,\n      orig_y_mm: oy,\n      anchor_x_mm: it.anchor_x_mm !== undefined ? it.anchor_x_mm : ox,\n      anchor_y_mm: it.anchor_y_mm !== undefined ? it.anchor_y_mm : oy,\n      visivel: it.visivel !== false,\n      escala_txt: Number(it.escala_txt || 1.0)\n    });\n  });\n\n  const nMep = itens.filter(function(it) { return Boolean(TIPOS_MEP[it.tipo]); }).length;\n  if (nMep > 0) {\n    mepPill.style.display = \'inline-flex\';\n    mepPill.textContent = \'⚡💧💡 \' + nMep + \' rótulos MEP editáveis\';\n  }\n\n  let toastT = null;\n  function toast(msg, cor) {\n    toastEl.textContent = msg;\n    toastEl.style.color = cor || \'#4ade80\';\n    toastEl.style.borderColor = cor || \'#22c55e\';\n    toastEl.style.display = \'block\';\n    if (toastT) clearTimeout(toastT);\n    toastT = setTimeout(function() { toastEl.style.display = \'none\'; }, 3200);\n  }\n\n  function paperMMToWorld(px, py) {\n    const dxp = (px - T.cx_vp) / Math.max(1e-6, T.fat);\n    const dyp = (py - T.cy_vp) / Math.max(1e-6, T.fat);\n    if (T.rot90) {\n      return [T.cx_m + dyp, T.cy_m - dxp];\n    }\n    return [T.cx_m + dxp, T.cy_m + dyp];\n  }\n\n  let zoom = 1.0, panX = 0.0, panY = 0.0;\n  function fitSheet() {\n    const w = Math.max(200, stage.clientWidth);\n    const h = Math.max(200, stage.clientHeight);\n    cv.width = w; cv.height = h;\n    zoom = Math.min((w - 28) / FOLHA.larg_mm, (h - 24) / FOLHA.alt_mm);\n    panX = (w - FOLHA.larg_mm * zoom) * 0.5;\n    panY = (h - FOLHA.alt_mm * zoom) * 0.5;\n    draw();\n  }\n  function mmToPx(x_mm, y_mm) {\n    return [panX + x_mm * zoom, panY + (FOLHA.alt_mm - y_mm) * zoom];\n  }\n  function pxToMM(cx, cy) {\n    return [(cx - panX) / zoom, FOLHA.alt_mm - (cy - panY) / zoom];\n  }\n\n  let selId = null;\n\n  function boxDoItemMM(it) {\n    const s = it.escala_txt || 1.0;\n    const hw = 0.5 * (it.w_mm || 10) * s;\n    const hh = 0.5 * (it.h_mm || 5) * s;\n    return [it.x_mm - hw, it.y_mm - hh, it.x_mm + hw, it.y_mm + hh];\n  }\n\n  function calcularColisoes() {\n    const colSet = {};\n    let nCol = 0;\n    const vis = itens.filter(function(it) { return it.visivel; });\n    for (let i = 0; i < vis.length; i++) {\n      const a = boxDoItemMM(vis[i]);\n      for (let j = i + 1; j < vis.length; j++) {\n        const b = boxDoItemMM(vis[j]);\n        if (a[0] < b[2] && a[2] > b[0] && a[1] < b[3] && a[3] > b[1]) {\n          colSet[vis[i].id] = true;\n          colSet[vis[j].id] = true;\n          nCol++;\n        }\n      }\n    }\n    if (nCol > 0) {\n      colPill.textContent = \'⚠️ \' + nCol + \' sobreposição(ões)\';\n      colPill.className = \'pill warn\';\n    } else {\n      colPill.textContent = \'✓ 0 colisões\';\n      colPill.className = \'pill ok\';\n    }\n    return colSet;\n  }\n\n  function autoOrganizar() {\n    const ocupadas = [];\n    const lx0 = FOLHA.vp_x + 1, ly0 = FOLHA.vp_y + 2, lx1 = FOLHA.vp_x + FOLHA.vp_w - 1, ly1 = FOLHA.vp_y + FOLHA.vp_h - 1;\n    function livre(x0, y0, x1, y1, pad) {\n      if (x0 < lx0 || x1 > lx1 || y0 < ly0 || y1 > ly1) return false;\n      const xa = x0 - pad, ya = y0 - pad, xb = x1 + pad, yb = y1 + pad;\n      for (let k = 0; k < ocupadas.length; k++) {\n        const c = ocupadas[k];\n        if (xa < c[2] && xb > c[0] && ya < c[3] && yb > c[1]) return false;\n      }\n      return true;\n    }\n    // Registra primeiro os símbolos MEP fixos como pequenos obstáculos (evita rótulos em cima de pontos)\n    for (let s_i = 0; s_i < simbolosMep.length; s_i++) {\n      const sm = simbolosMep[s_i];\n      ocupadas.push([sm.x_mm - 1.4, sm.y_mm - 1.4, sm.x_mm + 1.4, sm.y_mm + 1.4]);\n    }\n    const prio = { cota_h: 1, cota_v: 1, corte: 2, norte: 3, amb: 4, qdr: 5, hdn: 5, hvac: 5, rosa: 5, esq: 6, cob: 6, ele: 7, ilu: 7, hdp: 7, det: 8 };\n    const ord = itens.slice().sort(function(a, b) { return (prio[a.tipo] || 9) - (prio[b.tipo] || 9); });\n    for (let i = 0; i < ord.length; i++) {\n      const it = ord[i];\n      if (!it.visivel) continue;\n      const s = it.escala_txt || 1.0;\n      const hw = 0.5 * (it.w_mm || 10) * s;\n      const hh = 0.5 * (it.h_mm || 5) * s;\n      if (it.tipo === \'cota_h\' || it.tipo === \'cota_v\') {\n        ocupadas.push([it.x_mm - hw, it.y_mm - hh, it.x_mm + hw, it.y_mm + hh]);\n        continue;\n      }\n      const ax = it.orig_x_mm, ay = it.orig_y_mm;\n      let achou = false;\n      const padCur = TIPOS_MEP[it.tipo] ? 0.5 : 0.7;\n      if (livre(ax - hw, ay - hh, ax + hw, ay + hh, padCur)) {\n        it.x_mm = ax; it.y_mm = ay; achou = true;\n      } else {\n        const passo = TIPOS_MEP[it.tipo] ? 1.8 : 2.2;\n        for (let r = passo; r <= 75.0 && !achou; r += passo) {\n          for (let a = 0; a < 16; a++) {\n            const ang = a * (Math.PI * 2 / 16);\n            const tx = ax + r * Math.cos(ang), ty = ay + r * Math.sin(ang);\n            if (livre(tx - hw, ty - hh, tx + hw, ty + hh, padCur)) {\n              it.x_mm = tx; it.y_mm = ty; achou = true; break;\n            }\n          }\n        }\n      }\n      ocupadas.push([it.x_mm - hw, it.y_mm - hh, it.x_mm + hw, it.y_mm + hh]);\n    }\n    draw();\n    toast(\'✨ Itens e rótulos MEP separados automaticamente! Clique em "💾 Aplicar Posições no PDF" para salvar.\', \'#38bdf8\');\n  }\n\n  function enviarParaStreamlit(payloadObj) {\n    try {\n      const pDoc = window.parent ? window.parent.document : document;\n      const inputs = pDoc.querySelectorAll(\'input[aria-label="\' + BRIDGE_LBL + \'"], input[placeholder="\' + BRIDGE_LBL + \'"]\');\n      if (!inputs || !inputs.length) {\n        toast(\'⚠️ Campo de ponte Streamlit não encontrado.\', \'#fca5a5\');\n        return false;\n      }\n      const inp = inputs[0];\n      const setter = Object.getOwnPropertyDescriptor(window.parent.HTMLInputElement.prototype, \'value\').set;\n      setter.call(inp, JSON.stringify(payloadObj));\n      inp.dispatchEvent(new Event(\'input\', { bubbles: true }));\n      inp.dispatchEvent(new Event(\'change\', { bubbles: true }));\n      inp.dispatchEvent(new KeyboardEvent(\'keydown\', { key: \'Enter\', code: \'Enter\', keyCode: 13, which: 13, bubbles: true }));\n      return true;\n    } catch (e) {\n      toast(\'⚠️ Erro ao enviar posições: \' + e.message, \'#fca5a5\');\n      return false;\n    }\n  }\n\n  function atualizarPainelSel() {\n    const it = itens.find(function(x) { return x.id === selId; });\n    if (!it) {\n      selLbl.textContent = \'Arraste qualquer rótulo (Ambientes, Elétrica, Luminárias, Hidráulica, Portas, Cortes, Cotas ou Norte)\';\n      ctrlVis.style.display = \'none\';\n      ctrlScl.style.display = \'none\';\n      btnItemReset.style.display = \'none\';\n      return;\n    }\n    selLbl.textContent = \'Selecionado: \' + it.label.replace(/\\n/g, \' \') + \' (\' + it.id + \')\';\n    ctrlVis.style.display = \'inline-flex\';\n    chkVis.checked = Boolean(it.visivel);\n    const temEsc = (it.tipo === \'amb\' || it.tipo === \'cob\' || it.tipo === \'esq\' || it.tipo === \'rosa\' || Boolean(TIPOS_MEP[it.tipo]));\n    ctrlScl.style.display = temEsc ? \'inline-flex\' : \'none\';\n    rngScl.value = (it.escala_txt || 1.0).toFixed(2);\n    lblScl.textContent = (it.escala_txt || 1.0).toFixed(2) + \'×\';\n    btnItemReset.style.display = \'inline-block\';\n  }\n\n  chkVis.addEventListener(\'change\', function() {\n    const it = itens.find(function(x) { return x.id === selId; });\n    if (!it) return;\n    it.visivel = chkVis.checked;\n    draw();\n  });\n  rngScl.addEventListener(\'input\', function() {\n    const it = itens.find(function(x) { return x.id === selId; });\n    if (!it) return;\n    it.escala_txt = parseFloat(rngScl.value) || 1.0;\n    lblScl.textContent = it.escala_txt.toFixed(2) + \'×\';\n    draw();\n  });\n  btnItemReset.addEventListener(\'click\', function() {\n    const it = itens.find(function(x) { return x.id === selId; });\n    if (!it) return;\n    it.x_mm = it.orig_x_mm;\n    it.y_mm = it.orig_y_mm;\n    it.visivel = true;\n    it.escala_txt = 1.0;\n    atualizarPainelSel();\n    draw();\n  });\n\n  document.getElementById(\'btn-fit\').addEventListener(\'click\', fitSheet);\n  document.getElementById(\'btn-zin\').addEventListener(\'click\', function() { zoom *= 1.25; draw(); });\n  document.getElementById(\'btn-zout\').addEventListener(\'click\', function() { zoom = Math.max(0.2, zoom / 1.25); draw(); });\n  document.getElementById(\'btn-auto\').addEventListener(\'click\', autoOrganizar);\n  document.getElementById(\'btn-reset\').addEventListener(\'click\', function() {\n    enviarParaStreamlit({ action: \'RESET_PRANCHA\', codigo: S.codigo, ts: Date.now() });\n    toast(\'↺ Resetando posições para o modo automático...\', \'#fbbf24\');\n  });\n  document.getElementById(\'btn-save\').addEventListener(\'click\', function() {\n    const mapa = {};\n    const b_mm = S.bounds_mm || [50, 80, 200, 220];\n    for (let i = 0; i < itens.length; i++) {\n      const it = itens[i];\n      if (it.tipo === \'cota_h\') {\n        mapa[it.id] = { off_mm: Number((b_mm[1] - it.y_mm).toFixed(2)), visivel: Boolean(it.visivel) };\n      } else if (it.tipo === \'cota_v\') {\n        mapa[it.id] = { off_mm: Number((b_mm[0] - it.x_mm).toFixed(2)), visivel: Boolean(it.visivel) };\n      } else {\n        const wpt = paperMMToWorld(it.x_mm, it.y_mm);\n        mapa[it.id] = {\n          x: Number(wpt[0].toFixed(4)),\n          y: Number(wpt[1].toFixed(4)),\n          visivel: Boolean(it.visivel),\n          escala_txt: Number((it.escala_txt || 1.0).toFixed(2))\n        };\n      }\n    }\n    const ok = enviarParaStreamlit({ action: \'SALVAR_LAYOUT\', codigo: S.codigo, layout: mapa, ts: Date.now() });\n    if (ok) {\n      toast(\'💾 Posições aplicadas! Agora gere o PDF na aba "🚀 Gerar & Baixar" para ver igualzinho!\', \'#4ade80\');\n    }\n  });\n\n  function desenharSimbolosMep() {\n    for (let i = 0; i < simbolosMep.length; i++) {\n      const sm = simbolosMep[i];\n      const p = mmToPx(sm.x_mm, sm.y_mm);\n      ctx.save();\n      if (sm.tipo === \'qdr\') {\n        const wq = Math.max(6, 5.0 * zoom), hq = Math.max(3.5, 2.6 * zoom);\n        ctx.fillStyle = \'#ffffff\'; ctx.strokeStyle = \'#dc2626\'; ctx.lineWidth = 1.2;\n        ctx.fillRect(p[0] - 0.5 * wq, p[1] - 0.5 * hq, wq, hq);\n        ctx.strokeRect(p[0] - 0.5 * wq, p[1] - 0.5 * hq, wq, hq);\n        ctx.fillStyle = \'#1e293b\';\n        ctx.beginPath(); ctx.moveTo(p[0] - 0.5 * wq, p[1] + 0.5 * hq); ctx.lineTo(p[0] + 0.5 * wq, p[1] - 0.5 * hq); ctx.lineTo(p[0] + 0.5 * wq, p[1] + 0.5 * hq); ctx.closePath(); ctx.fill();\n      } else if (sm.tipo === \'ele_int\') {\n        const ri = Math.max(3, 1.3 * zoom);\n        ctx.fillStyle = \'#fee2e2\'; ctx.strokeStyle = \'#dc2626\'; ctx.lineWidth = 1.1;\n        ctx.beginPath(); ctx.arc(p[0], p[1], ri, 0, Math.PI * 2); ctx.fill(); ctx.stroke();\n      } else if (sm.tipo === \'ele_tom\') {\n        const rt = Math.max(3.5, 1.4 * zoom);\n        ctx.fillStyle = sm.cor || \'#ffffff\'; ctx.strokeStyle = \'#c2410c\'; ctx.lineWidth = 1.1;\n        ctx.beginPath(); ctx.moveTo(p[0] - rt, p[1] - rt); ctx.lineTo(p[0] - rt, p[1] + rt); ctx.lineTo(p[0] + rt * 1.2, p[1]); ctx.closePath(); ctx.fill(); ctx.stroke();\n      } else if (sm.tipo === \'ilu\') {\n        const rl = Math.max(4, 1.6 * zoom);\n        ctx.fillStyle = \'#fde047\'; ctx.strokeStyle = \'#b45309\'; ctx.lineWidth = 1.0;\n        if (sm.linear) {\n          const wl = Math.max(8, (sm.comp_mm || 6) * zoom);\n          ctx.fillRect(p[0] - 0.5 * wl, p[1] - 0.45 * rl, wl, 0.9 * rl);\n          ctx.strokeRect(p[0] - 0.5 * wl, p[1] - 0.45 * rl, wl, 0.9 * rl);\n        } else {\n          ctx.fillRect(p[0] - rl, p[1] - rl, rl * 2, rl * 2);\n          ctx.strokeRect(p[0] - rl, p[1] - rl, rl * 2, rl * 2);\n        }\n      } else if (sm.tipo === \'hvac\') {\n        const wh = Math.max(8, 5.4 * zoom), hh = Math.max(3.5, 2.2 * zoom);\n        ctx.fillStyle = \'#cffafe\'; ctx.strokeStyle = \'#0e7490\'; ctx.lineWidth = 1.1;\n        ctx.fillRect(p[0] - 0.5 * wh, p[1] - 0.5 * hh, wh, hh);\n        ctx.strokeRect(p[0] - 0.5 * wh, p[1] - 0.5 * hh, wh, hh);\n      } else if (sm.tipo === \'hdn\') {\n        const rn = Math.max(4.5, 2.1 * zoom);\n        ctx.fillStyle = \'#ffffff\'; ctx.strokeStyle = sm.cor || \'#0369a1\'; ctx.lineWidth = 1.2;\n        ctx.fillRect(p[0] - rn, p[1] - rn, rn * 2, rn * 2);\n        ctx.strokeRect(p[0] - rn, p[1] - rn, rn * 2, rn * 2);\n      } else if (sm.tipo === \'hdp\') {\n        const rp = Math.max(3.2, 1.3 * zoom);\n        ctx.fillStyle = sm.cor || \'#2563eb\'; ctx.strokeStyle = \'#0f172a\'; ctx.lineWidth = 0.9;\n        ctx.beginPath(); ctx.arc(p[0], p[1], rp, 0, Math.PI * 2); ctx.fill(); ctx.stroke();\n      }\n      ctx.restore();\n    }\n  }\n\n  function draw() {\n    const w = cv.width, h = cv.height;\n    ctx.clearRect(0, 0, w, h);\n\n    const p0 = mmToPx(0, FOLHA.alt_mm);\n    const pw = FOLHA.larg_mm * zoom, ph = FOLHA.alt_mm * zoom;\n    ctx.save();\n    ctx.shadowColor = \'rgba(0,0,0,0.45)\';\n    ctx.shadowBlur = 16;\n    ctx.fillStyle = \'#ffffff\';\n    ctx.fillRect(p0[0], p0[1], pw, ph);\n    ctx.restore();\n\n    const mTL = mmToPx(FOLHA.xL, FOLHA.yT), mBR = mmToPx(FOLHA.xR, FOLHA.yB);\n    ctx.strokeStyle = \'#0f172a\';\n    ctx.lineWidth = Math.max(1.2, 0.7 * zoom);\n    ctx.strokeRect(mTL[0], mTL[1], mBR[0] - mTL[0], mBR[1] - mTL[1]);\n\n    const cTL = mmToPx(FOLHA.xR - 178, FOLHA.yB + 48), cBR = mmToPx(FOLHA.xR, FOLHA.yB);\n    ctx.fillStyle = \'#f8fafc\';\n    ctx.fillRect(cTL[0], cTL[1], cBR[0] - cTL[0], cBR[1] - cTL[1]);\n    ctx.strokeStyle = \'#334155\';\n    ctx.lineWidth = Math.max(0.8, 0.45 * zoom);\n    ctx.strokeRect(cTL[0], cTL[1], cBR[0] - cTL[0], cBR[1] - cTL[1]);\n    ctx.fillStyle = \'#475569\';\n    ctx.font = \'bold \' + Math.max(8, Math.round(4.5 * zoom)) + \'px sans-serif\';\n    ctx.textAlign = \'center\';\n    ctx.fillText(\'CARIMBO ABNT (178×48 mm) — \' + (S.codigo || \'\') + \' • \' + FOLHA.formato, 0.5 * (cTL[0] + cBR[0]), 0.5 * (cTL[1] + cBR[1]) + 4);\n\n    if (S.com_legenda !== false) {\n      const lTL = mmToPx(FOLHA.xR - 86, FOLHA.yT), lBR = mmToPx(FOLHA.xR, FOLHA.yB + 48);\n      ctx.fillStyle = \'#f8fafc\';\n      ctx.fillRect(lTL[0], lTL[1], lBR[0] - lTL[0], lBR[1] - lTL[1]);\n      ctx.strokeStyle = \'#64748b\';\n      ctx.lineWidth = Math.max(0.7, 0.3 * zoom);\n      ctx.strokeRect(lTL[0], lTL[1], lBR[0] - lTL[0], lBR[1] - lTL[1]);\n      ctx.fillStyle = \'#64748b\';\n      ctx.font = \'bold \' + Math.max(8, Math.round(3.8 * zoom)) + \'px sans-serif\';\n      ctx.fillText(\'LEGENDA & NOTAS\', 0.5 * (lTL[0] + lBR[0]), lTL[1] + Math.max(14, 10 * zoom));\n    }\n\n    const vTL = mmToPx(FOLHA.vp_x, FOLHA.vp_y + FOLHA.vp_h);\n    const vBR = mmToPx(FOLHA.vp_x + FOLHA.vp_w, FOLHA.vp_y);\n    ctx.save();\n    ctx.strokeStyle = \'rgba(2, 132, 199, 0.35)\';\n    ctx.setLineDash([4, 3]);\n    ctx.lineWidth = 1.0;\n    ctx.strokeRect(vTL[0], vTL[1], vBR[0] - vTL[0], vBR[1] - vTL[1]);\n    ctx.restore();\n\n    // Paredes (mais suaves nas pranchas MEP para destacar símbolos e rótulos)\n    ctx.strokeStyle = nMep > 0 ? \'#64748b\' : \'#0f172a\';\n    ctx.lineWidth = Math.max(0.9, (nMep > 0 ? 0.28 : 0.45) * zoom);\n    ctx.beginPath();\n    const paredes = S.paredes || [];\n    for (let i = 0; i < paredes.length; i++) {\n      const wseg = paredes[i];\n      const a = mmToPx(wseg[0], wseg[1]), b = mmToPx(wseg[2], wseg[3]);\n      ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]);\n    }\n    ctx.stroke();\n\n    ctx.strokeStyle = nMep > 0 ? \'#94a3b8\' : \'#0284c7\';\n    ctx.lineWidth = Math.max(0.9, 0.32 * zoom);\n    ctx.beginPath();\n    const esqs = S.esquadrias || [];\n    for (let i = 0; i < esqs.length; i++) {\n      const es = esqs[i];\n      const a = mmToPx(es[0], es[1]), b = mmToPx(es[2], es[3]);\n      ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]);\n    }\n    ctx.stroke();\n\n    // Símbolos fixos de Elétrica / Iluminação / HVAC / Hidráulica\n    desenharSimbolosMep();\n\n    const cortesPairs = S.cortes_pairs || [];\n    ctx.save();\n    ctx.strokeStyle = \'#1e293b\';\n    ctx.setLineDash([8, 4, 2, 4]);\n    ctx.lineWidth = Math.max(1.0, 0.32 * zoom);\n    for (let ci = 0; ci < cortesPairs.length; ci++) {\n      const id1 = cortesPairs[ci][0], id2 = cortesPairs[ci][1];\n      const i1 = itens.find(function(x) { return x.id === id1; });\n      const i2 = itens.find(function(x) { return x.id === id2; });\n      if (i1 && i2 && i1.visivel && i2.visivel) {\n        const a = mmToPx(i1.x_mm, i1.y_mm), b = mmToPx(i2.x_mm, i2.y_mm);\n        ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); ctx.stroke();\n      }\n    }\n    ctx.restore();\n\n    const colSet = calcularColisoes();\n    const b_mm = S.bounds_mm || [50, 80, 200, 220];\n\n    for (let i = 0; i < itens.length; i++) {\n      const it = itens[i];\n      const ehSel = (it.id === selId);\n      const ehCol = Boolean(colSet[it.id]);\n      const p = mmToPx(it.x_mm, it.y_mm);\n      const box = boxDoItemMM(it);\n      const bTL = mmToPx(box[0], box[3]);\n      const bw = (box[2] - box[0]) * zoom;\n      const bh = (box[3] - box[1]) * zoom;\n\n      ctx.save();\n      if (!it.visivel) ctx.globalAlpha = 0.25;\n\n      // Linha de chamada (leader) até o símbolo físico âncora!\n      if (it.tipo !== \'cota_h\' && it.tipo !== \'cota_v\' && it.tipo !== \'norte\' && it.tipo !== \'corte\') {\n        const dAnc = Math.hypot(it.x_mm - it.anchor_x_mm, it.y_mm - it.anchor_y_mm);\n        const limD = TIPOS_MEP[it.tipo] ? 1.8 : 2.2;\n        if (dAnc > limD) {\n          const ao = mmToPx(it.anchor_x_mm, it.anchor_y_mm);\n          ctx.strokeStyle = it.cor || \'#94a3b8\';\n          ctx.globalAlpha = it.visivel ? 0.65 : 0.2;\n          ctx.lineWidth = 0.85;\n          ctx.beginPath(); ctx.moveTo(ao[0], ao[1]); ctx.lineTo(p[0], p[1]); ctx.stroke();\n          ctx.fillStyle = it.cor || \'#64748b\';\n          ctx.beginPath(); ctx.arc(ao[0], ao[1], 1.8, 0, Math.PI * 2); ctx.fill();\n          ctx.globalAlpha = it.visivel ? 1.0 : 0.25;\n        }\n      }\n\n      if (it.tipo === \'cota_h\') {\n        const cA = mmToPx(b_mm[0], it.y_mm), cB = mmToPx(b_mm[2], it.y_mm);\n        ctx.strokeStyle = \'#dc2626\';\n        ctx.lineWidth = Math.max(0.9, 0.25 * zoom);\n        ctx.beginPath(); ctx.moveTo(cA[0], cA[1]); ctx.lineTo(cB[0], cB[1]); ctx.stroke();\n      } else if (it.tipo === \'cota_v\') {\n        const cA = mmToPx(it.x_mm, b_mm[1]), cB = mmToPx(it.x_mm, b_mm[3]);\n        ctx.strokeStyle = \'#dc2626\';\n        ctx.lineWidth = Math.max(0.9, 0.25 * zoom);\n        ctx.beginPath(); ctx.moveTo(cA[0], cA[1]); ctx.lineTo(cB[0], cB[1]); ctx.stroke();\n      }\n\n      ctx.fillStyle = ehSel ? \'rgba(56, 189, 248, 0.22)\' : (ehCol ? \'rgba(239, 68, 68, 0.16)\' : \'rgba(255, 255, 255, 0.92)\');\n      ctx.fillRect(bTL[0], bTL[1], bw, bh);\n      if (ehSel || ehCol || TIPOS_MEP[it.tipo]) {\n        ctx.strokeStyle = ehSel ? \'#0284c7\' : (ehCol ? \'#ef4444\' : (it.cor || \'#cbd5e1\'));\n        ctx.lineWidth = ehSel ? 1.8 : (ehCol ? 1.1 : 0.55);\n        ctx.strokeRect(bTL[0], bTL[1], bw, bh);\n      }\n\n      ctx.textAlign = \'center\';\n      ctx.textBaseline = \'middle\';\n      if (it.tipo === \'norte\') {\n        const rn = Math.max(6, 5.5 * zoom);\n        ctx.strokeStyle = \'#0f172a\'; ctx.lineWidth = 1.4;\n        ctx.beginPath(); ctx.arc(p[0], p[1], rn, 0, Math.PI * 2); ctx.stroke();\n        ctx.save();\n        ctx.translate(p[0], p[1]);\n        if (T.rot90) ctx.rotate(-Math.PI / 2);\n        ctx.fillStyle = \'#0f172a\';\n        ctx.beginPath(); ctx.moveTo(0, -rn * 0.9); ctx.lineTo(-rn * 0.4, rn * 0.5); ctx.lineTo(0, rn * 0.2); ctx.lineTo(rn * 0.4, rn * 0.5); ctx.closePath(); ctx.fill();\n        ctx.font = \'bold \' + Math.max(8, Math.round(rn * 0.9)) + \'px sans-serif\';\n        ctx.fillText(\'N\', 0, -rn - 5);\n        ctx.restore();\n      } else if (it.tipo === \'corte\') {\n        const rc = Math.max(5, 2.3 * zoom);\n        ctx.fillStyle = \'#0f172a\';\n        ctx.beginPath(); ctx.arc(p[0], p[1], rc, 0, Math.PI * 2); ctx.fill();\n        ctx.fillStyle = \'#ffffff\';\n        ctx.font = \'bold \' + Math.max(7, Math.round(rc * 1.15)) + \'px sans-serif\';\n        ctx.fillText(it.label, p[0], p[1]);\n      } else if (it.tipo === \'esq\') {\n        const re = Math.max(5, 1.9 * zoom * (it.escala_txt || 1));\n        ctx.fillStyle = \'#ffffff\'; ctx.strokeStyle = \'#0f172a\'; ctx.lineWidth = 1.0;\n        ctx.beginPath(); ctx.arc(p[0], p[1], re, 0, Math.PI * 2); ctx.fill(); ctx.stroke();\n        ctx.fillStyle = \'#0f172a\';\n        ctx.font = \'bold \' + Math.max(6.5, Math.round(re * 1.0)) + \'px sans-serif\';\n        ctx.fillText(it.label, p[0], p[1]);\n      } else if (it.tipo === \'rosa\') {\n        const rr = Math.max(6, 2.5 * zoom * (it.escala_txt || 1));\n        ctx.strokeStyle = \'#0f172a\'; ctx.lineWidth = 1.0;\n        ctx.beginPath();\n        ctx.moveTo(p[0], p[1] - rr); ctx.lineTo(p[0] + rr, p[1]); ctx.lineTo(p[0], p[1] + rr); ctx.lineTo(p[0] - rr, p[1]); ctx.closePath();\n        ctx.stroke();\n        ctx.fillStyle = \'#334155\';\n        ctx.font = \'bold \' + Math.max(6, Math.round(rr * 0.72)) + \'px sans-serif\';\n        ctx.fillText(\'V1-4\', p[0], p[1]);\n      } else {\n        const fsz = Math.max(6.5, Math.round((it.font_mm || 1.8) * 1.22 * zoom * (it.escala_txt || 1)));\n        ctx.fillStyle = it.cor || ((it.tipo === \'cota_h\' || it.tipo === \'cota_v\') ? \'#dc2626\' : (it.tipo === \'det\' ? \'#be123c\' : \'#0f172a\'));\n        ctx.font = \'bold \' + fsz + \'px sans-serif\';\n        const lns = String(it.label || \'\').split(\'\\n\');\n        const lh = fsz * 1.15;\n        for (let li = 0; li < lns.length; li++) {\n          ctx.fillText(lns[li], p[0], p[1] + (li - 0.5 * (lns.length - 1)) * lh);\n        }\n      }\n      ctx.restore();\n    }\n  }\n\n  let dragItem = null, dragPan = false, dragOffX = 0, dragOffY = 0, lastPx = 0, lastPy = 0, spaceDown = false;\n  window.addEventListener(\'keydown\', function(e) { if (e.code === \'Space\') spaceDown = true; });\n  window.addEventListener(\'keyup\', function(e) { if (e.code === \'Space\') spaceDown = false; });\n\n  cv.addEventListener(\'contextmenu\', function(e) { e.preventDefault(); });\n  cv.addEventListener(\'pointerdown\', function(e) {\n    const r = cv.getBoundingClientRect();\n    const cx = e.clientX - r.left, cy = e.clientY - r.top;\n    if (e.button === 2 || spaceDown) {\n      dragPan = true; lastPx = cx; lastPy = cy; cv.style.cursor = \'grabbing\';\n      cv.setPointerCapture(e.pointerId);\n      return;\n    }\n    const mp = pxToMM(cx, cy);\n    let hit = null;\n    for (let i = itens.length - 1; i >= 0; i--) {\n      const b = boxDoItemMM(itens[i]);\n      if (mp[0] >= b[0] - 1.2 && mp[0] <= b[2] + 1.2 && mp[1] >= b[1] - 1.2 && mp[1] <= b[3] + 1.2) {\n        hit = itens[i]; break;\n      }\n    }\n    if (hit) {\n      selId = hit.id;\n      dragItem = hit;\n      dragOffX = hit.x_mm - mp[0];\n      dragOffY = hit.y_mm - mp[1];\n      cv.style.cursor = \'move\';\n      cv.setPointerCapture(e.pointerId);\n      atualizarPainelSel();\n      draw();\n    } else {\n      selId = null;\n      dragPan = true; lastPx = cx; lastPy = cy; cv.style.cursor = \'grabbing\';\n      cv.setPointerCapture(e.pointerId);\n      atualizarPainelSel();\n      draw();\n    }\n  });\n\n  cv.addEventListener(\'pointermove\', function(e) {\n    const r = cv.getBoundingClientRect();\n    const cx = e.clientX - r.left, cy = e.clientY - r.top;\n    if (dragPan) {\n      panX += (cx - lastPx); panY += (cy - lastPy);\n      lastPx = cx; lastPy = cy;\n      draw();\n      return;\n    }\n    if (dragItem) {\n      const mp = pxToMM(cx, cy);\n      if (dragItem.tipo === \'cota_h\') {\n        dragItem.y_mm = Math.max(FOLHA.yB + 2, Math.min(FOLHA.yT - 2, mp[1] + dragOffY));\n      } else if (dragItem.tipo === \'cota_v\') {\n        dragItem.x_mm = Math.max(FOLHA.xL + 2, Math.min(FOLHA.xR - 2, mp[0] + dragOffX));\n      } else {\n        dragItem.x_mm = Math.max(FOLHA.xL + 2, Math.min(FOLHA.xR - 2, mp[0] + dragOffX));\n        dragItem.y_mm = Math.max(FOLHA.yB + 2, Math.min(FOLHA.yT - 2, mp[1] + dragOffY));\n      }\n      draw();\n    }\n  });\n\n  function endPtr() { dragItem = null; dragPan = false; cv.style.cursor = \'default\'; }\n  cv.addEventListener(\'pointerup\', endPtr);\n  cv.addEventListener(\'pointercancel\', endPtr);\n\n  cv.addEventListener(\'wheel\', function(e) {\n    e.preventDefault();\n    const r = cv.getBoundingClientRect();\n    const mx = e.clientX - r.left, my = e.clientY - r.top;\n    const before = pxToMM(mx, my);\n    zoom = Math.max(0.25, Math.min(14.0, zoom * (e.deltaY > 0 ? 0.88 : 1.14)));\n    panX = mx - before[0] * zoom;\n    panY = my - (FOLHA.alt_mm - before[1]) * zoom;\n    draw();\n  }, { passive: false });\n\n  if (typeof ResizeObserver !== \'undefined\') new ResizeObserver(fitSheet).observe(stage);\n  window.addEventListener(\'resize\', fitSheet);\n  fitSheet();\n})();\n</script>\n</body>\n</html>\n'
