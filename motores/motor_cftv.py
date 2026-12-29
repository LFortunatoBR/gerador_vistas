"""
Motor de Sistema de Monitoramento de Câmeras de Segurança (CFTV):
- Inserção de blocos de câmeras (Bullet Externa IP67, Dome, Speed Dome PTZ 360°, Wi-Fi)
  direcionadas para ângulos específicos (Azimute 0°–360°, abertura FOV e alcance de visão);
- Modos de conexão: Cabeada (UTP/PoE ou Coaxial) ou Wi-Fi (Sem Fio);
- Interligação automática de todas as câmeras cabeadas até a Caixa 4x2 Específica do CFTV
  e desta até a Tomada Específica dedicada ao sistema (NVR/DVR + Switch PoE);
- Cálculo de metragem de cabos, conectores, carga elétrica total do sistema e lista de materiais (BOM);
- Malhas 3D orientadas das câmeras + cabos 3D + Exportação DXF da planta de CFTV.
"""

import io
import json
import math
import re


CATALOGO_CAMERAS_CFTV = {
    "Bullet Externa IP67 Full HD (Cabeada PoE/UTP)": {
        "conexao_padrao": "Cabeada (UTP/PoE ou Coaxial)",
        "potencia_w": 8.0,
        "fov_graus": 95.0,
        "alcance_m": 20.0,
        "formato": "bullet",
        "altura_z_padrao": 2.65,
    },
    "Bullet Externa IP67 4K Varifocal (Cabeada PoE/UTP)": {
        "conexao_padrao": "Cabeada (UTP/PoE ou Coaxial)",
        "potencia_w": 12.0,
        "fov_graus": 85.0,
        "alcance_m": 30.0,
        "formato": "bullet",
        "altura_z_padrao": 2.75,
    },
    "Dome Interna / Varanda Full HD (Cabeada PoE/UTP)": {
        "conexao_padrao": "Cabeada (UTP/PoE ou Coaxial)",
        "potencia_w": 6.0,
        "fov_graus": 105.0,
        "alcance_m": 12.0,
        "formato": "dome",
        "altura_z_padrao": 2.65,
    },
    "Speed Dome PTZ Externa 360° (Cabeada PoE+)": {
        "conexao_padrao": "Cabeada (UTP/PoE ou Coaxial)",
        "potencia_w": 18.0,
        "fov_graus": 120.0,
        "alcance_m": 35.0,
        "formato": "ptz",
        "altura_z_padrao": 2.90,
    },
    "Câmera Wi-Fi Externa Giratória IP66 (Sem Fio)": {
        "conexao_padrao": "Wi-Fi (Sem Fio)",
        "potencia_w": 10.0,
        "fov_graus": 105.0,
        "alcance_m": 18.0,
        "formato": "wifi_ext",
        "altura_z_padrao": 2.60,
    },
    "Câmera Wi-Fi Interna Compacta (Sem Fio)": {
        "conexao_padrao": "Wi-Fi (Sem Fio)",
        "potencia_w": 5.0,
        "fov_graus": 110.0,
        "alcance_m": 10.0,
        "formato": "wifi_int",
        "altura_z_padrao": 2.40,
    },
}

OPCOES_MODELOS_CFTV = list(CATALOGO_CAMERAS_CFTV.keys())

OPCOES_CONEXAO_CFTV = [
    "Cabeada (UTP/PoE ou Coaxial)",
    "Wi-Fi (Sem Fio)",
]

OPCOES_CENTRAL_CFTV = [
    "NVR 8 Canais PoE + HD 2TB (65 W)",
    "DVR 8 Canais + Fonte 12V 10A + HD 2TB (75 W)",
    "NVR 16 Canais PoE + HD 4TB (110 W)",
    "NVR 4 Canais PoE + HD 1TB (45 W)",
    "Somente Nuvem / Cartão SD (Câmeras Wi-Fi)",
]

OPCOES_CABO_CFTV = [
    "Cabo UTP Cat6 100% Cobre (PoE)",
    "Cabo UTP Cat5e + Balun + Alimentação 12V",
    "Cabo Coaxial Bipolar 4mm (80% Malha)",
]


def _potencia_central_w(nome_central: str) -> float:
    m = re.search(r"(\d+)\s*W", str(nome_central or ""))
    return float(m.group(1)) if m else 0.0


def eh_camera_cabeada(cam: dict) -> bool:
    return "CABEAD" in str(cam.get("conexao") or "").upper()


def normalizar_cfg_cftv(dados: dict, cfg_global: dict) -> dict:
    b = dados.get("bounds_gerais") or [0.0, 0.0, 10.0, 8.0]
    cx_def = round(0.5 * (float(b[0]) + float(b[2])), 3)
    cy_def = round(0.5 * (float(b[1]) + float(b[3])), 3)

    c = cfg_global.setdefault("cftv_sistema", {})
    c.setdefault("central_modelo", OPCOES_CENTRAL_CFTV[0])
    c.setdefault("tipo_cabo", OPCOES_CABO_CFTV[0])
    c.setdefault("cx_caixa", cx_def)
    c.setdefault("cy_caixa", cy_def)
    c.setdefault("z_caixa", 1.80)
    c.setdefault("ambiente_caixa", "")
    c.setdefault("caixa_4x2_el_id", "")
    c.setdefault("tomada_el_id", "")
    c.setdefault("altura_eletroduto_m", float((cfg_global.get("eletrica_nbr5410") or {}).get("altura_eletroduto_teto_m", 2.85)))
    c.setdefault("mostrar_cones_3d", True)
    c.setdefault("incluir_nobreak", True)
    c.setdefault("dias_gravacao", 15)
    return c


def normalizar_camera_dict(cam: dict, idx: int = 1) -> dict:
    mod = str(cam.get("modelo") or OPCOES_MODELOS_CFTV[0])
    spec = CATALOGO_CAMERAS_CFTV.get(mod, CATALOGO_CAMERAS_CFTV[OPCOES_MODELOS_CFTV[0]])
    cam["id"] = str(cam.get("id") or f"CAM{idx:02d}")
    cam["ativo"] = bool(cam.get("ativo", True))
    cam["modelo"] = mod
    con = str(cam.get("conexao") or spec["conexao_padrao"])
    cam["conexao"] = con if con in OPCOES_CONEXAO_CFTV else OPCOES_CONEXAO_CFTV[0]
    cam["cx"] = round(float(cam.get("cx", 2.0)), 4)
    cam["cy"] = round(float(cam.get("cy", 2.0)), 4)
    cam["altura_z"] = round(max(0.5, min(8.0, float(cam.get("altura_z", spec["altura_z_padrao"])))), 2)
    cam["direcao_graus"] = round(float(cam.get("direcao_graus", 0.0)) % 360.0, 1)
    cam["fov_graus"] = round(max(25.0, min(360.0, float(cam.get("fov_graus", spec["fov_graus"])))), 1)
    cam["alcance_m"] = round(max(2.0, min(60.0, float(cam.get("alcance_m", spec["alcance_m"])))), 1)
    cam["potencia_w"] = round(max(0.0, float(cam.get("potencia_w", spec["potencia_w"]))), 1)
    cam["ambiente"] = str(cam.get("ambiente") or "").strip()
    cam["obs"] = str(cam.get("obs") or "").strip()
    cam["formato"] = spec["formato"]
    return cam


def garantir_estrutura_cftv(dados: dict, cfg_global: dict) -> tuple[dict, list[dict]]:
    c_cfg = normalizar_cfg_cftv(dados, cfg_global)
    dados.setdefault("cftv_cameras", [])
    for idx, cam in enumerate(dados["cftv_cameras"], start=1):
        normalizar_camera_dict(cam, idx=idx)
    return c_cfg, dados["cftv_cameras"]


def criar_ou_vincular_pontos_eletricos_cftv(dados: dict, cfg_global: dict) -> str:
    """
    Cria (ou atualiza) na planta elétrica `dados['eletrica']`:
      1) Caixa 4x2 específica de Passagem/Dados CFTV (sem carga elétrica / sem ligação direta ao quadro),
         onde chegam todos os cabos das câmeras cabeadas;
      2) Tomada 4x2 específica do sistema CFTV (ao lado da caixa 4x2 do CFTV), ligada ao QDG com a
         potência real do DVR/NVR + câmeras PoE!
    """
    c_cfg, cams = garantir_estrutura_cftv(dados, cfg_global)
    dados.setdefault("eletrica", [])
    el_por_id = {e["id"]: e for e in dados["eletrica"]}

    def _prox_el_id():
        nums = []
        for e in dados["eletrica"]:
            m = re.match(r"^EL(\d+)$", str(e.get("id", "")), flags=re.I)
            if m:
                nums.append(int(m.group(1)))
        return f"EL{max(nums + [0]) + 1:02d}"

    cx_c = float(c_cfg["cx_caixa"])
    cy_c = float(c_cfg["cy_caixa"])
    z_c = float(c_cfg["z_caixa"])
    amb_c = str(c_cfg.get("ambiente_caixa") or "")

    # Calcula potência elétrica total na tomada do CFTV (NVR/DVR + soma PoE das câmeras cabeadas)
    pot_central = _potencia_central_w(c_cfg["central_modelo"])
    pot_poe = sum(float(cm.get("potencia_w", 8.0)) for cm in cams if cm.get("ativo", True) and eh_camera_cabeada(cm))
    pot_total_cftv = round(max(60.0, pot_central + pot_poe), 0)

    # 1) Caixa 4x2 específica para chegada dos cabos das câmeras (sem carga/sem quadro)
    id_cx = str(c_cfg.get("caixa_4x2_el_id") or "")
    if not id_cx or id_cx not in el_por_id:
        id_cx = _prox_el_id()
        nova_cx = {
            "id": id_cx,
            "ativa": True,
            "bloco_dxf": "CFTV_CAIXA_4X2",
            "x": round(cx_c, 4),
            "y": round(cy_c, 4),
            "altura_m": round(z_c, 2),
            "rotacao_graus": 0.0,
            "caixa": "4x2",
            "funcao": "Caixa de Passagem",
            "ambiente": amb_c,
            "sem_quadro_luz": True,
            "quadro_id": "Sem ligação com Quadro de Luz",
            "circuito": "",
            "equipamento": "Sem Carga Elétrica (Passagem / Telecom / Dados)",
            "potencia_w": 0.0,
            "tensao_v": 0,
            "qtd_tomadas_20a": 0,
            "qtd_tomadas_220v": 0,
            "obs": "Caixa 4x2 Central CFTV — chegada dos cabos das câmeras cabeadas",
        }
        dados["eletrica"].append(nova_cx)
        el_por_id[id_cx] = nova_cx
        c_cfg["caixa_4x2_el_id"] = id_cx
    else:
        el_cx = el_por_id[id_cx]
        el_cx["x"] = round(cx_c, 4)
        el_cx["y"] = round(cy_c, 4)
        el_cx["altura_m"] = round(z_c, 2)
        el_cx["ambiente"] = amb_c

    # 2) Tomada específica para plugar o sistema CFTV (NVR/DVR + Switch PoE + Nobreak)
    id_tom = str(c_cfg.get("tomada_el_id") or "")
    if not id_tom or id_tom not in el_por_id:
        id_tom = _prox_el_id()
        nova_tom = {
            "id": id_tom,
            "ativa": True,
            "bloco_dxf": "CFTV_TOMADA_DEDICADA",
            "x": round(cx_c + 0.18, 4),
            "y": round(cy_c, 4),
            "altura_m": round(z_c, 2),
            "rotacao_graus": 0.0,
            "caixa": "4x2",
            "funcao": "Tomada Dupla",
            "ambiente": amb_c,
            "sem_quadro_luz": False,
            "quadro_id": "QDG",
            "circuito": "CFTV",
            "equipamento": "Roteador / Modem Fibra / Rack TI / Nobreak",
            "potencia_w": pot_total_cftv,
            "tensao_v": 127,
            "qtd_tomadas_20a": 0,
            "qtd_tomadas_220v": 0,
            "obs": f"Tomada dedicada Sistema CFTV ({c_cfg['central_modelo']})",
        }
        dados["eletrica"].append(nova_tom)
        el_por_id[id_tom] = nova_tom
        c_cfg["tomada_el_id"] = id_tom
    else:
        el_tm = el_por_id[id_tom]
        el_tm["potencia_w"] = pot_total_cftv
        if not str(el_tm.get("obs") or "").strip():
            el_tm["obs"] = f"Tomada dedicada Sistema CFTV ({c_cfg['central_modelo']})"

    return f"Caixa 4x2 CFTV ({id_cx}) e Tomada Dedicada ({id_tom} • {pot_total_cftv:.0f}W) sincronizadas!"


def analisar_sistema_cftv(dados: dict, cfg_global: dict) -> dict:
    """
    Calcula topologia, rotas 3D ortogonais das câmeras cabeadas até a Caixa 4x2 CFTV
    e até a Tomada específica, metragem de cabos, conectores e lista de materiais (BOM).
    """
    c_cfg, cams = garantir_estrutura_cftv(dados, cfg_global)
    ativas = [cm for cm in cams if cm.get("ativo", True)]
    cabeadas = [cm for cm in ativas if eh_camera_cabeada(cm)]
    wifis = [cm for cm in ativas if not eh_camera_cabeada(cm)]

    el_por_id = {e["id"]: e for e in dados.get("eletrica", []) if e.get("ativa", True)}
    cx_el = el_por_id.get(str(c_cfg.get("caixa_4x2_el_id") or ""))
    tom_el = el_por_id.get(str(c_cfg.get("tomada_el_id") or ""))

    x_cx = float(cx_el["x"]) if cx_el else float(c_cfg["cx_caixa"])
    y_cx = float(cx_el["y"]) if cx_el else float(c_cfg["cy_caixa"])
    z_cx = float(cx_el.get("altura_m", c_cfg["z_caixa"])) if cx_el else float(c_cfg["z_caixa"])
    z_teto = float(c_cfg.get("altura_eletroduto_m", 2.85))

    rotas_cabos = []
    comp_total_m = 0.0
    tabela_rotas = []

    for cm in cabeadas:
        x1, y1, z1 = float(cm["cx"]), float(cm["cy"]), float(cm["altura_z"])
        # Rota ortogonal via forro/eletroduto até a caixa 4x2 dedicada do CFTV
        pts_3d = [
            (x1, y1, z1),
            (x1, y1, z_teto),
            (x_cx, y1, z_teto),
            (x_cx, y_cx, z_teto),
            (x_cx, y_cx, z_cx),
        ]
        dist_lin = (
            abs(z_teto - z1)
            + abs(x_cx - x1)
            + abs(y_cx - y1)
            + abs(z_teto - z_cx)
        )
        dist_seg = round(dist_lin * 1.20 + 1.5, 1)  # +20% folga + 1,5m sobra técnica
        comp_total_m += dist_seg
        rotas_cabos.append({
            "cam_id": cm["id"],
            "pts_3d": pts_3d,
            "pts_2d": [(x1, y1), (x_cx, y1), (x_cx, y_cx)],
            "comp_m": dist_seg,
        })
        tabela_rotas.append({
            "Câmera": cm["id"],
            "Modelo": cm["modelo"],
            "Conexão": cm["conexao"],
            "Direção (°)": cm["direcao_graus"],
            "Abertura FOV (°)": cm["fov_graus"],
            "Alcance (m)": cm["alcance_m"],
            "Destino Cabo": c_cfg.get("caixa_4x2_el_id") or "Caixa 4x2 CFTV",
            "Cabo Est. (m)": dist_seg,
            "Ambiente / Local": cm["ambiente"] or "-",
            "Observação": cm["obs"] or "-",
        })

    for cm in wifis:
        tabela_rotas.append({
            "Câmera": cm["id"],
            "Modelo": cm["modelo"],
            "Conexão": cm["conexao"],
            "Direção (°)": cm["direcao_graus"],
            "Abertura FOV (°)": cm["fov_graus"],
            "Alcance (m)": cm["alcance_m"],
            "Destino Cabo": "Wi-Fi (Sem Cabo de Dados)",
            "Cabo Est. (m)": 0.0,
            "Ambiente / Local": cm["ambiente"] or "-",
            "Observação": cm["obs"] or "-",
        })

    # Ligação entre Caixa 4x2 CFTV e a Tomada dedicada do sistema
    rota_tomada = None
    if tom_el:
        xt, yt = float(tom_el["x"]), float(tom_el["y"])
        zt = float(tom_el.get("altura_m", z_cx))
        rota_tomada = {
            "tomada_id": tom_el["id"],
            "pts_3d": [(x_cx, y_cx, z_cx), (xt, y_cx, z_cx), (xt, yt, zt)],
            "pts_2d": [(x_cx, y_cx), (xt, yt)],
            "comp_m": round(abs(xt - x_cx) + abs(yt - y_cx) + abs(zt - z_cx), 2),
        }

    pot_central = _potencia_central_w(c_cfg["central_modelo"])
    pot_poe = sum(float(cm.get("potencia_w", 8.0)) for cm in cabeadas)
    pot_wifi = sum(float(cm.get("potencia_w", 5.0)) for cm in wifis)
    pot_tomada_cftv = round(pot_central + pot_poe, 1)

    eh_utp = "UTP" in str(c_cfg["tipo_cabo"]).upper()
    bom = [
        {"Item": "Câmeras Cabeadas", "Especificação": f"{len(cabeadas)} un ({c_cfg['tipo_cabo']})", "Qtd": len(cabeadas), "Un": "un"},
        {"Item": "Câmeras Wi-Fi", "Especificação": "Sem fio (alimentação local)", "Qtd": len(wifis), "Un": "un"},
        {"Item": "Central Gravador", "Especificação": c_cfg["central_modelo"], "Qtd": 1 if ativas else 0, "Un": "un"},
        {"Item": "Cabo de Dados / Vídeo", "Especificação": c_cfg["tipo_cabo"], "Qtd": round(comp_total_m, 1), "Un": "m"},
        {"Item": "Conectores", "Especificação": "RJ45 Macho Cat6" if eh_utp else "BNC + P4 Macho", "Qtd": len(cabeadas) * 2, "Un": "un"},
        {"Item": "Caixa 4x2 Dedicada CFTV", "Especificação": c_cfg.get("caixa_4x2_el_id") or "Ponto Central 4x2", "Qtd": 1 if cabeadas else 0, "Un": "un"},
        {"Item": "Tomada Específica CFTV", "Especificação": f"{c_cfg.get('tomada_el_id') or 'Não vinculada'} ({pot_tomada_cftv:.0f} W)", "Qtd": 1 if tom_el else 0, "Un": "un"},
    ]
    if c_cfg.get("incluir_nobreak", True) and ativas:
        va_nob = 600 if pot_tomada_cftv <= 250 else 1200
        bom.append({"Item": "Nobreak CFTV", "Especificação": f"Nobreak {va_nob} VA (autonomia ~45–90 min)", "Qtd": 1, "Un": "un"})

    return {
        "total_cameras": len(ativas),
        "qtd_cabeadas": len(cabeadas),
        "qtd_wifi": len(wifis),
        "comp_cabo_total_m": round(comp_total_m, 1),
        "pot_tomada_cftv_w": pot_tomada_cftv,
        "pot_wifi_local_w": round(pot_wifi, 1),
        "caixa_pos": (x_cx, y_cx, z_cx),
        "tomada_el": tom_el,
        "rotas_cabos": rotas_cabos,
        "rota_tomada": rota_tomada,
        "tabela_rotas": tabela_rotas,
        "bom": bom,
    }


def _prisma_rot_z(cx: float, cy: float, lx: float, ly: float, z0: float, z1: float, rot_deg: float = 0.0):
    rad = math.radians(float(rot_deg))
    c, s = math.cos(rad), math.sin(rad)
    hx, hy = lx * 0.5, ly * 0.5
    xy = [(cx + ux * c - uy * s, cy + ux * s + uy * c) for ux, uy in ((-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy))]
    v = [(p[0], p[1], z0) for p in xy] + [(p[0], p[1], z1) for p in xy]
    q = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (2, 3, 7, 6), (1, 2, 6, 5), (3, 0, 4, 7)]
    return v, q


def gerar_malhas_3d_cftv(dados: dict, cfg_global: dict) -> dict:
    """Gera blocos 3D orientados das câmeras, caixa 4x2 CFTV, cabos 3D interligados e cones de cobertura."""
    c_cfg, cams = garantir_estrutura_cftv(dados, cfg_global)
    an = analisar_sistema_cftv(dados, cfg_global)
    malhas_cams = []
    pontos_cams = []
    cones_linhas = []

    for cm in cams:
        if not cm.get("ativo", True):
            continue
        cx, cy, z = float(cm["cx"]), float(cm["cy"]), float(cm["altura_z"])
        rot = float(cm["direcao_graus"])
        # Corpo da câmera orientado na direção `direcao_graus`
        if cm.get("formato") == "dome":
            v, q = _prisma_rot_z(cx, cy, 0.14, 0.14, z - 0.09, z, rot)
        else:
            v, q = _prisma_rot_z(cx, cy, 0.22, 0.10, z - 0.05, z + 0.05, rot)
        if v:
            malhas_cams.append((v, q))

        # Seta / linhas de campo de visão no 3D (alcance reduzido visualmente p/ não poluir)
        alc_vis = min(4.5, float(cm.get("alcance_m", 15.0)) * 0.28)
        hf = float(cm.get("fov_graus", 95.0)) * 0.5
        for a_deg in (rot - hf, rot, rot + hf):
            ar = math.radians(a_deg)
            cones_linhas.append([
                (cx, cy, z),
                (cx + alc_vis * math.cos(ar), cy + alc_vis * math.sin(ar), max(0.3, z - 0.9)),
            ])

        pontos_cams.append({
            "id": cm["id"],
            "x": cx, "y": cy, "z": z,
            "cabeada": eh_camera_cabeada(cm),
            "info": (
                f"<b>📹 {cm['id']} ({'Cabeada' if eh_camera_cabeada(cm) else 'Wi-Fi'})</b><br>"
                f"Modelo: {cm['modelo']}<br>"
                f"Direção: {rot:.0f}° | FOV: {cm['fov_graus']:.0f}° | Alcance: {cm['alcance_m']:.0f}m<br>"
                f"Local: {cm['ambiente'] or 'Externo'} | Z: {z:.2f}m"
                + (f"<br>📝 Obs: {cm['obs']}" if cm["obs"] else "")
            ),
        })

    # Caixa 4x2 CFTV 3D
    if an["qtd_cabeadas"] > 0:
        x_cx, y_cx, z_cx = an["caixa_pos"]
        vc, qc = _prisma_rot_z(x_cx, y_cx, 0.12, 0.06, z_cx - 0.06, z_cx + 0.06, 0.0)
        if vc:
            malhas_cams.append((vc, qc))

    return {
        "malhas": malhas_cams,
        "pontos_cameras": pontos_cams,
        "rotas_cabos_3d": an["rotas_cabos"],
        "rota_tomada_3d": an["rota_tomada"],
        "cones_3d": cones_linhas if c_cfg.get("mostrar_cones_3d", True) else [],
    }


def processar_comando_cftv_2d(dados: dict, cfg_global: dict, raw_json: str, ultimo_proc: str) -> tuple[bool, str, str]:
    """Processa cliques/edições vindos da Planta Interativa 2D de CFTV."""
    if not raw_json or raw_json == ultimo_proc:
        return False, "", ultimo_proc
    try:
        cmd = json.loads(raw_json)
    except Exception:
        return False, "", raw_json

    c_cfg, cams = garantir_estrutura_cftv(dados, cfg_global)
    acao = cmd.get("action")

    if acao == "ADD_CAM_CFTV":
        nums = []
        for x in cams:
            m = re.match(r"^CAM(\d+)$", str(x.get("id", "")), flags=re.I)
            if m:
                nums.append(int(m.group(1)))
        novo_id = f"CAM{max(nums + [0]) + 1:02d}"
        mod = str(cmd.get("modelo") or OPCOES_MODELOS_CFTV[0])
        spec = CATALOGO_CAMERAS_CFTV.get(mod, CATALOGO_CAMERAS_CFTV[OPCOES_MODELOS_CFTV[0]])
        con = str(cmd.get("conexao") or spec["conexao_padrao"])
        cx = round(float(cmd.get("cx", 2.0)), 4)
        cy = round(float(cmd.get("cy", 2.0)), 4)
        direcao = round(float(cmd.get("direcao_graus", 0.0)) % 360.0, 1)

        amb_nome = ""
        try:
            from shapely.geometry import Point, Polygon
            pt = Point(cx, cy)
            for a in dados.get("ambientes", []):
                if a.get("poligono") and len(a["poligono"]) >= 4 and Polygon(a["poligono"]).buffer(0.15).contains(pt):
                    amb_nome = a["nome"]
                    break
        except Exception:
            pass

        nova = normalizar_camera_dict({
            "id": novo_id,
            "ativo": True,
            "modelo": mod,
            "conexao": con,
            "cx": cx, "cy": cy,
            "altura_z": spec["altura_z_padrao"],
            "direcao_graus": direcao,
            "fov_graus": spec["fov_graus"],
            "alcance_m": spec["alcance_m"],
            "potencia_w": spec["potencia_w"],
            "ambiente": amb_nome or "Externo / Fachada",
            "obs": "",
        })
        cams.append(nova)
        return True, f"📹 {novo_id} ({'Cabeada' if eh_camera_cabeada(nova) else 'Wi-Fi'} • {direcao:.0f}°) inserida!", raw_json

    if acao == "EDIT_CAM_CFTV":
        cid = str(cmd.get("id") or "")
        alvo = next((x for x in cams if x["id"] == cid), None)
        if not alvo:
            return False, "", raw_json
        for ch in ("modelo", "conexao", "cx", "cy", "altura_z", "direcao_graus", "fov_graus", "alcance_m", "potencia_w", "ambiente", "obs", "ativo"):
            if ch in cmd:
                alvo[ch] = cmd[ch]
        normalizar_camera_dict(alvo)
        return True, f"📹 {cid} atualizada ({alvo['conexao']} • Dir. {alvo['direcao_graus']:.0f}°)!", raw_json

    if acao == "DEL_CAM_CFTV":
        cid = str(cmd.get("id") or "")
        dados["cftv_cameras"] = [x for x in cams if x["id"] != cid]
        return True, f"🗑️ Câmera {cid} removida!", raw_json

    if acao == "SET_CENTRAL_CFTV":
        c_cfg["cx_caixa"] = round(float(cmd.get("cx", c_cfg["cx_caixa"])), 4)
        c_cfg["cy_caixa"] = round(float(cmd.get("cy", c_cfg["cy_caixa"])), 4)
        criar_ou_vincular_pontos_eletricos_cftv(dados, cfg_global)
        return True, f"📦 Caixa 4x2 Central CFTV posicionada em ({c_cfg['cx_caixa']:.2f}, {c_cfg['cy_caixa']:.2f})!", raw_json

    return False, "", raw_json


def exportar_planta_cftv_dxf(dados: dict, cfg_global: dict) -> bytes:
    import ezdxf
    c_cfg, cams = garantir_estrutura_cftv(dados, cfg_global)
    an = analisar_sistema_cftv(dados, cfg_global)
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    if "DASHED" not in doc.linetypes:
        try:
            doc.linetypes.add("DASHED", pattern=[0.20, 0.12, -0.08], description="Tracejado")
        except Exception:
            pass
    tem_dash = "DASHED" in doc.linetypes

    for ly, cor in (
        ("ARQ_CFTV_BASE_CINZA", 9),
        ("ARQ_CFTV_CAMERAS", 3),
        ("ARQ_CFTV_CONES_VISAO", 4),
        ("ARQ_CFTV_CABOS", 6),
        ("ARQ_CFTV_CENTRAL_4X2", 1),
        ("ARQ_CFTV_TEXTOS", 7),
    ):
        doc.layers.add(ly, color=cor)

    for w in dados.get("paredes", []):
        msp.add_line((float(w["x1"]), float(w["y1"])), (float(w["x2"]), float(w["y2"])), dxfattribs={"layer": "ARQ_CFTV_BASE_CINZA"})

    for cm in cams:
        if not cm.get("ativo", True):
            continue
        x, y = float(cm["cx"]), float(cm["cy"])
        rot = float(cm["direcao_graus"])
        hf = float(cm["fov_graus"]) * 0.5
        alc = min(8.0, float(cm["alcance_m"]) * 0.45)
        r_rad = math.radians(rot)
        c_r, s_r = math.cos(r_rad), math.sin(r_rad)
        pts_b = [(x + ux * c_r - uy * s_r, y + ux * s_r + uy * c_r) for ux, uy in ((-0.12, -0.07), (0.14, -0.07), (0.14, 0.07), (-0.12, 0.07), (-0.12, -0.07))]
        msp.add_lwpolyline(pts_b, dxfattribs={"layer": "ARQ_CFTV_CAMERAS"})

        # Cone de visão (arco + 2 raios)
        a1 = math.radians(rot - hf)
        a2 = math.radians(rot + hf)
        pts_cone = [(x, y)]
        for k in range(13):
            ak = a1 + (a2 - a1) * (k / 12.0)
            pts_cone.append((x + alc * math.cos(ak), y + alc * math.sin(ak)))
        pts_cone.append((x, y))
        att_cn = {"layer": "ARQ_CFTV_CONES_VISAO"}
        if tem_dash:
            att_cn["linetype"] = "DASHED"
        msp.add_lwpolyline(pts_cone, dxfattribs=att_cn)
        msp.add_text(
            f"{cm['id']} ({'CAB' if eh_camera_cabeada(cm) else 'WiFi'} {rot:.0f}deg)",
            dxfattribs={"layer": "ARQ_CFTV_TEXTOS", "height": 0.09, "insert": (x + 0.16, y + 0.06)},
        )

    for rt in an["rotas_cabos"]:
        msp.add_lwpolyline(rt["pts_2d"], dxfattribs={"layer": "ARQ_CFTV_CABOS"})

    x_cx, y_cx, _ = an["caixa_pos"]
    msp.add_lwpolyline(
        [(x_cx - 0.14, y_cx - 0.10), (x_cx + 0.14, y_cx - 0.10), (x_cx + 0.14, y_cx + 0.10), (x_cx - 0.14, y_cx + 0.10), (x_cx - 0.14, y_cx - 0.10)],
        dxfattribs={"layer": "ARQ_CFTV_CENTRAL_4X2"},
    )
    msp.add_text("CAIXA 4x2 CFTV / DVR", dxfattribs={"layer": "ARQ_CFTV_CENTRAL_4X2", "height": 0.10, "insert": (x_cx + 0.16, y_cx)})
    if an["rota_tomada"]:
        msp.add_lwpolyline(an["rota_tomada"]["pts_2d"], dxfattribs={"layer": "ARQ_CFTV_CENTRAL_4X2"})

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")
